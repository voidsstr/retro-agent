"""Voodoo 2 lane (clean-room stack, .243): the dither fix's measurement, recounted from its evidence.

voodoo-cleanroom/voodoo2/results/dither1222/MEASURE.md measured the candidate glide2x (f469ceea,
fork voodoo2-g3-dither eb967c4) against the deployed one (79b8644c, fork 9b594e6) and 3dfx's
3.02.02 Glide in Quake II and Half-Life. The Apply stage did NOT deploy it (README.md there, "Deploy
decision"): it is not slower, but its Quake II pictures miss the lane's bar - median 0 and at most 11
of 307,200 pixels differing by more than 8 in a channel - with median 127 and max 605, while 3dfx's
Glide meets that bar against itself in every frame.

A decision like that is only as good as the tables it reads, so this test recounts them from the
committed files and fails when a table drifts from its evidence:
- speed: every run's fps, frame count, arm and condition from its results.json; the means, the
  spreads and the not-slower rule (B mean >= A mean - A spread);
- Quake II, fixed frame clock: A and B against 3dfx's frame n+1, recounted from the PNGs, and the
  numbers the verdict and the deploy decision quote;
- Half-Life: the four per-frame columns, the two glow crops, the f419-421 partition and the lights
  where only the candidate departs (measure/tools/hllights.py is re-run and must reproduce its
  committed record);
- the box after the session: Quake II's glide2x still 79b8644c, no dialog up.

The pictures need numpy and Pillow; without them those tests SKIP LOUDLY. Nothing here touches a box.
"""
import contextlib
import importlib.util
import io
import json
import re
import statistics
from functools import lru_cache
from pathlib import Path

import pytest

try:
    import numpy as np
except ImportError:  # pragma: no cover - the dev host has it
    np = None

REPO = Path(__file__).resolve().parents[2]
RES = REPO / "voodoo-cleanroom" / "voodoo2" / "results"
D = RES / "dither1222"
M = D / "measure"

A_MD5 = "79b8644c26571c85756c4f34fac4cab7"   # deployed until 2026-12-22 20:07, fork 9b594e6
B_MD5 = "f469ceea753904b1264f3597b2ec7bfc"   # the candidate, deployed since 2026-12-22 20:07, fork eb967c4
BAR_PX = 11                                   # lane bar: median 0, at most 11 px > 8

Q2 = {"3dfx": M / "q2shots" / "fixed" / "20261222-182245_d22f3dfx1",
      "A": M / "q2shots" / "fixed" / "20261222-182430_d22fA",
      "B": M / "q2shots" / "fixed" / "20261222-182618_d22fB"}
HL = {"3dfx1831": M / "hl" / "batch_20261222-183127_d22hl" / "20261222-183127_Sa",
      "B": M / "hl" / "batch_20261222-183911_d22hl2" / "20261222-183911_Sc",
      "A": RES / "hl1222" / "batch_20261222-143354_h2" / "20261222-145408_Sc",
      "3dfx1344": RES / "hl1222" / "batch_20261222-134449_s2vp" / "20261222-134449_Sa"}

COND = {"sound": {"s_khz": "22", "s_primary": "0"}, "renderer only": {"s_initsound": "0"}}


@lru_cache(maxsize=None)
def measure_md():
    return (D / "MEASURE.md").read_text()


def section(start, end):
    """the part of MEASURE.md from the line starting `start` up to the next `end`: its tables
    have look-alike rows (the free-running Quake II table has the Half-Life table's shape)"""
    text = measure_md()
    i = text.index("\n" + start) + 1
    j = text.index(end, i + len(start))
    return text[i:j]


@lru_cache(maxsize=None)
def readme_md():
    return (D / "README.md").read_text()


def need_pictures():
    if np is None:
        pytest.skip("!!! numpy is not importable - the dither measurement's PICTURES are NOT recounted")
    return pytest.importorskip("PIL.Image", reason="!!! Pillow missing - pictures NOT recounted")


@lru_cache(maxsize=None)
def frame(path):
    image = need_pictures()
    im = image.open(path).convert("RGB")
    assert im.size == (640, 480), path
    return np.asarray(im, dtype=np.int16)


def gt8(a, b):
    return int((np.abs(a - b) > 8).any(axis=2).sum())


