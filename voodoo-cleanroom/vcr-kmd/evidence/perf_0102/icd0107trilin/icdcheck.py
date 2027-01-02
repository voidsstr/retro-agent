#!/usr/bin/env python3
"""icdcheck.py - perf_1223/icd0106pgo/pgocheck.py (clean-room lane, 2026-12-23) with one change
for ICD 0.1.107 (2027-01-02): --version names the build's version (default 0.1.106, pgocheck's
own), the GL_VERSION tag check wants "[voodoo-cleanroom <version><suffix>]", and "plain" must be
byte-identical to the reference only when the version IS the reference's (0.1.106): 0.1.107 plain
is new code and is compared like any other variant. Every other check is pgocheck's, against the
same reference, 0.1.106 plain 8b5f1da7. Host only.

    icdcheck.py <dll> <variant> [--version 0.1.107] [--ref <0.1.106 DLL 8b5f1da7>] [--json <file>]

variant: plain | lto | gen | audit | any other name = a profile-use build (pgo-host, pgo-124, ...)
         plain    must be byte-identical to the reference (the reproducibility check)
         lto, use the same exports (names and ordinals) and EXACTLY the reference's imports
         gen      the same exports; its imports may add only libgcov's, each one present in the
                  XP SP3 export table of its DLL (scripts/3dfx/3dfxctl/xp_exports, the I386 CAB)
         audit    as gen, for the host thread-audit build (-finstrument-functions)

Every variant: no SSE2 instruction anywhere (.124 is an Athlon XP: SSE1 only), with the gate's own
classifier (tests/python/test_icd0106_gate.py _disasm/_sse2/_imports, imported, not copied); no
instruction of any LATER extension either (athlon-xp-isa, added after the review: the gate's classifier
knows SSE2 only) - SSE3, SSSE3, SSE4.1/4.2/4a, AVX (a 'v' SIMD mnemonic or a %ymm/%zmm/%k register),
POPCNT/LZCNT, BMI1/BMI2/ADX, MOVBE, AES/PCLMUL/SHA, RDRAND/RDSEED/RDTSCP, XSAVE/TSX/CET, and the fences
and cache flushes that came with SSE2 (tzcnt is allowed: it is REP BSF, which the K7 runs as BSF, and the
reference has eight); its line also lists every mnemonic the DLL uses that the reference (the build
proven on .124) does not, for the record; the
GL_VERSION tag "[voodoo-cleanroom 0.1.106<suffix>]" exactly once; no crtfastmath (it would set
MXCSR FTZ/DAZ in the game's process); no LTO section left in the image; the PE header fields a
loader reads (machine, subsystem and OS versions, DLL characteristics, stack and heap sizes,
alignments) and the TLS directory equal to the reference's; profile instrumentation (__gcov_*)
only in gen, -finstrument-functions hooks only in audit, the swap wrapper only in gen.

Exit 0 only when every check passes. One line per check, PASS or FAIL, then the size and md5.
Run it with python3 -B (no .pyc is written into tests/ or tools/).
"""
import argparse
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
GATE_TEST = REPO / "tests/python/test_icd0106_gate.py"
DLLCHECK = REPO / "voodoo-cleanroom/tools/glide_dll_check.py"
REF_DEFAULT = REPO / "voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106/opengl32_retail_v0.1.106_8b5f1da7.dll"
REF_MD5 = "8b5f1da7c7a72098219d5c37441ffd48"
CROSS = "i686-w64-mingw32-"
SUFFIX = {"plain": "", "lto": "-lto", "gen": "-pgogen", "audit": "-thraudit"}
NEW_IMPORT_DLLS = {"kernel32.dll", "msvcrt.dll", "user32.dll", "gdi32.dll", "advapi32.dll"}
# What .124's Athlon XP (K7: i686 with CMOV/FCMOV, MMX and AMD's MMX extensions, 3DNow! and its
# extensions, SSE1) does NOT execute, past SSE2 (the gate's _sse2). AT&T mnemonics as objdump prints them;
# a trailing b/w/l/q operand-size letter is also matched. Any one of them is #UD on the box.
BEYOND_XP = {
    "SSE3": {"fisttp", "fisttps", "fisttpl", "fisttpll", "addsubps", "addsubpd", "haddps", "haddpd", "hsubps",
             "hsubpd", "movshdup", "movsldup", "movddup", "lddqu", "monitor", "mwait"},
    "SSSE3": {"pshufb", "palignr", "phaddw", "phaddd", "phaddsw", "phsubw", "phsubd", "phsubsw", "pmaddubsw",
              "pmulhrsw", "psignb", "psignw", "psignd", "pabsb", "pabsw", "pabsd"},
    "SSE4.1": {"blendps", "blendpd", "blendvps", "blendvpd", "pblendvb", "pblendw", "dpps", "dppd",
               "extractps", "insertps", "movntdqa", "mpsadbw", "packusdw", "pcmpeqq", "pextrb", "pextrd",
               "pextrq", "phminposuw", "pinsrb", "pinsrd", "pinsrq", "pmaxsb", "pmaxsd", "pmaxud", "pmaxuw",
               "pminsb", "pminsd", "pminud", "pminuw", "pmuldq", "pmulld", "ptest", "roundps", "roundpd",
               "roundss", "roundsd"},
    "SSE4.2": {"pcmpestri", "pcmpestrm", "pcmpistri", "pcmpistrm", "pcmpgtq", "crc32"},
    "SSE4a": {"extrq", "insertq", "movntsd", "movntss"},
    # not tzcnt: its encoding F3 0F BC is REP BSF, which a CPU without BMI1 runs as BSF - the same result
    # for the non-zero input __builtin_ctz requires - so gcc emits it for ctz at any -march. The reference,
    # proven on .124, has eight (mingw-w64's gdtoa: ___trailz_D2A, ___d2b_D2A, ___strtodg). lzcnt (F3 0F BD)
    # is NOT the same: as BSR it gives 31 - the answer
    "POPCNT/LZCNT": {"popcnt", "lzcnt"},
    "BMI1/BMI2/ADX": {"andn", "bextr", "blsi", "blsmsk", "blsr", "bzhi", "mulx", "pdep", "pext", "rorx",
                      "sarx", "shlx", "shrx", "adcx", "adox"},
    "MOVBE": {"movbe"},
    "RDRAND/RDSEED/RDTSCP/RDPID": {"rdrand", "rdseed", "rdtscp", "rdpid"},
    "XSAVE/TSX/CET/MPX": {"xsave", "xsaveopt", "xsavec", "xsaves", "xrstor", "xrstors", "xgetbv", "xsetbv",
                          "xbegin", "xend", "xabort", "xtest", "endbr32", "endbr64", "bnd", "notrack"},
    "SSE2 fences and cache flushes": {"clflush", "clflushopt", "clwb", "lfence", "mfence"},
    "PREFETCHWT1": {"prefetchwt1"},
}
BEYOND_XP_PREFIX = (("pmovsx", "SSE4.1"), ("pmovzx", "SSE4.1"), ("aes", "AES-NI"), ("pclmul", "PCLMULQDQ"),
                    ("sha1", "SHA"), ("sha256", "SHA"))


