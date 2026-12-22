#!/usr/bin/env python3
r"""unstage_glides.py - put .124's games back on system32's Glide after the 094k gate (2026-12-22).

Why it exists. The gate's allours / +ours lanes stage the round's Glide - 094i 877684c2 or 094k
1a9c053b - as a glide3x.dll beside each game exe, and a game-local glide3x.dll beats system32's at
load time: left behind, it silently replaced the box's Glide in NORMAL play (found on .124 on
2026-10-01, v56k_bench.unstage_local_glide). v56k_bench takes a cell's copy away only when its
campaign ends normally. Its early returns (rc 3 agent not answering, rc 4 board wedged, rc 5 ini
knobs not restored), an exception, v56k_aa_round's cell timeout (which kills v56k_bench outright)
and a gate that is itself stopped all skip that, and local_glides.py only REPORTS a copy. So the
gate runs this from its EXIT trap and before its final local_glides.py (the adversarial review of
the 094k gate, 2026-12-22).

What it does, in local_glides.py's nine folders:
  * a glide3x.dll whose md5 is one of the --arm DLLs is deleted, and the folder is listed again:
    the listing decides whether it is gone, never the command's own answer;
  * while a game that loads from a folder holding such a copy is still running, it waits for the
    game to leave (--wait, default 300 s). It never stops a game: a forced end skips the Glide's
    unmap and came before the 2026-09-24 wedge of .124 (v56k_bench.graceful_kill);
  * a copy that still cannot be deleted (a game that never leaves holds it) is renamed to
    glide3x.dll.unstaged-<md5>. Windows lets a loaded DLL be renamed where it refuses to delete
    it, so the title starts on system32's Glide again. The renamed copy is reported for deleting
    by hand; the next run deletes it once nothing holds it;
  * a glide3x.dll with any OTHER md5 is not the gate's: left exactly as it is, and reported.

Exit 0: no game-local glide3x.dll and no renamed copy in any folder.
     3: nothing shadows system32's Glide any more, but a renamed copy is still held (it loads
        nowhere; delete it by hand).
     1: a glide3x.dll is still there (the gate's or not), a folder could not be listed or a copy
        not read, or the agent did not answer.

  python3 unstage_glides.py --arm <dll> [--arm <dll> ...] [--host 192.168.1.124] [--wait 300]
  python3 unstage_glides.py --selftest      (no network: every decision against a simulated box)
"""
import argparse, asyncio, hashlib, json, sys, time
from pathlib import Path

HOST = "192.168.1.124"
DLL = "glide3x.dll"
ASIDE = "glide3x.dll.unstaged-"        # + the copy's md5[:8]: a held copy renamed out of the way
# local_glides.py's nine folders (the same list, pinned by tests/python/test_glide094k_gate.py),
# each with the images that load its glide3x.dll: while one of them runs, the file is held
FOLDERS = {
    r"C:\Games\Quake3-TeamArena": ("quake3.exe", "ioquake3.x86.exe"),
    r"C:\Games\Quake2Complete": ("quake2.exe",),
    r"C:\Games\Doom3": ("doom3.exe", "doom3_v5.exe"),
    r"C:\Games\ReturnToCastleWolfenstein": ("wolfmp.exe", "wolfsp.exe"),
    r"C:\Games\SeriousSamSecondEncounter\Bin": ("serioussam.exe",),
    r"C:\Games\CounterStrike16": ("hl.exe",),
    r"C:\Games\UnrealTournament436\System": ("unrealtournament.exe",),
    r"C:\Games\UnrealGold\System": ("unreal.exe",),
    r"C:\Games\DeusEx\System": ("deusex.exe",),
}


class AgentBox:
    """The box through v56k_bench.Box: one short connection per command, closed after each."""

    def __init__(self, host):
        sys.path.insert(0, str(Path(__file__).resolve().parents[5] / "scripts" / "benchmarks"))
        from v56k_bench import Box
        self.b = Box(host)

    async def alive(self):
        try:
            st, out = await self.b.cmd("PING", timeout=20)
            return st == 0 and "PONG" in out
        except Exception:                               # noqa: BLE001
            return False

    async def running(self):
        """Lower-case image names of every process, or None when PROCLIST gave no answer."""
        try:
            data = json.loads(await self.b.text("PROCLIST", timeout=60))
        except Exception:                               # noqa: BLE001
            return None
        data = data.get("processes", data) if isinstance(data, dict) else data
        return {(p.get("name") or "").lower() for p in data}

    async def names(self, folder):
        """Lower-case names in a folder, or None when it could not be listed."""
        try:
            listing = json.loads(await self.b.text(f"DIRLIST {folder}", timeout=60) or "[]")
        except Exception:                               # noqa: BLE001
            return None
        return {(e.get("name") or "").lower() for e in listing}

    async def md5(self, path):
        """The file's md5, or None when it could not be read (DOWNLOAD, never a shell)."""
        try:
            data = await self.b.download(path)
        except Exception:                               # noqa: BLE001
            return None
        return hashlib.md5(data).hexdigest() if data else None

    async def delete(self, path):
        # the same command v56k_bench.unstage_local_glide has used for these files on .124
        return await self.b.exec_(f'cmd /c if exist "{path}" del /f /q "{path}"')

    async def rename(self, path, name):
        return await self.b.exec_(f'cmd /c ren "{path}" "{name}"')


