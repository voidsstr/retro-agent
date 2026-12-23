"""Our Voodoo 2 Glides' grDitherMode against 3dfx's 3.02.02: the fork change and the evidence for it.

Measured black-box on .243 (P54C 166, Windows 98 SE, Voodoo 2 12 MB) on 2026-12-22 with
voodoo-cleanroom/voodoo2/tools/v2dither. Evidence: voodoo-cleanroom/voodoo2/results/dither1222.
- 3dfx's Glide 2 (2.56.00.0459) and Glide 3 (3.03.00.0670) do what the application asks:
  - GR_DITHER_4x4 gives 4x4 with alpha-blend dither subtraction;
  - GR_DITHER_2x2 gives 2x2 without it;
  - GR_DITHER_DISABLE gives neither;
  - grSstWinOpen asks for 4x4.
- Our default (fork 9b594e6, SSTH3_ALPHADITHERMODE / FX_GLIDE_NO_DITHER_SUB unset) answered every
  request with 2x2. Wherever the game kept 4x4, 106,890 of 307,200 pixels differed from 3dfx.
- Fork voidsstr/retro3dfx-glide branch voodoo2-g3-dither eb967c4 moves the decision into
  swlibs/fxmisc/v2dither.h, read by both Glides. Its candidate DLLs (glide2x f469ceea, glide3x
  029ae06c) draw every scene equal to 3dfx's.

Two halves:
- The source half reads the fork AT eb967c4 from the gitignored clone under
  voodoo-cleanroom/build/retro3dfx-glide-v2. It SKIPS LOUDLY when the clone or the commit is
  absent. The branch is on origin since 2026-12-22 (not merged into voodoo2-g3: the candidate
  was not deployed, see results/dither1222/README.md); a clone without it:
  git -C <clone> fetch origin voodoo2-g3-dither.
- The old decision is read at OLD_REF (9b594e6, the source of the deployed 79b8644c), a literal:
  fork_source_support.V2_PIN moves when a newer fork is adopted, and these checks read the OLD
  code on purpose.
- The evidence half needs only the committed folder. It decodes every committed frame PNG back to
  the 565 pixels and checks:
  - each frame's FNV-1a against the checksum the box itself logged for that run and scene;
  - every pixel count in compare.json and in README.md's table, recounted from the pictures.
The native half is tests/native/test_v2dither.c.
"""
import hashlib
import importlib.util
import json
import re
import sys
from array import array
from functools import lru_cache
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CR = REPO / "voodoo-cleanroom"
EVID = CR / "voodoo2" / "results" / "dither1222"
TOOL = CR / "voodoo2" / "tools" / "v2dither" / "v2dith_compare.py"
PIN = REPO / "tests" / "native" / "v2dither_pin.h"

DITHER_REF = "eb967c44fe50cd8274aad9924ff28cfc06783541"
DITHER_BRANCH = "voodoo2-g3-dither"
# The fork commit eb967c4 replaced: its decision is the 2x2-for-everything bug, and it is the
# source of the glide2x deployed on .243 (79b8644c). Not the lane pin, which moves on adoption.
OLD_REF = "9b594e61076f61d553fa24fd1fa7a72821e20e7c"
CLONE = fss.clone_root("retro3dfx-glide-v2", "glide2x/cvg", REPO)
SRC = {"glide2x": "glide2x/cvg/glide/src", "glide3x": "glide3x/cvg/glide3/src"}
CVG = {"glide2x": "glide2x/cvg", "glide3x": "glide3x/cvg"}

