"""G49 part B (2026-12-24, clean-room lane): deliberate breakages of the new and touched
tests' subjects, and the test that catches each - the evidence that every new or touched
test FAILS when the thing it guards breaks.

    python3 voodoo-cleanroom/vcr-kmd/evidence/g49b_1224/mutrun.py <scratch dir> [name ...]

Copies the part of the repo these tests read into <scratch dir>/repo (never mutates the
tree it runs from; refuses a scratch dir inside it), runs the unmutated copy first (it
must pass), then applies each mutation in turn, runs the tests named for it and restores
the file. Prints CAUGHT or MISSED per mutation, with the failing tests. `mutrun.log`
beside this file is the 2026-12-24 run: 29 of 29 caught (and, after the review's y-tie rule,
the four `planner-*`/`strip_b-gives-*`/`the-y-key-*` breakages: `mutrun_ytie.log`) - 25 of part B's, and part A's four
whose lines part B changed, re-anchored (`g49a:`); part A's own runner ran its other 36 on
this tree unchanged, 36 of 36 caught (`mutrun_g49a_here.log`). The 35 driver mutants of
tests/python/test_vcr_kmd_strip_b.py (MUTANTS: the planner, strip_b(), strip_b_end(),
fast_arm(), the census, the logs) are part of that test itself and run with it. Needs cc and
i686-w64-mingw32-gcc (test_vcr_kmd_strip_probe.py builds d3dprobe).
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
        ("strip_probe", "d3d", "fifoguard", "htab", "prof", "tiledrt", "fastsetup", "census",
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
CENSUS_T = "tests/python/test_vcr_kmd_census.py"
DP2_T = "tests/python/test_vcr_kmd_dp2walk.py"
FS_T = "tests/python/test_vcr_kmd_fastsetup.py"
HTAB_T = "tests/python/test_vcr_kmd_htab.py"
PROF_T = "tests/python/test_vcr_kmd_prof.py"
ABI = ["native:test_vcr_kmd_abi", "native:test_vcr_kmd_vtxplan"]
PR = KMD + "tools/d3dprobe.c"
DD = KMD + "display/vcrdd_d3d.c"
D2 = KMD + "display/vcrdd_2d.c"
IO = KMD + "include/vcr_ioctl.h"
ST = KMD + "include/vcr_3dstrip.h"
E3 = KMD + "display/vcrdd_3d.c"

MUT = [
    # name, file, old, new, [tests]
    # d3dprobe's ilist_ab: test_vcr_kmd_strip_probe.py
    ("ytie-grid-moved-apart", PR, "    if (!ties)\n        ab_uniq_y(m);", "    ab_uniq_y(m);", [PROBE_T]),
    ("ilist-row-1-without-its-jump", PR, "        q = (s + ILIST_W) % (2 * ILIST_W);", "        q = s;",
     [PROBE_T]),
    ("ilist-fans-not-edge-to-edge", PR, "    for (i = ILIST_W - 1; i > 0; i -= 2) {",
     "    for (i = 1; i < ILIST_W; i += 2) {", [PROBE_T]),
    ("ilist-row-3-not-shuffled", PR, "        q = perm[s];", "        q = s;", [PROBE_T]),
    ("ilist-without-the-degenerate", PR,
     "        if (n == ILIST_DEGEN)\n            ilist_put(m, &n, m->li[3 * n - 3], m->li[3 * n - 3], "
     "m->li[3 * n - 2], 0);\n", "", [PROBE_T]),
    ("ilist-a-triangle-wound-the-other-way", PR, "            ilist_put(m, &n, i, w + i, i + 1, 0);",
     "            ilist_put(m, &n, w + i, i, i + 1, 0);", [PROBE_T]),
    ("ilist-centroid-on-the-degenerate", PR, "static const int ilist_cen[4] = { 2, 15, 30, 44 };",
     "static const int ilist_cen[4] = { 2, 15, 30, 6 };", [PROBE_T]),
    ("ab_crc-not-zlibs", PR, "static DWORD ab_crc(int x0)\n{\n    DWORD crc = 0xffffffffu, v;",
     "static DWORD ab_crc(int x0)\n{\n    DWORD crc = 0, v;", [PROBE_T]),
    ("ab_exact-ignores-the-crcs", PR, "    ok = whole && r.covered > 0 && ca == cb;",
     "    ok = whole && r.covered > 0;", [PROBE_T]),
    ("ilist_ab-without-the-cw-frame", PR, "{ D3DCULL_NONE, D3DCULL_CW, D3DCULL_NONE }",
     "{ D3DCULL_NONE, D3DCULL_NONE, D3DCULL_NONE }", [PROBE_T]),
    ("ilist_ab-copy-a-not-indexed", PR, "        ab_draw_a(&m, 0, 1);", "        ab_draw_a(&m, 0, 0);",
     [PROBE_T]),
    ("ilist_ab-ytie-not-judged-exactly", PR, "        if (f == 2)\n            ab_exact(t, name[f]);",
     "        if (f == 3)\n            ab_exact(t, name[f]);", [PROBE_T]),
    ("prims-alias-drops-ilist_ab", PR, '                                           "ilist_ab",\n', "",
     [PROBE_T]),
    ("ilist_ab-not-dispatched", PR,
     '    } else if (!strcmp(t, "ilist_ab")) {\n        /* explicit: indexed lists against their lists '
     '(G49 part B, bit 3) */\n        test_ilist_ab(t);\n', "", [PROBE_T]),
    # strip_b() through the source assertions (the driver mutants proper are in test_vcr_kmd_strip_b.py)
    ("a-fail-forgets-the-fan-bit", DD, "            cp->st.fan |= fan0;\n", "", [D3D_T]),
    ("a-failed-prepare-not-single", DD,
     "                vcr_strip_break(&cp->st);\n                cp->st.single = 1;\n                return i + 1;",
     "                vcr_strip_break(&cp->st);\n                return i + 1;", [D3D_T]),
    ("strip_b-reads-bit-2", DD, "    if (!(pd->d3d_fast & VCR_FS_AUTOSTRIP))\n        return 0;",
     "    if (!(pd->d3d_fast & VCR_FS_STRIP))\n        return 0;", [CENSUS_T, D3D_T]),
    ("strip_b-armed-with-bit-3-clear", DD, "    if (!(pd->d3d_fast & VCR_FS_AUTOSTRIP))\n        return 0;\n",
     "", [DP2_T, CENSUS_T]),
    ("census-part-b-culls-uncounted", DD, "    cp->culls += o->why == VCR_ST_WHY_CULL;\n", "", [CENSUS_T]),
    # the y-tie rule (2026-12-24 review): the planner keeps the setup unit's y sort - the probe's
    # y-tie plan (17 of 49, 0 reordered) and the native planner tests see a planner without it
    ("planner-strip-step-ignores-a-tie", ST, "        if (y && vcr_strip_ytie_(s, 0, n, v, y)) {",
     "        if (0) {", [PROBE_T, "native:test_vcr_kmd_strip"]),
    ("planner-fan-step-ignores-a-tie", ST, "        if (y && vcr_strip_ytie_(s, 1, n, v, y)) {",
     "        if (0) {", [PROBE_T, "native:test_vcr_kmd_strip"]),
    ("strip_b-gives-the-planner-no-y", DD,
     "vcr_strip_tri(&cp->st, id[0], id[1], id[2], cp->cull, yk, &o);",
     "vcr_strip_tri(&cp->st, id[0], id[1], id[2], cp->cull, NULL, &o);", [D3D_T]),
    ("the-y-key-without-the-bias", E3, "    x.f = ((const float *)v)[1] + d->xy_bias;",
     "    x.f = ((const float *)v)[1];", [D3D_T]),
    # the switch: vcr_ioctl.h, fast_arm()
    ("implemented-without-bit-3", IO,
     "                                 VCR_FS_NORESERVE | VCR_FS_STRIP | VCR_FS_AUTOSTRIP | VCR_FS_NOGUARD)",
     "                                 VCR_FS_NORESERVE | VCR_FS_STRIP | VCR_FS_NOGUARD)",
     ABI + [FS_T + "::test_the_bits_are_allocated_once_in_the_table"]),
    ("bit-3-reserved-again", IO, "#define VCR_FS_RESERVED         (VCR_FS_PRUNE)",
     "#define VCR_FS_RESERVED         (VCR_FS_AUTOSTRIP | VCR_FS_PRUNE)",
     ABI + [CENSUS_T, FS_T + "::test_the_bits_are_allocated_once_in_the_table"]),
    ("the-table-calls-bit-3-reserved", IO, "bit 3         VCR_FS_AUTOSTRIP - autostrip of indexed lists",
     "bit 3         VCR_FS_AUTOSTRIP, reserved - autostrip of indexed lists",
     [FS_T + "::test_the_bits_are_allocated_once_in_the_table"]),
    ("next-free-what-not-moved", IO, "next free 513 what 55", "next free 513 what 53",
     [HTAB_T, PROF_T, FS_T + "::test_the_bits_are_allocated_once_in_the_table"]),
    ("noguard-only-with-bit-2", D2,
     "    if (!(fast & (VCR_FS_STRIP | VCR_FS_AUTOSTRIP)))\n        fast &= ~VCR_FS_NOGUARD;",
     "    if (!(fast & VCR_FS_STRIP))\n        fast &= ~VCR_FS_NOGUARD;", [FS_T]),
    ("bit-3-armed-line-said-as-52", D2, "VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 54,",
     "VcrDd(VCR_LV_INFO, VCR_EV_DD_D3D, 52,", [D3D_T, FS_T]),
    # part A's four (../g49a_1224/mutrun.py) whose lines part B changed, re-anchored here, so all
    # 40 of part A's are shown caught on this tree: its runner runs the other 36 unchanged
    # (mutrun_g49a_here.log)
    ("g49a:noguard-without-bit-2", D2,
     "    if (!(fast & (VCR_FS_STRIP | VCR_FS_AUTOSTRIP)))\n        fast &= ~VCR_FS_NOGUARD;", "",
     [D3D_T, FS_T]),
    ("g49a:census-counts-a-cont-as-2", DD,
     "    cp->tris++;\n    cp->verts += o->kind == VCR_ST_START ? 3 : 1;",
     "    cp->tris++;\n    cp->verts += o->kind == VCR_ST_START ? 3 : 2;", [CENSUS_T]),
    ("g49a:next-free-what-not-moved", IO, "next free 513 what 55", "next free 513 what 51",
     [HTAB_T, PROF_T, FS_T + "::test_the_bits_are_allocated_once_in_the_table"]),
    ("g49a:implemented-without-bit-2", IO,
     "                                 VCR_FS_NORESERVE | VCR_FS_STRIP | VCR_FS_AUTOSTRIP | VCR_FS_NOGUARD)",
     "                                 VCR_FS_NORESERVE | VCR_FS_AUTOSTRIP | VCR_FS_NOGUARD)",
     ABI + [FS_T + "::test_the_bits_are_allocated_once_in_the_table"]),
]


def run(tests):
    """(rc, the failing test names, pytest's summary line)"""
    failed, rc, summary = [], 0, "-"
    py = [t for t in tests if not t.startswith("native:")]
    if py:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rfEs", "-p", "no:cacheprovider", *py],
                           cwd=ROOT, capture_output=True, text=True, timeout=1800)
        rc |= r.returncode
        failed += [ln.split(" ", 1)[1].split(" - ")[0] for ln in r.stdout.splitlines()
                   if ln.startswith("FAILED ") or ln.startswith("ERROR ")]
        lines = [ln for ln in r.stdout.splitlines() if ln.strip()]
        summary = lines[-1] if lines else "-"
        failed += [ln for ln in r.stdout.splitlines() if ln.startswith("SKIPPED ")] if not rc else []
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
    return rc, failed, summary


def main():
    only = sys.argv[2:] or None
    make_copy()
    all_tests = sorted({t for m in MUT for t in m[4]})
    rc, failed, summary = run(all_tests)
    print(f"CONTROL rc={rc} {summary} failed/skipped={failed}", flush=True)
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
            rc, failed, _ = run(tests)
        finally:
            path.write_text(text, encoding="latin-1")
        print(f"{'CAUGHT' if rc else 'MISSED'} {name}: {'; '.join(failed) if failed else '-'}", flush=True)


main()