async def _answer(coro):
    """A command's text, or the error it raised - said, never swallowed."""
    try:
        return (await coro or "").strip()
    except Exception as e:                              # noqa: BLE001
        return f"{type(e).__name__}: {e}"


async def unstage(box, arms, wait_s=300.0, poll_s=10.0, sleep=asyncio.sleep, clock=time.monotonic, say=print):
    """Take the gate's game-local Glides away. arms: {md5 hex: label}. Returns 0, 3 or 1 (see above)."""
    if not await box.alive():
        say("!!! AGENT NOT ANSWERING: nothing was checked or removed. Run this again once the box "
            "answers - a glide3x.dll the gate left beside a game loads in place of system32's.")
        say("UNSTAGE: !!! NOT DONE - the agent did not answer")
        return 1
    bad, held, targets = [], [], []
    for d in FOLDERS:
        names = await box.names(d)
        if names is None:
            bad.append(f"{d}: could not be listed")
            say(f"!!! {d}: could not be listed")
            continue
        hits = sorted(n for n in names if n == DLL or n.startswith(ASIDE))
        if not hits:
            say(f"{d}\\{DLL}: absent ok")
            continue
        for n in hits:
            p = f"{d}\\{n}"
            h = await box.md5(p)
            if h is None:
                bad.append(f"{p}: listed but could not be read")
                say(f"!!! {p}: listed but could not be read - left as it is")
            elif h not in arms:
                if n == DLL:
                    bad.append(f"{p}: md5 {h[:8]}, not the gate's")
                    say(f"!!! {p}: md5 {h[:8]} is NOT one of the gate's Glides - left exactly as it is; "
                        f"it still loads in place of system32's for this title")
                else:
                    say(f"NOTE: {p}: md5 {h[:8]} is not one of the gate's Glides - left alone "
                        f"(renamed aside, it loads nowhere)")
            else:
                targets.append((d, n, h))
                say(f"{p}: {arms[h]} - the gate's copy, to be removed")
    if targets:
        holders = {img for d, _, _ in targets for img in FOLDERS[d]}
        end, said = clock() + wait_s, False
        while True:
            procs = await box.running()
            if procs is None:
                say("!!! PROCLIST did not answer: deleting without knowing whether a game holds a copy")
                break
            busy = sorted(holders & procs)
            if not busy:
                break
            if clock() >= end:
                say(f"!!! {', '.join(busy)} still running after {wait_s:.0f} s - NOT stopped (a forced end "
                    f"skips the Glide's unmap); a copy it holds is renamed aside instead")
                break
            if not said:
                say(f"waiting up to {wait_s:.0f} s for {', '.join(busy)} to exit: a running game holds its "
                    f"glide3x.dll, and none is stopped here")
                said = True
            await sleep(poll_s)
    for d, n, h in targets:
        p = f"{d}\\{n}"
        out = await _answer(box.delete(p))
        names = await box.names(d)
        if names is None:
            bad.append(f"{p}: the folder could not be listed after the delete")
            say(f"!!! {p}: the folder could not be listed after the delete ({out or 'no output'})")
            continue
        if n not in names:
            say(f"{p}: removed ({arms[h]}) - the folder lists no such file now")
            continue
        if n != DLL:
            held.append(p)
            say(f"NOTE: {p} is still held ({out or 'no output'}) - it loads nowhere; delete it by hand "
                f"once {'/'.join(FOLDERS[d])} has exited")
            continue
        new, k = ASIDE + h[:8], 2
        while new in names:
            new, k = f"{ASIDE}{h[:8]}-{k}", k + 1
        out2 = await _answer(box.rename(p, new))
        after = await box.names(d)
        if after is not None and DLL not in after and new in after:
            held.append(f"{d}\\{new}")
            say(f"!!! {p} ({arms[h]}) could not be deleted ({out or 'no output'}): renamed to {new}, so the "
                f"title starts on system32's Glide again; delete {d}\\{new} by hand once "
                f"{'/'.join(FOLDERS[d])} has exited")
        else:
            bad.append(f"{p}: still there")
            say(f"!!! {p} ({arms[h]}) STILL THERE - not deleted ({out or 'no output'}), not renamed "
                f"({out2 or 'no output'}): the title loads the gate's Glide in place of system32's until "
                f"it is deleted by hand")
    if bad:
        say(f"UNSTAGE: !!! {len(bad)} problem(s): " + "; ".join(bad))
        return 1
    if held:
        say(f"UNSTAGE: no game-local {DLL} left; {len(held)} renamed copy/copies still held (they load "
            f"nowhere): " + ", ".join(held))
        return 3
    say(f"UNSTAGE: no game-local {DLL} in any of the {len(FOLDERS)} folders - every title is on system32's Glide")
    return 0


