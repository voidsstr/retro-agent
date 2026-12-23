#!/usr/bin/env python3
"""Publish WHOLE-LIBRARY verdict files for every live fleet box, and prove it.

One publisher owns <library>/_gamegate/<profile_hash>.txt, and it covers every
title. This script is that publisher. A per-title pass must never write those
files - see README.md; on 2026-08-30 one did, leaving a single-row file on seven
of eight boxes that was well formed enough that nothing noticed for hours, and
taking nine ollama adjudications with it.

Two things here are deliberate and easy to "simplify" wrongly:

  * IT WRITES STRAIGHT TO THE SHARE (UPLOAD to the Z: path), never a local temp
    plus `copy`. `copy` propagates the SOURCE timestamp, so a file staged on a
    box lands stamped with THAT BOX's clock - .124 is two hours fast. The
    agent's own write is CreateFile+WriteFile, so the file server stamps it.

  * IT WRITES FROM THIS HOST BY DEFAULT (2026-09-29): smbclient with the
    vaulted NAS credentials through scripts/fleet/sharewrite.py, which
    md5-checks every file back through /mnt - and the rows are counted by
    reading /mnt too. No fleet box is touched. The box route below (UPLOAD
    through a machine with Z: mapped, cmd.exe EXEC'd on it to check and count)
    is the fallback for a host that cannot reach the vault or /mnt: a publish
    for .243 had picked .124 in the middle of another session's V5 6000
    benchmark campaign, where a stray cmd.exe is a skewed number.
    RETRO_GAMEGATE_WRITER=<ip> forces the box route, =host the host route.

  * IT VERIFIES THE POST-CONDITION. Publishing is not "the copy returned 0", it
    is "the file on the share carries one row per title". That check is the
    whole point: the failure this script exists to prevent produced a perfectly
    valid file, so only the ROW COUNT distinguishes success from disaster.

Usage:
    python3 scripts/gamegate/publish_all.py [ip ...]     (default: all known)
    python3 scripts/gamegate/publish_all.py --verify-only
"""
import argparse
import asyncio
import datetime
import os
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, REPO)

from gamegate import rules, cache as cache_mod, library as library_mod, llm as llm_mod
from gamegate.gamegate import get_profile_async, plan
from client.retro_protocol import RetroConnection

SECRET = "retro-agent-secret"
# Any box with the share mapped can write it; the file lands on the SERVER.
# The box used to WRITE the verdict files onto the share.
#
# This was hardcoded to .124, which meant the publisher could not run whenever
# that one machine was off - and this fleet is powered on demand, so that is
# the normal state, not an edge case. Measured 2026-08-31: publishing verdicts
# for .240's new GPU failed with "Connect call failed ('192.168.1.124', 9898)"
# while .240 itself, .133, .143 and .246 were all up and answering.
#
# Now: an override, then the first box that actually answers. The writer only
# needs a mapped share and a working agent; it does not have to be any
# particular machine.
WRITER = os.getenv("RETRO_GAMEGATE_WRITER", "")
# XP/Win7 boxes only: picking a writer EXECs cmd.exe on it, which is never
# done to the single-threaded Win9x agent on .243 (CLAUDE.md).
# .124 LAST: it carries the V5 6000 benchmark campaign, where an EXEC'd cmd.exe
# is a skewed number.
WRITER_CANDIDATES = ["192.168.1.123", "192.168.1.133", "192.168.1.143",
                     "192.168.1.240", "192.168.1.197", "192.168.1.124"]


async def _pick_writer():
    """First candidate that can actually WRITE, not merely answer.

    An answering agent is not a usable writer: .123 replies to PING perfectly
    and has no Z: mapping at all, so the first version of this picked it and
    the publish failed with "Cannot create file: error 3" (path not found).
    Verify the post-condition - can this box SEE the target directory - rather
    than the return value. A stale or missing share mapping is common here;
    CLAUDE.md records boxes answering `net use` with "no entries in the list"
    and with an "Unavailable" drive.
    """
    if WRITER:
        return WRITER
    for ip in WRITER_CANDIDATES:
        try:
            c = RetroConnection(ip, 9898)
            await c.connect(SECRET, timeout=8.0)
            try:
                r = await c.command_text(
                    'EXEC cmd /c if exist "%s" (echo YES) else (echo NO)'
                    % SHARE_DIR, timeout=20.0)
            finally:
                await c.close()
            if "YES" in r.upper():
                return ip
        except Exception:
            continue
    raise SystemExit(
        "no reachable fleet box can SEE %s. The publisher needs one machine "
        "with the share mapped - an agent that merely answers is not enough. "
        "Set RETRO_GAMEGATE_WRITER to override the candidate list." % SHARE_DIR)
