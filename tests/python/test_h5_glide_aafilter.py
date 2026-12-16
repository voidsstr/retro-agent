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
      the fullscreen grBufferSwap; the LOD bias inside grTexLodBiasValue;
  (d) the switches are read with hwcGetenv (environment, HKCU, HKLM glide key)
      like every Glide switch; the kill switch is HKLM ...\\vcrmp\\Diag
      AaFilter (REG_DWORD 0);
  (e) the register accessor maps every register to its SstIORegs member, the
      slaves through slaveIOBase[chip - 1], and has no write case for a
      geometry register;
  (f) the capability markers (RETRO3DFX_CAPS) are one NUL-separated blob, each
      a value its parser knows (compiled and run here), and no other literal
      of the fork starts with the prefixes;
  (g) the glue calls nothing the deployed DLL does not import already;
  (h) the stock row-11 words the native test anchors to are the ones .124's
      Glide traced (FX_GLIDE_TRACE=2) in a 4-chip 4x Quake II session, as is
      the vidProcCfg its mock board starts from.

Reads the fork clone under voodoo-cleanroom/build/ (gitignored; the main
tree's when a worktree has none) and SKIPS loudly when no clone carries
h5aafilter.h or git cannot show 104fa84.
"""
import gzip
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CRS = (ROOT / "voodoo-cleanroom", Path("/home/voidsstr/development/retro-agent/voodoo-cleanroom"))
H5 = "glide3x/h5"
SRC = f"{H5}/glide3/src"
HWC = f"{H5}/minihwc"
PIN = ROOT / "tests/native/h5aafilter_pin.h"
NATIVE = ROOT / "tests/native/test_h5_aafilter.c"
BASE = "104fa84"
MARK = "/* [retro3dfx AAF] */"
TRACE = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/glidelab/aa_vendor_0930/q2aa4x.trace.gz"
NOTE = ROOT / "voodoo-cleanroom/docs/research/doom3-v5/impl-quincunx.md"

CLONE = next((p / "build/retro3dfx-glide" for p in CRS
              if (p / "build/retro3dfx-glide" / HWC / "h5aafilter.h").is_file()), None)

# every hook: (file, the marked code, how many, the function it must sit in)
HOOKS = [
    (f"{SRC}/gpci.c", "hwcAafEnv();", 1, "_GlideInitEnvironment"),
    (f"{SRC}/gsst.c", "if (hwcAafOn) _grAafOpen(gc);", 1, "grSstWinOpenExt"),
    (f"{SRC}/gsst.c", "if (hwcAafOn) _grAafClose(gc);", 1, "grSstWinClose"),
    (f"{SRC}/gglide.c", "if (hwcAafOn) _grAafSwap(gc);", 1, "grBufferSwap"),
    (f"{SRC}/gtex.c", "if (_grAafLodAdd && gc->grPixelSample > 1) lodBias += _grAafLodAdd;", 1,
     "grTexLodBiasValue"),
    (f"{HWC}/minihwc.c", 'if (hwcAafOn) hwcAafRestore(bInfo, "close");', 1, "hwcRestoreVideo"),
    (f"{HWC}/minihwc.c", 'if (hwcAafOn) hwcAafRestoreSkipped(bInfo, "the board never went idle");',
     1, "hwcRestoreVideo"),
]
EDITED = [f"{SRC}/gpci.c", f"{SRC}/gsst.c", f"{SRC}/gglide.c", f"{SRC}/gtex.c",
          f"{SRC}/fxglide.h", f"{HWC}/minihwc.c"]
GUARDED = [
    re.compile(r"\s*if \(hwcAafOn\) _grAaf\w+\(gc\);"),
    re.compile(r'\s*if \(hwcAafOn\) hwcAafRestore(Skipped)?\(bInfo, "[^"]+"\);'),
    re.compile(r"\s*if \(_grAafLodAdd && gc->grPixelSample > 1\) lodBias \+= _grAafLodAdd;"),
]
DECLS = [
    re.compile(r"/\* FX_GLIDE_AA_FILTER / FX_GLIDE_AA_LOD_BIAS / FX_GLIDE_AA8_ROOKS: .*\*/"),
    re.compile(r"extern FxU32 hwcAafOn;"),
    re.compile(r"extern FxI32 _grAafLodAdd;"),
    re.compile(r"void\s+(hwcAafEnv\(void\)|_grAaf(Open|Close|Swap)\(GrGC \*gc\));"),
]
FUNC_RE = re.compile(r"^(?:GR_\w*ENTRY\((\w+)|(?:FxBool|void|static \w+|FxU32)\s*\n?(\w+)\s*\(|"
                     r"(\w+)\((?:hwcBoardInfo|void|GrGC)|(_GlideInitEnvironment)\(|DllMain\()")


def need_clone():
    if CLONE is None:
        pytest.skip("no retro3dfx-glide clone carrying minihwc/h5aafilter.h (fork branch "
                    "retro3dfx-quincunx) - the FX_GLIDE_AA_FILTER hooks were NOT checked")


def base(rel):
    r = subprocess.run(["git", "-C", str(CLONE), "show", f"{BASE}:{rel}"], capture_output=True)
    if r.returncode != 0:
        pytest.skip(f"git cannot show {BASE}:{rel} in {CLONE} - the off path was NOT checked")
    return r.stdout.decode("latin-1")


def now(rel):
    return (CLONE / rel).read_text(encoding="latin-1")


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
    assert PIN.read_bytes() == (CLONE / HWC / "h5aafilter.h").read_bytes(), (
        "tests/native/h5aafilter_pin.h differs from the fork's minihwc/h5aafilter.h - copy it over")


# ---- (b) off is the old code ------------------------------------------------------------
@pytest.mark.parametrize("rel", EDITED)
def test_off_is_104fa84_call_for_call(rel):
    need_clone()
    new = now(rel)
    old = base(rel)
    lines = new.split("\n")
    kept = [l for l in lines if MARK not in l]
    assert "\n".join(kept) == old, f"{rel}: outside the marked lines it is not {BASE}'s file"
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
    assert added == ["\tgaaf.o \\", "\t../../minihwc/hwcaaf.o \\"], added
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
    # it runs before grSstWinClose's own context check: gc is read only once it is Glide's
    assert close.index("gc >= _GlideRoot.GCs && gc <= _GlideRoot.GCs + MAX_NUM_SST") < \
        close.index("gc->open")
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
    diag = body_of(glue, "aafDiagAaFilter(unsigned long *val)", "\n}")
    assert 'RegOpenKeyA(HKEY_LOCAL_MACHINE, "SYSTEM\\\\CurrentControlSet\\\\Services\\\\vcrmp\\\\Diag", &h)' in diag
    assert 'RegQueryValueExA(h, "AaFilter"' in diag and "type == REG_DWORD" in diag
    opn = body_of(glue, "hwcAafOpen(hwcBoardInfo *b,", "\n}")
    i_kill = opn.index("if (h5AafKilled(diagPresent, diag))")
    assert i_kill < opn.index("h5AafCheckAndSave(") and i_kill < opn.index("h5AafWriteAll(")
    assert i_kill < opn.index("h5Aa8RooksLayout(")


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
def caps_blob():
    glue = now(f"{HWC}/hwcaaf.c")
    blob = body_of(glue, "static const char hwcAafCaps[]", ";")
    return re.findall(r'"\\0(RETRO3DFX_[^"]*)"', blob)


def test_the_caps_are_one_nul_separated_blob():
    need_clone()
    caps = caps_blob()
    assert caps[0] == "RETRO3DFX_CAPS 1"
    assert len(caps) == 18, caps
    for c in caps:
        assert re.fullmatch(r"[A-Za-z0-9_.:=*+\- ]{1,96}", c), c
        if c != "RETRO3DFX_CAPS 1":
            assert re.fullmatch(r"RETRO3DFX_(CAP|DEFAULT):(FX_GLIDE_AA_FILTER|FX_GLIDE_AA_LOD_BIAS|"
                                r"FX_GLIDE_AA8_ROOKS)=[^=]+", c), c
    for var in ("FX_GLIDE_AA_FILTER", "FX_GLIDE_AA_LOD_BIAS", "FX_GLIDE_AA8_ROOKS"):
        assert sum(1 for c in caps if c.startswith(f"RETRO3DFX_DEFAULT:{var}=")) == 1, var
    assert "__attribute__((used))" in body_of(now(f"{HWC}/hwcaaf.c"), "static const char hwcAafCaps[]", "=")


def test_no_other_literal_starts_with_the_prefixes():
    need_clone()
    for path in sorted((CLONE / H5).rglob("*.[ch]")):
        text = path.read_text(encoding="latin-1")
        if path.name == "hwcaaf.c":
            text = text.replace(body_of(text, "static const char hwcAafCaps[]", ";"), "")
        assert not re.search(r'"RETRO3DFX_(CAP|DEFAULT:)', text), path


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
           '%s\n  (void) q; return bad;\n}\n') % (CLONE / HWC / "h5aafilter.h", "\n".join(checks))
    with tempfile.TemporaryDirectory() as d:
        c = Path(d) / "caps.c"
        c.write_text(src)
        exe = Path(d) / "caps"
        r = subprocess.run([cc, "-std=c11", "-Wall", str(c), "-o", str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
        r = subprocess.run([str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout


# ---- (g) nothing new imported ----------------------------------------------------------------------
def test_the_glue_imports_nothing_new():
    """the deployed glide3x (0fa2da0a) imports _snprintf, vfprintf, fopen, getenv,
    GetLocalTime, RegOpenKeyA/RegQueryValueExA/RegCloseKey - and no strtod,
    snprintf, sscanf, GetFileSize (tools/pe_compare.py checks the built DLL)"""
    need_clone()
    texts = code_only(now(f"{HWC}/hwcaaf.c") + now(f"{SRC}/gaaf.c"))
    hdr = code_only(now(f"{HWC}/h5aafilter.h"))
    for fn in ("strtod", "strtof", "sscanf", "sprintf", "GetFileSize", "SetFilePointer",
               "RegOpenKeyExA", "floor", "ceil", "sqrt", "atof"):
        assert not re.search(r"(?<![\w.])%s\s*\(" % fn, texts + hdr), fn
    # snprintf only through H5AAF_SNPRINTF, which is _snprintf on Win32
    assert re.search(r"#if defined\(_WIN32\)\s*\n#\s*define H5AAF_SNPRINTF _snprintf", now(f"{HWC}/h5aafilter.h"))
    assert not re.search(r"(?<![\w_])snprintf\s*\(", texts)


# what the deployed glide3x.dll (0fa2da0a) imports that the glue may call
DEPLOYED_IMPORTS = {
    "RegCloseKey", "RegOpenKeyA", "RegQueryValueExA", "GetLocalTime", "GetCurrentProcessId",
    "_snprintf", "fopen", "fclose", "fprintf", "fputc", "fwrite", "vfprintf", "getenv",
    "strcmp", "strlen", "memcpy", "memset"}
# language, macros, and the Glide/minihwc functions the glue calls
NOT_IMPORTS = {
    "if", "for", "while", "switch", "return", "sizeof", "va_start", "va_end", "defined",
    "GETENV", "hwcGetenv", "hwcTrace", "H5AAF_SNPRINTF", "H5AAF_SCREEN_W", "H5AAF_SCREEN_H",
    "H5AAF_COORD_X", "H5AAF_COORD_Y", "AAF_SAME", "__attribute__", "used", "BIT"}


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
              "case", "FxU32", "FxI32", "FxBool", "DWORD", "LPBYTE", "HKEY"}
    rest = called - own - macros - ctypes - NOT_IMPORTS
    assert rest <= DEPLOYED_IMPORTS, sorted(rest - DEPLOYED_IMPORTS)


def test_the_log_also_goes_where_glides_other_opt_in_lines_go():
    """RETRO_GLIDE_MAPLOG (process environment, as minihwc.c hwcLogLine reads
    it), prefixed "aaf: " - the bench's all-ours titles set it"""
    need_clone()
    log = code_only(body_of(now(f"{HWC}/hwcaaf.c"), "hwcAafLog(const char *fmt, ...)", "\n}\n"))
    assert 'maplog = getenv("RETRO_GLIDE_MAPLOG");' in log
    assert 'fwrite("aaf: ", 1, 5, f);' in log
    assert "strcmp(maplog, aafLogPath) != 0" in log, "never the same file twice"
    assert log.index("if (!hwcAafOn") < log.index("fopen("), "nothing is written while the switches are unset"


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
                 "safe-reboot", "SliAA", "Hardware test plan", "Risks"):
        assert word in text, word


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
