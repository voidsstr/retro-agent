#!/usr/bin/env python3
r"""oossum.py - the summary of the OUT-OF-SAMPLE PGO step on .124 (clean-room lane, 2026-12-24): does the
in-sample step's PGO+LTO build B (0.1.106-pgo124h, 5599d4d2) beat plain 0.1.106 (A, 8b5f1da7) on cells
its training never ran, with the same pictures? Read-only, reads only this folder (and imports the
in-sample step's pgosum.py and checks/mkcells_oos.py). Nothing here talks to the box.

    python3 oossum.py <step folder> [--glide d2c099dc]

IT IS THE IN-SAMPLE SUMMARY'S CODE, NOT A COPY OF ITS RULES. ../icd0106pgo/pgosum.py is loaded as a
module and its own functions run: cells_part (part 1: every cell's row, its icd_md5 = the round's arm,
its glide3x_md5, status ok, an fps, a stamp), speed_verdict (part 2: THE CONFIRM RULE, unchanged -
pgosum.py's docstring part "2. SPEED" and ../icd0106pgo/README.md "### What a gain must be before the
step calls it confirmed"; ../icd0106pgo/checks/kconfirm.py derives its K = sqrt(1.5) / (sqrt(2) x
tan(0.05 pi)) = 5.468), log_part (part 3), frames_part (part 4: trishot.py's frozen frames, the
B-specific rule, the FX_LOD_BIAS=1 control), closes_part (part 6) and key_part (part 7: DOOM 3's CD
key, as the bench's guard reports it). Only its tables are set to this step's: the arms, the rounds
(checks/mkcells_oos.py's), the frame triples, the control, the I4 pair, the shots' arms, the keys
whose closes are read. Three names are mapped, because this step's cell keys are not the in-sample's:
run_fps reads d3_1024 as d3 (frames/seconds) and tsed2 and tfe as tse (the note's "N frames in S s" -
v56k_bench's SeriousSam writes it for The First Encounter too); key_part, which looks for the key
"d3", sees d3_1024 as d3 while it runs (pgosum.title_key, patched for that call and put back).

DOOM 3 WAS DROPPED BY THE USER on 2026-12-28, before the run (DOOM 3 and Counter-Strike: Source are
abandoned on the V5 6000): its cell d3_1024 is in checks/mkcells_oos.py's DROPPED, not in ROWS or ORDER.
So this summary reads six cells, gives no speed verdict for d3_1024 and never counts its absence as a
problem or an answer note; part 8 prints it as "DROPPED by the user". Parts 7, 7b and 7c still run (they
find no DOOM 3 row, and an unredacted guid line anywhere in the folder is still a problem).

What this file adds, because the in-sample step had no such thing:
  2  the speed loop over this step's six keys (pgosum.speed_part names the in-sample's seven and
     adds a "no counted run" note for each of them): speed_verdict per key, the Quake II pair rule for
     BOTH Quake II cells (pgosum.Q2_KEY set to the key for that call: the same rule, the same title)
  4b QUAKE II FRAMES (q2shot.py, v56k_shots.py's end of demo1.dm2 at 1024x768x16): ONE picture a label
     - q2a (A), q2b (B), q2ar (A), q2aL (A with FX_LOD_BIAS=1, the control). One capture has no second
     frame to find the stable rows with, and the end of a Quake II timedemo is not bit-stable run to
     run on .124. Measured at this step's own 1024x768x16: three same-build pairs of the ubcolor gate
     (perf_1220/ubcolor/gate/shots_q2_off1/off2, ub1/ub2, s2ub1/s2ub2) differ in 0 or 30 px exactly,
     by 1 level at most, and in 0 px by more than 8 levels; at 1024x768x32 three runs of one build
     (perf_1223/glide094m_shadow/shots/shot_quake2_m0_1..3) differ in 0-30 px exactly, three of another
     in 30-65 px, and in 0 px by more than 8 levels in any channel (cmp_tl.py's threshold in both
     gates). So a Quake II pixel COUNTS when a channel differs by more than
     Q2_STRONG (8) levels, and the in-sample B-specific rule runs on counted pixels: (B != A1 and B != A2)
     minus (A1 != A2), A1 vs A2 bounded by pgosum.NOISE_MAX. The exact counts are printed beside it,
     never judged. The control triple (q2a, q2aL, q2ar) must show B-specific pixels, or the Quake II
     frame verdict is none (an answer note, as part 4's control)
  5  THE KERNEL DRIVER PAIR (vcr-kmd): kmd_state.py's reads before and after the cells
     (kmd_before.txt, kmd_after.txt) and every cell's versions.json (files.vcr_display,
     files.vcr_miniport). Reported, never required to be a value; a change during the step, or a cell
     without its versions.json, is a problem: the A/B compares two ICDs on ONE kernel
  7b DOOM 3's exe: every DOOM 3 row's game_md5 must be one exe, and one the step knows - the library's
     1.3.1 (aeb70394, 5,836,800 B) or 1.3 (7cd77c22, 5,832,704 B, what .124 had); either is accepted,
     two in one step are a problem (both arms must run the same exe)
  7c DOOM 3's "guid set to" lines: run_step.sh redacts them in every DOOM 3 piece's files; one left in
     a round_d3_* file, or in a log at the top of the folder, is a problem
  8  the answer, per cell, with its axis (what differs from the training: demo, mode or title)

PROBLEMS (!!!) make the RESULT INVALID and the exit 1; ANSWER NOTES (>>>) are the answer (a slower B,
a no-verdict, a different frame) and never void it - pgosum.py's two lists, its wording.
"""
import argparse
import collections
import importlib.util
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
INSAMPLE = HERE.parent / "icd0106pgo" / "pgosum.py"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


