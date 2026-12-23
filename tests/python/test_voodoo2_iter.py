"""Our Voodoo 2 Glide 2 against 3dfx's 3.02.02 on iterated (vertex) colour: the fork change and
the evidence for it.

Measured black-box on .243 (P54C 166, Windows 98 SE, Voodoo 2 12 MB) on 2026-12-22 with
voodoo-cleanroom/voodoo2/tools/v2iter. Evidence: voodoo-cleanroom/voodoo2/results/iter1222.
- 3dfx's Glide 2 (2.56.00.0459) hands the chip every vertex colour as the application's float:
  a dither-off gradient keeps its start value's fraction, and the frames equal 3dfx's own Glide 3
  and ours (built GLIDE_PACKED_RGB=0). No call v2iter made left the x87 control word changed, in
  either Glide, and no control word changes 3dfx's frames (grHints(GR_HINT_FPUPRECISION) was not
  tested).
- Our deployed glide2x f469ceea (fork eb967c4) was built GLIDE_PACKED_RGB=1: one packed ARGB word
  per vertex, R, G and A cut to whole numbers (+2^15 bias, bits 8-15), B rounded by the FPU's
  rounding mode (+2^23 bias, bits 0-7). 44,566-48,708 of 307,200 pixels differed from 3dfx in
  every fractional frame, red and green mostly one step low - Quake II's model/particle residual.
- Fork voidsstr/retro3dfx-glide branch voodoo2-g3-iter 3184842 builds Glide 2 cvg with
  GLIDE_PACKED_RGB=0 (glide2x/cvg/glide/src/Makefile.mingw). Its candidate glide2x 593e9493 draws
  all 15 frames equal to 3dfx's.

Two halves:
- The source half reads the fork AT 3184842 (and the old packed build at eb967c4) from the
  gitignored clone under voodoo-cleanroom/build/retro3dfx-glide-v2 (or the main tree's). It SKIPS
  LOUDLY when the clone or a commit is absent; voodoo2-g3-iter was not pushed by the Build stage,
  a clone without it: git -C <clone> fetch origin voodoo2-g3-iter.
- The evidence half needs only the committed folder. It decodes the committed frame PNGs back to
  565 pixels and checks them against the checksums the box logged, recounts the pixel counts,
  and checks a model of each conversion (the packed one, and the chip's on a float) against the
  measured pixels.
"""
import json
import re
import struct
import sys
from array import array
from functools import lru_cache
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
V2 = REPO / "voodoo-cleanroom" / "voodoo2"
EVID = V2 / "results" / "iter1222"
TOOL = V2 / "tools" / "v2iter"

ITER_REF = "3184842ec8dd917f5768be20fc8088f1c613a88b"
ITER_BRANCH = "voodoo2-g3-iter"
# the fork commit 3184842 sits on: the deployed glide2x f469ceea's source, with the packed colour.
# A literal, not the lane pin (fork_source_support.V2_PIN), which moves when a newer fork is adopted.
OLD_REF = "eb967c44fe50cd8274aad9924ff28cfc06783541"
CLONE = fss.clone_root("retro3dfx-glide-v2", "glide2x/cvg", REPO)
G2_MAKE = "glide2x/cvg/glide/src/Makefile.mingw"
G3_MAKE = "glide3x/cvg/glide3/src/Makefile.mingw"

W, H = 640, 480
CAND2 = "593e94930429bdb3ea3f3890cf3ea7e6"
CAND2_C = "e654b153bbcfcb5c754feee3cc5f6739"
CAND3 = "7611b777fcfabd9547bedf81ebf2c4e5"
OURS2 = "f469ceea753904b1264f3597b2ec7bfc"
SYSTEM_DLL = {2: ("C:\\WINDOWS\\SYSTEM\\GLIDE2X.DLL", 226304), 3: ("C:\\WINDOWS\\SYSTEM\\GLIDE3X.DLL", 256512)}
STAGED = {"r2_g2_ours": OURS2, "r2_g2_cand": CAND2, "r2_g2_cand_b": CAND2, "r2_g2_cand_c": CAND2_C,
          "r2_g3_cand": CAND3}
LABELS = ["r2_g2_3dfx", "r2_g2_cand", "r2_g2_ours", "r2_g2_3dfx_b", "r2_g2_cand_c", "r2_g3_3dfx",
          "r2_g3_cand", "r2_g2_cand_b"]
