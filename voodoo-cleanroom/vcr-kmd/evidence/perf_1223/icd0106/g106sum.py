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
   one each) and B's (b1 ... b4; DOOM 3 and TSE b1 b2), in time order (results.csv stamp). A run's fps
   (run_fps): DOOM 3 frames/seconds - its avg_fps has one decimal, and 0.1 fps is 0.84 % at 11.9 fps,
   while 0.1 s of its ~180 s is 0.06 %; TSE the frames and seconds of its own note ("8723 frames in
   166.1 s"); every other title its printed avg_fps.
   - A must have runs both before and after B's (no verdict otherwise).
   - Every title: B fails when mean(A) - mean(B) > A's own spread, the range max(A) - min(A) and
     never less than the title's resolution: the fps one unit of the last printed digit moves (0.1 for
     Quake II/III and RtCW; for a ratio, one unit of its seconds plus one frame), the largest over the
     title's runs. A range of 0 is "no measurable spread", not a spread of zero.
   - Counter-Strike gets NO verdict when a CS round's first timed run is more than CS_CLIMB (3 %)
     below that round's fastest run, warm-ups included (the 0.1.105 gate's gatesum rule, over the
     warm-ups too). CS starts cold after a reboot and needs about eight runs to reach full speed
     (perf_1222/icd0105_rtcs); a cold A run widens A's spread until any B passes.
   - Quake II also: B fails when it is slower than A in EVERY pair (a1-b1 ... a4-b4) and the pairs'
     mean is at or below Q2_PAIR_FAIL (-0.25 %). The 0.1.106-quality gate had -0.29 .. -0.63 %, mean
     -0.45 % (perf_1222/icd0106q): it fails both rules. A's runs sit on both sides of B's, but not
     evenly: B's runs open their round, so A's mean time is not B's, and a drift linear in time still
     adds (A's mean time - B's mean time) x its rate to B - A. The table prints that offset per title.
3. LOGS (I7). Every C:\retrogl.log copy (icdlog_<round>.log, icdlog_shot_<label>.log), cut into
   processes: a process that wrote one line (digits folded) REPEAT_FAIL times or more, or more than
   LINES_FAIL lines, is a per-frame writer (0.1.104/0.1.105: 43-146 lines a process). A "lodbias:"
   line in an A process is a fault (0.1.105 has no such string); in a B process it is printed (I4:
   the application set GL_TEXTURE_LOD_BIAS_EXT itself).
4. FRAMES. Each triple A1 B A2 of trishot.py labels (Quake III 32 and 16 bpp, RtCW 16 bpp), over
   the rows stable in all three: B-specific = the pixels where B differs from BOTH A shots while A1
   and A2 agree. It must be 0 - at default settings 0.1.105 and 0.1.106 draw the same frame (the
   0.1.106-quality gate's logs printed no "lodbias:" line in either title; one printed now is shown
   with the failure, it does not excuse it). Fewer than STABLE_MIN of the rows stable = no verdict,
   and so is repeat noise above NOISE_MAX: A1 and A2 differing in more than NOISE_MAX px, inside which
   B-specific cannot see anything (the 0.1.106-quality gate's triples: 111, 99 and 0 px). Each label's
   game log must name its arm's build. The CONTROL runs as a triple through the SAME computation:
   A1 = q3a32, B = q3a32L (A with FX_LOD_BIAS=1), A2 = q3a32r. Its B-specific count must be above 0,
   or the computation that decides the verdicts is blind to a LOD-bias change (0.1.106-quality's
   control: 10,058 px; the xstrips frames mksyn.py uses: 7 px). The I4 pair (A and B, both
   FX_LOD_BIAS=1) is reported.

REPORTED ONLY (never a PROBLEMS line):
5. PAGING. pagereads.csv: four of XP's cumulative memory counters (Win32_PerfRawData_PerfOS_Memory,
   one wmic EXEC; pagereads.py) read right before and after every DOOM 3 and every Quake III 32-bit
   cell (each a piece of its own), and the calibration reads. PageReadsPersec counts EVERY hard-fault
   read - the page file, but also the file cache, mapped files and images (the game's exe, DLLs and
   data files) and WMI's own start (wmiprvse) - so it is not a paging count by itself.
   PageWritesPersec (write operations) and PagesOutputPersec (pages) count changed pages written out
   to free memory - to the page file, or to a mapped file that was changed: those are the
   memory-pressure signal. .124 has 255 MB of RAM; DOOM 3 asks for 384 MB.
