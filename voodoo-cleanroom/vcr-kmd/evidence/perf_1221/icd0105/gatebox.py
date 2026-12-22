#!/usr/bin/env python3
r"""gatebox.py - the box-side chores of the ICD 0.1.105 release gate on .124 (clean-room lane, 2026-12-22).

  gatebox.py profclear <cells.json>...    delete every RETROGL_PROF file the cells name, and its .stk,
                                          on the box; then list C:\RETRO_AGENT\cr: none may be left
  gatebox.py proffetch <dir> <cells.json> DOWNLOAD each such cell's profile into <dir> as <cell>.txt, and
                                          its .stk as <cell>.txt.stk.xz where the cell sets
                                          RETROGL_PROF_STACK=1; then delete them on the box
  gatebox.py glides [--clean]             every game folder a lane stages a Glide into (the list of
                                          ../glide094i/local_glides.py): say whether a glide3x.dll is
                                          there. With --clean, one whose md5 is 094i's (877684c2, the
                                          Glide this gate stages beside the games) is deleted and the
                                          folder listed again; any other glide3x.dll is left alone and
                                          reported, because this gate did not put it there
  gatebox.py alive                        after a Quake III shot or a DOOM 3 frames run: does the agent
                                          answer a PING (v56k_bench.agent_alive), and does the BOARD
                                          still bring Glide up (v56k_bench.board_alive: glideprobe
                                          --noopen on system32's Glide, the bench's own check)? Exit 0
                                          both, 1 the agent is not answering or the board is WEDGED,
                                          2 glideprobe gave no verdict (the bench goes on then)
  gatebox.py hold --by <holder> <minutes> [why...]
                                          write or refresh <holder>'s autodeploy hold on the box
                                          (deployhold.hold); exit 0, 3 when ANOTHER job's hold is live
                                          (it is left alone and named), 1 on an error
  gatebox.py release --by <holder>        remove the hold <holder> wrote, never another job's
                                          (deployhold.release by=)

The RtCW cells profile themselves (RETROGL_PROF + RETROGL_PROF_STACK=1, ../rtmodes/README.md: the
demo body's fps from the frame records spreads 1.0 % where the game's own fps spreads 4.2 %), so a
profile left on the box by an earlier run must not pass for this run's: profclear runs before the
rounds, and proffetch takes each file away once it is saved here.

The v56k bench removes the Glide it staged at the end of every run, trishot.py and d3shots_tl.py in
their `finally`. `glides --clean` is for the gate's EXIT trap, when a run was cut short.

The bench probes the board after a failed cell and stops a campaign on a wedge (a wedged board makes
every later run fail and be blamed on its own setting, v56k_bench.board_alive); trishot.py and
d3shots_tl.py do not, so run_gate.sh asks `alive` after each of their runs and stops on a wedge.

A hold EXPIRES on its own (deployhold.py), so the gate refreshes its hold before every step, under a
holder name of its own: the deployhold.py CLI writes every hold as "deployhold.py (<user>)" and its
`release` removes whatever hold is there, another job's included.

Exit status: 0 when everything asked for is done and checked, 1 otherwise (alive and hold: above).
Talks only to .124; hold and release only write ~/.retro-fleet/autodeploy-holds (--hold-dir).
"""
import argparse
import asyncio
import hashlib
import json
import lzma
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
sys.path.insert(0, str(REPO / "scripts" / "fleet"))
from v56k_bench import Box, agent_alive, board_alive  # noqa: E402
import deployhold  # noqa: E402

HOST = "192.168.1.124"
PROF_DIR = r"C:\RETRO_AGENT\cr"
G094I_MD5 = "877684c2b8fd60dd92fa6a5c9699aeb0"
# ../glide094i/local_glides.py's DIRS (that script runs at import, so it is not imported here)
DIRS = (r"C:\Games\Quake3-TeamArena", r"C:\Games\Quake2Complete", r"C:\Games\Doom3",
        r"C:\Games\ReturnToCastleWolfenstein", r"C:\Games\SeriousSamSecondEncounter\Bin",
        r"C:\Games\CounterStrike16", r"C:\Games\UnrealTournament436\System",
        r"C:\Games\UnrealGold\System", r"C:\Games\DeusEx\System")


