#!/usr/bin/env python3
"""armcmp.py <dirA> <dirB> <sub:arm[,arm...]> ...: the same Wine arms recorded in two harness output
directories (the same harness and recorder, a different ICD), compared arm by arm:
  out    the probe's output without its "ICD " line (CASE/STEP lines carry the vertex hash vh= and the
         Glide-state hash sh=, or the running hashes): equal or not, and how many hashes were compared;
  dump   the recorder's per-draw dump (every draw's state, vertices, palettes, levels): byte-equal or not;
  log    C:\\retrogl.log with pid=, hWnd=/win=/ctx= and screen= masked (nv10s5_check.py's norm_log)
         and the recorder's load address (module=, set by Wine per run):
         equal or not; each line only in one is printed, marked TAG when it equals a line of the other
         once the [voodoo-cleanroom <tag>] / build tag is masked too.
A name "a=b" compares arm a in dirA with arm b in dirB. Exit 0 = every out and dump equal; logs are
reported, not judged (the caller says which log lines may differ, and why)."""
import difflib, re, sys
from pathlib import Path
HASH = re.compile(r"\b(vh|sh|vhash|shash|vertex|state)=([0-9a-f]{8,16})\b")
def read(p):
    return p.read_text(encoding="latin-1") if p.exists() else None
def norm(t):
    out = []
    for ln in t.splitlines():
        ln = re.sub(r"\bpid=\d+", "pid=N", ln)
        ln = re.sub(r"\b(hWnd|win|ctx)=[0-9a-fA-F]+", r"\1=X", ln)
        ln = re.sub(r"\bscreen=\d+x\d+ ", "screen=X ", ln)
        # where Wine loaded the recorder: set per run (the 0.1.105 DLL's r* arms, the same DLL in both
        # runs, differ by it exactly as the candidate's arms do) - not something the ICD decides
        ln = re.sub(r"\(module=[0-9a-fA-F]+\)", "(module=X)", ln)
        out.append(ln)
    return out
def untag(ln):
    ln = re.sub(r"\[voodoo-cleanroom [^\]]*\]", "[voodoo-cleanroom TAG]", ln)
    return re.sub(r"\b0\.1\.1\d\d(-[a-z0-9]+)?\b", "VER", ln)
def main():
    A, B = Path(sys.argv[1]), Path(sys.argv[2])
    bad = 0
    for spec in sys.argv[3:]:
        sub, arms = spec.split(":", 1)
        for arm in arms.split(","):
            a, b = (arm.split("=") + [arm])[:2]
            pa, pb = A / sub / a, B / sub / b
            oa, ob = read(pa.with_suffix(".out")), read(pb.with_suffix(".out"))
            if oa is None or ob is None or not oa.strip() or not ob.strip():
                print("%s/%s: MISSING out (%s, %s)" % (sub, arm, oa is not None, ob is not None))
                bad += 1
                continue
            la = [x for x in oa.splitlines() if not x.startswith("ICD ")]
            lb = [x for x in ob.splitlines() if not x.startswith("ICD ")]
            nh = sum(len(HASH.findall(x)) for x in la)
            icd = ([x for x in oa.splitlines() if x.startswith("ICD ")] or ["?"])[0][:60]
            icdb = ([x for x in ob.splitlines() if x.startswith("ICD ")] or ["?"])[0][:60]
            res = ["out %s (%d lines, %d hashes)" % ("EQUAL" if la == lb else "DIFFER", len(la), nh)]
            if la != lb:
                bad += 1
            da, db = read(pa.with_suffix(".dump")), read(pb.with_suffix(".dump"))
            if da is None and db is None:
                res.append("dump none")
            elif da == db:
                res.append("dump EQUAL (%d lines, %d draws)" % (da.count("\n"), da.count("\ndraw ") + da.startswith("draw ")))
            else:
                bad += 1
                res.append("dump DIFFER (%s vs %s lines)" % (da and da.count("\n"), db and db.count("\n")))
            ga, gb = read(pa.with_suffix(".icdlog")) or "", read(pb.with_suffix(".icdlog")) or ""
            na, nb = norm(ga), norm(gb)
            res.append("log %s (%d vs %d lines)" % ("EQUAL" if na == nb else "differs", len(na), len(nb)))
            print("%s/%s: %s; ICD lines: %s | %s" % (sub, arm, "; ".join(res), icd, icdb))
            if la != lb:
                for d in list(difflib.unified_diff(lb, la, "B", "A", n=0, lineterm=""))[:40]:
                    print("    out " + d)
            if na != nb:
                ua, ub = {untag(x) for x in na}, {untag(x) for x in nb}
                for d in difflib.unified_diff(nb, na, "B", "A", n=0, lineterm=""):
                    if d.startswith(("---", "+++", "@@")):
                        continue
                    t = untag(d[1:])
                    kind = "TAG  " if (d[0] == "+" and t in ub) or (d[0] == "-" and t in ua) else "OTHER"
                    print("    log %s %s" % (kind, d[:200]))
    print("armcmp: %s" % ("every out and dump EQUAL" if not bad else "%d out/dump difference(s)" % bad))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
