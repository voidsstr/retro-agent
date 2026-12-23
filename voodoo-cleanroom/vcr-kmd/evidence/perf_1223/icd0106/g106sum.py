#!/usr/bin/env python3
r"""g106sum.py - the table of the ICD 0.1.106 gate on .124 (clean-room lane, 2026-12-23).
It reads files only and never talks to the box.

    g106sum.py <gate folder> [--glide <8 hex>]   the whole table; exit 1 = something missing or wrong
    g106sum.py --logs <C:\retrogl.log copy>...      part 3 only, on any copies of the ICD's log
    g106sum.py --ring <ring_cfg5.txt>              part 6 only: every board close in one kernel ring

Arms: A = ICD 0.1.105 a73eb2b5 (perf_1221/icd0105), B = ICD 0.1.106 8b5f1da7 (this folder: 0.1.105
merged with 0.1.106-quality, plus the early exit in fxSetupLodBias). Twelve rounds (checks/mkcells.py),
each run as one or more pieces; a cell's row is round_<round>/<piece>/<cell>/results.csv.

JUDGED (each failure is a line under PROBLEMS, and the exit is 1):
1. CELLS. Every cell of the twelve rounds (warm-ups included) has a results.csv row with status ok,
   avg_fps, icd_md5 = its round's arm and, with --glide, glide3x_md5 = the box's system Glide.
2. SPEED. Per title, A's counted runs (a1 a2 in the first A round, a3 a4 in the last; DOOM 3 and TSE
   one each) and B's (b1 ... b4; DOOM 3 and TSE b1 b2), in time order (results.csv stamp).
   - A must have runs both before and after B's (no verdict otherwise).
   - Every title: B fails when mean(A) - mean(B) > A's own spread, the range max(A) - min(A) and
     never less than STEP_FPS (0.1 fps: Quake II/III, RtCW, DOOM 3 and TSE print one decimal, so a
     range of 0 is "no measurable spread", not a spread of zero).
   - Quake II also: B fails when it is slower than A in EVERY pair (a1-b1 ... a4-b4: A's runs on
     both sides of B's, so the mean of the pair differences cancels a drift linear in time) and that
     mean is at or below Q2_PAIR_FAIL (-0.25 %). The 0.1.106-quality gate had -0.29 .. -0.63 %,
     mean -0.45 % (perf_1222/icd0106q): it fails both rules.
3. LOGS (I7). Every C:\retrogl.log copy (icdlog_<round>.log, icdlog_shot_<label>.log), cut into
   processes: a process that wrote one line (digits folded) REPEAT_FAIL times or more, or more than
   LINES_FAIL lines, is a per-frame writer (0.1.104/0.1.105: 43-146 lines a process). A "lodbias:"
   line in an A process is a fault (0.1.105 has no such string); in a B process it is printed (I4:
   the application set GL_TEXTURE_LOD_BIAS_EXT itself).
4. FRAMES. Each triple A1 B A2 of trishot.py labels (Quake III 32 and 16 bpp, RtCW 16 bpp), over
   the rows stable in all three: B-specific = the pixels where B differs from BOTH A shots while A1
   and A2 agree. It must be 0 - at default settings 0.1.105 and 0.1.106 draw the same frame (the
   0.1.106-quality gate's logs printed no "lodbias:" line in either title; one printed now is shown
   with the failure, it does not excuse it). Fewer than STABLE_MIN of the rows stable = no verdict.
   Each label's game log must name its arm's build. The CONTROL (A against A with FX_LOD_BIAS=1)
   must differ, or the comparison is blind. The I4 pair (A and B, both FX_LOD_BIAS=1) is reported.

REPORTED ONLY (never a PROBLEMS line):
5. PAGE READS. pagereads.csv: XP's cumulative hard page-read counter read right before and after
   every DOOM 3 and every Quake III 32-bit cell (pagereads.py; each is a piece of its own), and the
   calibration reads. .124 has 255 MB of RAM; DOOM 3 asks for 384 MB.
6. CLOSES. For every DOOM 3 and TSE cell, from the kernel ring the piece saved
   (round_<round>/<piece>/ring_cfg5.txt): the game's pid (the last "SLI/AA on" in the cell's time
   window), when its board came back ("SLI/AA off: display reset" or "Glide asked"), when the desktop
   mode was set, and when Glide's views were released ("released N views": the unmap). The v56k bench
   (master 3288fa10/73092078) records no close duration - graceful_kill returns only whether the
   image went away, and a forced close is a note on the row - so the durations come from the ring,
   as retro-3dfx FINDINGS 2026-12-22 23:40 read them. A process killed before Glide's unmap leaves no
   "released views" line. TSE releases its views well before its process ends, so for TSE the ring
   times only the Glide part; the row's note says whether the process outlived the bench's 10 s.
"""
import argparse
import collections
import csv
import json
import re
import statistics
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ARMS = {"A": ("0.1.105", "a73eb2b5"), "B": ("0.1.106", "8b5f1da7")}
ROUNDS = (("cs_a1", "A"), ("cs_b", "B"), ("cs_a2", "A"),
          ("main_a1", "A"), ("main_b", "B"), ("main_a2", "A"),
          ("tse_a1", "A"), ("d3_a1", "A"), ("tse_b", "B"), ("d3_b", "B"), ("tse_a2", "A"), ("d3_a2", "A"))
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
STEP_FPS = 0.1          # the smallest spread the timedemos can show (one decimal)
Q2_KEY = "q2_32"
Q2_PAIR_FAIL = -0.25    # % - the Quake II pair rule (0.1.106-quality: -0.45 %)
CLOSE_KEYS = ("d3", "tse")
TAG = re.compile(rb"\[voodoo-cleanroom (\d+\.\d+\.\d+(?:-[A-Za-z0-9._]+)?)\]")


