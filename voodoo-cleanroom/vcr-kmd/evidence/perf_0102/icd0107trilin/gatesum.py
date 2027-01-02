#!/usr/bin/env python3
"""gatesum.py - the verdict of the ICD 0.1.107 gate on .124 (perf_0102/icd0107trilin, clean-room lane,
2027-01-02). WRITTEN BEFORE THE RUN; README.md "Decision" states the same rules in prose, and the run
does not change them.

    gatesum.py <step dir> [--state deployed|old]    the verdict, from the step's files
    gatesum.py --selftest                            synthetic runs through every rule

ARMS: A = 0.1.106-pgo124h 5599d4d2, B = 0.1.107-pgo124h db0685a6, Z = B with RETROGL_TRILINEAR=0.
INPUT (what run_step.sh leaves): pieces.txt and cells_<piece>.json (checks/mkcells.py); for each piece
round_<piece>.log (v56k_aa_round.py's log), round_<piece>/<cell>/results.csv and icdlog_<piece>.log
(C:\\retrogl.log after the piece, icdlog.py fetch); framecmp.txt (perf_1220/trilist/framecmp.py over
the shots); hwprofile.txt (HWPROFILE JSON before the first piece).

PROBLEMS - the data is not whole or not right; any one makes RESULT: INVALID:
  P1  a piece has no log, or a timed cell of it printed no fps line;
  P2  a timed cell's results.csv row names an ICD other than its arm's (icd_md5; UT99 loads no ICD and is
      exempt), or a Glide other than the box's system32 one (glide3x_md5) - a row with no md5 is a note,
      but a piece none of whose ICD rows names its arm's ICD is a problem;
  P3  an ICD log of a piece (or of a shot: q3_A q3_Ar q3_Z rt_A rt_Ar nearest, q3_B q3_Ad rt_B dither) that loads our ICD has no "trilinear: RETROGL_TRILINEAR=" line, or has one
      other than its arm's: A and Z "=0 (fxtrilin.h) - a *_MIPMAP_LINEAR request is drawn from the
      nearest mip level", B "=dither (fxtrilin.h) - a *_MIPMAP_LINEAR request is drawn with the chip's
      LOD dither", with no "[unknown value" note;
  P4  a trilinear cell's row records a texture_mode other than GL_LINEAR_MIPMAP_LINEAR (Quake III, RtCW);
  P5  the CPU: HWPROFILE's cpu.mhz below 1950, or a row's cpu_mhz below 1950 (2026-12-31: a cooler
      failure left the BIOS at a 100 MHz bus, 1503 MHz, and every floor measured at 2004 MHz was
      wrong);
  P6  box drift: UT99 Glide (no ICD, the same files in every arm) B mean differs from A mean by more than
      3 %;
  P7  a shot label has no framecmp line, or a shot pair's control (A against A repeated) differs by
      more than SAME_PX pixels: the method cannot tell "same" here.

THE ANSWER (only when there are no problems):
  F1  THE DITHER REACHES THE CHIP: Quake III x32 frozen frame A vs B differs by >= Q3_DIFF_PX pixels and
      RtCW x16 A vs B by >= RT_DIFF_PX (cull3 measured 151,395 and 29,393: perf_1219/trilin);
  F2  THE OPT-OUT IS 0.1.106's PICTURE: Quake III x32 A vs Z differs by <= SAME_PX;
  F3  0.1.107's DITHER IS 0.1.106's DITHER: Quake III x32 A with RETROGL_TRILINEAR=dither vs B <= SAME_PX;
  S1  NO REGRESSION WHERE THE DEFAULT DOES NOT APPLY: for the bilinear-pinned smoke cells (Quake II x32,
      Quake III x16 and x32, RtCW x16) B mean >= A min x 0.99;
  S2  THE DITHER'S COST STAYS IN ITS MEASURED BAND: for the trilinear cells (RtCW x16, x32, Quake III x32)
      and Serious Sam TSE (its own filtering), B mean >= A mean x 0.90 (cull3: -1.5 to -8.6 %);
  S3  THE OPT-OUT COSTS NOTHING: on the trilinear cells, Z mean >= A min x 0.99;
  Counter-Strike 1.6 is REPORTED only (its cells climb run after run, deploy0106pgo/smoke_check.py).
  PASS = F1-F3 and S1-S3 all hold: 0.1.107 may replace 0.1.106-pgo124h as the ship candidate (the
  user's decision, not this step's). NOT-PASS otherwise, with every failed rule named.

Exit: 0 PASS, 1 NOT-PASS, 2 INVALID.
"""
import csv
import json
import re
import sys
import tempfile
from pathlib import Path

