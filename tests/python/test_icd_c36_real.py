"""voodoo-cleanroom ICD 0.1.110-c36 candidate (constant colour on the two-unit draws), RUN on
the host: the fork's own driver over a recording Glide (fork retro3dfx-gl, branch
retro3dfx-0110-c36, pinned below, off the 0.1.109-border candidate b27a0b4).

RETROGL_C36=1 (opt-in) takes a two-unit draw's colour from the constant register when every
vertex of the draw carries one RGBA - Quake III's and RtCW's lightmapped world, rgbGen identity -
so no combine reads the iterated colour and Glide sends no packed colour (PARGB, 4 of a two-unit
vertex's 36 bytes; perf_1223/rtlevers/bytes/README.md s.6). It is correct only if (1) the switch
off is 0.1.109-border's driver exactly, (2) every draw's combine reads the same values it read
before (an iterated colour of a draw of one colour IS that colour, so a constant of that colour
reads the same 8-bit value), and (3) it adds no state validation except the ones it counts: the
constant is chosen only in a texture setup that is pending anyway (a bind, the one-unit <->
two-unit change); a draw that is not one colour while the constant is in force redoes the setup
(c36_forced), and one of another colour rewrites the register (c36_revalued).

The test exports the fork's tree at both commits (git archive from the clone's object store - its
working tree, index and refs are never touched), compiles fxtris.c, fxsetup.c, fxdd.c, fxapi.c,
fxtexman.c, fxddspan.c, fxglidew.c, fxvb.c and Mesa's tnl/t_vb_render.c, main/imports.c and
main/image.c natively, and links tests/native/harness/icd_c36_real.c over them with the recording
Glide test_icd_defer_real.py generates from the fork's glide.h and fxg.h. Per sequence the harness
writes every Glide call (.ev) and, per draw call, the combine state Glide holds, whether Glide
sends PARGB for it (h5 gglide.c _grUpdateParamIndex's requires_it rule), the distinct colours of
its vertices and whether a state call came since the last draw (.st). On the Napalm (combine
extension) path - the Voodoo 5's - and on the classic path (C36_CLASSIC=1: no COMBINE extension):

  - unset, 0 and a garbage value give the base's (b27a0b4) stream, call for call, and the same
    per-draw state;
  - on and off draw the same vertices (every triangle, line and point, each vertex's bytes);
  - every draw's combine reads the same values on and off (an iterated read = the colour of a
    draw of one colour, 'varying' otherwise; a constant read = the register);
  - PARGB is dropped exactly on the two-unit draws of one colour, and only those (c36_cdraws);
  - the validations on = off + c36_forced + c36_revalued, and in the Quake III-shaped streams
    (every draw with a setup pending) both are 0: no validation is added; the combine calls the
    setups make are counted and recorded (on Napalm the iterated TMU's pair is no longer the same
    in the one-unit and two-unit setups, so the state shadow skips fewer of them);
  - GL_BLEND or GL_COMBINE on a unit, lighting, a colour sum, a float colour array, a one-unit
    draw and an alpha that varies are never served (the stream is the switch-off stream);
  - every sequence's counters are the recorded ones; nine mutants of the candidate must FAIL.

Skips LOUDLY when no fork clone holds the pinned commits, when the fork has no Glide headers, or
when there is no host C compiler. NOT RUN ON SILICON: what the chip makes of the stream is the
box's question (voodoo-cleanroom/vcr-kmd/evidence/perf_1225/c36, unarmed).
"""
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402
import test_icd_defer_real as dr  # noqa: E402  (the recording Glide's generators and the build flags)

ROOT = Path(__file__).resolve().parents[2]
CLONES = (ROOT / "voodoo-cleanroom/build/retro3dfx-gl", fss.MAIN_CR / "build/retro3dfx-gl")
HARNESS = ROOT / "tests" / "native" / "harness" / "icd_c36_real.c"

PIN = "dd2420ca990e2e1f7c24dab8f6c5bf40682cdc7d"    # retro3dfx-0110-c36 head: RETROGL_C36
BASE = "b27a0b492a3c0f8fa4ea8eb7b0473465bbbd4ab8"   # retro3dfx-0109-border: the candidate's parent

