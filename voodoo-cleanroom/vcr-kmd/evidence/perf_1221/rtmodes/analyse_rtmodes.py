#!/usr/bin/env python3
"""analyse_rtmodes.py - why RtCW's timedemo reads two speeds (run_rtmodes.sh, clean-room lane, 2026-12-22).

Each run's game log gives the game's own result ("421 frames, 4.1 seconds: 101.8 fps"). Each run's stack
profile gives every frame's length (the time between two SwapBuffers) and the busy stack samples inside it
(a sample taken while the thread is blocked counts only as "idle" in the header and has no record).

Locating the demo in a run's frames: the load ends with one long frame (the renderer drawing every image
once - "NNN msec to draw all images" in the game's log - 290-630 ms here) followed by a frame under 1 ms.
The frame after that is the demo's first frame, F. The game counts 421 frames, F to F+420. Frame F+420
reads the end of the demo: the game prints its result, then resolves wolfmotd.idsoftware.com (the log's
next line), which makes that frame long - so it is checked that F+420 is the longest frame after the demo.
The clock covers part of F and all of F+1..F+419, so

    timed part of F = the game's time (421 / fps) - the sum of frames F+1..F+419
    body fps        = 419 / the sum of frames F+1..F+419

F's busy share is its samples per ms against the body's (the body is taken as fully busy).

Writes analysis.txt beside this script: per run the game's line, F, the timed part of F, F's samples by
module and function, the body's fps, median, p99 and slow frames; then the body's profile pooled over
every run.

  python3 analyse_rtmodes.py
"""
import collections
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
import icdprof  # noqa: E402
from v56k_diag import nm_table  # noqa: E402

E = HERE.parent
DLLS = {"retroicd.dll": E / "icd0104" / "opengl32_retail_v0.1.104.dll",
        "glide3x.dll": E / "glide094i" / "glide3x_h5_094i_c_877684c2.dll"}
DEMO = 421
GAME = re.compile(r"^(\d+) frames, ([\d.]+) seconds: ([\d.]+) fps")


def game_line(i):
    for p in sorted((HERE / "round" / f"rtm_{i}").glob("*.log")):
        for line in p.read_text(errors="replace").splitlines():
            m = GAME.match(line.strip())
            if m:
                return int(m.group(1)), float(m.group(2)), float(m.group(3))
    return None


def load_frame(d):
    """the last frame before frame 300 that is over 250 ms and followed by a frame under 1 ms"""
    cands = [k for k in range(0, min(300, len(d) - 1)) if d[k] > 250 and d[k + 1] < 1.0]
    return cands[-1] if cands else None


