#!/usr/bin/env python3
r"""games_gone.py - no game that loads the ICD still running on .124 before the 0.1.106 gate puts an
ICD on the box (clean-room lane). A copy of perf_1222/icd0106q/games_gone.py (2026-12-22, written after
the adversarial review of that gate), unchanged but for this paragraph and --mine (2026-12-23, below:
without it the script behaves as the copy did). The 0.1.106 gate (2026-12-23)
runs it before every restore_icd.py: before it puts the ICD it found back, as 0106q's did, and also
before each round that installs an arm as the system ICD (Counter-Strike, Serious Sam TSE), because a
TSE or DOOM 3 process the bench left closing holds system32\retroicd.dll open and the write fails.

Why it exists. The gate ends by putting the ICD it found back (perf_1219/lsplit/restore_icd.py), and
restore_icd.py refuses while doom3/quake3/quake2/ioquake3/hl/unrealtournament runs - which is the
state an interrupted round or shot leaves: v56k_bench closes its game after every run and after an
Exception, but a CANCELLED run (asyncio's answer to SIGINT) is neither, and trishot closes its game
in a finally that a forced end skips. The reviewed gate's EXIT trap then gave up with the candidate
still on the box. So the gate runs this first, from its end path and from its EXIT trap:

  * it waits (--wait, default 300 s) for every image that loads the ICD here to leave: a timedemo
    or a shot's game normally ends by itself;
  * one still running then is asked to close - taskkill WITHOUT /f, i.e. WM_CLOSE, the first half
    of v56k_bench.graceful_kill - and waited for again (--close-wait, default 120 s);
  * it is NEVER forced: a forced end skips the Glide's unmap ("dead board mapping"), and a hard kill
    came before the 2026-09-24 wedge of .124 (v56k_bench.graceful_kill). A game that stays is
    named with what to do by hand, and the exit is 1.

The images are restore_icd.py's six plus the ones this gate's lanes start that load the SYSTEM ICD
(RtCW, DOOM 3's second exe, Serious Sam TSE): while one of those runs, C:\WINDOWS\system32\
retroicd.dll is in use and restore_icd.py's write of it fails.

--mine image[,image] (2026-12-23, after the NV10 S6a step's put-back): only those images are the
caller's - only they are waited for and asked to close. Any OTHER image from GAMES that runs means the
box is in use by someone else: at the start, during the wait or after the close request, NOTHING more
is sent to any game - not even to the caller's own, while it still runs beside the other one - and the
exit is 4, naming it. Why not close the caller's own game then: the ICD must not be swapped under
the other one, so a close gains the caller nothing, while a fullscreen game's exit on .124 changes the
display mode and the focus under the person's game; and an image name is not a pid - a person can have
started that image too. (On 2026-12-23 a person started Quake 2 at .124 during the step; this script
waited for it with the step's DOOM 3 and would have sent it a WM_CLOSE after five minutes.) A --mine
image this script does not know is a usage error, exit 3, nothing checked: a typo ("doom3") must not
make every run read "someone else's game". Without --mine every image in GAMES is the caller's, as
before: the behaviour and every message are what they were.

--mine none (2026-12-23, after the review of that step's fix): NO image is the caller's - for a caller
whose own game is known to be gone (its bench or picture run ended and closed it). Then any image from
GAMES that runs is someone else's, even one the caller could start too: a person's DOOM 3 is exit 4,
never a WM_CLOSE. Nothing is waited for and nothing is ever sent; the answer is immediate: 0, 2 or 4.
"none" takes no other image beside it (exit 3).

Exit 0: none of them runs. 1: one still runs (named). 2: the agent did not answer. With --mine:
4 = another image from GAMES runs (named) - the box is in use by someone else, nothing was sent to it;
3 = a --mine image is not one of GAMES (or "none" beside another image).

  python3 games_gone.py [--host 192.168.1.124] [--wait 300] [--close-wait 120] [--mine doom3.exe|none]
  python3 games_gone.py --selftest      (no network: every decision against a simulated box)
"""
import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

HOST = "192.168.1.124"
# restore_icd.py's GAMES, then the system-ICD images of this gate's lanes (v56k_bench Title.proc,
# lower case: PROCLIST answers WolfMP.exe, DOOM3.exe, SeriousSam.exe)
GAMES = ("doom3.exe", "quake3.exe", "quake2.exe", "ioquake3.x86.exe", "hl.exe", "unrealtournament.exe",
         "wolfmp.exe", "wolfsp.exe", "doom3_v5.exe", "serioussam.exe")


