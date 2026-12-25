#!/usr/bin/env python3
r"""cmp_s6.py - the answer of the S6 step for DOOM 3's NV10 back end on .124 (clean-room lane, ICD
0.1.108-int 2a627af5, 2026-12-25; perf_1223/icdnv10s6a/cmp_s6a.py with arms D and E and the ratio
mode's own checks): fps per run and per arm, A against B, C, D and E against A, the ICD's nv10 lines, the
pictures of A, C and D against each other and against the llvmpipe reference, and the fbshots.

    python3 cmp_s6.py [<step folder>]          (default: this file's folder) -> stdout; sheets/ in the folder
    python3 cmp_s6.py --selftest [--work <dir>] synthetic sets made from real logs and frames (below)

What it reads (run_step.sh writes all of it): pieces_s6.txt (cell and arm, in run order);
round_s6/<cell>/round.json and round_s6/<cell>/<cell>/{results.csv, doom3-retrogl_640x480_32_cfg5.log}
(v56k_aa_round + v56k_bench); icdlog_<cell>.log (C:\retrogl.log after the piece);
shots/{a,c,d}_640x480_<k>.png (k = 0..4 = demo1 frames 300, 900, 1500, 1800, 2100),
shots/{a,c,d}_{qconsole,retrogl}.log, shots/{c,d}_fbshot.json; prof/{c,d}_prof.txt; box_state_after.txt,
local_glides_after.txt, d3cfg_after.txt, kmd_before.txt and kmd_after.txt. The reference frames are
perf_1217/d3ref/ref/ref_640x480_<i>.png (llvmpipe ARB2, frame (i+1)*100).

The arms (design section 7; mkcells_s6.py): A RETROGL_NV10 unset, r_renderer arb; B flat, arb; C flat,
nv10; D ratio, nv10; E ratio, nv10, r_skipSpecular 1. W = A's knobs (warm-up), P = C and Q = D under
RETROGL_PROF; their fps are not results.

Two lists decide.
PROBLEMS - the data is not whole or not right, so no answer stands (RESULT: INVALID, exit 1): a timed
cell missing or not "ok"; its row not on 0.1.108-int (icd_md5 2a627af581df26de0f240320f9d9705a, build
0.1.108-int), not over glide d2c099dc, not 640x480x32 at cfg 5 on 4 chips; demo1 not 2148 frames; the
row's fps not the log's; the cell not on its arm - A must log "nv10: mode 0" (not advertised, no entry
point installed) and draw ARB with the combiners "not found", B "mode flat ... ADVERTISED" and ARB ACTIVE
with the combiners found, C "mode flat ... ADVERTISED" and NV10 ACTIVE ("using NV10 renderSystem"), D and
E "mode ratio ... ADVERTISED" with the ratio mode's own line ("nv10: ratio mode - ...") and NV10 ACTIVE;
an ICD log missing; a B, C, D or E close FORCED (the ICD writes its totals as the context closes, so a
forced close loses them); a picture run (shots/{a,c,d}_qconsole.log and _retrogl.log) not on this build or
not on its arm, or C's or D's with no draw under combiners; the kernel pair (kmd_state.py) not the same
after the step as before it.
ANSWER NOTES - the data is whole and the answer is "not passed" (RESULT: VALID, exit 0):
  * A != B: |mean B - mean A| above the noise, the larger of the two arms' own spreads (max - min of
    three runs, from the log's frames / seconds) with a floor of 0.5 %; or B drew anything under
    combiners; or B's DOT3 draw count outside A's own run-to-run range by more than 0.1 %;
  * C's, D's and E's counters (the "nv10 totals:" line with the most draws - a process prints one per
    context it destroys, and its counters are cumulative): no draws, unknown not 0, any unknown program,
    soft (either count) not 0, to software or other not 0, a P4 setup outside TMU0; C and D also spec 0
    or P4 drawn 0; C: P4 drawn != spec (the flat mode draws every specular call); D and E: no
    "nv10 ratio:" line, P4 drawn + culled calls != spec, colour - P5 runs skipped != p3/p5 drawn, ratio
    setups with the textures on the wrong TMUs not 0 (the relations of perf_1224/icd0108/README.md 4d);
  * a picture of A, C or D missing, not 640x480, or black (max luma < 16), or a picture run that did
    not finish (no game log);
  * an fbshot taken and not clean (not ok, tc_clut_applied not true, tc_clut_kind not identity/ramp).
Read, never decided here: the sheets (sheets/s6_<frame>.png: A | C | D / reference | |C - A| x4 | |D - A|
x4) - "C and D draw, with no black draws, seams or specks" is a call for eyes; the numbers beside each
frame only say where to look. The costs - C, D and E against A, D against C, E against D - are reported
as measured: NV10 ships opt-in. E is reported, never judged: whether retail DOOM 3 1.3's NV10 back end
honours r_skipSpecular is not known here [I]; its spec count, against D's, says what it did.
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
REF = EV / "perf_1217" / "d3ref" / "ref"
WANT_ICD, WANT_TAG, WANT_GLIDE = "2a627af581df26de0f240320f9d9705a", "0.1.108-int", "d2c099dc"
TIMED = "ABCDE"
NV = "CDE"                 # the arms on the NV10 back end
RATIO = "DEQ"              # the cells in the ratio mode
FRAMES = [300, 900, 1500, 1800, 2100]
DEMO_FRAMES = 2148
NOISE_FLOOR = 0.5          # %
DOT3_TOL = 0.1             # %, around A's own range
LOG = "doom3-retrogl_640x480_32_cfg5.log"


# ----------------------------------------------------------------------------------------- parse
def ints(m):
    return [int(x) for x in m.groups()] if m else None


TOT_RES = {
    "draws": r"- (\d+) draw\(s\) under combiners",
    "kinds": r"falloff (\d+), bump_l (\d+), spec (\d+), amb (\d+), color (\d+) \(modulate (\d+), inverse (\d+), "
             r"ignore (\d+)\), unknown (\d+);",
    "why": r"why: s2 (\d+), form (\d+), unit0 (\d+), unit1 (\d+), soft (\d+);",
    "fate": r"drawn with source alpha 0 (\d+), dropped (\d+), feedback/select (\d+), to software (\d+) \(must be 0\), "
            r"other (\d+) \(must be 0\), unclassified (\d+);",
    "classifier": r"classifier: (\d+) lookup\(s\), (\d+) miss\(es\); soft (\d+) \(draws with a software-fallback bit "
                  r"under combiners, converted, never taken; (\d+) of those dropped; (\d+) conversion\(s\)\)",
}
PROG_RE = r"nv10 programs: drawn p1 (\d+), a (\d+), a unpaletted (\d+), p3/p5 (\d+), p2 (\d+), p2 per vertex (\d+);"
RATIO_RE = (r"Not drawn: culled calls (\d+), culled runs (\d+), P5 runs skipped (\d+) .*?ratio setups with the "
            r"textures on the wrong TMUs (\d+) \(must be 0\)")
P4_RE = (r"nv10 p4: drawn (\d+) .*?texture setups (\d+); lobe tables made (\d+); lobe downloads into TMU0 (\d+) "
         r".*?setups that left it outside TMU0 (\d+) \(must be 0\); render starts (\d+), .*?render starts with no "
         r"TMU0 scale (\d+)")


def parse_totals(line):
    """the numbers of one "nv10 totals:" line, or None where a part does not parse"""
    out = {}
    for key, rx in TOT_RES.items():
        v = ints(re.search(rx, line))
        if v is None:
            return None
        out[key] = v
    m = re.search(r"unknown programs \(first 8\): ([^;]*);", line)
    out["unknown_programs"] = m.group(1).strip() if m else None
    t = {"draws": out["draws"][0]}
    t.update(zip(("falloff", "bump_l", "spec", "amb", "color", "modulate", "inverse", "ignore", "unknown"),
                 out["kinds"]))
    t.update(zip(("s2", "form", "unit0", "unit1", "why_soft"), out["why"]))
    t.update(zip(("alpha0", "dropped", "feedback", "to_software", "other", "unclassified"), out["fate"]))
    t.update(zip(("lookups", "misses", "soft", "soft_dropped", "conversions"), out["classifier"]))
    t["unknown_programs"] = out["unknown_programs"]
    return t


def icd_log(text):
    """what the ICD log says about NV10, per process and as a whole"""
    lines = (text or "").splitlines()
    r = {"processes": sum("DllMain PROCESS_ATTACH" in ln for ln in lines), "mode_lines": [],
         "totals": [], "dot3": None, "ratio_mode_lines": 0}
    cur = None
    for ln in lines:
        if ln.startswith("nv10: mode "):
            r["mode_lines"].append(ln)
        elif ln.startswith("nv10: ratio mode"):
            r["ratio_mode_lines"] += 1
        elif ln.startswith("nv10 ratio:") and cur is not None:
            v = ints(re.search(RATIO_RE, ln))
            cur["ratio"] = dict(zip(("culled_calls", "culled_runs", "p5_skipped", "wrong_tmus"), v)) if v else {"unparsed": 1}
        elif ln.startswith("nv10 totals:"):
            cur = parse_totals(ln) or {"unparsed": ln[:160]}
            r["totals"].append(cur)
        elif ln.startswith("nv10 programs:") and cur is not None:
            v = ints(re.search(PROG_RE, ln))
            if v:
                cur["programs"] = dict(zip(("p1", "a", "a_unpaletted", "p3p5", "p2", "p2_vertex"), v))
        elif ln.startswith("nv10 p4:") and cur is not None:
            v = ints(re.search(P4_RE, ln))
            if v:
                cur["p4"] = dict(zip(("drawn", "setups", "tables", "downloads", "outside_tmu0", "starts",
                                      "no_scale"), v))
        elif ln.startswith("doom3 totals: DOT3 draws"):
            v = ints(re.search(r"DOT3 draws (\d+) with (\d+) palette download", ln))
            if v:
                r["dot3"] = v
    modes = set()
    for ln in r["mode_lines"]:
        m = re.match(r"nv10: mode (\S+?)[,\s]", ln)
        modes.add(m.group(1) if m else "?")
    r["modes"] = sorted(modes)
    r["advertised"] = bool(r["mode_lines"]) and all("ADVERTISED" in ln for ln in r["mode_lines"])
    r["not_installed"] = bool(r["mode_lines"]) and all("none of its entry points installed" in ln
                                                       for ln in r["mode_lines"])
    good = [t for t in r["totals"] if "draws" in t]
    r["best"] = max(good, key=lambda t: t["draws"]) if good else None
    return r


def d3_log(text):
    """the renderer DOOM 3 says it used, and the timedemo's numbers"""
    t = text or ""
    r = {}
    m = None
    for m in re.finditer(r"(\d+)\s+frames rendered in\s+([\d.]+)\s+seconds\s*=\s*([\d.]+)\s*fps", t):
        pass
    r["frames"], r["seconds"], r["fps_line"] = (int(m.group(1)), float(m.group(2)), float(m.group(3))) if m else (None,) * 3
    r["fps"] = r["frames"] / r["seconds"] if m and r["seconds"] else None
    v = re.findall(r"GL_VERSION:\s*(.+)", t)
    tag = re.search(r"\[voodoo-cleanroom ([^\]]+)\]", v[-1]) if v else None
    r["tag"] = tag.group(1) if tag else None
    found = re.findall(r"(\.\.\.using |X\.\.)GL_NV_register_combiners", t)
    r["combiners"] = None if not found else ("found" if found[-1] == "...using " else "not found")
    r["active"] = re.findall(r"(\w+) path ENABLED \(ACTIVE\)", t)
    rs = re.findall(r"using (\w+) renderSystem", t)
    r["render_system"] = rs[-1] if rs else None
    nv = re.findall(r"NV10 path (ENABLED \(ACTIVE\)|ENABLED|disabled)", t)
    r["nv10_path"] = nv[-1] if nv else None
    r["mode"] = (re.findall(r"MODE:\s*-?\d+,\s*(\d+\s*x\s*\d+)", t) or [None])[-1]
    return r


