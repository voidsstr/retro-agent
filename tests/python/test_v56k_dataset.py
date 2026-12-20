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
  * screenshots are grouped by game and resolution, AA levels side by side;
  * an AA cell nothing shows to be anti-aliased is never a clean comparison;
  * like-for-like means the published row ran OUR demo;
  * a published row is matched where it effectively ran (a fact-check
    correction, quoted), and a value filed under two resolutions is ambiguous;
  * a cold first run is flagged; the kernel is the BOUND pair; an unrecorded
    md5 is unknown, never an identity; the AA cost needs the same vsync and
    pinned settings and names a boot-state difference; a directory a finished
    round never recorded is not a result; targets.json's verdict prose about
    other runs is not repeated.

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
AMMP = "83ee5503255fd9f9c2291253221cb466"       # AmigaMerlin 3dfxvsm.sys
AMDD = "95634e870d73a33e64ddd138074f523b"       # AmigaMerlin 3dfxvs.dll
GAME = "b5cf3dd55e045aac6096ff97379d0cab"
# versions.json display_class as v56k_bench records it; ProviderName says which
# kernel pair is BOUND (both pairs are on disk, as on .124)
VCR_CLASS = {"InfPath": "oem6.inf", "ProviderName": "vcr-kmd (retro-agent voodoo-cleanroom)",
             "DriverDesc": "vcr-kmd Voodoo 5 6000 (open driver)", "DriverVersion": "0.1.0.0"}
AM_CLASS = {"InfPath": "oem3.inf", "ProviderName": "3dfx Interactive, Inc.",
            "DriverDesc": "AMIGAMERLIN 3.1-R11 For Voodoo 5 6000 AGP", "DriverVersion": "5.1.2605.5"}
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
         log=None, vsync_off=True, vkey=None, game=GAME, dclass=None, extra=None, api=None):
    return {"name": name, "title": tkey, "res": res, "depth": depth, "fps": fps, "status": status,
            "notes": notes, "icd": icd, "pixelformat": pixelformat, "log": log, "vsync_off": vsync_off,
            "vkey": vkey or tkey, "game": game, "dclass": dclass or VCR_CLASS, "extra": extra or [],
            "api": api}


def warm(tkey, res="1024x768", depth=32, fps=99.0, **kw):
    """The warm-up v56k_aa_round runs before a title's first real cell."""
    return cell(tkey.split(":")[0] + "_warm", tkey, res, depth, fps, **kw)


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


REBOOTED = ("activation ok: activated (LICSTATUS/WMI), no activation nag\n  rebooting 192.168.1.124: OK\n"
            "  192.168.1.124 is BACK, agent answering, 107s after going down")


def make_round(tmp, dirname, cfg, cells, stopped=None, finished=True, shots=None, listed_shots=None,
               arm_ok=True, tgas=None, reboot=REBOOTED):
    rdir = Path(tmp) / dirname
    rdir.mkdir(parents=True)
    rec = {"host": "192.168.1.124", "cfg": cfg, "label": LABEL[cfg], "started": "2026-12-15T09:55:05",
           "cells": [], "shots": None, "stopped": stopped, "updated": "2026-12-15T10:30:00",
           "diag_before": {"SliAA": 0, "SliAALive": 0}}
    if reboot is not None:          # v56k_aa_round writes `reboot` only when it rebooted the box itself
        rec["reboot"] = reboot
    if cfg in (6, 7, 8) and arm_ok is not None:
        rec["arm"] = {"SliAA": 1 if arm_ok else 0, "ok": arm_ok}
    for c in cells:
        title, api, tid = TITLES[c["title"]]
        api = c["api"] or api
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
                    "game_md5": c["game"], "driver_pkg": c["dclass"]["DriverDesc"],
                    "driver_ver": c["dclass"]["DriverVersion"], "glide3x_md5": GLIDE, "icd_md5": c["icd"],
                    "os_build": "Windows XP 5.1.2600 Service Pack 3", "agent_ver": "1.103.0",
                    "gpu": c["dclass"]["DriverDesc"], "cpu_mhz": "2004",
                    "status": c["status"], "notes": c["notes"]})
        with open(cdir / "results.csv", "w", newline="") as fh:
            wr = csv.DictWriter(fh, fieldnames=CSV_COLS)
            wr.writeheader()
            wr.writerow(row)
        (cdir / "versions.json").write_text(json.dumps({
            "hostname": "NSC-TEST", "cpu": "AMD Athlon(tm) XP 2400+", "cpu_mhz": 2004,
            "titles": {c["vkey"]: {"engine": "test"}},
            "files": {"vcr_miniport": {"path": "C:\\WINDOWS\\system32\\drivers\\vcrmp.sys", "md5": VCRMP},
                      "vcr_display": {"path": "C:\\WINDOWS\\system32\\vcrdd.dll", "md5": VCRDD},
                      "miniport": {"path": "C:\\WINDOWS\\system32\\drivers\\3dfxvsm.sys", "md5": AMMP},
                      "display": {"path": "C:\\WINDOWS\\system32\\3dfxvs.dll", "md5": AMDD}},
            "display_class": c["dclass"]}))
        if c["log"]:
            (cdir / f"{tid}_{c['res']}_{c['depth']}_cfg{cfg}.log").write_text(c["log"])
        rec["cells"].append({"name": c["name"], "title": c["title"], "res": c["res"], "depth": c["depth"],
                             "extra": c["extra"], "fps": c["fps"], "seconds": 40.0})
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
    assert "1 run(s) named `*_warm`, never reported: 1 produced an ok row" in md
    assert d["measured"][0]["cold"] == [], "a cell right after its warm-up is warm"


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
        warm("quake3:retrogl"),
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

    r5 = make_round(tmp_path, "cfg5", 5, [warm("quake3:retrogl"),
                                          cell("q3_640x32", "quake3:retrogl", "640x480", 32, 124.98)])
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
    assert v[("quake3", "none")]["verdict"] == ds.V_REFERENCE      # the only check a reference gets
    assert "the only check a reference frame gets" in v[("quake3", "none")]["why"][0]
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


