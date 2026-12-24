"""ICD 0.1.106 plain / LTO / PGO builds - the host toolchain (clean-room lane, 2026-12-23).

voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo/: pgo_build.sh builds 0.1.106 (retro3dfx-gl
88d45a2) as plain, LTO, PGO-instrumented and PGO-use DLLs and gates each one with pgocheck.py
against 8b5f1da7; d3wine.sh and streamcmp.py run and compare DOOM 3 demo1 under Wine.

What is pinned here, each one a check that must be able to FAIL:
- pgocheck.py passes the 0.1.106 DLL itself as "plain", and refuses mutants of it: another
  GL_VERSION tag, a renamed export, a DLL that no longer imports something the reference uses;
- the dead-import rule: an LTO link drops msvcrt!exp, which 8b5f1da7 imports and never uses
  (no byte of the file is its IAT slot's address); a missing import whose slot IS referenced fails;
- pgo_build.sh refuses to run from any other folder and its --check exits non-zero on a failure;
- streamcmp.py never calls two streams identical when nothing was compared, or when one frame's
  hash differs;
- every DLL listed in MD5SUMS is the file named there and passes --check for its variant;
- pgo_cc.sh drops the profile flags for the PGO_NOPROF files only and records each one; PGO_NOPROF and
  PGO_HOTALL are refused outside use mode, and PGO_HOTALL takes only 0 or 1;
- streamcmp.py --set: a difference the plain base runs also show is explained (exit 0), a new colour
  difference is "colour only" (exit 2), a geometry difference or an early-frame difference fails (exit 1).
- run_step.sh, the .124 queue step (train the instrumented build T, build B = PGO_HOTALL=1 use <the box's
  profile> pgo124h, gate B against plain 0.1.106 A): its code writes no registry value, arms no AA and runs
  every round at cfg 5 with --stop-on-cell-failure; B's name is one v56k_bench can read; and, run with
  python3 replaced by a recorder (no box is reached), every phase in order, every arm on its cells, the
  profile off the box and the ICD put back BEFORE the build, and on every exit - a cell whose counts did
  not arrive, a failed fetch, a failed or unproven build, a C:\\pgo that is not ours, a signal mid-training,
  C:\\pgo still there at the end - the ICD put back, C:\\pgo rescued and read back absent once T may have
  reached the box, and the hold released last;
- the step's judges: pgobox.py's selftest, pgosum.py on synthetic sets (good -> RESULT VALID; fourteen
  planted faults -> 8 problem lines and 8 answer notes, RESULT INVALID; answers -> 7 answer notes, one
  CONFIRMED and one unconfirmed gain, RESULT VALID) and on a real ring, the plan files and icdpick.py's
  step list;
- the review's fixes (2026-12-23): B is FASTER only beyond K_CONFIRM x A's spread with every B run above
  every A run (K_CONFIRM is the closed form for a 5 % false confirm in the worst case, and checks/kconfirm.py
  prints its committed Monte Carlo table again, digit for digit); pgocheck.py's athlon-xp-isa check (its
  classifier, and an lzcnt mutant of the reference fails it); pgo_build.sh stops on a function with no
  profile record (a real build from a fixture with one .gcda cut to its header); the gate's first piece
  reboots; the ICD goes back before C:\\pgo is removed; the profile must read 145 .gcda and 5184 function
  records before B is built; the answer says "frames not compared in this step" for a title with no frame
  check and calls a gain in-sample;
- pgo_build.sh ready, and its refusals of a reserved or unreadable name (and the NOTE for a hyphen);
- the dump hook's own strings (fxpgo.c on the fork branch) are in the gen DLLs and in no other;
- the step's dry run end to end: DRY RUN OK, B built from the fixture profile, nothing left behind. The
  step ran on .124 on 2026-12-23 and its outputs are in the folder, which the step refuses, so the dry
  run runs on a scratch checkout of the folder without them (run_step.sh's own list of them).
The DLLs are untracked (*.dll is git-ignored there), so a test that needs one SKIPS, loudly, where
it is absent. Host only: no Wine, no Docker, no box.
"""
import glob
import hashlib
import importlib.util
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
EVID = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo"
REF = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106/opengl32_retail_v0.1.106_8b5f1da7.dll"
REF_MD5 = "8b5f1da7c7a72098219d5c37441ffd48"
CHECKER = EVID / "pgocheck.py"
BUILD = EVID / "pgo_build.sh"
STREAMCMP = EVID / "streamcmp.py"
OBJDUMP = shutil.which("i686-w64-mingw32-objdump")


def need_ref():
    if OBJDUMP is None:
        pytest.skip("SKIPPED: no i686-w64-mingw32-objdump on this host - the DLL checks were NOT run")
    if not REF.is_file() or hashlib.md5(REF.read_bytes()).hexdigest() != REF_MD5:
        pytest.skip("SKIPPED: the 0.1.106 DLL 8b5f1da7 is not in perf_1223/icd0106 (untracked) - "
                    "the DLL checks were NOT run")


def check(dll, variant):
    return subprocess.run([sys.executable, "-B", str(CHECKER), str(dll), variant, "--ref", str(REF)],
                          capture_output=True, text=True, timeout=300)


def line(out, name):
    return next((ln for ln in out.splitlines() if re.match(r"(PASS|FAIL) %s\b" % re.escape(name), ln)), "")


def _load(name, path):
    """one of the step's tools as a module, for its pure functions - no __pycache__ in the evidence folder"""
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = old
    return mod


def test_the_reference_passes_as_plain():
    need_ref()
    r = check(REF, "plain")
    assert r.returncode == 0, r.stdout + r.stderr
    for name in ("byte-identical", "gl_version-tag", "exports", "imports", "no-sse2", "athlon-xp-isa",
                 "pe-fields"):
        assert line(r.stdout, name).startswith("PASS"), r.stdout
    assert "mnemonics the reference does not use (for the record): none" in line(r.stdout, "athlon-xp-isa")
    assert "966 named" in line(r.stdout, "exports") and "0 SSE2" in line(r.stdout, "no-sse2")


def test_the_reference_fails_as_any_other_variant():
    """the tag is per variant: 0.1.106's own DLL is not an LTO build"""
    need_ref()
    r = check(REF, "lto")
    assert r.returncode != 0
    assert line(r.stdout, "gl_version-tag").startswith("FAIL")


def mutant(tmp_path, old, new, name):
    data = REF.read_bytes()
    assert data.count(old) == 1, old
    p = tmp_path / name
    p.write_bytes(data.replace(old, new, 1))
    return p


def patched_at(tmp_path, offset, old, new, name):
    data = bytearray(REF.read_bytes())
    assert bytes(data[offset:offset + len(old)]) == old, (offset, old)
    data[offset:offset + len(new)] = new
    p = tmp_path / name
    p.write_bytes(bytes(data))
    return p


def pe():
    pefile = pytest.importorskip("pefile", reason="SKIPPED: no pefile - the mutants were NOT built")
    return pefile.PE(str(REF))


def test_a_changed_tag_fails(tmp_path):
    need_ref()
    p = mutant(tmp_path, b"[voodoo-cleanroom 0.1.106]", b"[voodoo-cleanroom 0.1.107]", "tag.dll")
    r = check(p, "plain")
    assert r.returncode != 0 and line(r.stdout, "gl_version-tag").startswith("FAIL")


def test_a_renamed_export_fails(tmp_path):
    """the export NAME TABLE entry itself (found through pefile, not a string search: the same
    name may also sit in .rdata)"""
    need_ref()
    e = next(x for x in pe().DIRECTORY_ENTRY_EXPORT.symbols if x.name == b"wglSwapLayerBuffers")
    p = patched_at(tmp_path, e.name_offset, b"wglSwapLayerBuffers", b"wglSwapLayerBufferz", "export.dll")
    r = check(p, "lto")
    assert r.returncode != 0 and line(r.stdout, "exports").startswith("FAIL"), r.stdout


def test_a_missing_import_that_the_reference_uses_fails(tmp_path):
    """msvcrt!malloc's hint/name entry renamed to calloc (also imported): the import set LOSES a
    used import and gains none, so only the dead-import rule could let it through - and must not"""
    need_ref()
    msv = next(d for d in pe().DIRECTORY_ENTRY_IMPORT if d.dll.lower() == b"msvcrt.dll")
    imp = next(i for i in msv.imports if i.name == b"malloc")
    p = patched_at(tmp_path, imp.name_offset, b"malloc", b"calloc", "import.dll")
    r = check(p, "lto")
    assert r.returncode != 0
    ln = line(r.stdout, "imports")
    assert ln.startswith("FAIL") and "MISSING (used by the reference)" in ln and "malloc" in ln, r.stdout


def test_an_instruction_the_athlon_xp_lacks_fails(tmp_path):
    """the review (2026-12-23): no-sse2 knows SSE2 only. The reference's eight tzcnt (F3 0F BC, REP BSF: the
    K7 runs it as BSF - allowed) turned into lzcnt (F3 0F BD: BSR there, 31 minus the answer) must fail"""
    need_ref()
    data = REF.read_bytes()
    assert data.count(b"\xf3\x0f\xbc") == 8                      # mingw-w64's gdtoa, every one in code
    p = tmp_path / "lzcnt.dll"
    p.write_bytes(data.replace(b"\xf3\x0f\xbc", b"\xf3\x0f\xbd"))
    r = check(p, "plain")
    ln = line(r.stdout, "athlon-xp-isa")
    assert r.returncode != 0 and ln.startswith("FAIL") and "8 instruction(s) of an extension past SSE2" in ln, r.stdout
    assert "___trailz_D2A lzcnt" in ln and "(POPCNT/LZCNT)" in ln, ln