def anydiff(a, b):
    return int((a != b).any(axis=2).sum())


# ---------------------------------------------------------------- speed

def speed_rows():
    rows = re.findall(r"^\| (\d+) \| (d22\w+) \| ([AB]) \| ([0-9a-f]{8}) \| (sound|renderer only) \| "
                      r"(warm-up|yes) \| ([\d.]+) \| ([\d.]+) \|", section("### Runs", "\n### "), re.M)
    assert len(rows) == 14, rows
    return rows


def test_every_speed_run_is_the_run_its_table_row_names():
    runs = {p.name.split("_", 1)[1]: p for p in (M / "speed" / "runs").iterdir()}
    assert len(runs) == 14
    for _, cell, arm, md5, cond, _, fps, secs in speed_rows():
        r = json.loads((runs[cell] / "results.json").read_text())
        assert r["label"] == cell
        assert r["glide"] == {"glide2x.dll": "glide2x_v2.dll md5 " + {"A": A_MD5, "B": B_MD5}[arm]}, cell
        assert md5 == {"A": A_MD5, "B": B_MD5}[arm][:8]
        assert r["cvars"] == COND[cond], cell
        assert r["fps"] == float(fps) and r["seconds"] == float(secs), cell
        assert r["frames"] == 688 and r["renderer"] == "3Dfx Interactive Voodoo^2(tm)", cell
        assert r["unverified"] == [] and r["wedged"] == [], cell
        # the deployed file was there before each run and put back after it
        for k in ("game_local_before", "game_local_after"):
            assert r[k]["glide2x.dll"]["md5"] == A_MD5, (cell, k)


def test_the_candidate_is_not_slower_in_either_condition():
    timed = {}
    for _, _, arm, _, cond, kind, fps, _ in speed_rows():
        if kind == "yes":
            timed.setdefault(cond, {}).setdefault(arm, []).append(float(fps))
    assert {c: {a: len(v) for a, v in t.items()} for c, t in timed.items()} == {
        "sound": {"A": 4, "B": 4}, "renderer only": {"A": 2, "B": 2}}
    means = re.findall(r"^\| (sound|renderer only) \| ([\d., ]+) \| \*\*([\d.]+)\*\* \| ([\d.]+) \| "
                       r"([\d., ]+) \| \*\*([\d.]+)\*\* \| ([\d.]+) \| yes \(([\d.]+) >= ([\d.]+)\): "
                       r"\*\*not slower\*\* \| no \| no \|", section("### Means and the rule", "\n## "), re.M)
    assert len(means) == 2, means
    for cond, a_runs, a_mean, a_spread, b_runs, b_mean, b_spread, lhs, rhs in means:
        a, b = timed[cond]["A"], timed[cond]["B"]
        assert [float(x) for x in a_runs.split(", ")] == a and [float(x) for x in b_runs.split(", ")] == b
        am, bm = statistics.mean(a), statistics.mean(b)
        asp, bsp = max(a) - min(a), max(b) - min(b)
        for got, said in ((am, a_mean), (bm, b_mean), (asp, a_spread), (bsp, b_spread),
                          (bm, lhs), (am - asp, rhs)):
            assert abs(got - float(said)) < 5e-4, (cond, got, said)
        assert bm >= am - asp, cond                     # the rule: B is not slower
        assert not min(b) > max(a) and not min(a) > max(b), cond   # neither is strictly faster


# ---------------------------------------------------------------- Quake II, fixed frame clock

def q2_rows():
    rows = re.findall(r"^\| (\d{3}) \| (\d{3}) \| (\d+) \| (\d+) \| (\d+) \| \*\*(\d+)\*\* \| (\d+) \| "
                      r"(\d+) \| (\d+) \|$", section("### Fixed frame clock", "\n### "), re.M)
    assert len(rows) == 28, rows
    return [tuple(map(int, r)) for r in rows]


@lru_cache(maxsize=None)
def q2_recount():
    out = []
    for ours, theirs, *_ in q2_rows():
        assert theirs == ours + 1                   # our frame n is 3dfx's frame n+1
        ref = frame(Q2["3dfx"] / ("shot_%04d.png" % theirs))
        a = frame(Q2["A"] / ("shot_%04d.png" % ours))
        b = frame(Q2["B"] / ("shot_%04d.png" % ours))
        out.append((ours, theirs, gt8(a, ref), anydiff(a, ref), int(np.abs(a - ref).max()),
                    gt8(b, ref), anydiff(b, ref), int(np.abs(b - ref).max())))
    return out


