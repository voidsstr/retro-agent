#!/usr/bin/env python3
r"""offcost.py - what the FIFOSTAT hooks cost when the trace is OFF, read from the two built DLLs.

Clean-room lane, 2026-12-22 (perf_1222/glide094l_fifostat). Talks to nothing: it runs the host's
i686-w64-mingw32-objdump on two local DLLs.

The trace is off unless FX_GLIDE_FIFOSTAT names a file. Off, its hooks reduce to tests of one
global, _grFifoStatOn, which the code only ever writes in fifostat.c. This tool finds that global's
address in the candidate's COFF symbol table, disassembles both DLLs, and for each function prints:
  - its instruction count in the base and in the candidate;
  - how many instructions read _grFifoStatOn (a test), and how many touch _grFifoStatMr;
  - with --show NAME (repeatable), the instruction-level diff of that function (base -> candidate,
    every address inside either image replaced by ADDR, the three trace globals by name).
Each `mov ON,%reg` is followed by a `test %reg,%reg` and a conditional jump: one branch per read.

  python3 offcost.py BASE.dll CANDIDATE.dll [--show FUNC ...] [--all]
"""
import argparse
import difflib
import re
import subprocess
import sys

OD = "i686-w64-mingw32-objdump"
GLOBALS = ("__grFifoStatOn", "__grFifoStatMr", "__grFifoStatGC")
SHORT = {"__grFifoStatOn": "ON", "__grFifoStatMr": "MR", "__grFifoStatGC": "GC"}


def run(*args):
    return subprocess.run([OD, *args], capture_output=True, text=True, check=True).stdout


def image(path):
    p = run("-p", path)
    base = int(re.search(r"^ImageBase\s+([0-9a-fA-F]+)", p, re.M).group(1), 16)
    size = int(re.search(r"^SizeOfImage\s+([0-9a-fA-F]+)", p, re.M).group(1), 16)
    return base, size


def sections(path):
    """COFF section number (1-based) -> VMA."""
    out = {}
    for line in run("-h", path).splitlines():
        m = re.match(r"\s*(\d+)\s+(\S+)\s+[0-9a-f]+\s+([0-9a-f]+)\s", line)
        if m:
            out[int(m.group(1)) + 1] = int(m.group(3), 16)
    return out


def globals_of(path):
    """name -> absolute address, for the trace's three globals (absent in the base: {})."""
    secs = sections(path)
    found = {}
    for line in run("-t", path).splitlines():
        m = re.match(r"\[\s*\d+\]\(sec\s+(\d+)\).*\s0x([0-9a-f]+)\s+(\S+)$", line)
        if m and m.group(3) in GLOBALS:
            found[m.group(3)] = secs[int(m.group(1))] + int(m.group(2), 16)
    return found


def funcs(path, named):
    lo, size = image(path)
    hi = lo + size
    names = {f"0x{a:x}": SHORT[n] for n, a in named.items()}
    out = run("-d", "--no-show-raw-insn", path)

    def norm(m):
        tok = m.group(0)
        key = "0x" + tok[2:].lstrip("0") if tok.startswith("0x") else "0x" + tok.lstrip("0")
        if key in names:
            return names[key]
        v = int(tok, 16)
        return "ADDR" if lo <= v < hi else tok

    fs, cur = {}, None
    for line in out.splitlines():
        m = re.match(r"^[0-9a-f]{8} <(.+)>:$", line)
        if m:
            cur = m.group(1)
            fs[cur] = []
            continue
        if cur is None or "\t" not in line:
            continue
        ins = line.split("\t", 1)[1].strip()
        ins = re.sub(r"<[^>]*>", "<>", ins)
        ins = re.sub(r"\b(?:0x)?[0-9a-f]{6,8}\b", norm, ins)
        fs[cur].append(ins)
    return fs


WRITERS = re.compile(r"^(mov|movl|add|addl|sub|subl|inc|incl|dec|decl|or|orl|and|andl|xchg|xchgl|xor|xorl)\s")


def is_write(ins):
    """ON is the destination (AT&T: the last operand) of an instruction that writes it."""
    return bool(WRITERS.match(ins)) and re.search(r",ON$", ins) is not None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("cand")
    ap.add_argument("--show", action="append", default=[])
    ap.add_argument("--all", action="store_true", help="list every changed function, not just the summary")
    a = ap.parse_args()

    named = globals_of(a.cand)
    missing = [g for g in GLOBALS if g not in named]
    if missing:
        sys.exit(f"!!! {a.cand}: no symbol for {missing} - not the FIFOSTAT build, or stripped")
    if globals_of(a.base):
        sys.exit(f"!!! {a.base} already has the trace's globals - not the base build")
    print("trace globals in the candidate: " +
          ", ".join(f"{SHORT[n]} {n} 0x{v:08x}" for n, v in sorted(named.items())))
    fa, fb = funcs(a.base, {}), funcs(a.cand, named)
    only_b = sorted(set(fb) - set(fa))
    only_a = sorted(set(fa) - set(fb))
    changed = sorted(n for n in set(fa) & set(fb) if fa[n] != fb[n])
    reads = {n: sum(1 for i in fb[n] if re.search(r"\bON\b", i) and not is_write(i)) for n in fb}
    writes = {n: sum(1 for i in fb[n] if is_write(i)) for n in fb}
    mr = {n: sum(1 for i in fb[n] if re.search(r"\bMR\b", i)) for n in fb}
    print(f"functions: base {len(fa)}, candidate {len(fb)}; only in the base: {only_a or 'none'}")
    print(f"only in the candidate ({len(only_b)}): {', '.join(only_b)}")
    print(f"changed ({len(changed)}), instructions base -> candidate, ON tests, MR refs:")
    unchanged_ok = 0
    for n in changed:
        if a.all or a.show and n in a.show or not a.show:
            print(f"  {n}: {len(fa[n])} -> {len(fb[n])}  ON tests {reads[n]}  MR {mr[n]}")
        if reads[n] == 0 and mr[n] == 0:
            unchanged_ok += 1
    print(f"total ON tests in shared functions {sum(reads[n] for n in fa if n in fb)}, "
          f"in the trace's own functions {sum(reads[n] for n in only_b)}; "
          f"writes of ON (only fifostat.c may write it): {', '.join(f'{n} {writes[n]}' for n in fb if writes[n]) or 'none'}")
    print(f"changed functions with no ON test and no MR reference (layout or register changes only): {unchanged_ok}")
    for n in a.show:
        if n not in fa or n not in fb:
            print(f"\n=== {n}: not in both DLLs")
            continue
        print(f"\n=== {n}: {len(fa[n])} -> {len(fb[n])} instructions, ON tests {reads[n]}")
        sm = difflib.SequenceMatcher(a=fa[n], b=fb[n], autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                continue
            print(f"  @@ base {i1}-{i2} cand {j1}-{j2} ({tag})")
            for x in fa[n][i1:i2]:
                print(f"  - {x}")
            for x in fb[n][j1:j2]:
                print(f"  + {x}")


if __name__ == "__main__":
    main()
