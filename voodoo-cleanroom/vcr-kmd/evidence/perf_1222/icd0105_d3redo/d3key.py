#!/usr/bin/env python3
r"""d3key.py - DOOM 3's CD key file on .124 against the staged library's copy (clean-room lane, 2026-12-22).

Why it exists. In ../../perf_1221/icd0105 the first DOOM 3 run (round doom3_105a, d3_warm, 12.5 fps) was
still running 10 s after the bench's WM_CLOSE and was force-killed, and C:\Games\Doom3\base\doomkey was
left with an EMPTY key line. DOOM 3 1.3 writes that file together with DoomConfig.cfg whenever an archived
cvar changes (after the start-up +sets, and when a demo ends and it sets a new com_guid), and a retail build
adds no start-up command without a valid key: the next run printed "--- Common Initialization Complete ---",
ran neither +gfxInfo nor +timedemo, sat at its main menu, and the bench waited out its 30-minute cell for a
fps line that could never come. Five cells in a row; nothing in the driver was involved. Since 19:44 the
file is the library's again and READ-ONLY, which is what keeps a later force-kill from emptying it: DOOM 3
then only logs "Couldn't write ../base/doomkey." and plays.

    d3key.py check          exit 0: the box's doomkey is byte for byte the library's
                            (Games-Library\Doom3\base\doomkey); 1: it is not, or it is absent;
                            2: no verdict - the library's copy is unreadable or has no plausible key line,
                            or the box's file could not be read (an unreadable file is never "absent")
    d3key.py guard [--readonly]
                            check; on exit 1 put the library's copy back (FILECOPY from the share; a
                            read-only attribute is cleared first and set again in a finally), then check
                            again. With --readonly the file must also be read-only on return (it is set and
                            read back): exit 3 when the bytes are right but it is not
    d3key.py close          a DOOM3.exe still running is asked to close (WM_CLOSE: taskkill WITHOUT /f) and
                            waited for, never forced - a forced kill is what emptied the key. 0 none runs,
                            1 still running, 2 the box could not be asked
    d3key.py attrib         the file's DIRLIST entry: present / absent, size, read-only

It NEVER prints the key: only byte counts, the key line's length and whether the bytes match.
Attributes come from the agent's DIRLIST (its "readonly" flag), not from parsing `attrib`'s output.
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[4]
sys.path.insert(0, str(REPO / "scripts" / "benchmarks"))

HOST = "192.168.1.124"
BOX_DIR = r"C:\Games\Doom3\base"
BOX_NAME = "doomkey"
BOX_KEY = BOX_DIR + "\\" + BOX_NAME
SHARE_KEY = r"\\192.168.1.122\files\Files\Games-Library\Doom3\base\doomkey"
LIB_KEY = Path("/mnt/retro-share/Files/Games-Library/Doom3/base/doomkey")
MIN_KEY = 16            # a key line shorter than this, or not all letters and digits, is no key at all
DOOM3 = "DOOM3.exe"
TRIES, RETRY_S = 3, 5   # a DOWNLOAD that raised (no answer) is tried again; tests set RETRY_S to 0
CLOSE_WAIT_S, POLL_S = 120, 5


def key_line(b):
    return b.partition(b"\n")[0].strip()


def plausible(b):
    """Does this file carry a key line at all? Judged by its shape only."""
    line = key_line(b)
    return len(line) >= MIN_KEY and line.isalnum()


def shape(b):
    """All that may be said about a key file: its size and its key line's length - never its text."""
    if b is None:
        return "no file"
    return f"{len(b)} bytes, key line {len(key_line(b))} character(s)"


def judge(box_bytes, lib_bytes):
    """0 = the box holds the library's bytes, 1 = it does not (or has no file), 2 = no library copy."""
    if lib_bytes is None:
        return 2
    if box_bytes is None:
        return 1
    return 0 if box_bytes == lib_bytes else 1


