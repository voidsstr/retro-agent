#!/usr/bin/env python3
"""pairsum.py - keep or roll back ICD 0.1.107-pgo124h db0685a6 on .124 from PAIRED rounds in one clean
boot (perf_0102/deploy0107b, clean-room lane, 2027-01-02). Written BEFORE the run; README.md states the
same rules, and the run does not change them.

Rounds A1, B1, A2, B2, in that order, in one boot. A = 0.1.106-pgo124h 5599d4d2 (the ICD the box runs),
B = 0.1.107-pgo124h db0685a6. Each cell of a round: a warm-up, then r1 and r2, which are timed. A title's
value in an arm is the mean of that arm's four timed runs (A1 r1 r2, A2 r1 r2).

A title's MODE is its rows' own `texture_mode` column (the bench pins Quake III and RtCW by +set / --cvar).
A title whose rows log none takes the archived value from texmodes.json, read on the box at run time
(Quake II: baseq2\\config.cfg). With neither, the title counts as bilinear, the stricter rule.

INVALID (exit 2), any one:
  I1 a timed cell has no fps line, or a round is missing;
  I2 a row names an ICD other than its arm's (UT99 loads none) or a Glide other than 1a9c053b, or no
     row records them;
  I3 a row's cpu_mhz is below 1950;
  I4 the B rounds' ICD log has no `trilinear: RETROGL_TRILINEAR=dither` line (or has `=0`, or an
     `[unknown value` note);
  I5 UT99 Glide (no ICD, the drift control) moves more than 3 % between mean(A) and mean(B);
  I6 on a floored title, mean(A1) and mean(A2) differ by more than 3 %.
PASS (exit 0): every floored title meets its floor:
  bilinear mode (not *_MIPMAP_LINEAR): mean(B) >= mean(A) x 0.98
  trilinear mode (*_MIPMAP_LINEAR):    mean(B) >= mean(A) x 0.90 (the dither's cost band)
  Floored titles: TSE, RtCW x16, Quake III x16, Quake III x32, Quake II x32. Counter-Strike 1.6 is reported
  only (its cells climb run after run). UT99 is the control (I5).
Otherwise NOT-PASS (exit 1).

  python3 pairsum.py <step folder> [--state-file texmodes.json]
  python3 pairsum.py --selftest
"""
import csv
import json
import re
import sys
from pathlib import Path

ICD = {"A": "5599d4d24d7e7fbc561f6a105bb03372", "B": "db0685a67f7ca526e6b4404667665b00"}
GLIDE = "1a9c053b882edd6bbd012b5e774d1a4d"
ROUNDS = [("a1", "A"), ("b1", "B"), ("a2", "A"), ("b2", "B")]
TITLES = ["tse", "rt16", "q3_16", "q3_32", "cs", "ut", "q2"]
FLOORED = ["tse", "rt16", "q3_16", "q3_32", "q2"]
ARCHIVE_KEY = {"q2": "q2", "q3_16": "q3", "q3_32": "q3", "rt16": "rt16", "cs": "cs"}
NO_ICD = ("ut",)
MIN_MHZ = 1950
LINE = re.compile(r"\]\s+\[(\d+)/(\d+)\]\s+(\S+)\s+\S+\s+(\d+)x(\d+)x(\d+)\s+([0-9.]+) fps\s*$")
HEX = re.compile(r"^[0-9a-f]{32}$")


def mean(xs):
    return sum(xs) / len(xs) if xs else float("nan")


