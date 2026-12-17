#!/usr/bin/env python3
"""glide_dll_check.py - will this Glide DLL load and run on .124 (XP SP3, Athlon XP)?

    glide_dll_check.py DLL [DLL ...] [--same-code REF.dll] [--same-exports REF.dll] [--json]

For every DLL:
  - identity: md5, size, image base, link time, PE checksum, sections;
  - imports: each one must be exported by the XP SP3 build of its DLL (the
    tables extracted from the fleet's I386 CABs: scripts/3dfx/3dfxctl/xp_exports/
    plus tools/xp_exports/ddraw.dll.txt), from an allowed DLL, and by name;
  - instruction sets: every instruction of every code section is classified
    (objdump -d). The box's CPU is an Athlon XP 2400+: MMX, MMX-ext, 3DNow!,
    3DNow!+ and SSE1 run; SSE2 and later are #UD. An instruction that needs
    SSE2 or later is reported with the function it sits in.
--same-code REF   proves two links of the SAME objects: exports and imports
    equal, and every loaded section byte-identical once the DLL is relocated
    in memory to REF's image base (its own .reloc table, pefile). Two links at
    different paths differ by ld's --enable-auto-image-base (a hash of the
    OUTPUT PATH), the link time (COFF header and export directory) and the PE
    checksum; the DWARF of the static CRT/libgcc objects holds absolute
    addresses and is never loaded, so it may differ too - by exactly the
    image-base delta, which is checked word by word.
--same-exports REF  export names and ordinals equal (the asm and C builds).
--cpu-paths  only the routines that use MMX, MMX-ext or 3DNow! (nasm local
    labels and gcc clones folded into their routine), plus the x87 64-bit
    integer copies (fildll/fistpll) - everything a CPU-dispatched build runs
    that a C build does not.

Exit status 0 only when every import exists on XP SP3, no instruction needs
SSE2 or later outside ALLOWED_SSE2 (the CPUID-guarded feature probe of
glide3x/h5/glide3/src/cpuid.c), and each requested comparison holds.

Added 2026-12-16 for the asm triangle-setup Glide (glide3x_h5_x86.dll, fork
104fa84); see vcr-kmd/evidence/perf_1216/asmglide/README.md.
"""
import argparse
import hashlib
import json
import re
import struct
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

OBJDUMP = "i686-w64-mingw32-objdump"
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
XP_TABLE_DIRS = (REPO / "scripts" / "3dfx" / "3dfxctl" / "xp_exports", HERE / "xp_exports")
# what a Glide may import (Makefile.mingw LDLIBS + the msvcrt the mingw CRT links)
ALLOWED_DLLS = {"kernel32.dll", "user32.dll", "gdi32.dll", "advapi32.dll", "ddraw.dll", "msvcrt.dll"}

# ---- instruction classes -----------------------------------------------------
_CMP = "eq lt le unord neq nlt nle ord".split()
SSE1_XMM = set("""addps addss andnps andps cmpps cmpss comiss cvtpi2ps cvtps2pi cvtsi2ss cvtsi2ssl
    cvtss2si cvttps2pi cvttss2si divps divss maxps maxss minps minss movaps movhlps movhps movlhps
    movlps movmskps movntps movss movups mulps mulss orps rcpps rcpss rsqrtps rsqrtss shufps
    sqrtps sqrtss subps subss ucomiss unpckhps unpcklps xorps""".split())
SSE1_XMM |= {f"cmp{p}ps" for p in _CMP} | {f"cmp{p}ss" for p in _CMP}
SSE1_OTHER = set("ldmxcsr stmxcsr sfence prefetchnta prefetcht0 prefetcht1 prefetcht2".split())
# SSE1's integer additions on MMX registers (AMD ships them as "MMX extensions")
MMXEXT = set("pavgb pavgw pextrw pinsrw pmaxsw pmaxub pminsw pminub pmovmskb pmulhuw psadbw "
             "pshufw maskmovq movntq".split())