P = _load("pgosum_insample", INSAMPLE)
MK = _load("mkcells_oos_for_oossum", HERE / "checks" / "mkcells_oos.py")

# ---------------------------------------------------------------- this step's tables, in pgosum's
P.ARMS = {"A": ("0.1.106", "8b5f1da7"), "B": ("0.1.106-pgo124h", "5599d4d2")}
P.ROUNDS = tuple((rnd, MK.ROUNDS[rnd][0]) for rnd in MK.ORDER)
P.TRIPLES = (("Quake III 640x480x32", "q3a640", "q3b640", "q3a640r"),
             ("RtCW 640x480x16", "rta640", "rtb640", "rta640r"))
P.CONTROL = ("q3a640", "q3a640L", "q3a640r")     # A, A with FX_LOD_BIAS=1, A
P.I4PAIR = ("q3a640L", "q3b640L")
P.SHOT_ARM = {"q3a640": "A", "q3b640": "B", "q3a640r": "A", "rta640": "A", "rtb640": "B", "rta640r": "A",
              "q3a640L": "A", "q3b640L": "B"}
P.CLOSE_KEYS = ("tsed2", "tfe")                  # d3_1024 dropped 2026-12-28 (MK.DROPPED)
FAMILY = {"d3_1024": "d3", "tsed2": "tse", "tfe": "tse"}      # this step's keys -> pgosum's run_fps rules
_RUN_FPS = P.run_fps
P.run_fps = lambda key, row: _RUN_FPS(FAMILY.get(key, key), row)
Q2_KEYS = ("q2d2", "q2_16")

Q2_SHOT_ARM = {"q2a": "A", "q2b": "B", "q2ar": "A", "q2aL": "A"}
Q2_TRIPLE = ("Quake II 1024x768x16", "q2a", "q2b", "q2ar")
Q2_CONTROL = ("q2a", "q2aL", "q2ar")
Q2_PNG = "quake2_1024x768x16_cfg5_4chip-noaa.png"     # v56k_shots.save(): <tid>_<WxHxD>_cfg5_<label>
Q2_STRONG = 8          # levels: a Quake II pixel counts above this (cmp_tl.py's threshold; see the docstring)

NAME = {"q2d2": "Quake II demo2.dm2 1024x768x32", "q2_16": "Quake II demo1.dm2 1024x768x16",
        "q3_640": "Quake III four 640x480x32", "rt_640": "RtCW wolfbench 640x480x16",
        "tsed2": "Serious Sam TSE demo0002 1024x768x32", "tfe": "Serious Sam TFE demoMP0001 1024x768x16",
        "d3_1024": "DOOM 3 demo1 1024x768x32"}
FRAMES_OF = {"q3_640": "Quake III 640x480x32", "rt_640": "RtCW 640x480x16", "q2_16": Q2_TRIPLE[0]}
INSAMPLE_ANSWER = ("the in-sample step (../icd0106pgo, B timed on its own training cells): Quake III"
                   " 1024x768x16 +4.17 % (7.22x), Serious Sam TSE +4.15 % (20.03x) and DOOM 3 640x480"
                   " +9.28 % (78.40x) CONFIRMED; Quake II 1024x768x32 +1.00 % (4.31x) and Quake III"
                   " 1024x768x32 +0.43 % (5.25x) faster, not confirmed; RtCW 1024x768x16 within (+2.24 %);"
                   " Counter-Strike no verdict")

