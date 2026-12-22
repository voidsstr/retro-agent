"""Mutation check for the H9 (PARTIALROW-32BIT) tests: every mutation is made on a SCRATCH copy (the
pinned header in a scratch dir) or on a git-object text handed to the test module in memory;
nothing in the repo or the fork is edited. Modelled on perf_1221/glide094j_copyplan/checks/mutate.py.
Talks to nothing outside this host. Scratch output goes to $H9_WORK or a new temp dir."""

import os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

WT = Path(__file__).resolve().parents[6]
SCR = Path(os.environ.get("H9_WORK") or tempfile.mkdtemp(prefix="h9mut-")) / "mut"
sys.path.insert(0, str(WT / "tests" / "python"))
import test_h5_partialrow_32bit as t  # noqa: E402

PIN = (WT / "tests/native/h5partialrow_h9_pin.h").read_text(encoding="latin-1")
NATIVE = WT / "tests/native/test_h5_partialrow_32bit.c"
RULE = "  if (formatSel == 3 && max_s == 2)\n    return 2;\n  return widthSel;\n"


def sub1(text, old, new):
    assert text.count(old) == 1, (old, text.count(old))
    return text.replace(old, new)


# ---------------- native test, against a mutated pinned header ------------------------------------
NATIVE_MUTS = {
    "N0_control (no mutation)": lambda h: h,
    "N1_rule_removed (094i behaviour)": lambda h: sub1(h, RULE, "  return widthSel;\n"),
    "N2_rule_on_max_s_1": lambda h: sub1(h, "formatSel == 3 && max_s == 2", "formatSel == 3 && max_s == 1"),
    "N3_rule_picks_column_3 (same routine in the built tables)": lambda h: sub1(h, "    return 2;\n  return widthSel;\n}\n\n#endif",
                                                                                "    return 3;\n  return widthSel;\n}\n\n#endif"),
    "N4_rule_on_16bpp": lambda h: sub1(h, "formatSel == 3 && max_s == 2", "formatSel == 2 && max_s == 2"),
    "N5_rule_on_max_s_up_to_2": lambda h: sub1(h, "formatSel == 3 && max_s == 2", "formatSel == 3 && max_s <= 2"),
}


def run_native(name, mut):
    d = SCR / re.sub(r"[^A-Za-z0-9_]", "_", name)
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    shutil.copy(NATIVE, d / NATIVE.name)
    (d / "h5partialrow_h9_pin.h").write_text(mut(PIN), encoding="latin-1")
    exe = d / "t"
    r = subprocess.run(["gcc", "-std=c11", "-O0", "-g", "-Wall", "-I", str(WT / "tests/native"),
                        "-I", str(WT / "tests/native/stubs"), str(d / NATIVE.name), "-lm", "-o", str(exe)],
                       capture_output=True, text=True)
    if r.returncode:
        return f"build rc {r.returncode}: {r.stderr[:300]}"
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
    fails = re.findall(r"^  \[FAIL\] (\S+)$", r.stdout, re.M)
    return f"rc {r.returncode}; failing: {fails}"


# ---------------- python harness test, against mutated fork texts (in memory) ----------------------
REAL_SHOW = t._show
REAL_PIN = t.PIN
S = t.SRC


def P(path, old, new):
    return (f"{S}/{path}", old, new)


PY_MUTS = {
    "P0_control (no mutation)": [],
    "P1_fix_call_removed (094i's gtexdl.c)": [P("gtexdl.c", t.INSERTED, "")],
    "P2_header_rule_removed": [P("h5partialrow.h", RULE, "  return widthSel;\n")],
    "P3_header_rule_on_max_s_1": [P("h5partialrow.h", "formatSel == 3 && max_s == 2", "formatSel == 3 && max_s == 1")],
    "P4_header_rule_column_3 (equivalent in the built tables)": [
        P("h5partialrow.h", "    return 2;\n  return widthSel;\n}\n\n#endif", "    return 3;\n  return widthSel;\n}\n\n#endif")],
    "P5_32_wides_sends_t0_twice": [P("xtexdl_def.c", "      LINEAR_WRITE_SET(tex_address + 4, t1);\n",
                                     "      LINEAR_WRITE_SET(tex_address + 4, t0);\n")],
    "P6_c_table_col2_is_32_1": [P("gpci.c", "      _grTexDownload_Default_32_1,\n      _grTexDownload_Default_32_WideS,\n",
                                  "      _grTexDownload_Default_32_1,\n      _grTexDownload_Default_32_1,\n")],
    "P7_3dnow_table_col2_is_32_1": [P("gpci.c", "      _grTexDownload_Default_32_1,\n      _grTexDownload_3DNow_MMX,\n",
                                      "      _grTexDownload_Default_32_1,\n      _grTexDownload_Default_32_1,\n")],
    "P8_asm_routine_4_bytes_a_step": [P("xtexdl.asm",
        "    movq      mm0, [dataPtr]            ; load 64 bit data (8 texels)\n"
        "    add       fifo, 8                   ; pre-increment fifoPtr += 2 * sizeof(FxU32)\n\n"
        "    add       dataPtr, 8                ; dataPtr += 2 * sizeof(FxU32)\n"
        "    sub       curS, 8 ",
        "    movq      mm0, [dataPtr]            ; load 64 bit data (8 texels)\n"
        "    add       fifo, 8                   ; pre-increment fifoPtr += 2 * sizeof(FxU32)\n\n"
        "    add       dataPtr, 8                ; dataPtr += 2 * sizeof(FxU32)\n"
        "    sub       curS, 4 ")],
    "P9_16_2_start_fixed (the reported whole-level bug)": [
        P("xtexdl_def.c", "    *src16 = (const FxU16*)texData;\n  FxI32\n    t = minT;\n  FxU32 \n    tex_address = tmuBaseAddr + (t << 1UL);\n",
          "    *src16 = (const FxU16*)texData;\n  FxI32\n    t = minT;\n  FxU32 \n    tex_address = tmuBaseAddr + (t << 2UL);\n")],
    "P10_pin_one_byte_changed": "PIN",
}
TESTS = [n for n in dir(t) if n.startswith("test_")]


