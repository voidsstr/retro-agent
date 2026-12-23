#!/usr/bin/env python3
r"""mksyn.py - a synthetic gate folder for g106sum.py's dry run, built from REAL .124 data of earlier
gates (ICD 0.1.106 gate, clean-room lane, 2026-12-23). It reads finished gates' folders and writes
only under <out>. Nothing here talks to the box.

    python3 checks/mksyn.py <out> [good|faults]

good: the twelve rounds' cells and pieces files (this gate's own plan), and for every cell a REAL row
of the same title, laid out as the gate lays them out (round_<round>/<piece>/<cell>/results.csv), with
icd_md5 set to the cell's arm (A a73eb2b5..., B 8b5f1da7...) and glide3x_md5 to 094g's d2c099dc...:
  Counter-Strike  perf_1221/icd0105 round_sys_105a / sys_104 / sys_105b (A 130.5 130.1 | 92.5-101.0 |
                  88.5 93.4: a real, ugly Counter-Strike day - A's spread is 42 fps, so B passes)
  Quake II, RtCW, Quake III 32 and 16, DOOM 3, TSE   perf_1222/icd0106q, round for round (main_a1 ->
                  main_a1, ...), stamps, notes and rings included - EXCEPT Quake II's four B runs,
                  whose fps are the 0.1.105 runs of perf_1221/icd0105 (173.5 173.4 173.6 173.5: a B
                  no slower than A, pairs -0.23 .. +0.12 %)
  DOOM 3 d3_a2's warm-up  perf_1222/icd0105_d3redo's d3_proof row and ring: the one DOOM 3 close of
                  that day given 60 s, which released its views 9.9 s after the board came back
The rings are the source rounds' own ring_cfg5.txt, copied into each DOOM 3 and TSE piece folder. The
logs are real C:\retrogl.log copies (icd0105's system-ICD rounds for Counter-Strike, 0106q's own for
the rest). The shots are perf_1221/icd0105_xstrips' real frozen frames: q3o32/q3x32/q3o32b,
q3o16/q3x16/q3o16, rto16/rtx16/rto16 (each B-specific 0 px), the control q3o32 against q3s32 (7 px),
the I4 pair q3s32/q3s32; each shot's game.log is ONE synthetic line naming its arm's build.
pagereads.csv is SYNTHETIC (plausible numbers, for the printing path only). Expected: exit 0.

faults: good, then ten planted faults; g106sum.py must report exactly twelve problem lines (exit 1):
  1 a B Counter-Strike cell that loaded A's ICD                                        1 line
  2 a missing DOOM 3 counted cell (d3_a2): its row, and DOOM 3's speed then has no A run after B  2
  3 a process that wrote one line 150 times (a per-frame writer, I7)                   1
  4 a "lodbias:" line in an A process                                                  1
  5 a B frame that differs from both A frames (q3s16 for q3b16: 3 px)                  1
  6 an A shot whose game log names the B build                                         1
  7 a control that sees nothing (q3o32 for q3a32L)                                     1
  8 Quake II's B runs = 0106q's REAL ones (173.0 172.7 172.7 172.8 against A 173.6 173.8 173.6
    173.3: -0.29 .. -0.63 %, mean -0.45 %): B beyond A's spread AND the Quake II pair rule    2
  9 TSE's B runs at 49.5 and 49.6 against A 50.3 and 50.1 (beyond A's 0.2 fps)          1
 10 a B frame 1 px off (rts16 for rtb16) whose log printed "lodbias:" - no excuse here  1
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
Q = EV / "perf_1222" / "icd0106q"
I105 = EV / "perf_1221" / "icd0105"
REDO = EV / "perf_1222" / "icd0105_d3redo" / "round_doom3_105b"
XS = EV / "perf_1221" / "icd0105_xstrips"
MD5 = {"A": "a73eb2b53d134e16d83e492016f6dbf2", "B": "8b5f1da7c7a72098219d5c37441ffd48"}
GLIDE = "d2c099dcec69fad30b6aace6d3eecf5f"
TAGS = {"A": "0.1.105", "B": "0.1.106"}
ROUND_ARM = {"cs_a1": "A", "cs_b": "B", "cs_a2": "A", "main_a1": "A", "main_b": "B", "main_a2": "A",
             "tse_a1": "A", "d3_a1": "A", "tse_b": "B", "d3_b": "B", "tse_a2": "A", "d3_a2": "A"}
CS_SRC = {"cs_a1": ("sys_105a", {"cs_a1": "cs_r1", "cs_a2": "cs_r2"}),
          "cs_b": ("sys_104", {"cs_b1": "cs_o1", "cs_b2": "cs_o2", "cs_b3": "cs_o3", "cs_b4": "cs_o4"}),
          "cs_a2": ("sys_105b", {"cs_a3": "cs_r3", "cs_a4": "cs_r4"})}
Q2_GOOD_B = {"q2_32_b1": ("main_105a", "q2_r1"), "q2_32_b2": ("main_105a", "q2_r2"),
             "q2_32_b3": ("main_105b", "q2_r3"), "q2_32_b4": ("main_105b", "q2_r4")}
SHOTS = {"q3a32": ("q3o32", "A"), "q3b32": ("q3x32", "B"), "q3a32r": ("q3o32b", "A"),
         "q3a16": ("q3o16", "A"), "q3b16": ("q3x16", "B"), "q3a16r": ("q3o16", "A"),
         "rta16": ("rto16", "A"), "rtb16": ("rtx16", "B"), "rta16r": ("rto16", "A"),
         "q3a32L": ("q3s32", "A"), "q3b32L": ("q3s32", "B")}
LODBIAS = ("lodbias: the application set GL_TEXTURE_LOD_BIAS_EXT 0.5 on unit 0 - that unit's texture "
           "gets it from now on (0.1.106 I4)")
EXPECTED_FAULT_LINES = 12


def read_csv(path):
    return list(csv.DictReader(path.open(newline="", encoding="utf-8", errors="replace")))


def write_row(path, row, **change):
    row = dict(row, **change)
    path.parent.mkdir(parents=True, exist_ok=True)
    out = io.StringIO()
    w = csv.DictWriter(out, fieldnames=list(row.keys()), lineterminator="\n")
    w.writeheader()
    w.writerow(row)
    path.write_text(out.getvalue())


def src_row(folder, cell):
    rows = read_csv(folder / cell / "results.csv")
    if not rows:
        raise SystemExit(f"mksyn: no row in {folder / cell}")
    return rows[-1]


def pieces(rnd):
    out = []
    for line in (GATE / f"pieces_{rnd}.txt").read_text().splitlines():
        p, pr, cells = line.split()
        out.append((p, pr == "P", cells.split(",")))
    return out


def plant_line(path, line, times=1, after="host process"):
    lines = path.read_text(encoding="latin-1").splitlines()
    i = next(n for n, l in enumerate(lines) if after in l) + 1
    path.write_text("\n".join(lines[:i] + [line] * times + lines[i:]) + "\n", encoding="latin-1")


def source_of(rnd, cell):
    """-> (row, ring path or None)"""
    if rnd.startswith("cs_"):
        src_rnd, names = CS_SRC[rnd]
        return src_row(I105 / f"round_{src_rnd}", names.get(cell, cell)), None
    if rnd == "d3_a2" and cell == "d3_warm":
        return src_row(REDO, "d3_proof"), REDO / "ring_cfg5.txt"
    row = src_row(Q / f"round_{rnd}", cell)
    if rnd == "main_b" and cell in Q2_GOOD_B:
        r2, c2 = Q2_GOOD_B[cell]
        row = dict(row, avg_fps=src_row(I105 / f"round_{r2}", c2)["avg_fps"])
    ring = Q / f"round_{rnd}" / "ring_cfg5.txt"
    return row, (ring if rnd[:3] in ("d3_", "tse") else None)


def good(out):
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    pr_rows, value = [], 4_000_000
    for rnd, arm in ROUND_ARM.items():
        for f in (f"cells_{rnd}.json", f"pieces_{rnd}.txt"):
            shutil.copy(GATE / f, out / f)
        for piece, reads, cells in pieces(rnd):
            for cell in cells:
                row, ring = source_of(rnd, cell)
                write_row(out / f"round_{rnd}" / piece / cell / "results.csv", row,
                          icd_md5=MD5[arm], glide3x_md5=GLIDE, status="ok")
                if ring is not None:
                    shutil.copy(ring, out / f"round_{rnd}" / piece / "ring_cfg5.txt")
            if reads:      # synthetic page reads: DOOM 3 pages, Quake III barely
                d = 41_000 if piece.startswith("d3") else 600
                pr_rows += [(f"{rnd}/{piece}", "before", value), (f"{rnd}/{piece}", "after", value + d)]
                value += d + 150
        src = {"cs_a1": I105 / "icdlog_sys_105a.log", "cs_b": I105 / "icdlog_sys_104.log",
               "cs_a2": I105 / "icdlog_sys_105b.log"}.get(rnd, Q / f"icdlog_{rnd}.log")
        shutil.copy(src, out / f"icdlog_{rnd}.log")
    with (out / "pagereads.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(("utc", "step", "when", "value", "note"))
        w.writerows([("2026-12-24T00:00:00Z", "calib/start", k, v, "") for k, v in
                     (("calib_1", 3_990_000), ("calib_2", 3_990_900), ("calib_3", 3_990_910))])
        w.writerows([("2026-12-24T00:00:00Z", s, k, v, "") for s, k, v in pr_rows])
    shots = out / "shots"
    for label, (src, arm) in SHOTS.items():
        d = shots / label
        d.mkdir(parents=True)
        for f in ("fb1.png", "fb2.png", "run.json"):
            shutil.copy(XS / "shots" / src / f, d / f)
        (d / "game.log").write_text(f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {TAGS[arm]}]\n")
        shutil.copy(XS / f"icdlog_shot_{src}.log", out / f"icdlog_shot_{label}.log")
    plant_line(out / "icdlog_tse_b.log", LODBIAS)           # a B process that set its bias: printed
    print(f"mksyn: good set in {out}")


def set_fps(path, fps):
    rows = read_csv(path)
    write_row(path, rows[-1], avg_fps=fps)


def faults(out):
    good(out)
    f = out / "round_cs_b" / "all" / "cs_b3" / "results.csv"                             # 1
    write_row(f, read_csv(f)[-1], icd_md5=MD5["A"])
    (out / "round_d3_a2" / "d3_a2" / "d3_a2" / "results.csv").unlink()                  # 2
    plant_line(out / "icdlog_tse_a1.log", "fxSomething: frame 1 drew 2412 triangles", 150)   # 3
    plant_line(out / "icdlog_main_a1.log", LODBIAS)                                     # 4
    for name in ("fb1.png", "fb2.png"):                                                 # 5
        shutil.copy(XS / "shots" / "q3s16" / name, out / "shots" / "q3b16" / name)
    (out / "shots" / "q3a32" / "game.log").write_text(                                  # 6
        f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {TAGS['B']}]\n")
    for name in ("fb1.png", "fb2.png"):                                                 # 7
        shutil.copy(XS / "shots" / "q3o32" / name, out / "shots" / "q3a32L" / name)
    for cell in ("q2_32_b1", "q2_32_b2", "q2_32_b3", "q2_32_b4"):                       # 8
        set_fps(out / "round_main_b" / "q2rt" / cell / "results.csv", src_row(Q / "round_main_b", cell)["avg_fps"])
    set_fps(out / "round_tse_b" / "all" / "tse_b1" / "results.csv", "49.5")             # 9
    set_fps(out / "round_tse_b" / "all" / "tse_b2" / "results.csv", "49.6")
    for name in ("fb1.png", "fb2.png"):                                                 # 10
        shutil.copy(XS / "shots" / "rts16" / name, out / "shots" / "rtb16" / name)
    plant_line(out / "icdlog_shot_rtb16.log", LODBIAS)
    with (out / "pagereads.csv").open("a", newline="") as f:      # a read that failed: reported only
        csv.writer(f, lineterminator="\n").writerow(
            ("2026-12-24T00:00:00Z", "d3_b/d3_b2", "after", "", "no answer: TimeoutError: late"))
    print(f"mksyn: ten faults planted ({EXPECTED_FAULT_LINES} problem lines expected)")


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    out = Path(sys.argv[1])
    {"good": good, "faults": faults}[sys.argv[2] if len(sys.argv) > 2 else "good"](out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
