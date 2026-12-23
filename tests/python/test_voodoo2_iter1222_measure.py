"""iter1222 Measure (Voodoo 2 lane, .243): MEASURE.md recomputed from its committed evidence.

The Apply stage's review asked for this (item 5): the speed rule from every run's results.json, the
Quake II per-frame counts from measure/q2shots/cmp, the Half-Life table and the right-edge table from
measure/hl/cmp, and the box's end state against its start. A number in MEASURE.md that its evidence
does not give back fails here.
"""
import glob
import json
import os
import re
import statistics

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
IT = os.path.join(ROOT, "voodoo-cleanroom", "voodoo2", "results", "iter1222")
M = os.path.join(IT, "measure")
MD = open(os.path.join(IT, "MEASURE.md"), encoding="utf-8").read()
A_MD5, B_MD5 = "f469ceea753904b1264f3597b2ec7bfc", "593e94930429bdb3ea3f3890cf3ea7e6"


def table_rows(first_col_re, ncols):
    """the MEASURE.md table rows whose first cell matches, as lists of cells with ** removed"""
    out = []
    for ln in MD.splitlines():
        if not ln.startswith("|"):
            continue
        cells = [c.strip().replace("**", "") for c in ln.strip().strip("|").split("|")]
        if len(cells) == ncols and re.fullmatch(first_col_re, cells[0]):
            out.append(cells)
    return out


def test_speed_rule_recomputed_from_every_run():
    per = {}
    runs = sorted(glob.glob(os.path.join(M, "speed", "runs", "*", "results.json")))
    assert len(runs) == 14
    for p in runs:
        r = json.load(open(p))
        staged = r["glide"]["glide2x.dll"]
        arm = "A" if staged.endswith(A_MD5) else "B" if staged.endswith(B_MD5) else None
        assert arm, staged
        if r["label"].startswith("i22w"):
            continue                                   # the two warm-ups are not timed
        cond = "renderer" if r["cvars"].get("s_initsound") == "0" else "sound"
        per.setdefault(cond, {}).setdefault(arm, []).append(r["fps"])
    want = {"sound": (25.700, 0.3, 24.850, 0.1), "renderer": (30.10, 0.2, 28.70, 0.4)}
    for cond, (ma, sa, mb, sb) in want.items():
        A, B = per[cond]["A"], per[cond]["B"]
        assert round(statistics.mean(A), 3) == ma and round(max(A) - min(A), 3) == sa
        assert round(statistics.mean(B), 3) == mb and round(max(B) - min(B), 3) == sb
        assert statistics.mean(B) < statistics.mean(A) - (max(A) - min(A))     # B is slower by the rule
        assert min(A) > max(B)                                                    # A faster, strictly
    assert "24.850 < 25.400" in MD and "28.70 < 29.90" in MD
    rule = json.load(open(os.path.join(M, "speed", "rule.json")))
    assert rule["sound (s_khz 22, s_primary 0)"]["B_not_slower"] is False
    assert rule["renderer only (s_initsound 0)"]["A_faster_strict"] is True


def test_quake2_fixed_clock_table():
    d = os.path.join(M, "q2shots", "cmp")
    B = json.load(open(os.path.join(d, "q2_fixed_B_vs_3dfx1.json")))["per_frame"]
    A = json.load(open(os.path.join(d, "q2_fixed_A_vs_3dfx1.json")))["per_frame"]
    S = json.load(open(os.path.join(d, "q2_fixed_3dfx2_vs_3dfx1.json")))["per_frame"]
    B2 = json.load(open(os.path.join(d, "q2_fixed_B_vs_3dfx2.json")))["per_frame"]
    rows = table_rows(r"\d{3}", 10)
    assert len(rows) == 28 == len(B)
    for c in rows:
        n = c[0]
        b, a = B[n], A[n]
        assert int(c[1]) == int(n) + b["offset"]
        assert [int(x) for x in c[2:8]] == [a["px_gt8"], a["px_any"], a["max_gap"], b["px_gt8"], b["px_any"], b["max_gap"]]
        assert int(c[8]) == B2[n]["px_any"]
        assert int(c[9]) == S[str(int(n) + b["offset"])]["px_any"]
    ga = [v["px_gt8"] for v in A.values()]
    assert (statistics.median(ga), max(ga)) == (127, 605)
    assert all(v["px_any"] == 0 for v in B.values()) and all(v["px_any"] == 0 for v in S.values())
    assert len(S) == 32


