"""iter1222 Apply stage (Voodoo 2 lane, .243): the evidence for the candidate glide2x cff8df2d (fork
voodoo2-g3-iter e2706dd: GLIDE_PACKED_RGB=0 with its own unpacked-colour triangle setup procs), recomputed.

- v2iter 3 (triangles, frames 0-14; points and lines, frames 15-20): the candidate, its predecessor
  593e9493 and a repeat equal 3dfx's frames by checksum in all 21; the deployed f469ceea in 2.
- v2dither: the candidate's six scenes are 3dfx's.
- Speed: four arms interleaved (A f469ceea, B 593e9493, B2 cff8df2d, S 3dfx's own GLIDE2X), every
  number from each run's results.json: the lane's rule (X mean >= A mean - A spread) holds for B2 in
  both conditions and fails for B.
- Quake II, fixed clock: B2 equal to 3dfx in all 28 frames, below the deployed build in every one.
- Neither game calls a point, line, AA or polygon path (g2rec over a whole timedemo of each).
- Half-Life: a 3dfx-recorded call stream (frames 420-423) replayed through each DLL - the candidate
  draws 3dfx's picture exactly; two 3dfx recordings of the same demo differ (the game's calls vary);
  the candidate's own game run, recomputed from the committed comparisons.
- The deploy (2026-12-23 01:07) and its smoke run, and the box left as found but for that file
  (and Quake II's autoexec.cfg, rewritten by the host's favourites service after the hold).
- APPLY.md quotes these numbers: a table or a sentence its evidence does not give back fails.
- The lane pin (fork_source_support.V2_PIN) is the deployed build's commit, which sends the colour
  unpacked through its own setup procs.
Evidence: voodoo-cleanroom/voodoo2/results/iter1222/apply (APPLY.md).
"""
import glob
import json
import os
import re
import statistics
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fork_source_support as fss  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
IT = os.path.join(ROOT, "voodoo-cleanroom", "voodoo2", "results", "iter1222")
AP = os.path.join(IT, "apply")
A, B, B2 = "f469ceea753904b1264f3597b2ec7bfc", "593e94930429bdb3ea3f3890cf3ea7e6", "cff8df2dc0681bf6608c34b6b32f42da"
G3DFX = "33688d39d219b8531397665d5d57e455"


def j(*p):
    with open(os.path.join(AP, *p)) as f:
        return json.load(f)


def test_the_candidate_build_record():
    b = open(os.path.join(AP, "candidate_BUILD.txt")).read()
    assert re.search(r"^tree: .*v2fork-iter @ e2706dd \(voodoo2-g3-iter\)$", b, re.M)
    assert "+uncommitted" not in b
    assert re.search(r"^%s  238606  glide2x_v2\.dll$" % B2, b, re.M)
    assert "3dfx art signatures found: none" in b
    audit = b.split("audit (allowed functions only):", 1)[1]
    assert set(re.findall(r"<(\w+)>", audit)) == {"_check_feature", "_mark_section_writable", "__GetPEImageBase"}


def test_v2iter3_points_lines_and_triangles():
    runs = j("v2iter3", "runs_20261222-230802.json")
    assert runs["exe"]["md5"] == "5c135027004cff1eb4620e423af49f68"
    by = {r["label"]: r for r in runs["runs"]}
    want = {"a3_g2_3dfx": "system", "a3_g2_3dfx_b": "system", "a3_g2_b2": B2, "a3_g2_b2_b": B2,
            "a3_g2_b": B, "a3_g2_a": A}
    for label, dll in want.items():
        r = by[label]
        assert (r["dll"] if isinstance(r["dll"], str) else r["dll"]["md5"]) == dll, label
        assert r["exited"] is True and r["dialogs_after"] == [] and len(r["frames"]) == 21
    ref = [f["md5"] for f in by["a3_g2_3dfx"]["frames"]]
    same = {k: sum(a == b for a, b in zip(ref, [f["md5"] for f in r["frames"]])) for k, r in by.items()}
    assert same == {"a3_g2_3dfx": 21, "a3_g2_3dfx_b": 21, "a3_g2_b2": 21, "a3_g2_b2_b": 21, "a3_g2_b": 21,
                    "a3_g2_a": 2}
    c = j("v2iter3", "compare.json")
    scene_b = {f: c["frames"][f] for f in ("15", "16", "17", "18", "19", "20")}
    assert all(v["scene"] == "B" for v in scene_b.values())
    assert [v["a3_g2_a"]["pixels"] for v in scene_b.values()] == [71775, 71768, 72468, 71800, 71775, 71775]
    assert all(v["a3_g2_b2"]["pixels"] == 0 and v["repeat_a3_g2_3dfx_b"] == 0 for v in scene_b.values())
    # the deployed build's points and lines: every region wrong, far more than one step
    reg = scene_b["15"]["a3_g2_a"]["regions"]
    assert reg["points_grid"] == 3838 and reg["lines_comb"] == 30672
    assert scene_b["15"]["a3_g2_a"]["max_step_rgb"] == [31, 63, 31]


