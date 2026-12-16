"""Our h5 Glide's per-chip AA SAMPLE DUMP - RETRO_GLIDE_AA_DUMP (fork
voidsstr/retro3dfx-glide, branch retro3dfx-aafscan, from retro3dfx-quincunx
1addbe8; clean-room lane). Design note:
voodoo-cleanroom/docs/research/doom3-v5/impl-aafscan.md; the host model that
uses the dumps: voodoo-cleanroom/tools/aaf_scanout.py.

The dump copies the back buffer through the ONE AA read proven on .124 (our
ICD's glReadPixels lock under RETRO_GLIDE_AA_LFB_READ=1 and the vendor recipe)
and writes it with the AA/scaler registers READ back. This board froze hard
from AA LFB reads until READ_EN was set on the master pair, so what keeps the
dump inside the proven envelope is pinned here (the decisions themselves are
tests/native/test_h5_aadump.c):

  (a) tests/native/h5aadump_pin.h is byte-identical to the fork's
      minihwc/h5aadump.h;
  (b) the vendored patch voodoo-cleanroom/patches/h5-glide-aafscan/ is the
      branch (applies onto 104fa84 + the AAF patch; equals the clone's tree);
  (c) OFF IS THE AAF BUILD: every line the dump adds to an existing file
      carries `/* [retro3dfx AAD] */` (`# [retro3dfx AAD]` in the Makefile) or
      sits in a begin/end region; deleting them gives 1addbe8's file back byte
      for byte; every marked statement is guarded by `_grAadOn` - except the
      init read `_grAadEnv();`, the declarations, the Makefile object and the
      DAC shadow (software stores);
  (d) every hook is where the design needs it (and in that order);
  (e) the switches: _grAadOn is set only by RETRO_GLIDE_AA_DUMP, every
      RETRO_GLIDE_AA_* is a plain getenv (the process environment - a glide
      registry value can never arm it), RETRO_GLIDE_AA_LFB_READ must be
      exactly "1" (glfb.c's own test); the switches that lead to forbidden
      reads (FX_GLIDE_SCREENSHOT_KEY, FX_GLIDE_A0_READ_ABORT, FX_GLIDE_AA_FILTER)
      are read the way Glide reads them (hwcGetenv: environment and keys);
  (f) NO REGISTER WRITE anywhere in the dump: no MMIO store, no config write,
      no escape of its own, no FIFO write; config reads only through
      hwcReadConfigRegister; its only lock call is the ICD's exact arguments,
      in the swap trigger (ATTENDED only), and its only unlock calls give back
      a READ lock (the swap trigger's own, the guard's);
  (g) the lock trigger takes the ICD's lock and nothing else - checked against
      the ICD's own fxDDReadPixels8888 when the ICD clone is here;
  (h) inside the capture the precondition is read before the copy, the
      registers only after the unlock, and the close touches no hardware;
  (k) THE GUARD: when the dump finds an AA LFB read unsafe (read controls not
      the vendor recipe's at the open or before a read, an unproven shape, a
      scaler running) it reads nothing AND every READ lock of that open is
      given back and refused - the engine's own read included;
  (l) the slaves' video registers are read only with vcr-kmd
      Diag\\AaDumpSlaveRegs = 1 (never before Round B), each register read is
      announced by its own flushed line, REGS defaults to 0; the origin a frame
      is drawn with is grSstOrigin's last argument, not the open's;
  (i) nothing new imported (the rest through GetProcAddress), no C runtime
      stdio, no getenv after the init (a close can run at DLL_PROCESS_DETACH);
      the evidence DLL has the AAF DLL's import/export tables and no SSE2;
  (j) the design note documents the switches and the safety rules.

WHERE THE FORK SOURCE COMES FROM: the fork clone's working tree when it has
minihwc/h5aadump.h (this worktree's voodoo-cleanroom/build/, else the main
tree's; GLIDE_AAD_TEST_VENDORED=1 skips that); otherwise base 104fa84 from a
clone's object store + the AAF patch + this branch's vendored patch. With no
clone at all the checks SKIP loudly.
"""
import atexit
import functools
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
H5 = "glide3x/h5"
SRC = f"{H5}/glide3/src"
HWC = f"{H5}/minihwc"
PIN = ROOT / "tests/native/h5aadump_pin.h"
NATIVE = ROOT / "tests/native/test_h5_aadump.c"
BASE = "104fa84"
AAF_TIP = "1addbe8"
MARK = "/* [retro3dfx AAD] */"
MAKE_MARK = "# [retro3dfx AAD]"
AAF_PATCH = CR / "patches" / "h5-glide-aaf" / "h5-glide-aaf.patch"
PATCH = CR / "patches" / "h5-glide-aafscan" / "h5-glide-aafscan.patch"
NOTE = CR / "docs/research/doom3-v5/impl-aafscan.md"
EVIDENCE = CR / "vcr-kmd/evidence/perf_1216/aafscan"
AAF_DLL = CR / "vcr-kmd/evidence/perf_1216/quincunx/glide3x_h5_aaf_1addbe8_13812fea.dll"
ICD_FXDD = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom/build/retro3dfx-gl/src/mesa/drivers/glide/fxdd.c")
GIT = shutil.which("git")
I686 = shutil.which("i686-w64-mingw32-gcc")
OBJDUMP = shutil.which("i686-w64-mingw32-objdump")

REGION = re.compile(r"^\n?[^\n]*\[retro3dfx AAD\] begin.*?\[retro3dfx AAD\] end[^\n]*\n", re.S | re.M)


def strip_aad(text):
    """the file without the dump: marked lines and begin/end regions removed"""
    text = REGION.sub("", text)
    return "\n".join(l for l in text.split("\n") if MARK not in l and MAKE_MARK not in l)


def code_only(text):
    return re.sub(r"/\*.*?\*/", " ", text, flags=re.S)


def no_strings(text):
    """the code without its string literals (a log line may name a call)"""
    return re.sub(r'"(?:\\.|[^"\\\n])*"', '""', code_only(text))