AMD3DNOW = set("femms prefetch prefetchw pavgusb pf2id pfacc pfadd pfcmpeq pfcmpge pfcmpgt pfmax "
               "pfmin pfmul pfrcp pfrcpit1 pfrcpit2 pfrsqit1 pfrsqrt pfsub pfsubr pi2fd pmulhrw "
               "pf2iw pfnacc pfpnacc pi2fw pswapd".split())     # last five: 3DNow!+ (K7)
# need SSE2 or later whatever their operands (MMX-register forms included)
LATER = set("""lfence mfence clflush clflushopt clwb movnti paddq psubq pmuludq
    pshufb phaddw phaddd phaddsw phsubw phsubd phsubsw pmaddubsw pmulhrsw psignb psignw psignd
    pabsb pabsw pabsd palignr fisttp fisttps fisttpl fisttpll monitor mwait popcnt lzcnt
    crc32 crc32b crc32w crc32l movbe xgetbv xsave xrstor rdrand rdseed andn bextr blsi blsmsk
    blsr bzhi sarx shlx shrx rorx pdep pext mulx adcx adox""".split())
# CPUID-guarded probes that are SSE2 by encoding and never run on a CPU without
# SSE2: (function, mnemonic, operands). cpuid.c TEST_SSE2 = `xorpd xmm0,xmm0`,
# reached only through has_feature(_CPU_FEATURE_SSE2), which _cpuid() calls only
# when CPUID.1:EDX bit 26 (SSE2) is set - never on an Athlon XP.
ALLOWED_SSE2 = {("_check_feature", "xorpd", "%xmm0,%xmm0")}
# `tzcnt` is how objdump prints F3 0F BC, which every CPU without BMI1 runs as
# BSF (the REP prefix is ignored). gcc emits it - "rep bsf" - for __builtin_ctz
# WITHOUT -mbmi, where only a non-zero input is defined and both give the same
# answer. It is reported as its own class with the functions it sits in: the
# mingw-w64 runtime's gdtoa (strtod/printf), in every build of this toolchain.
REP_BSF_FUNCS = {"___trailz_D2A", "___d2b_D2A", "___strtodg"}


def classify(mnem, ops):
    """the instruction-set class of one AT&T objdump instruction"""
    m = mnem.lower()
    if "%ymm" in ops or "%zmm" in ops or re.search(r"%k[0-7]\b", ops) or (m.startswith("v") and "%xmm" in ops):
        return "avx"
    if m == "tzcnt":
        return "repbsf"
    if m in LATER:
        return "sse2+"
    if "%xmm" in ops:
        return "sse1" if m in SSE1_XMM else "sse2+"
    if m in SSE1_OTHER:
        return "sse1"
    if m in AMD3DNOW:
        return "3dnow"
    if "%mm" in ops:
        return "mmxext" if m in MMXEXT else "mmx"
    if m == "emms":
        return "mmx"
    if m == "cpuid":
        return "cpuid"
    if m == "pause":
        return "hint"      # F3 90: REP NOP on any CPU before the P4 - harmless
    if m.startswith("f") and m != "femms":
        return "x87"
    return "base"


_INS = re.compile(r"^\s*([0-9a-f]+):\s+(.*)$")
_FUNC = re.compile(r"^([0-9a-f]+) <(.+)>:$")
_PREFIXES = ("lock", "rep", "repz", "repe", "repnz", "repne", "data16", "addr16")


