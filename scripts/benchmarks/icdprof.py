#!/usr/bin/env python3
"""icdprof.py - read a voodoo-cleanroom ICD profile (RETROGL_PROF) and name
where the render thread's CPU time went.

The ICD's fxprof.c (0.1.67+) samples the render thread's EIP about once a
millisecond while frames are being swapped, and at exit writes

    # retrogl fxprof v1 samples=N idle=I dropped=D
    <eip> <count> <allocation base> <module path>

A candidate ICD with RETROGL_PROF_FRAME=<ms> (0.1.101-cull1, 2026-12-19) adds
`frame_ms=M frames_kept=K frames_long=L` to that line: it kept the samples of
the K frames that took at most M ms and counted the L longer ones (loading
screens) as idle. Both header forms are read.

Our Glide and our ICD keep their symbol tables, so an address inside either is
resolved here with the target toolchain's nm. Everything else (the game, the
OS) is reported per module: "18 % in quake2.exe" is still an answer.

--exports module.dll=<local copy> names an address by the nearest EXPORT at or
below it, read from the DLL's own export table: kernel32's TlsGetValue, a
MiniGL's glEnd. The report writes it as module!~name. The ~ is a warning:
code past an export can be an internal function the linker placed after it.

The Voodoo 2 lane's Glides write the same file (FX_V2_PROF, swlibs/fxmisc/
v2prof.h in the fork, 2026-12-20), with `v16=S swaps=W ms=T src=v2prof` added
to the header line: S samples caught the target in 16-bit code (Windows 9x
USER/GDI thunks), counted but not by address.

    icdprof.py prof.txt --dll retrogl.dll=voodoo-cleanroom/out/opengl32_retail_v0.1.67.dll \\
                        --dll glide3x.dll=voodoo-cleanroom/out/glide3x_h5_x86.dll
    icdprof.py --fetch 192.168.1.124 'C:\\Games\\Quake2Complete\\prof.txt' --out prof.txt ...
"""
import argparse
import asyncio
import collections
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1]))

_HDR = re.compile(r"samples=(\d+)\s+idle=(\d+)\s+dropped=(\d+)")
_HDR_FRAME = re.compile(r"frame_ms=(\d+)\s+frames_kept=(\d+)\s+frames_long=(\d+)")
_HDR_V2 = re.compile(r"v16=(\d+)\s+swaps=(\d+)\s+ms=(\d+)")
# FX_V2_PROF_SKIP (voodoo2-g3, 2026-12-20): ticks the swap gate passed before that many swaps
_HDR_V2SKIP = re.compile(r"skip=(\d+)\s+skipped=(\d+)")


def parse_profile(text):
    """-> (header dict, [(eip, count, base, module basename lower)])"""
    hdr, rows = {}, []
    for line in text.splitlines():
        if line.startswith("#"):
            m = _HDR.search(line)
            if m:
                hdr = {"samples": int(m.group(1)), "idle": int(m.group(2)),
                       "dropped": int(m.group(3))}
                f = _HDR_FRAME.search(line)
                if f:
                    hdr.update(frame_ms=int(f.group(1)), frames_kept=int(f.group(2)),
                               frames_long=int(f.group(3)))
                v = _HDR_V2.search(line)
                if v:
                    hdr.update(v16=int(v.group(1)), swaps=int(v.group(2)), ms=int(v.group(3)))
                k = _HDR_V2SKIP.search(line)
                if k:
                    hdr.update(skip=int(k.group(1)), skipped=int(k.group(2)))
            continue
        parts = line.split(None, 3)
        if len(parts) < 4:
            continue
        mod = parts[3].strip().replace("\\", "/").rsplit("/", 1)[-1].lower()
        rows.append((int(parts[0], 16), int(parts[1]), int(parts[2], 16), mod))
    return hdr, rows


