#!/usr/bin/env python3
r"""memosum.py - the table and the decision of the NV10 program-memo step on .124 (clean-room lane, ICD
0.1.111-nv10memo 3dd4688d, written 2026-12-25 BEFORE any run; its parsers are perf_1225/icd0108s6/cmp_s6.py's).
It reads files only and never talks to the box. The plan is mkcells_memo.py (cells, arms, run order).

    python3 memosum.py [<step folder>]           (default: this file's folder) -> stdout; exit 1 = INVALID
    python3 memosum.py --selftest [--work <dir>] three synthetic sets made from S6's real .124 data (below)

What it reads (run_step.sh writes all of it): pieces_memo.txt; round_memo/<cell>/round.json and
round_memo/<cell>/<cell>/{results.csv, doom3-retrogl_640x480_32_cfg5.log}; icdlog_<cell>.log;
shots/{o,m,o2}_640x480_<k>.png (k = 0..4 = demo1 frames 300, 900, 1500, 1800, 2100) with
shots/{o,m,o2}_{qconsole,retrogl}.log and _run.json; prof/m_prof.txt and prof_m.txt; kmd_before.txt,
kmd_after.txt, box_state_after.txt, local_glides_after.txt, d3cfg_after.txt.

THREE KINDS OF LINE.
PROBLEMS (!!!) - the data is not whole or not right, so no answer stands (RESULT: INVALID, exit 1):
  * a timed cell (O, M) or the warm-up missing, not "ok", not on 0.1.111-nv10memo (icd_md5
    3dd4688d4a49ec6c8cd3cdf43d1fac71, GL_VERSION tag 0.1.111-nv10memo), not over glide d2c099dc, not
    640x480x32 at cfg 5 on 4 chips, demo1 not 2148 frames, the row's fps not the log's;
  * the row's `[env ...]` tag not carrying RETROGL_NV10=ratio and the arm's RETROGL_NV10MEMO;
  * DOOM 3 not on NV10 (combiners found, NV10 path ACTIVE, NV10 renderSystem);
  * an ICD log missing; its nv10 mode not "ratio, ADVERTISED" or no "nv10: ratio mode" line; NO "nv10 memo:"
    line, or one that is not EXACTLY the arm's ("RETROGL_NV10MEMO=0" for O and W, "=1" for M and Q, never
    "[unknown value"); a timed cell with no "nv10 totals:" or no "nv10 memo totals:" line (a forced close:
    the ICD writes both as the context closes); an O cell whose memo totals answer ANY lookup, or make or
    find stale any memo (the switch off must be 0.1.108-int's classifier);
  * a picture run (o, m, o2) missing its logs, not on this build, not on NV10, its ICD log's memo line not
    its arm's, or no draw under combiners;
  * the kernel pair (kmd_state.py) not the same after the step as before.
ANSWER NOTES (>>>) - the data is whole and the answer is "not passed": printed, and each one stops a PASS:
  1. SAME WORK: M draws what O draws. For each counter of the best "nv10 totals:" line - draws under
     combiners, spec, colour, classifier lookups - and P4 drawn, the ratio line's culled calls and P5 runs
     skipped: M's mean outside O's own [min, max] widened by 0.1 % (S6's three D runs differ by up to 0.05 %:
     demo timing changes a few hundred draws). Any run's unknown, to-software or other not 0. An M run with
     MORE classifier misses than O's most (the memo cannot add a miss: it answers only from an entry the key
     path filled).
  2. THE MEMO ENGAGED: every M run's memo totals answer at least 99 % of its lookups (the host stream of
     DOOM 3's five passes, tests/native/harness/icd_nvmemo_real.c, answers all but 11 of 96,268).
  3. THE PICTURES: per frame, the pixels where m differs from BOTH o and o2, less those where o and o2
     differ (C36's computation, ../c36/c36sum.py section 4): 0 px wanted. A frame missing, not 640x480, or
     black (max luma < 16), or o vs o2 differing in more than 1,000 px (no verdict at that frame) is a note.
  4. SPEED (fps = the log's frames / seconds; 4 O and 4 M runs, ABBA): gain = mean M / mean O - 1.
DECISION (always printed):
  PASS    iff RESULT is VALID, there is no ANSWER NOTE, gain >= +1.5 % and every M run is above O's median;
  NO-GO   iff RESULT is VALID and gain < +1.0 % (the memo's ~3 % of the profile does not reach the frame
          rate: keep RETROGL_NV10MEMO off; the next lever is the clip path, README.md "The question");
  else    NOT PASSED, the reasons printed (between +1 % and +1.5 %, an M run under O's median, or a note).
  The expectation, a MODEL and not a measurement: +2 to +3 % (S6's d_prof: fxnvClassify 2.3 % +
  fxnvm_mark_read 0.7 % of the samples, about 1.8 us a classify over 4.33 M; the memo's compare ~0.2-0.4 us).
Reported, never judged: the warm-up's and m_prof's fps; m_prof's fxnvClassify and fxnvm_mark_read shares
against S6's prof_d.txt (2.28 % and 0.69 %).
"""
import csv
import json
import re
import shutil
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
EV = HERE.parent.parent
WANT_ICD, WANT_TAG, WANT_GLIDE = "3dd4688d4a49ec6c8cd3cdf43d1fac71", "0.1.111-nv10memo", "d2c099dc"
TIMED = "OM"
MEMO = {"O": "0", "W": "0", "M": "1", "Q": "1"}
FRAMES = [300, 900, 1500, 1800, 2100]
SHOT_TAGS = {"o": "O", "m": "M", "o2": "O"}
DEMO_FRAMES = 2148
SAME_TOL = 0.1          # %, around O's own range
HITS_MIN = 0.99
NOISE_PX = 1000
PASS_GAIN, NOGO_GAIN = 1.5, 1.0
LOG = "doom3-retrogl_640x480_32_cfg5.log"
S6_PROF = {"_fxnvClassify": 2.28, "_fxnvm_mark_read": 0.69}   # S6 prof_d.txt (d_prof, 0.1.108-int ratio), % of samples