def read_lib(path=LIB_KEY):
    try:
        b = path.read_bytes()
    except OSError as e:
        print(f"D3KEY: !!! the library's copy could not be read ({path}: {type(e).__name__})")
        return None
    if not plausible(b):
        print(f"D3KEY: !!! the library's copy has no plausible key line ({shape(b)}) - no verdict, "
              "and nothing is copied from it")
        return None
    return b


async def stat_box(box):
    """The key file's DIRLIST entry: ("present", entry), ("absent", None) or ("unknown", None). The folder
    holds DOOM 3's paks, so an empty or unparsable listing is a listing that failed, not an empty folder."""
    try:
        st, out = await box.cmd(f"DIRLIST {BOX_DIR}", 60.0)
    except Exception as e:                         # noqa: BLE001 - the agent did not answer: said, unknown
        print(f"D3KEY: !!! DIRLIST {BOX_DIR} did not answer ({type(e).__name__})")
        return "unknown", None
    try:
        entries = json.loads(out) if st == 0 else None
    except ValueError:
        entries = None
    if not isinstance(entries, list) or not entries:
        print(f"D3KEY: !!! DIRLIST {BOX_DIR} gave no listing (status {st}) - the file's state is unknown")
        return "unknown", None
    for e in entries:
        if isinstance(e, dict) and str(e.get("name", "")).lower() == BOX_NAME:
            return "present", e
    return "absent", None


async def read_box(box):
    """(bytes, "ok") / (None, "absent") / (None, "unreadable"). DOWNLOAD answers None for ANY refusal, so a
    None is called absent only when DIRLIST says the file is not there."""
    last = None
    for i in range(TRIES):
        try:
            got = await box.download(BOX_KEY)
            break
        except Exception as e:                     # noqa: BLE001 - no answer: tried again, then said
            last = e
            if i + 1 < TRIES:
                await asyncio.sleep(RETRY_S)
    else:
        print(f"D3KEY: !!! {BOX_KEY} could not be read off the box ({type(last).__name__}: {last}) - "
              f"{TRIES} tries")
        return None, "unreadable"
    if got is not None:
        return got, "ok"
    state, _ = await stat_box(box)
    if state == "absent":
        return None, "absent"
    print(f"D3KEY: !!! DOWNLOAD {BOX_KEY} was refused and DIRLIST "
          f"{'lists the file' if state == 'present' else 'could not tell'} - unreadable, not absent")
    return None, "unreadable"


async def check(box, lib_path=LIB_KEY):
    lib = read_lib(lib_path)
    got, state = await read_box(box)
    if state == "unreadable":
        print(f"D3KEY: !!! no verdict - {BOX_KEY} could not be read")
        return 2
    v = judge(got, lib)
    if v == 0:
        print(f"D3KEY: ok - {BOX_KEY} is the library's copy ({shape(got)})")
    elif v == 1:
        print(f"D3KEY: !!! {BOX_KEY} is NOT the library's copy - on the box: {shape(got)}; "
              f"the library's: {shape(lib)}")
    else:
        print(f"D3KEY: !!! no verdict - nothing to judge {BOX_KEY} ({shape(got)}) against")
    return v


async def ensure_readonly(box):
    """0 when the file is read-only on return (set and read back if it was not); 3 when it is not, or its
    attributes cannot be read."""
    state, e = await stat_box(box)
    if state == "present" and e.get("readonly"):
        print("D3KEY: read-only: yes")
        return 0
    if state == "present":
        try:
            await box.exec_(f"attrib +r {BOX_KEY}")
        except Exception as ex:                    # noqa: BLE001
            print(f"D3KEY: !!! attrib +r did not answer ({type(ex).__name__})")
        state, e = await stat_box(box)
        if state == "present" and e.get("readonly"):
            print("D3KEY: read-only: yes (it was writable - set, and read back)")
            return 0
    print(f"D3KEY: !!! {BOX_KEY} is NOT read-only (DIRLIST: {state}) - a forced kill can empty it again")
    return 3


