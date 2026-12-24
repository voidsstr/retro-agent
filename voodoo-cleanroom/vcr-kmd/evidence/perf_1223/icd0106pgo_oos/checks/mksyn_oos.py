#!/usr/bin/env python3
r"""mksyn_oos.py - synthetic step folders for oossum.py's dry run and its tests (out-of-sample PGO step,
clean-room lane, 2026-12-24), built from REAL .124 data of earlier gates, the way the in-sample step's
checks/mksyn.py builds pgosum.py's. It reads finished gates' folders (tracked files only) and writes only
under <out>. Nothing here talks to the box.

    python3 checks/mksyn_oos.py <out> [good|faults|answers]

good: the nine rounds of checks/mkcells_oos.py (its cells and pieces files, copied), every cell a REAL .124
row of the same title and mode (TEMPLATES: Quake II 1024x768x16 and x32, Quake III 640x480x32, RtCW
640x480x16, Serious Sam TSE, The First Encounter's auto-demoMP0001 at 1024x768x16, DOOM 3 1024x768x32 -
none has a row of demo2.dm2 or auto-demo0002, which never ran) with: icd_md5 = the round's arm (A
8b5f1da7..., B 5599d4d2...), glide3x_md5 = d2c099dc..., status ok, the stamp a synthetic clock (a minute
a cell in the plan's order) and the fps SET from GOOD_FPS - synthetic numbers, the row's other fields
real. Serious Sam's fps is its note's "N frames in S s" (S kept, N set), DOOM 3's frames/seconds
(frames kept, seconds set); DOOM 3's row note is emptied (the template's is a FORCE close). Beside each
row: a real versions.json with this step's kernel pair (KMD) in files.vcr_display/vcr_miniport, and
for DOOM 3 a synthetic game log whose "guid set to" line is redacted (the template's is not: it is
never copied). The ICD logs are real .124 logs: per piece (every piece is one cell, so one log a cell),
the 0106q gate's per-round logs; per shot, the xstrips gate's shot logs. The Serious Sam and DOOM 3
pieces get the 0106q gate's rings. Shots:
the xstrips gate's real frozen frames, laid out as the in-sample mksyn.py lays them (q3o32 / q3x32 /
q3o32b, rto16 / rtx16 / rto16, the control q3s32). Quake II pictures: three real end-of-demo pictures
of ONE build (perf_1223/glide094m_shadow, shot_quake2_m0_1..3, 1024x768x32, saved here under this
step's x16 name) as q2a, q2b, q2ar - they differ in 0-30 px exactly and in none by more than 8 levels
- and q2aL = q2a with a 64x64 block raised 40 levels (a synthetic stand-in for a LOD-bias change).
kmd_before.txt and kmd_after.txt hold kmd_state.py's lines for today's pair.
Expected: RESULT: VALID, no problem, no answer note, exit 0.

faults: good, then eleven planted faults. oossum.py must report exactly EXPECTED_FAULT_LINES (11)
problem lines (!!!) and EXPECTED_FAULT_NOTES (2) answer notes (>>>), RESULT: INVALID, exit 1:
  1 a B Quake II demo2 cell (q2d2_b3) that loaded A's ICD; Quake II's pair rule then has 4 A and 3 B
    runs                                                                         1 problem, 1 note
  2 a missing TFE counted cell (tfe_a2): its row; TFE's speed then has no A run after B  1 problem, 1 note
  3 a process that wrote one line 150 times in a piece's ICD log (I7; main_a1/q3_640_a1) 1 problem
  4 a Quake III shot whose game log names the B build (q3a640)                  1 problem
  5 a Quake II picture whose game log names the A build (q2b)                   1 problem
  6 the kernel pair read after the step differs from the one before (vcrdd.dll) 1 problem
  7 a cell without its versions.json (rt_640_a3)                                 1 problem
  8 a DOOM 3 cell that ran the other DOOM3.exe (d3_1024_b2: 1.3.1 among 1.3)     1 problem
  9 a DOOM 3 game log whose "guid set to" line was not redacted (d3_1024_a2)     1 problem
 10 a DOOM 3 row whose CD key the bench could NOT put back (d3_1024_b1)          1 problem
 11 a TSE cell whose glide3x md5 is not the box's (tsed2_b1)                     1 problem

answers: good, then what the answer may say without the step being wrong: Quake III 640's B runs a
CONFIRMED gain (146.5 146.6 146.5 146.6 against A 145.1 145.3 145.2 145.1: 6.87x A's spread, every B
run above every A run); TSE demo0002 faster, NOT confirmed (B 50.40 50.45 against A 50.20 50.27);
RtCW 640 B slower (107.6 107.7 107.6 107.7 against A's mean 108.25); Quake II demo2 B slower in every
pair by -0.31 % (the pair rule) and beyond A's spread; a Quake II B picture with a 16x16 block raised
(DIFFERS); a Quake III B shot that is the LOD-bias frame (q3s32: DIFFERS). And THE FLOOR of A's spread
(the title's resolution, pgosum.speed_verdict's `floor`): Quake II 1024x768x16 with every A run 173.1
and every B run 173.2 - A's range is 0, B is one unit of the printed fps higher - and DOOM 3 with both
A runs 2148 frames in 226.1 s and both B runs in 226.0 s (one unit of the seconds). Both must read
"within A's spread": with no floor, a range of 0 would make one unit a CONFIRMED gain (every B run above
every A run). oossum.py must report no problem and exactly EXPECTED_ANSWER_NOTES (5) answer notes,
RESULT: VALID, exit 0.
"""
import csv
import io
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GATE = HERE.parent
EV = GATE.parents[1]                                     # .../evidence
sys.path.insert(0, str(HERE))
import mkcells_oos as mk  # noqa: E402

