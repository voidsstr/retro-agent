#!/usr/bin/env python3
"""q2sum.py - the verdict of the q2attrib step on .124 (perf_0102/q2attrib, clean-room lane, 2027-01-02).
WRITTEN BEFORE THE RUN; README.md "Decision" states the same rules in prose.

    q2sum.py <step dir>     the verdict, from the step's files
    q2sum.py --selftest     synthetic runs through every rule

QUESTION. The ICD 0.1.107 gate (perf_0102/icd0107trilin) measured Quake II 1024x768x32 at 161.2 fps on
B = 0.1.107-pgo124h db0685a6 against 175.3 on A = 0.1.106-pgo124h 5599d4d2. Quake II never requests
GL_LINEAR_MIPMAP_LINEAR, so the new trilinear default cannot be the cause. B was built with A's .124
profile reused over the 0.1.107 source. Is the loss the SOURCE change or the reused profile's LAYOUT?
Two plain (non-PGO) builds of the same recipe separate them: P6 = 0.1.106 8b5f1da7, P7 = 0.1.107 82b30ae8.

PIECES: a1 (A), p6, p7, b, a2 (A); each warms and times UT99 Glide, Quake III x16 and Quake II x32
twice. First piece safe-reboots; the rest --no-reboot.

PROBLEMS (any one -> RESULT: INVALID):
  P1  a piece has no round log, or a timed cell has no fps line;
  P2  a timed ICD cell's results.csv names an ICD other than its arm's, or none of a piece's rows does;
  P3  a piece's ICD log has no 'trilinear:' line, or the wrong one (A, P6 '=0 ... nearest'; P7, B
      '=dither ... LOD dither') - it says which build drew;
  P5  HWPROFILE cpu.mhz or any row's cpu_mhz below 1950;
  P6  UT99 Glide (no ICD, same files every piece): max/min of the piece means > 1.03;
  P8  Quake II A drift: a1 mean vs a2 mean differs by more than 2 %.

VERDICT (Quake II means, A = a1+a2 pooled):
  LAYOUT  P7 >= P6 x 0.98 AND B < A x 0.97: the source is neutral; the reused profile costs -> retrain
          the PGO profile on 0.1.107.
  SOURCE  P7 < P6 x 0.98: the 0.1.107 source change itself costs Quake II.
  NEITHER otherwise (B within 3 % of A this time: the gate's loss did not reproduce).
Quake III x16 is reported with the same ratios, not judged.
Exit: 0 a verdict, 2 INVALID.
"""
import csv
import json
import re
import sys
import tempfile
from pathlib import Path

ARM_ICD = {"A": "5599d4d24d7e7fbc561f6a105bb03372", "P6": "8b5f1da7c7a72098219d5c37441ffd48",
           "P7": "82b30ae8acc5d4123d72eee3350b49c2", "B": "db0685a67f7ca526e6b4404667665b00"}
TRI_NEAR = ("trilinear: RETROGL_TRILINEAR=0 (fxtrilin.h) - a *_MIPMAP_LINEAR request is drawn from "
            "the nearest mip level")
TRI_DITH = ("trilinear: RETROGL_TRILINEAR=dither (fxtrilin.h) - a *_MIPMAP_LINEAR request is drawn "
            "with the chip's LOD dither")
ARM_TRI = {"A": TRI_NEAR, "P6": TRI_NEAR, "P7": TRI_DITH, "B": TRI_DITH}
NO_ICD = {"ut"}
MIN_MHZ = 1950
UT_DRIFT = 0.03
A_DRIFT = 0.02
LINE = re.compile(r"\]\s+\[(\d+)/(\d+)\]\s+(\S+)\s+\S+\s+(\d+)x(\d+)x(\d+)\s+([0-9.]+) fps\s*$")
HEX = re.compile(r"^[0-9a-f]{32}$")


def pieces(d):
    out = []
    for ln in (d / "pieces.txt").read_text().splitlines():
        if ln.strip() and not ln.startswith("#"):
            p, arm, reboot, cf = ln.split()
            out.append((p, arm, json.loads((d / cf).read_text())))
    return out