KMD_FILES = {r"c:\windows\system32\vcrdd.dll": "vcr_display", r"c:\windows\system32\drivers\vcrmp.sys": "vcr_miniport"}
KMD_LINE = re.compile(r"^(C:\\\S+): ([0-9a-f]{32}) (\d+) B$", re.I)
D3_EXES = {"aeb70394c2fb93a8d16b727c66fcaf38": "1.3.1 (5,836,800 B, the library's)",
           "7cd77c22b38c223ef1047083e374875a": "1.3 (5,832,704 B, what .124 had)"}
GUID = re.compile(rb"guid set to (?!<redacted>)")


# ---------------------------------------------------------------- 2: speed
def speed_part(runs, notes):
    """-> {key: verdict or None}, this step's six keys in the plan's order (pgosum.speed_verdict each);
    MK.DROPPED's keys are not timed and get no verdict (part 8 names them)"""
    print("\n== 2. SPEED: B against A (A's runs before and after B's); the answer")
    print(f"  rule (pgosum.speed_verdict, unchanged): A's spread = max(A's range, the title's resolution). B is"
          f" SLOWER when mean(A) - mean(B) > that spread; FASTER only when CONFIRMED: mean(B) - mean(A) >"
          f" {P.K_CONFIRM:.2f} x that spread and every B run above every A run (beyond 1x but not that: faster,"
          f" NOT confirmed). Both Quake II cells are also SLOWER when B is slower in every pair a1-b1 ... and"
          f" their mean <= {P.Q2_PAIR_FAIL} % (the in-sample's Quake II rule)")
    verdicts = {}
    saved = P.Q2_KEY
    try:
        for key in MK.ROWS:
            if key not in runs:
                notes.append(f"speed {key}: no counted run at all - no verdict")
                verdicts[key] = None
                print(f"  {key:7s} no counted run")
                continue
            P.Q2_KEY = key if key in Q2_KEYS else saved
            how = "/".join(sorted(runs[key]["how"]))
            lines, more, verdict = P.speed_verdict(runs[key]["A"], runs[key]["B"], key,
                                                   runs[key]["q"] or P.STEP_FPS)
            verdicts[key] = verdict
            if lines:
                lines[0] += f"  [fps: {how}]"
            for line in lines:
                print(line)
            notes.extend(more)
    finally:
        P.Q2_KEY = saved
    return verdicts


# ---------------------------------------------------------------- 4b: Quake II frames
def load_q2(path):
    """-> (size, H x W x 3 int16 array)"""
    import numpy as np
    from PIL import Image
    im = Image.open(path).convert("RGB")
    return im.size, np.asarray(im, dtype=np.int16)


def q2_diff(pa, pb, strong):
    """H x W mask of the pixels that differ: exactly (strong=None), or by more than `strong` levels in a
    channel"""
    d = abs(pa - pb).max(axis=2)
    return d > (0 if strong is None else strong)


def _rows(mask, n=8):
    import numpy as np
    return [int(y) for y in np.flatnonzero(mask.any(axis=1))[:n]]