Q = EV / "perf_1222" / "icd0106q"
XS = EV / "perf_1221" / "icd0105_xstrips"
Q2PIC = EV / "perf_1223" / "glide094m_shadow" / "shots"
MD5 = {"A": "8b5f1da7c7a72098219d5c37441ffd48", "B": "5599d4d24d7e7fbc561f6a105bb03372"}
TAGS = {"A": "0.1.106", "B": "0.1.106-pgo124h"}
GLIDE = "d2c099dcec69fad30b6aace6d3eecf5f"
KMD = {"vcr_display": ("C:\\WINDOWS\\system32\\vcrdd.dll", "52818d769bdde94bdadcb96c943771f8", "140670"),
       "vcr_miniport": ("C:\\WINDOWS\\system32\\drivers\\vcrmp.sys", "acded001a9557f87e8ff8891c2590913", "138035")}
D3_13, D3_131 = "7cd77c22b38c223ef1047083e374875a", "aeb70394c2fb93a8d16b727c66fcaf38"
TEMPLATES = {"q2d2": EV / "perf_1223/icd0106pgo/round_main_a2/q2rt/q2_32_a3",
             "q2_16": EV / "perf_1221/icd0105_xstrips/round_xs_main/q2_o1",
             "q3_640": EV / "perf_1220/asmquake/ab_quake/q3_c_640_b",
             "rt_640": EV / "perf_1221/icd0105_xstrips/round_xs_rt/rt640_o3",
             "tsed2": EV / "perf_1223/icd0106pgo/round_tse_a2/all/tse_a2",
             "tfe": EV / "perf_1215/reinventfx/tfe_mp1_cfg5/ss1mp_1024x16",
             "d3_1024": EV / "perf_1219/icd0100/round_0100/d3_0100_unset_1024"}
