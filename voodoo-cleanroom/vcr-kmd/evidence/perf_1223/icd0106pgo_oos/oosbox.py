#!/usr/bin/env python3
r"""oosbox.py - two put-back checks of the out-of-sample PGO step on .124 (clean-room lane, 2026-12-24) that
the earlier steps' tools do not make for its cells. run_step.sh's put_back runs them once no game the step
started runs and nobody is using the box; both are v56k_bench's own code or its own file names.

    python3 oosbox.py key    [--host 192.168.1.124]   DOOM 3's base\doomkey: v56k_bench's Doom3.ensure_key
    python3 oosbox.py ssdemo [--host ...] [--check]   no Serious Sam named-demo copy left (below)
    python3 oosbox.py --selftest                       both decisions on a simulated box; no box

KEY. v56k_bench checks DOOM 3's CD key before every DOOM 3 launch, after the close and after the cell
(Doom3.ensure_key: the library's copy put back - FILECOPY on the box, read back - when base\doomkey is
missing, empty or another key; nothing of the key is printed or kept). A CANCELLED bench (SIGINT: the
cancel asyncio makes of it is a BaseException its cell loop does not catch) neither closes its DOOM 3 nor
checks the key after it, and a forced close is what once emptied the key. `key` is that same check, as
perf_1223/icdnv10s6a/d3cfg.py's `key` is, with this step's name in its log line. Exit 0: intact or put
back; 1: not put back; 2: the agent did not answer.

SSDEMO. v56k_bench's SeriousSam plays a NAMED demo - this step's tsed2 cells (serioussam2_d2, The Second
Encounter's auto-demo0002) and tfe cells (serioussam_mp1, The First Encounter's auto-demoMP0001) - by
COPYING it as <root>\Demos\auto-0000v56k.dem (SeriousSam.DEMO_FIRST: it sorts before auto-demo0001 in the
engine's attract-loop scan), and deletes the copy in cleanup(). A cancelled bench, or one killed at
v56k_aa_round's cell timeout, never reaches cleanup(), and the copy stays: then the title's DEFAULT demo
(serioussam2 / serioussam: every other gate's TSE and TFE cells) would play the copy first. v56k_bench's
verify_mode refuses such a run since 2026-12-24 (so it is loud, not silent); this takes the copy away so it
does not happen at all. Both roots are read off v56k_bench's TITLES. Refuses, writing nothing, while
SeriousSam.exe runs (the game reads its Demos folder). `del` only a file of exactly that name, then
DIRLIST again. --check writes nothing. Exit 0: no copy left (or none there, --check); 1: a copy is left
(or there, --check) or SeriousSam.exe runs; 2: the agent did not answer or a folder could not be listed.
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
import v56k_bench as vb  # noqa: E402

IMAGE = "serioussam.exe"
WHEN = "AT THE OUT-OF-SAMPLE PGO STEP'S PUT-BACK"


def key_rc(state):
    """the exit status for Doom3.ensure_key's state: the key intact or put back = 0"""
    return 0 if state in ("intact", "put-back") else 1


def roots():
    """the Serious Sam roots v56k_bench plays a named demo in (TITLES serioussam2_d2, serioussam_mp1)"""
    out = []
    for tid in ("serioussam2_d2", "serioussam_mp1"):
        r = vb.TITLES[tid]().root
        if r not in out:
            out.append(r)
    return out


async def names_in(box, folder):
    """the lower-case names in a box folder (DIRLIST), or None when the agent refused or gave no list"""
    st, out = await box.cmd(f"DIRLIST {folder}")
    try:
        items = json.loads(out or "[]")
    except ValueError:
        return None
    if st != 0 or not isinstance(items, list):
        return None
    return [(it.get("name") or "").lower() for it in items if isinstance(it, dict)]


async def running(box):
    st, out = await box.cmd("PROCLIST")
    procs = json.loads(out)
    procs = procs.get("processes", procs) if isinstance(procs, dict) else procs
    return IMAGE in {(p.get("name") or "").lower() for p in procs}


async def ssdemo(box, check, say=print):
    """-> exit status (see the docstring)"""
    copy = vb.SeriousSam.DEMO_FIRST.lower()
    if not check and await running(box):
        say(f"!!! {IMAGE} runs: nothing touched (the game reads its Demos folder)")
        return 1
    rc = 0
    for root in roots():
        folder = rf"{root}\Demos"
        names = await names_in(box, folder)
        if names is None:
            say(f"!!! {folder}: could not be listed")
            rc = max(rc, 2)
            continue
        if copy not in names:
            say(f"{folder}: no {vb.SeriousSam.DEMO_FIRST} - as it should be")
            continue
        if check:
            say(f"!!! {folder}\\{vb.SeriousSam.DEMO_FIRST} IS THERE: the title's default demo would play it first")
            rc = max(rc, 1)
            continue
        await box.exec_(f'cmd /c del /f /q "{folder}\\{vb.SeriousSam.DEMO_FIRST}" 2>nul & echo ok')
        after = await names_in(box, folder)
        if after is None:
            say(f"!!! {folder}: could not be listed after the del")
            rc = max(rc, 2)
        elif copy in after:
            say(f"!!! {folder}\\{vb.SeriousSam.DEMO_FIRST} is STILL there after the del")
            rc = max(rc, 1)
        else:
            say(f"{folder}\\{vb.SeriousSam.DEMO_FIRST} was left by a cut-off run: removed, read back gone")
    return rc


