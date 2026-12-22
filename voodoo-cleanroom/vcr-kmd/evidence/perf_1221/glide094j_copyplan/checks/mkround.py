"""Build a synthetic 094j round from the 094i gate's REAL candidate cells (scratch only):
each of cells_094j.json's cells gets a copy of a 094i *_bN cell of its title (log, results.csv,
versions.json), the candidate md5 swapped to 71b714bf, and on the *_offN cells FX_GLIDE_COPYPLAN=0
added to all three records in the formats the TRILIST gate's off cells show. Then optional faults."""
# [copied from the session's scratch tools into the 094j evidence folder, 2026-12-21; the
#  worktree is found from this file's place (parents[6]) and scratch output goes to
#  $COPYPLAN_WORK or a new temp dir. Talks to nothing outside this host.]

import csv, io, json, re, shutil, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
SRC = HERE.parent.parent / "glide094i" / "round"
CELLS = HERE.parent / "cells_094j.json"
SUBS = [("877684c2b8fd60dd92fa6a5c9699aeb0", "71b714bfae252d9df4075dcbbfcc12b3"), ("877684c2b8fd", "71b714bfae25"), ("877684c2", "71b714bf")]
ARM = re.compile(r"^(?P<t>.+?)_(?:(?P<arm>off|on)(?P<i>\d+)|warm\d*)$")
def sub(s):
    for a, b in SUBS: s = s.replace(a, b)
    return s
def put_switch_log(text):
    out = []
    for l in text.splitlines(keepends=True):
        if "every launch batch sets:" in l:
            l = l.replace(" - a value above for one of these names", " FX_GLIDE_COPYPLAN=0 - a value above for one of these names", 1)
        out.append(l)
    return "".join(out)
def edit_row(path, fn):
    rows = list(csv.DictReader(path.open(newline="")))
    fields = list(rows[0].keys())
    fn(rows[-1])
    b = io.StringIO(); w = csv.DictWriter(b, fieldnames=fields, lineterminator="\n"); w.writeheader(); w.writerows(rows)
    path.write_text(b.getvalue())
def add_knob(r, kv="FX_GLIDE_COPYPLAN=0"):
    e = r["engine"]
    r["engine"] = re.sub(r"\[env ([^\]]*)\]", lambda m: f"[env {m.group(1)} {kv}]", e, count=1) if "[env " in e else e + f" [env {kv}]"
def build(out):
    out = Path(out); shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)
    nb = {}
    for p in SRC.glob("*_b*.log"):
        t = re.sub(r"_b\d+$", "", p.stem); nb[t] = nb.get(t, 0) + 1
    for name, title, res, depth, extra in json.loads(CELLS.read_text()):
        m = ARM.match(name); t = m.group("t"); i = int(m.group("i") or 1)
        src = f"{t}_b{(i - 1) % nb[t] + 1}"
        (out / f"{name}.log").write_text(sub((SRC / f"{src}.log").read_text(errors="replace")))
        (out / name).mkdir()
        (out / name / "results.csv").write_text(sub((SRC / src / "results.csv").read_text(errors="replace")))
        (out / name / "versions.json").write_text(sub((SRC / src / "versions.json").read_text(errors="replace")))
        if m.group("arm") == "off":
            (out / f"{name}.log").write_text(put_switch_log((out / f"{name}.log").read_text()))
            edit_row(out / name / "results.csv", add_knob)
            v = json.loads((out / name / "versions.json").read_text()); v["launch_env"]["FX_GLIDE_COPYPLAN"] = "0"
            (out / name / "versions.json").write_text(json.dumps(v))
def faults(out):
    out = Path(out)
    # F1 an off cell whose ROW lost the switch (log and versions.json keep it)
    edit_row(out / "rt16_off2" / "results.csv", lambda r: r.__setitem__("engine", r["engine"].replace(" FX_GLIDE_COPYPLAN=0", "")))
    # F2 an on cell whose launch line names the switch
    (out / "q2_on1.log").write_text(put_switch_log((out / "q2_on1.log").read_text()))
    # F3 an on cell that loaded 094i
    for f in (out / "cs_on2.log", out / "cs_on2" / "results.csv"):
        f.write_text(f.read_text().replace("71b714bfae25", "877684c2b8fd"))
    # F4 a cell that never ran
    (out / "d3_off2.log").unlink(); shutil.rmtree(out / "d3_off2")
    # F5 a row that failed
    edit_row(out / "ut_on1" / "results.csv", lambda r: r.__setitem__("status", "failed"))
    # F6 the switch in the box's Glide key
    v = json.loads((out / "q3_16_on3" / "versions.json").read_text()); v["glide_settings"]["effective"]["FX_GLIDE_COPYPLAN"] = "0"
    (out / "q3_16_on3" / "versions.json").write_text(json.dumps(v))
if __name__ == "__main__":
    build(sys.argv[1])
    if len(sys.argv) > 2 and sys.argv[2] == "faults": faults(sys.argv[1])