def q2_frames_part(gate, problems, notes):
    """-> 'SAME' | 'DIFFERS' | None (no verdict) for the Quake II triple"""
    print("\n== 4b. QUAKE II FRAMES: one picture a label (q2shot.py: v56k_shots.py's end of demo1.dm2), all rows;"
          f" a pixel counts when a channel differs by more than {Q2_STRONG} levels; the answer")
    loaded = {}
    for label, arm in Q2_SHOT_ARM.items():
        d = gate / "shots_q2" / label
        try:
            loaded[label] = load_q2(d / Q2_PNG)
        except (OSError, ValueError) as e:
            problems.append(f"Quake II shot {label}: {Q2_PNG} cannot be read ({type(e).__name__})")
            loaded[label] = None
        tag = P.shot_tag(d)
        want = P.ARMS[arm][0]
        if tag != want:
            problems.append(f"Quake II shot {label}: its game log names build {tag or 'none'} (want {want})")

    def triple(what, a1, b, a2):
        la, lb, lc = loaded.get(a1), loaded.get(b), loaded.get(a2)
        if not (la and lb and lc):
            print(f"  {what}: {a1}/{b}/{a2}: a picture is missing - no verdict")
            notes.append(f"{what}: a picture is missing - no frame verdict")
            return None
        if not (la[0] == lb[0] == lc[0]):
            print(f"  {what}: sizes differ {la[0]} {lb[0]} {lc[0]} - no verdict")
            notes.append(f"{what}: the pictures' sizes differ - no frame verdict")
            return None
        ex = [q2_diff(lb[1], la[1], None), q2_diff(lb[1], lc[1], None), q2_diff(la[1], lc[1], None)]
        st = [q2_diff(lb[1], la[1], Q2_STRONG), q2_diff(lb[1], lc[1], Q2_STRONG), q2_diff(la[1], lc[1], Q2_STRONG)]
        spec, spec_ex = st[0] & st[1] & ~st[2], ex[0] & ex[1] & ~ex[2]
        n = [int(m.sum()) for m in st]
        print(f"  {what}: {a1}/{b}/{a2}, {la[0][0]}x{la[0][1]}; counted: B vs A1 {n[0]} px, B vs A2 {n[1]} px,"
              f" A1 vs A2 {n[2]} px (bound {P.NOISE_MAX}); B-specific {int(spec.sum())} px   [exact, not judged:"
              f" {', '.join(str(int(m.sum())) for m in ex)}; B-specific {int(spec_ex.sum())}]", end="")
        if n[2] > P.NOISE_MAX:
            print(" -> NO VERDICT (the two A pictures differ beyond the bound)")
            notes.append(f"{what}: the two A pictures differ in {n[2]} counted px, beyond the {P.NOISE_MAX}"
                         f" px bound - no verdict")
            return None
        return spec

    what, a1, b, a2 = Q2_TRIPLE
    spec = triple(what, a1, b, a2)
    verdict = None
    if spec is not None:
        verdict = "DIFFERS" if spec.any() else "SAME"
        if verdict == "SAME":
            print(" -> SAME FRAME")
        else:
            print(f" -> DIFFERS; rows {_rows(spec)}")
            notes.append(f"{what}: B DIFFERS from both A pictures in {int(spec.sum())} counted px (rows"
                         f" {_rows(spec)}) - the PGO+LTO build must draw plain 0.1.106's frame")
    c = triple("CONTROL (FX_LOD_BIAS=1 as B)", *Q2_CONTROL)
    if c is None:
        notes[-1] += " - so the Quake II frame verdict above is unproven"
        verdict = None
    elif c.any():
        print(" -> the comparison sees a LOD-bias change")
    else:
        print(" -> NOTHING: the comparison is blind")
        notes.append("Quake II control: FX_LOD_BIAS=1 made no B-specific counted pixel - the Quake II frame"
                     " verdict gives no verdict")
        verdict = None
    return verdict