# frame -> the control word it set (None: inherited), dither (0 off, 1 2x2, 2 4x4), colours
FRAMES = [(None, 2, "exact"), (0x027F, 2, "exact"), (0x027F, 1, "exact"), (0x027F, 0, "exact"),
          (0x027F, 0, "model"), (0x027F, 0, "round"), (0x027F, 0, "floor"), (0x027F, 2, "model"),
          (0x007F, 0, "exact"), (0x007F, 2, "exact"), (0x0C7F, 0, "exact"), (0x0C7F, 2, "exact"),
          (0x037F, 0, "exact"), (0x0E7F, 0, "exact"), (0x027F, 0, "exact")]
# ours f469ceea against 3dfx, per frame (README table)
OURS_DIFF = [44715, 44715, 44566, 45325, 0, 3328, 2496, 0, 45325, 44715, 44733, 48708, 45325, 44733, 45325]
OURS_DOWN_UP_03 = ([16168, 26194, 6496], [2202, 2189, 6484])


# ---- the fork change, at 3184842 ---------------------------------------------------------------

def fork(path, ref=ITER_REF):
    if CLONE is None:
        pytest.skip("retro3dfx-glide-v2 clone absent - the Voodoo 2 unpacked-colour change is NOT checked")
    if not fss.has_ref(CLONE, ref):
        pytest.skip("%s lacks fork commit %s (git -C %s fetch origin %s) - the Voodoo 2 unpacked-colour "
                    "change is NOT checked" % (CLONE, ref[:7], CLONE, ITER_BRANCH))
    return fss.show(CLONE, ref, path)


def cdefs_general(makefile):
    """the one CDEFS line that sets the triangle-setup options (comment lines skipped)"""
    lines = [ln for ln in makefile.splitlines()
             if ln.startswith("CDEFS +=") and "-DGLIDE_HW_TRI_SETUP=1" in ln]
    assert len(lines) == 1, lines
    return lines[0]


def test_the_change_is_one_commit_on_the_deployed_fork_commit():
    fork(G2_MAKE)
    assert fss.is_ancestor(CLONE, OLD_REF, ITER_REF)
    assert fss._git(CLONE, "rev-parse", ITER_REF + "^")[1].decode().strip() == OLD_REF
    changed = fss._git(CLONE, "diff", "--name-only", OLD_REF, ITER_REF)[1].decode().split()
    assert changed == [G2_MAKE]


def test_glide2_cvg_sends_the_colour_unpacked():
    """glide2x/cvg/glide/src/Makefile.mingw at 3184842: GLIDE_PACKED_RGB=0, with the measurement
    in the comment. Reverting to =1 brings back the packed colour and fails this."""
    mk = fork(G2_MAKE)
    line = cdefs_general(mk)
    assert "-DGLIDE_PACKED_RGB=0" in line and "-DGLIDE_PACKED_RGB=1" not in line
    assert re.findall(r"-DGLIDE_PACKED_RGB=\d", mk) == ["-DGLIDE_PACKED_RGB=0"]
    head = mk.split(line, 1)[0]
    assert "results/iter1222" in head and "3.02.02" in head
    # nasm reads the same defines, so the asm triangle setup is built without the packed procs
    assert re.search(r"^ASFLAGS \+= \$\(CDEFS\)$", mk, re.M)


def test_the_old_build_packed_the_colour():
    """The old behaviour, at eb967c4 (the deployed f469ceea's source): GLIDE_PACKED_RGB=1, and the
    asm setup (xdraw2.inc, the GLIDE_PACK_RGB block) adds 2^23 to B and 2^15 to G and R, keeping
    bits 0-7 of B and bits 8-15 of G, R and A (gpci.c _GlideInitEnvironment sets the biases)."""
    line = cdefs_general(fork(G2_MAKE, OLD_REF))
    assert "-DGLIDE_PACKED_RGB=1" in line
    inc = fork("glide2x/cvg/glide/src/xdraw2.inc", OLD_REF)
    # the x87 packed-colour block (the 3DNow! blocks above it convert with pf2id and never run on a P54C)
    pairs = re.findall(r"fld\s+dword \[vertex \+ ([rgba])\][^\n]*\n\s*fadd\s+dword \[_GlideRoot \+ (fBias\w+)\]", inc)
    assert pairs == [("b", "fBiasLo"), ("g", "fBiasHi"), ("r", "fBiasHi"), ("a", "fBiasHi")]
    at = inc.index("fadd    dword [_GlideRoot + fBiasLo]")
    opened = inc.rindex("%IF GLIDE_PACK_RGB", 0, at)
    assert "%ELSE" not in inc[opened:at] and "%ENDIF" not in inc[opened:at]
    block = inc[at:inc.index("%ENDIF", at)]
    assert re.search(r"and\s+packCol, 000000FFh\s*; B color", block)
    assert re.search(r"and\s+eax, 0000FF00h\s*; G component", block)
    assert re.search(r"and\s+eax, 0000FF00h\s*; R component", inc[at:])
    gpci = fss.strip_comments(fork("glide2x/cvg/glide/src/gpci.c", OLD_REF))
    env = gpci.split("_GlideInitEnvironment(void)", 1)[1]
    assert re.search(r"#if GLIDE_PACKED_RGB\s+_GlideRoot\.pool\.fBiasHi = \(float\)\(0x01 << 15\);\s+"
                     r"_GlideRoot\.pool\.fBiasLo = \(float\)\(0x01 << 23\);", env)