def body_of(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


# ---- where the fork source is --------------------------------------------------------------

def _clones():
    seen = []
    for p in (CR, MAIN_CR):
        c = p / "build/retro3dfx-glide"
        if (c / ".git").exists() and c.resolve() not in seen:
            seen.append(c.resolve())
            yield c


def _has_commit(clone, sha):
    return bool(GIT) and subprocess.run([GIT, "-C", str(clone), "cat-file", "-e", sha + "^{commit}"],
                                        capture_output=True).returncode == 0


def _patch_header(path):
    head = path.read_text(encoding="latin-1").split("\ndiff --git ", 1)[0]
    base = re.search(r"^base ([0-9a-f]{40})\b", head, re.M)
    tip = re.search(r"^tip ([0-9a-f]{40})\b", head, re.M)
    assert base and tip, f"{path}: the header must name 'base <sha>' and 'tip <sha>'"
    return base.group(1), tip.group(1)


@functools.lru_cache(maxsize=None)
def _live_root():
    if os.environ.get("GLIDE_AAD_TEST_VENDORED"):
        return None
    for c in _clones():
        if (c / HWC / "h5aadump.h").is_file():
            return c
    return None


def _apply(tmp, patch):
    env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(tmp.parent))
    r = subprocess.run([GIT, "apply", "--whitespace=nowarn", str(patch)], cwd=tmp, env=env,
                       capture_output=True, text=True)
    assert r.returncode == 0, f"{patch} no longer applies: {r.stderr}"


@functools.lru_cache(maxsize=None)
def _tree(with_aad):
    """104fa84 + the AAF patch (+ this branch's patch), in a temp dir"""
    if not GIT or not AAF_PATCH.is_file() or (with_aad and not PATCH.is_file()):
        return None
    for c in _clones():
        if not _has_commit(c, BASE):
            continue
        tmp = Path(tempfile.mkdtemp(prefix="glide_aad_tree_"))
        atexit.register(shutil.rmtree, tmp, True)
        arch = subprocess.run([GIT, "-C", str(c), "archive", "--format=tar", BASE, "glide3x/h5", "swlibs"],
                              capture_output=True)
        assert arch.returncode == 0, arch.stderr.decode(errors="replace")
        subprocess.run(["tar", "-x", "-C", str(tmp)], input=arch.stdout, check=True)
        _apply(tmp, AAF_PATCH)
        if with_aad:
            _apply(tmp, PATCH)
        return tmp
    return None


@functools.lru_cache(maxsize=None)
def _root():
    return _live_root() or _tree(True)


def need_clone():
    if _root() is None:
        pytest.skip("no retro3dfx-glide clone carrying minihwc/h5aadump.h (fork branch "
                    "retro3dfx-aafscan) and none with base 104fa84 to apply the vendored patches to - "
                    "the AA sample dump's hooks were NOT checked")


def now(rel):
    return (_root() / rel).read_text(encoding="latin-1")


def aaf_tip(rel):
    """the file as the AAF branch (1addbe8) has it"""
    for c in _clones():
        if _has_commit(c, AAF_TIP):
            r = subprocess.run([GIT, "-C", str(c), "show", f"{AAF_TIP}:{rel}"], capture_output=True)
            if r.returncode == 0:
                return r.stdout.decode("latin-1")
    t = _tree(False)
    if t is None:
        pytest.skip(f"no clone can show {AAF_TIP} and none has {BASE} - the off path was NOT checked")
    return (t / rel).read_text(encoding="latin-1")


EDITED = [f"{SRC}/gpci.c", f"{SRC}/gsst.c", f"{SRC}/gglide.c", f"{SRC}/glfb.c", f"{SRC}/fxglide.h",
          f"{SRC}/Makefile.mingw", f"{HWC}/minihwc.c", f"{HWC}/hwcaaf.c", f"{HWC}/hwcaaf.h"]
GUARDED = [
    re.compile(r"\s*if \(_grAadOn\) _grAad(Open|Close|Swap)\(gc\);"),
    re.compile(r"\s*if \(_grAadOn\) return _grAadLock\(_grLfbLock\(_type, buffer, writeMode, origin, "
               r"pixelPipeline, info\), _type, buffer, writeMode, origin, pixelPipeline, info\);"),
    re.compile(r"\s*if \(_grAadOn\) return _grAadUnlock\(_grLfbUnlock\(_type, buffer\), _type, buffer\);"),
]
UNGUARDED_OK = {
    "_grAadEnv();": f"{SRC}/gpci.c",                                  # the init read
    "FxU32 hwcAadDac[4];": f"{HWC}/minihwc.c",                        # the shadow's storage
    "hwcAadDac[0] = 1; hwcAadDac[1] = v56kDacFix; hwcAadDac[2] = dacBase; hwcAadDac[3] = dacFailed;":
        f"{HWC}/minihwc.c",                                           # software stores only
    "GLIDE_OBJECTS += gaadump.o": f"{SRC}/Makefile.mingw",
}
DECLS = [
    re.compile(r"/\* RETRO_GLIDE_AA_DUMP: .*\*/"),
    re.compile(r"extern FxU32 _grAadOn;"),
    re.compile(r"void\s+_grAad(Env\(void\)|(Open|Close|Swap)\(GrGC \*gc\));"),
    re.compile(r"FxBool _grAadLock\(FxBool rv, GrLock_t type, GrBuffer_t buffer, GrLfbWriteMode_t "
               r"writeMode, GrOriginLocation_t origin, FxBool pixelPipeline, GrLfbInfo_t \*info\);"),
    re.compile(r"FxBool _grAadUnlock\(FxBool rv, GrLock_t type, GrBuffer_t buffer\);"),
]


# ---- (a) the pin ------------------------------------------------------------------------------
def test_the_pin_exists():
    assert PIN.is_file(), "tests/native/h5aadump_pin.h is missing"
    assert "#ifndef H5AADUMP_H_INCLUDED" in PIN.read_text(encoding="latin-1")
    assert NATIVE.is_file()


def test_pinned_header_is_the_source():
    need_clone()
    assert PIN.read_bytes() == (_root() / HWC / "h5aadump.h").read_bytes(), (
        "tests/native/h5aadump_pin.h differs from the fork's minihwc/h5aadump.h - copy it over")