def test_quake2_fixed_clock_table_is_its_pictures():
    need_pictures()
    shots = json.loads((Q2["B"] / "results.json").read_text())["shots_got"]
    assert [r[0] for r in q2_rows()] == shots
    for row, got in zip(q2_rows(), q2_recount()):
        assert row[:8] == got, (row, got)
        assert row[8] == 0, row                     # 3dfx run 2 vs run 1
    # 3dfx's two fixed-clock runs are identical in all 32 frames (run 2's frames are archived off-repo)
    s = json.loads((M / "q2shots" / "cmp" / "q2_fixed_3dfx2_vs_3dfx1.json").read_text())["summary"]["all"]
    assert s["frames"] == 32 and s["max_gt8"] == 0 and s["max_any"] == 0


def test_quake2_misses_the_bar_and_the_documents_say_so():
    need_pictures()
    a = [r[2] for r in q2_recount()]
    b = [r[5] for r in q2_recount()]
    assert statistics.median(b) == 127 and max(b) == 605
    assert statistics.median(a) == 15313 and max(a) == 48106
    within = sum(1 for v in b if v <= BAR_PX)
    assert within == 3 and min(b) > 0               # the bar is missed: gate 4 of the Apply stage
    text = measure_md()
    assert ("Median **127**, max **605** with a fixed frame clock. A: median 15,313, max 48,106. "
            "3dfx against itself: 0 in every frame") in text
    assert "**B:** median > 8 = **127**, max **605** (frame 270)" in text
    m = re.search(r"In Quake II B has median (\d+) and max (\d+), in (\d+) of (\d+) frames above 11",
                  readme_md())
    assert m and tuple(map(int, m.groups())) == (127, 605, len(b) - within, len(b)), m
    m = re.search(r"B: median \*\*(\d+)\*\*, max \*\*(\d+)\*\*\. It is within 11 in only (\d+) frames",
                  readme_md())
    assert m and tuple(map(int, m.groups())) == (127, 605, within), m


# ---------------------------------------------------------------- Half-Life

def hl_rows():
    rows = re.findall(r"^\| (\d{3}) \| (\d+) \| \*\*(\d+)\*\* \| (\d+) \| (\d+) \|$",
                      section("### Per frame: pixels of 307,200", "Two more comparisons"), re.M)
    assert len(rows) == 24, rows
    return [tuple(map(int, r)) for r in rows]


def test_half_life_per_frame_table_is_its_pictures():
    need_pictures()
    cols = [[], [], [], []]
    for f, *said in hl_rows():
        ref = frame(HL["3dfx1831"] / ("shot_%04d.png" % f))
        b = frame(HL["B"] / ("shot_%04d.png" % f))
        r1344 = frame(HL["3dfx1344"] / ("shot_%04d.png" % f))
        got = [gt8(frame(HL["A"] / ("shot_%04d.png" % f)), ref), gt8(b, ref), gt8(r1344, ref), gt8(b, r1344)]
        assert said == got, (f, said, got)
        for c, v in zip(cols, got):
            c.append(v)

    def mm(c):
        med = statistics.median(c)
        return "%s / %d" % (("%d" % med) if med == int(med) else ("%.1f" % med), max(c))
    assert ("| **median / max** | %s | **%s** | %s | %s |" % tuple(mm(c) for c in cols)) in measure_md()
    assert [mm(c) for c in cols] == ["26.5 / 615", "2.5 / 340", "2 / 77", "3.5 / 263"]


