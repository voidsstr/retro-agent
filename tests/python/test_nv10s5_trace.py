"""DOOM 3 NV10 design, stage S5 (clean-room lane, ICD 0.1.107-nv10s5, fork 5f1b383, 2026-12-24):
P4 in the ratio mode, as a live trace shows it.

DOOM 3 1.3.1 ran demo1 under Wine (retro-wine-gl:bookworm, no network) on S5's DLL (md5
828d3c0a...) over the recording fake glide3x, with RETROGL_NV10=ratio and r_renderer nv10
(tools/nv10s5_d3wine.sh). In the ratio mode a P4 whose F is 0 on every pixel is not drawn, nor the
P5 of its call (fxnvratio.h, the partner skip): the trace records both as act=cull in d3 state 2
(FXD3S_SKIP, FXD3_WHY_NV_CULL), and the run's "nv10 ratio" line counts them. S4's checker
(tools/nv10_trace_check.py) fails such a trace; tools/nv10s5_trace_check.py is S4's checker with
the ratio mode's acts and three checks of its own (s5acts, s5skip, s5ratio).
tools/nv10s5_trace_reduce.py cut tools/fixtures/nv10_live_demo1_s5.trace out of the run's
1000 MB trace: 6 windows, 82 draws under combiners, two culled P4 / P5 pairs. Evidence:
voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icdnv10s5/logs/d3/.

What is pinned (each test asserts the new value and the old one):
  * the fixture passes every check of S5's checker and fails S4's (act=cull and act=p4 in the
    ratio mode, and the totals line's sum without the culled runs); S4's flat fixture passes S5's
    checker with S4's verdicts and S4's report but for the S5 lines;
  * each S5 rule fails on a perturbed copy of the fixture, with its own message: a color cull
    with no culled P4 arming the skip, with a count above the P4's, after an alpha writer ended
    the skip; act=cull in a flat trace, for another kind, for a P4 that writes colour; the ratio
    line missing, not adding up, not equal to the trace's culls (complete) or below them
    (capped); a spec draw by S1's rule in the ratio mode;
  * the partner skip's state machine on synthetic draws (S4's checks stubbed): what ends it (a
    drawn run that writes alpha, a colour clear under an alpha mask) and what does not (a run
    not drawn, feedback or select, a colour-only write, a depth clear, a colour clear with no
    alpha mask), a P5 cut into runs, a window line;
  * the reducer wrapper keeps the ratio line after the p4 line, refuses a log without one, and
    refuses a fixture without a culled P4 / P5 pair.
"""
import importlib.util
import io
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "voodoo-cleanroom" / "tools"
FIX5 = TOOLS / "fixtures" / "nv10_live_demo1_s5.trace"
FIX4 = TOOLS / "fixtures" / "nv10_live_demo1_s4.trace"


def _load(name, fname):
    spec = importlib.util.spec_from_file_location(name, TOOLS / fname)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


S5 = _load("nv10s5_trace_check_t", "nv10s5_trace_check.py")
S4 = _load("nv10_trace_check_s4_t", "nv10_trace_check.py")       # unpatched: the old value
RED = _load("nv10s5_trace_reduce_t", "nv10s5_trace_reduce.py")

SPEC_CULL1 = ("D 2974494 n=262504 nv=1 kind=spec var=- why=s2 act=cull key=20b75b78 raw=0x0 "
              "soft=0 look=225048 miss=4 fb=0x0 d3=2 mask=---a serial=1307432 prims=1 count=6 "
              "verts=4")
COLOR_CULL1 = ("D 2974509 n=262505 nv=1 kind=color var=ignore why=s2 act=cull key=a3b0e3f1 "
               "raw=0x0 soft=0 look=225049 miss=4 fb=0x0 d3=2 mask=rgb- serial=1307440 prims=1 "
               "count=6 verts=4")
SPEC_CULL2 = ("D 2974559 n=262509 nv=1 kind=spec var=- why=s2 act=cull key=20b75b78 raw=0x0 "
              "soft=0 look=225053 miss=4 fb=0x0 d3=2 mask=---a serial=1307461 prims=1 count=12 "
              "verts=8")
COLOR_CULL2 = ("D 2974574 n=262510 nv=1 kind=color var=ignore why=s2 act=cull key=a3b0e3f1 "
               "raw=0x0 soft=0 look=225054 miss=4 fb=0x0 d3=2 mask=rgb- serial=1307469 prims=1 "
               "count=12 verts=8")