def last_row(path):
    try:
        rows = list(csv.DictReader(Path(path).open(newline="", errors="replace")))
    except (OSError, csv.Error):
        return None
    return rows[-1] if rows else None


def mean(v):
    return sum(v) / len(v)


def judge(d):
    problems, notes = [], []
    fps = {}          # (title, piece) -> [fps]
    arm_of = {}
    try:
        mhz = int(json.loads((d / "hwprofile.txt").read_text())["cpu"]["mhz"])
        if mhz < MIN_MHZ:
            problems.append(f"P5 HWPROFILE cpu.mhz {mhz} < {MIN_MHZ}")
    except (OSError, ValueError, KeyError, TypeError):
        problems.append("P5 no readable hwprofile.txt (cpu.mhz)")
    for piece, arm, cells in pieces(d):
        arm_of[piece] = arm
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
            t, _, run = lab.rpartition("_")
            if run == "warm":
                continue
            if lab not in got:
                problems.append(f"P1 {piece}/{lab}: no fps line")
                continue
            fps.setdefault((t, piece), []).append(got[lab])
            row = last_row(d / f"round_{piece}" / lab / "results.csv")
            if row is None:
                notes.append(f"{piece}/{lab}: no results.csv row")
                continue
            icd = (row.get("icd_md5") or "").strip().lower()
            if t not in NO_ICD and HEX.match(icd):
                if icd != ARM_ICD[arm]:
                    problems.append(f"P2 {piece}/{lab}: ICD {icd[:8]}, arm {arm} is {ARM_ICD[arm][:8]}")
                else:
                    seen = True
            try:
                rm = int(float(row.get("cpu_mhz") or 0))
                if 0 < rm < MIN_MHZ:
                    problems.append(f"P5 {piece}/{lab}: cpu_mhz {rm} < {MIN_MHZ}")
            except ValueError:
                pass
        if not seen:
            problems.append(f"P2 {piece}: no row names arm {arm}'s ICD {ARM_ICD[arm][:8]}")
        il = d / f"icdlog_{piece}.log"
        lines = [ln.strip() for ln in il.read_text(errors="replace").splitlines()
                 if "trilinear: RETROGL_TRILINEAR=" in ln] if il.is_file() else []
        if not lines:
            problems.append(f"P3 {piece}: no 'trilinear:' line in icdlog_{piece}.log")
        for ln in lines:
            if not ln.endswith(ARM_TRI[arm]) or "[unknown value" in ln:
                problems.append(f"P3 {piece}: arm {arm} logged '{ln[:110]}'")
    ut = [mean(v) for (t, p), v in fps.items() if t == "ut"]
    if ut and max(ut) / min(ut) - 1 > UT_DRIFT:
        problems.append(f"P6 UT99 Glide piece means span {100 * (max(ut) / min(ut) - 1):.2f} % (> 3 %): the box drifted")
    a1, a2 = fps.get(("q2", "a1")), fps.get(("q2", "a2"))
    if a1 and a2 and abs(mean(a2) / mean(a1) - 1) > A_DRIFT:
        problems.append(f"P8 Quake II A drift a1 {mean(a1):.1f} vs a2 {mean(a2):.1f} "
                        f"({100 * (mean(a2) / mean(a1) - 1):+.2f} %, > 2 %)")

    def arm_mean(t, arm):
        v = [x for p, a in arm_of.items() if a == arm for x in fps.get((t, p), [])]
        return mean(v) if v else None

    out = ["q2attrib (box deployed: system32 glide3x 1a9c053b): A 0.1.106-pgo124h 5599d4d2, "
           "P6 0.1.106 plain 8b5f1da7, P7 0.1.107 plain 82b30ae8, B 0.1.107-pgo124h db0685a6",
           "fps (timed runs, per piece):"]
    for t in ("q2", "q3_16", "ut"):
        out.append(f"  {t:6s} " + "  ".join(
            f"{p} {' '.join(f'{x:.1f}' for x in fps.get((t, p), [])) or '-'}" for p in arm_of))
    ratios = {}
    for t in ("q2", "q3_16"):
        m = {a: arm_mean(t, a) for a in ("A", "P6", "P7", "B")}
        if all(m.values()):
            ratios[t] = (m["P7"] / m["P6"], m["B"] / m["A"], m)
            out.append(f"  {t:6s} means A {m['A']:.1f} P6 {m['P6']:.1f} P7 {m['P7']:.1f} B {m['B']:.1f}"
                       f"   P7/P6 {100 * (ratios[t][0] - 1):+.2f} %   B/A {100 * (ratios[t][1] - 1):+.2f} %"
                       f"   P6/A {100 * (m['P6'] / m['A'] - 1):+.2f} %")
    if "q2" not in ratios:
        problems.append("P1 Quake II has no mean for every arm")
    for n in notes:
        out.append(f"  note: {n}")
    if problems:
        out.append("PROBLEMS:")
        out += [f"  {p}" for p in problems]
        out.append("RESULT: INVALID")
        return 2, "\n".join(out)
    p7p6, ba, _ = ratios["q2"]
    if p7p6 < 0.98:
        v = "SOURCE - the 0.1.107 source change itself costs Quake II (P7 < P6 x 0.98)"
    elif ba < 0.97:
        v = "LAYOUT - the source is neutral (P7 >= P6 x 0.98) and B < A x 0.97: the reused profile costs; retrain PGO on 0.1.107"
    else:
        v = "NEITHER - P7 >= P6 x 0.98 and B within 3 % of A: the gate's Quake II loss did not reproduce"
    out.append(f"VERDICT: {v}")
    out.append("RESULT: VALID")
    return 0, "\n".join(out)