# ---- (b) the vendored patch -----------------------------------------------------------------------
def test_the_vendored_patch_is_the_fork_branch():
    assert PATCH.is_file(), f"{PATCH} is missing - the checks here would skip on every checkout"
    base_sha, tip = _patch_header(PATCH)
    assert base_sha.startswith(AAF_TIP), "the dump's patch is made over the AAF branch's 1addbe8"
    assert _patch_header(AAF_PATCH)[1] == base_sha, "the AAF patch's tip is this patch's base"
    t = _tree(True)
    if t is None:
        pytest.skip("no retro3dfx-glide clone has base 104fa84 - the vendored patch was NOT checked")
    assert (t / HWC / "h5aadump.h").read_bytes() == PIN.read_bytes(), \
        "the vendored patch's h5aadump.h is not the pin - regenerate the patch"
    touched = re.findall(r"^diff --git a/(\S+) b/", PATCH.read_text(encoding="latin-1"), re.M)
    assert touched and all(x.startswith(f"{H5}/") for x in touched), touched
    live = _live_root()
    if live is not None:
        differ = [x for x in touched if (live / x).read_bytes() != (t / x).read_bytes()]
        assert not differ, (f"the fork clone at {live} differs from 104fa84 + the vendored patches in "
                            f"{differ}: regenerate voodoo-cleanroom/patches/h5-glide-aafscan/")
        return
    for c in _clones():
        if _has_commit(c, tip):
            for x in touched:
                blob = subprocess.run([GIT, "-C", str(c), "show", f"{tip}:{x}"], capture_output=True,
                                      check=True).stdout
                assert blob == (t / x).read_bytes(), (tip, x)
            return
    pytest.skip(f"no clone has the branch tip {tip[:7]} (git fetch origin retro3dfx-aafscan) - the "
                "vendored patch was checked to apply, not against the branch")


# ---- (c) off is the AAF build ------------------------------------------------------------------------
@pytest.mark.parametrize("rel", EDITED)
def test_off_is_the_aaf_build_call_for_call(rel):
    need_clone()
    new = now(rel)
    assert strip_aad(new) == aaf_tip(rel), f"{rel}: outside the marked lines it is not {AAF_TIP}'s file"
    marked = [l for l in new.split("\n") if MARK in l or MAKE_MARK in l]
    regions = REGION.findall(new)
    assert marked or regions, f"{rel}: no marked line"
    for l in marked:
        code = l.replace(MARK, "").replace(MAKE_MARK, "").strip()
        if rel.endswith("fxglide.h"):
            assert any(p.fullmatch(code) for p in DECLS), f"{rel}: not a declaration: {l!r}"
        elif code in UNGUARDED_OK:
            assert rel == UNGUARDED_OK[code], f"{rel}: {code!r} belongs in {UNGUARDED_OK[code]}"
        else:
            assert any(p.fullmatch(l.replace(MARK, "").rstrip()) for p in GUARDED), \
                f"{rel}: an unguarded dump line: {l!r}"
    for r in regions:                           # only in the AAF glue the dump logs through
        assert rel in (f"{HWC}/hwcaaf.c", f"{HWC}/hwcaaf.h"), rel


def test_the_makefile_adds_one_object():
    need_clone()
    rel = f"{SRC}/Makefile.mingw"
    old, new = aaf_tip(rel).split("\n"), now(rel).split("\n")
    added = [l for l in new if l not in old]
    assert added == ["GLIDE_OBJECTS += gaadump.o # [retro3dfx AAD]"], added


def test_the_hwcaaf_region_only_logs_and_reports():
    """the region the dump adds to the AAF glue: the log's paths at init, its
    files at an open, a log line, and whether a filter runs - no register"""
    need_clone()
    region = "".join(REGION.findall(now(f"{HWC}/hwcaaf.c")))
    code = code_only(region)
    fns = re.findall(r"^\w[\w ]*\s+\**(\w+)\s*\(", code, re.M)
    assert sorted(fns) == sorted(["hwcAafLogForDump", "hwcAafLogFilesForDump", "hwcAafLogDump",
                                  "hwcAafFilterRunning"]), fns
    assert "aafWr" not in code and "io->" not in code and "HWC_IO" not in code
    # the log path is read like hwcAafEnv reads it, and only when no AAF switch did
    for_dump = body_of(code, "hwcAafLogForDump(void)", "\n}")
    assert for_dump.index("if (hwcAafOn)") < for_dump.index('hwcGetenv("FX_GLIDE_AA_LOG")')
    assert 'getenv("RETRO_GLIDE_MAPLOG")' in for_dump
    # files only from the open (aafLogFiles), lines through aafEmit (WriteFile)
    assert "aafLogFiles();" in body_of(code, "hwcAafLogFilesForDump(void)", "\n}")
    dump = body_of(code, "hwcAafLogDump(int flush", "\n}")
    assert "aafEmit(flush, fmt, ap);" in dump and "AAF_LOG_MAX_LINES" in dump
    assert not re.search(r"\b(fopen|fprintf|vfprintf|fwrite)\s*\(", code)


# ---- (d) the hooks ---------------------------------------------------------------------------------------
def test_the_switches_are_read_at_init_after_the_aaf_ones():
    need_clone()
    text = now(f"{SRC}/gpci.c")
    i_aaf = text.index("  hwcAafEnv(); /* [retro3dfx AAF] */\n")
    i_aad = text.index("  _grAadEnv(); /* [retro3dfx AAD] */\n")
    assert i_aad == i_aaf + len("  hwcAafEnv(); /* [retro3dfx AAF] */\n"), \
        "right after hwcAafEnv: the dump's log paths build on the AAF's"
    assert text.rfind("_GlideInitEnvironment", 0, i_aad) > text.rfind("\n}\n", 0, i_aad)


def test_the_open_hook_is_the_end_of_a_successful_open():
    """after the AAF open, aaCtrl, the splash and 'winopen: done' - so the
    jitter row it records is the one the chips run - and before GR_END"""
    need_clone()
    body = body_of(now(f"{SRC}/gsst.c"), "GR_EXT_ENTRY(grSstWinOpenExt", "} /* grSstWinOpenExt */")
    i_aaf = body.index("if (hwcAafOn) _grAafOpen(gc);")
    i_aa = body.index("_grAAOffsetValue(_GlideRoot.environment.aaXOffset[gc->sampleOffsetIndex]")
    i_done = body.index('hwcTrace("winopen: done", 0, 0);')
    i_win = body.index("gc->windowed = FXFALSE;", i_done)
    i_ret = body.index("retVal = (GrContext_t)gc;")
    i_hook = body.index("if (_grAadOn) _grAadOpen(gc);")
    i_end = body.index("GR_END();", i_hook)
    assert i_aaf < i_aa < i_done < i_win < i_ret < i_hook < i_end
    assert body.count("_grAadOpen(") == 1


