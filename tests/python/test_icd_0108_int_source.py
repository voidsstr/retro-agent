"""voodoo-cleanroom ICD 0.1.108-int (clean-room lane): ICD 0.1.106 and the NV10 S5 line in one candidate.

Fork voidsstr/retro3dfx-gl, branch retro3dfx-0108-int, merge commit 15a6742:
  - ours   = 30e2152 (retro3dfx-0108-nv10s5, ICD 0.1.107-nv10s5, DLL f4cc1a6b): GL_NV_register_combiners
             behind RETROGL_NV10, P4 in the flat mode (S4) and the ratio mode (S5); unset = 0.1.105;
  - theirs = 88d45a2 (retro3dfx-0106, ICD 0.1.106, DLL 8b5f1da7): 0.1.105 + the 0.1.106-quality fixes
             (I4 the LOD bias per TMU, I5, I8, I10, the FXT1 fetch row) + fxSetupLodBias's early exit;
  - base   = b42ed8d (retro3dfx-0105, ICD 0.1.105, DLL a73eb2b5).
The build is DLL 2a627af5 (GL_VERSION "1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.108-int]"; GL_RENDERER is
unchanged). Evidence: voodoo-cleanroom/vcr-kmd/evidence/perf_1224/icd0108/README.md. Host, Wine and Docker
only: NOT RUN ON SILICON.

What this file checks, each against the old value as well:
  - the merge: its parents, its base, every path one line's change, the build tag the one conflict
    (a three-way merge of each file both lines changed gives the merge's text, with the tag resolved);
  - the tag and the renderer: fxdd.c's tag per ref, fxDDGetString and fxapi.c's renderer sprintf the same
    text in all four refs (id Tech 3 and Torque reset their graphics when GL_RENDERER changes);
  - every ICD pin in tests/native that names a fork file equals the merged file byte for byte, and the
    LOD-bias exit's pin (fxlbexit_pin.h) and the FXT1 encoder's (fxt1e_pin.h) hold at the merge;
  - the grTexLodBiasValue, getenv and log call sites: the merge's change from each parent is exactly
    the other line's change from 0.1.105;
  - the context layout (struct tfxMesaContext): no member of either parent moves;
  - the 0.1.106-quality harnesses (the tests' own, run at the merge beside their own refs): I4's setup
    paths send 0.1.106-quality's Glide calls, I5's wrappers drop the classic shadows, I10's wgl
    unsubclasses the remembered window, the FXT1 fetches use the block-rounded width - and S5 fails
    each where 0.1.105 did;
  - the DLL: the merge build, both lines' strings, the imports and exports of 0.1.106 and S5, no SSE2,
    the fldcw/ldmxcsr of S5 function for function;
  - the Wine probes and the DOOM 3 1.3.1 demo1 runs as the evidence folder records them, and MD5SUMS.

Every check skips LOUDLY when the fork, a commit, the DLL, a compiler or the evidence it reads is absent.
The reused helpers are the 0.1.106-quality tests' and the NV10 tests' own (imported, not copied).
"""
import hashlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402
import test_fxt1_encoder_pin as fxe  # noqa: E402
import test_icd0106_lodbias_exit as lbx  # noqa: E402
import test_icd_extshadow_classic_real as i5r  # noqa: E402
import test_icd_fxt1_fetch_real as fxt1r  # noqa: E402
import test_icd_lodbias_real as lbr  # noqa: E402
import test_icd_nv10_source as nv  # noqa: E402
import test_icd_quality_source as qs  # noqa: E402
import test_icd_unsubclass_real as i10r  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CR = ROOT / "voodoo-cleanroom"
NATIVE = ROOT / "tests" / "native"
EVID = CR / "vcr-kmd" / "evidence" / "perf_1224" / "icd0108"
EVID5 = CR / "vcr-kmd" / "evidence" / "perf_1223" / "icdnv10s5"      # S5's evidence: DOOM 3 runs 7 and 8
LAYOUT_TOOL = CR / "vcr-kmd" / "evidence" / "perf_1223" / "icd0106" / "checks" / "ctxlayout.py"
GLIDE = "src/mesa/drivers/glide"

BASE = "b42ed8da30da757a88d430e12394751b4f8ef2da"   # retro3dfx-0105: ICD 0.1.105 (a73eb2b5), the merge base
CAND = "88d45a2226304b65c39b60d6ea65a8cdf878f81a"   # retro3dfx-0106: ICD 0.1.106 (8b5f1da7), "theirs"
S5R = "30e2152ed39d0e1c6881d18470a3c057a2f945ab"    # retro3dfx-0108-nv10s5: ICD 0.1.107-nv10s5 (f4cc1a6b), "ours"
INT = "15a6742d316f4e704d1d498f260a1e7c0ed22c19"    # retro3dfx-0108-int: the merge
Q = "455aae9b8db9f2c32cb265d460ce8a0df6c9c84e"      # retro3dfx-0106-quality: I4 after its review
OLD104 = "372aa8afc68e3ee27cc508fe9621d772bc94e5c6"  # retro3dfx-0104: the 0.1.106-quality tests' old value
REFS = (BASE, CAND, S5R, INT, Q, OLD104)
TAGS = {INT: "0.1.108-int", S5R: "0.1.107-nv10s5", CAND: "0.1.106", BASE: "0.1.105"}
BOTH = {f"{GLIDE}/{f}" for f in ("fxdd.c", "fxdrv.h", "fxsetup.c", "fxsetup.h")}

DLL = EVID / "opengl32_retail_v0.1.108-int_2a627af5.dll"
DLL_MD5 = "2a627af581df26de0f240320f9d9705a"
DLL_SIZE = 3059590
DLL106 = "opengl32_retail_v0.1.106_8b5f1da7.dll"
DLL106_MD5 = "8b5f1da7c7a72098219d5c37441ffd48"
DLL5 = "opengl32_retail_v0.1.107-nv10s5_f4cc1a6b.dll"
DLL5_MD5 = "f4cc1a6b857671ebb929ab5fbad2334a"
IMPORTS = EVID / "logs" / "build" / "imports_8a3216ff.txt"   # objdump -p's "<dll> <name>", en_US.UTF-8 sort
IMPORTS_MD5 = "8a3216ffc4bb6f20d06d9b86bdce3648"             # S5's figure for 26623b36 and f4cc1a6b
EXPORTS = EVID / "logs" / "build" / "exports_caba8641.txt"
EXPORTS_MD5 = "caba86416543c92755bbe703f544f66f"
MOBJDUMP = shutil.which("i686-w64-mingw32-objdump")
NV_STR = b"RETROGL_CAP:RETROGL_NV10=ratio"
LB_STR = b"lodbias: the application set GL_TEXTURE_LOD_BIAS_EXT"
GLIDE_STUBS = ("fxg.c", "fxg.h", "glide3x_dxe.c")   # Glide's own wrappers: no driver call site


# ------------------------------------------------------------------------------------------- the fork

_CLONE = []


def _clone():
    if _CLONE:
        return _CLONE[0]
    if shutil.which("git") is None:
        pytest.skip("no git - the ICD 0.1.108-int checks did NOT run")
    roots = []
    for cr in (CR, fss.MAIN_CR):
        b = cr / "build"
        if b.is_dir():
            for d in sorted(b.iterdir()):
                roots += [d, d / "build" / "retro3dfx-gl"]
    for c in roots:
        if (c / ".git").exists() and all(fss.has_ref(c, r) for r in REFS):
            _CLONE.append(c)
            return c
    pytest.skip("no retro3dfx-gl clone holds " + ", ".join(r[:8] for r in REFS)
                + " - the ICD 0.1.108-int checks did NOT run")