def disassemble(path):
    """[(function, address, mnemonic, operands)] for every code section"""
    out = subprocess.run([OBJDUMP, "-d", "-w", "--no-show-raw-insn", str(path)],
                         capture_output=True, text=True, check=True).stdout
    func, rows = "?", []
    for line in out.splitlines():
        f = _FUNC.match(line)
        if f:
            func = f.group(2)
            continue
        i = _INS.match(line)
        if not i:
            continue
        text = i.group(2).split("#", 1)[0].strip()
        if not text:
            continue
        if text.startswith("(bad)"):
            rows.append((func, int(i.group(1), 16), "(bad)", ""))
            continue
        parts = text.split(None, 1)
        mnem, ops = parts[0], (parts[1].strip() if len(parts) > 1 else "")
        # objdump prints a prefix as its own token: "rep stos ...", "lock cmpxchg ..."
        while mnem in _PREFIXES and ops:
            p2 = ops.split(None, 1)
            mnem, ops = p2[0], (p2[1] if len(p2) > 1 else "")
        rows.append((func, int(i.group(1), 16), mnem, ops))
    return rows


def isa_report(path):
    rows = disassemble(path)
    cls = [(f, a, m, o, classify(m, o)) for f, a, m, o in rows]
    counts = Counter(c for *_, c in cls)
    mnems = Counter(m for _, _, m, _, c in cls if c in ("3dnow", "mmx", "mmxext", "cpuid"))
    later = [(f, a, m, o) for f, a, m, o, c in cls if c in ("sse2+", "avx")]
    unexpected = [r for r in later if (r[0], r[2], r[3]) not in ALLOWED_SSE2]
    repbsf = [(f, a) for f, a, m, o, c in cls if c == "repbsf"]
    fmt = lambda r: f"{r[0]} {r[1]:#x} {r[2]} {r[3]}".strip()
    return {"instructions": len(rows), "classes": dict(counts), "mnemonics": dict(mnems),
            "sse2_or_later": [fmt(r) for r in later],
            "sse2_unexpected": [fmt(r) for r in unexpected],
            "rep_bsf_functions": sorted({f for f, _ in repbsf}),
            "rep_bsf_outside_runtime": sorted({f for f, _ in repbsf} - REP_BSF_FUNCS),
            "undecodable": sum(1 for r in rows if r[2] == "(bad)")}


def functions_with(path, mnemonics):
    """{function: Counter(mnemonic)} for the given mnemonics"""
    out = {}
    for f, _, m, _ in disassemble(path):
        if m in mnemonics:
            out.setdefault(f, Counter())[m] += 1
    return out


def proc_of(label):
    """the routine an objdump label belongs to, undecorated: nasm's local labels
    (`_grDrawTriangles_3DNow@12.clip_noderef`), gcc's clones (`.isra.0`), the
    stdcall suffix and the leading underscores are folded away, so
    `__trisetup_3DNow_win_cull_valid@12` and `_trisetup_3DNow_win_cull_valid@12.__cullFail`
    are both `trisetup_3DNow_win_cull_valid`"""
    return label.split(".", 1)[0].split("@", 1)[0].lstrip("_")


# the instruction classes that only a CPU-specialised routine uses here: the C
# code is compiled -march=pentium3 -mfpmath=sse, so SSE1 and x87 are everywhere
CPU_EXT_CLASSES = ("mmx", "mmxext", "3dnow")
# x87 64-bit integer loads/stores: glfb.c's FPU_SRCLINE/FPU_DSTLINE copy the
# LFB with them when MMX is off; gcc also uses them for 64-bit integers
X87_COPY = ("fildll", "fistpll")


def cpu_paths(path):
    """{routine: Counter(class)} of every routine using MMX, MMX-ext or 3DNow!
    (+ 'x87-copy' for fildll/fistpll in those or any routine)"""
    out = {}
    for f, _, m, o in disassemble(path):
        c = classify(m, o)
        if c in CPU_EXT_CLASSES:
            out.setdefault(proc_of(f), Counter())[c] += 1
        elif m in X87_COPY:
            out.setdefault(proc_of(f), Counter())["x87-copy"] += 1
    return out


# ---- PE tables -----------------------------------------------------------------
def _pe(path):
    import pefile
    return pefile.PE(str(path))