FALLOFF = ("D 2974519 n=262506 nv=1 kind=falloff var=- why=s2 act=p1 key=f0e4df95 raw=0x0 soft=0 "
           "look=225050 miss=4 fb=0x0 d3=6 mask=---a serial=1307443 prims=1 count=12 verts=8")
SPEC_P4 = ("D 2718759 n=239906 nv=1 kind=spec var=- why=s2 act=p4 key=20b75b78 raw=0x0 soft=0 "
           "look=205675 miss=4 fb=0x0 d3=10 mask=---a serial=1195033 prims=1 count=342 verts=75")
RUNS = "(53044 run(s) in all, the cull counts 53044 and 53044)"
CULLS = ("Not drawn: culled calls 26481, culled runs 26481, P5 runs skipped 26563 (53044 run(s) "
         "in all, the cull counts 53044 and 53044)")


def _variant(tmp_path, subs, src=FIX5, name="v.trace"):
    text = src.read_text()
    for old, new in subs:
        assert text.count(old) == 1, old[:60]
        text = text.replace(old, new)
    p = tmp_path / name
    p.write_text(text)
    return p


def _check(path, mod=S5):
    return mod.check(str(path), totals=str(path))


def _ex(r, check):
    return r["checks"][check]["examples"]


def _drawn(line):
    """the culled P4 or P5 drawn instead (a p4 in state 10, a p35 in state 9)"""
    if " kind=spec " in line:
        return line.replace(" act=cull ", " act=p4 ").replace(" d3=2 ", " d3=10 ")
    return line.replace(" act=cull ", " act=p35 ").replace(" d3=2 ", " d3=9 ")


@pytest.fixture(scope="module")
def base():
    return _check(FIX5)


# ---- the fixture as it is --------------------------------------------------------------------

def test_s5_live_fixture_passes_s5s_checker_and_fails_s4s(base):
    r = base
    assert r["pass"], (r["failed"], [_ex(r, c) for c in r["failed"]])
    assert r["reduced"] and r["windows"] == 6 and r["tail"] == "capped"
    assert r["header"] == {"exe": "DOOM3.exe", "mode": "ratio", "cap_mb": 1000}
    assert r["records"] == {"X": 15, "C": 808, "S": 173, "N": 87, "K": 5, "D": 278, "T": 1}
    assert r["kinds"] == {"falloff": 19, "bump_l": 19, "color": 31, "spec": 13}
    # the new value: two P4s culled and their P5s skipped; S4's flat fixture draws every one
    assert r["act_by_kind"] == {"bump_l p2": 13, "bump_l p2v": 6, "color cull": 2,
                                "color p35": 29, "falloff p1": 19, "spec cull": 2, "spec p4": 11}
    r4 = _check(FIX4)
    assert r4["act_by_kind"]["spec p4"] == 13 and "spec cull" not in r4["act_by_kind"]
    assert r["s5"]["counts"] == {"spec_culls": 2, "color_culls": 2, "color_culls_judged": 2,
                                 "ended_by_alpha_writer": 2}
    q = r["s5"]["ratio_line"]
    assert (q["cullcall"], q["cullrun"], q["skip"], q["runs"], q["nvdcull"], q["fxcull"]) == (
        26481, 26481, 26563, 53044, 53044, 53044)
    assert q["place"] == q["notp8"] == q["outrun"] == q["nokey"] == 0
    t = r["totals"]
    assert t["draws"] == 4330654 and t["unknown"] == t["soft"] == t["unclassified"] == 0
    assert t["spec"] - q["cullrun"] == r["p4_line"] == 773240
    assert t["color"] - q["skip"] == r["programs_line"]["p35"] == 1679634
    # the old value: S4's checker fails the same file - the acts, and the sum without the culls
    old = _check(FIX5, S4)
    assert old["failed"] == ["kinds", "totals"]
    # one failure for each of the 11 P4s drawn in the ratio mode and the 4 culls (the first
    # five examples kept are P4s: the culls come later in the file)
    assert old["checks"]["kinds"]["failures"] == 15 == r["act"]["p4"] + r["act"]["cull"]
    assert all("act=p4 in the ratio mode" in x or "act=cull under combiners" in x
               for x in _ex(old, "kinds"))
    assert _ex(old, "totals") == ["seq -: the totals line: S1's acts 0 + unclassified 0 + "
                                  "programs 4277610, not its 4330654 draws"]
    assert r["s5"]["s4_sum_without_cull"] == _ex(old, "totals")[0][len("seq -: "):]


