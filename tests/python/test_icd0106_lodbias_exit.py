"""voodoo-cleanroom ICD 0.1.106 (fork retro3dfx-gl, branch retro3dfx-0106): fxSetupLodBias's early exit
leaves out only calls that would have done nothing.

0.1.106-quality's I4 (fork 455aae9) ran the whole LOD bias rule at every texture setup, twice for a
two-TMU one. In Quake II that build read -0.45 % against 0.1.104 in every pair. 0.1.106 (fork 88d45a2)
makes fxSetupLodBias an inline test of one pointer, fxShadow.sh_lbidle[tmu] == fxMesa, and returns.
The rule (fxSetupLodBiasRule, 0.1.106-quality's body) sets that pointer only after a run that wrote
nothing in an idle context: no unit with an application bias, no forced bias, no bias written. Then
that TMU's shadow already holds the bias the rule would pick. A write of any TMU's bias drops it, and
so do fxSetupLodBiasChanged (fxDDTexEnv, when the application sets a bias) and the shadow reset's
memset.

What this file checks:
  * the pin: tests/native/fxlbexit_pin.h is the fork's text, byte for byte. It holds 0.1.106-quality's
    fxSetupLodBias and fxDDTexEnv bias block (455aae9, unchanged by the merge 61e0fb9), and 0.1.106's
    (88d45a2). tests/native/test_icd_lodbias_exit.c compiles both and drives them in lockstep: every
    event sequence up to length 4 and random sequences, on both boards, under six forced-bias
    configurations. It requires the same grTexLodBiasValue calls after every event, and it checks the
    exit's scope: the rule runs at every setup of a context that is not idle.
  * the exit's inputs: each has one writer, where the native test assumes it
    (lodBiasSet: fxDDTexEnv, which also drops the exit; lodBiasWritten: the rule; fsaa:
    fxMesaCreateContext; fxaalb_cur: fxDoom3ReadSwitches; sh_lbidle: the rule, fxSetupLodBiasChanged,
    and the reset's memset of the whole fxShadow).
  * the forced bias is fixed per configuration: it may differ between contexts (fsaa), never within
    one context's setups. fxDoom3ReadSwitches reads the switches once (its once-guard, fxem_mode's
    three results) from its two callers; fsaa is set once, before the board opens; FX_LOD_BIAS is read
    once into a static (review 2, finding 2).
  * the real setup paths: tests/native/harness/icd_lodbias_real.c (test_icd_lodbias_real.py) built
    from 88d45a2's verbatim fxsetup.c / fxddtex.c / fxapi.c. It passes all six scenarios on both boards
    with the same Glide call stream as 455aae9, call for call.
  * mutants: the native test fails for each planted defect. An exit that fires with an application
    bias set, after a bias was written, or with a forced bias. A write, the application's bias or a
    reset that does not drop it. An exit taken for the whole context. An exit that never fires.

Skips loudly without a retro3dfx-gl clone holding the commits, or without a host C compiler.
Regenerate the pin after a deliberate fork change:  python3 tests/python/test_icd0106_lodbias_exit.py --write-pin
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402
import test_icd_lodbias_real as real  # noqa: E402  (its _func, _shadow_decl, harness build and runs)

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
NATIVE = ROOT / "tests" / "native"
PIN = NATIVE / "fxlbexit_pin.h"
TEST_C = NATIVE / "test_icd_lodbias_exit.c"
Q = "455aae9b8db9f2c32cb265d460ce8a0df6c9c84e"      # 0.1.106-quality I4 (review)
MERGE = "61e0fb9826dcb4d25c180ff5b690e4a1278efe38"  # retro3dfx-0106: 0.1.105 + 0.1.106-quality
CAND = "88d45a2226304b65c39b60d6ea65a8cdf878f81a"   # retro3dfx-0106: the exit + the layout fix
G = "src/mesa/drivers/glide/"
SETUP, DDTEX, API, DD, DRV, LODBIAS = (G + "fxsetup.c", G + "fxddtex.c", G + "fxapi.c", G + "fxdd.c",
                                       G + "fxdrv.h", G + "fxlodbias.h")
PROTO = re.compile(r"(?m)^static void fxSetupLodBiasRule\(fxMesaContext fxMesa, GrChipID_t tmu, GLuint unit\)\n"
                   r"   __attribute__\(\(__noinline__\)\);\n")


def _clone():
    if shutil.which("git") is None:
        pytest.skip("no git - the ICD 0.1.106 LOD bias exit test did NOT run")
    for cr in (CR, fss.MAIN_CR):
        b = cr / "build"
        if not b.is_dir():
            continue
        for c in sorted(b.iterdir()):
            if (c / ".git").exists() and all(fss.has_ref(c, r) for r in (Q, MERGE, CAND)):
                return c
    pytest.skip(f"no retro3dfx-gl clone holds {Q[:8]}, {MERGE[:8]} and {CAND[:8]} (ICD 0.1.106, branch "
                f"retro3dfx-0106) - the LOD bias exit test did NOT run")


def _cc():
    cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the ICD 0.1.106 LOD bias exit test did NOT run")
    return cc


def texenv_block(src):
    """fxDDTexEnv's `if (pname == GL_TEXTURE_LOD_BIAS_EXT) {...}`, whole lines, as written"""
    body = real._func(src, "fxDDTexEnv")
    i = body.index("if (pname == GL_TEXTURE_LOD_BIAS_EXT) {")
    start = body.rindex("\n", 0, i) + 1
    j, depth = body.index("{", i) + 1, 1
    while depth:
        depth += {"{": 1, "}": -1}.get(body[j], 0)
        j += 1
    return body[start:j] + "\n"


