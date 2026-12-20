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

RETROGL_PROF_STACK=1 (the 0.1.100-stkprof candidate, 2026-12-20) also writes
<profile>.stk - every sample with its frame number, ESP, EBP, the EBP chain's
return addresses and the first words at ESP, plus every frame's length - and
`# mod <base> <size> <path>` lines in the profile. --stacks reads it (or its
.xz/.gz, as the evidence folders keep it): the frames
are chosen here (--frames last:N,max:MS), and each sample gets a call path from
the return addresses that pass the CALL-before test against the module's own
bytes (--dll / --exports copies). That names what a flat profile cannot: the
system call a sample at KiFastSystemCallRet is inside (the word at ESP returns
into its ntdll stub), and which of our modules or the game's asked for it.

    icdprof.py prof.txt --dll retrogl.dll=voodoo-cleanroom/out/opengl32_retail_v0.1.67.dll \\
                        --dll glide3x.dll=voodoo-cleanroom/out/glide3x_h5_x86.dll
    icdprof.py --fetch 192.168.1.124 'C:\\Games\\Quake2Complete\\prof.txt' --out prof.txt ...
    icdprof.py prof.txt --stacks prof.txt.stk --frames last:7956 --dll ... --exports ntdll.dll=...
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


# --- RETROGL_PROF_STACK: <profile>.stk (0.1.100-stkprof candidate) ------------


def read_stk(path):
    """A .stk file's bytes; a name ending .xz or .gz is decompressed (the evidence
    folders keep it compressed: TSE's 7.8 MB of stack records is 1.4 MB as .xz)."""
    p = Path(path)
    if p.suffix == ".xz":
        import lzma
        return lzma.decompress(p.read_bytes())
    if p.suffix == ".gz":
        import gzip
        return gzip.decompress(p.read_bytes())
    return p.read_bytes()

STK_MAGIC = b"RGLSTK1\0"
_MOD = re.compile(r"^# mod ([0-9a-fA-F]{8}) ([0-9a-fA-F]{8}) (.+)$")
# modules that are the OS, not the game and not us: a sample in one of these is
# charged to the first module on its call path that is neither
SYSTEM_MODULES = frozenset("""ntdll.dll kernel32.dll msvcrt.dll user32.dll gdi32.dll
advapi32.dll winmm.dll dsound.dll dinput.dll dinput8.dll ws2_32.dll wsock32.dll
rpcrt4.dll ole32.dll oleaut32.dll opengl32.dll shell32.dll comctl32.dll imm32.dll
ddraw.dll version.dll mswsock.dll secur32.dll""".split())


def parse_stk(data):
    """-> dict(chain, raw, dropped, durs=[us per frame], recs=[(frame, eip, esp,
    ebp, chain tuple, raw tuple)]). Raises ValueError on a file that is not one,
    or that is shorter than its header promises (a write cut short)."""
    import struct
    if data[:8] != STK_MAGIC:
        raise ValueError("not an RGLSTK1 file")
    if len(data) < 40:
        raise ValueError("RGLSTK1 header cut short")
    rec_dwords, nrec, nfr, chain, raw, dropped = struct.unpack_from("<6I", data, 8)
    if rec_dwords != 4 + chain + raw:
        raise ValueError("record of %d words cannot hold chain %d + raw %d" % (rec_dwords, chain, raw))
    off = 40
    if len(data) < off + 4 * nfr + 4 * rec_dwords * nrec:
        raise ValueError("RGLSTK1 cut short: %d frames and %d records promised" % (nfr, nrec))
    durs = list(struct.unpack_from("<%dI" % nfr, data, off))
    off += 4 * nfr
    flat = struct.unpack_from("<%dI" % (rec_dwords * nrec), data, off)
    recs = []
    for i in range(nrec):
        v = flat[rec_dwords * i:rec_dwords * (i + 1)]
        recs.append((v[0], v[1], v[2], v[3], tuple(v[4:4 + chain]), tuple(v[4 + chain:])))
    return {"chain": chain, "raw": raw, "dropped": dropped, "durs": durs, "recs": recs}