def test_s5_checker_passes_s4s_flat_fixture_with_s4s_verdicts():
    r, old = _check(FIX4), _check(FIX4, S4)
    assert r["pass"] and old["pass"]
    for k in ("records", "kinds", "act", "act_by_kind", "programs_drawn", "totals", "p4_line"):
        assert r[k] == old[k], k
    assert r["s5"]["ratio_line"] is None and r["s5"]["counts"] == {}
    a, b = io.StringIO(), io.StringIO()
    S5.report(r, a)
    S4.report(old, b)
    mine = [x for x in a.getvalue().splitlines()[1:]
            if not x.startswith("S5 (ratio mode)") and not x.lstrip().startswith("s5")]
    assert mine == b.getvalue().splitlines()


def test_s5_report_names_the_s5_counts_and_the_ratio_line(base):
    out = io.StringIO()
    S5.report(base, out)
    text = out.getvalue()
    assert text.startswith("nv10s5_trace_check (S5): ")
    assert ("S5 (ratio mode): culled spec draws 2, culled color draws 2 (judged 2, of those parts "
            "of a cut call 0; after a window not judged 0); skips ended by an alpha writer 2"
            in text)
    assert "culled calls 26481, runs 26481, P5 skipped 26563 (53044 in all" in text
    assert text.index("S5 (ratio mode)") < text.index("CHECKS:") < text.index("  s5skip      pass")


# ---- each rule, on a perturbed copy ----------------------------------------------------------

def test_s5skip_a_color_cull_needs_a_culled_p4_arming_it(tmp_path, base):
    r = _check(_variant(tmp_path, [(SPEC_CULL1, _drawn(SPEC_CULL1))]))
    assert r["failed"] == ["s5skip"]
    assert _ex(r, "s5skip") == ["seq 2974509: a color draw culled (P5 skipped) with no culled P4 "
                                "arming the skip (a run that wrote alpha, or a colour clear, came "
                                "between)"]
    assert base["pass"]                                    # old: armed by the culled P4


def test_s5skip_an_alpha_writer_ends_the_skip(tmp_path, base):
    # the second pair's P5 given the first P4's count, its own P4 drawn: the first skip was armed
    # with 6, and P1 at 2974519 (and the drawn P4) wrote alpha since - so it is not armed
    r = _check(_variant(tmp_path, [(SPEC_CULL2, _drawn(SPEC_CULL2)),
                                   (COLOR_CULL2, COLOR_CULL2.replace("count=12", "count=6"))]))
    assert r["failed"] == ["s5skip"]
    assert _ex(r, "s5skip")[0].startswith("seq 2974574: a color draw culled (P5 skipped) with no "
                                          "culled P4 arming")
    assert base["s5"]["counts"]["ended_by_alpha_writer"] == 2


def test_s5skip_a_color_cull_above_the_p4s_count_is_not_that_call(tmp_path, base):
    r = _check(_variant(tmp_path, [(COLOR_CULL1, COLOR_CULL1.replace("count=6", "count=7"))]))
    assert r["failed"] == ["s5skip"]
    assert _ex(r, "s5skip") == ["seq 2974509: a color draw culled with count 7, above every "
                                "culled P4 run that armed the skip (6): not a run of that call"]
    # a part of the call (a P5 cut into runs) is judged, and counted as a part
    p = _check(_variant(tmp_path, [(COLOR_CULL1, COLOR_CULL1.replace("count=6", "count=3"))]))
    assert p["pass"] and p["s5"]["counts"]["color_culls_part"] == 1
    assert "color_culls_part" not in base["s5"]["counts"]


