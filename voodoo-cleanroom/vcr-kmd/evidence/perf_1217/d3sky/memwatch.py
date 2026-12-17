#!/usr/bin/env python3
"""memwatch.py - log .124's commit charge and DOOM 3's memory while a capture runs (read-only).

XP's own typeperf, run through EXEC in back-to-back segments of --seg samples every --every seconds.
Each segment is one short-lived typeperf whose CSV comes back as EXEC's output, so nothing is left
on the box and nothing needs killing. Counters: system commit and its limit, available memory,
page-file use, and DOOM3.exe's private bytes, virtual bytes and working set. A counter whose process
is not running reads -1, and a segment that starts before DOOM 3 picks it up in the next segment.
(SYSINFO would give the system half, but it asks every drive for its free space on each call, the
empty floppy included - about 5 s a call on .124.)

Why: .124 has 255 MB of RAM and a 619 MB commit limit, and DOOM 3 alone was at 255 MB private on
hell1. In ICD 0.1.95's skip arm (skip95) DOOM 3 ended by itself right after delta1 loaded, with no
Dr. Watson entry and nothing in qconsole.log. Running out of commit is one way a game can do that.

Writes <out>.csv (local time, then COUNTERS in order: MB, page file %) and <out>.txt (a summary,
also printed). Stops after a whole segment with DOOM3.exe absent once it has been seen, or --max s.

    python3 memwatch.py --out mem_<tag> [--every 5] [--seg 9] [--max 2400]
"""
import argparse
import asyncio
import csv
import io
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[4]))          # the worktree root: client/
from client.retro_protocol import RetroConnection  # noqa: E402

HOST = "192.168.1.124"
COUNTERS = [                                  # (typeperf path, column, bytes -> MB?)
    (r"\Memory\Committed Bytes", "commit_mb", True),
    (r"\Memory\Commit Limit", "limit_mb", True),
    (r"\Memory\Available Bytes", "avail_mb", True),
    (r"\Paging File(_Total)\% Usage", "pagefile_pct", False),
    (r"\Process(DOOM3)\Private Bytes", "d3_private_mb", True),
    (r"\Process(DOOM3)\Virtual Bytes", "d3_virtual_mb", True),
    (r"\Process(DOOM3)\Working Set", "d3_ws_mb", True),
]


def parse_segment(text):
    """typeperf's CSV -> [(time, [value or None per COUNTERS])]. The header names only the counters
    that existed when the segment started, but every data row carries all of them (a missing process
    reads -1), so columns are taken by position."""
    rows = []
    for rec in csv.reader(io.StringIO(text)):
        if len(rec) < 2 or not rec[0][:2].isdigit():
            continue                              # the header, blank lines, "Exiting please wait..."
        vals = []
        for (_, _, mb), raw in zip(COUNTERS, rec[1:]):
            try:
                v = float(raw)
            except ValueError:
                v = -1.0
            vals.append(None if v < 0 else (v / 1048576.0 if mb else v))
        vals += [None] * (len(COUNTERS) - len(vals))
        rows.append((rec[0].split(" ")[-1][:8], vals))
    return rows


def summarize(rows):
    c = {name: i for i, (_, name, _) in enumerate(COUNTERS)}
    up = [(t, v) for t, v in rows if v[c["d3_private_mb"]] is not None]
    if not rows:
        return "no samples"
    peak = max(rows, key=lambda r: r[1][c["commit_mb"]] or 0)
    low = min(rows, key=lambda r: (r[1][c["limit_mb"]] or 0) - (r[1][c["commit_mb"]] or 0))
    s = (f"{len(rows)} samples; peak commit {peak[1][c['commit_mb']]:.0f} MB at {peak[0]} "
         f"(limit {peak[1][c['limit_mb']]:.0f} MB); least headroom "
         f"{(low[1][c['limit_mb']] or 0) - (low[1][c['commit_mb']] or 0):.0f} MB at {low[0]}")
    if up:
        p = max(up, key=lambda r: r[1][c["d3_private_mb"]])
        vv = max(up, key=lambda r: r[1][c["d3_virtual_mb"]] or 0)
        last = up[-1]
        s += (f"; DOOM 3 peak private {p[1][c['d3_private_mb']]:.0f} MB at {p[0]}, peak virtual "
              f"{vv[1][c['d3_virtual_mb']]:.0f} MB at {vv[0]}; last sample with DOOM 3 running {last[0]}: "
              f"private {last[1][c['d3_private_mb']]:.0f} MB, virtual {last[1][c['d3_virtual_mb']]:.0f} MB, "
              f"commit {last[1][c['commit_mb']]:.0f}/{last[1][c['limit_mb']]:.0f} MB, page file "
              f"{last[1][c['pagefile_pct']]:.0f}%")
    else:
        s += "; DOOM 3 never seen"
    return s


async def main(a):
    out = Path(a.out)
    cmd = ("EXEC cmd /c typeperf " + " ".join(f'"{p}"' for p, _, _ in COUNTERS)
           + f" -si {a.every} -sc {a.seg}")
    c = RetroConnection(HOST, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    rows, seen, t0 = [], False, time.time()
    with open(out.with_suffix(".csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time"] + [name for _, name, _ in COUNTERS])
        while time.time() - t0 < a.max:
            try:
                st, d = await c.send_command(cmd, timeout=a.every * a.seg + 40)
                seg = parse_segment(d.decode("ascii", "replace"))
            except Exception as e:                # a lost segment is a gap, not the end of the watch
                print(f"{time.strftime('%H:%M:%S')} segment failed: {type(e).__name__}: {e}", flush=True)
                try:
                    await c.close()
                except Exception:
                    pass
                c = RetroConnection(HOST, 9898)
                await c.connect("retro-agent-secret", timeout=15.0)
                continue
            for t, v in seg:
                w.writerow([t] + ["" if x is None else f"{x:.1f}" for x in v])
            f.flush()
            rows += seg
            d3 = [v[4] is not None for _, v in seg]
            if any(d3):
                seen = True
            elif seen and seg:
                break                              # a whole segment without DOOM 3, after it ran
    await c.close()
    s = summarize(rows)
    out.with_suffix(".txt").write_text(s + "\n")
    print(s)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="path without suffix: <out>.csv and <out>.txt")
    ap.add_argument("--every", type=int, default=5)
    ap.add_argument("--seg", type=int, default=9, help="samples per typeperf (EXEC's limit is 60 s)")
    ap.add_argument("--max", type=int, default=2400)
    asyncio.run(main(ap.parse_args()))