def test_v2dither_scenes_over_the_candidate():
    d = j("dith", "compare_v2dither.json")
    ref = {k: v["md5"] for k, v in d["runs"]["g2_3dfx"]["scenes"].items()}
    got = {k: v["md5"] for k, v in d["runs"]["g2_b2"]["scenes"].items()}
    assert got == ref and set(ref.values()) == {"e3c5b4064296b87da36e58242492dcdc",
                                                 "210d809572b1812af7a3780ce9199bbe",
                                                 "aa22b554399633ac3980ec4c9884bbd8"}
    assert all(v["differ"] == 0 for v in d["runs"]["g2_b2"]["scenes"].values())
    runs = j("dith", "runs_20261222-230836.json")
    assert [r["dll"] if isinstance(r["dll"], str) else r["dll"]["md5"] for r in runs["runs"]] == ["system", B2]


def speed_runs():
    per = {}
    paths = sorted(glob.glob(os.path.join(AP, "speed", "runs", "*", "results.json")))
    assert len(paths) == 28
    for p in paths:
        r = json.load(open(p))
        staged = r["glide"]["glide2x.dll"]
        arm = ("S" if staged == "stock (SYSTEM)" else "A" if staged.endswith(A) else
               "B" if staged.endswith(B) else "B2" if staged.endswith(B2) else None)
        assert arm, staged
        assert re.fullmatch(r"(apw|ap|apr)_%s(_\d)?" % arm, r["label"]), (r["label"], arm)
        assert r["frames"] == 688 and r["renderer"] == "3Dfx Interactive Voodoo^2(tm)" and r["mode_ran"] == "640x480"
        assert r.get("wedged", []) == [] and r["unverified"] == [] and r["dialogs_after"] == []   # (3dfx: no trace, no wedge check)
        # the game folder held the deployed f469ceea before and after every run
        assert r["game_local_before"]["glide2x.dll"]["md5"] == A and r["game_local_after"]["glide2x.dll"]["md5"] == A
        if r["label"].startswith("apw_"):
            continue                                        # the four warm-ups are not timed
        cond = "renderer" if r["cvars"] == {"s_initsound": "0"} else "sound"
        if cond == "sound":
            assert r["cvars"] == {"s_khz": "22", "s_primary": "0"}
        per.setdefault(cond, {}).setdefault(arm, []).append((r["label"], r["fps"]))
    return per


def test_speed_rule_four_arms():
    per = speed_runs()
    fps = {c: {a: [f for _, f in v] for a, v in d.items()} for c, d in per.items()}
    assert {c: {a: len(v) for a, v in d.items()} for c, d in fps.items()} == {
        "sound": {"A": 4, "B": 4, "B2": 4, "S": 4}, "renderer": {"A": 2, "B": 2, "B2": 2, "S": 2}}
    want = {"sound": {"A": 25.700, "B": 24.750, "B2": 26.025, "S": 26.350},
            "renderer": {"A": 29.900, "B": 29.050, "B2": 30.200, "S": 30.400}}
    for cond, arms in fps.items():
        a = arms["A"]
        floor = statistics.mean(a) - (max(a) - min(a))
        for arm, mean in want[cond].items():
            assert round(statistics.mean(arms[arm]), 3) == mean, (cond, arm)
        assert statistics.mean(arms["B2"]) >= floor                    # gate (c) for the candidate
        assert statistics.mean(arms["B"]) < floor                      # Measure's candidate still fails
        assert min(arms["B2"]) > max(arms["B"])                        # the setup procs are worth it
    assert (round(statistics.mean(fps["sound"]["A"]) - 0.9, 3), round(statistics.mean(fps["renderer"]["A"]) - 0.2, 3)) \
        == (24.8, 29.7)
    rule = j("speed", "rule.json")
    assert rule["sound"]["B2"]["X_not_slower"] and rule["renderer only"]["B2"]["X_not_slower"]
    assert not rule["sound"]["B"]["X_not_slower"] and not rule["renderer only"]["B"]["X_not_slower"]


