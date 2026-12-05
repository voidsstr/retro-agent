"""G03's residue tools (2026-12-04, clean-room lane; NOT YET RUN ON SILICON):
the generator, the observer and the A/B runner behind the Direct3D baseline's
on-box evidence (G03.md 4.3 / 4.4, d3d-plan M1.2).

- d3dprobe `--tests residue`: an EXPLICIT test, never in the default list, so
  the 40/40 and 42/42 gates do not change; every check named after the
  residue class that breaks it, analytic expected values, tolerance 8 at
  32 bpp and 12 at 16 (the two-stage product 16), the state it changes put
  back for the tests after it;
- glidelab `residue --leave CLASS --close clean [--bpp 16|32]`: --close abandon
  is refused until G01 is proven on silicon; FX_GLIDE_BPP goes through
  glide_env before the DLL loads and the depth is read back (rc 14 when Glide
  opened another); cfg 0 unless --cfg; an AA open refused; no swap, no LFB
  read. residue_args() and leave_names() are compiled on the host and run;
- glidelab_run.py's residue glue: refusals before anything connects, both
  depths gated, the pace forwarded and budgeted, a RESULT that is not the
  session asked for is an error, nothing written to the registry;
- residue_ab.py: every mode gated before the first step, a command FIFO that
  is on (or unread) stops the run, so does any step that did not end cleanly;
  every step >= 5 s apart, and every mode switch too (d3dprobe_run gets the
  pace, the plan counts the switches); armed vs off judged per G03.md
  section 5 - with bit 1 off 'all' must fail ITS named checks at 16 AND 32
  bpp (another check failing is not its residue), stencil at 32 must pass,
  fbi/tmu/tmuconst are recorded; stencil runs first by default; a class whose
  control failed with bit 1 off is CONFOUNDED (recorded, not judged), and an
  expectation that leaves unjudged fails the run (NOT JUDGED); the evidence
  kept in the tree. (Review round 1, 2026-12-04.)

Nothing here touches the network or starts a runner: every agent and every
runner is a fake (an autouse guard fails a test that tries either).
"""
import asyncio
import io
import json
import re
import shutil
import socket
import subprocess
import sys
import tokenize
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"
TOOLS = KMD / "tools"
INC = KMD / "include"
sys.path.insert(0, str(TOOLS))

import glidelab_run  # noqa: E402
import mode_sweep  # noqa: E402
import residue_ab  # noqa: E402
import vcrlog  # noqa: E402
from test_glidelab_trace import _blank, _func  # noqa: E402  (glidelab.c's C extractors)

GLIDELAB = (TOOLS / "glidelab.c").read_text()
D3DPROBE = (TOOLS / "d3dprobe.c").read_text()
PACE_H = (TOOLS / "vcr_pace.h").read_text()
RES_AB = (TOOLS / "residue_ab.py").read_text()
REGS_H = (INC / "vcr_3dregs.h").read_text()
SEQ_H = (INC / "vcr_3dseq.h").read_text()
MB0_H = (INC / "vcr_regs.h").read_text()
FIFO_H = (INC / "vcr_fifoguard.h").read_text()
DD2D = (KMD / "display" / "vcrdd_2d.c").read_text()
DDD3D = (KMD / "display" / "vcrdd_d3d.c").read_text()
VCRCTL = r"C:\vcr\vcrctl.exe"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch):
    """Every agent call here is a fake and no runner may start: an attempt is
    recorded and FAILS the test rather than being blocked quietly."""
    tried = []

    def refuse(what):
        def boom(*a, **k):
            tried.append(what)
            raise OSError(f"network blocked in the residue tests ({what})")
        return boom

    async def aboom(*a, **k):
        tried.append("open_connection")
        raise OSError("network blocked in the residue tests (open_connection)")

    async def no_runner(*a, **k):
        tried.append("create_subprocess_exec")
        raise OSError("no runner may start in the residue tests")
    monkeypatch.setattr(socket.socket, "connect", refuse("connect"))
    monkeypatch.setattr(socket.socket, "connect_ex", refuse("connect_ex"))
    monkeypatch.setattr(socket, "create_connection", refuse("create_connection"))
    monkeypatch.setattr(socket, "getaddrinfo", refuse("getaddrinfo"))
    monkeypatch.setattr(asyncio, "open_connection", aboom)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", no_runner)
    yield
    assert not tried, f"a test tried to reach the network or start a runner: {tried}"


def _no_comments(src):
    """Python source with every comment cut off (tokenize finds them, so a
    '#' inside a string is left alone)."""
    lines = src.splitlines(keepends=True)
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.COMMENT:
            row, col = tok.start
            lines[row - 1] = lines[row - 1][:col] + "\n"
    return "".join(lines)


def _hexdef(src, name):
    m = re.search(rf"#define {name}\s+\(?(0x[0-9a-fA-F]+)u?", src)
    assert m, name
    return int(m.group(1), 16)


def _shift_def(src, name):
    """#define NAME (0xffu << 16) / (1u << 24) -> the value."""
    m = re.search(rf"#define {name}\s+\((0x[0-9a-fA-F]+|\d+)u? << (\d+)\)", src)
    assert m, name
    return int(m.group(1), 0) << int(m.group(2))


# ---- glidelab.c: residue_args / leave_names, compiled on the host and run ----------


RESIDUE_DRIVER = r'''
static void one(int residue, const char *l, const char *c, const char *b)
{
    unsigned leave = 99;
    int bpp = 99;
    const char *why = "unset";
    char names[64];
    int rc = residue_args(residue, l, c, b, &leave, &bpp, &why);
    printf("%d\t%u\t%d\t%s\t%s\n", rc, leave, bpp, why ? why : "-",
           leave_names(leave, names, sizeof names));
}

int main(void)
{
    char small[12];
    one(1, "fbi", NULL, NULL);
    one(1, "tmu", "clean", "16");
    one(1, "tmuconst", NULL, "32");
    one(1, "stencil", NULL, NULL);
    one(1, "all", "clean", NULL);
    one(1, NULL, NULL, NULL);
    one(1, "everything", NULL, NULL);
    one(1, "all", "abandon", NULL);
    one(1, "all", "dirty", NULL);
    one(1, "all", NULL, "24");
    one(0, NULL, NULL, NULL);
    one(0, "fbi", NULL, NULL);
    one(0, NULL, "clean", NULL);
    one(0, NULL, NULL, "32");
    printf("small\t%s\n", leave_names(0xf, small, sizeof small));
    return 0;
}
'''


def _residue_unit():
    defines = re.search(r"#define LEAVE_FBI .*?#define LEAVE_ALL[^\n]*\n", GLIDELAB, re.S).group(0)
    return "\n".join((
        "#include <stdio.h>", "#include <string.h>", "#define _snprintf snprintf", defines,
        _func(GLIDELAB, "static int residue_args(int residue, const char *leave"),
        _func(GLIDELAB, "static const char *leave_names(unsigned leave, char *buf, size_t n)"),
        RESIDUE_DRIVER))


def test_glidelab_residue_options_run_on_the_host(tmp_path):
    """glidelab.c's own residue_args() and leave_names(), from the true
    source: --leave required and mapped, --close clean only (abandon REFUSED
    until G01 is on silicon - accepting it was the hazard), --bpp 32 by
    default or 16, none of them with another mode, every refusal leaving
    nothing selected; the RESULT's class list in the order the run leaves
    them, never past its buffer."""
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - residue_args() NOT run (the source pins still apply)")
    (tmp_path / "r.c").write_text(_residue_unit())
    subprocess.run([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-O1", "-o",
                    str(tmp_path / "r"), str(tmp_path / "r.c")], check=True)
    out = subprocess.run([str(tmp_path / "r")], check=True, capture_output=True,
                         text=True).stdout.splitlines()
    rows = [ln.split("\t") for ln in out]   # tabs: the refusals name "fbi|tmu|..."
    bits = {n: _hexdef(GLIDELAB, f"LEAVE_{n.upper()}") for n in ("fbi", "tmu", "tmuconst", "stencil")}
    every = bits["fbi"] | bits["tmuconst"] | bits["stencil"]
    ok = [r for r in rows[:5]]
    assert ok == [["0", str(bits["fbi"]), "32", "-", '"fbi"'],
                  ["0", str(bits["tmu"]), "16", "-", '"tmu"'],
                  ["0", str(bits["tmuconst"]), "32", "-", '"tmuconst"'],
                  ["0", str(bits["stencil"]), "32", "-", '"stencil"'],
                  ["0", str(every), "32", "-", '"tmuconst","fbi","stencil"']]
    refused = rows[5:10]
    for r in refused:
        assert r[0] == "-1" and r[1] == "0" and r[2] == "0" and r[4] == "", r
    assert refused[0][3] == "residue needs --leave fbi|tmu|tmuconst|stencil|all"
    assert refused[1][3] == "--leave: one of fbi, tmu, tmuconst, stencil, all"
    # abandon: refused, and the runner refuses it with the same words
    assert refused[2][3] == glidelab_run.RESIDUE_ABANDON_REFUSED
    assert "REFUSED until G01" in refused[2][3]
    assert refused[3][3].startswith("--close: clean")
    assert refused[4][3] == "--bpp: 16 or 32"
    # another mode: nothing selected, and any residue option refused
    assert rows[10] == ["0", "0", "0", "-", ""]
    for r in rows[11:14]:
        assert r[:3] == ["-1", "0", "0"] and r[3] == "--leave, --close and --bpp belong to the residue mode"
    # a buffer too small for every name keeps the names that fit, whole
    assert rows[14] == ["small", '"tmu","fbi"']
    # the runner's table of what `all` leaves is glidelab's
    names = dict(re.findall(r'\{ LEAVE_(\w+), "(\w+)" \}', GLIDELAB))
    order = re.findall(r'\{ LEAVE_\w+, "(\w+)" \}', GLIDELAB)
    all_names = tuple(n for n in order if bits[n] & every)
    assert glidelab_run.RESIDUE_LEAVES["all"] == all_names == ("tmuconst", "fbi", "stencil")
    for cls in ("fbi", "tmu", "tmuconst", "stencil"):
        assert glidelab_run.RESIDUE_LEAVES[cls] == (cls,) and names[cls.upper()] == cls