VERSIONS = Q / "round_main_a1" / "q2_32_a1" / "versions.json"
FAMILY = {"d3_1024": "d3", "tsed2": "tse", "tfe": "tse"}
NOTE_FRAMES = re.compile(r"(\d+) frames in ([\d.]+) s")
CLOCK = "2026-12-25T00:00:00Z"
# counted runs in time order: the main keys a1 a2 | b1 b2 b3 b4 | a3 a4, the others a1 | b1 b2 | a2
RUN_ORDER = {"main": ("a1", "a2", "b1", "b2", "b3", "b4", "a3", "a4"), "other": ("a1", "b1", "b2", "a2")}
GOOD_FPS = {"q2d2": (160.1, 160.3, 160.2, 160.4, 160.3, 160.2, 160.2, 160.4),
            "q2_16": (173.0, 173.2, 173.1, 173.2, 173.0, 173.3, 173.1, 173.1),
            "q3_640": (145.1, 145.3, 145.2, 145.2, 145.4, 145.3, 145.2, 145.1),
            "rt_640": (108.1, 108.4, 108.3, 108.2, 108.5, 108.2, 108.2, 108.3),
            "tsed2": (50.20, 50.25, 50.24, 50.27),
            "tfe": (75.10, 75.20, 75.25, 75.30),
            "d3_1024": (9.50, 9.51, 9.51, 9.52)}
ANSWER_FPS = {"q3_640": {"b1": 146.5, "b2": 146.6, "b3": 146.5, "b4": 146.6},       # a confirmed gain
              "tsed2": {"b1": 50.40, "b2": 50.45},                                  # faster, not confirmed
              "rt_640": {"b1": 107.6, "b2": 107.7, "b3": 107.6, "b4": 107.7},       # slower
              "q2d2": {"b1": 159.6, "b2": 159.8, "b3": 159.7, "b4": 159.9},         # slower, every pair
              # the floor: A's range 0, B one unit of the resolution higher - within, never a confirmed gain
              "q2_16": {"a1": 173.1, "a2": 173.1, "a3": 173.1, "a4": 173.1,         # avg_fps: one unit = 0.1
                        "b1": 173.2, "b2": 173.2, "b3": 173.2, "b4": 173.2},
              "d3_1024": {"a1": 9.50, "a2": 9.50, "b1": 9.505, "b2": 9.505}}        # 2148 frames in 226.1 s / 226.0 s
SHOTS = {"q3a640": ("q3o32", "A"), "q3b640": ("q3x32", "B"), "q3a640r": ("q3o32b", "A"),
         "rta640": ("rto16", "A"), "rtb640": ("rtx16", "B"), "rta640r": ("rto16", "A"),
         "q3a640L": ("q3s32", "A"), "q3b640L": ("q3s32", "B")}
Q2SHOTS = {"q2a": ("shot_quake2_m0_1", "A"), "q2b": ("shot_quake2_m0_2", "B"), "q2ar": ("shot_quake2_m0_3", "A"),
           "q2aL": ("shot_quake2_m0_1", "A")}
Q2_SRC = "quake2_1024x768x32_cfg5_4chip-noaa.png"
Q2_PNG = "quake2_1024x768x16_cfg5_4chip-noaa.png"
LOGSRC = {"main": Q / "icdlog_main_a1.log", "ss": Q / "icdlog_tse_a1.log", "d3": Q / "icdlog_d3_a1.log"}
RINGSRC = {"ss": Q / "round_tse_a1" / "ring_cfg5.txt", "d3": Q / "round_d3_a1" / "ring_cfg5.txt"}
D3LOG = "doom3-retrogl_1024x768_32_cfg5.log"
EXPECTED_FAULT_LINES = 11       # faults: problem lines (!!!)
EXPECTED_FAULT_NOTES = 2        # faults: answer notes (>>>)
EXPECTED_ANSWER_NOTES = 5       # answers: answer notes (>>>), and no problem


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


def fps_fields(key, row, fps):
    """the fields that carry `fps` for this key's family (pgosum.run_fps reads them back)"""
    fam = FAMILY.get(key, key)
    if fam == "tse":
        notes = row.get("notes") or ""
        m = NOTE_FRAMES.search(notes)
        if not m:
            raise SystemExit(f"mksyn_oos: the {key} template's note has no 'N frames in S s'")
        s = float(m.group(2))
        n = round(fps * s)
        return {"notes": notes[:m.start()] + f"{n} frames in {m.group(2)} s" + notes[m.end():],
                "avg_fps": f"{n / s:.1f}"}
    if fam == "d3":
        frames = int(row["frames"])
        secs = f"{frames / fps:.1f}"
        return {"seconds": secs, "avg_fps": f"{frames / float(secs):.1f}"}
    return {"avg_fps": f"{fps:.1f}"}


