#!/usr/bin/env python3
"""Every folder a 094i-gate lane stages a game-local glide3x.dll into: absent = as found.
Copied unchanged from perf_1221/glide094i/local_glides.py (2026-12-21) for the 094k gate
(2026-12-22), which stages into five of these nine (Quake II, Quake III, RtCW, TSE's Bin, DOOM 3)."""
import asyncio, json, sys
sys.path.insert(0, "scripts/benchmarks")
from v56k_bench import Box
DIRS = [r"C:\Games\Quake3-TeamArena", r"C:\Games\Quake2Complete", r"C:\Games\Doom3",
        r"C:\Games\ReturnToCastleWolfenstein", r"C:\Games\SeriousSamSecondEncounter\Bin",
        r"C:\Games\CounterStrike16", r"C:\Games\UnrealTournament436\System",
        r"C:\Games\UnrealGold\System", r"C:\Games\DeusEx\System"]
async def main():
    b, bad = Box("192.168.1.124"), 0
    for d in DIRS:
        names = {(it.get("name") or "").lower() for it in json.loads(await b.text(f"DIRLIST {d}") or "[]")}
        here = "glide3x.dll" in names
        bad += here
        print(rf"{d}\glide3x.dll:", "PRESENT - delete it" if here else "absent ok")
    print("LOCAL GLIDES:", "none - as found" if not bad else f"{bad} left behind")
    return 1 if bad else 0
sys.exit(asyncio.run(main()))