@pytest.mark.parametrize("ref", [OLD_REF, ITER_REF])
def test_glide3_cvg_was_unpacked_already(ref):
    assert "-DGLIDE_PACKED_RGB=0" in cdefs_general(fork(G3_MAKE, ref))


def test_unpacked_means_r_g_b_as_separate_parameters():
    """gglide.c _grRebuildDataList: without GLIDE_PACKED_RGB the setup unit gets R, G and B as three
    data-list entries (floats); with it, one. The meaning of the switch the fix relies on."""
    gg = fork("glide2x/cvg/glide/src/gglide.c")
    body = gg.split("GR_DDFUNC(_grRebuildDataList, void, (void))", 1)[1].split("GR_DDFUNC(", 1)[0]
    assert re.search(r"#if !GLIDE_PACKED_RGB\s+gc->tsuDataList\[curTriSize \+ 1\] = GR_VERTEX_G_OFFSET << 2;\s+"
                     r"gc->tsuDataList\[curTriSize \+ 2\] = GR_VERTEX_B_OFFSET << 2;", body)
    assert re.search(r"#else /\* !GLIDE_PACKED_RGB \*/\s+curTriSize \+= 3;\s+params \+= 3;", body)
    assert gg == fork("glide2x/cvg/glide/src/gglide.c", OLD_REF)      # only the build switch moved


# ---- the conversions, as models -----------------------------------------------------------------

def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def bits(x):
    return struct.unpack("<I", struct.pack("<f", x))[0]


def packed(v):
    """the old Glide 2's packed colour, under round-to-nearest: (R/G/A, B) as 8-bit values"""
    return (bits(f32(f32(v) + 32768.0)) >> 8) & 0xFF, bits(f32(f32(v) + 8388608.0)) & 0xFF


def to565(r8, g8, b8):
    return r8 >> 3, g8 >> 2, b8 >> 3


def test_the_packed_model_is_the_old_bug():
    assert packed(47.999) == (48, 48)     # rounded to 1/256, then the fraction dropped: one step up
    assert packed(47.5) == (47, 48)       # R/G cut, B rounded (ties to even)
    assert packed(255.5) == (255, 0)      # B wraps
    assert packed(256.0) == (0, 0)        # all wrap
    assert packed(-0.5) == (255, 255)     # negative: the exponent drops, the bits are garbage
    # the fix's float path keeps 47.999: the chip shows its integer part
    assert int(f32(47.999)) == 47


# ---- the evidence -------------------------------------------------------------------------------

def evid(name):
    p = EVID / name
    assert p.is_file(), "%s missing - the iterated-colour evidence is not committed" % p
    return p


@lru_cache(maxsize=None)
def compare():
    return json.loads(evid("compare.json").read_text())


@lru_cache(maxsize=None)
def runs():
    files = sorted(EVID.glob("runs_*.json"))
    assert len(files) == 1, files
    return {r["label"]: r for r in json.loads(files[0].read_text())["runs"]}, json.loads(files[0].read_text())


def logged_fnv(rec):
    out = {}
    for m in re.finditer(r"^frame (\d+) fcw=([0-9a-f]+) dither=(\d) mode=(\w+) read=1 fnv=([0-9a-f]{8}) ",
                         rec["log"], re.M):
        out[int(m.group(1))] = (int(m.group(2), 16), int(m.group(3)), m.group(4), int(m.group(5), 16))
    return out


@lru_cache(maxsize=None)
def frame565(png):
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