def q_setup(src):
    return real._func(src, "fxSetupLodBias") + "\n"


def x_setup(src):
    """from fxSetupLodBiasRule's prototype to the end of fxSetupLodBiasChanged, as written"""
    m = PROTO.search(src)
    assert m, "fxsetup.c: fxSetupLodBiasRule's noinline prototype was not found"
    ch = real._func(src, "fxSetupLodBiasChanged")
    end = src.index(ch) + len(ch)
    region = src[m.start():end] + "\n"
    names = re.findall(r"(?m)^(?:static\s+)?(?:__inline\s+)?void\s*\n?(\w+)\(", region)
    assert names == ["fxSetupLodBiasRule", "fxSetupLodBiasRule", "fxSetupLodBias", "fxSetupLodBiasChanged"], names
    return region


def gen_pin(c):
    qs, xs = fss.show(c, Q, SETUP), fss.show(c, CAND, SETUP)
    qt, xt = fss.show(c, Q, DDTEX), fss.show(c, CAND, DDTEX)
    parts = [
        (1, "Q setup", Q, SETUP, q_setup(qs)),
        (2, "X setup", CAND, SETUP, x_setup(xs)),
        (3, "Q texenv", Q, DDTEX, texenv_block(qt)),
        (4, "X texenv", CAND, DDTEX, texenv_block(xt)),
    ]
    out = [
        "/* fxlbexit_pin.h - GENERATED: VERBATIM fork text (voidsstr/retro3dfx-gl) for\n",
        " * tests/native/test_icd_lodbias_exit.c. Written by\n",
        " *   python3 tests/python/test_icd0106_lodbias_exit.py --write-pin\n",
        " * and checked against the fork byte for byte by that test. Do not edit it by hand.\n",
        f" *   Q  {Q[:12]}  ICD 0.1.106-quality (I4 after its review); the merge\n",
        f" *      {MERGE[:12]} keeps this text: fxsetup.c fxSetupLodBias, fxddtex.c\n",
        " *      fxDDTexEnv's GL_TEXTURE_LOD_BIAS_EXT block\n",
        f" *   X  {CAND[:12]}  ICD 0.1.106 (branch retro3dfx-0106): fxsetup.c from\n",
        " *      fxSetupLodBiasRule's prototype to fxSetupLodBiasChanged, and fxddtex.c\n",
        " *      fxDDTexEnv's GL_TEXTURE_LOD_BIAS_EXT block\n",
        " * FXLBX_PART picks one: 1 Q setup, 2 X setup, 3 Q texenv block, 4 X texenv block. */\n",
    ]
    for n, what, ref, path, text in parts:
        out.append(("#if" if n == 1 else "#elif") + f" FXLBX_PART == {n}\n")
        out.append(f"/* @@ {what}: {ref[:12]} {path} */\n")
        out.append(text)
    out.append("#else\n#error \"FXLBX_PART must be 1-4\"\n#endif\n")
    return "".join(out)