DEPTH_DRIVER = r'''
static void one(int asked, int opened, int depth)
{
    int known = 99;
    int ok = residue_depth_ok(asked, opened, depth, &known);
    printf("%d %d\n", ok, known);
}

int main(void)
{
    one(32, 16, 0);    /* opened 16, asked 32: refused */
    one(32, 0, 16);    /* opened unknown, depth 16, asked 32: refused */
    one(16, 32, 24);   /* opened 32, asked 16: refused (opened wins over depth) */
    one(16, 0, 32);    /* depth 32, asked 16: refused */
    one(32, 0, 24);    /* depth 24 names no mode: unknown, passes */
    one(32, 0, 0);     /* nothing known: passes */
    one(16, 16, 16);   /* matching */
    one(32, 32, 24);   /* matching (32 bpp mode, 24/8 aux) */
    one(32, 0, 32);    /* matching through the depth */
    return 0;
}
'''


def test_glidelab_residue_depth_guard_runs_on_the_host(tmp_path):
    """glidelab.c's own residue_depth_ok(), from the true source: a known
    depth that is not the asked one is REFUSED (rc 14's guard - a Glide that
    ignores FX_GLIDE_BPP would leave the stencil class at 16 bpp while the
    run claims 32, the hw-41 S2 confound); an unknown depth passes; the
    matching cases pass. Review round 2: the guard could be replaced by
    `if (0)` with every test green."""
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - residue_depth_ok() NOT run (the source pins still apply)")
    unit = "\n".join(("#include <stdio.h>",
                      _func(GLIDELAB, "static int residue_depth_ok(int asked, int opened_bpp"),
                      DEPTH_DRIVER))
    (tmp_path / "d.c").write_text(unit)
    subprocess.run([cc, "-std=c99", "-Wall", "-Wextra", "-Werror", "-O1", "-o",
                    str(tmp_path / "d"), str(tmp_path / "d.c")], check=True)
    out = subprocess.run([str(tmp_path / "d")], check=True, capture_output=True,
                         text=True).stdout.split("\n")
    assert out[:9] == ["0 16", "0 16", "0 32", "0 32", "1 0", "1 0", "1 16", "1 32", "1 32"]


def test_glidelab_residue_is_decided_before_the_dll_loads():
    """Every residue refusal, the depth's environment variable, cfg 0 and the
    AA refusal come before LoadLibraryA: a refusal costs no open, and Glide
    reads FX_GLIDE_BPP from the environment glidelab sets - glide_env, this
    process only, never the registry."""
    main = _func(GLIDELAB, "int main(int argc, char **argv)")
    code = _blank(main)
    load = main.index("LoadLibraryA(O.dll)")
    args = main.index('residue_args(!strcmp(O.mode, "residue")')
    assert args < load and re.search(r"&g_bpp, &why\) < 0\) \{[^}]*return 2;", code)
    assert main.index('glide_env("FX_GLIDE_BPP"') < load
    assert main.index("if (g_leave && g_eff_aa) {") < load
    # cfg 0 decided before Glide is told the configuration
    assert main.index("if (g_leave && O.cfg < 0) {") < main.index(
        'glide_env("SSTH3_SLI_AA_CONFIGURATION"')
    assert "SetEnvironmentVariableA" not in code and not re.search(r"\bReg[A-Z]\w*\(", code)
    # the mode dispatches, and its close is main's clean one
    assert "rc = do_residue();" in main
    assert re.search(r'else if \(!strcmp\(a, "--leave"\) && v\) \{ g_leave_arg = v; i\+\+; \}', main)
    # the header documents the mode and its exit code
    head = GLIDELAB[:GLIDELAB.index("#include")]
    assert "residue" in head and "14" in head and "abandon" in head


def test_glidelab_residue_leaves_by_drawing_and_reads_nothing_back():
    """do_residue: the depth checked and every entry point resolved BEFORE
    anything is drawn (rc 14 / 9 leave nothing); Glide's own calls leave each
    class; grFinish before the RESULT; no swap, no LFB read, no close of its
    own - the observer is the Direct3D run after main's clean close."""
    body = _func(GLIDELAB, "static int do_residue(void)")
    code = _blank(body)
    first_draw = code.index("p_grBufferClear(")
    assert code.index("return 14;") < first_draw and code.index("return 9;") < first_draw
    # the depth guard itself (review round 2): decided by residue_depth_ok on
    # the asked bpp, the opened bpp and the depth buffer's bits, its refusal
    # returning 14 inside the same block, before any entry point is resolved
    guard = "if (!residue_depth_ok(g_bpp, opened_bpp, (int)depth, &known)) {"
    assert code.count(guard) == 1
    assert code.index("p_grGet(GR_BITS_DEPTH") < code.index(guard) \
        < code.index("return 14;") < code.index("p_grGetProcAddress(") < first_draw
    assert "}" not in code[code.index(guard) + len(guard):code.index("return 14;")]
    helper = _blank(_func(GLIDELAB, "static int residue_depth_ok(int asked, int opened_bpp"))
    assert "int known = opened_bpp ? opened_bpp : (depth_bits == 16 || depth_bits == 32) " \
        "? depth_bits : 0;" in helper
    assert "return !(known && known != asked);" in helper
    assert "does not honour FX_GLIDE_BPP; nothing was left" in body
    for gone in ("grLfbReadRegion", "grLfbLock", "grBufferSwap", "grSstWinClose", "grGlideShutdown"):
        assert gone not in code, gone
    assert code.index("p_grFinish();") < body.rindex('say("RESULT')
    assert '\\"close\\":\\"clean\\"' in body and '\\"leave\\":[%s]' in body
    # stencil: func NEVER, ref 0, masks ff, REPLACE x3 - after grEnable
    st = code.index("p_grEnable(GR_STENCIL_MODE_EXT);")
    assert st < code.index("sfunc(GR_CMP_NEVER, 0, 0xff);") < code.index("smask(0xff);") \
        < code.index("sop(GR_STENCILOP_REPLACE, GR_STENCILOP_REPLACE, GR_STENCILOP_REPLACE);")
    # tmuconst: the TMU constant colour as a TCCU/TACU input (combineMode bit 30)
    assert "ccv(t, 0xffffffffu);" in code
    assert "tcx(t, GR_CMBX_TMU_CCOLOR" in code and "tax(t, GR_CMBX_TMU_CALPHA" in code
    # TMU1 is validated only when TMU0 reads it (lazy validation)
    assert "GR_CMBX_OTHER_TEXTURE_RGB" in code and "GR_CMBX_OTHER_TEXTURE_ALPHA" in code
    # fbi: every input ZERO through the COMBINE extension
    assert re.search(r"ccx\(GR_CMBX_ZERO, GR_FUNC_MODE_ZERO, GR_CMBX_ZERO, GR_FUNC_MODE_ZERO", code)
    # the extension entry points come from grGetProcAddress, never the export table
    for fn in ("grColorCombineExt", "grTexColorCombineExt", "grConstantColorValueExt",
               "grStencilFuncExt", "grStencilMaskExt", "grStencilOpExt"):
        assert f'p_grGetProcAddress("{fn}")' in body, fn


def test_what_glidelab_leaves_is_what_the_runner_and_the_driver_look_for():
    """The stencil class's values: glidelab's LEAVE_STENCIL_MODE/OP are the
    runner's post-condition, decompose as Glide writes them (func NEVER 27:25,
    ref 0, mask ff 15:8, write mask ff 23:16, ENABLE 24; REPLACE = 2 in every
    op field), and carry the very bits the driver's residue read flags."""
    mode, op = _hexdef(GLIDELAB, "LEAVE_STENCIL_MODE"), _hexdef(GLIDELAB, "LEAVE_STENCIL_OP")
    assert residue_ab.STENCIL_LEFT == {"stencilMode": mode, "stencilOp": op}
    assert (mode >> 25) & 7 == 0 and mode & 0xff == 0 and (mode >> 8) & 0xff == 0xff
    enable, wmask = _shift_def(REGS_H, "STM_ENABLE"), _shift_def(REGS_H, "STM_WMASK")
    assert enable == 1 << 24 and wmask == 0xff << 16
    assert mode & enable and mode & wmask == wmask and mode == enable | wmask | 0xff00
    assert op == 0x222 and all((op >> s) & 0xf == 2 for s in (0, 4, 8))
    assert "if (stencilmode & (STM_ENABLE | STM_WMASK))" in SEQ_H


