"""v56k_dataset.py - the Voodoo 5 6000 AA rounds as an article-ready dataset.

Benchmark tables in an editorial piece are GENERATED, never hand-typed (the
v56k_article.py rule). These pin the honesty rules of the generator that turns
v56k_aa_round.py's round directories into the article's data:

  * a warm-up run is never a result;
  * a round that stopped early is reported, never hidden;
  * an AA cell is never compared with a no-AA published number (or 4x with 2x),
    and 16-bit never with 32-bit; an unstated published depth is shown but
    marked NOT LIKE-FOR-LIKE, as is a cell whose driver granted another depth;
  * the sign of a delta is kept, in the word and in the digits - a loss is never
    rounded into a tie;
  * every missing cell is named with its reason;
  * screenshots are grouped by game and resolution, AA levels side by side.

Synthetic round directories are built in tmp_path in the shape the real tools
write (round.json + one results.csv / versions.json / game log per cell). The
last test runs the generator over the REAL rounds when they exist.
"""
import csv
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
BENCH = REPO / "scripts" / "benchmarks"
REAL_ROUNDS = REPO / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "perf_1215" / "aa_rounds"
REAL_TARGETS = REPO / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "perf_1205" / "targets.json"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, BENCH / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def ds():
    return _load("v56k_dataset")


# --------------------------------------------------------------------------- #
# fixtures in the real tools' shape
# --------------------------------------------------------------------------- #

ICD = "d1bcbea3b8768bfad998438def1b7481"
ICD_OLD = "97ac2aae06e9d976af235614195add84"
GLIDE = "0fa2da0a996f4bb8bb10dd0522aed02f"
VCRMP = "a47e964cbc51541f80111b8d58f0e2aa"
VCRDD = "f8364ee63bf1341166534e4190058760"
LABEL = {5: "4chip-noaa", 6: "4chip-2xaa", 7: "4chip-4xaa", 8: "4chip-8xaa"}
CSV_COLS = ["stamp", "title", "engine", "api", "res", "width", "height", "colordepth", "aa_cfg",
            "chips", "samples", "aa_label", "avg_fps", "frames", "seconds", "gl_renderer", "gl_vendor",
            "mode_line", "pixelformat", "aa_verified", "game_exe", "game_size", "game_md5",
            "driver_pkg", "driver_ver", "glide3x_md5", "icd_md5", "os_build", "agent_ver", "gpu",
            "cpu_mhz", "mem_avail_mb", "mem_load_pct", "status", "notes"]
TITLES = {"quake3:retrogl": ("Quake III Arena", "opengl-cleanroom-0.1.89", "quake3-retrogl"),
          "quake2:retrogl": ("Quake II", "opengl-cleanroom-0.1.89", "quake2-retrogl"),
          "ut99:glide": ("Unreal Tournament 436", "glide", "ut99-glide"),
          "cs16": ("Counter-Strike 1.6", "opengl-icd", "cs16"),
          "serioussam2": ("Serious Sam - The Second Encounter", "opengl", "serioussam2-opengl"),
          "rtcw:retrogl": ("Return to Castle Wolfenstein", "opengl-cleanroom-0.1.89", "rtcw-retrogl")}


def cell(name, tkey, res, depth, fps, status="ok", notes="", icd=ICD, pixelformat="",
         log=None, vsync_off=True, vkey=None):
    return {"name": name, "title": tkey, "res": res, "depth": depth, "fps": fps, "status": status,
            "notes": notes, "icd": icd, "pixelformat": pixelformat, "log": log, "vsync_off": vsync_off,
            "vkey": vkey or tkey}


def write_tga(path, w, h, fn):
    """An uncompressed 24-bit TGA, the format the engines' screenshot command writes."""
    hdr = bytes([0, 0, 2]) + bytes(9) + bytes([w & 255, w >> 8, h & 255, h >> 8, 24, 0])
    px = bytearray()
    for y in range(h):
        for x in range(w):
            r, g, b = fn(x, y)
            px += bytes((b, g, r))
    Path(path).write_bytes(hdr + bytes(px))