def test_speed_rule_holds_without_the_two_cells_this_stage_touched():
    """Two B2 cells had one DIRLIST of this stage's inside their timed demo (APPLY.md): the rule
    must not depend on them."""
    per = speed_runs()
    an = j("speed", "speed_analysis.json")
    touched = {r["cell"] for r in an for c in (r.get("contacts_in_demo") or [])
               if c["who"].startswith("closed connection") and c["inside"] == "certain"}
    assert touched == {"ap_B2_3", "apr_B2_2"}
    for cond, arms in per.items():
        a = [f for _, f in arms["A"]]
        b2 = [f for l, f in arms["B2"] if l not in touched]
        assert b2 and statistics.mean(b2) >= statistics.mean(a) - (max(a) - min(a))


def test_quake2_fixed_clock_gate_b():
    cmp = os.path.join(AP, "q2shots", "cmp")
    L = lambda n: json.load(open(os.path.join(cmp, n + ".json")))["per_frame"]
    b2, a, s, x, r2, mb = (L("ap_q2_B2_vs_3dfx1"), L("ap_q2_A_vs_3dfx1"), L("ap_q2_3dfx2_vs_3dfx1"),
                           L("ap_q2_3dfx1_vs_measure3dfx1"), L("ap_q2_B2_vs_3dfx2"), L("ap_q2_B2_vs_measureB"))
    assert len(b2) == len(a) == len(r2) == len(mb) == 28 and len(s) == len(x) == 32
    assert all(v["offset"] == 1 for v in b2.values()) and all(v["offset"] == 1 for v in a.values())
    gt8 = [v["px_gt8"] for v in b2.values()]
    assert statistics.median(gt8) == 0 and max(gt8) <= 11                   # the lane's bar
    assert all(b2[n]["px_any"] < a[n]["px_any"] for n in b2)                # fewer than f469ceea, every frame
    assert all(v["px_any"] == 0 for d in (b2, s, x, r2, mb) for v in d.values())
    ga = [v["px_gt8"] for v in a.values()]
    assert (statistics.median(ga), max(ga)) == (127, 605)                    # as Measure found it
    t = open(os.path.join(AP, "q2shots", "q2_fixed_table.md")).read()
    assert "Gate (b): B2 median 0.0 (bar 0), max 0 (bar 11), any below A's in 28 of 28 frames -> PASS" in t
    for run, shots, md5 in (("apf3dfx1", 32, None), ("apfB2", 28, B2), ("apf3dfx2", 32, None)):
        p = glob.glob(os.path.join(AP, "q2shots", "runs", "*_" + run, "results.json"))
        assert len(p) == 1
        r = json.load(open(p[0]))
        g = r["glide"]
        if md5:
            assert g["glide2x.dll"].endswith(md5)
        else:
            assert g["glide2x.dll"].endswith("d79d30c079615c11756bb9b767fb1d3d") and g["G2STOCK.DLL"].endswith(G3DFX)
        assert len(r["shots_got"]) == shots and r["frames"] == 688 and not r.get("unverified")


# ---- what the games call -------------------------------------------------------------------------

def test_the_games_draw_only_triangles():
    """The unpacked colour also changed the point, line, AA and polygon paths, and v2iter 3 covers
    only points and lines (README): neither game calls any of them - g2rec in front of 3dfx's
    Glide over one whole timedemo of each."""
    for name, swaps, tris in (("hl_counts.json", 2542, 3513700), ("q2_counts.json", 805, 2499800)):
        c = j("counts", name)
        assert c["sessions"] == 1 and c["swaps"] == swaps and c["last_swap"] == swaps
        d = c["draw_counts"]
        assert d["grDrawTriangle"] == tris and d["grBufferSwap"] == swaps
        others = {k: v for k, v in d.items()
                  if k.startswith(("grDraw", "grAADraw", "guDraw", "guAADraw")) and k != "grDrawTriangle"}
        assert len(others) == 14 and set(others.values()) == {0}, (name, others)


# ---- Half-Life: the right edge (review fix 3) ----------------------------------------------------