def test_the_runner_reads_the_registers_the_driver_defines():
    """residue_ab's register reads: the six R/W 3D registers at BAR0 +
    V3D_BASE (vcr_3dregs.h), both command FIFOs' baseSize and their enable
    bit (vcr_regs.h / vcr_fifoguard.h / vcr_3dseq.h), and the four that the
    baseline writes 0 to - the ones that must read 0 after an armed run:
    EXACTLY those, both ways (a register the baseline zeroes that the runner
    does not check is a proof nobody asked for; one it checks that the
    baseline never zeroes fails every armed run)."""
    base = _hexdef(REGS_H, "V3D_BASE")
    want = {"renderMode": "V3D_RENDERMODE", "fbzMode": "V3D_FBZMODE",
            "stencilMode": "V3D_STENCILMODE", "stencilOp": "V3D_STENCILOP",
            "clipLeftRight1": "V3D_CLIPLEFTRIGHT1", "clipBottomTop1": "V3D_CLIPBOTTOMTOP1"}
    assert {n: o for n, o in residue_ab.REGS} == {n: base + _hexdef(REGS_H, d) for n, d in want.items()}
    agp, stride = _hexdef(MB0_H, "VCR_MB0_CMDAGP"), _hexdef(FIFO_H, "VCR_CMDFIFO_STRIDE")
    assert "#define VCR_CMD_BASESIZE(n)     (VCR_MB0_CMDAGP + 0x24 + VCR_CMDFIFO_STRIDE * (n))" in FIFO_H
    assert residue_ab.CMDFIFO_BASESIZE == (agp + 0x24, agp + 0x24 + stride) == (0x80024, 0x80054)
    assert residue_ab.CMDFIFO_EN == _shift_def(SEQ_H, "VCR_CMDFIFO_EN") == 0x100
    seq = SEQ_H[SEQ_H.index("vcr_3d_d3d_baseline_seq(unsigned napalm"):]
    seq = seq[:seq.index("\n}\n")]
    zeroed = {n for n, d in want.items()
              if re.search(rf"w\[n\]\.off = {d};\s+w\[n\+\+\]\.val = 0;", seq)}
    assert set(residue_ab.ZERO_WHEN_ARMED) == zeroed == {"stencilMode", "stencilOp",
                                                        "clipLeftRight1", "clipBottomTop1"}
    assert len(residue_ab.ZERO_WHEN_ARMED) == len(set(residue_ab.ZERO_WHEN_ARMED))


# ---- d3dprobe: the explicit residue test -------------------------------------------


def _expand565(c):
    r, g, b = (c >> 19) & 31, (c >> 10) & 63, (c >> 3) & 31
    return ((r << 3 | r >> 2) << 16) | ((g << 2 | g >> 4) << 8) | (b << 3 | b >> 2)


def test_d3dprobe_residue_is_explicit_with_named_analytic_checks():
    """`--tests residue` only: the default list is unchanged (the 40/40 and
    42/42 gates). Each check is named after the class that breaks it; the
    expected values are computed (an R5G6B5 texel expanded: 808080 ->
    848284); tolerance 8 at 32 bpp, 12 at 16, the two-stage product 16; the
    depth checks SKIPPED with --noz, never passed; the state it changes put
    back."""
    default = re.search(r'\*tests = "([^"]*)"', D3DPROBE).group(1).split(",")
    assert len(default) >= 10 and "residue" not in default and "fifo" not in default
    assert re.search(r'else if \(!strcmp\(t, "residue"\)\) \{\s*test_residue\(t\);', D3DPROBE)
    body = _func(D3DPROBE, "static void test_residue(const char *t)")
    for name in ("fbi combine", "tmu0 white", "tmu0 red", "tmu0 green", "tmu0 grey",
                 "tmu1 two-stage", "depth pass", "depth reject", "depth pass far", "cover top left",
                 "cover top right", "cover bottom left", "cover bottom right", "cover centre"):
        assert f'"{name}"' in body, name
    assert '"row %d x%d"' in body
    assert "g_fmt == D3DFMT_X8R8G8B8 || g_fmt == D3DFMT_A8R8G8B8 ? 8 : 12" in body
    assert 'expect(t, "tmu1 two-stage", 216, 40, texel565(0x808080) & 0xff0000, 16);' in body
    assert 'skipped(t, "depth pass/reject: no depth buffer (--noz)");' in body
    cells = re.search(r"cell\[4\] = \{ (0x\w+), (0x\w+), (0x\w+), (0x\w+) \}", body).groups()
    assert [_expand565(int(c, 16) & 0xffffff) for c in cells] == [0xffffff, 0xff0000, 0x00ff00,
                                                                 0x848284]
    assert "808080 -> 848284" in D3DPROBE
    out = body[body.index("\nout:"):]
    for s in ("SetTexture(g_dev, 0, NULL)", "SetTexture(g_dev, 1, NULL)",
              "D3DTSS_COLOROP, D3DTOP_DISABLE", "D3DRS_ZENABLE, D3DZB_FALSE",
              "D3DRS_ZFUNC, D3DCMP_LESSEQUAL"):
        assert s in out, s


# every check d3dprobe's residue test makes (with a depth buffer), by its own
# names and in its order - what the fake d3dprobe runs below report
TMU0 = ("tmu0 white", "tmu0 red", "tmu0 green", "tmu0 grey")
ALL_CHECKS = (("fbi combine",) + TMU0 + ("tmu1 two-stage", "depth pass", "depth reject",
                                         "depth pass far")
              + tuple(f"row {y} x{x}" for y in range(160, 168) for x in (16, 128, 240))
              + tuple(f"cover {w}" for w in ("top left", "top right", "bottom left",
                                             "bottom right", "centre")))
# what each residue class breaks in the fake chip of _ab (G03.md 4.3's "fails
# under"): the FBI combine blanks every draw; the stencil at 16 bpp - hw-41
# S2's open question, honoured here - lets nothing draw either; tmu moves
# TMU0's local select; tmuconst's constant white leaves the white cell white
BREAKS = {"fbi": ALL_CHECKS, "stencil": ALL_CHECKS, "tmu": TMU0 + ("tmu1 two-stage",),
          "tmuconst": ("tmu0 red", "tmu0 green", "tmu0 grey", "tmu1 two-stage")}


def test_the_fake_checks_are_d3dprobes_own():
    """ALL_CHECKS is test_residue's list - its names, its 24 rows (y 160..167
    at x 16/128/240) and its 5 cover points: a fake that reported other names
    would test the judge against checks no run can fail."""
    body = _func(D3DPROBE, "static void test_residue(const char *t)")
    fixed = [n for n in ALL_CHECKS if not n.startswith("row ")]
    for name in fixed:
        assert f'"{name}"' in body, name
    assert "static const int rx[3] = { 16, 128, 240 };" in body
    assert "for (y = 160; y < 168; y++)" in body and '"row %d x%d"' in body
    assert len(ALL_CHECKS) == len(set(ALL_CHECKS)) == 9 + 24 + 5
    for cls, names in BREAKS.items():
        assert cls in residue_ab.NAMED and set(names) <= set(ALL_CHECKS), cls


# ---- glidelab_run.py: the residue glue ------------------------------------------------


def _parsed(argv):
    """The Namespace glidelab_run.main() builds for argv, without running it."""
    got = {}

    def fake_run(coro):
        got["a"] = coro.cr_frame.f_locals["a"]
        coro.close()
        return 0
    with pytest.MonkeyPatch.context() as m:
        m.setattr(sys, "argv", ["glidelab_run.py"] + argv)
        m.setattr(glidelab_run.asyncio, "run", fake_run)
        with pytest.raises(SystemExit) as ex:
            glidelab_run.main()
    return got.get("a"), ex.value.code


def test_glidelab_run_refuses_a_bad_residue_before_connecting(capsys):
    a, code = _parsed(["h", "residue", "--leave", "stencil"])
    assert code == 0 and a.leave == "stencil" and a.bpp is None and a.cfg is None
    for argv, why in (([], "residue needs --leave"),
                      (["--leave", "all", "--close", "abandon"], "REFUSED until G01"),
                      (["--leave", "all", "--then", "fill"], "--then REFUSED with residue"),
                      (["--leave", "all", "--cfg", "0"], "--cfg REFUSED with residue"),
                      (["--leave", "all", "--aa-jitter", "zero"], "--aa-jitter REFUSED"),
                      (["--leave", "all", "--pace", "31"], "at most 30 s"),
                      (["--leave", "all", "--bpp", "24"], "invalid choice")):
        a, code = _parsed(["h", "residue"] + argv)
        assert a is None and code == 2, argv
        assert why in capsys.readouterr().err, argv
    # the residue options with another mode: refused, and that mode unchanged without them
    for argv in (["--leave", "fbi"], ["--close", "clean"], ["--bpp", "32"]):
        a, code = _parsed(["h", "fill"] + argv)
        assert a is None and code == 2, argv
        assert "belong to the residue mode" in capsys.readouterr().err
    a, code = _parsed(["h", "fill"])
    assert code == 0 and glidelab_run.residue_refusal(a) is None


def test_glidelab_run_gates_both_depths_and_budgets_the_forwarded_pace():
    assert glidelab_run.glide_modes(["640x480"], 60) == ["640x480x16@60"]      # unchanged
    assert glidelab_run.residue_bpps(32) == (32, 16) and glidelab_run.residue_bpps(16) == (16,)
    assert glidelab_run.glide_modes(["640x480"], 60, glidelab_run.residue_bpps(32)) == \
        ["640x480x32@60", "640x480x16@60"]
    assert glidelab_run.residue_pace_ms(3) == 5000 and glidelab_run.residue_pace_ms(7.5) == 7500
    # the largest pace the runner lets through is the largest glidelab.exe takes
    assert glidelab_run.residue_pace_ms(mode_sweep.PACE_MAX_S) == _num(PACE_H, "VCR_PACE_MAX_MS")
    assert glidelab_run.session_budget("fill", 2, 180) == mode_sweep.execw_budget(2, 180)
    assert glidelab_run.session_budget("residue", 2, 180, 5.0) == \
        mode_sweep.execw_budget(2, 180, 5.0) > glidelab_run.session_budget("residue", 2, 180)


