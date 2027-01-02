#!/usr/bin/env python3
"""gatesum.py - the verdict of the W-buffer step on .124 (perf_0102/wbuf16, clean-room lane, 2027-01-02).
WRITTEN BEFORE ANY RUN; README.md "Decision rules" states the same rules in prose, and a run does not
change them.

    gatesum.py <step dir> [--state deployed|old]    the verdict, from the step's files
    gatesum.py --selftest                            synthetic runs through every rule

ARMS: Z = 0.1.106-wbuf16 584e701b, RETROGL_WBUFFER unset; W = the same DLL, RETROGL_WBUFFER=1;
A = 0.1.106-pgo124h 5599d4d2 (the box's ICD; one reference frame, never an fps arm).
INPUT (what run_step.sh leaves): pieces.txt, shots.txt, cells_<piece>.json (checks/mkcells.py); for each
piece round_<piece>.log, round_<piece>/<cell>/results.csv and icdlog_<piece>.log; for each shot
shots/<label>/run.json and icdlog_shot_<label>.log; framecmp.txt; hwprofile.txt; look.txt (written by
whoever LOOKS at the frames, after the run - see README.md).

PROBLEMS - the data is not whole or not right; any one makes RESULT: INVALID:
  P1  a piece has no log, or a timed cell printed no fps line;
  P2  a row names an ICD other than 584e701b, or a Glide other than the box's system32 one; or a piece
      none of whose rows names 584e701b;
  P3  an ICD log of a piece or of a Z/W shot has no "wbuffer: RETROGL_WBUFFER=" line, or one that is not
      its arm's: Z "=0 (fxwbuf.h) - the Z-buffer (0.1.106)", W "=1 (fxwbuf.h) - the W-buffer:" (a W line
      giving any other reason - 24-bit depth, 32-bit colour, AA, FX_GLIDE_BPP - means W was not tested);
      an "[unknown value" note always counts as wrong; an A shot's log HAS a wbuffer line (the ICD was
      not 5599d4d2);
  P5  HWPROFILE cpu.mhz, or a row's cpu_mhz, below 1950;
  P6  box drift: a title's Z2 differs from its Z1 by more than 3 %;
  P7  a Quake III or RtCW view: a shot has no run.json, is not still (still_rows false), has no
      framecmp line, or its control Z vs Zr differs by more than SAME_PX (the method cannot tell
      "same" there). For Quake II (a freeze not yet seen on the box) the same findings are NOTES and
      its view is left out of F1.

THE ANSWER (only when there are no problems):
  F1  THE W-BUFFER REACHES THE CHIP: at least one Quake III / RtCW view differs Z vs W by >= DIFF_PX;
  S1  W COSTS LITTLE: on each title, W mean >= Z mean x 0.97 (two runs each);
  F2  THE LOOK: look.txt has a line "<view> better|same|worse <words>" for every view whose frames
      are usable; no view "worse" and at least one "better". "better" = visibly fewer depth faults
      (z-fighting, far surfaces poking through, broken decals) in the W frame; "worse" = any new
      fault in the W frame, the first-person weapon cutting into a wall included (glDepthRange is
      ignored under W).
  Reported, not judged: A vs Z on q3a (is Z today's picture? a PGO and a plain build may differ).
  PASS = F1, S1 and F2 hold: the W-buffer may be OFFERED as an opt-in for 16-bit play (a default is a
  later step and the user's decision; the llvmpipe comparison is a separate step). NOT-PASS otherwise,
  every failed rule named. With F1 and S1 holding and no look.txt: LOOK PENDING.

Exit: 0 PASS, 1 NOT-PASS, 2 INVALID, 3 LOOK PENDING.
"""
import csv
import json
import re
import sys
import tempfile
from pathlib import Path

ICD = "584e701bb8005cf5d671eda99e1ad0a5"           # 0.1.106-wbuf16, both arms
ICD_A = "5599d4d24d7e7fbc561f6a105bb03372"         # 0.1.106-pgo124h, the reference frame
GLIDE = {"deployed": "1a9c053b882edd6bbd012b5e774d1a4d",  # 094k C (deploy0106pgo)
         "old": "d2c099dcec69fad30b6aace6d3eecf5f"}       # 094g C (0.1.100 + 094g)
