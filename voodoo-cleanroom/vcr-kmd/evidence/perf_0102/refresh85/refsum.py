#!/usr/bin/env python3
"""refsum.py - the verdict of the 85 Hz refresh A/B on .124 (perf_0102/refresh85, clean-room lane,
2027-01-02). Written BEFORE the run; README.md states the same rules, and the run does not change them.

Rounds A1, B1, A2, B2, in that order, in ONE clean boot. Same stack in every round (ICD 0.1.107-pgo124h
db0685a6, Glide 094k C 1a9c053b). The only difference is the games' process environment:
  A  FX_GLIDE_REFRESH_RATE unset: our ICD asks Glide for the highest rate the driver lists at the mode
     (1024x768: 100 Hz on .124's CPD-G200) - what the box does today;
  B  FX_GLIDE_REFRESH_RATE=85: our ICD asks for 85 Hz (the driver lists 1024x768 at 85, mode 153/85).
Each cell: a warm-up, then r1 and r2, which are timed. A title's value in an arm is the mean of that
arm's four timed runs. Benchmarks run vsync OFF (FX_GLIDE_SWAPINTERVAL=0), so this measures what the
extra scan-out of 100 Hz costs the chips' fill rate, not a vsync cap.

INVALID (exit 2), any one:
  I1 a timed cell has no fps line, or a round is missing;
  I2 a row names an ICD other than db0685a6 (UT99 loads none) or a Glide other than 1a9c053b, or no row
     records them;
  I3 a row's cpu_mhz is below 1950;
  I4 the refresh is not the arm's, by the kernel's own ring (round_<r>/ring_cfg5.txt[.xz]), the ICD log
     and the rows:
       - a round's ring is missing, or does not cover that round (its oldest entry is newer than the
         previous round's last one), or names another boot (boot_count) than A1's - one clean boot;
       - an A round's part of the ring has fewer 1024x768 mode sets @100 than it has ICD cells (12);
       - a B round's part of the ring has ANY 1024x768 mode set at a rate other than 85, or fewer @85
         than its ICD cells (12);
       - an A round's ICD log lacks `max 100 Hz (EnumDisplaySettings)`, or a B round's lacks
         `max 85 Hz (env)`;
       - a B row's engine tag lacks `FX_GLIDE_REFRESH_RATE=85`, or an A row's has it;
  I5 UT99 Glide (the control: our ICD is not in it, so the variable cannot reach it; its ini asks 85 Hz
     in both arms) moves more than 3 % between mean(A) and mean(B);
  I6 Quake III 1024x768x32 (the judged cell): mean(A1) and mean(A2) differ by more than 3 %.
PASS (exit 0): Quake III 1024x768x32 mean(B) >= mean(A) x 1.02 - pinning 85 Hz buys at least 2 % on the
  fill-bound 32-bit cell, i.e. scan-out is a measurable part of the 32-bit fill gap (R2(c)).
NOT-PASS (exit 1): otherwise - no 2 % gain.
Reported only: Quake III x16, RtCW x16, Quake II x32 - each with its B-A, marked `A1/A2 drift` when its
own A1 and A2 differ by more than 3 % (then its B-A is no reading).

  python3 refsum.py <step folder>
  python3 refsum.py --selftest
"""
import csv
import json
import lzma
import re
import sys
from pathlib import Path

ICD = "db0685a67f7ca526e6b4404667665b00"
GLIDE = "1a9c053b882edd6bbd012b5e774d1a4d"
ROUNDS = [("a1", "A"), ("b1", "B"), ("a2", "A"), ("b2", "B")]
TITLES = ["ut", "q3_32", "q3_16", "rt16", "q2"]
ICD_TITLES = ["q3_32", "q3_16", "rt16", "q2"]
JUDGED = "q3_32"
REPORTED = ["q3_16", "rt16", "q2"]
N_ICD_CELLS = 3 * len(ICD_TITLES)
MIN_MHZ = 1950
GAIN = 1.02
LINE = re.compile(r"\]\s+\[(\d+)/(\d+)\]\s+(\S+)\s+\S+\s+(\d+)x(\d+)x(\d+)\s+([0-9.]+) fps\s*$")
MODE = re.compile(r"\tmode \d+: (\d+)x(\d+)x(\d+)@(\d+)\s*$")
HEADER = re.compile(r"boot_count=(\d+).*next_seq=(\d+)")
HEX = re.compile(r"^[0-9a-f]{32}$")
ICDLOG_WANT = {"A": "max 100 Hz (EnumDisplaySettings)", "B": "max 85 Hz (env)"}


def mean(xs):
    return sum(xs) / len(xs) if xs else float("nan")