SEQS = ("q3mix_mm", "q3mix_rm", "q3mix_ma", "q3mix_dm", "q3mix32", "stay", "mismatch", "revalue",
        "afterone", "alpha", "size3", "clip", "strip", "flat", "blendenv", "combineenv", "lighting",
        "colorsum", "floats", "oneunit", "blendafter", "frames")
# the classic path draws DECAL|MODULATE, GL_COMBINE and a two-unit GL_BLEND through swrast
# (fx_check_IsInHardware): Glide never sees them, and the harness has no swrast
CLASSIC_SEQS = tuple(s for s in SEQS if s not in ("q3mix_dm", "combineenv", "blendenv"))
# never served: the stream is the switch-off stream
NEVER = ("alpha", "blendenv", "combineenv", "lighting", "colorsum", "floats", "oneunit")
# every draw has a texture setup pending: C36 may add no validation at all
PENDING_ONLY = ("q3mix_mm", "q3mix_rm", "q3mix_ma", "q3mix_dm", "q3mix32", "size3", "strip",
                "blendafter")

CFGS = {"napalm": {}, "classic": {"C36_CLASSIC": 1}}


def clone():
    for c in CLONES:
        if (c / ".git").exists() and all(fss.has_ref(c, r) for r in (PIN, BASE)):
            return c
    pytest.skip("no retro3dfx-gl clone holds the 0.1.110-c36 commits %s / %s (branch "
                "retro3dfx-0110-c36) - the host run of C36 did NOT run" % (PIN[:7], BASE[:7]))


def build(tree, out, c36, compiler=None):
    compiler = compiler or dr.cc()
    out = Path(out)
    (out / "inc").mkdir(parents=True, exist_ok=True)
    (out / "fakewin").mkdir(parents=True, exist_ok=True)
    (out / "fakewin/windows.h").write_text(dr.FAKE_WINDOWS_H)
    (out / "fakewin/io.h").write_text("/* host fake */\n")
    glide_h = (tree / "glide3/include/glide.h").read_text(errors="replace")
    fxg_h = (tree / "src/mesa/drivers/glide/fxg.h").read_text(errors="replace")
    (out / "inc/glide_rec.inc").write_text(dr.gen_glide_rec(glide_h)[0])
    (out / "inc/glide_ext_rec.inc").write_text(dr.gen_ext_rec(fxg_h)[0])
    flags, inc = dr._flags(tree, out)
    if c36:
        flags = flags + ["-DHAVE_C36"]
    m = tree / "src/mesa"
    srcs = [m / "drivers/glide" / f"{s}.c" for s in dr.DRIVER] + [m / f"{s}.c" for s in dr.MESA]
    objs = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(12, os.cpu_count() or 4)) as ex:
        jobs = []
        for s in srcs:
            obj = out / (s.stem + ".o")
            objs.append(obj)
            jobs.append(ex.submit(dr._compile, compiler, flags, inc, s, obj))
        for j in jobs:
            src, r = j.result()
            assert r.returncode == 0, f"{src} did not build natively:\n{r.stderr[-3000:]}"
    exe = out / "icd_c36_real"
    r = subprocess.run([compiler, *flags, *inc, str(HARNESS), *map(str, objs), "-o", str(exe),
                        "-lm", "-no-pie", "-Wl,--unresolved-symbols=ignore-all"],
                       capture_output=True, text=True)
    assert r.returncode == 0, f"the harness did not build:\n{r.stderr[-4000:]}"
    return exe


def run(exe, outdir, env, seqs):
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    p = subprocess.run([str(exe), str(outdir), *seqs], cwd=str(outdir), env=env,
                       capture_output=True, text=True, timeout=300)
    res = {}
    for ln in p.stdout.splitlines():
        if ln.startswith("SEQ "):
            parts = ln.split()
            res[parts[1]] = dict(kv.split("=", 1) for kv in parts[2:] if "=" in kv)
    assert p.returncode == 0, p.stdout[-3000:] + p.stderr[-3000:]
    assert set(res) == set(seqs), sorted(set(res) ^ set(seqs))
    return res


def text(outdir, seq, ext):
    return (Path(outdir) / f"{seq}.{ext}").read_text()


def prims(outdir, seq):
    """the drawn vertices: every triangle, line and point line of the stream, in order"""
    return [ln for ln in text(outdir, seq, "ev").splitlines() if ln[:2] in ("T ", "L ", "P ", "AT")]