def test_a_declared_same_icd_path_pairs_two_builds_only_where_declared(ds, tmp_path):
    """--same-icd-path (2026-12-15): the AA rounds ran ICD 0.1.89 and the clean
    no-AA reference 0.1.90, which differ only by an opt-in switch and measured
    identical in one boot. A declaration lets the AA cost pair exactly that
    pair, says so on every row it touched and in the provenance, needs its
    evidence note, and never makes a MEDIAN of two builds look clean."""
    r5 = make_round(tmp_path, "cfg5", 5, [
        cell("q3_640x32", "quake3:retrogl", "640x480", 32, 100.0, icd=ICD_OLD),
        cell("q3_800x32", "quake3:retrogl", "800x600", 32, 80.0, icd=ICD_OLD)])
    r7 = make_round(tmp_path, "cfg7", 7, [
        cell("q3_640x32", "quake3:retrogl", "640x480", 32, 40.0),
        cell("q3_800x32", "quake3:retrogl", "800x600", 32, 30.0)])
    # undeclared: refused exactly as before
    d = build(ds, tmp_path, [r5, r7])
    assert all(e["ratio"] is None and "not the same stack" in e["why"] for e in d["aa_cost"])
    # declared: paired, and every touched row says so
    sp = ds.parse_same_icd_path([f"{ICD},{ICD_OLD}:same-boot A/B 147.4 vs 147.6 fps"])
    d = ds.build_dataset([r5, r7], write_targets(tmp_path), None, None, sp)
    cost = {e["res"]: e for e in d["aa_cost"]}
    assert cost["640x480"]["ratio"] == pytest.approx(0.4) and cost["800x600"]["ratio"] == pytest.approx(30 / 80)
    assert all("--same-icd-path" in " ".join(e["notes"]) and e["same_icd_path"] for e in d["aa_cost"])
    assert d["same_icd_path"] == [{"md5": sorted([ICD, ICD_OLD]), "note": "same-boot A/B 147.4 vs 147.6 fps",
                                   "used_by": 2}]
    md = ds.render_markdown(d, tmp_path)
    assert "Declared same code path" in md and "same-boot A/B 147.4 vs 147.6 fps" in md
    # a declaration for some OTHER pair waives nothing
    other = ds.parse_same_icd_path([f"{ICD},{'0' * 32}:unrelated"])
    d = ds.build_dataset([r5, r7], write_targets(tmp_path), None, None, other)
    assert all(e["ratio"] is None for e in d["aa_cost"])
    # the evidence is required, and only full md5s are accepted
    for bad in ([f"{ICD},{ICD_OLD}:"], [f"{ICD},{ICD_OLD}"], [f"{ICD[:8]},{ICD_OLD[:8]}:x"], [f"{ICD},{ICD}:x"]):
        with pytest.raises(ds.DatasetError):
            ds.parse_same_icd_path(bad)


def test_a_declared_same_icd_path_never_cleans_a_mixed_median(ds, tmp_path):
    r5a = make_round(tmp_path, "cfg5a", 5, [cell("q3_640x32", "quake3:retrogl", "640x480", 32, 100.0)])
    r5b = make_round(tmp_path, "cfg5b", 5, [cell("q3_640x32", "quake3:retrogl", "640x480", 32, 102.0,
                                                 icd=ICD_OLD)])
    sp = ds.parse_same_icd_path([f"{ICD},{ICD_OLD}:x"])
    d = ds.build_dataset([r5a, r5b], write_targets(tmp_path), None, None, sp)
    m = [a for a in d["measured"] if a["res"] == "640x480"][0]
    assert any("median of rows from different builds" in x and "ICD" in x for x in m["flags"])


def test_runs_that_disagree_are_not_one_number(ds, tmp_path):
    """Counter-Strike 1.6 on .124 (2026-12-15): three runs of one cell in one
    boot read 50.5, 56.1 and 77.7 fps - climbing run after run - and another
    boot read 103.9 and 134.0. A median of runs that far apart is not a
    measurement; it must be flagged, and runs that agree must not be."""
    r = make_round(tmp_path, "cfg5", 5, [
        cell("cs_a", "cs16", "1024x768", 32, 50.5), cell("cs_b", "cs16", "1024x768", 32, 56.1),
        cell("cs_c", "cs16", "1024x768", 32, 77.7),
        cell("q3_a", "quake3:retrogl", "640x480", 32, 100.0), cell("q3_b", "quake3:retrogl", "640x480", 32, 104.0)])
    d = build(ds, tmp_path, [r])
    m = {a["title_key"]: a for a in d["measured"]}
    assert any("disagree by 54%" in x and "no single number is established" in x for x in m["cs16"]["flags"])
    assert not any("disagree" in x for x in m["quake3:retrogl"]["flags"])