def fnv(png):
    a = frame565(png)
    if sys.byteorder != "little":
        a = array("H", a)
        a.byteswap()
    h = 2166136261
    for x in a.tobytes():
        h = ((h ^ x) * 16777619) & 0xFFFFFFFF
    return h


def px(png, x, y):
    p = frame565(png)[y * W + x]
    return (p >> 11) & 31, (p >> 5) & 63, p & 31


def test_every_run_ran_cleanly_on_the_dll_it_names():
    recs, top = runs()
    assert sorted(recs) == sorted(LABELS)
    assert top.get("work_removed") is True
    for lab, rec in recs.items():
        assert "error" not in rec and rec["exited"] is True and rec["dialogs_after"] == [], lab
        assert [f["frame"] for f in rec["frames"]] == list(range(15)), lab
        api = rec["api"]
        assert lab.startswith("r2_g%d_" % api)
        assert rec["batch"].split("\r\n")[1:4] == ["set FX_GLIDE_NO_SPLASH=1", "set SSTH3_ALPHADITHERMODE=",
                                                   "set FX_GLIDE_NO_DITHER_SUB="], lab
        assert "v2iter 2 api=%d" % api in rec["log"], lab      # the tool that resets the clip window
        mod = re.search(r"^module (\S+) size=(\d+)\r$", rec["log"], re.M)
        if rec["dll"] == "system":
            assert "_3dfx" in lab and (mod.group(1), int(mod.group(2))) == SYSTEM_DLL[api], lab
        else:
            assert rec["dll"]["md5"] == STAGED[lab], lab
            assert (mod.group(1), int(mod.group(2))) == ("E:\\V2ITER\\GLIDE%dX.DLL" % api, rec["dll"]["size"]), lab


def test_the_frames_the_box_checksummed():
    """each frame's settings and FNV-1a as the box logged them: the candidate's equal 3dfx's in all
    15 frames (Glide 3's frame 0 aside), ours only where the colours were whole numbers"""
    recs, _ = runs()
    ref = logged_fnv(recs["r2_g2_3dfx"])
    assert [(None if f == 0xFFFF else f, d, m) for f, d, m, _ in (ref[n] for n in range(15))] == FRAMES
    for lab in ("r2_g2_3dfx_b", "r2_g2_cand", "r2_g2_cand_b", "r2_g2_cand_c", "r2_g3_3dfx"):
        assert logged_fnv(recs[lab]) == ref, lab
    g3 = logged_fnv(recs["r2_g3_cand"])
    assert [g3[n] == ref[n] for n in range(15)] == [False] + [True] * 14
    ours = logged_fnv(recs["r2_g2_ours"])
    assert [ours[n] == ref[n] for n in range(15)] == [FRAMES[n][2] == "model" for n in range(15)]
    # 3dfx does not care about the control word: every dither-off exact frame is one picture
    offs = {ref[n][3] for n in range(15) if FRAMES[n][1:] == (0, "exact")}
    assert len(offs) == 1


def test_no_call_left_the_fpu_control_word_changed():
    """every fnstcw reading is the word the program set: 0x027F, or the frame's own. That covers the
    calls v2iter makes; grHints(GR_HINT_FPUPRECISION) is not one of them, so it is not tested."""
    recs, _ = runs()
    for lab, rec in recs.items():
        lines = re.findall(r"^fpu (\S+) cw=([0-9a-f]{4}) sw=([0-9a-f]{4})\r$", rec["log"], re.M)
        assert len(lines) > 50, lab
        for where, cw, sw in lines:
            m = re.match(r"frame(\d\d)-", where)
            want = FRAMES[int(m.group(1))][0] if m else 0x027F
            assert int(cw, 16) == (0x027F if want is None else want), (lab, where, cw)
        drawn = {int(w[5:7]): int(sw, 16) for w, cw, sw in lines if w.startswith("frame") and w.endswith("drawn")}
        # the inexact flag (0x20) after drawing a fractional frame (flags cleared first, frame 0 aside):
        # raised only by the old packing (and by the C setup variant's own arithmetic on positions)
        frac = [drawn[n] & 0x20 != 0 for n in range(1, 15) if FRAMES[n][2] == "exact"]
        whole = [drawn[n] & 0x20 != 0 for n in range(1, 15) if FRAMES[n][2] != "exact"]
        if lab == "r2_g2_ours":
            assert all(frac) and not any(whole)
        elif lab == "r2_g2_cand_c":
            assert all(frac) and all(whole)
        else:
            assert not any(frac) and not any(whole), lab