ARM_ICD = {"A": "5599d4d24d7e7fbc561f6a105bb03372",      # 0.1.106-pgo124h
           "B": "db0685a67f7ca526e6b4404667665b00",      # 0.1.107-pgo124h
           "Z": "db0685a67f7ca526e6b4404667665b00"}      # B, RETROGL_TRILINEAR=0
GLIDE = {"deployed": "1a9c053b882edd6bbd012b5e774d1a4d",  # 094k C (deploy0106pgo)
         "old": "d2c099dcec69fad30b6aace6d3eecf5f"}       # 094g C (0.1.100 + 094g)
TRI_NEAR = ("trilinear: RETROGL_TRILINEAR=0 (fxtrilin.h) - a *_MIPMAP_LINEAR request is drawn from "
            "the nearest mip level")
TRI_DITH = ("trilinear: RETROGL_TRILINEAR=dither (fxtrilin.h) - a *_MIPMAP_LINEAR request is drawn "
            "with the chip's LOD dither")
ARM_TRI = {"A": TRI_NEAR, "B": TRI_DITH, "Z": TRI_NEAR}
NO_ICD = {"ut"}
BILINEAR = ["q2", "q3_16", "q3_32", "rt16"]
TRILINEAR = ["rt16t", "rt32t", "q3t32"]
OWN_FILTER = ["tse"]
REPORTED = ["cs"]
MIN_MHZ = 1950
DRIFT = 0.03
SAME_PX = 1000
Q3_DIFF_PX = 20000
RT_DIFF_PX = 5000
# framecmp pairs: (name, label a, label b)
SHOTS = [("q3_ab", "q3_A", "q3_B"), ("q3_aa", "q3_A", "q3_Ar"), ("q3_az", "q3_A", "q3_Z"),
         ("q3_db", "q3_Ad", "q3_B"), ("rt_ab", "rt_A", "rt_B"), ("rt_aa", "rt_A", "rt_Ar")]
# each shot's expected trilinear line (its ICD log, icdlog_shot_<label>.log)
SHOT_TRI = {"q3_A": TRI_NEAR, "q3_Ar": TRI_NEAR, "q3_B": TRI_DITH, "q3_Z": TRI_NEAR, "q3_Ad": TRI_DITH,
            "rt_A": TRI_NEAR, "rt_Ar": TRI_NEAR, "rt_B": TRI_DITH}
LINE = re.compile(r"\]\s+\[(\d+)/(\d+)\]\s+(\S+)\s+\S+\s+(\d+)x(\d+)x(\d+)\s+([0-9.]+) fps\s*$")
FC = re.compile(r"^(\S+) vs (\S+): (\d+) pixel\(s\) differ in (\d+) of (\d+) rows compared")
HEX = re.compile(r"^[0-9a-f]{32}$")


def pieces(d):
    out = []
    for ln in (d / "pieces.txt").read_text().splitlines():
        if ln.strip() and not ln.startswith("#"):
            p, arm, reboot, cf = ln.split()
            out.append((p, arm, reboot == "1", json.loads((d / cf).read_text())))
    return out


def last_row(path):
    try:
        rows = list(csv.DictReader(Path(path).open(newline="", errors="replace")))
    except (OSError, csv.Error):
        return None
    return rows[-1] if rows else None


def split(label):
    """'q3_16_b2' -> ('q3_16', 'b2'); 'rt16t_warm' -> ('rt16t', 'warm')."""
    t, _, run = label.rpartition("_")
    return t, run