REPLAY_SNAP = "77bea50727450714a884f0d896f74bfa"     # the game's own read-back of frame 422, under 3dfx


def test_half_life_replay_draws_the_3dfx_picture():
    """Frames 420-423 of a call stream recorded over 3dfx's Glide (round C3), replayed through each
    DLL by v2play: the candidate (d_b2, e_b2) and 593e9493 (d2_b) return the game's own read-back of
    frame 422 exactly, as 3dfx replaying itself does, twice; f469ceea (d_a, e_a) differs in 55
    pixels, its packed colour, nowhere near the right edge. Forcing the control word to 007f for
    every call (E) changes nothing."""
    snap = {}
    for name in ("cmpD", "cmpD2", "cmpE"):
        (s,) = j("replay", name + ".json")["snap"]
        assert (s["id"], s["frame"], s["region"]) == (71, 423, [0, 0, 640, 480])
        snap.update(s["runs"])
    assert sorted(snap) == ["d2_3dfx", "d2_b", "d_3dfx", "d_3dfx2", "d_a", "d_b2", "e_3dfx", "e_a", "e_b2"]
    for k in ("d_3dfx", "d_3dfx2", "d_b2", "d2_3dfx", "d2_b", "e_3dfx", "e_b2"):
        assert snap[k]["ok"] == 1 and snap[k]["md5"] == REPLAY_SNAP and snap[k]["vs_game"]["px"] == 0, k
    for k in ("d_a", "e_a"):
        v = snap[k]["vs_game"]
        assert snap[k]["md5"] == "370e763c63ec1a0a179702eefd201cc7"
        assert (v["px"], v["px_gt8"], v["bbox"]) == (55, 6, [165, 191, 178, 232]), k
    pd, pe = j("replay", "playD.json"), j("replay", "playE.json")
    assert pd["window"] == pe["window"] == "420-423" and pd["calls"] == pe["calls"] == 31794
    assert pd["draw_frames"] == [420, 423] and pd["snap_reads"] == [71]
    assert pd["force_cw"] is None and pe["force_cw"] == "007f"
    assert pd["bisect"] == {"frame": 422, "x": [608, 639], "rows": [0, 479], "buffer": 1}
    assert pd["script"]["md5"] == "d94329da7418808d693acca9686456cc"
    # the band x 608-639 read back after each triangle of frame 422 that reaches it: equal in
    # columns 608-638 for every DLL. Column 639 is our grLfbReadRegion's own fault (APPLY.md): it
    # never writes the last column of such a read, in any of our builds.
    for run, b in j("replay", "band_cols.json").items():
        assert b == {"bisect_reads": 71, "px_differing_in_cols_608_638": 0, "px_differing_in_col_639": 13279,
                     "ours_col639_always_0": True}, run
    for name, runs in (("cmpD", ("d_a", "d_b2")), ("cmpD2", ("d2_b",)), ("cmpE", ("e_a", "e_b2"))):
        bis = j("replay", name + ".json")["bisect"]
        for r in runs:
            # the reads at which the difference against 3dfx changed: only ever column 639, where
            # ours reads 0, growing to the whole column (480 rows) and never fixed again
            ch = bis[r]["changes"]
            assert bis[r]["reads"] == 71 and bis[r]["first_differing_read"] == 1 and len(ch) == 35
            ex = [(x, got) for e in ch for x, _, _, got in e["examples"]]
            assert ex and {x for x, _ in ex} == {639} and all(got == [0, 0, 0] for _, got in ex), (name, r)
            assert sum(e["new"] for e in ch) == max(e["differ"] for e in ch) == 480
            assert sum(e["fixed"] for e in ch) == 0
    d3 = j("replay", "cmpD.json")["bisect"]["d_3dfx2"]        # 3dfx replaying itself: no difference at all
    assert d3["first_differing_read"] is None and [e["differ"] for e in d3["changes"]] == [0]