def _git(*args):
    r = subprocess.run(["git", "-C", str(_clone())] + list(args), capture_output=True, text=True)
    return r.returncode, r.stdout


def _show(ref, path):
    return fss.show(_clone(), ref, path)


def _show_or_none(ref, path):
    try:
        return _show(ref, path)
    except FileNotFoundError:
        return None


def _blob(ref, path):
    rc, out = _git("ls-tree", ref, "--", path)
    assert rc == 0, (ref, path)
    return out.split()[2] if out.strip() else None


def _changed(a, b):
    rc, out = _git("diff", "--name-only", a, b)
    assert rc == 0, (a, b)
    return set(out.split())


def _parents(ref):
    rc, out = _git("rev-list", "--parents", "-n", "1", ref)
    assert rc == 0, ref
    return out.split()[1:]


def _merge_base(a, b):
    rc, out = _git("merge-base", a, b)
    assert rc == 0, (a, b)
    return out.strip()


def _is_ancestor(older, newer):
    return fss.is_ancestor(_clone(), older, newer)


def _driver_files(ref):
    rc, out = _git("ls-tree", "--name-only", ref, GLIDE + "/")
    assert rc == 0, ref
    return [p for p in out.split() if p.endswith((".c", ".h"))]


def _merge_file(ours, base, theirs):
    """git merge-file of three texts: (conflicts, the result)"""
    with tempfile.TemporaryDirectory(prefix="icd0108_mf_") as d:
        d = Path(d)
        for n, t in (("ours", ours), ("base", base), ("theirs", theirs)):
            (d / n).write_text(t, encoding="latin-1")
        r = subprocess.run(["git", "merge-file", "-p", "-L", "ours", "-L", "base", "-L", "theirs",
                            str(d / "ours"), str(d / "base"), str(d / "theirs")], capture_output=True)
        assert r.returncode >= 0, r.stderr
        return r.returncode, r.stdout.decode("latin-1")


CONFLICT = re.compile(r"<<<<<<< ours\n(.*?)=======\n(.*?)>>>>>>> theirs\n", re.S)
TAGLINE = re.compile(r'(?m)^static const char rgl_build_tag\[\] = "\[voodoo-cleanroom ([^\]]+)\]";$')
TAGFMT = 'static const char rgl_build_tag[] = "[voodoo-cleanroom %s]";\n'
RENDERER = re.compile(r"sprintf\(fxMesa->rendererString,[^;]*;", re.S)


def test_int_the_merge_has_both_lines_as_its_parents():
    assert _parents(INT) == [S5R, CAND]             # ours (the NV10 S5 line) first, then 0.1.106
    assert _merge_base(S5R, CAND) == BASE           # both lines start at 0.1.105
    assert _is_ancestor(S5R, INT) and _is_ancestor(CAND, INT) and _is_ancestor(Q, INT)
    # old: neither line had the other, and S5 had none of 0.1.106-quality
    assert not _is_ancestor(CAND, S5R) and not _is_ancestor(S5R, CAND) and not _is_ancestor(Q, S5R)


def test_int_every_path_is_one_lines_change_and_the_tag_is_the_one_conflict():
    po, pt = _changed(BASE, S5R), _changed(BASE, CAND)
    assert (len(po), len(pt), po & pt) == (26, 8, BOTH)
    assert _changed(BASE, INT) == po | pt              # no other path changed
    for p in sorted(po - pt):
        assert _blob(INT, p) == _blob(S5R, p) != _blob(BASE, p), ("the NV10 line's", p)
    for p in sorted(pt - po):
        assert _blob(INT, p) == _blob(CAND, p) != _blob(BASE, p), ("0.1.106's", p)
    for p in sorted(BOTH):
        ours, base, theirs, merged = (_show(r, p) for r in (S5R, BASE, CAND, INT))
        rc, out = _merge_file(ours, base, theirs)
        assert merged not in (ours, theirs), p         # old: either parent's file lacks the other's hunks
        if p.endswith("/fxdd.c"):
            # the one conflict: each line's build tag, the merge naming its own
            assert rc == 1 and CONFLICT.findall(out) == [(TAGFMT % TAGS[S5R], TAGFMT % TAGS[CAND])], out[:400]
            assert CONFLICT.sub(lambda m: TAGFMT % TAGS[INT], out) == merged
        else:
            assert rc == 0 and out == merged, p


def test_int_the_build_tag_is_the_integrations_and_gl_renderer_did_not_change():
    for ref, tag in TAGS.items():
        assert TAGLINE.findall(_show(ref, f"{GLIDE}/fxdd.c")) == [tag], ref[:8]
    # GL_VERSION is Mesa's own answer, a space and the tag; the code is the same in all four refs
    get = {r: lbr._func(_show(r, f"{GLIDE}/fxdd.c"), "fxDDGetString") for r in TAGS}
    assert get[INT] == get[S5R] == get[CAND] == get[BASE]
    assert '"%s %s"' in get[INT] and "rgl_build_tag" in get[INT]
    assert re.search(r"case GL_RENDERER:\s*return \(GLubyte \*\)fxMesa->rendererString;", get[INT])
    # GL_RENDERER: fxapi.c's one sprintf, the same statement in all four
    rs = {r: RENDERER.findall(_show(r, f"{GLIDE}/fxapi.c")) for r in TAGS}
    assert len(rs[INT]) == 1 and rs[INT] == rs[S5R] == rs[CAND] == rs[BASE]
    assert '"Mesa %s v0.62 %s%s"' in rs[INT][0]


# ------------------------------------------------------------------------------------------ the pins

COMMON_PINS = {    # neither line changed these: 0.1.105's files at all four refs
    "fxcolor16_pin.h": f"{GLIDE}/fxcolor16.h", "fxcube_pin.h": f"{GLIDE}/fxcube.h",
    "fxd3pal_pin.h": f"{GLIDE}/fxd3pal.h", "fxd3pal_sse_pin.h": f"{GLIDE}/fxd3psse.h",
    "fxdoom3_pin.h": f"{GLIDE}/fxdoom3.h", "fxlsplit_pin.h": f"{GLIDE}/fxlsplit.h",
    "fxstatetex_pin.h": f"{GLIDE}/fxstatetex.h", "fxstrip_pin.h": f"{GLIDE}/fxstrip.h",
    "fxtexcomp_pin.h": f"{GLIDE}/fxtexcomp.h", "fxubcol_pin.h": f"{GLIDE}/fxubcol.h",
    "retrogen_pin.h": "src/mesa/main/retrogen.h", "texround16_pin.h": "src/mesa/main/texround16.h",
    "t_reuse_pin.h": "src/mesa/tnl/t_reuse.h", "t_vboguard_pin.h": "src/mesa/tnl/t_vboguard.h",
}
NV_PINS = {        # the NV10 line's (S1-S5): absent in 0.1.106
    "fxnv10_pin.h": f"{GLIDE}/fxnv10.h", "fxnvhw_pin.h": f"{GLIDE}/fxnvhw.h",
    "fxnvmatch_pin.h": f"{GLIDE}/fxnvmatch.h", "fxnvratio_pin.h": f"{GLIDE}/fxnvratio.h",
    "fxnvspec_pin.h": f"{GLIDE}/fxnvspec.h",
}
Q_PINS = {"fxlodbias_pin.h": f"{GLIDE}/fxlodbias.h"}   # 0.1.106's (I4): absent in S5