def test_the_athlon_xp_isa_classifier_flags_what_the_k7_lacks():
    """pgocheck.beyond_athlon_xp on objdump's AT&T spelling: the K7's own SSE1, x87, CMOV/FCMOV, MMX and
    3DNow! pass, tzcnt passes (REP BSF), everything newer is named by its extension"""
    pc = _load("pgocheck_isa", CHECKER)
    f = pc.beyond_athlon_xp
    for mn, ops in (("tzcnt", "%eax,%edx"), ("cmpneqps", "%xmm1,%xmm0"), ("rsqrtps", "%xmm0,%xmm1"),
                    ("cmpnltss", "%xmm2,%xmm0"), ("fcmovnb", "%st(1),%st"), ("cmpxchg8b", "(%esi)"),
                    ("pavgusb", "%mm1,%mm0"), ("prefetchw", "(%eax)"), ("movaps", "%xmm0,%xmm1"),
                    ("verr", "%ax"), ("bsf", "%eax,%edx"), ("fstcw", "(%esp)")):
        assert f(mn, ops) is None, (mn, f(mn, ops))
    for mn, ops, ext in (("lzcnt", "%eax,%edx", "POPCNT/LZCNT"), ("popcntl", "%eax,%edx", "POPCNT/LZCNT"),
                         ("pshufb", "%xmm1,%xmm0", "SSSE3"), ("fisttpl", "(%esp)", "SSE3"),
                         ("pmovzxbw", "%xmm0,%xmm1", "SSE4.1"), ("roundss", "$0x1,%xmm0,%xmm1", "SSE4.1"),
                         ("crc32l", "%eax,%ecx", "SSE4.2"), ("vaddps", "%xmm1,%xmm2,%xmm3", "AVX (VEX/EVEX)"),
                         ("movaps", "%ymm0,%ymm1", "AVX (a %ymm/%zmm/%k register)"), ("movbe", "(%eax),%ecx", "MOVBE"),
                         ("aesenc", "%xmm1,%xmm0", "AES-NI"), ("andn", "%eax,%ebx,%ecx", "BMI1/BMI2/ADX"),
                         ("rdrand", "%eax", "RDRAND/RDSEED/RDTSCP/RDPID"), ("endbr32", "", "XSAVE/TSX/CET/MPX"),
                         ("mfence", "", "SSE2 fences and cache flushes"), ("prefetchwt1", "(%eax)", "PREFETCHWT1")):
        assert f(mn, ops) == ext, (mn, f(mn, ops))


def test_msvcrt_exp_is_a_dead_import_of_the_reference():
    """the evidence behind the one difference the LTO build is allowed: 8b5f1da7 imports msvcrt!exp
    and no byte sequence in the file is that IAT slot's address; a used import's slot (malloc) is there"""
    need_ref()
    slots = _load("pgocheck_iat", CHECKER).iat_slots(REF)
    data = REF.read_bytes()
    exp, mal = slots[("msvcrt.dll", "exp")], slots[("msvcrt.dll", "malloc")]
    assert data.find(exp.to_bytes(4, "little")) < 0, "msvcrt!exp's slot is referenced"
    assert data.find(mal.to_bytes(4, "little")) >= 0, "the slot scan finds no used import"