def prof_cells(paths):
    """{cell name: (the RETROGL_PROF path its --env sets, whether it sets RETROGL_PROF_STACK=1)}"""
    out = {}
    for p in paths:
        for cell in json.loads(Path(p).read_text()):
            extra = cell[4] if len(cell) > 4 else []
            env = dict(v.split("=", 1) for f, v in zip(extra, extra[1:]) if f == "--env" and "=" in v)
            if env.get("RETROGL_PROF"):
                out[cell[0]] = (env["RETROGL_PROF"], env.get("RETROGL_PROF_STACK") == "1")
    return out


def base(path):
    return path.rsplit("\\", 1)[-1].lower()


def box_files(cells):
    """lower-case names the profiles of these cells may leave in PROF_DIR"""
    return {n for path, _ in cells.values() for n in (base(path), base(path) + ".stk")}


async def names_in(box, folder):
    """lower-case names in a box folder, or None when it cannot be listed"""
    st, out = await box.cmd(f"DIRLIST {folder}")
    try:
        items = json.loads(out or "[]")
    except ValueError:
        return None
    if st != 0 or not isinstance(items, list):
        return None
    return {(it.get("name") or "").lower() for it in items if isinstance(it, dict)}


async def profclear(a):
    box = Box(a.host)
    cells = prof_cells(a.cells)
    if not cells:
        print("!!! the cells files name no RETROGL_PROF file")
        return 1
    for path, _ in cells.values():
        for f in (path, path + ".stk"):
            await box.cmd("DELETE " + f)
    have = await names_in(box, PROF_DIR)
    if have is None:
        print(f"!!! {PROF_DIR} could not be listed")
        return 1
    left = sorted(box_files(cells) & have)
    if left:
        print(f"!!! still on the box: {', '.join(left)}")
        return 1
    print(f"cleared: none of the {len(cells)} cell profile(s) (or a .stk) is in {PROF_DIR}")
    return 0


async def proffetch(a):
    box = Box(a.host)
    dest = Path(a.dir)
    dest.mkdir(parents=True, exist_ok=True)
    cells = prof_cells([a.cells])
    bad = 0
    for cell, (path, stack) in cells.items():
        txt = await box.download(path)
        ok_txt = bool(txt) and txt.startswith(b"# retrogl fxprof")
        if txt:
            (dest / f"{cell}.txt").write_bytes(txt)
        line = f"{cell}: profile {len(txt or b'')} B{'' if ok_txt else ' !!! missing or not a profile'}"
        bad |= not ok_txt
        if stack:
            stk = await box.download(path + ".stk")
            ok_stk = bool(stk) and stk.startswith(b"RGLSTK1\0")
            if stk:
                (dest / f"{cell}.txt.stk.xz").write_bytes(lzma.compress(stk))
            line += f", .stk {len(stk or b'')} B{'' if ok_stk else ' !!! missing or not RGLSTK1'}"
            bad |= not ok_stk
        print(line)
        for f in (path, path + ".stk"):
            await box.cmd("DELETE " + f)
    have = await names_in(box, PROF_DIR)
    left = sorted(n for n in box_files(cells) if have is None or n in have)
    if left:
        print(f"!!! not deleted from the box (or {PROF_DIR} unreadable): {', '.join(left)}")
        bad = 1
    return 1 if bad else 0