def test_the_close_hook_is_first_in_the_close():
    need_clone()
    body = body_of(now(f"{SRC}/gsst.c"), "GR_ENTRY(grSstWinClose", "setThreadValue((unsigned long)gc);")
    i_aaf = body.index("if (hwcAafOn) _grAafClose(gc);")
    i_aad = body.index("if (_grAadOn) _grAadClose(gc);")
    assert body.index("if (!gc)") < i_aaf < i_aad


def test_the_lock_hooks_wrap_the_conventional_lock_and_unlock():
    """after the forced-32-bpp paths (refused anyway), around the very calls
    the public entries return - no other lock path is hooked"""
    need_clone()
    text = now(f"{SRC}/glfb.c")
    lock = body_of(text, "GR_ENTRY(grLfbLock, FxBool,", "\n}")
    i_forced = lock.index("if (gc->state.forced32BPP &&")
    i_hook = lock.index("if (_grAadOn) return _grAadLock(_grLfbLock(")
    i_ret = lock.index("return _grLfbLock(_type, buffer, writeMode, origin, pixelPipeline, info);",
                       i_hook + 10)
    assert i_forced < i_hook < i_ret
    unlock = body_of(text, "GR_ENTRY(grLfbUnlock, FxBool,", "\n}")
    i_hook = unlock.index("if (_grAadOn) return _grAadUnlock(_grLfbUnlock(_type, buffer), _type, buffer);")
    assert unlock.index("if (gc->state.forced32BPP &&") < i_hook < \
        unlock.index("return _grLfbUnlock(_type, buffer);", i_hook + 10)
    # grLfbReadRegion and the write paths call _grLfbLock directly: not the ICD's read, not hooked
    assert text.count("_grAadLock(") == 1 and text.count("_grAadUnlock(") == 1


def test_the_swap_hook_is_at_the_top_of_the_swap():
    """swap:<n> reads the frame the swap is about to present - before the
    windowed path, the temporal-AA rows and every FIFO write of the swap"""
    need_clone()
    body = body_of(now(f"{SRC}/gglide.c"), "GR_ENTRY(grBufferSwap, void, (FxU32 swapInterval))",
                   "} /* grBufferSwap */")
    i_begin = body.index("GR_BEGIN_NOFIFOCHECK(FN_NAME,86);")
    i_hook = body.index("if (_grAadOn) _grAadSwap(gc);")
    assert i_begin < i_hook < body.index("if (gc->windowed)") < body.index("taaToggleKey") < \
        body.index("REG_GROUP_BEGIN(BROADCAST_ID, swapbufferCMD")


def test_the_dac_shadow_is_after_the_dac_loop():
    need_clone()
    body = body_of(now(f"{HWC}/minihwc.c"), "hwcGammaTable(hwcBoardInfo *bInfo, FxU32 nEntries", "return FXTRUE;")
    assert body.index('hwcTrace("gamma: dac loop done') < body.index("hwcAadDac[0] = 1;")


# ---- (e) the switches ---------------------------------------------------------------------------------------
def test_the_gate_is_set_only_by_retro_glide_aa_dump():
    need_clone()
    glue = code_only(now(f"{SRC}/gaadump.c"))
    sets = re.findall(r"_grAadOn\s*=([^;=][^;]*);", glue)
    assert sorted(s.strip() for s in sets) == ["0", "1"], sets
    env = body_of(glue, "_grAadEnv(void)", "\n}")
    assert env.index('getenv("RETRO_GLIDE_AA_DUMP")') < env.index("_grAadOn = 0;") < \
        env.index("if (h5AadUnset(e))") < env.index("_grAadOn = 1;")
    assert "_grAadOn" not in code_only(body_of(glue, "_grAadOpen(GrGC *gc)", "\n}"))


def test_every_dump_switch_is_the_process_environment_only():
    """plain getenv: a value left in a glide registry key (hwcGetenv reads
    HKCU/HKLM) could otherwise arm a dump in a later game"""
    need_clone()
    glue = code_only(now(f"{SRC}/gaadump.c"))
    names = set(re.findall(r'"(RETRO_GLIDE_AA_\w+)"', glue))
    assert names >= {"RETRO_GLIDE_AA_DUMP", "RETRO_GLIDE_AA_LFB_READ", "RETRO_GLIDE_AA_DUMP_AT",
                     "RETRO_GLIDE_AA_DUMP_MAX", "RETRO_GLIDE_AA_DUMP_REGS", "RETRO_GLIDE_AA_DUMP_AS",
                     "RETRO_GLIDE_AA_DUMP_TAG", "RETRO_GLIDE_AA_DUMP_ATTENDED",
                     "RETRO_GLIDE_AA_DUMP_ENVELOPE_OFF"}, names
    for n in names:
        for m in re.finditer(r'(\w+)\("%s"\)' % n, glue):
            assert m.group(1) == "getenv", f"{n} read with {m.group(1)}"
    env = body_of(glue, "_grAadEnv(void)", "\n}")
    assert re.search(r'e = getenv\("RETRO_GLIDE_AA_LFB_READ"\);\s*aad\.lfbReadOptIn = e != NULL && '
                     r'strcmp\(e, "1"\) == 0;', env), "exactly glfb.c's test of the opt-in"
    lfb = code_only(now(f"{SRC}/glfb.c"))
    assert 'getenv("RETRO_GLIDE_AA_LFB_READ")' in lfb and 'strcmp(e, "1") == 0' in lfb


def test_the_forbidden_switches_are_read_the_way_glide_reads_them():
    need_clone()
    env = body_of(code_only(now(f"{SRC}/gaadump.c")), "_grAadEnv(void)", "\n}")
    for n in ("FX_GLIDE_SCREENSHOT_KEY", "FX_GLIDE_A0_READ_ABORT", "FX_GLIDE_AA_FILTER"):
        assert f'GETENV("{n}")' in env, n
    assert "aad.aafFilter = !h5AafUnset(aad.rawFilter) && (f != H5AAF_STOCK || !known);" in env
    # and they reach the decision
    opn = body_of(code_only(now(f"{SRC}/gaadump.c")), "_grAadOpen(GrGC *gc)", "\n}")
    for f in ("f.screenshotKey = aad.screenshotKey;", "f.a0ReadAbort = aad.a0ReadAbort;",
              "f.aafFilter = aad.aafFilter;", "f.lfbReadOptIn = aad.lfbReadOptIn;",
              'f.killPresent = aadDiag("AaDump", &f.kill);',
              'f.recipePresent = aadDiag("SliAAVendorRecipe", &f.recipe);',
              'f.slaveRegsPresent = aadDiag("AaDumpSlaveRegs", &f.slaveRegs);',
              "f.atKind = aad.at.kind;", "f.envelopeOff = aad.envelopeOff;",
              "f.envelopeOffOk = aad.envOk;"):
        assert f in opn, f
    assert opn.count("h5AadArmWhyNot(&f)") == 2, "software facts first, then the hardware facts"
    assert opn.index("h5AadArmWhyNot(&f)") < opn.index("aadIoRead(b, 0,"), \
        "a refusal on the software facts touches no hardware"


