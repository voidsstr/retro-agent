#!/usr/bin/env python3
r"""q106sum.py - the table of the ICD 0.1.106-quality gate on .124 (clean-room lane, 2026-12-22).
It reads files only and never talks to the box.

    q106sum.py <gate folder> [--glide <8 hex>]       the whole table; exit 1 = something missing or wrong
    q106sum.py --logs <C:\retrogl.log copy>...         part 3 only, on any copies of the ICD's log

Arms: A = ICD 0.1.104 c8a1f86d (the release), B = ICD 0.1.106-quality 7cc87709 (the candidate, built from 455aae9).

1. CELLS. Every timed cell of the nine rounds (ROUNDS below, cells from cells_<round>.json) must have
   a results.csv row with status ok whose icd_md5 is its round's arm and, with --glide, whose
   glide3x_md5 is the box's system Glide. A cell that is missing, failed or ran the wrong ICD is a
   FAIL: an A/B that may have run one arm twice is no A/B.
2. SPEED. Per title, the counted runs in time order: A a1 a2 (first A round) ... a3 a4 (last A
   round), B b1 ... b4, paired a1-b1 ... a4-b4. A's runs sit on both sides of B's, so the mean of
   the pair differences cancels a drift linear in time. Reported only: none of the fixes is meant
   to change the speed.
3. LOGS (I7, I4). Every C:\retrogl.log copy the gate fetched (icdlog_<round>.log after each round,
   icdlog_shot_<label>.log after each shot), cut into processes (one "DllMain PROCESS_ATTACH" block
   each): the exe, the lines and bytes, the frames the process drew where the gate knows them (the
   clean-room classes delete the log at every run, so a main or DOOM 3 round leaves only its LAST
   cell's process, whose results.csv has the frame count), the most repeated line (digits folded)
   and every "lodbias:" line (I4: the application set GL_TEXTURE_LOD_BIAS_EXT itself - only a
   0.1.106 build can print it). I7 FAILS when a process wrote one line REPEAT_FAIL times or more, or
   more than LINES_FAIL lines: a writer per frame (or per draw) in steady state. Up to 0.1.105 a
   process wrote 43-146 lines whatever its frame count (--logs on perf_1221's logs: Quake III 55
   lines at 1260 frames, a Quake III frozen-frame shot of thousands of frames 56, DOOM 3 143 at
   2148 frames).
4. FRAMES. Each triple A1 B A2 of trishot.py labels (one frozen frame drawn by A, then B, then A
   again). Over the rows stable in all three (a row that differs between a label's own two captures
   is a flip race and is left out): D1 = the pixels where B differs from A1, D2 = from A2, N = where
   A1 differs from A2 (the frozen frame is not always the same frame twice - perf_1221/icd0105_xstrips
   saw 58 px of row 19 differ between two runs of one build). B-specific = D1 & D2 - N: where B
   differs from BOTH A shots while they agree. 0 = the same frame. More is a FAIL unless B's own log
   printed "lodbias:" (that title set its own LOD bias, and I4 changes its multitextured passes by
   design: reported, not a FAIL). Fewer than STABLE_MIN of the rows stable in all three = no verdict
   (FAIL). Each label's game log must name its arm's build (GL_VERSION "[voodoo-cleanroom ...]").
   The CONTROL pair (A, and A with FX_LOD_BIAS=1) must differ: a comparison that cannot see a
   LOD-bias change gives no verdict. The I4 pair (A and B, both with FX_LOD_BIAS=1) is reported only.
"""
import argparse
import collections
import csv
import json
import re
import statistics
import sys
from pathlib import Path

ARMS = {"A": ("0.1.104", "c8a1f86d"), "B": ("0.1.106-quality", "7cc87709")}
ROUNDS = (("main_a1", "A"), ("d3_a1", "A"), ("tse_a1", "A"),
          ("main_b", "B"), ("d3_b", "B"), ("tse_b", "B"),
          ("main_a2", "A"), ("d3_a2", "A"), ("tse_a2", "A"))
TRIPLES = (("Quake III 1024x768x32", "q3a32", "q3b32", "q3a32r"),
           ("Quake III 1024x768x16", "q3a16", "q3b16", "q3a16r"),
           ("RtCW 1024x768x16", "rta16", "rtb16", "rta16r"))