def run_py(name, muts):
    applied = {}
    if muts == "PIN":
        d = SCR / "P10"
        d.mkdir(parents=True, exist_ok=True)
        (d / "h5partialrow_h9_pin.h").write_text(PIN.replace("max_s == 2)", "max_s == 2 )"), encoding="latin-1")
        t.PIN = d / "h5partialrow_h9_pin.h"
        muts = []

    def show(commit, rel):
        text = REAL_SHOW(commit, rel)
        if commit == t.FIX and text is not None:
            for path, old, new in muts:
                if path == rel:
                    assert text.count(old) == 1, (name, path, old[:60], text.count(old))
                    text = text.replace(old, new)
                    applied[(path, old)] = True
        return text
    t._show = show
    res = {}
    try:
        srcs = {"fixed": t._need(t.FIX, t.GTEXDL), "old": t._need(t.BASE, t.GTEXDL), "prh": t._need(t.FIX, t.PRH),
                "old_prh": t._need(t.BASE, t.PRH), "xtexdl": t._need(t.FIX, t.XTEXDL), "gpci": t._need(t.FIX, t.GPCI)}
        d = SCR / ("py_" + re.sub(r"[^A-Za-z0-9_]", "_", name))
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
        run, err = t.build_and_run(d, srcs["fixed"], srcs["old"], srcs["prh"], srcs["xtexdl"], srcs["gpci"], "gcc")
        for tn in TESTS:
            fn = getattr(t, tn)
            args = []
            for a in fn.__code__.co_varnames[:fn.__code__.co_argcount]:
                args.append({"sources": srcs, "harness_run": run}.get(a))
            if tn == "test_each_check_ran":
                outcomes = []
                for line in ["ok: fixed: every texel of every row patch lands, every byte written is the source's and in its row",
                             "ok: old block: exactly the ",
                             "ok: fixed: an H9 row is one packet of 2 dwords, byte masks 0, at base + row + 8*(s0/2)",
                             "ok: fixed: a full row sends the whole-level download's packets for that row"]:
                    try:
                        fn(run, line)
                        outcomes.append("pass")
                    except AssertionError:
                        outcomes.append("FAIL")
                    except BaseException as e:
                        outcomes.append(type(e).__name__)
                res[tn] = "pass" if all(o == "pass" for o in outcomes) else "FAIL(%d of 4)" % sum(o != "pass" for o in outcomes)
                continue
            try:
                fn(*args)
                res[tn] = "pass"
            except AssertionError:
                res[tn] = "FAIL"
            except BaseException as e:  # a build failure hands the tests None, etc.
                res[tn] = type(e).__name__
    finally:
        t._show = REAL_SHOW
        t.PIN = REAL_PIN
    for path, old, new in muts:
        assert (path, old) in applied, (name, "mutation never applied", path, old[:60])
    return res


if __name__ == "__main__":
    print("== native tests/native/test_h5_partialrow_32bit.c against a mutated pinned header (scratch copies)")
    for name, mut in NATIVE_MUTS.items():
        print(f"{name}: {run_native(name, mut)}")
    print("\n== tests/python/test_h5_partialrow_32bit.py against mutated fork texts (in memory)")
    for name, muts in PY_MUTS.items():
        res = run_py(name, muts)
        failed = [k for k, v in res.items() if v != "pass"]
        print(f"{name}: {len(failed)} of {len(res)} not passing: " +
              (", ".join(f"{k}={res[k]}" for k in failed) if failed else "-"))