def test_half_life_glow_crops():
    need_pictures()
    want = {(360, 308, 52): {"B": (0, 320, 8), "3dfx1344": (0, 328, 8), "A": (57, 972, 32)},
            (420, 332, 0): {"B": (0, 681, 8), "3dfx1344": (0, 680, 8), "A": (272, 2076, 48)}}
    for (f, x, y), arms in want.items():
        ref = frame(HL["3dfx1831"] / ("shot_%04d.png" % f))[y:y + 60, x:x + 90]
        for arm, exp in arms.items():
            img = frame(HL[arm] / ("shot_%04d.png" % f))[y:y + 60, x:x + 90]
            assert (gt8(img, ref), anydiff(img, ref), int(np.abs(img - ref).max())) == exp, (f, arm)
    text = measure_md()
    assert ("| f360 | 0 px > 8; 320 differ by one step (max 8) | 0 px > 8; 328 differ (max 8) | "
            "**57** px > 8 (max 32), 972 differ |") in text
    assert ("| f420 | 0 px > 8; 681 differ (max 8) | 0 px > 8; 680 differ (max 8) | "
            "**272** px > 8 (max 48), 2,076 differ |") in text
    # the glow verdict is limited to these two crops (the review's R6)
    assert "**Fixed in the two crops measured** (f360, f420)" in text
    assert "That holds for these two crops\nonly." in text


@lru_cache(maxsize=None)
def lights():
    need_pictures()
    tool = M / "tools" / "hllights.py"
    spec = importlib.util.spec_from_file_location("hllights_evidence", tool)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        mod.main(str(RES))
    return json.loads(buf.getvalue())


def test_hllights_reproduces_its_committed_record():
    assert lights() == json.loads((M / "hl" / "cmp" / "hl_b_only_lights.json").read_text())


def test_the_f419_421_partition_table_is_the_record():
    got = lights()["parts"]
    names = {"the right edge": "right_edge", "the second ceiling-light glow": "ceiling_light",
             "a lit spot low in the frame": "lit_spot", "everywhere else": "rest",
             "the whole frame": "frame"}
    seen = set()
    for label, *cells in re.findall(r"^\| ([a-z -]+?)(?:,[^|]*)? \| (\d+) / (\d+) / (\d+) \| (\d+) / (\d+) / "
                                    r"(\d+) \| (\d+) / (\d+) / (\d+) \|$",
                                    section("**The f419-421 excess.**", "**The right edge"), re.M):
        part = names[label]
        seen.add(part)
        cells = list(map(int, cells))
        for i, f in enumerate(("419", "420", "421")):
            g = got[f][part]
            assert cells[3 * i:3 * i + 3] == [g["B"], g["A"], g["3dfx1344"]], (part, f)
    assert seen == set(names.values())
    # the whole-frame row is the per-frame table's (B, A, 3dfx 13:44 against 3dfx 18:31)
    per_frame = {r[0]: r for r in hl_rows()}
    for f in (419, 420, 421):
        g = got[str(f)]["frame"]
        assert (g["A"], g["B"], g["3dfx1344"]) == per_frame[f][1:4]
    # the green split MEASURE quotes: most of the frame's brighter-green pixels are the right edge
    edge, frame420 = got["420"]["right_edge"], got["420"]["frame"]
    assert (edge["B_G_brighter"], edge["B_G_darker"]) == (124, 28)
    assert (frame420["B_G_brighter"], frame420["B_G_darker"]) == (162, 78)
    text = measure_md()
    assert "At f420, 124 of B's are brighter in green and 28 darker." in text
    assert "(162 brighter in G, 78 darker)" in text
    # the right edge is ours, not only B's: A departs there more, 3dfx's other run much less
    for f in ("419", "420", "421"):
        e = got[f]["right_edge"]
        assert e["A"] > e["B"] > 5 * e["3dfx1344"], (f, e)


