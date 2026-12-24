"""G49 part A (2026-12-24, clean-room lane): deliberate breakages of the new and touched
tests' subjects, and the test that catches each - the evidence that every new or touched
test FAILS when the thing it guards breaks.

    python3 voodoo-cleanroom/vcr-kmd/evidence/g49a_1224/mutrun.py <scratch dir> [name ...]

Copies the part of the repo these tests read into <scratch dir>/repo (never mutates the
tree it runs from; refuses a scratch dir inside it), runs the unmutated copy first (it
must pass), then applies each mutation in turn, runs the tests named for it and restores
the file. Prints CAUGHT or MISSED per mutation, with the failing tests. `mutrun.log`
beside this file is the 2026-12-24 run, after the review: 40 of 40 caught. The 22 driver
mutants of tests/python/test_vcr_kmd_strip_a.py (MUTANTS) are part of that test itself.
Needs cc and i686-w64-mingw32-gcc (test_vcr_kmd_strip_probe.py builds d3dprobe).
"""
import shutil
import subprocess
import sys
from pathlib import Path

HERE_REPO = Path(__file__).resolve().parents[4]
if len(sys.argv) < 2:
    sys.exit(__doc__)
SCRATCH = Path(sys.argv[1]).resolve()
if SCRATCH == HERE_REPO or HERE_REPO in SCRATCH.parents:
    sys.exit("the scratch dir must be outside the repo")
ROOT = SCRATCH / "repo"
KMD = "voodoo-cleanroom/vcr-kmd/"
OBJ = SCRATCH / "obj"

COPY = ["client", KMD + "Makefile", KMD + "README.md", KMD + "common", KMD + "compat", KMD + "display",
        KMD + "include", KMD + "miniport", KMD + "tools", KMD + "inf", KMD + "golden", KMD + "probe",
        KMD + "docs", KMD + "evidence/d3dplan_1112/designs/G49.md", "voodoo-cleanroom/README.md",
        "tests/README.md", "tests/native/munit.h", "tests/native/stubs",
        "tests/native/test_vcr_kmd_strip.c", "tests/native/test_vcr_kmd_abi.c",
        "tests/native/test_vcr_kmd_vtxplan.c", "tests/native/test_vcr_kmd_htab.c"] + \
       [f"tests/python/test_vcr_kmd_{t}.py" for t in
        ("strip_probe", "strip_a", "d3d", "fifoguard", "htab", "prof", "tiledrt", "fastsetup", "census",
         "dp2walk")] + ["tests/python/test_glidelab_trace.py", "scripts/benchmarks", "scripts/gameindex"]


def make_copy():
    if ROOT.exists():
        shutil.rmtree(ROOT)
    for rel in COPY:
        src, dst = HERE_REPO / rel, ROOT / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__"))
        else:
            shutil.copy2(src, dst)
    OBJ.mkdir(parents=True, exist_ok=True)

PROBE_T = "tests/python/test_vcr_kmd_strip_probe.py"
D3D_T = "tests/python/test_vcr_kmd_d3d.py"
RECOVER_T = "tests/python/test_vcr_kmd_strip_a.py::test_the_fake_recovery_stands_for_the_guards_true_one"