def test_the_build_script_refuses_another_folder(tmp_path):
    p = tmp_path / "pgo_build.sh"
    shutil.copy(BUILD, p)
    r = subprocess.run(["bash", str(p), "plain"], capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and "refused" in r.stderr, r.stdout + r.stderr


def test_the_build_script_check_mode(tmp_path):
    need_ref()
    ok = subprocess.run(["bash", str(BUILD), "--check", str(REF), "plain"],
                        capture_output=True, text=True, timeout=300)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    bad = subprocess.run(["bash", str(BUILD), "--check", str(REF), "gen"],
                         capture_output=True, text=True, timeout=300)
    assert bad.returncode != 0 and "PGO_BUILD FAILED" in bad.stderr


def frames_file(d, rows):
    d.mkdir()
    (d / "frames.txt").write_text("".join(
        "F %d v 84 c 2 d 2 t 0 tb 0 tp 0 tu 0 %016x %016x %016x\n" % (i + 1, a, b, c)
        for i, (a, b, c) in enumerate(rows)))
    return d


def streamcmp(a, b):
    return subprocess.run([sys.executable, "-B", str(STREAMCMP), str(a), str(b)],
                          capture_output=True, text=True, timeout=60)


def test_streamcmp_identical_and_different(tmp_path):
    rows = [(i, 2 * i, 3 * i) for i in range(1, 50)]
    a = frames_file(tmp_path / "a", rows)
    b = frames_file(tmp_path / "b", rows)
    r = streamcmp(a, b)
    assert r.returncode == 0 and "IDENTICAL" in r.stdout and '"frames_a": 49' in r.stdout
    rows2 = list(rows)
    rows2[20] = (rows[20][0], rows[20][1] + 1, rows[20][2])
    c = frames_file(tmp_path / "c", rows2)
    r = streamcmp(a, c)
    assert r.returncode != 0 and "DIFFERENT" in r.stdout and '"state": 1' in r.stdout


def test_streamcmp_never_calls_an_empty_comparison_identical(tmp_path):
    a = frames_file(tmp_path / "a", [(1, 2, 3)])
    e = tmp_path / "e"
    e.mkdir()
    (e / "frames.txt").write_text("not a frame line\n")
    r = streamcmp(a, e)
    assert r.returncode != 0 and "NO FRAMES" in r.stdout


def test_every_listed_dll_is_what_md5sums_says_and_passes_its_check():
    need_ref()
    sums = EVID / "MD5SUMS"
    if not sums.is_file():
        pytest.skip("SKIPPED: no MD5SUMS in icd0106pgo - no build has been made here")
    rows = [ln.split() for ln in sums.read_text().splitlines() if ln.strip()]
    present = [(m, n) for m, n in rows if (EVID / n).is_file()]
    if not present:
        pytest.skip("SKIPPED: none of the DLLs in MD5SUMS is on this host (untracked) - NOT checked")
    for m, n in present:
        assert hashlib.md5((EVID / n).read_bytes()).hexdigest() == m, n
        v = re.match(r"opengl32_retail_v0\.1\.106-(.+)_[0-9a-f]{8}\.dll$", n).group(1)
        r = check(EVID / n, v)
        assert r.returncode == 0, n + "\n" + r.stdout


def test_the_hook_files_are_only_in_their_own_builds():
    """fxpgo.c and fxaudit.c are empty without their macro, and the clone's branch adds nothing else"""
    clone = ROOT / "voodoo-cleanroom/build/cand-pgo/build/retro3dfx-gl"
    if not (clone / ".git").is_dir():
        pytest.skip("SKIPPED: no cand-pgo clone on this host - the fork branch was NOT checked")
    diff = subprocess.run(["git", "-C", str(clone), "diff", "--name-only", "88d45a2", "retro3dfx-0106-pgo"],
                          capture_output=True, text=True, check=True).stdout.split()
    assert sorted(diff) == ["src/mesa/drivers/glide/fxaudit.c", "src/mesa/drivers/glide/fxpgo.c"]
    for f, macro in (("fxpgo.c", "RETROGL_PGO_GEN"), ("fxaudit.c", "RETROGL_THREAD_AUDIT")):
        src = subprocess.run(["git", "-C", str(clone), "show", "retro3dfx-0106-pgo:src/mesa/drivers/glide/" + f],
                             capture_output=True, text=True, check=True).stdout
        code = [ln for ln in src.splitlines() if ln.strip() and not ln.lstrip().startswith(("*", "/*", "//"))]
        assert code[0].strip() == "#ifdef " + macro, (f, code[0])
        assert code[-1].strip().startswith("#endif"), (f, code[-1])


# ---- pgo_cc.sh / PGO_NOPROF: the per-file profile exclusion (the texgen fix) -----------------------

PGO_CC = EVID / "pgo_cc.sh"


def test_pgo_cc_drops_the_profile_only_for_the_named_files(tmp_path):
    fake = tmp_path / "i686-w64-mingw32-gcc"
    seen = tmp_path / "argv.txt"
    fake.write_text('#!/bin/bash\nprintf "%s\\n" "$*" >> "' + str(seen) + '"\n')
    fake.chmod(0o755)
    env = dict(os.environ, PATH=str(tmp_path) + os.pathsep + os.environ["PATH"],
               PGO_NOPROF="tnl/t_vb_texgen.c", PGO_CC_LOG=str(tmp_path / "noprof.log"))
    prof = ["-flto", "-fprofile-use=/p", "-fprofile-prefix-path=/s", "-fprofile-partial-training",
            "-fprofile-correction"]
    for src in ("tnl/t_vb_texgen.c", "tnl/t_vb_texmat.c"):
        r = subprocess.run(["bash", str(PGO_CC)] + prof + ["-O2", "-c", src], env=env,
                           capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
    r = subprocess.run(["bash", str(PGO_CC)] + prof + ["-o", "x.dll", "a.o"], env=env,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    got = seen.read_text().splitlines()
    assert got[0] == "-flto -fprofile-prefix-path=/s -O2 -c tnl/t_vb_texgen.c"
    assert got[1] == " ".join(prof + ["-O2", "-c", "tnl/t_vb_texmat.c"])
    assert got[2] == " ".join(prof + ["-o", "x.dll", "a.o"])
    assert (tmp_path / "noprof.log").read_text() == "noprof tnl/t_vb_texgen.c\n"
    # a named file with nowhere to record it is an error, never a silent strip
    env.pop("PGO_CC_LOG")
    r = subprocess.run(["bash", str(PGO_CC)] + prof + ["-c", "tnl/t_vb_texgen.c"], env=env,
                       capture_output=True, text=True, timeout=60)
    assert r.returncode != 0


def test_noprof_is_refused_outside_use_mode():
    r = subprocess.run(["bash", str(BUILD), "lto"], env=dict(os.environ, PGO_NOPROF="tnl/t_vb_texgen.c"),
                       capture_output=True, text=True, timeout=60)
    assert r.returncode != 0 and "use mode only" in r.stderr, r.stdout + r.stderr


def test_hotall_takes_only_0_or_1_and_only_in_use_mode():
    for env, mode, want in (({"PGO_HOTALL": "1"}, ["gen"], "use mode only"),
                            ({"PGO_HOTALL": "yes"}, ["use", "/nonexistent", "x"], "0 or 1")):
        r = subprocess.run(["bash", str(BUILD)] + mode, env=dict(os.environ, **env),
                           capture_output=True, text=True, timeout=60)
        assert r.returncode != 0 and want in r.stderr and "PGO_BUILD FAILED" in r.stderr, r.stdout + r.stderr


# ---- streamcmp.py --set: run-to-run variance is explained, a build's difference is not ----------------

def set_run(d, frame1=1, words=("43800000", "43000000"), colour="ff102030", state="0,ff9f9582", ids=False):
    """a two-frame run: frames.txt, and frame 2's one draw call in vdump.txt (3 vertices)"""
    frames_file(d, [(frame1, 2, 3), (4, 5, 6)])
    verts = "".join("1:%s,%s 30:%s\n" % (words[0], words[1], colour) if i == 0 else
                    "1:44000000,44100000 30:ff000000\n" for i in range(3))
    (d / "vdump.txt").write_text("C 2 100 1 4 3\nS 7/0:%s 9/0:1\n%s" % (state, verts))
    if ids:
        (d / "rec").mkdir()
        (d / "rec" / "glide3rec_ids.txt").write_text("7 grConstantColorValueExt\n9 grDepthMask\n")
    return d


def setcmp(tmp_path, cand):
    b1 = set_run(tmp_path / "b1", ids=True)
    b2 = set_run(tmp_path / "b2", colour="ff142434")        # the base's own variance: one colour word
    return subprocess.run([sys.executable, "-B", str(STREAMCMP), "--set", "--base", str(b1), str(b2),
                           "--cand", str(cand), "--frame", "2"], capture_output=True, text=True, timeout=60)


def test_streamcmp_set_a_difference_the_base_runs_also_show_is_explained(tmp_path):
    r = setcmp(tmp_path, set_run(tmp_path / "c", colour="ff183830"))
    assert r.returncode == 0 and "NO UNEXPLAINED DIFFERENCE" in r.stdout, r.stdout


def test_streamcmp_set_a_new_colour_difference_is_colour_only_and_exit_2(tmp_path):
    r = setcmp(tmp_path, set_run(tmp_path / "c", state="0,ffa39a82"))
    assert r.returncode == 2 and "COLOUR ONLY" in r.stdout, r.stdout
    assert '"state_unexplained_colour_max_channel_delta": 5' in r.stdout


def test_streamcmp_set_a_geometry_difference_fails(tmp_path):
    r = setcmp(tmp_path, set_run(tmp_path / "c", words=("43800001", "43000000")))
    assert r.returncode == 1 and "UNEXPLAINED at frame 2: 1 geometry words" in r.stdout, r.stdout


def test_streamcmp_set_an_early_frame_difference_fails(tmp_path):
    r = setcmp(tmp_path, set_run(tmp_path / "c", frame1=99))
    assert r.returncode == 1, r.stdout
    assert '"frames_before_2_differing": 1' in r.stdout


# ==== the .124 step: run_step.sh ==========================================================================

STEP = EVID / "run_step.sh"
SREL = "voodoo-cleanroom/vcr-kmd/evidence/perf_1223/icd0106pgo"
EVREL = "voodoo-cleanroom/vcr-kmd/evidence"
ROUNDS = ("train", "cs_a1", "cs_b", "cs_a2", "main_a1", "main_b", "main_a2",
          "tse_a1", "d3_a1", "tse_b", "d3_b", "tse_a2", "d3_a2")
T_DLL = "opengl32_retail_v0.1.106-gen_fe275ffe.dll"
T_MD5 = "fe275ffec899acf94ba2d3cea9b49e75"
A_DLL = "opengl32_retail_v0.1.106-plain_8b5f1da7.dll"
B_RE = r"opengl32_retail_v0\.1\.106-pgo124h_[0-9a-f]{8}\.dll"
# md5-checked by the step before anything else: the real files, linked into the test tree
STEP_LINKS = {f"{SREL}/{T_DLL}": "fe275ffe", f"{SREL}/{A_DLL}": "8b5f1da7",
              f"{EVREL}/perf_1219/icd0100/opengl32_retail_v0.1.100.dll": "aa5b20e2",
              f"{EVREL}/perf_1221/icd0104/opengl32_retail_v0.1.104.dll": "c8a1f86d"}
# only checked to exist: empty stand-ins (python3 is the recorder below)
STEP_STANDINS = (
    f"{EVREL}/perf_1219/trilin/trishot.py", f"{EVREL}/perf_1221/icd0105_xstrips/xshot.py",
    f"{EVREL}/perf_1220/trilist/framecmp.py", f"{EVREL}/perf_1220/ubcolor/gate/icdlog.py",
    f"{EVREL}/perf_1220/trilist/gate/box_state.py", f"{EVREL}/perf_1219/lsplit/restore_icd.py",
    f"{EVREL}/perf_1221/icd0105/gatebox.py", f"{EVREL}/perf_1221/glide094i/local_glides.py",
    f"{SREL}/checks/guard.py", f"{SREL}/pgobox.py", f"{SREL}/pgosum.py", f"{SREL}/pagereads.py",
    f"{SREL}/games_gone.py", f"{SREL}/profstat.py", f"{SREL}/pgo_cc.sh", f"{SREL}/pgocheck.py",
    f"{SREL}/mkscratch.sh", f"{SREL}/checks/icdpick.py", f"{SREL}/checks/mksyn.py", f"{SREL}/checks/mkcells.py",
    f"{SREL}/checks/benchfeat.py", f"{SREL}/fixture_profile/host-train.tar.xz",
    "scripts/benchmarks/v56k_aa_round.py", "scripts/benchmarks/v56k_bench.py", "scripts/fleet/deployhold.py")
# read by the step itself (mapfile): real copies
STEP_COPIES = tuple(f"{SREL}/pieces_{r}.txt" for r in ROUNDS) + tuple(f"{SREL}/cells_{r}.json" for r in ROUNDS)


def _code(text):
    """run_step.sh without its comment lines, continuation lines joined: what it runs and prints"""
    lines = [ln for ln in text.splitlines() if not ln.lstrip().startswith("#")]
    return "\n".join(lines).replace("\\\n", " ")


def test_the_step_writes_no_registry_value_arms_no_aa_and_runs_every_round_at_cfg_5():
    text = STEP.read_text()
    code = _code(text)
    for word in ("REGWRITE", "REGDELETE", "reg add", "reg delete", "regedit", "SliAA", "Diag", "UPLOAD",
                 "REBOOT", "safe-reboot", "FSAA", "EXECW", "FILECOPY", "glide3x.dll --"):
        assert word not in code, f"run_step.sh's code names {word!r}"
    assert not re.search(r"\bEXEC\b", code), "run_step.sh sends an agent EXEC"
    assert set(re.findall(r"--cfg\s+(\S+)", text)) == {"5"}, "a --cfg other than 5"
    runs = [ln for ln in code.splitlines() if re.search(r"v56k_aa_round\.py --host", ln)]
    assert len(runs) == 2, runs                                      # the dry plan and the real run
    for ln in runs:
        for flag in ("--cfg 5", "--stop-on-cell-failure", "--no-shots", "--cells-file $E/cells_$name.json"):
            assert flag in ln, (flag, ln)
    # the only ICDs the step ever installs: the arm of a round (sysicd) and the ICD it found (put-back)
    assert sorted(set(re.findall(r"run_step python3 \$RESTORE --icd (\S+)", code))) == ["$ICD", "$dll"]
    # every exit path puts the box back: the trap, the end path, and C:\pgo once T may be on the box
    assert re.search(r"^  trap on_exit EXIT$", text, re.M)
    for sig, rc in (("INT", 130), ("TERM", 143), ("HUP", 129), ("USR1", 138), ("USR2", 140), ("ALRM", 142)):
        assert f"trap 'on_signal {sig} {rc}' {sig}" in text, sig
    pb = text[text.index("put_back() {"):text.index("on_exit() {")]
    assert 'if [ "$PGO_TOUCHED" = 1 ]' in pb and "$PB --host $HOST rescue $E/pgo_left" in pb
    assert "$PB --host $HOST absent" in pb
    assert text.index("PGO_TOUCHED=1") > text.index("$PB --host $HOST preflight")


def test_b_is_named_so_the_bench_can_read_its_tag():
    """v56k_bench reads a build's tag with CLEANROOM_TAG: '0.1.106-pgo-124h' is 'unknown' there, and every
    cell that checks the drawing build would refuse it - so B is pgo124h, in the step and in its judges"""
    assert re.search(r"^B_NAME=pgo124h\b", STEP.read_text(), re.M)
    bench = (ROOT / "scripts/benchmarks/v56k_bench.py").read_text()
    pat = re.search(r'^CLEANROOM_TAG = r"(.+)"$', bench, re.M).group(1)
    assert re.search(pat, "x [voodoo-cleanroom 0.1.106-pgo124h] y").group(1) == "0.1.106-pgo124h"
    assert re.search(pat, "x [voodoo-cleanroom 0.1.106-pgogen] y").group(1) == "0.1.106-pgogen"
    assert re.search(pat, "x [voodoo-cleanroom 0.1.106-pgo-124h] y") is None
    for f in ("checks/icdpick.py", "pgosum.py"):
        assert re.search(r'^B_TAG = "0\.1\.106-pgo124h"', (EVID / f).read_text(), re.M), f


def test_the_steps_arms_are_the_dlls_md5sums_lists():
    text = STEP.read_text()
    assert f"DT=$PWD/$E/{T_DLL}" in text and f"DA=$PWD/$E/{A_DLL}" in text
    assert 'md5is "$DT" fe275ffe' in text and 'md5is "$DA" 8b5f1da7' in text
    sums = {n: m for m, n in (ln.split() for ln in (EVID / "MD5SUMS").read_text().splitlines() if ln.strip())}
    assert sums.get(T_DLL) == T_MD5 and sums.get(A_DLL) == REF_MD5, sums
    missing = [n for n in (T_DLL, A_DLL) if not (EVID / n).is_file()]
    for n in {T_DLL, A_DLL} - set(missing):
        assert hashlib.md5((EVID / n).read_bytes()).hexdigest() == sums[n], n
    if missing:
        pytest.skip(f"SKIPPED LOUDLY: {missing} not on this host (untracked) - the files themselves were NOT "
                    f"checked against MD5SUMS (the names, the md5s the step checks and MD5SUMS were)")


def test_the_dump_hook_is_in_the_instrumented_builds_and_in_no_other():
    """the hook's own strings, read from fxpgo.c on the fork branch, against every DLL MD5SUMS lists here"""
    clone = ROOT / "voodoo-cleanroom/build/cand-pgo/build/retro3dfx-gl"
    if not (clone / ".git").is_dir():
        pytest.skip("SKIPPED LOUDLY: no cand-pgo clone on this host - the dump hook was NOT checked")
    src = subprocess.run(["git", "-C", str(clone), "show", "retro3dfx-0106-pgo:src/mesa/drivers/glide/fxpgo.c"],
                         capture_output=True, text=True, check=True).stdout
    marks = re.findall(r'getenv\("([A-Z_]+)"\)', src) + re.findall(r'pgo_status\("([^"]+)"\)', src)
    assert "RETROGL_PGO_EVERY" in marks and len(marks) >= 4, marks
    rows = [ln.split() for ln in (EVID / "MD5SUMS").read_text().splitlines() if ln.strip()]
    present = [n for _, n in rows if (EVID / n).is_file()]
    gens = [n for n in present if re.match(r"opengl32_retail_v0\.1\.106-gen_", n)]
    others = [n for n in present if n not in gens]
    if not gens or not others:
        pytest.skip("SKIPPED LOUDLY: the gen DLL or every other DLL is not on this host (untracked) - the "
                    "hook's presence in the builds was NOT checked")
    for n in present:
        data = (EVID / n).read_bytes()
        found = [m for m in marks if m.encode() in data]
        if n in gens:
            assert found == marks, (n, found)
        else:
            assert found == [], (n, found)


def _guarded(*args, timeout=600):
    """a tool under checks/guard.py: it may not open a socket or start a process"""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("ICDPGO_", "V56K_"))}
    env["PYTHONDONTWRITEBYTECODE"] = "1"                         # no __pycache__ in the evidence folder
    r = subprocess.run([sys.executable, str(EVID / "checks/guard.py")] + [str(a) for a in args], cwd=str(ROOT),
                       capture_output=True, text=True, timeout=timeout, env=env)
    return r, r.stdout + r.stderr


def test_pgobox_selftest_runs_against_its_simulated_box():
    r, out = _guarded(EVID / "pgobox.py", "--selftest")
    assert r.returncode == 0 and re.search(r"^SELFTEST ok: (\d+) of \1 checks", out, re.M), out[-2000:]
    assert "GUARD: nothing tried to leave the process (rc 0)" in out


def test_the_steps_copied_tools_pass_their_selftests():
    for tool in ("games_gone.py", "pagereads.py"):
        r, out = _guarded(EVID / tool, "--selftest")
        assert r.returncode == 0 and re.search(r"^SELFTEST ok", out, re.M), (tool, out[-1500:])
        assert "GUARD: nothing tried to leave the process (rc 0)" in out, tool


def test_pgosum_passes_a_good_set_and_names_every_planted_fault(tmp_path):
    src = ROOT / EVREL / "perf_1222/icd0106q"
    if not src.is_dir():
        pytest.skip(f"SKIPPED LOUDLY: no {src} - mksyn.py builds its sets from it; pgosum.py was NOT checked")
    mk = (EVID / "checks/mksyn.py").read_text()
    want = {k: int(re.search(rf"^{k} = (\d+)", mk, re.M).group(1))
            for k in ("EXPECTED_FAULT_LINES", "EXPECTED_FAULT_NOTES", "EXPECTED_ANSWER_NOTES")}
    assert want == {"EXPECTED_FAULT_LINES": 8, "EXPECTED_FAULT_NOTES": 8, "EXPECTED_ANSWER_NOTES": 7}
    for kind, rc in (("good", 0), ("faults", 1), ("answers", 0)):
        d = tmp_path / kind
        m, mout = _guarded(EVID / "checks/mksyn.py", d, kind)
        assert m.returncode == 0, mout[-1500:]
        r, out = _guarded(EVID / "pgosum.py", d, "--glide", "d2c099dc")
        problems = [ln for ln in out.splitlines() if ln.startswith("  !!! ")]
        notes = [ln for ln in out.splitlines() if ln.startswith("  >>> ")]
        shutil.rmtree(d)                                          # ~23 MB each
        assert r.returncode == rc and f"GUARD: nothing tried to leave the process (rc {rc})" in out, out[-3000:]
        assert out.count("!!!") == len(problems) and out.count(">>>") == len(notes), out[-3000:]
        if kind == "good":
            assert problems == [] and notes == [] and "PROBLEMS: none" in out and "ANSWER NOTES: none" in out, out[-3000:]
            assert re.search(r"^RESULT: VALID - ", out, re.M), out[-3000:]
            assert re.search(r"^  tq2_32_warm .*instrumented, not a result.*COUNTED$", out, re.M), out[-3000:]
            assert re.search(r"Serious Sam TSE 1024x768x32 +faster, NOT confirmed \(1\.20x A's spread", out), out[-3000:]
            # the review: a title with no frame check says so (DOOM 3: the host proof is not of this B), and a
            # gain is called in-sample, since B is trained on the cells it is timed on
            assert re.search(r"Serious Sam TSE 1024x768x32 .*; frames not compared in this step$", out, re.M), out[-3000:]
            assert re.search(r"DOOM 3 640x480x32 .*; frames not compared in this step \(the host DOOM 3 stream "
                             r"proof, README, covers the host-trained builds, not this B\)$", out, re.M), out[-3000:]
            assert re.search(r"^  [* ] Quake III 1024x768x32 .*; the same frame$", out, re.M), out[-3000:]
            assert "a gain here is IN-SAMPLE" in out, out[-3000:]
        elif kind == "faults":
            assert len(problems) == want["EXPECTED_FAULT_LINES"], "\n".join(problems)
            assert len(notes) == want["EXPECTED_FAULT_NOTES"], "\n".join(notes)
            assert re.search(r"^RESULT: INVALID - 8 problem\(s\)", out, re.M), out[-3000:]
            for needle in ("trt16_warm: its counts did not arrive", "tq3_16_warm: icd md5 8b5f1da7 (want T fe275ffe)",
                           "pgo_124_stat.txt: the fetched profile is not whole",
                           "builds/pgo124h.txt: the profile was not used whole",
                           "round_cs_b/all/cs_b3: icd md5 8b5f1da7 (want B bbbbbbbb)"):
                assert any(needle in ln for ln in problems), (needle, problems)
            # a slower B, a no-verdict, a different frame are the ANSWER, never a reason the result is void
            for needle in ("speed d3: B SLOWER", "Quake II: B slower than A in every pair", "speed tse: A 1 run(s)",
                           "Quake III 1024x768x16: B DIFFERS", "control: FX_LOD_BIAS=1 made no B-specific pixel"):
                assert any(needle in ln for ln in notes), (needle, notes)
        else:
            assert problems == [] and len(notes) == want["EXPECTED_ANSWER_NOTES"], "\n".join(notes)
            assert re.search(r"^RESULT: VALID - ", out, re.M), out[-3000:]
            assert re.search(r"Quake III 1024x768x32 +B FASTER, confirmed \(6\.75x A's spread, every B run above "
                             r"every A run", out), out[-3000:]
            assert re.search(r"Serious Sam TSE 1024x768x32 +faster, NOT confirmed \(1\.20x", out), out[-3000:]


def test_pgosum_reads_a_real_ring():
    ring = ROOT / EVREL / "perf_1222/icd0105_d3redo/round_doom3_105b/ring_cfg5.txt"
    if not ring.is_file():
        pytest.skip(f"SKIPPED LOUDLY: no {ring} - pgosum.py --ring was NOT checked")
    r, out = _guarded(EVID / "pgosum.py", "--ring", ring)
    assert r.returncode == 0 and "released +9.94 s" in out, out[-1500:]


def test_k_confirm_is_the_closed_form_for_a_5_percent_false_faster():
    """the review (2026-12-23): with two A runs, 'B - A beyond A's own spread' calls B faster about one time
    in five when B IS A. In the worst case (one run a round) gap / range = sqrt(1.5)/sqrt(2) x a Cauchy
    variable, so P(gap > K x range) = 1/2 - atan(K sqrt(2)/sqrt(1.5))/pi: K_CONFIRM makes that 5 %"""
    pg = _load("pgosum_k", EVID / "pgosum.py")
    k = pg.K_CONFIRM
    assert abs(k - math.sqrt(1.5) / (math.sqrt(2) * math.tan(0.05 * math.pi))) < 1e-12 and abs(k - 5.4679) < 1e-4
    p_above = lambda t: 0.5 - math.atan(t * math.sqrt(2) / math.sqrt(1.5)) / math.pi
    assert abs(p_above(k) - 0.05) < 1e-12 and abs(p_above(1.0) - 0.2272) < 1e-4      # now 5 %; the old rule 22.7 %
    assert (pg.PROF_GCDA, pg.PROF_FUNCS) == (145, 5184)
    assert re.search(r"^PROF_GCDA=145 PROF_FUNCS=5184$", STEP.read_text(), re.M)    # the step's own copy


def test_speed_verdict_says_faster_only_when_confirmed():
    pg = _load("pgosum_sv", EVID / "pgosum.py")
    t0 = datetime(2026, 12, 24, 6, 0, tzinfo=timezone.utc)
    at = lambda m: t0 + timedelta(minutes=m)
    a = [("q3_32_a1", 122.3, at(0)), ("q3_32_a2", 122.3, at(1)), ("q3_32_a3", 122.3, at(10)), ("q3_32_a4", 122.2, at(11))]

    def verdict(*fps, runs=a):
        out, notes, v = pg.speed_verdict(runs, [(f"q3_32_b{i + 1}", f, at(4 + i)) for i, f in enumerate(fps)],
                                         "q3_32", 0.1)
        return out, notes, v
    out, notes, v = verdict(122.9, 123.0, 122.9, 123.0)                 # +0.675 fps, 6.75x, every B above every A
    assert v[0] == "faster" and abs(v[2] - 6.75) < 1e-6 and notes == [], (out, v)
    out, notes, v = verdict(122.45, 122.45, 122.45, 122.45)             # beyond 1x only
    assert v[0] == "faster-unconfirmed" and "NOT confirmed (1.75x, under 5.47x)" in out[0], out
    out, notes, v = verdict(122.2, 124.0, 124.0, 124.0)                 # 12.75x, but a B run below an A run
    assert v[0] == "faster-unconfirmed" and "NOT confirmed (a B run at or below an A run)" in out[0], out
    out, notes, v = verdict(122.3, 122.3, 122.2, 122.3)
    assert v[0] == "within" and notes == [], out
    out, notes, v = verdict(121.9, 121.9, 121.9, 121.9)                 # a cost: the answer, said in a note
    assert v[0] == "slower" and any(n.startswith("speed q3_32: B SLOWER") for n in notes), (out, notes)
    out, notes, v = verdict(123.0, runs=a[:1])
    assert v is None and "no verdict" in notes[0], notes


def test_kconfirm_prints_its_committed_table_again(tmp_path):
    """seeded Monte Carlo of the confirm rule (checks/kconfirm.py, ~3 s): the committed kconfirm.txt and
    kconfirm.json are what it prints and writes, digit for digit, and it says every false rate is <= 5 %"""
    r, out = _guarded(EVID / "checks/kconfirm.py", "--json", tmp_path / "k.json", timeout=300)
    assert r.returncode == 0 and "KCONFIRM OK" in out, out[-2000:]
    assert out == (EVID / "checks/kconfirm.txt").read_text()
    assert (tmp_path / "k.json").read_text() == (EVID / "checks/kconfirm.json").read_text()


def test_the_plan_files_and_the_steps_order_agree():
    r, out = _guarded(EVID / "checks/mkcells.py", "--check", EVID)
    assert r.returncode == 0, out[-1500:]
    r, out = _guarded(EVID / "checks/icdpick.py", "--list", "--state", "0100")
    assert r.returncode == 0, out[-1500:]
    listed = [ln.split()[0] for ln in r.stdout.splitlines() if ln.strip() and not ln.startswith("GUARD:")]
    text = STEP.read_text()

    def pieces(rnd):
        return [ln.split()[0] for ln in (EVID / f"pieces_{rnd}.txt").read_text().splitlines() if ln.strip()]
    want = [f"train/{p}" for p in pieces("train")]
    for st in re.search(r'^STEPS="([^"]+)"', text, re.M).group(1).split():
        want += [f"{st.split(':')[0]}/{p}" for p in pieces(st.split(":")[0])]
    want += ["shot:" + s for s in re.findall(r"^  shot (\S+) [ABT] ", text, re.M)]
    assert listed == want
    assert len(want) == 7 + 30 + 11
    assert "NEEDS" not in r.stdout and re.search(r'^ALLOW=""$', text, re.M)    # no step needs the downgrade allow
    assert pieces("train") == ["tq2_32_warm", "trt16_warm", "tq3_32_warm", "tq3_16_warm", "ttse_warm",
                               "td3_warm", "tcs_warm"]


# ---- run_step.sh with python3 replaced by a recorder: the box is never reached ---------------------

STEP_SHIM = r'''#!/bin/bash
printf '%s\n' "$*" >> "$SHIM_LOG"
rc_of() {
  local var="SHIM_RC_${1^^}" n=0 list
  list=${!var:-0}
  [ -f "$SHIM_LOG.n.$1" ] && n=$(cat "$SHIM_LOG.n.$1")
  echo $((n + 1)) > "$SHIM_LOG.n.$1"
  set -- $list
  shift $(( n < $# ? n : $# - 1 ))
  return $1
}
case "$*" in
  *v56k_aa_round.py*|*xshot.py*|*restore_icd.py*)
    printf 'icd=%s %s\n' "$(basename "${V56K_CLEANROOM_ICD:-none}")" "$*" >> "$SHIM_LOG.env";;
esac
case "$*" in
  *v56k_aa_round.py*)
    for r in $SHIM_FAKE_ROUNDS; do
      case "$*" in *"/round_$r/"*) exec "$SHIM_REAL_PY" "$SHIM_FAKE" round "$r";; esac
    done
    for r in $SHIM_FAIL_ROUNDS; do case "$*" in *"/round_$r/"*) exit 1;; esac; done
    exit 0;;
  *xshot.py*) exit 0;;
  *"gatebox.py hold"*) rc_of hold; exit $?;;
  *"gatebox.py alive"*) echo "ALIVE: (shim)"; rc_of alive; exit $?;;
  *"gatebox.py release"*) exit 0;;
  *games_gone.py*) rc_of games_gone; exit $?;;
  *restore_icd.py*--local*) rc_of restore_local; exit $?;;
  *restore_icd.py*) rc_of restore_sys; exit $?;;
  *box_state.py*) echo "box_state.py (shim)"; rc_of box_state; exit $?;;
  *local_glides.py*) echo "LOCAL GLIDES: (shim)"; rc_of local_glides; exit $?;;
  *"pgobox.py --host 192.168.1.124 preflight "*) echo "preflight (shim)"; rc_of pgobox_preflight; exit $?;;
  *"pgobox.py --host 192.168.1.124 snap "*) echo "snap (shim)"; rc_of pgobox_snap; exit $?;;
  *"pgobox.py --host 192.168.1.124 fetch "*)
    d=${@: -1}; mkdir -p "$d" && echo stub > "$d/main#context.gcda"; echo "fetch (shim)"; rc_of pgobox_fetch; exit $?;;
  *"pgobox.py --host 192.168.1.124 clean") echo "clean (shim)"; rc_of pgobox_clean; exit $?;;
  *"pgobox.py --host 192.168.1.124 rescue "*) echo "rescue (shim)"; rc_of pgobox_rescue; exit $?;;
  *"pgobox.py --host 192.168.1.124 absent") echo "absent (shim)"; rc_of pgobox_absent; exit $?;;
  *pgobox.py*) echo "UNEXPECTED pgobox call" >> "$SHIM_LOG"; exit 9;;
  *profstat.py*)
    echo "${SHIM_PROFSTAT_OUT:-pgo_124: 145 .gcda, runs [7], 5184 function records, 769 with non-zero arc counts, arc sum 1 (shim)}"
    rc_of profstat; exit $?;;
  *icdpick.py*) rc_of icdpick; exit $?;;
  *pgosum.py*) echo "PROBLEMS: none (shim)"; rc_of pgosum; exit $?;;
  *pagereads.py*) echo "pagereads (shim)"; exit 0;;
  *mkcells.py*) rc_of mkcells; exit $?;;
  *benchfeat.py*) rc_of benchfeat; exit $?;;
esac
exit 0
'''

# pgo_build.sh as the step sees it: records each call and answers as the real one does (its own refusals
# are pinned above, against the real script)
BUILD_STUB = r'''#!/bin/bash
HERE=$(cd "$(dirname "$0")" && pwd)
printf 'PGO_BUILD %s HOTALL=%s\n' "$*" "${PGO_HOTALL:-}" >> "$SHIM_LOG"
case "$1" in
  ready) echo "PGO_BUILD READY: (stub)"; exit "${SHIM_BUILD_READY:-0}";;
  use)
    [ "${SHIM_BUILD_USE:-0}" = 0 ] || { echo "PGO_BUILD FAILED: (stub)" >&2; exit 1; }
    tmp=$HERE/.incoming-stub.dll
    printf 'MZ stub [voodoo-cleanroom 0.1.106-%s]\n' "$3" > "$tmp"
    md5=$(md5sum < "$tmp" | cut -c1-32)
    dll=$HERE/opengl32_retail_v0.1.106-${3}_${md5:0:8}.dll
    mv "$tmp" "$dll"
    mkdir -p "$HERE/builds"
    printf 'profile %s -> x (145 .gcda, md5 list x)\nprofile verdicts: missing-profile 0, missing-function %s, coverage mismatches %s, corrupted 0\n  size 40 bytes, md5 %s, ALL PASS\n' \
      "$2" "${SHIM_BUILD_MISSINGFN:-0}" "${SHIM_BUILD_MISMATCH:-0}" "$md5" > "$HERE/builds/$3.txt"
    echo "DLL $dll"; echo "MD5 $md5";;
  --check)
    md5=$(md5sum < "$2" | cut -c1-32)
    echo "PASS byte-identical (stub)"
    echo "size 40 bytes, md5 $md5, ALL PASS";;
  *) exit 2;;
esac
'''

STEP_FAKE = r'''import asyncio, os, signal, subprocess, sys
LOG = os.environ["SHIM_LOG"]
def log(s):
    with open(LOG, "a") as f:
        f.write(s + "\n")
kind, name = sys.argv[1], sys.argv[2]
async def round_():
    log(f"FAKE ROUND START {name} pid={os.getpid()}")
    try:
        for i in range(3):
            r = subprocess.run([sys.executable, __file__, "bench", name], capture_output=True, timeout=300)
            log(f"FAKE ROUND CELL {name} {i} bench rc={r.returncode}")
            await asyncio.sleep(0.1)          # as v56k_aa_round between cells: a cancel lands here
    finally:
        log(f"FAKE ROUND FINALLY {name}")
async def bench():
    log(f"FAKE BENCH RUNNING {name} pid={os.getpid()}")
    try:
        await asyncio.sleep(60)
    finally:
        log(f"FAKE BENCH FINALLY {name}")
sys.exit(asyncio.run({"round": round_, "bench": bench}[kind]()))
'''


def _need_step_tools():
    if not shutil.which("setsid"):
        pytest.skip("SKIPPED LOUDLY: no setsid on this host - run_step.sh refuses to run here; its phases, "
                    "arms and put-back were NOT checked")
    if subprocess.run(["env", "--default-signal=INT", "true"], capture_output=True).returncode != 0:
        pytest.skip("SKIPPED LOUDLY: env --default-signal is missing - run_step.sh refuses to run here")
    for rel, md5 in STEP_LINKS.items():
        f = ROOT / rel
        if not f.is_file() or hashlib.md5(f.read_bytes()).hexdigest()[:8] != md5:
            pytest.skip(f"SKIPPED LOUDLY: {rel} ({md5}) is not on this host (untracked) - run_step.sh md5-checks "
                        f"it first; its phases, arms and put-back were NOT checked")


def _step_repo(tmp, pre=None, text=None):
    _need_step_tools()
    root = (tmp / "repo").resolve()
    s = root / SREL
    (s / "checks").mkdir(parents=True)
    (s / "run_step.sh").write_text(STEP.read_text() if text is None else text)
    for rel in STEP_LINKS:
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.symlink_to(ROOT / rel)
    for rel in STEP_STANDINS:
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text("")
    for rel in STEP_COPIES:
        shutil.copyfile(ROOT / rel, root / rel)
    (s / "pgo_build.sh").write_text(BUILD_STUB)
    if pre:
        pre(s)
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    bindir = tmp / "bin"
    bindir.mkdir()
    (bindir / "python3").write_text(STEP_SHIM)
    (bindir / "python3").chmod(0o755)
    gd = bindir / "i686-w64-mingw32-gcov-dump-win32"         # the step only asks that it exists
    gd.write_text("#!/bin/sh\nexit 0\n")
    gd.chmod(0o755)
    (tmp / "fake.py").write_text(STEP_FAKE)
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("DRY_", "SHIM_", "GATE_", "V56K_", "ICDPGO_", "PGO_"))}
    env.update(PATH=f"{bindir}:{os.environ['PATH']}", SHIM_LOG=str(tmp / "calls.log"),
               SHIM_REAL_PY=sys.executable, SHIM_FAKE=str(tmp / "fake.py"), GATE_STOP_WAIT="20",
               GATE_RETRY_WAIT="1")
    return root, s, env