def arm_wants(arm):
    """(ICD modes, advertised, DOOM 3 combiners, ACTIVE path, renderSystem) of a cell of that arm"""
    if arm in "AW":
        return (["0"], False, "not found", "ARB", "ARB")
    if arm == "B":
        return (["flat"], True, "found", "ARB", "ARB")
    if arm in RATIO:
        return (["ratio"], True, "found", "NV10", "NV10")
    return (["flat"], True, "found", "NV10", "NV10")


# ----------------------------------------------------------------------------------------- load
def load(E):
    pieces = [ln.split() for ln in (E / "pieces_s6.txt").read_text().splitlines() if ln.strip()]
    cells = []
    for name, arm in pieces:
        d = E / "round_s6" / name / name
        c = {"name": name, "arm": arm, "row": None, "d3": None, "icd": None, "round": None}
        if (d / "results.csv").is_file():
            rows = list(csv.DictReader((d / "results.csv").open(newline="")))
            c["row"] = rows[-1] if rows else None
        if (d / LOG).is_file():
            c["d3"] = d3_log((d / LOG).read_text(encoding="latin-1"))
        rj = E / "round_s6" / name / "round.json"
        if rj.is_file():
            c["round"] = json.loads(rj.read_text())
        il = E / f"icdlog_{name}.log"
        if il.is_file():
            c["icd"] = icd_log(il.read_text(encoding="latin-1"))
        cells.append(c)
    return cells