def section_names(pe):
    """the real section names: a long name is "/<offset>" into the COFF string table"""
    fh = pe.FILE_HEADER
    strtab = fh.PointerToSymbolTable + fh.NumberOfSymbols * 18
    data = pe.__data__
    names = []
    for s in pe.sections:
        n = s.Name.rstrip(b"\0").decode(errors="replace")
        if n.startswith("/") and n[1:].isdigit() and fh.PointerToSymbolTable:
            o = strtab + int(n[1:])
            end = data.find(b"\0", o)
            n = bytes(data[o:end]).decode(errors="replace")
        names.append(n)
    return names


def xp_table(dll):
    for d in XP_TABLE_DIRS:
        f = d / (dll.lower() + ".txt")
        if f.exists():
            return {ln.strip() for ln in f.read_text().splitlines() if ln.strip() and not ln.startswith("#")}
    return None


def imports_of(pe):
    out = {}
    for imp in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
        out.setdefault(imp.dll.decode().lower(), []).extend(
            (s.name.decode() if s.name else f"#{s.ordinal}") for s in imp.imports)
    return {k: sorted(v) for k, v in out.items()}


def exports_of(pe):
    """{name: ordinal}"""
    d = getattr(pe, "DIRECTORY_ENTRY_EXPORT", None)
    return {s.name.decode(): s.ordinal for s in d.symbols if s.name} if d else {}


def xp_problems(imports):
    probs = []
    for dll, names in sorted(imports.items()):
        if dll not in ALLOWED_DLLS:
            probs.append(f"imports from {dll} (allowed: {sorted(ALLOWED_DLLS)})")
            continue
        table = xp_table(dll)
        if table is None:
            probs.append(f"no XP SP3 export table for {dll}")
            continue
        for n in names:
            if n.startswith("#"):
                probs.append(f"{dll}: import by ordinal {n}")
            elif n not in table:
                probs.append(f"{dll}!{n} does not exist on XP SP3")
    return probs


def identity(path):
    pe = _pe(path)
    data = Path(path).read_bytes()
    secs = [{"name": n, "vsize": s.Misc_VirtualSize, "raw": s.SizeOfRawData, "rva": s.VirtualAddress,
             "flags": f"{s.Characteristics:#010x}"} for n, s in zip(section_names(pe), pe.sections)]
    return pe, {"md5": hashlib.md5(data).hexdigest(), "size": len(data),
                "image_base": f"{pe.OPTIONAL_HEADER.ImageBase:#010x}",
                "link_time_utc": time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(pe.FILE_HEADER.TimeDateStamp)),
                "checksum": f"{pe.OPTIONAL_HEADER.CheckSum:#010x}",
                "subsystem_version": f"{pe.OPTIONAL_HEADER.MajorSubsystemVersion}.{pe.OPTIONAL_HEADER.MinorSubsystemVersion}",
                "sections": secs}


# header fields that legitimately differ between two links of the same objects
_LINK_FIELDS = {"TimeDateStamp", "CheckSum", "ImageBase"}