def _lines(tmp, suffix=""):
    p = tmp.resolve() / f"calls.log{suffix}"
    return p.read_text().splitlines() if p.exists() else []


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _run_step(tmp, signal_at=None, sig=signal.SIGTERM, pre=None, text=None, **shim):
    """run_step.sh with python3 recorded. signal_at=<regex>: once a recorded line matches, sig to the step's
    process group (its box steps run in their own sessions). Returns (rc, output, calls, env lines, folder,
    fake processes still running when it ended - killed)."""
    tmp = tmp.resolve()
    root, s, env = _step_repo(tmp, pre, text)
    env.update({f"SHIM_{k.upper()}": str(v) for k, v in shim.items()})

    def dispositions():
        for x in (signal.SIGINT, signal.SIGHUP):
            signal.signal(x, signal.SIG_DFL)
    p = subprocess.Popen(["bash", str(s / "run_step.sh")], cwd=str(root), env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, start_new_session=True, preexec_fn=dispositions)
    try:
        if signal_at:
            end = time.time() + 120
            while not any(re.search(signal_at, c) for c in _lines(tmp)):
                assert p.poll() is None and time.time() < end, f"the step never reached {signal_at}: {_lines(tmp)[-5:]}"
                time.sleep(0.05)
            time.sleep(0.3)
            os.killpg(p.pid, sig)
        out, _ = p.communicate(timeout=300)
    finally:
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGKILL)
            p.wait()
    calls = _lines(tmp)
    left = [int(m.group(1)) for c in calls for m in [re.search(r"FAKE (?:ROUND|BENCH).* pid=(\d+)", c)] if m]
    left = [pid for pid in left if _alive(pid)]
    for pid in left:
        os.kill(pid, signal.SIGKILL)
    return p.returncode, out, calls, _lines(tmp, ".env"), s, left