def _bytes(ref, path):
    t = _show_or_none(ref, path)
    return None if t is None else t.encode("latin-1")


def _pin(name):
    p = NATIVE / name
    assert p.exists(), f"tests/native/{name} is missing"
    return p.read_bytes()


def test_int_every_icd_pin_equals_the_merged_file():
    for name, path in {**COMMON_PINS, **NV_PINS, **Q_PINS}.items():
        assert _bytes(INT, path) == _pin(name), f"tests/native/{name} is not {path} at {INT[:8]}"
    for name, path in COMMON_PINS.items():
        assert _bytes(BASE, path) == _bytes(CAND, path) == _bytes(S5R, path) == _pin(name), name
    for name, path in NV_PINS.items():          # old: 0.1.106 has none of them
        assert _bytes(S5R, path) == _pin(name) and _bytes(CAND, path) is None is _bytes(BASE, path), name
    for name, path in Q_PINS.items():           # old: S5 has no fxlodbias.h
        assert _bytes(CAND, path) == _pin(name) and _bytes(S5R, path) is None is _bytes(BASE, path), name
    # fxcaps.h: S5's (the NV10 markers); 0.1.106 left 0.1.105's
    caps = {r: _show(r, f"{GLIDE}/fxcaps.h") for r in (BASE, CAND, S5R, INT)}
    assert caps[INT] == caps[S5R] != caps[CAND] == caps[BASE]
    assert "RETROGL_CAP:RETROGL_NV10=ratio" in caps[INT] and "RETROGL_NV10" not in caps[CAND]
    # the LOD-bias exit's pin (0.1.106's fxsetup.c and fxDDTexEnv text) is the merge's text
    pin = (NATIVE / "fxlbexit_pin.h").read_text()
    assert lbx.pin_part(pin, 2) == lbx.x_setup(_show(INT, lbx.SETUP))
    assert lbx.pin_part(pin, 4) == lbx.texenv_block(_show(INT, lbx.DDTEX))
    with pytest.raises(AssertionError, match="fxSetupLodBiasRule"):   # old: S5 has no rule function
        lbx.x_setup(_show(S5R, lbx.SETUP))
    assert lbx.texenv_block(_show(S5R, lbx.DDTEX)) != lbx.pin_part(pin, 4)
    # the FXT1 encoder's pin is in the merged texcompress_fxt1.c verbatim; the file is 0.1.106's
    # (its fetch-row fix), not S5's
    fx = {r: _show(r, "src/mesa/main/texcompress_fxt1.c") for r in (S5R, CAND, INT)}
    blk = fxe._block((NATIVE / "fxt1e_pin.h").read_text(encoding="latin-1"))
    assert fxe._block(fx[INT]) == blk == fxe._block(fx[S5R])
    assert fx[INT] == fx[CAND] != fx[S5R]


# ------------------------------------------------------------------------------------- the call sites

def _sites(texts, call, skip=()):
    n = {}
    for p, t in texts.items():
        f = p.rsplit("/", 1)[1]
        if f in skip:
            continue
        for fn, k in qs._sites(t, call).items():
            n[(f, fn)] = n.get((f, fn), 0) + k
    return n


def _delta(a, b):
    return {k: a.get(k, 0) - b.get(k, 0) for k in sorted(set(a) | set(b)) if a.get(k, 0) != b.get(k, 0)}


SITE_DELTAS = {   # (0.1.106's change from 0.1.105, the NV10 line's change from 0.1.105)
    "lodbias": ({("fxddtex.c", "fxDDTexEnv"): -2, ("fxsetup.c", "fxSetupLodBiasRule"): 1,
                 ("fxsetup.c", "fxSetupSingleTMU_NoLock"): -3}, {}),
    "env": ({("fxddtex.c", "fxDDTexImage2D"): -2, ("fxddtex.c", "fx_trace_tex"): 1},     # I8: read once
            {("fxnvdraw.c", "fxnvInstall"): 2, ("fxsetup.c", "fxDoom3ReadSwitches"): 1}),
    "log": ({("fxddtex.c", "fxDDTexEnv"): 1},
            {("fxapi.c", "fxMesaCreateContext"): 1, ("fxnvdraw.c", "fxnvDestroy"): 4,
             ("fxnvdraw.c", "fxnvInstall"): 3, ("fxnvdraw.c", "fxnvRatioInit"): 2}),
}


def test_int_the_lod_bias_env_and_log_sites_are_both_lines_and_nothing_else():
    texts = {r: {p: _show(r, p) for p in _driver_files(r)} for r in (BASE, CAND, S5R, INT)}
    calls = {"lodbias": ("grTexLodBiasValue", GLIDE_STUBS), "env": (qs.ENV, ()), "log": (qs.LOG, ())}
    for what, (call, skip) in calls.items():
        s = {r: _sites(texts[r], call, skip) for r in texts}
        d106, dnv = SITE_DELTAS[what]
        assert _delta(s[CAND], s[BASE]) == d106, (what, "0.1.106's change")
        assert _delta(s[S5R], s[BASE]) == dnv, (what, "the NV10 line's change")
        # the merge: each line's change on top of the other, nothing more
        assert _delta(s[INT], s[CAND]) == dnv and _delta(s[INT], s[S5R]) == d106, what
    # new: one grTexLodBiasValue writer; old: S5 (and 0.1.105) wrote it from two functions, five calls
    assert _sites(texts[INT], "grTexLodBiasValue", GLIDE_STUBS) == {("fxsetup.c", "fxSetupLodBiasRule"): 1}
    assert _sites(texts[S5R], "grTexLodBiasValue", GLIDE_STUBS) == {
        ("fxddtex.c", "fxDDTexEnv"): 2, ("fxsetup.c", "fxSetupSingleTMU_NoLock"): 3}


# ----------------------------------------------------------------------------------------- the layout

_LAY = {}
NV_MEMBERS = ["nvm", "d3palDot3Key", "d3palNvLq", "nvSerial", "nvLobe", "nvP4Vec", "nvP4Zero",
              "nvP4Cap", "nvP4Zc", "nvP4Scale", "nvP4Put", "nvr"]


def _layout_tool():
    if not LAYOUT_TOOL.exists():
        pytest.skip(f"{LAYOUT_TOOL} absent - the 0.1.108-int layout was NOT measured")
    spec = importlib.util.spec_from_file_location("ctxlayout", LAYOUT_TOOL)
    m = importlib.util.module_from_spec(spec)
    keep, sys.dont_write_bytecode = sys.dont_write_bytecode, True   # no __pycache__ in the evidence folder
    try:
        spec.loader.exec_module(m)
    finally:
        sys.dont_write_bytecode = keep
    if shutil.which(m.CROSS + "gcc") is None:
        pytest.skip(f"no {m.CROSS}gcc - the 0.1.108-int layout was NOT measured")
    return m


def _layout(ref):
    t = _layout_tool()
    if ref not in _LAY:
        work = Path(tempfile.mkdtemp(prefix="icd0108_lay_"))
        try:
            _LAY[ref] = t.measure_ref(_clone(), ref, work)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    return _LAY[ref]


