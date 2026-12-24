#!/usr/bin/env python3
r"""icdpick_s6a.py - would v56k_bench stage S4's DLL for every piece of the reduced S6 step, and would its
downgrade guard let it with V56K_ALLOW_ICD_DOWNGRADE unset? (clean-room lane, ICD 0.1.107-nv10,
2026-12-23.) Offline: it imports v56k_bench and reads files, nothing else. The step's dry run runs it
under ../icd0106/checks/guard.py, which stops the run if anything tries to leave the process.

    V56K_CLEANROOM_ICD=<S4's dll> python3 icdpick_s6a.py

It replays the step on a SIMULATED box in the state the step expects (box_state.py's defaults): ICD
0.1.100 as the system ICD and as Quake II's and Quake III's game-local retrogl.dll. Every piece is one
bench process for one doom3:retrogl cell - two stage_icd calls, identify() and prepare() - and each goes
through the bench's own stage_icd, so its real guard_icd_downgrade, with this process's environment.
The picture runs install S4 with restore_icd.py, which has no guard. Then:
  * the bench's verify_driver for the lane must ACCEPT a DOOM 3 log whose GL_VERSION names
    0.1.107-nv10 and REFUSE logs naming 0.1.105 and 0.1.100 (the row would be driver-mismatch);
  * cleanroom_tag_in_log must read 0.1.107-nv10 from the GL_VERSION line;
  * icd_downgrade must answer None for 0.1.107-nv10 over 0.1.100 (a suffixed version does not compare:
    _ver_tuple is None) - why V56K_ALLOW_ICD_DOWNGRADE is not set anywhere in this step.

Exit 1 when V56K_CLEANROOM_ICD is unset or not S4's DLL (md5 26623b36, tag 0.1.107-nv10), when
V56K_ALLOW_ICD_DOWNGRADE=1 is set (this step must not need it), when a stage is refused, or when an
answer above is not the expected one.
"""
import asyncio
import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))
import v56k_bench as b  # noqa: E402

WANT_MD5, WANT_TAG = "26623b36", "0.1.107-nv10"
STATE_TAG = "0.1.100"
REG = "    DLL    REG_SZ    retroicd.dll\r\n"
SYS = b.SYSTEM_ICD_DLL.lower()


class FakeBox:
    """The files the guard and stage_icd read and write, in memory; `reg query` answers the
    registration the stage checks; every other command answers nothing."""

    def __init__(self, files):
        self.files = dict(files)
        self.uploads = []

    async def download(self, path):
        return self.files.get(path.lower())

    async def upload(self, path, data):
        self.files[path.lower()] = bytes(data)
        self.uploads.append(path.lower())

    async def exec_(self, cmd, *a, **k):
        return REG if "reg query" in cmd else ""


async def replay(n_pieces):
    tag = f"[voodoo-cleanroom {STATE_TAG}]".encode()
    box = FakeBox({SYS: tag, r"c:\games\quake2complete\retrogl.dll": tag,
                   r"c:\games\quake3-teamarena\retrogl.dll": tag})
    bad, seen = [], []
    real_guard = b.guard_icd_downgrade

    async def spy(box_, data, paths, env=os.environ):
        found = {}
        for p in paths:
            have = await box_.download(p)
            found[p] = b.cleanroom_version(have) if have else None
        seen.append((found, b.icd_downgrade(b.cleanroom_version(data), found)))
        return await real_guard(box_, data, paths, env)

    b.guard_icd_downgrade = spy
    try:
        for i in range(n_pieces):
            t = b.TITLES["doom3"]("retrogl")
            for call in ("identify", "prepare"):
                try:
                    ver = await t.stage_icd(box)
                except b.RetroProtocolError as e:
                    bad.append(f"piece {i + 1} {call}: the bench REFUSES to stage it: {e}")
                    return bad, seen, box
                if ver != WANT_TAG:
                    bad.append(f"piece {i + 1} {call}: stage_icd staged {ver}, not {WANT_TAG}")
            if hashlib.md5(box.files.get(SYS, b"")).hexdigest()[:8] != WANT_MD5:
                bad.append(f"piece {i + 1}: the simulated system ICD is not {WANT_MD5} after its stage")
    finally:
        b.guard_icd_downgrade = real_guard
    return bad, seen, box