WB_Z = "wbuffer: RETROGL_WBUFFER=0 (fxwbuf.h) - the Z-buffer (0.1.106)"
WB_W = "wbuffer: RETROGL_WBUFFER=1 (fxwbuf.h) - the W-buffer:"
ARM_WB = {"Z": WB_Z, "W": WB_W}
TITLES = ["q3_16", "rt16", "q2_16"]
MIN_MHZ = 1950
DRIFT = 0.03
COST = 0.97
SAME_PX = 1000
DIFF_PX = 2000
SOFT_VIEWS = ("q2",)          # view prefixes whose freeze is unproven: notes, not problems, not in F1
LINE = re.compile(r"\]\s+\[(\d+)/(\d+)\]\s+(\S+)\s+\S+\s+(\d+)x(\d+)x(\d+)\s+([0-9.]+) fps\s*$")
FC = re.compile(r"^(\S+) vs (\S+): (\d+) pixel\(s\) differ in (\d+) of (\d+) rows compared")
HEX = re.compile(r"^[0-9a-f]{32}$")
LOOK = re.compile(r"^(\S+)\s+(better|same|worse)\b(.*)$")


def pieces(d):
    out = []
    for ln in (d / "pieces.txt").read_text().splitlines():
        if ln.strip() and not ln.startswith("#"):
            p, arm, reboot, cf = ln.split()
            out.append((p, arm, reboot == "1", json.loads((d / cf).read_text())))
    return out


def shots(d):
    out = []
    for ln in (d / "shots.txt").read_text().splitlines():
        if ln.strip() and not ln.startswith("#"):
            lab, arm, title, at = ln.split()
            out.append((lab, arm, title, int(at)))
    return out


def views(d):
    """view -> {arm suffix: label}"""
    v = {}
    for lab, *_ in shots(d):
        view, _, suf = lab.rpartition("_")
        v.setdefault(view, {})[suf] = lab
    return v


def last_row(path):
    try:
        rows = list(csv.DictReader(Path(path).open(newline="", errors="replace")))
    except (OSError, csv.Error):
        return None
    return rows[-1] if rows else None


def wb_lines(path):
    p = Path(path)
    if not p.is_file():
        return []
    return [ln.strip() for ln in p.read_text(errors="replace").splitlines() if "wbuffer: RETROGL_WBUFFER=" in ln]


def wb_ok(line, arm):
    return "[unknown value" not in line and line.startswith(ARM_WB[arm])