def _num(src, name):
    return int(re.search(rf"#define {name}\s+(\d+)u?", src).group(1))


GOOD_RESIDUE = {"mode": "residue", "res": "640x480", "cfg": 0, "chips": 1, "bpp": 32,
                "opened_bpp": 32, "depth_bits": 32, "leave": ["stencil"], "close": "clean",
                "tmus": 2, "draws": 1, "stencil_expect": "01ffff00",
                "stencilop_expect": "00000222", "opened_hz": 60, "focus_lost": False}


class GlideBox:
    """v56k_bench.Box's interface for glidelab_run, answered from a dict."""

    def __init__(self, result):
        self.log = ("step: residue\nRESULT " + json.dumps(result) + "\n").encode()
        self.sent = []

    async def cmd(self, command, timeout=60.0):
        self.sent.append(command)
        if command == "PROCLIST":
            return 0, "[]"
        if command.endswith(" pace-mark"):
            return 0, '{"cmd":"pace-mark","ok":true}'
        return 0, ""

    async def text(self, command, timeout=60.0):
        return (await self.cmd(command, timeout))[1]

    async def exec_(self, cmdline, timeout=90.0):
        return (await self.cmd(f"EXEC {cmdline}", timeout))[1]

    async def upload(self, remote, data):
        self.sent.append(f"UPLOAD {remote}")

    async def download(self, remote):
        self.sent.append(f"DOWNLOAD {remote}")
        return self.log


@pytest.fixture
def no_sleep(monkeypatch):
    slept = []

    async def rec(s, *a, **k):
        slept.append(s)
    monkeypatch.setattr(asyncio, "sleep", rec)
    return slept


def test_glidelab_run_residue_session_asks_for_what_it_checks(no_sleep):
    a, _ = _parsed(["h", "residue", "--leave", "stencil"])
    box = GlideBox(GOOD_RESIDUE)
    res = asyncio.run(glidelab_run.run_mode(box, a, "residue"))
    assert "error" not in res, res
    (execw,) = [c for c in box.sent if c.startswith("EXECW")]
    assert int(execw.split()[1]) == glidelab_run.session_budget("residue", 2, 180, 5.0)
    assert " residue --res 640x480 --refresh 60 " in execw
    assert execw.endswith("--leave stencil --close clean --bpp 32 --cfg 0 --pace 5000")
    assert not [c for c in box.sent if c.startswith(("REGWRITE", "REGREAD"))]
    # a RESULT that is not the session asked for answers another question
    for bad, why in (({"leave": ["fbi"]}, "names the classes"),
                     ({"close": "abandon"}, "close is 'abandon'"),
                     ({"bpp": 16, "opened_bpp": 16}, "depth"),
                     ({"opened_bpp": 16}, "depth")):
        res = asyncio.run(glidelab_run.run_mode(GlideBox(dict(GOOD_RESIDUE, **bad)), a, "residue"))
        assert why in res.get("error", ""), (bad, res)
    # a Glide that ignored FX_GLIDE_BPP: glidelab's own error, and the cleanup
    rc14 = {"mode": "residue", "error": "opened at 16 bpp, not the 32 asked - this glide3x does "
            "not honour FX_GLIDE_BPP; nothing was left", "bpp": 32, "opened_bpp": 16,
            "depth_bits": 16, "leave": ["stencil"], "opened_hz": 60, "focus_lost": False}
    box = GlideBox(rc14)
    res = asyncio.run(glidelab_run.run_mode(box, a, "residue"))
    assert "FX_GLIDE_BPP" in res["error"] and res["cleanup"]["gone"] and "PROCLIST" in box.sent
    # a caller that built its own namespace is refused before anything is sent
    a.close = "abandon"
    box = GlideBox(GOOD_RESIDUE)
    res = asyncio.run(glidelab_run.run_mode(box, a, "residue"))
    assert res.get("refused") and "REFUSED until G01" in res["error"] and box.sent == []
    # ... judged as the session it is about to run, not as its command line's mode
    b, _ = _parsed(["h", "fill"])
    box = GlideBox(GOOD_RESIDUE)
    res = asyncio.run(glidelab_run.run_mode(box, b, "residue"))
    assert res.get("refused") and "residue needs --leave" in res["error"] and box.sent == []


def test_glidelab_run_residue_gates_both_depths_first_and_writes_no_registry(
        monkeypatch, tmp_path, no_sleep):
    a, code = _parsed(["192.168.1.124", "residue", "--leave", "all"])
    assert code == 0
    box = GlideBox(dict(GOOD_RESIDUE, leave=["tmuconst", "fbi", "stencil"], draws=2))
    monkeypatch.setattr(glidelab_run.vb, "Box", lambda ip: box)
    asked = []

    async def refuse(b, a_, modes):
        asked.append(list(modes))
        return None, None, "refused by the test"
    monkeypatch.setattr(glidelab_run, "gate", refuse)
    assert asyncio.run(glidelab_run.main_async(a)) == 2
    assert asked == [["640x480x32@60", "640x480x16@60"]] and box.sent == []

    async def allow(b, a_, modes):
        asked.append(list(modes))
        return {"monitor": "m"}, {}, None
    monkeypatch.setattr(glidelab_run, "gate", allow)
    monkeypatch.setattr(glidelab_run.ms, "rates", lambda calc, m: "")
    monkeypatch.setattr(glidelab_run.ms, "describe", lambda rng: "")
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "glidelab.exe").write_bytes(b"MZ")
    monkeypatch.setattr(glidelab_run, "KMD", tmp_path)
    a, _ = _parsed(["192.168.1.124", "residue", "--leave", "all"])
    assert asyncio.run(glidelab_run.main_async(a)) == 0
    assert a.pace >= glidelab_run.RESIDUE_PACE_MIN_S
    assert not [c for c in box.sent if c.startswith(("REGWRITE", "REGREAD"))]
    (execw,) = [c for c in box.sent if c.startswith("EXECW")]
    assert "--leave all --close clean --bpp 32 --cfg 0 --pace 5000" in execw


# ---- residue_ab.py: the decisions ---------------------------------------------------


def test_residue_ab_expectations_are_g03_section_5():
    """Boot 2 (armed): every class passes at both depths. Boot 1 (bit 1
    off): 'all' is the negative control at BOTH depths - nothing writes
    combineMode with bit 1 off and the 32 bpp target clears only the
    stencil - judged by its NAMED checks (d3dprobe's own names); the stencil
    at 32 bpp must pass; the stencil at 16 (hw-41 S2) and fbi/tmu/tmuconst
    are recorded, with the reason in the docstring. The default order runs
    stencil FIRST (review round 1: 'all' first confounded the stencil)."""
    exp = residue_ab.expectation
    # boot 2, armed: every class passes at both depths
    for cls in glidelab_run.RESIDUE_LEAVES:
        for bpp in (16, 32):
            assert exp(True, cls, bpp) == "pass"
    # boot 1, off: the negative control fails at 16 AND 32 (was 16 only - a
    # 32 bpp 'all' that passed went unflagged), the existing 32 bpp stencil
    # write passes, the 16 bpp stencil (hw-41 S2) and the rest are recorded
    assert exp(False, "all", 16) == exp(False, "all", 32) == "fail"
    assert exp(False, "stencil", 32) == "pass"
    assert exp(False, "stencil", 16) == "record"
    for cls in ("fbi", "tmu", "tmuconst"):
        assert exp(False, cls, 16) == exp(False, cls, 32) == "record", cls
    # ... and the reason is written where the operator reads it
    head = RES_AB.split('"""', 2)[1]
    assert "'all' is the negative control at BOTH depths" in head
    assert "fbi, tmu and tmuconst are RECORDED" in head and "open question 5" in head
    # a "fail" is judged only by named checks: every class that can want one has them
    for cls in glidelab_run.RESIDUE_LEAVES:
        if "fail" in (exp(False, cls, 16), exp(False, cls, 32)):
            every, groups = residue_ab.named_checks(cls)
            assert every and groups, cls
    # the names are d3dprobe's own, for every part a class can be made of
    body = _func(D3DPROBE, "static void test_residue(const char *t)")
    assert set(residue_ab.NAMED) == {"fbi", "tmu", "tmuconst", "stencil"}
    for part, named in residue_ab.NAMED.items():
        for group in named:
            for name in group:
                assert f'"{name}"' in body, (part, name)
    # 'all' (tmuconst, fbi, stencil) needs what each of its parts needs
    assert residue_ab.named_checks("all") == (("tmu1 two-stage", "fbi combine"),
                                             (("tmu0 red", "tmu0 green", "tmu0 grey"),))
    assert residue_ab.named_checks("stencil") == ((), ())
    assert residue_ab.named_checks("tmu") == (("tmu1 two-stage",), (TMU0,))
    # tmuconst's constant white cannot break the white cell, so it is not named
    assert "tmu0 white" not in sum(residue_ab.NAMED["tmuconst"], ())
    assert residue_ab.classes_arg("stencil,all,tmu") == ["stencil", "all", "tmu"]
    for bad in ("all,all", "", "fbi,rgb", "abandon"):
        with pytest.raises(Exception):
            residue_ab.classes_arg(bad)
    assert residue_ab.DEFAULT_CLASSES == "stencil,all,tmu"
    # the switches a plan states: four sessions a class, each in and out
    assert residue_ab.SESSIONS == ("control", "glidelab", "residue16", "residue32")
    assert residue_ab.switch_count(["stencil", "all", "tmu"]) == 3 * 4 * 2 == 24
    assert residue_ab.switch_count(["all"]) == 8