def close_command(image):
    """What asks a game to close: taskkill WITHOUT /f sends WM_CLOSE - the first half of
    v56k_bench.graceful_kill, word for word (sent through Box.exec_ as `EXEC <this>`)."""
    return f'cmd /c taskkill /im "{image}" 2>nul'


def parse_proclist(text):
    """Lower-case image names from the agent's PROCLIST answer (a list, or {"processes": [...]}),
    the way restore_icd.py and unstage_glides.py read it."""
    data = json.loads(text)
    data = data.get("processes", data) if isinstance(data, dict) else data
    return {(p.get("name") or "").lower() for p in data}


class AgentBox:
    """The box through v56k_bench.Box (as unstage_glides.py): one short connection per command."""

    def __init__(self, host):
        sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "scripts" / "benchmarks"))
        from v56k_bench import Box
        self.b = Box(host)

    async def running(self):
        """Lower-case image names of every process, or None when PROCLIST gave no answer."""
        try:
            return parse_proclist(await self.b.text("PROCLIST", timeout=60))
        except Exception:                               # noqa: BLE001
            return None

    async def close(self, image):
        try:
            await self.b.exec_(close_command(image), timeout=30)
        except Exception as e:                          # noqa: BLE001
            print(f"  (the close request for {image} got no answer: {type(e).__name__})")


NONE = "none"        # --mine none: no image is the caller's


def parse_mine(values):
    """--mine image[,image] (repeatable) -> a set of lower-case images from GAMES, or the EMPTY set for
    --mine none (no image is the caller's); ValueError for an image that is not one of GAMES, for
    "none" beside another image, or for no image at all."""
    mine = {m.strip().lower() for v in values for m in str(v).split(",") if m.strip()}
    if not mine:
        raise ValueError("--mine names no image")
    if NONE in mine:
        if len(mine) > 1:
            raise ValueError(f"--mine {', '.join(sorted(mine))}: \"none\" (no image is the caller's) takes no "
                             f"other image beside it")
        return set()
    unknown = sorted(mine - set(GAMES))
    if unknown:
        raise ValueError(f"--mine {', '.join(unknown)}: not an image this script knows (GAMES: {', '.join(GAMES)})")
    return mine


async def settle(box, wait, close_wait, step=10.0, clock=time.monotonic, sleep=asyncio.sleep, say=print,
                 mine=None):
    """0 when no image in GAMES runs (waiting, then asking with WM_CLOSE); 1 when one stays; 2 when
    the agent gives no answer. mine (a set of images from GAMES, or None = all of them): only those are
    waited for and asked to close; 4, with nothing more sent to any game, once another image from GAMES
    runs. mine = set() (--mine none): every image from GAMES is someone else's - 0, 2 or 4 at once."""
    watch = set(GAMES) if mine is None else set(mine)
    asked = []
    mine_text = ", ".join(sorted(watch)) or NONE

    async def held():
        run = await box.running()
        if run is None:
            return None, []
        return sorted(run & watch), ([] if mine is None else sorted((run & set(GAMES)) - watch))

    def someone_else(other, when):
        sent = (f"WM_CLOSE went to {', '.join(asked)} only, before; nothing more is sent" if asked
                else "nothing was asked to close")
        not_even = f", not even to {mine_text}" if watch else " (no game here is the caller's: --mine none)"
        say(f"!!! {', '.join(other)} runs on the box{when} - not --mine {mine_text}: the box is in "
            f"use by someone else. {sent}{not_even} (exit 4): the ICD must not be "
            f"put on the box while that game runs, and it is theirs to close")
        return 4

    now, other = await held()
    if now is None:
        say("!!! the agent did not answer PROCLIST - nothing checked")
        return 2
    if other:
        return someone_else(other, "")
    if not now:
        say("no game that loads the ICD is running")
        return 0
    say(f"running: {', '.join(now)} - waiting up to {wait:.0f} s for it to end by itself")
    t0 = clock()
    while now and clock() - t0 < wait:
        await sleep(step)
        now, other = await held()
        if now is None:
            say("!!! the agent stopped answering PROCLIST while waiting")
            return 2
        if other:
            return someone_else(other, f" (it appeared {clock() - t0:.0f} s into the wait)")
    if not now:
        say(f"gone after {clock() - t0:.0f} s, by itself")
        return 0
    for image in now:
        say(f"{image} still running after {wait:.0f} s: asking it to close (taskkill without /f = WM_CLOSE)")
        await box.close(image)
        asked.append(image)
    t1 = clock()
    while now and clock() - t1 < close_wait:
        await sleep(step)
        now, other = await held()
        if now is None:
            say("!!! the agent stopped answering PROCLIST after the close request")
            return 2
        if other:
            return someone_else(other, f" (it appeared {clock() - t1:.0f} s after the close request)")
    if not now:
        say(f"closed after {clock() - t1:.0f} s (WM_CLOSE)")
        return 0
    say(f"!!! {', '.join(now)} still running {close_wait:.0f} s after WM_CLOSE - NOT forced (a forced end "
        f"skips the Glide's unmap: v56k_bench.graceful_kill). Close it at the box (or taskkill /f by hand, "
        f"knowing that), then put the ICD back with restore_icd.py and check box_state.py")
    return 1