def test_a_row_lands_at_the_depth_the_engine_got_not_the_one_asked_for(ds, tmp_path):
    """Quake II asks for 16 bits and our ICD grants 32 ('GL PFD: color(32-bits)'
    in the game log). That row is a 32-bit RESULT: it is keyed, gridded and
    compared at 32, never against a published 16-bit row, and never blended
    into the median of a real 16-bit render (ICD 0.1.90's RETROGL_COLOR16) of
    the same cell - the request survives as a note, not as the row's depth."""
    log32 = "...using gl_bitdepth of 16\nGL PFD: color(32-bits) Z(24-bit)\n"
    log16 = "...using gl_bitdepth of 16\nGL PFD: color(16-bits) Z(16-bit)\n"
    r5 = make_round(tmp_path, "cfg5", 5, [
        cell("q2_800x16", "quake2:retrogl", "800x600", 16, 203.6, log=log32),
        cell("q2_800x16_c16", "quake2:retrogl", "800x600", 16, 250.0, log=log16)])
    d = build(ds, tmp_path, [r5])
    by = {c["name"]: c for c in d["cells"]}
    c32, c16 = by["q2_800x16"], by["q2_800x16_c16"]
    assert c32["depth"] == 32 and c32["asked_depth"] == 16 and c32["granted_depth"] == 32
    assert "asked for 16-bit" in c32["depth_note"] and "32-bit result" in c32["depth_note"]
    assert c16["depth"] == 16 and "depth_note" not in c16
    meas = {(m["res"], m["depth"]): m for m in d["measured"]}
    assert meas[("800x600", 32)]["fps"] == 203.6 and meas[("800x600", 16)]["fps"] == 250.0, \
        "the two renders must stay two cells, never one median"
    # the synthetic targets hold only a 16-bit Quake II 800x600 row: only the REAL 16-bit cell meets it
    q2 = [e for e in d["vs_published"] if e["title_key"] == "quake2:retrogl"]
    assert [e["ours"] for e in q2] == [250.0]
    md = ds.render_markdown(d, tmp_path)
    assert "the run asked for 16-bit colour; the engine got 32-bit" in md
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
    assert any("91.9" in x for x in npub["rtcw:retrogl"]["targets_reference"])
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
    (k,) = j["stack"]["kernel"]
    assert (k["bound"], k["miniport_file"], k["miniport_md5"], k["display_md5"]) == \
        ("vcr-kmd", "vcrmp.sys", VCRMP, VCRDD)
    md = out_md.read_text()
    assert md.startswith("<!-- GENERATED by scripts/benchmarks/v56k_dataset.py")
    assert "## Provenance" in md and "## Not measured, with the reason" in md
    assert ds.main(["--round", str(tmp_path / "nope"), "--no-plan"]) == 2


Q3NC = ["--cvar", "r_ext_compressed_textures=0"]


def vs_rows(md, title, cell_txt, aa):
    """The versus-published Markdown rows for one cell, split into columns."""
    sec = md.split("## Against the published")[1].split("\n## ")[0]
    out = []
    for ln in sec.splitlines():
        if ln.startswith(f"| {title} | {cell_txt}") and f" | {aa} | " in ln:
            out.append([x.strip() for x in ln.replace("\\|", "\0").strip("|").split("|")])
    return out


def test_an_aa_cell_nothing_shows_to_be_anti_aliased_is_never_a_clean_comparison(ds, tmp_path):
    """A registry value that reads back is not a card that anti-aliases
    (v56k_bench.apply_aa_config): only a cost of 3% or more against the same
    stack's no-AA cell, or a matched screenshot that passes, shows it. Found on
    the real 2x round: Quake III 640x480x32 read 137.7 against 127.9 with no AA
    (107.7%, its capture SUSPECT) and was still set against X86's 2x number as a
    clean like-for-like result. An AA cell at 97% or more of its no-AA cell, an
    AA cell faster than it, and an AA cell with no no-AA cell at all are each
    NOT LIKE-FOR-LIKE ('AA application unproven'), in the grid too."""
    def run(sub, aa_fps, base=100.0, shots=False):
        tmp = tmp_path / sub
        rounds = []
        for cfg, fps in ((5, base), (7, aa_fps)):
            if fps is None:
                continue
            q3 = f"quake3_640x480x32_cfg{cfg}_{LABEL[cfg]}.png"
            rounds.append(make_round(tmp, f"cfg{cfg}", cfg, [
                warm("quake3:retrogl"), cell("q3_640x32", "quake3:retrogl", "640x480", 32, fps)],
                shots=[q3] if shots else None, tgas={q3: scene if cfg == 5 else scene_aa} if shots else None))
        d = build(ds, tmp, rounds)
        (e,) = [x for x in d["vs_published"] if x["aa"] == "4x"]
        (cost,) = d["aa_cost"]
        return d, e, cost

    for sub, aa_fps, base, why in (("free", 98.0, 100.0, "(costs under 3%)"),
                                   ("faster", 101.0, 100.0, "(FASTER than no AA)"),
                                   ("alone", 120.0, None, "no no-AA cell in this dataset")):
        d, e, cost = run(sub, aa_fps, base)
        assert cost["aa_evidence"] is None and why in cost["aa_unproven"], (sub, cost)
        assert e["like_for_like_cell"] is False and e["cell_params_match"] is False, sub
        assert any(f.startswith("ours: AA application unproven") and why in f for f in e["flags"]), sub
        assert e["verdict"].startswith("NOT LIKE-FOR-LIKE"), sub
        (m,) = [x for x in d["measured"] if x["aa"] == "4x"]
        assert any("AA application unproven" in f for f in m["flags"]), "the fps grid must say it too"
        md = ds.render_markdown(d, tmp_path / sub)
        (row,) = vs_rows(md, "Quake III Arena", "640x480x32", "4x")
        assert row[-2].startswith("**no**") and row[-1].startswith("NOT LIKE-FOR-LIKE"), row
        grid = [ln for ln in md.split("## Average fps")[1].split("## What")[0].splitlines()
                if ln.startswith("| 640x480x32 |")][0]
        assert "AA application unproven" in grid
    # the controls: a real cost shows it, and so does a matched screenshot that passes
    d, e, cost = run("costs", 40.0)
    assert cost["aa_evidence"].startswith("it costs 60.0%") and cost["aa_unproven"] is None
    assert e["like_for_like_cell"] is True and e["flags"] == []
    d, e, cost = run("shot", 99.0, shots=True)
    assert "under 3%" in cost["flag"] and "screenshot" in cost["aa_evidence"]
    assert e["like_for_like_cell"] is True