def parse_mods(text):
    """`# mod` lines -> sorted [(base, size, module basename lower)]"""
    out = []
    for line in text.splitlines():
        m = _MOD.match(line.strip())
        if m:
            name = m.group(3).strip().replace("\\", "/").rsplit("/", 1)[-1].lower()
            out.append((int(m.group(1), 16), int(m.group(2), 16), name))
    return sorted(out)


def mod_of(mods, addr):
    """-> (module, base) of the image holding addr, or (None, None)"""
    import bisect
    i = bisect.bisect_right(mods, (addr, 0xFFFFFFFF, "\uffff")) - 1
    if i >= 0:
        base, size, name = mods[i]
        if base <= addr < base + max(size, 1):
            return name, base
    return None, None


def steady_span(durs, ms, run=30):
    """(first, last) frame of the steady stretch: from the first frame that
    starts `run` frames all under ms to the last frame that ends such a run -
    a timedemo, with the loading screen before it and the menu after it left
    out. Serious Sam TSE on .124 (2026-12-20): 8124 frames, 164.9 s, against
    the demo's own 8125 frames in 166.1 s. None when there is no such run."""
    n = len(durs)
    lim = ms * 1000
    ok = [x < lim for x in durs]
    first = next((i for i in range(n - run + 1) if all(ok[i:i + run])), None)
    if first is None:
        return None
    last = max(i for i in range(run - 1, n) if all(ok[i - run + 1:i + 1]))
    return first, last


def select_frames(durs, spec):
    """spec: 'all', or conditions joined by ',' that a frame must ALL meet:
    last:N (one of the last N frames that ended), max:MS (at most MS ms long),
    min:MS, from:N / to:N (frame numbers, inclusive), steady:MS (the steady
    stretch, steady_span). -> set of frame numbers. The frame in progress at
    exit never ended and is never chosen."""
    n = len(durs)
    keep = set(range(n))
    if spec in (None, "", "all"):
        return keep
    for cond in spec.split(","):
        k, _, v = cond.partition(":")
        if k == "last":
            keep &= set(range(max(0, n - int(v)), n))
        elif k == "from":
            keep &= set(range(int(v), n))
        elif k == "to":
            keep &= set(range(0, min(n, int(v) + 1)))
        elif k == "steady":
            sp = steady_span(durs, float(v))
            keep &= set(range(sp[0], sp[1] + 1)) if sp else set()
        elif k == "max":
            keep &= {i for i in range(n) if durs[i] <= float(v) * 1000}
        elif k == "min":
            keep &= {i for i in range(n) if durs[i] >= float(v) * 1000}
        else:
            raise ValueError("--frames: %r is not last:N, max:MS, min:MS, from:N, to:N or steady:MS" % cond)
    return keep


class Image:
    """A PE's bytes, for the CALL-before test on a return address."""
    def __init__(self, data):
        import struct
        self.data = data
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        if data[pe:pe + 4] != b"PE\0\0":
            raise ValueError("not a PE file")
        nsec = struct.unpack_from("<H", data, pe + 6)[0]
        osz = struct.unpack_from("<H", data, pe + 20)[0]
        self.secs = []
        for i in range(nsec):
            _, vsz, va, rsz, raw = struct.unpack_from("<8sIIII", data, pe + 24 + osz + 40 * i)
            chars = struct.unpack_from("<I", data, pe + 24 + osz + 40 * i + 36)[0]
            self.secs.append((va, max(vsz, rsz), raw, rsz, chars))

    def code_bytes(self, rva, n):
        """the n bytes ending just before rva, when rva is in an executable section"""
        for va, size, raw, rsz, chars in self.secs:
            if va <= rva < va + size:
                if not chars & 0x20000020:          # CNT_CODE | MEM_EXECUTE
                    return None
                lo = rva - n - va
                if lo < 0 or rva - va > rsz:
                    return None
                return self.data[raw + lo:raw + rva - va]
        return None