def judge(fps, rows, icdlog_b, archived):
    """fps[round][label] = float; rows[round][label] = dict|None. Returns (verdict, lines, problems, fails)."""
    prob, fail, out = [], [], []
    for rnd, _ in ROUNDS:
        if rnd not in fps:
            prob.append(f"I1 round {rnd} is missing")
    for rnd, arm in ROUNDS:
        for t in TITLES:
            for r in ("r1", "r2"):
                if f"{t}_{r}" not in fps.get(rnd, {}):
                    prob.append(f"I1 {rnd} {t}_{r}: no fps")
    seen = {"A": False, "B": False, "G": False}
    for rnd, arm in ROUNDS:
        for lab, row in (rows.get(rnd) or {}).items():
            if row is None:
                continue
            t = lab.rsplit("_", 1)[0]
            icd = (row.get("icd_md5") or "").strip().lower()
            gl = (row.get("glide3x_md5") or "").strip().lower()
            if t not in NO_ICD and HEX.match(icd):
                if icd != ICD[arm]:
                    prob.append(f"I2 {rnd} {lab}: ICD {icd[:8]}, not arm {arm}'s {ICD[arm][:8]}")
                else:
                    seen[arm] = True
            if HEX.match(gl):
                if gl != GLIDE:
                    prob.append(f"I2 {rnd} {lab}: Glide {gl[:8]}, not {GLIDE[:8]}")
                else:
                    seen["G"] = True
            mhz = (row.get("cpu_mhz") or "").strip()
            try:
                if mhz and float(mhz) < MIN_MHZ:
                    prob.append(f"I3 {rnd} {lab}: cpu_mhz {mhz} < {MIN_MHZ}")
            except ValueError:
                pass
    for k, v in seen.items():
        if not v:
            prob.append(f"I2 no row records {'Glide ' + GLIDE[:8] if k == 'G' else 'arm ' + k + ' ICD ' + ICD[k][:8]}")
    if "trilinear: RETROGL_TRILINEAR=dither" not in icdlog_b:
        prob.append("I4 the B rounds' ICD log has no `trilinear: RETROGL_TRILINEAR=dither` line")
    if "trilinear: RETROGL_TRILINEAR=0" in icdlog_b:
        prob.append("I4 a B context ran with RETROGL_TRILINEAR=0")
    if "[unknown value" in icdlog_b:
        prob.append("I4 an [unknown value note in the B ICD log")

    def runs(t, rnds):
        return [fps.get(rn, {}).get(f"{t}_{r}") for rn in rnds for r in ("r1", "r2")
                if fps.get(rn, {}).get(f"{t}_{r}") is not None]

    def mode(t):
        for rn, _ in ROUNDS:
            for r in ("r1", "r2", "warm"):
                m = ((rows.get(rn) or {}).get(f"{t}_{r}") or {}).get("texture_mode") or ""
                if m.strip():
                    return m.strip(), "row"
        a = archived.get(ARCHIVE_KEY.get(t, ""), "")
        return (a, "archived cfg") if a else ("", "none recorded")

    out.append(f"  {'title':7s} {'A1':>13s} {'A2':>13s} {'B1':>13s} {'B2':>13s} {'mean A':>7s} {'mean B':>7s} {'B-A':>7s}  mode -> rule")
    for t in TITLES:
        a, b = runs(t, ("a1", "a2")), runs(t, ("b1", "b2"))
        ma, mb = mean(a), mean(b)
        cols = [" ".join(f"{x:.1f}" for x in runs(t, (rn,))) for rn, _ in ROUNDS]
        d = (mb / ma - 1) * 100 if a and b else float("nan")
        m, src = mode(t)
        if t == "cs":
            rule = "reported only"
        elif t == "ut":
            rule = "I5 control (no ICD): |B-A| <= 3 %"
            if a and b and abs(d) > 3:
                prob.append(f"I5 UT99 Glide moved {d:+.2f} % between A and B")
        else:
            tri = m.upper().endswith("_MIPMAP_LINEAR")
            f = 0.90 if tri else 0.98
            rule = f"{m or 'no mode'} ({src}) -> B >= A x {f:.2f}"
            a1, a2 = mean(runs(t, ("a1",))), mean(runs(t, ("a2",)))
            if runs(t, ("a1",)) and runs(t, ("a2",)) and abs(a2 / a1 - 1) > 0.03:
                prob.append(f"I6 {t}: A1 {a1:.1f} vs A2 {a2:.1f} differ {abs(a2 / a1 - 1) * 100:.2f} % (> 3 %)")
            if a and b and mb < ma * f:
                fail.append(f"{t}: mean B {mb:.2f} < mean A {ma:.2f} x {f:.2f} = {ma * f:.2f}")
        out.append(f"  {t:7s} {cols[0]:>13s} {cols[1]:>13s} {cols[2]:>13s} {cols[3]:>13s} {ma:7.2f} {mb:7.2f} {d:+6.2f}%  {rule}")
    verdict = "INVALID" if prob else ("NOT-PASS" if fail else "PASS")
    return verdict, out, prob, fail


def last_rows(outdir, cells):
    rows = {}
    for c in cells:
        p = Path(outdir) / c[0] / "results.csv"
        try:
            rr = list(csv.DictReader(p.open(newline="", errors="replace")))
            rows[c[0]] = rr[-1] if rr else None
        except (OSError, csv.Error):
            rows[c[0]] = None
    return rows


def load(folder, archived_file):
    S = Path(folder)
    fps, rows, icdb = {}, {}, ""
    for rnd, arm in ROUNDS:
        log = S / f"round_{rnd}.log"
        if not log.exists():
            continue
        fps[rnd] = {}
        for ln in log.read_text(errors="replace").splitlines():
            m = LINE.search(ln)
            if m:
                fps[rnd][m.group(3)] = float(m.group(7))
        rows[rnd] = last_rows(S / f"round_{rnd}", json.load(open(S / f"cells_{rnd}.json")))
        if arm == "B" and (S / f"icdlog_{rnd}.log").exists():
            icdb += (S / f"icdlog_{rnd}.log").read_text(errors="replace")
    archived = json.load(open(archived_file)) if Path(archived_file).exists() else {}
    return fps, rows, icdb, archived