async def glides(a):
    box = Box(a.host)
    bad = 0
    for d in DIRS:
        path = d + r"\glide3x.dll"
        have = await names_in(box, d)
        if have is None:
            print(f"{path}: !!! the folder could not be listed")
            bad = 1
            continue
        if "glide3x.dll" not in have:
            print(f"{path}: absent ok")
            continue
        data = await box.download(path)
        md5 = hashlib.md5(data).hexdigest() if data else None
        if md5 != G094I_MD5:
            print(f"{path}: !!! PRESENT, md5 {md5 or 'unreadable'} - not the Glide this gate stages: left alone")
            bad = 1
            continue
        if not a.clean:
            print(f"{path}: !!! PRESENT (094i, 877684c2: staged by this gate) - `glides --clean` removes it")
            bad = 1
            continue
        await box.exec_(f'cmd /c if exist "{path}" del /f /q "{path}"')
        again = await names_in(box, d)
        gone = again is not None and "glide3x.dll" not in again
        print(f"{path}: 094i (877684c2) left behind by a cut-short run - "
              + ("deleted (folder listed: gone)" if gone else "!!! could NOT be deleted"))
        bad |= not gone
    print("GLIDES: " + ("none left in the game folders" if not bad else "!!! see above"))
    return 1 if bad else 0


async def alive(a):
    box = Box(a.host)
    if not await agent_alive(box):
        print("ALIVE: !!! the agent is not answering a PING - every later step would fail on it")
        return 1
    health = await board_alive(box)
    if health is False:
        print("ALIVE: !!! THE BOARD IS WEDGED - Glide will not initialise (glideprobe --noopen): every "
              "later step would run on broken hardware and be blamed on its own build")
        return 1
    if health is None:
        print("ALIVE: the agent answers; the board's health could not be determined (glideprobe gave no verdict)")
        return 2
    print("ALIVE: the agent answers and the board brings Glide up (glideprobe: probe-ok-noopen)")
    return 0


def hold(a):
    try:
        rec = deployhold.hold(a.host, a.minutes, a.by, why=" ".join(a.why), hold_dir=a.hold_dir)
    except deployhold.HoldTaken as e:
        r = e.record
        print(f"HOLD: !!! {a.host} is held by {r.get('by')} until {r.get('until_text')} ({r.get('why') or '-'}) "
              f"- another job's hold, left alone")
        return 3
    except (ValueError, OSError) as e:
        print(f"HOLD: !!! not written ({type(e).__name__}: {e})")
        return 1
    print(f"HOLD: {a.host} held by {rec['by']} until {rec['until_text']}")
    return 0


def release(a):
    try:
        if deployhold.release(a.host, hold_dir=a.hold_dir, by=a.by):
            print(f"RELEASE: the hold {a.by} wrote on {a.host} is removed")
            return 0
        cur, why = deployhold.read(a.host, hold_dir=a.hold_dir, live_only=False)
    except (ValueError, OSError) as e:
        print(f"RELEASE: !!! ({type(e).__name__}: {e}) - the hold expires by itself")
        return 1
    print(f"RELEASE: no hold of {a.by} on {a.host} - "
          + (f"the hold there is {cur.get('by')}'s, left alone" if cur else why))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--hold-dir", default=None, help="deployhold's hold folder (default: its own)")
    sub = ap.add_subparsers(dest="what", required=True)
    p = sub.add_parser("profclear")
    p.add_argument("cells", nargs="+")
    p = sub.add_parser("proffetch")
    p.add_argument("dir")
    p.add_argument("cells")
    p = sub.add_parser("glides")
    p.add_argument("--clean", action="store_true")
    sub.add_parser("alive")
    p = sub.add_parser("hold")
    p.add_argument("--by", required=True)
    p.add_argument("minutes", type=float)
    p.add_argument("why", nargs="*")
    p = sub.add_parser("release")
    p.add_argument("--by", required=True)
    a = ap.parse_args()
    if a.what in ("hold", "release"):
        if not a.by.strip():
            ap.error("--by must name the holder")
        return {"hold": hold, "release": release}[a.what](a)
    fn = {"profclear": profclear, "proffetch": proffetch, "glides": glides, "alive": alive}[a.what]
    return asyncio.run(fn(a))


if __name__ == "__main__":
    sys.exit(main())
