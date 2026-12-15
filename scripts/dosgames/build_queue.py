#!/usr/bin/env python3
"""Resolve the popularity-ranked DOS staging queue (specs/popular-dos-queue.txt)
against the share's DOS zips and write it as JSON - rank, lib, title, category,
zip. A title whose candidates all miss is reported, never guessed.

    python3 scripts/dosgames/build_queue.py scripts/dosgames/specs/popular-dos-queue.txt \
        scripts/dosgames/specs/popular-dos-queue.json
"""
import json, os, re, sys
ROOTS = ["/mnt/retro-share/Files/Games/DOS/More Dos Games",
         "/mnt/retro-share/Files/Games/DOS/DOS Games Collection/1-C",
         "/mnt/retro-share/Files/Games/DOS/DOS Games Collection/D-L",
         "/mnt/retro-share/Files/Games/DOS/DOS Games Collection/M-R",
         "/mnt/retro-share/Files/Games/DOS/DOS Games Collection/S-Z"]
files = [os.path.join(r, f) for r in ROOTS for f in sorted(os.listdir(r))]
# (lib, title, year-ish, category, exact zip basename candidates in preference order)
Q = [l.split("|") for l in open(sys.argv[1]).read().strip().splitlines() if l.strip() and not l.startswith("#")]
out, miss = [], []
for rank, (lib, title, cat, *cands) in enumerate(Q, 1):
    hit = None
    for c in cands:
        m = [f for f in files if os.path.basename(f) == c.strip()]
        if m:
            hit = m[0]; break
    if not hit:
        miss.append((lib, cands))
    out.append({"rank": rank, "lib": lib, "title": title, "category": cat, "zip": hit})
json.dump(out, open(sys.argv[2], "w"), indent=1)
print(len(out), "titles;", len(miss), "unresolved")
for m in miss: print("  MISSING", m)