def parse_ring(text):
    """-> {"boot": int, "next": int, "entries": [(seq, rate or None, is_1024x768)]} or None."""
    m = HEADER.search(text.splitlines()[0] if text else "")
    if not m:
        return None
    ent = []
    for ln in text.splitlines()[1:]:
        f = ln.split("\t")
        if not f or not f[0].isdigit():
            continue
        mm = MODE.search(ln)
        ent.append((int(f[0]), int(mm.group(4)) if mm else None,
                    bool(mm) and mm.group(1) == "1024" and mm.group(2) == "768"))
    return {"boot": int(m.group(1)), "next": int(m.group(2)), "entries": ent}


def ring_checks(rings):
    """rings[round] = parse_ring() or None. Returns (problems, per-round {rate: count} at 1024x768)."""
    prob, counts, prev, boot = [], {}, 0, None
    for rnd, arm in ROUNDS:
        r = rings.get(rnd)
        if r is None:
            prob.append(f"I4 {rnd}: no kernel ring")
            continue
        if boot is None:
            boot = r["boot"]
        elif r["boot"] != boot:
            prob.append(f"I4 {rnd}: ring boot_count {r['boot']}, not A1's {boot} - not one boot")
        seqs = [s for s, _, _ in r["entries"]]
        if not seqs or min(seqs) > prev + 1:
            prob.append(f"I4 {rnd}: the ring does not cover the round (oldest {min(seqs) if seqs else '-'}, "
                        f"previous round ended at {prev})")
        seg = [(s, rate) for s, rate, is1024 in r["entries"] if prev < s <= r["next"] and is1024]
        c = {}
        for _, rate in seg:
            c[rate] = c.get(rate, 0) + 1
        counts[rnd] = c
        if arm == "A" and c.get(100, 0) < N_ICD_CELLS:
            prob.append(f"I4 {rnd} (A): {c.get(100, 0)} 1024x768 mode sets @100 < {N_ICD_CELLS} ICD cells")
        if arm == "B":
            other = {k: v for k, v in c.items() if k != 85}
            if other:
                prob.append(f"I4 {rnd} (B): 1024x768 mode sets at other rates: {other}")
            if c.get(85, 0) < N_ICD_CELLS:
                prob.append(f"I4 {rnd} (B): {c.get(85, 0)} 1024x768 mode sets @85 < {N_ICD_CELLS} ICD cells")
        prev = r["next"]
    return prob, counts


def judge(fps, rows, icdlogs, rings):
    prob, out = [], []
    for rnd, _ in ROUNDS:
        if rnd not in fps:
            prob.append(f"I1 round {rnd} is missing")
    for rnd, arm in ROUNDS:
        for t in TITLES:
            for r in ("r1", "r2"):
                if f"{t}_{r}" not in fps.get(rnd, {}):
                    prob.append(f"I1 {rnd} {t}_{r}: no fps")
    seen = {"icd": False, "glide": False}
    for rnd, arm in ROUNDS:
        for lab, row in (rows.get(rnd) or {}).items():
            if row is None:
                continue
            t = lab.rsplit("_", 1)[0]
            icd = (row.get("icd_md5") or "").strip().lower()
            gl = (row.get("glide3x_md5") or "").strip().lower()
            if t in ICD_TITLES and HEX.match(icd):
                if icd != ICD:
                    prob.append(f"I2 {rnd} {lab}: ICD {icd[:8]}, not {ICD[:8]}")
                else:
                    seen["icd"] = True
            if HEX.match(gl):
                if gl != GLIDE:
                    prob.append(f"I2 {rnd} {lab}: Glide {gl[:8]}, not {GLIDE[:8]}")
                else:
                    seen["glide"] = True
            mhz = (row.get("cpu_mhz") or "").strip()
            try:
                if mhz and float(mhz) < MIN_MHZ:
                    prob.append(f"I3 {rnd} {lab}: cpu_mhz {mhz} < {MIN_MHZ}")
            except ValueError:
                pass
            tagged = "FX_GLIDE_REFRESH_RATE=85" in (row.get("engine") or "")
            if arm == "B" and not tagged:
                prob.append(f"I4 {rnd} {lab}: B row's engine tag lacks FX_GLIDE_REFRESH_RATE=85")
            if arm == "A" and tagged:
                prob.append(f"I4 {rnd} {lab}: A row's engine tag has FX_GLIDE_REFRESH_RATE=85")
    if not seen["icd"]:
        prob.append(f"I2 no row records ICD {ICD[:8]}")
    if not seen["glide"]:
        prob.append(f"I2 no row records Glide {GLIDE[:8]}")
    for rnd, arm in ROUNDS:
        if ICDLOG_WANT[arm] not in (icdlogs.get(rnd) or ""):
            prob.append(f"I4 {rnd} ({arm}): the ICD log lacks `{ICDLOG_WANT[arm]}`")
    rp, counts = ring_checks(rings)
    prob += rp

    def runs(t, rnds):
        return [fps.get(rn, {}).get(f"{t}_{r}") for rn in rnds for r in ("r1", "r2")
                if fps.get(rn, {}).get(f"{t}_{r}") is not None]

    out.append("  1024x768 mode sets in each round's part of the kernel ring (rate: count): " +
               "; ".join(f"{rn} {dict(sorted(counts.get(rn, {}).items()))}" for rn, _ in ROUNDS))
    out.append(f"  {'title':6s} {'A1':>11s} {'A2':>11s} {'B1':>11s} {'B2':>11s} {'mean A':>7s} {'mean B':>7s} {'B-A':>7s}  rule")
    verdict_fail = None
    for t in TITLES:
        a, b = runs(t, ("a1", "a2")), runs(t, ("b1", "b2"))
        ma, mb = mean(a), mean(b)
        cols = [" ".join(f"{x:.1f}" for x in runs(t, (rn,))) for rn, _ in ROUNDS]
        d = (mb / ma - 1) * 100 if a and b else float("nan")
        a1, a2 = mean(runs(t, ("a1",))), mean(runs(t, ("a2",)))
        drift = bool(runs(t, ("a1",)) and runs(t, ("a2",)) and abs(a2 / a1 - 1) > 0.03)
        if t == "ut":
            rule = "I5 control: |B-A| <= 3 %"
            if a and b and abs(d) > 3:
                prob.append(f"I5 UT99 Glide moved {d:+.2f} % between A and B")
        elif t == JUDGED:
            rule = f"JUDGED: PASS if B >= A x {GAIN:.2f}"
            if drift:
                prob.append(f"I6 {t}: A1 {a1:.1f} vs A2 {a2:.1f} differ {abs(a2 / a1 - 1) * 100:.2f} % (> 3 %)")
            if a and b and mb < ma * GAIN:
                verdict_fail = f"{t}: mean B {mb:.2f} < mean A {ma:.2f} x {GAIN:.2f} = {ma * GAIN:.2f}"
        else:
            rule = "reported only" + (" - A1/A2 drift > 3 %, no reading" if drift else "")
        out.append(f"  {t:6s} {cols[0]:>11s} {cols[1]:>11s} {cols[2]:>11s} {cols[3]:>11s} {ma:7.2f} {mb:7.2f} {d:+6.2f}%  {rule}")
    verdict = "INVALID" if prob else ("NOT-PASS" if verdict_fail else "PASS")
    return verdict, out, prob, [verdict_fail] if verdict_fail else []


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


