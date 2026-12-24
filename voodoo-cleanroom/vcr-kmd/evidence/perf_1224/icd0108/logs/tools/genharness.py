#!/usr/bin/env python3
"""genharness.py <src> <dst> <old1> <new1> [<old2> <new2> ...]: a copy of a repo harness script with
exact replacements, each of which must match exactly once in the source (else nothing is written and
the exit is 2). Prints every replacement and both files' md5, so the log shows the copy is the source
with these changes and nothing else."""
import hashlib, sys
from pathlib import Path
src, dst = Path(sys.argv[1]), Path(sys.argv[2])
pairs = sys.argv[3:]
if not pairs or len(pairs) % 2:
    sys.exit("usage: genharness.py <src> <dst> <old> <new> [<old> <new> ...]")
s = src.read_text()
print("genharness: %s (md5 %s)" % (src, hashlib.md5(s.encode()).hexdigest()))
for old, new in zip(pairs[0::2], pairs[1::2]):
    n = s.count(old)
    if n != 1:
        sys.exit("genharness: %d copies of %r in %s - nothing written" % (n, old, src))
    s = s.replace(old, new)
    print("  replaced once: %r\n            by: %r" % (old, new))
dst.write_text(s)
dst.chmod(0o755)
print("genharness: wrote %s (md5 %s)" % (dst, hashlib.md5(s.encode()).hexdigest()))