def selftest():
    def mk(vals):
        fps, rows = {}, {}
        for rnd, arm in ROUNDS:
            fps[rnd], rows[rnd] = {}, {}
            for t in TITLES:
                v = vals.get((t, arm), 100.0)
                for r in ("warm", "r1", "r2"):
                    fps[rnd][f"{t}_{r}"] = v
                    rows[rnd][f"{t}_{r}"] = {"icd_md5": "" if t == "ut" else ICD[arm], "glide3x_md5": GLIDE,
                                             "cpu_mhz": "2004",
                                             "texture_mode": "GL_LINEAR_MIPMAP_NEAREST" if t in ("rt16", "q3_16", "q3_32") else ""}
        return fps, rows
    il = "trilinear: RETROGL_TRILINEAR=dither (fxtrilin.h)"
    arch = {"q2": "GL_LINEAR_MIPMAP_LINEAR"}
    fps, rows = mk({})
    assert judge(fps, rows, il, arch)[0] == "PASS"
    # bilinear -1.5 % passes, -2.5 % fails; Quake II (trilinear by archive) -8 % passes, -11 % fails
    fps, rows = mk({("rt16", "B"): 98.5, ("q2", "B"): 92.0})
    assert judge(fps, rows, il, arch)[0] == "PASS"
    fps, rows = mk({("rt16", "B"): 97.5})
    v, _, _, f = judge(fps, rows, il, arch); assert v == "NOT-PASS" and "rt16" in f[0], f
    fps, rows = mk({("q2", "B"): 89.0})
    assert judge(fps, rows, il, arch)[0] == "NOT-PASS"
    # with no archive Quake II is bilinear (strict): -8 % fails
    fps, rows = mk({("q2", "B"): 92.0})
    assert judge(fps, rows, il, {})[0] == "NOT-PASS"
    # a row that logs trilinear gets the 0.90 band
    fps, rows = mk({("q3_32", "B"): 93.0})
    for rn, _ in ROUNDS:
        for r in ("warm", "r1", "r2"):
            rows[rn][f"q3_32_{r}"]["texture_mode"] = "GL_LINEAR_MIPMAP_LINEAR"
    assert judge(fps, rows, il, arch)[0] == "PASS"
    # CS is never judged
    fps, rows = mk({("cs", "B"): 50.0})
    assert judge(fps, rows, il, arch)[0] == "PASS"
    # INVALID cases
    fps, rows = mk({("ut", "B"): 96.0}); assert judge(fps, rows, il, arch)[0] == "INVALID"
    fps, rows = mk({}); fps["a2"] = {k: (96.0 if k.startswith("q3_16") else v) for k, v in fps["a2"].items()}
    assert any(p.startswith("I6") for p in judge(fps, rows, il, arch)[2])
    fps, rows = mk({}); rows["b1"]["q2_r1"]["icd_md5"] = ICD["A"]; assert judge(fps, rows, il, arch)[0] == "INVALID"
    fps, rows = mk({}); rows["a1"]["q2_r1"]["cpu_mhz"] = "1503"; assert judge(fps, rows, il, arch)[0] == "INVALID"
    fps, rows = mk({}); assert judge(fps, rows, "trilinear: RETROGL_TRILINEAR=0", arch)[0] == "INVALID"
    fps, rows = mk({}); del fps["b2"]["q2_r2"]; assert judge(fps, rows, il, arch)[0] == "INVALID"
    fps, rows = mk({}); del fps["a2"]; assert judge(fps, rows, il, arch)[0] == "INVALID"
    fps, rows = mk({}); rows["a1"]["rt16_r1"]["glide3x_md5"] = "d2c099dc" + "0" * 24
    assert judge(fps, rows, il, arch)[0] == "INVALID"
    print("pairsum.py selftest OK (14 cases)")
    return 0


def main(argv):
    if argv[1:] == ["--selftest"]:
        return selftest()
    folder = argv[1]
    af = argv[argv.index("--state-file") + 1] if "--state-file" in argv else str(Path(folder) / "texmodes.json")
    fps, rows, icdb, archived = load(folder, af)
    verdict, out, prob, fail = judge(fps, rows, icdb, archived)
    print("ICD 0.1.107-pgo124h deploy, paired in one boot: A 5599d4d2 (A1, A2) vs B db0685a6 (B1, B2); r1 r2 per round")
    print(f"archived texture modes: {json.dumps(archived)}")
    print("\n".join(out))
    for p in prob:
        print("PROBLEM " + p)
    for f in fail:
        print("FAIL " + f)
    print(f"RESULT: {verdict}")
    return {"PASS": 0, "NOT-PASS": 1, "INVALID": 2}[verdict]


if __name__ == "__main__":
    sys.exit(main(sys.argv))
