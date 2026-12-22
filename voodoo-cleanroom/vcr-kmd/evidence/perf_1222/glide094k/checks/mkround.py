#!/usr/bin/env python3
"""mkround.py - a SYNTHETIC set of the 094k gate's three rounds, to test ab_summary.py (2026-12-22).

Built from the 094i gate's REAL staged cells (perf_1221/glide094i/round/<title>_bN: 094i 877684c2
beside the exe, ICD 0.1.100 aa5b20e2), read only: every cell of cells_a1/cells_b/cells_a2.json
gets a copy of one of them (log, results.csv, versions.json). The i cells and the A rounds' warm-ups
keep 877684c2; the k cells and round_b's warm-up get the 094k md5 and variant in its place. With
`faults`, five planted faults ab_summary.py must each report. Writes only under <out>; talks to
nothing.

  python3 mkround.py <out> [faults]
"""
import csv, io, json, re, shutil, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
GATE = HERE.parent
SRC = GATE.parent.parent / "perf_1221" / "glide094i" / "round"
SUBS = [("877684c2b8fd60dd92fa6a5c9699aeb0", "1a9c053b882edd6bbd012b5e774d1a4d"),
        ("877684c2b8fd", "1a9c053b882e"), ("094i_c_877684c2", "094k_c_1a9c053b"), ("877684c2", "1a9c053b")]
NAME = re.compile(r"^(?P<t>.+?)_(?:(?P<arm>[ik])(?P<n>\d+)|warm\d*)$")
ROUNDS = (("round_a1", "cells_a1.json", "i"), ("round_b", "cells_b.json", "k"), ("round_a2", "cells_a2.json", "i"))


def to_k(s):
    for a, b in SUBS:
        s = s.replace(a, b)
    return s


def edit_row(path, fn):
    rows = list(csv.DictReader(path.open(newline="")))
    fields = list(rows[0].keys())
    fn(rows[-1])
    b = io.StringIO()
    w = csv.DictWriter(b, fieldnames=fields, lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    path.write_text(b.getvalue())


def build(out):
    out = Path(out)
    shutil.rmtree(out, ignore_errors=True)
    nb = {}
    for p in SRC.glob("*_b*.log"):
        t = re.sub(r"_b\d+$", "", p.stem)
        nb[t] = nb.get(t, 0) + 1
    for rdir, cells_file, arm in ROUNDS:
        rnd = out / rdir
        rnd.mkdir(parents=True)
        for name, title, res, depth, extra in json.loads((GATE / cells_file).read_text()):
            m = NAME.match(name)
            t, n = m.group("t"), int(m.group("n") or 1)
            src = f"{t}_b{(n - 1) % nb[t] + 1}"
            conv = to_k if arm == "k" else (lambda s: s)
            (rnd / f"{name}.log").write_text(conv((SRC / f"{src}.log").read_text(errors="replace")))
            (rnd / name).mkdir()
            for f in ("results.csv", "versions.json"):
                (rnd / name / f).write_text(conv((SRC / src / f).read_text(errors="replace")))


def faults(out):
    out = Path(out)
    # F1 a k cell that loaded 094i (every record of it)
    for f in (out / "round_b" / "q2_k2.log", out / "round_b" / "q2_k2" / "results.csv"):
        f.write_text(f.read_text().replace("1a9c053b882e", "877684c2b8fd"))
    # F2 an i cell that never ran
    (out / "round_a2" / "rt16_i4.log").unlink()
    shutil.rmtree(out / "round_a2" / "rt16_i4")
    # F3 a row that failed
    edit_row(out / "round_b" / "q3_16_k3" / "results.csv", lambda r: r.__setitem__("status", "failed"))
    # F4 a cell whose ICD is not the pinned one
    edit_row(out / "round_a1" / "d3_i1" / "results.csv",
             lambda r: r.__setitem__("icd_md5", "c8a1f86d" + r["icd_md5"][8:]))
    # F5 round_b's TSE warm-up staged 094i (the TSE lane's md5 is the staged record)
    edit_row(out / "round_b" / "tse_warm" / "results.csv",
             lambda r: r.__setitem__("engine", r["engine"].replace("1a9c053b", "877684c2")))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    build(sys.argv[1])
    if len(sys.argv) > 2 and sys.argv[2] == "faults":
        faults(sys.argv[1])
    print("built", sys.argv[1], "(faults planted)" if len(sys.argv) > 2 else "")