def _at(calls, pat, start=0):
    for i in range(max(start, 0), len(calls)):
        if re.search(pat, calls[i]):
            return i
    return -1


def _n(calls, pat):
    return sum(bool(re.search(pat, c)) for c in calls)


ROUND = r"v56k_aa_round\.py --host 192\.168\.1\.124 "
GONE = r"icd0106pgo/games_gone\.py --host 192\.168\.1\.124$"
RESTORE_FOUND = r"restore_icd\.py --icd \S+/opengl32_retail_v0\.1\.100\.dll --want aa5b20e2 --local$"
RESCUE = r"pgobox\.py --host 192\.168\.1\.124 rescue \S+/pgo_left$"
ABSENT = r"pgobox\.py --host 192\.168\.1\.124 absent$"
BOXSTATE = r"box_state\.py ?$"
GLIDES = r"local_glides\.py$"
RELEASE = r"gatebox\.py release --by icd0106pgo/run_step\.sh pid \d+$"
USE = r"^PGO_BUILD use \S+/pgo_124 pgo124h HOTALL=1$"


def _put_back_with_cpgo(calls, start):
    """games_gone, restore --local, rescue, absent, box_state, local_glides in order after start; release last"""
    i = [_at(calls, GONE, start)]
    for pat in (RESTORE_FOUND, RESCUE, ABSENT, BOXSTATE, GLIDES):
        i.append(_at(calls, pat, i[-1]))
    assert i[0] > start and all(a < b for a, b in zip(i, i[1:])), (i, calls[start:][-14:])
    assert re.search(RELEASE, calls[-1]), calls[-3:]
    hold = [c for c in calls if "gatebox.py hold" in c]
    by = re.search(r"--by (icd0106pgo/run_step\.sh pid \d+) ", hold[0]).group(1)
    assert all(f"--by {by} " in c for c in hold) and calls[-1].endswith(by)      # one holder name throughout
    return i