def pin_part(pin, n):
    """the verbatim text of part n of a pin"""
    m = re.search(r"(?ms)^#(?:el)?if FXLBX_PART == %d\n/\* @@ [^\n]*\*/\n(.*?)^#(?:elif|else)" % n, pin)
    assert m, n
    return m.group(1)


def build_native(tmp, pin_text=None, defines=(), tag="t"):
    """compile tests/native/test_icd_lodbias_exit.c as tests/run_all.sh does; a pin_text replaces the pin"""
    d = Path(tmp) / tag
    d.mkdir(parents=True, exist_ok=True)
    args = [_cc(), "-std=c11", "-O0", "-g", "-Wall", "-I", str(NATIVE), "-I", str(NATIVE / "stubs")]
    if pin_text is not None:
        p = d / "fxlbexit_mutant_pin.h"
        p.write_text(pin_text)
        args += [f'-DFXLBX_PIN_FILE="{p}"']
    args += [f"-D{x}" for x in defines]
    exe = d / "lbexit"
    r = subprocess.run(args + [str(TEST_C), "-o", str(exe), "-lm"], capture_output=True, text=True)
    assert r.returncode == 0, f"{tag}: did not build:\n{r.stderr[-3000:]}"
    assert "warning" not in r.stderr, f"{tag}: warnings:\n{r.stderr[-3000:]}"
    return exe


def run_native(exe):
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout + r.stderr


# --------------------------------------------------------------------------------------------- pin

def test_the_pin_is_the_forks_text_byte_for_byte():
    c = _clone()
    assert PIN.read_text() == gen_pin(c), ("tests/native/fxlbexit_pin.h is not the fork's text at "
                                           f"{Q[:8]} / {CAND[:8]} - regenerate it with --write-pin")


def test_the_merge_keeps_0106_qualitys_rule_and_texenv_block():
    """the reference side of the equivalence is the merge's own code: the merge 61e0fb9 changed
    neither 0.1.106-quality's fxSetupLodBias nor its fxDDTexEnv bias block, nor fxlodbias.h, and
    88d45a2 leaves fxlodbias.h alone too (the native test includes fxlodbias_pin.h, == 455aae9's)"""
    c = _clone()
    assert q_setup(fss.show(c, MERGE, SETUP)) == q_setup(fss.show(c, Q, SETUP))
    assert texenv_block(fss.show(c, MERGE, DDTEX)) == texenv_block(fss.show(c, Q, DDTEX))
    for ref in (MERGE, CAND):
        assert fss.show(c, ref, LODBIAS) == fss.show(c, Q, LODBIAS), ref
    assert (NATIVE / "fxlodbias_pin.h").read_text() == fss.show(c, Q, LODBIAS)


# ----------------------------------------------------------------------- what the native test assumes