# ----------------------------------------------------------------------------------------- parse
def ints(m):
    return [int(x) for x in m.groups()] if m else None


TOT_RES = {
    "draws": r"- (\d+) draw\(s\) under combiners",
    "kinds": r"falloff (\d+), bump_l (\d+), spec (\d+), amb (\d+), color (\d+) \(modulate (\d+), inverse (\d+), "
             r"ignore (\d+)\), unknown (\d+);",
    "fate": r"drawn with source alpha 0 (\d+), dropped (\d+), feedback/select (\d+), to software (\d+) \(must be 0\), "
            r"other (\d+) \(must be 0\), unclassified (\d+);",
    "classifier": r"classifier: (\d+) lookup\(s\), (\d+) miss\(es\);",
}
MEMO_TOT_RE = (r"nv10 memo totals: RETROGL_NV10MEMO=(\d+) - (\d+) of the classifier's (\d+) lookup\(s\) answered "
               r"by the program memo \(no key built\), (\d+) memo\(s\) made, (\d+) found stale")
MEMO_RE = r"^nv10 memo: RETROGL_NV10MEMO=(\d+)( \[unknown value: 0 applies\])? \(fxnvmatch\.h\) - "
RATIO_RE = r"Not drawn: culled calls (\d+), culled runs (\d+), P5 runs skipped (\d+) "
P4_RE = r"nv10 p4: drawn (\d+) "


def parse_totals(line):
    out = {}
    for key, rx in TOT_RES.items():
        v = ints(re.search(rx, line))
        if v is None:
            return None
        out[key] = v
    t = {"draws": out["draws"][0]}
    t.update(zip(("falloff", "bump_l", "spec", "amb", "color", "modulate", "inverse", "ignore", "unknown"),
                 out["kinds"]))
    t.update(zip(("alpha0", "dropped", "feedback", "to_software", "other", "unclassified"), out["fate"]))
    t.update(zip(("lookups", "misses"), out["classifier"]))
    return t


def icd_log(text):
    """what the ICD log says: nv10 mode lines, memo lines, the totals (each with its memo totals, p4 and ratio)"""
    lines = (text or "").splitlines()
    r = {"mode_lines": [], "memo_lines": [], "totals": [], "ratio_mode_lines": 0}
    cur = None
    for ln in lines:
        if ln.startswith("nv10: mode "):
            r["mode_lines"].append(ln)
        elif ln.startswith("nv10: ratio mode"):
            r["ratio_mode_lines"] += 1
        elif ln.startswith("nv10 memo: "):
            m = re.match(MEMO_RE, ln)
            r["memo_lines"].append((m.group(1), bool(m.group(2))) if m else ("?", False))
        elif ln.startswith("nv10 totals:"):
            cur = parse_totals(ln) or {"unparsed": ln[:160]}
            r["totals"].append(cur)
        elif ln.startswith("nv10 memo totals:") and cur is not None:
            v = ints(re.search(MEMO_TOT_RE, ln))
            cur["memo"] = dict(zip(("on", "hits", "lookups", "made", "stale"), v)) if v else {"unparsed": 1}
        elif ln.startswith("nv10 p4:") and cur is not None:
            v = ints(re.search(P4_RE, ln))
            if v:
                cur["p4_drawn"] = v[0]
        elif ln.startswith("nv10 ratio:") and cur is not None:
            v = ints(re.search(RATIO_RE, ln))
            if v:
                cur["culled_calls"], cur["p5_skipped"] = v[0], v[2]
    modes = set()
    for ln in r["mode_lines"]:
        m = re.match(r"nv10: mode (\S+?)[,\s]", ln)
        modes.add(m.group(1) if m else "?")
    r["modes"] = sorted(modes)
    r["advertised"] = bool(r["mode_lines"]) and all("ADVERTISED" in ln for ln in r["mode_lines"])
    good = [t for t in r["totals"] if "draws" in t]
    r["best"] = max(good, key=lambda t: t["draws"]) if good else None
    return r


def d3_log(text):
    t = text or ""
    r = {}
    m = None
    for m in re.finditer(r"(\d+)\s+frames rendered in\s+([\d.]+)\s+seconds\s*=\s*([\d.]+)\s*fps", t):
        pass
    r["frames"], r["seconds"] = (int(m.group(1)), float(m.group(2))) if m else (None, None)
    r["fps"] = r["frames"] / r["seconds"] if m and r["seconds"] else None
    v = re.findall(r"GL_VERSION:\s*(.+)", t)
    tag = re.search(r"\[voodoo-cleanroom ([^\]]+)\]", v[-1]) if v else None
    r["tag"] = tag.group(1) if tag else None
    found = re.findall(r"(\.\.\.using |X\.\.)GL_NV_register_combiners", t)
    r["combiners"] = None if not found else ("found" if found[-1] == "...using " else "not found")
    r["active"] = re.findall(r"(\w+) path ENABLED \(ACTIVE\)", t)
    rs = re.findall(r"using (\w+) renderSystem", t)
    r["render_system"] = rs[-1] if rs else None
    r["mode"] = (re.findall(r"MODE:\s*-?\d+,\s*(\d+\s*x\s*\d+)", t) or [None])[-1]
    return r


