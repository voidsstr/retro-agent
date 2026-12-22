"""Mutation check for the COPYPLAN tests: every mutation is made on a SCRATCH copy (a header file
in the scratch dir, or a git-object text handed to the test module in memory); nothing in the
repo or the fork is edited."""
# [copied from the session's scratch tools into the 094j evidence folder, 2026-12-21; the
#  worktree is found from this file's place (parents[6]) and scratch output goes to
#  $COPYPLAN_WORK or a new temp dir. Talks to nothing outside this host.]

import os, re, shutil, subprocess, sys, tempfile, traceback
from pathlib import Path

WT = Path(__file__).resolve().parents[6]
SCR = Path(os.environ.get("COPYPLAN_WORK") or tempfile.mkdtemp(prefix="copyplan-")) / "mut"
sys.path.insert(0, str(WT / "tests" / "python"))
import test_h5_glide_copyplan as t  # noqa: E402

PIN = (WT / "tests/native/h5copyplan_pin.h").read_text()
NATIVE = WT / "tests/native/test_glide_copyplan.c"


def sub1(text, old, new):
    assert text.count(old) == 1, (old, text.count(old))
    return text.replace(old, new)


# ---------------- native test, against a mutated header ------------------------------------
NATIVE_MUTS = {
    "N0_control (no mutation)": lambda h: h,
    "N1_t2_copies_t1_before_s1": lambda h: sub1(h, "  H5CP_ICD_T2(H5CP_X_COPY)\n",
        "  H5CP_ICD_T1(H5CP_X_COPY) d[7] = H5CP_LD(v, 36); d[8] = H5CP_LD(v, 32);\n"),
    "N2_generic_copy_off_by_one": lambda h: sub1(h, "case 3:  d[-3]  = H5CP_LD(v, s[-3]);",
        "case 3:  d[-3]  = H5CP_LD(v, s[-2]);"),
    "N3_build_runs_past_a_single_0": lambda h: sub1(h, "for (k = 0; dlist[k] != 0; k++) {",
        "for (k = 0; dlist[k] != 0 || dlist[k + 1] != 0; k++) {"),
    "N4_00_turns_it_off": lambda h: sub1(h, "(env[1] == '\\0')", "(env[1] == '\\0' || env[1] == '0')"),
    "N5_max_words_13": lambda h: sub1(h, "#define H5CP_MAX_WORDS 16", "#define H5CP_MAX_WORDS 13"),
    "N6_t1q_detects_s0_at_24": lambda h: sub1(h, "X(4,12) X(5,28) X(6,20) X(7,24)", "X(4,12) X(5,24) X(6,20) X(7,24)"),
    "N7_t1f_dispatch_copies_t1": lambda h: sub1(h, "d = h5cpCopyIcdT1F(d, (const unsigned char *)vl[k]);",
        "d = h5cpCopyIcdT1(d, (const unsigned char *)vl[k]);"),
    "N8_list_stores_descending": lambda h: sub1(h,
        "    for (k = 0; k < nv; k++) d = h5cpCopyN(d, (const unsigned char *)vl[k], p->src, p->nWords);",
        "    for (k = nv; k-- > 0;) d = h5cpCopyN(d, (const unsigned char *)vl[k], p->src, p->nWords);"),
}


def run_native(name, mut):
    d = SCR / re.sub(r"[^A-Za-z0-9_]", "_", name)
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    shutil.copy(NATIVE, d / "test_glide_copyplan.c")
    (d / "h5copyplan_pin.h").write_text(mut(PIN))
    exe = d / "t"
    r = subprocess.run(["gcc", "-std=c11", "-O0", "-g", "-Wall", "-I", str(WT / "tests/native"),
                        "-I", str(WT / "tests/native/stubs"), str(d / "test_glide_copyplan.c"),
                        "-lm", "-o", str(exe)], capture_output=True, text=True)
    if r.returncode:
        return f"build rc {r.returncode}: {r.stderr[:300]}"
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
    fails = re.findall(r"^  \[FAIL\] (\S+)$", r.stdout, re.M)
    last = [l for l in (r.stdout + r.stderr).splitlines() if l.strip()][-1:]
    return f"rc {r.returncode}; failing: {fails}; last: {last}"


# ---------------- python tests, against mutated fork texts (in memory) ----------------------
REAL_SHOW = t.show
REAL_PIN = t.PIN


def P(path, old, new):
    return (f"{t.SRC}/{path}", old, new)