def test_compare_counts():
    c = compare()
    assert c["ref"] == "r2_g2_3dfx"
    for n in range(15):
        row = c["frames"]["%02d" % n]
        assert row["repeat_r2_g2_3dfx_b"] == 0
        for lab in ("r2_g2_cand", "r2_g2_cand_b", "r2_g2_cand_c", "r2_g3_3dfx"):
            assert row[lab]["pixels"] == 0, (n, lab)
        assert row["r2_g3_cand"]["pixels"] == (4 if n == 0 else 0)
        assert row["r2_g2_ours"]["pixels"] == OURS_DIFF[n], n
    o = c["frames"]["03"]["r2_g2_ours"]
    assert (o["down_rgb"], o["up_rgb"]) == OURS_DOWN_UP_03
    # the whole-number controls never differed, the iterated regions all did
    for region in ("tex_whole_control", "whole_gouraud_control", "byte_roundtrip"):
        assert o["regions"][region] == 0, region
    for region in ("comb", "shapes", "tex_modulate", "tex_alpha_blend", "tex_add", "particles", "alpha_comb"):
        assert o["regions"][region] > 0, region
    w = c["within"]
    assert w["r2_g2_ours"]["exact_vs_model_dither_off"]["pixels"] == 0
    for lab in ("r2_g2_3dfx", "r2_g2_3dfx_b", "r2_g2_cand"):
        assert [w[lab]["exact_vs_%s_dither_off" % m]["pixels"] for m in ("model", "round", "floor")] == \
            [45325, 23330, 42237], lab
        assert w[lab]["in_run_repeat_dither_off"] == 0
        assert set(c["fpu_effect"][lab].values()) == {0}, lab
    assert c["fpu_effect"]["r2_g2_ours"]["0c7f_dither0"] == 16076
    assert c["cross"]["r2_g2_ours_exact_vs_r2_g2_3dfx_model"] == 0


def test_committed_frames_are_the_frames_the_box_checksummed():
    recs, _ = runs()
    for lab in ("r2_g2_3dfx", "r2_g2_ours"):
        logged = logged_fnv(recs[lab])
        for n in (1, 3):
            assert fnv("%s_frame%02d.png" % (lab, n)) == logged[n][3], (lab, n)
    for n in (1, 3):
        a, b = frame565("r2_g2_3dfx_frame%02d.png" % n), frame565("r2_g2_ours_frame%02d.png" % n)
        assert sum(1 for x, y in zip(a, b) if x != y) == OURS_DIFF[n], n
        image = pytest.importorskip("PIL.Image")
        black = image.open(EVID / "png" / ("diff_r2_g2_cand_vs_r2_g2_3dfx_frame%02d.png" % n)).convert("RGB")
        assert black.getextrema() == ((0, 0), (0, 0), (0, 0)), n


def test_the_conversions_against_the_pixels():
    """flat colours, dither off (frame 03): 3dfx shows the integer part of the float it was given;
    ours shows the packed model's value; out of range, 3dfx's chip clamps at the edges and wraps
    further out, and the packed path wrapped by itself"""
    d = [f32(-0.001), f32(-0.5), f32(-0.25), f32(0.001)]
    for k in range(7):
        for j in range(4):
            v = f32(f32(48.0 + 32.0 * k) + d[j])
            x, y = 20 * k + 10, 448 + 8 * j + 4
            hi, lo = packed(v)
            assert px("r2_g2_ours_frame03.png", x, y) == (hi >> 3, hi >> 2, lo >> 3), (v, "ours")
            i = int(v)
            assert px("r2_g2_3dfx_frame03.png", x, y) == to565(i, i, i), (v, "3dfx")
    measured_3dfx = {255.5: 255, 255.999: 255, 256.0: 255, 300.0: 44, -0.5: 0, -10.0: 246}
    for k, v in enumerate((255.5, 255.999, 256.0, 300.0, -0.5, -10.0)):
        x = 160 + 26 * k + 13
        hi, lo = packed(v)
        assert px("r2_g2_ours_frame03.png", x, 456) == (hi >> 3, hi >> 2, lo >> 3), v
        e = measured_3dfx[v]
        assert px("r2_g2_3dfx_frame03.png", x, 456) == to565(e, e, e), v


