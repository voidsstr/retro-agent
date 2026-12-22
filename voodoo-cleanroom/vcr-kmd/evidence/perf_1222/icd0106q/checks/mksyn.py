#!/usr/bin/env python3
r"""mksyn.py - a synthetic gate folder for q106sum.py's dry run, built from REAL .124 data of earlier
gates (clean-room lane, 2026-12-22). It reads perf_1221/icd0104 and perf_1221/icd0105_xstrips and
writes only under <out>. Nothing here talks to the box.

    python3 checks/mksyn.py <out> [good|faults]

good: every cell of the nine cells files gets a real 0.1.104 results.csv row of the same title
(perf_1221/icd0104: Quake II, RtCW, Quake III, DOOM 3 from round_main, TSE from round_tse) with its
icd_md5 set to the cell's arm (A c8a1f86d..., B 7cc87709...). The logs are real C:\retrogl.log copies
(icd0105_xstrips: Quake III, DOOM 3 and the shots; icd0104: TSE). The shots are the xstrips gate's
real frozen frames: A1/B/A2 = q3o32/q3x32/q3o32b (two runs of one build differ in 58 px of row 19:
the repeat noise q106sum.py must not call a difference), q3o16/q3x16/q3o16, rto16/rts16/rto16 with a
"lodbias:" line planted in the B shot's log (rts16 differs from rto16 in 1 px: the I4 exemption must
report it, not FAIL), the control q3o32 against q3s32 (0.1.102's strips: 230 px). Each shot's
game.log is ONE synthetic line naming its arm's build. Expected: exit 0.

faults: good, then seven planted faults q106sum.py must each report (exit 1): a B cell that loaded
A's ICD; a missing DOOM 3 cell; a process that wrote one line 150 times (a per-frame writer, I7); a
"lodbias:" line in an A process; a B frame that differs from both A frames with no "lodbias:" line
(q3s16 for q3b16: 3 px); an A shot whose game log names the B build; a control that sees nothing.
"""
import csv
import io
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GATE = HERE.parent
EV = GATE.parents[1]                                     # .../evidence
I104 = EV / "perf_1221" / "icd0104"
XS = EV / "perf_1221" / "icd0105_xstrips"
MD5 = {"A": "c8a1f86d84f149cb9de5e269db243ae5", "B": "7cc87709b664f8ea484494c02dc07ad9"}
TAGS = {"A": "0.1.104", "B": "0.1.106-quality"}
ROUND_ARM = {"main_a1": "A", "d3_a1": "A", "tse_a1": "A", "main_b": "B", "d3_b": "B", "tse_b": "B",
             "main_a2": "A", "d3_a2": "A", "tse_a2": "A"}
SOURCE = {"q2_32": ("round_main", "q2_on1"), "rt16": ("round_main", "rt16_on"), "q3_32": ("round_main", "q3_32_on"),
          "q3_16": ("round_main", "q3_16_on"), "d3": ("round_main", "d3_on"), "tse": ("round_tse", "tse_on")}
SHOTS = {"q3a32": ("q3o32", "A"), "q3b32": ("q3x32", "B"), "q3a32r": ("q3o32b", "A"),
         "q3a16": ("q3o16", "A"), "q3b16": ("q3x16", "B"), "q3a16r": ("q3o16", "A"),
         "rta16": ("rto16", "A"), "rtb16": ("rts16", "B"), "rta16r": ("rto16", "A"),
         "q3a32L": ("q3s32", "A"), "q3b32L": ("q3s32", "B")}
LODBIAS = ("lodbias: the application set GL_TEXTURE_LOD_BIAS_EXT 0.5 on unit 0 - that unit's texture "
           "gets it from now on (0.1.106 I4)")


def source_rows(key):
    rnd, stem = SOURCE[key]
    rows = []
    for d in sorted((I104 / rnd).glob(stem + "*")):
        f = d / "results.csv"
        if d.is_dir() and f.is_file():
            rows.append(f.read_text(encoding="utf-8", errors="replace"))
    if not rows:
        raise SystemExit(f"mksyn: no source rows for {key} under {I104 / rnd}")
    return rows