CONTROL = ("q3a32", "q3a32L")          # A, A with FX_LOD_BIAS=1: must differ
I4PAIR = ("q3a32L", "q3b32L")          # A and B, both with FX_LOD_BIAS=1: reported
SHOT_ARM = {"q3a32": "A", "q3b32": "B", "q3a32r": "A", "q3a16": "A", "q3b16": "B", "q3a16r": "A",
            "rta16": "A", "rtb16": "B", "rta16r": "A", "q3a32L": "A", "q3b32L": "B"}
REPEAT_FAIL = 100       # one line (digits folded) this often in one process = a per-frame writer
LINES_FAIL = 400        # 0.1.104/0.1.105 processes: 43-146 lines
STABLE_MIN = 0.90       # of the frame's rows, stable in every label compared
TAG = re.compile(rb"\[voodoo-cleanroom (\d+\.\d+\.\d+(?:-[A-Za-z0-9._]+)?)\]")


def title_key(name):
    """q3_16_a1 -> q3_16, q3_16_warm_b -> q3_16, d3_b2 -> d3"""
    return name.split("_warm")[0] if "_warm" in name else name.rsplit("_", 1)[0]


def read_row(path):
    try:
        rows = list(csv.DictReader(path.open(newline="", encoding="utf-8", errors="replace")))
    except OSError:
        return None
    return rows[-1] if rows else None


# ---------------------------------------------------------------- 1 + 2: cells and speed
def cells_part(gate, glide, problems):
    print("== 1. CELLS: the ICD each timed cell loaded (results.csv icd_md5)")
    runs = collections.defaultdict(lambda: {"A": [], "B": []})
    last = {}
    for rnd, arm in ROUNDS:
        cf = gate / f"cells_{rnd}.json"
        if not cf.is_file():
            problems.append(f"{cf.name} is missing")
            continue
        cells = json.loads(cf.read_text())
        want_md5 = ARMS[arm][1]
        seen = ok = 0
        for name, *_ in cells:
            row = read_row(gate / f"round_{rnd}" / name / "results.csv")
            if row is None:
                problems.append(f"round_{rnd}/{name}: no results.csv row")
                continue
            seen += 1
            icd, gl = (row.get("icd_md5") or "")[:8], (row.get("glide3x_md5") or "")[:8]
            bad = []
            if row.get("status") != "ok":
                bad.append(f"status {row.get('status')!r}")
            if icd != want_md5:
                bad.append(f"icd md5 {icd or '?'} (want {arm} {want_md5})")
            if glide and gl != glide:
                bad.append(f"glide3x md5 {gl or '?'} (want {glide})")
            try:
                fps = float(row.get("avg_fps") or "nan")
            except ValueError:
                fps = float("nan")
            if fps != fps:
                bad.append("no fps")
            if bad:
                problems.append(f"round_{rnd}/{name}: " + ", ".join(bad))
                continue
            ok += 1
            if "_warm" not in name:
                runs[title_key(name)][arm].append((name, fps))
        last[rnd] = (cells[-1][0], read_row(gate / f"round_{rnd}" / cells[-1][0] / "results.csv")) if cells else None
        print(f"  round_{rnd:8s} arm {arm} ({want_md5}): {len(cells)} cells, {seen} with a row, {ok} right")
    return runs, last


def speed_part(runs):
    print("\n== 2. SPEED: B against A, pairs a1-b1 ... (A's runs on both sides of B's)")
    print(f"  {'title':8s} {'A median':>9s} {'B median':>9s} {'pairs':>5s} {'mean B-A':>9s}  range of the pair differences")
    for key in sorted(runs):
        a, b = runs[key]["A"], runs[key]["B"]
        if not a or not b:
            print(f"  {key:8s} A {len(a)} runs, B {len(b)} runs - no comparison")
            continue
        pairs = list(zip(a, b))
        d = [(fb - fa) / fa * 100.0 for (_, fa), (_, fb) in pairs]
        note = "" if len(a) == len(b) else f"  (A {len(a)} runs, B {len(b)}: {len(pairs)} paired)"
        print(f"  {key:8s} {statistics.median(f for _, f in a):9.2f} {statistics.median(f for _, f in b):9.2f}"
              f" {len(pairs):5d} {statistics.mean(d):+8.2f}%  {min(d):+.2f} .. {max(d):+.2f} %{note}")
        print("           A " + " ".join(f"{n.rsplit('_', 1)[1]}={f:.1f}" for n, f in a)
              + "   B " + " ".join(f"{n.rsplit('_', 1)[1]}={f:.1f}" for n, f in b))


# ---------------------------------------------------------------- 3: logs
def blocks(text):
    out, cur = [], None
    for line in text.splitlines():
        if "DllMain PROCESS_ATTACH" in line:
            cur = [line]
            out.append(cur)
        elif cur is not None:
            cur.append(line)
    return out