def selftest():
    def make(q2, ut=None, mhz=2004, tri=None, icd=None):
        d = Path(tempfile.mkdtemp())
        src = Path(__file__).parent
        (d / "pieces.txt").write_text((src / "pieces.txt").read_text())
        (d / "hwprofile.txt").write_text(json.dumps({"cpu": {"mhz": mhz}}))
        for p, arm, cells in pieces(src):
            (d / f"cells_{p}.json").write_text(json.dumps(cells))
            lines = []
            for i, c in enumerate(cells, 1):
                t, _, run = c[0].rpartition("_")
                f = {"q2": q2[p], "q3_16": 160.0, "ut": (ut or {}).get(p, 65.0)}[t]
                lines.append(f"[00:00:00]   [{i}/{len(cells)}] {c[0]:14s} x {c[2]}x{c[3]}  {f:.1f} fps")
                rd = d / f"round_{p}" / c[0]
                rd.mkdir(parents=True)
                with (rd / "results.csv").open("w", newline="") as fh:
                    w = csv.DictWriter(fh, ["icd_md5", "cpu_mhz"])
                    w.writeheader()
                    w.writerow({"icd_md5": "" if t == "ut" else (icd or ARM_ICD)[arm], "cpu_mhz": mhz})
            (d / f"round_{p}.log").write_text("\n".join(lines) + "\n")
            (d / f"icdlog_{p}.log").write_text((tri or ARM_TRI)[arm] + "\n")
        return d
    base = {"a1": 175.0, "p6": 168.0, "p7": 168.0, "b": 161.0, "a2": 175.0}
    cases = [("layout", make(base), 0, "LAYOUT"),
             ("source", make({**base, "p7": 160.0}), 0, "SOURCE"),
             ("neither", make({**base, "b": 172.0}), 0, "NEITHER"),
             ("a drift", make({**base, "a2": 170.0}), 2, "P8"),
             ("ut drift", make(base, ut={"b": 60.0}), 2, "P6"),
             ("slow cpu", make(base, mhz=1503), 2, "P5"),
             ("wrong tri", make(base, tri={**ARM_TRI, "P7": TRI_NEAR}), 2, "P3"),
             ("wrong icd", make(base, icd={**ARM_ICD, "B": ARM_ICD["A"]}), 2, "P2")]
    bad = 0
    for name, d, rc, word in cases:
        r, text = judge(d)
        ok = r == rc and word in text
        bad += not ok
        print(f"{'ok ' if ok else 'BAD'} {name}: rc {r}")
    print("selftest", "FAILED" if bad else "OK")
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1:] == ["--selftest"]:
        sys.exit(selftest())
    rc, text = judge(Path(sys.argv[1]))
    print(text)
    sys.exit(rc)