def test_s5acts_a_cull_only_in_the_ratio_mode(tmp_path):
    line = ("D 2729775 n=240806 nv=1 kind=spec var=- why=s2 act=p4 key=20b75b78 raw=0x0 soft=0 "
            "look=206515 miss=4 fb=0x0 d3=10 mask=---a serial=1199925 prims=1 count=342 verts=75")
    culled = line.replace(" act=p4 ", " act=cull ").replace(" d3=10 ", " d3=2 ")
    r = _check(_variant(tmp_path, [(line, culled)], src=FIX4))
    assert "s5acts" in r["failed"] and "s5ratio" in r["failed"]
    assert _ex(r, "s5acts") == ["seq 2729775: act=cull in a flat trace: only the ratio mode culls"]
    assert _ex(r, "s5ratio") == ["seq -: act=cull in 1 draw(s) of the trace and no ratio line"]
    assert _check(FIX4)["pass"]                            # old: the flat fixture, every P4 drawn


def test_s5acts_a_cull_only_for_spec_and_color(tmp_path, base):
    r = _check(_variant(tmp_path, [(FALLOFF, FALLOFF.replace(" act=p1 ", " act=cull ")
                                    .replace(" d3=6 ", " d3=2 "))]))
    assert "s5acts" in r["failed"]
    assert _ex(r, "s5acts") == ["seq 2974519: act=cull for kind falloff (only spec and color)"]
    assert "s5acts" not in base["failed"]


def test_s5acts_a_culled_spec_draw_is_p4s_alpha_only_draw(tmp_path):
    r = _check(_variant(tmp_path, [(SPEC_CULL1, SPEC_CULL1.replace("mask=---a", "mask=rgba"))]))
    assert r["failed"] == ["s5acts"]
    assert _ex(r, "s5acts") == ["seq 2974494: a culled spec draw with why s2, mask rgba (P4: s2, "
                                "---a)"]


def test_s5ratio_a_ratio_run_needs_its_ratio_line(tmp_path, base):
    text = FIX5.read_text()
    line = [x for x in text.split("\n") if x.startswith("# run ratio ")]
    assert len(line) == 1
    r = _check(_variant(tmp_path, [(line[0] + "\n", "")]))
    assert set(r["failed"]) == {"s5ratio", "totals"}
    assert _ex(r, "s5ratio") == [
        'seq -: a ratio run with no "nv10 ratio" line after its totals line',
        "seq -: act=cull in 4 draw(s) of the trace and no ratio line"]
    # the sum: the culled runs come from the ratio line, so without it the line does not add up
    assert _ex(r, "totals") == ["seq -: the totals line: S1's acts 0 + unclassified 0 + programs "
                                "4277610 + culled runs 0 (the ratio line), not its 4330654 draws"]
    assert base["pass"]


def test_s5ratio_a_ratio_line_after_a_flat_totals_line_fails(tmp_path):
    rat = [x for x in FIX5.read_text().split("\n") if x.startswith("# run ratio ")][0]
    p4 = [x for x in FIX4.read_text().split("\n") if x.startswith("# run p4 ")][0]
    r = _check(_variant(tmp_path, [(p4 + "\n", p4 + "\n" + rat + "\n")], src=FIX4))
    assert "s5ratio" in r["failed"]
    assert 'seq -: a "nv10 ratio" line after a flat totals line' in _ex(r, "s5ratio")


@pytest.mark.parametrize("old, new, text", [
    (RUNS, "(53045 run(s) in all, the cull counts 53044 and 53044)",
     "culled runs 26481 + P5 runs skipped 26563, the run count 53045, the cull counts 53044 and "
     "53044: not all equal"),
    (RUNS, "(53044 run(s) in all, the cull counts 53044 and 53043)",
     "culled runs 26481 + P5 runs skipped 26563, the run count 53044, the cull counts 53044 and "
     "53043: not all equal"),
    ("47122/9872, of those", "47122/9873, of those",
     "the effective lobe by class 337006/323855/47122/9873 does not add up to its reasons "
     "701858/15997/0/0"),
    ("the textures on the wrong TMUs 0 (must be 0)", "the textures on the wrong TMUs 1 (must be 0)",
     "ratio setups with the textures on the wrong TMUs 1, with a bump map not P_8 0 (must be 0)"),
    ("with a bump map not P_8 0;", "with a bump map not P_8 2;",
     "ratio setups with the textures on the wrong TMUs 0, with a bump map not P_8 2 (must be 0)"),
    # the parts against the run count: culled runs + P5 runs skipped must make it, even when
    # the run count equals both cull counts
    ("culled runs 26481,", "culled runs 26480,",
     "culled runs 26480 + P5 runs skipped 26563, the run count 53044, the cull counts 53044 and "
     "53044: not all equal"),
])
def test_s5ratio_the_ratio_line_adds_up(tmp_path, base, old, new, text):
    r = _check(_variant(tmp_path, [(old, new)]))
    assert "s5ratio" in r["failed"] and ("seq -: " + text) in _ex(r, "s5ratio"), _ex(r, "s5ratio")
    assert base["pass"]