def test_two_3dfx_recordings_of_the_same_demo_differ():
    """Two g2rec recordings of the same Half-Life timedemo, both over 3dfx's Glide (rounds C2 s1 and
    C3), triangle by triangle (tools/tricmp.py): the same triangles and vertices, but 237-240 a
    frame take their lightmap (TMU 1) from a different address - 17 of those that reach x 608-639 -
    and frame 420's lightmap downloads differ in two places. The game feeds the DLL different
    lightmaps run to run; their shot 420s differ in 594 pixels > 8."""
    t = j("replay", "tricmp_s1_vs_c3.json")
    want = {"420": (5910, 237, 22, 2, (43, 17, 13)), "421": (5910, 237, 27, 0, (40, 17, 13)),
            "422": (5909, 240, 17, 0, (40, 17, 13))}
    assert sorted(t) == sorted(want)
    for n, (tris, tmu1, junk, dls, band) in want.items():
        f = t[n]
        assert f["triangles"] == [tris, tris]
        # no triangle differs in its TMU 0 texture or in a vertex word the mode reads
        assert f["per_triangle"] == {"same": tris - tmu1 - junk, "tmu1": tmu1, "junk11/14 only": junk}
        assert (f["band"]["same"], f["band"]["tmu1"], f["band"]["junk11/14 only"]) == band
        assert f["downloads_differing"] == dls
    assert {x[0][0] for x in t["420"]["download_examples"]} == {"grTexDownloadMipMap 1 a:1ec560 0x3 ti:8,1,3,10",
                                                                "grTexDownloadMipMap 1 a:1f7010 0x3 ti:8,2,3,10"}
    g = j("replay", "g2cmp_s1_vs_c3.json")["frames"]          # the line-level view agrees on the counts
    assert [g[n]["triangles"] for n in ("420", "421", "422")] == [[5910, 5910], [5910, 5910], [5909, 5909]]
    assert [g[n]["band_triangles"] for n in ("420", "421", "422")] == [73, 70, 70]
    assert g["423"]["reads_b"] == ["grLfbReadRegion 0 0 0 640 480 1280 o:06d99234"]
    assert REPLAY_SNAP in g["423"]["first_difference"]["b"][0]
    s = j("replay", "shots420_s1_vs_c3.json")
    assert (s["px_gt8"], s["bbox_gt8"], s["px_gt8_x608_639"]) == (594, [83, 10, 633, 472], 176)


HL_COLS = [("B2 cff8df2d vs 3dfx new", "apply/hl/cmp/hl_B2_vs_3dfxnew"),
           ("B2 vs 3dfx 18:31", "apply/hl/cmp/hl_B2_vs_3dfx1831"),
           ("B2 vs 3dfx 13:44", "apply/hl/cmp/hl_B2_vs_3dfx1344"),
           ("B2 vs A f469ceea", "apply/hl/cmp/hl_B2_vs_A_f469ceea"),
           ("B2 vs B 593e9493", "apply/hl/cmp/hl_B2_vs_Bnew_593e9493"),
           ("Measure: B 593e9493 vs 3dfx new", "measure/hl/cmp/hl_Bnew_vs_3dfxnew"),
           ("Measure: A f469ceea vs 3dfx new", "measure/hl/cmp/hl_Bdither_f469ceea_vs_3dfxnew"),
           ("Measure: 3dfx 18:31 vs 3dfx new", "measure/hl/cmp/hl_3dfxnew_vs_3dfx1831")]