def title_key(name):
    """q3_16_a1 -> q3_16, q3_16_warm2 -> q3_16, d3_b2 -> d3, cs_warm -> cs"""
    return name.split("_warm")[0] if "_warm" in name else name.rsplit("_", 1)[0]


def read_row(path):
    try:
        rows = list(csv.DictReader(path.open(newline="", encoding="utf-8", errors="replace")))
    except OSError:
        return None
    return rows[-1] if rows else None


def stamp_of(row):
    try:
        return datetime.strptime((row or {}).get("stamp") or "", "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def piece_of(gate, rnd):
    """{cell: piece} from pieces_<round>.txt ("<piece> <P|-> <cell,cell,...>")"""
    out = {}
    try:
        lines = (gate / f"pieces_{rnd}.txt").read_text().splitlines()
    except OSError:
        return None
    for line in lines:
        parts = line.split()
        if len(parts) == 3:
            for c in parts[2].split(","):
                out[c] = parts[0]
    return out


def cell_dir(gate, rnd, piece, name):
    return gate / f"round_{rnd}" / piece / name


# ---------------------------------------------------------------- 1: cells
def cells_part(gate, glide, problems):
    """-> (runs {key: {arm: [(name, fps, stamp)]}}, last {rnd: (cell, row)}, every {(rnd, cell): (piece, row)})"""
    print("== 1. CELLS: the ICD each cell loaded (results.csv icd_md5), round by round")
    runs = collections.defaultdict(lambda: {"A": [], "B": []})
    last, every = {}, {}
    for rnd, arm in ROUNDS:
        cf = gate / f"cells_{rnd}.json"
        pieces = piece_of(gate, rnd)
        if not cf.is_file() or pieces is None:
            problems.append(f"cells_{rnd}.json or pieces_{rnd}.txt is missing")
            continue
        cells = json.loads(cf.read_text())
        want_md5 = ARMS[arm][1]
        seen = ok = 0
        for name, *_ in cells:
            piece = pieces.get(name)
            if piece is None:
                problems.append(f"round_{rnd}: cell {name} is in no piece of pieces_{rnd}.txt")
                continue
            row = read_row(cell_dir(gate, rnd, piece, name) / "results.csv")
            every[(rnd, name)] = (piece, row)
            if row is None:
                problems.append(f"round_{rnd}/{piece}/{name}: no results.csv row")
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
            st = stamp_of(row)
            if st is None:
                bad.append("no stamp")
            if bad:
                problems.append(f"round_{rnd}/{piece}/{name}: " + ", ".join(bad))
                continue
            ok += 1
            if "_warm" not in name:
                runs[title_key(name)][arm].append((name, fps, st))
        last[rnd] = (cells[-1][0], every.get((rnd, cells[-1][0]), (None, None))[1]) if cells else None
        print(f"  round_{rnd:8s} arm {arm} ({want_md5}): {len(cells)} cells, {seen} with a row, {ok} right")
    return runs, last, every


# ---------------------------------------------------------------- 2: speed
def speed_verdict(a, b, key):
    """a, b: [(name, fps, stamp)] -> (lines to print, problems). Pure: the tests call it."""
    out, probs = [], []
    a = sorted(a, key=lambda r: r[2])
    b = sorted(b, key=lambda r: r[2])
    if len(a) < 2 or not b:
        probs.append(f"speed {key}: A {len(a)} run(s), B {len(b)} - no verdict (A needs a run on each side of B)")
        return out, probs
    if not (a[0][2] < b[0][2] and a[-1][2] > b[-1][2]):
        probs.append(f"speed {key}: A's runs are not on both sides of B's in time - no verdict")
        return out, probs
    fa, fb = [f for _, f, _ in a], [f for _, f, _ in b]
    ma, mb = statistics.mean(fa), statistics.mean(fb)
    rng = max(fa) - min(fa)
    spread = max(rng, STEP_FPS)
    gap = ma - mb
    s1 = gap > spread + 1e-9
    out.append(f"  {key:6s} A mean {ma:8.2f} (range {rng:.2f}, spread used {spread:.2f})  B mean {mb:8.2f}"
               f"  B-A {(mb - ma) / ma * 100:+.2f} %  -> "
               + (f"B SLOWER than A by {gap:.2f} fps, beyond A's own spread" if s1 else "within A's spread"))
    if s1:
        probs.append(f"speed {key}: B's mean {mb:.2f} is {gap:.2f} fps below A's {ma:.2f}, beyond A's own "
                     f"spread {spread:.2f} fps")
    if len(a) == len(b):
        d = [(fbi - fai) / fai * 100.0 for fai, fbi in zip(fa, fb)]
        out.append(f"         pairs a1-b1 ... : " + " ".join(f"{x:+.2f}" for x in d)
                   + f" %, mean {statistics.mean(d):+.2f} %")
        if key == Q2_KEY:
            every_slower = all(fbi < fai for fai, fbi in zip(fa, fb))
            s2 = every_slower and statistics.mean(d) <= Q2_PAIR_FAIL + 1e-9
            out.append(f"         Quake II rule: B slower in {sum(fbi < fai for fai, fbi in zip(fa, fb))} of "
                       f"{len(d)} pairs, mean {statistics.mean(d):+.2f} % (fails: every pair and <= "
                       f"{Q2_PAIR_FAIL:+.2f} %) -> " + ("FAIL" if s2 else "ok"))
            if s2:
                probs.append(f"Quake II: B slower than A in every pair ({' '.join(f'{x:+.2f}' for x in d)} %), "
                             f"mean {statistics.mean(d):+.2f} % <= {Q2_PAIR_FAIL:+.2f} % - the 0.1.106-quality cost")
    elif key == Q2_KEY:
        probs.append(f"Quake II: A {len(a)} runs and B {len(b)} - the pair rule needs as many of each: no verdict")
    out.append("         A " + " ".join(f"{n.rsplit('_', 1)[1]}={f:.2f}" for n, f, _ in a)
               + "   B " + " ".join(f"{n.rsplit('_', 1)[1]}={f:.2f}" for n, f, _ in b))
    return out, probs


def speed_part(runs, problems):
    print("\n== 2. SPEED: B against A (A's runs before and after B's); judged")
    print(f"  rule: B fails when mean(A) - mean(B) > max(A's range, {STEP_FPS} fps); Quake II also when B is"
          f" slower in every pair a1-b1 ... and their mean <= {Q2_PAIR_FAIL} %")
    for key in sorted(runs):
        lines, probs = speed_verdict(runs[key]["A"], runs[key]["B"], key)
        for l in lines:
            print(l)
        problems.extend(probs)
    for key in ("cs", "q2_32", "rt16", "q3_32", "q3_16", "tse", "d3"):
        if key not in runs:
            problems.append(f"speed {key}: no counted run at all - no verdict")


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
    print("\n== 3. C:\\retrogl.log (I7: lines per process; I4: 'lodbias:' lines); judged")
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
                problems.append(f"{label}: a 'lodbias:' line in an A (0.1.105) process - 0.1.105 cannot print it")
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
    print("\n== 4. FRAMES: one frozen frame per label (trishot.py), over rows stable in every label; judged")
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
            problems.append(f"{what}: a label is missing - no frame verdict")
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
        else:
            ys = sorted({y for _, y in spec})
            lb_note = (f"; {b}'s log printed 'lodbias:' (the title set its own LOD bias), which does not"
                       " excuse it here" if lodbias_in(b) else "")
            print(line + f" -> DIFFERS; rows {ys[:8]}{lb_note}")
            problems.append(f"{what}: B differs from both A shots in {len(spec)} px (rows {ys[:8]}) - 0.1.105 and"
                            f" 0.1.106 must draw the same frame at default settings{lb_note}")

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
            print(f"  I4 {x} vs {y} (both FX_LOD_BIAS=1; 0.1.105's two-TMU passes kept whatever bias the TMU "
                  f"last had, 0.1.106 gives both TMUs the forced bias): {len(d)} px differ over {len(rows)} rows"
                  " (reported only)")


# ---------------------------------------------------------------- 5: page reads
def pagereads_part(gate, every):
    print("\n== 5. PAGE READS: XP's hard page-read counter around each DOOM 3 and Quake III 32-bit cell"
          " (reported only)")
    f = gate / "pagereads.csv"
    try:
        rows = list(csv.DictReader(f.open(newline="")))
    except OSError:
        print("  pagereads.csv is missing - nothing to report")
        return
    by = collections.OrderedDict()
    for r in rows:
        by.setdefault(r.get("step") or "?", {})[r.get("when") or "?"] = r
    per_key = collections.defaultdict(list)
    for step, w in by.items():
        if step.startswith("calib/"):
            v = [w.get(k, {}).get("value") or "" for k in ("calib_1", "calib_2", "calib_3")]
            if all(x.isdigit() for x in v):
                c1, c2, c3 = (int(x) for x in v)
                print(f"  {step:22s} calibration: a read that starts WMI (after the quiesce's kill) "
                      f"{c2 - c1:+d}, a read with WMI running {c3 - c2:+d}")
            else:
                print(f"  {step:22s} calibration: incomplete {v}")
            continue
        rnd, _, piece = step.partition("/")
        bv, av = (w.get("before") or {}).get("value") or "", (w.get("after") or {}).get("value") or ""
        row = (every.get((rnd, piece)) or (None, None))[1]
        fps = (row or {}).get("avg_fps") or "?"
        forced = "FORCE-killed" in ((row or {}).get("notes") or "")
        if bv.isdigit() and av.isdigit():
            delta = int(av) - int(bv)
            per_key[(title_key(piece), "warm" if "_warm" in piece else "run")].append(delta)
            print(f"  {step:22s} before {int(bv):9d} after {int(av):9d}  delta {delta:8d}  fps {fps}"
                  f"{'  (closed by FORCE)' if forced else ''}")
        else:
            notes = "; ".join(x for x in ((w.get("before") or {}).get("note"), (w.get("after") or {}).get("note")) if x)
            print(f"  {step:22s} before {bv or '-':>9s} after {av or '-':>9s}  no delta ({notes or 'a read missing'})")
    for (key, kind), ds in sorted(per_key.items()):
        print(f"  {key:6s} {kind:4s}: {len(ds)} cell(s), page reads per cell median {statistics.median(ds):.0f}"
              f" (min {min(ds)}, max {max(ds)})")


# ---------------------------------------------------------------- 6: closes
def read_ring(path):
    """-> (created datetime UTC or None, [(seq, ms, code, pid, text)])"""
    try:
        lines = path.read_bytes().decode("latin-1", "replace").splitlines()
    except OSError:
        return None, []
    created = None
    if lines and lines[0].startswith("#vcrlog"):
        m = re.search(r"created=([0-9a-fA-F]+)", lines[0])
        if m:
            created = datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=int(m.group(1), 16) // 10)
    ev = []
    for line in lines[1:]:
        f = line.split("\t")
        if len(f) < 11 or not f[0].strip().isdigit() or not f[1].strip().isdigit():
            continue
        try:
            ev.append((int(f[0]), int(f[1]), f[4].strip(), f[5].strip(), "\t".join(f[10:]).strip()))
        except ValueError:
            continue
    return created, ev


def closes_in(created, ev, t0=None, t1=None):
    """Every board close in the ring between UTC t0 and t1: [{pid, on, start, start_text, mode, released,
    events}] with times as ring ms. A close = the last "SLI/AA on" of a pid, the first "SLI/AA off" after
    it (the board coming back), the first "mode set done" and "released N views" of that pid after that.
    events = the pid's ring lines in the window (a game makes hundreds, a board probe a handful)."""
    def utc(ms):
        return created + timedelta(milliseconds=ms) if created else None

    win = [e for e in ev if (t0 is None or (utc(e[1]) and utc(e[1]) >= t0)) and
           (t1 is None or (utc(e[1]) and utc(e[1]) < t1))]
    ons = {}
    for seq, ms, code, pid, text in win:
        if code == "701" and text.startswith("SLI/AA on"):
            ons[pid] = (seq, ms)
    count = collections.Counter(e[3] for e in win)
    out = []
    for pid, (seq_on, ms_on) in sorted(ons.items(), key=lambda kv: kv[1][0]):
        after = [e for e in win if e[3] == pid and e[0] > seq_on]
        off = next((e for e in after if e[2] == "701" and e[4].startswith("SLI/AA off")), None)
        rec = {"pid": pid, "on": ms_on, "start": None, "start_text": None, "mode": None, "released": None,
               "events": count[pid]}
        if off:
            rec["start"], rec["start_text"] = off[1], off[4]
            later = [e for e in after if e[0] > off[0]]
            m = next((e for e in later if e[2] == "303" and e[4] == "mode set done"), None)
            r = next((e for e in later if e[2] == "605" and e[4].startswith("released")), None)
            rec["mode"] = m[1] if m else None
            rec["released"] = r[1] if r else None
        out.append(rec)
    return out


def close_line(c, created):
    if c["start"] is None:
        return f"pid {c['pid']}: the board never came back in the window (no 'SLI/AA off' after its last open)"
    t = (created + timedelta(milliseconds=c["start"])).strftime("%H:%M:%S") if created else f"{c['start']} ms"
    s = f"pid {c['pid']}: board back {t} UTC ({c['start_text'][:28]})"
    s += f", desktop mode +{(c['mode'] - c['start']) / 1000:.2f} s" if c["mode"] is not None else ", no desktop mode set"
    s += (f", Glide's views released +{(c['released'] - c['start']) / 1000:.2f} s" if c["released"] is not None
          else ", NO 'released views' (the process ended before Glide's unmap: force-killed)")
    return s


def closes_part(gate, every):
    print("\n== 6. CLOSES of DOOM 3 and TSE, from the kernel ring each piece saved (reported only)")
    print("  (master's v56k bench records no close duration; FINDINGS 2026-12-22 23:40 read them from the ring)")
    stamps = sorted(st for (_, row) in every.values() if row and (st := stamp_of(row)))
    for (rnd, name), (piece, row) in every.items():
        if title_key(name) not in CLOSE_KEYS:
            continue
        note = "FORCE-killed after WM_CLOSE (row note)" if "FORCE-killed" in ((row or {}).get("notes") or "") \
            else "gone within the bench's close allowance"
        st = stamp_of(row)
        if row is None or st is None:
            print(f"  {rnd}/{name}: no row - nothing to place in the ring")
            continue
        nxt = next((s for s in stamps if s > st), None)
        created, ev = read_ring(gate / f"round_{rnd}" / piece / "ring_cfg5.txt")
        if not ev:
            print(f"  {rnd}/{name}: no ring saved for piece {piece} - bench: {note}")
            continue
        cl = closes_in(created, ev, st, nxt)
        if not cl:
            print(f"  {rnd}/{name}: no board open in the ring between its start and the next cell - bench: {note}")
            continue
        game = max(cl, key=lambda c: (c["events"], c["on"]))   # the game, not a glideprobe after a failed cell
        print(f"  {rnd}/{name}: {close_line(game, created)} - bench: {note}")


def ring_only(path):
    created, ev = read_ring(path)
    print(f"{path}: {len(ev)} events, created {created.isoformat() if created else '?'}")
    for c in closes_in(created, ev):
        print("  " + close_line(c, created))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("gate", nargs="?", type=Path)
    ap.add_argument("--glide", help="the box's system glide3x.dll md5 (8 hex) every row must show")
    ap.add_argument("--logs", nargs="+", type=Path, help="part 3 only, on these log copies")
    ap.add_argument("--ring", type=Path, help="part 6 only, on one ring_cfg5.txt")
    a = ap.parse_args()
    problems = []
    if a.ring:
        ring_only(a.ring)
        return 0
    if a.logs:
        log_part([(f"{p.parent.name}/{p.name}", p) for p in a.logs], problems)
    elif a.gate:
        gate = a.gate
        print(f"ICD 0.1.106 gate: {gate}")
        print("  A = " + " ".join(ARMS["A"]) + ", B = " + " ".join(ARMS["B"]))
        runs, last, every = cells_part(gate, a.glide, problems)
        speed_part(runs, problems)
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
        pagereads_part(gate, every)
        closes_part(gate, every)
    else:
        ap.error("a gate folder, --logs or --ring")
    print("\nPROBLEMS:" if problems else "\nPROBLEMS: none")
    for p in problems:
        print(f"  !!! {p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
