"""Our h5 Glide's anti-aliasing RESOLVE filters - FX_GLIDE_AA_FILTER (qx_sharp /
qx_smooth: Quincunx on 2 chips, "Q4 sharper/smoother" on the V5 6000),
FX_GLIDE_AA_LOD_BIAS and FX_GLIDE_AA8_ROOKS (fork voidsstr/retro3dfx-glide,
branch retro3dfx-quincunx, from 104fa84; clean-room lane). Research:
voodoo-cleanroom/docs/research/doom3-v5/r08-quincunx-aa.md; design note:
voodoo-cleanroom/docs/research/doom3-v5/impl-quincunx.md.

The decisions and the write/read-back/restore sequence live in
glide3x/h5/minihwc/h5aafilter.h and are proven by tests/native/test_h5_aafilter.c
(exact register values, a mock 4-chip board). This file pins the rest:

  (a) tests/native/h5aafilter_pin.h is byte-identical to the fork's
      h5aafilter.h, so the native test checks the code the DLL compiles;
  (b) OFF IS THE OLD CODE: every line the branch adds to an existing 104fa84
      source carries `/* [retro3dfx AAF] */`; deleting the marked lines gives
      104fa84's file back byte for byte; every marked statement is guarded by
      `hwcAafOn` (or `_grAafLodAdd`), which stays 0 while the three switches
      are unset - except `hwcAafEnv();`, the one read at Glide's init
      (_GlideInitEnvironment, where every FX_GLIDE_* switch is read), the
      declarations and minihwc.c's include; the Makefile gains exactly the two
      objects;
  (c) every hook is where the design needs it: the scaler writes AFTER
      hwcInitVideo (the master's last video write - slaves snoop master
      writes) and BEFORE aaCtrl is programmed from the jitter row; the close's
      restore in hwcRestoreVideo after the idle check and BEFORE the SLI/AA
      disable escape, and a logged skip on the not-idle path; the swap hook in
      the fullscreen grBufferSwap; the LOD bias inside grTexLodBiasValue; the
      origin hook in grSstOrigin; and every exit of the open AFTER the hook
      that the h5 build compiles goes through hwcRestoreVideo (checked on the
      preprocessed source - review 2026-12-16);
  (d) the switches are read with hwcGetenv (environment, HKCU, HKLM glide key)
      like every Glide switch; the kill switch is HKLM ...\\vcrmp\\Diag
      AaFilter (REG_DWORD 0);
  (e) the register accessor maps every register to its SstIORegs member, the
      slaves through slaveIOBase[chip - 1], and has no write case for a
      geometry register;
  (f) the capability markers (RETRO3DFX_CAPS) are one NUL-separated blob, each
      a value its parser knows (compiled and run here), and no other literal
      of the fork starts with the prefixes;
  (g) the glue calls nothing the deployed DLL does not import already, and
      the log takes no C runtime lock (it also runs at DLL_PROCESS_DETACH):
      WriteFile on handles opened at an open, no fopen/vfprintf/getenv after
      it (review 2026-12-16);
  (h) the stock row-11 words the native test anchors to are the ones .124's
      Glide traced (FX_GLIDE_TRACE=2) in a 4-chip 4x Quake II session, as is
      the vidProcCfg its mock board starts from.

WHERE THE FORK SOURCE COMES FROM (review 2026-12-16: the branch is not merged,
so on most checkouts no clone carries it and these checks used to SKIP): the
fork clone's working tree when it has h5aafilter.h (this worktree's
voodoo-cleanroom/build/, else the main tree's; GLIDE_AAF_TEST_VENDORED=1 skips
that step); otherwise base 104fa84 - every clone of the fork has it, it is the
Glide .124 runs - read from a clone's object store, plus the change vendored at
voodoo-cleanroom/patches/h5-glide-aaf/. test_the_vendored_patch_is_the_fork_branch
pins the vendored patch to the branch wherever a clone has it. With no clone
at all they SKIP loudly.

ON THE INTEGRATION (branch retro3dfx-094g, 2026-12-16: this branch merged with
the overlay and the asm track - tests/python/h5_glide_integration.py) the
working tree carries every track, so: deleting the AAF's marked lines AND the
overlay's gives back the asm track's tip b11235b (its changes are not marked
line by line); the Makefile gains every track's objects; the markers are a
group of the build's ONE table, gcaps.h (hwcaaf.c keeps none of its own); and
the vendored patch is checked against the branch TIP's objects, not against
that working tree, which is more than the branch by design.
"""
import atexit
import functools
import gzip
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import h5_glide_integration as INTEG  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
MAIN_CR = Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom")
H5 = "glide3x/h5"
SRC = f"{H5}/glide3/src"
HWC = f"{H5}/minihwc"
PIN = ROOT / "tests/native/h5aafilter_pin.h"
NATIVE = ROOT / "tests/native/test_h5_aafilter.c"
BASE = "104fa84"
MARK = "/* [retro3dfx AAF] */"
TRACE = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/glidelab/aa_vendor_0930/q2aa4x.trace.gz"
NOTE = ROOT / "voodoo-cleanroom/docs/research/doom3-v5/impl-quincunx.md"
VENDOR = CR / "patches" / "h5-glide-aaf"
PATCH = VENDOR / "h5-glide-aaf.patch"
GIT = shutil.which("git")
I686 = shutil.which("i686-w64-mingw32-gcc")


# ---- where the fork source is ------------------------------------------------------------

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


def _patch_header():
    """base and tip commits named in the vendored patch's header."""
    head = PATCH.read_text(encoding="latin-1").split("\ndiff --git ", 1)[0]
    base = re.search(r"^base ([0-9a-f]{40})\b", head, re.M)
    tip = re.search(r"^tip ([0-9a-f]{40})\b", head, re.M)
    assert base and tip, f"{PATCH}: the header must name 'base <sha>' and 'tip <sha>'"
    return base.group(1), tip.group(1)


@functools.lru_cache(maxsize=None)
def _live_root():
    """a fork clone whose working tree has the AAF code"""
    if os.environ.get("GLIDE_AAF_TEST_VENDORED"):
        return None
    for c in _clones():
        if (c / HWC / "h5aafilter.h").is_file():
            return c
    return None


@functools.lru_cache(maxsize=None)
def _patched_root():
    """base (from any clone's object store) + the vendored patch, in a temp dir"""
    if not PATCH.is_file() or not GIT:
        return None
    base, _ = _patch_header()
    for c in _clones():
        if not _has_commit(c, base):
            continue
        tmp = Path(tempfile.mkdtemp(prefix="glide_aaf_tree_"))
        atexit.register(shutil.rmtree, tmp, True)
        arch = subprocess.run([GIT, "-C", str(c), "archive", "--format=tar", base,
                               "glide3x/h5", "swlibs"], capture_output=True)
        assert arch.returncode == 0, arch.stderr.decode(errors="replace")
        subprocess.run(["tar", "-x", "-C", str(tmp)], input=arch.stdout, check=True)
        # outside any repository, so git apply patches the files under cwd
        env = dict(os.environ, GIT_CEILING_DIRECTORIES=str(tmp.parent))
        r = subprocess.run([GIT, "apply", "--whitespace=nowarn", str(PATCH)], cwd=tmp,
                           env=env, capture_output=True, text=True)
        assert r.returncode == 0, f"the vendored patch no longer applies to {base}: {r.stderr}"
        return tmp
    return None


@functools.lru_cache(maxsize=None)
def _root():
    return _live_root() or _patched_root()


@functools.lru_cache(maxsize=None)
def _base_clone():
    for c in _clones():
        if _has_commit(c, BASE):
            return c
    return None