# ---- the selftest: every decision against a simulated box, no network --------------------------
class FakeBox:
    def __init__(self, answers, leaves_on_close=(), appears_on_close=()):
        self.answers = list(answers)       # PROCLIST answers in order (a set, or None); the last repeats
        self.leaves = set(leaves_on_close)
        self.appears = set(appears_on_close)   # started (by a person) once a close request was sent
        self.closed = []
        self.sent = []

    async def running(self):
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if a is None:
            return None
        return (set(a) | (self.appears if self.closed else set())) - (set(self.closed) & self.leaves)

    async def close(self, image):
        self.closed.append(image)
        self.sent.append("EXEC " + close_command(image))


def selftest():
    fails = []
    n = [0]

    def run(name, box, want_rc, want_closed=(), wait=300, close_wait=120, mine=None):
        t = [0.0]

        async def sleep(s):
            t[0] += s
        lines = []
        n[0] += 1
        rc = asyncio.run(settle(box, wait, close_wait, clock=lambda: t[0], sleep=sleep, say=lines.append,
                                mine=mine))
        ok = rc == want_rc and box.closed == list(want_closed) and not any("/f" in s for s in box.sent)
        print(f"  {'ok  ' if ok else 'FAIL'} {name}: rc {rc}, closed {box.closed}, {t[0]:.0f} s simulated")
        if not ok:
            fails.append(name)
            for ln in lines:
                print(f"       {ln}")
        return t[0], lines

    run("nothing running: no wait, nothing sent", FakeBox([{"explorer.exe", "retro_agent.exe"}]), 0)
    run("a game that ends by itself is waited for and not touched",
        FakeBox([{"quake3.exe"}, {"quake3.exe"}, {"explorer.exe"}]), 0)
    # PROCLIST's own spelling (DOOM3.exe, WolfMP.exe) and both of its shapes, through the real parser
    n[0] += 1
    got = parse_proclist('{"processes": [{"name": "DOOM3.exe", "pid": 1}, {"name": "WolfMP.exe"}, {}]}')
    if got != {"doom3.exe", "wolfmp.exe", ""} or parse_proclist('[{"name": "Quake3.EXE"}]') != {"quake3.exe"}:
        fails.append(f"parse_proclist {got}")
    run("a game named as PROCLIST spells it is waited for",
        FakeBox([parse_proclist('[{"name": "DOOM3.exe"}]'), set()]), 0)
    took, _ = run("a game still running after the wait gets WM_CLOSE (never /f) and leaves",
                  FakeBox([{"wolfmp.exe"}], leaves_on_close=("wolfmp.exe",)), 0, ["wolfmp.exe"])
    if took < 300:
        fails.append("the close came before the wait was over")
    run("a game that ignores WM_CLOSE is named and NOT forced", FakeBox([{"serioussam.exe"}]), 1,
        ["serioussam.exe"])
    run("two games: each asked once", FakeBox([{"quake2.exe", "doom3_v5.exe"}],
                                              leaves_on_close=("quake2.exe", "doom3_v5.exe")), 0,
        ["doom3_v5.exe", "quake2.exe"])
    run("no PROCLIST answer at the start", FakeBox([None]), 2)
    run("the agent stops answering during the wait", FakeBox([{"hl.exe"}, None]), 2)
    run("a process that does not load the ICD is ignored", FakeBox([{"notepad.exe", "mspaint.exe"}]), 0)
    # the adapter's command string: WM_CLOSE only
    n[0] += 1
    cmd = close_command("quake3.exe")
    if cmd != 'cmd /c taskkill /im "quake3.exe" 2>nul' or "/f" in cmd:
        fails.append(f"close command {cmd!r}")
    # ---- without --mine every image in GAMES is the caller's (unchanged): DOOM 3 and Quake 2 both asked
    run("no --mine: DOOM 3 and a Quake 2 both waited for and both asked to close, as before",
        FakeBox([{"doom3.exe", "quake2.exe"}], leaves_on_close=("doom3.exe", "quake2.exe")), 0,
        ["doom3.exe", "quake2.exe"])
    # ---- --mine: someone else's game is never touched, and the exit is 4
    mine = {"doom3.exe"}
    took, lines = run("--mine doom3.exe, Quake 2 runs (a person's, 2026-12-23): rc 4 at once, nothing sent",
                      FakeBox([{"explorer.exe", "quake2.exe"}], leaves_on_close=("quake2.exe",)), 4, [],
                      mine=mine)
    if took != 0 or not any("quake2.exe" in ln and "someone else" in ln for ln in lines):
        fails.append("rc 4 must come at once and name the other game")
    run("--mine doom3.exe, DOOM 3 AND Quake 2 run: rc 4, NOT EVEN DOOM 3 asked to close",
        FakeBox([{"doom3.exe", "quake2.exe"}], leaves_on_close=("doom3.exe", "quake2.exe")), 4, [], mine=mine)
    run("--mine doom3.exe, only DOOM 3: waited for, WM_CLOSE to it, gone",
        FakeBox([{"doom3.exe"}], leaves_on_close=("doom3.exe",)), 0, ["doom3.exe"], mine=mine)
    run("--mine doom3.exe, a Quake 2 starts during the wait: rc 4, nothing sent",
        FakeBox([{"doom3.exe"}, {"doom3.exe"}, {"doom3.exe", "quake2.exe"}], leaves_on_close=("doom3.exe",)),
        4, [], mine=mine)
    run("--mine doom3.exe, DOOM 3 leaves and a Quake 2 is there in the same look: rc 4",
        FakeBox([{"doom3.exe"}, {"quake2.exe"}]), 4, [], mine=mine)
    _, lines = run("--mine doom3.exe, a Quake 2 starts after DOOM 3's WM_CLOSE: rc 4, nothing more sent",
                   FakeBox([{"doom3.exe"}], appears_on_close=("quake2.exe",)), 4, ["doom3.exe"], mine=mine)
    if not any("WM_CLOSE went to doom3.exe only" in ln for ln in lines):
        fails.append("after a close, rc 4 must say what was already sent")
    run("--mine doom3.exe, a process outside GAMES is not someone else's game here (boxbusy.py asks that)",
        FakeBox([{"doom3.exe", "notepad.exe"}], leaves_on_close=("doom3.exe",)), 0, ["doom3.exe"], mine=mine)
    run("--mine doom3.exe, the agent does not answer: rc 2 as before", FakeBox([None]), 2, mine=mine)
    # ---- --mine none: the caller's game is known gone - ANY game from GAMES is someone else's, at once
    took, lines = run("--mine none, a DOOM 3 runs (a person's: the caller's own is gone): rc 4 at once, nothing sent",
                      FakeBox([{"doom3.exe", "explorer.exe"}], leaves_on_close=("doom3.exe",)), 4, [],
                      mine=set())
    if took != 0 or not any("doom3.exe" in ln and "--mine none" in ln for ln in lines):
        fails.append("--mine none: rc 4 must come at once and say no game is the caller's")
    run("--mine none, no game runs: rc 0 at once", FakeBox([{"explorer.exe", "notepad.exe"}]), 0, mine=set())
    run("--mine none, the agent does not answer: rc 2", FakeBox([None]), 2, mine=set())
    n[0] += 1
    try:
        bad = parse_mine(["doom3"])
    except ValueError:
        bad = None
    if parse_mine(["DOOM3.EXE"]) != {"doom3.exe"} or parse_mine(["doom3.exe,quake3.exe"]) != {"doom3.exe", "quake3.exe"} \
            or bad is not None:
        fails.append("parse_mine: a GAMES image in any case, comma-separated; anything else refused")
    n[0] += 1
    try:
        both = parse_mine(["none,doom3.exe"])
    except ValueError:
        both = None
    if parse_mine(["NONE"]) != set() or parse_mine(["none"]) is None or both is not None:
        fails.append("parse_mine: none = the empty set (not None = every image), and never beside an image")
    print(f"SELFTEST {'ok' if not fails else 'FAILED: ' + '; '.join(fails)} ({n[0]} checks)")
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--wait", type=float, default=300.0)
    ap.add_argument("--close-wait", type=float, default=120.0)
    ap.add_argument("--mine", action="append", metavar="IMAGE[,IMAGE]",
                    help="only these images are the caller's (waited for, asked to close); another image from "
                         "GAMES running = the box is in use by someone else: nothing sent, exit 4. 'none': no "
                         "image is the caller's (every game from GAMES is someone else's)")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    mine = None
    if a.mine is not None:
        try:
            mine = parse_mine(a.mine)
        except ValueError as e:
            print(f"!!! {e} - nothing checked, nothing sent (exit 3)")
            return 3
    return asyncio.run(settle(AgentBox(a.host), a.wait, a.close_wait, mine=mine))


if __name__ == "__main__":
    sys.exit(main())