def test_s5ratio_the_ratio_line_is_the_last_contexts(tmp_path):
    """a run's retrogl.log holds a totals line and a ratio line per context (DOOM 3's
    vid_restart destroys one): the ratio line read is the one after the LAST totals line, as
    S4's checker reads the programs and p4 lines. Old: the log's first ratio line"""
    lines = FIX5.read_text().split("\n")
    tot = [x.split(": ", 1)[1] for x in lines if x.startswith("# run totals ")][0]
    rat = [x.split(": ", 1)[1] for x in lines if x.startswith("# run ratio ")][0]
    first = rat.replace("culled calls 26481,", "culled calls 7,")
    log = tmp_path / "retrogl.log"
    log.write_text("\n".join([tot, first, "nv10s0e: a line between", tot, rat, ""]))
    assert S5.ratio_line(str(log)) == rat
    # old: the first ratio line in the log is the first context's
    assert [x for x in log.read_text().split("\n") if x.startswith("nv10 ratio:")][0] == first
    assert first != rat
    # and a ratio line with no totals line before it is not read
    log.write_text("\n".join([rat, ""]))
    assert S5.ratio_line(str(log)) is None


def test_s5ratio_a_capped_trace_holds_no_more_culls_than_the_line(tmp_path):
    r = _check(_variant(tmp_path, [(CULLS, "Not drawn: culled calls 1, culled runs 1, P5 runs "
                                           "skipped 1 (2 run(s) in all, the cull counts 2 and 2)")]))
    assert {"s5ratio", "totals"} <= set(r["failed"])
    assert _ex(r, "s5ratio") == [
        "seq -: spec culls: the trace 2, above the ratio line's culled runs 1",
        "seq -: color culls: the trace 2, above the ratio line's P5 runs skipped 1",
        "seq -: act=cull: the trace 4, above the ratio line's the cull count 2"]


def test_s5ratio_a_complete_trace_holds_every_cull(tmp_path):
    t = FIX5.read_text().split("\n")
    last = [x for x in t if x.startswith("T ")]
    assert len(last) == 1
    r = _check(_variant(tmp_path, [(last[0], "X 4227320 destroy context 0")]))
    assert r["tail"] == "complete"
    assert ("seq -: spec culls: the trace 2, the ratio line's culled runs 26481"
            in _ex(r, "s5ratio"))
    assert _check(FIX5)["tail"] == "capped"                # old: capped, at most is enough


def test_s5_a_spec_draw_by_s1s_rule_fails_in_the_ratio_mode(tmp_path):
    zero = SPEC_P4.replace(" act=p4 ", " act=zero ").replace(" d3=10 ", " d3=5 ")
    p = _variant(tmp_path, [(SPEC_P4, zero)])
    r = _check(p)
    assert _ex(r, "kinds") == ["seq 2718759: a spec draw (why s2, alpha only) drawn by S1's rule "
                               "in a ratio run: S5 draws it by its call's decision (p4) or culls "
                               "it (cull)"]
    # old: S4's checker judges that only in the flat mode (in a ratio run P4 was S1's rule)
    assert not [x for x in _check(p, S4)["checks"]["kinds"]["examples"] if "S1's rule" in x]
    # the flat mode's own wording is S4's
    line = [x for x in FIX4.read_text().split("\n") if x.startswith("D 2729775 ")][0]
    q = _variant(tmp_path, [(line, line.replace(" act=p4 ", " act=zero ").replace(" d3=10 ", " d3=5 "))],
                 src=FIX4, name="f.trace")
    msg4 = ("seq 2729775: a spec draw (why s2, alpha only) drawn by S1's rule under an S4 totals "
            "line in the flat mode: S4 draws it with the lobe (p4)")
    assert msg4 in _ex(_check(q), "kinds") and msg4 in _check(q, S4)["checks"]["kinds"]["examples"]


