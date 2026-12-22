#!/usr/bin/env python3
"""ab_summary.py - the 094k gate's A/B table, from the three rounds' own records (2026-12-22).

Reads files only (cells_a1.json, cells_b.json, cells_a2.json beside this script; under <root>,
round_a1/, round_b/ and round_a2/, each cell's <cell>.log, <cell>/results.csv and
<cell>/versions.json); talks to nothing. The arms are two DLLs, both staged beside the exe:
  i = 094i C 877684c2 (round_a1 and round_a2)    k = 094k C 1a9c053b (round_b)
so an arm can change only between rounds (v56k_bench reads V56K_CLEANROOM_GLIDE once per process),
and the rounds run A B B A in one boot. Per cell:
  * the result: the row's avg_fps (status ok), else the log's `-> N fps`;
  * the Glide the game loaded: the row's glide3x_md5, else the log's `loads ... glide3x <path> md5`,
    both hashed ON THE BOX ("box"); where the box could not hash it (TSE's +ours lane: the bench
    names that exe relative to its folder) the row's engine text `glide3x md5 <hex>`, the bench's
    record of the file it staged ("staged"), weaker and shown as such. It must be the round's arm -
    the warm-ups included;
  * the ICD: the row's icd_md5 must start with --icd (the ICD the gate pinned: the box's own).
Then per title: each arm's runs, the means, k against i in %, the A-B-B-A pairs (i1-k1 ... i4-k4:
a drift linear in time cancels in the means) and the drift itself (round_a2's i mean against
round_a1's). Exit 1 when a check fails or a cell has no result, so a broken arm is never read as
"no difference".

  python3 ab_summary.py [--icd aa5b20e2] <root>      (<root> = the folder holding round_a1/ ...)
"""
import argparse, csv, json, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROUNDS = (("round_a1", "cells_a1.json", "i"), ("round_b", "cells_b.json", "k"), ("round_a2", "cells_a2.json", "i"))
WANT = {"i": "877684c2", "k": "1a9c053b"}
FPS = re.compile(r"->\s+([0-9.]+)\s+fps")
LOADS = re.compile(r"loads icd .* glide3x (?P<path>.+?) md5 (?P<md5>\S+)\s*$")
STAGED = re.compile(r"glide3x md5 ([0-9a-f]{8,32})")
NAME = re.compile(r"^(?P<t>.+?)_(?:(?P<arm>[ik])(?P<n>\d+)|warm\d*)$")
HEX = re.compile(r"^[0-9a-f]{8,32}$")


def last_row(path):
    try:
        rows = list(csv.DictReader(path.open(newline="", errors="replace")))
    except (OSError, csv.Error):
        return None
    return rows[-1] if rows else None