6. CLOSES. For every DOOM 3 and TSE cell, from the kernel ring the piece saved
   (round_<round>/<piece>/ring_cfg5.txt): the game's pid (the last "SLI/AA on" in the cell's time
   window), when its board came back ("SLI/AA off: display reset" or "Glide asked"), when the desktop
   mode was set, and when Glide's views were released ("released N views"). The v56k bench
   (master 3288fa10/73092078) records no close duration - graceful_kill returns only whether the
   image went away, and a forced close is a note on the row - so the times come from the ring, as
   retro-3dfx FINDINGS 2026-12-22 23:40 read them. The RING DOES NOT SAY WHETHER A CLOSE WAS FORCED;
   the row's FORCE note does, for DOOM 3 as for TSE. A release time is a close time only on a row with
   no FORCE note: on a FORCE row it times the kill and the teardown, and is marked "(the kill, not a
   close)". On the earlier rings (icd0106q, icd0105_d3redo) 14 DOOM 3 closes were force-killed at
   10 s: 11 show a release 7.4-12.5 s after the board came back and 3 none; the one DOOM 3 close given
   60 s and not forced (d3redo's d3_proof) released +9.94 s. A close with no release line is reported
   as just that. TSE releases its views well before its process ends, so for TSE the ring times only
   the Glide part. Each DOOM 3 row's base\doomkey note (the bench guards the CD key) is classified
   and printed - never the key.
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
CONTROL = ("q3a32", "q3a32L", "q3a32r")   # A, A with FX_LOD_BIAS=1, A: a triple whose B-specific must be > 0
I4PAIR = ("q3a32L", "q3b32L")          # A and B, both with FX_LOD_BIAS=1: reported
SHOT_ARM = {"q3a32": "A", "q3b32": "B", "q3a32r": "A", "q3a16": "A", "q3b16": "B", "q3a16r": "A",
            "rta16": "A", "rtb16": "B", "rta16r": "A", "q3a32L": "A", "q3b32L": "B"}
REPEAT_FAIL = 100       # one line (digits folded) this often in one process = a per-frame writer
LINES_FAIL = 400        # 0.1.104/0.1.105 processes: 43-146 lines
STABLE_MIN = 0.90       # of the frame's rows, stable in every label compared
NOISE_MAX = 1000        # px: A1 against A2 in a triple above this = no frame verdict (0106q: 111, 99, 0)
STEP_FPS = 0.1          # speed_verdict's default floor: one decimal (the printed avg_fps of Q2/Q3/RtCW)
CS_KEY = "cs"
CS_CLIMB = 0.03         # a CS round whose first timed run is this far below its fastest is not warm
NOTE_FRAMES = re.compile(r"(\d+) frames in ([\d.]+) s")      # TSE's own note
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


def _unit(text):
    """one unit of the last printed digit of a number written as text: '173.5' -> 0.1, '8.007' -> 0.001"""
    s = (text or "").strip()
    return 10.0 ** -len(s.split(".", 1)[1]) if "." in s else 1.0


def run_fps(key, row):
    """-> (fps, resolution, how) of one run's row. DOOM 3: frames/seconds (avg_fps has one decimal: 0.1 fps
    is 0.84 % at 11.9 fps). TSE: the frames and seconds of its own note. Else the printed avg_fps. The
    resolution is the fps one unit of the last printed digit moves; for a ratio, one unit of the seconds
    plus one frame. Raises ValueError when the row has no usable number."""
    if key == "d3":
        try:
            f, s = int(row.get("frames") or ""), float(row.get("seconds") or "")
        except ValueError:
            f = s = 0
        if f > 0 and s > 0:
            return f / s, (f / s) * _unit(row.get("seconds")) / s + 1.0 / s, "frames/seconds"
    if key == "tse":
        m = NOTE_FRAMES.search(row.get("notes") or "")
        if m and int(m.group(1)) > 0 and float(m.group(2)) > 0:
            f, s = int(m.group(1)), float(m.group(2))
            return f / s, (f / s) * _unit(m.group(2)) / s + 1.0 / s, "the note's frames in s"
    text = row.get("avg_fps") or ""
    fps = float(text)
    if fps != fps:
        raise ValueError("avg_fps is not a number")
    return fps, _unit(text), "avg_fps"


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
    runs = collections.defaultdict(lambda: {"A": [], "B": [], "q": 0.0, "how": set()})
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
            key = title_key(name)
            try:
                fps, q, how = run_fps(key, row)
            except ValueError:
                fps, q, how = float("nan"), 0.0, ""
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
                runs[key][arm].append((name, fps, st))
                runs[key]["q"] = max(runs[key]["q"], q)
                runs[key]["how"].add(how)
        last[rnd] = (cells[-1][0], every.get((rnd, cells[-1][0]), (None, None))[1]) if cells else None
        print(f"  round_{rnd:8s} arm {arm} ({want_md5}): {len(cells)} cells, {seen} with a row, {ok} right")
    return runs, last, every


# ---------------------------------------------------------------- 2: speed
def speed_verdict(a, b, key, floor=STEP_FPS):
    """a, b: [(name, fps, stamp)] -> (lines to print, problems). floor: the smallest spread the title's
    numbers can show (its resolution). Pure: the tests call it."""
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
    spread = max(rng, floor)
    gap = ma - mb
    s1 = gap > spread + 1e-9
    out.append(f"  {key:6s} A mean {ma:8.3f} (range {rng:.3f}, resolution {floor:.3f}, spread used {spread:.3f})"
               f"  B mean {mb:8.3f}  B-A {(mb - ma) / ma * 100:+.2f} %  -> "
               + (f"B SLOWER than A by {gap:.3f} fps, beyond A's own spread" if s1 else "within A's spread"))
    if s1:
        probs.append(f"speed {key}: B's mean {mb:.3f} is {gap:.3f} fps below A's {ma:.3f}, beyond A's own "
                     f"spread {spread:.3f} fps")
    ta = sum((st - a[0][2]).total_seconds() for _, _, st in a) / len(a)
    tb = sum((st - a[0][2]).total_seconds() for _, _, st in b) / len(b)
    out.append(f"         A's mean time - B's: {(ta - tb) / 60:+.1f} min (a drift linear in time adds that times"
               f" its rate per minute to B - A)")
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
    out.append("         A " + " ".join(f"{n.rsplit('_', 1)[1]}={f:.3f}" for n, f, _ in a)
               + "   B " + " ".join(f"{n.rsplit('_', 1)[1]}={f:.3f}" for n, f, _ in b))
    return out, probs


def warm_verdict(rounds, key=CS_KEY):
    """rounds: {round: [(name, fps, stamp)]} of one title, warm-ups included -> (lines, problems). A round
    whose first timed run is more than CS_CLIMB below the round's fastest run (warm-ups included) was
    still warming up - or slowed - when it was timed: the title then gets no speed verdict. Pure."""
    lines, cold = [], []
    for rnd in sorted(rounds, key=lambda r: min(x[2] for x in rounds[r]) if rounds[r] else 0):
        rs = sorted(rounds[rnd], key=lambda r: r[2])
        timed = [r for r in rs if "_warm" not in r[0]]
        if not timed:
            continue
        top, first = max(rs, key=lambda r: r[1]), timed[0]
        bad = first[1] < top[1] * (1 - CS_CLIMB) - 1e-9
        lines.append(f"  {key} {rnd}: " + " ".join(f"{f:.1f}" for _, f, _ in rs)
                     + f"  -> first timed {first[0]} {first[1]:.1f} against the round's fastest {top[1]:.1f}"
                     f" ({top[0]}): " + ("NOT WARM" if bad else "warm"))
        if bad:
            cold.append(f"{rnd} (first timed {first[1]:.1f}, {(1 - first[1] / top[1]) * 100:.1f} % below "
                        f"{top[0]}'s {top[1]:.1f})")
    probs = ([f"speed {key}: a round was still warming up (or slowed) when it was timed - {'; '.join(cold)}"
              f" - no verdict (rule: first timed run more than {CS_CLIMB * 100:.0f} % below the round's fastest,"
              f" warm-ups included)"] if cold else [])
    return lines, probs


def cs_rounds(every):
    """{CS round: [(name, fps, stamp)]}, warm-ups included, from every row with status ok"""
    out = collections.defaultdict(list)
    for (rnd, name), (_piece, row) in every.items():
        if title_key(name) != CS_KEY or not row or row.get("status") != "ok":
            continue
        st = stamp_of(row)
        try:
            fps = run_fps(CS_KEY, row)[0]
        except ValueError:
            continue
        if st is not None:
            out[rnd].append((name, fps, st))
    return dict(out)


def speed_part(runs, problems, every=None):
    print("\n== 2. SPEED: B against A (A's runs before and after B's); judged")
    print(f"  rule: B fails when mean(A) - mean(B) > max(A's range, the title's resolution); Quake II also"
          f" when B is slower in every pair a1-b1 ... and their mean <= {Q2_PAIR_FAIL} %; Counter-Strike gets"
          f" no verdict when a round's first timed run is more than {CS_CLIMB * 100:.0f} % below its fastest")
    lines, cs_probs = warm_verdict(cs_rounds(every or {}))
    for l in lines:
        print(l)
    problems.extend(cs_probs)
    for key in sorted(runs):
        if key == CS_KEY and cs_probs:
            print(f"  {key:6s} NO VERDICT: a Counter-Strike round was not warm when it was timed (above)")
            continue
        how = "/".join(sorted(runs[key]["how"]))
        lines, probs = speed_verdict(runs[key]["A"], runs[key]["B"], key, runs[key]["q"] or STEP_FPS)
        if lines:
            lines[0] += f"  [fps: {how}]"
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

    def triple(a1, b, a2):
        """the ONE computation every verdict below uses: (frame size, stable rows, B vs A1, B vs A2,
        A1 vs A2, B-specific) over the rows stable in all three, or a reason it cannot be made"""
        la, lb, lc = get(a1), get(b), get(a2)
        if not (la and lb and lc):
            return "a label is missing"
        if not (la[0] == lb[0] == lc[0]):
            return f"frame sizes differ {la[0]} {lb[0]} {lc[0]}"
        (w, h) = la[0]
        rows = la[2] & lb[2] & lc[2]
        d1, d2, n = diffset(lb[1], la[1], w, rows), diffset(lb[1], lc[1], w, rows), diffset(la[1], lc[1], w, rows)
        return (w, h), rows, d1, d2, n, (d1 & d2) - n

    def judged(what, a1, b, a2):
        """-> the triple's numbers when it can give a verdict, else None (and its problem line)"""
        r = triple(a1, b, a2)
        if isinstance(r, str):
            print(f"  {what}: {a1}/{b}/{a2}: {r} - no verdict")
            problems.append(f"{what}: {r} - no frame verdict")
            return None
        (w, h), rows, d1, d2, n, spec = r
        line = (f"  {what}: {a1}/{b}/{a2}, {len(rows)} of {h} rows stable in all three; B vs A1 {len(d1)} px,"
                f" B vs A2 {len(d2)} px, A1 vs A2 {len(n)} px (repeat noise, bound {NOISE_MAX}); B-specific"
                f" {len(spec)} px")
        if len(rows) < STABLE_MIN * h:
            print(line + " -> NO VERDICT (too few stable rows)")
            problems.append(f"{what}: only {len(rows)} of {h} rows stable - no verdict")
            return None
        if len(n) > NOISE_MAX:
            print(line + " -> NO VERDICT (the two A shots differ beyond the bound: B-specific cannot see"
                         " the pixels they differ in)")
            problems.append(f"{what}: the two A shots differ in {len(n)} px, beyond the {NOISE_MAX} px bound"
                            f" - no verdict")
            return None
        print(line, end="")
        return r

    for what, a1, b, a2 in TRIPLES:
        r = judged(what, a1, b, a2)
        if r is None:
            continue
        spec = r[5]
        if not spec:
            print(" -> SAME FRAME")
        else:
            ys = sorted({y for _, y in spec})
            lb_note = (f"; {b}'s log printed 'lodbias:' (the title set its own LOD bias), which does not"
                       " excuse it here" if lodbias_in(b) else "")
            print(f" -> DIFFERS; rows {ys[:8]}{lb_note}")
            problems.append(f"{what}: B differs from both A shots in {len(spec)} px (rows {ys[:8]}) - 0.1.105 and"
                            f" 0.1.106 must draw the same frame at default settings{lb_note}")

    # The control is a TRIPLE through the same computation, its "B" A with FX_LOD_BIAS=1: a LOD-bias
    # change must come out B-specific, or the computation that decides the verdicts above is blind.
    a1, b, a2 = CONTROL
    r = judged("CONTROL (FX_LOD_BIAS=1 as B)", a1, b, a2)
    if r is None:
        problems[-1] += " - so the frame verdicts above are unproven"
    elif r[5]:
        print(" -> the comparison sees a LOD-bias change")
    else:
        print(" -> NOTHING: the comparison is blind")
        problems.append("control: FX_LOD_BIAS=1 made no B-specific pixel - the frame verdicts give no verdict")

    x, y = I4PAIR
    lx, ly = get(x), get(y)
    if not (lx and ly) or lx[0] != ly[0]:
        print(f"  I4 {x} vs {y}: missing or sizes differ (reported only)")
    else:
        (w, h) = lx[0]
        rows = lx[2] & ly[2]
        d = diffset(lx[1], ly[1], w, rows)
        print(f"  I4 {x} vs {y} (both FX_LOD_BIAS=1; 0.1.105's two-TMU passes kept whatever bias the TMU "
              f"last had, 0.1.106 gives both TMUs the forced bias): {len(d)} px differ over {len(rows)} rows"
              " (reported only)")


# ---------------------------------------------------------------- 5: paging
COUNTERS = (("value", "page reads"), ("writes", "page writes"), ("pages_out", "pages out"))


def _num(r, k):
    v = (r or {}).get(k) or ""
    return int(v) if v.isdigit() else None


def pagereads_part(gate, every):
    print("\n== 5. PAGING: XP's memory counters around each DOOM 3 and Quake III 32-bit cell (reported only)")
    print("  page reads = every hard-fault read (page file, file cache, mapped files and images, WMI's own"
          " start); page writes / pages out = changed pages written out to free memory (page file or a"
          " changed mapped file): the pressure signal")
    f = gate / "pagereads.csv"
    try:
        rows = list(csv.DictReader(f.open(newline="")))
    except OSError:
        print("  pagereads.csv is missing - nothing to report")
        return
    by = collections.OrderedDict()
    for r in rows:
        by.setdefault(r.get("step") or "?", {})[r.get("when") or "?"] = r
    per_key = collections.defaultdict(lambda: collections.defaultdict(list))
    for step, w in by.items():
        if step.startswith("calib/"):
            c = [w.get(k) for k in ("calib_1", "calib_2", "calib_3")]
            for k, what in COUNTERS:
                v = [_num(x, k) for x in c]
                if None in v:
                    print(f"  {step:22s} {what:11s} calibration: incomplete")
                    continue
                print(f"  {step:22s} {what:11s} calibration: a read that starts WMI (after the quiesce's kill)"
                      f" {v[1] - v[0]:+d}, a read with WMI running {v[2] - v[1]:+d}")
            continue
        rnd, _, piece = step.partition("/")
        b, a = w.get("before"), w.get("after")
        row = (every.get((rnd, piece)) or (None, None))[1]
        fps = (row or {}).get("avg_fps") or "?"
        forced = "FORCE-killed" in ((row or {}).get("notes") or "")
        parts, any_delta = [], False
        for k, what in COUNTERS:
            bv, av = _num(b, k), _num(a, k)
            if bv is None or av is None:
                parts.append(f"{what} -")
                continue
            any_delta = True
            parts.append(f"{what} {av - bv:+d}")
            per_key[(title_key(piece), "warm" if "_warm" in piece else "run")][k].append(av - bv)
        if any_delta:
            print(f"  {step:22s} " + ", ".join(parts) + f"  fps {fps}{'  (closed by FORCE)' if forced else ''}")
        else:
            notes = "; ".join(x for x in ((b or {}).get("note"), (a or {}).get("note")) if x)
            print(f"  {step:22s} no delta ({notes or 'a read missing'})")
    for (key, kind), cs in sorted(per_key.items()):
        print(f"  {key:6s} {kind:4s}: " + "; ".join(
            f"{what} per cell median {statistics.median(cs[k]):.0f} (min {min(cs[k])}, max {max(cs[k])},"
            f" {len(cs[k])} cell(s))" for k, what in COUNTERS if cs.get(k)))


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


def close_line(c, created, forced=None):
    """forced: True (the row says FORCE-killed), False (it does not), None (no row: the ring alone, which
    cannot say). On a FORCE row the times are the kill and its teardown, not a close."""
    if c["start"] is None:
        return f"pid {c['pid']}: the board never came back in the window (no 'SLI/AA off' after its last open)"
    t = (created + timedelta(milliseconds=c["start"])).strftime("%H:%M:%S") if created else f"{c['start']} ms"
    s = f"pid {c['pid']}: board back {t} UTC ({c['start_text'][:28]})"
    s += f", desktop mode +{(c['mode'] - c['start']) / 1000:.2f} s" if c["mode"] is not None else ", no desktop mode set"
    s += (f", Glide's views released +{(c['released'] - c['start']) / 1000:.2f} s" if c["released"] is not None
          else ", no 'released views' line in the window")
    if forced:
        s += " (the kill, not a close)"
    return s


def closes_part(gate, every):
    print("\n== 6. CLOSES of DOOM 3 and TSE, from the kernel ring each piece saved (reported only)")
    print("  (master's v56k bench records no close duration; FINDINGS 2026-12-22 23:40 read them from the ring."
          " The ring does not say whether a close was forced: the row's note does. A time is a close time only"
          " on a row with no FORCE note)")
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
        print(f"  {rnd}/{name}: {close_line(game, created, 'FORCE-killed' in note)} - bench: {note}")


def ring_only(path):
    created, ev = read_ring(path)
    print(f"{path}: {len(ev)} events, created {created.isoformat() if created else '?'}")
    print("  (the ring alone: whether a close was forced is in the bench's row note, not here)")
    for c in closes_in(created, ev):
        print("  " + close_line(c, created))


# ---------------------------------------------------------------- 7: DOOM 3's CD key
KEY_NOTES = (("could NOT be put back", "NOT put back"),
             ("check after the close FAILED", "the check after the close FAILED"),
             ("close left base\\doomkey without its CD key - put back", "the close emptied it - put back"),
             ("no valid CD key before the launch - put back", "missing before the launch - put back"),
             ("BY SHAPE ONLY", "checked by shape only"))
KEY_LOG = re.compile(r"!!+ DOOM 3 CD KEY ([A-Z ]+?)(?: from| after|:|$)")


def key_part(gate, every, problems):
    """Each DOOM 3 row's note about base\\doomkey (the bench guards the key before the launch, after the
    close and after the cell, and says on the row what it found and did - never the key), and the bench's
    own '!!! DOOM 3 CD KEY ...' lines in the cell's bench log (round_<round>/<piece>/<cell>.log, written
    by v56k_aa_round), which carry the after-the-cell check too. A key the bench could not put back
    leaves the box without it: a problem."""
    print("\n== 7. DOOM 3's CD key (base\\doomkey), as the bench's guard reports it (never the key)")
    seen = False
    for (rnd, name), (piece, row) in every.items():
        if title_key(name) != "d3":
            continue
        seen = True
        notes = (row or {}).get("notes") or ""
        said = [what for needle, what in KEY_NOTES if needle in notes] or (
            ["no CD-key note (the bench notes a key only when it found it missing or judged it by shape)"]
            if row else ["no row"])
        lines = []
        try:
            for line in (gate / f"round_{rnd}" / piece / f"{name}.log").read_text(errors="replace").splitlines():
                m = KEY_LOG.search(line)
                if m:
                    lines.append(m.group(1).strip())
        except OSError:
            lines = None
        print(f"  {rnd}/{name}: row {', '.join(said)}; bench log "
              + ("not found" if lines is None else (", ".join(lines) if lines else "no CD KEY line")))
        # the log's last put-back wins (the check after the cell may put back what the one after the
        # close could not); without a put-back line in the log, the row's note decides
        acts = [x for x in lines or [] if x in ("PUT BACK", "NOT PUT BACK")]
        if (acts[-1] == "NOT PUT BACK") if acts else "NOT put back" in said:
            problems.append(f"DOOM 3's CD key: {rnd}/{name} - the bench could not put base\\doomkey back"
                            " from the library; the box may be left without its key")
    if not seen:
        print("  no DOOM 3 cell")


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
        speed_part(runs, problems, every)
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
        key_part(gate, every, problems)
    else:
        ap.error("a gate folder, --logs or --ring")
    print("\nPROBLEMS:" if problems else "\nPROBLEMS: none")
    for p in problems:
        print(f"  !!! {p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