def stats(xs):
    xs = [x for x in xs if x is not None]
    if not xs:
        return None
    mean = statistics.fmean(xs)
    return {"n": len(xs), "mean": mean, "min": min(xs), "max": max(xs), "spread": max(xs) - min(xs),
            "spread_pct": (max(xs) - min(xs)) / mean * 100 if mean else 0.0}


# ----------------------------------------------------------------------------------------- judge
def judge_cells(cells, problems, notes, out):
    out.append("CELLS - DOOM 3 timedemo demo1 usecache, 640x480x32, cfg 5 (4 chips, no AA), vsync off, "
               "0.1.108-int as the system ICD over system32's glide3x")
    out.append(f"  {'cell':8s} {'arm':3s} {'fps':>7s} {'frames':>6s} {'secs':>6s} {'row':>5s} {'status':7s} "
               f"{'mem':>4s}  ICD build / nv10 mode / combiners / ACTIVE / renderSystem")
    for c in cells:
        row, d3, icd, arm, name = c["row"], c["d3"], c["icd"], c["arm"], c["name"]
        timed = arm in TIMED
        must = problems if arm in TIMED + "W" else notes     # P, Q: the profiled runs - their loss is a note
        if not row or not d3:
            must.append(f"{name} (arm {arm}): no result row or no DOOM 3 log - the piece did not run or did not finish")
            out.append(f"  {name:8s} {arm:3s} (missing)")
            continue
        fps = d3["fps"]
        out.append(f"  {name:8s} {arm:3s} {fps if fps else 0:7.3f} {d3['frames'] or 0:6d} {d3['seconds'] or 0:6.1f} "
                   f"{row.get('avg_fps', ''):>5s} {row.get('status', ''):7s} {row.get('mem_avail_mb', ''):>4s}  "
                   f"{d3['tag']} / {','.join(icd['modes']) if icd else 'NO ICD LOG'} / {d3['combiners']} / "
                   f"{','.join(d3['active']) or '-'} / {d3['render_system']}")
        if row.get("status") != "ok":
            must.append(f"{name}: status {row.get('status')!r} ({row.get('notes', '')[:120]})")
        if row.get("icd_md5", "") != WANT_ICD or d3["tag"] != WANT_TAG:
            must.append(f"{name}: drawn by ICD {row.get('icd_md5', '') or '?'} {d3['tag']}, not {WANT_ICD} {WANT_TAG}")
        if not row.get("glide3x_md5", "").startswith(WANT_GLIDE):
            must.append(f"{name}: over glide3x {row.get('glide3x_md5', '')[:8]}, not {WANT_GLIDE}")
        if (row.get("res"), row.get("colordepth"), row.get("aa_cfg"), row.get("chips")) != ("640x480", "32", "5", "4") \
                or (d3["mode"] or "").replace(" ", "") != "640x480":
            must.append(f"{name}: {row.get('res')}x{row.get('colordepth')} cfg {row.get('aa_cfg')} "
                        f"{row.get('chips')} chip(s), mode {d3['mode']} - not 640x480x32, cfg 5, 4 chips")
        if d3["frames"] != DEMO_FRAMES:
            must.append(f"{name}: demo1 ran {d3['frames']} frames, not {DEMO_FRAMES}")
        if fps and row.get("avg_fps") and abs(float(row["avg_fps"]) - fps) > 0.06:
            must.append(f"{name}: the row's {row['avg_fps']} fps is not the log's {fps:.3f}")
        forced = "FORCE-killed" in (row.get("notes") or "")
        modes, adv, comb, active, rs = arm_wants(arm)
        if icd is None:
            must.append(f"{name}: no ICD log (icdlog_{name}.log)")
        else:
            if icd["modes"] != modes or icd["advertised"] != adv or (not adv and not icd["not_installed"]):
                must.append(f"{name} (arm {arm}): the ICD logs mode {icd['modes']}, advertised {icd['advertised']} - "
                            f"arm {arm} is mode {modes[0]}, {'advertised' if adv else 'not advertised, no entry point installed'}")
            if not adv and icd["totals"]:
                must.append(f"{name} (arm {arm}): an 'nv10 totals:' line with the switch unset")
            if (arm in RATIO) != bool(icd["ratio_mode_lines"]):
                must.append(f"{name} (arm {arm}): {icd['ratio_mode_lines']} 'nv10: ratio mode' line(s) - arm {arm} "
                            + ("is the ratio mode: the ICD must say so" if arm in RATIO else "is not the ratio mode"))
            if adv and not icd["best"]:
                why = "the close was FORCED (the ICD writes its totals as the context closes)" if forced else "none in the log"
                (must if arm in "BCDEPQ" else notes).append(f"{name} (arm {arm}): no 'nv10 totals:' line - {why}")
        if (d3["combiners"], d3["active"][-1:] or [None], d3["render_system"]) != (comb, [active], rs):
            must.append(f"{name} (arm {arm}): DOOM 3 says combiners {d3['combiners']}, ACTIVE {d3['active']}, "
                        f"renderSystem {d3['render_system']} - arm {arm} must be {comb}, {active}, {rs}")
        if forced and timed:
            out.append(f"    {name}: the close was FORCED ({row['notes'][:100]})")
    return {a: stats([c["d3"]["fps"] for c in cells if c["arm"] == a and c["d3"]]) for a in TIMED}