def judge(d, state):
    problems, notes, fails = [], [], []
    fps = {}                      # (title, rnd) -> fps
    glide = GLIDE[state]
    try:
        mhz = int(json.loads((d / "hwprofile.txt").read_text())["cpu"]["mhz"])
        if mhz < MIN_MHZ:
            problems.append(f"P5 HWPROFILE cpu.mhz {mhz} < {MIN_MHZ}")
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
        seen = False
        for c in cells:
            lab = c[0]
            t, _, rnd = lab.rpartition("_")
            if rnd == "warm":
                continue
            if lab not in got:
                problems.append(f"P1 {piece}/{lab}: no fps line")
                continue
            fps[(t, rnd)] = got[lab]
            row = last_row(d / f"round_{piece}" / lab / "results.csv")
            if row is None:
                notes.append(f"{piece}/{lab}: no results.csv row")
                continue
            icd = (row.get("icd_md5") or "").strip().lower()
            gl = (row.get("glide3x_md5") or "").strip().lower()
            if HEX.match(icd):
                if icd != ICD:
                    problems.append(f"P2 {piece}/{lab}: ICD {icd[:8]}, the step's is {ICD[:8]}")
                else:
                    seen = True
            else:
                notes.append(f"{piece}/{lab}: the row records no ICD md5")
            if HEX.match(gl) and gl != glide:
                problems.append(f"P2 {piece}/{lab}: Glide {gl[:8]}, the box's system32 one is {glide[:8]}")
            try:
                rm = int(float(row.get("cpu_mhz") or 0))
                if 0 < rm < MIN_MHZ:
                    problems.append(f"P5 {piece}/{lab}: cpu_mhz {rm} < {MIN_MHZ}")
            except ValueError:
                pass
        if not seen:
            problems.append(f"P2 {piece}: no row names the step's ICD {ICD[:8]}")
        lines = wb_lines(d / f"icdlog_{piece}.log")
        if not lines:
            problems.append(f"P3 {piece}: no 'wbuffer:' line in icdlog_{piece}.log")
        for ln in lines:
            if not wb_ok(ln, arm):
                problems.append(f"P3 {piece}: arm {arm} logged '{ln[:120]}'")
    for lab, arm, _, _ in shots(d):
        lines = wb_lines(d / f"icdlog_shot_{lab}.log")
        if arm == "A":
            if lines:
                problems.append(f"P3 shot {lab}: arm A (5599d4d2) logged '{lines[0][:100]}' - not the A ICD")
            continue
        if not lines:
            problems.append(f"P3 shot {lab}: no 'wbuffer:' line in icdlog_shot_{lab}.log")
        for ln in lines:
            if not wb_ok(ln, arm):
                problems.append(f"P3 shot {lab}: arm {arm} logged '{ln[:120]}'")
    mean = lambda v: sum(v) / len(v)
    for t in TITLES:
        z1, z2 = fps.get((t, "z1")), fps.get((t, "z2"))
        if z1 and z2 and abs(z2 / z1 - 1) > DRIFT:
            problems.append(f"P6 {t}: Z2 {z2} vs Z1 {z1} ({100 * (z2 / z1 - 1):+.2f} %, > {100 * DRIFT:.0f} %): the box drifted")
    fc = {}
    fct = d / "framecmp.txt"
    for ln in (fct.read_text().splitlines() if fct.is_file() else []):
        m = FC.match(ln.strip())
        if m:
            fc[(m.group(1), m.group(2))] = int(m.group(3))
    px, usable = {}, []
    for view, labs in views(d).items():
        soft = view.startswith(SOFT_VIEWS)
        bad = []
        for suf, lab in labs.items():
            rj = d / "shots" / lab / "run.json"
            try:
                r = json.loads(rj.read_text())
                if not r.get("still_rows"):
                    bad.append(f"shot {lab} is not still (the frame moved between its two captures)")
            except (OSError, ValueError):
                bad.append(f"shot {lab}: no run.json")
        for name, b_ in (("ZW", "W"), ("ZZ", "Zr"), ("ZA", "A")):
            if b_ not in labs:
                continue
            k = (labs["Z"], labs[b_])
            if k not in fc:
                bad.append(f"no framecmp line '{k[0]} vs {k[1]}'")
            else:
                px[f"{view}_{name}"] = fc[k]
        if px.get(f"{view}_ZZ", 0) > SAME_PX:
            bad.append(f"the control {view} Z vs Zr differs by {px[f'{view}_ZZ']} px (> {SAME_PX}): 'same' cannot be told")
        if bad:
            (notes if soft else problems).extend((f"{view}: " if soft else "P7 ") + x for x in bad)
        else:
            usable.append(view)
    report = []
    for t in TITLES:
        z = [fps[(t, r)] for r in ("z1", "z2") if (t, r) in fps]
        w = [fps[(t, r)] for r in ("w1", "w2") if (t, r) in fps]
        if z and w:
            report.append(f"  {t:6s} Z {' '.join(f'{x:g}' for x in z):16s} W {' '.join(f'{x:g}' for x in w):16s}"
                          f" W-Z {100 * (mean(w) / mean(z) - 1):+6.2f} %  S1 W mean >= Z mean x {COST}")
            if mean(w) < mean(z) * COST:
                fails.append(f"S1 {t}: W mean {mean(w):.2f} < Z mean {mean(z):.2f} x {COST}")
    hard = [v for v in usable if not v.startswith(SOFT_VIEWS)]
    if not any(px.get(f"{v}_ZW", 0) >= DIFF_PX for v in hard):
        fails.append("F1 no Quake III / RtCW view differs Z vs W by >= %d px (%s): the W-buffer was not seen"
                     % (DIFF_PX, ", ".join(f"{v} {px.get(v + '_ZW')}" for v in hard) or "no usable view"))
    look, pending = {}, False
    lt = d / "look.txt"
    if lt.is_file():
        for ln in lt.read_text().splitlines():
            m = LOOK.match(ln.strip())
            if m:
                look[m.group(1)] = (m.group(2), m.group(3).strip())
        missing = [v for v in usable if v not in look]
        if missing:
            fails.append("F2 look.txt has no verdict for " + ", ".join(missing))
        worse = [f"{v} ({look[v][1]})" for v in usable if look.get(v, ("",))[0] == "worse"]
        if worse:
            fails.append("F2 the W frame is worse in " + "; ".join(worse))
        if not any(look.get(v, ("",))[0] == "better" for v in usable):
            fails.append("F2 no view looks better with W")
    else:
        pending = True
    return problems, fails, report, notes, px, usable, look, pending