def _functions(src):
    """[(name, body start, body end)]: every function body of `src`, a '{' and a '}' at column 0
    (the Mesa style every file here follows)"""
    out = []
    for m in re.finditer(r"(?m)^\{", src):
        head = src[max(0, m.start() - 2000):m.start()]
        n = re.search(r"(\w+)\s*\([^;{}]*\)\s*\Z", head)
        e = re.compile(r"(?m)^\}").search(src, m.end())
        if n and e:
            out.append((n.group(1), m.start(), e.end()))
    return out


def _writers(text, pattern):
    """the functions of `text` (comments stripped) holding a match of `pattern`; "<file scope>" for one
    outside every function body"""
    src = fss.strip_comments(text)
    fns = _functions(src)
    out = set()
    for m in re.finditer(pattern, src):
        hit = [n for n, a, b in fns if a < m.start() < b]
        out.add(hit[0] if hit else "<file scope>")
    return out


def _tree_writers(c, ref, needle, pattern):
    """{path: functions}: every .c/.h under the fork's src/ at `ref` with a match of `pattern` outside
    comments (`needle`, a plain string the match holds, finds the files)"""
    r = subprocess.run(["git", "-C", str(c), "grep", "-l", "-F", needle, ref, "--", "src/*.c", "src/*.h"],
                       capture_output=True, text=True)
    assert r.returncode in (0, 1), r.stderr
    hits = {}
    for line in r.stdout.split():
        path = line.split(":", 1)[1]
        w = _writers(fss.show(c, ref, path), pattern)
        if w:
            hits[path] = w
    return hits


def test_each_input_of_the_exit_has_the_one_writer_the_native_test_assumes():
    c = _clone()
    W = lambda needle, pattern: _tree_writers(c, CAND, needle, pattern)  # noqa: E731
    assert W("lodBiasSet", r"lodBiasSet\[[^\]]*\]\s*=[^=]") == {DDTEX: {"fxDDTexEnv"}}
    assert W("lodBiasWritten", r"lodBiasWritten\s*=[^=]") == {SETUP: {"fxSetupLodBiasRule"}}
    assert W("fsaa", r"->fsaa\s*=[^=]") == {API: {"fxMesaCreateContext"}}
    # its definition's constant initializer, and the one read of RETROGL_AA_LOD_BIAS
    assert W("fxaalb_cur", r"\bfxaalb_cur\s*=[^=]") == {SETUP: {"<file scope>", "fxDoom3ReadSwitches"}}
    assert W("MaxTextureLodBias", r"MaxTextureLodBias\s*=[^=]") == {
        DD: {"fxDDInitFxMesaContext"}, "src/mesa/main/context.c": {"_mesa_init_constants"}}
    assert W("sh_lbidle", r"sh_lbidle\[[^\]]*\]\s*=[^=]") == {
        SETUP: {"fxSetupLodBiasRule", "fxSetupLodBiasChanged"}}
    assert W("sh_lodbias", r"\bsh_lodbias\b") == {SETUP: {"<file scope>", "fxSetupLodBiasRule"}}
    assert W("fxSetupLodBiasChanged", r"\bfxSetupLodBiasChanged\s*\(\s*\)\s*;") == {DDTEX: {"fxDDTexEnv"}}
    assert W("fxSetupShadowReset", r"\bfxSetupShadowReset\s*\(\s*\)\s*;") == {
        API: {"fxMesaCreateContext", "fxMesaMakeCurrent"}}
    # the rule is the one caller; fxg.c's trap_ wrapper (FX_TRAP_GLIDE builds) passes a call on, and
    # glide3x_dxe.c is the DJGPP build's empty stub
    assert W("grTexLodBiasValue", r"\bgrTexLodBiasValue\s*\(") == {
        SETUP: {"fxSetupLodBiasRule"}, G + "fxg.c": {"trap_grTexLodBiasValue"},
        G + "glide3x_dxe.c": {"<file scope>"}}
    # fxShadow is cleared whole only by the reset; the other memsets clear the combine shadows (I5)
    setup = fss.strip_comments(fss.show(c, CAND, SETUP))
    whole = re.findall(r"memset\(&fxShadow,", setup)
    parts = set(re.findall(r"memset\(&fxShadow\.(\w+),", setup))
    assert len(whole) == 1 and parts == {"sh_ccomb", "sh_acomb", "sh_tcomb"}, (whole, parts)
    assert not re.search(r"memcpy\(&fxShadow|\bfxShadow\s*=[^=]", setup)


