"""The recording fake glide3x hashes the Glide STATE each draw sees, and the Wine
runner's one allowed state difference is narrow (clean-room lane, ICD 0.1.94
evidence tools: voodoo-cleanroom/tools/glide3rec_gen.py, tnlreuse_wine.sh).

REVIEW FINDING (2026-12-16, minor, reuse track): the off-box evidence that
0.1.94's skip-before-setup reorder changed nothing ("the identical stream as the
r10 release, RETROGL_DOT3=skip included") came from a recorder that hashed only
the VERTICES - every state call reached a no-op - so a stale state left by a
dropped draw could not have shown. The recorder now keeps a second hash of the
effective Glide state (stubrec_state), and the runner compares it. Against r10
one difference is expected - the dropped paletted normal map's palette is no
longer downloaded - and the runner accepts it ONLY where no draw can sample it.
A comparison that accepts too much would certify exactly the defect it exists to
find, so here:

  (a) the generator emits the state recorder for the ICD's real imports: every
      state call the ICD imports is recorded (per TMU where it takes one), the
      texture source by format and LODs and never by its address, the palettes
      and the fog table by content, a per-draw dump on request; and it builds
      (mingw, when present) exporting stubrec_report and stubrec_state;
  (b) the runner's palette exception (its own code, extracted from the script):
      a palette-only difference at draws with no paletted texture source is
      accepted; a palette difference while a source is paletted, any other
      state difference, a draw-count mismatch or no difference at all are not.
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "voodoo-cleanroom" / "tools"
GEN = TOOLS / "glide3rec_gen.py"
RUNNER = TOOLS / "tnlreuse_wine.sh"
ICD = ROOT / "voodoo-cleanroom/vcr-kmd/evidence/tnlreuse_1216/opengl32_retail_v0.1.94_tnlreuse_dfce8fe3.dll"


@pytest.fixture(scope="module")
def generated(tmp_path_factory):
    if not shutil.which("i686-w64-mingw32-objdump"):
        pytest.skip("no i686-w64-mingw32-objdump - the recorder generator checks did NOT run")
    assert ICD.is_file(), f"{ICD} is committed with this test - it is gone"
    out = tmp_path_factory.mktemp("glide3rec")
    r = subprocess.run(["python3", "-I", str(GEN), str(ICD), str(out)], capture_output=True,
                       text=True, timeout=300)
    assert r.returncode == 0, r.stderr
    return out


def _imports():
    dump = subprocess.run(["i686-w64-mingw32-objdump", "-p", str(ICD)], capture_output=True,
                          text=True, check=True, timeout=300).stdout
    names, dll = set(), None
    for line in dump.splitlines():
        m = re.match(r"\s*DLL Name:\s*(\S+)", line)
        if m:
            dll = m.group(1).lower()
            continue
        m = re.match(r"\s*[0-9a-f]+\s+<none>\s+[0-9a-f]+\s+_(g[ru]\w+)@\d+\s*$", line)
        if m and dll == "glide3x.dll":
            names.add(m.group(1))
    return names


def test_every_imported_state_call_is_recorded(generated):
    src = (generated / "glide3rec.c").read_text()
    ids = dict(ln.split(" ", 1)[::-1] for ln in (generated / "glide3rec_ids.txt").read_text()
               .splitlines() if not ln.split(" ", 1)[1].startswith(("grEnable", "palette")))
    state_calls = {"grAlphaBlendFunction", "grAlphaCombine", "grAlphaTestFunction",
                   "grAlphaTestReferenceValue", "grClipWindow", "grColorCombine", "grColorMask",
                   "grConstantColorValue", "grCoordinateSpace", "grCullMode", "grDepthBiasLevel",
                   "grDepthBufferFunction", "grDepthBufferMode", "grDepthMask", "grDitherMode",
                   "grFogColorValue", "grFogMode", "grRenderBuffer", "grLfbWriteColorFormat",
                   "grTexNCCTable", "grTexCombine", "grTexClampMode", "grTexFilterMode",
                   "grTexMipMapMode", "grTexLodBiasValue"}
    imported = _imports()
    assert state_calls <= imported, sorted(state_calls - imported)
    for fn in sorted(state_calls):
        m = re.search(r"int __stdcall %s\(([^)]*)\) \{ int a\[\d+\] = \{[^}]*\}; st_set\((\d+), (a0|0),"
                      % fn, src)
        assert m, f"{fn} is not recorded as state"
        assert ids[fn] == m.group(2), f"{fn}: its id is not the one glide3rec_ids.txt names"
        per_tmu = fn.startswith("grTex") and fn != "grTexNCCTable"
        assert (m.group(3) == "a0") == per_tmu, f"{fn}: keyed by TMU = {per_tmu}"
    for ext in ("grStencilFuncExt", "grStencilOpExt", "grColorCombineExt", "grAlphaCombineExt",
                "grTexColorCombineExt", "grTexAlphaCombineExt", "grConstantColorValueExt",
                "grAlphaBlendFunctionExt", "grColorMaskExt"):
        assert re.search(r'\{ "%s", \(void \*\) r_%s \}' % (ext, ext), src), \
            f"the Napalm proc {ext} must hand grGetProcAddress a RECORDING stub"
    for fn in ("grEnable", "grDisable"):
        assert re.search(r"int __stdcall %s\(int a0\) \{ int v = [01]; st_set\(800, a0, 1, &v\);" % fn, src)
    tex = re.search(r"int __stdcall grTexSource\(int a0, int a1, int a2, int a3\) \{(.*?)\}\n", src)
    assert tex and "(void) a1;" in tex.group(1) and "a[4] = i ? i[3] : -1;" in tex.group(1), \
        "the texture source is recorded by format and LODs, never by its address (a1)"
    assert "pal_note(a0, 0, 255, (const unsigned *) a1)" in src, "a palette by its content"
    assert "pal_note(a0, a2, a3, (const unsigned *) a1)" in src, "a partial palette by content"
    assert re.search(r"grFogTable\(int a0\) \{ if \(a0\) \{ unsigned long long x = fnv\(", src)
    assert re.search(r"static void call\(int kind, int mode, int count\)\n\{\n   int w\[3\];\n"
                     r"   snap\(\);", src), "the state must be folded in before EVERY draw call"
    assert 'getenv("GLIDE3REC_DUMP")' in src
    assert "stubrec_state" in (generated / "glide3x.def").read_text()


def test_the_recorder_builds_and_exports_both_hashes(generated):
    cc = shutil.which("i686-w64-mingw32-gcc")
    if not cc:
        pytest.skip("no i686-w64-mingw32-gcc - the recorder build check did NOT run")
    dll = generated / "glide3x.dll"
    r = subprocess.run([cc, "-shared", "-O1", "-Wall", "-Werror", "-Wno-unused-parameter", "-o",
                        str(dll), str(generated / "glide3rec.c"), str(generated / "glide3x.def")],
                       capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    exp = subprocess.run(["i686-w64-mingw32-objdump", "-p", str(dll)], capture_output=True,
                         text=True, check=True, timeout=300).stdout
    for name in ("stubrec_report", "stubrec_state"):      # "[  67] +base[  68]  0043 <name>"
        assert re.search(r"^\s*\[\s*\d+\].*\s%s$" % name, exp, re.M), f"{name} is not exported"


# ---- (b) the runner's palette exception ------------------------------------------
def _analysis():
    """The dump reader and palette_only() from tnlreuse_wine.sh's own Python."""
    text = RUNNER.read_text()
    body = text.split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
    return body[body.index("PAL_IDS, SRC_ID = "):body.index('same("v3off", ["v3on", "v3d3"]')]