def judge(d, state):
    problems, notes = [], []
    fps = {}            # (title, arm) -> [fps]
    glide = GLIDE[state]
    hw = d / "hwprofile.txt"
    try:
        mhz = int(json.loads(hw.read_text())["cpu"]["mhz"])
        if mhz < MIN_MHZ:
            problems.append(f"P5 HWPROFILE cpu.mhz {mhz} < {MIN_MHZ} (the box is not the one the baselines knew)")
    except (OSError, ValueError, KeyError, TypeError):
        problems.append("P5 no readable hwprofile.txt (cpu.mhz)")
    for piece, arm, _, cells in pieces(d):
        log = d / f"round_{piece}.log"
        if not log.is_file():
            problems.append(f"P1 {piece}: no round log")
            continue
        got = {}
        for ln in log.read_text(errors="replace").splitlines():
            m = LINE.search(ln)
            if m:
                got[m.group(3)] = float(m.group(7))
        loads_icd = any(split(c[0])[0] not in NO_ICD for c in cells)
        seen = False
        for c in cells:
            lab = c[0]
            t, run = split(lab)
            if run == "warm":
                continue
            if lab not in got:
                problems.append(f"P1 {piece}/{lab}: no fps line")
                continue
            fps.setdefault((t, arm), []).append(got[lab])
            row = last_row(d / f"round_{piece}" / lab / "results.csv")
            if row is None:
                notes.append(f"{piece}/{lab}: no results.csv row")
                continue
            icd = (row.get("icd_md5") or "").strip().lower()
            gl = (row.get("glide3x_md5") or "").strip().lower()
            if t not in NO_ICD:
                if HEX.match(icd):
                    if icd != ARM_ICD[arm]:
                        problems.append(f"P2 {piece}/{lab}: ICD {icd[:8]}, arm {arm} is {ARM_ICD[arm][:8]}")
                    else:
                        seen = True
                else:
                    notes.append(f"{piece}/{lab}: the row records no ICD md5")
            if HEX.match(gl) and gl != glide:
                problems.append(f"P2 {piece}/{lab}: Glide {gl[:8]}, the box's system32 one is {glide[:8]}")
            if t in TRILINEAR:
                tm = (row.get("texture_mode") or "").strip()
                if tm != "GL_LINEAR_MIPMAP_LINEAR":
                    problems.append(f"P4 {piece}/{lab}: texture_mode {tm or '(none)'}, not GL_LINEAR_MIPMAP_LINEAR")
            try:
                rm = int(float(row.get("cpu_mhz") or 0))
                if 0 < rm < MIN_MHZ:
                    problems.append(f"P5 {piece}/{lab}: cpu_mhz {rm} < {MIN_MHZ}")
            except ValueError:
                pass
        if loads_icd and not seen:
            problems.append(f"P2 {piece}: no row names arm {arm}'s ICD {ARM_ICD[arm][:8]}")
        if loads_icd:
            il = d / f"icdlog_{piece}.log"
            lines = [ln.strip() for ln in il.read_text(errors="replace").splitlines()
                     if "trilinear: RETROGL_TRILINEAR=" in ln] if il.is_file() else []
            if not lines:
                problems.append(f"P3 {piece}: no 'trilinear:' line in icdlog_{piece}.log")
            for ln in lines:
                if not ln.endswith(ARM_TRI[arm]) or "[unknown value" in ln:
                    problems.append(f"P3 {piece}: arm {arm} logged '{ln[:110]}'")
    for lab, want in SHOT_TRI.items():
        il = d / f"icdlog_shot_{lab}.log"
        lines = [ln.strip() for ln in il.read_text(errors="replace").splitlines()
                 if "trilinear: RETROGL_TRILINEAR=" in ln] if il.is_file() else []
        if not lines:
            problems.append(f"P3 shot {lab}: no 'trilinear:' line in icdlog_shot_{lab}.log")
        for ln in lines:
            if not ln.endswith(want) or "[unknown value" in ln:
                problems.append(f"P3 shot {lab}: logged '{ln[:110]}'")
    mean = lambda v: sum(v) / len(v)
    ua, ub = fps.get(("ut", "A")), fps.get(("ut", "B"))
    if ua and ub and abs(mean(ub) / mean(ua) - 1) > DRIFT:
        problems.append(f"P6 UT99 Glide (no ICD) moved {100 * (mean(ub) / mean(ua) - 1):+.2f} % between "
                        f"arms (> {100 * DRIFT:.0f} %): the box drifted")
    fc = {}
    fct = d / "framecmp.txt"
    for ln in (fct.read_text().splitlines() if fct.is_file() else []):
        m = FC.match(ln.strip())
        if m:
            fc[(m.group(1), m.group(2))] = (int(m.group(3)), int(m.group(5)))
    px = {}
    for name, a, b in SHOTS:
        if (a, b) not in fc:
            problems.append(f"P7 no framecmp line '{a} vs {b}'")
        else:
            px[name] = fc[(a, b)][0]
    for ctl in ("q3_aa", "rt_aa"):
        if ctl in px and px[ctl] > SAME_PX:
            problems.append(f"P7 the control {ctl} differs by {px[ctl]} px (> {SAME_PX}): 'same' cannot be told")

    report, fails = [], []

    def line(t, a, b, rule):
        av, bv = fps.get((t, a)), fps.get((t, b))
        if not av or not bv:
            return None
        d_ = 100 * (mean(bv) / mean(av) - 1)
        report.append(f"  {t:6s} {a} {' '.join(f'{x:g}' for x in av):24s} {b} {' '.join(f'{x:g}' for x in bv):24s}"
                      f" {b}-{a} {d_:+6.2f} %  {rule}")
        return av, bv

    for t in BILINEAR:
        r = line(t, "A", "B", "S1 B mean >= A min x 0.99")
        if r and mean(r[1]) < min(r[0]) * 0.99:
            fails.append(f"S1 {t}: B mean {mean(r[1]):.2f} < A min {min(r[0])} x 0.99")
    for t in TRILINEAR + OWN_FILTER:
        r = line(t, "A", "B", "S2 B mean >= A mean x 0.90")
        if r and mean(r[1]) < mean(r[0]) * 0.90:
            fails.append(f"S2 {t}: B mean {mean(r[1]):.2f} < A mean {mean(r[0]):.2f} x 0.90")
    for t in TRILINEAR:
        r = line(t, "A", "Z", "S3 Z mean >= A min x 0.99")
        if r and mean(r[1]) < min(r[0]) * 0.99:
            fails.append(f"S3 {t}: Z mean {mean(r[1]):.2f} < A min {min(r[0])} x 0.99")
    for t in REPORTED + ["ut"]:
        line(t, "A", "B", "reported only" if t in REPORTED else "P6 control (no ICD)")
    if px.get("q3_ab", 0) < Q3_DIFF_PX:
        fails.append(f"F1 Quake III x32 A vs B differs by {px.get('q3_ab')} px (< {Q3_DIFF_PX}): no dither seen")
    if px.get("rt_ab", 0) < RT_DIFF_PX:
        fails.append(f"F1 RtCW x16 A vs B differs by {px.get('rt_ab')} px (< {RT_DIFF_PX}): no dither seen")
    if px.get("q3_az", SAME_PX + 1) > SAME_PX:
        fails.append(f"F2 Quake III x32 A vs Z differs by {px.get('q3_az')} px (> {SAME_PX}): the opt-out is not 0.1.106's picture")
    if px.get("q3_db", SAME_PX + 1) > SAME_PX:
        fails.append(f"F3 Quake III x32 A+dither vs B differs by {px.get('q3_db')} px (> {SAME_PX})")
    return problems, fails, report, notes, px