MUT = [
    # name, file, old, new, [tests], description
    ("ab_pass-allows-2-percent", KMD + "tools/d3dprobe.c", "r->one_lsb * 100 <= r->covered",
     "r->one_lsb * 50 <= r->covered", [PROBE_T]),
    ("ab_pass-ignores-coverage", KMD + "tools/d3dprobe.c",
     "return r->covered > 0 && !r->cov_mis && !r->over", "return r->covered > 0 && !r->over", [PROBE_T]),
    ("over-only-at-3-lsb", KMD + "tools/d3dprobe.c", "            else if (d > 1)\n                r->over++;",
     "            else if (d > 2)\n                r->over++;", [PROBE_T]),
    ("cull-signs-swapped", KMD + "tools/d3dprobe.c",
     "return (cull == D3DCULL_CW && area > 0) || (cull == D3DCULL_CCW && area < 0);",
     "return (cull == D3DCULL_CW && area < 0) || (cull == D3DCULL_CCW && area > 0);", [PROBE_T]),
    ("strip-odd-triangle-not-swapped", KMD + "tools/d3dprobe.c",
     "        k[0] = t + (t & 1);\n        k[1] = t + !(t & 1);", "        k[0] = t;\n        k[1] = t + 1;",
     [PROBE_T]),
    ("prims-alias-drops-clipfan", KMD + "tools/d3dprobe.c", '"clipfan", "prim_mix" };', '"prim_mix" };',
     [PROBE_T]),
    ("default-list-gains-strip_ab", KMD + "tools/d3dprobe.c", 'fogvertex,tex2mod,tex2add";',
     'fogvertex,tex2mod,tex2add,strip_ab";', [PROBE_T]),
    ("occluder-over-a-checked-centroid", KMD + "tools/d3dprobe.c", "#define AB_OCC_Y1 64 ",
     "#define AB_OCC_Y1 90 ", [PROBE_T]),
    ("a-failed-readback-judges-the-last-frame", KMD + "tools/d3dprobe.c",
     "    g_rw = g_rh = 0;\n    frame_end();", "    frame_end();", [PROBE_T]),
    ("centroids-of-an-unread-frame", KMD + "tools/d3dprobe.c", "if (read && !stages && !indexed)",
     "if (!stages && !indexed)", [PROBE_T]),
    ("y-ties-kept", KMD + "tools/d3dprobe.c",
     "                    m->v[i].y += 1.0f / 16.0f;\n                    again = 1;",
     "                    again = 0;", [PROBE_T]),
    ("tex-strip-past-the-guard", KMD + "tools/d3dprobe.c", "ab_strip_uv(m, 2.0f, 1.0f, 0.4f);",
     "ab_strip_uv(m, 3.0f, 1.0f, 0.4f);", [PROBE_T]),
    ("copy-b-not-shifted", KMD + "tools/d3dprobe.c", "    ab_draw_list(&m, stages, (float)AB_DX);\n",
     "    ab_draw_list(&m, stages, 0.0f);\n", [PROBE_T]),
    ("perf-list-is-not-the-strips-triangles", KMD + "tools/d3dprobe.c", "out[n++] = s[kk[q]];",
     "out[n++] = s[t + q];", [PROBE_T]),
    ("prim-tex-3-accepted", KMD + "tools/d3dprobe.c", "g_fill_tex < 0 || g_fill_tex > 2))) {",
     "g_fill_tex < 0))) {", [PROBE_T]),
    ("runner-drops-prim", KMD + "tools/d3dprobe_run.py",
     "args += f\" --prim {a.prim} --tex {getattr(a, 'tex', 1)}\"", "args += \"\"", [PROBE_T]),
    ("runner-refuses-prim-tex", KMD + "tools/d3dprobe_run.py",
     'if getattr(a, "tex", 1) != 1 and scene is None and prim is None:',
     'if getattr(a, "tex", 1) != 1 and scene is None:', [PROBE_T]),
    ("prim-result-not-said-before-the-release", KMD + "tools/d3dprobe.c",
     "         * and again once the device is gone, with the FIFO's \"after\" */\n"
     "        if (!rc)\n            say(\"RESULT %s%s}\", g_json, cmdfifo_json_held());\n",
     "         * and again once the device is gone, with the FIFO's \"after\" */\n",
     ["tests/python/test_vcr_kmd_fifoguard.py::test_every_d3dprobe_result_after_the_first_read_carries_the_fifo"]),
    ("lab_run-reads-prim-as-a-switch", KMD + "tools/lab_run.py",
     '              "--prim",                                        # d3dprobe perf (G49, 2026-12-24)\n', "",
     ["tests/python/test_glidelab_trace.py::test_lab_run_knows_every_option_of_every_lab_that_takes_a_value"]),
    # the driver: test_vcr_kmd_d3d.py's G49 7.2 tests
    ("strip_a-ignores-bit-2", KMD + "display/vcrdd_d3d.c",
     "    if (!(pd->d3d_fast & VCR_FS_STRIP))\n        return 0;\n", "", [D3D_T]),
    ("noguard-without-bit-2", KMD + "display/vcrdd_2d.c",
     "    if (!(fast & VCR_FS_STRIP))\n        fast &= ~VCR_FS_NOGUARD;", "", [D3D_T]),
    ("default-includes-bit-2", KMD + "include/vcr_ioctl.h",
     "#define VCR_FS_DEFAULT          (VCR_FS_PACKED | VCR_FS_W1SHARE)",
     "#define VCR_FS_DEFAULT          (VCR_FS_PACKED | VCR_FS_W1SHARE | VCR_FS_STRIP)", [D3D_T]),
    ("next-writes-before-the-guard", KMD + "display/vcrdd_3d.c",
     "    if (st_big(pd, w, n))\n        return VCR3D_ST_RESTART;\n    if (!emit(pd, w, n))\n"
     "        return VCR3D_ST_FAIL;",
     "    if (!emit(pd, w, n))\n        return VCR3D_ST_FAIL;\n    if (st_big(pd, w, n))\n"
     "        return VCR3D_ST_RESTART;", [D3D_T]),
    ("start-writes-the-mode-on-every-vertex", KMD + "display/vcrdd_3d.c",
     "n = st_vertex(d, b, V3D_SDRAWTRICMD, VCR3D_NO_MODE, w);", "n = st_vertex(d, b, V3D_SDRAWTRICMD, smode, w);",
     [D3D_T]),
    ("imm-case-loses-strip_a_end", KMD + "display/vcrdd_d3d.c",
     "            strip_a_end(w, &cp);\n            cs_a_end(c, &cp, VCR_CS_IMM);",
     "            cs_a_end(c, &cp, VCR_CS_IMM);", [D3D_T]),
    ("fan-bit-never-put-back", KMD + "display/vcrdd_d3d.c",
     "    if (!VcrDd3dSetupMode(pd, cp->mode))\n        w->prepared = 0;\n", "", [D3D_T]),
    ("fan-smode-without-sm_fan", KMD + "display/vcrdd_d3d.c", "o.fan ? cp->mode | SM_FAN : cp->mode;",
     "o.fan ? cp->mode : cp->mode;", [D3D_T]),
    ("a-log-line-per-primitive", KMD + "display/vcrdd_d3d.c", "    payload(w, sent);\n    c->st_live_prims",
     "    payload(w, sent);\n    VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 51, 0, 0, 0, \"x\");\n    c->st_live_prims",
     [D3D_T]),
    ("flat-shading-continued", KMD + "display/vcrdd_d3d.c",
     "return c->rs[D3DRENDERSTATE_SHADEMODE] != D3DSHADE_FLAT && fill != D3DFILL_POINT &&",
     "return fill != D3DFILL_POINT &&", [D3D_T]),
    ("strip_a-takes-refused-primitives", KMD + "display/vcrdd_d3d.c", "cp->part != VCR_CS_A || !n",
     "cp->part == VCR_CS_B || !n", [D3D_T]),
    ("old-strip-loop-winding-changed", KMD + "display/vcrdd_d3d.c",
     "                    tri(w, s + i + 1, s + i, s + i + 2);    /* keep the winding */",
     "                    tri(w, s + i, s + i + 1, s + i + 2);    /* keep the winding */", [D3D_T]),
    # the touched existing tests
    ("unarmed-skips-the-old-loop", KMD + "display/vcrdd_d3d.c",
     "    if (!(pd->d3d_fast & VCR_FS_STRIP))\n        return 0;\n",
     "    if (!(pd->d3d_fast & VCR_FS_STRIP))\n        return n;\n",
     ["tests/python/test_vcr_kmd_dp2walk.py", "tests/python/test_vcr_kmd_census.py"]),
    ("census-counts-a-cont-as-2", KMD + "display/vcrdd_d3d.c",
     "cp->verts += o->kind == VCR_ST_START ? 3 : 1;", "cp->verts += o->kind == VCR_ST_START ? 3 : 2;",
     ["tests/python/test_vcr_kmd_census.py"]),
    ("next-free-what-not-moved", KMD + "include/vcr_ioctl.h", "next free 513 what 53", "next free 513 what 51",
     ["tests/python/test_vcr_kmd_htab.py::test_the_new_codes_are_registered_and_used_once",
      "tests/python/test_vcr_kmd_prof.py", "tests/python/test_vcr_kmd_tiledrt.py"]),
    ("implemented-without-bit-2", KMD + "include/vcr_ioctl.h",
     "                                 VCR_FS_NORESERVE | VCR_FS_STRIP | VCR_FS_NOGUARD)",
     "                                 VCR_FS_NORESERVE | VCR_FS_NOGUARD)",
     ["native:test_vcr_kmd_abi", "native:test_vcr_kmd_vtxplan", "tests/python/test_vcr_kmd_fastsetup.py::test_the_bits_are_allocated_once_in_the_table"]),
    # the planner's guard: tests/native/test_vcr_kmd_strip.c
    ("guard-at-or-above-256", KMD + "include/vcr_3dstrip.h", "return (bits & 0x7fffffffu) > VCR_ST_GUARD_BITS;",
     "return (bits & 0x7fffffffu) >= VCR_ST_GUARD_BITS;", ["native:test_vcr_kmd_strip"]),
    ("guard-without-the-sign-mask", KMD + "include/vcr_3dstrip.h",
     "return (bits & 0x7fffffffu) > VCR_ST_GUARD_BITS;", "return bits > VCR_ST_GUARD_BITS;",
     ["native:test_vcr_kmd_strip"]),
    ("guard-signed-compare", KMD + "include/vcr_3dstrip.h",
     "return (bits & 0x7fffffffu) > VCR_ST_GUARD_BITS;", "return (int)bits > (int)VCR_ST_GUARD_BITS;",
     ["native:test_vcr_kmd_strip"]),
    # the review (2026-12-24): proof 3's fake recovery stands for the guard's true one -
    # a recovered stall keeps the engine on, and the reset moves g_vcr_eng_resets
    ("recovery-gives-the-engine-up", KMD + "display/vcrdd_2d.c",
     "              VCR_FG_MAX_RECOVERIES);\n        return;\n    }\n",
     "              VCR_FG_MAX_RECOVERIES);\n    }\n", [RECOVER_T]),
    ("engine-reset-not-counted", KMD + "display/vcrdd_2d.c",
     "    pd->cr.full = pd->g2d_fifo_full;\n    g_vcr_eng_resets++;\n}\n",
     "    pd->cr.full = pd->g2d_fifo_full;\n}\n", [RECOVER_T]),
]


