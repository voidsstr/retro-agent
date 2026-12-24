"""h5 Glide SHADOWFIFO P2 (FX_GLIDE_SHADOWFIFO=1, the trickle): the TRUE glue against a simulated kernel32.

OUR h5 (Voodoo 4/5) Glide 3 - fork voidsstr/retro3dfx-glide, branch retro3dfx-094n-trickle (094n), the
clean-room lane (NOT the vintage retro-3dfx Glide). Built and host-tested; NOT run on silicon. Design:
voodoo-cleanroom/docs/research/v5-1222/shadow-fifo.md (5.2 the model, 9.1 the switch, 9.3 the tests).

test_h5_shadowglue.py judges P1's glue (094m, SHADOW). This runs the same harness
(tests/native/harness/h5_shadowglue.c) over P2's glue (SHADOW_P2, git show; nothing copied into this repo):
  * every P1 case but refuse_trickle, with P2's v2 log line: modes 0, 2 and 3 and every refusal and
    Win32 failure path behave as in P1;
  * mode 1's own: it arms (aliased and plain), measures the TSC once per process (CPUID's TSC bit,
    then Sleep(50) against QueryPerformanceCounter/Frequency, resolved through GetProcAddress), reads
    FX_GLIDE_SHADOWFIFO_LEAD and _BW (environment and registry), and refuses no-tsc (no TSC bit, no
    QueryPerformanceCounter, a failing or stuck counter) or ring-alloc (the packet-end ring's
    VirtualAlloc) with nothing left behind - the ring freed at every close and refusal;
  * every P1 glue mutation whose anchor P2 keeps, and MUTATIONS_P2 (mode 1's glue rules), caught;
  * the golden log lines sfstep.py's selftest judges for the P2 step,
    voodoo-cleanroom/vcr-kmd/evidence/perf_1224/glide094n_p2/golden_lines.txt.
Skips loudly without a clone that has the commit or without a host C compiler.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_h5_shadowglue as G  # noqa: E402
from h5shadow_support import ROOT, SHADOW_P2  # noqa: E402

GOLDEN = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/perf_1224/glide094n_p2/golden_lines.txt"
C, OPEN_ARMED, CLOSE_OK, refused_lines = G.C, G.OPEN_ARMED, G.CLOSE_OK, G.refused_lines

A1 = ["env:FX_GLIDE_SHADOWFIFO=1"]
M1_OPEN = dict(OPEN_ARMED, mode="1", lead="940", bw="230", tsc="2005", alias="1", views="17")
M1_CLOSE = dict(CLOSE_OK, mode="1", lead="940", bw="230", tsc="2005")

P1_ONLY = {"refuse_trickle"}
CASES_P2 = {n: c for n, c in G.CASES.items() if n not in P1_ONLY}
CASES_P2.update({
    # mode 1 arms: the TSC measured (one Sleep, three counter calls), the ring allocated and freed
    "m1_arm": C(A1, "o1w1s1w1w1d1w1c1", cfg={"requested": "1", "mode": "1", "lead": "940", "bw": "230"},
                ctx={1: {"on": "0", "refused": "-", "disarm": "-", "keep": "0", "cap": "16384", "slice": "896"}},
                result={"sleeps": "1", "qpc_calls": "3", "sections": "1", "sections_open": "0", "allocs_live": "0"},
                lines=[M1_OPEN, dict(M1_CLOSE, trickle_copies="2", bytes_trickle="512", d_trickle="2/512",
                                            cyc_trickle="24", timed_copies="4")],
                why="2 ms after the open the model has drained: the next two room checks trickle a 256-byte packet each (L 940 holds both)"),
    "m1_plain": C(A1 + ["env:FX_GLIDE_SHADOWFIFO_ALIAS=0"], "o1w1w1d1w1c1", cfg={"alias": "0"},
                  ctx={1: {"window": "0"}}, result={"sections": "0", "allocs_live": "0"},
                  lines=[dict(M1_OPEN, alias="0", views="0"), dict(M1_CLOSE, alias="0")]),
    # the P2 step's Unreal Gold cells: a plain mirror and a 256 KB cap, so a texture burst fits
    "m1_ug": C(A1 + ["env:FX_GLIDE_SHADOWFIFO_ALIAS=0", "env:FX_GLIDE_SHADOWFIFO_CAP=0x40000"], "o1w1s1w1w1d1w1c1",
               cfg={"alias": "0", "cap": "262144"}, ctx={1: {"window": "0", "cap": "262144"}},
               result={"sections": "0", "allocs_live": "0"},
               lines=[dict(M1_OPEN, alias="0", views="0", cap="262144"),
                      dict(M1_CLOSE, alias="0", cap="262144", trickle_copies="2")]),
    "m1_knobs": C(A1 + ["env:FX_GLIDE_SHADOWFIFO_LEAD=512", "env:FX_GLIDE_SHADOWFIFO_BW=0x64",
                        "env:FX_GLIDE_SHADOWFIFO_SLICE=256"], "o1w1d1c1",
                  cfg={"lead": "512", "bw": "100", "slice": "256", "badknob": "0"},
                  lines=[dict(M1_OPEN, lead="512", bw="100", slice="256"), dict(M1_CLOSE, lead="512", bw="100")]),
    "m1_reg_knobs": C(["hkcu:FX_GLIDE_SHADOWFIFO=1", "hkcu:FX_GLIDE_SHADOWFIFO_LEAD=700",
                       "hkcu:FX_GLIDE_SHADOWFIFO_BW=200", "hkcu:FX_GLIDE_SHADOWFIFO_CAP=8192"], "o1w1d1c1",
                      cfg={"mode": "1", "lead": "700", "bw": "200", "cap": "8192", "badknob": "0"},
                      lines=[dict(M1_OPEN, lead="700", bw="200", cap="8192"), dict(M1_CLOSE, lead="700", bw="200")],
                      why="six registry knobs, one minihwc buffer: each copied out before the next read"),
    "m1_bad_knobs": C(A1 + ["env:FX_GLIDE_SHADOWFIFO_LEAD=10", "env:FX_GLIDE_SHADOWFIFO_BW=fast"], "o1w1c1",
                      cfg={"lead": "940", "bw": "230", "badknob": "1"},
                      lines=[dict(M1_OPEN, badknob="1"), dict(M1_CLOSE)]),
    "m1_reopen": C(A1, "o1w1r1w1c1", ctx={1: {"opens": "2"}}, result={"sleeps": "1"},
                   lines=[dict(M1_OPEN, open="1"), dict(M1_CLOSE, at="reopen", open="1"),
                          dict(M1_OPEN, open="2"), dict(M1_CLOSE, open="2")],
                   why="the TSC's rate is measured once per process"),
    # a packet larger than a slice, in a plain mirror: the trickle misses it (packet-bounded, 5.3); the
    # reopen's counters start from 0
    "m1_counters_per_open": C(A1 + ["env:FX_GLIDE_SHADOWFIFO_ALIAS=0"], "o1W1w1d1r1w1c1",
                              lines=[dict(M1_OPEN, alias="0", views="0"),
                                     dict(M1_CLOSE, at="reopen", trickle_misses="1", maxring="1", cyc_other="24",
                                          timed_copies="2"),
                                     dict(M1_OPEN, alias="0", views="0", open="2"),
                                     dict(M1_CLOSE, trickle_misses="0", maxring="0", cyc_other="12", timed_copies="1")]),
    "m1_two_contexts": C(A1, "o1w1t1o2w2c1w2c2", ctx={1: {"disarm": "transport"}, 2: {"refused": "-"}},
                         result={"sections": "2", "sections_open": "0", "allocs_live": "0", "sleeps": "1"},
                         lines=[M1_OPEN, dict(M1_OPEN, open="1"), dict(M1_CLOSE, disarm="transport"), M1_CLOSE]),
    "m1_window": C(A1, "o1w1W1w1c1", ctx={1: {"on": "0", "disarm": "packet-over-window"}},
                   lines=[M1_OPEN, dict(M1_CLOSE, disarm="packet-over-window")]),
    # mode 1's refusals: nothing left behind, and the other modes never measure a clock
    "m1_no_tsc": C(A1 + ["notsc"], "o1w1c1", ctx={1: {"refused": "no-tsc"}},
                   result={"sleeps": "0", "qpc_calls": "0", "tsc_reads": "0", "allocs_live": "0", "sections": "0"},
                   lines=refused_lines("no-tsc", "1")),
    "m1_no_qpc": C(A1 + ["noproc=QueryPerformanceCounter"], "o1w1c1", ctx={1: {"refused": "no-tsc"}},
                   result={"sleeps": "0", "sections": "0"}, lines=refused_lines("no-tsc", "1")),
    "m1_no_qpf": C(A1 + ["noproc=QueryPerformanceFrequency"], "o1w1c1", ctx={1: {"refused": "no-tsc"}},
                   result={"sleeps": "0", "sections": "0"}, lines=refused_lines("no-tsc", "1")),
    "m1_qpc_fails": C(A1 + ["qpcfail"], "o1w1c1", ctx={1: {"refused": "no-tsc"}}, result={"sections": "0"},
                      lines=refused_lines("no-tsc", "1")),
    "m1_qpc_stuck": C(A1 + ["qpcstuck"], "o1w1c1", ctx={1: {"refused": "no-tsc"}},
                      result={"sleeps": "1", "sections": "0"}, lines=refused_lines("no-tsc", "1"),
                      why="a counter that does not move gives no rate: refused, never a guessed one"),
    "m1_ring_fails": C(A1 + ["noplain"], "o1w1c1", ctx={1: {"refused": "ring-alloc"}},
                       result={"sections": "0", "allocs_live": "0"}, lines=refused_lines("ring-alloc", "1")),
    "m1_views_fail": C(A1 + ["viewfail=100000"], "o1w1c1", ctx={1: {"refused": "views"}},
                       result={"sections": "1", "sections_open": "0", "allocs_live": "0"},
                       lines=refused_lines("views", "1"), why="the ring allocated before the views is freed"),
    "m1_windowed": C(A1 + ["windowed=1"], "o1w1c1", ctx={1: {"refused": "windowed"}},
                     result={"sleeps": "0", "qpc_calls": "0"}, lines=refused_lines("windowed", "1")),
    "m2_no_clock": C(["env:FX_GLIDE_SHADOWFIFO=2"], "o1w1w1d1c1", ctx={1: {"refused": "-"}},
                     result={"sleeps": "0", "qpc_calls": "0", "tsc_reads": "0"},
                     lines=[dict(OPEN_ARMED, mode="2"), dict(CLOSE_OK, mode="2")]),
})
CTXP2 = {
    "m1_arm": {1: {"trickle": "0", "lead": "940", "bw": "230", "tsc": "2005",
                   "lead_cyc": "8192", "line_cyc": "557", "ring": "0"}},
    "m1_knobs": {1: {"lead": "512", "bw": "100", "ring": "0"}},
    "m2_no_clock": {1: {"trickle": "0", "lead": "0", "tsc": "0", "ring": "0"}},
}


# under a REAL kernel32 (test_h5_shadowglue_win32.py --p2): the clocks are the CPU's and Wine's or XP's, so the
# counters only the simulated clocks keep (sleeps, qpc_calls, tsc_reads), the measured TSC MHz and the trickle's
# exact counts (they follow real time) are not expected; notsc is the simulated CPU's (the real one has a TSC)
WIN32_HOST_ONLY = {"m1_no_tsc": "the simulated CPU's missing TSC bit (a real CPU reports one)"}
SIM_ONLY_RESULT = ("sleeps", "qpc_calls", "tsc_reads")
SIM_ONLY_LINE = ("tsc", "trickle_copies", "bytes_trickle", "d_trickle", "cyc_trickle", "cyc_other", "timed_copies")


def win32_cases():
    out = {}
    for n, c in CASES_P2.items():
        if n in WIN32_HOST_ONLY:
            continue
        c = dict(c)
        c["result"] = {k: v for k, v in c["result"].items() if k not in SIM_ONLY_RESULT}
        if c["lines"] is not None:
            c["lines"] = [{k: v for k, v in ln.items() if k not in SIM_ONLY_LINE} for ln in c["lines"]]
        out[n] = c
    return out


def collect_p2(res):
    out = {}
    for line in res["_out"].splitlines():
        if line.startswith("CTXP2 "):
            w = line.split()
            out[int(w[1])] = dict(kv.split("=", 1) for kv in w[2:])
    return out


@pytest.fixture(scope="module")
def exes(tmp_path_factory):
    if not G.HARNESS.exists():
        pytest.fail(f"{G.HARNESS} is missing")
    base = tmp_path_factory.mktemp("h5glue2")
    src = G.extract(SHADOW_P2)
    return {(): G.build(base / "c", src), ("-DGLIDE_USE_C_TRISETUP=0",): G.build(base / "asm", src,
                                                                             ("-DGLIDE_USE_C_TRISETUP=0",))}


@pytest.fixture(autouse=True)
def v2_lines(monkeypatch):
    monkeypatch.setattr(G, "LINE_VERSION", "v2")


@pytest.mark.parametrize("name", sorted(CASES_P2))
def test_case(exes, tmp_path, name):
    case = CASES_P2[name]
    res = G.run_case(exes[case["defines"]], case, tmp_path / "run")
    probs = G.problems(name, case, res)
    got = collect_p2(res)
    for n, want in CTXP2.get(name, {}).items():
        for k, v in want.items():
            if got.get(n, {}).get(k) != v:
                probs.append(f"CTXP2 {n} {k}={got.get(n, {}).get(k)}, want {v}")
    assert probs == [], f"{name}: {probs}\n{res['_out'][-3000:]}"


# the P1 glue mutations whose anchor P2 moved, and where to
ANCHORS_P2 = {"close_not_freeing": ("  if (gc->sf.viewBase || gc->sf.ring)\n    sfgFree(gc);\n", "")}
SF = G.SF
MUTATIONS_P2 = {
    "tsc_bit_not_checked": (SF, "  if (!H5SF_HAVE_TSC())\n    return 0;\n", "", "m1_no_tsc"),
    "qpc_not_checked": (SF, "  if (!qpf || !qpc || !qpf(&f) || f.QuadPart <= 0 || !qpc(&q0))",
                        "  if (!qpf(&f) || f.QuadPart <= 0 || !qpc(&q0))", "m1_no_qpc"),
    "stuck_counter_accepted": (SF, "  if (q1.QuadPart <= q0.QuadPart || t1 <= t0)\n    return 0;\n", "", "m1_qpc_stuck"),
    "rate_measured_every_open": (SF, "  if (sfgTscDone)\n    return sfgTscHz;\n", "", "m1_reopen"),
    # the reviews' log fields (6d23793): per open, like every other counter
    "cyc_not_zeroed_at_open": (SF, "  gc->sf.cycTrickle = gc->sf.cycOther = 0;\n  gc->sf.timedCopies = 0;\n", "",
                               "m1_counters_per_open"),
    "ring_not_checked": (SF, "  if (!gc->sf.ring)\n    return H5SF_R_RING;\n", "", "m1_ring_fails"),
    "ring_not_freed": (SF, "  if (gc->sf.ring) {\n    if (sfgVfree)\n      sfgVfree(gc->sf.ring, 0, MEM_RELEASE);\n"
                           "    gc->sf.ring = NULL;\n  }\n", "", "m1_arm"),
    "trickle_setup_in_mode_2": (SF, "  if (r == H5SF_R_NONE && sfgCfg.mode == H5SF_MODE_TRICKLE)\n",
                                "  if (r == H5SF_R_NONE)\n", "m2_no_clock"),
    "lead_knob_not_read": (SF, "  l = sfgKnob(\"FX_GLIDE_SHADOWFIFO_LEAD\", lead);\n", "  l = NULL;\n", "m1_knobs"),
    "knobs_share_one_buffer_p2": (SF, "  b = sfgKnob(\"FX_GLIDE_SHADOWFIFO_BW\", bw);\n",
                                  "  b = sfgKnob(\"FX_GLIDE_SHADOWFIFO_BW\", lead);\n", "m1_reg_knobs"),
    "lead_not_handed": (SF, "  gc->sf.lead = sfgCfg.lead;\n", "  gc->sf.lead = 0;\n", "m1_arm"),
    "tsc_mhz_not_logged": (SF, "  gc->sf.tscMhz = (unsigned long) ((hz + 500000ull) / 1000000ull);\n", "", "m1_arm"),
    "model_params_unchecked": (SF, "  if (!hz || !h5sfModelParams(hz, sfgCfg.bw, sfgCfg.lead, &cpb16, &bpc16, &leadCyc, &lineCyc))\n"
                                   "    return H5SF_R_TSC;\n",
                               "  h5sfModelParams(hz, sfgCfg.bw, sfgCfg.lead, &cpb16, &bpc16, &leadCyc, &lineCyc);\n",
                               "m1_qpc_stuck"),
    "counters_not_reset": (SF, "  gc->sf.trickleMisses = gc->sf.slowCopies = gc->sf.maxRing = 0;\n", "",
                           "m1_counters_per_open"),
}


def _mutations():
    out = {}
    for name, (rel, old, new, case, count) in G.MUTATIONS.items():
        if name in ANCHORS_P2:
            old, new = ANCHORS_P2[name]
        out[name] = (rel, old, new, case, count)
    for name, (rel, old, new, case) in MUTATIONS_P2.items():
        out[name] = (rel, old, new, case, 1)
    return out


ALL_MUTATIONS = _mutations()


@pytest.mark.parametrize("name", sorted(ALL_MUTATIONS))
def test_mutation_is_caught(tmp_path, name):
    rel, old, new, case_name, count = ALL_MUTATIONS[name]
    src = G.extract(SHADOW_P2)
    assert src[rel].count(old) == count, f"{name}: the anchor occurs {src[rel].count(old)} times in {rel}"
    if name == "log_read_first":
        src[rel] = src[rel].replace(old, new).replace(
            "  m = sfgKnob(\"FX_GLIDE_SHADOWFIFO\", mode);\n",
            "  log = hwcGetenv(\"FX_GLIDE_SHADOWFIFO_LOG\");\n  m = sfgKnob(\"FX_GLIDE_SHADOWFIFO\", mode);\n", 1)
    else:
        src[rel] = src[rel].replace(old, new)
    case = CASES_P2[case_name]
    exe = G.build(tmp_path / name, src, case["defines"])
    res = G.run_case(exe, case, tmp_path / "run")
    probs = G.problems(case_name, case, res)
    got = collect_p2(res)
    for n, want in CTXP2.get(case_name, {}).items():
        for k, v in want.items():
            if got.get(n, {}).get(k) != v:
                probs.append(f"CTXP2 {n} {k}")
    assert probs, f"{name} was NOT caught by {case_name}:\n{res['_out'][-2000:]}"


# ---------------------------------------------------------------- golden lines (the P2 step's selftest)
GOLDEN_SCENARIOS = ("m1_arm", "m1_plain", "m1_ug", "m1_knobs", "m1_bad_knobs", "m1_window", "m1_reopen",
                    "m1_counters_per_open", "m1_two_contexts", "m1_no_tsc", "m1_ring_fails", "m2_no_clock", "arm_mode3",
                    "refuse_aa", "refuse_badvalue")
GOLDEN_WHAT = dict(G.GOLDEN_WHAT, **{
    "m1_arm": "mode 1 (the trickle), aliased: open, a packet, 2 ms, packets (one trickled), a swap's drain, close",
    "m1_plain": "mode 1 with FX_GLIDE_SHADOWFIFO_ALIAS=0 (a plain mirror)",
    "m1_ug": "mode 1, the step's Unreal Gold knobs: ALIAS=0 CAP=0x40000 (a plain mirror, a 256 KB cap)",
    "m1_bad_knobs": "mode 1 with LEAD=10 (out of range) and BW=fast: badknob=1, the defaults",
    "m1_counters_per_open": "mode 1, plain: a packet over a slice (a trickle miss), then a reopen counting from 0",
    "m1_two_contexts": "mode 1, context 1 hands the transport out (disarm=transport), context 2 arms",
    "m1_knobs": "mode 1 with LEAD=512 BW=100 SLICE=256",
    "m1_window": "mode 1, a packet over the aliased window: disarm=packet-over-window",
    "m1_reopen": "mode 1, grSstWinOpen of a context still open: at=reopen, then a second open",
    "m1_no_tsc": "mode 1 on a CPU with no TSC: refused no-tsc",
    "m1_ring_fails": "mode 1, the packet-end ring's VirtualAlloc fails: refused ring-alloc",
    "m2_no_clock": "mode 2 on the P2 build (the off arm of no P2 cell, a P1 arm)",
})
GOLDEN_HEAD = G.GOLDEN_HEAD.replace("094m writes them", "094n (P2) writes them").replace(
    "test_h5_shadowglue.py::test_golden_lines_are_current", "test_h5_shadowglue_p2.py::test_golden_lines_are_current").replace(
    "python3 tests/python/test_h5_shadowglue.py --golden", "python3 tests/python/test_h5_shadowglue_p2.py --golden")


def golden_text(exe, tmp):
    out = [GOLDEN_HEAD.format(commit=SHADOW_P2[:7])]
    for name in GOLDEN_SCENARIOS:
        case = CASES_P2[name]
        res = G.run_case(exe, case, Path(tmp) / name)
        probs = G.problems(name, case, res)
        assert probs == [], f"golden scenario {name}: {probs}"
        out.append(f"## {name} {case['ops']}: {GOLDEN_WHAT[name]}\n")
        out += [ln + "\n" for ln in res["log_text"].split("\r\n") if ln]
    return "".join(out)


def test_golden_lines_are_current(exes, tmp_path):
    want = golden_text(exes[()], tmp_path)
    assert GOLDEN.exists(), f"{GOLDEN} is missing: python3 {Path(__file__).relative_to(ROOT)} --golden"
    assert GOLDEN.read_text() == want, (f"{GOLDEN.name} is not what the pinned glue writes: "
                                        f"python3 {Path(__file__).relative_to(ROOT)} --golden")


if __name__ == "__main__":
    import tempfile
    if sys.argv[1:] != ["--golden"]:
        sys.exit(__doc__)
    G.LINE_VERSION = "v2"
    with tempfile.TemporaryDirectory() as td:
        exe = G.build(Path(td) / "c", G.extract(SHADOW_P2))
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(golden_text(exe, Path(td) / "g"))
    print(f"wrote {GOLDEN}")