def main(argv):
    if len(argv) >= 2 and argv[1] == "--selftest":
        return selftest()
    if len(argv) < 2:
        raise SystemExit(__doc__)
    d = Path(argv[1])
    state = "deployed"
    if "--state" in argv:
        state = argv[argv.index("--state") + 1]
    problems, fails, report, notes, px = judge(d, state)
    print(f"ICD 0.1.107 gate (box state {state}): A 0.1.106-pgo124h 5599d4d2, B 0.1.107-pgo124h db0685a6, Z = B RETROGL_TRILINEAR=0")
    print("fps (timed runs):")
    print("\n".join(report) or "  (none)")
    print("frames (pixels differing): " + ", ".join(f"{k} {v}" for k, v in px.items()))
    for n in notes:
        print("note: " + n)
    if problems:
        print("PROBLEMS:")
        print("\n".join("  " + p for p in problems))
        print("RESULT: INVALID")
        return 2
    if fails:
        print("ANSWER: NOT-PASS")
        print("\n".join("  " + f for f in fails))
        print("RESULT: VALID, NOT-PASS")
        return 1
    print("ANSWER: PASS - the dither reaches the chip, the opt-out is 0.1.106's picture, no regression where the "
          "default does not apply, the dither's cost within 10 %")
    print("RESULT: VALID, PASS")
    return 0