def test_half_life_game_run_of_the_candidate():
    """The candidate in Measure's Half-Life cell (Sc), on .243: hl_table_B2.md recomputed from the
    committed comparisons. Frames 419-421 depart from 3dfx by 258-271 pixels (> 8 in a channel),
    fewer than f469ceea (286-289) and 593e9493 (393-424) did, more than 3dfx against itself (43-53)."""
    run = os.path.join(AP, "hl", "batch_20261223-010000_apB2hl", "20261223-010000_Sc")
    r = json.load(open(os.path.join(run, "results.json")))
    assert r["glide"] == {"glide2x.dll": "glide2x_v2.dll md5 " + B2}
    assert r["dialogs_after"] == [] and r["mode"] == "640x480x16" and r["host_framerate"] == "0.04"
    # a shot run, like Measure's cells (which had 1 and 2 such polls): its fps is not a timing
    assert r["unverified"] == ["!!! 3 poll(s) of the box may have landed inside the timed demo (--quiet-for too short)",
                               "!!! a shot run (snapshots and a fixed host_framerate) - not a timing"]
    assert "grSstWinOpen ok: 640x480, 3 colour buffer(s), 1 aux" in open(os.path.join(run, "trace.log")).read()
    cols = [json.load(open(os.path.join(IT, p + ".json"))) for _, p in HL_COLS]
    frames = sorted(cols[0]["per_frame"], key=int)
    assert len(frames) == 24 and all(sorted(c["per_frame"], key=int) == frames for c in cols)
    lines = open(os.path.join(AP, "hl", "hl_table_B2.md")).read().splitlines()
    assert lines[0] == "| frame | " + " | ".join("**%s**" % h if i == 0 else h for i, (h, _) in enumerate(HL_COLS)) + " |"
    rows = {ln.split("|")[1].strip().strip("*"): [c.strip().strip("*") for c in ln.split("|")[2:-1]]
            for ln in lines[2:] if ln.startswith("|")}
    for n in frames:
        assert rows[n] == [str(c["per_frame"][n]["px"]) for c in cols], n
    tail = ["%s / %d" % (statistics.median([c["per_frame"][n]["px"] for n in frames]),
                         max(c["per_frame"][n]["px"] for n in frames)) for c in cols]
    assert rows["median / max"] == tail
    assert tail[0] == "1.0 / 271" and [cols[0]["per_frame"][n]["px"] for n in ("419", "420", "421")] == [263, 258, 271]
    e = j("hl", "cmp", "hl_right_edge_f419_421_B2.json")
    assert e["box"] == "x 608-639, all rows" and e["sets"]["B"].endswith("apB2hl/20261223-010000_Sc")
    got = {n: (v["B"]["px_gt8"], v["A"]["px_gt8"], v["other"]["px_gt8"], v["B_and_A_both_gt8"], v["B_and_other_both_gt8"])
           for n, v in e["frames"].items()}
    assert got == {"419": (187, 173, 336, 0, 154), "420": (206, 172, 373, 0, 177), "421": (212, 173, 387, 0, 187)}


# ---- the deploy ----------------------------------------------------------------------------------

def test_the_deploy_its_smoke_run_and_the_box_left_as_found():
    log = open(os.path.join(AP, "deploy_stdout.log")).read()
    assert "E:\\GAMES\\Quake2Win9x\\glide2x.dll now: %s (244750 bytes)" % A in log
    assert "E:\\GAMES\\Quake2Win9x\\glide2x.dll: %s -> %s - OK" % (A, B2) in log
    assert "results/deploy_20261223-010734" in log
    s = j("smoke", "results.json")
    assert s["label"] == "apply_smoke" and s["game_dir"] == "E:\\GAMES\\Quake2Win9x" and s["gl_driver"] == "3dfxgl"
    assert s["glide"] == {} and s["cvars"] == {"s_khz": "22", "s_primary": "0"}       # --dll keep: the deployed file
    assert s["renderer"] == "3Dfx Interactive Voodoo^2(tm)" and (s["frames"], s["fps"]) == (688, 26.1)
    assert s["dialogs_after"] == [] and s["wedged"] == [] and s["unverified"] == []
    # only our builds write the flight recorder; 3dfx's Glide leaves no trace
    t = open(os.path.join(AP, "smoke", "trace.log")).read()
    assert "grSstWinOpen ok: 640x480, 3 colour buffer(s), 1 aux" in t and "DllMain: PROCESS_DETACH" in t
    # the box: as found at 23:03 but for the deployed file. The last snapshot (01:20, after the
    # restores) also shows Quake II's autoexec.cfg rewritten - by the host's favourites service at
    # 01:11:46, its first pass after the hold was released (it had skipped .243 for the whole
    # hold); the snapshot taken under the hold at 01:10:20 still had the file as found.
    pre, held, fin = j("state", "pre_230348.json"), j("state", "final_011020.json"), j("state", "final_012059.json")
    q2 = "E:\\GAMES\\Quake2Win9x\\glide2x.dll"
    favs = "E:\\GAMES\\Quake2Win9x\\baseq2\\autoexec.cfg"
    assert pre["md5"][q2] == [A, 244750] and held["md5"][q2] == fin["md5"][q2] == [B2, 238606]
    assert held["md5"][favs] == pre["md5"][favs] == ["2d35fe672367c1efe6d99d3c2fcad825", 5298]
    assert fin["md5"][favs] == ["a83e563088968976d08bf7079d17f3b5", 5186]
    assert {k for k in pre["md5"] if pre["md5"][k] != fin["md5"][k]} == {q2, favs}
    for k in ("dialogs", "procs", "hl_dlls", "v2_dlls", "ls_hl_root", "ls_hl_valve", "ls_v2", "ls_e_root", "hl_settings"):
        assert pre[k] == fin[k], k
    swap = lambda l, name: sorted(x for x in l if x[0] != name)
    assert swap(pre["q2_dlls"], "glide2x.dll") == swap(fin["q2_dlls"], "glide2x.dll")
    assert ["glide2x.dll", 238606] in fin["q2_dlls"] and ["glide2x.dll", 238606] in fin["ls_q2_root"]
    assert swap(pre["ls_q2_baseq2"], "autoexec.cfg") == swap(fin["ls_q2_baseq2"], "autoexec.cfg")   # qconsole.log put back
    assert [w["class"] for w in fin["winlist"]["windows"]] == ["tty", "Progman"]     # TIMER9X's console: the box's own