# --------------------------------------------------------------------------- selftest (no network)
class FakeBox:
    """A simulated box: files {path: md5}; procs {image: how many PROCLIST answers still show it,
    None = it never leaves}; a running image holds its folders' glide3x.dll (delete refused,
    rename allowed unless rename_ok is False). Every command is recorded in .sent."""

    def __init__(self, files=(), procs=(), dead=False, unlistable=(), unreadable=(), rename_ok=True,
                 proclist_ok=True):
        self.files = {p.lower(): h for p, h in dict(files).items()}
        self.procs = dict(procs)
        self.dead, self.rename_ok, self.proclist_ok = dead, rename_ok, proclist_ok
        self.unlistable = {d.lower() for d in unlistable}
        self.unreadable = {p.lower() for p in unreadable}
        self.sent = []

    def _held(self, path):
        d = path.lower().rsplit("\\", 1)[0]
        return any(f.lower() == d and any(i in self.procs for i in imgs) for f, imgs in FOLDERS.items())

    async def alive(self):
        self.sent.append("PING")
        return not self.dead

    async def running(self):
        self.sent.append("PROCLIST")
        if not self.proclist_ok:
            return None
        now = set(self.procs)
        for img, left in list(self.procs.items()):
            if left is not None:
                if left <= 1:
                    del self.procs[img]
                else:
                    self.procs[img] = left - 1
        return now

    async def names(self, d):
        self.sent.append(f"DIRLIST {d}")
        if d.lower() in self.unlistable:
            return None
        return {p.rsplit("\\", 1)[1] for p in self.files if p.rsplit("\\", 1)[0] == d.lower()}

    async def md5(self, path):
        self.sent.append(f"DOWNLOAD {path}")
        return None if path.lower() in self.unreadable else self.files.get(path.lower())

    async def delete(self, path):
        self.sent.append(f"DEL {path}")
        if path.lower() not in self.files:
            return ""
        if self._held(path):
            return "Access is denied."
        del self.files[path.lower()]
        return ""

    async def rename(self, path, name):
        self.sent.append(f"REN {path} {name}")
        new = path.lower().rsplit("\\", 1)[0] + "\\" + name.lower()
        if not self.rename_ok or path.lower() not in self.files or new in self.files:
            return "Access is denied."
        self.files[new] = self.files.pop(path.lower())
        return ""


I_MD5, K_MD5, OTHER = "877684c2" + "0" * 24, "1a9c053b" + "0" * 24, "d2c099dc" + "0" * 24
ARMS = {I_MD5: "094i 877684c2", K_MD5: "094k 1a9c053b"}
Q2, D3, Q3 = r"C:\Games\Quake2Complete", r"C:\Games\Doom3", r"C:\Games\Quake3-TeamArena"
AS_K = ASIDE + "1a9c053b"