def run_fps_of(key, run, table=None):
    order = RUN_ORDER["main" if key in mk.MAIN else "other"]
    fps = dict(zip(order, GOOD_FPS[key]))
    fps.update((table or {}).get(key, {}))
    return fps[run] if run in fps else GOOD_FPS[key][0]          # a warm-up: the first run's number


def stamp(i):
    from datetime import datetime, timedelta
    t0 = datetime.strptime(CLOCK, "%Y-%m-%dT%H:%M:%SZ")
    return (t0 + timedelta(minutes=i)).strftime("%Y-%m-%dT%H:%M:%SZ")


def family_of(rnd):
    return rnd.split("_", 1)[0]               # main / ss / d3


def kmd_text(display_md5=None):
    lines = []
    for k in ("vcr_display", "vcr_miniport"):
        path, md5, size = KMD[k]
        if k == "vcr_display" and display_md5:
            md5 = display_md5
        lines.append(f"{path}: {md5} {size} B")
    return "\n".join(lines + ["KMD STATE: read"]) + "\n"


def versions_json(path):
    d = json.loads(VERSIONS.read_text())
    files = d.setdefault("files", {})
    for k, (p, md5, size) in KMD.items():
        files[k] = {"path": p, "size": size, "md5": md5}
    path.write_text(json.dumps(d, indent=1) + "\n")


def d3_log(path, guid="<redacted>"):
    path.write_text("--------- Initializing File System ----------\nCurrent search path:\n  C:/Games/Doom3/base\n"
                    f"guid set to {guid}\n--------- Game Map Shutdown ----------\nshutdown terminal support\n")


def cell_dir(out, rnd, cell):
    piece = next(p for p, _pr, ns in mk.pieces(rnd) if cell in ns)
    return out / f"round_{rnd}" / piece / cell


def plant_line(path, line, times=1, after="host process"):
    lines = path.read_text(encoding="latin-1").splitlines()
    i = next(n for n, l in enumerate(lines) if after in l) + 1
    path.write_text("\n".join(lines[:i] + [line] * times + lines[i:]) + "\n", encoding="latin-1")


def q2_picture(src, dst, box=None):
    """a real Quake II picture saved under this step's name; box = (x, y, size): raised 40 levels"""
    from PIL import Image
    im = Image.open(src).convert("RGB")
    if box:
        x0, y0, n = box
        px = im.load()
        for y in range(y0, y0 + n):
            for x in range(x0, x0 + n):
                px[x, y] = tuple(min(255, c + 40) if c < 200 else c - 40 for c in px[x, y])
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst)


