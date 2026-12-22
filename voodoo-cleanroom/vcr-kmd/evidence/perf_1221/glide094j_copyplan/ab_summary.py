#!/usr/bin/env python3
"""ab_summary.py - the 094j COPYPLAN gate's A/B table, from the round's own records (2026-12-21).

Reads files only (cells_094j.json beside this script; in <round dir>, each cell's <cell>.log,
<cell>/results.csv and <cell>/versions.json); talks to nothing. Per cell:
  * the result: the row's avg_fps (status ok), else the log's `-> N fps`;
  * the Glide the game loaded: the row's glide3x_md5, else the log's `loads ... glide3x <path> md5`,
    both hashed ON THE BOX ("box"). Where the box could not hash it (TSE: the bench names that exe
    relative to its folder, so both read `-`), the row's engine text `OUR h5 glide3x md5 <hex>`:
    the bench's own record of the file it staged ("staged"), weaker, and shown as such;
  * the cell's switch, from every record of it: the row's knob tag `[env ...]`, versions.json
    launch_env and the log's `every launch batch sets:` line (all three are what the launch batch
    `set`s). Every *_offN cell must carry FX_GLIDE_COPYPLAN=0 (3dfx's loops) in each; the *_onN cells
    and the warm-ups must not name it (the plan, the default);
  * the Glide key: GETENV falls back to the registry, so FX_GLIDE_COPYPLAN must not be among the
    Glide settings the bench read off the box (versions.json glide_settings) - one there would
    reach the "on" arm too. A source the bench could not read (an absent key reads so: the HKCU
    Glide key in every 094i cell) is listed in a NOTE, since the check cannot see into it.
Then per title: the off and on means, on against off in %, and each interleaved pair. Exit 1 when a
check fails or a cell has no result, so a broken arm is never read as "no difference".

  python3 ab_summary.py <round dir>
"""
import csv, json, re, sys
from pathlib import Path

WANT = "71b714bf"
SWITCH = "FX_GLIDE_COPYPLAN"
HERE = Path(__file__).resolve().parent
FPS = re.compile(r"->\s+([0-9.]+)\s+fps")
LOADS = re.compile(r"loads icd .* glide3x (?P<path>.+?) md5 (?P<md5>\S+)\s*$")
STAGED = re.compile(r"glide3x md5 ([0-9a-f]{8,32})")
KNOBS = re.compile(r"\[env ([^\]]*)\]")
ARM = re.compile(r"^(?P<t>.+?)_(?:(?P<arm>off|on)(?P<i>\d+)|warm\d*)$")
HEX = re.compile(r"^[0-9a-f]{8,32}$")


def last_row(path):
    try:
        rows = list(csv.DictReader(path.open(newline="", errors="replace")))
    except (OSError, csv.Error):
        return None
    return rows[-1] if rows else None


def switch_in(env):
    """None: not named; else the value the record gives FX_GLIDE_COPYPLAN."""
    return None if env is None else env.get(SWITCH)


def cell_facts(rnd, name):
    log = rnd / f"{name}.log"
    text = log.read_text(errors="replace") if log.exists() else ""
    row = last_row(rnd / name / "results.csv")
    try:
        ver = json.loads((rnd / name / "versions.json").read_text())
    except (OSError, ValueError):
        ver = None
    f = {"why": [], "row": row is not None}
    # the result
    fps = None
    if row is not None and (row.get("status") or "").strip() == "ok":
        try:
            fps = float(row.get("avg_fps") or "")
        except ValueError:
            fps = None
    if fps is None:
        m = FPS.findall(text)
        fps = float(m[-1]) if m else None
    if row is not None and (row.get("status") or "").strip() not in ("", "ok"):
        f["why"].append(f"row status {row.get('status')!r}")
    f["fps"] = fps
    # the Glide the game loaded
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
    # every record of the switch
    recs = {}
    if row is not None:
        m = KNOBS.search(row.get("engine") or "")
        recs["row knob tag"] = dict(p.split("=", 1) for p in m.group(1).split() if "=" in p) if m else {}
    if ver is not None and isinstance(ver.get("launch_env"), dict):
        recs["versions.json launch_env"] = ver["launch_env"]
    env_lines = [l for l in text.splitlines() if "every launch batch sets:" in l]
    if env_lines:
        line = env_lines[-1].split("every launch batch sets:", 1)[1]
        line = line.split(" - a value above for one of these names", 1)[0]
        m = re.search(r"(?:^|\s)" + SWITCH + r"=(\S*)", line)
        recs["log launch line"] = {SWITCH: m.group(1)} if m else {}
    f["switch"] = {k: switch_in(v) for k, v in recs.items()}
    # the Glide key the bench read off the box
    gs = (ver or {}).get("glide_settings") or {}
    keyed = []
    for where, vals in [("effective", gs.get("effective"))] + list((gs.get("sources") or {}).items()):
        if isinstance(vals, dict) and SWITCH in vals:
            keyed.append(f"{where}={vals[SWITCH]!r}")
    f["glide_key"] = keyed
    # what that check could not see: a source the bench could not read (an absent key reads so)
    f["gs_unread"] = (["(no glide_settings record)"] if not gs.get("sources") else
                      sorted(k for k, v in gs["sources"].items() if v is None))
    return f