def _block(text, head):
    """the `{...}` block that follows `head` in `text`, braces included"""
    i = text.index(head)
    j, depth = text.index("{", i) + 1, 1
    while depth:
        depth += {"{": 1, "}": -1}.get(text[j], 0)
        j += 1
    return text[i:j]


def test_the_forced_bias_cannot_change_once_a_context_has_its_board():
    """Review 2, finding 2. The native test drives the forced bias as a constant of each configuration.
    It may differ between contexts (fsaa), but it never changes within one context's run of setups.
    These are the fork facts that make that true, at 88d45a2:
      (a) fxaalb_cur has one writer, fxDoom3ReadSwitches (test_each_input_of_the_exit_... above);
      (b) fxDoom3ReadSwitches reads the switches once: it returns at once while fxem_mode_cur >= 0, and
          fxem_mode() returns only FXEM_NONE, FXEM_DOOM3 or FXEM_ALL (0, 1, 2);
      (c) it is called from the shadow reset's first-call block (if (fxst_on < 0)) and from
          fxDDInitExtensions, nowhere else;
      (d) a context's fsaa is set once, in fxMesaCreateContext, before its board opens and before its
          first shadow reset;
      (e) FX_LOD_BIAS is read once, into a function-static, and RETROGL_AA_LOD_BIAS once, by (b)."""
    c = _clone()
    W = lambda needle, pattern: _tree_writers(c, CAND, needle, pattern)  # noqa: E731
    setup_raw = fss.show(c, CAND, SETUP)
    # (b) the once-guard is the function's first statement; fxem_mode_cur's writers are its definition
    # (-1) and this function
    rs = fss.strip_comments(real._func(setup_raw, "fxDoom3ReadSwitches"))
    first = rs[rs.index("{") + 1:].split(";")[0].split()
    assert first == ["if", "(fxem_mode_cur", ">=", "0)", "return"], first
    assert W("fxem_mode_cur", r"\bfxem_mode_cur\s*=[^=]") == {SETUP: {"<file scope>", "fxDoom3ReadSwitches"}}
    assert re.search(r"(?m)^int fxem_mode_cur = -1,", fss.strip_comments(setup_raw))
    d3h = fss.show(c, CAND, G + "fxdoom3.h")
    for name, v in (("FXEM_NONE", 0), ("FXEM_DOOM3", 1), ("FXEM_ALL", 2)):
        assert re.search(r"(?m)^#define %s\s+%d$" % (name, v), d3h), name
    em = fss.strip_comments(real._func(d3h, "fxem_mode"))
    assert set(re.findall(r"\bmode\s*=\s*(\w+)", em)) == {"FXEM_NONE", "FXEM_DOOM3", "FXEM_ALL"}, em
    assert re.findall(r"\breturn\b[^;]*;", em) == ["return mode;"], em
    # (c) the two callers, and in the reset only inside the first-call block
    assert W("fxDoom3ReadSwitches", r"\bfxDoom3ReadSwitches\s*\(\s*\)\s*;") == {
        SETUP: {"fxSetupShadowReset"}, DD: {"fxDDInitExtensions"}}
    reset = fss.strip_comments(real._func(setup_raw, "fxSetupShadowReset"))
    assert reset.count("fxDoom3ReadSwitches();") == 1
    assert "fxDoom3ReadSwitches();" in _block(reset, "if (fxst_on < 0)")
    # (d) one assignment of fsaa, in fxMesaCreateContext, before the board open and the first reset
    api = fss.show(c, CAND, API)
    cr = fss.strip_comments(real._func(api, "fxMesaCreateContext"))
    assert len(re.findall(r"->fsaa\s*=[^=]", cr)) == 1
    k = re.search(r"->fsaa\s*=[^=]", cr).start()
    assert k < cr.index("grSstWinOpen(") and k < cr.index("grSstWinOpenExt(") and k < cr.index("fxSetupShadowReset();")
    # (e) FX_LOD_BIAS: read inside the static's first-call test, the static written only there; read
    # elsewhere only for fxMesaCreateContext's log line (which takes the decision from fxForcedLodBias)
    f = fss.strip_comments(real._func(setup_raw, "fxForcedLodBias"))
    assert "static float lodbias = 1e30f;" in f
    once = _block(f, "if (lodbias > 1e29f)")
    assert 'getenv("FX_LOD_BIAS")' in once and f.count('getenv("FX_LOD_BIAS")') == 1
    assert len(re.findall(r"\blodbias\s*=[^=]", f)) == 2 and len(re.findall(r"\blodbias\s*=[^=]", once)) == 1
    assert W("FX_LOD_BIAS", r'getenv\("FX_LOD_BIAS"\)') == {SETUP: {"fxForcedLodBias"}, API: {"fxMesaCreateContext"}}
    assert "own_lb = fxForcedLodBias(NULL);" in cr
    assert W("RETROGL_AA_LOD_BIAS", r'getenv\("RETROGL_AA_LOD_BIAS"\)') == {SETUP: {"fxDoom3ReadSwitches"}}


