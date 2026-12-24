#!/usr/bin/env python3
"""armsum.py <run dir> ...: every arm's .out md5 (the whole file, and without its "ICD ..." line), its .dump
md5 and the build tag its ICD line names, so a reader can see which recordings are byte-equal without the
dumps (they are not kept). Clean-room lane, our code (MIT, as the ICD)."""
import hashlib, re, sys
from pathlib import Path
for d in sys.argv[1:]:
    d = Path(d)
    for p in sorted(d.rglob("*.out")):
        t = p.read_bytes()
        noicd = b"\n".join(l for l in t.split(b"\n") if not l.startswith(b"ICD "))
        tag = re.search(rb"(?m)^ICD [^|\n]*\[voodoo-cleanroom ([^\]]+)\]", t)
        dump = p.with_suffix(".dump")
        dm = hashlib.md5(dump.read_bytes()).hexdigest() if dump.exists() else "-" * 32
        print("%s/%-18s out %s  out-without-ICD %s  dump %s  tag %s" % (d.name, p.relative_to(d).with_suffix(""),
              hashlib.md5(t).hexdigest(), hashlib.md5(noicd).hexdigest(), dm,
              tag.group(1).decode() if tag else "-"))