def _ff2_len(modrm, sib):
    """length of an FF /2 (near CALL r/m32) with this ModRM (and SIB), or 0"""
    if (modrm >> 3) & 7 != 2:
        return 0
    mod, rm = modrm >> 6, modrm & 7
    if mod == 3:
        return 2
    if rm == 4:                                   # a SIB byte follows
        if sib is None:
            return 0
        disp = {0: 4 if (sib & 7) == 5 else 0, 1: 1, 2: 4}[mod]
        return 3 + disp
    if mod == 0:
        return 6 if rm == 5 else 2               # rm 5 with mod 0 is [disp32]
    return 3 if mod == 1 else 6


def looks_like_return(img, rva):
    """True when the bytes before rva end in a CALL - E8 rel32, or FF /2 in any
    of its addressing forms (call reg, [reg], [reg+disp], [disp32], SIB forms) -
    which is where a return address on the stack sits after."""
    b = img.code_bytes(rva, 7)
    if not b or len(b) < 7:
        return False
    if b[-5] == 0xE8:
        return True
    for k in range(2, 8):
        if b[-k] == 0xFF and _ff2_len(b[-k + 1], b[-k + 2] if k > 2 else None) == k:
            return True
    return False


def name_at(tables, mods, addr):
    from v56k_diag import nearest
    mod, base = mod_of(mods, addr)
    if mod is None:
        return "?"
    syms = tables.get(mod)
    s = nearest(syms, addr - base) if syms else None
    if not s:
        return f"{mod}!?"
    return f"{mod}!~{s[1][7:]}" if s[1].startswith("export:") else f"{mod}!{s[1]}"


def call_path(rec, mods, images, depth=4):
    """Return addresses, nearest first: the words at ESP, then the EBP chain.
    A word counts when its module's bytes say it follows a CALL; with no bytes
    for the module, only an EBP-chain entry is taken (it sits where a return
    address must)."""
    _, _, _, _, chain, raw = rec
    out = []
    for structural, words in ((False, raw), (True, chain)):
        for a in words:
            if not a or a in out:
                continue
            mod, base = mod_of(mods, a)
            if mod is None:
                continue
            img = images.get(mod)
            if (looks_like_return(img, a - base) if img is not None else structural):
                out.append(a)
                if len(out) >= depth:
                    return out
    return out


def owner_of(rec, mods, images, system):
    """The first module on a sample's path that is neither the OS nor unknown -
    who the time was spent for. The EBP chain is asked first: the OS's own
    frames keep frame pointers, so the chain climbs them exactly to the return
    address into whoever called the OS, while the words at ESP can hold a stale
    return address in an uninitialised local. The words at ESP are the fallback
    (a game or a driver frame without a frame pointer ends the chain)."""
    _, _, _, _, chain, raw = rec
    for structural, words in ((True, chain), (False, raw)):
        for a in words:
            mod, base = mod_of(mods, a)
            if mod is None or mod in system:
                continue
            img = images.get(mod)
            if looks_like_return(img, a - base) if img is not None else structural:
                return mod
    return None