# ---- (f) no register write ---------------------------------------------------------------------------------
WRITE_PATTERNS = [
    r"\bHWC_IO_STORE", r"\bHWC_CAGP_STORE", r"\bSET\s*\(", r"\bGR_SET", r"\bREG_GROUP", r"\bSTORE\w*\s*\(",
    r"hwcWriteConfigRegister", r"HWCEXT_PCI_WRITE", r"\bExtEscape\b", r"\bDeviceIoControl\b",
    r"\bdacAddr\b", r"\bdacData\b", r"_grAAOffsetValue", r"_grChipMask", r"hwcAAReadRegion", r"hwcAAScreenShot",
    r"hwcSLIRead", r"\baafWr\b", r"\bio->wr\b",
]


def test_the_dump_writes_no_register():
    need_clone()
    glue = no_strings(now(f"{SRC}/gaadump.c"))
    for p in WRITE_PATTERNS:
        assert not re.search(p, glue), f"gaadump.c: {p}"
    # every register access is a read through a const volatile pointer or hwcReadConfigRegister
    assert re.search(r"\*\(const volatile FxU32 \*\) \(\(const char \*\) base \+ off\)", glue)
    for m in re.finditer(r"(ioMemBase|slaveIOBase|regInfo)", glue):
        line = glue[glue.rfind("\n", 0, m.start()) + 1:glue.find("\n", m.start())]
        assert "=" not in line.split(m.group(1))[1].split(";")[0].replace("==", "").replace("!=", "") \
            or "const FxU32 base =" in line, f"a register base used for a store? {line!r}"
    # the only lock call: the ICD's arguments, in the swap trigger; the only
    # unlocks give back a READ lock - the swap trigger's own, and the guard's
    locks = [re.sub(r"\s+", " ", x) for x in re.findall(r"\bgrLfbLock\s*\(([^;]*)\);", glue)]
    assert locks == ["GR_LFB_READ_ONLY, GR_BUFFER_BACKBUFFER, GR_LFBWRITEMODE_ANY, GR_ORIGIN_UPPER_LEFT, "
                     "FXFALSE, &info"], locks
    unlocks = re.findall(r"\bgrLfbUnlock\s*\(([^;]*)\);", glue)
    assert sorted(unlocks) == ["GR_LFB_READ_ONLY, GR_BUFFER_BACKBUFFER", "GR_LFB_READ_ONLY, buffer"], unlocks
    swap = body_of(glue, "_grAadSwap(GrGC *gc)", "\n}")
    assert "grLfbLock(" in swap and "grLfbUnlock(GR_LFB_READ_ONLY, GR_BUFFER_BACKBUFFER)" in swap
    refuse = body_of(glue, "aadRefuseRead(GrBuffer_t buffer)", "\n}")
    assert re.search(r"aad\.inOwnLock = 1;\s*grLfbUnlock\(GR_LFB_READ_ONLY, buffer\);\s*aad\.inOwnLock = 0;"
                     r"\s*return FXFALSE;", refuse), "the guard gives the READ lock back and refuses it"
    # config reads: only hwcReadConfigRegister
    assert "hwcReadConfigRegister(" in glue
    hdr = no_strings(now(f"{HWC}/h5aadump.h"))
    for p in WRITE_PATTERNS:
        assert not re.search(p, hdr), f"h5aadump.h: {p}"


def test_the_minihwc_lines_only_store_the_shadow():
    need_clone()
    for l in now(f"{HWC}/minihwc.c").split("\n"):
        if MARK in l:
            code = l.replace(MARK, "").strip()
            assert code in ("FxU32 hwcAadDac[4];",
                            "hwcAadDac[0] = 1; hwcAadDac[1] = v56kDacFix; hwcAadDac[2] = dacBase; "
                            "hwcAadDac[3] = dacFailed;"), code


# ---- (g) the lock trigger is the ICD's lock ------------------------------------------------------------------
def test_the_lock_trigger_takes_the_icds_lock_and_nothing_else():
    need_clone()
    glue = code_only(now(f"{SRC}/gaadump.c"))
    lock = body_of(glue, "_grAadLock(FxBool rv, GrLock_t type", "\n}")
    cond = re.sub(r"\s+", " ", lock)
    assert ("if (type != GR_LFB_READ_ONLY || buffer != GR_BUFFER_BACKBUFFER || writeMode != "
            "GR_LFBWRITEMODE_ANY || origin != GR_ORIGIN_UPPER_LEFT || pixelPipeline) return rv;") in cond
    assert "if (!rv || !aad.gc || gc != aad.gc || aad.inOwnLock || !info) return rv;" in cond
    assert cond.index("aad.locks++;") < cond.index("aadCapture(gc, info, 1, aad.locks)")
    assert "if (aadCapture(gc, info, 1, aad.locks) == AAD_UNSAFE) return aadRefuseRead(buffer);" in cond
    assert "h5AadAtHits(&aad.at, H5AAD_AT_LOCK, aad.locks)" in cond
    assert "aad.dumps >= aad.max" in cond