def judge_fps(st, cells, notes, out):
    out.append("ARMS (fps from the log: frames / seconds; spread = max - min)")
    for a in TIMED:
        s = st[a]
        runs = " ".join(f"{c['d3']['fps']:.3f}" for c in cells if c["arm"] == a and c["d3"] and c["d3"]["fps"])
        out.append(f"  {a}  {runs:26s}" + (f" mean {s['mean']:.3f}  spread {s['spread']:.3f} ({s['spread_pct']:.2f} %)"
                                           if s else " (no runs)"))
    for c in cells:
        if c["arm"] in "WPQ" and c["d3"] and c["d3"]["fps"]:
            out.append(f"  {c['name']} ({'warm-up' if c['arm'] == 'W' else 'RETROGL_PROF'}): {c['d3']['fps']:.3f} fps - not a result")
    a, b_ = st["A"], st["B"]
    if a and b_:
        d = (b_["mean"] - a["mean"]) / a["mean"] * 100
        noise = max(a["spread_pct"], b_["spread_pct"], NOISE_FLOOR)
        same = abs(d) <= noise
        out.append(f"A vs B: B - A = {b_['mean'] - a['mean']:+.3f} fps ({d:+.2f} %), noise {noise:.2f} % "
                   f"(the larger arm spread, at least {NOISE_FLOOR} %): " + ("A = B within noise" if same else "A != B"))
        if not same:
            notes.append(f"A != B: B is {abs(d):.2f} % {'slower' if d < 0 else 'faster'} than A, beyond the noise "
                         f"({noise:.2f} %) - the switch alone changes the ARB path's speed")
        if a["n"] < 3 or b_["n"] < 3:
            notes.append(f"A vs B on {a['n']} and {b_['n']} run(s), not 3 and 3")
    for x, y, what in (("C", "A", "NV10 flat's cost as measured (design section 6.3 estimated 9.2-10.2 fps "
                                 "against ARB's 12.1)"),
                       ("D", "A", "NV10 ratio's cost as measured"),
                       ("D", "C", "the ratio mode against the flat one"),
                       ("E", "D", "what r_skipSpecular 1 saves in the ratio mode (reported, not judged)")):
        sx, sy = st[x], st[y]
        if sx and sy:
            d = (sx["mean"] - sy["mean"]) / sy["mean"] * 100
            out.append(f"{x} vs {y}: {x} - {y} = {sx['mean'] - sy['mean']:+.3f} fps ({d:+.2f} %); {x} spread "
                       f"{sx['spread_pct']:.2f} % - {what}")


def judge_icd(cells, notes, out):
    out.append("ICD LOGS (the 'nv10 totals:' line with the most draws; a process writes one per context it closes)")
    dot3 = {a: [c["icd"]["dot3"][0] for c in cells if c["arm"] == a and c["icd"] and c["icd"]["dot3"]] for a in TIMED}
    for c in cells:
        icd, arm, name = c["icd"], c["arm"], c["name"]
        if not icd:
            continue
        t = icd["best"]
        d3 = f"; DOT3 draws {icd['dot3'][0]} with {icd['dot3'][1]} palette download(s)" if icd["dot3"] else ""
        if not t:
            out.append(f"  {name} ({arm}): mode {','.join(icd['modes'])}, {len(icd['totals'])} totals line(s){d3}")
            continue
        p4 = t.get("p4") or {}
        ra = t.get("ratio") or {}
        rtxt = (f"; ratio: culled calls {ra.get('culled_calls')}, P5 runs skipped {ra.get('p5_skipped')}, wrong TMUs "
                f"{ra.get('wrong_tmus')}" if ra else "")
        out.append(f"  {name} ({arm}): mode {','.join(icd['modes'])}, {len(icd['totals'])} totals line(s), the largest: "
                   f"{t['draws']} draw(s) - falloff {t['falloff']}, bump_l {t['bump_l']}, spec {t['spec']}, amb {t['amb']}, "
                   f"color {t['color']}, unknown {t['unknown']} (programs: {t['unknown_programs']}); soft {t['why_soft']}/"
                   f"{t['soft']}; to software {t['to_software']}, other {t['other']}; P4 drawn {p4.get('drawn')}, "
                   f"lobe tables {p4.get('tables')}, downloads {p4.get('downloads')}, outside TMU0 {p4.get('outside_tmu0')}{rtxt}{d3}")
        if arm == "B" and t["draws"] != 0:
            notes.append(f"{name} (B): {t['draws']} draw(s) under combiners with r_renderer arb - B must draw none")
        if arm in "CDEPQ":
            bad = []
            if t["draws"] == 0:
                bad.append("no draw under combiners")
            if t["spec"] == 0 and arm != "E":
                bad.append("spec 0")
            for k in ("unknown", "why_soft", "soft", "to_software", "other"):
                if t[k]:
                    bad.append(f"{k.replace('why_soft', 'why soft').replace('_', ' ')} {t[k]}")
            if t["unknown_programs"] not in ("none", None):
                bad.append(f"unknown programs: {t['unknown_programs'][:80]}")
            if not p4:
                bad.append("no 'nv10 p4:' line")
            else:
                if p4["drawn"] == 0 and arm != "E":
                    bad.append("P4 drawn 0")
                if arm in "CP" and p4["drawn"] != t["spec"]:
                    bad.append(f"P4 drawn {p4['drawn']} != spec {t['spec']}")
                if p4["outside_tmu0"]:
                    bad.append(f"{p4['outside_tmu0']} P4 setup(s) outside TMU0")
            if arm in RATIO:
                prog = t.get("programs") or {}
                if not ra or "unparsed" in ra:
                    bad.append("no 'nv10 ratio:' line" if not ra else "an 'nv10 ratio:' line that does not parse")
                else:
                    if p4 and p4["drawn"] + ra["culled_calls"] != t["spec"]:
                        bad.append(f"P4 drawn {p4['drawn']} + culled calls {ra['culled_calls']} != spec {t['spec']}")
                    if prog and t["color"] - ra["p5_skipped"] != prog["p3p5"]:
                        bad.append(f"colour {t['color']} - P5 runs skipped {ra['p5_skipped']} != p3/p5 drawn {prog['p3p5']}")
                    if ra["wrong_tmus"]:
                        bad.append(f"{ra['wrong_tmus']} ratio setup(s) with the textures on the wrong TMUs")
            if bad:
                notes.append(f"{name} ({arm}): " + "; ".join(bad))
    if dot3["A"] and dot3["B"]:
        lo, hi = min(dot3["A"]), max(dot3["A"])
        tol = max(lo, 1) * DOT3_TOL / 100
        off = [x for x in dot3["B"] if x < lo - tol or x > hi + tol]
        out.append(f"  DOT3 draws: A {dot3['A']}, B {dot3['B']}, C {dot3['C']}, D {dot3['D']}, E {dot3['E']} "
                   f"(B against A's range +- {DOT3_TOL} %)")
        if off:
            notes.append(f"B's DOT3 draw count {off} is outside A's range {lo}..{hi} (+- {DOT3_TOL} %): B does not draw what A draws")
    spec = {a: [c["icd"]["best"]["spec"] for c in cells if c["arm"] == a and c["icd"] and c["icd"]["best"]] for a in "DE"}
    if spec["D"] or spec["E"]:
        out.append(f"  spec draws under combiners: D {spec['D']}, E {spec['E']} - E's against D's says what "
                   f"r_skipSpecular 1 did on the NV10 back end (reported, not judged)")