def test_the_step_trains_builds_and_gates_in_order_with_every_arm_on_its_cells(tmp_path):
    rc, out, calls, envs, s, left = _run_step(tmp_path)
    assert rc == 0 and left == [], out[-3000:]
    rounds = [c for c in calls if re.search(ROUND, c)]
    assert len(rounds) == 7 + 30
    for c in rounds:
        assert "--cfg 5 " in c and "--stop-on-cell-failure" in c, c
    # two clean cfg 5 boots: the training's first piece and the gate's first (cs_a1's) - the training
    # force-kills TSE and DOOM 3, which slows Counter-Strike for the rest of that boot (the review)
    reboots = [i for i, c in enumerate(rounds) if "--no-reboot" not in c]
    assert reboots == [0, 7], [rounds[i] for i in reboots]
    assert "/round_train/tq2_32_warm" in rounds[0] and "/round_cs_a1/all" in rounds[7]
    # PHASE T: the preflight, then each training cell on T followed by its own snap
    pre = _at(calls, r"pgobox\.py --host 192\.168\.1\.124 preflight \S+/pgo_leftover$")
    assert 0 < pre < _at(calls, ROUND)
    train = [i for i, c in enumerate(calls) if re.search(ROUND + r".*/round_train/", c)]
    assert len(train) == 7
    for i in train:
        cell = re.search(r"--only (\S+)", calls[i]).group(1)
        assert re.search(rf"pgobox\.py --host 192\.168\.1\.124 snap \S+/train --cell {cell} --cells \S+/cells_train\.json$",
                         calls[i + 1]), calls[i:i + 2]
    t_env = [e for e in envs if "v56k_aa_round" in e and "/round_train/" in e]
    assert len(t_env) == 7 and all(e.startswith(f"icd={T_DLL} ") for e in t_env)
    for cell in ("ttse_warm", "tcs_warm"):                     # T as the system ICD before TSE and CS
        i = _at(calls, ROUND + rf".*/round_train/{cell}")
        assert re.search(rf"restore_icd\.py --icd \S+/{T_DLL} --want fe275ffe$", calls[i - 1]), calls[i - 2:i + 1]
        assert re.search(GONE, calls[i - 2])
    # the profile off the box, the ICD found back, THEN C:\pgo removed (once T is off the box nothing can
    # write a new one), the box read, the profile proven whole - all BEFORE the build
    fetch = _at(calls, r"pgobox\.py --host 192\.168\.1\.124 fetch \S+/pgo_124$", train[-1])
    back = _at(calls, RESTORE_FOUND, fetch)
    clean = _at(calls, r"pgobox\.py --host 192\.168\.1\.124 clean$", fetch)
    stat = _at(calls, r"icd0106pgo/profstat\.py \S+/pgo_124$", fetch)
    use = _at(calls, USE, fetch)
    assert train[-1] < fetch < _at(calls, GONE, fetch) < back < clean < _at(calls, BOXSTATE, clean) < stat < use, \
        calls[train[-1]:use + 1]
    assert "5184 function records" in (s / "pgo_124_stat.txt").read_text()
    assert re.search(rf"^PGO_BUILD --check \S+/{B_RE} HOTALL=$", calls[use + 1])
    pick = _at(calls, r"checks/icdpick\.py main_b/q2rt B --state 0100$", use)
    g1 = _at(calls, ROUND + r".*/round_cs_a1/")
    assert use < pick < _at(calls, rf"restore_icd\.py --icd \S+/{A_DLL} --want 8b5f1da7$", pick) < g1   # A in, then the reboot
    assert (s / "pgo_124.tar.xz").is_file() and (s / "pgo_124.tar.xz.md5").is_file()
    arm = (s / "b_arm.txt").read_text().splitlines()
    assert re.match(rf"dll /\S+/{B_RE}$", arm[0]) and re.match(r"md5 [0-9a-f]{32}$", arm[1]) and arm[2] == "tag 0.1.106-pgo124h"
    b_dll = Path(arm[0][4:]).name
    # PHASE G: every round on its arm
    for e in envs:
        if "v56k_aa_round" not in e or "/round_train/" in e:
            continue
        rnd = re.search(r"/round_([a-z0-9_]+)/", e).group(1)
        want = b_dll if rnd.endswith("_b") else A_DLL
        assert e.startswith(f"icd={want} "), e
    shots = [e for e in envs if "xshot.py" in e]
    assert len(shots) == 11
    for e in shots:
        label = re.search(r"trishot\.py (\S+) ", e).group(1)
        assert e.startswith(f"icd={b_dll if 'b' in label[2:4] else A_DLL} "), e
    # the only ICDs installed: T, A, B as a round's system ICD, and the one the step found
    for c in calls:
        if "restore_icd.py" in c:
            assert re.search(rf"--icd \S+/({T_DLL}|{A_DLL}|{B_RE}|opengl32_retail_v0\.1\.100\.dll) ", c), c
    assert _n(calls, RESTORE_FOUND) == 2                       # after the training, and at the end
    # the end: the box as found (C:\pgo included), then the table, then the hold released
    i = _put_back_with_cpgo(calls, _at(calls, r"framecmp\.py"))
    assert _at(calls, r"pgosum\.py \S+ --glide d2c099dc$", i[-1]) > i[-1]
    assert _n(calls, RESCUE) == 1 and _n(calls, ABSENT) == 1
    assert "putting the box back" not in out and "UNEXPECTED" not in "\n".join(calls)