def test_a_published_value_filed_under_two_resolutions_is_ambiguous(ds, tmp_path):
    """targets.json files ModLabs' Quake II 107.1 fps (and its 4x 44.7) under
    BOTH 1280x960 (row ids [714]) and 1280x1024 ([499]); the same article's
    Quake III Team Arena rows are fact-checked to 1280x1024, not 1280x960. Our
    1280x960 cell must not meet it as a clean exact match, and the 1280x1024 copy
    is not silently 'a published cell this dataset has no cell for'."""
    def targets(sub, other_value):
        a = pcell("1280x960", "32", "0", best=ref(107.1, "ML14", "faster", "demo not named"))
        b = pcell("1280x1024", "32", "0", best=ref(other_value, "ML14", "faster", "demo not named"))
        a["rows"][0]["ids"], b["rows"][0]["ids"] = [714], [499]
        p = tmp_path / sub / "targets.json"
        p.parent.mkdir(parents=True)
        p.write_text(json.dumps({"titles": [{"title": "Quake II", "cells": [a, b]}]}))
        return p
    r5 = make_round(tmp_path / "r", "cfg5", 5, [warm("quake2:retrogl", depth=16),
                                               cell("q2_1280x32", "quake2:retrogl", "1280x960", 32, 126.1)])
    d = ds.build_dataset([r5], targets("dup", 107.1), None, None)
    (e,) = d["vs_published"]
    assert e["like_for_like_cell"] is False and e["cell_params_match"] is False
    (flag,) = [f for f in e["flags"] if f.startswith("published resolution ambiguous")]
    assert "ML14 107.1 under 1280x1024 (row ids [499])" in flag and "1280x960 (row ids [714])" in flag
    assert e["verdict"].startswith("NOT LIKE-FOR-LIKE (published resolution ambiguous")
    (u,) = d["published_not_covered"]
    assert u["res"] == "1280x1024" and "1280x960" in u["also_filed_under"]
    assert "also files this ML14 107.1 under 1280x960" in u["reason"] and "ambiguous" in u["reason"]
    md = ds.render_markdown(d, tmp_path)
    assert "published resolution ambiguous" in md
    # the control: another value at the other resolution is no alias
    d2 = ds.build_dataset([r5], targets("distinct", 98.0), None, None)
    (e2,) = d2["vs_published"]
    assert not any("ambiguous" in f for f in e2["flags"]) and e2["cell_params_match"] is True


def test_a_fact_check_correction_is_the_key_never_the_stale_label(ds, tmp_path):
    """VoodooAlert's Quake II 138.9 (row [358]) is filed under depth '16(22pf)'
    and the fact-check corrects it: 'Depth: true 32-bit for the V5 6000, not
    16-bit + 22-bit postfilter'. It was compared with our 16-bit cell, with the
    stale label as the stated reason, and never with our 32-bit cell. It must be
    matched on the corrected depth, quoting the correction; a corrected
    RESOLUTION ('resolution 1280x1024 (not 1280x960)', the ModLabs Quake III
    Team Arena rows) moves its row the same way."""
    vas = pcell("1024x768", "16(22pf)", "0", prim=ref(138.9, "VAS", "same", "crusher.dm2 (not staged)"))
    vas["rows"][0].update({"verdict": "corrected", "corrected": (
        "result 138.90 fps (number correct), 1024x768. Depth: true 32-bit for the V5 6000, not 16-bit + "
        "22-bit postfilter. The page's text says only the UT result was 22-bit postfilter; only this "
        "chart's generic footnote says otherwise, so keep that caveat.")})
    ml = pcell("1280x960", "32", "0", best=ref(71.0, "ML14", "faster", "route not built"))
    ml["rows"][0].update({"verdict": "corrected", "corrected": (
        "result 71.0 fps; resolution 1280x1024 (not 1280x960); depth 32-bit per the article; no AA")})
    tp = tmp_path / "targets.json"
    tp.write_text(json.dumps({"titles": [{"title": "Quake II", "cells": [vas, ml]}]}))
    r5 = make_round(tmp_path, "cfg5", 5, [
        warm("quake2:retrogl", depth=16),
        cell("q2_1024x16", "quake2:retrogl", "1024x768", 16, 174.0),
        cell("q2_1024x32", "quake2:retrogl", "1024x768", 32, 173.8),
        cell("q2_1280x960", "quake2:retrogl", "1280x960", 32, 126.1),
        cell("q2_1280x1024", "quake2:retrogl", "1280x1024", 32, 120.0)])
    d = ds.build_dataset([r5], tp, None, None)
    got = {(e["res"], e["depth"]): e for e in d["vs_published"]}
    assert ("1024x768", 16) not in got, "matched on the stale '16(22pf)' label"
    e = got[("1024x768", 32)]
    assert e["primary"]["value"] == 138.9 and e["matched_on_correction"] is True
    assert e["published_depth"] == "32" and e["published_cell_label"]["depth"] == "16(22pf)"
    assert any("fact-check's correction" in f and "Depth: true 32-bit" in f and "keep that caveat" in f
               for f in e["flags"])
    assert not any("not plain" in f for f in e["flags"]), "the stale label was given as the reason"
    assert e["like_for_like_cell"] is False
    assert ("1280x960", 32) not in got and got[("1280x1024", 32)]["best"]["value"] == 71.0
    assert not any(u["res"] == "1280x960" for u in d["published_not_covered"])
    md = ds.render_markdown(d, tmp_path)
    (row,) = vs_rows(md, "Quake II", "1024x768x32 (targets.json files it as 1024x768x16(22pf)", "none")
    assert "the fact-check corrects that" in row[1] and "Depth: true 32-bit" in row[6]
    assert "of the cell targets.json files it under" in row[4]