def main():
    tables = {m: nm_table(str(p)) for m, p in DLLS.items()}
    out = []
    runs = []
    pooled_fn = collections.Counter()
    pooled_mod = collections.Counter()
    pooled_samples = 0
    pooled_ms = 0.0
    pooled_frames = 0
    for n in range(1, 15):
        i = f"{n:02d}"
        g = game_line(i)
        p = HERE / f"prof_rtm_{i}.txt"
        s = HERE / f"prof_rtm_{i}.txt.stk.xz"
        if not g or not p.exists() or not s.exists():
            out.append(f"{i}: missing the game's line, the profile or the stack file - skipped")
            continue
        frames, _secs, fps = g
        text = p.read_text(errors="replace")
        mods = icdprof.parse_mods(text)
        stk = icdprof.parse_stk(icdprof.read_stk(s))
        d = [x / 1000.0 for x in stk["durs"]]
        X = load_frame(d)
        if X is None or frames != DEMO:
            out.append(f"{i}: no load frame found, or the game counted {frames} frames - skipped")
            continue
        F = X + 2
        N = F + DEMO - 1
        body_idx = range(F + 1, N)
        body = [d[k] for k in body_idx]
        body_ms = sum(body)
        target = DEMO / fps * 1000.0
        after = max(range(N - 5, min(len(d), N + 40)), key=lambda k: d[k])
        f_mod = collections.Counter()
        f_fn = collections.Counter()
        b_samples = 0
        keep = set(body_idx)
        for rec in stk["recs"]:
            if rec[0] == F or rec[0] in keep:
                name = icdprof.name_at(tables, mods, rec[1])
                if rec[0] == F:
                    f_mod[name.split("!", 1)[0]] += 1
                    f_fn[name] += 1
                else:
                    b_samples += 1
                    pooled_fn[name] += 1
                    pooled_mod[name.split("!", 1)[0]] += 1
        pooled_samples += b_samples
        pooled_ms += body_ms
        pooled_frames += len(body)
        rate = b_samples / body_ms if body_ms else 0
        f_n = sum(f_mod.values())
        sb = sorted(body)
        runs.append({"run": i, "fps": fps, "X": X, "dX": d[X], "F": F, "dF": d[F], "timed": target - body_ms,
                     "N": N, "dN": d[N], "N_is_longest": after == N, "body_fps": 1000.0 * len(body) / body_ms,
                     "median": sb[len(sb) // 2], "p99": sb[int(0.99 * (len(sb) - 1))],
                     "over15": sum(1 for x in body if x > 15), "f_n": f_n,
                     "f_busy": (f_n / d[F]) / rate if rate and d[F] else 0, "f_mod": f_mod, "f_fn": f_fn})
    out.append("run   fps  | load frame X | first demo frame F: ms  timed  busy | frame F+420 (long?) "
               "| body 419 frames: fps   median  p99  >15ms")
    for r in runs:
        out.append(f"{r['run']}  {r['fps']:6.1f} | {r['X']:3d} {r['dX']:6.1f} | {r['F']:3d} {r['dF']:6.1f} "
                   f"{r['timed']:6.1f} {100 * r['f_busy']:4.0f} % | {r['N']:3d} {r['dN']:6.1f} "
                   f"({'yes' if r['N_is_longest'] else 'NO'}) | {r['body_fps']:6.2f}  {r['median']:5.2f} "
                   f"{r['p99']:5.2f}  {r['over15']:2d}")
    bf = [r["body_fps"] for r in runs]
    gf = [r["fps"] for r in runs]
    out += ["", f"the game's fps: {min(gf):.1f}-{max(gf):.1f} (spread {100 * (max(gf) / min(gf) - 1):.1f} %); "
                f"the body's fps: {min(bf):.2f}-{max(bf):.2f} (spread {100 * (max(bf) / min(bf) - 1):.1f} %)",
            "", "the first demo frame's busy samples, runs ordered by its length:"]
    for r in sorted(runs, key=lambda r: r["dF"]):
        mix = ", ".join(f"{m} {c}" for m, c in r["f_mod"].most_common(5))
        top = ", ".join(f"{k.split('!', 1)[-1]} {c}" for k, c in r["f_fn"].most_common(3))
        out.append(f"  {r['run']}  F {r['dF']:6.1f} ms, timed {r['timed']:6.1f} ms, {r['f_n']:2d} samples: {mix} | {top}")
    if pooled_samples:
        frame = pooled_ms / pooled_frames
        out += ["", f"the demo body pooled over every run: {pooled_frames} frames, {pooled_samples} samples, "
                    f"mean frame {frame:.3f} ms ({1000 / frame:.1f} fps)",
                "by module:    share    ms a frame"]
        for m, c in pooled_mod.most_common():
            out.append(f"  {100 * c / pooled_samples:5.1f} %  {c / pooled_samples * frame:7.3f}   {m}")
        out += ["", "top 40 functions:    share    ms a frame"]
        for f, c in pooled_fn.most_common(40):
            out.append(f"  {100 * c / pooled_samples:5.1f} %  {c / pooled_samples * frame:7.3f}   {f}")
    text = "\n".join(out) + "\n"
    (HERE / "analysis.txt").write_text(text)
    sys.stdout.write(text)


if __name__ == "__main__":
    main()