# ---------------------------------------------------------------------------------------------
# a draw's combine state, with every colour read replaced by the value it reads
# ---------------------------------------------------------------------------------------------
IT_A, IT_RGB, K_A, K_RGB, TMU_CA, TMU_CC = 0x08, 0x09, 0x05, 0x06, 0x10, 0x11


def parse_st(line):
    f = line.split()
    assert f[0] == "D", line
    d = {}
    for kv in f[1:]:
        k, v = kv.split("=", 1)
        d[k] = v
    def hx(k):
        return [int(x, 16) for x in d[k].split(",")]
    st = {"pargb": int(d["pargb"]), "ext": hx("ext"), "valid": int(d["valid"]), "nv": int(d["nv"])}
    for k in ("cc", "ac", "ccx", "acx", "tc0", "tc1", "tcx0", "tax0", "tcx1", "tax1", "kx"):
        st[k] = hx(k)
    st["k"] = hx("k")[0]
    st["col"] = d["col"] if d["col"] in ("varying", "none") else hx("col")
    return st


def effective(st):
    """the state with each colour source replaced by what it reads: ('rgb', v) / ('a', v)"""
    col = st["col"]
    it = col[0] if isinstance(col, list) and len(col) == 1 else "varying"
    def rgb(v):
        return ("rgb", v if v == "varying" else v & 0xffffff)
    def alpha(v):
        return ("a", v if v == "varying" else (v >> 24) & 0xff)
    k = st["k"]
    def sub_ext(args, tmu=None):
        out = list(args)
        for i in (0, 2, 4, 6):
            s = args[i]
            if s == IT_RGB:
                out[i] = rgb(it)
            elif s == IT_A:
                out[i] = alpha(it)
            elif tmu is None and s == K_RGB:
                out[i] = rgb(k)
            elif tmu is None and s == K_A:
                out[i] = alpha(k)
            elif tmu is not None and s == TMU_CC:
                out[i] = rgb(st["kx"][tmu])
            elif tmu is not None and s == TMU_CA:
                out[i] = alpha(st["kx"][tmu])
        return tuple(out)
    def sub_classic(args, read):
        f, fac, loc, oth, inv = args
        loc = read(it) if loc == 0 else read(k) if loc == 1 else loc
        oth = read(it) if oth == 0 else read(k) if oth == 2 else oth
        return (f, fac, loc, oth, inv)
    e = {}
    e["cc"] = ("ext", sub_ext(st["ccx"])) if st["ext"][0] == 1 else ("classic", sub_classic(st["cc"], rgb))
    e["ac"] = ("ext", sub_ext(st["acx"])) if st["ext"][1] == 1 else ("classic", sub_classic(st["ac"], alpha))
    for t in (0, 1):
        if st["ext"][2 + t] == 1:
            e[f"t{t}"] = ("ext", sub_ext(st[f"tcx{t}"], t), sub_ext(st[f"tax{t}"], t))
        else:
            e[f"t{t}"] = ("classic", tuple(st[f"tc{t}"]))
    # a texture unit nothing reads draws nothing: on the extension path the colour/alpha
    # combine reads the TMUs only through TEXTURE_RGB / TEXTURE_ALPHA, and TMU0 reads TMU1
    # only through OTHER_TEXTURE_RGB / _ALPHA (an untextured draw keeps the last unit state)
    def srcs(args):
        return {args[i] for i in (0, 2, 4, 6)}
    if st["ext"][0] == 1 and st["ext"][1] == 1 and \
            not (srcs(st["ccx"]) | srcs(st["acx"])) & {0x0f, 0x01}:
        e["t0"] = e["t1"] = "unread"
    elif st["ext"][2] == 1 and not (srcs(st["tcx0"]) | srcs(st["tax0"])) & {0x0e, 0x0d}:
        e["t1"] = "unread"
    return e


def draws(outdir, seq):
    return [parse_st(ln) for ln in text(outdir, seq, "st").splitlines() if ln.startswith("D ")]


# ---------------------------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def work(tmp_path_factory):
    return tmp_path_factory.mktemp("icd_c36_real")


@pytest.fixture(scope="module")
def trees(work):
    root = clone()
    out = {}
    for ref in (PIN, BASE):
        tree = fss.export_tree(root, ref, Path(work) / ("tree-" + ref[:12]), dr.EXPORT_PATHS)
        if not (tree / "glide3/include/glide.h").is_file():
            pytest.skip(f"fork {ref[:7]} has no glide3/include/glide.h - the host run did NOT run")
        out[ref] = tree
    return out