def test_the_lights_only_the_candidate_departs_at():
    L = lights()["lights"]
    for name in ("ceiling_light", "lit_spot"):
        for f in ("419", "420", "421"):
            e = L[name][f]
            assert e["B"] > 0 and e["A"] == 0 and e["3dfx1344"] == 0, (name, f)
    assert [L["light_y128"][f]["B"] for f in ("359", "360", "361")] == [2, 7, 6]
    assert all(L["light_y128"][f]["A"] == 0 == L["light_y128"][f]["3dfx1344"] for f in ("359", "360", "361"))
    assert [L["ceiling_light"][f]["B"] for f in ("419", "420", "421")] == [27, 26, 30]
    assert [L["lit_spot"][f]["B"] for f in ("419", "420", "421")] == [59, 66, 63]
    assert sorted({L["ceiling_light"][f]["B_maxgap"] for f in ("419", "420", "421")}) == [16, 20]
    assert sorted({L["lit_spot"][f]["B_maxgap"] for f in ("419", "420", "421")}) == [24, 32]
    c420 = L["ceiling_light"]["420"]
    assert (c420["B_darker_RGB"][:2], c420["B_brighter_RGB"][:2]) == ([8, 5], [3, 12])
    s420 = L["lit_spot"]["420"]
    assert (s420["B_mean_RGB"], s420["3dfx1831_mean_RGB"]) == ([90.1, 90.5, 86.7], [99.9, 95.1, 90.3])
    text = measure_md()
    assert "B averages 90.1 / 90.5 / 86.7 (R/G/B) against 3dfx's\n  99.9 / 95.1 / 90.3" in text
    assert "B has 2 / 7 / 6 px > 8 there" in text
    # the box mean table: over each whole light, B is darker in red; A and 3dfx 13:44 are not
    rows = re.findall(r"^  \| (ceiling-light glow|lit spot), f420 \| ([-+\d., ]+) \| ([-+\d., ]+) \| "
                      r"([-+\d., ]+) \|$", text, re.M)
    assert len(rows) == 2, rows
    for label, *arms in rows:
        e = L["ceiling_light" if label.startswith("ceiling") else "lit_spot"]["420"]["box_mean_diff_RGB"]
        for arm, said in zip(("B", "A", "3dfx1344"), arms):
            assert all(abs(float(x) - y) < 0.006 for x, y in zip(said.split(", "), e[arm])), (label, arm)
        assert e["B"][0] < 0 and e["A"][0] > 0
    for name in ("light_y128", "ceiling_light", "lit_spot"):
        assert all(v["box_mean_diff_RGB"]["B"][0] < 0 for v in L[name].values()), name


def test_tile_totals():
    t = lights()["tiles"]
    assert (t["B_only"], t["A_only"]) == (459, 1438)
    assert sum(v["B_only"] for v in t["per_frame"].values()) == 459
    assert "B has **459**" in measure_md() and "A has **1,438**" in measure_md()


# ---------------------------------------------------------------- the box and the decision

def test_the_measure_session_kept_the_deployed_glide_and_the_coordinator_deployed_b_after():
    # The measure session ended with Quake II still on A; the Apply stage's gate 4 failed and it
    # deployed nothing; the coordinator then deployed B (2026-12-22 20:07) and smoke-ran it.
    s = json.loads((M / "state" / "final_184359.json").read_text())
    assert s["md5"][r"E:\GAMES\Quake2Win9x\glide2x.dll"] == [A_MD5, 244750]
    assert s["dialogs"] == []
    assert "| 4. The pictures are within the bar where the old default was not | **FAILED.**" in readme_md()
    assert "**Nothing was deployed**, here or in the Apply stage after it" in measure_md()
    assert ("**Deployed by the coordinator on 2026-12-22 at 20:07:** Quake II's `glide2x.dll`\n"
            "on `.243` is now `f469ceea` (it was `79b8644c`).") in readme_md()
    assert "**Not deployed.**" not in readme_md()
    assert "f469ceea753904b1264f3597b2ec7bfc" == B_MD5
    smoke = json.loads((RES / "deploy_20261222-200732" / "smoke_20261222-200802"
                        / "results.json").read_text())
    assert (smoke["host"], smoke["game_dir"], smoke["glide"]) == ("192.168.1.243",
                                                                  r"E:\GAMES\Quake2Win9x", {})
    assert (smoke["frames"], smoke["seconds"], smoke["fps"]) == (688, 27.0, 25.5)
    assert smoke["renderer"] == "3Dfx Interactive Voodoo^2(tm)"
    assert smoke["trace_lines"] == 250 and smoke["wedged"] == [] and smoke["unverified"] == []
    # the README quotes it, and it lies inside the measured B runs with sound (25.0-25.8)
    assert "It played 688 frames in 27.0 s (25.5 fps, inside the measured 25.0-25.8)" in \
        " ".join(readme_md().split())
    q = (RES / "deploy_20261222-200732" / "smoke_20261222-200802" / "qconsole.log").read_text(
        errors="replace")
    assert "688 frames, 27.0 seconds: 25.5 fps" in q