W, H = 640, 480
SYSTEM_DLL = {2: ("C:\\WINDOWS\\SYSTEM\\GLIDE2X.DLL", 226304), 3: ("C:\\WINDOWS\\SYSTEM\\GLIDE3X.DLL", 256512)}
CAND = {2: "f469ceea753904b1264f3597b2ec7bfc", 3: "029ae06ccbeb011423d60413f3b96059"}
OLD = {2: "79b8644c26571c85756c4f34fac4cab7", 3: "318596e2fb096172d4193aab89c88557"}
SAME = [0] * 6                                  # every scene equal to 3dfx's
TWO_BY_TWO = [106890, 106890, 0, 0, 106890, 0]  # every request answered 2x2 (the old default)
FOUR_BY_FOUR = [0, 0, 106890, 0, 0, 106890]     # every request answered 4x4 with subtraction
NO_DITHER_SUB = [0, 0, 75272, 92974, 0, 75272]  # 3dfx with its own FX_GLIDE_NO_DITHER_SUB set
EXPECT = {
    "g2_3dfx": SAME, "g2_3dfx_b": SAME, "g2_3dfx_c": SAME, "g3_3dfx": SAME, "g3_3dfx_b": SAME,
    "g2_ours_unset": TWO_BY_TWO, "g2_ours_m1": TWO_BY_TWO, "g2_ours_m2": TWO_BY_TWO,
    "g3_ours_unset": TWO_BY_TWO, "g2_ours_m3": FOUR_BY_FOUR, "g3_ours_nosub0": FOUR_BY_FOUR,
    "g2_3dfx_nosub1": NO_DITHER_SUB, "g2_3dfx_nosub0": NO_DITHER_SUB, "g3_3dfx_nosub1": NO_DITHER_SUB,
    "g2_cand_unset": SAME, "g2_cand_unset_b": SAME, "g3_cand_unset": SAME,
    "g2_cand_m1": TWO_BY_TWO, "g2_cand_m2": TWO_BY_TWO, "g3_cand_nosub1": TWO_BY_TWO,
    "g2_cand_m3": FOUR_BY_FOUR, "g3_cand_nosub0": FOUR_BY_FOUR,
}
BAYER4 = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]
BAYER2 = [[0, 2, 0, 2], [3, 1, 3, 1], [0, 2, 0, 2], [3, 1, 3, 1]]


# ---- the fork change, at eb967c4 ---------------------------------------------------------------

def fork(path, ref=DITHER_REF):
    if CLONE is None:
        pytest.skip("retro3dfx-glide-v2 clone absent - the Voodoo 2 dither change is NOT checked")
    if not fss.has_ref(CLONE, ref):
        pytest.skip("%s lacks fork commit %s (git -C %s fetch origin %s) - the Voodoo 2 dither "
                    "change is NOT checked" % (CLONE, ref[:7], CLONE, DITHER_BRANCH))
    return fss.show(CLONE, ref, path)


def code(text):
    return re.sub(r"\s+", " ", fss.strip_comments(text))


def test_pin_is_the_fork_header_byte_for_byte():
    assert PIN.read_bytes().decode("latin-1") == fork("swlibs/fxmisc/v2dither.h")


def test_the_change_is_on_top_of_the_deployed_fork_commit():
    fork("swlibs/fxmisc/v2dither.h")
    assert fss.is_ancestor(CLONE, OLD_REF, DITHER_REF)
    # one commit, nothing else of the lane's in between
    assert fss._git(CLONE, "rev-parse", DITHER_REF + "^")[1].decode().strip() == OLD_REF


@pytest.mark.parametrize("glide", sorted(SRC))
def test_grDitherMode_writes_the_header_decision(glide):
    raw = fork(SRC[glide] + "/gglide.c")
    body = raw.split("GR_STATE_ENTRY(grDitherMode, void, (GrDitherMode_t mode))", 1)[1]
    body = code(body.split("} /* grDitherMode */", 1)[0])
    assert ("fbzMode = (FxU32)v2dither_fbz(gc->state.fbi_config.fbzMode, "
            "_GlideRoot.environment.ditherPolicy, (int)mode);") in body
    assert "gc->state.fbi_config.fbzMode = fbzMode;" in body
    # the old switch is gone: no dither bit is written here except through the header
    for old in ("disableDitherSub", "SST_DITHER2x2", "SST_ENDITHERSUBTRACT", "switch"):
        assert old not in body, old
    whole = code(raw)
    assert '#include "v2dither.h"' in whole
    assert "typedef char v2dither_matches_cvgdefs[" in whole
    for pair in ("V2DITHER_EN == SST_ENDITHER", "V2DITHER_2x2 == SST_DITHER2x2",
                 "V2DITHER_SUB == SST_ENDITHERSUBTRACT", "V2DITHER_MODE_DISABLE == GR_DITHER_DISABLE",
                 "V2DITHER_MODE_2x2 == GR_DITHER_2x2", "V2DITHER_MODE_4x4 == GR_DITHER_4x4"):
        assert pair in whole, pair