def good(out, table=None):
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    tmpl = {k: read_csv(d / "results.csv")[-1] for k, d in TEMPLATES.items()}
    i = 0
    for rnd in mk.ORDER:
        arm = mk.ROUNDS[rnd][0]
        for f in (f"cells_{rnd}.json", f"pieces_{rnd}.txt"):
            shutil.copy(GATE / f, out / f)
        fam = family_of(rnd)
        for piece, _pr, names in mk.pieces(rnd):
            for cell in names:
                key = mk.key_of(cell)
                run = cell.rsplit("_", 1)[1]
                row = dict(tmpl[key])
                if key == "d3_1024":
                    row["notes"] = ""
                    row["game_md5"] = D3_13
                d = out / f"round_{rnd}" / piece / cell
                write_row(d / "results.csv", row, icd_md5=MD5[arm], glide3x_md5=GLIDE, status="ok", stamp=stamp(i),
                          **fps_fields(key, row, run_fps_of(key, run, table)))
                versions_json(d / "versions.json")
                if key == "d3_1024":
                    d3_log(d / D3LOG)
                i += 1
            shutil.copy(LOGSRC[fam], out / f"icdlog_{rnd}_{piece}.log")
            if fam in RINGSRC:
                shutil.copy(RINGSRC[fam], out / f"round_{rnd}" / piece / "ring_cfg5.txt")
    for label, (src, arm) in SHOTS.items():
        d = out / "shots" / label
        d.mkdir(parents=True)
        for f in ("fb1.png", "fb2.png", "run.json"):
            shutil.copy(XS / "shots" / src / f, d / f)
        (d / "game.log").write_text(f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {TAGS[arm]}]\n")
        shutil.copy(XS / f"icdlog_shot_{src}.log", out / f"icdlog_shot_{label}.log")
    for label, (src, arm) in Q2SHOTS.items():
        d = out / "shots_q2" / label
        q2_picture(Q2PIC / src / Q2_SRC, d / Q2_PNG, (480, 352, 64) if label == "q2aL" else None)
        (d / "game.log").write_text("------- console log -------\nGL_VENDOR: Brian Paul\nGL_VERSION: 1.2 Mesa 6.2.2"
                                    f" [voodoo-cleanroom {TAGS[arm]}]\n")
        shutil.copy(XS / "icdlog_shot_q3o32.log", out / f"icdlog_shot_{label}.log")
    (out / "kmd_before.txt").write_text(kmd_text())
    (out / "kmd_after.txt").write_text(kmd_text())
    print(f"mksyn_oos: good set in {out}")


def set_row(out, rnd, cell, **change):
    p = cell_dir(out, rnd, cell) / "results.csv"
    write_row(p, read_csv(p)[-1], **change)


def faults(out):
    good(out)
    set_row(out, "main_b", "q2d2_b3", icd_md5=MD5["A"])                                       # 1
    (cell_dir(out, "ss_a2", "tfe_a2") / "results.csv").unlink()                               # 2
    plant_line(out / "icdlog_main_a1_q3_640_a1.log", "fxSomething: frame 1 drew 2412 triangles", 150)  # 3
    (out / "shots" / "q3a640" / "game.log").write_text(                                        # 4
        f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {TAGS['B']}]\n")
    (out / "shots_q2" / "q2b" / "game.log").write_text(                                        # 5
        f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {TAGS['A']}]\n")
    (out / "kmd_after.txt").write_text(kmd_text(display_md5="f8364ee63bf1341166534e4190058760"))  # 6
    (cell_dir(out, "main_a2", "rt_640_a3") / "versions.json").unlink()                         # 7
    set_row(out, "d3_b", "d3_1024_b2", game_md5=D3_131, game_size="5836800")                  # 8
    d3_log(cell_dir(out, "d3_a2", "d3_1024_a2") / D3LOG, guid="SYNTHETIC0GUID")                # 9
    set_row(out, "d3_b", "d3_1024_b1", notes="base\\doomkey could NOT be put back from the library")  # 10
    set_row(out, "ss_b", "tsed2_b1", glide3x_md5="07c96fd9035cbe325a7b4d188b23ff37")           # 11
    print(f"mksyn_oos: eleven faults planted ({EXPECTED_FAULT_LINES} problem lines and {EXPECTED_FAULT_NOTES}"
          f" answer notes expected)")


def answers(out):
    good(out, ANSWER_FPS)
    q2_picture(Q2PIC / Q2SHOTS["q2b"][0] / Q2_SRC, out / "shots_q2" / "q2b" / Q2_PNG, (200, 120, 16))
    for name in ("fb1.png", "fb2.png"):
        shutil.copy(XS / "shots" / "q3s32" / name, out / "shots" / "q3b640" / name)
    print(f"mksyn_oos: answers set ({EXPECTED_ANSWER_NOTES} answer notes and no problem expected)")


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    out = Path(sys.argv[1])
    {"good": good, "faults": faults, "answers": answers}[sys.argv[2] if len(sys.argv) > 2 else "good"](out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