# ---- the lane pin ---------------------------------------------------------------------------------

ADOPTED = "e2706dd1bcdaffce7bccdfef318de4c77a0d72a1"    # voodoo2-g3-iter: the source of cff8df2d
UNPACKED = "3184842ec8dd917f5768be20fc8088f1c613a88b"   # GLIDE_PACKED_RGB=0 (Measure's 593e9493)
PACKED = "eb967c44fe50cd8274aad9924ff28cfc06783541"     # f469ceea's source, deployed until 2026-12-23


def test_the_lane_pin_is_the_deployed_unpacked_build():
    """fork_source_support.V2_PIN is the fork commit the lane's source tests read. Since the Apply
    stage deployed cff8df2d it is e2706dd, where Glide 2 cvg sends the vertex colour unpacked
    (GLIDE_PACKED_RGB=0) and, by default, through its own setup procs (GLIDE_UNPACKED_PROCS=1).
    Moving the pin back to a packed commit, or the Makefile back to packed, fails here."""
    assert (fss.V2_PIN, fss.V2_PIN_BRANCH) == (ADOPTED, "voodoo2-g3-iter")
    root, git_root, why = fss.v2_fork(ROOT)
    if root is None:
        pytest.skip("the Voodoo 2 fork at the lane pin is unavailable - the unpacked switch is NOT checked: %s" % why)
    assert fss.is_ancestor(git_root, UNPACKED, ADOPTED) and fss.is_ancestor(git_root, PACKED, ADOPTED)
    src = Path(root) / "glide2x" / "cvg" / "glide" / "src"
    mk = "\n".join(ln for ln in (src / "Makefile.mingw").read_text(errors="replace").splitlines()
                   if not ln.lstrip().startswith("#"))
    assert re.findall(r"-DGLIDE_PACKED_RGB=\d", mk) == ["-DGLIDE_PACKED_RGB=0"]
    assert re.search(r"^ifeq \(\$\(V2_UNPACKPROCS\),0\)\nCDEFS \+= -DGLIDE_UNPACKED_PROCS=0\nelse\n"
                     r"CDEFS \+= -DGLIDE_UNPACKED_PROCS=1\nendif$", mk, re.M)
    asm = (src / "xdraw2.asm").read_text(errors="replace").split("%IF !GLIDE_PACKED_RGB && GLIDE_UNPACKED_PROCS", 1)
    assert len(asm) == 2
    for proc in ("_trisetup_cull_urgb", "_trisetup_cull_uargb", "_trisetup_urgb", "_trisetup_uargb"):
        assert re.search(r"^PROC_TYPE %s$" % proc, asm[1], re.M), proc
    g = (src / "gglide.c").read_text(errors="replace")
    hdr = g.rsplit("_grUpdateTriPacketHdr(FxU32 paramMask,", 1)[1].split("#endif /* GLIDE_HW_TRI_SETUP */", 1)[0]
    sel = hdr.split("#elif GLIDE_UNPACKED_PROCS", 1)[1].split("#endif", 1)[0]
    assert re.search(r"case COLOR_COMP_ARGB:\s*curTriProcVector = TRISETUP_ARGB;", sel)
    assert re.search(r"case COLOR_COMP_RGB:\s*curTriProcVector = TRISETUP_RGB;", sel)
    pci = (src / "gpci.c").read_text(errors="replace").split("#elif GLIDE_UNPACKED_PROCS", 1)[1]
    assert "{_trisetup_urgb, _trisetup_cull_urgb}" in pci and "{_trisetup_uargb, _trisetup_cull_uargb}" in pci


# ---- APPLY.md -------------------------------------------------------------------------------------

