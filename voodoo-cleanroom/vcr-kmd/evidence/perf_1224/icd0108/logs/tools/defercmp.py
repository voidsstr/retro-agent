#!/usr/bin/env python3
"""defercmp.py <dirA> <dirB> [--mask-calls]: lever D's Wine comparison (clean-room lane, our code, MIT as
the ICD). The same harness and recorder in two output directories, every arm (every .out under dirA, at the
same relative path in dirB) compared:
  out    the probe's output without its "ICD " line; with --mask-calls the calls=<n> field of every line
         is masked first, and the lines whose calls= differ are counted (RETROGL_DEFER splits a long
         GR_TRIANGLES list into a head and a held tail, one more grDrawVertexArray each - the triangle
         stream is the same, the call count is not);
  dump   the recorder's per-draw dump (GLIDE3REC_DUMP), byte for byte.
Hash fields (vh= sh= th= hash= state=) are counted so a reader can see how many were compared.
Exit 0 = every out (masked) and every dump equal."""
import re, sys
from pathlib import Path
HASH = re.compile(r"\b(vh|sh|th|hash|state)=([0-9a-f]{8,16})\b")
CALLS = re.compile(r"\bcalls=(\d+)")
def noicd(t):
    return [l for l in t.splitlines() if not l.startswith("ICD ")]
def main():
    a, b = Path(sys.argv[1]), Path(sys.argv[2])
    mask = "--mask-calls" in sys.argv[3:]
    bad = arms = hashes = 0
    callsd = 0
    for pa in sorted(a.rglob("*.out")):
        rel = pa.relative_to(a)
        pb = b / rel
        arms += 1
        if not pb.exists():
            print(f"{rel}: MISSING in {b}"); bad += 1; continue
        la = noicd(pa.read_text(encoding="latin-1")); lb = noicd(pb.read_text(encoding="latin-1"))
        nd = 0
        if mask:
            for x, y in zip(la, lb):
                cx, cy = CALLS.findall(x), CALLS.findall(y)
                if cx != cy:
                    nd += 1
            la = [CALLS.sub("calls=N", l) for l in la]; lb = [CALLS.sub("calls=N", l) for l in lb]
        callsd += nd
        nh = sum(len(HASH.findall(l)) for l in la)
        hashes += nh
        oeq = la == lb
        da, db = pa.with_suffix(".dump"), pb.with_suffix(".dump")
        if da.exists() or db.exists():
            deq = da.exists() and db.exists() and da.read_bytes() == db.read_bytes()
            dn = da.read_bytes().count(b"\n") if da.exists() else -1
            dtxt = f"dump {'EQUAL' if deq else 'DIFFERS'} ({dn} lines)"
        else:
            deq, dtxt = True, "no dump"
        if not (oeq and deq):
            bad += 1
        print(f"{rel}: out {'EQUAL' if oeq else 'DIFFERS'} ({len(la)} lines, {nh} hashes"
              f"{', %d with another calls=' % nd if mask else ''}); {dtxt}")
        if not oeq:
            for x, y in zip(la, lb):
                if x != y:
                    print(f"    A: {x[:200]}\n    B: {y[:200]}")
                    break
    print(f"defercmp: {arms} arm(s), {hashes} hash field(s) compared, {callsd} line(s) with another calls=, "
          f"{'every out and dump EQUAL' if not bad else '%d arm(s) DIFFER' % bad}")
    return 1 if bad else 0
if __name__ == "__main__":
    sys.exit(main())