def stack_report(prof_text, stk, tables, images, frames="all", top=25, callers=6,
                 system=SYSTEM_MODULES):
    mods = parse_mods(prof_text)
    keep = select_frames(stk["durs"], frames)
    recs = [r for r in stk["recs"] if r[0] in keep]
    durs = stk["durs"]
    kept_us = sum(durs[i] for i in keep)
    out = [f"stack records {len(stk['recs'])} (dropped {stk['dropped']}), frames "
           f"{len(durs)}; chosen by '{frames}': {len(keep)} frames, "
           f"{kept_us / 1e6:.1f} s, {len(recs)} samples"]
    if keep:
        ms = sorted(durs[i] / 1000.0 for i in keep)
        out.append(f"chosen frames: median {ms[len(ms) // 2]:.1f} ms, longest {ms[-1]:.1f} ms, "
                   f"{len(keep) / max(kept_us / 1e6, 1e-9):.1f} fps")
    total = max(len(recs), 1)
    leaf = collections.Counter()
    per_mod = collections.Counter()
    paths = {}
    owner = collections.Counter()        # sample in a system module -> first non-system caller
    sysc = collections.Counter()
    sysc_by = collections.Counter()
    ki = None
    for base, size, name in mods:
        if name == "ntdll.dll":
            for rva, n in tables.get("ntdll.dll", []):
                if n == "export:KiFastSystemCallRet":
                    ki = base + rva
    for r in recs:
        eip = r[1]
        fn = name_at(tables, mods, eip)
        leaf[fn] += 1
        mod = fn.split("!", 1)[0]
        per_mod[mod] += 1
        cp = call_path(r, mods, images)
        names = [name_at(tables, mods, a) for a in cp]
        paths.setdefault(fn, collections.Counter())[" <- ".join(names[:3]) or "(no return address found)"] += 1
        first = owner_of(r, mods, images, system) if mod in system else None
        if mod in system:
            owner[f"{mod} for {first or '(not found)'}"] += 1
        if ki is not None and eip == ki:
            stub = name_at(tables, mods, r[5][0]) if r[5] and r[5][0] else "?"
            by = name_at(tables, mods, r[5][1]) if len(r[5]) > 1 and r[5][1] else "?"
            sysc[stub] += 1
            sysc_by[f"{stub} <- {by} [{first or 'no game or driver frame'}]"] += 1

    def pct(c):
        return f"{100.0 * c / total:5.1f} %"
    out += ["", "by module (chosen frames):"]
    out += [f"  {pct(c)}  {c:7d}  {m}" for m, c in per_mod.most_common()]
    out += ["", "time in system modules, by the first game or driver module on the call path:"]
    out += [f"  {pct(c)}  {c:7d}  {k}" for k, c in owner.most_common(20)]
    if ki is not None:
        out += ["", "inside a system call (EIP at KiFastSystemCallRet), by the call:"]
        out += [f"  {pct(c)}  {c:7d}  {k}" for k, c in sysc.most_common(15)]
        out += ["", "... and by its caller [first game or driver module]:"]
        out += [f"  {pct(c)}  {c:7d}  {k}" for k, c in sysc_by.most_common(25)]
    else:
        out += ["", "(no ntdll export table given: the system calls cannot be named)"]
    out += ["", f"top {top} functions and their callers (heuristic: nearest return addresses):"]
    for fn, c in leaf.most_common(top):
        out.append(f"  {pct(c)}  {c:7d}  {fn}")
        for pth, pc in paths[fn].most_common(callers):
            out.append(f"            {100.0 * pc / c:5.1f} %  <- {pth}")
    return "\n".join(out) + "\n"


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
    ap.add_argument("--stacks", metavar="STK",
                    help="<profile>.stk from RETROGL_PROF_STACK=1: call paths, system calls")
    ap.add_argument("--frames", default="all",
                    help="with --stacks: all, or last:N,max:MS,min:MS,from:N,to:N,steady:MS (all must hold)")
    ap.add_argument("--callers", type=int, default=6)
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
    text = Path(path).read_text(errors="replace")
    if a.stacks:
        images = {}
        for spec in a.dll + a.exports:
            mod, local = spec.split("=", 1)
            images[mod.lower()] = Image(Path(local).read_bytes())
        stk = parse_stk(read_stk(a.stacks))
        sys.stdout.write(stack_report(text, stk, tables, images, a.frames, a.top, a.callers))
        return
    hdr, rows = parse_profile(text)
    sys.stdout.write(report(hdr, rows, tables, a.top))


if __name__ == "__main__":
    main()