# ---------------------------------------------------------------- 5: the kernel pair
def kmd_part(gate, every, problems):
    print("\n== 5. THE KERNEL DRIVER PAIR (vcr-kmd: vcrdd.dll, vcrmp.sys): reported, never required to be a"
          " value; it must not change during the step")
    reads = {}
    for f in ("kmd_before.txt", "kmd_after.txt"):
        try:
            text = (gate / f).read_text(errors="replace")
        except OSError:
            problems.append(f"{f} is missing (kmd_state.py's read of the kernel pair)")
            continue
        vals = {}
        for line in text.splitlines():
            m = KMD_LINE.match(line.strip())
            if m and m.group(1).lower() in KMD_FILES:
                vals[KMD_FILES[m.group(1).lower()]] = (m.group(2).lower(), int(m.group(3)))
        if "KMD STATE: read" not in text or len(vals) != 2:
            problems.append(f"{f}: kmd_state.py did not read both files (vcrdd.dll, vcrmp.sys)")
            continue
        reads[f] = vals
        print(f"  {f:15s} " + "   ".join(f"{k} {v[0]} {v[1]} B" for k, v in sorted(vals.items())))
    if len(reads) == 2 and reads["kmd_before.txt"] != reads["kmd_after.txt"]:
        problems.append("the kernel driver pair changed during the step (kmd_before.txt / kmd_after.txt): the A/B"
                        " compares two ICDs on one kernel")
    pairs = collections.defaultdict(list)
    for (rnd, name), (piece, row) in every.items():
        if row is None:
            continue                       # part 1 reports the missing row
        vj = P.cell_dir(gate, rnd, piece, name) / "versions.json"
        try:
            files = json.loads(vj.read_text()).get("files") or {}
        except (OSError, ValueError):
            problems.append(f"round_{rnd}/{piece}/{name}: no readable versions.json (the kernel pair the cell ran on)")
            continue
        pair = tuple(((files.get(k) or {}).get("md5") or "?").lower() for k in ("vcr_display", "vcr_miniport"))
        pairs[pair].append(f"{rnd}/{name}")
    for pair, cells in sorted(pairs.items(), key=lambda kv: -len(kv[1])):
        print(f"  cells' versions.json: vcr_display {pair[0]} vcr_miniport {pair[1]}: {len(cells)} cell(s)")
    if len(pairs) > 1:
        problems.append("the cells ran on more than one kernel driver pair (versions.json): "
                        + "; ".join(f"{p[0][:8]}/{p[1][:8]} x{len(c)}" for p, c in pairs.items()))
    before = reads.get("kmd_before.txt")
    if before and len(pairs) == 1:
        want = (before["vcr_display"][0], before["vcr_miniport"][0])
        if next(iter(pairs)) != want:
            problems.append(f"the cells' kernel pair {next(iter(pairs))[0][:8]}/{next(iter(pairs))[1][:8]} is not the"
                            f" one kmd_state.py read before the step ({want[0][:8]}/{want[1][:8]})")


# ---------------------------------------------------------------- 7: DOOM 3
def key_part(gate, every, problems):
    """pgosum.key_part, with d3_1024 read as its key d3 while it runs"""
    real = P.title_key
    P.title_key = lambda name: "d3" if real(name) == "d3_1024" else real(name)
    try:
        P.key_part(gate, every, problems)
    finally:
        P.title_key = real


def d3exe_part(every, problems):
    print("\n== 7b. DOOM 3's exe (the row's game_md5): both arms must run one exe, either build accepted")
    seen = collections.defaultdict(list)
    for (rnd, name), (_piece, row) in every.items():
        if P.title_key(name) == "d3_1024" and row:
            seen[(row.get("game_md5") or "").lower()].append(f"{rnd}/{name}")
    if not seen:
        print("  no DOOM 3 row" + (" (the DOOM 3 cell was dropped by the user before the run: not a problem)"
                                  if "d3_1024" in MK.DROPPED else ""))
    for md5, cells in seen.items():
        print(f"  DOOM3.exe {md5 or '?'} = {D3_EXES.get(md5, 'NOT an exe this step knows')}: {len(cells)} cell(s)")
        if md5 not in D3_EXES:
            problems.append(f"DOOM 3 ran an exe the step does not know (game_md5 {md5[:8] or '?'}: {cells[0]} ...);"
                            " the step accepts 1.3.1 aeb70394 or 1.3 7cd77c22")
    if len(seen) > 1:
        problems.append("the DOOM 3 cells ran more than one DOOM3.exe ("
                        + ", ".join(f"{m[:8] or '?'} x{len(c)}" for m, c in seen.items()) + "): both arms must"
                        " run the same exe")


def guid_part(gate, problems):
    print("\n== 7c. DOOM 3's 'guid set to' lines: redacted by run_step.sh after every DOOM 3 piece")
    files = [p for p in sorted(gate.glob("round_d3_*/**/*")) if p.is_file()]
    files += [p for p in sorted(gate.glob("*")) if p.is_file() and p.suffix.lower() in (".log", ".txt")]
    left = [p for p in files if GUID.search(p.read_bytes())]
    print(f"  {len(files)} file(s) read, {len(left)} with an unredacted line")
    for p in left:
        problems.append(f"{p.relative_to(gate)}: a DOOM 3 'guid set to' line is not redacted")


