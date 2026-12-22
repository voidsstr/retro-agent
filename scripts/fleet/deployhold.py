#!/usr/bin/env python3
"""deployhold.py - keep retro-autodeploy AND retro-gameindex off ONE box for a while.

Why (2026-12-19, .124): retro-autodeploy answers every new library title with
GAMESYNC RESET + START on each box that answers - and it started one on the
Voodoo 5 6000 in the middle of a benchmark round (20:45-20:57, three new
titles, 8 files written), after the round's own clean reboot had brought the
box back. Two DOOM 3 cells ran during it and nothing on either row said so.
GAMESYNC runs at idle priority, but its SMB reads, disk writes and the GAMERES
pass at its end are not free, and a benchmark round's whole premise is a quiet
box.

A hold is one small file, <hold dir>/<ip>.json:

    {"ip": "192.168.1.124", "by": "v56k_aa_round.py pid 4242",
     "why": "benchmark round cfg 5", "until": 1766212345.0,
     "until_text": "2026-12-19 23:12:25"}

autodeploy skips a box while a hold that names it has not expired, and says so
once per hold. Since 2026-12-22 the favourites agent (scripts/gameindex/sync.py
held_boxes) does too: no sweep connect, no probe, no read, no write - it had
reached .243 inside 10 to 20 of 28 timed Half-Life demos. A hold EXPIRES on its own - a benchmark that crashes must not
keep a box from ever getting its games again - so a long job refreshes its hold
(hold() again) rather than writing a far-off expiry once. An unreadable,
malformed or expired hold holds nothing, and says why to whoever reads it.

    deployhold.py hold <ip> <minutes> [why...]
    deployhold.py release <ip>
    deployhold.py show [ip]
"""
import json
import os
import sys
import time

HOLD_DIR = os.path.expanduser("~/.retro-fleet/autodeploy-holds")
MAX_MINUTES = 12 * 60          # a hold longer than half a day is a typo, not a plan


class HoldTaken(Exception):
    """Another job's hold on this box is live: it is not overwritten (the other job would then
    be released by us, or we by it). `.record` is that hold - the box is held either way."""

    def __init__(self, record):
        Exception.__init__(self, "%s is held by %s until %s" % (record.get("ip"), record.get("by"),
                                                                 record.get("until_text")))
        self.record = record


def _path(ip, hold_dir=None):
    if not ip or any(ch in ip for ch in "/\\") or ip in (".", ".."):
        raise ValueError("not a box address: %r" % (ip,))
    return os.path.join(hold_dir or HOLD_DIR, ip + ".json")


def hold(ip, minutes, by, why="", hold_dir=None, now=None):
    """Write (or refresh) the hold on `ip` for `minutes`; returns the record.
    Raises HoldTaken when another holder's hold on `ip` is live."""
    if not 0 < minutes <= MAX_MINUTES:
        raise ValueError("a hold is 0 < minutes <= %d, not %r" % (MAX_MINUTES, minutes))
    now = time.time() if now is None else now
    cur, _ = read(ip, hold_dir, now=now)
    if cur is not None and cur.get("by") != by:
        raise HoldTaken(cur)
    until = now + minutes * 60.0
    rec = {"ip": ip, "by": by, "why": why, "until": until,
           "until_text": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(until))}
    p = _path(ip, hold_dir)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = "%s.%d.tmp" % (p, os.getpid())
    with open(tmp, "w") as fh:
        json.dump(rec, fh)
    os.replace(tmp, p)                  # a reader never sees half a hold
    return rec


def release(ip, hold_dir=None, by=None):
    """Remove the hold on `ip`. With `by`, only a hold that `by` wrote - so one
    job never lifts another's. Returns True when a hold was removed."""
    p = _path(ip, hold_dir)
    if by is not None:
        cur, _ = read(ip, hold_dir, live_only=False)
        if cur is None or cur.get("by") != by:
            return False
    try:
        os.remove(p)
        return True
    except FileNotFoundError:
        return False


def read(ip, hold_dir=None, now=None, live_only=True):
    """(record, why): the hold on `ip` and, when there is none that holds, why not.

    `record` is None unless a well-formed hold names this box (and, with
    live_only, has not expired)."""
    p = _path(ip, hold_dir)
    try:
        with open(p) as fh:
            rec = json.load(fh)
    except FileNotFoundError:
        return None, "no hold"
    except (OSError, ValueError) as e:
        return None, "unreadable hold %s (%s) - holds nothing" % (p, e)
    if not isinstance(rec, dict) or rec.get("ip") != ip or not isinstance(rec.get("until"), (int, float)):
        return None, "malformed hold %s - holds nothing" % p
    now = time.time() if now is None else now
    if live_only and rec["until"] <= now:
        return None, "the hold %s wrote expired at %s" % (rec.get("by") or "?", rec.get("until_text") or rec["until"])
    return rec, ""


def main(argv):
    if len(argv) >= 3 and argv[0] == "hold":
        rec = hold(argv[1], float(argv[2]), by="deployhold.py (%s)" % os.environ.get("USER", "?"),
                   why=" ".join(argv[3:]))
        print("held %s until %s" % (rec["ip"], rec["until_text"]))
        return 0
    if len(argv) == 2 and argv[0] == "release":
        print("released" if release(argv[1]) else "no hold on %s" % argv[1])
        return 0
    if argv and argv[0] == "show":
        if argv[1:]:
            ips = argv[1:]
        elif os.path.isdir(HOLD_DIR):
            ips = sorted(f[:-5] for f in os.listdir(HOLD_DIR) if f.endswith(".json"))
        else:
            ips = []
        for ip in ips:
            rec, why = read(ip)
            print("%s: %s" % (ip, ("held by %s until %s (%s)" % (rec["by"], rec["until_text"], rec["why"]))
                              if rec else why))
        if not ips:
            print("no holds")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
