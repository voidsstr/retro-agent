#!/usr/bin/env python3
"""Fetch and summarise the HSR culler's stats lines (FX_GLIDE_HSR_STATS, our h5 Glide fork
retro3dfx-hsr be8c774): per session, how many triangles reached grDrawTriangle, how many the culler
tested and DROPPED (never sent), strips/fans dropped, why a frame could not be culled, and the CPU
the culler cost (cpu_pct, cpu_us_per_frame - rdtsc, calibrated against QueryPerformanceCounter).

    hsr_report.py --fetch 192.168.1.124 <outdir>     # C:\\vcr\\hsr_*.jsonl -> <outdir>, then summarise
    hsr_report.py <dir with hsr_*.jsonl>
"""
import asyncio
import json
import sys
from pathlib import Path

NAMES = ("ss1mp_2", "ss1mp_3", "q3_2", "q3_3", "q3_1600_2", "q2_2")


async def fetch(host, out):
    sys.path.insert(0, str(Path(__file__).resolve().parents[5]))
    from client.retro_protocol import RetroConnection
    out.mkdir(parents=True, exist_ok=True)
    c = RetroConnection(host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    for n in NAMES:
        try:
            (out / f"hsr_{n}.jsonl").write_bytes(await c.command_binary(rf"DOWNLOAD C:\vcr\hsr_{n}.jsonl"))
        except Exception as e:                       # noqa: BLE001
            print(f"hsr_{n}.jsonl not fetched: {type(e).__name__}: {e}")
    await c.close()


def pct(a, b):
    return f"{100.0 * a / b:.1f}%" if a is not None and b else "-"


def report(d):
    for p in sorted(Path(d).glob("hsr_*.jsonl")):
        for line in p.read_text(errors="replace").splitlines():
            if not line.startswith("{"):
                continue
            j = json.loads(line)
            if not j.get("frames"):
                continue
            seen, dropped = j.get("tri_seen"), j.get("tri_dropped")
            print(f"{p.name}: L{j.get('level')} {j.get('width')}x{j.get('height')} chips {j.get('chips')} "
                  f"frames {j.get('frames')} end {j.get('end')} | tri seen {seen} off {pct(j.get('tri_off'), seen)} "
                  f"backface {pct(j.get('tri_backface'), seen)} tested {pct(j.get('tri_tested'), seen)} "
                  f"DROPPED {dropped} ({pct(dropped, seen)}) | lists dropped {j.get('list_dropped')} "
                  f"({j.get('list_tris_dropped')} tris) | covered tiles/frame {j.get('covered_tiles_per_frame')} of "
                  f"{j.get('tiles')} | resets clear {j.get('reset_clear')} state {j.get('reset_state')} "
                  f"| CPU {j.get('cpu_pct')}% ({j.get('cpu_us_per_frame')} us/frame)")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a and a[0] == "--fetch":
        asyncio.run(fetch(a[1], Path(a[2])))
        report(a[2])
    else:
        report(a[0] if a else Path(__file__).resolve().parent / "hsr_noaa_cfg5" / "stats")
