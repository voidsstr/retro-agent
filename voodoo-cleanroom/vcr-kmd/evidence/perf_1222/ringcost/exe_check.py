#!/usr/bin/env python3
"""exe_check.py - will this ringcost.exe load on .124's XP SP3, and run on its Athlon XP?

    exe_check.py EXE [--disasm FILE]

  - PE32, i386, a console program;
  - it imports only from KERNEL32.dll and msvcrt.dll, and every name it imports is in the real XP SP3
    export table of that DLL (scripts/3dfx/3dfxctl/xp_exports/, extracted from the I386 CABs);
  - no SSE2 or SSE instruction anywhere (no %xmm register, no SSE2-only mnemonic): the Athlon XP has
    no SSE2, and ringcost has no use for SSE;
  - MMX, 3DNow! and PREFETCHW instructions only in the functions that run them behind a CPUID bit
    (GATED below) - an instruction the CPU lacks is #UD, and ringcost would die before its end line.
    The CRT's P6 instructions (cmov, fcomi) are allowed: the Athlon XP has them (CPUID cmov, in .124's
    fleet record).

The disassembly comes from i686-w64-mingw32-objdump -d, or from --disasm (the tests feed a fixture).
Exit 0 = every check holds; 1 = one does not (printed); 2 = the file cannot be read.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

import pefile

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
XP_EXPORTS = REPO / "scripts" / "3dfx" / "3dfxctl" / "xp_exports"
ALLOWED_DLLS = {"kernel32.dll", "msvcrt.dll"}
GATED = {"_cp_movq", "_mmx_done", "_wr_mov_pfw", "_write_frame"}
SSE2_ONLY = {"movdqa", "movdqu", "movapd", "movupd", "paddq", "psubq", "pmuludq", "pshufd", "pshufhw",
             "pshuflw", "punpcklqdq", "punpckhqdq", "movq2dq", "movdq2q", "lfence", "mfence", "clflush",
             "maskmovdqu", "movntdq", "movntpd", "movnti", "cvtsd2si", "cvttsd2si", "addsd", "mulsd",
             "divsd", "subsd", "sqrtsd", "comisd", "ucomisd"}
SSE1_ONLY = {"movaps", "movups", "movss", "addss", "mulss", "divss", "subss", "sqrtss", "comiss", "ucomiss",
             "cvtss2si", "cvttss2si", "ldmxcsr", "stmxcsr", "shufps", "xorps", "andps", "orps", "movhlps",
             "movlhps", "movntps", "sfence", "prefetchnta", "prefetcht0", "prefetcht1", "prefetcht2",
             "maskmovq", "movntq", "pavgb", "pavgw", "pextrw", "pinsrw", "pmaxsw", "pmaxub", "pminsw",
             "pminub", "pmovmskb", "pmulhuw", "psadbw", "pshufw"}
MMX_3DNOW = re.compile(r"^(femms|emms|prefetchw|prefetch|pf\w+|pi2f\w|pavgusb|pmulhrw|movq|movd|p\w+)$")


def xp_names(dll):
    f = XP_EXPORTS / (dll.lower() + ".txt")
    if not f.exists():
        return None
    return {ln.strip() for ln in f.read_text().splitlines() if ln.strip() and not ln.startswith("#")}


def check_pe(path):
    problems = []
    pe = pefile.PE(str(path))
    if pe.FILE_HEADER.Machine != 0x14C:
        problems.append(f"machine 0x{pe.FILE_HEADER.Machine:x}, not i386")
    if pe.OPTIONAL_HEADER.Magic != 0x10B:
        problems.append("not PE32")
    if pe.OPTIONAL_HEADER.Subsystem != 3:
        problems.append(f"subsystem {pe.OPTIONAL_HEADER.Subsystem}, not a console program (3)")
    if (pe.OPTIONAL_HEADER.MajorSubsystemVersion, pe.OPTIONAL_HEADER.MinorSubsystemVersion) > (5, 1):
        problems.append("its subsystem version is newer than XP's 5.1: XP's loader refuses it")
    n = 0
    for e in getattr(pe, "DIRECTORY_ENTRY_IMPORT", []):
        dll = e.dll.decode().lower()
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
    return problems, n


def check_disasm(text):
    """objdump -d output -> (problems, {function: count of gated instructions})"""
    problems, gated = [], {}
    fn = "?"
    for ln in text.splitlines():
        m = re.match(r"^[0-9a-f]+ <([^>]+)>:$", ln)
        if m:
            fn = m.group(1)
            continue
        parts = ln.split("\t")
        if len(parts) < 2 or not re.match(r"^\s*[0-9a-f]+:$", parts[0]):
            continue
        insn = parts[-1].strip()
        if not insn or insn.startswith("("):
            continue
        mn = insn.split()[0]
        ops = insn[len(mn):]
        if "%xmm" in ops or mn in SSE2_ONLY:
            problems.append(f"{fn}: an SSE2 instruction: {insn}")
        elif mn in SSE1_ONLY:
            problems.append(f"{fn}: an SSE instruction: {insn}")
        elif "%mm" in ops or mn in ("femms", "emms", "prefetchw", "prefetch") or (
                mn.startswith("pf") and MMX_3DNOW.match(mn)):
            gated[fn] = gated.get(fn, 0) + 1
            if fn not in GATED:
                problems.append(f"{fn}: an MMX/3DNow!/PREFETCHW instruction outside the CPUID-gated functions: {insn}")
    for f in ("_cp_movq", "_mmx_done", "_wr_mov_pfw", "_write_frame"):
        if f not in gated:
            problems.append(f"{f} has no gated instruction: is the binary the one ringcost.c describes?")
    return problems, gated


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("exe")
    ap.add_argument("--disasm")
    a = ap.parse_args(argv)
    try:
        pe_problems, nimp = check_pe(a.exe)
        if a.disasm:
            text = Path(a.disasm).read_text()
        else:
            text = subprocess.run(["i686-w64-mingw32-objdump", "-d", "--no-show-raw-insn", a.exe],
                                  capture_output=True, text=True, check=True).stdout
    except (OSError, pefile.PEFormatError, subprocess.CalledProcessError) as e:
        print(f"!!! {a.exe}: cannot be read ({e})")
        return 2
    d_problems, gated = check_disasm(text)
    for p in pe_problems + d_problems:
        print(f"!!! {p}")
    print(f"{a.exe}: {nimp} imports from {', '.join(sorted(ALLOWED_DLLS))} checked against XP SP3; "
          f"gated instructions: {', '.join(f'{k} {v}' for k, v in sorted(gated.items()))}; "
          f"{'PASS' if not (pe_problems or d_problems) else 'FAIL'}")
    return 1 if pe_problems or d_problems else 0


if __name__ == "__main__":
    sys.exit(main())
