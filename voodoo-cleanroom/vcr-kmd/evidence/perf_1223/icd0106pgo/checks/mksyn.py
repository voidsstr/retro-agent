#!/usr/bin/env python3
r"""mksyn.py - a synthetic step folder for pgosum.py's dry run, built from REAL .124 data of earlier
gates (ICD 0.1.106 PGO step, clean-room lane, 2026-12-23). A copy of perf_1223/icd0106/checks/mksyn.py
with the arms of this step and the training added. It reads finished gates' folders and writes only
under <out>. Nothing here talks to the box.

    python3 checks/mksyn.py <out> [good|faults|answers]

good: the 0.1.106 gate's twelve rounds exactly as that gate's mksyn.py lays them (the same real rows,
rings, logs and shots; read its docstring for every source), with icd_md5 set to THIS step's arms:
A = plain 0.1.106 8b5f1da7..., B = a SYNTHETIC md5 bbbbbbbb... (the PGO build's md5 is known only once
it is built: b_arm.txt names it, and this set's b_arm.txt names the synthetic one, as
opengl32_retail_v0.1.106-pgo124h_bbbbbbbb.dll, tag 0.1.106-pgo124h); each shot's game.log names its
arm's tag (0.1.106 or 0.1.106-pgo124h). Then the training and the build of B:
  round_train  this step's cells_train.json and pieces_train.txt; for every training cell a REAL row of
               the same title (perf_1222/icd0106q round_main_a1 / round_tse_a1 / round_d3_a1, and the
               0.1.105 gate's round_sys_105a cs_warm), icd_md5 = T's fe275ffe... (the instrumented
               build), status ok. Their fps are real non-instrumented runs: pgosum prints them as
               "instrumented, not a result" and compares them with nothing
  train/train.jsonl   one pgobox.py-shaped record a cell, every one counted (a first swap and dump
               lines from the cell's game, the sentinels' runs up by one, fxdd's arcs up)
  pgo_124/FETCH_MANIFEST.txt, pgo_124_stat.txt   a three-file manifest and one profstat line
  b_arm.txt, builds/pgo124h.txt   B's name, md5 and tag; a build record with 0 missing profiles, 0
               missing functions, 0 coverage mismatches, 0 corrupted and ALL PASS on B's md5
  icdlog_train.log   the real C:\retrogl.log of 0106q's round_main_a1
Expected: exit 0, RESULT: VALID, no problem and no answer note. Its real rows already show why B needs a
confirm (the review): TSE reads A 50.271 50.138, B 50.295 50.433 - +0.32 %, 1.21x A's spread, every B
run above every A run - which the 1x rule called "B FASTER" and is now "faster, NOT confirmed".

faults: good, then fourteen planted faults. pgosum.py must report exactly EXPECTED_FAULT_LINES (8)
problem lines (!!!) and EXPECTED_FAULT_NOTES (8) answer notes (>>>), RESULT: INVALID, exit 1:
  1 a B Counter-Strike cell that loaded A's ICD                                  1 problem
  2 a missing TSE counted cell (tse_a2): its row (a problem), and TSE's speed then has no A run
    after B (a note)                                                             1 problem, 1 note
  3 a process that wrote one line 150 times (a per-frame writer, I7)             1 problem
  4 a training cell whose counts never arrived (trt16_warm: no first swap from WolfMP.exe)  1 problem
    (the 0.1.106 gate's fault 4 - a "lodbias:" line in an A process - is not a fault here: every arm
    is 0.1.106 source, which prints it when the application sets the bias)
  5 a B frame that differs from both A frames (q3s16 for q3b16: 3 px)            1 note
  6 an A shot whose game log names the B build                                   1 problem
  7 a control that sees nothing (q3o32 for q3a32L: the triple's B-specific is 0) 1 note
  8 Quake II's B runs = 0106q's REAL B runs (173.0 172.7 172.7 172.8 against A 173.6 173.8 173.6
    173.3: -0.29 .. -0.63 %, mean -0.45 %): B SLOWER beyond A's spread AND the pair rule   2 notes
  9 DOOM 3's two B runs one printed step slower (11.8 against 11.9 and 11.9; by frames/seconds
    0.118 fps beyond A's 0.026)                                                  1 note
 10 a B frame 1 px off (rts16 for rtb16) whose log printed "lodbias:" - no excuse here   1 note
 11 Counter-Strike timed cold or slowed (cs_a1 after a reboot, cs_a2 a round that slowed): no
    verdict, one line naming both rounds                                         1 note
 12 a training row that loaded A's ICD instead of T's (tq3_16_warm)              1 problem
 13 a build record whose profile missed functions (missing-function 260: the review's truncated
    profile, which passed every other verdict)                                   1 problem
 14 a fetched profile cut short: profstat reads 5156 function records, not 5184 (the review's
    truncated copy)                                                              1 problem

answers: good, then the faults that are answers, not faults of the step (5, 7, 8, 9, 10, 11), and Quake
III 32-bit's B runs made a CONFIRMED gain (122.9 123.0 122.9 123.0 against A 122.3 122.3 122.3 122.2:
6.75x A's spread, every B run above every A run). pgosum.py must report no problem and exactly
EXPECTED_ANSWER_NOTES (7) answer notes, RESULT: VALID, exit 0 - a slower B, a different frame or a
no-verdict is the answer, and never makes the step's data invalid.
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
MD5 = {"A": "8b5f1da7c7a72098219d5c37441ffd48", "B": "b" * 32, "T": "fe275ffec899acf94ba2d3cea9b49e75"}
GLIDE = "d2c099dcec69fad30b6aace6d3eecf5f"
TAGS = {"A": "0.1.106", "B": "0.1.106-pgo124h"}
ROUND_ARM = {"cs_a1": "A", "cs_b": "B", "cs_a2": "A", "main_a1": "A", "main_b": "B", "main_a2": "A",
             "tse_a1": "A", "d3_a1": "A", "tse_b": "B", "d3_b": "B", "tse_a2": "A", "d3_a2": "A"}
RTCS = EV / "perf_1222" / "icd0105_rtcs"
# (source round folder, source cell) for every Counter-Strike cell of the good set, in the plan's order
CS_GOOD = {
    "cs_a1": {"cs_warm": (RTCS / "round_b2_pre", "cs_warm"), "cs_warm2": (RTCS / "round_b2_pre", "cs_warm2"),
              "cs_warm3": (RTCS / "round_b2_pre", "cs_warm3"), "cs_warm4": (RTCS / "round_b2_pre", "cs_warm4"),
              "cs_warm5": (RTCS / "round_b2_pre", "cs_warm5"), "cs_warm6": (RTCS / "round_b2_pre", "cs_pre1"),
              "cs_warm7": (RTCS / "round_b2_pre", "cs_pre2"), "cs_warm8": (RTCS / "round_b2_pre", "cs_pre3"),
              "cs_warm9": (RTCS / "round_b2_post", "cs_post3"),
              "cs_a1": (RTCS / "round_b2_post", "cs_post4"), "cs_a2": (RTCS / "round_b2_post", "cs_post5")},
    "cs_b": {"cs_warm": (RTCS / "round_sys_104", "cs_warm"), "cs_warm2": (RTCS / "round_sys_104", "cs_warm2"),
             "cs_warm3": (RTCS / "round_sys_104", "cs_warm3"), "cs_warm4": (RTCS / "round_sys_104", "cs_warm4"),
             "cs_b1": (RTCS / "round_sys_104", "cs_warm5"), "cs_b2": (RTCS / "round_sys_104", "cs_o1"),
             "cs_b3": (RTCS / "round_sys_104", "cs_o2"), "cs_b4": (RTCS / "round_sys_104", "cs_o3")},
    "cs_a2": {"cs_warm": (I105 / "round_sys_105a", "cs_warm"), "cs_warm2": (I105 / "round_sys_105a", "cs_warm2"),
              "cs_warm3": (I105 / "round_sys_105a", "cs_warm3"), "cs_warm4": (I105 / "round_sys_105a", "cs_warm4"),
              "cs_a3": (I105 / "round_sys_105a", "cs_r1"), "cs_a4": (I105 / "round_sys_105a", "cs_r2")},
}
# fault 11: the same cells from a cold or a slowed round
CS_FAULT = {
    "cs_a1": {"cs_a1": (RTCS / "round_b1_pre", "cs_warm5"), "cs_a2": (RTCS / "round_b1_pre", "cs_pre1")},
    "cs_a2": {"cs_warm": (RTCS / "round_sys_105b", "cs_warm2"), "cs_warm2": (RTCS / "round_sys_105b", "cs_warm3"),
              "cs_warm3": (RTCS / "round_sys_105b", "cs_warm4"), "cs_warm4": (RTCS / "round_sys_105b", "cs_warm5"),
              "cs_a3": (RTCS / "round_sys_105b", "cs_r3"), "cs_a4": (RTCS / "round_sys_105b", "cs_r4")},
}
CS_CLOCK = "2026-12-21T00:00:00Z"      # the CS rows' synthetic clock: a minute a cell, in the plan's order
Q2_GOOD_B = {"q2_32_b1": ("main_105a", "q2_r1"), "q2_32_b2": ("main_105a", "q2_r2"),
             "q2_32_b3": ("main_105b", "q2_r3"), "q2_32_b4": ("main_105b", "q2_r4")}
SHOTS = {"q3a32": ("q3o32", "A"), "q3b32": ("q3x32", "B"), "q3a32r": ("q3o32b", "A"),
         "q3a16": ("q3o16", "A"), "q3b16": ("q3x16", "B"), "q3a16r": ("q3o16", "A"),
         "rta16": ("rto16", "A"), "rtb16": ("rtx16", "B"), "rta16r": ("rto16", "A"),
         "q3a32L": ("q3s32", "A"), "q3b32L": ("q3s32", "B")}
# the training round: every cell's real source row, and the game image pgobox.py's record names
TRAIN_SRC = {"tq2_32_warm": (Q / "round_main_a1", "q2_32_warm", "quake2.exe"),
             "trt16_warm": (Q / "round_main_a1", "rt16_warm", "WolfMP.exe"),
             "tq3_32_warm": (Q / "round_main_a1", "q3_32_warm", "quake3.exe"),
             "tq3_16_warm": (Q / "round_main_a1", "q3_16_warm", "quake3.exe"),
             "ttse_warm": (Q / "round_tse_a1", "tse_warm", "SeriousSam.exe"),
             "td3_warm": (Q / "round_d3_a1", "d3_warm", "DOOM3.exe"),
             "tcs_warm": (I105 / "round_sys_105a", "cs_warm", "hl.exe")}
SENTINELS = ("main#context.gcda", "drivers#glide#fxdd.gcda")
B_DLL = f"opengl32_retail_v0.1.106-pgo124h_{MD5['B'][:8]}.dll"
LODBIAS = ("lodbias: the application set GL_TEXTURE_LOD_BIAS_EXT 0.5 on unit 0 - that unit's texture "
           "gets it from now on (0.1.106 I4)")
EXPECTED_FAULT_LINES = 8        # faults: problem lines (!!!)
EXPECTED_FAULT_NOTES = 8        # faults: answer notes (>>>)
EXPECTED_ANSWER_NOTES = 7       # answers: answer notes (>>>), and no problem
Q3_32_CONFIRMED = {"q3_32_b1": "122.9", "q3_32_b2": "123.0", "q3_32_b3": "122.9", "q3_32_b4": "123.0"}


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


def cs_stamp(rnd, cell):
    """the CS rows' synthetic clock: one minute a cell, cs_a1's first cell at CS_CLOCK"""
    from datetime import datetime, timedelta
    order = [(r, c) for r in ("cs_a1", "cs_b", "cs_a2") for c in CS_GOOD[r]]
    t0 = datetime.strptime(CS_CLOCK, "%Y-%m-%dT%H:%M:%SZ")
    return (t0 + timedelta(minutes=order.index((rnd, cell)))).strftime("%Y-%m-%dT%H:%M:%SZ")


def source_of(rnd, cell, table=None):
    """-> (row, ring path or None)"""
    if rnd.startswith("cs_"):
        folder, src = (table or CS_GOOD)[rnd][cell]
        return dict(src_row(folder, src), stamp=cs_stamp(rnd, cell)), None
    if rnd == "d3_a2" and cell == "d3_warm":
        return src_row(REDO, "d3_proof"), REDO / "ring_cfg5.txt"
    row = src_row(Q / f"round_{rnd}", cell)
    if rnd == "main_b" and cell in Q2_GOOD_B:
        r2, c2 = Q2_GOOD_B[cell]
        row = dict(row, avg_fps=src_row(I105 / f"round_{r2}", c2)["avg_fps"])
    ring = Q / f"round_{rnd}" / "ring_cfg5.txt"
    return row, (ring if rnd[:3] in ("d3_", "tse") else None)


def train_record(cell, exe, prev, counted=True):
    """a pgobox.py-shaped snap record (pgobox.decide's fields + cell, box_files)"""
    n = (prev or {}).get("status_lines", 0)
    runs = (prev or {}).get("runs", 0) + 1
    arcs = (prev or {}).get("arcs", 0) + 1_000_000
    sent = {s: {"runs": runs, "arc_sum": arcs if "fxdd" in s else 5_000, "bytes": 4_096} for s in SENTINELS}
    why = [] if counted else [f"no 'first swap' line from {exe} since the last check: the instrumented ICD never "
                              "drew there", f"no dump line from {exe} since the last check"]
    return {"cell": cell, "exe": exe, "status_lines": n + 3, "new_lines": 3, "unparsed_lines": 0,
            "processes": 1 if counted else 0, "first_swap_lines": 1 if counted else 0,
            "dump_lines": 2 if counted else 0, "detach_dump": counted, "swaps": 4_800 if counted else 0,
            "other_thread_swaps": 0, "other_images": [], "sentinels": sent, "arc_gain": 1_000_000,
            "counted": counted, "why": why, "box_files": 146, "runs": runs, "arcs": arcs}


def training(out, uncounted=(), wrong_icd=()):
    for f in ("cells_train.json", "pieces_train.txt"):
        shutil.copy(GATE / f, out / f)
    (out / "train").mkdir()
    prev = None
    with (out / "train" / "train.jsonl").open("w") as jl:
        for piece, _reads, cells in pieces("train"):
            for cell in cells:
                folder, src, exe = TRAIN_SRC[cell]
                write_row(out / "round_train" / piece / cell / "results.csv", src_row(folder, src),
                          icd_md5=MD5["A" if cell in wrong_icd else "T"], glide3x_md5=GLIDE, status="ok")
                prev = train_record(cell, exe, prev, counted=cell not in uncounted)
                jl.write(json.dumps(prev, sort_keys=True) + "\n")
    (out / "pgo_124").mkdir()
    (out / "pgo_124" / "FETCH_MANIFEST.txt").write_text(
        "".join(f"{c * 32} {n} {name}\n" for c, n, name in
                (("1", 2_588, "pgo_status.txt"), ("2", 6_144, SENTINELS[0]), ("3", 7_168, SENTINELS[1]))))
    (out / "pgo_124_stat.txt").write_text(
        "profstat (synthetic): 145 .gcda, runs [7], 5184 function records, 769 with non-zero arcs\n")
    (out / "b_arm.txt").write_text(f"dll {out / B_DLL}\nmd5 {MD5['B']}\ntag {TAGS['B']}\n")
    (out / "builds").mkdir()
    build_record(out / "builds" / "pgo124h.txt", 0)
    shutil.copy(Q / "icdlog_main_a1.log", out / "icdlog_train.log")


def build_record(path, mismatches=0, missing_fn=0):
    path.write_text(
        "variant pgo124h  (use)  GL_VERSION tag [voodoo-cleanroom 0.1.106-pgo124h]  (synthetic record)\n"
        f"profile verdicts: missing-profile 0, missing-function {missing_fn}, coverage mismatches {mismatches},"
        f" corrupted 0\n"
        f"size 3287176 bytes, md5 {MD5['B']}, ALL PASS\n")


def good(out, uncounted=(), wrong_icd=()):
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    training(out, uncounted, wrong_icd)
    pr_rows, value, writes = [], 4_000_000, 20_000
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
            if reads:      # synthetic counters: DOOM 3 pages, Quake III barely
                d, dw = (41_000, 9_000) if piece.startswith("d3") else (600, 3)
                pr_rows += [(f"{rnd}/{piece}", "before", value, writes), (f"{rnd}/{piece}", "after", value + d, writes + dw)]
                value, writes = value + d + 150, writes + dw + 1
        src = {"cs_a1": I105 / "icdlog_sys_105a.log", "cs_b": I105 / "icdlog_sys_104.log",
               "cs_a2": I105 / "icdlog_sys_105b.log"}.get(rnd, Q / f"icdlog_{rnd}.log")
        shutil.copy(src, out / f"icdlog_{rnd}.log")
    with (out / "pagereads.csv").open("w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(("utc", "step", "when", "value", "writes", "pages_in", "pages_out", "note"))
        w.writerows([("2026-12-24T00:00:00Z", "calib/start", k, v, 19_990, 2 * v, 99_000, "") for k, v in
                     (("calib_1", 3_990_000), ("calib_2", 3_990_900), ("calib_3", 3_990_910))])
        w.writerows([("2026-12-24T00:00:00Z", s, k, v, wr, 2 * v, 5 * wr, "") for s, k, v, wr in pr_rows])
    shots = out / "shots"
    for label, (src, arm) in SHOTS.items():
        d = shots / label
        d.mkdir(parents=True)
        for f in ("fb1.png", "fb2.png", "run.json"):
            shutil.copy(XS / "shots" / src / f, d / f)
        (d / "game.log").write_text(f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {TAGS[arm]}]\n")
        shutil.copy(XS / f"icdlog_shot_{src}.log", out / f"icdlog_shot_{label}.log")
    plant_line(out / "icdlog_tse_b.log", LODBIAS)           # a B process that set its bias: printed
    plant_line(out / "icdlog_main_a1.log", LODBIAS)         # and an A one: printed too (all 0.1.106 source)
    print(f"mksyn: good set in {out}")


def set_fps(path, fps, **more):
    rows = read_csv(path)
    write_row(path, rows[-1], avg_fps=fps, **more)


def set_cs(out, rnd, cells):
    """fault 11: the CS cells of one round replaced by the rows CS_FAULT names (the clock kept)"""
    for cell in cells:
        piece = next(p for p, _, cs in pieces(rnd) if cell in cs)
        row, _ = source_of(rnd, cell, CS_FAULT)
        write_row(out / f"round_{rnd}" / piece / cell / "results.csv", row,
                  icd_md5=MD5[ROUND_ARM[rnd]], glide3x_md5=GLIDE, status="ok")


def answer_faults(out):
    """faults 5, 7, 8, 9, 10, 11: what the answer says (a cost, a different frame, a no-verdict)"""
    for name in ("fb1.png", "fb2.png"):                                                 # 5
        shutil.copy(XS / "shots" / "q3s16" / name, out / "shots" / "q3b16" / name)
    for name in ("fb1.png", "fb2.png"):                                                 # 7
        shutil.copy(XS / "shots" / "q3o32" / name, out / "shots" / "q3a32L" / name)
    for cell in ("q2_32_b1", "q2_32_b2", "q2_32_b3", "q2_32_b4"):                       # 8
        set_fps(out / "round_main_b" / "q2rt" / cell / "results.csv", src_row(Q / "round_main_b", cell)["avg_fps"])
    for cell in ("d3_b1", "d3_b2"):                                                     # 9
        set_fps(out / "round_d3_b" / cell / cell / "results.csv", "11.8", seconds="182.0", frames="2148")
    for name in ("fb1.png", "fb2.png"):                                                 # 10
        shutil.copy(XS / "shots" / "rts16" / name, out / "shots" / "rtb16" / name)
    plant_line(out / "icdlog_shot_rtb16.log", LODBIAS)
    for rnd in CS_FAULT:                                                                # 11
        set_cs(out, rnd, CS_FAULT[rnd])


def faults(out):
    good(out, uncounted=("trt16_warm",), wrong_icd=("tq3_16_warm",))                    # 4, 12
    f = out / "round_cs_b" / "all" / "cs_b3" / "results.csv"                             # 1
    write_row(f, read_csv(f)[-1], icd_md5=MD5["A"])
    (out / "round_tse_a2" / "all" / "tse_a2" / "results.csv").unlink()                  # 2
    plant_line(out / "icdlog_tse_a1.log", "fxSomething: frame 1 drew 2412 triangles", 150)   # 3
    (out / "shots" / "q3a32" / "game.log").write_text(                                  # 6
        f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {TAGS['B']}]\n")
    answer_faults(out)                                                                  # 5 7 8 9 10 11
    build_record(out / "builds" / "pgo124h.txt", missing_fn=260)                        # 13
    (out / "pgo_124_stat.txt").write_text(                                              # 14
        "profstat (synthetic): 145 .gcda, runs [7], 5156 function records, 769 with non-zero arcs\n")
    with (out / "pagereads.csv").open("a", newline="") as f:      # a read that failed: reported only
        csv.writer(f, lineterminator="\n").writerow(
            ("2026-12-24T00:00:00Z", "d3_b/d3_b2", "after", "", "no answer: TimeoutError: late"))
    print(f"mksyn: fourteen faults planted ({EXPECTED_FAULT_LINES} problem lines and {EXPECTED_FAULT_NOTES}"
          f" answer notes expected)")


def answers(out):
    good(out)
    answer_faults(out)
    for cell, fps in Q3_32_CONFIRMED.items():                                           # a confirmed gain
        piece = next(p for p, _, cs in pieces("main_b") if cell in cs)
        set_fps(out / "round_main_b" / piece / cell / "results.csv", fps)
    print(f"mksyn: answers set ({EXPECTED_ANSWER_NOTES} answer notes and no problem expected)")


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    out = Path(sys.argv[1])
    {"good": good, "faults": faults, "answers": answers}[sys.argv[2] if len(sys.argv) > 2 else "good"](out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