def test_residue_ab_reads_a_result_and_stops_on_anything_but_a_clean_end():
    v = residue_ab.verdict
    assert v({"mode": "render", "pass": 40, "fail": 0}) == "pass"
    assert v({"mode": "render", "pass": 30, "fail": 10}) == "fail"
    assert v({"mode": "render", "pass": 0, "fail": 0}) == "error"         # nothing ran
    assert v({"mode": "render", "error": "CreateDevice"}) == "error" and v(None) == "error"
    stop = residue_ab.stop_reason
    assert stop("x", 0, {"mode": "render", "pass": 40, "fail": 0}) is None
    assert stop("x", 1, {"mode": "render", "pass": 30, "fail": 10}) is None  # a measurement
    assert "abandoned" in stop("x", None, None)
    assert "no RESULT" in stop("x", 2, None)
    for key in ("refused", "halt", "timed_out", "wedged", "stale_cmdfifo"):
        assert key in stop("x", 1, {"mode": "render", key: "why", "error": "e"})
    assert "boom" in stop("x", 1, {"mode": "residue", "error": "boom"})
    out = "plan: x\n!!!!\n" + json.dumps({"mode": "render", "pass": 1}) + "\nlog text\n"
    assert residue_ab.last_result(out) == {"mode": "render", "pass": 1}
    assert residue_ab.last_result("no json at all") is None
    res = {"checks": [{"at": "fbi combine", "ok": 0}, {"at": "tmu0 red", "ok": 1}]}
    assert residue_ab.failed_checks(res) == ["fbi combine"]
    # the summary keeps the first 40; the named-check judgement reads them all
    many = {"checks": [{"at": f"row {k}", "ok": 0} for k in range(45)]
            + [{"at": "fbi combine", "ok": 0}]}
    assert len(residue_ab.failed_checks(many)) == 40
    assert residue_ab.failed_checks(many, None)[-1] == "fbi combine"
    assert "fbi combine" not in residue_ab.not_failed("fbi", many)


def _res(failed=()):
    """A d3dprobe residue RESULT in which the checks named in `failed` failed
    and every other one of ALL_CHECKS passed."""
    failed = set(failed)
    assert failed <= set(ALL_CHECKS), failed - set(ALL_CHECKS)
    return {"mode": "render", "pass": len(ALL_CHECKS) - len(failed), "fail": len(failed),
            "checks": [{"test": "residue", "at": n, "ok": 0 if n in failed else 1}
                       for n in ALL_CHECKS]}


def _rec(control, r16, r32, regs_left=None, after=None):
    """One class's record: the checks that failed in the control and in the
    16 and 32 bpp runs (sequences of ALL_CHECKS names)."""
    def run(failed):
        return {"rc": 1 if failed else 0, "result": _res(failed)}
    zero = {k: 0 for k in residue_ab.ZERO_WHEN_ARMED}
    rec = {"control": run(control), "probe": {"16": run(r16), "32": run(r32)},
           "regs_after": {"16": dict(after or zero), "32": dict(after or zero)}}
    if regs_left is not None:
        rec["regs_left"] = regs_left
    return rec


def test_residue_ab_judges_armed_off_and_confounded_runs():
    judge = residue_ab.judge
    left = dict(residue_ab.STENCIL_LEFT)
    # armed: everything passes and the four registers read 0
    out = judge(True, "all", _rec((), (), (), left))
    assert all(v["ok"] is True for v in out) and len(out) == 6
    assert not any("not_failed" in v or "not_judged" in v for v in out)
    # armed: one residue check failed, or a register still set, is not as expected
    assert [v["what"] for v in judge(True, "all", _rec((), ["row 161 x128"], (), left))
            if v["ok"] is False] == ["residue 16 bpp"]
    # armed: EACH register the baseline zeroes, alone not 0, fails both reads after
    for name, val in (("stencilMode", 0x01ffff00), ("stencilOp", 0x222),
                      ("clipLeftRight1", 0x00000280), ("clipBottomTop1", 0x01e00000)):
        after = dict({k: 0 for k in residue_ab.ZERO_WHEN_ARMED}, **{name: val})
        out = judge(True, "tmu", _rec((), (), (), None, after=after))
        regs_v = [v for v in out if v["what"].startswith("stencilMode/stencilOp/clip1 after")]
        assert [v["what"] for v in regs_v] == ["stencilMode/stencilOp/clip1 after the 16 bpp run",
                                               "stencilMode/stencilOp/clip1 after the 32 bpp run"]
        assert [v["ok"] for v in regs_v] == [False, False], name
        assert all(v["ok"] is True for v in out if v not in regs_v), name
    # armed: a failed control is a failure (the baseline did not clear what
    # was there) - and armed, it confounds nothing: the residue runs are
    # still judged, and pass
    rec = _rec(["fbi combine", "tmu0 red"], (), ())
    out = judge(True, "tmu", rec)
    assert out[0] == {"what": "control 16 bpp", "want": "pass", "got": "fail", "ok": False}
    assert rec["confounded"] is False
    assert [(v["want"], v["ok"]) for v in out if v["what"].startswith("residue")] == \
        [("pass", True), ("pass", True)]
    # off: the negative control as expected at BOTH depths; registers recorded
    rec = _rec((), ALL_CHECKS, ALL_CHECKS, left)
    out = judge(False, "all", rec)
    assert rec["confounded"] is False
    assert {v["what"]: v["ok"] for v in out} == {
        "control 16 bpp": None, "stencil left (stencilMode/stencilOp after the session)": True,
        "residue 16 bpp": True, "stencilMode/stencilOp/clip1 after the 16 bpp run": None,
        "residue 32 bpp": True, "stencilMode/stencilOp/clip1 after the 32 bpp run": None}
    assert [v["not_failed"] for v in out if v["what"].startswith("residue")] == [[], []]
    # off: 'all' is judged by ITS named checks - a run in which only another
    # check failed (or not all of its named ones) is not its residue, though
    # the old rule (any failed check) passed every one of these
    for failed, held in ((["depth reject"], ["tmu1 two-stage", "fbi combine",
                                             "one of tmu0 red/tmu0 green/tmu0 grey"]),
                         (["row 163 x240", "cover centre"], None),
                         (["fbi combine", "tmu0 red"], ["tmu1 two-stage"]),
                         (["fbi combine", "tmu1 two-stage", "tmu0 white"],
                          ["one of tmu0 red/tmu0 green/tmu0 grey"])):
        assert residue_ab.verdict(_res(failed)) == "fail"
        out = {v["what"]: v for v in judge(False, "all", _rec((), failed, ALL_CHECKS, left))}
        v16 = out["residue 16 bpp"]
        assert v16["got"] == "fail" and v16["ok"] is False and v16["not_failed"], failed
        assert held is None or v16["not_failed"] == held, (failed, v16["not_failed"])
        assert out["residue 32 bpp"]["ok"] is True
    # ... one named check from the group is enough
    out = {v["what"]: v for v in judge(False, "all", _rec(
        (), ["fbi combine", "tmu1 two-stage", "tmu0 grey"], ALL_CHECKS, left))}
    assert out["residue 16 bpp"]["ok"] is True and out["residue 16 bpp"]["not_failed"] == []
    # off: an 'all' that PASSES is not as expected - at 32 bpp as at 16
    for r16, r32, which in (((), ALL_CHECKS, "residue 16 bpp"), (ALL_CHECKS, (), "residue 32 bpp")):
        out = judge(False, "all", _rec((), r16, r32, left))
        assert [v["what"] for v in out if v["ok"] is False] == [which]
        v = next(v for v in out if v["what"] == which)
        assert v["want"] == "fail" and v["got"] == "pass"
        assert v["not_failed"] == ["tmu1 two-stage", "fbi combine",
                                   "one of tmu0 red/tmu0 green/tmu0 grey"]
    # off: a run that errored is no negative control either
    rec = _rec((), ALL_CHECKS, ALL_CHECKS, left)
    rec["probe"]["16"] = {"rc": 1, "result": {"mode": "render", "error": "CreateDevice"}}
    v16 = next(v for v in judge(False, "all", rec) if v["what"] == "residue 16 bpp")
    assert v16["got"] == "error" and v16["ok"] is False
    # off: stencil at 32 bpp must pass (the HAL's own write), at 16 it is recorded
    out = {v["what"]: v for v in judge(False, "stencil", _rec((), ALL_CHECKS, ["depth pass"], left))}
    assert out["residue 16 bpp"]["ok"] is None and out["residue 32 bpp"]["ok"] is False
    assert out["residue 32 bpp"]["failed"] == ["depth pass"]
    assert "not_failed" not in out["residue 32 bpp"]           # stencil names no check
    # off: fbi / tmu / tmuconst are measurements - recorded either way, with
    # which of their named checks held
    for cls in ("fbi", "tmu", "tmuconst"):
        out = {v["what"]: v for v in judge(False, cls, _rec((), BREAKS[cls], ()))}
        assert out["residue 16 bpp"]["ok"] is None and out["residue 16 bpp"]["not_failed"] == []
        assert out["residue 32 bpp"]["ok"] is None and out["residue 32 bpp"]["not_failed"], cls
    # off, confounded: the control failed - an earlier residue is there; only
    # recorded, and a judged expectation that leaves unjudged says so
    rec = _rec(["fbi combine"], ALL_CHECKS, ["fbi combine"], left)
    out = judge(False, "stencil", rec)
    assert rec["confounded"] is True
    res_v = [v for v in out if v["what"].startswith("residue")]
    assert [(v["want"], v["ok"]) for v in res_v] == [("record", None), ("record", None)]
    assert "not_judged" not in res_v[0] and res_v[1]["not_judged"] == "pass"
    assert not any("not_failed" in v for v in res_v)
    rec = _rec(["tmu1 two-stage"], ALL_CHECKS, ALL_CHECKS, left)
    assert [v.get("not_judged") for v in judge(False, "all", rec)
            if v["what"].startswith("residue")] == ["fail", "fail"]
    # ... while a class that is only recorded anyway loses nothing
    rec = _rec(["fbi combine"], (), ())
    assert not any(v.get("not_judged") for v in judge(False, "tmu", rec)) and rec["confounded"]
    # the stencil residue that is not there after the session is a failure either way
    for armed in (True, False):
        out = judge(armed, "stencil", _rec((), (), (), {"stencilMode": 0, "stencilOp": 0x222}))
        assert out[1]["what"].startswith("stencil left") and out[1]["ok"] is False
    # a stop before the control: nothing judged that did not run
    assert judge(True, "all", {}) == []