@pytest.mark.parametrize("glide,call,var", [
    ("glide2x", "v2dither_policy_g2", "SSTH3_ALPHADITHERMODE"),
    ("glide3x", "v2dither_policy_g3", "FX_GLIDE_NO_DITHER_SUB"),
])
def test_the_environment_sets_the_policy(glide, call, var):
    gpci = code(fork(SRC[glide] + "/gpci.c"))
    assert "_GlideRoot.environment.ditherPolicy = %s(GETENV(\"%s\"));" % (call, var) in gpci
    assert gpci.count('"%s"' % var) == 1          # read once, and only through the header
    assert "disableDitherSub" not in gpci
    fx = code(fork(SRC[glide] + "/fxglide.h"))
    assert re.search(r"FxI32 ditherPolicy;", fx) and "disableDitherSub" not in fx


@pytest.mark.parametrize("glide", sorted(SRC))
def test_header_values_are_cvgdefs_and_glide_h(glide):
    hdr = {k: int(v.rstrip("UL"), 0) for k, v in
           re.findall(r"#define (V2DITHER_\w+)\s+(0x[0-9A-Fa-f]+UL|\d+)\b", PIN.read_text())}
    defs = code(fork(CVG[glide] + "/incsrc/cvgdefs.h"))
    bits = {name: 1 << int(n) for name, n in
            re.findall(r"#define (SST_ENDITHER|SST_DITHER2x2|SST_ENDITHERSUBTRACT) BIT\((\d+)\)", defs)}
    assert bits == {"SST_ENDITHER": 1 << 8, "SST_DITHER2x2": 1 << 11, "SST_ENDITHERSUBTRACT": 1 << 19}
    assert (hdr["V2DITHER_EN"], hdr["V2DITHER_2x2"], hdr["V2DITHER_SUB"]) == (
        bits["SST_ENDITHER"], bits["SST_DITHER2x2"], bits["SST_ENDITHERSUBTRACT"])
    gh = code(fork(SRC[glide] + "/glide.h"))
    modes = {k: int(v, 0) for k, v in re.findall(r"#define (GR_DITHER_\w+) (0x[0-9a-fA-F]+)", gh)}
    assert (hdr["V2DITHER_MODE_DISABLE"], hdr["V2DITHER_MODE_2x2"], hdr["V2DITHER_MODE_4x4"]) == (
        modes["GR_DITHER_DISABLE"], modes["GR_DITHER_2x2"], modes["GR_DITHER_4x4"])


@pytest.mark.parametrize("glide", sorted(SRC))
def test_the_open_asks_for_4x4(glide):
    assert re.search(r"grDitherMode\s*\(\s*GR_DITHER_4x4\s*\)", code(fork(SRC[glide] + "/gsst.c")))


