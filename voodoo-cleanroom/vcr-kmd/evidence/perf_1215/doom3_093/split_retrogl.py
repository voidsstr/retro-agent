#!/usr/bin/env python3
"""Split .124's C:\\retrogl.log (every process our ICD ran in, appended) into one block per DOOM 3
process and print, per block, what ICD 0.1.93 said about itself: the doom3/aa/caps lines at context
creation and the doom3 / tnl-compact totals at context destruction. The blocks are in run order, so
they line up with a round's cells (round.json) - the bench keeps no per-cell copy of this log.

  python3 split_retrogl.py retrogl_r2.log [--cells r2_cfg5/round.json]
"""
import json
import re
import sys
from pathlib import Path


def blocks(text):
    cur = None
    for ln in text.splitlines():
        if "### DllMain PROCESS_ATTACH" in ln:
            if cur:
                yield cur
            cur = {"head": ln, "lines": []}
        elif cur is not None:
            cur["lines"].append(ln)
    if cur:
        yield cur


def main():
    log = Path(sys.argv[1]).read_text(errors="replace")
    cells = []
    if "--cells" in sys.argv:
        cells = json.loads(Path(sys.argv[sys.argv.index("--cells") + 1]).read_text())["cells"]
    # (d3pal totals: ICD 0.1.94 RETROGL_DOT3PAL, perf_1216/d3palspeed; ICD 0.1.94 integration,
    # perf_1216/icd094: the caps line, RETROGL_TNL_REUSE's creation and totals lines, the
    # cube track's cubeface totals and the auditfix group's combine totals)
    keep = re.compile(r"^(doom3:|aa lod bias:|caps:|tnl reuse:|doom3 totals:|d3pal totals:|"
                      r"cubeface totals:|combine totals:|tnl reuse totals:|tnl compact totals:|"
                      r"texcompress totals:)")
    d3 = [b for b in blocks(log) if re.search(r"doom3[^\\/]*\.exe", b["head"], re.I)]
    for i, b in enumerate(d3):
        name = ""
        if i < len(cells):
            c = cells[i]
            name = f"{c['name']} ({c.get('fps')} fps, {' '.join(c.get('extra', [])[2:])})"
        print(f"== process {i + 1}: {name}")
        for ln in b["lines"]:
            m = re.sub(r"^\S+ \S+ ", "", ln)          # drop a timestamp prefix, if any
            if keep.search(m) or keep.search(ln):
                # whole lines: the 0.1.94 totals carry 20+ counters, and a cut at 400
                # characters dropped the ones a hardware plan reads (the palette review)
                print("   ", ln)


if __name__ == "__main__":
    main()