def test_apply_md_quotes_the_evidence():
    """The numbers APPLY.md states are the evidence's: the speed table and gate (c), the counts, the
    replay script, the two 3dfx recordings, the Half-Life table and right edge, the smoke run and the
    rollback. Whitespace is folded, so a re-wrapped line still matches."""
    md = " ".join(open(os.path.join(AP, "APPLY.md"), encoding="utf-8").read().split())
    per = speed_runs()
    for cond, name in (("sound", "sound"), ("renderer", "renderer only")):
        fps = {a: [f for _, f in v] for a, v in per[cond].items()}
        a = fps["A"]
        am, spread = statistics.mean(a), max(a) - min(a)
        floor = am - spread
        cells = ["%.3f (spread %.1f)" % (am, spread)]
        for arm in ("B", "B2", "S"):
            m = statistics.mean(fps[arm])
            cells.append(("**%.3f (%+.2f %%)**" if arm == "B2" else "%.3f (%+.2f %%)") % (m, (m - am) / am * 100))
        assert "| %s | %s | %.3f |" % (name, " | ".join(cells), floor) in md, name
        assert "%s %.3f >= %.3f" % (name, statistics.mean(fps["B2"]), floor) in md      # the gate row
    for game, name in (("Half-Life (v2hl1)", "hl_counts.json"), ("Quake II (demo1)", "q2_counts.json")):
        c = j("counts", name)
        assert "| %s | {:,} | {:,} | 0 |".format(c["swaps"], c["draw_counts"]["grDrawTriangle"]) % game in md
    p = j("replay", "playD.json")
    assert "script of {:,} calls".format(p["calls"]) in md
    assert "left out {:,} texture downloads".format(p["dropped_downloads"]) in md
    assert "{:,} state calls".format(p["compacted_state_calls"]) in md
    assert "the %d `grBufferNumPending` queries or the %d `guFogGenerateExp`" % (
        p["skipped"]["grBufferNumPending (query)"], p["skipped"]["guFogGenerateExp (misc)"]) in md
    t = j("replay", "tricmp_s1_vs_c3.json")
    fr = ("420", "421", "422")
    assert "%s, %s and %s triangles take their lightmap" % tuple(t[f]["per_triangle"]["tmu1"] for f in fr) in md
    band = sorted(sum(t[f]["band"].values()) for f in fr)
    assert {t[f]["band"]["tmu1"] for f in fr} == {17}
    assert "17 of the %d-%d triangles that reach x 608-639" % (band[0], band[-1]) in md
    sh = j("replay", "shots420_s1_vs_c3.json")
    x0, y0, x1, y1 = sh["bbox_gt8"]
    assert "differ in %d pixels > 8 (x %d-%d, y %d-%d), %d of them at x 608-639" % (
        sh["px_gt8"], x0, x1, y0, y1, sh["px_gt8_x608_639"]) in md
    h = j("hl", "cmp", "hl_B2_vs_3dfxnew.json")
    assert "| **B2 vs 3dfx (Measure's newest)** | **%d / %d / %d** | **%.1f / %d** |" % (
        tuple(h["per_frame"][f]["px"] for f in ("419", "420", "421")) + (h["median_px"], h["max_px"])) in md
    e = j("hl", "cmp", "hl_right_edge_f419_421_B2.json")["frames"]
    ef = ("419", "420", "421")
    trip = lambda key, sub=None: " / ".join(str(e[f][key][sub] if sub else e[f][key]) for f in ef)
    assert "B2 departs in %s pixels" % trip("B", "px_gt8") in md
    assert "A departs in %s, and in none of the same pixels as B2" % trip("A", "px_gt8") in md
    assert {e[f]["B_and_A_both_gt8"] for f in ef} == {0}
    assert "Measure's B departs in %s, sharing %s with B2" % (trip("other", "px_gt8"), trip("B_and_other_both_gt8")) in md
    sm = j("smoke", "results.json")
    assert "%d frames in %.1f s = %.1f fps" % (sm["frames"], sm["seconds"], sm["fps"]) in md
    assert ("`python3 voodoo-cleanroom/voodoo2/tools/deploy_glide243.py ~/.retro-fleet/v2-evidence/2026-12-23/"
            "deploy_20261223-010734/glide2x_replaced_f469ceea.dll.original --expect-now cff8df2d`") in md
    assert "**cff8df2dc0681bf6608c34b6b32f42da** (238,606 B)" in md and "5,298 -> 5,186 B" in md