def test_the_icd_still_takes_that_lock():
    """our ICD's glReadPixels (fxdd.c fxDDReadPixels8888) - the read proven
    on .124 - takes exactly the lock the trigger matches"""
    if not ICD_FXDD.is_file():
        pytest.skip(f"no ICD clone at {ICD_FXDD} - the ICD's lock was NOT cross-checked")
    text = ICD_FXDD.read_text(encoding="latin-1")
    body = body_of(text, "fxDDReadPixels8888 (GLcontext * ctx,", "\n}\n")
    call = re.sub(r"\s+", " ", body_of(body, "grLfbLock(", ";"))
    assert call == ("grLfbLock(GR_LFB_READ_ONLY, fxMesa->currentFB, GR_LFBWRITEMODE_ANY, "
                    "GR_ORIGIN_UPPER_LEFT, FXFALSE, &info))") or \
        call.startswith("grLfbLock(GR_LFB_READ_ONLY, fxMesa->currentFB, GR_LFBWRITEMODE_ANY, "
                        "GR_ORIGIN_UPPER_LEFT, FXFALSE, &info)"), call
    # rows bottom-up: the copy runs them in the same order
    assert "src -= srcStride;" in body
    assert "(winY - y) * srcStride" in body


# ---- (h) the order inside a capture ---------------------------------------------------------------------------
def test_the_precondition_is_read_before_the_copy_and_the_registers_after_the_unlock():
    need_clone()
    glue = code_only(now(f"{SRC}/gaadump.c"))
    cap = body_of(glue, "aadCapture(GrGC *gc, const GrLfbInfo_t *info", "\n}")
    i_pre = cap.index('aadReadPre(b, &aad.preNow, "trigger')
    i_cmp = cap.index("aadSamePre(&aad.preNow, &aad.preOpen)")
    i_why = cap.index("h5AadPreWhyNot(aad.shape, &aad.preNow, &aad.lay")
    i_copy = cap.index("h5AadCopy((const unsigned char *) info->lfbPtr")
    assert i_pre < i_why < i_copy and i_pre < i_cmp < i_copy
    # a running resolve filter (the AAF's own state) refuses before any read
    i_filt = cap.index("if (hwcAafFilterRunning(b)) {")
    assert i_filt < i_pre and "return AAD_UNSAFE;" in cap[i_filt:i_pre] and "NOTHING READ" in cap[i_filt:i_pre]
    # a failed precondition returns before the copy: the dump read nothing, the
    # guard is set and the lock it was called in is refused (AAD_UNSAFE)
    refuse = cap[i_why:i_copy]
    assert "read NOTHING" in refuse and "the engine's own read does not happen either" in refuse
    assert refuse.index("aadGuard(gc, st);") < refuse.index("return AAD_UNSAFE;")
    # no register read inside the lock but the precondition
    assert "aadIoRead(" not in cap and "aadReadRegs(" not in cap
    assert cap.count("hwcReadConfigRegister(") == 0
    # the registers: aadWrite only, which the unlock/swap call with 1 and the close with 0
    write = body_of(glue, "aadWrite(GrGC *gc, int readRegs)", "\n}")
    assert write.index("if (readRegs)") < write.index("aadReadRegs(gc);") < write.index("h5AadCrc32(")
    close = body_of(glue, "_grAadClose(GrGC *gc)", "\n}")
    assert "aadWrite(gc, 0);" in close and "aadWrite(gc, 1)" not in close
    assert "aadReadPre(" not in close and "aadIoRead(" not in close
    unlock = body_of(glue, "_grAadUnlock(FxBool rv,", "\n}")
    assert "aadWrite(gc, 1);" in unlock
    swap = body_of(glue, "_grAadSwap(GrGC *gc)", "\n}")
    assert swap.index("grLfbUnlock(") < swap.rindex("aadWrite(gc, 1);")


def test_the_open_reads_the_precondition_and_refuses_before_arming():
    need_clone()
    opn = body_of(code_only(now(f"{SRC}/gaadump.c")), "_grAadOpen(GrGC *gc)", "\n}")
    i_pre = opn.index('aadReadPre(b, &aad.preOpen, "open')
    i_why = opn.index("h5AadPreWhyNot(aad.shape, &aad.preOpen, &aad.lay")
    i_arm = opn.index("aad.gc = gc;")
    assert i_pre < i_why < i_arm
    assert opn.index("_GlideRoot.environment.taaToggleKey") < i_arm


# ---- (k) the guard ----------------------------------------------------------------------------------------------
def test_an_unsafe_read_is_refused_to_the_engine_too():
    """review 2026-12-16: the dump refused its own read on a dangerous state and
    then let the engine's read (RETRO_GLIDE_AA_LFB_READ=1) go ahead through the
    very same lock. Now every READ lock of a guarded open is given back and
    refused - the September freeze state never meets an LFB read"""
    need_clone()
    glue = code_only(now(f"{SRC}/gaadump.c"))
    lock = re.sub(r"\s+", " ", body_of(glue, "_grAadLock(FxBool rv, GrLock_t type", "\n}"))
    # the guard is the first thing the lock hook decides, READ locks only (NOIDLE too)
    i_guard = lock.index("if (rv && aad.guardGc && gc == aad.guardGc && !aad.inOwnLock && "
                         "(type & ~GR_LFB_NOIDLE) == GR_LFB_READ_ONLY) return aadRefuseRead(buffer);")
    assert i_guard < lock.index("if (!rv || !aad.gc")
    # who sets it: the open's precondition, an unproven shape with the opt-in, a
    # running scaler (multi-chip AA), and the capture's precondition / a running filter
    opn = body_of(glue, "_grAadOpen(GrGC *gc)", "\n}")
    assert re.search(r"if \(shape == H5AAD_SHAPE_OTHER && aad\.lfbReadOptIn\)\s*aadGuard\(gc,", opn)
    pre = opn[opn.index("h5AadPreWhyNot(aad.shape, &aad.preOpen"):opn.index("aad.w = f.xRes;")]
    assert pre.index("aadGuard(gc, st);") < pre.index("return;")
    scal = opn[opn.index("h5AadScalerWhyNot(aad.openProc[c])"):opn.index("aad.shape = shape;")]
    assert "if (shape != H5AAD_SHAPE_PLAIN)" in scal and "aadGuard(gc, buf);" in scal and "return;" in scal
    cap = body_of(glue, "aadCapture(GrGC *gc, const GrLfbInfo_t *info", "\n}")
    assert cap.count("aadGuard(gc,") == 2 and cap.count("return AAD_UNSAFE;") == 2
    # the guard ends with this context's close (and its next open), nothing else
    close = body_of(glue, "_grAadClose(GrGC *gc)", "\n}")
    assert close.index("if (aad.guardGc && gc == aad.guardGc) {") < close.index("if (!aad.gc || gc != aad.gc)")
    sets = re.findall(r"aad\.guardGc\s*=\s*([^;=][^;]*);", glue)
    assert sorted(x.strip() for x in sets) == ["NULL", "NULL", "gc"], sets
    # the swap trigger takes no lock of a guarded open, nor one an application holds
    swap = body_of(glue, "_grAadSwap(GrGC *gc)", "\n}")
    i_lock = swap.index("grLfbLock(")
    assert swap.index("gc->lockPtrs[GR_LFB_WRITE_ONLY] != (unsigned long) -1") < i_lock
    assert swap.index("gc->lockPtrs[GR_LFB_READ_ONLY] != (unsigned long) -1") < i_lock
    assert swap.index("if (aad.guardGc == gc) {") < i_lock


