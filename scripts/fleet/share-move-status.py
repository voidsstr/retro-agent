#!/usr/bin/env python3
r"""Which boxes still depend on the OLD agent folder at the share root?

The fleet folder moved from Utility\Retro Automation to Files\Utility\Retro
Automation on 2026-12-31 (agent 1.107.0). Older agents update from the old path,
so a stub with the 1.107.0 build stays there. A box has moved once its own
hardware record, written to the NEW folder at every agent start, says 1.107.0
or later. Boxes that have not are listed with the day they were last seen, so a
person can tell a machine that is merely off from one that no longer exists.

    python3 scripts/fleet/share-move-status.py     # exit 0 = nobody left

Deleting the stub is left to a person: a box still on an old agent when it goes
never updates again without a visit.
"""
import glob
import json
import os
import sys
import time

NEW = "/mnt/retro-share/Files/Utility/Retro Automation/fleet-inventory"
FIRST_MOVED = (1, 107, 0)


def version(text):
    try:
        return tuple(int(x) for x in str(text).strip().split("."))
    except ValueError:
        return (0,)


def survey(folder=NEW):
    """-> (moved, waiting): lists of (host, agent version, last seen epoch)."""
    moved, waiting = [], []
    for path in sorted(glob.glob(os.path.join(folder, "*.json"))):
        host = os.path.basename(path)[:-5]
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                ver = json.load(f).get("agent_version", "?")
        except (OSError, ValueError):
            ver = "?"                      # unreadable is not proof of a move
        row = (host, ver, os.path.getmtime(path))
        (moved if version(ver) >= FIRST_MOVED else waiting).append(row)
    return moved, waiting


def main():
    moved, waiting = survey()
    if not moved and not waiting:
        print("no records under %s - is the share mounted?" % NEW)
        return 2
    print("moved: %d   still on an older agent: %d" % (len(moved), len(waiting)))
    for host, ver, seen in sorted(waiting, key=lambda r: -r[2]):
        print("  %-18s %-9s last seen %s"
              % (host, ver, time.strftime("%Y-%m-%d", time.localtime(seen))))
    return 1 if waiting else 0


if __name__ == "__main__":
    sys.exit(main())