def test_like_for_like_means_the_published_row_ran_our_demo(ds, tmp_path):
    """targets.json's like-for-like = the row ran OUR demo. A cell whose
    parameters all match but whose only published row ran another (or an
    unnamed) demo is not like-for-like: found on the real data, 'ahead DG21 114
    (+52.5%)' against a Celeron 1000 on an unnamed demo had like_for_like_cell
    True and no marker in the table."""
    r5 = make_round(tmp_path, "cfg5", 5, [warm("quake3:retrogl"),
                                          cell("q3_640x16", "quake3:retrogl", "640x480", 16, 160.0),
                                          cell("q3_640x32", "quake3:retrogl", "640x480", 32, 120.0)])
    d = build(ds, tmp_path, [r5])
    e16 = [e for e in d["vs_published"] if e["depth"] == 16][0]
    assert e16["cell_params_match"] is True and e16["flags"] == []
    assert e16["same_demo_reference"] == "no" and e16["like_for_like_cell"] is False
    assert e16["verdict"].startswith("parameters match, but no published row here ran our demo")
    e32 = [e for e in d["vs_published"] if e["depth"] == 32 and e["published_depth"] == "32"][0]
    assert e32["same_demo_reference"] == "yes" and e32["like_for_like_cell"] is True
    md = ds.render_markdown(d, tmp_path)
    assert "| like-for-like | result |" in md
    (r16,) = vs_rows(md, "Quake III Arena", "640x480x16", "none")
    assert r16[-2] == "**no** - a different or unnamed demo" and r16[-1] == "**ahead** +6.7%"
    (r32,) = vs_rows(md, "Quake III Arena", "640x480x32 |", "none")
    assert r32[-2] == "yes - our demo"


def test_a_cold_first_run_is_flagged(ds, tmp_path):
    """A cold first run reads ~8% low (perf_1215/README.md: RtCW's first run
    after other titles read 57.6/58.2, the next 63). Warm-ups were excluded by
    NAME, and nothing checked a reported cell was preceded by a warm run: a
    round run with --only (no warm-up), a failed warm-up, and the first run of
    a title after other titles - every real round's q3_1600x32 and q2_1600x16
    come after RtCW - are COLD, and every comparison of them is NOT
    LIKE-FOR-LIKE. A cell right after an ok run of its own game is warm."""
    r5 = make_round(tmp_path, "cfg5", 5, [
        cell("q3_warm", "quake3:retrogl", "1024x768", 32, None, status="error",
             notes="game exited before the demo"),
        cell("q3_640x32", "quake3:retrogl", "640x480", 32, 120.0),        # after a failed warm-up
        cell("q3_800x32", "quake3:retrogl", "800x600", 32, 118.0),        # after an ok Quake III run
        warm("rtcw:retrogl"), cell("rtcw_1024x32", "rtcw:retrogl", "1024x768", 32, 67.7),
        cell("q3_1280x16", "quake3:retrogl", "1280x1024", 16, 90.0)])     # first Quake III after RtCW
    d = build(ds, tmp_path, [r5])
    cold = {m["res"]: m["cold"] for m in d["measured"]}
    assert "failed warm-up" in cold["640x480"][0] and "`q3_warm`" in cold["640x480"][0]
    assert cold["800x600"] == [] and cold["1024x768"] == []
    assert "first Quake III Arena run after Return to Castle Wolfenstein (`rtcw_1024x32`)" in cold["1280x1024"][0]
    by = {(e["res"], e["published_depth"]): e for e in d["vs_published"]}
    assert any(f.startswith("ours: COLD") for f in by[("640x480", "32")]["flags"])
    assert by[("640x480", "32")]["like_for_like_cell"] is False
    assert any(f.startswith("ours: COLD") for f in by[("1280x1024", "16")]["flags"])
    assert not any("COLD" in f for f in by[("800x600", "n/s")]["flags"])
    md = ds.render_markdown(d, tmp_path)
    assert "0 produced an ok row" not in md and "1 produced an ok row" in md
    assert "**1 produced none** - cfg5/q3_warm (error)" in md
    assert "**COLD first runs: 2 reported row(s)**" in md
    # a round run with --only: nothing ran before its cell
    r = make_round(tmp_path / "only", "cfg5", 5, [cell("q3_640x32", "quake3:retrogl", "640x480", 32, 120.0)])
    d2 = build(ds, tmp_path / "only", [r])
    assert "the first run of its round" in d2["measured"][0]["cold"][0]


def test_the_kernel_is_the_pair_the_display_class_binds(ds, tmp_path):
    """.124 has both kernel pairs on disk and versions.json hashes both
    (v56k_bench VERSION_FILES); the display class says which is BOUND. The
    kernel was always reported as vcrmp/vcrdd, so a round on AmigaMerlin's
    kernel read as vcr-kmd and an AA cost across the two kernels was computed
    as one stack."""
    r5 = make_round(tmp_path, "cfg5", 5, [warm("quake3:retrogl"),
                                          cell("q3_640x32", "quake3:retrogl", "640x480", 32, 100.0)])
    r7 = make_round(tmp_path, "cfg7", 7, [warm("quake3:retrogl", dclass=AM_CLASS),
                                          cell("q3_640x32", "quake3:retrogl", "640x480", 32, 55.0,
                                               dclass=AM_CLASS)])
    d = build(ds, tmp_path, [r5, r7])
    kern = {k["bound"]: k for k in d["stack"]["kernel"]}
    assert (kern["vcr-kmd"]["miniport_md5"], kern["vcr-kmd"]["display_md5"]) == (VCRMP, VCRDD)
    am = kern["vendor"]
    assert (am["miniport_file"], am["miniport_md5"], am["display_file"], am["display_md5"]) == \
        ("3dfxvsm.sys", AMMP, "3dfxvs.dll", AMDD)
    assert "AmigaMerlin 3.1-R11" in am["known_as"][0]
    assert any("DIFFERENT bound kernel pairs" in w for w in d["stack"]["warnings"])
    (cost,) = d["aa_cost"]
    assert cost["ratio"] is None and "kernel" in cost["why"] and "different driver pair is bound" in cost["why"]
    assert cost["aa_unproven"] and "could not be measured" in cost["aa_unproven"]
    assert ds.kernel_key(d["cells"][0]["kernel"]) != ds.kernel_key(d["cells"][1]["kernel"])
    md = ds.render_markdown(d, tmp_path)
    assert "3dfxvsm.sys `83ee5503255fd9f9c2291253221cb466`" in md