# ---- (l) the slaves' registers, the steps, the origin -------------------------------------------------------------
def test_the_slaves_video_registers_wait_for_round_b():
    """REGS defaults to 0; the slaves' video registers (never read on .124
    before impl-quincunx's Round B) are read only with Diag\\AaDumpSlaveRegs = 1,
    and each register read is announced by its own flushed line"""
    need_clone()
    glue = code_only(now(f"{SRC}/gaadump.c"))
    regs = body_of(glue, "aadReadRegs(GrGC *gc)", "\n}")
    i_gate = regs.index("if (!aad.slaveGate) {")
    first_read = min(regs.index("aadIoRead("), regs.index("hwcReadConfigRegister("))
    assert i_gate < first_read and "return;" in regs[i_gate:first_read]
    for read in ("aad.ioRead[c][i] = aadIoRead(", "aad.cfg[c][i] = hwcReadConfigRegister("):
        i = regs.index(read)
        loop = regs[regs.rfind("for (i = 0;", 0, i):i]
        assert "aadStep(st," in loop, f"{read}: no flushed line of its own before it"
    # at the open: the slaves' vidProcCfg only with the gate, in multi-chip AA
    opn = body_of(glue, "_grAadOpen(GrGC *gc)", "\n}")
    i_if = opn.index("if (aad.slaveGate && shape != H5AAD_SHAPE_PLAIN)")
    i_slave = opn.index("aadIoRead(b, c, offsetof(SstIORegs, vidProcCfg), &v)")
    assert i_if < i_slave < opn.index("aad.shape = shape;")
    assert "aad.slaveGate = f.slaveRegsPresent && f.slaveRegs == 1;" in opn
    # the master's vidCurrOverlayStartAddr was never read under AA: REGS=2 only
    assert re.search(r'\{ "vidCurrOverlayStartAddr",\s*offsetof\(SstIORegs, vidCurrOverlayStartAddr\), 2, 2 \}',
                     glue)
    hdr = code_only(now(f"{HWC}/h5aadump.h"))
    parse = body_of(hdr, "h5AadParseRegs(const char *s, int *regs)", "\n}")
    assert re.search(r"if \(h5AadUnset\(s\)\) \{\s*\*regs = 0;", parse), "REGS unset is 0"


def test_the_origin_is_the_one_the_frame_was_drawn_with():
    """gc->state.origin is the open's argument; grSstOrigin only stores its own
    (STOREARG) - and every open calls grSstOrigin(gc->state.origin) in
    assertDefaultState, so the stored one is always set"""
    need_clone()
    glue = code_only(now(f"{SRC}/gaadump.c"))
    assert "return gc->state.stateArgs.grSstOriginArgs.origin == GR_ORIGIN_LOWER_LEFT;" in \
        body_of(glue, "aadOriginLL(GrGC *gc)", "\n}")
    assert "aad.originLL = aadOriginLL(gc);" in body_of(glue, "aadCapture(GrGC *gc, const GrLfbInfo_t *info",
                                                        "\n}")
    assert "gc->state.origin == GR_ORIGIN_LOWER_LEFT" not in glue.replace(
        "aad.originLLOpen = gc->state.origin == GR_ORIGIN_LOWER_LEFT;", "")
    gsst = now(f"{SRC}/gsst.c")
    assert "grSstOrigin(gc->state.origin);" in body_of(gsst, "assertDefaultState( void )", "} /* assertDefaultState */")
    open_ = body_of(gsst, "GR_EXT_ENTRY(grSstWinOpenExt", "} /* grSstWinOpenExt */")
    assert open_.index("assertDefaultState();") < open_.index("if (_grAadOn) _grAadOpen(gc);")
    dist = now(f"{SRC}/distate.c")
    assert "STOREARG(grSstOrigin, origin);" in body_of(dist, "GR_DIENTRY(grSstOrigin, void", "} /* grSstOrigin */")


# ---- (i) imports, the C runtime --------------------------------------------------------------------------------
IMPORTED = {"CreateFileA", "CloseHandle", "FlushFileBuffers", "GetLastError", "GetModuleHandleA",
            "GetProcAddress", "GetCurrentProcessId", "GetLocalTime", "GetTickCount", "RegOpenKeyA",
            "RegQueryValueExA", "RegCloseKey"}
RESOLVED = {"WriteFile", "GetFileAttributesA", "GetDiskFreeSpaceExA", "VirtualAlloc", "VirtualFree"}
CRT = {"getenv", "strcmp", "strncmp", "memset", "_snprintf", "strlen"}


def test_the_glue_imports_nothing_new():
    need_clone()
    glue = code_only(now(f"{SRC}/gaadump.c"))
    called = set(re.findall(r"\b([A-Z]\w+)\s*\(", glue))
    win32 = {c for c in called if re.match(r"(Get|Set|Create|Close|Flush|Reg|Virtual|Write|Read)[A-Z]", c)}
    assert win32 <= IMPORTED | {"GetProcAddress"}, sorted(win32 - IMPORTED)
    for name in RESOLVED:
        assert f'GetProcAddress(k, "{name}")' in glue, name
        assert not re.search(r"\b%s\s*\(" % name, glue), f"{name} called directly"
    crt = set(re.findall(r"\b(getenv|str\w+|mem\w+|_?s?n?printf|malloc|free|calloc|fopen|fwrite|"
                         r"fprintf|vfprintf|fclose|fflush)\s*\(", glue))
    assert crt <= CRT, sorted(crt - CRT)