def test_the_reset_drops_the_exit_and_the_texenv_block_drops_it_for_every_unit():
    c = _clone()
    setup = fss.show(c, CAND, SETUP)
    decl = real._shadow_decl(setup)
    assert re.search(r"(?m)^   void \*sh_lbidle\[2\];$", decl), "sh_lbidle must be a member of fxShadow"
    reset = fss.strip_comments(real._func(setup, "fxSetupShadowReset"))
    assert "memset(&fxShadow, 0xff, sizeof(fxShadow));" in reset
    blk = fss.strip_comments(texenv_block(fss.show(c, CAND, DDTEX)))
    # dropped before the unit test, so an application bias on ANY unit drops it
    assert blk.index("fxSetupLodBiasChanged();") < blk.index("if (u < 2")
    mk = fss.strip_comments(real._func(fss.show(c, CAND, API), "fxMesaMakeCurrent"))
    assert mk.index("grGlideSetState(") < mk.index("fxSetupShadowReset();")


def test_the_native_models_fixed_inputs_are_the_forks():
    """test_icd_lodbias_exit.c models fxForcedLodBias after its one read, MaxTextureLodBias as 8 and the
    board types as fxglidew.h's: hold the fork to the same"""
    c = _clone()
    setup = fss.show(c, CAND, SETUP)
    assert real._func(setup, "fxForcedLodBias") == real._func(fss.show(c, Q, SETUP), "fxForcedLodBias")
    f = fss.strip_comments(real._func(setup, "fxForcedLodBias"))
    assert "if (lodbias != 0.0f)\n      return lodbias;" in f
    assert "return (fxMesa && fxMesa->fsaa > 1) ? fxaalb_cur : 0.0f;" in f
    rule = fss.strip_comments(real._func(setup, "fxSetupLodBiasRule"))
    assert rule.count("fxForcedLodBias(") == 1, "the native test counts rule runs by its fxForcedLodBias calls"
    assert re.search(r"ctx->Const\.MaxTextureLodBias = /\*textureLevels - 1\*/8;", fss.show(c, CAND, DD))
    gw = fss.show(c, CAND, G + "fxglidew.h")
    for name, v in (("Voodoo3", 5), ("Voodoo4", 6), ("Voodoo5", 7)):
        assert re.search(r"GR_SSTTYPE_%s = %d" % (name, v), gw), name
    t = TEST_C.read_text()
    for name, v in (("Voodoo3", 5), ("Voodoo4", 6), ("Voodoo5", 7)):
        assert f"#define GR_SSTTYPE_{name} {v}" in t
    assert "MaxTextureLodBias = 8.0f" in t