def env_tag(engine):
    m = re.search(r"\[env ([^\]]*)\]", engine or "")
    return dict(kv.split("=", 1) for kv in (m.group(1).split() if m else []) if "=" in kv)


# ----------------------------------------------------------------------------------------- load
def load(E):
    pieces = [ln.split() for ln in (E / "pieces_memo.txt").read_text().splitlines() if ln.strip()]
    cells = []
    for name, arm in pieces:
        d = E / "round_memo" / name / name
        c = {"name": name, "arm": arm, "row": None, "d3": None, "icd": None}
        if (d / "results.csv").is_file():
            rows = list(csv.DictReader((d / "results.csv").open(newline="")))
            c["row"] = rows[-1] if rows else None
        if (d / LOG).is_file():
            c["d3"] = d3_log((d / LOG).read_text(encoding="latin-1"))
        il = E / f"icdlog_{name}.log"
        if il.is_file():
            c["icd"] = icd_log(il.read_text(encoding="latin-1"))
        cells.append(c)
    return cells


def stats(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None
    return {"n": len(xs), "mean": statistics.fmean(xs), "min": min(xs), "max": max(xs),
            "median": statistics.median(xs), "runs": xs}


def memo_line_problem(icd, arm):
    """None when every "nv10 memo:" line is exactly the arm's, else what is wrong"""
    if not icd["memo_lines"]:
        return "no 'nv10 memo:' line (the ICD did not read RETROGL_NV10MEMO: not this build?)"
    want = MEMO[arm]
    bad = [f"RETROGL_NV10MEMO={v}{' [unknown value]' if unk else ''}" for v, unk in icd["memo_lines"]
           if v != want or unk]
    if bad:
        return f"'nv10 memo:' line(s) say {sorted(set(bad))} - arm {arm} is RETROGL_NV10MEMO={want}"
    return None


# ----------------------------------------------------------------------------------------- judge
def judge_cells(cells, problems, notes, out):
    out.append("CELLS - DOOM 3 timedemo demo1 usecache, 640x480x32, cfg 5 (4 chips, no AA), vsync off, "
               "RETROGL_NV10=ratio, 0.1.111-nv10memo as the system ICD over system32's glide3x")
    out.append(f"  {'cell':8s} {'arm':3s} {'fps':>7s} {'frames':>6s} {'secs':>6s} {'status':7s}  build / mode / "
               f"memo line / lookups / memo hits")
    ok = {}
    for c in cells:
        row, d3, icd, arm, name = c["row"], c["d3"], c["icd"], c["arm"], c["name"]
        must = problems if arm in TIMED + "W" else notes      # Q: the profiled run - its loss is a note
        bad0 = len(must)
        if not row or not d3:
            must.append(f"{name} (arm {arm}): no result row or no DOOM 3 log - the piece did not run or did not finish")
            out.append(f"  {name:8s} {arm:3s} (missing)")
            continue
        best = icd["best"] if icd else None
        mt = (best or {}).get("memo") or {}
        out.append(f"  {name:8s} {arm:3s} {d3['fps'] or 0:7.3f} {d3['frames'] or 0:6d} {d3['seconds'] or 0:6.1f} "
                   f"{row.get('status', ''):7s}  {d3['tag']} / {','.join(icd['modes']) if icd else 'NO ICD LOG'} / "
                   f"{','.join(sorted({v for v, _ in icd['memo_lines']})) if icd else '-'} / "
                   f"{best['lookups'] if best else '-'} / {mt.get('hits', '-')}")
        if row.get("status") != "ok":
            must.append(f"{name}: status {row.get('status')!r} ({(row.get('notes') or '')[:120]})")
        if row.get("icd_md5", "") != WANT_ICD or d3["tag"] != WANT_TAG:
            must.append(f"{name}: drawn by ICD {row.get('icd_md5', '')[:8] or '?'} {d3['tag']}, not {WANT_ICD[:8]} {WANT_TAG}")
        if not row.get("glide3x_md5", "").startswith(WANT_GLIDE):
            must.append(f"{name}: over glide3x {row.get('glide3x_md5', '')[:8]}, not {WANT_GLIDE}")
        if (row.get("res"), row.get("colordepth"), row.get("aa_cfg"), row.get("chips")) != ("640x480", "32", "5", "4") \
                or (d3["mode"] or "").replace(" ", "") != "640x480":
            must.append(f"{name}: {row.get('res')}x{row.get('colordepth')} cfg {row.get('aa_cfg')} "
                        f"{row.get('chips')} chip(s) - not 640x480x32, cfg 5, 4 chips")
        if d3["frames"] != DEMO_FRAMES:
            must.append(f"{name}: demo1 ran {d3['frames']} frames, not {DEMO_FRAMES}")
        if d3["fps"] and row.get("avg_fps") and abs(float(row["avg_fps"]) - d3["fps"]) > 0.06:
            must.append(f"{name}: the row's {row['avg_fps']} fps is not the log's {d3['fps']:.3f}")
        env = env_tag(row.get("engine"))
        if env.get("RETROGL_NV10") != "ratio" or env.get("RETROGL_NV10MEMO") != MEMO[arm]:
            must.append(f"{name} (arm {arm}): the row's [env] tag says RETROGL_NV10={env.get('RETROGL_NV10')!r} "
                        f"RETROGL_NV10MEMO={env.get('RETROGL_NV10MEMO')!r}, not ratio and {MEMO[arm]}")
        if (d3["combiners"], d3["active"][-1:] or [None], d3["render_system"]) != ("found", ["NV10"], "NV10"):
            must.append(f"{name} (arm {arm}): DOOM 3 says combiners {d3['combiners']}, ACTIVE {d3['active']}, "
                        f"renderSystem {d3['render_system']} - must be found, NV10, NV10")
        if icd is None:
            must.append(f"{name}: no ICD log (icdlog_{name}.log)")
        else:
            if icd["modes"] != ["ratio"] or not icd["advertised"] or not icd["ratio_mode_lines"]:
                must.append(f"{name} (arm {arm}): the ICD logs mode {icd['modes']}, advertised {icd['advertised']}, "
                            f"{icd['ratio_mode_lines']} ratio-mode line(s) - must be ratio, advertised")
            why = memo_line_problem(icd, arm)
            if why:
                must.append(f"{name} (arm {arm}): {why}")
            forced = "FORCE-killed" in (row.get("notes") or "")
            if not best:
                must.append(f"{name} (arm {arm}): no 'nv10 totals:' line" + (" - the close was FORCED" if forced else ""))
            elif not mt or "unparsed" in mt:
                must.append(f"{name} (arm {arm}): no 'nv10 memo totals:' line after its totals"
                            + (" - the close was FORCED" if forced else ""))
            elif arm in "OW" and (mt["on"] != 0 or mt["hits"] or mt["made"] or mt["stale"]):
                must.append(f"{name} (arm {arm}): the memo worked with the switch off: on {mt['on']}, {mt['hits']} "
                            f"hit(s), {mt['made']} made, {mt['stale']} stale")
            elif arm in "MQ" and mt["on"] != 1:
                must.append(f"{name} (arm {arm}): the memo totals say RETROGL_NV10MEMO={mt['on']}")
        if len(must) == bad0 and arm in TIMED:
            ok[name] = c
    return ok


def judge_same(cells, ok, notes, out):
    out.append("SAME WORK (the best 'nv10 totals:' line of each timed run; M's mean against O's range +- "
               f"{SAME_TOL} %)")
    keys = ("draws", "spec", "color", "lookups", "p4_drawn", "culled_calls", "p5_skipped")
    per = {a: [c["icd"]["best"] for c in cells if c["arm"] == a and c["name"] in ok] for a in TIMED}
    if not per["O"] or not per["M"]:
        notes.append("no O or no M run whole: the work cannot be compared")
        return
    for k in keys:
        o = [t.get(k) for t in per["O"]]
        m = [t.get(k) for t in per["M"]]
        if None in o or None in m:
            notes.append(f"same work: {k} not in every run's log")
            continue
        lo, hi = min(o) * (1 - SAME_TOL / 100), max(o) * (1 + SAME_TOL / 100)
        mm = statistics.fmean(m)
        same = lo <= mm <= hi
        out.append(f"  {k:13s} O {o}  M {m}  M mean {mm:.0f} {'within' if same else 'OUTSIDE'} [{lo:.0f}, {hi:.0f}]")
        if not same:
            notes.append(f"same work: M's mean {k} {mm:.0f} is outside O's range [{min(o)}, {max(o)}] +- {SAME_TOL} %")
    for c in cells:
        if c["name"] not in ok:
            continue
        t = c["icd"]["best"]
        for k in ("unknown", "to_software", "other"):
            if t.get(k):
                notes.append(f"{c['name']} ({c['arm']}): {k} {t[k]}, must be 0")
    omax = max(t["misses"] for t in per["O"])
    out.append(f"  misses        O {[t['misses'] for t in per['O']]}  M {[t['misses'] for t in per['M']]}")
    for c in cells:
        if c["name"] in ok and c["arm"] == "M" and c["icd"]["best"]["misses"] > omax:
            notes.append(f"{c['name']} (M): {c['icd']['best']['misses']} classifier misses, more than O's most "
                         f"({omax}) - the memo cannot add a miss")


def judge_memo(cells, ok, notes, out):
    out.append(f"THE MEMO (M runs: hits / lookups; at least {HITS_MIN:.0%} wanted; O runs: 0 by the problems above)")
    for c in cells:
        if c["name"] not in ok or c["arm"] != "M":
            continue
        t = c["icd"]["best"]
        mt = t["memo"]
        share = mt["hits"] / t["lookups"] if t["lookups"] else 0.0
        out.append(f"  {c['name']}: {mt['hits']} of {t['lookups']} lookups ({share:.4%}), {mt['made']} made, "
                   f"{mt['stale']} stale")
        if share < HITS_MIN:
            notes.append(f"{c['name']} (M): the memo answered {share:.2%} of the lookups, under {HITS_MIN:.0%}")


def judge_shot_runs(E, problems, out):
    out.append("PICTURE RUNS")
    for tag, arm in SHOT_TAGS.items():
        q, il = E / "shots" / f"{tag}_qconsole.log", E / "shots" / f"{tag}_retrogl.log"
        if not q.is_file() or not il.is_file():
            problems.append(f"shots {tag} (arm {arm}): no game log or no ICD log - the picture run did not finish")
            out.append(f"  shots {tag}: (missing)")
            continue
        d3 = d3_log(q.read_text(encoding="latin-1"))
        icd = icd_log(il.read_text(encoding="latin-1"))
        best = icd["best"]
        out.append(f"  shots {tag} (arm {arm}): {d3['tag']} / {','.join(icd['modes'])} / memo "
                   f"{','.join(sorted({v for v, _ in icd['memo_lines']})) or '-'} / {','.join(d3['active']) or '-'} / "
                   f"{d3['render_system']}" + (f"; {best['draws']} draw(s) under combiners" if best else ""))
        if d3["tag"] != WANT_TAG:
            problems.append(f"shots {tag} (arm {arm}): drawn by {d3['tag']}, not {WANT_TAG}")
        if (d3["combiners"], d3["active"][-1:] or [None], d3["render_system"]) != ("found", ["NV10"], "NV10"):
            problems.append(f"shots {tag} (arm {arm}): DOOM 3 says combiners {d3['combiners']}, ACTIVE {d3['active']}, "
                            f"renderSystem {d3['render_system']}")
        why = memo_line_problem(icd, arm)
        if why:
            problems.append(f"shots {tag} (arm {arm}): {why}")
        if icd["modes"] != ["ratio"] or not best or best["draws"] == 0:
            problems.append(f"shots {tag} (arm {arm}): mode {icd['modes']}, "
                            f"{best['draws'] if best else 0} draw(s) under combiners")


def judge_pictures(E, notes, out):
    from PIL import Image
    import numpy as np
    S = E / "shots"
    out.append(f"PICTURES (m-specific = m differs from BOTH o and o2, less o vs o2; 0 px wanted; no verdict "
               f"beyond {NOISE_PX} px of o-o2 noise)")
    out.append(f"  {'frame':>5s} {'o!=o2':>7s} {'m!=o':>7s} {'m!=o2':>7s} {'m-specific':>10s}")
    ld = lambda p: np.asarray(Image.open(p).convert("RGB"))
    verdicts = 0
    for k, fr in enumerate(FRAMES):
        paths = {t: S / f"{t}_640x480_{k}.png" for t in SHOT_TAGS}
        miss = [p.name for p in paths.values() if not p.is_file()]
        if miss:
            notes.append(f"frame {fr}: {', '.join(miss)} missing - no verdict")
            out.append(f"  {fr:5d}  (missing: {', '.join(miss)})")
            continue
        im = {t: ld(p) for t, p in paths.items()}
        if any(x.shape != (480, 640, 3) for x in im.values()):
            notes.append(f"frame {fr}: " + ", ".join(f"{t} {x.shape[1]}x{x.shape[0]}" for t, x in im.items())
                         + " - not 640x480")
            continue
        for t, x in im.items():
            luma = x[..., 0] * 0.299 + x[..., 1] * 0.587 + x[..., 2] * 0.114
            if luma.max() < 16:
                notes.append(f"frame {fr}: {t} is black (max luma {luma.max():.0f})")
        diff = lambda a, b: (im[a] != im[b]).any(axis=2)
        oo, mo, mo2 = diff("o", "o2"), diff("m", "o"), diff("m", "o2")
        spec = int((mo & mo2 & ~oo).sum())
        out.append(f"  {fr:5d} {int(oo.sum()):7d} {int(mo.sum()):7d} {int(mo2.sum()):7d} {spec:10d}")
        if oo.sum() > NOISE_PX:
            notes.append(f"frame {fr}: o and o2 differ in {int(oo.sum())} px (over {NOISE_PX}) - no verdict at this frame")
        elif spec:
            notes.append(f"frame {fr}: {spec} px m-specific - the memo changed the picture")
        else:
            verdicts += 1
    out.append(f"  {verdicts} of {len(FRAMES)} frames: 0 px m-specific with a verdict")


def judge_speed(cells, ok, out):
    st = {a: stats([c["d3"]["fps"] for c in cells if c["arm"] == a and c["name"] in ok]) for a in TIMED}
    out.append("SPEED (fps = the log's frames / seconds)")
    for a in TIMED:
        s = st[a]
        out.append(f"  {a}  " + (" ".join(f"{x:.3f}" for x in s["runs"]) + f"   mean {s['mean']:.3f}  median "
                                 f"{s['median']:.3f}  spread {(s['max'] - s['min']) / s['mean'] * 100:.2f} %"
                                 if s else "(no runs)"))
    for c in cells:
        if c["arm"] in "WQ" and c["d3"] and c["d3"]["fps"]:
            out.append(f"  {c['name']} ({'warm-up' if c['arm'] == 'W' else 'RETROGL_PROF'}): {c['d3']['fps']:.3f} fps"
                       " - not a result")
    if not st["O"] or not st["M"]:
        return None, False, st
    gain = (st["M"]["mean"] / st["O"]["mean"] - 1) * 100
    above = all(x > st["O"]["median"] for x in st["M"]["runs"])
    out.append(f"  M vs O: {st['M']['mean'] - st['O']['mean']:+.3f} fps ({gain:+.2f} %); every M run above O's median "
               f"({st['O']['median']:.3f}): {'yes' if above else 'NO'}; S6's D (this mode, 0.1.108-int): 8.418")
    return gain, above, st


def judge_rest(E, problems, notes, out):
    prof = E / "prof_m.txt"
    if prof.is_file():
        txt = prof.read_text(errors="replace")
        parts = []
        for fn, s6 in S6_PROF.items():
            m = re.search(r"^\s*([\d.]+) %\s+(\d+)\s+retroicd\.dll!" + re.escape(fn) + r"\s*$", txt, re.M)
            parts.append(f"{fn[1:]} {m.group(1) + ' %' if m else 'not in the list'} (S6 d_prof {s6} %)")
        out.append("PROFILE (m_prof, RETROGL_PROF, reported): " + "; ".join(parts))
    else:
        out.append("PROFILE (m_prof): " + ("not resolved" if (E / "prof" / "m_prof.txt").is_file() else "none"))
    kb, ka = (E / "kmd_before.txt"), (E / "kmd_after.txt")
    if kb.is_file() and ka.is_file():
        b, a = kb.read_text(), ka.read_text()
        if b != a or "KMD STATE: read" not in b:
            problems.append("the kernel pair changed during the step (or was not read): kmd_before.txt != kmd_after.txt")
            out.append("KERNEL PAIR: CHANGED during the step")
        else:
            out.append("KERNEL PAIR: the same before and after")
    else:
        out.append("KERNEL PAIR: not read both before and after - not compared")
        if kb.is_file() or ka.is_file():
            notes.append("the kernel pair (kmd_state.py) was not read both before and after the step")
    for f in ("box_state_after.txt", "local_glides_after.txt", "d3cfg_after.txt"):
        p = E / f
        if p.is_file():
            last = [ln for ln in p.read_text(errors="replace").splitlines() if ln.strip()]
            for ln in last[-2:] if f == "d3cfg_after.txt" else last[-1:]:
                out.append(f"{f}: {ln[:140]}")


def report(E):
    problems, notes, out = [], [], [f"memosum.py - the NV10 program-memo step on .124, ICD {WANT_TAG} ({E})"]
    cells = load(E)
    ok = judge_cells(cells, problems, notes, out)
    judge_same(cells, ok, notes, out)
    judge_memo(cells, ok, notes, out)
    judge_shot_runs(E, problems, out)
    judge_pictures(E, notes, out)
    gain, above, _ = judge_speed(cells, ok, out)
    judge_rest(E, problems, notes, out)
    out.append(f"PROBLEMS ({len(problems)}) - the data is not whole or not right:")
    out += [f"  !!! {p}" for p in problems] or ["  none"]
    out.append(f"ANSWER NOTES ({len(notes)}):")
    out += [f"  >>> {n}" for n in notes] or ["  none"]
    if problems:
        out.append(f"RESULT: INVALID - {len(problems)} problem(s): no answer stands")
        dec = "DECISION: none - the data is INVALID"
    else:
        out.append("RESULT: VALID")
        if gain is None:
            dec = "DECISION: NOT PASSED - no speed (no whole O or M run)"
        elif not notes and gain >= PASS_GAIN and above:
            dec = (f"DECISION: PASS - M {gain:+.2f} % over O (>= +{PASS_GAIN} %), every M run above O's median, the "
                   f"same work, the memo engaged, every frame 0 px m-specific")
        elif gain < NOGO_GAIN:
            dec = (f"DECISION: NO-GO - M {gain:+.2f} % over O (under +{NOGO_GAIN} %): the classifier's share does not "
                   f"reach the frame rate - keep RETROGL_NV10MEMO off")
        else:
            why = []
            if gain < PASS_GAIN:
                why.append(f"gain {gain:+.2f} % is under +{PASS_GAIN} %")
            if not above:
                why.append("an M run is not above O's median")
            if notes:
                why.append(f"{len(notes)} answer note(s)")
            dec = f"DECISION: NOT PASSED - {'; '.join(why)} (M {gain:+.2f} % over O)"
    out.append(dec)
    return out, problems, notes


# ----------------------------------------------------------------------------------------- selftest
S6 = EV / "perf_1225" / "icd0108s6"
KMD = ["C:\\WINDOWS\\system32\\vcrdd.dll: " + "1" * 32 + " 123456 B",
       "C:\\WINDOWS\\system32\\drivers\\vcrmp.sys: " + "2" * 32 + " 65432 B"]


def add_memo(icd, on, hits_share=None, unknown=False):
    """S6's real ratio ICD log with this build's two memo lines, as fxnvdraw.c writes them"""
    out = []
    for ln in icd.splitlines():
        out.append(ln)
        if ln.startswith("nv10: mode "):
            out.append(f"nv10 memo: RETROGL_NV10MEMO={on}{' [unknown value: 0 applies]' if unknown else ''} "
                       "(fxnvmatch.h) - " + ("a draw whose combiner program ..." if on else "every classify ..."))
        elif ln.startswith("nv10 totals:"):
            m = re.search(r"classifier: (\d+) lookup", ln)
            look = int(m.group(1)) if m else 0
            hits = (max(look - 11, 0) if hits_share is None else int(look * hits_share)) if on else 0
            out.append(f"nv10 memo totals: RETROGL_NV10MEMO={on} - {hits} of the classifier's {look} lookup(s) "
                       f"answered by the program memo (no key built), {11 if on and look else 0} memo(s) made, "
                       f"0 found stale (their cache entry rewritten since)")
    return "\n".join(out) + "\n"


def synth(work, gain=2.5, faults=()):
    """a step folder from S6's real arm D data on .124 (0.1.108-int, RETROGL_NV10=ratio): its d1-d3 rows, game
    logs and ICD logs re-tagged to this build and given the memo lines, its D pictures as o, m and o2"""
    E = Path(work)
    if E.exists():
        shutil.rmtree(E)
    (E / "shots").mkdir(parents=True)
    sys.path.insert(0, str(HERE))
    import mkcells_memo as mk
    (E / "pieces_memo.txt").write_text(mk.pieces_text())
    src = {n: S6 / "round_s6" / n / n for n in ("d1", "d2", "d3")}
    icds = {n: (S6 / f"icdlog_{n}.log").read_text(encoding="latin-1") for n in src}
    retag = lambda t: t.replace("[voodoo-cleanroom 0.1.108-int]", f"[voodoo-cleanroom {WANT_TAG}]")
    base_s = 255.0
    k = 0
    for name, arm in mk.ORDER:
        s6 = ("d1", "d2", "d3")[k % 3]
        k += 1
        d3 = retag((src[s6] / LOG).read_text(encoding="latin-1"))
        s = base_s + (k % 3 - 1) * 0.3
        if arm in "MQ":
            s = s / (1 + gain / 100)
        if arm == "Q":
            s *= 1.02
        if "d3_arb" in faults and name == "o4":
            d3 = d3.replace("NV10 path ENABLED (ACTIVE)", "NV10 path ENABLED").replace("ARB path ENABLED\n",
                                                                                       "ARB path ENABLED (ACTIVE)\n")
        d3 = re.sub(r"2148 frames rendered in [\d.]+ seconds = [\d.]+ fps",
                    f"2148 frames rendered in {s:.1f} seconds = {2148 / round(s, 1):.1f} fps", d3)
        d = E / "round_memo" / name / name
        d.mkdir(parents=True)
        (d / LOG).write_text(d3, encoding="latin-1")
        row = dict(list(csv.DictReader((src[s6] / "results.csv").open(newline="")))[0])
        env = "RETROGL_NV10=ratio RETROGL_NV10MEMO=" + MEMO[arm]
        row.update({"avg_fps": f"{2148 / round(s, 1):.1f}", "seconds": f"{s:.1f}", "icd_md5": WANT_ICD,
                    "api": f"opengl-cleanroom-{WANT_TAG}",
                    "engine": re.sub(r"\[env [^\]]*\]", f"[env FX_GLIDE_SWAPINTERVAL=0 {env}]",
                                     row["engine"]).replace("0.1.108-int", WANT_TAG)})
        if "wrong_icd" in faults and name == "o1":
            row["icd_md5"] = "2a627af581df26de0f240320f9d9705a"
        if "env_tag" in faults and name == "m1":
            row["engine"] = row["engine"].replace("RETROGL_NV10MEMO=1", "RETROGL_NV10MEMO=0")
        with (d / "results.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(row))
            w.writeheader()
            w.writerow(row)
        il = add_memo(icds[s6], int(MEMO[arm]),
                      hits_share=0.5 if ("low_hits" in faults and name == "m3") else None,
                      unknown="memo_unknown" in faults and name == "m4")
        if "memo_wrong" in faults and name == "m2":
            il = add_memo(icds[s6], 0)
        if "o_hits" in faults and name == "o3":
            il = il.replace("nv10 memo totals: RETROGL_NV10MEMO=0 - 0 of", "nv10 memo totals: RETROGL_NV10MEMO=0 - 5 of")
        if "no_memo_totals" in faults and name == "o1":
            il = "\n".join(x for x in il.splitlines() if not x.startswith("nv10 memo totals:")) + "\n"
        if "m_draws" in faults and name == "m3":
            il = re.sub(r"- (\d+) draw\(s\) under combiners",
                        lambda mm: f"- {int(int(mm.group(1)) * 1.02)} draw(s) under combiners", il)
        if "m_misses" in faults and name == "m3":
            il = il.replace("lookup(s), 4 miss(es);", "lookup(s), 9 miss(es);")
        (E / f"icdlog_{name}.log").write_text(il, encoding="latin-1")
    from PIL import Image
    for tag, arm in SHOT_TAGS.items():
        for i in range(5):
            dst = E / "shots" / f"{tag}_640x480_{i}.png"
            if "m_missing" in faults and tag == "m" and i == 4:
                continue
            shutil.copy(S6 / "shots" / f"d_640x480_{i}.png", dst)
            if "m_pixels" in faults and tag == "m" and i == 2:
                im = Image.open(dst).convert("RGB")
                px = im.load()
                for x in range(100, 110):
                    for y in range(200, 205):
                        r_, g_, b_ = px[x, y]
                        px[x, y] = ((r_ + 9) % 256, g_, b_)
                im.save(dst)
            if "o2_noise" in faults and tag == "o2" and i == 3:
                im = Image.open(dst).convert("RGB")
                px = im.load()
                for x in range(0, 640, 2):
                    for y in range(0, 8):
                        r_, g_, b_ = px[x, y]
                        px[x, y] = (r_, (g_ + 5) % 256, b_)
                im.save(dst)
        q = retag((S6 / "shots" / "d_qconsole.log").read_text(encoding="latin-1"))
        il = add_memo((S6 / "shots" / "d_retrogl.log").read_text(encoding="latin-1"), int(MEMO[arm]))
        if "shot_m_memo0" in faults and tag == "m":
            il = add_memo((S6 / "shots" / "d_retrogl.log").read_text(encoding="latin-1"), 0)
        (E / "shots" / f"{tag}_qconsole.log").write_text(q, encoding="latin-1")
        (E / "shots" / f"{tag}_retrogl.log").write_text(il, encoding="latin-1")
        (E / "shots" / f"{tag}_run.json").write_text(json.dumps({"exit": 0, "closed": "WM_CLOSE, gone in 9 s"}))
    (E / "kmd_before.txt").write_text("\n".join(KMD + ["KMD STATE: read"]) + "\n")
    after = list(KMD)
    if "kmd_changed" in faults:
        after[1] = after[1].replace("2" * 32, "3" * 32)
    (E / "kmd_after.txt").write_text("\n".join(after + ["KMD STATE: read"]) + "\n")
    return E


def selftest(work):
    work = Path(work)
    bad = []
    faults = ()
    try:
        good, gp, gn = report(synth(work / "pass", gain=2.5))
        if gp or gn or not good[-1].startswith("DECISION: PASS"):
            bad.append(f"pass set: {len(gp)} problem(s), {len(gn)} note(s), {good[-1]}: {(gp + gn)[:3]}")
        txt = "\n".join(good)
        for need in ("RESULT: VALID", "5 of 5 frames: 0 px m-specific with a verdict", "M vs O: +",
                     "KERNEL PAIR: the same before and after", f"shots m (arm M): {WANT_TAG} / ratio / memo 1 / NV10",
                     f"shots o2 (arm O): {WANT_TAG} / ratio / memo 0 / NV10"):
            if need not in txt:
                bad.append(f"pass set: the report lacks {need!r}")
        nogo, np_, nn = report(synth(work / "nogo", gain=0.3))
        if np_ or nn or not nogo[-1].startswith("DECISION: NO-GO"):
            bad.append(f"no-go set: {len(np_)} problem(s), {len(nn)} note(s), {nogo[-1]}")
        mid, mp, mn = report(synth(work / "mid", gain=1.2))
        if mp or mn or not mid[-1].startswith("DECISION: NOT PASSED - gain +1.") or "under +1.5 %" not in mid[-1]:
            bad.append(f"between set: {len(mp)} problem(s), {len(mn)} note(s), {mid[-1]}")
        faults = ("wrong_icd", "env_tag", "memo_wrong", "memo_unknown", "o_hits", "no_memo_totals", "d3_arb",
                  "shot_m_memo0", "kmd_changed", "low_hits", "m_draws", "m_misses", "m_pixels", "o2_noise",
                  "m_missing")
        fo, fp, fn = report(synth(work / "faults", gain=2.5, faults=faults))
        want_p = ["o1: drawn by ICD 2a627af5", "m1 (arm M): the row's [env] tag says",
                  "m2 (arm M): 'nv10 memo:' line(s) say ['RETROGL_NV10MEMO=0']",
                  "m4 (arm M): 'nv10 memo:' line(s) say ['RETROGL_NV10MEMO=1 [unknown value]']",
                  "m2 (arm M): the memo totals say RETROGL_NV10MEMO=0",
                  "o3 (arm O): the memo worked with the switch off", "o1 (arm O): no 'nv10 memo totals:' line",
                  "o4 (arm O): DOOM 3 says combiners found, ACTIVE ['ARB']",
                  "shots m (arm M): 'nv10 memo:' line(s) say ['RETROGL_NV10MEMO=0']",
                  "the kernel pair changed during the step"]
        want_n = ["m3 (M): the memo answered 50.00% of the lookups", "same work: M's mean draws",
                  "m3 (M): 9 classifier misses, more than O's most (4)", "frame 1500: 50 px m-specific",
                  "frame 1800: o and o2 differ in 2560 px", "frame 2100: m_640x480_4.png missing"]
        for w in want_p:
            if not any(p.startswith(w) for p in fp):
                bad.append(f"faults set: no problem starting {w!r}")
        for w in want_n:
            if not any(n.startswith(w) for n in fn):
                bad.append(f"faults set: no note starting {w!r}")
        if len(fp) != len(want_p) or len(fn) != len(want_n):
            bad.append(f"faults set: {len(fp)} problem(s) of {len(want_p)} and {len(fn)} note(s) of {len(want_n)}: "
                       f"{fp + fn}")
        if not fo[-2].startswith("RESULT: INVALID") or not fo[-1].startswith("DECISION: none"):
            bad.append(f"faults set: {fo[-2:]}")
        print("\n".join(good))
        print("--- the no-go set: " + nogo[-1])
        print("--- the between set: " + mid[-1])
        print("--- the planted faults:")
        print("\n".join(ln for ln in fo if ln.startswith(("  !!! ", "  >>> ", "RESULT", "DECISION"))))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    for x in bad:
        print(f"!!! {x}")
    print(f"SELFTEST {'ok' if not bad else 'FAILED'} ({len(bad)} problem(s); a pass, a no-go and a between set, "
          f"and {len(faults)} planted faults)")
    return 1 if bad else 0


def main(argv):
    if argv[:1] == ["--selftest"]:
        work = argv[argv.index("--work") + 1] if "--work" in argv else HERE / "dryrun" / "memosum_selftest"
        return selftest(work)
    E = Path(argv[0]) if argv else HERE
    out, problems, _ = report(E)
    print("\n".join(out))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