def with_md5(text, md5):
    rows = list(csv.DictReader(io.StringIO(text)))
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=list(rows[0].keys()), lineterminator="\n")
    w.writeheader()
    for r in rows:
        r["icd_md5"] = md5
        w.writerow(r)
    return out.getvalue()


def plant_line(path, line, times=1, after="host process"):
    lines = path.read_text(encoding="latin-1").splitlines()
    i = next(n for n, l in enumerate(lines) if after in l) + 1
    path.write_text("\n".join(lines[:i] + [line] * times + lines[i:]) + "\n", encoding="latin-1")


def good(out):
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    used = {}
    for rnd, arm in ROUND_ARM.items():
        cells = json.loads((GATE / f"cells_{rnd}.json").read_text())
        (out / f"cells_{rnd}.json").write_text(json.dumps(cells))
        rj = {"cells": []}
        for name, title, res, depth, extra in cells:
            key = name.split("_warm")[0] if "_warm" in name else name.rsplit("_", 1)[0]
            rows = source_rows(key)
            n = used.get(key, 0)
            used[key] = n + 1
            d = out / f"round_{rnd}" / name
            d.mkdir(parents=True)
            (d / "results.csv").write_text(with_md5(rows[n % len(rows)], MD5[arm]))
            rj["cells"].append({"name": name, "title": title, "res": res, "depth": depth, "extra": extra})
        (out / f"round_{rnd}" / "round.json").write_text(json.dumps(rj))
        src = {"main": XS / "icdlog_main.log", "d3_": XS / "icdlog_d3.log", "tse": I104 / "icdlog_tse.log"}
        shutil.copy(next(v for k, v in src.items() if rnd.startswith(k)), out / f"icdlog_{rnd}.log")
    shots = out / "shots"
    for label, (src, arm) in SHOTS.items():
        d = shots / label
        d.mkdir(parents=True)
        for f in ("fb1.png", "fb2.png", "run.json"):
            shutil.copy(XS / "shots" / src / f, d / f)
        (d / "game.log").write_text(f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {TAGS[arm]}]\n")
        logsrc = XS / f"icdlog_shot_{src}.log"
        shutil.copy(logsrc, out / f"icdlog_shot_{label}.log")
    plant_line(out / "icdlog_shot_rtb16.log", LODBIAS)      # rts16 differs from rto16: I4 by design
    plant_line(out / "icdlog_tse_b.log", LODBIAS)           # a B process that set its bias: printed
    print(f"mksyn: good set in {out}")


def faults(out):
    good(out)
    f = out / "round_main_b" / "q3_16_b2" / "results.csv"
    f.write_text(with_md5(f.read_text(), MD5["A"]))                          # 1 B cell on A's ICD
    (out / "round_d3_a2" / "d3_a2" / "results.csv").unlink()                   # 2 a missing cell
    plant_line(out / "icdlog_tse_a1.log", "fxSomething: frame 1 drew 2412 triangles", 150)  # 3 per frame
    plant_line(out / "icdlog_main_a1.log", LODBIAS)                           # 4 'lodbias:' in A
    d = out / "shots" / "q3b16"                                               # 5 B differs, no lodbias
    for name in ("fb1.png", "fb2.png"):
        shutil.copy(XS / "shots" / "q3s16" / name, d / name)
    (out / "shots" / "q3a32" / "game.log").write_text(                        # 6 A shot by B's build
        f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {TAGS['B']}]\n")
    d = out / "shots" / "q3a32L"                                              # 7 a blind control
    for name in ("fb1.png", "fb2.png"):
        shutil.copy(XS / "shots" / "q3o32" / name, d / name)
    print("mksyn: seven faults planted")


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    out = Path(sys.argv[1])
    {"good": good, "faults": faults}[sys.argv[2] if len(sys.argv) > 2 else "good"](out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
