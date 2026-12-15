#!/usr/bin/env python3
"""Merge prepared DOS titles (~/.retro-fleet/dosprep/<lib>/spec.json, STATUS OK)
into scripts/dosgames/specs/win9x-dos.json - appended, existing entries never
reordered or touched. A lib already in the spec is reported and left alone.

    python3 scripts/dosgames/merge_prep.py DOS-Doom2 DOS-Warcraft2 ...
    python3 scripts/dosgames/merge_prep.py --dry-run ...
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = os.path.join(HERE, "specs", "win9x-dos.json")
PREP = os.path.expanduser("~/.retro-fleet/dosprep")


def load_prepared(lib, prep=PREP):
    d = os.path.join(prep, lib)
    try:
        status = open(os.path.join(d, "STATUS.txt")).read().strip()
    except OSError:
        return None, "no STATUS.txt"
    if status != "OK":
        return None, status
    with open(os.path.join(d, "spec.json"), encoding="utf-8") as fh:
        e = json.load(fh)
    if isinstance(e, list):
        if len(e) != 1:
            return None, "spec.json holds %d entries" % len(e)
        e = e[0]
    if e.get("lib") != lib:
        return None, "spec.json lib is %r" % e.get("lib")
    for k in ("tree", "icon"):
        if not os.path.exists(e.get(k, "")):
            return None, "%s %r does not exist" % (k, e.get(k))
    return e, "OK"


def merge(libs, spec_path=SPEC, prep=PREP, dry=False, log=print):
    with open(spec_path, encoding="utf-8") as fh:
        spec = json.load(fh)
    have = {e["lib"] for e in spec}
    added = []
    for lib in libs:
        if lib in have:
            log("%s: already in the spec - left alone" % lib)
            continue
        e, why = load_prepared(lib, prep)
        if e is None:
            log("%s: not merged - %s" % (lib, why))
            continue
        spec.append(e)
        have.add(lib)
        added.append(lib)
        log("%s: merged" % lib)
    if added and not dry:
        with open(spec_path, "w", encoding="utf-8") as fh:
            json.dump(spec, fh, indent=1, ensure_ascii=False)
            fh.write("\n")
    return added


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("libs", nargs="+")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    merge(a.libs, dry=a.dry_run)
    return 0


if __name__ == "__main__":
    sys.exit(main())