def cell_facts(rnd, name):
    log = rnd / f"{name}.log"
    text = log.read_text(errors="replace") if log.exists() else ""
    row = last_row(rnd / name / "results.csv")
    f = {"why": []}
    fps = None
    status = (row.get("status") or "").strip() if row is not None else ""
    if row is not None and status == "ok":
        try:
            fps = float(row.get("avg_fps") or "")
        except ValueError:
            fps = None
    if fps is None:
        m = FPS.findall(text)
        fps = float(m[-1]) if m else None
    if row is not None and status not in ("", "ok"):
        f["why"].append(f"row status {status!r}")
    if row is None and not text:
        f["why"].append("the cell never ran (no log, no results.csv)")
    f["fps"] = fps
    md5, src = None, None
    if row is not None and HEX.match((row.get("glide3x_md5") or "").strip()):
        md5, src = row["glide3x_md5"].strip(), "box"
    if md5 is None:
        loads = [LOADS.search(l) for l in text.splitlines() if "loads icd" in l]
        loads = [m for m in loads if m]
        if loads and HEX.match(loads[-1].group("md5")):
            md5, src = loads[-1].group("md5"), "box"
    if md5 is None and row is not None:
        m = STAGED.search(row.get("engine") or "")
        if m:
            md5, src = m.group(1), "staged"
    f["md5"], f["md5_src"] = md5, src
    f["icd"] = (row.get("icd_md5") or "").strip() if row is not None else ""
    return f


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--icd", default=None, help="md5 prefix every row's icd_md5 must start with")
    ap.add_argument("root")
    a = ap.parse_args(argv)
    root = Path(a.root)
    rows, bad, staged, no_icd = [], [], [], []
    per = {}          # title -> {"i": {n: fps}, "k": {n: fps}, "a1": [...], "a2": [...]}
    for rdir, cells_file, arm in ROUNDS:
        rnd = root / rdir
        cells = json.loads((HERE / cells_file).read_text())
        if not rnd.is_dir():
            bad.append(f"{rdir}: no such round directory (the round never ran)")
            continue
        for name, title, res, depth, extra in cells:
            m = NAME.match(name)
            if not m:
                bad.append(f"{rdir}/{name}: not an <title>_iN / _kN / _warm name")
                continue
            carm = m.group("arm") or "warm"
            if carm != "warm" and carm != arm:
                bad.append(f"{rdir}/{name}: a {carm} cell in a round of arm {arm}")
            f = cell_facts(rnd, name)
            why = list(f["why"])
            if f["fps"] is None:
                why.append("no result")
            if not (f["md5"] or "").startswith(WANT[arm]):
                why.append(f"glide3x md5 {f['md5'] or 'not recorded'} (want {WANT[arm]}, arm {arm})")
            elif f["md5_src"] == "staged":
                staged.append(f"{rdir}/{name}")
            if a.icd:
                if not f["icd"] or not HEX.match(f["icd"]):
                    no_icd.append(f"{rdir}/{name}")
                elif not f["icd"].startswith(a.icd):
                    why.append(f"icd md5 {f['icd'][:8]} (want {a.icd})")
            rows.append((rdir, name, title, f"{res}x{depth}", carm if carm == "warm" else arm, f["fps"],
                         f["md5"], f["md5_src"], "; ".join(why) or "ok"))
            bad += [f"{rdir}/{name}: {w}" for w in why]
            if carm != "warm" and f["fps"] is not None:
                p = per.setdefault(m.group("t"), {"i": {}, "k": {}, "a1": [], "a2": []})
                p[arm][int(m.group("n"))] = f["fps"]
                if rdir in ("round_a1", "round_a2"):
                    p[rdir[-2:]].append(f["fps"])
    print(f"{'round':9} {'cell':11} {'lane':30} {'mode':12} {'arm':4} {'fps':>7}  {'glide3x':8} {'from':6}  check")
    for rdir, name, title, mode, arm, fps, md5, src, why in rows:
        print(f"{rdir:9} {name:11} {title:30} {mode:12} {arm:4} {fps if fps is not None else '-':>7}  "
              f"{(md5 or '-')[:8]:8} {src or '-':6}  {why}")
    print()
    print(f"{'title':6} {'i = 094i 877684c2':30} {'k = 094k 1a9c053b':30} {'k/i':>8}  {'pairs k>i':10} "
          f"{'drift a2/a1':>11}")
    for t, p in per.items():
        ii, kk = p["i"], p["k"]
        if not ii or not kk:
            print(f"{t:6} incomplete (i {sorted(ii)}, k {sorted(kk)})")
            continue
        mi, mk = sum(ii.values()) / len(ii), sum(kk.values()) / len(kk)
        pairs = [(ii[n], kk[n]) for n in sorted(ii) if n in kk]
        drift = (f"{(sum(p['a2']) / len(p['a2']) - sum(p['a1']) / len(p['a1'])) / (sum(p['a1']) / len(p['a1'])) * 100:+.2f}%"
                 if p["a1"] and p["a2"] else "-")
        print(f"{t:6} {' / '.join(f'{ii[n]:g}' for n in sorted(ii)):30} "
              f"{' / '.join(f'{kk[n]:g}' for n in sorted(kk)):30} {(mk - mi) / mi * 100:+7.2f}%  "
              f"{sum(1 for x, y in pairs if y > x)}/{len(pairs):<8} {drift:>11}  "
              f"[{', '.join(f'{(y - x) / x * 100:+.1f}%' for x, y in pairs)}]")
    print()
    if staged:
        print(f"NOTE: {len(staged)} cell(s) - {', '.join(staged)} - could not be hashed on the box; their "
              f"md5 is the bench's record of the file it staged, not a read-back.")
    if no_icd:
        print(f"NOTE: {len(no_icd)} cell(s) record no icd_md5, so the ICD check could not see them: "
              f"{', '.join(no_icd)}")
    print("CHECKS: " + ("every cell ran and loaded its round's Glide (i 877684c2, k 1a9c053b)"
                        + (f" over ICD {a.icd}" if a.icd else "") if not bad
                        else f"{len(bad)} problem(s) - the A/B above is NOT valid as it stands:\n  "
                        + "\n  ".join(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