HL_COLS = ["hl_Bdither_f469ceea_vs_3dfxnew", "hl_Bnew_vs_3dfxnew", "hl_3dfxnew_vs_3dfx1831",
           "hl_3dfxnew_vs_3dfx1344", "hl_Bnew_vs_3dfx1831", "hl_Bnew_vs_3dfx1344",
           "hl_Bnew_vs_Bdither_f469ceea", "hl_A79b8644_vs_3dfxnew"]


def test_half_life_table():
    cmp = {k: json.load(open(os.path.join(M, "hl", "cmp", k + ".json"))) for k in HL_COLS}
    rows = table_rows(r"\d{3}", 9)
    assert [r[0] for r in rows] == ["119", "120", "121", "179", "180", "181", "359", "360", "361", "419", "420",
                                     "421", "539", "540", "541", "599", "600", "601", "719", "720", "721", "899",
                                     "900", "901"]
    for c in rows:
        for k, cell in zip(HL_COLS, c[1:]):
            assert int(cell) == cmp[k]["per_frame"][c[0]]["px"], (c[0], k)
    med = [r for r in MD.splitlines() if r.startswith("| **median / max** | 1 / 289")][0]
    cells = [x.strip().replace("**", "") for x in med.strip().strip("|").split("|")][1:]
    for k, cell in zip(HL_COLS, cells):
        m, x = cell.split(" / ")
        assert float(m) == cmp[k]["median_px"] and int(x) == cmp[k]["max_px"], k


def test_half_life_right_edge_table():
    d = json.load(open(os.path.join(M, "hl", "cmp", "hl_right_edge_f419_421.json")))
    want = {"419": (336, 173, 7), "420": (373, 172, 11), "421": (387, 173, 22)}
    for f, (b, a, o) in want.items():
        fr = d["frames"][f]
        assert (fr["B"]["px_gt8"], fr["A"]["px_gt8"], fr["other"]["px_gt8"]) == (b, a, o)
        assert ("| %s | %d | %d | %d |" % (f, b, a, o)) in MD


def test_box_end_state_matches_the_start():
    pre = json.load(open(os.path.join(M, "state", "pre_211959.json")))
    fin = json.load(open(os.path.join(M, "state", "final_220628.json")))
    for path, v in pre["md5"].items():
        assert fin["md5"][path] == v, path
    want = {r"E:\GAMES\Quake2Win9x\glide2x.dll": "f469ceea", r"E:\GAMES\Quake2Win9x\3dfxgl.dll": "4cfb7da7",
            r"E:\GAMES\Quake2Win9x\baseq2\config.cfg": "0483ad1f",
            r"E:\GAMES\Quake2Win9x\baseq2\autoexec.cfg": "62655a1a",
            r"C:\WINDOWS\SYSTEM\GLIDE2X.DLL": "33688d39", r"C:\WINDOWS\SYSTEM\GLIDE3X.DLL": "d3adeab7",
            r"E:\GAMES\HalfLife1\3dfxgl.dll": "d3d7c67f", r"E:\GAMES\HalfLife1\valve\config.cfg": "39574ac6"}
    for path, m in want.items():
        assert fin["md5"][path][0].startswith(m), path
        assert m in MD
    assert fin["md5"][r"E:\GAMES\Quake2Win9x\glide3x.dll"][0] == "ERR"         # no glide3x.dll
    for k in ("hl_settings", "q2_dlls", "hl_dlls"):
        assert pre[k] == fin[k], k
    assert pre["dialogs"] == [] and fin["dialogs"] == []
    # the one runner file that changed size is the one MEASURE.md names (Anomalies 5)
    assert pre["v2_dlls"] == [["T.LOG", 8064]] and fin["v2_dlls"] == [["T.LOG", 8034]]
    assert "8,064 B at the start, 8,034 B at the end" in MD