def test_an_unrecorded_md5_is_unknown_never_an_identity(ds, tmp_path):
    """v56k_bench writes '-' for a file it could not hash. '-' was kept as if it
    were an md5: two '-' rows were 'the same stack', and the ICD version learned
    for '-' from one row was printed for all of them. Unknown is unknown: no
    version is learned for it, the provenance says NOT RECORDED, and an AA cost
    over an unrecorded ICD is not evidence that AA reached the card. (Every
    real Serious Sam TSE row records its game exe as '-': named, not hidden.)"""
    r5 = make_round(tmp_path, "cfg5", 5, [warm("quake3:retrogl", icd="-", api="opengl-cleanroom-0.1.86"),
                                          cell("q3_640x32", "quake3:retrogl", "640x480", 32, 100.0, icd="-",
                                               api="opengl-cleanroom-0.1.86")])
    r7 = make_round(tmp_path, "cfg7", 7, [warm("quake3:retrogl", icd="-"),
                                          cell("q3_640x32", "quake3:retrogl", "640x480", 32, 52.0, icd="-")])
    d = build(ds, tmp_path, [r5, r7])
    assert [c["icd_md5"] for c in d["cells"]] == [None, None]
    assert ds.md5_or_none("-") is None and ds.md5_or_none("?") is None and ds.md5_or_none(ICD) == ICD
    assert "ICD not recorded" in ds.stack_diff(d["cells"][0], d["cells"][1])
    (icd,) = d["stack"]["icd"]
    assert icd["md5"] is None and icd["version"] is None and icd["lane_versions"] == ["0.1.86", "0.1.89"]
    assert any("do not record the ICD md5" in w for w in d["stack"]["warnings"])
    (cost,) = d["aa_cost"]
    assert cost["aa_evidence"] is None and "ICD md5 is not recorded" in cost["aa_unproven"]
    assert any("ICD 0.1.86 on the no-AA row(s) and 0.1.89 on the AA row(s)" in n for n in cost["notes"])
    md = ds.render_markdown(d, tmp_path)
    assert "OpenGL ICD: md5 **NOT RECORDED**" in md and "ICD `-`" not in md
    # an unrecorded GAME exe is named, on the cost and in the provenance
    tse = make_round(tmp_path / "g", "cfg5", 5, [warm("serioussam2", game="-"),
                                                 cell("tse_1024x32", "serioussam2", "1024x768", 32, 43.5, game="-")])
    tse7 = make_round(tmp_path / "g", "cfg7", 7, [warm("serioussam2", game="-"),
                                                  cell("tse_1024x32", "serioussam2", "1024x768", 32, 16.7, game="-")])
    d2 = build(ds, tmp_path / "g", [tse, tse7])
    (c2,) = d2["aa_cost"]
    assert "game exe md5 is not recorded" in c2["aa_evidence"] and "same game build is not shown" in c2["aa_evidence"]
    assert any("game exe md5 is not recorded" in n for n in d2["stack"]["notes"])


def test_a_screenshot_is_judged_only_against_a_rendered_reference(ds, tmp_path):
    """Three ways a garbage capture read as evidence: (a) a BLANK no-AA reference
    skipped every comparison and the AA capture beside it still 'passed against
    the no-AA frame'; (b) an AA capture with no reference got no mark in the
    index and was not listed, so it looked like a passed one; (c) the no-AA
    capture was said to have passed checks it never gets - so a garbage
    reference became the yardstick."""
    q3 = "quake3_640x480x32_cfg{c}_{l}.png"
    def shots_round(tmp, cfg, fn):
        name = q3.format(c=cfg, l=LABEL[cfg])
        return make_round(tmp, f"cfg{cfg}", cfg, [warm("quake3:retrogl"),
                                                  cell("q3_640x32", "quake3:retrogl", "640x480", 32, 100.0)],
                          shots=[name], tgas={name: fn})
    d = build(ds, tmp_path / "a", [shots_round(tmp_path / "a", 5, black), shots_round(tmp_path / "a", 7, noise)])
    v = {s["aa"]: s["check"] for s in d["shots"]}
    assert v["none"]["verdict"] == "SUSPECT"
    assert v["4x"]["verdict"] == "not checked" and "reference capture is SUSPECT" in v["4x"]["why"][0]
    md = ds.render_markdown(d, tmp_path / "a")
    sec = md.split("## Screenshots")[1].split("## Not measured")[0]
    assert "(not checked)" in sec and "- 640x480x32 4x (cfg 7): **not checked**" in sec
    d = build(ds, tmp_path / "b", [shots_round(tmp_path / "b", 7, noise)])
    (s,) = d["shots"]
    assert s["check"]["verdict"] == "blank check only"
    md = ds.render_markdown(d, tmp_path / "b")
    sec = md.split("## Screenshots")[1].split("## Not measured")[0]
    row = [ln for ln in sec.splitlines() if ln.startswith("| 640x480x32 |")][0]
    assert row.split("|")[4].strip().endswith("(blank check only)")
    assert "- 640x480x32 4x (cfg 7): **blank check only**" in sec
    assert "could not be checked against a rendered no-AA frame" in md.split("## Average fps")[0]
    d = build(ds, tmp_path / "c", [shots_round(tmp_path / "c", 5, noise), shots_round(tmp_path / "c", 7, scene_aa)])
    ref_ = [s for s in d["shots"] if s["aa"] == "none"][0]["check"]
    assert ref_["verdict"] == ds.V_REFERENCE and "the only check a reference frame gets" in ref_["why"][0]
    assert not any(s["aa"] == "none" and s["check"]["verdict"] == "passed" for s in d["shots"])