def run(tests):
    """(rc, the failing test names)"""
    failed, rc = [], 0
    py = [t for t in tests if not t.startswith("native:")]
    if py:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *py],
                           cwd=ROOT, capture_output=True, text=True, timeout=1800)
        rc |= r.returncode
        failed += [ln.split(" ", 1)[1].split(" - ")[0] for ln in r.stdout.splitlines()
                   if ln.startswith("FAILED ") or ln.startswith("ERROR ")]
    for t in tests:
        if not t.startswith("native:"):
            continue
        name = t.split(":", 1)[1]
        nat = ROOT / "tests" / "native"
        b = subprocess.run(["cc", "-std=c11", "-O0", "-g", "-Wall", f"-I{nat}", f"-I{nat}/stubs",
                            str(nat / f"{name}.c"), "-lm", "-o", str(OBJ / name)],
                           capture_output=True, text=True)
        if b.returncode:
            rc |= 1
            failed.append(f"{name} (does not build)")
            continue
        r = subprocess.run([str(OBJ / name)], capture_output=True, text=True, timeout=600)
        if r.returncode:
            rc |= 1
            last = [ln for ln in r.stdout.splitlines() if "FAIL" in ln or "tests passed" in ln]
            failed.append(f"{name}: {last[-1].strip() if last else 'rc ' + str(r.returncode)}")
    return rc, failed


def main():
    only = sys.argv[2:] or None
    make_copy()
    all_tests = sorted({t for m in MUT for t in m[4]})
    rc, failed = run(all_tests)
    print(f"CONTROL rc={rc} failed={failed}", flush=True)
    if rc:
        sys.exit("the unmutated copy does not pass - fix the copy first")
    for name, rel, old, new, tests in MUT:
        if only and name not in only:
            continue
        path = ROOT / rel
        text = path.read_text(encoding="latin-1")
        assert text.count(old) == 1, f"{name}: anchor found {text.count(old)} times in {rel}"
        path.write_text(text.replace(old, new), encoding="latin-1")
        try:
            rc, failed = run(tests)
        finally:
            path.write_text(text, encoding="latin-1")
        print(f"{'CAUGHT' if rc else 'MISSED'} {name}: {'; '.join(failed) if failed else '-'}", flush=True)


main()