def same_code(ref_path, path):
    """relocate PATH to REF's image base and compare everything; returns a dict"""
    ref, new = _pe(ref_path), _pe(path)
    res = {"header_fields_differ": [], "sections": {}, "loaded_sections_differ": {},
           "debug_bytes_differ": 0, "debug_bytes_not_base_delta": 0}
    for hdr in ("FILE_HEADER", "OPTIONAL_HEADER"):
        a, b = getattr(ref, hdr).dump_dict(), getattr(new, hdr).dump_dict()
        for k in a:
            if k not in _LINK_FIELDS and k != "Structure" and a[k].get("Value") != b.get(k, {}).get("Value"):
                res["header_fields_differ"].append(f"{hdr}.{k}")
    da = [(d.VirtualAddress, d.Size) for d in ref.OPTIONAL_HEADER.DATA_DIRECTORY]
    db = [(d.VirtualAddress, d.Size) for d in new.OPTIONAL_HEADER.DATA_DIRECTORY]
    if da != db:
        res["header_fields_differ"].append("DATA_DIRECTORY")
    delta = (ref.OPTIONAL_HEADER.ImageBase - new.OPTIONAL_HEADER.ImageBase) & 0xFFFFFFFF
    rnames, nnames = section_names(ref), section_names(new)
    if [(n, s.VirtualAddress, s.SizeOfRawData) for n, s in zip(rnames, ref.sections)] != \
       [(n, s.VirtualAddress, s.SizeOfRawData) for n, s in zip(nnames, new.sections)]:
        res["layout"] = "different section layout - not two links of the same objects"
        return res
    raw_new = bytes(new.__data__)        # DWARF is not relocated: compare it unrelocated
    if delta:
        new.relocate_image(ref.OPTIONAL_HEADER.ImageBase)
    ets = ref.DIRECTORY_ENTRY_EXPORT.struct.get_field_absolute_offset("TimeDateStamp") \
        if hasattr(ref, "DIRECTORY_ENTRY_EXPORT") else -1
    for name, rs, ns in zip(rnames, ref.sections, new.sections):
        if not rs.SizeOfRawData:
            res["sections"][name] = 0
            continue
        a = bytes(ref.__data__[rs.PointerToRawData:rs.PointerToRawData + rs.SizeOfRawData])
        if name.startswith(".debug"):
            b = raw_new[ns.PointerToRawData:ns.PointerToRawData + ns.SizeOfRawData]
        else:
            b = new.get_data(ns.VirtualAddress, ns.SizeOfRawData)
        diff = [i for i in range(len(a)) if a[i] != b[i]
                and not (0 <= ets - rs.PointerToRawData <= i < ets - rs.PointerToRawData + 4)]
        res["sections"][name] = len(diff)
        if name.startswith(".debug"):
            res["debug_bytes_differ"] += len(diff)
            word = lambda buf, o: struct.unpack_from("<I", buf, o)[0] if 0 <= o <= len(buf) - 4 else None
            for i in diff:
                if not any(word(a, o) is not None and (word(b, o) + delta) & 0xFFFFFFFF == word(a, o)
                           for o in range(i - 3, i + 1)):
                    res["debug_bytes_not_base_delta"] += 1
        elif diff:
            res["loaded_sections_differ"][name] = len(diff)
    res["image_base_delta"] = f"{delta:#010x}"
    return res


