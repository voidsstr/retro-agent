#!/usr/bin/env python3
"""profstat.py - what a gcc 13 profile directory holds (the .gcda files under C:\\pgo).

    profstat.py <dir> [<dir2>] [--json out]

Per directory: the number of .gcda files, the 'runs' of their object summaries (a run = one process
that dumped at least once; libgcov adds 1 per process, not per dump), the function records, the
functions whose arc counters are not all zero (the ones the profile-use build gets real data for),
and the sum of all arc counters. With a second directory: per file, whether runs grew and every
function's counters stayed >= (a merge only adds), and the totals of both.
Reads the files with i686-w64-mingw32-gcov-dump-win32 -l; writes nothing but --json.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

DUMP = "i686-w64-mingw32-gcov-dump-win32"


def parse(path):
    out = subprocess.run([DUMP, "-l", str(path)], capture_output=True, text=True, check=True).stdout
    runs, funcs, cur, kind = None, {}, None, None
    for ln in out.splitlines():
        body = ln.split(":", 1)[1] if ":" in ln else ln
        m = re.search(r"OBJECT_SUMMARY runs=(\d+)", body)
        if m:
            runs = int(m.group(1))
            continue
        m = re.search(r"FUNCTION ident=(\d+), lineno_checksum=(0x[0-9a-f]+), cfg_checksum=(0x[0-9a-f]+)", body)
        if m:
            cur = m.group(1)
            funcs[cur] = {"arcs": []}
            kind = None
            continue
        m = re.search(r"COUNTERS (\w+) (\d+) counts", body)
        if m:
            kind = m.group(1)
            continue
        m = re.match(r"\s+\d+: ((?:-?\d+ ?)+)$", body)
        if m and cur is not None and kind == "arcs":
            funcs[cur]["arcs"].extend(int(x) for x in m.group(1).split())
    return runs, funcs


def stat(d):
    files = sorted(Path(d).glob("*.gcda"))
    res = {"dir": str(d), "files": len(files), "runs": set(), "functions": 0, "with_counts": 0,
           "arc_sum": 0, "per_file": {}}
    for f in files:
        runs, funcs = parse(f)
        res["runs"].add(runs)
        n = sum(1 for v in funcs.values() if any(v["arcs"]))
        s = sum(sum(v["arcs"]) for v in funcs.values())
        res["functions"] += len(funcs)
        res["with_counts"] += n
        res["arc_sum"] += s
        res["per_file"][f.name] = {"runs": runs, "functions": len(funcs), "with_counts": n, "arc_sum": s,
                                   "funcs": {k: v["arcs"] for k, v in funcs.items()}}
    res["runs"] = sorted(x for x in res["runs"] if x is not None)
    return res


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    jout = sys.argv[sys.argv.index("--json") + 1] if "--json" in sys.argv else None
    if jout in args:
        args.remove(jout)
    if not args:
        print(__doc__)
        return 2
    a = stat(args[0])
    summ = {"a": {k: a[k] for k in ("dir", "files", "runs", "functions", "with_counts", "arc_sum")}}
    print("%s: %d .gcda, runs %s, %d function records, %d with non-zero arc counts, arc sum %d" % (
        a["dir"], a["files"], a["runs"], a["functions"], a["with_counts"], a["arc_sum"]))
    rc = 0
    if len(args) > 1:
        b = stat(args[1])
        summ["b"] = {k: b[k] for k in ("dir", "files", "runs", "functions", "with_counts", "arc_sum")}
        print("%s: %d .gcda, runs %s, %d function records, %d with non-zero arc counts, arc sum %d" % (
            b["dir"], b["files"], b["runs"], b["functions"], b["with_counts"], b["arc_sum"]))
        grew = shrank = same_runs = 0
        for name, fa in a["per_file"].items():
            fb = b["per_file"].get(name)
            if fb is None:
                shrank += 1
                continue
            if fb["runs"] is not None and fa["runs"] is not None and fb["runs"] > fa["runs"]:
                grew += 1
            else:
                same_runs += 1
            for k, arcs in fa["funcs"].items():
                arcs_b = fb["funcs"].get(k)
                if arcs_b is None or len(arcs_b) != len(arcs) or any(y < x for x, y in zip(arcs, arcs_b)):
                    shrank += 1
                    break
        summ["merge"] = {"files_runs_grew": grew, "files_runs_same": same_runs,
                         "files_lost_or_a_counter_shrank": shrank}
        print("merge: runs grew in %d files, unchanged in %d; files missing or with a counter that "
              "shrank: %d" % (grew, same_runs, shrank))
        rc = 0 if shrank == 0 and same_runs == 0 else 1
    if jout:
        Path(jout).write_text(json.dumps(summ, indent=1) + "\n")
    return rc


if __name__ == "__main__":
    sys.exit(main())
