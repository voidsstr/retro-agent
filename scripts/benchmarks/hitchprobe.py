#!/usr/bin/env python3
"""
hitchprobe.py - measure the CPU a fleet box's background steals from a game.

    python3 hitchprobe.py <ip> [--secs 200] [--threshold 4] [--label NAME] [--out DIR]
    python3 hitchprobe.py --show FILE [FILE ...]      summarize saved results

A frame counter averages a stutter away: 2 s of 15-23 ms hitches every 90 s
barely moves an average fps. hitchprobe.exe (hitchprobe.c beside this file)
spins at NORMAL priority as a game's main loop does and records every gap in
its own execution longer than the threshold - time the CPU spent elsewhere.
Gaps are then grouped into BURSTS, because a periodic background job shows up
as bursts at a fixed interval, and the interval names the culprit.

It found the .124 stutter (2026-12-05): bursts ~95 s apart = the agent
watchdog's batch loop (90 s sleep + its look), 47 gaps / max 22.8 ms in 200 s;
with the loop stopped, 1 gap of 4.8 ms
(voodoo-cleanroom/vcr-kmd/evidence/perf_1205/ut99/hitch/).

Run it with the box otherwise idle (no game, no benchmark): the probe IS the
CPU-bound program. It runs under EXECW, hidden, so it never takes the screen.
The exe and the result file are deleted from the box afterwards.
"""

import argparse
import asyncio
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO))
from client.retro_protocol import RetroConnection  # noqa: E402

SECRET = "retro-agent-secret"
SOURCE = HERE / "hitchprobe.c"
REMOTE_EXE = r"C:\RETRO_AGENT\hitchprobe.exe"
CC = "i686-w64-mingw32-gcc"
CFLAGS = ["-O2", "-s", "-march=i586", "-Wall", "-Wl,--no-insert-timestamp"]

SUMMARY_RE = re.compile(
    r"# gaps (\d+)\s+>5ms (\d+)\s+>10ms (\d+)\s+>20ms (\d+)\s+>50ms (\d+)\s+>100ms (\d+)"
    r"\s+max ([\d.]+) ms\s+lost ([\d.]+) ms")


def parse(text):
    """{'secs','threshold','gaps','gt5','gt10','gt20','gt50','gt100','max_ms','lost_ms','events'}
    from a result file; events = [(t_seconds, gap_ms), ...]. Raises on a file
    that is not a complete hitchprobe result - a truncated download must not
    read as 'no hitches'."""
    lines = text.replace("\r", "").splitlines()
    if len(lines) < 2 or not lines[0].startswith("# hitchprobe "):
        raise ValueError("not a hitchprobe result")
    head = re.match(r"# hitchprobe ([\d.]+) s, threshold ([\d.]+) ms", lines[0])
    m = SUMMARY_RE.match(lines[1])
    if not head or not m:
        raise ValueError("hitchprobe result has no summary line")
    keys = ("gaps", "gt5", "gt10", "gt20", "gt50", "gt100")
    out = {k: int(v) for k, v in zip(keys, m.groups()[:6])}
    out.update(secs=float(head.group(1)), threshold=float(head.group(2)),
               max_ms=float(m.group(7)), lost_ms=float(m.group(8)))
    out["events"] = [(float(t), float(g)) for t, g in
                     (l.split("\t") for l in lines[2:] if l.strip())]
    if len(out["events"]) != min(out["gaps"], 20000):
        raise ValueError(f"result lists {len(out['events'])} gaps, its summary says {out['gaps']}")
    return out


def bursts(events, join_s=5.0):
    """Group gaps no more than join_s apart: [(start, end, count, max_ms, lost_ms)]."""
    out = []
    for t, g in events:
        if out and t - out[-1][1] <= join_s:
            s, _, n, mx, lost = out[-1]
            out[-1] = (s, t, n + 1, max(mx, g), lost + g)
        else:
            out.append((t, t, 1, g, g))
    return out


def describe(r, label=""):
    lines = [f"{label + ': ' if label else ''}{r['gaps']} gaps > {r['threshold']:g} ms in {r['secs']:g} s"
             f" (>10 ms {r['gt10']}, >20 ms {r['gt20']}, >50 ms {r['gt50']}), max {r['max_ms']:.1f} ms,"
             f" lost {r['lost_ms']:.1f} ms"]
    bs = bursts(r["events"])
    for i, (s, e, n, mx, lost) in enumerate(bs):
        gap = f", {s - bs[i - 1][0]:.0f} s after the last" if i else ""
        lines.append(f"  burst at {s:7.1f}-{e:7.1f} s: {n:3d} gaps, max {mx:5.1f} ms, lost {lost:6.1f} ms{gap}")
    return "\n".join(lines)


def build(out_path):
    if not shutil.which(CC):
        raise SystemExit(f"{CC} not found - cannot build hitchprobe.exe")
    r = subprocess.run([CC, *CFLAGS, "-o", str(out_path), str(SOURCE)], capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit(f"hitchprobe.c did not build:\n{r.stderr}")
    return out_path.read_bytes()


async def run(ip, secs, threshold, label, out_dir):
    with tempfile.TemporaryDirectory() as td:
        exe = build(Path(td) / "hitchprobe.exe")
    remote_out = rf"C:\RETRO_AGENT\hitch_{label}.txt"
    c = RetroConnection(ip, 9898)
    await c.connect(SECRET, timeout=20)
    try:
        st, d = await c.send_command(f"UPLOAD {REMOTE_EXE}", binary_payload=exe, timeout=60)
        if st != 0:
            raise SystemExit(f"upload failed: {d[:200]!r}")
        st, d = await c.send_command(f"EXECW {secs + 40} {REMOTE_EXE} {secs} {threshold} {remote_out}",
                                     timeout=secs + 120)
        data = await c.command_binary(f"DOWNLOAD {remote_out}")
    finally:
        # never leave the probe or its output on a fleet box
        for f in (remote_out, REMOTE_EXE):
            try:
                await c.send_command(f"DELETE {f}", timeout=30)
            except Exception:
                pass
        await c.close()
    text = data.decode("ascii", errors="replace")
    r = parse(text)                         # refuses a truncated / missing result
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / f"hitch_{label}.txt").write_text(text)
    print(describe(r, label))
    print(f"  saved {out_dir / f'hitch_{label}.txt'}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ip", nargs="?")
    ap.add_argument("--secs", type=int, default=200)
    ap.add_argument("--threshold", type=float, default=4.0)
    ap.add_argument("--label", default="run")
    ap.add_argument("--out", type=Path, default=Path.cwd())
    ap.add_argument("--show", nargs="+", type=Path, help="summarize saved result files and exit")
    a = ap.parse_args()
    if a.show:
        for p in a.show:
            print(describe(parse(p.read_text()), p.name))
        return
    if not a.ip:
        ap.error("an ip (or --show) is required")
    if not re.fullmatch(r"[A-Za-z0-9_-]+", a.label):
        ap.error("--label: letters, digits, _ and - only (it becomes a file name on the box)")
    asyncio.run(run(a.ip, a.secs, a.threshold, a.label, a.out))


if __name__ == "__main__":
    main()