def _tsv(seq, code, a, b, c, d, msg, level=2):
    return f"{seq}\t{seq * 100}\t2\t{level}\t{code}\t4\t{a:08x}\t{b:08x}\t{c:08x}\t{d:08x}\t{msg}"


HDR = "#vcrlog boot_count=3 version=1 entries=3 next_seq=9 created=0000000000000000"
ARMED = r"armed: Diag\D3DSafe %x (stale command FIFO guard %s, D3D baseline %s), Diag\D3DFeat %x"


def _armed_line(seq, safe, on):
    return _tsv(seq, 514, 1, safe, 0, 0, ARMED % (safe, "off", "ON" if on else "off", 0))


def test_residue_ab_reads_the_g03_events_in_the_drivers_own_words():
    """514/1's text says whether the display DLL armed the baseline, 514/16
    is a context's residue read, 513/2 carries ", N baselines" when armed -
    in the words the driver logs (checked against its format strings)."""
    assert '"armed: Diag\\\\D3DSafe %x (stale command FIFO guard %s, D3D baseline %s), "' in DD2D
    assert '", %u baselines"' in DDD3D and '"context %u residue: rm %x fbz %x stencil %x/%x' in DDD3D
    gone = "context 1 gone: 12 DrawPrimitives2, 300 triangles, 3 baselines, 2 clears, 0 unparsed, 1 t"
    text = "\n".join((HDR, _armed_line(5, 2, True),
                      _tsv(7, 514, 16, 1, 1, 0x01ffff00, "context 1 residue: rm 1e0002 fbz 0 "
                           "stencil 1ffff00/222 clip1 0/0", level=1),
                      _tsv(8, 513, 2, 1, 12, 300, gone),
                      _tsv(9, 513, 2, 2, 1, 2, "context 2 gone: 1 DrawPrimitives2, 2 triangles, 0 c")))
    _, entries = vcrlog.parse_tsv(text)
    assert residue_ab.armed_from_ring(entries) is True
    ev = residue_ab.g03_events(entries)
    assert [e["d3dsafe"] for e in ev["armed"]] == [2]
    assert ev["residue_read"] == [{"seq": 7, "found": 1, "context": 1, "stencil_mode": "01ffff00",
                                   "msg": "context 1 residue: rm 1e0002 fbz 0 stencil 1ffff00/222 "
                                          "clip1 0/0"}]
    assert [e["baselines"] for e in ev["context_gone"]] == [3, None]
    # the LAST 514/1 decides; none at all is unknown, never "off"
    _, entries = vcrlog.parse_tsv("\n".join((HDR, _armed_line(5, 2, True), _armed_line(6, 2, False))))
    assert residue_ab.armed_from_ring(entries) is False
    assert residue_ab.armed_from_ring([]) is None


def test_residue_ab_switches_nothing_itself_and_changes_no_setting():
    """The runners switch; residue_ab only reads registers and the ring - no
    EXECW, no Diag write, no reboot, no shell, no kill; and its default
    evidence directory is in the tree."""
    code = _no_comments(RES_AB).split('"""', 2)[2]          # past the module docstring
    sent = re.findall(r"""\bf?["'](EXECW|REGWRITE|REGDELETE|REBOOT|SHUTDOWN|QUIT|PROCKILL|LAUNCH"""
                      r"""|UPLOAD|FILECOPY|DELETE|NETMAP)\b""", code)
    assert sent == [], sent
    for word in ("safe-reboot", "create_subprocess_shell", "taskkill", "pace-kill", "setmode",
                 "golden", "scratchpad"):
        assert word not in code, word
    subs = re.findall(r"EXEC \{[^}]+\} ([\w-]+)", code)
    assert sorted(set(subs)) == ["info", "log", "reg", "reset-engine"], subs
    a = type("A", (), {"host": "192.168.1.124", "label": "armed", "evidence_dir": None})()
    d = residue_ab.evidence_dir(a)
    assert d.parent.parent == KMD / "evidence" and d.parent.name.startswith("d3d_residue_")
    assert d.name.endswith("_192.168.1.124_armed")


# ---- residue_ab.py: a whole run against fakes ------------------------------------------


class ResBox:
    """vb.Box for residue_ab: `vcrctl info / reg / log / reset-engine`, the
    registers from a dict the fake runners change."""

    def __init__(self, timeline, regs, d3dsafe=2, ring_on=True):
        self.timeline, self.regs, self.d3dsafe = timeline, regs, d3dsafe
        armed = [_armed_line(5, d3dsafe, ring_on)] if d3dsafe else []
        self.ring0 = "\n".join([HDR, _tsv(4, 512, 1, 0, 0, 0, "2D engine on")] + armed)
        self.ring1 = "\n".join((HDR, _tsv(20, 513, 2, 1, 12, 300, "context 1 gone: 12 "
                                          "DrawPrimitives2, 300 triangles, 3 baselines, 2 clears")))

    async def cmd(self, command, timeout=60.0):
        self.timeline.append(("cmd", command))
        m = re.fullmatch(r"EXEC (\S+) ([\w-]+)(?: (\S+))?", command)
        assert m and m.group(1) == VCRCTL, command
        sub, arg = m.group(2), m.group(3)
        if sub == "info":
            return 0, json.dumps({"cmd": "info", "ok": True, "d3dsafe": self.d3dsafe, "d3dfeat": 0})
        if sub == "reg":
            v = self.regs.get(int(arg, 16), 0)
            return 0, json.dumps({"cmd": "reg", "ok": True, "offset": arg, "index": "0",
                                  "value": f"{v:08x}"}) + "\n"
        if sub == "log":
            return 0, self.ring0 if arg == "0" else self.ring1
        if sub == "reset-engine":
            return 0, '{"cmd":"reset-engine","ok":true}\n'
        raise AssertionError(command)


RNG = {"monitor": "SNY1270 CPD-G200", "h_khz": (30, 96), "v_hz": (48, 120), "pixclk_khz": 260000}
ST_MODE, ST_OP = 0x2001e4, 0x2001e8
CLIP1 = (0x200200, 0x200204)