IDS = "1 grTexCombine\n9 grAlphaBlendFunction\n38 grTexSource\n902 palette GR_TEXTABLE_PALETTE (content hash)\n"


def _draw(n, src_fmt=0x12, pal=None, blend="4 0 0 4"):
    e = "draw %d: [1/0 0 1 1 0 0 0 0] [9/0 %s] [38/0 3 4 4 0 %x]" % (n, blend, src_fmt)
    if pal:
        e += " [902/0 %s]" % pal
    return e


def _palette_only(tmp_path, a_lines, b_lines):
    files = {"glide3rec_ids.txt": IDS, "a.dump": "\n".join(a_lines) + "\n",
             "b.dump": "\n".join(b_lines) + "\n"}
    for k, v in files.items():
        (tmp_path / k).write_text(v)
    g = {"re": re, "lines": [], "read": lambda n: (tmp_path / n).read_text()
         if (tmp_path / n).exists() else ""}
    exec(_analysis(), g)
    return g["palette_only"]("a", "b"), g["lines"]


def test_a_palette_nobody_samples_is_accepted(tmp_path):
    a = [_draw(1), _draw(2), _draw(3)]
    b = [_draw(1), _draw(2, pal="11 22"), _draw(3, pal="11 22")]
    why, _ = _palette_only(tmp_path, a, b)
    assert why and "the palette alone, at 2 of 3 draws (draws 2-3)" in why


