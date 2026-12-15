#!/usr/bin/env python3
"""pe_compare.py REF.dll NEW.dll - compare the import and export tables of two
i686 PE DLLs (objdump -p), and count SSE2/SSE3+ instructions in NEW (objdump -d).

Exit 0 only if imports and exports are identical (names and DLLs, order-free)
and NEW has 0 instructions that need SSE2 or later. Prints both tables' sizes
and every difference.
"""
import re, subprocess, sys

OBJDUMP = "i686-w64-mingw32-objdump"

def tables(path):
    out = subprocess.run([OBJDUMP, "-p", path], capture_output=True, text=True, check=True).stdout
    imports, exports = set(), set()
    dll = None
    in_imp = in_exp = False
    for line in out.splitlines():
        if "The Import Tables" in line:
            in_imp, in_exp = True, False; continue
        if "The Export Tables" in line:
            in_imp, in_exp = False, True; continue
        if in_imp:
            m = re.match(r"\s*DLL Name: (\S+)", line)
            if m:
                dll = m.group(1).lower(); continue
            m = re.match(r"\s*[0-9a-f]{8}\s+<none>\s+[0-9a-f]{4}\s+(\S+)", line)
            if m and dll:
                imports.add((dll, m.group(1)))
        if in_exp:
            m = re.match(r"\s*\[\s*\d+\]\s+\+base\[\s*\d+\]\s+[0-9a-f]+\s+(\S+)", line)
            if m:
                exports.add(m.group(1))
    return imports, exports

# instructions that need SSE2 (or later) on a P3/Athlon XP: the SSE2 integer
# xmm forms, double-precision forms, and the SSE2-only moves/conversions/fences
SSE2 = re.compile(r"\b(" + "|".join([
    r"\w+pd", r"\w+sd(?!\w)", r"cvt\w*2pd", r"cvt\w*2sd", r"cvtsd2\w+", r"cvtpd2\w+",
    r"cvttsd2si", r"cvttpd2\w+", r"cvtdq2\w+", r"cvt\w*2dq", r"cvttps2dq",
    r"movdq[au]", r"movq2dq", r"movdq2q", r"pshufd", r"pshufhw", r"pshuflw",
    r"punpck[lh]qdq", r"pslldq", r"psrldq", r"maskmovdqu", r"movnti", r"movntdq", r"movntpd",
    r"clflush", r"lfence", r"mfence", r"pause",
    r"addsubp[sd]", r"hadd\w+", r"hsub\w+", r"movsldup", r"movshdup", r"movddup", r"lddqu",
    r"fisttp\w*"]) + r")\b")
XMM_INT = re.compile(r"\bp\w+\s+.*%xmm")   # any p* (MMX-style) op on an xmm register = SSE2

def sse2_count(path):
    out = subprocess.run([OBJDUMP, "-d", "--no-show-raw-insn", path], capture_output=True,
                         text=True, check=True).stdout
    hits = []
    for line in out.splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        ins = parts[-1].strip()
        if not ins or ins.startswith("("):
            continue
        mnem = ins.split()[0]
        # movsd/cmpsd/... as STRING ops (no operands with %xmm) are not SSE2
        if re.fullmatch(r"(movs|cmps|stos|lods|scas|ins|outs)[bwdl]?", mnem):
            continue
        if SSE2.search(mnem) and ("%xmm" in ins or mnem in ("lfence", "mfence", "pause", "clflush")
                                  or mnem.startswith(("movnti", "maskmov"))):
            hits.append(line.strip())
        elif XMM_INT.match(ins) and not mnem.startswith(("pref", "push", "pop")):
            hits.append(line.strip())
        elif mnem.startswith("fisttp"):
            hits.append(line.strip())
    return hits

def main():
    ref, new = sys.argv[1], sys.argv[2]
    ri, re_ = tables(ref)
    ni, ne = tables(new)
    ok = True
    print(f"imports: ref {len(ri)}  new {len(ni)}")
    for d, n in sorted(ni - ri): print(f"  + import {d}!{n}"); ok = False
    for d, n in sorted(ri - ni): print(f"  - import {d}!{n}"); ok = False
    print(f"exports: ref {len(re_)}  new {len(ne)}")
    for n in sorted(ne - re_): print(f"  + export {n}"); ok = False
    for n in sorted(re_ - ne): print(f"  - export {n}"); ok = False
    hits = sse2_count(new)
    print(f"SSE2+ instructions in new: {len(hits)}")
    for h in hits[:20]: print("   ", h)
    if hits: ok = False
    print("RESULT:", "OK - same imports, same exports, 0 SSE2" if ok else "DIFFERENT")
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