def main(argv):
    if len(argv) >= 2 and argv[1] == "--selftest":
        return selftest()
    if len(argv) < 2:
        raise SystemExit(__doc__)
    d = Path(argv[1])
    state = argv[argv.index("--state") + 1] if "--state" in argv else "deployed"
    problems, fails, report, notes, px, usable, look, pending = judge(d, state)
    print(f"W-buffer step (box state {state}): Z = 0.1.106-wbuf16 584e701b, W = the same + RETROGL_WBUFFER=1, "
          "A = 0.1.106-pgo124h 5599d4d2 (reference frame)")
    print("fps (timed runs, 1024x768x16):")
    print("\n".join(report) or "  (none)")
    print("frames (pixels differing): " + (", ".join(f"{k} {v}" for k, v in sorted(px.items())) or "(none)"))
    print("usable views: " + (", ".join(usable) or "(none)"))
    for v, (verdict, words) in sorted(look.items()):
        print(f"look: {v} {verdict} {words}")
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
    if pending:
        print("ANSWER: F1 and S1 hold; the frames have not been LOOKED at (no look.txt) - README.md 'The look'")
        print("RESULT: VALID, LOOK PENDING")
        return 3
    print("ANSWER: PASS - the W-buffer reaches the chip, costs under 3 %, and looks better where it differs")
    print("RESULT: VALID, PASS")
    return 0


# ---- selftest ----------------------------------------------------------------------------------------
def _fake(d, tweak=None):
    import subprocess
    here = Path(__file__).resolve().parent
    subprocess.run([sys.executable, "-B", str(here / "checks" / "mkcells.py"), "--write", str(d)],
                   check=True, capture_output=True)
    (d / "hwprofile.txt").write_text(json.dumps({"cpu": {"mhz": 2004}}))
    base = {"q3_16": 164, "rt16": 104, "q2_16": 170}
    for piece, arm, _, cells in pieces(d):
        lines = []
        for i, c in enumerate(cells, 1):
            t, _, rnd = c[0].rpartition("_")
            f = base[t]
            if tweak:
                f = tweak(piece, arm, t, rnd, f)
            if f is not None:
                lines.append(f"[00:00:00]   [{i}/{len(cells)}] {c[0]:14s} x {c[2]}x{c[3]}  {f:.1f} fps")
            rd = d / f"round_{piece}" / c[0]
            rd.mkdir(parents=True, exist_ok=True)
            with (rd / "results.csv").open("w", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["icd_md5", "glide3x_md5", "cpu_mhz"])
                w.writerow([ICD, GLIDE["deployed"], 2004])
        (d / f"round_{piece}.log").write_text("\n".join(lines) + "\n")
        (d / f"icdlog_{piece}.log").write_text(f"### DllMain PROCESS_ATTACH\n{ARM_WB[arm]} x (depth 16 bits)\n")
    fcl = []
    for view, labs in views(d).items():
        for suf, lab in labs.items():
            sd = d / "shots" / lab
            sd.mkdir(parents=True, exist_ok=True)
            (sd / "run.json").write_text(json.dumps({"still_rows": True}))
            arm = "A" if suf == "A" else "W" if suf == "W" else "Z"
            (d / f"icdlog_shot_{lab}.log").write_text("" if arm == "A" else ARM_WB[arm] + " x\n")
        fcl.append(f"{labs['Z']} vs {labs['W']}: 9000 pixel(s) differ in 40 of 760 rows compared (1024x768)")
        fcl.append(f"{labs['Z']} vs {labs['Zr']}: 0 pixel(s) differ in 0 of 760 rows compared (1024x768)")
        if "A" in labs:
            fcl.append(f"{labs['Z']} vs {labs['A']}: 3 pixel(s) differ in 1 of 760 rows compared (1024x768)")
    (d / "framecmp.txt").write_text("\n".join(fcl) + "\n")
    (d / "look.txt").write_text("".join(f"{v} better fewer far z-fights\n" for v in views(d)))


