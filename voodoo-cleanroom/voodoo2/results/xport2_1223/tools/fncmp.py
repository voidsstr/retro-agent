#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""fncmp.py A.full B.full [fn...] - compare two unstripped PE DLLs function by function.
Every address inside the image (call/jump targets, data references, immediates) is replaced
by the symbol it names, a string literal by its text, anything else by <symbol+offset> from
that DLL's own symbol table; instruction addresses and alignment padding are dropped, a branch inside a function names
the instruction it lands on,
so the same code at a different place compares equal. Prints the functions (and data
symbols) only in one, and the functions whose normalised code differs."""
import bisect, re, subprocess, sys
import pefile
PAD = re.compile(r"^(nop[lw]?\b.*|xchgw?\s+%ax,%ax|lea[lw]?\s+(%cs:)?0x0\(.*|int3|data16.*|cs nop.*|\(bad\))$")
OBJDUMP, NM = "i686-w64-mingw32-objdump", "i686-w64-mingw32-nm"

def syms(p):
    out = subprocess.run([NM, "-n", p], capture_output=True, text=True, check=True).stdout
    s = []
    for ln in out.splitlines():
        f = ln.split()
        if len(f) == 3:
            s.append((int(f[0], 16), f[1], f[2]))
    return s

def image_range(p):
    out = subprocess.run([OBJDUMP, "-h", "-p", p], capture_output=True, text=True, check=True).stdout
    base = int(re.search(r"ImageBase\s+([0-9a-f]+)", out).group(1), 16)
    size = int(re.search(r"SizeOfImage\s+([0-9a-f]+)", out).group(1), 16)
    return base, base + size

def load(p):
    s = syms(p)
    lo, hi = image_range(p)
    keys = [a for a, _t, _n in s]
    pe = pefile.PE(p, fast_load=True)
    exact = {a: n for a, _t, n in s if not n.startswith(".")}
    def string_at(addr):
        # a NUL-terminated printable string in a data section: compare it by content, since
        # anonymous literals move whenever another object's literals do
        rva = addr - pe.OPTIONAL_HEADER.ImageBase
        sec = pe.get_section_by_rva(rva)
        if sec is None or sec.Characteristics & 0x20000000:   # executable: not data
            return None
        raw = pe.get_data(rva, 200)
        end = raw.find(b"\0")
        if end < 2 or any(c < 0x20 or c > 0x7e for c in raw[:end] if c not in (9, 10, 13)):
            return None
        return '"%s"' % raw[:end].decode("ascii").replace("\n", "\\n")
    def name(addr):
        if addr in exact:
            return "<%s>" % exact[addr]
        st = string_at(addr)
        if st is not None:
            return st
        i = bisect.bisect_right(keys, addr) - 1
        if i < 0:
            return "0x%x" % addr
        a, _t, n = s[i]
        return "<%s+0x%x>" % (n, addr - a) if addr != a else "<%s>" % n
    dis = subprocess.run([OBJDUMP, "-d", "--no-show-raw-insn", "-M", "suffix", p],
                         capture_output=True, text=True, check=True).stdout
    fns, cur, raw = {}, None, {}
    for ln in dis.splitlines():
        m = re.match(r"^([0-9a-f]+) <(.+)>:$", ln)
        if m:
            cur = m.group(2)
            fns[cur] = []
            raw[cur] = []
            continue
        m = re.match(r"^\s*([0-9a-f]+):\s+(.*)$", ln)
        if not m or cur is None:
            continue
        at, ins = int(m.group(1), 16), m.group(2)
        # a branch inside this function: the target instruction's index, filled in below
        ins = re.sub(r"\b([0-9a-f]+) <" + re.escape(cur) + r"(\+0x[0-9a-f]+)?>",
                     lambda mm: "@@%x" % int(mm.group(1), 16), ins)
        ins = re.sub(r"\b[0-9a-f]+ <([^>]+)>", r"<\1>", ins)       # branch target: keep the symbol
        def fix(mm):
            v = int(mm.group(0), 16)
            return name(v) if lo <= v < hi else mm.group(0)
        ins = re.sub(r"0x[0-9a-f]+", fix, ins)
        ins = re.sub(r"CSWTCH\.\d+", "CSWTCH.#", ins)   # gcc numbers its switch tables per unit
        ins = re.sub(r"^(j[a-z]+)l(\s)", r"\1\2", ins.strip())   # short or near: the same jump
        ins = re.sub(r"\s+", " ", ins)
        raw[cur].append((at, ins))
    for n, lst in raw.items():
        # padding anywhere (alignment between blocks) goes; branch targets become labels
        keep = [(a, i) for a, i in lst if not PAD.match(i)]
        idx = {}
        for k, (a, _i) in enumerate(keep):
            idx[a] = k
        out = []
        for a, i in keep:
            def lab(mm):
                tgt = int(mm.group(1), 16)
                # a target on dropped padding falls through to the next kept instruction
                nxt = min((x for x in idx if x >= tgt), default=None)
                return "L%d" % idx[nxt] if nxt is not None else "Lend"
            out.append(re.sub(r"@@([0-9a-f]+)", lab, i))
        fns[n] = out
    data = {n for _a, t, n in s if t in "dDbBrR"}
    # the switch tables, by content: (address order, bytes up to the next symbol)
    tabs = []
    for i, (a, _t, n) in enumerate(s):
        if n.startswith("_CSWTCH."):
            nxt = s[i + 1][0] if i + 1 < len(s) else a + 64
            tabs.append(pe.get_data(a - pe.OPTIONAL_HEADER.ImageBase, min(nxt - a, 256)))
    return fns, data, tabs

import difflib
fa, da, ta = load(sys.argv[1])
fb, db, tb = load(sys.argv[2])
only_a = sorted(set(fa) - set(fb)); only_b = sorted(set(fb) - set(fa))
both = sorted(set(fa) & set(fb))
LAB = re.compile(r"\bL(\d+)\b")
def remap(x, y):
    # line A's branch labels up with B's numbering: align the two with the labels blanked,
    # then name each A target by the B instruction it matched (L? when it matched none)
    sm = difflib.SequenceMatcher(None, [LAB.sub("L", i) for i in x], [LAB.sub("L", i) for i in y],
                                 autojunk=False)
    m = {}
    for a, b, size in sm.get_matching_blocks():
        for k in range(size):
            m[a + k] = b + k
    return [LAB.sub(lambda mm: "L%d" % m[int(mm.group(1))] if int(mm.group(1)) in m else "L?", i)
            for i in x]
def ndiff(x, y):   # instructions removed + added (x's labels already lined up with y's)
    return sum(max(i2 - i1, j2 - j1) for op, i1, i2, j1, j2 in
               difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes()
               if op != "equal")
for n in both:
    fa[n] = remap(fa[n], fb[n])
changed = [(n, ndiff(fa[n], fb[n]), len(fa[n]), len(fb[n])) for n in both if fa[n] != fb[n]]
print("switch tables (CSWTCH.*): %d in A, %d in B, contents %s" % (
    len(ta), len(tb), "identical in order" if ta == tb else "DIFFER"))
print("functions: %d in A, %d in B, %d in both, %d identical, %d differ" % (
    len(fa), len(fb), len(both), len(both) - len(changed), len(changed)))
print("only in A:", " ".join(only_a) or "-")
print("only in B:", " ".join(only_b) or "-")
for n, k, la, lb in changed:
    print("differs: %s (%d instructions changed; %d in A, %d in B)" % (n, k, la, lb))
print("data symbols only in A:", " ".join(sorted(da - db)) or "-")
print("data symbols only in B:", " ".join(sorted(db - da)) or "-")
if len(sys.argv) > 3:
    for n in sys.argv[3:]:
        print("".join(difflib.unified_diff([x + "\n" for x in fa.get(n, [])], [x + "\n" for x in fb.get(n, [])],
                                           "A:" + n, "B:" + n, n=2)))