def test_a_palette_difference_under_a_paletted_source_is_refused(tmp_path):
    for fmt in (0x5, 0x6, 0xE):                 # P_8, P_8_6666, AP_88
        a = [_draw(1, src_fmt=fmt), _draw(2, src_fmt=fmt, pal="11 22")]
        b = [_draw(1, src_fmt=fmt), _draw(2, src_fmt=fmt, pal="33 44")]
        why, lines = _palette_only(tmp_path, a, b)
        assert why is None and "paletted" in lines[-1], fmt


def test_any_other_state_difference_is_refused(tmp_path):
    a = [_draw(1), _draw(2, pal="11 22")]
    b = [_draw(1, blend="4 0 0 5"), _draw(2)]
    why, lines = _palette_only(tmp_path, a, b)
    assert why is None and "grAlphaBlendFunction" in lines[-1]


def test_a_draw_count_mismatch_or_no_difference_is_refused(tmp_path):
    assert _palette_only(tmp_path, [_draw(1), _draw(2)], [_draw(1)])[0] is None
    assert _palette_only(tmp_path, [_draw(1)], [_draw(1)])[0] is None
    assert _palette_only(tmp_path, [_draw(1) + " FULL"], [_draw(1, pal="1 2") + " FULL"])[0] is None


def test_the_doom3_totals_parser_reads_r10_and_the_cube_tracks_format():
    """The runner proves DOOM 3's paths were taken from the ICD's own 'doom3
    totals' line. The cube track (retro3dfx-094-cube) adds a clause before the
    stencil one ('; <n> DOT3-state change(s) raised the texture setup
    themselves'); a landing rehearsal (reuse + palette + cube merged) showed the
    first parser would then find no line and fail every DOOM 3 run."""
    body = RUNNER.read_text().split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
    m = re.search(r"D3 = re\.compile\((.*?)\)\n#", body, re.S)
    assert m, "the runner's D3 parser"
    d3 = eval("re.compile(" + m.group(1) + ")", {"re": re})      # the runner's own pattern
    head = ("doom3 totals: DOT3 draws 2 with 2 palette download(s), 0 kept the last palette "
            "(no usable light), 1 dropped by RETROGL_DOT3=skip, 0 dropped (normal map not "
            "paletted: set image_useNormalCompression 1), 1 drawn with the per-vertex term alone "
            "(an unpaletted normal map, vertex mode); cube faces stored 6 (0 too large, "
            "dimensions only; 0 given no texels, zeroed for their sub-images), cube objects "
            "classified 0 normalisation / 0 one colour / 1 per-vertex lookup, ")
    tail = ("two-sided stencil draws 2 walked twice over one transform, 0 state(s) sent to "
            "software; constant polygon offsets in hardware: 0 state(s)")
    r10 = head + "1 cube draw(s) dropped; " + tail
    cube = (head + "0 cube object(s) freed, 1 cube draw(s) dropped; 3 DOT3-state change(s) "
            "raised the texture setup themselves; " + tail)
    for line in (r10, cube):
        g = d3.search(line)
        assert g and g.groups() == ("2", "2", "0", "1", "0", "1", "6", "1", "2", "0"), line[-160:]
    real = (ROOT / "voodoo-cleanroom/vcr-kmd/evidence/tnlreuse_1216/wine_state_compactfix_b7ee55df/"
            "d3off.icdlog")
    assert d3.search(real.read_text(errors="replace")), "the committed r10-format log line"