def selftest_cases():
    """(name, FakeBox kwargs, wait_s, want rc, files that must remain {path: md5}, sent markers that must
    be absent)."""
    return [
        ("nothing staged", {}, 300, 0, {}, ("DEL ",)),
        ("a k copy, no game running: deleted, folder re-listed",
         {"files": {Q2 + r"\glide3x.dll": K_MD5}}, 300, 0, {}, ()),
        ("an i copy and a k copy: both deleted",
         {"files": {Q2 + r"\glide3x.dll": I_MD5, D3 + r"\glide3x.dll": K_MD5}}, 300, 0, {}, ()),
        ("a copy that is not the gate's: left exactly as it is",
         {"files": {D3 + r"\glide3x.dll": OTHER}}, 300, 1, {D3 + r"\glide3x.dll": OTHER},
         ("DEL ", "REN ")),
        ("the gate's copies go, another's stays",
         {"files": {Q2 + r"\glide3x.dll": K_MD5, Q3 + r"\glide3x.dll": OTHER}}, 300, 1,
         {Q3 + r"\glide3x.dll": OTHER}, ()),
        ("doom3.exe still running for 3 answers: waited for, then deleted",
         {"files": {D3 + r"\glide3x.dll": K_MD5}, "procs": {"doom3.exe": 3}}, 300, 0, {}, ("REN ",)),
        ("a game in ANOTHER folder does not hold this one",
         {"files": {Q2 + r"\glide3x.dll": K_MD5}, "procs": {"hl.exe": None}}, 300, 0, {}, ("REN ",)),
        ("doom3.exe never leaves: renamed aside, rc 3",
         {"files": {D3 + r"\glide3x.dll": K_MD5}, "procs": {"doom3.exe": None}}, 60, 3,
         {D3 + "\\" + AS_K: K_MD5}, ()),
        ("doom3.exe never leaves and the rename is refused: STILL THERE, rc 1",
         {"files": {D3 + r"\glide3x.dll": K_MD5}, "procs": {"doom3.exe": None}, "rename_ok": False}, 60, 1,
         {D3 + r"\glide3x.dll": K_MD5}, ()),
        ("a renamed copy from an earlier run, nothing holds it: deleted",
         {"files": {D3 + "\\" + AS_K: K_MD5}}, 300, 0, {}, ()),
        ("a renamed copy still held: harmless, rc 3",
         {"files": {D3 + "\\" + AS_K: K_MD5}, "procs": {"doom3.exe": None}}, 30, 3, {D3 + "\\" + AS_K: K_MD5}, ()),
        ("a held copy beside an older renamed one: renamed to a new name",
         {"files": {D3 + r"\glide3x.dll": K_MD5, D3 + "\\" + AS_K: K_MD5}, "procs": {"doom3.exe": None}}, 30, 3,
         {D3 + "\\" + AS_K: K_MD5, D3 + "\\" + AS_K + "-2": K_MD5}, ()),
        ("a renamed copy that is not the gate's: a note, left alone",
         {"files": {D3 + "\\" + ASIDE + "d2c099dc": OTHER}}, 300, 0, {D3 + "\\" + ASIDE + "d2c099dc": OTHER},
         ("DEL ", "REN ")),
        ("the agent does not answer: rc 1 at once, nothing else sent",
         {"files": {Q2 + r"\glide3x.dll": K_MD5}, "dead": True}, 300, 1, {Q2 + r"\glide3x.dll": K_MD5},
         ("DIRLIST", "DEL ", "PROCLIST")),
        ("a folder that cannot be listed: rc 1, the others still cleaned",
         {"files": {Q2 + r"\glide3x.dll": K_MD5}, "unlistable": [D3]}, 300, 1, {}, ()),
        ("a copy that cannot be read: left, rc 1",
         {"files": {Q2 + r"\glide3x.dll": K_MD5}, "unreadable": [Q2 + r"\glide3x.dll"]}, 300, 1,
         {Q2 + r"\glide3x.dll": K_MD5}, ("DEL ",)),
        ("PROCLIST gives no answer: deletes, and the listing still decides",
         {"files": {Q2 + r"\glide3x.dll": K_MD5}, "proclist_ok": False}, 300, 0, {}, ()),
    ]


def run_case(kw, wait_s, arms=ARMS):
    box = FakeBox(**kw)
    t = [0.0]

    async def sleep(s):
        t[0] += s

    lines = []
    rc = asyncio.run(unstage(box, arms, wait_s=wait_s, poll_s=10.0, sleep=sleep, clock=lambda: t[0],
                             say=lines.append))
    return rc, box, lines


def selftest():
    bad = 0
    cases = selftest_cases()
    for name, kw, wait_s, want_rc, want_left, absent in cases:
        rc, box, lines = run_case(kw, wait_s)
        left = {p: h for p, h in box.files.items()}
        want = {p.lower(): h for p, h in want_left.items()}
        why = []
        if rc != want_rc:
            why.append(f"rc {rc} (want {want_rc})")
        if left != want:
            why.append(f"left {sorted(left)} (want {sorted(want)})")
        for m in absent:
            if any(s.startswith(m) for s in box.sent):
                why.append(f"sent {m.strip()}")
        bad += bool(why)
        print(f"{'FAIL' if why else 'ok  '} {name}" + (": " + "; ".join(why) if why else ""))
        if why:
            for line in lines:
                print("       |", line)
    print("SELFTEST:", f"all {len(cases)} cases pass" if not bad else f"{bad} case(s) FAILED")
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--arm", action="append", default=[], help="a DLL the gate staged; its md5 marks the gate's copies")
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--wait", type=float, default=300.0, help="seconds to wait for a game that holds a copy")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not a.arm:
        ap.error("give every Glide the gate staged with --arm")
    arms = {}
    for p in a.arm:
        h = hashlib.md5(Path(p).read_bytes()).hexdigest()
        arms[h] = f"{Path(p).name} ({h[:8]})"
    print(f"unstage on {a.host}: the gate's Glides are " + ", ".join(arms.values()))
    return asyncio.run(unstage(AgentBox(a.host), arms, wait_s=a.wait))


if __name__ == "__main__":
    sys.exit(main())