def test_int_the_context_moves_no_member_of_either_line():
    t = _layout_tool()
    s5, cand, m = _layout(S5R), _layout(CAND), _layout(INT)
    assert (m["sizeof"], m["align"]) == (s5["sizeof"], s5["align"]) == (2968, 4)
    rows, added = t.compare(s5, m)
    assert t.moved(rows) == [], t.table(s5, m, "s5", "int", only_moved=True)
    assert [(n, o, s) for n, o, s, _ in added] == [("lodBiasSet", 2577, 2), ("lodBiasWritten", 2579, 1)]
    rows, added = t.compare(cand, m)
    assert t.moved(rows) == [], t.table(cand, m, "0.1.106", "int", only_moved=True)
    assert [n for n, _, _, _ in added] == NV_MEMBERS
    at = {n: (o, s) for n, o, s in m["members"]}
    assert at["fsaa"] == (2576, 1) and at["nvr"] == (2964, 4)
    # old: 0.1.106 is 0.1.105's size with the I4 fields in its padding; S5 has no I4 fields
    assert (cand["sizeof"], len(cand["members"]), len(s5["members"]), len(m["members"])) == (2828, 113, 123, 125)
    assert "lodBiasSet" not in {n for n, _, _ in s5["members"]}
    assert "nvr" not in {n for n, _, _ in cand["members"]}


# ----------------------------------------------- the 0.1.106-quality harnesses, run at the merge too

_RUNS = {}


def _cached(kind, texts, fn):
    """a harness result by the source it was built from (a mutant that changes no source is not rebuilt)"""
    h = hashlib.sha256("\0".join("\1" if x is None else x for x in texts).encode("latin-1")).hexdigest()
    if (kind, h) not in _RUNS:
        _RUNS[(kind, h)] = fn()
    return _RUNS[(kind, h)]


def _i4(tmp, tag, lodbias, extract):
    return _cached("i4", (lodbias, extract), lambda: lbr._scenarios(lbr._build(tmp, tag, lodbias, extract)))


def test_int_i4_the_setup_paths_send_0106_qualitys_glide_calls(tmp_path):
    c = _clone()
    q = _i4(tmp_path, "q", *lbr._extract(c, Q))
    x = _i4(tmp_path, "cand", *lbx._extract_cand(c, CAND))
    m = _i4(tmp_path, "int", *lbx._extract_cand(c, INT))
    assert set(m) == set(q) == set(x) and len(m) == 12
    for k in sorted(m):
        (rq, oq), (rx, ox), (rm, om) = q[k], x[k], m[k]
        assert rm == 0 and "PASSED: 0 failure(s)" in om, (k, om[-2000:])
        assert lbr._stream(om) == lbr._stream(oq) == lbr._stream(ox), (k, "455aae9's calls, call for call")
        assert lbr._writes(om) == lbr._writes(oq) == lbr._writes(ox), k
    # old: S5 has 0.1.105's setup paths (no fxlodbias.h) and fails exactly what 0.1.104 fails
    s5x = lbr._extract(c, S5R)
    assert s5x == lbr._extract(c, BASE) and s5x[0] is None
    s5, old = _i4(tmp_path, "s5", *s5x), _i4(tmp_path, "old", *lbr._extract(c, OLD104))
    assert set(s5) == set(m)
    for k in sorted(s5):
        rc, out = s5[k]
        want = lbr.OLD_WRONG.get(k[1], ())
        assert sorted(lbr._failed(out)) == sorted(want) and (rc != 0) == bool(want), (k, out[-1500:])
        assert lbr._stream(out) == lbr._stream(old[k][1]), (k, "0.1.104's calls")
        if want:
            assert lbr._stream(out) != lbr._stream(m[k][1]), k