SHARE_DIR = "Z:\\Files\\Games-Library\\_gamegate"
# Every box on scripts/fleet/fleet-roster.txt (tests/python/test_fleet_inventory.py
# keeps the two in step). ADMIN-PC was .246 until DHCP moved it
# on 2026-09-26, and .243 was missing, so a default run never refreshed .243's
# file. Only HWPROFILE is sent to these boxes - agent-internal, safe on Win9x.
FLEET = ["192.168.1.123", "192.168.1.124", "192.168.1.133", "192.168.1.143",
         "192.168.1.145", "192.168.1.171", "192.168.1.240", "192.168.1.197",
         "192.168.1.243", "192.168.1.110", "192.168.1.184", "192.168.1.186"]


MNT_DIR = "/mnt/retro-share/Files/Games-Library/_gamegate"
SHARE_REL = "Files/Games-Library/_gamegate"
SHAREWRITE = os.path.join(REPO, "scripts", "fleet", "sharewrite.py")


def count_rows(data):
    """Lines without a '#', exactly what the box route's
    `find /v /c "#"` counts - one per verdict row."""
    return sum(1 for line in data.splitlines() if b"#" not in line)


class HostWriter:
    """Writes from THIS host and reads back through /mnt; touches no fleet box."""
    label = "this host (smbclient, md5-checked through /mnt)"

    @staticmethod
    def available():
        return os.path.isdir(MNT_DIR) and os.path.isfile(SHAREWRITE)

    async def write(self, name, text):
        data = text.encode("ascii", "replace").replace(b"\n", b"\r\n")
        fd, tmp = tempfile.mkstemp(prefix="gamegate-", suffix=".txt")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            r = await asyncio.to_thread(
                subprocess.run, [sys.executable, SHAREWRITE, "put", tmp,
                                 "%s/%s" % (SHARE_REL, name)],
                capture_output=True, text=True)
        finally:
            os.remove(tmp)
        tail = (r.stdout + r.stderr).strip().splitlines()
        return r.returncode == 0, (tail[-1] if tail else "")[:60]

    async def rows(self, name):
        try:
            with open(os.path.join(MNT_DIR, name), "rb") as fh:
                return count_rows(fh.read())
        except OSError:
            return -1

    async def close(self):
        pass


class BoxWriter:
    """The fallback: UPLOAD through a fleet box with Z: mapped."""
    def __init__(self, ip, conn):
        self.label, self.conn = ip, conn

    async def write(self, name, text):
        return await _write(self.conn, name, text)

    async def rows(self, name):
        return await _rows_on_share(self.conn, name)

    async def close(self):
        await self.conn.close()


async def _open_writer():
    if WRITER != "host" and (WRITER or not HostWriter.available()):
        ip = await _pick_writer()
        conn = RetroConnection(ip, 9898)
        await conn.connect(SECRET, timeout=20.0)
        await conn.send_command(
            f'EXEC cmd /c if not exist "{SHARE_DIR}" mkdir "{SHARE_DIR}"')
        return BoxWriter(ip, conn)
    if not HostWriter.available():
        raise SystemExit("RETRO_GAMEGATE_WRITER=host, but %s or %s is missing"
                         % (MNT_DIR, SHAREWRITE))
    return HostWriter()


async def _write(conn, name, text):
    """Straight to the share, so the server stamps the mtime."""
    data = text.encode("ascii", "replace").replace(b"\n", b"\r\n")
    st, rp = await conn.send_command(f"UPLOAD {SHARE_DIR}\\{name}",
                                     binary_payload=data)
    return st == 0, rp.decode("ascii", "replace")[:60]


async def _rows_on_share(conn, name):
    """Count the verdict rows actually present in the published file."""
    st, rp = await conn.send_command(
        f'EXEC cmd /c find /v /c "#" < "{SHARE_DIR}\\{name}"')
    txt = rp.decode("ascii", "replace")
    for tok in txt.split():
        if tok.strip().isdigit():
            return int(tok.strip())
    return -1