def block_facts(b):
    host = next((l.split(":", 1)[1].strip() for l in b if l.startswith("  host process")), "?")
    folded = collections.Counter(re.sub(r"\d+", "#", l.strip())[:100] for l in b)
    top, n = folded.most_common(1)[0]
    return {"exe": host.rsplit("\\", 1)[-1], "lines": len(b), "bytes": sum(len(l) + 1 for l in b),
            "top": top, "top_n": n, "lodbias": [l.strip()[:200] for l in b if "lodbias:" in l]}


def log_part(files, problems, frames_of=None, arm_of=None):
    """files: [(label, path)]; frames_of[label] = frames of the log's last process when known;
    arm_of[label] = 'A'/'B' when known. Returns {label: [facts...]}."""
    print("\n== 3. C:\\retrogl.log (I7: lines per process; I4: 'lodbias:' lines)")
    out = {}
    for label, path in files:
        if not path.is_file():
            problems.append(f"{path.name} is missing (the ICD log of {label})")
            continue
        bl = blocks(path.read_bytes().decode("latin-1", "replace"))
        if not bl:
            problems.append(f"{path.name}: no process block")
        facts = [block_facts(b) for b in bl]
        out[label] = facts
        arm = (arm_of or {}).get(label)
        for i, f in enumerate(facts, 1):
            fr = (frames_of or {}).get(label) if i == len(facts) else None
            per = f", {f['lines'] / fr:.3f} lines a frame over {fr} frames" if fr else ""
            print(f"  {label:14s} {arm or '?'} #{i} {f['exe']:16s} {f['lines']:4d} lines {f['bytes']:6d} B{per};"
                  f" most repeated x{f['top_n']}: {f['top'][:70]}")
            for l in f["lodbias"]:
                print(f"      {l}")
            if f["top_n"] >= REPEAT_FAIL or f["lines"] > LINES_FAIL:
                problems.append(f"I7: {label} process #{i} ({f['exe']}) wrote {f['lines']} lines, one of them "
                                f"x{f['top_n']}: a per-frame writer?")
            if arm == "A" and f["lodbias"]:
                problems.append(f"{label}: a 'lodbias:' line in an A (0.1.104) process - 0.1.104 cannot print it")
    return out


# ---------------------------------------------------------------- 4: frames
def load_label(d):
    from PIL import Image
    a = Image.open(d / "fb1.png").convert("RGB")
    b = Image.open(d / "fb2.png").convert("RGB")
    if a.size != b.size:
        raise ValueError(f"{d.name}: fb1 {a.size} and fb2 {b.size}")
    w, h = a.size
    pa, pb, s = a.tobytes(), b.tobytes(), w * 3
    stable = {y for y in range(h) if pa[y * s:(y + 1) * s] == pb[y * s:(y + 1) * s]}
    return (w, h), pa, stable


def diffset(pa, pb, w, rows):
    out, s = set(), w * 3
    for y in rows:
        ra, rb = pa[y * s:(y + 1) * s], pb[y * s:(y + 1) * s]
        if ra != rb:
            out.update((x, y) for x in range(w) if ra[3 * x:3 * x + 3] != rb[3 * x:3 * x + 3])
    return out


def shot_tag(d):
    try:
        found = TAG.findall((d / "game.log").read_bytes())
    except OSError:
        return None
    return found[-1].decode() if found else None