# ---- the partner skip's state machine (S4's own checks stubbed) ------------------------------

def _d(act, kind="spec", count=6, d3=None, mask=None):
    d3 = {"cull": 2, "p4": 10, "p35": 9, "p1": 6, "rm": 2, "drop": 2, "sw": 2, "zero": 5}[act] \
        if d3 is None else d3
    mask = mask or ("rgb-" if kind == "color" else "---a")
    return ("n=1 nv=1 kind=%s var=- why=s2 act=%s key=- raw=0x0 soft=0 look=0 miss=0 fb=0x0 "
            "d3=%d mask=%s serial=0 prims=1 count=%d verts=4" % (kind, act, d3, mask, count))


@pytest.fixture
def sm(monkeypatch):
    monkeypatch.setattr(S5.base.Checker, "on_D", lambda self, seq, body: None)
    monkeypatch.setattr(S5.base.Checker, "on_K", lambda self, seq, body: None)
    c = S5.S5Checker(S5.base.load_fixture())
    c.header = {"exe": "DOOM3.exe", "mode": "ratio", "cap_mb": 1000}
    c.cur = S5.S5Ctx(0)
    c.cur.S = {"mask": "---a"}
    return c


def _skips(c):
    return c.p.count["s5skip"]


def test_sm_armed_by_a_culled_p4_until_a_drawn_run_writes_alpha(sm):
    sm.on_D(1, _d("cull"))
    sm.on_D(2, _d("cull", "color"))                        # judged
    sm.on_D(3, _d("cull", "color"))                        # the same key again: still armed
    assert _skips(sm) == 0 and sm.s5["color_culls_judged"] == 2
    sm.on_D(4, _d("p1", "falloff"))                        # drawn, alpha: the skip ends
    assert sm.s5["ended_by_alpha_writer"] == 1 and sm.cur.s5 == "off"
    sm.on_D(5, _d("cull", "color"))
    assert _skips(sm) == 1


@pytest.mark.parametrize("act, kind, mask, d3", [
    ("p35", "color", "rgb-", None),        # drawn, colour only
    ("drop", "spec", "---a", None),        # not drawn: d3 2
    ("rm", "falloff", "---a", 6),          # feedback or select: the run's own state
                                           # (fxnvdraw.c nvd_act), never drawn
])
def test_sm_what_does_not_end_the_skip(sm, act, kind, mask, d3):
    sm.on_D(1, _d("cull"))
    sm.on_D(2, _d(act, kind, mask=mask, d3=d3))
    sm.on_D(3, _d("cull", "color"))
    assert _skips(sm) == 0 and sm.s5["color_culls_judged"] == 1 and sm.cur.s5 == "on"


def test_sm_a_software_run_is_drawn_and_ends_the_skip(sm):
    sm.on_D(1, _d("cull"))
    sm.on_D(2, _d("sw", "falloff"))                        # d3 2, but drawn by software
    sm.on_D(3, _d("cull", "color"))
    assert _skips(sm) == 1 and sm.s5["ended_by_alpha_writer"] == 1


def test_sm_a_colour_clear_under_an_alpha_mask_ends_the_skip(sm):
    sm.on_D(1, _d("cull"))
    sm.on_K(2, "Clear 0x100")                              # depth only: no
    sm.cur.S = {"mask": "rgb-"}
    sm.on_K(3, "Clear 0x4000")                             # colour, alpha masked off: no
    sm.on_D(4, _d("cull", "color"))
    assert _skips(sm) == 0 and sm.s5["colour_clears_without_alpha_while_armed"] == 1
    sm.cur.S = {"mask": "rgba"}
    sm.on_K(5, "Clear 0x4500")                             # colour with alpha: ends it
    assert sm.s5["ended_by_clear"] == 1 and sm.cur.s5 == "off"
    sm.on_D(6, _d("cull", "color"))
    assert _skips(sm) == 1


def test_sm_a_p4_cut_into_runs_arms_with_every_runs_count(sm):
    sm.on_D(1, _d("cull", count=3000))
    sm.on_D(2, _d("cull", count=1200))                     # the same call's second run
    sm.on_D(3, _d("cull", "color", count=1200))
    sm.on_D(4, _d("cull", "color", count=3000))
    assert _skips(sm) == 0 and sm.cur.s5counts == {"3000", "1200"}
    sm.on_D(5, _d("cull", "color", count=3001))            # above both: not a run of the call
    assert _skips(sm) == 1
    # a new culled P4 after a skipped P5 starts a new set (a re-arm, counted)
    sm.on_D(6, _d("cull", count=6))
    assert sm.cur.s5counts == {"6"} and sm.s5["rearmed"] == 1