def _ab(monkeypatch, tmp_path, argv, armed_box=True, outcome=None, gate_why=None, regs=None,
        ring_on=True):
    """residue_ab.main_async against a fake box and fake runners. outcome(argv,
    regs, n) -> (rc, RESULT dict | None) or None for the default, a model of
    the chip (G03.md 4.3/4.4): a Glide session's open writes combineMode 0 -
    the fbi/tmu/tmuconst residue gone - and its class leaves its own (the
    stencil class its two registers as well); a d3dprobe run on an armed
    driver clears everything before it draws (the baseline) and zeroes the
    four registers, on an unarmed one at 32 bpp only the stencil (the
    target's own write), at 16 bpp nothing; what is left fails the checks
    BREAKS names. -> (rc, timeline, run argvs, evidence dir or None)"""
    timeline, runs = [], []
    regs = {} if regs is None else regs
    chip = set()                        # the residue classes the chip holds right now
    box = ResBox(timeline, regs, d3dsafe=2 if armed_box else 0, ring_on=ring_on)
    monkeypatch.setattr(residue_ab.vb, "Box", lambda ip: box)

    async def fsg(call, tool, specs, saved_path=None, checked=False):
        timeline.append(("gate", "d3dprobe", [f"{w}x{h}x{b}" for w, h, b, _ in specs]))
        if gate_why:
            return None, None, None, gate_why
        return RNG, {}, [f"{w}x{h}x{b}@85" for w, h, b, _ in specs], None

    async def gob(call, tool, modes, saved_path=None, checked=False, live=None):
        timeline.append(("gate", "glidelab", list(modes)))
        assert live and live.get("ok")
        return RNG, {}, None
    monkeypatch.setattr(residue_ab.ms, "fullscreen_gate", fsg)
    monkeypatch.setattr(residue_ab.ms, "gate_on_box", gob)

    async def rec_sleep(s, *a, **k):
        timeline.append(("sleep", s))
    monkeypatch.setattr(asyncio, "sleep", rec_sleep)

    async def run_tool(argv, timeout):
        timeline.append(("run", argv))
        runs.append(argv)
        assert timeout == residue_ab.RUNNER_TIMEOUT_S
        got = outcome(argv, regs, len(runs)) if outcome else None
        if got is None:
            if Path(argv[1]).name == "glidelab_run.py":
                cls = argv[argv.index("--leave") + 1]
                chip.difference_update(("fbi", "tmu", "tmuconst"))     # the open: combineMode 0
                chip.update(glidelab_run.RESIDUE_LEAVES[cls])
                if "stencil" in glidelab_run.RESIDUE_LEAVES[cls]:
                    regs[ST_MODE], regs[ST_OP] = 0x01ffff00, 0x222
                got = 0, dict(GOOD_RESIDUE, leave=list(glidelab_run.RESIDUE_LEAVES[cls]))
            else:
                bpp = int(argv[argv.index("--bpp") + 1])
                if armed_box and ring_on:               # the baseline, before anything draws
                    chip.clear()
                    for off in (ST_MODE, ST_OP) + CLIP1:
                        regs[off] = 0
                elif bpp == 32:                         # the 32 bpp target's stencil write
                    chip.discard("stencil")
                    regs[ST_MODE] = regs[ST_OP] = 0
                failed = set().union(*(BREAKS[c] for c in chip))
                got = (1 if failed else 0), _res(failed)
        rc, res = got
        return rc, "plan: fake\n" + (json.dumps(res) + "\n" if res is not None else "")
    monkeypatch.setattr(residue_ab, "run_tool", run_tool)
    monkeypatch.setattr(sys, "argv", ["residue_ab.py", "192.168.1.124", "--evidence-dir",
                                      str(tmp_path)] + argv)
    got = {}

    def fake_run(coro):
        got["a"] = coro.cr_frame.f_locals["a"]
        coro.close()
        return 0
    with pytest.MonkeyPatch.context() as m:
        m.setattr(residue_ab.asyncio, "run", fake_run)
        with pytest.raises(SystemExit):
            residue_ab.main()
    rc = asyncio.run(residue_ab.main_async(got["a"]))
    dirs = [p for p in tmp_path.iterdir() if p.is_dir()]
    return rc, timeline, runs, (dirs[0] if dirs else None)


def _steps(ev):
    return [json.loads(ln) for ln in (ev / "steps.jsonl").read_text().splitlines()]


def test_residue_ab_armed_run_gates_first_paces_every_step_and_keeps_its_evidence(
        monkeypatch, tmp_path, capsys):
    rc, tl, runs, ev = _ab(monkeypatch, tmp_path, ["--label", "armed"])
    assert rc == 0, (ev / "summary.json").read_text()
    out = capsys.readouterr().out
    # our driver asked first, then every mode either runner opens - before any step
    assert tl[0] == ("cmd", f"EXEC {VCRCTL} info")
    gates = [e for e in tl if e[0] == "gate"]
    assert gates == [("gate", "d3dprobe", ["640x480x16", "640x480x32"]),
                     ("gate", "glidelab", ["640x480x32@60", "640x480x16@60"])]
    first_step = next(i for i, e in enumerate(tl) if e[0] in ("run", "sleep")
                      or (e[0] == "cmd" and " reg " in e[1]))
    assert max(i for i, e in enumerate(tl) if e[0] == "gate") < first_step
    # every runner step waited the pace first, and so did every register read batch
    for i, e in enumerate(tl):
        if e[0] == "run":
            assert tl[i - 1][0] == "sleep" and tl[i - 1][1] >= 5, tl[i - 1]
    assert all(s >= 5 for kind, s, *_ in [e for e in tl if e[0] == "sleep"])
    # three classes, four runs each, in the design's order - stencil first
    names = [(Path(r[1]).name, r[r.index("--bpp") + 1]) for r in runs]
    assert names == [("d3dprobe_run.py", "16"), ("glidelab_run.py", "32"),
                     ("d3dprobe_run.py", "16"), ("d3dprobe_run.py", "32")] * 3
    # both runners get the pace: every mode switch of the run waits it, not
    # only vcr_pace.h's 3 s floor
    assert runs[0][2:] == ["192.168.1.124", "render", "--full", "--res", "640x480", "--bpp", "16",
                           "--tests", "residue", "--pace", "5000", "--timeout", "180",
                           "--tool", VCRCTL]
    assert runs[1][2:] == ["192.168.1.124", "residue", "--res", "640x480", "--refresh", "60",
                           "--leave", "stencil", "--close", "clean", "--bpp", "32", "--pace", "5",
                           "--timeout", "180", "--tool", VCRCTL]
    assert all(r[r.index("--pace") + 1] == ("5000" if Path(r[1]).name == "d3dprobe_run.py" else "5")
               for r in runs)
    assert [r[r.index("--leave") + 1] for r in runs if "--leave" in r] == ["stencil", "all", "tmu"]
    # the plan states the switches before the first step: four sessions a
    # class, each in and out - and that is what ran
    m = re.search(r"at most (\d+) mode switches = (\d+) timing changes", out)
    assert m and out.index(m.group(0)) < out.index('"step": "control"')
    n = residue_ab.switch_count(["stencil", "all", "tmu"])
    assert int(m.group(1)) == n == len(runs) * residue_ab.SWITCHES_PER_SESSION == 24
    assert int(m.group(2)) == mode_sweep.TIMING_CHANGES_PER_SWITCH * n
    # the steps, one line each, as they happened
    steps = _steps(ev)
    assert [s["step"] for s in steps[:8]] == ["fifo", "regs", "control", "glidelab", "fifo", "regs",
                                             "residue16", "regs"]
    assert [s["step"] for s in steps if s["step"] not in ("fifo", "regs")] == \
        list(residue_ab.SESSIONS) * 3
    assert steps[6]["result"]["pass"] == len(ALL_CHECKS) and (ev / steps[6]["out"]).is_file()
    summary = json.loads((ev / "summary.json").read_text())
    assert summary["ok"] and summary["armed"] and summary["armed_confirmed"]
    assert summary["stopped"] is None and summary["unexpected"] == []
    assert summary["not_judged"] == [] and summary["switches"] == n
    assert summary["pace_s"] == 5.0
    assert summary["class_results"][0]["regs_left"]["stencilMode"] == "01ffff00"
    assert [e["baselines"] for e in summary["ring"]["context_gone"]] == [3]
    assert (ev / "ring_start.tsv").is_file() and (ev / "ring_end.tsv").is_file()
    assert ev.name.endswith("_192.168.1.124_armed")
    # the ring is pulled twice: from 0, then only what came after
    logs = [e[1] for e in tl if e[0] == "cmd" and " log " in e[1]]
    assert logs == [f"EXEC {VCRCTL} log 0", f"EXEC {VCRCTL} log 5"]


def test_residue_ab_off_run_default_order_judges_stencil_and_the_negative_control(
        monkeypatch, tmp_path, capsys):
    """Bit 1 off (no 514/1 in the ring at all - the DLL logs it only for a
    set bit), the DEFAULT classes: stencil first on a clean chip (16 bpp
    recorded, 32 bpp passes - its own run clears it), then 'all' on a clean
    chip again (its named checks fail at 16 AND 32 bpp: nothing clears the
    FBI combine), then tmu, whose control 'all''s combine residue fails -
    confounded, recorded; it was only recorded anyway, so nothing is left
    unjudged and the run is ok."""
    rc, tl, runs, ev = _ab(monkeypatch, tmp_path, [], armed_box=False)
    summary = json.loads((ev / "summary.json").read_text())
    assert rc == 0 and summary["ok"] and summary["armed"] is False, summary
    assert summary["classes"] == ["stencil", "all", "tmu"] and summary["not_judged"] == []
    stencil, all_, tmu = summary["class_results"]
    assert [r["confounded"] for r in (stencil, all_, tmu)] == [False, False, True]
    v = {x["what"]: x for x in stencil["verdicts"]}
    assert v["residue 16 bpp"]["ok"] is None and v["residue 32 bpp"]["ok"] is True
    v = {x["what"]: x for x in all_["verdicts"]}
    for bpp in (16, 32):
        r = v[f"residue {bpp} bpp"]
        assert (r["want"], r["got"], r["ok"], r["not_failed"]) == ("fail", "fail", True, []), r
        assert r["failed"] == list(ALL_CHECKS)[:40]
    assert all(x["ok"] is None and "not_judged" not in x for x in tmu["verdicts"]
               if x["what"].startswith("residue"))
    assert "NOT JUDGED" not in capsys.readouterr().out


def test_residue_ab_off_run_that_confounds_a_judged_class_says_so_and_fails(
        monkeypatch, tmp_path, capsys):
    """The order the review found: 'all' first leaves its FBI combine
    residue, so the stencil class's control fails and its 32 bpp pass - the
    first silicon proof of the HAL's 32 bpp stencil write - is never judged.
    That is not 'ok': summary "not_judged", a banner, exit 1."""
    rc, tl, runs, ev = _ab(monkeypatch, tmp_path, ["--classes", "all,stencil,tmu"],
                           armed_box=False)
    summary = json.loads((ev / "summary.json").read_text())
    out = capsys.readouterr().out
    assert rc == 1 and summary["ok"] is False and summary["stopped"] is None
    assert summary["unexpected"] == []                          # nothing judged went wrong ...
    assert summary["not_judged"] == ["stencil: residue 32 bpp (wanted pass)"]   # ... it never ran
    assert "CONFOUNDED - NOT JUDGED" in out and "stencil: residue 32 bpp (wanted pass)" in out
    first, second, third = summary["class_results"]
    assert [r["confounded"] for r in (first, second, third)] == [False, True, False]
    v32 = next(v for v in second["verdicts"] if v["what"] == "residue 32 bpp")
    assert v32["want"] == "record" and v32["ok"] is None and v32["not_judged"] == "pass"
    # the stencil class's own Glide open cleared the combine: tmu's control is clean again
    assert next(v for v in third["verdicts"] if v["what"] == "control 16 bpp")["got"] == "pass"
    last = json.loads(next(ln for ln in reversed(out.splitlines()) if ln.startswith("{")))
    assert last["not_judged"] == summary["not_judged"] and last["ok"] is False