def test_the_old_fork_commit_had_the_2x2_default():
    """The old buggy decision, at fork 9b594e6 (the deployed 79b8644c's source): what eb967c4
    replaced. Read at the literal OLD_REF, never at the lane pin, which moves on adoption."""
    g2 = code(fork("glide2x/cvg/glide/src/gpci.c", OLD_REF))
    assert 'switch(GLIDE_GETENV("SSTH3_ALPHADITHERMODE", 1L))' in g2
    assert re.search(r"case 1: case 2: _GlideRoot\.environment\.disableDitherSub = FXTRUE;", g2)
    g3 = code(fork("glide3x/cvg/glide3/src/gpci.c", OLD_REF))
    assert re.search(r'GETENV\("FX_GLIDE_NO_DITHER_SUB"\)\) == NULL\) \{ '
                     r'_GlideRoot\.environment\.disableDitherSub = FXTRUE;', g3)
    for glide in SRC:
        gg = code(fork(SRC[glide] + "/gglide.c", OLD_REF))
        assert ("if (_GlideRoot.environment.disableDitherSub == FXTRUE) { fbzMode |= SST_DITHER2x2; "
                "fbzMode &= ~(SST_ENDITHERSUBTRACT); }") in gg


# ---- the evidence ------------------------------------------------------------------------------

def evid(name):
    p = EVID / name
    assert p.is_file(), "%s missing - the dither evidence is not committed" % p
    return p


@lru_cache(maxsize=None)
def compare():
    return json.loads(evid("compare.json").read_text())


@lru_cache(maxsize=None)
def box_runs():
    """label -> the runner's record (a later runs_*.json supersedes an earlier one), and the
    records that were superseded"""
    recs, superseded = {}, []
    files = sorted(EVID.glob("runs_*.json"))
    assert len(files) == 3, files
    for p in files:
        for r in json.loads(p.read_text())["runs"]:
            if r["label"] in recs:
                superseded.append(recs[r["label"]])
            recs[r["label"]] = r
    return recs, superseded


def box_fnv(rec, scene):
    m = re.search(r"^scene %d dither=-?\d+ redither=\d read=1 fnv=([0-9a-f]{8}) " % scene, rec["log"], re.M)
    assert m, "%s scene %d: no checksum in its log" % (rec["label"], scene)
    return int(m.group(1), 16)


@lru_cache(maxsize=None)
def png_fnv(png):
    """FNV-1a of a frame's 614,400 bytes - V2DITH's checksum (v2dither.c fnv())"""
    h = 2166136261
    for x in frame_bytes(png):
        h = ((h ^ x) * 16777619) & 0xFFFFFFFF
    return h


@lru_cache(maxsize=None)
def frame565(png):
    """a committed frame PNG back to the 640x480 RGB 565 words grLfbReadRegion returned: the PNG
    holds each channel widened by bit replication, so its top 5/6/5 bits are the frame"""
    image = pytest.importorskip("PIL.Image")
    im = image.open(EVID / "png" / png)
    assert im.size == (W, H) and im.mode == "RGB", png
    rgb = im.tobytes()
    r5 = rgb[0::3].translate(bytes(i >> 3 for i in range(256)))
    g6 = rgb[1::3].translate(bytes(i >> 2 for i in range(256)))
    b5 = rgb[2::3].translate(bytes(i >> 3 for i in range(256)))
    widened = bytes(((r << 3) | (r >> 2)) for r in range(32))
    assert rgb[0::3] == r5.translate(widened + bytes(224)), "%s is not a widened 565 frame" % png
    return array("H", ((r << 11) | (g << 5) | b for r, g, b in zip(r5, g6, b5)))


@lru_cache(maxsize=None)
def frame_bytes(png):
    a = frame565(png)
    if sys.byteorder != "little":
        a = array("H", a)
        a.byteswap()
    return a.tobytes()


@lru_cache(maxsize=None)
def differ(png_a, png_b):
    return sum(1 for x, y in zip(frame565(png_a), frame565(png_b)) if x != y)