def beyond_athlon_xp(mn, ops):
    """the extension past SSE2 an instruction needs that .124's Athlon XP lacks, or None (AT&T, objdump's
    spelling). SSE2 itself is the gate's _sse2 (the no-sse2 check)."""
    if re.search(r"%[yz]mm\d|%k[0-7]\b", ops):
        return "AVX (a %ymm/%zmm/%k register)"
    if mn.startswith("v") and mn not in ("verr", "verw"):
        return "AVX (VEX/EVEX)"
    for ext, names in BEYOND_XP.items():
        if mn in names or (mn[-1:] in ("b", "w", "l", "q") and mn[:-1] in names):
            return ext
    for pre, ext in BEYOND_XP_PREFIX:
        if mn.startswith(pre):
            return ext
    return None


def regclass(ops):
    return "xmm" if "%xmm" in ops else "mm" if re.search(r"%mm\d", ops) else "-"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout


def exports(path):
    """[(ordinal, name)] from objdump -p's [Ordinal/Name Pointer] Table, plus the ordinal-only count"""
    out = run(CROSS + "objdump", "-p", str(path))
    sec = out.split("[Ordinal/Name Pointer] Table", 1)
    if len(sec) != 2:
        return None, None
    names = []
    for ln in sec[1].splitlines():
        m = re.match(r"\s*\[\s*\d+\]\s+\+base\[\s*(\d+)\]\s+[0-9a-f]+\s+(\S+)\s*$", ln)
        if m:
            names.append((int(m.group(1)), m.group(2)))
        elif ln.strip() and not ln.startswith("\t") and not ln.startswith(" "):
            break
    m = re.search(r"Export Address Table\s+([0-9a-f]+)", out)
    neat = int(m.group(1), 16) if m else None
    return names, neat


def pe_fields(path):
    out = run(CROSS + "objdump", "-p", str(path))
    keys = ("ImageBase", "Characteristics", "Magic", "MajorOSystemVersion", "MinorOSystemVersion",
            "MajorSubsystemVersion", "MinorSubsystemVersion", "Subsystem", "DllCharacteristics",
            "SizeOfStackReserve", "SizeOfStackCommit", "SizeOfHeapReserve", "SizeOfHeapCommit",
            "SectionAlignment", "FileAlignment", "MajorImageVersion", "MinorImageVersion")
    f = {}
    for k in keys:
        m = re.search(r"(?m)^%s\s+(\S+)" % k, out)
        f[k] = m.group(1) if m else None
    m = re.search(r"(?m)^architecture:\s*(\S+)", run(CROSS + "objdump", "-f", str(path)))
    f["architecture"] = m.group(1) if m else None
    m = re.search(r"Entry 9 [0-9a-f]+ ([0-9a-f]+) Thread Storage Directory", out)
    f["tls_directory_size"] = m.group(1) if m else "absent"
    return f


