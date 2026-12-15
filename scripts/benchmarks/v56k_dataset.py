#!/usr/bin/env python3
"""
v56k_dataset.py - the Voodoo 5 6000 anti-aliasing rounds as an article-ready
dataset (Markdown + JSON).

    python3 v56k_dataset.py \\
        --round  voodoo-cleanroom/vcr-kmd/evidence/perf_1215/aa_rounds/cfg5_noaa \\
        --round  voodoo-cleanroom/vcr-kmd/evidence/perf_1215/aa_rounds/cfg7_4x \\
        --targets voodoo-cleanroom/vcr-kmd/evidence/perf_1205/targets.json \\
        --matrix-0186 voodoo-cleanroom/vcr-kmd/evidence/perf_1215/matrix_noaa \\
        --out-md dataset.md --out-json dataset.json

Benchmark tables in an editorial piece are GENERATED, never hand-typed - the
rule v56k_article.py set: a copied table goes stale the moment another cell is
measured, and a stale table in an article is worse than none. This reads the
round directories v56k_aa_round.py writes (round.json + one v56k_bench
results.csv per cell), the published reference set (perf_1205/targets.json)
and the screenshots, and writes:

  * provenance: the box, the driver files by md5, the rounds and how each ended;
  * the fps grid per title (rows = resolution x depth, columns = none/2x/4x/8x);
  * the cost of each AA level against the same stack's no-AA cell;
  * our cells against the published Voodoo 5 6000 numbers - AA level and colour
    depth matched EXACTLY, with each source's name, CPU class and whether it ran
    our demo, and a signed delta;
  * the matched-frame screenshots, grouped by game and resolution so the AA
    levels sit side by side;
  * every cell that is NOT measured, with the reason.

The honesty rules, each of which this project has paid for:

  * a warm-up run (a cell named *_warm) is never a result - a cold first run
    reads ~8% low (perf_1215/README.md);
  * a row is a result only when v56k_bench's own status says `ok`. round.json's
    fps is parsed from the log and is printed for a `wrong-mode` or
    `driver-mismatch` row too, so it is not the record - the CSV is;
  * a round that stopped early says so; a missing cell is named, with the reason;
  * an AA cell is never compared with a no-AA published number or the reverse,
    and a 16-bit cell never with a 32-bit one. A published depth that is not
    stated ("n/s"), inferred, or carries a post-filter is shown but marked NOT
    LIKE-FOR-LIKE - as is a cell of ours whose driver granted a different colour
    depth than was asked for (Quake II asks for 16 bits and its log reads
    `GL PFD: color(32-bits)`);
  * a loss is never rounded into a tie: "behind" / "ahead" carry the percentage,
    with as many decimals as it takes to keep the sign;
  * the driver's own labels for each SSTH3_SLI_AA_CONFIGURATION value are quoted
    (v56k_article.LABEL), not paraphrased;
  * an AA level that costs under 3% is flagged: fps alone cannot tell that from
    AA that never reached the card, so the matched screenshot decides;
  * a screenshot is evidence only if it is the rendered frame. Each capture is
    checked from the lossless TGA beside it against the no-AA capture of the
    same demo frame (blank, byte-identical, edge gradient, black area) and a
    failure is marked SUSPECT: the first 2x round's six captures - counted by
    v56k_shots as six successes - were black frames and garbage read-backs.
"""

import argparse
import ast
import csv
import hashlib
import importlib.util
import json
import os
import re
import statistics
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
DEFAULT_TARGETS = REPO / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "perf_1205" / "targets.json"
DEFAULT_PLAN = HERE / "v56k_aa_round.py"


def _load_sibling(name):
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


# The driver's own words for each SSTH3_SLI_AA_CONFIGURATION value - one copy,
# in v56k_article.py, so two generators can never quote the driver differently.
DRIVER_LABEL = _load_sibling("v56k_article").LABEL

# The four 4-chip settings an AA round runs (v56k_aa_round.LABEL).
AA_OF_CFG = {5: "none", 6: "2x", 7: "4x", 8: "8x"}
CFG_OF_AA = {v: k for k, v in AA_OF_CFG.items()}
AA_LEVELS = ("none", "2x", "4x", "8x")
FSAA_OF_AA = {"none": "0", "2x": "2", "4x": "4", "8x": "8"}
AA_OF_FSAA = {v: k for k, v in FSAA_OF_AA.items()}

# v56k_bench title id -> the published title in targets.json.
PUBLISHED_TITLE = {
    "quake3:retrogl": "Quake III Arena",
    "quake2:retrogl": "Quake II",
    "ut99:glide": "Unreal Tournament (UT99)",
    "serioussam2": "Serious Sam TSE",
}
# Titles with no published Voodoo 5 6000 number: targets.json no_published_number.
NO_PUBLISHED = {
    "cs16": "Counter-Strike 1.6",
    "rtcw:retrogl": "Return to Castle Wolfenstein",
}
# The nearest published figure for a title that has none - CONTEXT ONLY.
CONTEXT_TITLE = {
    "cs16": ("Half-Life", "context only, never compared - a different game (GoldSrc's Half-Life, "
                          "not Counter-Strike 1.6)"),
}
# v56k_shots.py's game id -> v56k_bench title id.
SHOT_GAME_KEY = {"quake3": "quake3:retrogl", "quake2": "quake2:retrogl", "rtcw": "rtcw:retrogl"}
TITLE_ORDER = ["quake3:retrogl", "quake2:retrogl", "ut99:glide", "serioussam2", "cs16", "rtcw:retrogl"]
# v56k_bench resolves a bare title to its default variant ("serioussam2" runs as
# tid "serioussam2:opengl", which versions.json records): the same lane, one key.
# Only DEFAULT variants are listed - "serioussam2:d3d" is another lane and stays apart.
TITLE_ALIASES = {"serioussam2:opengl": "serioussam2", "serioussam:opengl": "serioussam"}
# A name for a title that has no CSV row yet (v56k_bench writes these as `title`).
FRIENDLY = {"quake3:retrogl": "Quake III Arena", "quake2:retrogl": "Quake II",
            "ut99:glide": "Unreal Tournament 436", "serioussam2": "Serious Sam - The Second Encounter",
            "cs16": "Counter-Strike 1.6", "rtcw:retrogl": "Return to Castle Wolfenstein"}

# md5 -> what that build is, with where it is recorded. Keyed by md5, so it can
# only ever be MISSING an entry, never name the wrong file; an md5 not listed
# is reported as unknown, never guessed from a lane's text.
KNOWN_BUILDS = {
    "0fa2da0a996f4bb8bb10dd0522aed02f": "our h5 Glide, retro3dfx-samemode build (fork 104fa84; voodoo-cleanroom/FORKS.md)",
    "d1bcbea3b8768bfad998438def1b7481": "voodoo-cleanroom ICD 0.1.89 (voodoo-cleanroom/CHANGELOG.md)",
    "97ac2aae06e9d976af235614195add84": "voodoo-cleanroom ICD 0.1.86 (voodoo-cleanroom/CHANGELOG.md)",
    "a47e964cbc51541f80111b8d58f0e2aa": "vcr-kmd vcrmp.sys, master f1b3673f (docs/v56k-benchmark-plan.md)",
    "f8364ee63bf1341166534e4190058760": "vcr-kmd vcrdd.dll, master f1b3673f (docs/v56k-benchmark-plan.md)",
}

FREE_AA_PCT = 97.0   # retained >= this = "costs under 3%" (v56k_article's threshold)
SHOT_MARK = {"SUSPECT": " **SUSPECT**", "not checked": " (not checked)"}
VSYNC_OFF_MARK = "FX_GLIDE_SWAPINTERVAL=0"

SHOT_RE = re.compile(r"^(?P<game>[A-Za-z0-9]+)_(?P<w>\d+)x(?P<h>\d+)x(?P<depth>\d+)"
                     r"_cfg(?P<cfg>\d+)_(?P<label>[^.]+)\.png$", re.I)
PFD_RE = re.compile(r"(?:GL PFD|PIXELFORMAT):\s*color\((\d+)-bits?\)", re.I)
CSV_PFD_RE = re.compile(r"color\((\d+)-bits?\)", re.I)
VER_RE = re.compile(r"(\d+\.\d+\.\d+)")


class DatasetError(Exception):
    pass


# --------------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------------- #