def judge_shot_runs(E, problems, notes, out):
    """each picture run drew as its arm: DOOM 3's own log (build, combiners, ACTIVE path, renderSystem) and
    the ICD log d3shots_s6.py fetched after the close (the nv10 mode; C's and D's draws under combiners)"""
    S = E / "shots"
    out.append("PICTURE RUNS (d3shots_s6.py: timedemo demo1 with +wait/+screenshot; their fps are not results)")
    for tag, arm in (("a", "A"), ("c", "C"), ("d", "D")):
        q, il, rj = S / f"{tag}_qconsole.log", S / f"{tag}_retrogl.log", S / f"{tag}_run.json"
        run = json.loads(rj.read_text()) if rj.is_file() else {}
        if not q.is_file():
            notes.append(f"shots {tag} (arm {arm}): no {q.name} - the picture run did not finish")
            out.append(f"  shots {tag} (arm {arm}): (no game log)")
            continue
        d3 = d3_log(q.read_text(encoding="latin-1"))
        icd = icd_log(il.read_text(encoding="latin-1")) if il.is_file() and il.stat().st_size else None
        modes, adv, comb, active, rs = arm_wants(arm)
        best = icd["best"] if icd else None
        out.append(f"  shots {tag} (arm {arm}): {d3['tag']} / {','.join(icd['modes']) if icd else 'NO ICD LOG'} / "
                   f"{d3['combiners']} / {','.join(d3['active']) or '-'} / {d3['render_system']}"
                   + (f"; {best['draws']} draw(s) under combiners, unknown {best['unknown']}, soft {best['soft']}"
                      if best else "") + (f"; exit {run.get('exit')}, {run.get('closed')}" if run else "; no run.json"))
        if d3["tag"] != WANT_TAG:
            problems.append(f"shots {tag} (arm {arm}): drawn by {d3['tag']}, not {WANT_TAG}")
        if (d3["combiners"], d3["active"][-1:] or [None], d3["render_system"]) != (comb, [active], rs):
            problems.append(f"shots {tag} (arm {arm}): DOOM 3 says combiners {d3['combiners']}, ACTIVE {d3['active']}, "
                            f"renderSystem {d3['render_system']} - arm {arm} must be {comb}, {active}, {rs}")
        if icd is None:
            problems.append(f"shots {tag} (arm {arm}): no ICD log ({il.name}) - the run's drawing build cannot be told")
        elif icd["modes"] != modes or icd["advertised"] != adv:
            problems.append(f"shots {tag} (arm {arm}): the ICD logs mode {icd['modes']}, advertised {icd['advertised']}")
        elif (arm in RATIO) != bool(icd["ratio_mode_lines"]):
            problems.append(f"shots {tag} (arm {arm}): {icd['ratio_mode_lines']} 'nv10: ratio mode' line(s)")
        elif arm in "CD" and (not best or best["draws"] == 0):
            problems.append(f"shots {tag} (arm {arm}): no draw under combiners in the picture run")


def judge_pictures(E, notes, out, sheets=True):
    from PIL import Image
    import numpy as np
    S = E / "shots"
    out.append("PICTURES (DOOM 3's own screenshots; ref = perf_1217/d3ref llvmpipe ARB2 - a different specular curve)")
    out.append(f"  {'frame':>5s} {'|A-ref|':>8s} {'|C-ref|':>8s} {'|D-ref|':>8s} {'lit A':>6s} {'lit C':>6s} {'lit D':>6s} "
               f"{'|C-A|':>6s} {'|D-A|':>6s} {'A lit,C blk':>11s} {'A lit,D blk':>11s} {'specks C':>8s} {'specks D':>8s}")
    ld = lambda p: np.asarray(Image.open(p).convert("RGB"), dtype=np.float32)
    luma = lambda a: a[..., 0] * 0.299 + a[..., 1] * 0.587 + a[..., 2] * 0.114
    made = []

    def specks(x, a):
        d = np.abs(x - a).max(axis=2)
        pad = np.pad(d, 1, mode="edge")
        neigh = np.max([pad[1 + dy:1 + dy + d.shape[0], 1 + dx:1 + dx + d.shape[1]]
                        for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy, dx) != (0, 0)], axis=0)
        return int(((d > 48) & (neigh < 8)).sum())

    for k, fr in enumerate(FRAMES):
        paths = {t: S / f"{t}_640x480_{k}.png" for t in "acd"}
        pr = REF / f"ref_640x480_{fr // 100 - 1}.png"
        miss = [p.name for p in paths.values() if not p.is_file()]
        if miss:
            notes.append(f"frame {fr}: {', '.join(miss)} missing")
            out.append(f"  {fr:5d}  (missing: {', '.join(miss)})")
            continue
        im = {t: ld(p) for t, p in paths.items()}
        if any(x.shape != (480, 640, 3) for x in im.values()):
            notes.append(f"frame {fr}: " + ", ".join(f"{t.upper()} {x.shape[1]}x{x.shape[0]}" for t, x in im.items())
                         + " - not 640x480")
            continue
        a, c, d_ = im["a"], im["c"], im["d"]
        for t, x in im.items():
            if luma(x).max() < 16:
                notes.append(f"frame {fr}: {t.upper()} is black (max luma {luma(x).max():.0f})")
        la = luma(a)
        r = ld(pr) if pr.is_file() else None
        if r is not None:
            lit = luma(r) >= 32
            lr = max(luma(r)[lit].sum(), 1)
            ref_txt = (f"{np.abs(a - r).mean():8.2f} {np.abs(c - r).mean():8.2f} {np.abs(d_ - r).mean():8.2f} "
                       f"{luma(a)[lit].sum() / lr:6.3f} {luma(c)[lit].sum() / lr:6.3f} {luma(d_)[lit].sum() / lr:6.3f}")
        else:
            ref_txt = f"{'(no ref)':>8s} {'':8s} {'':8s} {'':6s} {'':6s} {'':6s}"
        dark_c = float(((la >= 32) & (luma(c) < 8)).mean() * 100)
        dark_d = float(((la >= 32) & (luma(d_) < 8)).mean() * 100)
        out.append(f"  {fr:5d} {ref_txt} {np.abs(c - a).mean():6.2f} {np.abs(d_ - a).mean():6.2f} {dark_c:10.3f}% "
                   f"{dark_d:10.3f}% {specks(c, a):8d} {specks(d_, a):8d}")
        if sheets:
            made.append(sheet(E, fr, a, c, d_, r))
    if made:
        out.append(f"  sheets: {E / 'sheets'} ({len(made)}: A | C | D / reference | |C - A| x4 | |D - A| x4) - READ "
                   f"THEM: no black draws, seams or specks is a call for eyes")