async def key(host):
    state, said, by_shape = await vb.Doom3().ensure_key(vb.Box(host), WHEN)
    print(f"CD key: {state} - {said}" + (f" (judged by its shape only: {by_shape})" if by_shape else ""))
    if key_rc(state):
        print("!!! base\\doomkey is NOT intact and the library's copy could not be put back - a DOOM 3 bench "
              "cell checks it again before its launch and refuses one it cannot fix")
    return key_rc(state)


class FakeBox:
    """PROCLIST, DIRLIST and EXEC del on a dict {folder: [names]}; `stuck` = folders whose del does nothing"""

    def __init__(self, folders, procs=(), stuck=(), unlistable=()):
        self.folders = {k: list(v) for k, v in folders.items()}
        self.procs, self.stuck, self.unlistable, self.sent = list(procs), set(stuck), set(unlistable), []

    async def cmd(self, command, timeout=60.0):
        self.sent.append(command)
        if command == "PROCLIST":
            return 0, json.dumps([{"name": p} for p in self.procs])
        if command.startswith("DIRLIST "):
            d = command[8:]
            if d in self.unlistable or d not in self.folders:
                return 1, "ERR cannot list"
            return 0, json.dumps([{"name": n, "size": 1} for n in self.folders[d]])
        return 1, "ERR unknown"

    async def exec_(self, cmdline, timeout=90.0):
        self.sent.append("EXEC " + cmdline)
        for d, names in self.folders.items():
            if cmdline.startswith(f'cmd /c del /f /q "{d}\\') and d not in self.stuck:
                gone = cmdline.split("\\")[-1].split('"')[0].lower()
                self.folders[d] = [n for n in names if n.lower() != gone]
        return "ok"


def selftest():
    bad = []

    def check(what, got, want):
        print(f"SELFTEST {what}: {got!r}" + ("" if got == want else f" - WANT {want!r}"))
        if got != want:
            bad.append(what)

    tse, tfe = [rf"{r}\Demos" for r in roots()]
    check("the roots are TSE's and TFE's", [r.rsplit("\\", 1)[-1] for r in roots()],
          ["SeriousSamSecondEncounter", "SeriousSamFirstEncounter"])
    copy = vb.SeriousSam.DEMO_FIRST
    demos = ["auto-demo0001.dem", "auto-demo0002.dem"]

    def run(box, chk=False):
        lines = []
        return asyncio.run(ssdemo(box, chk, lines.append)), lines

    box = FakeBox({tse: demos, tfe: ["Auto-DemoMP0001.dem"]})
    rc, _ = run(box)
    check("no copy anywhere: exit, and nothing deleted", (rc, [s for s in box.sent if s.startswith("EXEC")]), (0, []))
    box = FakeBox({tse: demos + [copy.upper()], tfe: ["Auto-DemoMP0001.dem"]})
    rc, _ = run(box)
    check("a copy in TSE's Demos (any case): removed, read back gone", (rc, box.folders[tse]), (0, demos))
    check("only that one file is deleted", [s for s in box.sent if s.startswith("EXEC")],
          [f'EXEC cmd /c del /f /q "{tse}\\{copy}" 2>nul & echo ok'])
    box = FakeBox({tse: demos, tfe: [copy]}, stuck={tfe})
    rc, _ = run(box)
    check("a del that does not take: exit 1", rc, 1)
    box = FakeBox({tse: demos + [copy], tfe: []})
    rc, _ = run(box, chk=True)
    check("--check: there is exit 1, and nothing is deleted", (rc, box.folders[tse][-1],
                                                               any(s.startswith("EXEC") for s in box.sent)),
          (1, copy, False))
    box = FakeBox({tse: demos + [copy], tfe: []}, procs=["SeriousSam.exe"])
    rc, _ = run(box)
    check("SeriousSam.exe runs: exit 1, nothing listed or deleted", (rc, box.sent), (1, ["PROCLIST"]))
    box = FakeBox({tse: demos, tfe: []}, unlistable={tse})
    rc, _ = run(box)
    check("a folder that cannot be listed: exit 2", rc, 2)
    for st, rc in (("intact", 0), ("put-back", 0), ("failed", 1), ("", 1)):
        check(f"key: state {st!r} -> exit", key_rc(st), rc)
    print("SELFTEST " + ("ok" if not bad else f"FAILED: {', '.join(bad)}"))
    return 1 if bad else 0


def main():
    if sys.argv[1:] == ["--selftest"]:
        return selftest()
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("what", choices=("key", "ssdemo"))
    ap.add_argument("--host", default="192.168.1.124")
    ap.add_argument("--check", action="store_true", help="ssdemo: report only, write nothing")
    a = ap.parse_args()
    if a.check and a.what != "ssdemo":
        ap.error("--check is ssdemo's")
    try:
        if a.what == "key":
            return asyncio.run(key(a.host))
        return asyncio.run(ssdemo(vb.Box(a.host), a.check))
    except (OSError, asyncio.TimeoutError, TimeoutError) as e:
        print(f"!!! the agent did not answer ({type(e).__name__}: {e})")
        return 2
    except Exception as e:                      # noqa: BLE001 - said, and a failure
        print(f"!!! {type(e).__name__}: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
