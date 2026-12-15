#!/usr/bin/env python3
"""
v56k_virtual_round.py - a round directory that holds a CHOSEN SUBSET of a real
round's cells, so v56k_dataset.py can report one settings variant on its own.

Why: v56k_dataset.py takes the median of every reported row of one
(title, resolution, depth, AA level). A round that carries variants of the same
cell - Quake III 1024x768x32 uncompressed, FXT1-compressed and with a
different swap-pending count, all in pass B's no-AA boot - would blend them
into one number. A virtual round lists only the cells of one variant (in the
real round's order, so the warm-up/cold logic still sees what really ran
before each cell), links to the real cell directories, and changes nothing
else: the real round's cfg, boot record, arm/disarm read-backs and diag
travel with it, and `virtual_of` names the source.

    python3 v56k_virtual_round.py <real round dir> <out dir> --cells q3_warm,q3_800x32_tc,q3_1024x32_tc [--no-shots]
"""

import argparse
import json
import os
import sys
from pathlib import Path


def make_virtual(src, out, names, shots=True):
    src, out = Path(src).resolve(), Path(out)
    rj = json.loads((src / "round.json").read_text())
    by = {c["name"]: c for c in rj.get("cells", [])}
    missing = [n for n in names if n not in by]
    if missing:
        raise SystemExit(f"{src}: no cell(s) {missing} in round.json")
    order = [c["name"] for c in rj.get("cells", [])]
    chosen = [n for n in order if n in set(names)]      # the REAL order, whatever the argument order
    out.mkdir(parents=True, exist_ok=True)
    for n in chosen:
        link = out / n
        if link.is_symlink() or link.exists():
            link.unlink()
        link.symlink_to(os.path.relpath(src / n, out))
    if shots and (src / "shots").is_dir():
        sl = out / "shots"
        if sl.is_symlink() or sl.exists():
            sl.unlink()
        sl.symlink_to(os.path.relpath(src / "shots", out))
    v = dict(rj)
    v["cells"] = [by[n] for n in chosen]
    if not shots:
        v["shots"] = None
    v["virtual_of"] = str(src)
    v["virtual_cells"] = chosen
    (out / "round.json").write_text(json.dumps(v, indent=1))
    return chosen


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src")
    ap.add_argument("out")
    ap.add_argument("--cells", required=True, help="comma list of cell names")
    ap.add_argument("--no-shots", action="store_true")
    a = ap.parse_args()
    chosen = make_virtual(a.src, a.out, [x for x in a.cells.split(",") if x], shots=not a.no_shots)
    print(f"{a.out}: {len(chosen)} cell(s) from {a.src}: {', '.join(chosen)}")


if __name__ == "__main__":
    sys.exit(main())