def test_no_getenv_after_the_init():
    """a close can run at DLL_PROCESS_DETACH, where the C runtime's
    environment lock may be held by a killed thread"""
    need_clone()
    glue = code_only(now(f"{SRC}/gaadump.c"))
    env = body_of(glue, "_grAadEnv(void)", "\n}")
    rest = glue.replace(env, "")
    assert not re.search(r"\b(getenv|GETENV|hwcGetenv)\s*\(", rest), "a getenv outside _grAadEnv"
    assert not re.search(r"\b(fopen|fprintf|vfprintf|fwrite|malloc|free)\s*\(", glue)


def _evidence_dll():
    dlls = sorted(EVIDENCE.glob("glide3x_h5_aafscan_*.dll")) if EVIDENCE.is_dir() else []
    return dlls[-1] if dlls else None


def test_the_evidence_dll_is_named_by_its_md5_and_documented():
    dll = _evidence_dll()
    if dll is None:
        pytest.skip(f"no built DLL in {EVIDENCE}")
    md5 = hashlib.md5(dll.read_bytes()).hexdigest()
    assert dll.stem.endswith(md5[:8]), f"{dll.name}: the name carries the md5's first 8 ({md5[:8]})"
    readme = (EVIDENCE / "README.md").read_text(encoding="utf-8")
    assert md5 in readme and dll.name in readme
    data = dll.read_bytes()
    for marker in (b"RETRO_GLIDE_AA_DUMP", b"RETRO_GLIDE_AA_LFB_READ", b"dump: ARMED",
                   b"RETRO3DFX_CAP:FX_GLIDE_AA_FILTER="):
        assert marker in data, marker


def test_the_evidence_dll_has_the_aaf_dlls_tables_and_no_sse2():
    dll = _evidence_dll()
    if dll is None:
        pytest.skip(f"no built DLL in {EVIDENCE}")
    if not OBJDUMP or not AAF_DLL.is_file():
        pytest.skip("no i686 objdump or no AAF DLL - the PE tables were NOT compared")
    r = subprocess.run(["python3", str(CR / "tools/pe_compare.py"), str(AAF_DLL), str(dll)],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "RESULT: OK" in r.stdout


def test_the_dll_compiles_from_this_source():
    """the dump's two new files compile with the h5 build's flags (i686, -Wall)
    without a warning of their own"""
    need_clone()
    if not I686:
        pytest.skip("no i686-w64-mingw32-gcc")
    root = _root()
    src = root / SRC
    sw = root / "swlibs"
    if not sw.is_dir():
        sw = root / "glide3x" / "swlibs"
    if not (sw / "fxmisc").is_dir():
        pytest.skip("no swlibs beside the h5 tree")
    # Makefile.mingw's CFLAGS for the h5 C-setup build (the make log of build-h5-glide-c.sh)
    flags = ["-m32", "-Wall", "-I.", "-I../../incsrc", "-I../../minihwc", f"-I{sw}/fxmisc",
             f"-I{sw}/newpci/pcilib", f"-I{sw}/fxmemmap", f"-I{sw}/texus2/lib", "-D__WIN32__",
             "-DFX_DLL_ENABLE", "-DHWC_ACCESS_DDRAW=1", "-DHWC_EXT_INIT=1", "-DGLIDE_ALT_TAB=1",
             "-DBETA=1", "-DHWC_MINIVDD_HACK=1", "-DWIN40COMPAT=1", "-DWINXP_ALT_TAB_FIX=1",
             "-DWINXP_SAFER_ALT_TAB_FIX=1", "-DNEED_MSGFILE_ASSIGN", "-UWINNT", "-DGLIDE3",
             "-DGLIDE3_ALPHA", "-DGLIDE_HW_TRI_SETUP=1", "-DGLIDE_INIT_HWC", "-DGLIDE_PACKED_RGB=0",
             "-DGLIDE_PACKET3_TRI_SETUP=1", "-DGLIDE_TRI_CULLING=1", "-DUSE_PACKET_FIFO=1",
             "-DGLIDE_CHECK_CONTEXT", "-DH3", "-DFX_GLIDE_H5_CSIM=1", "-DFX_GLIDE_NAPALM=1",
             "-DGLIDE_PLUG", "-DGLIDE_SPLASH", "-O2", "-ffast-math", "-march=pentium3",
             "-mtune=pentium3", "-mfpmath=sse", "-DGLIDE_USE_C_TRISETUP"]
    for f in ("gaadump.c", "../../minihwc/hwcaaf.c"):     # as the Makefile compiles them
        r = subprocess.run([I686, *flags, "-fsyntax-only", f], cwd=src, capture_output=True, text=True,
                           timeout=600)
        assert r.returncode == 0, r.stderr[-3000:]
        own = [l for l in r.stderr.splitlines() if ("gaadump" in l or "h5aadump" in l) and "warning" in l]
        assert not own, own


# ---- (j) the design note -------------------------------------------------------------------------------------
def test_the_design_note_documents_the_switches_and_the_rules():
    assert NOTE.is_file(), f"{NOTE} is missing"
    text = NOTE.read_text(encoding="utf-8")
    for s in ("RETRO_GLIDE_AA_DUMP", "RETRO_GLIDE_AA_LFB_READ=1", "RETRO_GLIDE_AA_DUMP_AT",
              "RETRO_GLIDE_AA_DUMP_MAX", "RETRO_GLIDE_AA_DUMP_REGS", "RETRO_GLIDE_AA_DUMP_AS",
              "RETRO_GLIDE_AA_DUMP_ATTENDED", "Diag\\AaDump", "FX_GLIDE_SCREENSHOT_KEY",
              "FX_GLIDE_A0_READ_ABORT", "aaf_scanout.py", "--aa-dump", "f<frame>_chip<n>.raw",
              "f<frame>_glide_readback.raw", "f<frame>_regs.json",
              # review 2026-12-16
              "RETRO_GLIDE_AA_DUMP_ENVELOPE_OFF", "Diag\\AaDumpSlaveRegs", "**The guard.**", "aadump_proven.json",
              "--aa-dump stock,q4,cfg6,a1", "NOTHING VALIDATED", "V2b", "V2c", "feeder_dy"):
        assert s in text, s
    # REGS stays 0 until Round B, and D6 is its own attended first round
    assert "**REGS stays 0 (the default) until Round B.**" in text
    run = text[text.index("```bash", text.index("## How to run it on .124")):]
    run = run[:run.index("```", 8)]
    assert "--dump-regs" not in run and "--dump-proven" not in run, "the documented rounds: REGS 0, attended"
    assert run.count("--attended") == 2