# ---- selftest: synthetic step directories through every rule -------------------------------------------
def _fake(d, tweak=None):
    import subprocess
    here = Path(__file__).resolve().parent
    subprocess.run([sys.executable, "-B", str(here / "checks" / "mkcells.py"), "--write", str(d)],
                   check=True, capture_output=True)
    (d / "hwprofile.txt").write_text(json.dumps({"cpu": {"mhz": 2004}}))
    base = {"tse": 49, "rt16": 100, "q3_16": 155, "q3_32": 122, "cs": 130, "ut": 65, "q2": 173,
            "rt16t": 100, "rt32t": 66, "q3t32": 133}
    cost = {"rt16t": 0.976, "rt32t": 0.914, "q3t32": 0.985}
    hdr = ["icd_md5", "glide3x_md5", "texture_mode", "cpu_mhz"]
    for piece, arm, _, cells in pieces(d):
        lines = []
        for i, c in enumerate(cells, 1):
            t, run = split(c[0])
            f = base[t] * (cost.get(t, 1) if arm == "B" else 1)
            if tweak:
                f = tweak(piece, arm, t, run, f)
            if f is not None:
                lines.append(f"[00:00:00]   [{i}/{len(cells)}] {c[0]:14s} x {c[2]}x{c[3]}  {f:.1f} fps")
            rd = d / f"round_{piece}" / c[0]
            rd.mkdir(parents=True, exist_ok=True)
            tm = "GL_LINEAR_MIPMAP_LINEAR" if t in TRILINEAR else "GL_LINEAR_MIPMAP_NEAREST"
            with (rd / "results.csv").open("w", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(hdr)
                w.writerow(["" if t in NO_ICD else ARM_ICD[arm], GLIDE["deployed"], tm, 2004])
        (d / f"round_{piece}.log").write_text("\n".join(lines) + "\n")
        (d / f"icdlog_{piece}.log").write_text(f"### DllMain PROCESS_ATTACH\n{ARM_TRI[arm]}\n")
    for lab, want in SHOT_TRI.items():
        (d / f"icdlog_shot_{lab}.log").write_text(want + "\n")
    fcl = {"q3_ab": 151395, "q3_aa": 209, "q3_az": 0, "q3_db": 0, "rt_ab": 29393, "rt_aa": 0}
    (d / "framecmp.txt").write_text("".join(
        f"{a} vs {b}: {fcl[n]} pixel(s) differ in 5 of 730 rows compared (1024x768)\n" for n, a, b in SHOTS))


def selftest():
    cases = []

    def case(name, want, tweak=None, post=None):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            _fake(d, tweak)
            if post:
                post(d)
            problems, fails, *_ = judge(d, "deployed")
            got = 2 if problems else 1 if fails else 0
            cases.append((name, got == want, got, want, (problems + fails)[:2]))

    case("pass", 0)
    case("trilinear cost 12 % -> S2", 1, lambda p, a, t, r, f: f * 0.9 if a == "B" and t == "rt32t" else f)
    case("bilinear regression 2 % -> S1", 1, lambda p, a, t, r, f: f * 0.98 if a == "B" and t == "q2" else f)
    case("opt-out slow -> S3", 1, lambda p, a, t, r, f: f * 0.97 if a == "Z" else f)
    case("missing fps -> P1", 2, lambda p, a, t, r, f: None if p == "smoke_b" and r == "b2" and t == "q2" else f)
    case("box drift -> P6", 2, lambda p, a, t, r, f: f * 0.9 if a == "B" and t == "ut" else f)
    case("slow CPU -> P5", 2, post=lambda d: (d / "hwprofile.txt").write_text(json.dumps({"cpu": {"mhz": 1503}})))

    def wrong_mode(d):
        (d / "icdlog_tri_b_q3t32.log").write_text(TRI_NEAR + "\n")
    case("B logged nearest -> P3", 2, post=wrong_mode)
    case("shot B logged nearest -> P3", 2, post=lambda d: (d / "icdlog_shot_q3_B.log").write_text(TRI_NEAR + "\n"))

    def no_dither(d):
        t = (d / "framecmp.txt").read_text().replace("151395 pixel", "12 pixel")
        (d / "framecmp.txt").write_text(t)
    case("no dither in the frame -> F1", 1, post=no_dither)

    def wrong_icd(d):
        p = d / "round_tri_b_rt16t" / "rt16t_b1" / "results.csv"
        p.write_text(p.read_text().replace(ARM_ICD["B"], ARM_ICD["A"]))
    case("B row drawn by A -> P2", 2, post=wrong_icd)

    def bilinear_tri(d):
        p = d / "round_tri_a1_q3t32" / "q3t32_a1" / "results.csv"
        p.write_text(p.read_text().replace("GL_LINEAR_MIPMAP_LINEAR", "GL_LINEAR_MIPMAP_NEAREST"))
    case("trilinear cell ran bilinear -> P4", 2, post=bilinear_tri)
    ok = all(c[1] for c in cases)
    for name, good, got, want, why in cases:
        print(f"{'ok  ' if good else 'FAIL'} {name}: exit {got} (want {want}) {why if not good else ''}")
    print("SELFTEST OK" if ok else "SELFTEST FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
