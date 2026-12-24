#!/usr/bin/env python3
"""knobcmp.py <dirOff> <dirOn> <id,id,...>: the byte-slope test knobs' Wine check (clean-room lane, our code,
MIT as the ICD). The same harness and strict recorder in two output directories, one run with the knob off
and one with it on; every arm (every .out under dirOff, at the same relative path in dirOn) compared:
  out    the probe's lines without the "ICD " line, its state hash masked - state=<hash> (tnlreuse,
         glideprobe), sh=<hash> (the nv10 probes) and th=<hash> (d3pal: the texture state a draw ran
         with) - so the vertex hashes (hash=, vh=) and the vertex, call and draw counts must be equal
         (the knob changes no vertex and adds or drops no call);
  dump   the recorder's per-draw dump: the same draws, each holding the same (call, key) slots in the same
         order; a slot's arguments may differ only for the call ids given (glide3rec_ids.txt), and every
         changed slot is counted per id.
Exit 0 = every arm passes AND at least one slot of a given id changed (a knob that changed nothing
would pass the first test and prove nothing)."""
import collections, re, sys
from pathlib import Path
ENT = re.compile(r"\[(\d+)/([0-9a-zA-Z_]+)((?: [0-9a-f]+)*)\]")
STATE = re.compile(r"\b(?:state|sh|th)=[0-9a-f]+\b")
def noicd(t):
    return [l for l in t.splitlines() if not l.startswith("ICD ")]
def parse(line):
    head, _, rest = line.partition(":")
    return head, [(int(m.group(1)), m.group(2), m.group(3)) for m in ENT.finditer(rest)]
def main():
    a, b = Path(sys.argv[1]), Path(sys.argv[2])
    allowed = {int(x) for x in sys.argv[3].split(",")}
    bad = arms = 0
    total = collections.Counter()
    for pa in sorted(a.rglob("*.out")):
        rel = pa.relative_to(a)
        pb = b / rel
        arms += 1
        if not pb.exists():
            print(f"{rel}: MISSING in {b}"); bad += 1; continue
        la = noicd(pa.read_text(encoding="latin-1")); lb = noicd(pb.read_text(encoding="latin-1"))
        sd = sum(1 for x, y in zip(la, lb) if STATE.findall(x) != STATE.findall(y))
        oeq = [STATE.sub("S=S", l) for l in la] == [STATE.sub("S=S", l) for l in lb]
        da, db = pa.with_suffix(".dump"), pb.with_suffix(".dump")
        changed, foreign, shape = collections.Counter(), collections.Counter(), 0
        if da.exists() and db.exists():
            xa = da.read_text(encoding="latin-1").splitlines(); xb = db.read_text(encoding="latin-1").splitlines()
            if len(xa) != len(xb):
                shape += 1
            for x, y in zip(xa, xb):
                hx, ex = parse(x); hy, ey = parse(y)
                if hx != hy or [(i, k) for i, k, _ in ex] != [(i, k) for i, k, _ in ey]:
                    shape += 1; continue
                for (i, k, ax), (_, _, ay) in zip(ex, ey):
                    if ax != ay:
                        (changed if i in allowed else foreign)[i] += 1
            dtxt = f"dump {len(xa)} draws"
        elif da.exists() or db.exists():
            shape += 1; dtxt = "dump MISSING on one side"
        else:
            dtxt = "no dump"
        ok = oeq and not shape and not foreign
        bad += 0 if ok else 1
        total.update(changed)
        print(f"{rel}: {'PASS' if ok else 'FAIL'} out {'EQUAL' if oeq else 'DIFFERS'} with the state hash masked "
              f"({len(la)} lines, {sd} with another state hash); {dtxt}; changed slots {dict(sorted(changed.items()))}"
              f"{'; OTHER ids changed ' + str(dict(sorted(foreign.items()))) if foreign else ''}"
              f"{'; %d draw(s) with another shape' % shape if shape else ''}")
        if not oeq:
            for x, y in zip(la, lb):
                if STATE.sub("S=S", x) != STATE.sub("S=S", y):
                    print(f"    OFF: {x[:200]}\n    ON:  {y[:200]}"); break
    engaged = sum(total.values()) > 0
    print(f"knobcmp: {arms} arm(s), allowed ids {sorted(allowed)}, changed slots {dict(sorted(total.items()))}; "
          f"{'every arm PASSES' if not bad else '%d arm(s) FAIL' % bad}"
          f"{'' if engaged else '; NOTHING CHANGED - the knob did not engage'}")
    return 0 if (not bad and engaged) else 1
if __name__ == "__main__":
    sys.exit(main())