async def main_async(ips, verify_only):
    titles = library_mod.load_library(None)
    print(f"library: {len(titles)} titles")
    cache = cache_mod.Cache()
    # ollama, else SPARK when ollama is off (user rule 2026-12-23), else none -
    # select_judge says which on stderr, the banner line here repeats it. The
    # label is the judge actually answering, so a SPARK verdict is cached as
    # spark:<alias>. Cached adjudications are served before anyone is asked
    # (llm.adjudication_order): under SPARK qwen3:14b's first, and with NO
    # judge qwen3:14b's, else SPARK's newest - so none drops out of a file.
    if verify_only:
        judge = None
        print("judge: not consulted (--verify-only)")
    else:
        judge = llm_mod.select_judge()
        print("judge: " + llm_mod.describe_judge(judge)
              + ("" if judge else " (adjudications already cached - %s's, "
                                  "else SPARK's newest - still publish)"
                                  % llm_mod.DEFAULT_MODEL))
    model = llm_mod.judge_label(judge)
    prefer = llm_mod.adjudication_order(judge, model)
    started = int(time.time())
    now = datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S")

    writer = await _open_writer()
    print("writer: %s" % writer.label)

    bad = []
    for ip in ips:
        prof = None
        last = None
        for attempt in range(6):
            try:
                prof, _d = await get_profile_async(ip, cache)
                break
            except (OSError, asyncio.TimeoutError) as e:
                # Only a genuinely network-shaped failure is worth retrying.
                last = e
                if attempt < 5:
                    await asyncio.sleep(15)
            except Exception as e:
                # Anything else is a BUG, not a powered-off box. Say so and
                # stop -- retrying it six times over 90 seconds and then
                # printing "UNREACHABLE" is how this stayed hidden: an
                # asyncio.run()-inside-a-loop RuntimeError wore the costume of
                # a machine that was simply switched off, on a fleet that is
                # deliberately switched off most of the time.
                bad.append(f"{ip}: {type(e).__name__}: {e}")
                print(f"{ip:16s} ERROR ({type(e).__name__}: {e}) - not a "
                      f"reachability problem, not retried")
                last = e
                break
        if prof is None:
            if not any(b.startswith(f"{ip}:") for b in bad):
                print(f"{ip:16s} UNREACHABLE ({type(last).__name__ if last else 'no reply'})"
                      f" - not published (its file is left alone)")
            continue

        if not verify_only:
            rows = plan(prof, titles, cache, judge, model,
                        use_llm=True, refresh=False, prefer=prefer)
            decided = [(t.name, d) for t, d, _s, _x in rows]
            text = rules.format_verdict_file(
                prof, decided,
                llm_mod.published_label(model, [d for _n, d in decided]), now)
            ok, msg = await writer.write(f"{prof.profile_hash}.txt", text)
            if not ok:
                bad.append(f"{ip}: write failed ({msg})")
                continue

        # THE POST-CONDITION. A valid one-row file is the failure mode, so the
        # count is the only thing that tells success from disaster.
        got = await writer.rows(f"{prof.profile_hash}.txt")
        state = "OK" if got == len(titles) else "*** WRONG ***"
        print(f"{ip:16s} {prof.profile_hash}  {got:3d}/{len(titles)} rows  {state}")
        if got != len(titles):
            bad.append(f"{ip}: {got} rows on the share, expected {len(titles)}")

    # SPARK names its model once, at the start. If it swapped models while the
    # files were being written, the later answers carry the wrong name: they
    # are dropped from the cache and this run FAILS, so it gets run again.
    swapped = llm_mod.recheck_label(judge, cache, started)
    if swapped:
        bad.append(swapped)

    await writer.close()
    cache.close()

    if bad:
        print("\nFAILED:")
        for b in bad:
            print("  " + b)
        return 1
    print("\nevery published file covers the whole library")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ip", nargs="*", default=None)
    ap.add_argument("--verify-only", action="store_true",
                    help="check the row counts on the share, write nothing")
    a = ap.parse_args()
    return asyncio.run(main_async(a.ip or FLEET, a.verify_only))


if __name__ == "__main__":
    sys.exit(main())