# every hook: (file, the marked code, how many, the function it must sit in)
HOOKS = [
    (f"{SRC}/gpci.c", "hwcAafEnv();", 1, "_GlideInitEnvironment"),
    (f"{SRC}/gsst.c", "if (hwcAafOn) _grAafOpen(gc);", 1, "grSstWinOpenExt"),
    (f"{SRC}/gsst.c", "if (hwcAafOn) _grAafClose(gc);", 1, "grSstWinClose"),
    (f"{SRC}/gglide.c", "if (hwcAafOn) _grAafSwap(gc);", 1, "grBufferSwap"),
    (f"{SRC}/gtex.c", "if (_grAafLodAdd && gc->grPixelSample > 1) lodBias += _grAafLodAdd;", 1,
     "grTexLodBiasValue"),
    (f"{SRC}/distate.c", "if (hwcAafOn) _grAafOrigin(gc, origin);", 1, "grSstOrigin"),
    (f"{HWC}/minihwc.c", 'if (hwcAafOn) hwcAafRestore(bInfo, "close");', 1, "hwcRestoreVideo"),
    (f"{HWC}/minihwc.c", 'if (hwcAafOn) hwcAafRestoreSkipped(bInfo, "the board never went idle");',
     1, "hwcRestoreVideo"),
]
EDITED = [f"{SRC}/gpci.c", f"{SRC}/gsst.c", f"{SRC}/gglide.c", f"{SRC}/gtex.c",
          f"{SRC}/distate.c", f"{SRC}/fxglide.h", f"{HWC}/minihwc.c"]
GUARDED = [
    re.compile(r"\s*if \(hwcAafOn\) _grAaf\w+\(gc(, origin)?\);"),
    re.compile(r'\s*if \(hwcAafOn\) hwcAafRestore(Skipped)?\(bInfo, "[^"]+"\);'),
    re.compile(r"\s*if \(_grAafLodAdd && gc->grPixelSample > 1\) lodBias \+= _grAafLodAdd;"),
]
DECLS = [
    re.compile(r"/\* FX_GLIDE_AA_FILTER / FX_GLIDE_AA_LOD_BIAS / FX_GLIDE_AA8_ROOKS: .*\*/"),
    re.compile(r"extern FxU32 hwcAafOn;"),
    re.compile(r"extern FxI32 _grAafLodAdd;"),
    re.compile(r"void\s+(hwcAafEnv\(void\)|_grAaf(Open|Close|Swap)\(GrGC \*gc\)|"
               r"_grAafOrigin\(GrGC \*gc, FxU32 origin\));"),
]
FUNC_RE = re.compile(r"^(?:GR_\w*ENTRY\((\w+)|(?:FxBool|void|static \w+|FxU32)\s*\n?(\w+)\s*\(|"
                     r"(\w+)\((?:hwcBoardInfo|void|GrGC)|(_GlideInitEnvironment)\(|DllMain\()")


def need_clone():
    if _root() is None:
        pytest.skip("no retro3dfx-glide clone carrying minihwc/h5aafilter.h (fork branch "
                    "retro3dfx-quincunx) and none with base 104fa84 to apply "
                    "voodoo-cleanroom/patches/h5-glide-aaf/ to - the FX_GLIDE_AA_FILTER hooks were "
                    "NOT checked")


def integration():
    """the tree read is the 094g integration (every Glide track merged), not this branch"""
    return INTEG.is_integration(_root())


def reference():
    """the commit the marked lines are taken off against: 104fa84 on this branch,
    the asm track's tip on the integration (its changes are not marked line by line)"""
    return INTEG.UNMARKED_TIP if integration() else BASE


def base(rel):
    ref = reference()
    c = _base_clone() if ref == BASE else _live_root()
    if c is None:
        pytest.skip(f"no clone can show {ref} - the off path was NOT checked")
    r = subprocess.run([GIT, "-C", str(c), "show", f"{ref}:{rel}"], capture_output=True)
    if r.returncode != 0:
        pytest.skip(f"git cannot show {ref}:{rel} in {c} - the off path was NOT checked")
    return r.stdout.decode("latin-1")


def now(rel):
    return (_root() / rel).read_text(encoding="latin-1")


def code_only(text):
    """the C text without its comments"""
    return re.sub(r"/\*.*?\*/", " ", text, flags=re.S)