def scene(x, y):          # a lit, textured-looking frame: blocks with edges
    v = 70 + 90 * ((x // 8 + y // 6) % 2) + (x * 3 + y) % 17
    return v, v, v


def scene_aa(x, y):       # the same frame with its block edges blended
    if x % 8 in (0, 7):
        v = 115 + (x * 3 + y) % 17
        return v, v, v
    return scene(x, y)


def noise(x, y):          # what a garbage read-back looks like
    return (x * 7919 + y * 104729) % 256, (x * 104729 + y * 7) % 256, (x * 31 + y * 17) % 256


def black(x, y):
    return 0, 0, 0


def make_round(tmp, dirname, cfg, cells, stopped=None, finished=True, shots=None, listed_shots=None,
               arm_ok=True, tgas=None):
    rdir = Path(tmp) / dirname
    rdir.mkdir(parents=True)
    rec = {"host": "192.168.1.124", "cfg": cfg, "label": LABEL[cfg], "started": "2026-12-15T09:55:05",
           "cells": [], "shots": None, "stopped": stopped, "updated": "2026-12-15T10:30:00",
           "diag_before": {"SliAA": 0, "SliAALive": 0}}
    if cfg in (6, 7, 8) and arm_ok is not None:
        rec["arm"] = {"SliAA": 1 if arm_ok else 0, "ok": arm_ok}
    for c in cells:
        title, api, tid = TITLES[c["title"]]
        w, h = c["res"].split("x")
        cdir = rdir / c["name"]
        cdir.mkdir()
        env = {True: "[env FX_GLIDE_SWAPINTERVAL=0]", False: "[env FX_GLIDE_SWAPINTERVAL=1]",
               None: ""}[c["vsync_off"]]
        row = {k: "" for k in CSV_COLS}
        row.update({"stamp": "2026-12-15T15:00:00Z", "title": title, "api": api,
                    "engine": f"{tid}.exe (test) {env}", "res": c["res"], "width": w, "height": h,
                    "colordepth": str(c["depth"]), "aa_cfg": str(cfg), "chips": "4",
                    "samples": {5: "1", 6: "2", 7: "4", 8: "8"}[cfg], "aa_label": LABEL[cfg],
                    "avg_fps": "" if c["fps"] is None else str(c["fps"]),
                    "pixelformat": c["pixelformat"], "aa_verified": "reg-readback-only",
                    "game_md5": "g" * 32, "driver_pkg": "vcr-kmd Voodoo 5 6000 (open driver)",
                    "driver_ver": "0.1.0.0", "glide3x_md5": GLIDE, "icd_md5": c["icd"],
                    "os_build": "Windows XP 5.1.2600 Service Pack 3", "agent_ver": "1.103.0",
                    "gpu": "vcr-kmd Voodoo 5 6000 (open driver)", "cpu_mhz": "2004",
                    "status": c["status"], "notes": c["notes"]})
        with open(cdir / "results.csv", "w", newline="") as fh:
            wr = csv.DictWriter(fh, fieldnames=CSV_COLS)
            wr.writeheader()
            wr.writerow(row)
        (cdir / "versions.json").write_text(json.dumps({
            "hostname": "NSC-TEST", "cpu": "AMD Athlon(tm) XP 2400+", "cpu_mhz": 2004,
            "titles": {c["vkey"]: {"engine": "test"}},
            "files": {"vcr_miniport": {"md5": VCRMP}, "vcr_display": {"md5": VCRDD}}}))
        if c["log"]:
            (cdir / f"{tid}_{c['res']}_{c['depth']}_cfg{cfg}.log").write_text(c["log"])
        rec["cells"].append({"name": c["name"], "title": c["title"], "res": c["res"], "depth": c["depth"],
                             "extra": [], "fps": c["fps"], "seconds": 40.0})
    if shots is not None:
        sdir = rdir / "shots"
        sdir.mkdir()
        for name in shots:
            (sdir / name).write_bytes(b"\x89PNG fake")
        for name, fn in (tgas or {}).items():
            write_tga(sdir / Path(name).with_suffix(".tga"), 64, 48, fn)
        rec["shots"] = {"files": sorted(set(shots) | set(listed_shots or [])), "tail": []}
    if finished:
        rec["finished"] = "2026-12-15T11:00:00"
    (rdir / "round.json").write_text(json.dumps(rec, indent=1))
    return rdir


def ref(value, src, cpu_class, demo):
    return {"value": value, "src": src, "cpu": f"{src} host", "cpu_class": cpu_class,
            "verdict": "confirmed", "l4l": demo, "ids": [1]}


def pcell(res, depth, fsaa, lfl=None, prim=None, best=None):
    rows = []
    for r in (lfl, prim, best):
        if r and not any(x["src"] == r["src"] and x["value"] == r["value"] for x in rows):
            rows.append({"value": r["value"], "src": r["src"], "srcname": f"{r['src']} review",
                         "url": f"https://example.invalid/{r['src']}", "cpu": r["cpu"],
                         "cpu_class": r["cpu_class"], "driver": "a 3dfx driver", "api": "OpenGL",
                         "test": "timedemo", "verdict": "confirmed", "usable": True,
                         "like_for_like": r["l4l"]})
    lt = None
    if lfl:
        lt = {k: v for k, v in lfl.items() if k != "l4l"}
    return {"metric": "fps", "res": res, "depth": depth, "fsaa": fsaa, "like_for_like_target": lt,
            "primary_target": prim, "best_credible": best, "rows": rows}


def write_targets(tmp):
    t = {
        "box": {"host": "192.168.1.124", "card": "Voodoo 5 6000 (test)", "display": "a CRT"},
        "rules": {"usable": "test"},
        "titles": [
            {"title": "Quake III Arena", "cells": [
                pcell("640x480", "32", "0", lfl=ref(125.0, "X86", "comparable", "same demo (four)")),
                pcell("640x480", "32", "4", lfl=ref(84.1, "X86", "comparable", "same demo (four)")),
                pcell("640x480", "32", "2", best=ref(143.8, "X86", "comparable", "same demo (four)")),
                pcell("640x480", "32", "n/s", best=ref(140.0, "ZZ", "unknown", "not named")),
                pcell("640x480", "32", "multi:2,4", best=ref(77.0, "MM", "unknown", "not named")),
                pcell("640x480", "16", "0", prim=ref(150.0, "VE", "much-slower", "demo not named")),
                pcell("800x600", "n/s", "0", prim=ref(90.0, "FS", "much-slower", "demo not named")),
                pcell("800x600", "32 (inferred)", "0", prim=ref(100.0, "PCW", "unknown", "demo not named")),
                pcell("1280x1024", "16", "0", best=ref(84.1, "VE", "much-slower", "demo not named")),
                # a reference with no number (a malformed row) is no reference - and no crash
                pcell("640x480", "32", "8", best=ref(None, "NUL", "unknown", "not named")),
                pcell("1600x1200", "32", "0", best=ref(None, "NUL", "unknown", "not named")),
            ], "amigamerlin_124_all": [
                {"res": "640x480", "depth": "32", "value": 115.0, "note": "cfg 5", "evidence": "plan:1411"}]},
            {"title": "Quake II", "cells": [
                pcell("800x600", "16", "0", lfl=ref(271.0, "ML21", "much-faster", "same demo (demo1.dm2)")),
            ]},
            {"title": "Half-Life", "cells": [
                pcell("n/s", "n/s", "n/s", prim=ref(119.0, "LTT", "comparable-slower", "route not built")),
            ]},
        ],
        "no_published_number": [
            {"title": "Counter-Strike 1.6", "api": "OpenGL", "target": "AmigaMerlin on .124: 52.7-54.5"},
            {"title": "Return to Castle Wolfenstein", "api": "OpenGL", "target": "AmigaMerlin + Wicked3D 91.9"},
        ],
    }
    p = Path(tmp) / "targets.json"
    p.write_text(json.dumps(t))
    return p


PLAN = '''
Q3NC = ["--cvar", "r_ext_compressed_textures=0"]
DEFAULT_CELLS = [
    ("q3_warm", "quake3:retrogl", "1024x768", 32, Q3NC),
    ("q3_640x32", "quake3:retrogl", "640x480", 32, Q3NC),
    ("q3_800x32", "quake3:retrogl", "800x600", 32, Q3NC),
    ("q2_800x16", "quake2:retrogl", "800x600", 16, []),
]
DEFAULT_SHOTS = {"games": "quake3", "res": "640x480,800x600", "depth": 32}
'''


def write_plan(tmp):
    p = Path(tmp) / "plan_round_tool.py"
    p.write_text(PLAN)
    return p


def build(ds, tmp, rounds, plan=False, matrix=None):
    return ds.build_dataset(rounds, write_targets(tmp), matrix, write_plan(tmp) if plan else None)


# --------------------------------------------------------------------------- #

def test_warmups_are_never_results(ds, tmp_path):
    """A cold first run reads ~8% low (perf_1215/README.md), so the round warms
    each title up first. That run - here deliberately the FASTEST number in the
    round - must never become a result, in the grid, the JSON or a comparison."""
    r5 = make_round(tmp_path, "cfg5_noaa", 5, [
        cell("q3_warm", "quake3:retrogl", "640x480", 32, 999.9),
        cell("q3_640x32", "quake3:retrogl", "640x480", 32, 110.0)])
    d = build(ds, tmp_path, [r5])
    assert [c["name"] for c in d["cells"]] == ["q3_640x32"]
    assert [w["name"] for w in d["warmups"]] == ["q3_warm"]
    assert [m["fps"] for m in d["measured"]] == [110.0]
    assert all(e["ours"] == 110.0 for e in d["vs_published"])
    md = ds.render_markdown(d, tmp_path)
    assert "999.9" not in md
    assert "1 warm-up run(s)" in md


def test_a_stopped_round_is_reported_never_hidden(ds, tmp_path):
    """An unattended AA round stops when the box stops answering (a frozen
    .124). The cells it never reached are not measured BECAUSE it stopped, and
    the article must say so rather than show a quietly shorter table."""
    why = "the agent stopped answering after q3_640x32 - the box has probably frozen"
    r7 = make_round(tmp_path, "cfg7_4x", 7, [cell("q3_640x32", "quake3:retrogl", "640x480", 32, 40.0)],
                    stopped=why, finished=False)
    d = build(ds, tmp_path, [r7], plan=True)
    (rnd,) = d["rounds"]
    assert rnd["stopped"] == why
    assert rnd["state"].startswith("STOPPED EARLY")
    nm = {(n["title_key"], n["res"], n["depth"], n["aa"]): n["reason"] for n in d["not_measured"]}
    assert why in nm[("quake3:retrogl", "800x600", 32, "4x")]
    assert why in nm[("quake2:retrogl", "800x600", 16, "4x")]
    md = ds.render_markdown(d, tmp_path)
    assert "STOPPED EARLY" in md and why in md
    # and the measured cell before the stop is still a result
    assert [(m["res"], m["aa"], m["fps"]) for m in d["measured"]] == [("640x480", "4x", 40.0)]


def test_an_aa_cell_is_never_compared_with_another_aa_level(ds, tmp_path):
    """targets.json holds 4x, 2x, no-AA, unstated and mixed FSAA rows for the
    same resolution. A 4x cell meets only the 4x row and the no-AA cell only
    the FSAA 0 row; an unstated ('n/s') or mixed ('multi:') AA row meets
    nothing."""
    r5 = make_round(tmp_path, "cfg5", 5, [cell("q3_640x32", "quake3:retrogl", "640x480", 32, 120.0)])
    r7 = make_round(tmp_path, "cfg7", 7, [cell("q3_640x32", "quake3:retrogl", "640x480", 32, 70.0)])
    r8 = make_round(tmp_path, "cfg8", 8, [cell("q3_640x32", "quake3:retrogl", "640x480", 32, 35.0)])
    d = build(ds, tmp_path, [r5, r7, r8])
    got = {(e["aa"], e["published_fsaa"]) for e in d["vs_published"] if e["res"] == "640x480"}
    # the 8x published cell carries no number, so the 8x cell meets nothing
    assert got == {("none", "0"), ("4x", "4")}
    ds.render_markdown(d, tmp_path)
    for e in d["vs_published"]:
        assert e["published_fsaa"] == ds.FSAA_OF_AA[e["aa"]]
    four = [e for e in d["vs_published"] if e["aa"] == "4x"][0]
    assert four["like_for_like"]["value"] == 84.1 and four["ours"] == 70.0
    # no 2x cell of ours, so the 2x published row is uncovered, never borrowed
    assert any(e["aa"] == "2x" and e["res"] == "640x480" for e in d["published_not_covered"])


def test_16_bit_is_never_compared_with_32_bit_and_an_unstated_depth_is_flagged(ds, tmp_path):
    """A 32-bit cell must not meet the 640x480 16-bit published row. A published
    depth of 'n/s' or '32 (inferred)' is SHOWN, but marked NOT LIKE-FOR-LIKE."""
    r5 = make_round(tmp_path, "cfg5", 5, [
        cell("q3_640x32", "quake3:retrogl", "640x480", 32, 120.0),
        cell("q3_800x32", "quake3:retrogl", "800x600", 32, 118.0)])
    d = build(ds, tmp_path, [r5])
    by = {(e["res"], e["published_depth"]): e for e in d["vs_published"]}
    assert ("640x480", "16") not in by, "a 16-bit published row was compared with a 32-bit cell"
    assert by[("640x480", "32")]["like_for_like_cell"] is True
    for pd in ("n/s", "32 (inferred)"):
        e = by[("800x600", pd)]
        assert e["like_for_like_cell"] is False and e["flags"]
        assert e["verdict"].startswith("NOT LIKE-FOR-LIKE")
    md = ds.render_markdown(d, tmp_path)
    assert "NOT LIKE-FOR-LIKE (the published colour depth is not stated (n/s))" in md


def test_the_sign_of_a_delta_survives_rounding(ds, tmp_path):
    """'Behind' and 'ahead' carry the percentage, and a loss is never rounded
    into a tie: 124.98 against 125 is behind by 0.02%, not '125.0 vs 125, 0.0%'."""
    assert ds.word(100, 125) == "behind" and ds.pct_signed(-20.0) == "-20.0%"
    assert ds.word(130, 125) == "ahead" and ds.pct_signed(4.0) == "+4.0%"
    assert ds.word(125, 125) == "level with" and ds.pct_signed(0) == "±0.0%"
    d = (124.98 - 125) / 125 * 100
    assert ds.pct_signed(d) == "-0.02%"
    assert ds.keep_side(124.98, 125.0) == "124.98"
    assert ds.keep_side(99.96, 100.0) == "99.96"
    assert ds.keep_side(100.04, 100.0) == "100.04"
    assert ds.keep_side(109.7, 130.3) == "109.7"

    r5 = make_round(tmp_path, "cfg5", 5, [cell("q3_640x32", "quake3:retrogl", "640x480", 32, 124.98)])
    dd = build(ds, tmp_path, [r5])
    e = [x for x in dd["vs_published"] if x["published_depth"] == "32" and x["aa"] == "none"][0]
    assert e["delta_pct"]["like_for_like"] < 0
    assert e["delta_text"]["like_for_like"] == "behind -0.02%"
    assert e["verdict"].startswith("behind X86 125")
    md = ds.render_markdown(dd, tmp_path)
    assert "| 124.98 |" in md and "**behind** -0.02%" in md
    assert "-0.0%" not in md and "±0.0%" not in md


def test_not_measured_names_every_missing_cell_with_its_reason(ds, tmp_path):
    """Three different absences, three different reasons: a row v56k_bench
    marked wrong-mode (round.json still parsed an fps for it from the log), a
    planned cell the round never attempted, and an AA level with no round."""
    r5 = make_round(tmp_path, "cfg5", 5, [
        cell("q3_640x32", "quake3:retrogl", "640x480", 32, 120.0),
        cell("q3_800x32", "quake3:retrogl", "800x600", 32, 250.0, status="wrong-mode",
             notes="ran 640x480, not 800x600")])
    d = build(ds, tmp_path, [r5], plan=True)
    rep = [c for c in d["cells"] if c["reported"]]
    assert [c["name"] for c in rep] == ["q3_640x32"]
    bad = [c for c in d["cells"] if c["name"] == "q3_800x32"][0]
    assert bad["fps"] == 250.0 and bad["reported"] is False
    nm = {(n["title_key"], n["res"], n["depth"], n["aa"]): n["reason"] for n in d["not_measured"]}
    assert "wrong-mode" in nm[("quake3:retrogl", "800x600", 32, "none")]
    assert nm[("quake2:retrogl", "800x600", 16, "none")] == "not in this round's cell list"
    assert nm[("quake3:retrogl", "640x480", 32, "8x")] == "no cfg 8 round in this dataset"
    assert all(n["reason"] for n in d["not_measured"])
    md = ds.render_markdown(d, tmp_path)
    assert "250.0" not in md.split("## Not measured")[0], "a wrong-mode fps leaked into a table"
    assert "wrong-mode" in md


def test_screenshots_group_by_game_and_resolution_with_aa_side_by_side(ds, tmp_path):
    """The reader compares 640x480 none/2x/4x/8x of ONE frame side by side, so
    the index is one row per game x resolution with the AA levels in order;
    a capture round.json lists but the disk lacks is named, not skipped."""
    rounds = []
    for cfg, lab in ((5, "4chip-noaa"), (6, "4chip-2xaa"), (7, "4chip-4xaa"), (8, "4chip-8xaa")):
        shots = [f"quake3_640x480x32_cfg{cfg}_{lab}.png"]
        if cfg in (5, 7):
            shots.append(f"quake2_800x600x32_cfg{cfg}_{lab}.png")
        listed = [f"quake3_800x600x32_cfg{cfg}_{lab}.png"] if cfg == 6 else None
        rounds.append(make_round(tmp_path, f"cfg{cfg}", cfg, [], shots=shots, listed_shots=listed))
    d = build(ds, tmp_path, rounds, plan=True)
    q3 = [s for s in d["shots"] if s["game"] == "quake3" and s["res"] == "640x480"]
    assert [s["aa"] for s in q3] == ["none", "2x", "4x", "8x"]
    md = ds.render_markdown(d, tmp_path)
    sec = md.split("## Screenshots")[1].split("## Not measured")[0]
    row = [ln for ln in sec.splitlines() if ln.startswith("| 640x480x32 |")][0]
    cells_ = [x.strip() for x in row.strip("|").split("|")]
    assert [c.split("](")[0] for c in cells_[1:]] == ["[cfg 5", "[cfg 6", "[cfg 7", "[cfg 8"]
    assert "cfg5/shots/quake3_640x480x32_cfg5_4chip-noaa.png" in cells_[1]
    q2row = [ln for ln in sec.splitlines() if ln.startswith("| 800x600x32 |")
             and "quake2" in ln][0]
    q2cells = [x.strip() for x in q2row.strip("|").split("|")]
    assert q2cells[2] == "–" and q2cells[4] == "–" and "cfg 7" in q2cells[3]
    assert sec.index("### Quake III Arena") < sec.index("### Quake II (")
    gone = [m for m in d["shots_missing"] if m.get("file")]
    assert [(m["file"], m["reason"]) for m in gone] == [
        ("quake3_800x600x32_cfg6_4chip-2xaa.png", "listed in round.json but missing on disk")]
    # the planned quake3 800x600 capture is absent at every level, each named ONCE with a reason
    planned = [m for m in d["shots_missing"] if m.get("game") == "quake3" and m.get("res") == "800x600"]
    assert sorted(m["aa"] for m in planned) == ["4x", "8x", "none"]
    assert all(m["reason"] for m in planned)


def test_a_screenshot_that_is_not_the_rendered_frame_is_suspect(ds, tmp_path):
    """Measured 2026-12-15: the first 2x round wrote six PNGs, v56k_shots said '6
    capture(s) of 6 attempted', and every Quake II frame was pure black while
    every Quake III frame was a garbage read-back. Shown side by side as 'matched
    frames' they would be false evidence. A capture is checked from its lossless
    TGA against the no-AA capture of the same frame; failures are SUSPECT."""
    q3 = "quake3_640x480x32_cfg{c}_{l}.png"
    q2 = "quake2_640x480x32_cfg{c}_{l}.png"
    plan = {5: (scene, scene), 6: (scene_aa, scene), 7: (black, None), 8: (noise, None)}
    rounds = []
    for cfg, (f3, f2) in plan.items():
        names = [q3.format(c=cfg, l=LABEL[cfg]), q2.format(c=cfg, l=LABEL[cfg])]
        tgas = {names[0]: f3}
        if f2:
            tgas[names[1]] = f2
        cells = [cell("q3_640x32", "quake3:retrogl", "640x480", 32, 101.0 if cfg == 7 else 100.0)]
        rounds.append(make_round(tmp_path, f"cfg{cfg}", cfg, cells, shots=names, tgas=tgas))
    d = build(ds, tmp_path, rounds)
    v = {(s["game"], s["aa"]): s["check"] for s in d["shots"]}
    assert v[("quake3", "none")]["verdict"] == "passed"
    assert v[("quake3", "2x")]["verdict"] == "passed", v[("quake3", "2x")]
    assert v[("quake3", "4x")]["verdict"] == "SUSPECT" and "blank frame" in v[("quake3", "4x")]["why"][0]
    assert v[("quake3", "8x")]["verdict"] == "SUSPECT"
    assert any("edge gradient" in w for w in v[("quake3", "8x")]["why"])
    assert v[("quake2", "2x")]["verdict"] == "SUSPECT"
    assert "byte-identical" in v[("quake2", "2x")]["why"][0]
    assert v[("quake2", "4x")]["verdict"] == "not checked"      # no TGA beside it
    # the AA cost of a cell whose only witness is a SUSPECT capture says so
    (c4,) = [e for e in d["aa_cost"] if e["aa"] == "4x"]
    assert "FASTER" in c4["flag"] and "SUSPECT" in c4["flag"]
    md = ds.render_markdown(d, tmp_path)
    assert "WARNING: 3 of 8 screenshot(s) are SUSPECT" in md
    sec = md.split("## Screenshots")[1].split("## Not measured")[0]
    row = [ln for ln in sec.split("### Quake III Arena")[1].splitlines() if ln.startswith("| 640x480x32 |")][0]
    cells_ = [x.strip() for x in row.strip("|").split("|")]
    assert "**SUSPECT**" not in cells_[1] and "**SUSPECT**" not in cells_[2]
    assert cells_[3].endswith("**SUSPECT**") and cells_[4].endswith("**SUSPECT**")
    assert "(not checked)" in sec


def test_tga_reader_takes_only_what_it_can_read(ds, tmp_path):
    write_tga(tmp_path / "ok.tga", 4, 2, scene)
    w, h, bpp, px = ds.read_tga(tmp_path / "ok.tga")
    assert (w, h, bpp, len(px)) == (4, 2, 3, 24)
    (tmp_path / "rle.tga").write_bytes(bytes([0, 0, 10]) + bytes(9) + bytes([4, 0, 2, 0, 24, 0]) + bytes(24))
    assert ds.read_tga(tmp_path / "rle.tga") is None           # RLE: not read, not guessed
    (tmp_path / "short.tga").write_bytes((tmp_path / "ok.tga").read_bytes()[:30])
    assert ds.read_tga(tmp_path / "short.tga") is None          # truncated
    assert ds.read_tga(tmp_path / "absent.tga") is None


def test_aa_cost_needs_the_same_stack_and_flags_near_free_aa(ds, tmp_path):
    """The cost of AA is AA fps / no-AA fps of the SAME stack. A pair whose ICD
    differs is not computed; a level that keeps >= 97% is flagged (fps alone
    cannot tell it from AA that never reached the card)."""
    r5 = make_round(tmp_path, "cfg5", 5, [
        cell("q3_640x32", "quake3:retrogl", "640x480", 32, 100.0),
        cell("q3_800x32", "quake3:retrogl", "800x600", 32, 100.0),
        cell("ut_800x16", "ut99:glide", "800x600", 16, 64.0)])
    r7 = make_round(tmp_path, "cfg7", 7, [
        cell("q3_640x32", "quake3:retrogl", "640x480", 32, 40.0),
        cell("q3_800x32", "quake3:retrogl", "800x600", 32, 30.0, icd=ICD_OLD),
        cell("ut_800x16", "ut99:glide", "800x600", 16, 63.5)])
    d = build(ds, tmp_path, [r5, r7])
    cost = {(e["title_key"], e["res"]): e for e in d["aa_cost"]}
    q = cost[("quake3:retrogl", "640x480")]
    assert q["ratio"] == pytest.approx(0.4) and q["noaa_fps"] == 100.0 and q["flag"] is None
    x = cost[("quake3:retrogl", "800x600")]
    assert x["ratio"] is None and "not the same stack" in x["why"] and "ICD" in x["why"]
    u = cost[("ut99:glide", "800x600")]
    assert u["ratio"] == pytest.approx(63.5 / 64.0) and "under 3%" in u["flag"]
    assert "no matched screenshot of this title" in u["flag"], "the flag must say no shot can settle it"
    md = ds.render_markdown(d, tmp_path)
    assert "40.0%" in md and "not computed: not the same stack" in md


def test_a_granted_depth_that_differs_from_the_request_is_flagged(ds, tmp_path):
    """Quake II asks for 16 bits and our ICD grants 32 ('GL PFD: color(32-bits)'
    in the game log): the 16-bit published row is shown, flagged NOT
    LIKE-FOR-LIKE, never as a clean win or loss."""
    log = "...using gl_bitdepth of 16\nGL PFD: color(32-bits) Z(24-bit)\n"
    r5 = make_round(tmp_path, "cfg5", 5, [cell("q2_800x16", "quake2:retrogl", "800x600", 16, 203.6, log=log)])
    d = build(ds, tmp_path, [r5])
    c = d["cells"][0]
    assert c["granted_depth"] == 32 and "granted 32-bit" in c["depth_note"]
    (e,) = d["vs_published"]
    assert e["like_for_like_cell"] is False
    assert any("granted 32-bit" in f for f in e["flags"])
    assert e["verdict"].startswith("NOT LIKE-FOR-LIKE")
    # the pixelformat column is read first when the bench recorded one
    r5b = make_round(tmp_path / "b", "cfg5", 5, [cell(
        "q3_640x32", "quake3:retrogl", "640x480", 32, 120.0,
        pixelformat="PIXELFORMAT: color(32-bits) Z(24-bit) stencil(8-bits)")])
    d2 = build(ds, tmp_path / "b", [r5b])
    assert d2["cells"][0]["granted_depth"] == 32 and "depth_note" not in d2["cells"][0]


def test_our_side_of_a_comparison_is_flagged_too(ds, tmp_path):
    """Two rounds of one cfg merge into a median - flagged when the rows came
    from different driver builds; a row run with vsync ON is no match for a
    vsync-off published number. Free text with a '|' must not break a table."""
    r5a = make_round(tmp_path, "cfg5_a", 5, [cell("q3_640x32", "quake3:retrogl", "640x480", 32, 120.0)])
    r5b = make_round(tmp_path, "cfg5_b", 5, [cell("q3_640x32", "quake3:retrogl", "640x480", 32, 110.0,
                                                  icd=ICD_OLD)])
    d = build(ds, tmp_path, [r5a, r5b])
    (m,) = [x for x in d["measured"] if x["res"] == "640x480"]
    assert m["n"] == 2 and m["fps"] == 115.0
    assert any("different builds" in f for f in m["flags"])
    e = [x for x in d["vs_published"] if x["published_depth"] == "32"][0]
    assert e["like_for_like_cell"] is False and e["verdict"].startswith("NOT LIKE-FOR-LIKE")

    r5c = make_round(tmp_path / "v", "cfg5", 5, [cell("q3_640x32", "quake3:retrogl", "640x480", 32, 120.0,
                                                      vsync_off=False)])
    tp = write_targets(tmp_path / "v")
    t = json.loads(tp.read_text())
    t["titles"][0]["cells"][0]["rows"][0]["srcname"] = "X86 | a pipe in the name"
    tp.write_text(json.dumps(t))
    d2 = ds.build_dataset([r5c], tp, None, None)
    e2 = [x for x in d2["vs_published"] if x["published_depth"] == "32"][0]
    assert any("vsync ON" in f for f in e2["flags"])
    md = ds.render_markdown(d2, tmp_path)
    assert "WARNING: 1 reported row(s) ran with vsync ON" in md
    header = [ln for ln in md.splitlines() if ln.startswith("| title | cell | AA | ours |")][0]
    row = [ln for ln in md.splitlines() if "a pipe in the name" in ln][0]
    unescaped = lambda s: len(s.replace("\\|", "")) - len(s.replace("\\|", "").replace("|", ""))
    assert unescaped(row) == unescaped(header), "a '|' in published text split the table row"


def test_an_aa_round_without_a_confirmed_arm_reports_nothing(ds, tmp_path):
    """vcr-kmd refuses every AA request while Diag\\SliAA is 0, so an AA round
    whose arm never read back may hold no-AA frames labelled 4x."""
    r7 = make_round(tmp_path, "cfg7", 7, [cell("q3_640x32", "quake3:retrogl", "640x480", 32, 118.0)],
                    arm_ok=False)
    d = build(ds, tmp_path, [r7])
    assert not [c for c in d["cells"] if c["reported"]]
    assert "SliAA" in d["cells"][0]["excluded_because"]
    assert not d["vs_published"]


def test_titles_without_a_published_number_are_said_so(ds, tmp_path):
    """Counter-Strike 1.6 has no published V5 6000 number - Half-Life's is a
    different game, context only, never compared; RtCW has none at all."""
    r5 = make_round(tmp_path, "cfg5", 5, [
        cell("cs_1024x32", "cs16", "1024x768", 32, 129.2),
        cell("rtcw_1024x32", "rtcw:retrogl", "1024x768", 32, 64.7)])
    d = build(ds, tmp_path, [r5])
    assert not d["vs_published"]
    npub = {e["title_key"]: e for e in d["no_published"]}
    assert set(npub) == {"cs16", "rtcw:retrogl"}
    (ctx,) = npub["cs16"]["context"]
    assert ctx["game"] == "Half-Life" and ctx["value"] == 119.0 and "different game" in ctx["why_context_only"]
    assert npub["rtcw:retrogl"]["context"] == []
    assert "91.9" in npub["rtcw:retrogl"]["targets_note"]
    md = ds.render_markdown(d, tmp_path)
    assert "no published Voodoo 5 6000 number exists" in md


def test_the_0186_matrix_is_context_and_never_an_aa_baseline(ds, tmp_path):
    """The earlier no-AA matrix ran ICD 0.1.86 - a different build. It is shown
    as context, and an AA cell with no no-AA cell in the rounds gets NO cost
    rather than one borrowed from it."""
    mat = make_round(tmp_path, "matrix_noaa", 5, [
        cell("q3_warm", "quake3:retrogl", "640x480", 32, 500.0, icd=ICD_OLD),
        cell("q3_640x32", "quake3:retrogl", "640x480", 32, 125.7, icd=ICD_OLD),
        cell("cs_1024x32_a", "cs16", "1024x768", 32, 119.4, icd=ICD_OLD),
        cell("cs_1024x32_b", "cs16", "1024x768", 32, 130.4, icd=ICD_OLD),
        cell("cs_1024x32_c", "cs16", "1024x768", 32, 129.2, icd=ICD_OLD)])
    (mat / "round.json").unlink()            # the matrix is a plain directory of cells
    r7 = make_round(tmp_path, "cfg7", 7, [cell("q3_640x32", "quake3:retrogl", "640x480", 32, 60.0)])
    d = build(ds, tmp_path, [r7], matrix=mat)
    (cost,) = d["aa_cost"]
    assert cost["ratio"] is None and "never used as the baseline" in cost["why"]
    m = {(e["title_key"], e["res"]): e for e in d["matrix_0186"]}
    assert m[("quake3:retrogl", "640x480")]["fps"] == 125.7, "the matrix's warm-up leaked in"
    assert m[("cs16", "1024x768")]["fps"] == 129.2 and m[("cs16", "1024x768")]["n"] == 3
    assert m[("quake3:retrogl", "640x480")]["this_dataset_noaa_fps"] is None


def test_a_default_variant_is_the_same_title(ds, tmp_path):
    """The round names Serious Sam TSE `serioussam2`; v56k_bench resolves that to
    its default variant and versions.json records `serioussam2:opengl`. Both are
    one lane - the matrix row must find the round's cell - while another variant
    (`:d3d`) stays a separate lane."""
    tse = dict(vkey="serioussam2:opengl")
    r5 = make_round(tmp_path, "cfg5", 5, [cell("tse_1024x32", "serioussam2", "1024x768", 32, 43.5, **tse)])
    mat = make_round(tmp_path, "matrix_noaa", 5, [cell("tse_1024x32", "serioussam2", "1024x768", 32, 41.6,
                                                       icd=ICD_OLD, **tse)])
    (mat / "round.json").unlink()
    d = build(ds, tmp_path, [r5], matrix=mat)
    assert [m["title_key"] for m in d["measured"]] == ["serioussam2"]
    (row,) = d["matrix_0186"]
    assert row["title_key"] == "serioussam2" and row["this_dataset_noaa_fps"] == 43.5
    assert ds.canon("serioussam2:d3d") == "serioussam2:d3d"
    assert ds.canon("quake3:allours") == "quake3:allours"


def test_the_plan_reader_matches_the_round_tool(ds):
    """The planned cells come from v56k_aa_round.py's DEFAULT_CELLS, read with
    ast so the generator never imports the agent client. Pinned against the
    real module so the two cannot drift."""
    cells, shots, problem = ds.plan_from_round_tool(ds.DEFAULT_PLAN)
    assert problem is None
    rnd = _load("v56k_aa_round")
    assert cells == [tuple(c[:4]) for c in rnd.DEFAULT_CELLS]
    assert shots == rnd.DEFAULT_SHOTS


def test_the_cli_writes_markdown_and_json(ds, tmp_path):
    r5 = make_round(tmp_path, "cfg5", 5, [cell("q3_640x32", "quake3:retrogl", "640x480", 32, 120.0)])
    out_md, out_json = tmp_path / "out" / "ds.md", tmp_path / "out" / "ds.json"
    rc = ds.main(["--round", str(r5), "--targets", str(write_targets(tmp_path)), "--no-plan",
                  "--out-md", str(out_md), "--out-json", str(out_json)])
    assert rc == 0
    j = json.loads(out_json.read_text())
    for key in ("box", "stack", "rounds", "cells", "aa_cost", "vs_published", "not_measured", "shots"):
        assert key in j, key
    assert j["stack"]["icd"][0]["version"] == "0.1.89"
    assert j["stack"]["kernel"][0]["vcr_miniport"] == VCRMP
    md = out_md.read_text()
    assert md.startswith("<!-- GENERATED by scripts/benchmarks/v56k_dataset.py")
    assert "## Provenance" in md and "## Not measured, with the reason" in md
    assert ds.main(["--round", str(tmp_path / "nope"), "--no-plan"]) == 2


# --------------------------------------------------------------------------- #

def _real_round_dirs():
    env = os.environ.get("V56K_DATASET_ROUNDS")
    if env:
        return [Path(p) for p in env.split(os.pathsep) if p]
    if not REAL_ROUNDS.is_dir():
        return []
    return sorted(p for p in REAL_ROUNDS.iterdir() if (p / "round.json").is_file())


def test_the_real_rounds(ds):
    """The generator over the REAL rounds and targets.json, when this checkout
    has them (V56K_DATASET_ROUNDS=dir[:dir...] points it elsewhere)."""
    dirs = _real_round_dirs()
    if not dirs or not REAL_TARGETS.is_file():
        pytest.skip(f"NO REAL AA ROUND HERE (looked in {REAL_ROUNDS} and $V56K_DATASET_ROUNDS) - "
                    "the real-data check did NOT run")
    d = ds.build_dataset(dirs, REAL_TARGETS, None, ds.DEFAULT_PLAN)
    json.dumps(d)
    # an independent count of the rows that may be reported
    want = 0
    for rd in dirs:
        cfg = json.loads((rd / "round.json").read_text())["cfg"]
        for sub in rd.iterdir():
            if sub.is_dir() and not sub.name.endswith("_warm") and (sub / "results.csv").is_file():
                for row in csv.DictReader(open(sub / "results.csv", newline="")):
                    if row.get("status") == "ok" and ds.fnum(row.get("avg_fps")) and \
                            ds.fnum(row.get("aa_cfg")) == cfg:
                        want += 1
    rep = [c for c in d["cells"] if c["reported"]]
    if any(r["aa"] not in (None, "none") and (r["diag"].get("arm") or {}).get("ok") is not True
           for r in d["rounds"]):
        assert len(rep) <= want
    else:
        assert len(rep) == want
    for c in rep:
        assert c["status"] == "ok" and not c["name"].endswith("_warm")
        assert c["aa"] == ds.AA_OF_CFG[c["round_cfg"]]
    for e in d["vs_published"]:
        assert e["published_fsaa"] == ds.FSAA_OF_AA[e["aa"]]
        assert e["published_depth"] == str(e["depth"]) or e["flags"]
        if e["flags"]:
            assert e["verdict"].startswith("NOT LIKE-FOR-LIKE")
    assert all(n["reason"] for n in d["not_measured"])
    for rd, r in zip(dirs, d["rounds"]):
        assert r["stopped"] == json.loads((rd / "round.json").read_text()).get("stopped")
    for s in d["shots"]:
        assert s["check"]["verdict"] in ("passed", "SUSPECT", "not checked", "blank check only")
        if s.get("stats") and s["stats"]["blank"]:
            assert s["check"]["verdict"] == "SUSPECT", s["path"]
    md = ds.render_markdown(d, REPO)
    assert "## Not measured, with the reason" in md