@pytest.fixture(scope="module")
def exes(trees, work):
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        a = ex.submit(build, trees[PIN], work / "build-pin", True)
        b = ex.submit(build, trees[BASE], work / "build-base", False)
        return {"pin": a.result(), "base": b.result()}


SWITCH = {"unset": None, "zero": "0", "garbage": "2", "on": "1"}


@pytest.fixture(scope="module")
def runs(exes, work):
    """{(build, path, switch): (seqs, outdir)}"""
    todo = [("pin", p, s) for p in CFGS for s in SWITCH] + [("base", p, "unset") for p in CFGS] \
        + [("base", p, "on") for p in CFGS]
    res = {}

    def one(key):
        b, p, s = key
        env = dict(CFGS[p])
        if SWITCH[s] is not None:
            env["RETROGL_C36"] = SWITCH[s]
        out = work / f"run-{b}-{p}-{s}"
        seqs = SEQS if p == "napalm" else CLASSIC_SEQS
        return key, (run(exes[b], out, dr.clean_env(**env), seqs), out)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for key, r in ex.map(one, todo):
            res[key] = r
    return res


def seqs_of(path):
    return SEQS if path == "napalm" else CLASSIC_SEQS


def cases():
    return [(p, q) for p in CFGS for q in seqs_of(p)]


# ---------------------------------------------------------------------------------------------
# off = the base
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("switch", ("unset", "zero", "garbage"))
@pytest.mark.parametrize("path,seq", cases())
def test_off_is_the_base_call_for_call(runs, switch, path, seq):
    (bs, bo), (ps, po) = runs[("base", path, "unset")], runs[("pin", path, switch)]
    assert int(ps[seq]["tris"]) + int(ps[seq]["lines"]) > 0, f"{seq}: drew nothing"
    assert text(bo, seq, "ev") == text(po, seq, "ev"), \
        f"{seq} ({path}): RETROGL_C36={SWITCH[switch]} is not the base's Glide stream"
    assert text(bo, seq, "st") == text(po, seq, "st")
    assert ps[seq]["c36_runs"] == "0", ps[seq]


@pytest.mark.parametrize("path", CFGS)
def test_the_base_ignores_the_switch(runs, path):
    (a, ao), (b, bo) = runs[("base", path, "unset")], runs[("base", path, "on")]
    for q in seqs_of(path):
        assert text(ao, q, "ev") == text(bo, q, "ev"), q


def test_the_switch_reads_as_documented(exes, work):
    def one(v):
        env = dr.clean_env() if v is None else dr.clean_env(RETROGL_C36=v)
        p = subprocess.run([str(exes["pin"]), "--switch"], env=env, capture_output=True, text=True,
                           cwd=str(work), timeout=60)
        m = re.search(r"SWITCH c36=(\d+) known=(\d+)", p.stdout)
        assert m, p.stdout + p.stderr
        return int(m.group(1)), int(m.group(2))
    assert one(None) == (0, 1)
    assert one("0") == (0, 1) and one("off") == (0, 1) and one("") == (0, 1)
    assert one("1") == (1, 1) and one("on") == (1, 1) and one(" yes ") == (1, 1)
    assert one("2") == (0, 0) and one("maybe") == (0, 0)


# ---------------------------------------------------------------------------------------------
# on: the same picture, fewer bytes, no validation added
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("path,seq", cases())
def test_on_draws_the_same_vertices(runs, path, seq):
    (_, oo), (_, no) = runs[("pin", path, "unset")], runs[("pin", path, "on")]
    a, b = prims(oo, seq), prims(no, seq)
    assert a and a == b, f"{seq} ({path}): the drawn vertices differ"


@pytest.mark.parametrize("path,seq", cases())
def test_every_draws_combine_reads_the_same_values(runs, path, seq):
    (_, oo), (_, no) = runs[("pin", path, "unset")], runs[("pin", path, "on")]
    off, on = draws(oo, seq), draws(no, seq)
    assert len(off) == len(on) > 0
    for i, (a, b) in enumerate(zip(off, on)):
        assert a["col"] == b["col"], (seq, i)
        ea, eb = effective(a), effective(b)
        assert ea == eb, f"{seq} ({path}) draw {i}: the combine reads other values\n off {ea}\n on  {eb}"


