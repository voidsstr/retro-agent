#!/usr/bin/env python3
r"""Every folder a lane of the out-of-sample PGO step stages or deletes a game-local glide3x.dll in: absent =
as found (clean-room lane, 2026-12-24). A copy of perf_1221/glide094i/local_glides.py with one folder
more - C:\Games\SeriousSamFirstEncounter\Bin: v56k_bench's SeriousSam.prepare() runs
_stage_local_glide(box, <root>\Bin, False), which DELETES a glide3x.dll it finds there, and this step's
tfe cells are The First Encounter's (the original lists only The Second Encounter's Bin) - so a copy a
person put there would be deleted by the step, and the preflight must refuse first -, a main guard
(the original runs at import) and a folder that cannot be listed counted as not as found (the original
raised there). Read-only: DIRLIST per folder."""
import asyncio
import json
import sys

sys.path.insert(0, "scripts/benchmarks")
DIRS = [r"C:\Games\Quake3-TeamArena", r"C:\Games\Quake2Complete", r"C:\Games\Doom3",
        r"C:\Games\ReturnToCastleWolfenstein", r"C:\Games\SeriousSamSecondEncounter\Bin",
        r"C:\Games\SeriousSamFirstEncounter\Bin",
        r"C:\Games\CounterStrike16", r"C:\Games\UnrealTournament436\System",
        r"C:\Games\UnrealGold\System", r"C:\Games\DeusEx\System"]


async def main():
    from v56k_bench import Box
    b, bad = Box("192.168.1.124"), 0
    for d in DIRS:
        try:
            names = {(it.get("name") or "").lower() for it in json.loads(await b.text(f"DIRLIST {d}") or "[]")}
        except Exception as e:              # noqa: BLE001 - not listed is not "absent" (the copy raised here)
            print(rf"{d}: !!! could not be listed ({type(e).__name__}: {str(e)[:80]})")
            bad += 1
            continue
        here = "glide3x.dll" in names
        bad += here
        print(rf"{d}\glide3x.dll:", "PRESENT - delete it" if here else "absent ok")
    print("LOCAL GLIDES:", "none - as found" if not bad else f"{bad} left behind")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