def test_every_run_ran_cleanly_on_the_dll_it_names():
    recs, _ = box_runs()
    c = compare()
    assert sorted(c["runs"]) == sorted(EXPECT)
    for lab, run in c["runs"].items():
        rec = recs[lab]
        assert "error" not in rec and rec["exited"] is True and rec["dialogs_after"] == [], lab
        assert [f["scene"] for f in rec["frames"]] == list(range(6)), lab
        api = rec["api"]
        assert run["api"] == api and lab.startswith("g%d_" % api)
        # every run starts from a cleared environment, then sets its own
        batch = rec["batch"].split("\r\n")
        assert batch[1:4] == ["set FX_GLIDE_NO_SPLASH=1", "set SSTH3_ALPHADITHERMODE=",
                              "set FX_GLIDE_NO_DITHER_SUB="], lab
        assert batch[4:4 + len(rec["env"])] == ["set %s=%s" % kv for kv in rec["env"].items()], lab
        for var in ("SSTH3_ALPHADITHERMODE", "FX_GLIDE_NO_DITHER_SUB"):
            want = ("env %s=%s" % (var, rec["env"][var])) if var in rec["env"] else ("env %s (unset)" % var)
            assert want in rec["log"].split("\r\n"), (lab, want)
        mod = re.search(r"^module (\S+) size=(\d+)\r$", rec["log"], re.M)
        if rec["dll"] == "system":
            assert "_3dfx" in lab
            assert (mod.group(1), int(mod.group(2))) == SYSTEM_DLL[api], lab
        else:
            assert (mod.group(1), int(mod.group(2))) == (
                "E:\\V2DITH\\GLIDE%dX.DLL" % api, rec["dll"]["size"]), lab
            assert rec["dll"]["md5"] == (CAND if "_cand" in lab else OLD)[api], lab


def test_the_only_rerun_is_the_glide3_window_handle_dialog():
    """3dfx's Glide 3 refused hWnd 0 with a modal "Error"; the run stopped, the dialog was closed by
    its own button, V2DITH gained a hidden window for Glide 3, and the run was repeated."""
    _, superseded = box_runs()
    assert [r["label"] for r in superseded] == ["g3_3dfx"]
    bad = superseded[0]
    assert bad["exited"] is False and "error" in bad and "frames" not in bad
    assert [(d["title"], d["class"]) for d in bad["dialogs_after"]] == [("Error", "#32770")]
    assert bad["log"].rstrip().endswith("module C:\\WINDOWS\\SYSTEM\\GLIDE3X.DLL size=256512")


def test_committed_frames_are_the_frames_the_box_checksummed():
    recs, _ = box_runs()
    pngs = set()
    for lab, run in compare()["runs"].items():
        for s in range(6):
            e = run["scenes"][str(s)]
            png = e["png"]
            pngs.add(png)
            assert hashlib.md5(frame_bytes(png)).hexdigest() == e["md5"], (lab, s)
            assert png_fnv(png) == box_fnv(recs[lab], s), (lab, s, png)
    # the whole matrix is five pictures: 4x4+sub, 2x2, none, and 3dfx's NO_DITHER_SUB 2x2 and none
    assert len(pngs) == 5, sorted(pngs)


def test_pixel_counts_recounted_from_the_pictures():
    c = compare()
    ref = c["runs"][c["ref"]]["scenes"]
    assert c["ref"] == "g2_3dfx" and c["pixels"] == W * H
    for lab, run in c["runs"].items():
        got = [differ(run["scenes"][str(s)]["png"], ref[str(s)]["png"]) for s in range(6)]
        assert got == [run["scenes"][str(s)]["differ"] for s in range(6)] == EXPECT[lab], lab