@pytest.mark.parametrize("path,seq", cases())
def test_pargb_is_dropped_exactly_on_the_served_draws(runs, path, seq):
    (_, oo), (ns, no) = runs[("pin", path, "unset")], runs[("pin", path, "on")]
    off, on = draws(oo, seq), draws(no, seq)
    served = 0
    for i, (a, b) in enumerate(zip(off, on)):
        assert a["pargb"] == 1, f"{seq} draw {i}: the base already dropped PARGB (the test is blind)"
        if b["pargb"] == 0:
            served += 1
            assert isinstance(b["col"], list) and len(b["col"]) == 1, \
                f"{seq} ({path}) draw {i}: PARGB dropped on a draw that is not one colour"
            assert b["ext"][0] in (0, 1)
    # c36_cdraws counts pipeline runs; a clipped polygon is a Glide draw call of its own
    cd = int(ns[seq]["c36_cdraws"])
    assert (served > 0) == (cd > 0) and served >= cd, (seq, served, ns[seq])
    if seq in NEVER:
        assert served == 0 and text(oo, seq, "ev") == text(no, seq, "ev"), \
            f"{seq} ({path}): a draw C36 must not serve was served"
    else:
        assert served > 0, f"{seq} ({path}): nothing served - the sequence tests nothing"


@pytest.mark.parametrize("path,seq", cases())
def test_no_validation_is_added_but_the_counted_ones(runs, path, seq):
    (os_, _), (ns, _) = runs[("pin", path, "unset")], runs[("pin", path, "on")]
    a, b = os_[seq], ns[seq]
    added = int(b["c36_forced"]) + int(b["c36_revalued"])
    assert int(b["validated"]) == int(a["validated"]) + added, (seq, path, a, b)
    assert b["draws"] == a["draws"]
    if seq in PENDING_ONLY:
        assert added == 0, f"{seq} ({path}): C36 added {added} validation(s) to a stream whose every draw had a setup pending"