def selftest():
    cases = []

    def case(name, want, tweak=None, post=None):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            _fake(d, tweak)
            if post:
                post(d)
            problems, fails, *_r, pending = judge(d, "deployed")
            got = 2 if problems else 1 if fails else 3 if pending else 0
            cases.append((name, got == want, got, want, (problems + fails)[:2]))

    def sub(f, a, b):
        return lambda d: (d / f).write_text((d / f).read_text().replace(a, b))

    case("pass", 0)
    case("W costs 5 % -> S1", 1, lambda p, a, t, r, f: f * 0.95 if a == "W" and t == "rt16" else f)
    case("W costs 2 % -> pass", 0, lambda p, a, t, r, f: f * 0.98 if a == "W" else f)
    case("missing fps -> P1", 2, lambda p, a, t, r, f: None if p == "fps_w1" and r == "w1" and t == "q2_16" else f)
    case("Z2 drifted -> P6", 2, lambda p, a, t, r, f: f * 0.95 if p == "fps_z2" else f)
    case("slow CPU -> P5", 2, post=lambda d: (d / "hwprofile.txt").write_text(json.dumps({"cpu": {"mhz": 1503}})))
    case("W piece logged Z -> P3", 2, post=lambda d: (d / "icdlog_fps_w1.log").write_text(WB_Z + "\n"))
    case("W piece not applied (24-bit depth) -> P3", 2, post=lambda d: (d / "icdlog_fps_w2.log").write_text(
        "wbuffer: RETROGL_WBUFFER=1 (fxwbuf.h) - this context's depth is not 16 bits: the Z-buffer\n"))
    case("W shot unknown value -> P3", 2, post=lambda d: (d / "icdlog_shot_rta_W.log").write_text(
        "wbuffer: RETROGL_WBUFFER=0 [unknown value: 0 applies] (fxwbuf.h) - the Z-buffer (0.1.106)\n"))
    case("A shot drawn by the new ICD -> P3", 2, post=lambda d: (d / "icdlog_shot_q3a_A.log").write_text(WB_Z + "\n"))
    case("wrong ICD row -> P2", 2, post=sub("round_fps_w1/rt16_w1/results.csv", ICD, ICD_A))
    case("control differs -> P7", 2, post=sub("framecmp.txt", "rta_Z vs rta_Zr: 0 pixel", "rta_Z vs rta_Zr: 5000 pixel"))
    case("q3 shot moved -> P7", 2, post=lambda d: (d / "shots" / "q3b_W" / "run.json").write_text('{"still_rows": false}'))
    case("q2 shot moved -> note, pass", 0, post=lambda d: (d / "shots" / "q2a_W" / "run.json").write_text('{"still_rows": false}'))

    def no_diff(d):
        t = (d / "framecmp.txt").read_text()
        t = re.sub(r"(_Z vs \S+_W): 9000", r"\1: 100", t)
        (d / "framecmp.txt").write_text(t)
    case("W not seen -> F1", 1, post=no_diff)
    case("a view worse -> F2", 1, post=sub("look.txt", "rtb better fewer far z-fights", "rtb worse weapon in the wall"))
    case("all same -> F2", 1, post=lambda d: (d / "look.txt").write_text("".join(f"{v} same\n" for v in views(d))))
    case("no look.txt -> LOOK PENDING", 3, post=lambda d: (d / "look.txt").unlink())
    case("look misses a view -> F2", 1, post=sub("look.txt", "q3b better fewer far z-fights\n", ""))
    ok = all(c[1] for c in cases)
    for name, good, got, want, why in cases:
        print(f"{'ok  ' if good else 'FAIL'} {name}: exit {got} (want {want}) {why if not good else ''}")
    print("SELFTEST OK" if ok else "SELFTEST FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