def test_the_doom3_totals_parser_reads_the_0_1_94_release_line():
    """[0.1.94 integration] The release merges the auditfix group's clauses (a
    dropped-state count and a tinted count after the per-vertex one, and
    " (<n> point/line run(s) in them given the front state once)" after
    "walked twice over one transform") with the cube track's: the parser the
    landing rehearsal (reuse + palette + cube, no auditfix) left found no line in
    the merged ICD's log, and every DOOM 3 run of tnlreuse_wine.sh failed with
    'the DOOM 3 paths were not in scope'. The line here is the 0.1.94 format;
    the committed log is the merged build's own (be8b587e, auditfix_wine.sh)."""
    body = RUNNER.read_text().split("<<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
    m = re.search(r"D3 = re\.compile\((.*?)\)\n#", body, re.S)
    assert m, "the runner's D3 parser"
    d3 = eval("re.compile(" + m.group(1) + ")", {"re": re})      # the runner's own pattern
    line = ("doom3 totals: DOT3 draws 2 with 2 palette download(s), 0 kept the last palette "
            "(no usable light), 1 dropped by RETROGL_DOT3=skip, 0 dropped (normal map not "
            "paletted: set image_useNormalCompression 1), 1 drawn with the per-vertex term alone "
            "(an unpaletted normal map, vertex mode), 0 dropped (a unit-0 env, colour mask or "
            "lighting the emulation does not reproduce), 0 with a primary colour that is not "
            "white (drawn as if white); cube faces stored 6 (0 too large, dimensions only; 0 "
            "given no texels, zeroed for their sub-images), cube objects classified 0 "
            "normalisation / 0 one colour / 1 per-vertex lookup, 0 cube object(s) freed, 1 cube "
            "draw(s) dropped; 3 DOT3-state change(s) raised the texture setup themselves; "
            "two-sided stencil draws 2 walked twice over one transform (0 point/line run(s) in "
            "them given the front state once), 0 state(s) sent to software; constant polygon "
            "offsets in hardware: 0 state(s), 0 left to the per-triangle path (Glide's bias x256 "
            "in this context)")
    g = d3.search(line)
    assert g and g.groups() == ("2", "2", "0", "1", "0", "1", "6", "1", "2", "0"), line[-160:]
    # the rehearsal's parser (reuse + palette + cube) on the same line: no match
    old = re.compile(r"doom3 totals: DOT3 draws (\d+) with (\d+) palette download\(s\), (\d+) kept the "
                     r"last palette .*?, (\d+) dropped by RETROGL_DOT3=skip, (\d+) dropped .*?, (\d+) drawn "
                     r"with the per-vertex term alone .*?; cube faces stored (\d+) .*?, (\d+) cube draw\(s\) "
                     r"dropped;(?: [^;]*;)? two-sided stencil draws (\d+) walked twice over one transform, "
                     r"(\d+) state\(s\) sent to software")
    assert not old.search(line), "the old parser reads the 0.1.94 line - this test checks nothing"
    real = (ROOT / "voodoo-cleanroom/vcr-kmd/evidence/perf_1216/icd094/wine_be8b587e/auditfix/"
            "main.icdlog")
    assert d3.search(real.read_text(errors="replace")), "the merged build's own log line"