def sections(path):
    out = run(CROSS + "objdump", "-h", str(path))
    res = {}
    for ln in out.splitlines():
        m = re.match(r"\s*\d+\s+(\S+)\s+([0-9a-f]+)\s", ln)
        if m:
            res[m.group(1)] = int(m.group(2), 16)
    return res


def iat_slots(path):
    """{(dll, name): IAT slot VA} from objdump -p's import tables (the Thunk column is the IAT)"""
    out = run(CROSS + "objdump", "-p", str(path))
    base = int(re.search(r"(?m)^ImageBase\s+([0-9a-f]+)", out).group(1), 16)
    res, dll = {}, None
    for ln in out.splitlines():
        m = re.match(r"\s*DLL Name:\s*(\S+)", ln)
        if m:
            dll = m.group(1).lower()
            continue
        m = re.match(r"\s+([0-9a-f]{8})\s+(?:<none>|\d+)\s+[0-9a-f]+\s+(\S+)\s*$", ln)
        if m and dll:
            res[(dll, m.group(2))] = base + int(m.group(1), 16)
    return res


def symbols(path):
    out = subprocess.run([CROSS + "nm", str(path)], capture_output=True, text=True).stdout
    return [ln.split()[-1] for ln in out.splitlines() if ln.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dll")
    ap.add_argument("variant")
    ap.add_argument("--ref", default=str(REF_DEFAULT))
    ap.add_argument("--version", default="0.1.106")
    ap.add_argument("--json")
    a = ap.parse_args()
    dll, ref, variant = Path(a.dll), Path(a.ref), a.variant
    gate = load("icd0106_gate_helpers", GATE_TEST)
    dck = load("glide_dll_check_helpers", DLLCHECK)
    results = []

    def check(name, ok, detail=""):
        results.append({"check": name, "ok": bool(ok), "detail": detail})
        print("%s %-22s %s" % ("PASS" if ok else "FAIL", name, detail))

    if not dll.is_file():
        print("FAIL dll                    no such file: %s" % dll)
        return 1
    data = dll.read_bytes()
    md5 = hashlib.md5(data).hexdigest()
    rdata = ref.read_bytes() if ref.is_file() else b""
    rmd5 = hashlib.md5(rdata).hexdigest()
    check("reference", rmd5 == REF_MD5, "%s md5 %s" % (ref.name, rmd5))
    if rmd5 != REF_MD5:
        return 1
    if variant == "plain" and a.version == "0.1.106":
        check("byte-identical", md5 == REF_MD5, "md5 %s, reference %s" % (md5, REF_MD5))
    suffix = SUFFIX.get(variant, "-" + variant)
    want = ("[voodoo-cleanroom %s%s]" % (a.version, suffix)).encode()
    tags = re.findall(rb"\[voodoo-cleanroom [^\]]{1,40}\]", data)
    check("gl_version-tag", tags == [want], "found %s, want %s" % ([t.decode() for t in tags], want.decode()))

    ex, neat = exports(dll)
    rex, rneat = exports(ref)
    check("exports", ex == rex and neat == rneat and ex is not None,
          "%d named (EAT %s); reference %d named (EAT %s)%s" % (
              len(ex or []), neat, len(rex or []), rneat,
              "" if ex == rex else "; first difference: %s" % (next(
                  ((x, y) for x, y in zip(ex or [], rex or []) if x != y), "length"),)))

    imp, rimp = gate._imports(dll), gate._imports(ref)
    extra, missing = sorted(imp - rimp), sorted(rimp - imp)
    if variant in ("gen", "audit"):
        bad = []
        for d, n in extra:
            if d not in NEW_IMPORT_DLLS:
                bad.append("%s!%s (not an XP system DLL)" % (d, n))
            elif n not in (dck.xp_table(d) or set()):
                bad.append("%s!%s (not exported by XP SP3 %s)" % (d, n, d))
        check("imports", not missing and not bad,
              "%d imports, %d beyond the reference's %d, each in the XP SP3 table of its DLL: %s%s%s" % (
                  len(imp), len(extra), len(rimp), ", ".join("%s!%s" % x for x in extra) or "-",
                  "; MISSING %s" % missing if missing else "", "; NOT ON XP: %s" % bad if bad else ""))
    else:
        # a missing import is allowed only when the reference never uses it: no byte sequence in the
        # whole reference file equals its IAT slot's address (i386 code reaches a slot only through
        # its absolute address: call/jmp/mov [slot]). An LTO link can drop such a dead import.
        dead, live = [], []
        slots = iat_slots(ref)
        for d, n in missing:
            va = slots.get((d, n))
            if va is not None and rdata.find(va.to_bytes(4, "little")) < 0:
                dead.append("%s!%s (slot %#x unreferenced in the reference)" % (d, n, va))
            else:
                live.append("%s!%s" % (d, n))
        check("imports", not extra and not live,
              "%d imports, reference %d%s%s%s" % (len(imp), len(rimp),
                                                  "; EXTRA %s" % extra if extra else "",
                                                  "; MISSING (used by the reference) %s" % live if live else "",
                                                  "; dropped dead import(s): %s" % "; ".join(dead) if dead else ""))

    funcs = gate._disasm(dll)
    n_ins = sum(len(v) for v in funcs.values())
    sse2 = [(f, mn, ops) for f, ins in funcs.items() for _, mn, ops in ins if gate._sse2(mn, ops)]
    check("no-sse2", not sse2 and len(funcs) > 3000 and n_ins > 200000,
          "%d functions, %d instructions, %d SSE2%s" % (
              len(funcs), n_ins, len(sse2), (": " + "; ".join("%s %s %s" % s for s in sse2[:5])) if sse2 else ""))
    beyond = [(f, mn, ops, ext) for f, ins in funcs.items() for _, mn, ops in ins
              for ext in [beyond_athlon_xp(mn, ops)] if ext]
    used = {}
    for ins in funcs.values():
        for _, mn, ops in ins:
            used[(mn, regclass(ops))] = used.get((mn, regclass(ops)), 0) + 1
    ref_used = {(mn, regclass(ops)) for ins in gate._disasm(ref).values() for _, mn, ops in ins}
    new = sorted(k for k in used if k not in ref_used)
    check("athlon-xp-isa", not beyond and n_ins > 200000,
          "%d instruction(s) of an extension past SSE2 the Athlon XP lacks%s; mnemonics the reference does not"
          " use (for the record): %s" % (
              len(beyond), (": " + "; ".join("%s %s %s (%s)" % b for b in beyond[:5])) if beyond else "",
              ", ".join("%s%s x%d" % (mn, "" if rc == "-" else "(" + rc + ")", used[(mn, rc)])
                        for mn, rc in new) or "none"))

    syms = symbols(dll)
    fm = [s for s in syms if "fast_math" in s]
    check("no-crtfastmath", not fm and b"crtfastmath" not in data, "symbols %s" % (fm or "none"))
    gcov = [s for s in syms if "__gcov_" in s]
    cyg = [s for s in syms if "__cyg_profile_func" in s]
    wrap = [s for s in syms if "__wrap_grBufferSwap" in s]
    if variant == "gen":
        check("instrumentation", bool(gcov) and not cyg and any("___gcov_dump" == s for s in syms)
              and any("___gcov_reset" == s for s in syms) and wrap == ["___wrap_grBufferSwap@4"],
              "%d __gcov_ symbols, swap wrapper %s, no -finstrument-functions hook" % (len(gcov), wrap))
    elif variant == "audit":
        check("instrumentation", bool(cyg) and not gcov and not wrap,
              "-finstrument-functions hooks %s, no __gcov_, no swap wrapper" % cyg)
    else:
        check("instrumentation", not gcov and not cyg and not wrap,
              "no __gcov_, no __cyg_profile_func, no swap wrapper (found %d/%d/%d)" % (len(gcov), len(cyg), len(wrap)))

    secs, rsecs = sections(dll), sections(ref)
    lto = [s for s in secs if s.startswith(".gnu.lto") or s.startswith(".gnu.debuglto")]
    check("no-lto-sections", not lto, "sections: %s" % " ".join(sorted(secs)))
    pf, rpf = pe_fields(dll), pe_fields(ref)
    diff = {k: (pf[k], rpf[k]) for k in rpf if pf.get(k) != rpf[k]}
    tls_ok = secs.get(".tls") == rsecs.get(".tls")
    check("pe-fields", not diff and tls_ok,
          "%s; .tls %s (reference %s)" % ("equal to the reference" if not diff else "DIFFER %s" % diff,
                                           secs.get(".tls"), rsecs.get(".tls")))
    ok = all(r["ok"] for r in results)
    print("size %d bytes, md5 %s, %s" % (len(data), md5, "ALL PASS" if ok else "FAILED"))
    if a.json:
        Path(a.json).write_text(json.dumps({"dll": str(dll), "variant": variant, "md5": md5,
                                            "size": len(data), "ok": ok, "checks": results,
                                            "new_imports": ["%s!%s" % x for x in extra]}, indent=1) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