def check(paths, same_code_ref=None, same_exports_ref=None):
    report, ok = {}, True
    for p in paths:
        pe, ident = identity(p)
        imps, exps = imports_of(pe), exports_of(pe)
        isa = isa_report(p)
        r = {"path": str(p), **ident, "imports": imps, "exports": len(exps),
             "xp_problems": xp_problems(imps), "isa": isa}
        ok &= not r["xp_problems"] and not isa["sse2_unexpected"] and not isa["rep_bsf_outside_runtime"]
        for ref, kind in ((same_code_ref, "same_code"), (same_exports_ref, "same_exports")):
            if ref is None:
                continue
            rpe = _pe(ref)
            rexp, rimp = exports_of(rpe), imports_of(rpe)
            flat = lambda d: {f"{k}!{n}" for k, v in d.items() for n in v}
            v = {"ref": str(ref), "ref_md5": hashlib.md5(Path(ref).read_bytes()).hexdigest(),
                 "exports_only_here": sorted(set(exps) - set(rexp)),
                 "exports_only_in_ref": sorted(set(rexp) - set(exps)),
                 "ordinals_differ": sorted(n for n in set(exps) & set(rexp) if exps[n] != rexp[n]),
                 "imports_only_here": sorted(flat(imps) - flat(rimp)),
                 "imports_only_in_ref": sorted(flat(rimp) - flat(imps))}
            ok &= not (v["exports_only_here"] or v["exports_only_in_ref"] or v["ordinals_differ"])
            if kind == "same_code":
                v.update(same_code(ref, p))
                ok &= not (v["imports_only_here"] or v["imports_only_in_ref"] or v.get("layout")
                           or v["header_fields_differ"] or v["loaded_sections_differ"]
                           or v["debug_bytes_not_base_delta"])
            r[kind] = v
        report[str(p)] = r
    return report, ok


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("dll", nargs="+")
    ap.add_argument("--same-code", metavar="REF", help="prove a link of the same objects as REF")
    ap.add_argument("--same-exports", metavar="REF", help="export names and ordinals equal to REF's")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--cpu-paths", action="store_true",
                    help="only list the routines that use MMX, MMX-ext or 3DNow! (+ x87 64-bit copies)")
    a = ap.parse_args(argv)
    if a.cpu_paths:
        for p in a.dll:
            paths = cpu_paths(Path(p))
            print(f"DLL {p} (md5 {hashlib.md5(Path(p).read_bytes()).hexdigest()}): "
                  f"{sum(1 for c in paths.values() if set(c) & set(CPU_EXT_CLASSES))} routine(s) "
                  "with MMX/MMX-ext/3DNow!")
            for r, c in sorted(paths.items()):
                print(f"    {r:<40} " + ", ".join(f"{k} {v}" for k, v in sorted(c.items())))
        return 0
    report, ok = check([Path(p) for p in a.dll], Path(a.same_code) if a.same_code else None,
                       Path(a.same_exports) if a.same_exports else None)
    if a.json:
        print(json.dumps(report, indent=1))
        return 0 if ok else 1
    for r in report.values():
        print(f"DLL {r['path']}\n    md5 {r['md5']}  {r['size']} B  base {r['image_base']}  "
              f"linked {r['link_time_utc']} UTC  checksum {r['checksum']}  subsystem {r['subsystem_version']}")
        print("    sections: " + ", ".join(f"{s['name']} {s['vsize']:#x}" for s in r["sections"]))
        print(f"    exports {r['exports']}; imports " + ", ".join(f"{k} {len(n)}" for k, n in r["imports"].items()))
        print("    XP SP3 imports: " + ("all present" if not r["xp_problems"] else "; ".join(r["xp_problems"])))
        i = r["isa"]
        print(f"    instructions {i['instructions']}: " + ", ".join(f"{k} {v}" for k, v in sorted(i["classes"].items())))
        if i["mnemonics"]:
            print("    3DNow!/MMX/cpuid: " + ", ".join(f"{k} {v}" for k, v in sorted(i["mnemonics"].items())))
        print(f"    SSE2-or-later: {len(i['sse2_or_later'])} ({len(i['sse2_unexpected'])} outside the CPUID probe)")
        for h in i["sse2_or_later"][:20]:
            print(f"        {h}")
        print(f"    rep bsf (objdump 'tzcnt') in: {', '.join(i['rep_bsf_functions']) or 'none'}")
        for kind in ("same_code", "same_exports"):
            if kind not in r:
                continue
            v = r[kind]
            print(f"    {kind} vs {v['ref']} ({v['ref_md5']}):")
            for k in ("exports_only_here", "exports_only_in_ref", "ordinals_differ", "imports_only_here",
                      "imports_only_in_ref"):
                print(f"        {k}: {v[k] if v[k] else 'none'}")
            if kind == "same_code":
                if v.get("layout"):
                    print(f"        {v['layout']}")
                else:
                    print(f"        image-base delta {v['image_base_delta']}; header fields differing beyond "
                          f"link time/checksum/base: {v['header_fields_differ'] or 'none'}")
                    print("        rebased, differing bytes per section: " +
                          ", ".join(f"{k} {n}" for k, n in v["sections"].items()))
                    print(f"        DWARF bytes differing {v['debug_bytes_differ']}, not explained by the "
                          f"base delta {v['debug_bytes_not_base_delta']}")
    print("RESULT:", "OK" if ok else "PROBLEMS")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