# ---------------------------------------------------------------- 8: the answer
def answer_part(speed, frames, q2frame):
    print("\n== 8. THE ANSWER: does B (PGO+LTO, trained on the in-sample cells) beat plain 0.1.106 (A) on cells"
          " the training never ran, with the same pictures?")
    pics = dict(frames, **{Q2_TRIPLE[0]: q2frame})
    for key in MK.ROWS:
        v = speed.get(key)
        sp = ("NO VERDICT" if v is None else
              f"B FASTER, confirmed ({v[2]:.2f}x A's spread, every B run above every A run; {v[1]:+.2f} %)"
              if v[0] == "faster" else
              f"faster, NOT confirmed ({v[2]:.2f}x A's spread; a confirm needs {P.K_CONFIRM:.2f}x and every B"
              f" run above every A run; {v[1]:+.2f} %)" if v[0] == "faster-unconfirmed" else
              f"B SLOWER, beyond A's own spread ({v[1]:+.2f} %)" if v[0] == "slower" else
              f"within A's spread ({v[1]:+.2f} %)")
        fr = FRAMES_OF.get(key)
        pic = ("frames not compared in this step (README.md, \"Frames\")" if fr is None else
               {"SAME": "the same frame", "DIFFERS": "a DIFFERENT frame"}.get(pics.get(fr), "no frame verdict"))
        print(f"  {NAME[key]:38s} [{MK.ROWS[key][4]:5s}] {sp}; {pic}")
    for key, (row, when, who, why) in MK.DROPPED.items():
        print(f"  {NAME[key]:38s} [{row[4]:5s}] DROPPED by {who} on {when}, before the run ({why}): not run, no"
              f" verdict - not a failure")
    print("  ([axis] = what differs from the training's nearest cell, oos_plan.txt. A MODE cell runs a training"
          " demo at another size or depth through mostly the same code: weaker evidence that the profile"
          " generalises than a DEMO or TITLE cell. The answer stands only with RESULT: VALID below; the ANSWER"
          " NOTES say why a line is SLOWER or has no verdict.)")
    print(f"  For comparison, {INSAMPLE_ANSWER}.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("gate", type=Path)
    ap.add_argument("--glide", help="the box's system glide3x.dll md5 (8 hex) every row must show")
    a = ap.parse_args()
    gate = a.gate
    problems, notes = [], []
    print(f"ICD 0.1.106 PGO step, OUT OF SAMPLE: {gate}")
    print("  A = " + " ".join(P.ARMS["A"]) + " (plain), B = " + " ".join(P.ARMS["B"]) + " (PGO+LTO, trained on"
          " ../icd0106pgo/cells_train.json; none of this step's cells is one of those: oos_plan.txt)")
    print()
    runs, last, every = P.cells_part(gate, a.glide, problems)
    speed = speed_part(runs, notes)
    files, frames_of, arm_of = [], {}, {}
    for rnd in MK.ORDER:
        arm = MK.ROUNDS[rnd][0]
        for piece, _pr, names in MK.pieces(rnd):
            label = f"{rnd}/{piece}"
            files.append((label, gate / f"icdlog_{rnd}_{piece}.log"))
            arm_of[label] = arm
            row = every.get((rnd, names[-1]), (None, None))[1]
            if not rnd.startswith("ss_") and row:       # Serious Sam's log holds one process a run
                try:
                    frames_of[label] = int(row.get("frames") or 0) or None
                except ValueError:
                    pass
    for label, arm in list(P.SHOT_ARM.items()) + list(Q2_SHOT_ARM.items()):
        files.append((f"shot_{label}", gate / f"icdlog_shot_{label}.log"))
        arm_of[f"shot_{label}"] = arm
    logs = P.log_part(files, problems, frames_of, arm_of)
    frames = P.frames_part(gate, problems, notes, logs)
    q2frame = q2_frames_part(gate, problems, notes)
    kmd_part(gate, every, problems)
    P.closes_part(gate, every)
    key_part(gate, every, problems)
    d3exe_part(every, problems)
    guid_part(gate, problems)
    answer_part(speed, frames, q2frame)
    print("\nANSWER NOTES (what the answer says: a cost, a no-verdict, a different frame - never a fault of"
          " the step):" if notes else "\nANSWER NOTES: none")
    for n in notes:
        print(f"  >>> {n}")
    print("\nPROBLEMS:" if problems else "\nPROBLEMS: none")
    for p in problems:
        print(f"  !!! {p}")
    print("\nRESULT: " + (f"INVALID - {len(problems)} problem(s): a cell, a log, a shot, the kernel pair or DOOM 3's"
                          f" exe, key or guid lines are missing or wrong, so the answer above does not stand"
                          if problems else
                          "VALID - every cell, log, shot, the kernel pair and DOOM 3's exe, key and guid lines are"
                          " whole and right: the answer above stands (its ANSWER NOTES are part of it)"))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