def _i5(tmp, tag, statetex, inc):
    def run():
        d = tmp / tag
        d.mkdir()
        (d / "fxstatetex.h").write_text(statetex)
        (d / "extshadow_extract.inc").write_text(inc)
        exe = d / "h"
        r = subprocess.run([i5r._cc(), "-O0", "-std=gnu99", "-Wall", "-Wno-unused-function", "-I", str(d),
                            str(i5r.HARNESS), "-o", str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, f"{tag}: the I5 harness did not build:\n{r.stderr[-3000:]}"
        out = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
        return out.returncode, out.stdout
    return _cached("i5", (statetex, inc), run)


def test_int_i5_the_ext_combine_wrappers_drop_the_classic_shadows(tmp_path):
    _clone()
    m = _i5(tmp_path, "int", *i5r._extract(INT))
    new = _i5(tmp_path, "new", *i5r._extract(i5r.NEW))
    assert m[0] == 0 and "PASSED: 0 failure(s)" in m[1] and "FAIL" not in m[1], m[1][-2000:]
    for mode in ("on", "off"):
        assert i5r._stream(m[1], mode) == i5r._stream(new[1], mode), mode
    # old: S5 has 0.1.104's wrappers - 0.1.104's six failures (five shadow-off cases and the off random
    # stream) and its off stream
    s5, old = _i5(tmp_path, "s5", *i5r._extract(S5R)), _i5(tmp_path, "old", *i5r._extract(OLD104))
    fails = [ln for ln in s5[1].splitlines() if ln.startswith("FAIL ")]
    assert s5[0] == 1 and "FAILED: 6 failure(s)" in s5[1] and len(fails) == 6, s5[1][-2000:]
    assert all(ln.startswith(("FAIL shadow off: ", "FAIL off: ")) for ln in fails), fails
    assert fails == [ln for ln in old[1].splitlines() if ln.startswith("FAIL ")]
    assert i5r._stream(s5[1], "off") == i5r._stream(old[1], "off") != i5r._stream(m[1], "off")
    assert i5r._stream(s5[1], "on") == i5r._stream(m[1], "on")


def _i10(tmp, tag, src):
    return _cached("i10", (src,), lambda: i10r._scenarios(i10r._build(tmp, tag, src)))


def test_int_i10_wgl_unsubclasses_the_remembered_window(tmp_path):
    src = {r: _show(r, i10r.WGL) for r in (S5R, CAND, INT)}
    assert src[INT] == src[CAND] != src[S5R]
    m, s5 = _i10(tmp_path, "int", src[INT]), _i10(tmp_path, "s5", src[S5R])
    assert sorted(m) == list(i10r.SCENARIOS)
    for s, (rc, out) in m.items():
        assert rc == 0 and "PASSED: 0 failure(s)" in out, (s, out[-1500:])
    # old: S5 has 0.1.104's fxwgl.c - right where the window is found again, wrong where 0.1.104 is
    for s in i10r.BOTH_RIGHT:
        assert s5[s][0] == 0, (s, s5[s][1][-1500:])
    for s, checks in i10r.OLD_WRONG.items():
        rc, out = s5[s]
        assert rc == 1 and all(f"FAIL {chk}:" in out for chk in checks), (s, out[-1500:])
        assert all(any(ln.startswith(f"FAIL {chk}:") for chk in checks)
                   for ln in out.splitlines() if ln.startswith("FAIL ")), s


def _fxt1(tmp, tag, ref):
    """test_icd_fxt1_fetch_real's run at `ref` (its own extract, codec and harness)"""
    root = fss.export_tree(_clone(), ref, tmp / f"src_{tag}", fxt1r.PATHS)
    texts = tuple((root / p).read_text(encoding="latin-1") for p in fxt1r.PATHS)

    def run():
        d = tmp / tag
        d.mkdir()
        fxt1, ddtex = texts[0], texts[3]
        parts = [fxt1r._func(fxt1, "fxt1_fetch_width")] if "fxt1_fetch_width(" in fxt1 else []
        parts += [fxt1r._func(fxt1, n) for n in fxt1r.MESA_FETCH] + [fxt1r._func(ddtex, n) for n in fxt1r.FX_FETCH]
        (d / "fxt1_fetch_extract.inc").write_text("\n\n".join(parts) + "\n")
        (d / "codec.c").write_text(fxt1r.codec_host._host_codec(root))
        exe = d / "h"
        r = subprocess.run([fxt1r._cc(), "-O1", "-w", "-I", str(d), "-I", str(root / GLIDE), str(d / "codec.c"),
                            str(fxt1r.HARNESS), "-lm", "-o", str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, f"{tag}: the FXT1 harness did not build:\n{r.stderr[-3000:]}"
        out = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
        assert out.returncode == 0 and out.stdout.rstrip().endswith("done"), out.stdout[-2000:] + out.stderr
        rows = re.findall(r"^fetch (\w+) (\d+) (\d+) bad (\d)$", out.stdout, re.M)
        return [(n, int(w), int(h), b == "1") for n, w, h, b in rows]
    return _cached("fxt1", texts, run)


def test_int_fxt1_the_fetches_use_the_block_rounded_width(tmp_path):
    m, s5 = _fxt1(tmp_path, "int", INT), _fxt1(tmp_path, "s5", S5R)
    assert len(m) == len(s5) == 6 * 49
    assert [r for r in m if r[3]] == []
    # old: S5 has 0.1.105's fetches - wrong exactly where the image is narrower than a block (w < 8)
    # and taller than one (h > 4): 6 fetches x 3 widths x 4 heights
    assert [r[:3] for r in s5 if r[3]] == [r[:3] for r in s5 if r[1] < 8 and r[2] > 4]
    assert sum(r[3] for r in s5) == 72


# --------------------------------------------------------------------------------------------- the DLL

_DIS = {}


def _need_dll():
    if not DLL.exists():
        pytest.skip(f"{DLL} absent (never committed; logs/build/m1_15a6742.txt built it) - the "
                    f"0.1.108-int DLL was NOT checked")
    if not MOBJDUMP:
        pytest.skip("no i686-w64-mingw32-objdump - the 0.1.108-int DLL was NOT checked")
    data = DLL.read_bytes()
    assert hashlib.md5(data).hexdigest() == DLL_MD5 and len(data) == DLL_SIZE, "not the 0.1.108-int DLL"
    return data


def _disasm(path):
    k = hashlib.md5(Path(path).read_bytes()).hexdigest()
    if k not in _DIS:
        _DIS[k] = nv._disasm(path)
    return _DIS[k]


def _named_imports(path):
    """objdump -p's named imports as "<dll> <name>" (logs/tools/impmd5.sh's rows)"""
    out = subprocess.run([MOBJDUMP, "-p", str(path)], capture_output=True, text=True, check=True).stdout
    rows, dll = [], None
    for ln in out.splitlines():
        f = ln.split()
        if "DLL Name:" in ln and len(f) >= 3:
            dll = f[2]
        elif len(f) >= 4 and f[1] == "<none>":
            rows.append(f"{dll} {f[3]}")
    return rows


def _fpctl(funcs):
    out = {}
    for f, v in funcs.items():
        n = sum(1 for i in v if i[1] in ("fldcw", "ldmxcsr"))
        if n:
            out[f] = n
    return out


def test_int_the_dll_is_the_merge_build_with_no_sse2():
    data = _need_dll()
    assert b"[voodoo-cleanroom 0.1.108-int]" in data
    # old: neither parent's tag
    assert b"[voodoo-cleanroom 0.1.107-nv10s5]" not in data and b"[voodoo-cleanroom 0.1.106]" not in data
    assert NV_STR in data and nv.MODE5.encode() in data and LB_STR in data   # both lines' code
    # the imports and exports of 0.1.106 and S5 (logs/build: their lists, md5s as S5 reported them)
    for p, md5 in ((IMPORTS, IMPORTS_MD5), (EXPORTS, EXPORTS_MD5)):
        if not p.exists():
            pytest.skip(f"{p} absent - the 0.1.108-int DLL's tables were NOT compared")
        assert hashlib.md5(p.read_bytes()).hexdigest() == md5, p
    assert sorted(_named_imports(DLL)) == sorted(IMPORTS.read_text().splitlines()) and len(_named_imports(DLL)) == 195
    assert sorted(nv._exports(DLL)) == EXPORTS.read_text().splitlines() and len(nv._exports(DLL)) == 966
    funcs = _disasm(DLL)
    assert len(funcs) > 6000 and sum(len(v) for v in funcs.values()) > 400000, "the DLL was not disassembled"
    bad = sorted({f for f, v in funcs.items() for i in v if nv._sse2(i[1], i[2])})
    assert bad == [], f"SSE2 in {bad[:20]}"
    fp = _fpctl(funcs)
    assert (sum(fp.values()), len(fp)) == (604, 58)
    log = EVID / "logs" / "build" / "m1_15a6742.txt"
    if log.exists():   # the build log names the tag and the DLL; old: the first build (30e2152) was -nv10s5
        t = log.read_text()
        assert "== driver version: 0.1.108-int ==" in t and DLL_MD5[:8] in t
        assert "== driver version: 0.1.107-nv10s5 ==" in (EVID / "logs" / "build" / "b1_30e2152.txt").read_text()


def _ref_dll(name, md5):
    """a reference DLL (never committed) by its name and md5: this checkout's evidence, the main tree's,
    a sibling worktree's, or the archive ~/.retro-fleet/v5-builds"""
    cands = []
    for ev in (CR / "vcr-kmd" / "evidence", fss.MAIN_CR / "vcr-kmd" / "evidence"):
        cands += sorted(ev.glob(f"*/*/{name}")) + sorted(ev.glob(f"*/{name}"))
    wt = fss.MAIN_CR.parent / ".claude" / "worktrees"
    if wt.is_dir():
        cands += sorted(wt.glob(f"*/voodoo-cleanroom/vcr-kmd/evidence/*/*/{name}"))
    cands += sorted((Path.home() / ".retro-fleet" / "v5-builds").glob(f"*/{name}"))
    for p in cands:
        if p.is_file() and hashlib.md5(p.read_bytes()).hexdigest() == md5:
            return p
    return None


def test_int_the_dll_has_both_lines_and_each_old_dll_only_its_own():
    data = _need_dll()
    d106, d5 = _ref_dll(DLL106, DLL106_MD5), _ref_dll(DLL5, DLL5_MD5)
    if d106 is None or d5 is None:
        pytest.skip(f"{DLL106} or {DLL5} not found (never committed) - the merge was NOT compared with them")
    b106, b5 = d106.read_bytes(), d5.read_bytes()
    assert NV_STR in data and LB_STR in data
    # old: S5's DLL has the NV10 code and not I4's; 0.1.106's has I4's and not the NV10 code
    assert NV_STR in b5 and LB_STR not in b5 and b"[voodoo-cleanroom 0.1.107-nv10s5]" in b5
    assert NV_STR not in b106 and LB_STR in b106 and b"[voodoo-cleanroom 0.1.106]" in b106
    assert sorted(_named_imports(DLL)) == sorted(_named_imports(d106)) == sorted(_named_imports(d5))
    assert nv._exports(DLL) == nv._exports(d106) == nv._exports(d5)
    # the fldcw/ldmxcsr: S5's, function for function; more than 0.1.106 only in NV10 code
    fm, f5, f106 = (_fpctl(_disasm(p)) for p in (DLL, d5, d106))
    assert fm == f5
    more = {f: (f106.get(f, 0), n) for f, n in fm.items() if n != f106.get(f, 0)}
    assert more == {"__mesa_GetIntegerv@8": (82, 84), "_fxnv_lobe": (0, 2), "_fxnvr_g_ensure": (0, 2),
                    "_fxnvSetupTexture_NoLock": (0, 12)}, more
    assert all(f in fm for f in f106)


# --------------------------------------------------------------------------------- the Wine evidence

UNSET_ARMS = ["s4h/d3pal/pu", "s4h/d3pal/pud", "s4h/s4/u4", "s4h/s4/u4d", "s4h/u1", "s4h/u1d", "s4h/u3",
              "s4h/u3d", "s5/u5"]
TNL_ARMS = ["d3off", "d3on", "d3skip", "v3d3", "v3off", "v3on"]
# the arms that set RETROGL_NV10 on the DLL under test and record a draw the NV10 code changes (on 0.1.106,
# which has none, each records something else); the d3pal probe's pf/pfd set it too and draw no combiner
NV_ARMS = ["s4h/f3", "s4h/f3d", "s4h/s3d", "s4h/s3dr", "s4h/s3v", "s4h/s3vr", "s4h/s4/f4", "s4h/s4/f4d",
           "s4h/s4/s4d", "s4h/s4/s4dr", "s4h/s4/s4fold", "s4h/s4/s4nos", "s4h/s4/s4on", "s4h/s4/s4rat",
           "s4h/s4/s4v", "s4h/s4/s4vr", "s5/f5", "s5/r5", "s5/r5d", "s5/r5r"]


def _ev(rel):
    p = EVID / rel
    if not p.exists():
        pytest.skip(f"{p} absent - the 0.1.108-int evidence was NOT checked")
    return p.read_text(encoding="latin-1")


def _arms():
    """logs/wine/arms_md5.txt: {run: {arm: (out md5, out-without-ICD md5, dump md5, the ICD line's tag)}}"""
    runs = {}
    for ln in _ev("logs/wine/arms_md5.txt").splitlines():
        p = ln.split()
        run, arm = p[0].split("/", 1)
        assert (p[1], p[3], p[5], p[7]) == ("out", "out-without-ICD", "dump", "tag"), ln
        runs.setdefault(run, {})[arm] = (p[2], p[4], p[6], p[8])
    return runs


def test_int_the_wine_probes_record_what_both_lines_record():
    a = _arms()
    assert {r: len(v) for r, v in a.items()} == {"R1": 42, "R2": 42, "R4": 9, "R5": 9, "R6": 9, "R7": 6,
                                                  "R8": 42}
    # R1 (the merge) against R2 (S5's DLL), arm for arm: every output but its ICD line, and every dump,
    # equal. The arms on the DLL under test name its tag (31 of 42); the reference arms (0.1.105, S4's
    # 0.1.107-nv10) are the same DLL in both runs and equal whole
    assert set(a["R1"]) == set(a["R2"])
    tags = {}
    for arm, (out, noicd, dump, tag) in a["R1"].items():
        out2, noicd2, dump2, tag2 = a["R2"][arm]
        assert (noicd, dump) == (noicd2, dump2), arm
        if tag == TAGS[INT]:   # old: S5's DLL names its own tag there, so the whole output differs
            assert tag2 == TAGS[S5R] and out != out2, arm
        else:
            assert tag == tag2 and out == out2 and tag in ("0.1.105", "0.1.107-nv10"), arm
        tags[tag] = tags.get(tag, 0) + 1
    assert tags == {TAGS[INT]: 31, "0.1.105": 8, "0.1.107-nv10": 3}
    # RETROGL_NV10 unset: the merge records what 0.1.106 records (R4, 8b5f1da7, the unset arms alone; R8,
    # the same DLL under all 42 arms, records R4's arms byte for byte)
    assert sorted(a["R4"]) == UNSET_ARMS and set(a["R8"]) == set(a["R1"])
    for arm in UNSET_ARMS:
        assert a["R1"][arm][1:3] == a["R4"][arm][1:3] and a["R1"][arm][0] != a["R4"][arm][0], arm
        assert (a["R1"][arm][3], a["R4"][arm][3]) == (TAGS[INT], TAGS[CAND]), arm
        assert a["R8"][arm] == a["R4"][arm], arm
    # old: 0.1.106 under the arms that set RETROGL_NV10 records something else in every arm that draws
    # through the combiners, and the same as the merge everywhere else (the reference DLLs' arms whole)
    for arm, (out, noicd, dump, tag) in a["R8"].items():
        m = a["R1"][arm]
        if arm in NV_ARMS:
            assert tag == TAGS[CAND] and m[3] == TAGS[INT] and noicd != m[1], arm
        elif tag == TAGS[CAND]:
            assert (noicd, dump) == m[1:3] and m[3] == TAGS[INT], arm
        else:
            assert (out, noicd, dump, tag) == m and tag in ("0.1.105", "0.1.107-nv10"), arm
    assert sum(1 for v in a["R8"].values() if v[3] == TAGS[CAND]) == 31
    # the TNL-reuse probe: the merge (R5) = 0.1.106 (R6) = 0.1.105 (R7)
    assert sorted(a["R7"]) == TNL_ARMS
    for arm in TNL_ARMS:
        assert a["R5"][arm][1:3] == a["R6"][arm][1:3] == a["R7"][arm][1:3], arm
        assert (a["R5"][arm][3], a["R6"][arm][3], a["R7"][arm][3]) == (TAGS[INT], TAGS[CAND], TAGS[BASE]), arm
    for f in ("cmp_R1_R2.txt", "cmp_R1_R4.txt", "cmp_R5_R6.txt", "cmp_R4_R8.txt"):
        assert _ev(f"logs/wine/{f}").rstrip().endswith("armcmp: every out and dump EQUAL"), f
    c18 = _ev("logs/wine/cmp_R1_R8.txt")
    assert c18.rstrip().endswith("armcmp: 36 out/dump difference(s)")
    differ = sorted(re.findall(r"(?m)^(\S+): out DIFFER", c18))
    assert differ == NV_ARMS, differ
    assert "s4h/u1: out EQUAL (27 lines, 8 hashes); dump EQUAL (5788 lines, 367 draws)" in _ev("logs/wine/cmp_R1_R4.txt")
    # the harnesses' own verdicts: S3's, S4's and S5's checkers PASS on the merge, as on S5's DLL
    for run, md5 in (("R1", DLL_MD5), ("R2", DLL5_MD5)):
        log = _ev(f"logs/wine/{run}.log")
        assert log.count("RESULT: PASS") == 3 and f"{run} rc=0" in log, run
        for chk in ("nv10s3_check", "nv10s4_check", "nv10s5_check"):
            assert f"{chk}: ICD md5 {md5}" in log, (run, chk)
    # old: 0.1.106 under all 42 arms (R8): every arm runs, and each checker FAILS on what the NV10 code
    # does - no GL_NV_register_combiners in the flat mode, none of S3's/S4's P4 cases, none of S5's
    r8 = _ev("logs/wine/R8.log")
    assert "R8 rc=1" in r8 and r8.count("RESULT: FAIL") == 3 and "RESULT: PASS" not in r8
    assert "did not run" not in r8 and len(re.findall(r"(?m)^\w+ rc=0$", r8)) == 42
    for chk in ("nv10s3_check", "nv10s4_check", "nv10s5_check"):
        assert f"{chk}: ICD md5 {DLL106_MD5}" in r8, chk
    for line in ("  FAIL f3: the extension string is not 0.1.105's plus GL_NV_register_combiners",
                 "  FAIL f4: the extension string is not 0.1.105's plus GL_NV_register_combiners",
                 "FAIL r5: no CASE r_l0", 'FAIL r5: no "nv10 ratio" line', 'FAIL s4rat: no "nv10 ratio" line'):
        assert line + "\n" in r8, line
    # R4 ran the unset arms alone, so its checkers' FAILs are the arms it did not run; only its arms count
    r4 = _ev("logs/wine/R4.log")
    assert "R4 rc=1" in r4 and "FAIL r5: no output (the arm did not run)" in r4
    # tnlreuse_wine's own verdict fails the same way on all three DLLs (0.1.105 too): its expectation, not
    # this merge; every STEP line ok
    fails = set()
    for run, md5 in (("R5", DLL_MD5), ("R6", DLL106_MD5), ("R7", "a73eb2b53d134e16d83e492016f6dbf2")):
        log = _ev(f"logs/wine/{run}.log")
        assert f"tnlreuse_wine: ICD md5 {md5}" in log and f"{run} rc=1" in log, run
        fails |= {ln for ln in log.splitlines() if ln.startswith("tnlreuse_wine: FAILED")}
        steps = re.findall(r"(?m)^(\w+) +STEP \d+", log)
        assert steps and set(steps) == {"ok"}, run
    assert len(fails) == 1 and "d3on: the ICD's totals are not the probe's expectation" in fails.pop()
    # the logs: the merge's lines beyond 0.1.106's are exactly S5's beyond 0.1.105's (logs/tools/logdelta.py)
    ld = _ev("logs/wine/logdelta.txt")
    assert ld.count("rc=0") == 11 and ld.count("rc=1 (1 expected") == 1 and re.findall(r"rc=(\d)", ld).count("1") == 1
    # the extension string: unset = 0.1.106's, byte for byte; RETROGL_NV10=flat adds the one name
    ex = _ev("logs/wine/extstr.txt")
    for run, arm in (("R1/s4h", "u1"), ("R4/s4h", "u1"), ("R1/s4h", "u3"), ("R4/s4h", "u3"), ("R1/s4h/s4", "u4"),
                     ("R4/s4h/s4", "u4"), ("R1/s5", "u5"), ("R4/s5", "u5")):
        assert re.search(rf"(?m)^{re.escape(run)} +{arm} +2717a965da2ffc202cc8659e4508babc 1441$", ex), (run, arm)
    assert re.search(r"(?m)^R1/s4h +s3v +a1b07cafb9d5981dc112b5401ed5a40e 1466$", ex)
    assert re.search(r"(?m)^R1/s4h +f3 +a1b07cafb9d5981dc112b5401ed5a40e 1466$", ex)
    assert "< GL_NV_register_combiners\n" in ex
    # old: 0.1.106 under RETROGL_NV10=flat (R8 f3 and s3v) reports its unset string, the name absent
    for arm in ("u3", "f3", "s3v"):
        assert re.search(rf"(?m)^R8/s4h +{arm} +2717a965da2ffc202cc8659e4508babc 1441$", ex), arm
    assert "diff rc=0 (0: the same words" in ex


# ----------------------------------------------------------------------------- the DOOM 3 live runs

def _json(p):
    if not p.exists():
        pytest.skip(f"{p} absent - the 0.1.108-int DOOM 3 runs were NOT checked")
    return json.loads(p.read_text())


def _near(a, b, keys):
    for k in keys:
        assert abs(a[k] - b[k]) <= max(50, b[k] // 1000), (k, a[k], b[k])


def test_int_the_doom3_runs_pass_s5s_trace_check():
    d3 = EVID / "logs" / "d3"
    r, old = _json(d3 / "run1_check.json"), _json(d3 / "run1_s4checker.json")
    r7 = _json(EVID5 / "logs" / "d3" / "run7_check.json")
    txt, log, qc = _ev("logs/d3/run1_run.txt"), _ev("logs/d3/run1_retrogl.log"), _ev("logs/d3/run1_qconsole.log")
    assert f"opengl32.dll in the tree {DLL_MD5}" in txt and "doom3: exited rc=0" in txt
    assert "cfg wait 2300;vid_restart;wait 120;quit" in txt and "DOOM3.exe aeb70394c2fb93a8d16b727c66fcaf38" in txt
    assert r["header"] == {"exe": "DOOM3.exe", "mode": "ratio", "cap_mb": 1000}
    assert r["pass"] and r["failed"] == [] and r["stage"] == "S4"
    c = r["s5"]["counts"]
    assert c["spec_culls"] == c["color_culls"] == c["color_culls_judged"] > 1000
    q = r["s5"]["ratio_line"]
    assert q["runs"] == q["cullrun"] + q["skip"] == q["nvdcull"] == q["fxcull"] > 40000
    assert q["cullcall"] == q["cullrun"] and q["place"] == q["notp8"] == q["outrun"] == 0
    assert q["e0"] + q["e1"] + q["e2"] + q["e3"] == q["incoh"] + q["far"] + q["unpal"] + q["one"]
    t = r["totals"]
    assert t["unknown"] == t["soft"] == t["unclassified"] == 0 and t["draws"] > 4000000
    assert t["spec"] - q["cullrun"] == r["p4_line"] and t["color"] - q["skip"] == r["programs_line"]["p35"]
    assert "nv10 ratio: P4 render starts" in log and nv.MODE5 in log
    assert "lodbias:" not in log        # I4 changes nothing for DOOM 3 by default: no bias line
    # old: S4's checker on the same trace fails the ratio mode's culls and the totals
    assert old["failed"] == ["kinds", "totals"] and not old["pass"]
    assert old["checks"]["kinds"]["failures"] == r["act"]["p4"] + r["act"]["cull"]
    # S5's run 7 (f4cc1a6b): the same decisions within the run-to-run variance, the same tables
    assert f"opengl32.dll in the tree {DLL5_MD5}" in (EVID5 / "logs" / "d3" / "run7_run.txt").read_text()
    q7 = r7["s5"]["ratio_line"]
    assert r7["pass"] and q["cls"] == q7["cls"] == 4 and q["one"] == q7["one"] == 0
    assert (q["badh"], q["flat"], q["scans"]) == (q7["badh"], q7["flat"], q7["scans"])
    _near(q, q7, ("calls", "l0", "l1", "l2", "l3", "x4", "e0", "e1", "e2", "e3", "incoh", "far", "cullcall", "gsent"))
    # the qconsole: the merge's GL_VERSION, S5's GL_RENDERER; no GUID value written
    q7c = (EVID5 / "logs" / "d3" / "run7_qconsole.log").read_text(encoding="latin-1")
    assert "GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.108-int]\n" in qc
    assert "GL_VERSION: 1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.107-nv10s5]\n" in q7c
    ren = re.findall(r"(?m)^GL_RENDERER: .*$", qc)
    assert ren == re.findall(r"(?m)^GL_RENDERER: .*$", q7c) == ["GL_RENDERER: Mesa Glide v0.62 Voodoo5 (tm)"]
    assert not re.search(r"guid set to (?!<redacted>)", qc, re.I)
    # run 2, the flat mode: S5's checker and S4's both pass, as on S5's run 8
    r2, o2 = _json(d3 / "run2_check.json"), _json(d3 / "run2_s4checker.json")
    r8 = _json(EVID5 / "logs" / "d3" / "run8_check.json")
    assert r2["header"]["mode"] == "flat" and r2["pass"] and o2["pass"] and r8["pass"] and o2["failed"] == []
    assert "cull" not in r2["act"] and r2["p4_line"] == r2["totals"]["spec"]
    assert f"opengl32.dll in the tree {DLL_MD5}" in _ev("logs/d3/run2_run.txt")
    assert "nv10: mode flat, scope DOOM3.exe" in _ev("logs/d3/run2_retrogl.log")
    _near(r2["totals"], r8["totals"], ("draws", "spec", "color", "bump_l"))
    assert not re.search(r"guid set to (?!<redacted>)", _ev("logs/d3/run2_qconsole.log"), re.I)
    # both traces were key-scanned before they were deleted: no hit
    for f in ("logs/d3/keyscan_trace.txt", "logs/d3/keyscan_trace2.txt"):
        assert "files 5, with a hit 0" in _ev(f), f


# ----------------------------------------------------------------------------- the evidence folder

INTEVID = (
    ".gitignore", "README.md", "logs/commands.txt", "logs/keyscan.txt", "logs/layout.txt",
    "logs/build/b1_30e2152.txt", "logs/build/m1_15a6742.txt", "logs/build/imports_8a3216ff.txt",
    "logs/build/exports_caba8641.txt", "logs/merge/merge.txt",
    "logs/tools/penorm.py", "logs/tools/impmd5.sh", "logs/tools/dllcheck.py", "logs/tools/mergecheck.py",
    "logs/tools/funcdiff.py", "logs/tools/i5attr.py", "logs/tools/genharness.py", "logs/tools/armcmp.py",
    "logs/tools/logdelta.py", "logs/tools/armsum.py", "logs/tools/qharness.py", "logs/tools/pins.py",
    "logs/tests/quality_harnesses.txt", "logs/tests/pins.txt", "logs/tests/before.txt",
    "logs/wine/R1.log", "logs/wine/R2.log", "logs/wine/R4.log", "logs/wine/R5.log", "logs/wine/R6.log",
    "logs/wine/R7.log", "logs/wine/arms_md5.txt", "logs/wine/cmp_R1_R2.txt", "logs/wine/cmp_R1_R4.txt",
    "logs/wine/cmp_R5_R6.txt", "logs/wine/extstr.txt", "logs/wine/logdelta.txt", "logs/wine/R8.log",
    "logs/wine/cmp_R4_R8.txt", "logs/wine/cmp_R1_R8.txt", "logs/d3/cleanup.txt",
    "logs/d3/run1_check.txt", "logs/d3/run1_check.json", "logs/d3/run1_s4checker.txt",
    "logs/d3/run1_s4checker.json", "logs/d3/run1_run.txt", "logs/d3/run1_retrogl.log",
    "logs/d3/run1_qconsole.log", "logs/d3/run2_check.txt", "logs/d3/run2_check.json",
    "logs/d3/run2_s4checker.txt", "logs/d3/run2_s4checker.json", "logs/d3/run2_run.txt",
    "logs/d3/run2_retrogl.log", "logs/d3/run2_qconsole.log", "logs/d3/keyscan_trace.txt",
    "logs/d3/keyscan_trace2.txt", "logs/d3/traces.txt", "logs/tests/python.txt",
    "logs/mutation/py_mutants_0108.py", "logs/mutation/py_mutants_0108.txt",
)


def check_gitignore_keeps_the_build_logs(lines):
    """in a scratch repo laid out as this one - voodoo-cleanroom/.gitignore (this checkout's) and the
    evidence folder's .gitignore = `lines` - which of a build log, a lever D build log and a DLL git
    ignores; [] = only the DLL"""
    if not shutil.which("git"):
        pytest.skip("no git - the .gitignore rules were NOT checked")
    cr_rules = (CR / ".gitignore").read_text()
    if "build/" not in cr_rules.split():
        pytest.skip("voodoo-cleanroom/.gitignore has no build/ line any more - the rule this guards is gone")
    p = []
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        subprocess.run(["git", "init", "-q", str(d)], check=True)
        ev = d / "voodoo-cleanroom" / "vcr-kmd" / "evidence" / "perf_1224" / "icd0108"
        ev.mkdir(parents=True)
        (d / "voodoo-cleanroom" / ".gitignore").write_text(cr_rules)
        (ev / ".gitignore").write_text("\n".join(lines) + "\n")
        for rel, want in (("logs/build/m1_15a6742.txt", False), ("logs/defer/build/x.txt", False),
                          ("opengl32_retail_x.dll", True)):
            f = ev / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text("x\n")
            ign = subprocess.run(["git", "-C", str(d), "check-ignore", "-q", str(f)]).returncode == 0
            if ign != want:
                p.append(f"{rel} is {'ignored' if ign else 'not ignored'}")
    return p


def test_int_the_evidence_folder_holds_what_its_md5sums_say():
    sums = EVID / "MD5SUMS"
    if not sums.exists():
        pytest.skip("perf_1224/icd0108/MD5SUMS absent - NOT checked")
    names = {}
    for line in sums.read_text().splitlines():
        if line.strip() and not line.startswith("#"):
            md5, name = line.split(None, 1)
            names[name.strip().lstrip("*")] = md5
    for n in INTEVID:
        assert n in names, n
    assert not [n for n in names if n.endswith(".dll")]        # never a DLL
    assert "MD5SUMS" not in names
    # the review repair (2026-12-24): "*.dll" alone left logs/build/ (and lever D's logs/defer/build/) to
    # voodoo-cleanroom/.gitignore's "build/" line, so git never committed what MD5SUMS lists there
    assert (EVID / ".gitignore").read_text().split() == ["*.dll", "!build/"]
    assert check_gitignore_keeps_the_build_logs(["*.dll", "!build/"]) == []
    # old: the integration phase's own .gitignore loses every build-log folder and still ignores the DLLs
    assert check_gitignore_keeps_the_build_logs(["*.dll"]) == [
        "logs/build/m1_15a6742.txt is ignored", "logs/defer/build/x.txt is ignored"]
    if shutil.which("git") and (ROOT / ".git").exists() and EVID.resolve().is_relative_to(ROOT.resolve()):
        # this checkout (not a copy of the folder elsewhere): a build log is not ignored, a DLL is
        q = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q",
                            str(EVID / "logs" / "build" / "m1_15a6742.txt")])
        assert q.returncode == 1, "logs/build/m1_15a6742.txt is ignored in this checkout"
        q = subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", str(EVID / "x.dll")])
        assert q.returncode == 0, "a DLL in the evidence folder is not ignored in this checkout"
    ks = (EVID / "logs" / "keyscan.txt").read_text()
    hits = re.findall(r"with a hit (\d+)", ks)
    assert hits and set(hits) == {"0"}, hits
    checked = 0
    for n, md5 in names.items():
        p = EVID / n
        if p.exists():
            assert hashlib.md5(p.read_bytes()).hexdigest() == md5, n
            checked += 1
    if not checked:
        pytest.skip("perf_1224/icd0108: no file MD5SUMS names is in this checkout - NOT checked")