def test_residue_ab_off_run_stencil_at_32_bpp_must_pass(monkeypatch, tmp_path):
    def outcome(argv, regs, n):
        if Path(argv[1]).name == "d3dprobe_run.py" and n == 4:       # residue at 32 bpp
            return 1, _res(["depth pass", "cover centre"])
        return None
    rc, tl, runs, ev = _ab(monkeypatch, tmp_path, ["--classes", "stencil"], armed_box=False,
                           outcome=outcome)
    summary = json.loads((ev / "summary.json").read_text())
    assert rc == 1 and summary["unexpected"] == ["stencil: residue 32 bpp wanted pass, got fail"]


def test_residue_ab_stops_on_a_command_fifo_that_is_on(monkeypatch, tmp_path):
    rc, tl, runs, ev = _ab(monkeypatch, tmp_path, [], regs={0x80024: 0x1fe | 0x100})
    summary = json.loads((ev / "summary.json").read_text())
    assert rc == 1 and runs == [] and "(G01)" in summary["stopped"]
    # nothing was started; the ring was still read (it switches nothing)
    assert [e[1] for e in tl if e[0] == "cmd" and " log " in e[1]][-1].endswith(" log 5")
    assert not any(e[0] == "cmd" and "200110" in e[1] for e in tl)
    # an unreadable FIFO is not a clean one either
    class Unread(ResBox):
        async def cmd(self, command, timeout=60.0):
            if " reg 80054" in command:
                self.timeline.append(("cmd", command))
                return 0, '{"cmd":"reg","ok":false,"error":"refused"}\n'
            return await super().cmd(command, timeout)
    monkeypatch.setattr(sys.modules[__name__], "ResBox", Unread)
    rc, tl, runs, ev = _ab(monkeypatch, tmp_path / "u", [])
    assert rc == 1 and runs == []


def test_residue_ab_stops_at_the_first_step_that_did_not_end_cleanly(monkeypatch, tmp_path):
    halted = {"mode": "residue", "error": "the lab lost the focus while it held a mode (focus_lost)",
              "halt": "the lab lost the focus while it held a mode (focus_lost)"}
    for n_bad, res, word in ((2, halted, "halt"), (1, None, "no RESULT"),
                             (3, {"mode": "render", "error": "STALE COMMAND FIFO (G01)",
                                  "stale_cmdfifo": "STALE"}, "stale_cmdfifo")):
        sub = tmp_path / f"case{n_bad}"
        sub.mkdir()

        def outcome(argv, regs, n, n_bad=n_bad, res=res):
            return (1, res) if n == n_bad else None
        rc, tl, runs, ev = _ab(monkeypatch, sub, [], outcome=outcome)
        summary = json.loads((ev / "summary.json").read_text())
        assert rc == 1 and len(runs) == n_bad and word in summary["stopped"], summary["stopped"]
    # a runner the host gave up on: its tool may still hold the box - nothing more
    sub = tmp_path / "abandoned"
    sub.mkdir()
    rc, tl, runs, ev = _ab(monkeypatch, sub, [], outcome=lambda argv, regs, n: (None, None))
    summary = json.loads((ev / "summary.json").read_text())
    assert rc == 1 and len(runs) == 1 and "abandoned" in summary["stopped"]


def test_residue_ab_refused_gate_switches_and_writes_nothing(monkeypatch, tmp_path):
    rc, tl, runs, ev = _ab(monkeypatch, tmp_path, [], gate_why="640x480x32@85 is out of range")
    assert rc == 2 and runs == [] and ev is None
    assert [e for e in tl if e[0] == "cmd"] == [("cmd", f"EXEC {VCRCTL} info")]


def test_residue_ab_judges_a_baseline_the_driver_did_not_arm_as_off(monkeypatch, tmp_path, capsys):
    """D3DSafe bit 1 asked, but the display DLL's 514/1 says 'D3D baseline
    off' (not a VSA-100): judged off, said in a banner - an armed verdict on
    an unarmed driver would fail every class for the wrong reason."""
    rc, tl, runs, ev = _ab(monkeypatch, tmp_path, ["--classes", "all"], ring_on=False)
    summary = json.loads((ev / "summary.json").read_text())
    assert summary["armed"] is False and summary["ring_armed"] is False
    assert "BASELINE NOT CONFIRMED" in capsys.readouterr().out
    v = {x["what"]: x for x in summary["class_results"][0]["verdicts"]}
    assert v["residue 16 bpp"]["want"] == v["residue 32 bpp"]["want"] == "fail"
    assert rc == 0 and v["residue 32 bpp"]["ok"] is True


def test_residue_ab_judges_bit_1_asked_with_no_514_1_in_the_ring_as_armed(
        monkeypatch, tmp_path, capsys):
    """D3DSafe bit 1 asked and the ring holds NO 514/1 at all (rotated out,
    or a ring that predates the line): the driver did not say 'off', so it
    is judged ARMED - and a banner says the baseline was not confirmed; the
    summary keeps the difference (armed True, armed_confirmed False)."""
    class NoArmedLine(ResBox):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self.ring0 = "\n".join([HDR, _tsv(4, 512, 1, 0, 0, 0, "2D engine on")])
    monkeypatch.setattr(sys.modules[__name__], "ResBox", NoArmedLine)
    rc, tl, runs, ev = _ab(monkeypatch, tmp_path, ["--classes", "all"])
    summary = json.loads((ev / "summary.json").read_text())
    out = capsys.readouterr().out
    assert summary["ring_armed"] is None and summary["armed"] is True
    assert summary["armed_confirmed"] is False
    assert "BASELINE NOT CONFIRMED" in out and "was not found - judged as armed" in out
    v = {x["what"]: x for x in summary["class_results"][0]["verdicts"]}
    assert v["residue 16 bpp"]["want"] == "pass" and v["residue 16 bpp"]["ok"] is True
    assert rc == 0


def test_residue_ab_reset_between_is_opt_in_and_recorded(monkeypatch, tmp_path):
    rc, tl, runs, ev = _ab(monkeypatch, tmp_path, ["--classes", "tmu"])
    assert not any("reset-engine" in str(e) for e in tl)
    sub = tmp_path / "r"
    sub.mkdir()
    rc, tl, runs, ev = _ab(monkeypatch, sub, ["--classes", "tmu,fbi", "--reset-between"])
    resets = [i for i, e in enumerate(tl) if e[0] == "cmd" and e[1].endswith(" reset-engine")]
    # the first is the run's first step (nothing to wait for); the next waits the pace
    assert len(resets) == 2 and tl[resets[1] - 1] == ("sleep", 5.0)
    assert not any(e[0] in ("run", "sleep") for e in tl[:resets[0]])
    assert [s["step"] for s in _steps(ev)].count("reset-engine") == 2


@pytest.mark.parametrize("asked", ("1", "0", "-1", "4.9"))
def test_residue_ab_never_paces_below_its_5_s_floor(monkeypatch, tmp_path, asked):
    """--pace below 5 s is raised to 5 (residue_ab.PACE_MIN_S, glidelab's
    residue floor), never taken as asked: every host wait, both runners' own
    pace (d3dprobe_run's as 5000 ms) and the summary say 5."""
    rc, tl, runs, ev = _ab(monkeypatch, tmp_path, ["--classes", "tmu", "--pace", asked])
    assert rc == 0
    sleeps = [e[1] for e in tl if e[0] == "sleep"]
    assert sleeps and all(s >= residue_ab.PACE_MIN_S == 5.0 for s in sleeps), sleeps
    # d3dprobe_run.py takes milliseconds (master's unit), glidelab_run.py seconds
    want = {"d3dprobe_run.py": "5000", "glidelab_run.py": "5"}
    assert len(runs) == 4
    assert [r[r.index("--pace") + 1] for r in runs] == [want[Path(r[1]).name] for r in runs]
    glide = next(r for r in runs if Path(r[1]).name == "glidelab_run.py")
    assert glide[glide.index("--pace"):glide.index("--pace") + 2] == ["--pace", "5"]
    summary = json.loads((ev / "summary.json").read_text())
    assert summary["pace_s"] == residue_ab.PACE_MIN_S


def test_residue_ab_refuses_a_pace_glidelab_cannot_take_and_a_label_that_is_a_path(capsys):
    for argv, why in ((["--pace", "31"], "at most 30"), (["--pace", "nan"], "REFUSED"),
                      (["--pace", "inf"], "at most 30"), (["--label", "../x"], "--label"),
                      (["--classes", "all,all"], "each at most once")):
        with pytest.MonkeyPatch.context() as m:
            m.setattr(sys, "argv", ["residue_ab.py", "h"] + argv)
            with pytest.raises(SystemExit) as ex:
                residue_ab.main()
        assert ex.value.code == 2 and why in capsys.readouterr().err, argv