PY_MUTS = {
    "P0_control (no mutation)": [],
    "P1_trisetup_c_is_b": [P("gxdraw.c", "        abc[2] = c;\n", "        abc[2] = b;\n")],
    "P2_vertexlist_reverse_order": [P("gstrip.c", "          vl[k] = vPtr;\n", "          vl[vcount - 1 - k] = vPtr;\n")],
    "P3_plan_built_before_terminator": [
        P("gglide.c", "#if GLIDE_COPYPLAN /* [retro3dfx COPYPLAN] the copy plan is rebuilt with the list it copies */\n"
                      "  h5cpBuild(&gc->copyPlan, gc->tsuDataList, _grCopyPlan);\n#endif /* GLIDE_COPYPLAN */\n", ""),
        P("gglide.c", "#if GLIDE_HW_TRI_SETUP\n  gc->tsuDataList[curTriSize]   = 0;\n",
                      "#if GLIDE_HW_TRI_SETUP\n#if GLIDE_COPYPLAN /* [retro3dfx COPYPLAN] */\n"
                      "  h5cpBuild(&gc->copyPlan, gc->tsuDataList, _grCopyPlan);\n#endif /* GLIDE_COPYPLAN */\n"
                      "  gc->tsuDataList[curTriSize]   = 0;\n")],
    "P4_header_t2_copies_t1_before_s1": [P("h5copyplan.h", "  H5CP_ICD_T2(H5CP_X_COPY)\n",
        "  H5CP_ICD_T1(H5CP_X_COPY) d[7] = H5CP_LD(v, 36); d[8] = H5CP_LD(v, 32);\n")],
    "P5_trilist_guard_changed_same_output": [P("gxdraw.c", "        if (gc->copyPlan.kind != H5CP_KIND_NONE)\n          tPackPtr",
        "        if (gc->copyPlan.kind > H5CP_KIND_GENERIC)\n          tPackPtr")],
    "P6_3dfx_loop_c_reads_b": [P("gxdraw.c", "        TRI_SETF(FARRAY(c, i));\n", "        TRI_SETF(FARRAY(b, i));\n")],
    "P7_gate_without_gdbg": [P("fxglide.h", " && !defined(GDBG_INFO_ON) /* [retro3dfx COPYPLAN] */", " /* [retro3dfx COPYPLAN] */")],
    "P8_env_read_again_in_rebuild": [P("gglide.c", "  h5cpBuild(&gc->copyPlan, gc->tsuDataList, _grCopyPlan);\n",
        "  _grCopyPlan = h5cpEnvOn(GETENV(\"FX_GLIDE_COPYPLAN\"));\n  h5cpBuild(&gc->copyPlan, gc->tsuDataList, _grCopyPlan);\n")],
    "P9_plan_not_last_gc_field": [
        P("fxglide.h", "#if GLIDE_COPYPLAN /* [retro3dfx COPYPLAN] last, so no other GC field moves */\n"
                       "  h5CopyPlan copyPlan; /* [retro3dfx COPYPLAN] tsuDataList as a copy plan, rebuilt with it */\n"
                       "#endif /* GLIDE_COPYPLAN */\n} GrGC;", "} GrGC;"),
        P("fxglide.h", "typedef struct GrGC_s\n{\n", "typedef struct GrGC_s\n{\n"
                       "#if GLIDE_COPYPLAN /* [retro3dfx COPYPLAN] last, so no other GC field moves */\n"
                       "  h5CopyPlan copyPlan; /* [retro3dfx COPYPLAN] tsuDataList as a copy plan, rebuilt with it */\n"
                       "#endif /* GLIDE_COPYPLAN */\n")],
    "P10_unmarked_walker_added": [P("gxdraw.c", "        abc[0] = a;\n", "        abc[0] = a;\n      (void)gc->tsuDataList[0];\n")],
    "P11_pin_one_byte_changed": "PIN",
    "P12_unmarked_walker_outside_a_block": [P("gxdraw.c", "    GR_SET_EXPECTED_SIZE(gc->curTriSize, 1);\n    TRI_STRIP_BEGIN(kSetupStrip, 3, gc->curVertexSize, SSTCP_PKT3_BDDBDD);\n",
        "    GR_SET_EXPECTED_SIZE(gc->curTriSize, 1);\n    (void)gc->tsuDataList[0];\n    TRI_STRIP_BEGIN(kSetupStrip, 3, gc->curVertexSize, SSTCP_PKT3_BDDBDD);\n")],
}
TESTS = [n for n in dir(t) if n.startswith("test_")]


def run_py(name, muts):
    if muts == "PIN":
        d = SCR / "P11"
        d.mkdir(parents=True, exist_ok=True)
        (d / "h5copyplan_pin.h").write_text(PIN.replace("#define H5CP_MAX_WORDS 16", "#define H5CP_MAX_WORDS 17"))
        t.PIN = d / "h5copyplan_pin.h"
        muts = []
    applied = {}

    def show(commit, rel):
        text = REAL_SHOW(commit, rel)
        if commit == t.BRANCH:
            for path, old, new in muts:
                if path == rel:
                    assert text.count(old) == 1, (name, path, old[:60], text.count(old))
                    text = text.replace(old, new)
                    applied[(path, old)] = True
        return text
    t.show = show
    res = {}
    try:
        for tn in TESTS:
            try:
                getattr(t, tn)()
                res[tn] = "pass"
            except AssertionError as e:
                res[tn] = "FAIL"
            except BaseException as e:  # pytest.skip -> Skipped; build failures etc.
                res[tn] = f"{type(e).__name__}"
    finally:
        t.show = REAL_SHOW
        t.PIN = REAL_PIN
    for path, old, new in muts:
        assert (path, old) in applied, (name, "mutation never applied", path, old[:60])
    return res


if __name__ == "__main__":
    print("== native test_glide_copyplan.c against a mutated header (scratch copies)")
    for name, mut in NATIVE_MUTS.items():
        print(f"{name}: {run_native(name, mut)}")
    print("\n== tests/python/test_h5_glide_copyplan.py against mutated fork texts (in memory)")
    for name, muts in PY_MUTS.items():
        res = run_py(name, muts)
        failed = [k for k, v in res.items() if v != "pass"]
        print(f"{name}: {len(failed)} of {len(res)} not passing: " +
              (", ".join(f"{k}={res[k]}" for k in failed) if failed else "-"))