def log_with(tag):
    return ("GL_VENDOR: Brian Paul\nGL_RENDERER: Mesa Glide v0.62 Voodoo5 6000 (tm)\n"
            f"GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom {tag}]\n")


def main():
    bad = []
    if os.environ.get("V56K_ALLOW_ICD_DOWNGRADE") == "1":
        bad.append("V56K_ALLOW_ICD_DOWNGRADE=1 is set: this step must stage S4 with the guard ON")
    if not os.environ.get("V56K_CLEANROOM_ICD"):
        print("!!! V56K_CLEANROOM_ICD is not set: the bench would stage this checkout's out/ build")
        return 1
    p = b.CLEANROOM_ICD
    data = p.read_bytes() if p.is_file() else b""
    md5 = hashlib.md5(data).hexdigest()
    ver = b.cleanroom_version(data) if data else "absent"
    print(f"v56k_bench CLEANROOM_ICD = {p}")
    print(f"  md5 {md5[:8]}  build tag {ver}")
    if not md5.startswith(WANT_MD5):
        bad.append(f"md5 {md5[:8]}, want {WANT_MD5}")
    if ver != WANT_TAG:
        bad.append(f"build tag {ver}, want {WANT_TAG}")
    pieces = len(json.loads((HERE / "cells_s6a.json").read_text()))
    rbad, seen, box = asyncio.run(replay(pieces))
    bad += rbad
    needs = [s for s in seen if s[1]]
    print(f"replay over box state 0100 (ICD {STATE_TAG} in system32 and beside Quake II / III): "
          f"{pieces} pieces, {len(seen)} stage_icd call(s), the guard read "
          f"{sorted({v for f, _ in seen for v in f.values()}, key=str)}; refusals: {len(needs)}; "
          f"uploads of the system ICD: {box.uploads.count(SYS)} (the first stage only: the rest find it there)")
    if needs:
        bad.append(f"the guard would refuse {len(needs)} stage(s) without V56K_ALLOW_ICD_DOWNGRADE: {needs[0][1]}")
    why = b.icd_downgrade(WANT_TAG, {b.SYSTEM_ICD_DLL: STATE_TAG})
    print(f"icd_downgrade({WANT_TAG!r} over {STATE_TAG!r}) = {why!r} (_ver_tuple({WANT_TAG!r}) = "
          f"{b._ver_tuple(WANT_TAG)!r}: a suffixed version never compares)")
    if why is not None:
        bad.append(f"icd_downgrade answers {why!r}")
    t = b.TITLES["doom3"]("retrogl")
    t._ver = WANT_TAG
    got = b.cleanroom_tag_in_log(log_with(WANT_TAG))
    print(f"cleanroom_tag_in_log(GL_VERSION ... [voodoo-cleanroom {WANT_TAG}]) = {got!r}")
    if got != WANT_TAG:
        bad.append(f"cleanroom_tag_in_log reads {got!r}")
    for tag, want in ((WANT_TAG, True), ("0.1.105", False), ("0.1.100", False)):
        ok, why = t.verify_driver(log_with(tag))
        print(f"verify_driver (staged {WANT_TAG}) on a log naming {tag}: {'accepted' if ok else 'refused: ' + why}")
        if ok != want:
            bad.append(f"verify_driver {'refused' if want else 'accepted'} a log naming {tag}")
    for x in bad:
        print(f"!!! {x}")
    print("ICD PICK: " + ("ok - the bench stages S4 for every piece with its guard on, and checks the "
                          "build that drew" if not bad else f"{len(bad)} problem(s)"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