# the counters, per path and sequence: validated (off, on), combine calls (off, on), constant
# writes (off, on), PARGB draws (off, on), c36: chosen, forced, revalued (recorded from the
# pinned head dd2420c). On Napalm a served draw's setup costs one constant write when the value
# changes (the state shadow drops the rest) and the q3mix streams gain 10 combine calls over 24
# setups (the iterated TMU's pair now differs between the one- and two-unit setups); on the
# classic path every two-unit setup writes the register and two more combine calls.
RECORDED = {
    "napalm": {
        "q3mix_mm": (24, 24, 61, 71, 0, 1, 24, 12, 12, 0, 0),
        "q3mix_rm": (24, 24, 71, 71, 0, 1, 24, 12, 12, 0, 0),
        "q3mix_ma": (24, 24, 61, 71, 0, 1, 24, 12, 12, 0, 0),
        "q3mix_dm": (24, 24, 71, 71, 0, 1, 24, 12, 12, 0, 0),
        "q3mix32": (24, 24, 61, 71, 0, 1, 24, 12, 12, 0, 0),
        "stay": (1, 1, 6, 6, 0, 1, 5, 0, 1, 0, 0),
        "mismatch": (1, 2, 6, 8, 0, 1, 4, 3, 1, 1, 0),
        "revalue": (1, 3, 6, 6, 0, 3, 3, 0, 1, 0, 2),
        "afterone": (2, 2, 10, 10, 0, 1, 4, 3, 1, 0, 0),
        "alpha": (1, 1, 6, 6, 0, 0, 1, 1, 0, 0, 0),
        "size3": (2, 2, 6, 6, 0, 2, 2, 0, 2, 0, 0),
        "clip": (2, 2, 6, 8, 0, 1, 7, 3, 1, 0, 0),
        "strip": (2, 2, 6, 6, 0, 1, 2, 0, 2, 0, 0),
        "flat": (2, 2, 6, 8, 0, 1, 2, 1, 1, 0, 0),
        "blendenv": (2, 2, 10, 10, 2, 2, 2, 2, 0, 0, 0),
        "combineenv": (1, 1, 6, 6, 1, 1, 1, 1, 0, 0, 0),
        "lighting": (1, 1, 6, 6, 0, 0, 1, 1, 0, 0, 0),
        "colorsum": (2, 2, 10, 10, 0, 0, 2, 2, 0, 0, 0),
        "floats": (1, 1, 6, 6, 0, 0, 1, 1, 0, 0, 0),
        "oneunit": (3, 3, 11, 11, 0, 0, 3, 3, 0, 0, 0),
        "blendafter": (4, 4, 17, 17, 2, 4, 4, 2, 2, 0, 0),
        "frames": (3, 3, 6, 6, 0, 1, 6, 0, 3, 0, 0),
    },
    "classic": {
        "q3mix_mm": (24, 24, 40, 64, 0, 12, 24, 12, 12, 0, 0),
        "q3mix_rm": (24, 24, 63, 74, 0, 12, 24, 12, 12, 0, 0),
        "q3mix_ma": (24, 24, 40, 64, 0, 12, 24, 12, 12, 0, 0),
        "q3mix32": (24, 24, 40, 64, 0, 12, 24, 12, 12, 0, 0),
        "stay": (1, 1, 4, 4, 0, 1, 5, 0, 1, 0, 0),
        "mismatch": (1, 2, 4, 6, 0, 1, 4, 3, 1, 1, 0),
        "revalue": (1, 3, 4, 4, 0, 3, 3, 0, 1, 0, 2),
        "afterone": (2, 2, 6, 8, 0, 1, 4, 3, 1, 0, 0),
        "alpha": (1, 1, 4, 4, 0, 0, 1, 1, 0, 0, 0),
        "size3": (2, 2, 4, 4, 0, 2, 2, 0, 2, 0, 0),
        "clip": (2, 2, 4, 6, 0, 1, 7, 3, 1, 0, 0),
        "strip": (2, 2, 4, 4, 0, 2, 2, 0, 2, 0, 0),
        "flat": (2, 2, 4, 6, 0, 1, 2, 1, 1, 0, 0),
        "lighting": (1, 1, 4, 4, 0, 0, 1, 1, 0, 0, 0),
        "colorsum": (2, 2, 8, 8, 0, 0, 2, 2, 0, 0, 0),
        "floats": (1, 1, 4, 4, 0, 0, 1, 1, 0, 0, 0),
        "oneunit": (3, 3, 8, 8, 0, 0, 3, 3, 0, 0, 0),
        "blendafter": (4, 4, 14, 14, 2, 4, 4, 2, 2, 0, 0),
        "frames": (3, 3, 4, 4, 0, 3, 6, 0, 3, 0, 0),
    },
}


@pytest.mark.parametrize("path,seq", cases())
def test_the_counters_are_the_recorded_ones(runs, path, seq):
    (os_, _), (ns, _) = runs[("pin", path, "unset")], runs[("pin", path, "on")]
    a, b = os_[seq], ns[seq]
    got = (int(a["validated"]), int(b["validated"]), int(a["combine_calls"]), int(b["combine_calls"]),
           int(a["const_calls"]), int(b["const_calls"]), int(a["pargb_draws"]), int(b["pargb_draws"]),
           int(b["c36_chosen"]), int(b["c36_forced"]), int(b["c36_revalued"]))
    assert got == RECORDED[path][seq], (path, seq, got, RECORDED[path][seq])


def test_the_quake3_streams_save_the_pargb_bytes(runs):
    """the lightmapped draws of the Quake III-shaped stream lose their 4 PARGB bytes a vertex,
    the one-unit draws keep them"""
    (os_, _), (ns, _) = runs[("pin", "napalm", "unset")], runs[("pin", "napalm", "on")]
    for q in ("q3mix_mm", "q3mix_rm", "q3mix_ma", "q3mix_dm", "q3mix32"):
        a, b = os_[q], ns[q]
        assert int(a["pargb_verts"]) == int(a["verts"]) == 1512, a
        # 6 frames x (90 + 72) two-unit vertices served, 6 x (60 + 30) one-unit kept
        assert int(b["pargb_verts"]) == 540 and int(b["c36_cdraws"]) == 12, b


# ---------------------------------------------------------------------------------------------
# mutants (each must fail its sequence)
# ---------------------------------------------------------------------------------------------
def _edit(t, old, new, label):
    assert t.count(old) == 1, f"mutant {label}: the code it edits moved ({t.count(old)} hits)"
    return t.replace(old, new)