def fnum(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x == x else None          # NaN is not a number here


def read_json(path, tries=3):
    """round.json is rewritten in place while a round runs: retry a torn read."""
    last = None
    for i in range(tries):
        try:
            return json.loads(Path(path).read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            last = e
            time.sleep(0.5)
    raise DatasetError(f"{path}: not valid JSON after {tries} reads ({last})")


def read_json_opt(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def read_csv(path):
    with open(path, newline="", encoding="utf-8", errors="replace") as fh:
        return list(csv.DictReader(fh))


def shown_path(p):
    """Repository-relative when the file is in this repository, else absolute."""
    p = Path(p).resolve()
    try:
        return str(p.relative_to(REPO))
    except ValueError:
        return str(p)


def res_pixels(res):
    try:
        w, h = (int(x) for x in str(res).lower().split("x")[:2])
        return w * h
    except ValueError:
        return 0


def f1(x):
    return "–" if x is None else f"{x:.1f}"


def keep_side(value, ref, decimals=1):
    """`value` to `decimals` places - more if rounding would put it on the other
    side of (or onto) `ref`. A loss is never rounded into a tie."""
    for d in range(decimals, 6):
        s = f"{value:.{d}f}"
        if value == ref or (float(s) - ref) * (value - ref) > 0:
            return s
    return f"{value:.6f}"


def pct_signed(d):
    if d == 0:
        return "±0.0%"
    s = keep_side(d, 0.0)
    return ("+" if d > 0 else "") + s + "%"


def word(ours, ref):
    return "ahead" if ours > ref else "behind" if ours < ref else "level with"


def median(vals):
    return statistics.median(vals) if vals else None


def aa_label(aa):
    return DRIVER_LABEL.get(CFG_OF_AA.get(aa), aa)


def known_as(md5):
    return KNOWN_BUILDS.get((md5 or "").lower())


def canon(tkey):
    return TITLE_ALIASES.get(tkey, tkey)


# --------------------------------------------------------------------------- #
# inputs
# --------------------------------------------------------------------------- #

def plan_from_round_tool(path):
    """The round tool's own cell list and screenshot plan, read WITHOUT running
    it (it imports the agent client): -> (cells, shots, problem)."""
    if path is None:
        return [], None, None
    try:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    except (OSError, SyntaxError) as e:
        return [], None, f"the round tool's plan could not be read ({path}: {e})"
    cells, shots = [], None
    for node in tree.body:
        if not (isinstance(node, ast.Assign) and len(node.targets) == 1
                and isinstance(node.targets[0], ast.Name)):
            continue
        name = node.targets[0].id
        if name == "DEFAULT_CELLS" and isinstance(node.value, ast.List):
            for elt in node.value.elts:
                if isinstance(elt, ast.Tuple) and len(elt.elts) >= 4:
                    vals = [e.value if isinstance(e, ast.Constant) else None for e in elt.elts[:4]]
                    if None not in vals:
                        cells.append(tuple(vals))
        elif name == "DEFAULT_SHOTS":
            try:
                shots = ast.literal_eval(node.value)
            except ValueError:
                shots = None
    if not cells:
        return [], shots, f"no DEFAULT_CELLS found in {path}"
    return cells, shots, None


def granted_depth(row, cell_dir, res, depth, cfg):
    """The colour depth the driver GRANTED, from the CSV's pixel format or the
    game's own log in the cell directory: -> (bits | None, source | None)."""
    m = CSV_PFD_RE.findall(row.get("pixelformat") or "")
    if m:
        return int(m[-1]), "the pixelformat column"
    if cell_dir is None or not Path(cell_dir).is_dir():
        return None, None
    logs = sorted(Path(cell_dir).glob("*.log"))
    want = f"_{res}_{depth}_cfg{cfg}.log".lower()
    mine = [p for p in logs if p.name.lower().endswith(want)] or logs
    for p in mine:
        try:
            m = PFD_RE.findall(p.read_text(encoding="latin-1", errors="replace"))
        except OSError:
            continue
        if m:
            return int(m[-1]), f"the game log {p.name}"
    return None, None


def vsync_state(row):
    eng = row.get("engine") or ""
    if VSYNC_OFF_MARK in eng:
        return True
    if "FX_GLIDE_SWAPINTERVAL=" in eng:
        return False
    return None


def icd_in_path(api):
    api = (api or "").lower()
    if api.startswith("opengl"):
        return True
    if api.startswith("glide"):
        return False
    return None


def kernel_identity(rj, versions):
    k = rj.get("kernel") if isinstance(rj, dict) else None
    if k:
        return {"source": "round.json", "value": k}
    files = (versions or {}).get("files") or {}
    mp, dd = (files.get("vcr_miniport") or {}).get("md5"), (files.get("vcr_display") or {}).get("md5")
    if mp or dd:
        dc = (versions or {}).get("display_class") or {}
        return {"source": "versions.json", "vcr_miniport": mp, "vcr_display": dd,
                "driver": " ".join(x for x in (dc.get("DriverDesc"), dc.get("DriverVersion")) if x) or None}
    return None


def kernel_key(k):
    if not k:
        return None
    if k.get("source") == "round.json":
        return json.dumps(k.get("value"), sort_keys=True)
    return f"{k.get('vcr_miniport')}/{k.get('vcr_display')}"


def load_round(d):
    d = Path(d)
    if not (d / "round.json").is_file():
        raise DatasetError(f"{d}: no round.json - not a v56k_aa_round.py round directory")
    rj = read_json(d / "round.json")
    try:
        cfg = int(rj["cfg"])
    except (KeyError, TypeError, ValueError):
        raise DatasetError(f"{d}/round.json: no integer 'cfg'")
    meta = {}
    order = []
    for c in rj.get("cells") or []:
        if isinstance(c, dict) and c.get("name"):
            meta[c["name"]] = c
            order.append(c["name"])
    for sub in sorted(p for p in d.iterdir() if p.is_dir() and p.name != "shots"):
        if sub.name not in meta:
            order.append(sub.name)
    attempts = []
    for name in order:
        cdir = d / name
        csvp = cdir / "results.csv"
        rows = read_csv(csvp) if csvp.is_file() else []
        versions = read_json_opt(cdir / "versions.json") if (cdir / "versions.json").is_file() else {}
        attempts.append({"name": name, "warm": name.endswith("_warm"), "meta": meta.get(name),
                         "dir": cdir if cdir.is_dir() else None,
                         "csv": csvp if csvp.is_file() else None,
                         "rows": rows, "versions": versions})
    return {"dir": d, "rj": rj, "cfg": cfg, "attempts": attempts}


def attempt_key(att, plan_by_name=None):
    """(title key, res, depth) for an attempted cell: round.json's entry, else
    the round tool's plan for that cell name (a cell still running has only a
    directory), else the files in the cell directory."""
    m = att["meta"] or {}
    p = (plan_by_name or {}).get(att["name"]) or (None, None, None)
    tkey = m.get("title") or p[0]
    titles = (att["versions"] or {}).get("titles") or {}
    if not tkey and len(titles) == 1:
        tkey = next(iter(titles))
    res = m.get("res") or p[1]
    depth = m.get("depth") if m.get("depth") is not None else p[2]
    if (res is None or depth is None) and att["rows"]:
        r = att["rows"][0]
        res = res or r.get("res")
        depth = depth if depth is not None else r.get("colordepth")
    try:
        depth = int(depth) if depth is not None else None
    except (TypeError, ValueError):
        depth = None
    return (canon(tkey) if tkey else tkey), res, depth


def load_targets(path):
    if path is None:
        return None
    p = Path(path)
    if not p.is_file():
        raise DatasetError(f"{p}: targets file not found")
    t = read_json(p)
    if not isinstance(t, dict) or not isinstance(t.get("titles"), list):
        raise DatasetError(f"{p}: not a targets.json (no titles[])")
    return t


# --------------------------------------------------------------------------- #
# the dataset
# --------------------------------------------------------------------------- #

def row_cell(rnd, att, row, plan_by_name=None):
    """One CSV row -> one cell record, with every reason it cannot be a result."""
    cfg = rnd["cfg"]
    tkey, res, depth = attempt_key(att, plan_by_name)
    m = att["meta"] or {}
    why = []
    rcfg = fnum(row.get("aa_cfg"))
    if rcfg is None or int(rcfg) != cfg:
        why.append(f"the row's aa_cfg is {row.get('aa_cfg')!r}, not the round's cfg {cfg}")
    rres = row.get("res") or f"{row.get('width')}x{row.get('height')}"
    if res and rres and rres != res:
        why.append(f"the row ran {rres}, the cell asked for {res}")
    rdepth = fnum(row.get("colordepth"))
    if depth is not None and rdepth is not None and int(rdepth) != depth:
        why.append(f"the row ran {int(rdepth)}-bit, the cell asked for {depth}-bit")
    status = (row.get("status") or "").strip()
    fps = fnum(row.get("avg_fps"))
    if status != "ok":
        why.append(f"v56k_bench status `{status or 'empty'}`"
                   + (f": {row.get('notes')}" if row.get("notes") else ""))
    elif fps is None or fps <= 0:
        why.append(f"status ok but avg_fps is {row.get('avg_fps')!r}")
    if cfg in AA_OF_CFG and cfg != 5:
        arm = rnd["rj"].get("arm") or {}
        if arm.get("ok") is not True:
            why.append("the round recorded no SliAA arm read-back: vcr-kmd refuses every AA request "
                       "while Diag\\SliAA is 0, so this row may not be anti-aliased")
    if cfg not in AA_OF_CFG:
        why.append(f"cfg {cfg} is not one of the 4-chip settings this dataset reports (5-8)")
    gdepth, gsrc = granted_depth(row, att["dir"], res or rres, depth if depth is not None else
                                 (int(rdepth) if rdepth is not None else ""), cfg)
    versions = att["versions"] or {}
    api = row.get("api") or ""
    ver = None
    mv = VER_RE.search(api) if api.lower().startswith("opengl") else None
    if mv:
        ver = mv.group(1)
    else:
        me = re.search(r"voodoo-cleanroom (\d+\.\d+\.\d+)", row.get("engine") or "")
        ver = me.group(1) if me and icd_in_path(api) else None
    rj_fps = fnum(m.get("fps"))
    notes = row.get("notes") or ""
    cell = {
        "round": rnd["dir"].name, "round_cfg": cfg, "name": att["name"],
        "title_key": tkey, "title": row.get("title") or FRIENDLY.get(tkey, tkey), "lane": api,
        "res": res or rres, "depth": depth if depth is not None else (int(rdepth) if rdepth is not None else None),
        "aa": AA_OF_CFG.get(cfg), "aa_cfg": cfg, "driver_label": DRIVER_LABEL.get(cfg),
        "fps": fps, "status": status, "notes": notes,
        "reported": not why, "excluded_because": "; ".join(why) or None,
        "granted_depth": gdepth, "granted_depth_source": gsrc,
        "vsync_off": vsync_state(row), "aa_verified": row.get("aa_verified") or None,
        "settings": m.get("extra") or [],
        "icd_md5": row.get("icd_md5") or None, "icd_version": ver, "icd_in_path": icd_in_path(api),
        "glide3x_md5": row.get("glide3x_md5") or None,
        "glide2x_md5": ((versions.get("files") or {}).get("glide2x") or {}).get("md5"),
        "kernel": kernel_identity(rnd["rj"], versions),
        "game_md5": row.get("game_md5") or None, "engine": row.get("engine") or "",
        "os_build": row.get("os_build") or None, "agent_ver": row.get("agent_ver") or None,
        "cpu_mhz": row.get("cpu_mhz") or None, "driver_pkg": row.get("driver_pkg") or None,
        "driver_ver": row.get("driver_ver") or None, "gl_renderer": row.get("gl_renderer") or None,
        "stamp": row.get("stamp") or None, "csv": shown_path(att["csv"]) if att["csv"] else None,
        "round_json_fps": rj_fps,
        "_versions": versions,
    }
    if fps is not None and rj_fps is not None and abs(fps - rj_fps) > 0.051:
        cell["notes"] = (notes + "; " if notes else "") + \
            f"round.json read {rj_fps} fps from the log; the CSV (the record) says {fps}"
    if gdepth is not None and cell["depth"] is not None and gdepth != cell["depth"]:
        cell["depth_note"] = (f"asked for {cell['depth']}-bit colour, the driver granted "
                              f"{gdepth}-bit ({gsrc})")
    return cell


def attempt_reason(rnd, att):
    """Why an attempted cell has no result row at all."""
    m = att["meta"] or {}
    if att["rows"]:
        return None
    if m.get("fps") is not None:
        return (f"round.json read {m['fps']} fps from the log but the cell has no results.csv, "
                f"so its status cannot be checked")
    if m:
        return "attempted, no result" + (f": {m['note']}" if m.get("note") else "")
    return ("a cell directory with no results.csv and no round.json entry (the round had not "
            "recorded it: still running, or the bench died)")


def round_state(rj):
    if rj.get("stopped"):
        return f"STOPPED EARLY: {rj['stopped']}"
    if rj.get("finished"):
        return "finished"
    return (f"NOT FINISHED: no 'finished' stamp (still running, or ended without one; "
            f"last update {rj.get('updated') or rj.get('started') or 'unknown'})")


def not_reached_reason(rj):
    if rj.get("stopped"):
        return f"not reached: the round stopped early ({rj['stopped']})"
    if not rj.get("finished"):
        return (f"not reached yet: the round has no 'finished' stamp (still running, or ended "
                f"without one; last update {rj.get('updated') or 'unknown'})")
    return "not in this round's cell list"


def stack_key(c):
    return (c["icd_md5"] if c["icd_in_path"] else None, c["glide3x_md5"],
            kernel_key(c["kernel"]), c["game_md5"])


def stack_diff(a, b):
    out = []
    names = ("ICD", "glide3x", "kernel", "game exe")
    for n, x, y in zip(names, stack_key(a), stack_key(b)):
        if x != y:
            out.append(f"{n} {str(x)[:8]} vs {str(y)[:8]}")
    return out


def ref_info(pcell, ref, role):
    if not ref or not fnum(ref.get("value")) or fnum(ref.get("value")) <= 0:
        return None           # a reference with no number is no reference
    row = None
    for r in pcell.get("rows") or []:
        if r.get("src") == ref.get("src") and fnum(r.get("value")) == fnum(ref.get("value")):
            row = r
            break
    row = row or {}
    demo = ref.get("l4l") or row.get("like_for_like") or None
    if role == "like_for_like":
        same = "inferred" if demo and "inferred" in demo.lower() else "yes"
    elif demo and demo.lower().startswith("same"):
        same = "yes"
    elif demo and "inferred" in demo.lower():
        same = "inferred"
    else:
        same = "no"
    return {
        "value": fnum(ref.get("value")), "src": ref.get("src"), "srcname": row.get("srcname"),
        "url": row.get("url"), "cpu": ref.get("cpu") or row.get("cpu"),
        "cpu_class": ref.get("cpu_class") or row.get("cpu_class"),
        "cpu_mhz": row.get("cpu_mhz"), "card_mhz": row.get("card_mhz"),
        "driver": row.get("driver"), "api": row.get("api"), "test": row.get("test"),
        "settings": row.get("settings"), "date": row.get("date"),
        "fact_check": ref.get("verdict") or row.get("verdict"),
        "demo": demo or ("ran our demo (targets.json: like-for-like)" if role == "like_for_like" else None),
        "same_demo": same, "cpu_flag": ref.get("cpu_flag") or row.get("cpu_flag"),
    }


ROLES = (("like_for_like", "like_for_like_target", "like-for-like"),
         ("primary", "primary_target", "fair target"),
         ("best", "best_credible", "best credible"))


def depth_relation(pub_depth, ours):
    """'exact', 'flagged' (shown, not like-for-like) or None (never compared)."""
    pd = str(pub_depth).strip()
    if pd == str(ours):
        return "exact", None
    if pd.lower() == "n/s":
        return "flagged", "the published colour depth is not stated (n/s)"
    lead = re.match(r"(\d+)", pd)
    if lead and int(lead.group(1)) == ours:
        if "inferred" in pd.lower():
            return "flagged", f"the published colour depth is inferred ({pd!r})"
        return "flagged", f"the published colour depth is {pd!r}, not plain {ours}-bit"
    return None, None


def compare_published(agg, targets):
    """Our aggregated cells against targets.json, AA level and depth exact."""
    out = []
    by_title = {t.get("title"): t for t in (targets or {}).get("titles") or []}
    for key, a in agg.items():
        tkey, res, depth, aa = key
        ptitle = PUBLISHED_TITLE.get(tkey)
        if not ptitle or ptitle not in by_title:
            continue
        for pc in by_title[ptitle].get("cells") or []:
            if pc.get("metric", "fps") != "fps" or pc.get("res") != res:
                continue
            if AA_OF_FSAA.get(str(pc.get("fsaa")).strip()) != aa:
                continue      # never an AA cell against a no-AA number, or a 4x against a 2x
            rel, why = depth_relation(pc.get("depth"), depth)
            if rel is None:
                continue      # 16-bit is never compared with 32-bit
            refs = {role: ref_info(pc, pc.get(k), role) for role, k, _ in ROLES}
            if not any(refs.values()):
                continue
            flags = ([why] if why else []) + [f"ours: {x}" for x in a.get("own_flags") or []]
            ours = a["fps"]
            deltas = {role: (None if not r or not r["value"] else (ours - r["value"]) / r["value"] * 100)
                      for role, r in refs.items()}
            # one clause per distinct published row, naming every role it fills
            clauses, seen = [], {}
            for role, _, rname in ROLES:
                r = refs[role]
                if not r:
                    continue
                ident = (r["src"], r["value"])
                if ident in seen:
                    seen[ident]["roles"].append(rname)
                    continue
                seen[ident] = {"r": r, "roles": [rname], "delta": deltas[role]}
                clauses.append(seen[ident])
            text = "; ".join(
                f"{word(ours, c['r']['value'])} {c['r']['src']} {c['r']['value']:g} "
                f"({pct_signed(c['delta'])}) [{', '.join(c['roles'])}; "
                f"demo: {c['r']['demo'] or 'not stated'}; CPU {c['r']['cpu_class'] or 'unknown'}]"
                for c in clauses)
            if flags:
                text = "NOT LIKE-FOR-LIKE (" + "; ".join(flags) + "): " + text
            out.append({
                "title_key": tkey, "title": a["title"], "published_title": ptitle,
                "res": res, "depth": depth, "aa": aa, "ours": ours, "ours_n": a["n"],
                "published_depth": pc.get("depth"), "published_fsaa": pc.get("fsaa"),
                "like_for_like_cell": not flags, "flags": flags,
                "like_for_like": refs["like_for_like"], "primary": refs["primary"], "best": refs["best"],
                "delta_pct": deltas,
                "delta_text": {role: (None if d is None else f"{word(ours, refs[role]['value'])} {pct_signed(d)}")
                               for role, d in deltas.items()},
                "verdict": text,
            })
    return out


def same_box_other_driver(agg, targets):
    """AmigaMerlin on this same box (targets.json amigamerlin_124_all) - no-AA
    cells only, exact resolution and depth; context, a different driver."""
    out = []
    by_title = {t.get("title"): t for t in (targets or {}).get("titles") or []}
    for (tkey, res, depth, aa), a in agg.items():
        if aa != "none" or PUBLISHED_TITLE.get(tkey) not in by_title:
            continue
        for am in by_title[PUBLISHED_TITLE[tkey]].get("amigamerlin_124_all") or []:
            if am.get("res") == res and str(am.get("depth")) == str(depth) and fnum(am.get("value")):
                v = fnum(am["value"])
                flags = [f"ours: {x}" for x in a.get("own_flags") or []]
                note = am.get("note") or ""
                if "d3d" in note.lower() and not any(x.lower().startswith("d3d") for x in a.get("lanes") or []):
                    flags.append("their row ran Direct3D (per its note); ours did not")
                d = (a["fps"] - v) / v * 100
                out.append({"title_key": tkey, "title": a["title"], "res": res, "depth": depth,
                            "ours": a["fps"], "amigamerlin": v, "note": am.get("note"),
                            "evidence": am.get("evidence"), "delta_pct": d,
                            "delta_text": f"{word(a['fps'], v)} {pct_signed(d)}", "flags": flags})
    return out


def load_matrix(d, agg):
    """The earlier no-AA matrix (ICD 0.1.86) - context only, never an AA baseline."""
    d = Path(d)
    if not d.is_dir():
        raise DatasetError(f"{d}: matrix directory not found")
    groups = {}
    for sub in sorted(p for p in d.iterdir() if p.is_dir()):
        if sub.name.endswith("_warm") or not (sub / "results.csv").is_file():
            continue
        versions = read_json_opt(sub / "versions.json")
        titles = list((versions.get("titles") or {}).keys())
        tkey = canon(titles[0]) if len(titles) == 1 else None
        for r in read_csv(sub / "results.csv"):
            fps = fnum(r.get("avg_fps"))
            if (r.get("status") or "") != "ok" or not fps or fnum(r.get("aa_cfg")) != 5:
                continue
            depth = int(fnum(r.get("colordepth")) or 0)
            k = (tkey or r.get("title"), r.get("res"), depth)
            g = groups.setdefault(k, {"values": [], "csv": [], "title": r.get("title"),
                                      "icd_md5": set(), "lane": r.get("api")})
            g["values"].append(fps)
            g["csv"].append(shown_path(sub / "results.csv"))
            if icd_in_path(r.get("api")) and r.get("icd_md5"):
                g["icd_md5"].add(r["icd_md5"])
    out = []
    for (tkey, res, depth), g in groups.items():
        m = median(g["values"])
        now = agg.get((tkey, res, depth, "none"))
        spread = ((max(g["values"]) - min(g["values"])) / m * 100) if len(g["values"]) > 1 and m else None
        out.append({"title_key": tkey, "title": g["title"], "res": res, "depth": depth,
                    "fps": m, "n": len(g["values"]), "values": g["values"], "spread_pct": spread,
                    "lane": g["lane"],
                    "icd_md5": sorted(g["icd_md5"]),
                    "icd_known_as": [known_as(x) for x in sorted(g["icd_md5"])],
                    "csv": g["csv"],
                    "this_dataset_noaa_fps": now["fps"] if now else None,
                    "change_pct": ((now["fps"] - m) / m * 100) if now and m else None})
    out.sort(key=lambda e: (title_rank(e["title_key"]), res_pixels(e["res"]), e["depth"]))
    return out


def title_rank(tkey):
    return TITLE_ORDER.index(tkey) if tkey in TITLE_ORDER else len(TITLE_ORDER)


def cell_sort(k):
    tkey, res, depth = k[:3]
    return (title_rank(tkey), str(tkey), res_pixels(res), depth or 0)


def read_tga(path):
    """An uncompressed true-colour TGA (image type 2, 24/32 bpp) -> (w, h,
    bytes per pixel, pixel bytes); None for anything else. v56k_shots keeps
    the engine's own lossless TGA beside each PNG, so the check needs no
    image library."""
    try:
        data = Path(path).read_bytes()
    except OSError:
        return None
    if len(data) < 18:
        return None
    id_len, cmap_type, img_type, bpp = data[0], data[1], data[2], data[16]
    w, h = data[12] | (data[13] << 8), data[14] | (data[15] << 8)
    if cmap_type != 0 or img_type != 2 or bpp not in (24, 32) or not w or not h:
        return None
    off, n = 18 + id_len, w * h * (bpp // 8)
    if len(data) < off + n:
        return None
    return w, h, bpp // 8, data[off:off + n]


def capture_stats(png_path, rows=160):
    """Luma statistics of a capture, from the TGA beside it: the range (a
    blank frame), the near-black share, and the mean horizontal gradient."""
    t = read_tga(Path(png_path).with_suffix(".tga"))
    if not t:
        return None
    w, h, bpp, px = t
    lo, hi, black, n, grad, gn = 255, 0, 0, 0, 0, 0
    for y in range(0, h, max(1, h // rows)):
        base = y * w * bpp
        prev = None
        for x in range(w):
            i = base + x * bpp
            lum = (px[i + 2] * 299 + px[i + 1] * 587 + px[i] * 114) // 1000    # TGA stores BGR
            lo, hi = min(lo, lum), max(hi, lum)
            black += lum < 8
            n += 1
            if prev is not None:
                grad += abs(lum - prev)
                gn += 1
            prev = lum
    return {"size": f"{w}x{h}", "luma_min": lo, "luma_max": hi, "blank": hi - lo <= 2,
            "black_pct": black / n * 100, "grad": grad / gn if gn else 0.0,
            "pixels_md5": hashlib.md5(px).hexdigest()}


def judge_captures(shots):
    """A capture is evidence only if it is the rendered frame. The 2x round of
    2026-12-15 wrote six PNGs, reported '6 capture(s) of 6 attempted', and every
    one was a blank or a garbage read-back. Each capture is checked against the
    no-AA capture of the same demo frame; a failure is SUSPECT, loudly."""
    ref = {(s["game"], s["res"], s["depth"]): s for s in shots if s["aa"] == "none"}
    for s in shots:
        st, why = s.get("stats"), []
        if st is None:
            s["check"] = {"verdict": "not checked",
                          "why": ["no uncompressed TGA beside the PNG to check"]}
            continue
        if st["blank"]:
            why.append(f"a blank frame: every sampled pixel has one brightness "
                       f"(luma {st['luma_min']}-{st['luma_max']})")
        r = ref.get((s["game"], s["res"], s["depth"]))
        rs = r.get("stats") if r and r is not s else None
        if rs and not rs["blank"] and not st["blank"]:
            if st["pixels_md5"] == rs["pixels_md5"]:
                why.append("byte-identical to the no-AA frame: anti-aliasing changed no pixel")
            if rs["grad"] > 0:
                ratio = st["grad"] / rs["grad"]
                if ratio > 2.0 or ratio < 0.5:
                    why.append(f"mean edge gradient {st['grad']:.1f} against {rs['grad']:.1f} in the "
                               f"no-AA frame ({ratio:.1f}x) - anti-aliasing softens edges, it does not "
                               f"multiply or erase them")
            if st["black_pct"] - rs["black_pct"] > 25:
                why.append(f"{st['black_pct']:.0f}% of it is black against {rs['black_pct']:.0f}% of "
                           f"the no-AA frame")
        if why:
            verdict = "SUSPECT"
        elif s["aa"] == "none" or rs:
            verdict = "passed"
            why = ["passed the blank / identical / gradient / black-area checks"
                   + (" against the no-AA frame" if rs else "") + " (a statistical check, not proof)"]
        else:
            verdict = "blank check only"
            why = ["not blank; no no-AA capture of this frame to compare it with"]
        s["check"] = {"verdict": verdict, "why": why}


def collect_shots(rounds, plan_shots):
    shots, missing = [], []
    have = {}
    for rnd in rounds:
        sdir = rnd["dir"] / "shots"
        listed = set(((rnd["rj"].get("shots") or {}).get("files")) or [])
        files = set(p.name for p in sdir.glob("*.png")) if sdir.is_dir() else set()
        for name in sorted(listed - files):
            missing.append({"round": rnd["dir"].name, "file": name, "aa": AA_OF_CFG.get(rnd["cfg"]),
                            "reason": "listed in round.json but missing on disk"})
            m = SHOT_RE.match(name)
            if m:      # accounted for: not listed again as a planned capture
                have[(m.group("game").lower(), f"{m.group('w')}x{m.group('h')}", int(m.group("depth")),
                      AA_OF_CFG.get(int(m.group("cfg"))) or f"cfg{m.group('cfg')}")] = None
        for name in sorted(files):
            m = SHOT_RE.match(name)
            if not m:
                continue
            cfg = int(m.group("cfg"))
            p = sdir / name
            tga = p.with_suffix(".tga")
            e = {"game": m.group("game").lower(), "title_key": SHOT_GAME_KEY.get(m.group("game").lower()),
                 "res": f"{m.group('w')}x{m.group('h')}", "depth": int(m.group("depth")),
                 "aa": AA_OF_CFG.get(cfg) or f"cfg{cfg}", "cfg": cfg,
                 "driver_label": DRIVER_LABEL.get(cfg), "round": rnd["dir"].name,
                 "path": shown_path(p), "_abs": str(p.resolve()),
                 "tga": shown_path(tga) if tga.is_file() else None, "stats": capture_stats(p)}
            if cfg != rnd["cfg"]:
                e["note"] = f"a cfg {cfg} capture inside the cfg {rnd['cfg']} round's directory"
            shots.append(e)
            have[(e["game"], e["res"], e["depth"], e["aa"])] = e
    # expected captures (the round tool's DEFAULT_SHOTS) that are not there
    if plan_shots:
        games = [g for g in str(plan_shots.get("games", "")).split(",") if g]
        resl = [r for r in str(plan_shots.get("res", "")).split(",") if r]
        depth = int(plan_shots.get("depth") or 0)
        by_aa = {}
        for rnd in rounds:
            by_aa.setdefault(AA_OF_CFG.get(rnd["cfg"]), []).append(rnd)
        for aa in AA_LEVELS:
            for g in games:
                for r in resl:
                    if (g, r, depth, aa) in have:
                        continue
                    rs = by_aa.get(aa) or []
                    if not rs:
                        why = f"no cfg {CFG_OF_AA[aa]} round in this dataset"
                    else:
                        whys = []
                        for rnd in rs:
                            rj = rnd["rj"]
                            if rj.get("shots") is None:
                                if rj.get("stopped"):
                                    whys.append(f"the round stopped before its screenshots ({rj['stopped']})")
                                elif not rj.get("finished"):
                                    whys.append("the round has not reached its screenshots yet "
                                                "(no 'finished' stamp)")
                                else:
                                    whys.append("the round took no screenshots (--no-shots?)")
                            else:
                                tail = " / ".join((rj["shots"].get("tail") or [])[-2:])
                                whys.append("the screenshot step ran without this capture"
                                            + (f" (shots.log ends: {tail})" if tail else ""))
                        why = " | ".join(whys)
                    missing.append({"game": g, "res": r, "depth": depth, "aa": aa, "reason": why})
    shots.sort(key=lambda e: (title_rank(e["title_key"]), e["game"], res_pixels(e["res"]),
                              e["depth"], e["cfg"]))
    judge_captures(shots)
    return shots, missing


def build_dataset(round_dirs, targets_path=DEFAULT_TARGETS, matrix_dir=None, plan_path=DEFAULT_PLAN):
    if not round_dirs:
        raise DatasetError("no --round directory given")
    rounds = [load_round(d) for d in round_dirs]
    targets = load_targets(targets_path) if targets_path else None
    plan_cells, plan_shots, plan_problem = plan_from_round_tool(plan_path)
    plan_by_name = {}
    for name, title, res, depth in plan_cells:
        try:
            plan_by_name[name] = (canon(title), res, int(depth))
        except (TypeError, ValueError):
            continue

    cells, warmups, attempts_by_level = [], [], {}
    for rnd in rounds:
        aa = AA_OF_CFG.get(rnd["cfg"])
        for att in rnd["attempts"]:
            tkey, res, depth = attempt_key(att, plan_by_name)
            if att["warm"]:
                for row in att["rows"] or [{}]:
                    warmups.append({"round": rnd["dir"].name, "name": att["name"], "title_key": tkey,
                                    "res": res, "depth": depth, "aa": aa,
                                    "fps": fnum(row.get("avg_fps")) if row else fnum((att["meta"] or {}).get("fps")),
                                    "status": row.get("status") if row else None})
                continue
            entry = attempts_by_level.setdefault(aa, {}).setdefault((tkey, res, depth), [])
            reason = attempt_reason(rnd, att)
            if reason:
                entry.append(reason)
            for row in att["rows"]:
                c = row_cell(rnd, att, row, plan_by_name)
                cells.append(c)
                if not c["reported"]:
                    entry.append(c["excluded_because"])

    # ICD version by md5, learned from the rows whose lane names it
    ver_by_md5 = {}
    for c in cells:
        if c["icd_version"] and c["icd_md5"]:
            ver_by_md5.setdefault(c["icd_md5"], c["icd_version"])
    for c in cells:
        if not c["icd_version"] and c["icd_in_path"] and c["icd_md5"] in ver_by_md5:
            c["icd_version"] = ver_by_md5[c["icd_md5"]]

    # aggregate the reported rows: one value per (title, res, depth, aa)
    agg = {}
    for c in cells:
        if not c["reported"]:
            continue
        k = (c["title_key"], c["res"], c["depth"], c["aa"])
        a = agg.setdefault(k, {"title": c["title"], "values": [], "cells": []})
        a["values"].append(c["fps"])
        a["cells"].append(c)
    for k, a in agg.items():
        a["fps"] = median(a["values"])
        a["n"] = len(a["values"])
        notes = sorted({c["depth_note"] for c in a["cells"] if c.get("depth_note")})
        a["depth_note"] = "; ".join(notes) if notes else None
        # flags that make OUR side of a comparison not like-for-like
        own = []
        if a["depth_note"]:
            own.append(a["depth_note"])
        stacks = {stack_key(c) for c in a["cells"]}
        if len(stacks) > 1:
            diffs = sorted({d for x in a["cells"] for y in a["cells"] for d in stack_diff(x, y)})
            a["mixed_stack"] = "the value is a median of rows from different builds: " + ", ".join(diffs)
            own.append(a["mixed_stack"])
        vs = {c["vsync_off"] for c in a["cells"]}
        if False in vs:
            own.append("ran with vsync ON (the published numbers are vsync off)")
        elif None in vs:
            own.append("the vsync state is not recorded on the row")
        a["own_flags"] = own
        a["lanes"] = sorted({c["lane"] for c in a["cells"]})

    shots, shots_missing = collect_shots(rounds, plan_shots)
    shot_at = {(s["title_key"], s["res"], s["depth"], s["aa"]): s for s in shots}
    shot_titles = {s["title_key"] for s in shots}

    # ---- the cost of each AA level against the same stack's no-AA cell ---- #
    aa_cost = []
    for k in sorted(agg, key=lambda k: cell_sort(k) + (AA_LEVELS.index(k[3]),)):
        tkey, res, depth, aa = k
        if aa == "none":
            continue
        a = agg[k]
        base = agg.get((tkey, res, depth, "none"))
        e = {"title_key": tkey, "title": a["title"], "res": res, "depth": depth, "aa": aa,
             "fps": a["fps"], "noaa_fps": base["fps"] if base else None, "ratio": None,
             "retained_pct": None, "retained_text": None, "cost_pct": None, "flag": None, "why": None}
        if not base:
            e["why"] = ("no no-AA cell from an AA round of this dataset (the 0.1.86 matrix is a "
                        "different ICD build and is never used as the baseline)")
        else:
            diffs = sorted({d for x in a["cells"] for y in base["cells"] for d in stack_diff(x, y)})
            if diffs:
                e["why"] = "not the same stack: " + ", ".join(diffs)
            else:
                e["ratio"] = a["fps"] / base["fps"]
                e["retained_pct"] = e["ratio"] * 100
                e["cost_pct"] = 100 - e["retained_pct"]
                e["retained_text"] = keep_side(e["retained_pct"], 100.0) + "%"
                pair = [shot_at.get((tkey, res, depth, x)) for x in ("none", aa)]
                if all(pair) and any(p["check"]["verdict"] == "SUSPECT" for p in pair):
                    see = ("the matched screenshot here is SUSPECT (not the rendered frame), so "
                           "nothing in these files can settle it")
                elif all(pair):
                    see = "the matched screenshots decide (see the screenshot index)"
                elif tkey in shot_titles:
                    see = ("no matched screenshot pair at this resolution and depth - only a "
                           "screenshot can decide")
                else:
                    see = "no matched screenshot of this title was taken - only a screenshot can decide"
                if e["retained_pct"] > 100:
                    e["flag"] = f"FASTER than no-AA: noise, or AA that never reached the card; {see}"
                elif e["retained_pct"] >= FREE_AA_PCT:
                    e["flag"] = ("costs under 3%: fps alone cannot tell this from AA that never "
                                 f"reached the card (or a CPU-bound cell); {see}")
            gd = {x["granted_depth"] for x in a["cells"] + base["cells"]} - {None}
            if len(gd) > 1:
                e["why"] = (e["why"] + "; " if e["why"] else "") + \
                    f"the no-AA and AA rows were granted different colour depths ({sorted(gd)})"
        aa_cost.append(e)

    vs_pub = compare_published(agg, targets) if targets else []
    vs_pub.sort(key=lambda e: cell_sort((e["title_key"], e["res"], e["depth"]))
                + (AA_LEVELS.index(e["aa"]), str(e["published_depth"])))
    amerlin = same_box_other_driver(agg, targets) if targets else []
    amerlin.sort(key=lambda e: cell_sort((e["title_key"], e["res"], e["depth"])))

    # ---- what is not measured, and why ------------------------------------ #
    rounds_by_level = {}
    for rnd in rounds:
        rounds_by_level.setdefault(AA_OF_CFG.get(rnd["cfg"]), []).append(rnd)
    expected = []
    for name, (title, res, depth) in plan_by_name.items():
        if not str(name).endswith("_warm"):
            k = (title, res, depth)
            if k not in expected:
                expected.append(k)
    for c in cells:
        k = (c["title_key"], c["res"], c["depth"])
        if k not in expected and None not in k:
            expected.append(k)
    for lvl in attempts_by_level.values():
        for k in lvl:
            if k not in expected and None not in k:
                expected.append(k)
    expected.sort(key=cell_sort)
    title_names = dict(FRIENDLY)
    for c in cells:
        title_names[c["title_key"]] = c["title"]
    not_measured = []
    for aa in AA_LEVELS:
        for k in expected:
            if (k[0], k[1], k[2], aa) in agg:
                continue
            rs = rounds_by_level.get(aa) or []
            if not rs:
                reason = f"no cfg {CFG_OF_AA[aa]} round in this dataset"
            else:
                reasons = list(attempts_by_level.get(aa, {}).get(k) or [])
                if not reasons:
                    reasons = [not_reached_reason(r["rj"]) for r in rs]
                reason = " | ".join(dict.fromkeys(reasons))
            not_measured.append({"title_key": k[0], "title": title_names.get(k[0], k[0]),
                                 "res": k[1], "depth": k[2], "aa": aa, "reason": reason})

    # published cells (exact AA level, plain 16/32-bit) that this dataset has no cell for
    pub_uncovered = []
    if targets:
        by_title = {t.get("title"): t for t in targets.get("titles") or []}
        for tkey, ptitle in PUBLISHED_TITLE.items():
            for pc in (by_title.get(ptitle) or {}).get("cells") or []:
                aa = AA_OF_FSAA.get(str(pc.get("fsaa")).strip())
                if aa is None or str(pc.get("depth")) not in ("16", "32") or pc.get("metric", "fps") != "fps":
                    continue
                depth = int(pc["depth"])
                if (tkey, pc.get("res"), depth, aa) in agg:
                    continue
                best = pc.get("best_credible") or pc.get("primary_target") or pc.get("like_for_like_target")
                if not best or not fnum(best.get("value")):
                    continue
                pub_uncovered.append({
                    "title_key": tkey, "published_title": ptitle, "res": pc.get("res"), "depth": depth,
                    "aa": aa, "best": {"value": fnum(best.get("value")), "src": best.get("src"),
                                       "cpu_class": best.get("cpu_class")},
                    "reason": ("planned - see not_measured" if (tkey, pc.get("res"), depth) in expected
                               else "not in the AA round's cell list")})
        pub_uncovered.sort(key=lambda e: cell_sort((e["title_key"], e["res"], e["depth"]))
                           + (AA_LEVELS.index(e["aa"]),))

    # ---- titles with no published number ---------------------------------- #
    no_pub = []
    present = {c["title_key"] for c in cells} | {k[0] for k in expected}
    npn = {e.get("title"): e for e in (targets or {}).get("no_published_number") or []}
    for tkey, name in NO_PUBLISHED.items():
        if tkey not in present:
            continue
        e = {"title_key": tkey, "title": title_names.get(tkey, name), "published": None,
             "targets_note": (npn.get(name) or {}).get("target"), "context": []}
        if tkey in CONTEXT_TITLE and targets:
            ctitle, why = CONTEXT_TITLE[tkey]
            for t in targets.get("titles") or []:
                if t.get("title") != ctitle:
                    continue
                for pc in t.get("cells") or []:
                    for role, k, rname in ROLES:
                        r = ref_info(pc, pc.get(k), role)
                        if r and not any(x["src"] == r["src"] and x["value"] == r["value"] for x in e["context"]):
                            r.update({"game": ctitle, "res": pc.get("res"), "depth": pc.get("depth"),
                                      "fsaa": pc.get("fsaa"), "why_context_only": why})
                            e["context"].append(r)
        no_pub.append(e)

    # ---- provenance: the box and the stack -------------------------------- #
    rep = [c for c in cells if c["reported"]]
    stack = build_stack(cells)
    box = build_box(rounds, rep)
    stamps = sorted(c["stamp"] for c in rep if c["stamp"])

    rounds_out = []
    for rnd in rounds:
        rj = rnd["rj"]
        n_ok = sum(1 for c in cells if c["round"] == rnd["dir"].name and c["reported"])
        rounds_out.append({
            "dir": shown_path(rnd["dir"]), "name": rnd["dir"].name, "cfg": rnd["cfg"],
            "aa": AA_OF_CFG.get(rnd["cfg"]), "label": rj.get("label"),
            "driver_label": DRIVER_LABEL.get(rnd["cfg"]), "host": rj.get("host"),
            "started": rj.get("started"), "finished": rj.get("finished"), "updated": rj.get("updated"),
            "stopped": rj.get("stopped"), "state": round_state(rj),
            "cells_attempted": sum(1 for a in rnd["attempts"] if not a["warm"]),
            "cells_reported": n_ok,
            "warmups": sum(1 for a in rnd["attempts"] if a["warm"]),
            "diag": {"before": rj.get("diag_before"), "arm": rj.get("arm"),
                     "disarm": rj.get("disarm"), "after": rj.get("diag_after")},
            "shots": rj.get("shots"),
        })

    for c in cells:
        c.pop("_versions", None)
    for s in shots:
        s.pop("_abs", None)
    agg_out = [{"title_key": k[0], "title": a["title"], "res": k[1], "depth": k[2], "aa": k[3],
                "fps": a["fps"], "n": a["n"], "values": a["values"], "lanes": a["lanes"],
                "depth_note": a["depth_note"], "flags": a["own_flags"]}
               for k, a in sorted(agg.items(), key=lambda kv: cell_sort(kv[0]) + (AA_LEVELS.index(kv[0][3]),))]

    return {
        "generated_by": "scripts/benchmarks/v56k_dataset.py",
        "paths": "relative to the repository root when inside it, else absolute",
        "inputs": {"rounds": [shown_path(r["dir"]) for r in rounds],
                   "targets": shown_path(targets_path) if targets_path else None,
                   "matrix_0186": shown_path(matrix_dir) if matrix_dir else None,
                   "plan": shown_path(plan_path) if plan_path else None,
                   "plan_problem": plan_problem},
        "data_window": {"first": stamps[0] if stamps else None, "last": stamps[-1] if stamps else None},
        "driver_labels": {AA_OF_CFG[c]: DRIVER_LABEL[c] for c in sorted(AA_OF_CFG)},
        "box": box, "stack": stack, "rounds": rounds_out,
        "cells": cells, "measured": agg_out, "warmups": warmups,
        "aa_cost": aa_cost, "vs_published": vs_pub, "same_box_amigamerlin": amerlin,
        "no_published": no_pub,
        "matrix_0186": load_matrix(matrix_dir, agg) if matrix_dir else None,
        "shots": shots, "shots_missing": shots_missing,
        "not_measured": not_measured, "published_not_covered": pub_uncovered,
        "published_rules": (targets or {}).get("rules"),
        "published_box": (targets or {}).get("box"),
    }


def build_stack(cells):
    stack = {"icd": [], "glide3x": [], "glide2x": [], "kernel": [], "warnings": [], "notes": []}
    icd, glide, g2, kern = {}, {}, {}, {}
    for c in cells:
        if not c["reported"]:
            continue
        if c["icd_in_path"] and c["icd_md5"]:
            e = icd.setdefault(c["icd_md5"], {"md5": c["icd_md5"], "version": c["icd_version"],
                                              "known_as": known_as(c["icd_md5"]), "lanes": set(), "rows": 0})
            e["lanes"].add(c["lane"])
            e["rows"] += 1
        if c["glide3x_md5"]:
            e = glide.setdefault(c["glide3x_md5"], {"md5": c["glide3x_md5"], "known_as": known_as(c["glide3x_md5"]),
                                                    "rows": 0})
            e["rows"] += 1
        if c["icd_in_path"] is False and c["glide2x_md5"]:
            e = g2.setdefault(c["glide2x_md5"], {"md5": c["glide2x_md5"], "known_as": known_as(c["glide2x_md5"]),
                                                 "lanes": set(), "rows": 0})
            e["lanes"].add(c["lane"])
            e["rows"] += 1
        kk = kernel_key(c["kernel"])
        if kk:
            k = dict(c["kernel"])
            if k.get("source") == "versions.json":
                k["known_as"] = [x for x in (known_as(k.get("vcr_miniport")), known_as(k.get("vcr_display"))) if x]
            e = kern.setdefault(kk, dict(k, rows=0))
            e["rows"] += 1
        if "AmigaMerlin glide3x" in c["engine"] and (known_as(c["glide3x_md5"]) or "").startswith("our "):
            note = ("the engine column's text says 'over AmigaMerlin glide3x' (v56k_bench's static lane "
                    "label when these rows were written); the glide3x md5 names "
                    f"{known_as(c['glide3x_md5'])} - the md5 is the identity")
            if note not in stack["notes"]:
                stack["notes"].append(note)
    for d, name in ((icd, "icd"), (glide, "glide3x"), (g2, "glide2x"), (kern, "kernel")):
        for e in d.values():
            if isinstance(e.get("lanes"), set):
                e["lanes"] = sorted(e["lanes"])
            stack[name].append(e)
    if len(icd) > 1:
        stack["warnings"].append(f"more than one ICD build in the reported rows ({len(icd)}): "
                                 "the rows do not all describe the same driver")
    if len(glide) > 1:
        stack["warnings"].append(f"more than one glide3x build in the reported rows ({len(glide)})")
    if len(kern) > 1:
        stack["warnings"].append(f"more than one kernel driver identity in the reported rows ({len(kern)})")
    if not kern:
        stack["notes"].append("no kernel identity recorded: round.json carries none and no versions.json "
                              "names vcrmp/vcrdd")
    return stack


def build_box(rounds, rep):
    """The box as the reported rows recorded it. More than one value for a
    field is not smoothed over: it is listed, and warned about."""
    def distinct(vals):
        out = []
        for v in vals:
            if v not in (None, "") and v not in out:
                out.append(v)
        return out
    vers = [c.get("_versions") or {} for c in rep]
    box = {
        "host": distinct(r["rj"].get("host") for r in rounds),
        "hostname": distinct(v.get("hostname") for v in vers),
        "cpu": distinct(f"{v['cpu']} at {v.get('cpu_mhz') or '?'} MHz" for v in vers if v.get("cpu"))
        or distinct(f"{c['cpu_mhz']} MHz" for c in rep if c.get("cpu_mhz")),
        "os": distinct(c.get("os_build") for c in rep),
        "agent_ver": distinct(c.get("agent_ver") for c in rep),
        "gpu": distinct(" ".join(x for x in (c.get("driver_pkg"), c.get("driver_ver")) if x) for c in rep),
        "warnings": [],
    }
    for k in ("host", "hostname", "cpu", "os", "gpu"):
        if len(box[k]) > 1:
            box["warnings"].append(f"more than one {k} in the reported rows: {box[k]}")
    return box


# --------------------------------------------------------------------------- #
# Markdown
# --------------------------------------------------------------------------- #

def md_link(path_shown, md_dir, text):
    p = Path(path_shown)
    if not p.is_absolute():
        p = REPO / p
    try:
        rel = os.path.relpath(p, md_dir)
    except ValueError:
        rel = str(p)
    return f"[{text}]({rel.replace(os.sep, '/').replace(' ', '%20')})"


def cell_label(res, depth):
    return f"{res}x{depth}"


def cs(x):
    """Free text made safe for a Markdown table cell."""
    return str(x).replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def render_markdown(ds, md_dir=None):
    md_dir = Path(md_dir or Path.cwd()).resolve()
    L = []
    w = L.append
    w("<!-- GENERATED by scripts/benchmarks/v56k_dataset.py - do not hand-edit -->")
    w(f"<!-- rounds: {', '.join(ds['inputs']['rounds'])} ; targets: {ds['inputs']['targets']} -->")
    w("")
    w("# Voodoo 5 6000: anti-aliasing rounds and the published numbers")
    w("")

    # ---- provenance ---------------------------------------------------- #
    w("## Provenance")
    w("")
    box = ds["box"]
    host = ", ".join(box.get("host") or []) or "unknown"
    w(f"- **Box:** {host}"
      + (f" ({', '.join(box['hostname'])})" if box.get("hostname") else "")
      + (f"; CPU {'; '.join(box['cpu'])}" if box.get("cpu") else "")
      + (f"; {'; '.join(box['os'])}" if box.get("os") else "")
      + (f"; agent {', '.join(box['agent_ver'])}" if box.get("agent_ver") else "") + ".")
    pb = ds.get("published_box") or {}
    if pb.get("card"):
        w(f"- **Card (targets.json):** {pb['card']}. Display: {pb.get('display', 'not recorded')}.")
    if box.get("gpu"):
        w(f"- **Display driver recorded on the rows:** {'; '.join(box['gpu'])}.")
    st = ds["stack"]
    w("- **Driver files, by md5** (the identity; a lane's text is not):")
    for e in st["icd"]:
        w(f"  - OpenGL ICD `{e['md5']}`"
          + (f" = {e['version']}" if e.get("version") else "")
          + (f" ({e['known_as']})" if e.get("known_as") else " (not in this generator's table of known builds)")
          + f": {e['rows']} reported row(s), lane(s) {', '.join(f'`{x}`' for x in e['lanes'])}.")
    if not st["icd"]:
        w("  - OpenGL ICD: no reported row went through an ICD.")
    for e in st["glide3x"]:
        w(f"  - glide3x `{e['md5']}`"
          + (f" ({e['known_as']})" if e.get("known_as") else " (not in this generator's table of known builds)")
          + f": {e['rows']} reported row(s).")
    for e in st["glide2x"]:
        w(f"  - glide2x `{e['md5']}`" + (f" ({e['known_as']})" if e.get("known_as") else "")
          + f": the Glide-lane rows ({', '.join(e['lanes'])}), {e['rows']} row(s).")
    for e in st["kernel"]:
        if e.get("source") == "round.json":
            w(f"  - kernel (round.json): `{json.dumps(e.get('value'))}`, {e['rows']} row(s).")
        else:
            w(f"  - kernel (versions.json; round.json records none): vcrmp.sys `{e.get('vcr_miniport')}`, "
              f"vcrdd.dll `{e.get('vcr_display')}`"
              + (f" ({'; '.join(e['known_as'])})" if e.get("known_as") else "")
              + (f"; display class: {e['driver']}" if e.get("driver") else "") + f"; {e['rows']} row(s).")
    for x in st["notes"]:
        w(f"  - note: {x}")
    for x in st["warnings"] + box.get("warnings", []):
        w(f"- **WARNING: {x}**")
    dw = ds["data_window"]
    if dw["first"]:
        w(f"- **When:** the reported rows' CSV stamps run from {dw['first']} to {dw['last']}.")
    rep = [c for c in ds["cells"] if c["reported"]]
    vs_on = [c for c in rep if c["vsync_off"] is False]
    vs_unk = [c for c in rep if c["vsync_off"] is None]
    if rep and not vs_on and not vs_unk:
        w(f"- **Vsync:** off on every reported row (`{VSYNC_OFF_MARK}` in the run's environment), "
          "as on the published numbers. The box itself stays vsync on.")
    else:
        if vs_on:
            w(f"- **WARNING: {len(vs_on)} reported row(s) ran with vsync ON** - not comparable with the "
              "published (vsync off) numbers: " + ", ".join(f"{c['round']}/{c['name']}" for c in vs_on))
        if vs_unk:
            w(f"- **{len(vs_unk)} reported row(s) do not record the vsync state:** "
              + ", ".join(f"{c['round']}/{c['name']}" for c in vs_unk))
    aav = sorted({c["aa_verified"] or "not recorded" for c in rep})
    w(f"- **AA setting on each row:** `aa_verified` = {', '.join(f'`{x}`' for x in aav)}. A value that "
      "reads back from the registry is not a card that anti-aliases - the AA-cost table and the matched "
      "screenshots are the evidence.")
    sets = sorted({" ".join(c["settings"]) for c in rep if c["settings"]})
    for s in sets:
        who = sorted({c["title"] for c in rep if " ".join(c["settings"]) == s})
        w(f"- **Pinned on the rows:** `{s}` ({', '.join(who)}), as the round's cell plan passes it to "
          "v56k_bench.")
    nwarm = len(ds["warmups"])
    if nwarm:
        w(f"- **Warm-ups:** {nwarm} warm-up run(s) (cells named `*_warm`) discarded - a cold first run "
          "reads low - and never reported.")
    pp = ds["inputs"].get("plan_problem")
    if pp:
        w(f"- **WARNING: {pp}** - cells the rounds never attempted cannot be named as not measured.")
    bad_shots = [s for s in ds["shots"] if s["check"]["verdict"] == "SUSPECT"]
    if bad_shots:
        w(f"- **WARNING: {len(bad_shots)} of {len(ds['shots'])} screenshot(s) are SUSPECT - not the "
          "rendered frame (blank, garbage read-back, or identical to no-AA)**: "
          + ", ".join(f"{s['game']} {cell_label(s['res'], s['depth'])} {s['aa']}" for s in bad_shots)
          + ". The capture tool counted them as successful captures; they cannot show what "
          "anti-aliasing looks like. See *Screenshots*.")
    w("")
    w("### Rounds (one AA setting per clean boot)")
    w("")
    w("| cfg | the driver's label | directory | started | finished | rows reported | state |")
    w("|---|---|---|---|---|--:|---|")
    for r in ds["rounds"]:
        state = r["state"]
        if r["stopped"] or not r["finished"]:
            state = f"**{state}**"
        w(f"| {r['cfg']} | {r['driver_label'] or '?'} | `{r['name']}` | {r['started'] or '–'} | "
          f"{r['finished'] or '–'} | {r['cells_reported']} of {r['cells_attempted']} attempted | {cs(state)} |")
    w("")
    for r in ds["rounds"]:
        dg = r["diag"]
        bits = []
        if r["aa"] not in (None, "none"):
            arm = dg.get("arm") or {}
            bits.append("SliAA armed and read back" if arm.get("ok") is True
                        else f"**SliAA arm NOT confirmed ({arm or 'not recorded'})**")
        dis = dg.get("disarm")
        if dis is not None:
            bits.append("disarmed + cfg 5 restored, read back" if dis.get("ok")
                        else f"**disarm read-back MISMATCH: {dis}**")
        elif r["aa"] not in (None, "none"):
            bits.append("no disarm recorded (the box stopped answering, or the round is still running)")
        if isinstance(dg.get("after"), dict) and dg["after"]:
            bits.append("Diag after the round: " + ", ".join(f"{k}={v}" for k, v in dg["after"].items()))
        if bits:
            w(f"- cfg {r['cfg']} (`{r['name']}`): " + "; ".join(bits) + ".")
    w("")

    # ---- the fps grid ---------------------------------------------------- #
    w("## Average fps, by title")
    w("")
    all_off = bool(rep) and all(c["vsync_off"] is True for c in rep)
    w("Rows are resolution x colour depth, columns the anti-aliasing level, all 4 chips. "
      "The columns are the driver's own settings: "
      + "; ".join(f"**{aa}** = {ds['driver_labels'][aa]}" for aa in AA_LEVELS) + ". "
      "A dash is a cell with no result; every one is listed with its reason under *Not measured*. "
      + ("Vsync off. " if all_off else "Vsync: NOT off on every row - see the notes. ")
      + "Average fps, one decimal.")
    w("")
    meas = ds["measured"]
    titles = []
    for m in meas:
        if m["title_key"] not in titles:
            titles.append(m["title_key"])
    for n in ds["not_measured"]:
        if n["title_key"] not in titles and n["title_key"]:
            titles.append(n["title_key"])
    titles.sort(key=title_rank)
    grid = {(m["title_key"], m["res"], m["depth"], m["aa"]): m for m in meas}
    tname = {}
    for c in ds["cells"]:
        tname.setdefault(c["title_key"], c["title"])
    for n in ds["not_measured"]:
        tname.setdefault(n["title_key"], n["title"])
    for tkey in titles:
        lanes = sorted({c["lane"] for c in ds["cells"] if c["title_key"] == tkey and c["reported"]})
        w(f"### {tname.get(tkey, tkey)} (`{tkey}`)" + (f" - lane {', '.join(f'`{x}`' for x in lanes)}" if lanes else ""))
        w("")
        w("| cell | none | 2x | 4x | 8x | notes |")
        w("|---|--:|--:|--:|--:|---|")
        keys = sorted({(m["res"], m["depth"]) for m in meas if m["title_key"] == tkey}
                      | {(n["res"], n["depth"]) for n in ds["not_measured"] if n["title_key"] == tkey},
                      key=lambda rd: (res_pixels(rd[0]), rd[1] or 0))
        for res, depth in keys:
            vals, notes = [], []
            for aa in AA_LEVELS:
                m = grid.get((tkey, res, depth, aa))
                vals.append(f1(m["fps"]) if m else "–")
                if m and m["n"] > 1:
                    notes.append(f"{aa}: median of {m['n']} ({' / '.join(f1(v) for v in m['values'])})")
                for flag in (m or {}).get("flags") or []:
                    notes.append(f"{aa}: {flag}")
            w(f"| {cell_label(res, depth)} | " + " | ".join(vals) + f" | {cs('; '.join(notes))} |")
        w("")

    # ---- AA cost ------------------------------------------------------- #
    w("## What anti-aliasing costs (same stack, no-AA cell from the cfg 5 round)")
    w("")
    if not ds["aa_cost"]:
        w("No AA cell is measured yet, so no cost can be stated.")
        w("")
    else:
        w("| title | cell | AA | fps | no-AA fps | retained | note |")
        w("|---|---|---|--:|--:|--:|---|")
        for e in ds["aa_cost"]:
            if e["ratio"] is None:
                w(f"| {cs(e['title'])} | {cell_label(e['res'], e['depth'])} | {e['aa']} | {f1(e['fps'])} | "
                  f"{f1(e['noaa_fps'])} | – | not computed: {cs(e['why'])} |")
            else:
                note = e["flag"] or ""
                if e.get("why"):
                    note = (note + "; " if note else "") + e["why"]
                w(f"| {cs(e['title'])} | {cell_label(e['res'], e['depth'])} | {e['aa']} | {f1(e['fps'])} | "
                  f"{f1(e['noaa_fps'])} | {e['retained_text']} | {cs(note)} |")
        w("")
        w(f"*retained* = AA fps / no-AA fps. A level that keeps {FREE_AA_PCT:.0f}% or more is flagged: "
          "anti-aliasing costs fill rate by construction, so near-free AA is either a CPU-bound cell or "
          "AA that never reached the card, and only the matched screenshot tells them apart.")
        w("")

    # ---- versus published ------------------------------------------------ #
    w("## Against the published Voodoo 5 6000 numbers")
    w("")
    w("From `perf_1205/targets.json`, the fact-checked reference set. Matching is strict: the AA level "
      "must be the same (none against FSAA 0, 2x against 2, ...), and a published cell whose AA is not "
      "stated or mixed is never used; the colour depth must be the same - a 16-bit cell is never "
      "compared with a 32-bit one. A published depth that is not stated, inferred or post-filtered is "
      "shown but marked **NOT LIKE-FOR-LIKE**, as is a cell of ours whose driver granted a different "
      "depth than was requested. Roles (targets.json): *like-for-like* = the best usable row that ran "
      "our demo; *fair target* = the best usable row from a same, comparable or slower host, or any "
      "host where the cell is fill-bound; *best credible* = the best usable row from any host. CPU class "
      "is the published host against this box's CPU. Every published number is vsync off.")
    w("")
    if not ds["vs_published"]:
        w("No measured cell has a published counterpart at the same AA level and depth.")
        w("")
    else:
        w("| title | cell | AA | ours | role | published | source | host CPU (class) | demo | result |")
        w("|---|---|---|--:|---|--:|---|---|---|---|")
        for e in ds["vs_published"]:
            seen = {}
            for role, _, rname in ROLES:
                r = e[role]
                if not r:
                    continue
                ident = (r["src"], r["value"])
                if ident in seen:
                    seen[ident][1].append(rname)
                    continue
                seen[ident] = (role, [rname])
            for ident, (role, rnames) in seen.items():
                r = e[role]
                d = e["delta_pct"][role]
                src = cs(f"{r['src']}" + (f" - {r['srcname']}" if r.get("srcname") else ""))
                if r.get("url"):
                    src = f"[{src}]({r['url'].replace('|', '%7C').replace(' ', '%20')})"
                if r.get("driver"):
                    src += f"; driver: {cs(r['driver'])}"
                if r.get("fact_check"):
                    src += f" ({cs(r['fact_check'])})"
                cpu = cs((r.get("cpu") or "not stated") + f" ({r.get('cpu_class') or 'unknown'})")
                res_txt = f"**{word(e['ours'], r['value'])}** {pct_signed(d)}"
                if e["flags"]:
                    res_txt = "NOT LIKE-FOR-LIKE (" + cs("; ".join(e["flags"])) + "): " + res_txt
                pd = e["published_depth"]
                cell = cell_label(e["res"], e["depth"]) + ("" if str(pd) == str(e["depth"])
                                                           else f" (published depth `{cs(pd)}`)")
                w(f"| {cs(e['title'])} | {cell} | {e['aa']} | {keep_side(e['ours'], r['value'])} | "
                  f"{', '.join(rnames)} | {r['value']:g} | {src} | {cpu} | {cs(r.get('demo') or 'not stated')} | "
                  f"{res_txt} |")
        w("")

    if ds["same_box_amigamerlin"]:
        w("### The same box on AmigaMerlin's driver (context: a different driver stack, no AA)")
        w("")
        w("Recorded on this box with AmigaMerlin's driver (targets.json `amigamerlin_124_all`). Same CPU "
          "and card; a different driver, so context, not a published target.")
        w("")
        w("| title | cell | ours (no AA) | AmigaMerlin on this box | result | their note |")
        w("|---|---|--:|--:|---|---|")
        for e in ds["same_box_amigamerlin"]:
            res_txt = f"**{word(e['ours'], e['amigamerlin'])}** {pct_signed(e['delta_pct'])}"
            if e["flags"]:
                res_txt = "NOT LIKE-FOR-LIKE (" + cs("; ".join(e["flags"])) + "): " + res_txt
            w(f"| {cs(e['title'])} | {cell_label(e['res'], e['depth'])} | {keep_side(e['ours'], e['amigamerlin'])} | "
              f"{e['amigamerlin']:g} | {res_txt} | "
              f"{cs(e['note'] or '')} ({cs(e['evidence'] or 'no evidence path')}) |")
        w("")

    if ds["no_published"]:
        w("## Titles with no published Voodoo 5 6000 number")
        w("")
        for e in ds["no_published"]:
            w(f"- **{e['title']}** (`{e['title_key']}`): no published Voodoo 5 6000 number exists."
              + (f" targets.json: {e['targets_note']}" if e.get("targets_note") else ""))
            for r in e["context"]:
                w(f"  - {r['why_context_only']}: {r['game']} {r['value']:g} fps, "
                  f"{r['src']}" + (f" ({r['srcname']})" if r.get("srcname") else "")
                  + f", res {r['res']}, depth {r['depth']}, AA {r['fsaa']}, CPU {r.get('cpu') or 'not stated'} "
                  f"({r.get('cpu_class') or 'unknown'}), test: {r.get('test') or 'not stated'}"
                  + (f", settings: {r['settings']}" if r.get("settings") else "")
                  + (f" - {r['url']}" if r.get("url") else ""))
        w("")

    if ds.get("matrix_0186") is not None:
        mx = ds["matrix_0186"]
        m_icd = sorted({x for e in mx for x in e["icd_md5"]})
        d_icd = sorted(e["md5"] for e in ds["stack"]["icd"])
        names = [known_as(x) or f"md5 {x[:8]}" for x in m_icd]
        w("## Context: an earlier no-AA matrix")
        w("")
        same = bool(m_icd) and m_icd == d_icd
        w(f"`{ds['inputs']['matrix_0186']}`, no AA, OpenGL rows through "
          f"{', '.join(names) or 'no recorded ICD'}: "
          + ("the same ICD build as this dataset. " if same else "NOT this dataset's ICD build. ")
          + "Context only: it is never a baseline for the AA cost above.")
        w("")
        if not mx:
            w("No reported row in that directory.")
        else:
            w("| title | cell | that matrix | this dataset, no AA | this dataset against it |")
            w("|---|---|--:|--:|---|")
            for e in mx:
                mv = f1(e["fps"]) + (f" (median of {e['n']}: {' / '.join(f1(v) for v in e['values'])}; "
                                     f"runs spread {f1(e['spread_pct'])}% - one run of this title is not "
                                     f"a stable number)" if e["n"] > 1 else "")
                ch = "–" if e["change_pct"] is None else (
                    f"{'higher' if e['change_pct'] > 0 else 'lower' if e['change_pct'] < 0 else 'same'} "
                    f"{pct_signed(e['change_pct'])}")
                w(f"| {cs(e['title'])} | {cell_label(e['res'], e['depth'])} | {mv} | "
                  f"{f1(e['this_dataset_noaa_fps'])} | {ch} |")
        w("")

    # ---- screenshots ---------------------------------------------------- #
    w("## Screenshots: matched frames, AA levels side by side")
    w("")
    w("Each capture is the engine's own screenshot of the same demo frame (v56k_shots.py: a fixed frame "
      "count into the demo, lossless, our ICD), so the columns of a row should differ only in "
      "anti-aliasing - IF the capture is the rendered frame. Each one is checked from the lossless TGA "
      "beside it against the no-AA capture of the same frame (blank, byte-identical, edge gradient, "
      "black area); a capture that fails is marked **SUSPECT** and is not evidence of anything.")
    w("")
    if not ds["shots"]:
        w("No screenshot in any round yet (see *Not measured* for why).")
        w("")
    else:
        games = []
        for s in ds["shots"]:
            if s["game"] not in games:
                games.append(s["game"])
        for g in games:
            mine = [s for s in ds["shots"] if s["game"] == g]
            name = tname.get(SHOT_GAME_KEY.get(g), g)
            w(f"### {name} (`{g}`)")
            w("")
            w("| resolution | none | 2x | 4x | 8x |")
            w("|---|---|---|---|---|")
            for res, depth in sorted({(s["res"], s["depth"]) for s in mine},
                                     key=lambda rd: (res_pixels(rd[0]), rd[1])):
                row = []
                for aa in AA_LEVELS:
                    hit = [s for s in mine if s["res"] == res and s["depth"] == depth and s["aa"] == aa]
                    row.append(" ".join(md_link(s["path"], md_dir, f"cfg {s['cfg']}") + SHOT_MARK.get(
                        s["check"]["verdict"], "") for s in hit) or "–")
                w(f"| {cell_label(res, depth)} | " + " | ".join(row) + " |")
            other = [s for s in mine if s["aa"] not in AA_LEVELS]
            for s in other:
                w(f"- also: {md_link(s['path'], md_dir, s['path'])} (cfg {s['cfg']}, not a 4-chip AA level)")
            for s in mine:
                if s["check"]["verdict"] in ("SUSPECT", "not checked"):
                    w(f"- {cell_label(s['res'], s['depth'])} {s['aa']} (cfg {s['cfg']}): "
                      f"**{s['check']['verdict']}** - {'; '.join(s['check']['why'])}")
            w("")

    # ---- not measured ------------------------------------------------------ #
    w("## Not measured, with the reason")
    w("")
    nm = ds["not_measured"]
    if not nm:
        w("None: every planned cell has a result at every AA level.")
    else:
        groups = {}
        for n in nm:
            groups.setdefault((n["aa"], n["reason"]), []).append(n)
        for aa in AA_LEVELS:
            for (gaa, reason), items in groups.items():
                if gaa != aa:
                    continue
                per = {}
                for n in items:
                    per.setdefault(n["title"] or n["title_key"], []).append(cell_label(n["res"], n["depth"]))
                cells_txt = "; ".join(f"{t} {', '.join(v)}" for t, v in per.items())
                w(f"- **{aa}** ({ds['driver_labels'][aa]}) - {reason}: {cells_txt}")
    sm = ds["shots_missing"]
    if sm:
        w("")
        w("Screenshots not taken:")
        w("")
        groups = {}
        for s in sm:
            groups.setdefault((s.get("aa"), s["reason"]), []).append(s)
        order = {aa: i for i, aa in enumerate(AA_LEVELS)}
        for (aa, reason), items in sorted(groups.items(), key=lambda kv: order.get(kv[0][0], len(order))):
            names = ", ".join(s.get("file") or f"{s['game']} {s['res']}x{s['depth']}" for s in items)
            w(f"- **{aa}** - {reason}: {names}")
    w("")
    if ds["published_not_covered"]:
        w("## Published cells this dataset has no cell for")
        w("")
        w("Exact-AA, plain 16/32-bit published cells with a usable target that no reported cell matches "
          "(best credible value shown).")
        w("")
        per = {}
        for e in ds["published_not_covered"]:
            per.setdefault((e["published_title"], e["reason"]), []).append(
                f"{cell_label(e['res'], e['depth'])} {e['aa']} ({e['best']['src']} {e['best']['value']:g})")
        for (t, reason), items in per.items():
            w(f"- **{t}** - {reason}: {', '.join(items)}")
        w("")
    return "\n".join(L).rstrip() + "\n"


# --------------------------------------------------------------------------- #

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--round", action="append", default=[], metavar="DIR",
                    help="a v56k_aa_round.py round directory (repeatable)")
    ap.add_argument("--targets", default=str(DEFAULT_TARGETS),
                    help="the published reference set (default: perf_1205/targets.json)")
    ap.add_argument("--out-md", help="write the Markdown here (default: stdout)")
    ap.add_argument("--out-json", help="write the JSON here")
    ap.add_argument("--matrix-0186", metavar="DIR",
                    help="the earlier no-AA matrix (ICD 0.1.86), shown as context only")
    ap.add_argument("--plan", default=str(DEFAULT_PLAN),
                    help="the round tool whose DEFAULT_CELLS name the planned cells")
    ap.add_argument("--no-plan", action="store_true",
                    help="name as not measured only the cells some round attempted")
    a = ap.parse_args(argv)
    if not a.round:
        ap.error("give at least one --round DIR")
    try:
        ds = build_dataset([Path(x) for x in a.round], Path(a.targets) if a.targets else None,
                           Path(a.matrix_0186) if a.matrix_0186 else None,
                           None if a.no_plan else Path(a.plan))
    except DatasetError as e:
        print(f"v56k_dataset: {e}", file=sys.stderr)
        return 2
    md_dir = Path(a.out_md).resolve().parent if a.out_md else Path.cwd()
    md = render_markdown(ds, md_dir)
    if a.out_json:
        Path(a.out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out_json).write_text(json.dumps(ds, indent=1, default=str) + "\n", encoding="utf-8")
    if a.out_md:
        Path(a.out_md).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out_md).write_text(md, encoding="utf-8")
    else:
        sys.stdout.write(md)
    n_rep = sum(1 for c in ds["cells"] if c["reported"])
    print(f"v56k_dataset: {len(ds['rounds'])} round(s), {n_rep} reported row(s), "
          f"{len(ds['vs_published'])} published comparison(s), {len(ds['not_measured'])} cell(s) not "
          f"measured, {len(ds['shots'])} screenshot(s)"
          + (f" -> {a.out_md}" if a.out_md else "") + (f", {a.out_json}" if a.out_json else ""),
          file=sys.stderr)
    for r in ds["rounds"]:
        if r["stopped"] or not r["finished"]:
            print(f"v56k_dataset: round {r['name']} (cfg {r['cfg']}): {r['state']}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