async def guard(box, lib_path=LIB_KEY, readonly=False):
    v = await check(box, lib_path)
    if v == 2:
        return 2
    if v == 0:
        return await ensure_readonly(box) if readonly else 0
    # v == 1: the library's copy goes back; a read-only attribute is cleared for the copy and set again
    # in a finally, so an agent that stops answering mid-copy cannot leave the file writable unnoticed
    state, e = await stat_box(box)
    was_ro = state == "present" and bool(e.get("readonly"))
    if was_ro:
        try:
            await box.exec_(f"attrib -r {BOX_KEY}")
        except Exception as ex:                    # noqa: BLE001 - nothing was changed: no verdict
            print(f"D3KEY: !!! attrib -r did not answer ({type(ex).__name__}) - nothing copied")
            return 2
    try:
        st, out = await box.cmd(f"FILECOPY {SHARE_KEY}|{BOX_KEY}", 60.0)
        copied = st == 0 and '"status":"OK"' in out.replace(" ", "")
        print(f"D3KEY: the library's copy put back: FILECOPY {'OK' if copied else 'FAILED (status %s)' % st}")
    except Exception as ex:                        # noqa: BLE001 - the read-back below decides
        print(f"D3KEY: !!! FILECOPY did not answer ({type(ex).__name__}) - the read-back decides")
    finally:
        if was_ro or readonly:
            try:
                await box.exec_(f"attrib +r {BOX_KEY}")
            except Exception as ex:                # noqa: BLE001 - ensure_readonly reads it back
                print(f"D3KEY: !!! attrib +r did not answer ({type(ex).__name__})")
    v = await check(box, lib_path)
    if v == 0:
        print("D3KEY: !!! DOOM 3's CD key file had to be put back - something since the last check changed it")
        if was_ro or readonly:
            return await ensure_readonly(box)
    return v


async def close_doom3(box):
    """A DOOM3.exe still running is asked to close (taskkill without /f = WM_CLOSE) and waited for - never
    forced. 0: none runs, or it closed; 1: still running; 2: the box could not be asked."""
    async def running():
        out = await box.exec_(f'cmd /c tasklist /fi "imagename eq {DOOM3}" /nh', 30.0)
        return DOOM3.lower() in out.lower()
    try:
        if not await running():
            print(f"D3KEY: no {DOOM3} running")
            return 0
        await box.exec_(f'cmd /c taskkill /im "{DOOM3}" 2>nul', 30.0)
        polls = max(1, CLOSE_WAIT_S // POLL_S) if POLL_S else 24
        for i in range(polls):
            await asyncio.sleep(POLL_S)
            if not await running():
                print(f"D3KEY: {DOOM3} closed after WM_CLOSE (about {(i + 1) * POLL_S} s)")
                return 0
    except Exception as e:                         # noqa: BLE001
        print(f"D3KEY: !!! could not ask the box about {DOOM3} ({type(e).__name__})")
        return 2
    print(f"D3KEY: !!! {DOOM3} still running {CLOSE_WAIT_S} s after WM_CLOSE - NOT forced (a forced kill is "
          "what emptied the key); close it by hand")
    return 1


async def amain(a):
    from v56k_bench import Box                    # noqa: E402 - imported here so the tests need no agent
    box = Box(a.host)
    if a.what == "check":
        return await check(box)
    if a.what == "guard":
        return await guard(box, readonly=a.readonly)
    if a.what == "close":
        return await close_doom3(box)
    state, e = await stat_box(box)
    if state == "present":
        print(f"D3KEY: {BOX_KEY}: {e.get('size')} bytes, read-only: {'yes' if e.get('readonly') else 'no'}")
        return 0
    print(f"D3KEY: {BOX_KEY}: {state}")
    return 1 if state == "absent" else 2


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--readonly", action="store_true", help="guard: the file must be read-only on return")
    ap.add_argument("what", choices=("check", "guard", "close", "attrib"))
    return asyncio.run(amain(ap.parse_args()))


if __name__ == "__main__":
    sys.exit(main())