def test_what_3dfx_draws_for_each_argument():
    runs = compare()["runs"]
    for lab in ("g2_3dfx", "g3_3dfx"):
        sc = runs[lab]["scenes"]
        assert [sc[str(s)]["pattern"] for s in range(6)] == ["4x4", "4x4", "2x2", "none", "4x4", "2x2"]
        # the ranks of the 16 positions are the ordered-dither (Bayer) matrices
        assert sc["1"]["ladder_rank_r"] == BAYER4 and sc["0"]["ladder_rank_r"] == BAYER4
        assert sc["2"]["ladder_rank_r"] == BAYER2
        # 4x4 takes the dither back out before blending (8 identity blends change nothing); 2x2 not
        assert [sc[str(s)]["readback"]["zero_one_x8"] for s in range(6)] == [0, 0, 1024, 0, 0, 1024]
        assert [sc[str(s)]["readback"]["alpha0_x8"] for s in range(6)] == [0, 0, 256, 0, 0, 256]
    # our forced 4x4 draws 3dfx's 4x4 frame, our forced 2x2 its 2x2 frame
    assert runs["g2_ours_m3"]["scenes"]["1"]["md5"] == runs["g2_3dfx"]["scenes"]["1"]["md5"]
    assert runs["g2_ours_unset"]["scenes"]["2"]["md5"] == runs["g2_3dfx"]["scenes"]["2"]["md5"]
    # 3dfx's own FX_GLIDE_NO_DITHER_SUB (presence-tested) keeps the subtraction bit 4x4 set
    for lab in ("g2_3dfx_nosub1", "g2_3dfx_nosub0", "g3_3dfx_nosub1"):
        sc = runs[lab]["scenes"]
        assert [sc[str(s)]["readback"]["zero_one_x8"] for s in range(6)] == [0, 0, 0, 9060, 0, 0], lab


def test_the_candidate_is_the_build_of_the_fork_commit():
    b = evid("candidate_BUILD.txt").read_text()
    m = re.search(r"^tree: (.*) @ ([0-9a-f]{7}) \(([^)]+)\)$", b, re.M)
    assert m and m.group(2) == DITHER_REF[:7] and m.group(3) == DITHER_BRANCH, "built from the commit"
    assert "3dfx art signatures found: none" in b
    md5 = dict((name, h) for h, _, name in re.findall(r"^([0-9a-f]{32})  (\d+)  (\S+)$", b, re.M))
    assert md5["glide2x_v2.dll"] == CAND[2] and md5["glide3x_v2.dll"] == CAND[3]
    audit = b.split("audit (allowed functions only):", 1)[1]
    assert set(re.findall(r"<(\w+)>", audit)) == {"_check_feature", "_mark_section_writable",
                                                  "__GetPEImageBase"}


def test_readme_table_is_the_evidence():
    spec = importlib.util.spec_from_file_location("v2dith_compare", TOOL)
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    readme = evid("README.md").read_text()
    assert tool.TABLE_HEAD in readme
    rows = tool.table_rows(compare())
    assert len(rows) == len(EXPECT)
    for row in rows:
        assert row in readme, row
    for needle in (DITHER_REF[:7], DITHER_BRANCH, CAND[2], CAND[3], "106,890"):
        assert needle in readme, needle


def test_the_box_was_left_as_found():
    fin = json.loads(evid("box_final.json").read_text())
    assert fin["v2dith_gone"] is True and fin["dialogs_after"] == []
    assert fin["v2dith_running_before_delete"] is False
    assert fin["E:\\GAMES\\Quake2Win9x\\glide2x.dll"] == {"md5": OLD[2], "size": 244750}
    assert fin["glide_dlls_in E:\\GAMES\\Quake2Win9x"] == ["glide2x.dll"]
    rounds = [json.loads(p.read_text()) for p in sorted(EVID.glob("runs_*.json"))]
    first = rounds[0]["before"]
    for path, was in first["files"].items():
        assert fin[path] == was, path
    # the registry keys and voodoo2.ini files the Glides read, and every watched file, the same
    # before and after every round
    for r in rounds:
        for when in ("before", "after"):
            assert r[when]["registry"] == first["registry"] and r[when]["voodoo2_ini"] == first["voodoo2_ini"]
            assert all(not v for v in r[when]["voodoo2_ini"].values())
            for path, now in r[when]["files"].items():
                assert now == first["files"][path], (when, path)
    reg = json.loads(first["registry"]["Software\\3Dfx Interactive\\Voodoo2\\Glide"])
    assert sorted(v["name"] for v in reg["values"]) == ["(Default)", "SSTV2_BGAMMA", "SSTV2_GGAMMA",
                                                        "SSTV2_RGAMMA"]
