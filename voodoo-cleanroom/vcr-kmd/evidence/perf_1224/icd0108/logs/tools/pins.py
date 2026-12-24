#!/usr/bin/env python3
"""pins.py: every ICD pin tests/python/test_icd_0108_int_source.py ties to the fork, by md5 at the four refs
(0.1.105 b42ed8d, 0.1.106 88d45a2, S5 30e2152, the merge 15a6742), and the pinned parts of
fxlbexit_pin.h and fxt1e_pin.h by length and md5 - the values the README quotes; the test asserts
the relations. Clean-room lane, our code (MIT, as the ICD).
Usage: python3 pins.py   (not under -I: pytest is a user-site install here)"""
import hashlib
import importlib.util
import sys
from pathlib import Path

WT = Path("/home/voidsstr/development/retro-agent/.claude/worktrees/icd0108")
sys.path.insert(0, str(WT / "tests" / "python"))
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("t0108", WT / "tests/python/test_icd_0108_int_source.py")
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)
REFS = (("0.1.105", t.BASE), ("0.1.106", t.CAND), ("S5", t.S5R), ("merge", t.INT))


def md5(b):
    return "absent  " if b is None else hashlib.md5(b).hexdigest()[:8]


print("# pin (tests/native)      fork file                                 pin       " +
      "  ".join(f"{n:8s}" for n, _ in REFS) + "  pin = merge")
for group, pins in (("common", t.COMMON_PINS), ("NV10", t.NV_PINS), ("0.1.106", t.Q_PINS)):
    print(f"## {group}: {len(pins)}")
    for name, path in pins.items():
        pin = t._pin(name)
        vals = [t._bytes(r, path) for _, r in REFS]
        print(f"{name:24s} {path:41s} {md5(pin)}  " + "  ".join(f"{md5(v):8s}" for v in vals)
              + f"  {vals[-1] == pin}")
pin = (t.NATIVE / "fxlbexit_pin.h").read_text()
for part, fn, src in ((2, t.lbx.x_setup, t.lbx.SETUP), (4, t.lbx.texenv_block, t.lbx.DDTEX)):
    p = t.lbx.pin_part(pin, part)
    got = fn(t._show(t.INT, src))
    print(f"fxlbexit_pin.h part {part}: {len(p)} chars, md5 {hashlib.md5(p.encode()).hexdigest()[:8]}; "
          f"the merge's {src.rsplit('/', 1)[1]} text: {len(got)} chars, equal {got == p}")
blk = t.fxe._block((t.NATIVE / "fxt1e_pin.h").read_text(encoding="latin-1"))
for n, r in REFS[1:]:
    b = t.fxe._block(t._show(r, "src/mesa/main/texcompress_fxt1.c"))
    print(f"fxt1e_pin.h's encoder block ({len(blk)} chars) in {n}'s texcompress_fxt1.c: {b == blk}")
print("pins: done (%s)" % hashlib.md5(Path(__file__).read_bytes()).hexdigest())