def frames_part(gate, problems, logs):
    print("\n== 4. FRAMES: one frozen frame per label (trishot.py), compared over rows stable in every label")
    shots = gate / "shots"
    loaded = {}

    def get(label):
        if label not in loaded:
            d = shots / label
            try:
                loaded[label] = load_label(d)
            except (OSError, ValueError) as e:
                problems.append(f"shot {label}: {e}")
                loaded[label] = None
            want = ARMS[SHOT_ARM[label]][0]
            tag = shot_tag(d)
            if tag != want:
                problems.append(f"shot {label}: its game log names build {tag or 'none'} (want {want})")
            try:
                rj = json.loads((d / "run.json").read_text())
                if not rj.get("still_rows"):
                    print(f"  ({label}: trishot's own check says the frame MOVED between its two captures)")
            except (OSError, ValueError):
                pass
        return loaded[label]

    def lodbias_in(label):
        return any(f["lodbias"] for f in logs.get(f"shot_{label}", []))

    for what, a1, b, a2 in TRIPLES:
        la, lb, lc = get(a1), get(b), get(a2)
        if not (la and lb and lc):
            print(f"  {what}: a label is missing - no verdict")
            continue
        if not (la[0] == lb[0] == lc[0]):
            problems.append(f"{what}: frame sizes differ {la[0]} {lb[0]} {lc[0]}")
            continue
        (w, h) = la[0]
        rows = la[2] & lb[2] & lc[2]
        d1, d2, n = diffset(lb[1], la[1], w, rows), diffset(lb[1], lc[1], w, rows), diffset(la[1], lc[1], w, rows)
        spec = (d1 & d2) - n
        line = (f"  {what}: {a1}/{b}/{a2}, {len(rows)} of {h} rows stable in all three; B vs A1 {len(d1)} px,"
                f" B vs A2 {len(d2)} px, A1 vs A2 {len(n)} px (repeat noise); B-specific {len(spec)} px")
        if len(rows) < STABLE_MIN * h:
            print(line + " -> NO VERDICT (too few stable rows)")
            problems.append(f"{what}: only {len(rows)} of {h} rows stable - no verdict")
        elif not spec:
            print(line + " -> SAME FRAME")
        elif lodbias_in(b):
            ys = sorted({y for _, y in spec})
            print(line + f" -> DIFFERS, and the title set its own LOD bias ('lodbias:' in {b}'s log):"
                  f" I4, by design; rows {ys[:8]}")
        else:
            ys = sorted({y for _, y in spec})
            print(line + f" -> DIFFERS; rows {ys[:8]}")
            problems.append(f"{what}: B differs from both A shots in {len(spec)} px (rows {ys[:8]}) and its log"
                            " printed no 'lodbias:' line - not expected from any of the six fixes")

    for (x, y), role in ((CONTROL, "control"), (I4PAIR, "I4")):
        lx, ly = get(x), get(y)
        if not (lx and ly) or lx[0] != ly[0]:
            print(f"  {role} {x} vs {y}: missing or sizes differ")
            if role == "control":
                problems.append(f"control {x} vs {y}: missing - the frame verdicts above are unproven")
            continue
        (w, h) = lx[0]
        rows = lx[2] & ly[2]
        d = diffset(lx[1], ly[1], w, rows)
        if role == "control":
            ok = bool(d)
            print(f"  CONTROL {x} vs {y} (FX_LOD_BIAS=1): {len(d)} px differ over {len(rows)} rows -> "
                  + ("the comparison sees a LOD-bias change" if ok else "NOTHING: the comparison is blind"))
            if not ok:
                problems.append("control: FX_LOD_BIAS=1 changed no pixel - the frame verdicts give no verdict")
        else:
            print(f"  I4 {x} vs {y} (both FX_LOD_BIAS=1; 0.1.104's two-TMU passes kept whatever bias the TMU "
                  f"last had, 0.1.106 gives both TMUs the forced bias): {len(d)} px differ over {len(rows)} rows"
                  " (reported only)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("gate", nargs="?", type=Path)
    ap.add_argument("--glide", help="the box's system glide3x.dll md5 (8 hex) every row must show")
    ap.add_argument("--logs", nargs="+", type=Path, help="part 3 only, on these log copies")
    a = ap.parse_args()
    problems = []
    if a.logs:
        log_part([(f"{p.parent.name}/{p.name}", p) for p in a.logs], problems)
    elif a.gate:
        gate = a.gate
        print(f"ICD 0.1.106-quality gate: {gate}")
        print("  A = " + " ".join(ARMS["A"]) + ", B = " + " ".join(ARMS["B"]))
        runs, last = cells_part(gate, a.glide, problems)
        speed_part(runs)
        files, frames_of, arm_of = [], {}, {}
        for rnd, arm in ROUNDS:
            files.append((rnd, gate / f"icdlog_{rnd}.log"))
            arm_of[rnd] = arm
            if not rnd.startswith("tse") and last.get(rnd) and last[rnd][1]:
                try:
                    frames_of[rnd] = int(last[rnd][1].get("frames") or 0) or None
                except ValueError:
                    pass
        for label, arm in SHOT_ARM.items():
            files.append((f"shot_{label}", gate / f"icdlog_shot_{label}.log"))
            arm_of[f"shot_{label}"] = arm
        logs = log_part(files, problems, frames_of, arm_of)
        frames_part(gate, problems, logs)
    else:
        ap.error("a gate folder or --logs")
    print("\nPROBLEMS:" if problems else "\nPROBLEMS: none")
    for p in problems:
        print(f"  !!! {p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
