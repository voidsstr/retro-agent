#!/usr/bin/env python3
"""pe_codediff.py - compare two builds of a PE DLL (our ICD, Glide) function
by function, with addresses masked: "is the code the same, only moved?".

    python3 voodoo-cleanroom/tools/pe_codediff.py OLD.dll NEW.dll \
        [--allow fxDDInitTriFuncs ...] [--show N]

It disassembles both images (mingw objdump, AT&T, no raw bytes), cuts them at
the function symbols, and for each function present in both compares the
instruction text after
  - dropping the instruction address,
  - replacing every number that falls inside either image
    ([ImageBase, ImageBase + SizeOfImage)) with ADDR - absolute data
    references, call/jump targets - while keeping the symbol a target names,
  - dropping the alignment fill after the function's last instruction
    (nop forms, int3, lea 0x0(%esi), xchg %ax,%ax).
So two functions compare equal when their machine code differs only in where
things sit. It also reports which functions MOVED and by how much: identical
code at another address can still behave differently in time (cache-line
placement), which is why an "off means off" claim for a new build says
"identical modulo addresses", not "nothing moved".

Exit status: 0 when every function present in both is identical except those
named with --allow (and none is missing from NEW), 1 otherwise, 2 on a usage
or tool error. Written for ICD 0.1.87 (RETROGL_STRIPS), whose claim is: only
fxDDInitTriFuncs changes against 0.1.86.
"""
import argparse
import collections
import re
import shutil
import subprocess
import sys

# alignment fill: nop forms (incl. 2-byte mov %esi,%esi and the lea forms),
# int3, zero bytes (add %al,(%eax)), and what objdump makes of a torn one
FILL = re.compile(r"^(nop[wl]?\b.*|xchg %ax,%ax|int3|data16 .*|cs nopw.*|\(bad\)"
                  r"|lea (%cs:)?0x0\(%[a-z]+(,%[a-z]+,1)?\),%[a-z]+"
                  r"|mov (?P<r>%e?[a-z]{2}),(?P=r)|add %al,\(%eax\))$")
NUM = re.compile(r"\b(?:0x)?([0-9a-f]{6,8})\b")
LABEL = re.compile(r"^([0-9a-f]+) <([^>]+)>:$")
INSN = re.compile(r"^\s*([0-9a-f]+):\s*(.*)$")


def objdump_tool(arg):
    for cand in ([arg] if arg else []) + ["i686-w64-mingw32-objdump", "objdump"]:
        if cand and shutil.which(cand):
            return cand
    sys.exit("pe_codediff: no objdump (i686-w64-mingw32-objdump) on PATH")


def image_range(od, path):
    out = subprocess.run([od, "-p", path], capture_output=True, text=True, check=True).stdout
    base = int(re.search(r"^ImageBase\s+([0-9a-fA-F]+)", out, re.M).group(1), 16)
    size = int(re.search(r"^SizeOfImage\s+([0-9a-fA-F]+)", out, re.M).group(1), 16)
    return base, base + size


def functions(od, path):
    """{name: (address, [instruction text])} for every function symbol"""
    out = subprocess.run([od, "-d", "-w", "--no-show-raw-insn", path],
                         capture_output=True, text=True, check=True).stdout
    funcs, name, addr, body = {}, None, 0, []
    for line in out.splitlines():
        m = LABEL.match(line)
        if m:
            if name is not None:
                funcs[name] = (addr, body)
            addr, name, body = int(m.group(1), 16), m.group(2), []
            continue
        m = INSN.match(line)
        if m and name is not None and m.group(2).strip():
            body.append(m.group(2).strip())
    if name is not None:
        funcs[name] = (addr, body)
    return funcs


def masked(body, ranges):
    def num(m):
        v = int(m.group(1), 16)
        return "ADDR" if any(lo <= v < hi for lo, hi in ranges) else m.group(0)
    lines = []
    for insn in body:
        insn = re.sub(r"\s+", " ", insn)
        # keep the symbol a target names, drop the address it sits at
        insn = NUM.sub(num, insn)
        lines.append(insn)
    while lines and FILL.match(lines[-1]):
        lines.pop()
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("--allow", action="append", default=[],
                    help="a function allowed to differ (repeatable)")
    ap.add_argument("--objdump", default=None)
    ap.add_argument("--show", type=int, default=12,
                    help="how many differing / moved names to list")
    a = ap.parse_args(argv)
    od = objdump_tool(a.objdump)
    try:
        ranges = [image_range(od, a.old), image_range(od, a.new)]
        fo, fn = functions(od, a.old), functions(od, a.new)
    except (subprocess.CalledProcessError, AttributeError) as e:
        print(f"pe_codediff: cannot read the images: {e}", file=sys.stderr)
        return 2
    # a section-name label (<.text>) over nothing but alignment fill is the
    # padding of an object without symbols, not a function
    for f in (fo, fn):
        for name in [n for n in f if n.startswith(".")]:
            if not masked(f[name][1], ranges):
                del f[name]
    common = sorted(set(fo) & set(fn))
    only_old = sorted(set(fo) - set(fn))
    only_new = sorted(set(fn) - set(fo))
    same, differ, moved = [], [], collections.Counter()
    for name in common:
        (ao, bo), (an, bn) = fo[name], fn[name]
        if masked(bo, ranges) == masked(bn, ranges):
            same.append(name)
        else:
            differ.append(name)
        if an != ao:
            moved[an - ao] += 1
    allow = {n.lstrip("_") for n in a.allow}   # the C name or the symbol
    bad = [n for n in differ if n.lstrip("_") not in allow]
    print(f"{len(common)} functions in both: {len(same)} identical modulo addresses, "
          f"{len(differ)} differ{(': ' + ', '.join(differ[:a.show])) if differ else ''}")
    print(f"only in OLD: {len(only_old)}{(': ' + ', '.join(only_old[:a.show])) if only_old else ''}")
    print(f"only in NEW: {len(only_new)}{(': ' + ', '.join(only_new[:a.show])) if only_new else ''}")
    nmoved = sum(moved.values())
    shifts = ", ".join(f"{d:+#x} x{c}" for d, c in moved.most_common(a.show))
    print(f"moved: {nmoved} of {len(common)}{(' (' + shifts + ')') if nmoved else ''}")
    if bad or only_old:
        print("RESULT: DIFFERENT" + (f" - not allowed: {', '.join(bad[:a.show])}" if bad else "")
              + (f" - missing from NEW: {', '.join(only_old[:a.show])}" if only_old else ""))
        return 1
    print("RESULT: identical modulo addresses" +
          (f" except the allowed {', '.join(differ)}" if differ else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
