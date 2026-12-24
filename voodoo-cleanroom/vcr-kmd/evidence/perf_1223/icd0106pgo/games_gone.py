#!/usr/bin/env python3
r"""games_gone.py - no game that loads the ICD still running on .124 before the 0.1.106 gate puts an
ICD on the box (clean-room lane). A copy of perf_1222/icd0106q/games_gone.py (2026-12-22, written after
the adversarial review of that gate), unchanged but for this paragraph. [Copied again, unchanged, from
perf_1223/icd0106 into perf_1223/icd0106pgo for the 0.1.106 PGO step (2026-12-23), which runs it before
every restore_icd.py, before each system-ICD install (training and gate) and before C:\pgo is fetched.] The 0.1.106 gate (2026-12-23)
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

Exit 0: none of them runs. 1: one still runs (named). 2: the agent did not answer.

  python3 games_gone.py [--host 192.168.1.124] [--wait 300] [--close-wait 120]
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


async def settle(box, wait, close_wait, step=10.0, clock=time.monotonic, sleep=asyncio.sleep, say=print):
    """0 when no image in GAMES runs (waiting, then asking with WM_CLOSE); 1 when one stays; 2 when
    the agent gives no answer."""
    async def held():
        run = await box.running()
        return None if run is None else sorted(run & set(GAMES))

    now = await held()
    if now is None:
        say("!!! the agent did not answer PROCLIST - nothing checked")
        return 2
    if not now:
        say("no game that loads the ICD is running")
        return 0
    say(f"running: {', '.join(now)} - waiting up to {wait:.0f} s for it to end by itself")
    t0 = clock()
    while now and clock() - t0 < wait:
        await sleep(step)
        now = await held()
        if now is None:
            say("!!! the agent stopped answering PROCLIST while waiting")
            return 2
    if not now:
        say(f"gone after {clock() - t0:.0f} s, by itself")
        return 0
    for image in now:
        say(f"{image} still running after {wait:.0f} s: asking it to close (taskkill without /f = WM_CLOSE)")
        await box.close(image)
    t1 = clock()
    while now and clock() - t1 < close_wait:
        await sleep(step)
        now = await held()
        if now is None:
            say("!!! the agent stopped answering PROCLIST after the close request")
            return 2
    if not now:
        say(f"closed after {clock() - t1:.0f} s (WM_CLOSE)")
        return 0
    say(f"!!! {', '.join(now)} still running {close_wait:.0f} s after WM_CLOSE - NOT forced (a forced end "
        f"skips the Glide's unmap: v56k_bench.graceful_kill). Close it at the box (or taskkill /f by hand, "
        f"knowing that), then put the ICD back with restore_icd.py and check box_state.py")
    return 1


# ---- the selftest: every decision against a simulated box, no network --------------------------
class FakeBox:
    def __init__(self, answers, leaves_on_close=()):
        self.answers = list(answers)       # PROCLIST answers in order (a set, or None); the last repeats
        self.leaves = set(leaves_on_close)
        self.closed = []
        self.sent = []

    async def running(self):
        a = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if a is None:
            return None
        return set(a) - (set(self.closed) & self.leaves)

    async def close(self, image):
        self.closed.append(image)
        self.sent.append("EXEC " + close_command(image))


def selftest():
    fails = []

    def run(name, box, want_rc, want_closed=(), wait=300, close_wait=120):
        t = [0.0]

        async def sleep(s):
            t[0] += s
        lines = []
        rc = asyncio.run(settle(box, wait, close_wait, clock=lambda: t[0], sleep=sleep, say=lines.append))
        ok = rc == want_rc and box.closed == list(want_closed) and not any("/f" in s for s in box.sent)
        print(f"  {'ok  ' if ok else 'FAIL'} {name}: rc {rc}, closed {box.closed}, {t[0]:.0f} s simulated")
        if not ok:
            fails.append(name)
            for ln in lines:
                print(f"       {ln}")
        return t[0]

    run("nothing running: no wait, nothing sent", FakeBox([{"explorer.exe", "retro_agent.exe"}]), 0)
    run("a game that ends by itself is waited for and not touched",
        FakeBox([{"quake3.exe"}, {"quake3.exe"}, {"explorer.exe"}]), 0)
    # PROCLIST's own spelling (DOOM3.exe, WolfMP.exe) and both of its shapes, through the real parser
    got = parse_proclist('{"processes": [{"name": "DOOM3.exe", "pid": 1}, {"name": "WolfMP.exe"}, {}]}')
    if got != {"doom3.exe", "wolfmp.exe", ""} or parse_proclist('[{"name": "Quake3.EXE"}]') != {"quake3.exe"}:
        fails.append(f"parse_proclist {got}")
    run("a game named as PROCLIST spells it is waited for",
        FakeBox([parse_proclist('[{"name": "DOOM3.exe"}]'), set()]), 0)
    took = run("a game still running after the wait gets WM_CLOSE (never /f) and leaves",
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
    cmd = close_command("quake3.exe")
    if cmd != 'cmd /c taskkill /im "quake3.exe" 2>nul' or "/f" in cmd:
        fails.append(f"close command {cmd!r}")
    print(f"SELFTEST {'ok' if not fails else 'FAILED: ' + '; '.join(fails)} (11 checks)")
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--wait", type=float, default=300.0)
    ap.add_argument("--close-wait", type=float, default=120.0)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    return asyncio.run(settle(AgentBox(a.host), a.wait, a.close_wait))


if __name__ == "__main__":
    sys.exit(main())