def main(rnd):
    rnd = Path(rnd)
    cells = json.loads((HERE / "cells_094j.json").read_text())
    rows, bad, per, staged, unread = [], [], {}, [], {}
    for name, title, res, depth, extra in cells:
        m = ARM.match(name)
        if not m:
            bad.append(f"{name}: not an <title>_offN / _onN / _warm name")
            continue
        arm = m.group("arm") or "warm"
        f = cell_facts(rnd, name)
        why = list(f["why"])
        if f["fps"] is None:
            why.append("no result")
        if not (f["md5"] or "").startswith(WANT):
            why.append(f"glide3x md5 {f['md5'] or 'not recorded'} (want {WANT})")
        elif f["md5_src"] == "staged":
            staged.append(name)
        if not f["switch"]:
            why.append(f"no record of the launch environment")
        for rec, val in f["switch"].items():
            if arm == "off" and val != "0":
                why.append(f"off cell: {rec} has {SWITCH}={val if val is not None else '(not named)'}")
            elif arm != "off" and val is not None:
                why.append(f"{arm} cell: {rec} names {SWITCH}={val}")
        if f["glide_key"]:
            why.append(f"{SWITCH} is in the box's Glide settings ({'; '.join(f['glide_key'])})")
        for k in f["gs_unread"]:
            unread[k] = unread.get(k, 0) + 1
        rows.append((name, title, f"{res}x{depth}", arm, f["fps"], f["md5"], f["md5_src"],
                     "; ".join(why) or "ok"))
        bad += [f"{name}: {w}" for w in why]
        if arm in ("off", "on") and f["fps"] is not None:
            per.setdefault(m.group("t"), {}).setdefault(int(m.group("i")), {})[arm] = f["fps"]
    print(f"{'cell':12} {'lane':32} {'mode':14} {'arm':4} {'fps':>7}  {'glide3x':8} {'from':6}  check")
    for name, title, mode, arm, fps, md5, src, why in rows:
        print(f"{name:12} {title:32} {mode:14} {arm:4} {fps if fps is not None else '-':>7}  "
              f"{(md5 or '-')[:8]:8} {src or '-':6}  {why}")
    print()
    print(f"{'title':8} {'off (FX_GLIDE_COPYPLAN=0)':34} {'on (plan, default)':34} {'on/off':>8}  pairs on>off")
    for t, pairs in per.items():
        offs = [pairs[i]["off"] for i in sorted(pairs) if "off" in pairs[i]]
        ons = [pairs[i]["on"] for i in sorted(pairs) if "on" in pairs[i]]
        both = [(pairs[i]["off"], pairs[i]["on"]) for i in sorted(pairs) if len(pairs[i]) == 2]
        if not offs or not ons:
            print(f"{t:8} incomplete")
            continue
        mo, mn = sum(offs) / len(offs), sum(ons) / len(ons)
        print(f"{t:8} {' / '.join(f'{x:.1f}' for x in offs):34} {' / '.join(f'{x:.1f}' for x in ons):34} "
              f"{(mn - mo) / mo * 100:+7.2f}%  {sum(1 for a, b in both if b > a)}/{len(both)} "
              f"[{', '.join(f'{(b - a) / a * 100:+.1f}%' for a, b in both)}]")
    print()
    if staged:
        print(f"NOTE: {len(staged)} cell(s) - {', '.join(staged)} - could not be hashed on the box; their "
              f"md5 is the bench's record of the file it staged, not a read-back.")
    for k, n in sorted(unread.items()):
        print(f"NOTE: {n} of {len(rows)} cell(s) could not read {k} (unreadable, or absent on the box); "
              f"a {SWITCH} there would not be seen by the Glide-settings check.")
    print("CHECKS: " + (f"every cell ran, loaded {WANT}, and only the off cells carry {SWITCH}=0" if not bad
                        else f"{len(bad)} problem(s) - the A/B above is NOT valid as it stands:\n  "
                        + "\n  ".join(bad)))
    return 1 if bad else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1]))
