#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""hwseq.py A.full B.full fn... - for each function, the calls it makes (register writes go
through sst1InitWrite32 and the PCI config calls) and its fenced register reads (the load after
each xchg with _p6FenceVar, by offset), in program order. Prints whether B, without its
sst1InitNoteCmdFifoMode calls, makes exactly the calls and reads A makes."""
import re, subprocess, sys
def body(path, fn):
    out = subprocess.run(["i686-w64-mingw32-objdump", "-d", "--no-show-raw-insn", path],
                         capture_output=True, text=True, check=True).stdout
    m = re.search(r"^[0-9a-f]+ <%s>:\n(.*?)(?=\n[0-9a-f]+ <[^>]+>:\n)" % re.escape(fn), out, re.S | re.M)
    return [ln.split("\t", 1)[1].strip() for ln in m.group(1).splitlines() if "\t" in ln]
def fencevar(path):
    out = subprocess.run(["i686-w64-mingw32-nm", path], capture_output=True, text=True, check=True).stdout
    return "0x%x" % int([l for l in out.splitlines() if l.endswith(" _p6FenceVar")][0].split()[0], 16)
def seq(ins, fv):
    s, fence = [], False
    for i in ins:
        if i.startswith("call"):
            s.append("call " + (re.search(r"<([^>]+)>", i).group(1) if "<" in i else i.split()[-1]))
        if fence and i.startswith("mov") and "(" in i.split(",")[0]:
            s.append("read " + str(int(re.match(r"mov\s+(-?0x[0-9a-f]+|)\(", i).group(1) or "0", 16)))
            fence = False
        if i.startswith("xchg") and (fv in i or "p6FenceVar" in i):
            fence = True
    return s
for fn in sys.argv[3:]:
    a, b = seq(body(sys.argv[1], fn), fencevar(sys.argv[1])), seq(body(sys.argv[2], fn), fencevar(sys.argv[2]))
    note = [x for x in b if "NoteCmdFifoMode" in x]
    bb = [x for x in b if "NoteCmdFifoMode" not in x]
    print("%s: A %d calls + %d fenced reads, B %d + %d (%d note call(s)); B without notes == A: %s" % (fn, sum(x.startswith("call") for x in a), sum(x.startswith("read") for x in a), sum(x.startswith("call") for x in b), sum(x.startswith("read") for x in b), len(note), bb == a))
    if bb != a:
        import difflib
        print("\n".join(difflib.unified_diff(a, bb, "A", "B-notes", lineterm="", n=1)))