def read_ring(d):
    for name in ("ring_cfg5.txt", "ring_cfg5.txt.xz"):
        p = Path(d) / name
        if p.exists():
            raw = lzma.decompress(p.read_bytes()) if name.endswith(".xz") else p.read_bytes()
            return parse_ring(raw.decode("ascii", "replace"))
    return None


def load(folder):
    S = Path(folder)
    fps, rows, icdlogs, rings = {}, {}, {}, {}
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
        p = S / f"icdlog_{rnd}.log"
        icdlogs[rnd] = p.read_text(errors="replace") if p.exists() else ""
        rings[rnd] = read_ring(S / f"round_{rnd}")
    return fps, rows, icdlogs, rings


def selftest():
    def ring(boot, start, nxt, rate, n):
        lines = [f"#vcrlog boot_count={boot} version=1 entries=16384 next_seq={nxt} created=0"]
        for s in range(start, nxt + 1):     # the round's own mode sets are its last n entries
            m = f"mode 153: 1024x768x32@{rate}" if s > nxt - n else "mode 159: 1280x1024x32@85"
            lines.append(f"{s}\t1\t1\t2\t300\t848\t0\t0\t0\t0\t{m}")
        return parse_ring("\n".join(lines))

    def mk(vals=None):
        vals = vals or {}
        fps, rows, logs, rings = {}, {}, {}, {}
        for i, (rnd, arm) in enumerate(ROUNDS):
            fps[rnd], rows[rnd] = {}, {}
            for t in TITLES:
                v = vals.get((t, rnd), vals.get((t, arm), 100.0))
                for r in ("warm", "r1", "r2"):
                    fps[rnd][f"{t}_{r}"] = v
                    tag = "[env FX_GLIDE_SWAPINTERVAL=0 FX_GLIDE_REFRESH_RATE=" + ("85" if arm == "B" else "") + "]"
                    rows[rnd][f"{t}_{r}"] = {"icd_md5": "" if t == "ut" else ICD, "glide3x_md5": GLIDE,
                                             "cpu_mhz": "2004", "engine": "x " + tag}
            logs[rnd] = "fxBestRefresh: 1024x768 " + ICDLOG_WANT[arm] + " -> GR_REFRESH enum 6"
            rings[rnd] = ring(230, 1 if i == 0 else i * 100 + 1 - 50, (i + 1) * 100,
                              100 if arm == "A" else 85, 24)
        return fps, rows, logs, rings

    def v(*a):
        return judge(*a)[0]
    assert v(*mk({("q3_32", "B"): 102.0})) == "PASS"
    assert v(*mk({("q3_32", "B"): 101.9})) == "NOT-PASS"
    assert v(*mk({("q3_32", "B"): 97.0})) == "NOT-PASS"
    # reported titles never decide
    assert v(*mk({("q3_32", "B"): 103.0, ("q2", "B"): 80.0})) == "PASS"
    # I5 control moved, I6 judged-cell drift
    assert v(*mk({("q3_32", "B"): 103.0, ("ut", "B"): 96.0})) == "INVALID"
    f, r, l, g = mk({("q3_32", "B"): 103.0, ("q3_32", "a2"): 96.0})
    assert any(p.startswith("I6") for p in judge(f, r, l, g)[2])
    # a drifting reported title is flagged, not INVALID
    f, r, l, g = mk({("q3_32", "B"): 103.0, ("rt16", "a2"): 90.0})
    vv, out, _, _ = judge(f, r, l, g); assert vv == "PASS" and any("drift" in o for o in out)
    # I4: a B round whose ring shows a 100 Hz set; an A round with no 100 Hz sets; a missing ring;
    # a ring of another boot; a ring that does not reach back to the round's start
    f, r, l, g = mk({("q3_32", "B"): 103.0}); g["b1"] = ring(230, 51, 200, 100, 24); assert v(f, r, l, g) == "INVALID"
    f, r, l, g = mk({("q3_32", "B"): 103.0}); g["a2"] = ring(230, 151, 300, 85, 24); assert v(f, r, l, g) == "INVALID"
    f, r, l, g = mk({("q3_32", "B"): 103.0}); g["b2"] = None; assert v(f, r, l, g) == "INVALID"
    f, r, l, g = mk({("q3_32", "B"): 103.0}); g["a2"] = ring(231, 151, 300, 100, 24); assert v(f, r, l, g) == "INVALID"
    f, r, l, g = mk({("q3_32", "B"): 103.0}); g["b2"] = ring(230, 350, 400, 85, 24); assert v(f, r, l, g) == "INVALID"
    # I4: B ICD log without (env); an A row tagged 85; a B row untagged
    f, r, l, g = mk({("q3_32", "B"): 103.0}); l["b2"] = "max 100 Hz (EnumDisplaySettings)"; assert v(f, r, l, g) == "INVALID"
    f, r, l, g = mk({("q3_32", "B"): 103.0}); r["a1"]["q2_r1"]["engine"] = "[env FX_GLIDE_REFRESH_RATE=85]"; assert v(f, r, l, g) == "INVALID"
    f, r, l, g = mk({("q3_32", "B"): 103.0}); r["b1"]["ut_r1"]["engine"] = "[env FX_GLIDE_SWAPINTERVAL=0]"; assert v(f, r, l, g) == "INVALID"
    # I1 / I2 / I3
    f, r, l, g = mk({("q3_32", "B"): 103.0}); del f["b2"]["q2_r2"]; assert v(f, r, l, g) == "INVALID"
    f, r, l, g = mk({("q3_32", "B"): 103.0}); del f["a2"]; assert v(f, r, l, g) == "INVALID"
    f, r, l, g = mk({("q3_32", "B"): 103.0}); r["b1"]["q3_16_r1"]["icd_md5"] = "5599d4d2" + "0" * 24; assert v(f, r, l, g) == "INVALID"
    f, r, l, g = mk({("q3_32", "B"): 103.0}); r["a1"]["rt16_r1"]["glide3x_md5"] = "d2c099dc" + "0" * 24; assert v(f, r, l, g) == "INVALID"
    f, r, l, g = mk({("q3_32", "B"): 103.0}); r["a1"]["q2_r1"]["cpu_mhz"] = "1503"; assert v(f, r, l, g) == "INVALID"
    print("refsum.py selftest OK (20 cases)")
    return 0


def main(argv):
    if argv[1:] == ["--selftest"]:
        return selftest()
    fps, rows, icdlogs, rings = load(argv[1])
    verdict, out, prob, fail = judge(fps, rows, icdlogs, rings)
    print("85 Hz refresh A/B on .124, one boot: A = the ICD's own pick (1024x768 @100) A1 A2, "
          "B = FX_GLIDE_REFRESH_RATE=85 B1 B2; cfg 5, vsync off; r1 r2 per round")
    print("\n".join(out))
    for p in prob:
        print("PROBLEM " + p)
    for f in fail:
        print("FAIL " + f)
    print(f"RESULT: {verdict}")
    return {"PASS": 0, "NOT-PASS": 1, "INVALID": 2}[verdict]


if __name__ == "__main__":
    sys.exit(main(sys.argv))