def test_the_layout_is_0_1_105s():
    """the I4 fields moved into padding: no field of 0.1.105's context moves (the full measurement is
    tests/python/test_icd0106_layout.py)"""
    c = _clone()
    drv = fss.strip_comments(fss.show(c, CAND, DRV))
    i = drv.index("GLboolean fsaa;")
    assert drv[i:].split(";")[1].strip() == "GLboolean lodBiasSet[2]"
    assert drv[i:].split(";")[2].strip() == "GLboolean lodBiasWritten"
    assert "lodBiasIdle" not in drv


# ------------------------------------------------------------------------------------- native test

def test_the_native_test_passes(tmp_path):
    rc, out = run_native(build_native(tmp_path))
    assert rc == 0 and "PASSED" in out, out[-4000:]
    for what in ("two TMUs", "one TMU", "two-TMU core"):
        assert re.search(r"(?m)^exhaustive, %s: \d+ sequences .* ok$" % what, out), (what, out[-2000:])
    assert re.search(r"(?m)^ok random: \d+ sequences", out), out[-2000:]
    assert not re.search(r"(?m)^FAIL", out), out[-2000:]


# --------------------------------------------------------------------- the real setup paths (harness)

def _extract_cand(c, ref):
    """test_icd_lodbias_real's extract, with 0.1.106's three functions in place of fxSetupLodBias"""
    setup, ddtex, api = (fss.show(c, ref, p) for p in (SETUP, DDTEX, API))
    lodbias = fss.show(c, ref, LODBIAS)
    cur = re.search(r"(?m)^static fxMesaContext fxMesaCurrentCtx = NULL;$", api)
    assert cur
    names = ["fxSetupShadowReset", "fxForcedLodBias", "fxSetupLodBiasRule", "fxSetupLodBias",
             "fxSetupLodBiasChanged", "fxSetupSingleTMU_NoLock", "fxSetupDoubleTMU_NoLock"]
    parts = ['#include "fxlodbias.h"', real._shadow_decl(setup)] + [real._func(setup, n) for n in names]
    parts += [real._func(ddtex, "fxDDTexEnv"), cur.group(0), real._func(api, "fxMesaMakeCurrent")]
    return lodbias, "\n\n".join(parts) + "\n"


def test_the_real_setup_paths_send_0106_qualitys_calls_call_for_call(tmp_path):
    c = _clone()
    q = real._scenarios(real._build(tmp_path, "q", *real._extract(c, Q)))
    x = real._scenarios(real._build(tmp_path, "x", *_extract_cand(c, CAND)))
    assert set(q) == set(x) and len(x) == 12
    for key in sorted(x):
        (rq, oq), (rx, ox) = q[key], x[key]
        assert rq == 0 and rx == 0 and "PASSED: 0 failure(s)" in ox, (key, ox)
        assert real._stream(ox) == real._stream(oq), (key, "the same Glide calls as 455aae9, call for call")
        assert real._writes(ox) == real._writes(oq), key


# ---------------------------------------------------------------------------------------- mutants

def _mutate(pin, part, old, new):
    body = pin_part(pin, part)
    assert body.count(old) == 1, (part, old)
    return pin.replace(body, body.replace(old, new))


PRED = ("      if (!fxMesa->lodBiasSet[0] && !fxMesa->lodBiasSet[1] &&\n"
        "          forced == 0.0f && !fxMesa->lodBiasWritten)\n")