def body_of(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


def enclosing(lines, i):
    """the function a line sits in: the nearest definition above it"""
    for j in range(i, -1, -1):
        l = lines[j]
        m = re.match(r"^GR_\w*ENTRY\((\w+)", l)
        if m:
            return m.group(1)
        m = re.match(r"^(\w+)\s*\(", l)
        if m and not l.rstrip().endswith(";") and m.group(1) not in ("if", "for", "while", "switch"):
            return m.group(1)
    return None


# ---- (a) the pin ---------------------------------------------------------------------
def test_the_pin_exists():
    assert PIN.is_file(), "tests/native/h5aafilter_pin.h is missing"
    assert "#ifndef H5AAFILTER_H_INCLUDED" in PIN.read_text(encoding="latin-1")


def test_pinned_header_is_the_source():
    need_clone()
    assert PIN.read_bytes() == (_root() / HWC / "h5aafilter.h").read_bytes(), (
        "tests/native/h5aafilter_pin.h differs from the fork's minihwc/h5aafilter.h - copy it over")


def test_the_vendored_patch_is_the_fork_branch():
    """voodoo-cleanroom/patches/h5-glide-aaf/ = base 104fa84 + the branch's change;
    it applies to base, its h5aafilter.h is the pin, and base + patch = the
    branch wherever a clone has the branch (its working tree, else its tip)"""
    assert PATCH.is_file(), f"{PATCH} is missing - the checks above would skip on every checkout"
    base_sha, tip = _patch_header()
    assert base_sha.startswith(BASE)
    pt = _patched_root()
    if pt is None:
        pytest.skip("no retro3dfx-glide clone has base 104fa84 - the vendored patch was NOT checked")
    assert (pt / HWC / "h5aafilter.h").read_bytes() == PIN.read_bytes(), \
        "the vendored patch's h5aafilter.h is not the pin - regenerate the patch"
    touched = re.findall(r"^diff --git a/(\S+) b/", PATCH.read_text(encoding="latin-1"), re.M)
    assert touched and all(t.startswith(f"{H5}/") for t in touched), touched
    live = _live_root()
    if live is not None and not INTEG.is_integration(live):
        differ = [t for t in touched if (live / t).read_bytes() != (pt / t).read_bytes()]
        assert not differ, (f"the fork clone at {live} differs from base + the vendored patch in "
                            f"{differ}: regenerate voodoo-cleanroom/patches/h5-glide-aaf/ "
                            f"(see the patch header)")
        return
    for c in _clones():
        if _has_commit(c, tip):
            for t in touched:
                blob = subprocess.run([GIT, "-C", str(c), "show", f"{tip}:{t}"],
                                      capture_output=True, check=True).stdout
                assert blob == (pt / t).read_bytes(), (tip, t)
            return
    pytest.skip(f"no clone has the branch tip {tip[:7]} (git fetch origin retro3dfx-quincunx) - "
                "the vendored patch was checked to apply, not against the branch")


# ---- (b) off is the old code ------------------------------------------------------------
@pytest.mark.parametrize("rel", EDITED)
def test_off_is_104fa84_call_for_call(rel):
    need_clone()
    new = now(rel)
    old = base(rel)
    lines = new.split("\n")
    kept = "\n".join(l for l in lines if MARK not in l)
    if integration():
        kept = INTEG.strip_track_lines(kept)
    assert kept == old, f"{rel}: outside the marked lines it is not {reference()}'s file"
    marked = [l for l in lines if MARK in l]
    assert marked, f"{rel}: no marked line"
    for l in marked:
        code = l.replace(MARK, "").rstrip()
        if rel.endswith("fxglide.h"):
            assert any(p.fullmatch(code) for p in DECLS), f"{rel}: not a declaration: {l!r}"
        elif code.strip() == "hwcAafEnv();":
            assert rel.endswith("gpci.c"), f"{rel}: the switches are read in gpci.c only"
        elif code.strip() == '#include "hwcaaf.h"':
            assert rel.endswith("minihwc.c")
        else:
            assert any(p.fullmatch(code) for p in GUARDED), f"{rel}: an unguarded AAF line: {l!r}"


def test_the_makefile_adds_two_objects():
    need_clone()
    rel = f"{SRC}/Makefile.mingw"
    old, new = base(rel).split("\n"), now(rel).split("\n")
    added = [l for l in new if l not in old]
    # on the integration every track adds its own; these two are this branch's
    want = INTEG.all_track_objects() if integration() else ["\tgaaf.o \\", "\t../../minihwc/hwcaaf.o \\"]
    assert added == want, added
    assert "\tgaaf.o \\" in added and "\t../../minihwc/hwcaaf.o \\" in added
    assert [l for l in new if l not in added] == old


def test_the_switch_gate_is_set_only_by_the_env_read():
    """hwcAafOn is 1 only when one of the three switches holds a value"""
    need_clone()
    glue = code_only(now(f"{HWC}/hwcaaf.c"))
    sets = re.findall(r"hwcAafOn\s*=([^;]+);", glue)
    assert len(sets) == 1, sets
    for raw in ("aafRawFilter", "aafRawLod", "aafRawRooks"):
        assert f"!h5AafUnset({raw})" in sets[0], raw
    assert "hwcAafOn" not in code_only(now(f"{SRC}/gaaf.c")).replace("hwcAafOpen", ""), \
        "gaaf.c never sets the gate"


# ---- (c) the hooks --------------------------------------------------------------------------
@pytest.mark.parametrize("hook", HOOKS, ids=[f"{Path(h[0]).name}:{h[1][:40]}" for h in HOOKS])
def test_every_hook_is_where_the_design_needs_it(hook):
    need_clone()
    rel, call, count, where = hook
    lines = now(rel).split("\n")
    hits = [i for i, l in enumerate(lines) if call in l and MARK in l]
    assert len(hits) == count, f"{rel}: {call!r} found {len(hits)}x, want {count}"
    for i in hits:
        assert enclosing(lines, i) == where, f"{rel}: {call!r} sits in {enclosing(lines, i)}"


def test_the_scalers_are_written_after_hwcInitVideo_and_before_aactrl():
    """the master's last video write is inside hwcInitVideo (slaves snoop master
    writes), and aaCtrl is programmed from the jitter row after the hook"""
    need_clone()
    text = now(f"{SRC}/gsst.c")
    body = body_of(text, "GR_EXT_ENTRY(grSstWinOpenExt", "} /* grSstWinOpenExt */")
    i_init = body.index("if ( hwcInitVideo( bInfo, FXTRUE, gc->vidTimings, hwPixelFormat, FXTRUE ) == FXFALSE )")
    i_hook = body.index("if (hwcAafOn) _grAafOpen(gc);")
    i_aa = body.index("_grAAOffsetValue(_GlideRoot.environment.aaXOffset[gc->sampleOffsetIndex]")
    i_state = body.index("assertDefaultState();")
    assert i_init < i_hook < i_aa < i_state
    # right after the success trace, never on the failure path
    before = body[:i_hook].rstrip().split("\n")[-1]
    assert 'hwcTrace("winopen: hwcInitVideo returned", 0, 0);' in before


def test_the_close_restores_before_the_sli_aa_disable_and_only_when_idle():
    need_clone()
    text = now(f"{HWC}/minihwc.c")
    body = body_of(text, "hwcRestoreVideo(hwcBoardInfo *bInfo)\n{", "} /* hwcRestoreVideo */")
    i_idle = body.index("if (!hwcIdleHardwareWithTimeout(bInfo)) {")
    i_skip = body.index('if (hwcAafOn) hwcAafRestoreSkipped(bInfo, "the board never went idle");')
    i_goto = body.index("goto hwcRestoreVideo_release;")
    i_fifo = body.index("HWC_CAGP_STORE(bInfo->regInfo, cmdFifo0.baseSize, 0);")
    i_rest = body.index('if (hwcAafOn) hwcAafRestore(bInfo, "close");')
    i_esc = body.index("ctxReq.which = HWCEXT_SLI_AA_REQUEST ;")
    assert i_idle < i_skip < i_goto < i_fifo < i_rest < i_esc


def test_the_swap_hook_is_on_the_fullscreen_path():
    need_clone()
    text = now(f"{SRC}/gglide.c")
    body = body_of(text, "GR_ENTRY(grBufferSwap, void, (FxU32 swapInterval))", "} /* grBufferSwap */")
    i_win = body.index("if (gc->windowed)")
    i_ret = body.index("return;", i_win)
    i_cnt = body.index("  gc->stats.bufferSwaps++;\n  if (hwcAafOn) _grAafSwap(gc);")
    assert i_ret < i_cnt


def test_the_lod_bias_is_added_after_the_environment_one():
    need_clone()
    text = now(f"{SRC}/gtex.c")
    body = body_of(text, "GR_ENTRY(grTexLodBiasValue", "} /* grTexLodBiasValue */")
    i_env = body.index("lodBias += _GlideRoot.environment.lodBias;")
    i_aa = body.index("if (_grAafLodAdd && gc->grPixelSample > 1) lodBias += _grAafLodAdd;")
    i_clamp = body.index("if(lodBias > 0x1f) lodBias = 0x1f;")
    assert i_env < i_aa < i_clamp, "added before the clamp, after FX_GLIDE_LOD_BIAS"


def test_the_glide3_glue_follows_the_application_and_restores_its_tables():
    need_clone()
    glue = code_only(now(f"{SRC}/gaaf.c"))
    swap = body_of(glue, "_grAafSwap(GrGC *gc)", "\n}")
    assert "gc->state.grEnableArgs.aaMultisampleDisableCount == 0" in swap
    close = body_of(glue, "_grAafClose(GrGC *gc)", "\n}")
    assert "aafTablesBack();" in close and "*gc->lostContext" in close
    # it runs before grSstWinClose's own context check: gc is read only once it is
    # one of Glide's - a pointer INTO GCs[MAX_NUM_SST], never one past it (review
    # 2026-12-16: the first version copied grSstWinClose's '<=')
    assert close.index("gc >= _GlideRoot.GCs && gc < _GlideRoot.GCs + MAX_NUM_SST") < \
        close.index("gc->open")
    assert "<= _GlideRoot.GCs + MAX_NUM_SST" not in close
    opn = body_of(glue, "_grAafOpen(GrGC *gc)", "\n}")
    assert opn.index("aafTablesBack();") < opn.index("hwcAafOpen(")
    # the row Glide picked for the open is the one replaced, never past the table
    assert "row = (FxU32) gc->sampleOffsetIndex;" in opn
    assert "row >= AAF_ROWS" in opn and "#define AAF_ROWS 15" in now(f"{SRC}/gaaf.c")
    assert "FxU32  aaXOffset[15][8];" in now(f"{SRC}/fxglide.h")
    # temporal AA and the lower-left origin are passed through to the decision
    assert "_GlideRoot.environment.taaToggleKey != 0" in opn
    assert "gc->state.origin == GR_ORIGIN_LOWER_LEFT" in opn
    # FX_GLIDE_AA_CLIP is turned off only for an active filter the user did not set it for
    assert 'o.filterActive && _GlideRoot.environment.aaClip == FXTRUE && !GETENV("FX_GLIDE_AA_CLIP")' in opn
    # the open remembers which context and which origin the row was made for
    assert "aafRowGc = gc;" in opn
    assert "aafRowLowerLeft = gc->state.origin == GR_ORIGIN_LOWER_LEFT ? 1 : 0;" in opn
    assert opn.index("aafRowLowerLeft =") < opn.index("aafInstallRow(")


def test_grSstOrigin_after_the_open_remakes_the_row_for_the_new_origin():
    """review 2026-12-16: the table's y offsets are negated for the open's
    origin; a later grSstOrigin to the other one mirrored every sample (the
    filtered chip's corner sample to the corner below). The row is made again
    for the new origin - Glide's own row (aafSaved*) is not touched, so the
    close still puts it back - and aaCtrl is programmed from it at once only
    when the chips use the row (AA enabled, no texture buffer), the way
    grRenderBuffer does it."""
    need_clone()
    glue = code_only(now(f"{SRC}/gaaf.c"))
    org = body_of(glue, "_grAafOrigin(GrGC *gc, FxU32 origin)", "\n}")
    assert "if (aafRow < 0 || gc != aafRowGc || ll == aafRowLowerLeft)\n    return;" in org
    assert "hwcAafRelayout(gc->bInfo, ll, &o)" in org
    assert org.index("hwcAafRelayout(") < org.index("aafInstallRow(") < org.index("_grAAOffsetValue(")
    assert "aafSaved" not in org, "Glide's own row stays saved for the close"
    cond = ("gc->grPixelSample > 1 && gc->state.grEnableArgs.aaMultisampleDisableCount == 0 &&\n"
            "      !gc->textureBuffer.on")
    assert cond in org
    assert ("_grAAOffsetValue(_GlideRoot.environment.aaXOffset[aafRow],\n"
            "                     _GlideRoot.environment.aaYOffset[aafRow],\n"
            "                     0, gc->chipCount - 1, FXTRUE, gc->enableSecondaryBuffer);") in org
    # Glide programs that row the same way on grEnable / at a texture buffer's end
    di = now(f"{SRC}/distate.c")
    assert "_grAAOffsetValue(_GlideRoot.environment.aaXOffset[gc->sampleOffsetIndex]," in di
    # the relayout fills the same layout again, for the new origin only
    hw = code_only(now(f"{HWC}/hwcaaf.c"))
    rel = body_of(hw, "hwcAafRelayout(hwcBoardInfo *b, FxU32 lowerLeft, hwcAafOpenT *out)", "\n}")
    assert "if (!s || !s->decided || !s->jitter)\n    return 0;" in rel
    assert "h5AafFillRow(&s->st.lay, lowerLeft ? 1 : 0);" in rel
    assert "h5AafW" not in rel and "aafWr" not in rel, "no register is written"
    # and the hook is the deferred grSstOrigin: after its own STOREARG
    body = body_of(now(f"{SRC}/distate.c"), "GR_DIENTRY(grSstOrigin, void , (GrOriginLocation_t origin) )",
                   "} /* grSstOrigin */")
    assert body.index("STOREARG(grSstOrigin, origin);") < body.index("if (hwcAafOn) _grAafOrigin(gc, origin);")


# ---- (d) the switches ---------------------------------------------------------------------------
def test_the_switches_are_glide_switches():
    need_clone()
    glue = code_only(now(f"{HWC}/hwcaaf.c"))
    for var in ("FX_GLIDE_AA_FILTER", "FX_GLIDE_AA_LOD_BIAS", "FX_GLIDE_AA8_ROOKS", "FX_GLIDE_AA_LOG",
                "FX_GLIDE_AA_FILTER_MODE", "FX_GLIDE_AA_FILTER_PULSE", "FX_GLIDE_AA_FILTER_THOLD",
                "FX_GLIDE_AA_FILTER_PHASE_X", "FX_GLIDE_AA_FILTER_PHASE_Y"):
        assert f'hwcGetenv("{var}")' in glue, var
        assert f'getenv("{var}")'.replace("hwc", "") not in glue.replace(f'hwcGetenv("{var}")', ""), var


def test_the_kill_switch_is_the_vcr_kmd_diag_value():
    need_clone()
    glue = code_only(now(f"{HWC}/hwcaaf.c"))
    diag = body_of(glue, "aafDiagAaFilter(unsigned long *val,", "\n}")
    assert 'RegOpenKeyA(HKEY_LOCAL_MACHINE, "SYSTEM\\\\CurrentControlSet\\\\Services\\\\vcrmp\\\\Diag", &h)' in diag
    assert 'RegQueryValueExA(h, "AaFilter"' in diag
    # the state is the pure header's decision (absent / a DWORD / UNREADABLE), never the glue's own
    assert "return h5AafDiagState(" in diag and "REG_DWORD" not in diag
    opn = body_of(glue, "hwcAafOpen(hwcBoardInfo *b,", "\n}")
    i_kill = opn.index("if (h5AafKilled(diagState, diag))")
    assert i_kill < opn.index("h5AafCheckAndSave(") and i_kill < opn.index("h5AafWriteAll(")
    assert i_kill < opn.index("h5Aa8RooksLayout(")
    assert "h5AafDiagShown(" in opn and "Diag\\\\AaFilter=%s " in opn
    assert "is set but is not a 4-byte REG_DWORD" in now(f"{HWC}/hwcaaf.c")


# hwcaaf.c's aafDiagAaFilter, extracted VERBATIM, against a mock registry that follows Win32's
# RegOpenKeyA / RegQueryValueExA (094g final review, 2026-12-16): the kill switch must FAIL
# CLOSED on a value that is there but is not a 4-byte REG_DWORD, or a read that failed with
# anything but not-found. 1addbe8's read counted only an exact REG_DWORD, so `reg add ... /v
# AaFilter /d 0` (a REG_SZ "0") read as absent: the filter ran and the open line said
# "Diag\AaFilter=(absent)0" while the operator believed it killed.
KILL_HARNESS = r'''
#include <stdio.h>
#include <string.h>
#define __WIN32__ 1
typedef unsigned int DWORD; typedef int LONG; typedef unsigned char *LPBYTE;
typedef void *HKEY; typedef DWORD *LPDWORD;
#define HKEY_LOCAL_MACHINE ((HKEY) 0x80000002UL)
#define ERROR_SUCCESS 0
#define ERROR_FILE_NOT_FOUND 2
#define ERROR_ACCESS_DENIED 5
#define ERROR_MORE_DATA 234
#define REG_SZ 1U
#define REG_BINARY 3U
#define REG_DWORD 4U
#define REG_QWORD 11U
#include "h5aafilter.h"
static struct { LONG openErr; int exists; DWORD type; unsigned char data[16]; DWORD size; } M;
static LONG RegOpenKeyA(HKEY r, const char *p, HKEY *h)
{ (void) r; *h = (HKEY) 1; return strcmp(p, "SYSTEM\\CurrentControlSet\\Services\\vcrmp\\Diag") ? 2 : M.openErr; }
static LONG RegCloseKey(HKEY h) { (void) h; return 0; }
static LONG RegQueryValueExA(HKEY h, const char *n, LPDWORD res, LPDWORD type, LPBYTE data, LPDWORD sz)
{
  (void) h; (void) res;
  if (!M.exists || strcmp(n, "AaFilter")) return ERROR_FILE_NOT_FOUND;
  *type = M.type;
  if (M.size > *sz) { *sz = M.size; return ERROR_MORE_DATA; }
  memcpy(data, M.data, M.size); *sz = M.size; return ERROR_SUCCESS;
}
__FUNC__
static void run(const char *what)
{
  unsigned long diag = 1;                       /* hwcAafOpen: unsigned long diag = 1 */
#ifdef NEW_SIG
  unsigned long type = 0, size = 0;
  long oe = 0, qe = 0;
  char f[200];
  int state = aafDiagAaFilter(&diag, &type, &size, &oe, &qe);
  printf("%s | killed=%d | %s\n", what, h5AafKilled(state, diag),
         h5AafDiagShown(f, sizeof f, state, diag, type, size, oe, qe));
#else
  int present = aafDiagAaFilter(&diag);
  printf("%s | killed=%d | %s%lu\n", what, h5AafKilled(present, diag), present ? "" : "(absent)",
         present ? diag : 0UL);
#endif
}
int main(void)
{
  memset(&M, 0, sizeof M); M.exists = 0; run("value absent");
  memset(&M, 0, sizeof M); M.openErr = ERROR_FILE_NOT_FOUND; run("key absent");
  memset(&M, 0, sizeof M); M.exists = 1; M.type = REG_DWORD; M.size = 4; run("REG_DWORD 0");
  memset(&M, 0, sizeof M); M.exists = 1; M.type = REG_DWORD; M.size = 4; M.data[0] = 1; run("REG_DWORD 1");
  memset(&M, 0, sizeof M); M.exists = 1; M.type = REG_SZ; M.size = 2; M.data[0] = '0'; run("REG_SZ 0");
  memset(&M, 0, sizeof M); M.exists = 1; M.type = REG_BINARY; M.size = 4; run("REG_BINARY 0");
  memset(&M, 0, sizeof M); M.exists = 1; M.type = REG_QWORD; M.size = 8; run("REG_QWORD 0");
  memset(&M, 0, sizeof M); M.openErr = ERROR_ACCESS_DENIED; M.exists = 1; M.type = REG_DWORD; M.size = 4;
  run("open denied");
  return 0;
}
'''
KILL_OLD = "1addbe8"            # the quincunx tip before the fail-closed read


def _kill_run(hwcaaf_c, header, tmp):
    start = hwcaaf_c.index("static int\naafDiagAaFilter(")
    func = hwcaaf_c[start:hwcaaf_c.index("\n}\n", start) + 3]
    (tmp / "h5aafilter.h").write_text(header, encoding="latin-1")
    (tmp / "k.c").write_text(KILL_HARNESS.replace("__FUNC__", func), encoding="latin-1")
    new_sig = "aafDiagAaFilter(unsigned long *val)" not in func
    exe = tmp / "k"
    cc = shutil.which("gcc") or shutil.which("cc")
    r = subprocess.run([cc, "-std=gnu11", "-O0", "-Wall", "-Wno-unused-function", "-I", str(tmp),
                        *(["-DNEW_SIG"] if new_sig else []), str(tmp / "k.c"), "-o", str(exe)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    out = subprocess.run([str(exe)], capture_output=True, text=True, check=True).stdout
    return {l.split(" | ")[0]: l.split(" | ")[1:] for l in out.strip().splitlines()}


def test_the_kill_switch_fails_closed_through_the_true_glue(tmp_path):
    need_clone()
    if not (shutil.which("gcc") or shutil.which("cc")):
        pytest.skip("no host C compiler - the kill switch's read was NOT run")
    got = _kill_run(now(f"{HWC}/hwcaaf.c"), now(f"{HWC}/h5aafilter.h"), tmp_path)
    assert got["value absent"] == ["killed=0", "(absent)0"], got
    assert got["key absent"] == ["killed=0", "(absent)0"], got
    assert got["REG_DWORD 0"] == ["killed=1", "0"], got
    assert got["REG_DWORD 1"] == ["killed=0", "1"], got
    for k, what in (("REG_SZ 0", "type 1, 2 bytes, open 0, query 0"), ("REG_BINARY 0", "type 3, 4 bytes"),
                    ("REG_QWORD 0", "type 11, 8 bytes, open 0, query 234"), ("open denied", "open 5")):
        assert got[k][0] == "killed=1" and got[k][1].startswith("UNREADABLE (") and what in got[k][1] \
            and got[k][1].endswith("read as 0, the kill switch"), (k, got[k])
    # the same harness over the read before the fix: the check bites (it failed OPEN)
    c = next((c for c in _clones() if _has_commit(c, KILL_OLD)), None)
    if c is None:
        pytest.skip(f"no clone has {KILL_OLD} - the old read was NOT run")
    show = lambda rel: subprocess.run([GIT, "-C", str(c), "show", f"{KILL_OLD}:{rel}"], capture_output=True,
                                      check=True).stdout.decode("latin-1")
    (tmp_path / "old").mkdir()
    old = _kill_run(show(f"{HWC}/hwcaaf.c"), show(f"{HWC}/h5aafilter.h"), tmp_path / "old")
    assert old["REG_DWORD 0"] == ["killed=1", "0"], old
    for k in ("REG_SZ 0", "REG_BINARY 0", "REG_QWORD 0", "open denied"):
        assert old[k] == ["killed=0", "(absent)0"], (k, old[k])         # allowed, and said "absent"


# ---- (e) the accessor -----------------------------------------------------------------------------
REGS = {"H5AAF_R_PROCCFG": "vidProcCfg", "H5AAF_R_SIZE": "vidScreenSize",
        "H5AAF_R_START": "vidOverlayStartCoords", "H5AAF_R_END": "vidOverlayEndScreenCoord",
        "H5AAF_R_STRIDE": "vidDesktopOverlayStride", "H5AAF_R_DUDXOFS": "vidOverlayDudxOffsetSrcWidth",
        "H5AAF_R_DUDX": "vidOverlayDudx", "H5AAF_R_DVDY": "vidOverlayDvdy",
        "H5AAF_R_DVDYOFS": "vidOverlayDvdyOffset", "H5AAF_R_THOLD": "vidPixelBufThold"}


def test_the_accessor_reads_and_writes_the_right_registers_of_the_right_chip():
    need_clone()
    glue = code_only(now(f"{HWC}/hwcaaf.c"))
    assert "chip ? b->regInfo.slaveIOBase[chip - 1] : b->regInfo.ioMemBase" in glue
    rd = body_of(glue, "aafRd(void *ctx, unsigned long chip, int reg)", "\n}")
    got = dict(re.findall(r"case (H5AAF_R_\w+):\s*return io->(\w+);", rd))
    assert got == REGS, got
    wr = body_of(glue, "aafWr(void *ctx, unsigned long chip, int reg, unsigned long v)", "\n}")
    got = dict(re.findall(r"case (H5AAF_R_\w+):\s*io->(\w+) = v;", wr))
    assert got == {k: v for k, v in REGS.items()
                   if k not in ("H5AAF_R_SIZE", "H5AAF_R_START", "H5AAF_R_END", "H5AAF_R_STRIDE")}, \
        "the accessor writes exactly the five scaler registers and the threshold - never geometry"
    hdr = code_only(now(f"{HWC}/h5aafilter.h"))
    for reg in ("H5AAF_R_SIZE", "H5AAF_R_START", "H5AAF_R_END", "H5AAF_R_STRIDE"):
        assert not re.search(r"h5AafW\([^;]*%s" % reg, hdr), f"the sequence writes {reg}"


# ---- (f) the capability markers --------------------------------------------------------------------
AAF_VARS = ("FX_GLIDE_AA_FILTER", "FX_GLIDE_AA_LOD_BIAS", "FX_GLIDE_AA8_ROOKS")


def caps_text():
    """(file, the blob's text): hwcaaf.c's own hwcAafCaps on this branch; on the
    integration the build's ONE table, gcaps.h's r3dfx_caps_blob (its definition)"""
    if integration():
        rel = f"{SRC}/gcaps.h"
        text = now(rel)
        m = re.search(r"^const char r3dfx_caps_blob\[\]", text, re.M)
        assert m, "gcaps.h does not define r3dfx_caps_blob"
        return rel, text[m.start():text.index(";", m.start())]
    rel = f"{HWC}/hwcaaf.c"
    return rel, body_of(now(rel), "static const char hwcAafCaps[]", ";")


def caps_blob():
    """the header, then this branch's markers (on the integration: its group of the table)"""
    caps = re.findall(r'"\\0(RETRO3DFX_[^"]*)"', caps_text()[1])
    return [c for c in caps if c == "RETRO3DFX_CAPS 1" or any(f":{v}=" in c for v in AAF_VARS)]


def test_the_caps_are_one_nul_separated_blob():
    need_clone()
    caps = caps_blob()
    assert caps[0] == "RETRO3DFX_CAPS 1"
    assert len(caps) == 18, caps
    rel, blob = caps_text()
    allcaps = re.findall(r'"\\0(RETRO3DFX_[^"]*)"', blob)
    assert allcaps.count("RETRO3DFX_CAPS 1") == 1 and allcaps[0] == "RETRO3DFX_CAPS 1", allcaps
    # this branch's group is contiguous, in the order it was declared
    first = allcaps.index(caps[1])
    assert allcaps[first:first + 17] == caps[1:], allcaps
    if integration():
        # hwcaaf.c keeps no table of its own: a second "RETRO3DFX_CAPS 1" in the DLL
        glue = now(f"{HWC}/hwcaaf.c")
        assert "hwcAafCaps" not in code_only(glue) and '"\\0RETRO3DFX' not in glue
        assert '#include "gcaps.h"' in glue and "r3dfx_caps_blob + 1" in code_only(glue)
    for c in caps:
        assert re.fullmatch(r"[A-Za-z0-9_.:=*+\- ]{1,96}", c), c
        if c != "RETRO3DFX_CAPS 1":
            assert re.fullmatch(r"RETRO3DFX_(CAP|DEFAULT):(FX_GLIDE_AA_FILTER|FX_GLIDE_AA_LOD_BIAS|"
                                r"FX_GLIDE_AA8_ROOKS)=[^=]+", c), c
    for var in ("FX_GLIDE_AA_FILTER", "FX_GLIDE_AA_LOD_BIAS", "FX_GLIDE_AA8_ROOKS"):
        assert sum(1 for c in caps if c.startswith(f"RETRO3DFX_DEFAULT:{var}=")) == 1, var
    assert "__attribute__((used))" in blob[:blob.index("=")]


def test_no_other_literal_starts_with_the_prefixes():
    need_clone()
    rel, blob = caps_text()
    for path in sorted((_root() / H5).rglob("*.[ch]")):
        text = path.read_text(encoding="latin-1")
        if path.name == Path(rel).name:
            text = text.replace(blob, "")
        # literals, not comments: gcaps.h's own comment quotes the marker 7889f81 lost
        assert not re.search(r'"RETRO3DFX_(CAP|DEFAULT:)', code_only(text)), path


def test_every_cap_value_is_one_its_parser_knows():
    """compiled and run: each RETRO3DFX_CAP/DEFAULT value through h5aafilter.h"""
    need_clone()
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the cap values were NOT checked")
    checks = []
    for c in caps_blob()[1:]:
        var, val = c.split(":", 1)[1].split("=", 1)
        if val == "*":
            continue
        fn = {"FX_GLIDE_AA_FILTER": "h5AafFilterParse(v, &k)",
              "FX_GLIDE_AA_LOD_BIAS": "h5AafLodParse(v, &k, &q)",
              "FX_GLIDE_AA8_ROOKS": "h5AafOnOff(v, 0, &k)"}[var]
        checks.append(f'  v = "{val}"; k = 0; (void) {fn}; if (!k) {{ printf("unknown %s\\n", v); bad++; }}')
    src = ('#include <stdio.h>\n#include "%s"\nint main(void) {\n  const char *v; int k, bad = 0; long q;\n'
           '%s\n  (void) q; return bad;\n}\n') % (_root() / HWC / "h5aafilter.h", "\n".join(checks))
    with tempfile.TemporaryDirectory() as d:
        c = Path(d) / "caps.c"
        c.write_text(src)
        exe = Path(d) / "caps"
        r = subprocess.run([cc, "-std=c11", "-Wall", str(c), "-o", str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        r = subprocess.run([str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout


# ---- (g) nothing new imported, no C runtime lock in the log ---------------------------------------
def test_the_glue_imports_nothing_new():
    """the deployed glide3x (0fa2da0a) imports _snprintf, getenv, GetLocalTime,
    CreateFileA/FlushFileBuffers/GetModuleHandleA/GetProcAddress,
    RegOpenKeyA/RegQueryValueExA/RegCloseKey - and no strtod, snprintf,
    sscanf, GetFileSize, WriteFile, SetFilePointer, _vsnprintf: the last three
    are resolved through GetProcAddress (tools/pe_compare.py checks the built
    DLL)"""
    need_clone()
    texts = code_only(now(f"{HWC}/hwcaaf.c") + now(f"{SRC}/gaaf.c"))
    hdr = code_only(now(f"{HWC}/h5aafilter.h"))
    for fn in ("strtod", "strtof", "sscanf", "sprintf", "GetFileSize", "SetFilePointer",
               "WriteFile", "_vsnprintf", "vsnprintf", "RegOpenKeyExA", "floor", "ceil", "sqrt",
               "atof"):
        assert not re.search(r"(?<![\w.])%s\s*\(" % fn, texts + hdr), fn
    # snprintf only through H5AAF_SNPRINTF, which is _snprintf on Win32
    assert re.search(r"#if defined\(_WIN32\)\s*\n#\s*define H5AAF_SNPRINTF _snprintf", now(f"{HWC}/h5aafilter.h"))
    assert not re.search(r"(?<![\w_])snprintf\s*\(", texts)


# what the deployed glide3x.dll (0fa2da0a) imports that the glue may call
DEPLOYED_IMPORTS = {
    "RegCloseKey", "RegOpenKeyA", "RegQueryValueExA", "GetLocalTime", "GetCurrentProcessId",
    "CreateFileA", "FlushFileBuffers", "GetLastError", "GetModuleHandleA", "GetProcAddress",
    "OutputDebugStringA", "_snprintf", "getenv", "strcmp", "strlen", "memcpy", "memset"}
# language, macros, and the Glide/minihwc functions the glue calls
NOT_IMPORTS = {
    "if", "for", "while", "switch", "return", "sizeof", "va_start", "va_end", "defined",
    "GETENV", "hwcGetenv", "hwcTrace", "H5AAF_SNPRINTF", "H5AAF_SCREEN_W", "H5AAF_SCREEN_H",
    "H5AAF_COORD_X", "H5AAF_COORD_Y", "AAF_SAME", "__attribute__", "used", "BIT",
    "_grAAOffsetValue", "WINAPI", "__cdecl"}


def test_every_call_the_glue_makes_is_its_own_or_already_imported():
    """an allowlist, not a denylist: any C-library or Win32 call the glue makes
    must be one the deployed DLL imports already (pe_compare.py checks the
    build; this keeps the source honest where the build is not run)"""
    need_clone()
    code = code_only(now(f"{HWC}/hwcaaf.c") + now(f"{SRC}/gaaf.c") + now(f"{HWC}/h5aafilter.h"))
    code = re.sub(r'"(?:\\.|[^"\\])*"', '""', code)          # string literals out
    called = set(re.findall(r"(?<![\w.>])([A-Za-z_]\w*)\s*\(", code))
    own = {c for c in called if re.match(r"(h5Aaf|h5Aa8|h5AaFilter|hwcAaf|aaf|_grAaf|b_|st_)", c)}
    macros = {c for c in called if re.fullmatch(r"[A-Z0-9_]+", c)}        # #defines, casts to them
    ctypes = {"void", "long", "int", "char", "unsigned", "signed", "short", "const", "else",
              "case", "FxU32", "FxI32", "FxBool", "DWORD", "LPBYTE", "HKEY", "BOOL", "HANDLE",
              "size_t"}
    rest = called - own - macros - ctypes - NOT_IMPORTS
    assert rest <= DEPLOYED_IMPORTS, sorted(rest - DEPLOYED_IMPORTS)


def test_the_log_takes_no_c_runtime_lock():
    """review 2026-12-16: hwcRestoreVideo - and so the close's log lines - also
    runs at DLL_PROCESS_DETACH (grGlideShutdown), under the loader lock, after
    ExitProcess killed every other thread wherever it stood; an fopen there
    waits forever on a stream-table lock a killed thread held, and the game
    hangs at exit with SLI/AA still on. So: no stdio in hwcaaf.c at all,
    getenv only where the switches are read (init) and at the open, files
    opened (CreateFileA) only by hwcAafOpen, written with WriteFile resolved
    through GetProcAddress, the line formatted by msvcrt's _vsnprintf (also
    resolved) into a stack buffer."""
    need_clone()
    glue = code_only(now(f"{HWC}/hwcaaf.c"))
    for fn in ("fopen", "fclose", "fprintf", "vfprintf", "fputc", "fwrite", "fflush", "fputs",
               "malloc", "free"):
        assert not re.search(r"(?<![\w.])%s\s*\(" % fn, glue), f"hwcaaf.c calls {fn}"
    # getenv: the switches' read at init and the ICD-bias note at the open - never the log
    getenvs = [m.start() for m in re.finditer(r"(?<![\w.])getenv\s*\(", glue)]
    env_body = body_of(glue, "hwcAafEnv(void)\n{", "\n}")
    opn = body_of(glue, "hwcAafOpen(hwcBoardInfo *b,", "\n}")
    assert len(getenvs) == 2, getenvs
    assert 'getenv("RETRO_GLIDE_MAPLOG")' in env_body and 'getenv("RETROGL_AA_LOD_BIAS")' in opn
    # CreateFileA in exactly one helper, called only from aafLogFiles, called only from hwcAafOpen
    assert len(re.findall(r"(?<![\w.])CreateFileA\s*\(", glue)) == 1
    assert "CreateFileA(" in body_of(glue, "aafOpenAppend(const char *path)", "\n}")
    assert len(re.findall(r"(?<![\w.])aafOpenAppend\s*\(", glue)) == 3      # definition + 2 calls
    files = body_of(glue, "aafLogFiles(void)\n{", "\n}")
    assert files.count("aafOpenAppend(") == 2
    assert len(re.findall(r"(?<![\w.])aafLogFiles\s*\(", glue)) == 2          # definition + 1 call
    assert "aafLogFiles();" in opn and opn.index("aafLogFiles();") < opn.index("aafLogCapsOnce();")
    # WriteFile / SetFilePointer / _vsnprintf: resolved, never imported
    api = body_of(now(f"{HWC}/hwcaaf.c"), "aafApi(void)\n{", "\n}")
    for name, dll in (("WriteFile", "kernel32.dll"), ("SetFilePointer", "kernel32.dll"),
                      ("_vsnprintf", "msvcrt.dll")):
        assert f'GetProcAddress(m, "{name}")' in api, name
        assert f'GetModuleHandleA("{dll}")' in api, dll
    put = body_of(glue, "aafPut(HANDLE h, const char *p, DWORD n, int flush)", "\n}")
    assert "aafSeek(h, 0, NULL, FILE_END)" in put and "aafWrite(h, p, n, &done, NULL)" in put
    assert put.index("aafWrite(") < put.index("FlushFileBuffers(h)")
    emit = body_of(glue, "aafEmit(int flush, const char *fmt, va_list ap)", "\n}")
    assert "aafVsn(line + pre, sizeof line - pre - 3, fmt, ap);" in emit
    assert "line[sizeof line - 3] = '\\0';" in emit, "the _vsnprintf cut-short case is terminated"
    log = body_of(glue, "aafLogV(int flush, const char *fmt, va_list ap)", "\n}")
    assert log.index("if (!hwcAafOn") < log.index("aafEmit("), "nothing is written while unset"


def test_the_log_also_goes_where_glides_other_opt_in_lines_go():
    """RETRO_GLIDE_MAPLOG (process environment, as minihwc.c hwcLogLine reads
    it - read once, at init), prefixed "aaf: " - the bench's all-ours titles
    set it; never the same file twice (Windows paths: case does not count)"""
    need_clone()
    glue = code_only(now(f"{HWC}/hwcaaf.c"))
    env = body_of(glue, "hwcAafEnv(void)\n{", "\n}")
    assert 'aafCopy(aafMapPath, sizeof aafMapPath, getenv("RETRO_GLIDE_MAPLOG"));' in env
    assert "aafSamePath(aafMapPath, aafLogPath)" in env
    emit = body_of(glue, "aafEmit(int flush, const char *fmt, va_list ap)", "\n}")
    assert 'aafPut(aafMapH, "aaf: ", 5, 0);' in emit
    same = body_of(glue, "aafSamePath(const char *a, const char *b)", "\n}")
    assert "'A'" in same and "'/'" in same


def test_the_register_writes_are_bracketed_by_flushed_log_lines():
    """review 2026-12-16 (the major: a hard freeze in a filter round): before
    and after each chip's register writes the AA log gets a line pushed to the
    disk with FlushFileBuffers - so with no FX_GLIDE_TRACE its last line still
    names the chip being written; the sequence calls the step on every write
    path (open, close, the first toggles - test_h5_aafilter.c counts them)"""
    need_clone()
    glue = code_only(now(f"{HWC}/hwcaaf.c"))
    step = body_of(glue, "aafTraceStep(void *ctx, const char *step, unsigned long chip, unsigned long val)",
                   "\n}")
    assert step.index("aafLogFlushed(") < step.index("hwcTrace(")
    flushed = body_of(glue, "aafLogFlushed(const char *fmt, ...)", "\n}")
    assert "aafLogV(1, fmt, ap);" in flushed
    io = body_of(glue, "aafIoOf(hwcBoardInfo *b)", "\n}")
    assert "io.trace = aafTraceStep;" in io
    hdr = code_only(now(f"{HWC}/h5aafilter.h"))
    wchip = body_of(hdr, "h5AafWriteChip(const h5AafIo *io, h5AafState *st, unsigned long c, unsigned long pulse)", "\n}")
    rchip = body_of(hdr, "h5AafRestoreChip(const h5AafIo *io, h5AafState *st, unsigned long c)", "\n}")
    for body in (wchip, rchip):
        first_w = body.index("h5AafW(")
        assert body.index("io->trace(") < first_w, "a step BEFORE the first write"
        assert body.rindex("io->trace(") > body.rindex("h5AafW("), "and one after the last"


# ---- (c) again: every live exit of the open after the hook restores the video ---------------------
# glide3x/h5/glide3/src/Makefile.mingw CDEFS for a release h5 build (as test_h5_glide_trace.py)
CDEFS = ("-D__WIN32__ -DFX_DLL_ENABLE -DHWC_ACCESS_DDRAW=1 -DHWC_EXT_INIT=1 -DGLIDE_ALT_TAB=1 "
         "-DBETA=1 -DHWC_MINIVDD_HACK=1 -DWIN40COMPAT=1 -DWINXP_ALT_TAB_FIX=1 "
         "-DWINXP_SAFER_ALT_TAB_FIX=1 -DNEED_MSGFILE_ASSIGN -UWINNT -DGLIDE3 -DGLIDE3_ALPHA "
         "-DGLIDE_HW_TRI_SETUP=1 -DGLIDE_INIT_HWC -DGLIDE_PACKED_RGB=0 "
         "-DGLIDE_PACKET3_TRI_SETUP=1 -DGLIDE_TRI_CULLING=1 -DUSE_PACKET_FIFO=1 "
         "-DGLIDE_CHECK_CONTEXT -DH3 -DFX_GLIDE_H5_CSIM=1 -DFX_GLIDE_NAPALM=1 "
         "-DGLIDE_PLUG -DGLIDE_SPLASH -DGLIDE_USE_C_TRISETUP").split()


@functools.lru_cache(maxsize=None)
def _open_after_hook():
    """grSstWinOpenExt as the h5 build compiles it, from the AAF hook to its end"""
    need_clone()
    if not I686:
        pytest.skip("no i686-w64-mingw32-gcc - the open's exits were NOT checked on the "
                    "preprocessed source")
    root = _root()
    src = root / SRC
    sw = root / "swlibs"
    r = subprocess.run([I686, "-E", "-P", "-m32", *CDEFS, "-I.", "-I../../incsrc", "-I../../minihwc",
                        f"-I{sw}/fxmisc", f"-I{sw}/newpci/pcilib", f"-I{sw}/fxmemmap",
                        f"-I{sw}/texus2/lib", "gsst.c"], cwd=src, capture_output=True, text=True,
                       timeout=600)
    assert r.returncode == 0, r.stderr[-2000:]
    text = r.stdout
    hook = text.index("if (hwcAafOn) _grAafOpen(gc);")
    # the function's end: brace-match from the hook's enclosing body (the hook
    # sits one block deep: count from the function's opening brace)
    start = text.rindex("grSstWinOpenExt(", 0, hook)
    o = text.index("{", start)
    depth = 0
    for i in range(o, len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return text[hook:i + 1]
    raise AssertionError("unbalanced braces in the preprocessed grSstWinOpenExt")


def _exits_without_restore(segment):
    """every `return` after the hook but the function's last (its success
    path) must have a hwcRestoreVideo( since the previous return"""
    rets = [m.start() for m in re.finditer(r"\breturn\b", segment)]
    bad, prev = [], 0
    for r in rets[:-1]:
        if "hwcRestoreVideo(" not in segment[prev:r]:
            bad.append(segment[max(prev, r - 200):r + 20].strip())
        prev = r
    return rets, bad


def test_every_exit_of_the_open_after_the_hook_restores_the_video():
    """review 2026-12-16 claimed four failure exits after _grAafOpen (gsst.c
    hwcAllocBuffers, fxHalGetDeviceInfo, fxHalInitCmdFifo) return without
    hwcRestoreVideo, leaving the filter on. They sit in `#elif defined(
    GLIDE_INIT_HAL )` and `#else /* !defined( USE_PACKET_FIFO ) */`, which the
    h5 build (GLIDE_INIT_HWC, USE_PACKET_FIFO=1) does not compile. Every exit
    it DOES compile goes through hwcRestoreVideo - and so through
    hwcAafRestore. Checked on the preprocessed source, so a new exit cannot
    slip past it."""
    seg = _open_after_hook()
    rets, bad = _exits_without_restore(seg)
    assert len(rets) >= 4, f"expected the failure exits and the success return, found {len(rets)}"
    assert re.search(r"return\s+retVal\s*;\s*\}\s*$", seg), "the last return is the success path"
    assert not bad, "an exit after the AAF hook skips hwcRestoreVideo:\n" + "\n---\n".join(bad)
    # the check bites: drop the first hwcRestoreVideo after the hook
    i = seg.index("hwcRestoreVideo(")
    mutated = seg[:i] + "hwcRestoreNothing(" + seg[i + len("hwcRestoreVideo("):]
    assert _exits_without_restore(mutated)[1], "the check does not see a missing restore"


# ---- (h) the hardware anchors -----------------------------------------------------------------------
def test_the_traced_row11_words_and_vidproccfg_are_124s():
    assert TRACE.is_file(), f"the trace evidence is missing: {TRACE}"
    with gzip.open(TRACE, "rt", errors="replace") as f:
        text = f.read()
    idx = re.search(r"sampleOffsetIndex reg=\w+ val=([0-9a-f]{8})", text)
    assert idx and int(idx.group(1), 16) == 11, "a row-11 (4 chips, 4x) session"
    words = re.findall(r"aaCtrl: fifo write \(reg=chip\) reg=0000000([0-3]) val=([0-9a-f]{8})", text)[:4]
    assert [int(c) for c, _ in words] == [0, 1, 2, 3]
    native = NATIVE.read_text(encoding="latin-1")
    table = native.split("AA_TRACED_ROW11[4] = {", 1)[1].split("};", 1)[0]
    assert [int(w, 16) for w in re.findall(r"0x([0-9a-f]+)UL", table)] == [int(w, 16) for _, w in words]
    vpc = re.search(r"video regs: io store vidProcCfg reg=0000005c val=([0-9a-f]{8})", text)
    assert vpc and f"#define CFG0 0x{vpc.group(1)}UL" in native


# ---- the design note --------------------------------------------------------------------------------
def test_the_design_note_says_how_to_test_it():
    assert NOTE.is_file(), "voodoo-cleanroom/docs/research/doom3-v5/impl-quincunx.md is missing"
    text = NOTE.read_text(encoding="utf-8")
    for word in ("FX_GLIDE_AA_FILTER", "qx_sharp", "qx_smooth", "FX_GLIDE_AA_LOD_BIAS",
                 "FX_GLIDE_AA8_ROOKS", "Diag\\AaFilter", "C:\\glideaa.log", "SSTH3_SLI_AA_CONFIGURATION",
                 "safe-reboot", "SliAA", "Hardware test plan", "Risks",
                 # review 2026-12-16: the first filter rounds attended, the freeze named,
                 # the switches through the round tool (never a glide key)
                 "--attended", "--filter-proven", "hard freeze", "--aaf", "FX_GLIDE_TRACE=2",
                 "PULSE", "BOARD STATE CHANGED"):
        assert word in text, word
    assert "Unattended is fine" not in text


# ---- the live read-back: vcrctl aafilter ----------------------------------------------------------------
VCRCTL = ROOT / "voodoo-cleanroom/vcr-kmd/tools/vcrctl.c"


def test_vcrctl_aafilter_reads_every_chip_through_glides_mappings():
    text = VCRCTL.read_text(encoding="latin-1")
    assert '#include "vcr_aafilter.h"' in text
    assert 'else if (!strcmp(cmd, "aafilter"))\n        rc = cmd_aafilter();' in text
    assert "aafilter               any driver:" in text, "documented in the usage text"
    body = code_only(body_of(text, "static int cmd_aafilter(void)", "\n}\n"))
    assert "hwc_open(&st, 0)" in body and "VCR_HWC_GET_SLAVE_REGS" in body
    assert body.rstrip().endswith("return 0;") and "hwc_close();" in body
    assert "vcr_aaf_decode(cfg, size, dudx, dudxofs, dvdy, dvdyofs, &a);" in body
    for reg in ("VCR_R_VIDPROCCFG", "VCR_R_VIDSCREENSIZE", "VCR_R_VIDOVERLAYDUDX",
                "VCR_R_VIDOVERLAYDUDXOFFSETSRCWIDTH", "VCR_R_VIDOVERLAYDVDY",
                "VCR_R_VIDOVERLAYDVDYOFFSET"):
        assert f"*(volatile ULONG *)(b + {reg})" in body, reg
    # reads only: nothing is ever stored through the mapping, no PCI write
    assert not re.search(r"\*\(volatile ULONG \*\)\([^)]*\)\s*=[^=]", body)
    assert "op.write" not in body and "VCR_ESC_REG" not in body


def test_vcr_kmd_register_offsets_are_glides():
    """the offsets vcrctl reads at are the SstIORegs members the glue writes"""
    need_clone()
    regs = (ROOT / "voodoo-cleanroom/vcr-kmd/include/vcr_regs.h").read_text(encoding="latin-1")
    h3 = now(f"{H5}/incsrc/h3regs.h")
    io = h3[h3.index("typedef volatile struct sstioregs"):h3.index("} SstIORegs;")]
    off, members = 0, {}
    for m in re.finditer(r"FxU32\s+(\w+)(\[(\d+)\])?;", io):
        members[m.group(1)] = off
        off += 4 * (int(m.group(3)) if m.group(3) else 1)
    for vcr, glide in (("VCR_R_VIDPROCCFG", "vidProcCfg"), ("VCR_R_VIDSCREENSIZE", "vidScreenSize"),
                       ("VCR_R_VIDOVERLAYDUDX", "vidOverlayDudx"),
                       ("VCR_R_VIDOVERLAYDUDXOFFSETSRCWIDTH", "vidOverlayDudxOffsetSrcWidth"),
                       ("VCR_R_VIDOVERLAYDVDY", "vidOverlayDvdy"),
                       ("VCR_R_VIDOVERLAYDVDYOFFSET", "vidOverlayDvdyOffset"),
                       ("VCR_R_VIDPIXELBUFTHOLD", "vidPixelBufThold"),
                       ("VCR_R_VIDDESKTOPOVERLAYSTRIDE", "vidDesktopOverlayStride")):
        m = re.search(r"#define\s+%s\s+0x([0-9a-f]+)" % vcr, regs)
        assert m and int(m.group(1), 16) == members[glide], (vcr, glide)