def test_the_aa_cost_needs_the_same_vsync_state_and_pinned_settings(ds, tmp_path):
    """The same-stack test compared driver md5s only: a vsync-capped no-AA
    baseline, or one run with different pinned cvars, still produced an 'AA
    cost'. Those ratios are refused with the reason; a median over rows with
    different pins is flagged; the 'Pinned on the rows' line names the rows
    that lack the pin rather than claiming it for all of them."""
    def pair(sub, base_kw, aa_kw):
        tmp = tmp_path / sub
        r5 = make_round(tmp, "cfg5", 5, [warm("quake3:retrogl", **base_kw),
                                         cell("q3_640x32", "quake3:retrogl", "640x480", 32, 100.0, **base_kw)])
        r7 = make_round(tmp, "cfg7", 7, [warm("quake3:retrogl", **aa_kw),
                                         cell("q3_640x32", "quake3:retrogl", "640x480", 32, 70.0, **aa_kw)])
        (cost,) = build(ds, tmp, [r5, r7])["aa_cost"]
        return cost
    c = pair("vsync", {"vsync_off": False}, {})
    assert c["ratio"] is None and "the vsync state differs" in c["why"] and "vsync ON" in c["why"]
    assert c["aa_unproven"] and "could not be measured" in c["aa_unproven"]
    c = pair("pins", {"extra": Q3NC}, {})
    assert c["ratio"] is None and "different pinned settings" in c["why"]
    assert "`--cvar r_ext_compressed_textures=0`" in c["why"] and "`nothing pinned`" in c["why"]
    assert pair("same", {"extra": Q3NC}, {"extra": Q3NC})["ratio"] == pytest.approx(0.7)
    a = make_round(tmp_path / "m", "cfg5_a", 5, [warm("quake3:retrogl", extra=Q3NC),
                                                 cell("q3_640x32", "quake3:retrogl", "640x480", 32, 120.0, extra=Q3NC)])
    b = make_round(tmp_path / "m", "cfg5_b", 5, [warm("quake3:retrogl"),
                                                 cell("q3_640x32", "quake3:retrogl", "640x480", 32, 100.0)])
    d = build(ds, tmp_path / "m", [a, b])
    (m,) = [x for x in d["measured"] if x["res"] == "640x480"]
    assert m["n"] == 2 and any("different pinned settings" in f for f in m["flags"])
    md = ds.render_markdown(d, tmp_path)
    assert ("Quake III Arena: 1 of 2 reported row(s); **NOT pinned on** cfg5_b/q3_640x32") in md


def test_the_boot_state_comes_from_the_round(ds, tmp_path):
    """round.json records `reboot` only when v56k_aa_round rebooted the box
    itself; the real no-AA baseline ran with --no-reboot after other work. The
    rounds heading said 'one AA setting per clean boot' without reading it.
    Now each round says its boot state, the heading claims clean boots only
    when every round shows one, and an AA cost across two boot states says so."""
    def rounds(tmp, base_reboot, aa_reboot=REBOOTED, aa_stopped=None):
        return [make_round(tmp, "cfg5", 5, [warm("quake3:retrogl"),
                                            cell("q3_640x32", "quake3:retrogl", "640x480", 32, 100.0)],
                           reboot=base_reboot),
                make_round(tmp, "cfg7", 7, [warm("quake3:retrogl"),
                                            cell("q3_640x32", "quake3:retrogl", "640x480", 32, 60.0)],
                           reboot=aa_reboot)]
    d = build(ds, tmp_path / "a", rounds(tmp_path / "a", None))
    assert [(r["name"], r["clean_boot"]) for r in d["rounds"]] == [("cfg5", None), ("cfg7", True)]
    assert "--no-reboot" in d["rounds"][0]["boot"] and "is BACK" in d["rounds"][1]["boot"]
    (cost,) = d["aa_cost"]
    assert any(n.startswith("boot state differs") and "cfg5" in n and "cfg7" in n for n in cost["notes"])
    md = ds.render_markdown(d, tmp_path)
    assert "### Rounds (one AA setting per clean boot)" not in md
    assert "NOT every round started from a clean boot" in md and "**no reboot record** (--no-reboot)" in md
    d = build(ds, tmp_path / "b", rounds(tmp_path / "b", REBOOTED))
    assert "### Rounds (one AA setting per clean boot)" in ds.render_markdown(d, tmp_path)
    assert not any("boot state" in n for n in d["aa_cost"][0]["notes"])
    assert ds.boot_state({"reboot": "rebooting: refused", "stopped": "safe-reboot refused"})[0] is False


def test_targets_verdict_prose_is_not_passed_through(ds, tmp_path):
    """targets.json's no_published_number text mixes reference figures with
    verdicts on runs OUTSIDE this dataset: 'Already beaten (93.1)' rests on a
    1280x960 cell measured with ICD 0.1.76, and 'NOT beaten: all-ours 59.6 at
    1024x768x32' contradicts this dataset's own RtCW cell. Only the reference
    figures are printed, marked as not from this dataset."""
    tp = write_targets(tmp_path)
    t = json.loads(tp.read_text())
    t["no_published_number"] = [
        {"title": "Counter-Strike 1.6", "target": "AmigaMerlin on .124: 52.7-54.5 at 1280x960x32 "
         "(docs/v56k-benchmark-plan.md:805). Already beaten (93.1). Keep it as a regression guard; "
         "LTT's Half-Life 119 is context."},
        {"title": "Return to Castle Wolfenstein", "target": "AmigaMerlin on .124 with Wicked3D: 117.9 / 91.9 "
         "at 1024x768 16/32 (oglglide.md:149). NOT beaten: all-ours 59.6 at 1024x768x32, hybrid 97.6 at "
         "1024x768x16."}]
    tp.write_text(json.dumps(t))
    r5 = make_round(tmp_path, "cfg5", 5, [warm("cs16"), cell("cs_1024x32", "cs16", "1024x768", 32, 89.2),
                                          warm("rtcw:retrogl"),
                                          cell("rtcw_1024x32", "rtcw:retrogl", "1024x768", 32, 67.7)])
    d = ds.build_dataset([r5], tp, None, None)
    npub = {e["title_key"]: e for e in d["no_published"]}
    assert npub["cs16"]["targets_reference"][0].startswith("AmigaMerlin on .124: 52.7-54.5 at 1280x960x32")
    assert npub["cs16"]["targets_text_withheld"] == 2 and npub["rtcw:retrogl"]["targets_text_withheld"] == 1
    blob = json.dumps(d["no_published"]) + ds.render_markdown(d, tmp_path)
    for gone in ("beaten", "Already", "59.6", "97.6", "93.1", "regression guard"):
        assert gone not in blob, gone
    md = ds.render_markdown(d, tmp_path)
    assert "117.9 / 91.9" in md and "NOT from this dataset" in md