WRAP = "   if (tmu < 2 && fxShadow.sh_lbidle[tmu] == (void *) fxMesa)\n"
DROP = "   fxShadow.sh_lbidle[0] = fxShadow.sh_lbidle[1] = NULL;\n   grTexLodBiasValue"
NO_WRITTEN = "      if (!fxMesa->lodBiasSet[0] && !fxMesa->lodBiasSet[1] &&\n          forced == 0.0f)\n"
NO_FORCED = "      if (!fxMesa->lodBiasSet[0] && !fxMesa->lodBiasSet[1] &&\n          !fxMesa->lodBiasWritten)\n"
MUTANTS = [
    # (name, pin part, old, new, -D defines, the failures the native test must report)
    ("the exit fires with an application bias set", 2, PRED,
     "      if (forced == 0.0f && !fxMesa->lodBiasWritten)\n", (), ("equivalence", "scope")),
    # another context's write left under the exit; and a context's own write on one TMU leaves the
    # other TMU's exit taken in a context that is no longer idle
    ("a write does not drop the exit", 2, DROP, "   grTexLodBiasValue", (), ("equivalence", "scope")),
    ("the exit fires after a bias was written", 2, PRED, NO_WRITTEN, (), ("scope",)),
    ("the exit fires with a forced bias", 2, PRED, NO_FORCED, (), ("scope",)),
    ("the application's bias does not drop the exit", 4, "      fxSetupLodBiasChanged();\n", "", (),
     ("equivalence", "scope", "fires")),
    ("the exit is taken for the whole context", 2, WRAP,
     "   if (tmu < 2 && (fxShadow.sh_lbidle[0] == (void *) fxMesa || "
     "fxShadow.sh_lbidle[1] == (void *) fxMesa))\n", (), ("equivalence", "fires")),
    ("the exit never fires", 2, WRAP, "   if (tmu > 2)\n", (), ("fires",)),
    ("a shadow reset does not drop the exit (the skip kept outside fxShadow)", 2, None, None,
     ("FXLBX_RESET_KEEPS_IDLE",), ("equivalence", "fires")),
]


def _kinds(out):
    return {k for k in ("equivalence", "scope", "fires") if f"FAIL {k}:" in out}


@pytest.mark.parametrize("name,part,old,new,defines,kinds", MUTANTS, ids=[m[0] for m in MUTANTS])
def test_a_mutant_fails(tmp_path, name, part, old, new, defines, kinds):
    pin = PIN.read_text()
    text = pin if old is None else _mutate(pin, part, old, new)
    rc, out = run_native(build_native(tmp_path, text, defines, tag="m"))
    assert rc != 0 and _kinds(out) == set(kinds), (name, out[-3000:])


@pytest.mark.parametrize("name,new", [("lodBiasWritten left out", NO_WRITTEN), ("forced left out", NO_FORCED)])
def test_the_written_and_forced_terms_hold_the_exit_to_its_scope_and_change_no_call(tmp_path, name, new):
    """without them the exit would also fire in a context that wrote a bias or has a forced one, where
    the shadow holds what the rule would write again: no call changes (this run, without the scope
    check, passes), so only the scope check sees it - the terms keep the exit to the idle context
    the task names, and the README says so"""
    rc, out = run_native(build_native(tmp_path, _mutate(PIN.read_text(), 2, PRED, new), ("FXLBX_NO_SCOPE",),
                                      tag="s"))
    assert rc == 0 and "PASSED" in out, (name, out[-3000:])


if __name__ == "__main__":
    if sys.argv[1:] == ["--write-pin"]:
        for cr in (CR, fss.MAIN_CR):
            b = cr / "build"
            for cl in (sorted(b.iterdir()) if b.is_dir() else ()):
                if (cl / ".git").exists() and all(fss.has_ref(cl, r) for r in (Q, MERGE, CAND)):
                    PIN.write_text(gen_pin(cl))
                    print(f"wrote {PIN} from {cl}")
                    sys.exit(0)
        sys.exit("no clone holds the commits")
    sys.exit(__doc__)