MUTANTS = (
    # (label, file, old, new, path, sequence, the check that must catch it)
    ("scan_first_only", "fxc36.h", "   for (i = 1; i < n; i++) {", "   for (i = n; i < n; i++) {",
     "napalm", "mismatch", "reads"),
    ("scan_no_alpha", "fxc36.h", " || (size == 4 && q[3] != p[3]))", ")",
     "napalm", "alpha", "reads"),
    ("size3_alpha_read", "fxc36.h", "((size == 4 ? (unsigned) p[3] : 255u) << 24)",
     "((unsigned) p[3] << 24)", "napalm", "size3", "reads"),
    ("blend_allowed", "fxc36.h", "|| env == FXC36_GL_DECAL || env == FXC36_GL_ADD;",
     "|| env == FXC36_GL_DECAL || env == FXC36_GL_ADD || env == 0x0BE2;",
     "napalm", "blendenv", "reads"),
    ("no_force", "fxc36.h", "   if (!want)\n      return FXC36_FORCE;", "   if (!want)\n      return FXC36_KEEP;",
     "napalm", "mismatch", "reads"),
    ("no_revalue", "fxc36.h", "   if (val != curval)\n      return FXC36_REVALUE;", "",
     "napalm", "revalue", "reads"),
    ("choose_unpending", "fxc36.h", "   if (!cur || !glide)\n      return FXC36_KEEP;",
     "   if (!cur && want)\n      return FXC36_FORCE;\n   if (!cur || !glide)\n      return FXC36_KEEP;",
     "napalm", "mismatch", "validations"),
    ("classic_no_constant", "fxsetup.c", "      grConstantColorValue(fxMesa->c36armval);\n", "",
     "classic", "blendafter", "reads"),
    ("cur_not_reset", "fxsetup.c", "      fxMesa->c36prev = fxMesa->c36cur;\n      fxMesa->c36cur = 0;\n",
     "      fxMesa->c36prev = fxMesa->c36cur;\n", "napalm", "afterone", "counters"),
)


@pytest.fixture(scope="module")
def mutant_runs(trees, work):
    def one(m):
        label, fname, old, new, path, seq, _check = m
        mtree = Path(work) / f"mtree-{label}"
        if mtree.exists():
            shutil.rmtree(mtree)
        shutil.copytree(trees[PIN], mtree, symlinks=True)
        p = mtree / "src/mesa/drivers/glide" / fname
        p.write_text(_edit(p.read_text(errors="replace"), old, new, label))
        exe = build(mtree, Path(work) / f"mbuild-{label}", True)
        env = dict(CFGS[path], RETROGL_C36=1)
        out = Path(work) / f"mrun-{label}"
        return label, (run(exe, out, dr.clean_env(**env), (seq,)), out)

    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
        return dict(ex.map(one, MUTANTS))


@pytest.mark.parametrize("m", MUTANTS, ids=[m[0] for m in MUTANTS])
def test_each_mutant_fails(runs, mutant_runs, m):
    label, _f, _o, _n, path, seq, check = m
    (os_, oo) = runs[("pin", path, "unset")]
    ms, mo = mutant_runs[label]
    if check == "reads":
        off, on = draws(oo, seq), draws(mo, seq)
        bad = [i for i, (a, b) in enumerate(zip(off, on)) if effective(a) != effective(b)]
        assert bad, f"mutant {label}: every draw still reads the same values - the test is blind"
    elif check == "validations":
        a, b = os_[seq], ms[seq]
        added = int(b["c36_forced"]) + int(b["c36_revalued"])
        assert int(b["validated"]) != int(a["validated"]) + added or \
            int(b["validated"]) > int(runs[("pin", path, "on")][0][seq]["validated"]), \
            f"mutant {label}: no validation added - the test is blind"
    else:
        got = (int(os_[seq]["validated"]), int(ms[seq]["validated"]), int(os_[seq]["combine_calls"]),
               int(ms[seq]["combine_calls"]), int(os_[seq]["const_calls"]), int(ms[seq]["const_calls"]),
               int(os_[seq]["pargb_draws"]), int(ms[seq]["pargb_draws"]), int(ms[seq]["c36_chosen"]),
               int(ms[seq]["c36_forced"]), int(ms[seq]["c36_revalued"]))
        assert got != RECORDED[path][seq], f"mutant {label}: the counters are the recorded ones"
