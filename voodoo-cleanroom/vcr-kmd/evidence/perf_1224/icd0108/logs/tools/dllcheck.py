#!/usr/bin/env python3
"""dllcheck.py DLL [BASE ...]: the checks the ICD's builds carry (the helpers are test_icd_nv10_source.py's:
_imports, _exports, _disasm, _sse2, copied here so a scratch run needs no test import).
For DLL: md5, size, the voodoo-cleanroom tags it holds, imports per DLL, exports, functions, instructions,
the functions holding an SSE2 instruction, and every fldcw / ldmxcsr per function.
For each BASE: imports and exports equal?, functions only in one, and function by function (mnemonics, the
addresses aside) every function that differs, with its instruction counts and the fldcw/ldmxcsr counts."""
import collections, hashlib, re, subprocess, sys
OBJ = "i686-w64-mingw32-objdump"
PD_SD = re.compile(r"^(?:add|sub|mul|div|sqrt|max|min|and|andn|or|xor|cmp\w*|u?comi|shuf|"
                   r"unpck[hl]|mov[auhl]?|movmsk|movnt)(?:pd|sd)$")
CVT2 = re.compile(r"^cvtt?(?:dq2pd|dq2ps|pd2dq|pd2pi|pd2ps|pi2pd|ps2dq|ps2pd|sd2si|sd2ss|si2sd|"
                  r"ss2sd)[lq]?$")
SSE2_ALWAYS = {"movdqa", "movdqu", "movq2dq", "movdq2q", "pshufd", "pshufhw", "pshuflw",
               "punpckhqdq", "punpcklqdq", "pslldq", "psrldq", "paddq", "psubq", "pmuludq",
               "clflush", "lfence", "mfence", "movnti", "maskmovdqu", "movntdq", "movntpd",
               "pause"}
def sse2(mn, ops):
    if mn in SSE2_ALWAYS or CVT2.match(mn):
        return True
    xmm = "%xmm" in ops
    if xmm and PD_SD.match(mn):
        return True
    if xmm and mn.startswith("p") and not mn.startswith("prefetch"):
        return True
    return xmm and mn in ("movd", "movq")
def disasm(path):
    out = subprocess.run([OBJ, "-d", "--no-show-raw-insn", path], capture_output=True, text=True, check=True).stdout
    funcs, cur = {}, None
    for ln in out.splitlines():
        mm = re.match(r"^([0-9a-f]+) <([^>]+)>:$", ln)
        if mm:
            cur = funcs.setdefault(mm.group(2), []); continue
        mm = re.match(r"^\s*([0-9a-f]+):\s+(\S+)\s*(.*)$", ln)
        if mm and cur is not None:
            mn, ops = mm.group(2), mm.group(3)
            if mn in ("rep", "repz", "repnz", "lock", "data16") and ops:
                mn, _, ops = ops.partition(" ")
            cur.append((int(mm.group(1), 16), mn, ops.strip()))
    return funcs
def imports(path):
    out = subprocess.run([OBJ, "-p", path], capture_output=True, text=True, check=True).stdout
    dll, res = None, set()
    for ln in out.splitlines():
        mm = re.match(r"\s*DLL Name:\s*(\S+)", ln)
        if mm:
            dll = mm.group(1).lower(); continue
        if dll is None:
            continue
        mm = re.match(r"\s+[0-9a-f]{8}\s+(?:<none>|\d+)\s+[0-9a-f]+\s+(\S+)\s*$", ln)
        if mm:
            res.add((dll, mm.group(1)))
        elif re.match(r"\S", ln):
            dll = None
    return res
def exports(path):
    out = subprocess.run([OBJ, "-p", path], capture_output=True, text=True, check=True).stdout
    names, on = set(), False
    for ln in out.splitlines():
        if ln.startswith("[Ordinal/Name Pointer] Table"):
            on = True; continue
        if on:
            mm = re.match(r"\s+\[\s*\d+\] \+base\[\s*\d+\]\s+[0-9a-f]+\s+(\S+)\s*$", ln)
            if mm:
                names.add(mm.group(1))
            elif not ln.strip():
                on = False
    return names
def norm_ops(ops):
    # addresses aside: hex constants and symbol+offset targets differ when anything moved
    ops = re.sub(r"0x[0-9a-f]+", "X", ops)
    ops = re.sub(r"\b[0-9a-f]{6,8}\b", "X", ops)
    ops = re.sub(r"<[^>]*>", "<>", ops)
    return ops
def fpctl(v):
    return sum(1 for i in v if i[1] in ("fldcw", "ldmxcsr"))
def main(dll, *bases):
    data = open(dll, "rb").read()
    print(f"DLL {dll}\n  md5 {hashlib.md5(data).hexdigest()} size {len(data)}")
    tags = sorted(set(re.findall(rb"\[voodoo-cleanroom [0-9A-Za-z.\-]+\]", data)))
    print("  tags:", [t.decode() for t in tags])
    im = imports(dll); ex = exports(dll)
    print("  imports:", len(im), dict(sorted(collections.Counter(d for d, _ in im).items())), " exports:", len(ex))
    f = disasm(dll)
    n = sum(len(v) for v in f.values())
    bad = sorted({k for k, v in f.items() for i in v if sse2(i[1], i[2])})
    print(f"  functions {len(f)} instructions {n} SSE2 functions: {bad}")
    fp = {k: fpctl(v) for k, v in f.items() if fpctl(v)}
    print(f"  fldcw/ldmxcsr: {sum(fp.values())} in {len(fp)} function(s): {dict(sorted(fp.items()))}")
    for b in bases:
        bd = open(b, "rb").read()
        print(f"BASE {b}\n  md5 {hashlib.md5(bd).hexdigest()} size {len(bd)}")
        bi, be = imports(b), exports(b)
        print(f"  imports equal: {im == bi} (only here {sorted(im - bi)}, only base {sorted(bi - im)})")
        print(f"  exports equal: {ex == be} ({len(ex)} vs {len(be)}; only here {sorted(ex - be)[:20]}, only base {sorted(be - ex)[:20]})")
        g = disasm(b)
        print(f"  base functions {len(g)} instructions {sum(len(v) for v in g.values())}")
        print(f"  functions only here: {sorted(set(f) - set(g))}")
        print(f"  functions only in base: {sorted(set(g) - set(f))}")
        diff = []
        for k in sorted(set(f) & set(g)):
            a = [(i[1], norm_ops(i[2])) for i in f[k]]
            c = [(i[1], norm_ops(i[2])) for i in g[k]]
            if a != c:
                diff.append(k)
        print(f"  functions that differ (mnemonics and operands, addresses aside): {len(diff)}")
        for k in diff:
            print(f"    {k}: {len(g[k])} -> {len(f[k])} instructions; fldcw/ldmxcsr {fpctl(g[k])} -> {fpctl(f[k])}")
        newfp = {k: (fpctl(g.get(k, [])), fpctl(f[k])) for k in f if fpctl(f[k]) > fpctl(g.get(k, []))}
        print(f"  functions with MORE fldcw/ldmxcsr than in the base: {newfp}")
if __name__ == "__main__":
    main(*sys.argv[1:])