def test_a_directory_a_finished_round_never_recorded_is_not_a_result(ds, tmp_path):
    """The project keeps aborted re-runs beside a round (matrix_noaa/
    aborted_compressed). Every sub-directory was treated as an attempted cell,
    so an unlisted 80 fps attempt beside a finished round's 120 became a median
    of 100. Once round.json is finished or stopped, a directory it does not list
    is excluded with the reason and listed; while the round runs, an unlisted
    directory is the cell still in progress."""
    r5 = make_round(tmp_path, "cfg5", 5, [warm("quake3:retrogl"),
                                          cell("q3_640x32", "quake3:retrogl", "640x480", 32, 120.0)])
    x = make_round(tmp_path / "x", "x", 5, [cell("q3_640x32_aborted_compressed", "quake3:retrogl",
                                                 "640x480", 32, 80.0)])
    (x / "q3_640x32_aborted_compressed").rename(r5 / "q3_640x32_aborted_compressed")
    d = build(ds, tmp_path, [r5])
    (m,) = d["measured"]
    assert (m["fps"], m["n"]) == (120.0, 1)
    (gone,) = [c for c in d["cells"] if c["name"] == "q3_640x32_aborted_compressed"]
    assert gone["reported"] is False and "not recorded by the round" in gone["excluded_because"]
    assert [u["name"] for u in d["unrecorded"]] == ["q3_640x32_aborted_compressed"]
    assert d["rounds"][0]["unrecorded_dirs"] == ["q3_640x32_aborted_compressed"]
    assert d["rounds"][0]["cells_attempted"] == 1
    md = ds.render_markdown(d, tmp_path)
    assert "cfg5/q3_640x32_aborted_compressed" in md and "never recorded" in md
    # a round still running: the unlisted directory is its cell in progress
    run = make_round(tmp_path / "run", "cfg5", 5, [warm("quake3:retrogl")], finished=False)
    y = make_round(tmp_path / "y", "y", 5, [cell("q3_640x32", "quake3:retrogl", "640x480", 32, 118.0)])
    (y / "q3_640x32").rename(run / "q3_640x32")
    d2 = build(ds, tmp_path / "run", [run])
    assert [(c["name"], c["reported"]) for c in d2["cells"]] == [("q3_640x32", True)]
    assert d2["unrecorded"] == []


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
        rj = json.loads((rd / "round.json").read_text())
        cfg = rj["cfg"]
        listed = {c.get("name") for c in rj.get("cells") or []}
        ended = bool(rj.get("finished") or rj.get("stopped"))
        for sub in rd.iterdir():
            if ended and sub.name not in listed:
                continue          # never recorded by a round that has ended: not a result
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
        if e["like_for_like_cell"]:
            assert not e["flags"] and e["same_demo_reference"] in ("yes", "inferred")
    proven = {(c["title_key"], c["res"], c["depth"], c["aa"]) for c in d["aa_cost"] if c["aa_evidence"]}
    for e in d["vs_published"]:
        if e["aa"] != "none" and (e["title_key"], e["res"], e["depth"], e["aa"]) not in proven:
            assert not e["like_for_like_cell"] and any("AA application unproven" in f for f in e["flags"])
    assert all(n["reason"] for n in d["not_measured"])
    for rd, r in zip(dirs, d["rounds"]):
        assert r["stopped"] == json.loads((rd / "round.json").read_text()).get("stopped")
    for s in d["shots"]:
        assert s["check"]["verdict"] in ds.SHOT_VERDICTS
        if s.get("stats") and s["stats"]["blank"]:
            assert s["check"]["verdict"] == "SUSPECT", s["path"]
        if s["check"]["verdict"] == "passed":
            assert s["aa"] != "none", "a reference frame cannot pass a check it never gets"
    md = ds.render_markdown(d, REPO)
    assert "## Not measured, with the reason" in md


def test_a_candidate_icd_builds_rows_are_refused_not_filed_as_the_release(ds, tmp_path):
    """A candidate build's tag carries a suffix (`voodoo-cleanroom 0.1.100-lsplit4`, the bench's
    api `opengl-cleanroom-0.1.100-lsplit4`). VER_RE reads its first three numbers, so its rows
    would have been published as ICD 0.1.100. They are refused, the build named."""
    r5 = make_round(tmp_path, "cfg5", 5, [
        warm("quake3:retrogl"),
        cell("q3_cand", "quake3:retrogl", "1024x768", 32, 133.6, api="opengl-cleanroom-0.1.100-lsplit4"),
        cell("q3_rel", "quake3:retrogl", "800x600", 32, 150.0)])
    d = build(ds, tmp_path, [r5])
    by = {c["name"]: c for c in d["cells"]}
    assert by["q3_cand"]["reported"] is False
    assert by["q3_cand"]["icd_version"] == "0.1.100-lsplit4"
    assert "candidate ICD build (voodoo-cleanroom 0.1.100-lsplit4)" in by["q3_cand"]["excluded_because"]
    assert by["q3_rel"]["reported"] is True and by["q3_rel"]["icd_version"] == "0.1.89"
    # the engine string names it too, on any lane (an allours api ends in a Glide variant)
    row = {"api": "opengl-allours-0.1.100-lsplit4-094stats",
           "engine": "quake3.exe (retail 1.32c; retrogl.dll voodoo-cleanroom 0.1.100-lsplit4 over OUR h5 glide3x md5 x)"}
    assert ds.CANDIDATE_ENGINE_RE.search(row["engine"]).group(1) == "0.1.100-lsplit4"
    assert ds.CANDIDATE_ENGINE_RE.search("retrogl.dll voodoo-cleanroom 0.1.99 over") is None
    assert ds.CANDIDATE_API_RE.match("opengl-cleanroom-0.1.99") is None