def summarize(rows, tables):
    """tables: module basename (lower) -> [(rva, symbol)] sorted.
    -> (total, Counter module->count, Counter 'module!symbol'->count)"""
    from v56k_diag import nearest
    total = sum(c for _, c, _, _ in rows)
    per_mod = collections.Counter()
    per_fn = collections.Counter()
    for eip, cnt, base, mod in rows:
        per_mod[mod] += cnt
        syms = tables.get(mod)
        if syms and base:
            s = nearest(syms, eip - base)
            if s and s[1].startswith("export:"):
                per_fn[f"{mod}!~{s[1][7:]}"] += cnt
            else:
                per_fn[f"{mod}!{s[1] if s else '?'}"] += cnt
        else:
            per_fn[f"{mod}!?"] += cnt
    return total, per_mod, per_fn


def report(hdr, rows, tables, top=40):
    total, per_mod, per_fn = summarize(rows, tables)
    out = [f"samples {total} (header: {hdr})", "", "by module:"]
    for mod, c in per_mod.most_common():
        out.append(f"  {100.0 * c / max(total, 1):5.1f} %  {c:7d}  {mod}")
    out += ["", f"top {top} functions:"]
    for fn, c in per_fn.most_common(top):
        out.append(f"  {100.0 * c / max(total, 1):5.1f} %  {c:7d}  {fn}")
    return "\n".join(out) + "\n"


def pe_exports(data):
    """[(rva, 'export:<name>')] sorted, from a PE's export directory. Forwarded
    exports (an RVA inside the directory itself) are left out."""
    import struct
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    if data[pe:pe + 4] != b"PE\0\0":
        raise ValueError("not a PE file")
    nsec = struct.unpack_from("<H", data, pe + 6)[0]
    osz = struct.unpack_from("<H", data, pe + 20)[0]
    opt = pe + 24
    magic = struct.unpack_from("<H", data, opt)[0]
    dd = opt + (96 if magic == 0x10B else 112)
    exp_rva, exp_size = struct.unpack_from("<II", data, dd)
    if not exp_rva:
        return []
    secs = [struct.unpack_from("<8sIIII", data, opt + osz + 40 * i) for i in range(nsec)]

    def off(rva):
        for _, vsz, va, rsz, raw in secs:
            if va <= rva < va + max(vsz, rsz):
                return raw + rva - va
        raise ValueError("RVA 0x%x is in no section" % rva)
    e = off(exp_rva)
    nfun, nnam, afun, anam, aord = struct.unpack_from("<IIIII", data, e + 20)
    funs = [struct.unpack_from("<I", data, off(afun) + 4 * i)[0] for i in range(nfun)]
    out = []
    for i in range(nnam):
        o = off(struct.unpack_from("<I", data, off(anam) + 4 * i)[0])
        rva = funs[struct.unpack_from("<H", data, off(aord) + 2 * i)[0]]
        if rva and not exp_rva <= rva < exp_rva + exp_size:
            out.append((rva, "export:" + data[o:data.index(b"\0", o)].decode("latin-1")))
    return sorted(out)


async def fetch(host, remote, local):
    from v56k_bench import Box
    data = await Box(host).download(remote)
    Path(local).write_bytes(data or b"")
    return len(data or b"")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("profile", nargs="?")
    ap.add_argument("--fetch", nargs=2, metavar=("HOST", "REMOTE"))
    ap.add_argument("--out")
    ap.add_argument("--dll", action="append", default=[],
                    help="module.dll=local unstripped copy (repeatable)")
    ap.add_argument("--exports", action="append", default=[],
                    help="module.dll=local copy: name addresses by its export table (repeatable)")
    ap.add_argument("--top", type=int, default=40)
    a = ap.parse_args()
    path = a.profile
    if a.fetch:
        path = a.out or "prof.txt"
        n = asyncio.run(fetch(a.fetch[0], a.fetch[1], path))
        print(f"fetched {n} bytes -> {path}")
    if not path:
        ap.error("profile path required")
    from v56k_diag import nm_table
    tables = {}
    for spec in a.dll:
        mod, local = spec.split("=", 1)
        tables[mod.lower()] = nm_table(local)
    for spec in a.exports:
        mod, local = spec.split("=", 1)
        tables[mod.lower()] = pe_exports(Path(local).read_bytes())
    hdr, rows = parse_profile(Path(path).read_text(errors="replace"))
    sys.stdout.write(report(hdr, rows, tables, a.top))


if __name__ == "__main__":
    main()
