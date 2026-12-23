#!/usr/bin/env python3
"""exechk.py - will cpuloop.exe / memtrim.exe load on .124's XP SP3 and run on its Athlon XP (SSE1, no SSE2)?
(cswarm step, clean-room lane, 2026-12-23; modeled on ../../perf_1222/ringcost/exe_check.py, which is
specific to ringcost's CPUID-gated functions and so is not reused as it is.)

    exechk.py EXE --expect "cpuloop v%d" [--disasm FILE]
    exechk.py --selftest            (no file, no child process: the classifier on fixture lines)

  - PE32, i386, a console program, subsystem version no newer than XP's 5.1;
  - imports only from KERNEL32.dll and msvcrt.dll, none by ordinal, and every name is in the real XP SP3
    export table of that DLL (scripts/3dfx/3dfxctl/xp_exports/, extracted from the I386 CABs). Anything
    else the tools use (psapi, advapi32's privilege calls, GetSystemTimes) is resolved at run time with
    GetProcAddress, so a missing entry point degrades instead of stopping the load;
  - its own version string is in the file (--expect), so the checked file is the one the source describes;
  - no SSE2 instruction anywhere: an SSE2-only mnemonic, or any %xmm operand on a mnemonic that is not
    SSE1. SSE1 instructions are COUNTED and allowed (the Athlon XP has SSE; the brief bans only SSE2);
    MMX, 3DNow! and PREFETCHW are refused outright (neither tool has any use for them, so one would mean
    the build is not what the source says). The P6 instructions (cmov, fcomi) are allowed.
  - nothing newer than the Athlon XP either: any AVX form (a v-prefixed SSE/AVX mnemonic, a %ymm/%zmm or
    AVX-512 %k operand), and SSE3/SSSE3/SSE4.x/SSE4a, LZCNT/POPCNT, BMI1/2, MOVBE, CRC32, ADX, AES/CLMUL,
    RDRAND/RDSEED, RDTSCP and the XSAVE family are refused. TZCNT is COUNTED and allowed: it is F3 0F BC,
    which every CPU without BMI1 runs as BSF (same answer for a non-zero input; GCC emits it for
    __builtin_ctz, whose input may not be zero), and objdump prints that encoding as tzcnt.
The disassembly comes from i686-w64-mingw32-objdump -d --no-show-raw-insn, or from --disasm.
Exit 0 = every check holds; 1 = one does not (printed); 2 = the file cannot be read.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
XP_EXPORTS = REPO / "scripts" / "3dfx" / "3dfxctl" / "xp_exports"
ALLOWED_DLLS = {"kernel32.dll", "msvcrt.dll"}
SSE2_ONLY = {"movdqa", "movdqu", "movapd", "movupd", "paddq", "psubq", "pmuludq", "pshufd", "pshufhw",
             "pshuflw", "punpcklqdq", "punpckhqdq", "movq2dq", "movdq2q", "lfence", "mfence", "clflush",
             "maskmovdqu", "movntdq", "movntpd", "movnti", "cvtsd2si", "cvttsd2si", "addsd", "mulsd",
             "divsd", "subsd", "sqrtsd", "comisd", "ucomisd", "cvtsi2sd", "cvtsi2sdl", "cvtss2sd", "cvtsd2ss",
             "cvtdq2pd", "cvtpd2dq", "cvttpd2dq", "cvtdq2ps", "cvtps2dq", "cvttps2dq", "cvtpd2ps", "cvtps2pd",
             "movsd", "andpd", "andnpd", "orpd", "xorpd", "addpd", "subpd", "mulpd", "divpd", "maxsd",
             "minsd", "maxpd", "minpd", "shufpd", "unpcklpd", "unpckhpd", "movhpd", "movlpd", "movmskpd",
             "sqrtpd"}                  # (pause is F3 90 = rep nop: it runs on every x86, so it is not here)
SSE1_ONLY = {"movaps", "movups", "movss", "addss", "mulss", "divss", "subss", "sqrtss", "comiss", "ucomiss",
             "cvtss2si", "cvttss2si", "cvtsi2ss", "cvtsi2ssl", "cvtpi2ps", "cvtps2pi", "cvttps2pi", "ldmxcsr",
             "stmxcsr", "shufps", "xorps", "andps", "andnps", "orps", "movhlps", "movlhps", "movhps", "movlps",
             "movntps", "sfence", "prefetchnta", "prefetcht0", "prefetcht1", "prefetcht2", "maskmovq", "movntq",
             "pavgb", "pavgw", "pextrw", "pinsrw", "pmaxsw", "pmaxub", "pminsw", "pminub", "pmovmskb",
             "pmulhuw", "psadbw", "pshufw", "addps", "subps", "mulps", "divps", "maxps", "minps", "maxss",
             "minss", "rcpps", "rcpss", "rsqrtps", "rsqrtss", "sqrtps", "unpcklps", "unpckhps", "movmskps",
             "cmpps", "cmpss"}
# newer than the Athlon XP (K7: MMX, 3DNow!, SSE1, cmov): one of these would #UD there, or (lzcnt) run as
# a different instruction
NEWER = {"lzcnt", "popcnt", "andn", "bextr", "blsi", "blsmsk", "blsr", "bzhi", "mulx", "pdep", "pext", "rorx",
         "sarx", "shlx", "shrx", "movbe", "adcx", "adox", "rdrand", "rdseed", "rdtscp", "xgetbv", "xsetbv",
         "xsave", "xsaveopt", "xsavec", "xrstor", "fisttp", "fisttps", "fisttpl", "fisttpll", "fisttpq",
         "haddps", "hsubps", "addsubps", "haddpd", "hsubpd", "addsubpd", "movddup", "movshdup", "movsldup",
         "lddqu", "monitor", "mwait", "pshufb", "palignr", "phaddw", "phaddd", "phaddsw", "phsubw", "phsubd",
         "phsubsw", "pabsb", "pabsw", "pabsd", "pmulhrsw", "psignb", "psignw", "psignd", "pmaddubsw", "pblendw",
         "blendps", "blendpd", "blendvps", "blendvpd", "pblendvb", "roundss", "roundsd", "roundps", "roundpd",
         "pminsd", "pmaxsd", "pminud", "pmaxud", "pminsb", "pmaxsb", "pminuw", "pmaxuw", "pmulld", "pmuldq",
         "ptest", "pcmpeqq", "pcmpgtq", "insertps", "extractps", "pextrb", "pextrd", "pextrq", "pinsrb",
         "pinsrd", "pinsrq", "dpps", "dppd", "mpsadbw", "phminposuw", "packusdw", "movntdqa", "pcmpestri",
         "pcmpestrm", "pcmpistri", "pcmpistrm", "extrq", "insertq", "movntsd", "movntss", "aesenc",
         "aesenclast", "aesdec", "aesdeclast", "aesimc", "aeskeygenassist", "pclmulqdq", "cmpxchg16b",
         "clflushopt", "clwb", "prefetchwt1", "sha1rnds4", "sha1nexte", "sha1msg1", "sha1msg2", "sha256rnds2",
         "sha256msg1", "sha256msg2"}
NEWER_PREFIX = ("crc32", "pmovsx", "pmovzx")
NOT_AVX = {"verr", "verw"}                 # protected-mode checks (80286): not AVX despite the v


def xp_names(dll):
    f = XP_EXPORTS / (dll.lower() + ".txt")
    if not f.exists():
        return None
    return {ln.strip() for ln in f.read_text().splitlines() if ln.strip() and not ln.startswith("#")}


def check_pe(path):
    import pefile
    problems = []
    pe = pefile.PE(str(path))
    if pe.FILE_HEADER.Machine != 0x14C:
        problems.append(f"machine 0x{pe.FILE_HEADER.Machine:x}, not i386")
    if pe.OPTIONAL_HEADER.Magic != 0x10B:
        problems.append("not PE32")
    if pe.OPTIONAL_HEADER.Subsystem != 3:
        problems.append(f"subsystem {pe.OPTIONAL_HEADER.Subsystem}, not a console program (3)")
    ver = (pe.OPTIONAL_HEADER.MajorSubsystemVersion, pe.OPTIONAL_HEADER.MinorSubsystemVersion)
    if ver > (5, 1):
        problems.append(f"subsystem version {ver[0]}.{ver[1]} is newer than XP's 5.1: XP's loader refuses it")
    n, dlls = 0, []
    for e in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
        dll = e.dll.decode().lower()
        dlls.append(dll)
        if dll not in ALLOWED_DLLS:
            problems.append(f"imports from {dll}")
            continue
        have = xp_names(dll)
        for imp in e.imports:
            n += 1
            if imp.name is None:
                problems.append(f"{dll}: an import by ordinal")
            elif have is None:
                problems.append(f"no XP SP3 export table for {dll}")
            elif imp.name.decode() not in have:
                problems.append(f"{dll}!{imp.name.decode()} is not exported by XP SP3")
    if not dlls:
        problems.append("no import table at all: not a mingw console program")
    return problems, n, ver, sorted(set(dlls))


def classify(insn):
    """'avx' | 'newer' | 'sse2' | 'sse1' | 'mmx' | 'tzcnt' | None for one instruction text (mnemonic +
    operands). Only 'sse1' and 'tzcnt' are allowed (and counted)."""
    mn = insn.split()[0] if insn.split() else ""
    ops = insn[len(mn):]
    if mn == "movsd" and "%xmm" not in ops:            # the string move, never SSE2 (AT&T prints movsl)
        return None
    if (mn.startswith("v") and mn not in NOT_AVX) or "%ymm" in ops or "%zmm" in ops or re.search(r"%k[0-7]\b", ops):
        return "avx"
    if mn in NEWER or mn.startswith(NEWER_PREFIX):
        return "newer"
    if mn == "tzcnt":
        return "tzcnt"
    if mn in SSE2_ONLY:
        return "sse2"
    if mn in SSE1_ONLY:
        return "sse1"
    if "%xmm" in ops:
        return "sse2"
    if "%mm" in ops or mn in ("femms", "emms", "prefetchw", "prefetch") or mn.startswith("pf"):
        return "mmx"
    return None


def check_disasm(text):
    """objdump -d output -> (problems, {class: count}, instructions seen)."""
    problems, counts, n = [], {}, 0
    fn = "?"
    for ln in (text or "").splitlines():
        m = re.match(r"^[0-9a-f]+ <([^>]+)>:$", ln)
        if m:
            fn = m.group(1)
            continue
        parts = ln.split("\t")
        if len(parts) < 2 or not re.match(r"^\s*[0-9a-f]+:$", parts[0]):
            continue
        insn = parts[-1].strip()
        if not insn or insn.startswith("(") or insn.startswith("."):
            continue
        n += 1
        c = classify(insn)
        if c:
            counts[c] = counts.get(c, 0) + 1
        if c == "avx":
            problems.append(f"{fn}: an AVX instruction (the Athlon XP has none): {insn}")
        elif c == "newer":
            problems.append(f"{fn}: an instruction newer than the Athlon XP: {insn}")
        elif c == "sse2":
            problems.append(f"{fn}: an SSE2 instruction: {insn}")
        elif c == "mmx":
            problems.append(f"{fn}: an MMX/3DNow!/PREFETCHW instruction (neither tool uses one): {insn}")
    if n == 0:
        problems.append("no instruction in the disassembly")
    return problems, counts, n


def selftest():
    bad = []
    cases = [("movsd  %xmm0,(%esp)", "sse2"), ("addsd  %xmm1,%xmm0", "sse2"), ("movdqa (%eax),%xmm1", "sse2"),
             ("cvtsi2sd %eax,%xmm0", "sse2"), ("lfence", "sse2"), ("pxor   %xmm0,%xmm0", "sse2"),
             ("xorps  %xmm0,%xmm0", "sse1"), ("movups %xmm0,0x10(%esp)", "sse1"), ("prefetchnta (%eax)", "sse1"),
             ("movq   %mm0,(%eax)", "mmx"), ("emms", "mmx"), ("pfadd  %mm1,%mm0", "mmx"), ("prefetchw (%eax)", "mmx"),
             ("fmull  0x8(%esp)", None), ("fildl  (%esp)", None), ("imul   $0x19660d,%eax,%eax", None),
             ("cmovne %edx,%eax", None), ("fcomip %st(1),%st", None), ("rdtsc", None), ("movsl  %ds:(%esi),%es:(%edi)", None), ("pause", None),
             ("movsd  %ds:(%esi),%es:(%edi)", None),
             ("push   %ebp", None), ("call   *0x404040", None),
             ("vaddps %ymm0,%ymm1,%ymm2", "avx"), ("vzeroupper", "avx"), ("vmovss %xmm0,%xmm1,%xmm2", "avx"),
             ("kmovw  %k1,%eax", "avx"), ("verr   %ax", None), ("lzcnt  %eax,%edx", "newer"),
             ("popcnt %eax,%edx", "newer"), ("andn   %eax,%ebx,%ecx", "newer"), ("andnps %xmm1,%xmm0", "sse1"),
             ("movbe  (%eax),%edx", "newer"), ("crc32b %al,%edx", "newer"), ("rdtscp", "newer"),
             ("fisttpl (%esp)", "newer"), ("pshufb %xmm0,%xmm1", "newer"), ("pmovzxbw %xmm0,%xmm1", "newer"),
             ("haddps %xmm1,%xmm0", "newer"), ("tzcnt  %eax,%edx", "tzcnt"), ("bsf    %eax,%edx", None),
             ("bsr    %eax,%edx", None)]
    for insn, want in cases:
        got = classify(insn)
        if got != want:
            bad.append(f"classify({insn!r}) = {got}, want {want}")
    fixture = ("\nx.exe:     file format pei-i386\n\n\nDisassembly of section .text:\n\n00401000 <.text>:\n"
               "  401000:\tpush   %ebp\n  401001:\tmov    %esp,%ebp\n  401003:\tfmull  0x404000\n"
               "  401009:\txorps  %xmm0,%xmm0\n  40100c:\t(bad)\n  40100d:\trdtsc\n")
    p, c, n = check_disasm(fixture)
    if p or c != {"sse1": 1} or n != 5:
        bad.append(f"check_disasm(clean+sse1) = {p}, {c}, {n}")
    p, c, n = check_disasm(fixture + "  40100f:\taddsd  %xmm1,%xmm0\n  401013:\temms\n")
    if len(p) != 2 or c != {"sse1": 1, "sse2": 1, "mmx": 1}:
        bad.append(f"check_disasm(sse2+mmx) = {p}, {c}")
    p, c, n = check_disasm(fixture + "  401015:\tvzeroupper\n  401018:\tpopcnt %eax,%edx\n"
                           "  40101c:\ttzcnt  %eax,%edx\n")
    if len(p) != 2 or c != {"sse1": 1, "avx": 1, "newer": 1, "tzcnt": 1}:
        bad.append(f"check_disasm(avx+popcnt+tzcnt) = {p}, {c}")
    if check_disasm("")[0] != ["no instruction in the disassembly"]:
        bad.append("an empty disassembly must fail")
    k32 = xp_names("kernel32.dll")
    if not k32 or not {"GetSystemTimes", "CreateToolhelp32Snapshot", "Process32First", "QueryPerformanceCounter",
                       "SetProcessWorkingSetSize", "GetPriorityClass"} <= k32:
        bad.append("the XP SP3 kernel32 export table is missing or lacks the names the tools rely on")
    if k32 and "EmptyWorkingSet" in k32:
        bad.append("EmptyWorkingSet is in kernel32's XP table? (it is psapi.dll's on XP: the tools must not import it)")
    for b in bad:
        print(f"SELFTEST FAIL: {b}")
    print("SELFTEST ok: classifier (SSE2, MMX, AVX, newer than K7), disassembly walk, XP export tables" if not bad else "SELFTEST FAILED")
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("exe", nargs="?")
    ap.add_argument("--expect", help="a string the file must contain (its version line)")
    ap.add_argument("--disasm")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.exe or not a.expect:
        ap.error("EXE and --expect")
    try:
        blob = Path(a.exe).read_bytes()
        pe_problems, nimp, ver, dlls = check_pe(a.exe)
        if a.disasm:
            text = Path(a.disasm).read_text()
        else:
            text = subprocess.run(["i686-w64-mingw32-objdump", "-d", "--no-show-raw-insn", a.exe],
                                  capture_output=True, text=True, check=True).stdout
    except Exception as e:                              # noqa: BLE001 - pefile / objdump / IO
        print(f"!!! {a.exe}: cannot be read ({type(e).__name__}: {e})")
        return 2
    d_problems, counts, ninsn = check_disasm(text)
    problems = pe_problems + d_problems
    if a.expect.encode() not in blob:
        problems.append(f"its version string {a.expect!r} is not in the file")
    for p in problems:
        print(f"!!! {p}")
    print(f"{a.exe}: PE32 i386 console, subsystem {ver[0]}.{ver[1]}; {nimp} imports from {', '.join(dlls)} checked "
          f"against XP SP3; {ninsn} instructions, SSE2 {counts.get('sse2', 0)}, MMX/3DNow! {counts.get('mmx', 0)}, "
          f"AVX {counts.get('avx', 0)}, newer than K7 {counts.get('newer', 0)}, SSE1 {counts.get('sse1', 0)} and "
          f"TZCNT {counts.get('tzcnt', 0)} (allowed); {'PASS' if not problems else 'FAIL'}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