def sheet(E, fr, a, c, d_, r):
    from PIL import Image, ImageDraw
    import numpy as np
    OUT = E / "sheets"
    OUT.mkdir(exist_ok=True)
    W, H = 640, 480
    im = Image.new("RGB", (3 * W + 20, 2 * H + 40), (255, 255, 255))
    dr = ImageDraw.Draw(im)
    tiles = [("A: RETROGL_NV10 unset, r_renderer arb", a), ("C: RETROGL_NV10=flat, r_renderer nv10", c),
             ("D: RETROGL_NV10=ratio, r_renderer nv10", d_),
             ("llvmpipe reference (ARB2)", r if r is not None else np.zeros_like(a)),
             ("|C - A| x4", np.clip(np.abs(c - a) * 4, 0, 255)), ("|D - A| x4", np.clip(np.abs(d_ - a) * 4, 0, 255))]
    for j, (n, t) in enumerate(tiles):
        x, y = (j % 3) * (W + 10), (j // 3) * (H + 20)
        im.paste(Image.fromarray(t.astype(np.uint8)), (x, y + 18))
        dr.text((x + 4, y + 3), f"{n} - demo1 frame {fr}", fill=(0, 0, 0))
    p = OUT / f"s6_{fr}.png"
    im.save(p, optimize=True)
    return p


def kmd_lines(p):
    """the per-file lines of a kmd_state.py read ("<path>: <md5> <size> B"), or None when not read"""
    if not p.is_file():
        return None
    txt = p.read_text(errors="replace")
    if "KMD STATE: read" not in txt:
        return None
    return [ln for ln in txt.splitlines() if re.match(r"^[A-Za-z]:\\.*: [0-9a-f]{32} \d+ B$", ln.strip())]


def judge_rest(E, problems, notes, out):
    for tag in "cd":
        fb = E / "shots" / f"{tag}_fbshot.json"
        arm = tag.upper()
        if fb.is_file():
            j = json.loads(fb.read_text())
            if j.get("skipped"):
                out.append(f"FBSHOT ({arm}, during play): skipped - {j['skipped']}")
            else:
                s = j.get("fbshot") or {}
                v = j.get("verdict", "")
                out.append(f"FBSHOT ({arm}, during play): {v}; gate {s.get('gate')}, sli_chips {s.get('sli_chips')}, "
                           f"cfgAALfbCtrl {s.get('cfgAALfbCtrl')}, PNG {j.get('png')} - a moving demo reads in bands: "
                           f"judge colours within one")
                if not str(v).startswith("ok"):
                    notes.append(f"the {arm} fbshot is not clean: {v}")
                if not j.get("png"):
                    notes.append(f"the {arm} fbshot gave no picture")
        else:
            out.append(f"FBSHOT ({arm}, during play): not taken (no shots/{tag}_fbshot.json)")
    for tag in "cd":
        prof = E / "prof" / f"{tag}_prof.txt"
        if prof.is_file():
            head = prof.read_text(errors="replace").splitlines()[:1]
            out.append(f"PROFILE ({tag}_prof, RETROGL_PROF): {prof.stat().st_size} B, {head[0][:100] if head else ''}; "
                       f"resolved: {f'prof_{tag}.txt' if (E / f'prof_{tag}.txt').is_file() else 'NOT resolved'}")
        else:
            out.append(f"PROFILE ({tag}_prof, RETROGL_PROF): none")
    kb, ka = kmd_lines(E / "kmd_before.txt"), kmd_lines(E / "kmd_after.txt")
    if kb is None or ka is None:
        out.append("KERNEL PAIR: " + ("not read before the step" if kb is None else "not read after the step")
                   + " - not compared")
        if (E / "kmd_before.txt").is_file() or (E / "kmd_after.txt").is_file():
            notes.append("the kernel pair (kmd_state.py) was not read both before and after the step")
    elif kb != ka or not kb:
        problems.append(f"the kernel pair changed during the step (or none read): before {kb}, after {ka}")
        out.append("KERNEL PAIR: CHANGED during the step")
    else:
        out.append("KERNEL PAIR: the same before and after - " + "; ".join(kb))
    for f in ("box_state_after.txt", "local_glides_after.txt", "d3cfg_after.txt"):
        p = E / f
        if p.is_file():
            last = [ln for ln in p.read_text(errors="replace").splitlines() if ln.strip()]
            for ln in (last[-2:] if f == "d3cfg_after.txt" else last[-1:]):
                out.append(f"{f}: {ln[:140]}")


def report(E, sheets=True):
    problems, notes, out = [], [], [f"cmp_s6.py - S6 for DOOM 3's NV10 back end on .124, ICD {WANT_TAG} ({E})"]
    cells = load(E)
    st = judge_cells(cells, problems, notes, out)
    judge_fps(st, cells, notes, out)
    judge_icd(cells, notes, out)
    judge_shot_runs(E, problems, notes, out)
    judge_pictures(E, notes, out, sheets)
    judge_rest(E, problems, notes, out)
    out.append(f"PROBLEMS ({len(problems)}) - the data is not whole or not right:")
    out += [f"  !!! {p}" for p in problems] or ["  none"]
    out.append(f"ANSWER NOTES ({len(notes)}) - not passed:")
    out += [f"  >>> {n}" for n in notes] or ["  none"]
    if problems:
        out.append(f"RESULT: INVALID - {len(problems)} problem(s): no answer stands")
    elif notes:
        out.append(f"RESULT: VALID - NOT PASSED ({len(notes)} answer note(s))")
    else:
        out.append("RESULT: VALID - PASSED on the numbers (A = B; C's, D's and E's counters clean; every frame "
                   "there); the pictures still need eyes (sheets/), and the costs are as measured")
    return out, problems, notes


# ----------------------------------------------------------------------------------------- selftest
SRC = {"d3": EV / "perf_1223/icd0106/round_d3_a1/d3_a1/d3_a1",
       "icd_a": EV / "perf_1223/icd0106/icdlog_d3_a1.log",
       "icd_c": EV / "perf_1223/icdnv10s4/logs/d3_review/run43_retrogl.log",
       "icd_d": EV / "perf_1224/icd0108/logs/d3/run1_retrogl.log",
       "shots": EV / "perf_1219/lsplit/shots",
       "fb": EV / "perf_1220/d3_clut/d3menu_0100/run.json"}
MODE0 = ("nv10: mode 0, scope DOOM3.exe (in RETROGL_EMULATE's scope) - GL_NV_register_combiners not advertised, "
         "none of its entry points installed (0.1.105) (fxnv10.h)")
KMD = ["C:\\WINDOWS\\system32\\vcrdd.dll: " + "1" * 32 + " 123456 B",
       "C:\\WINDOWS\\system32\\drivers\\vcrmp.sys: " + "2" * 32 + " 65432 B"]


def synth(work, faults=()):
    """a step folder from real data: the 0.1.106 gate's DOOM 3 cell (log, row, round) re-tagged per arm, its
    ICD log (A), S4's Wine ICD log for C (4.33 M draws under combiners) and its first, zero-draw process
    block for B, 0.1.108-int's Wine ratio log for D, E and Q (perf_1224/icd0108 4d), the light-split
    gate's .124 frames (ls0 as A, ls1 as C, ls2_0 as D), d3_clut's fbshot record"""
    import random
    E = Path(work)
    if E.exists():
        shutil.rmtree(E)
    (E / "shots").mkdir(parents=True)
    sys.path.insert(0, str(HERE))
    import mkcells_s6 as mk
    (E / "pieces_s6.txt").write_text(mk.pieces_text())
    d3 = (SRC["d3"] / LOG).read_text(encoding="latin-1").replace("[voodoo-cleanroom 0.1.105]", f"[voodoo-cleanroom {WANT_TAG}]")
    row0 = list(csv.DictReader((SRC["d3"] / "results.csv").open(newline="")))[0]
    rnd = json.loads((SRC["d3"].parent / "round.json").read_text())
    icd_a = SRC["icd_a"].read_text(encoding="latin-1").replace("doom3: RETROGL_LIGHTSPLIT", MODE0 + "\ndoom3: RETROGL_LIGHTSPLIT")
    icd_c = SRC["icd_c"].read_text(encoding="latin-1")
    icd_d = SRC["icd_d"].read_text(encoding="latin-1")
    # E: the ratio log with fewer specular draws, kept consistent (spec = P4 drawn + culled calls)
    icd_e = icd_d.replace("spec 799836,", "spec 399836,").replace("nv10 p4: drawn 773359 ", "nv10 p4: drawn 373359 ")
    cl = icd_c.splitlines()
    flat = next(ln for ln in cl if ln.startswith("nv10: mode flat"))
    zero = [ln for ln in cl[:80] if ln.startswith(("nv10 totals:", "nv10 programs:", "nv10 p4:"))][:3]
    icd_b = "\n".join([flat if ln == MODE0 else ln for ln in icd_a.splitlines()]) + "\n"
    icd_b = re.sub(r"(?m)^(cubeface totals:.*)$", lambda m: m.group(1) + "\n" + "\n".join(zero), icd_b)
    rng = random.Random(6)
    secs = {"A": 176.9, "B": 176.8, "C": 213.5, "D": 205.0, "E": 198.0, "W": 177.6, "P": 214.2, "Q": 205.6}
    for name, arm in mk.ORDER:
        s = secs[arm] + (rng.uniform(-0.3, 0.3) if arm in TIMED else 0)
        if "b_slow" in faults and arm == "B":
            s = 184.0 + rng.uniform(-0.2, 0.2)
        text = d3
        if arm in "BCDEPQ":
            text = text.replace("X..GL_NV_register_combiners not found", "...using GL_NV_register_combiners")
        if arm in "CDEPQ" and not ("c_arb" in faults and name == "c2"):
            text = (text.replace("ARB path ENABLED (ACTIVE)", "ARB path ENABLED")
                    .replace("NV10 path disabled", "NV10 path ENABLED (ACTIVE)"))
            i = text.rfind("using ARB renderSystem")
            text = text[:i] + "using NV10 renderSystem" + text[i + len("using ARB renderSystem"):]
        elif arm == "B":
            text = text.replace("NV10 path disabled", "NV10 path ENABLED")
        text = re.sub(r"2148 frames rendered in [\d.]+ seconds = [\d.]+ fps",
                      f"2148 frames rendered in {s:.1f} seconds = {2148 / round(s, 1):.1f} fps", text)
        d = E / "round_s6" / name / name
        d.mkdir(parents=True)
        (d / LOG).write_text(text, encoding="latin-1")
        row = dict(row0)
        row.update({"avg_fps": f"{2148 / round(s, 1):.1f}", "seconds": f"{s:.1f}",
                    "api": f"opengl-cleanroom-{WANT_TAG}", "icd_md5": WANT_ICD})
        if "wrong_icd" in faults and name == "a2":
            row["icd_md5"] = "aa5b20e20f4d8e4e973c2073b158aa31"
        if "prefix_icd" in faults and name == "b2":
            row["icd_md5"] = WANT_ICD[:8] + "0" * 24
        if "c_forced" in faults and name == "c3":
            row["notes"] = "DOOM3.exe was still running 60 s after WM_CLOSE and was FORCE-killed"
        with (d / "results.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(row))
            w.writeheader()
            w.writerow(row)
        rj = dict(rnd)
        rj["cells"] = [{"name": name, "title": "doom3:retrogl", "res": "640x480", "depth": 32,
                        "extra": mk.BASE + mk.KNOBS[arm], "fps": float(row["avg_fps"]), "seconds": s + 120, "bench_rc": 0}]
        (d.parent / "round.json").write_text(json.dumps(rj))
        il = {"A": icd_a, "W": icd_a, "B": icd_b, "C": icd_c, "P": icd_c, "D": icd_d, "Q": icd_d, "E": icd_e}[arm]
        if "c_unknown" in faults and name == "c1":
            il = il.replace("color 1705975 (modulate 0, inverse 0, ignore 1705975), unknown 0;",
                            "color 1705975 (modulate 0, inverse 0, ignore 1705975), unknown 12;")
        if "c_soft" in faults and name == "c1":
            il = il.replace("unit1 0, soft 0;", "unit1 0, soft 3;")
        if "c_tmu0" in faults and name == "c2":
            il = il.replace("outside TMU0 0 (must be 0)", "outside TMU0 2 (must be 0)")
        if "c_forced" in faults and name == "c3":
            il = "\n".join(ln for ln in il.splitlines() if not ln.startswith("nv10 totals:")) + "\n"
        if "d_cull" in faults and name == "d1":
            il = il.replace("Not drawn: culled calls 26477,", "Not drawn: culled calls 26470,")
        if "d_skip" in faults and name == "d2":
            il = il.replace("P5 runs skipped 26559 ", "P5 runs skipped 26500 ")
        if "d_flat" in faults and name == "d3":
            il = icd_c
        if "e_noratio" in faults and name == "e1":
            il = "\n".join(ln for ln in il.splitlines() if not ln.startswith("nv10 ratio:")) + "\n"
        (E / f"icdlog_{name}.log").write_text(il, encoding="latin-1")
    for k, ls in enumerate((0, 2, 4, 5, 6)):
        shutil.copy(SRC["shots"] / f"ls0_640x480_{ls}.png", E / "shots" / f"a_640x480_{k}.png")
        if not ("c_missing" in faults and k == 3):
            shutil.copy(SRC["shots"] / f"ls1_640x480_{ls}.png", E / "shots" / f"c_640x480_{k}.png")
        shutil.copy(SRC["shots"] / f"ls2_0_640x480_{ls}.png", E / "shots" / f"d_640x480_{k}.png")
    if "c_black" in faults:
        from PIL import Image
        Image.new("RGB", (640, 480), (0, 0, 0)).save(E / "shots" / "c_640x480_1.png")
    if "d_black" in faults:
        from PIL import Image
        Image.new("RGB", (640, 480), (0, 0, 0)).save(E / "shots" / "d_640x480_2.png")
    shot_logs = {"a": (None, icd_a), "c": (None, icd_c), "d": (None, icd_d)}
    for name in ("a1", "c1", "d1"):      # the picture runs' game logs: a timed cell's of the same arm
        shot_logs[name[0]] = ((E / "round_s6" / name / name / LOG).read_text(encoding="latin-1"), shot_logs[name[0]][1])
    for tag, (q, il) in shot_logs.items():
        if "shot_c_arb" in faults and tag == "c":
            q = shot_logs["a"][0].replace("X..GL_NV_register_combiners not found", "...using GL_NV_register_combiners")
        if "shot_d_flat" in faults and tag == "d":
            il = icd_c
        (E / "shots" / f"{tag}_qconsole.log").write_text(q, encoding="latin-1")
        (E / "shots" / f"{tag}_retrogl.log").write_text(il, encoding="latin-1")
        (E / "shots" / f"{tag}_run.json").write_text(json.dumps({"exit": 0, "closed": "WM_CLOSE, gone in 9 s"}))
    fb = json.loads(SRC["fb"].read_text())["fbshot_1"]
    for tag in "cd":
        bad = "fb_palette" in faults and tag == "d"
        v = ("ok - tc_clut_applied, kind identity, 4 chip(s), 53 flip(s) during the read" if not bad
             else "!!! tc_clut_kind 'palette': false colours (a palette in the bank the layer reads)")
        (E / "shots" / f"{tag}_fbshot.json").write_text(json.dumps(
            {"fbshot": dict(fb, tc_clut_kind="palette") if bad else fb, "verdict": v, "png": f"{tag}_fbshot.png"}))
    (E / "kmd_before.txt").write_text("\n".join(KMD + ["KMD STATE: read"]) + "\n")
    after = list(KMD)
    if "kmd_changed" in faults:
        after[1] = after[1].replace("2" * 32, "3" * 32)
    (E / "kmd_after.txt").write_text("\n".join(after + ["KMD STATE: read"]) + "\n")
    return E


def selftest(work):
    work = Path(work)
    bad = []
    try:
        good, gp, gn = report(synth(work / "good"), sheets=True)
        if gp or gn or not good[-1].startswith("RESULT: VALID - PASSED"):
            bad.append(f"good set: {len(gp)} problem(s), {len(gn)} note(s): {(gp + gn)[:3]}")
        if not (work / "good" / "sheets" / "s6_900.png").is_file():
            bad.append("good set: no sheet for frame 900")
        txt = "\n".join(good)
        for need in ("A = B within noise", "C vs A: C - A = ", "D vs A: D - A = ", "D vs C: D - C = ",
                     "E vs D: E - D = ", "4330103 draw(s)", "P4 drawn 799610", "4331237 draw(s)",
                     "ratio: culled calls 26477, P5 runs skipped 26559, wrong TMUs 0",
                     "spec draws under combiners: D [799836, 799836, 799836], E [399836, 399836, 399836]",
                     "FBSHOT (C, during play): ok", "FBSHOT (D, during play): ok",
                     "KERNEL PAIR: the same before and after",
                     f"shots a (arm A): {WANT_TAG} / 0 / not found / ARB / ARB",
                     f"shots c (arm C): {WANT_TAG} / flat / found / NV10 / NV10; 4330103 draw(s)",
                     f"shots d (arm D): {WANT_TAG} / ratio / found / NV10 / NV10; 4331237 draw(s)"):
            if need not in txt:
                bad.append(f"good set: the report lacks {need!r}")
        faults = ("b_slow", "wrong_icd", "prefix_icd", "c_arb", "c_unknown", "c_soft", "c_tmu0", "c_forced",
                  "c_missing", "c_black", "d_black", "fb_palette", "shot_c_arb", "d_cull", "d_skip", "d_flat",
                  "e_noratio", "shot_d_flat", "kmd_changed")
        fo, fp, fn = report(synth(work / "faults", faults), sheets=False)
        want_p = ["a2: drawn by ICD aa5b20e2", "b2: drawn by ICD 2a627af5", "c2 (arm C): DOOM 3 says combiners found, ACTIVE ['ARB']",
                  "c3 (arm C): no 'nv10 totals:' line - the close was FORCED",
                  "d3 (arm D): the ICD logs mode ['flat']", "d3 (arm D): 0 'nv10: ratio mode' line(s)",
                  "shots c (arm C): DOOM 3 says combiners found, ACTIVE ['ARB']",
                  "shots d (arm D): the ICD logs mode ['flat']", "the kernel pair changed during the step"]
        want_n = ["A != B: B is", "c1 (C): unknown 12; why soft 3", "c2 (C): 2 P4 setup(s) outside TMU0",
                  "d1 (D): P4 drawn 773359 + culled calls 26470 != spec 799836",
                  "d2 (D): colour 1706427 - P5 runs skipped 26500 != p3/p5 drawn 1679868",
                  "d3 (D): no 'nv10 ratio:' line", "e1 (E): no 'nv10 ratio:' line",
                  "frame 1800: c_640x480_3.png missing", "frame 900: C is black", "frame 1500: D is black",
                  "the D fbshot is not clean"]
        for w in want_p:
            if not any(p.startswith(w) for p in fp):
                bad.append(f"faults set: no problem starting {w!r}")
        for w in want_n:
            if not any(n.startswith(w) for n in fn):
                bad.append(f"faults set: no note starting {w!r}")
        if len(fp) != len(want_p) or len(fn) != len(want_n):
            bad.append(f"faults set: {len(fp)} problem(s) of {len(want_p)} and {len(fn)} note(s) of {len(want_n)}: "
                       f"{fp + fn}")
        if not fo[-1].startswith("RESULT: INVALID"):
            bad.append(f"faults set: {fo[-1]}")
        print("\n".join(good))
        print("--- the planted faults:")
        print("\n".join(ln for ln in fo if ln.startswith(("  !!! ", "  >>> ", "RESULT"))))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    for x in bad:
        print(f"!!! {x}")
    print(f"SELFTEST {'ok' if not bad else 'FAILED'} ({len(bad)} problem(s); a good set and {len(faults)} planted faults)")
    return 1 if bad else 0


def main(argv):
    if argv[:1] == ["--selftest"]:
        work = argv[argv.index("--work") + 1] if "--work" in argv else HERE / "dryrun" / "cmp_selftest"
        return selftest(work)
    E = Path(argv[0]) if argv else HERE
    out, problems, _ = report(E)
    print("\n".join(out))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
