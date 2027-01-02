#!/usr/bin/env python3
"""hwmhz.py - .124's HWPROFILE, saved, and its CPU clock judged (perf_0102/wbuf16 (copied from perf_0102/icd0107trilin), clean-room lane,
2027-01-02). The 2026-12-31 deploy0106pgo run was INVALID because a cooler failure had left the BIOS at
a 100 MHz bus: 1503 MHz against the 2004 MHz every floor and baseline was measured at. This step reads the
clock BEFORE it touches anything, so a slow box costs one command, not a four-hour gate.

    hwmhz.py [--host H] --out <file> [--min 1950]    exit 0: cpu.mhz >= min; 1: below; 2: no answer
    hwmhz.py --selftest
"""
import argparse, asyncio, json, sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[6]
sys.path.insert(0, str(REPO))


def judge(text, floor):
    try:
        mhz = int(json.loads(text)["cpu"]["mhz"])
    except (ValueError, KeyError, TypeError):
        return 2, "HWPROFILE did not parse (cpu.mhz)"
    if mhz < floor:
        return 1, f"cpu.mhz {mhz} < {floor}: the box is not running at the clock the baselines knew"
    return 0, f"cpu.mhz {mhz} >= {floor}"


async def fetch(host):
    from client.retro_protocol import RetroConnection
    c = RetroConnection(host, 9898)
    await c.connect("retro-agent-secret", timeout=15.0)
    try:
        return await c.command_text("HWPROFILE")
    finally:
        await c.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--out")
    ap.add_argument("--min", type=int, default=1950)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        cases = [('{"cpu":{"mhz":2004}}', 0), ('{"cpu":{"mhz":1503}}', 1), ('{"cpu":{}}', 2), ("x", 2)]
        bad = [t for t, want in cases if judge(t, 1950)[0] != want]
        print("SELFTEST OK" if not bad else f"SELFTEST FAILED: {bad}")
        return 1 if bad else 0
    if not a.out:
        ap.error("--out is required")
    try:
        text = asyncio.run(fetch(a.host))
    except Exception as e:                     # noqa: BLE001 - any failure to ask is "no answer"
        print(f"no HWPROFILE from {a.host}: {e}")
        return 2
    Path(a.out).write_text(text)
    rc, why = judge(text, a.min)
    print(why)
    return rc


if __name__ == "__main__":
    sys.exit(main())