@pytest.mark.parametrize("shim,why", [
    ({"rc_pgobox_snap": "0 1"}, "the training round did not finish"),
    ({"fail_rounds": "train"}, "the training round did not finish"),
    ({"rc_pgobox_fetch": "1"}, "the profile could not be taken off the box"),
    ({"rc_pgobox_clean": "1"}, "the profile could not be taken off the box"),
    ({"profstat_out": "pgo_124: 145 .gcda, runs [7], 5156 function records, 767 with non-zero arc counts, arc sum 1"},
     "!!! the profile is not whole: profstat must read 145 .gcda and 5184 function records"),
])
def test_a_training_that_does_not_finish_builds_nothing_and_still_clears_cpgo(tmp_path, shim, why):
    rc, out, calls, envs, s, left = _run_step(tmp_path, **shim)
    assert rc == 1 and why in out, out[-3000:]
    assert _at(calls, r"^PGO_BUILD use ") < 0 and not (s / "b_arm.txt").exists()
    assert _at(calls, ROUND + r".*/round_cs_a1/") < 0                 # no gate round
    _put_back_with_cpgo(calls, max(i for i, c in enumerate(calls) if re.search(ROUND, c)))
    if "rc_pgobox_snap" in shim:
        assert _n(calls, ROUND) == 2                                   # stopped at the cell whose counts did not arrive


def test_the_put_back_check_fails_on_a_step_that_leaves_cpgo(tmp_path):
    """the checks above can fail: with pgobox.py rescue taken out of put_back, a training that stops leaves
    C:\\pgo on the box - and _put_back_with_cpgo says so"""
    text = STEP.read_text()
    bad = text.replace("run_step python3 $PB --host $HOST rescue $E/pgo_left", "true", 1)
    assert bad != text
    rc, out, calls, envs, s, left = _run_step(tmp_path, text=bad, rc_pgobox_snap="0 1")
    assert rc == 1 and _n(calls, RESCUE) == 0, out[-2000:]
    with pytest.raises(AssertionError):
        _put_back_with_cpgo(calls, max(i for i, c in enumerate(calls) if re.search(ROUND, c)))


@pytest.mark.parametrize("shim,why", [
    ({"build_use": "1"}, "B could not be built from the box's profile"),
    ({"build_mismatch": "2"}, "does not say the profile was used whole"),
    ({"build_missingfn": "260"}, "does not say the profile was used whole"),
    ({"rc_icdpick": "1"}, "the bench would not stage B"),
])
def test_a_build_of_b_that_fails_or_is_not_proven_runs_no_gate_round(tmp_path, shim, why):
    rc, out, calls, envs, s, left = _run_step(tmp_path, **shim)
    assert rc == 1 and why in out, out[-3000:]
    use = _at(calls, USE)
    assert use > _at(calls, RESTORE_FOUND) > 0                         # the box was already as found
    assert _at(calls, ROUND + r".*/round_cs_a1/") < 0 and _n(calls, ROUND) == 7
    _put_back_with_cpgo(calls, use)


def test_a_cpgo_that_is_not_ours_stops_the_step_before_t_reaches_the_box(tmp_path):
    rc, out, calls, envs, s, left = _run_step(tmp_path, rc_pgobox_preflight=1)
    assert rc == 1 and "C:\\pgo on .124 is not the profile's own" in out, out[-3000:]
    assert _n(calls, ROUND) == 0 and _at(calls, r"^PGO_BUILD use ") < 0
    assert _n(calls, RESCUE) == 0 and _n(calls, ABSENT) == 0           # never touched: it is not ours
    pre = _at(calls, r"pgobox\.py --host 192\.168\.1\.124 preflight ")
    assert pre < _at(calls, GONE, pre) < _at(calls, RESTORE_FOUND, pre) < _at(calls, BOXSTATE, pre)
    assert re.search(RELEASE, calls[-1])


def test_a_signal_mid_training_stops_the_round_cleanly_and_clears_cpgo(tmp_path):
    rc, out, calls, envs, s, left = _run_step(tmp_path, signal_at=r"FAKE BENCH RUNNING train", fake_rounds="train")
    assert rc == 143 and left == [], out[-3000:]
    assert "SIGTERM" in out and "putting the box back" in out
    assert "a second SIGINT" not in out                                  # the first one ended the round
    fin = _at(calls, r"FAKE ROUND FINALLY train")
    assert fin > 0 and _at(calls, r"FAKE BENCH FINALLY train") > 0     # the round's finally blocks ran
    assert _n(calls, ROUND) == 1 and _at(calls, r"^PGO_BUILD use ") < 0
    _put_back_with_cpgo(calls, fin)


def test_cpgo_still_on_the_box_at_the_end_fails_the_step(tmp_path):
    rc, out, calls, envs, s, left = _run_step(tmp_path, rc_pgobox_absent=1)
    assert rc == 1 and "C:\\pgo is still on .124" in out, out[-3000:]
    _put_back_with_cpgo(calls, _at(calls, r"framecmp\.py"))


def test_a_refused_hold_touches_nothing(tmp_path):
    rc, out, calls, envs, s, left = _run_step(tmp_path, rc_hold=1)
    assert rc == 1 and "could not be held off autodeploy" in out, out[-2000:]
    assert not any(re.search(r"pgobox|v56k_aa_round|restore_icd|games_gone|icdlog|gatebox\.py release", c)
                   for c in calls), calls


def test_evidence_of_an_earlier_run_is_refused_before_the_box_is_read(tmp_path):
    rc, out, calls, envs, s, left = _run_step(tmp_path, pre=lambda s: (s / "pgo_124").mkdir())
    assert rc == 1 and "evidence of an earlier run" in out and "pgo_124" in out, out[-2000:]
    assert not any(re.search(r"box_state|gatebox|pgobox", c) for c in calls), calls


# ---- pgo_build.sh against the real build tree: ready, and the names it refuses ----------------------

CAND = ROOT / "voodoo-cleanroom/build/cand-pgo"


def _need_build_tree():
    if not (CAND / "build/retro3dfx-gl/.git").is_dir():
        pytest.skip("SKIPPED LOUDLY: no build/cand-pgo clone on this host - pgo_build.sh's ready mode and "
                    "its name refusals were NOT checked")
    if not shutil.which("i686-w64-mingw32-gcc"):
        pytest.skip("SKIPPED LOUDLY: no mingw gcc on this host - pgo_build.sh ready/use were NOT checked")
    if not REF.is_file():
        pytest.skip("SKIPPED LOUDLY: the 0.1.106 DLL 8b5f1da7 is not in perf_1223/icd0106 - pgo_build.sh "
                    "ready/use were NOT checked")


def _written():
    """what a refused build must not change: the DLLs and records here, the tree's logs, profiles and failures"""
    return sorted(str(p.relative_to(ROOT)) for d in (EVID, EVID / "builds", CAND / "logs", CAND / "profiles",
                                                     CAND / "failed") if d.is_dir() for p in d.iterdir())