def test_sm_after_a_window_line_a_color_cull_is_counted_not_judged(sm):
    sm.cur.window()
    sm.on_D(1, _d("cull", "color"))
    assert _skips(sm) == 0 and sm.s5["color_culls_unjudged"] == 1
    sm.on_D(2, _d("cull"))
    sm.on_D(3, _d("cull", "color"))
    assert sm.s5["color_culls_judged"] == 1
    # old: with no window line the same color cull fails
    sm.cur.s5 = "off"
    sm.on_D(4, _d("cull", "color"))
    assert _skips(sm) == 1


def test_sm_judges_cull_only_in_the_ratio_mode_and_under_combiners(sm):
    sm.header["mode"] = "flat"
    sm.on_D(1, _d("cull"))
    assert sm.p.count["s5acts"] == 1
    sm.header["mode"] = "ratio"
    sm.on_D(2, _d("cull").replace("nv=1", "nv=0"))
    assert sm.p.count["s5acts"] == 2
    sm.on_D(3, _d("cull"))
    assert sm.p.count["s5acts"] == 2


# ---- the reducer wrapper ---------------------------------------------------------------------

def test_reducer_keeps_the_ratio_line_after_the_p4_line(tmp_path, monkeypatch):
    out = tmp_path / "out.trace"

    def fake(path, o, *a, **k):
        Path(o).write_text("# header\n# reduced: x\n# run totals ...\n# run p4 (...): nv10 p4: "
                           "drawn 1\nX 0 install context 0 advertised 1\n")
        return 1
    monkeypatch.setattr(RED, "_write", fake)
    monkeypatch.setitem(RED._ratio, "line", "nv10 ratio: the line")
    RED.write("t", str(out), [], [], "", "", 0, "", set())
    lines = out.read_text().split("\n")
    assert lines[3].startswith("# run p4 ") and lines[4] == (
        "# run ratio (the line after the p4 line in the run's retrogl.log): nv10 ratio: the line")
    assert lines[1].endswith("; the ratio line kept by nv10s5_trace_reduce.py (S5)")
    # the fixture's own line is the run's
    rat = [x for x in FIX5.read_text().split("\n") if x.startswith("# run ratio ")]
    assert len(rat) == 1 and rat[0].startswith(
        "# run ratio (the line after the p4 line in the run's retrogl.log): nv10 ratio: P4 render "
        "starts")
    # old: S4's fixture, cut by S4's reducer, has none
    assert not [x for x in FIX4.read_text().split("\n") if x.startswith("# run ratio")]


def test_reducer_refuses_a_log_without_a_ratio_line(tmp_path):
    out = tmp_path / "out.trace"
    assert RED.main([str(FIX4), "--totals", str(FIX4), "--out", str(out)]) == 1
    assert not out.exists()


def test_reducer_refuses_a_fixture_without_a_cull_pair(tmp_path, monkeypatch):
    out = tmp_path / "out.trace"
    monkeypatch.setattr(RED.red, "main", lambda args: (out.write_text(
        FIX5.read_text().replace(COLOR_CULL1, _drawn(COLOR_CULL1))
        .replace(COLOR_CULL2, _drawn(COLOR_CULL2))), 0)[1])
    assert RED.main([str(FIX5), "--totals", str(FIX5), "--out", str(out)]) == 1
    assert not out.exists()
    # old value: the fixture itself has two
    assert RED.cull_pairs(str(FIX5)) == 2


def test_reducer_counts_a_pair_only_within_one_window(tmp_path):
    p = _variant(tmp_path, [(COLOR_CULL1, "# window: seq 0-0, a test\n" + COLOR_CULL1)])
    assert RED.cull_pairs(str(p)) == 1 and RED.cull_pairs(str(FIX5)) == 2
    q = _variant(tmp_path, [(COLOR_CULL1, COLOR_CULL1.replace("count=6", "count=7"))], name="q")
    assert RED.cull_pairs(str(q)) == 1