def test_the_comb_start_values_recounted_from_the_pictures():
    import importlib.util
    spec = importlib.util.spec_from_file_location("v2iter_compare", TOOL / "v2iter_compare.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    c = compare()
    for lab in ("r2_g2_3dfx", "r2_g2_ours"):
        got = tool.comb_effective(frame565("%s_frame03.png" % lab))
        assert got == c["comb"][lab], lab
    assert c["comb"]["r2_g2_cand"] == c["comb"]["r2_g2_3dfx"]
    for row in c["comb"]["r2_g2_3dfx"]:           # 3dfx keeps the fraction (within a pixel's step)
        assert all(-0.045 < e - s <= 0.0 for e, s in zip(row["effective"], row["sent"])), row
    for row in c["comb"]["r2_g2_ours"]:           # ours dropped R's and G's, rounded B's
        r, g, b = (e - s for e, s in zip(row["effective"], row["sent"]))
        frac_b = row["sent"][2] % 1
        assert r <= -0.025 + 1e-9 and g <= -0.025 + 1e-9, row
        assert (b > 0) == (frac_b > 0.5), row


def test_the_tool_clears_the_whole_frame():
    src = (TOOL / "v2iter.c").read_text()
    body = src.split("static void frame(int n)", 1)[1].split("\n}\n", 1)[0]
    assert body.index("G.clip(0, 0, W, H);") < body.index("G.clear(0, 0, 0);")
    r1 = json.loads(evid("r1/compare_g2_r1.json").read_text())
    # round 1 (v2iter 1) left the clip window at the last region: its alpha comb drifted
    assert r1["within"]["g2_3dfx"]["in_run_repeat_dither_off"] == 640 * 64


def test_the_dither_scenes_still_match():
    c = json.loads(evid("dith/compare_v2dither.json").read_text())
    assert c["ref"] == "g2_3dfx"
    assert sorted(c["runs"]) == ["g2_3dfx", "g2_cand", "g3_3dfx", "g3_cand"]
    for lab, run in c["runs"].items():
        assert [run["scenes"][str(s)]["differ"] for s in range(6)] == [0] * 6, lab
    d = json.loads(next(EVID.glob("dith/runs_*.json")).read_text())
    assert {r["label"]: (r["dll"] if r["dll"] == "system" else r["dll"]["md5"]) for r in d["runs"]} == {
        "g2_3dfx": "system", "g2_cand": CAND2, "g3_3dfx": "system", "g3_cand": CAND3}
    assert d["exe"]["md5"] == "f497d66c9158ef5cf3f29aceab4f3e36"


def test_the_candidate_is_the_build_of_the_fork_commit():
    b = evid("candidate_BUILD.txt").read_text()
    m = re.search(r"^tree: (.*) @ ([0-9a-f]{7}) \(([^)]+)\)$", b, re.M)
    assert m and m.group(2) == ITER_REF[:7] and m.group(3) == ITER_BRANCH
    assert "3dfx art signatures found: none" in b
    md5 = dict((name, h) for h, _, name in re.findall(r"^([0-9a-f]{32})  (\d+)  (\S+)$", b, re.M))
    assert (md5["glide2x_v2.dll"], md5["glide2x_v2_c.dll"], md5["glide3x_v2.dll"]) == (CAND2, CAND2_C, CAND3)
    audit = b.split("audit (allowed functions only):", 1)[1]
    assert set(re.findall(r"<(\w+)>", audit)) == {"_check_feature", "_mark_section_writable", "__GetPEImageBase"}


def test_readme_quotes_the_evidence():
    readme = evid("README.md").read_text()
    for needle in (ITER_REF[:7], ITER_BRANCH, CAND2, CAND3, CAND2_C, "45,325 (16,168/26,194/6,496; 2,202/2,189/6,484)",
                   "| 03 | 0x027F | off | exact | 0 |",
                   "No call v2iter made left the control word changed, in any DLL",
                   "`grHints(GR_HINT_FPUPRECISION)` was not tested"):
        assert needle in readme, needle


def test_the_box_was_left_as_found():
    fin = json.loads(evid("box_final.json").read_text())
    assert fin["test_running"] is False and fin["dialogs"] == [] and fin["scratch_gone"] is True
    assert fin["glide_dlls_in E:\\GAMES\\Quake2Win9x"] == ["glide2x.dll"]
    files = fin["state"]["files"]
    assert files["E:\\GAMES\\Quake2Win9x\\glide2x.dll"] == {"md5": OURS2, "size": 244750}
    _, top = runs()
    for when in ("before", "after"):
        assert top[when]["files"] == files, when
        assert top[when]["registry"] == fin["state"]["registry"], when
        assert all(not v for v in top[when]["voodoo2_ini"].values()), when