def test_pgo_build_ready_says_b_can_be_built_here():
    _need_build_tree()
    r = subprocess.run(["bash", str(BUILD), "ready"], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and r.stdout.startswith("PGO_BUILD READY:"), r.stdout + r.stderr
    assert "on retro3dfx-0106-pgo" in r.stdout and "reference 8b5f1da7" in r.stdout


@pytest.mark.parametrize("name,why", [("plain", "the name must be"), ("gen", "the name must be"),
                                      ("Pgo124h", "the name must be"), ("pgo_124h", "the name must be"),
                                      ("-pgo", "the name must be"), ("p" * 17, "16 characters")])
def test_pgo_build_use_refuses_a_reserved_or_unreadable_name(tmp_path, name, why):
    _need_build_tree()
    before = _written()
    r = subprocess.run(["bash", str(BUILD), "use", str(tmp_path), name], capture_output=True, text=True,
                       timeout=120)
    assert r.returncode != 0 and "PGO_BUILD FAILED" in r.stderr and why in r.stderr, r.stdout + r.stderr
    assert _written() == before


def test_pgo_build_use_says_a_hyphenated_name_is_not_for_the_box(tmp_path):
    """an empty profile folder: refused after the name is judged and before anything is copied or built"""
    _need_build_tree()
    before = _written()
    for name, note in (("pgo-124h", True), ("pgo124h", False)):
        r = subprocess.run(["bash", str(BUILD), "use", str(tmp_path), name], capture_output=True, text=True,
                           timeout=120)
        assert r.returncode != 0 and "use: no .gcda files" in r.stderr, r.stdout + r.stderr
        assert (f"NOTE: name '{name}' holds a '-'" in r.stderr and "NOT for the box" in r.stderr) == note, r.stderr
    assert _written() == before


def test_pgo_build_counts_a_function_missing_from_the_profile():
    """the review (2026-12-23): -Wmissing-profile's second form - a unit's .gcda with no record for a function"""
    text = BUILD.read_text()
    assert "MISSINGFN=$(grep -c 'not found in profile data' \"$LOG\" || true)" in text
    assert '[ "$MISSINGFN" = 0 ] || die "$MISSINGFN function(s) have no record in their unit\'s .gcda' in text
    assert ('echo "profile verdicts: missing-profile $MISSING, missing-function $MISSINGFN, coverage mismatches '
            '$MISMATCH, corrupted $CORRUPT"') in text
    assert "^profile verdicts: missing-profile 0, missing-function 0, coverage mismatches 0, corrupted 0$" in STEP.read_text()


def test_pgo_build_use_stops_on_a_profile_with_a_unit_cut_to_its_header(tmp_path):
    """a real build (~25 s): the fixture profile with drivers#glide#fxvb.gcda cut to its 32-byte header (a
    whole, valid file with no function record - what a dump killed between records leaves). gcc only warns,
    260 times; the build must stop, and nothing may reach this folder"""
    _need_build_tree()
    fixture = EVID / "fixture_profile/host-train.tar.xz"
    if not fixture.is_file():
        pytest.skip(f"SKIPPED LOUDLY: no {fixture} - the truncated-profile build was NOT run")
    mine = lambda: {p for d in (CAND / "logs", CAND / "profiles") for p in d.glob("trunctest-*")}
    theirs = mine()
    before = _written()
    # pgo_build.sh writes each build's tag into this line in place (as build-mesafx-retail.sh does); a refused
    # build leaves "0.1.106-trunctest" there, so the clone gets the tag line it had back
    fxdd = CAND / "build/retro3dfx-gl/src/mesa/drivers/glide/fxdd.c"
    fxdd_before = fxdd.read_bytes()
    subprocess.run(["tar", "-xJf", str(fixture), "-C", str(tmp_path)], check=True)
    cut = tmp_path / "host-train/drivers#glide#fxvb.gcda"
    assert cut.stat().st_size > 32
    os.truncate(cut, 32)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PGO_", "ICDPGO_", "SOURCE_DATE"))}
    env["PGO_HOTALL"] = "1"
    try:
        r = subprocess.run(["bash", str(BUILD), "use", str(tmp_path / "host-train"), "trunctest"], capture_output=True,
                           text=True, timeout=900, env=env)
    finally:
        for p in mine() - theirs:                                # its own log and profile copy, nothing else
            shutil.rmtree(p) if p.is_dir() else p.unlink()
        if fxdd.read_bytes() != fxdd_before:
            fxdd.write_bytes(fxdd_before)
    out = r.stdout + r.stderr
    assert r.returncode != 0, out[-3000:]
    assert re.search(r"PGO_BUILD FAILED: 260 function\(s\) have no record in their unit's \.gcda - a truncated or "
                     r"partial profile", out), out[-3000:]
    assert _written() == before


# ---- the step's dry run, end to end ------------------------------------------------------------------
# The step ran on .124 (2026-12-23 16:55:58-19:20:31) and its outputs are in the folder now. The step
# refuses a folder that holds them, and its dry run then says "!!! DRY: evidence of an earlier run" and
# never "DRY RUN OK". So the dry run runs on a scratch checkout: the folder as it was when the dry run
# that armed the step passed (16:55), i.e. without the run's outputs.

# what the dry run reads outside the step's folder: linked into the scratch checkout, read only (the dry
# run writes to DRY_OUT and to the scratch checkout's build/cand-pgo/dryrun/)
DRY_LINKS = ("scripts", "tests", "voodoo-cleanroom/tools", f"{EVREL}/perf_1219", f"{EVREL}/perf_1220",
             f"{EVREL}/perf_1221", f"{EVREL}/perf_1222", f"{EVREL}/perf_1223/icd0106")


def _run_outputs():
    """the paths here that run_step.sh calls evidence of an earlier run: its own LEFT loop, read from the
    script, so the scratch copy cannot drift from the list the step checks"""
    text = STEP.read_text()
    loop = re.search(r'^LEFT=""\nfor x in (.*?); do\n  \[ -e "\$x" \] && LEFT="\$LEFT \$x"\ndone$', text,
                     re.M | re.S)
    assert loop, "run_step.sh's LEFT loop is not where this test reads it"
    b_name = re.search(r"^B_NAME=(\S+)", text, re.M).group(1)
    pats = loop.group(1).replace("\\\n", " ").replace("${B_NAME}", b_name).replace("$B_NAME", b_name).split()
    assert pats and all(p.startswith("$E/") and "$" not in p[3:] for p in pats), pats
    return {Path(m) for p in pats for m in glob.glob(str(EVID / p[3:]))}


def _dry_repo(tmp):
    """a scratch checkout for the dry run: the step's folder copied without the run's outputs (_run_outputs);
    its own build/cand-pgo (a clone of the real clone's retro3dfx-0106-pgo, the import lib and the SDK
    headers copied, CAND_PGO_TREE naming the scratch folder - pgo_build.sh and mkscratch.sh refuse a tree
    reached through a symlink or named for another folder); the rest the dry run reads linked (DRY_LINKS)"""
    root = (tmp / "repo").resolve()
    s = root / SREL
    left = _run_outputs()
    shutil.copytree(EVID, s, symlinks=True, ignore=lambda d, names: {n for n in names if Path(d, n) in left})
    for rel in DRY_LINKS:
        dst = root / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.symlink_to(ROOT / rel)
    cand = root / "voodoo-cleanroom/build/cand-pgo"
    (cand / "build").mkdir(parents=True)
    subprocess.run(["git", "clone", "--quiet", "--no-hardlinks", "--branch", "retro3dfx-0106-pgo",
                    str(CAND / "build/retro3dfx-gl"), str(cand / "build/retro3dfx-gl")], check=True, timeout=600)
    shutil.copytree(CAND / "glide-implib", cand / "glide-implib")
    shutil.copytree(CAND / "out/sdk/include", cand / "out/sdk/include")
    (cand / "CAND_PGO_TREE").write_text(f"cand-pgo for {s}\n(test_icd0106pgo.py's scratch checkout for the dry run)\n")
    subprocess.run(["git", "init", "-q", str(root)], check=True)
    return root, s, cand


def test_the_steps_dry_run_plans_everything_builds_b_from_the_fixture_and_says_dry_run_ok(tmp_path):
    _need_build_tree()
    for rel, md5 in STEP_LINKS.items():
        f = ROOT / rel
        if not f.is_file() or hashlib.md5(f.read_bytes()).hexdigest()[:8] != md5:
            pytest.skip(f"SKIPPED LOUDLY: {rel} ({md5}) is not on this host (untracked) - the dry run was NOT run")
    if not shutil.which("i686-w64-mingw32-gcov-dump-win32"):
        pytest.skip("SKIPPED LOUDLY: no gcov-dump on this host - the step refuses to plan here; the dry run was NOT run")
    dryroot = CAND / "dryrun"
    scratch_before = sorted(p.name for p in dryroot.glob("b-*")) if dryroot.is_dir() else []
    before = _written()
    root, s, cand = _dry_repo(tmp_path)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DRY_", "SHIM_", "GATE_", "V56K_", "ICDPGO_", "PGO_"))}
    env.update(DRY_RUN="1", DRY_STATE="0104", DRY_OUT=str(tmp_path / "out"))
    try:
        r = subprocess.run(["bash", str(s / "run_step.sh")], cwd=str(root), env=env, capture_output=True, text=True,
                           timeout=900)
        out = r.stdout + r.stderr
        assert r.returncode == 0 and r.stdout.rstrip().endswith("DRY RUN OK"), out[-4000:]
        assert "!!! DRY" not in out
        assert "DRY: no evidence of an earlier run in the folder" in out     # the copy left every run output out
        assert len(re.findall(r"^DRY round_\S+ plan \(.*: ok - (\d+) bench runs = \1 cells", out, re.M)) == 37
        assert re.search(r"B = opengl32_retail_v0\.1\.106-pgo124h_[0-9a-f]{8}\.dll: md5 [0-9a-f]{8}, tag 0\.1\.106-pgo124h, "
                         r"\d+ pgocheck checks PASS, the profile used whole \(145 \.gcda; 0 missing", out), out[-4000:]
        assert "the step's 48 steps are icdpick.py's plan in its order" in out
        assert "DRY train_done's whole-profile check on the fixture: ok - 145 .gcda, 5184 function records" in out
        assert re.search(r"^DRY: pgosum\.py reports all fourteen planted faults \(8 problem lines, 8 answer notes\), "
                         r"RESULT: INVALID, exit 1$", out, re.M), out[-4000:]
        assert re.search(r"^DRY: pgosum\.py on the answers set: 7 answer notes, no problem, one CONFIRMED and one "
                         r"unconfirmed gain, RESULT: VALID, exit 0$", out, re.M), out[-4000:]
        plans = re.findall(r"^DRY (round_\S+) plan \(([^)]*)\)", out, re.M)
        assert len(plans) == 37 and [p for p, h in plans if "--no-reboot" not in h] == \
            ["round_train/tq2_32_warm", "round_cs_a1/all"], plans              # two clean boots
        assert "restore_icd.py --icd opengl32_retail_v0.1.104.dll --want c8a1f86d --local" in out   # 0104 goes back
        # nothing left behind: the dry run's scratch tree for B is gone
        assert not list((cand / "dryrun").glob("b-*"))
    finally:
        shutil.rmtree(root, ignore_errors=True)        # the clone and the build objects, ~100 MB of /tmp
    # and nothing here or in the build tree changed
    assert (sorted(p.name for p in dryroot.glob("b-*")) if dryroot.is_dir() else []) == scratch_before
    assert _written() == before
