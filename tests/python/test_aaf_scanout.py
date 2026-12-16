"""voodoo-cleanroom/tools/aaf_scanout.py - the V5 6000 SCAN-OUT model rebuilt
from our h5 Glide's per-chip AA sample dumps (RETRO_GLIDE_AA_DUMP; clean-room
lane; design note voodoo-cleanroom/docs/research/doom3-v5/impl-aafscan.md).

No board is needed: the dumps here are SYNTHETIC, written in the Glide's exact
file format (f<frame>_chip<n>.raw/.json, f<frame>_glide_readback.*,
f<frame>_regs.json - the header fields gaadump.c writes) from a known scene
rendered at each chip's sample position, so the model's answer is known:

  1. end to end, for stock 4x, Q4 sharper and Q4 smoother: the tool's
     predicted monitor image equals an INDEPENDENT numpy reference of the
     closed forms (written here, not imported) value for value, and lies
     within the quantisation bound of the ideal continuous kernel of r08
     section 7.3 - a wrong neighbour direction or the filter on the wrong
     feeder puts whole edges 1/16 of their contrast off (checked: it bites),
     and a capture taken for the wrong origin's row never completes a set;
  2. the C reference voodoo-cleanroom/tools/aafscan_model.h (hand-checked in
     tests/native/test_aaf_scanout_model.c) and the numpy model agree on
     random frames for every variant, with an identity and a real gamma ramp;
  3. captures are matched to chips by the aaCtrl field chip 0 carried, not by
     their names; "as dumped" follows the registers (a `vcrctl aafilter` JSON
     of a filtered session gives Q4); a filter whose positions were not
     captured is labelled a scaler-only what-if;
  4. V4, the stock merge check: a cfg 6 read-back against the model of its
     read merge - passes with the right rounding hypothesis named, fails
     (exit 1) on one changed channel and reports where;
  5. V1/V2 (same sample, same bytes), the cfg 7 input check, V0 (a TGA);
  6. refusals (exit 2): 16 bpp, a CRC mismatch, 2X video, a scaling state the
     model does not cover, a merge that is not cfg 7's, nothing to rebuild.
"""
import json
import shutil
import subprocess
import sys
import zlib
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
TOOL = ROOT / "voodoo-cleanroom/tools/aaf_scanout.py"
MODEL_H = ROOT / "voodoo-cleanroom/tools/aafscan_model.h"
sys.path.insert(0, str(TOOL.parent))
import aaf_scanout as T  # noqa: E402

W, H, FRAME = 64, 48, 412
STOCK = [(0x06, 0x02), (0x0a, 0x0e), (0x02, 0x0a), (0x0e, 0x06)]
# r08 7.3 / the design's register columns, lower-left (MesaFX)
SHARP_LL = [(0x0c, 0x08), (0x10, 0x00), (0x08, 0x0c), (0x04, 0x04)]
SMOOTH_POS = [(-2, 2), (-10, -10), (2, -2), (-6, -6)]
CFG6 = [(0x04, 0x04), (0x0c, 0x0c)]


# --------------------------------------------------------------------------- #
# a known scene, sampled at a chip's position
# --------------------------------------------------------------------------- #

def scene(px, py):
    """a continuous RGB scene in [0, 1]: slanted edges at ~5, ~30 and ~85
    degrees, a 0.6 px bright line, a triangle, a gradient"""
    r = 0.15 + 0.5 * (px / W)
    g = 0.2 + 0.3 * (py / H)
    b = np.full_like(px, 0.25)
    e1 = (py - 0.09 * px) > 8.3                       # ~5 degrees
    r = np.where(e1, 0.9, r)
    e2 = (px - 0.58 * py) < 20.7                      # ~60 degrees from x
    g = np.where(e2 & (py > 24), 0.95, g)
    e3 = np.abs((px - 44.2) - 0.087 * (py - 10)) < 0.3   # a thin near-vertical line
    b = np.where(e3, 1.0, b)
    tri = (py > 30) & (px > 34) & (px - 34 < (py - 30) * 0.9) & (py < 44.6)
    r = np.where(tri, 0.05, r)
    g = np.where(tri, 0.05, g)
    b = np.where(tri, 0.85, b)
    return np.stack([r, g, b], axis=-1)


def render(s16):
    """chip buffer: pixel (x, y) holds the scene at (x, y) + s (the no-AA point
    at the pixel's centre)"""
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float64)
    f = scene(xs + 0.5 + s16[0] / 16.0, ys + 0.5 + s16[1] / 16.0)
    return np.clip(np.floor(f * 255.0 + 0.5), 0, 255).astype(np.uint8)


def s_of(reg, ll=True):
    return (T.s16(reg[0], False, ll), T.s16(reg[1], True, ll))


# --------------------------------------------------------------------------- #
# the Glide's file format (gaadump.c aadWrite)
# --------------------------------------------------------------------------- #

def header(kind, raw_name, rgb, cfg, reg, stands_for=None, ll=True, frame=FRAME, bpp=32, raw=None):
    h = {"format": "retro-aadump 1", "kind": kind, "frame": frame, "trigger": "lock", "trigger_n": 1,
         "swaps": frame - 1, "locks": 1, "width": W, "height": H, "bpp": bpp, "bytes_per_pixel": bpp // 8,
         "layout": "BGRA8888" if bpp == 32 else "RGB565_LE", "rows": "top_down", "stride": W * bpp // 8,
         "lfb_stride": 8192, "cfg": cfg, "chips": 4, "pixel_sample": 4 if cfg == 7 else 2,
         "sli": 1 if cfg == 7 else 2, "samples_per_chip": 1, "analog": 1,
         "origin": "lower-left" if ll else "upper-left", "crc32": "0x%08x" % (zlib.crc32(raw) & 0xffffffff),
         "bytes": len(raw), "pid": 1234, "tag": "synthetic", "raw": raw_name,
         "jitter": {"row": 11 if cfg == 7 else 10, "x": [reg[0]] + [0] * 7, "y": [reg[1]] + [0] * 7,
                    "aa_clip": False}}
    if kind.startswith("chip"):
        h["chip"] = int(kind[4:])
        h["stands_for"] = stands_for
        h["sample"] = {"reg_x": reg[0], "reg_y": reg[1], "s16_x": s_of(reg, ll)[0], "s16_y": s_of(reg, ll)[1]}
    return h


def bgra(rgb, alpha=255):
    a = np.empty((rgb.shape[0], rgb.shape[1], 4), dtype=np.uint8)
    a[:, :, 0], a[:, :, 1], a[:, :, 2], a[:, :, 3] = rgb[:, :, 2], rgb[:, :, 1], rgb[:, :, 0], alpha
    return a.tobytes()


def write_capture(d, kind, rgb, cfg, reg, stands_for=None, ll=True, frame=FRAME):
    d.mkdir(parents=True, exist_ok=True)
    raw = bgra(rgb)
    name = f"f{frame}_{kind}.raw"
    (d / name).write_bytes(raw)
    (d / f"f{frame}_{kind}.json").write_text(json.dumps(header(kind, name, rgb, cfg, reg, stands_for, ll,
                                                               frame, raw=raw)))


def stock_proc(W_=W):
    """the stock 4x video state at 32 bpp (.124's traced vidProcCfg, mode 10 -> 01 below 1024)"""
    return 0x026e0181 & ~(3 << 16) | (1 << 16)


# cfgVideoCtrl0 as vcr-kmd writes cfg 7 (miniport/vcrmp_sli.c D:1140-1187): chip 0 EN|DIV4,
# othermux-true PIPE+AAFIFO; feeders 1/3 EN|SLV|HTRI|DIV1; chip 2 EN|SLV|HTRI|DIV4,
# othermux-false PIPE+AAFIFO; every slave + VIDPLL_SEL
VC0_CFG7 = [0x00002011, 0x02000803, 0x02002843, 0x02000803]


def regs_doc(frame=FRAME, procs=None, vc0=None, gamma=None, ll=True):
    procs = procs or [stock_proc()] * 4
    vc0 = vc0 or VC0_CFG7
    chips = []
    for c in range(4):
        chips.append({"chip": c, "io": {"vidProcCfg": "0x%08x" % procs[c],
                                        "vidScreenSize": "0x%08x" % (W | (H << 12)),
                                        "vidOverlayDudx": "0x00000000",
                                        "vidOverlayDudxOffsetSrcWidth": "0x%08x" % ((W * 4) << 19),
                                        "vidOverlayDvdy": "0x00000000", "vidOverlayDvdyOffset": "0x00000000"},
                      "cfg": {"cfgVideoCtrl0": "0x%08x" % vc0[c]}})
    g = gamma or {"loaded": True, "v56k_dac_fix": 1, "dac_base": 0, "dac_failed": 0,
                  "ramp_r": list(range(256)), "ramp_g": list(range(256)), "ramp_b": list(range(256))}
    return {"format": "retro-aadump 1", "kind": "regs", "frame": frame, "chip": chips, "gamma": g,
            "software": {"sli_band_height": 32}, "jitter": {"aa_clip": False}}


def resolve_words(c, proc):
    """h5AafScaler's words for a filtered chip at this resolution"""
    return {"vidProcCfg": (proc & ~0x3c000) | (1 << 14) | (1 << 15) | (3 << 16),
            "vidOverlayDudx": 0xFFFFF, "vidOverlayDvdy": 0xFFFFF,
            "vidOverlayDudxOffsetSrcWidth": ((W * 4) << 19) | (0x40000 + W // 2),
            "vidOverlayDvdyOffset": 0x40000 + H // 2}


def vcrctl_doc(filtered):
    chips = []
    for c in range(4):
        r = {"vidProcCfg": stock_proc(), "vidOverlayDudx": 0, "vidOverlayDudxOffsetSrcWidth": (W * 4) << 19,
             "vidOverlayDvdy": 0, "vidOverlayDvdyOffset": 0}
        if c in filtered:
            r.update(resolve_words(c, stock_proc()))
        chips.append({"chip": c, "mapped": True, "screen": f"{W}x{H}",
                      **{k: "%08x" % v for k, v in r.items()},
                      "cfgVideoCtrl0": "%08x" % VC0_CFG7[c]})
    return {"cmd": "aafilter", "ok": True, "chips": 4, "chip": chips}


def make_set(root, layout, regs, ll=True, with_regs=True):
    """four cells (processes), chip c's sample in each"""
    bufs = []
    for c, reg in enumerate(regs):
        d = root / f"{layout}_k{c}"
        b = render(s_of(reg, ll))
        bufs.append(b)
        write_capture(d, f"chip{c}", b, 7, reg, f"{layout}:{c}", ll)
        write_capture(d, "glide_readback", b, 7, reg, None, ll)
        if with_regs:
            (d / f"f{FRAME}_regs.json").write_text(json.dumps(regs_doc(ll=ll)))
    return bufs


def run_tool(*args):
    r = subprocess.run([sys.executable, str(TOOL), *map(str, args)], capture_output=True, text=True,
                       timeout=600)
    return r.returncode, r.stdout + r.stderr


def predicted(out, f):
    from PIL import Image
    return np.array(Image.open(out / f"predicted_{f}.png").convert("RGB")).astype(np.int64)


# --------------------------------------------------------------------------- #
# an independent reference of the closed forms (design section 4)
# --------------------------------------------------------------------------- #

def ref_bil(b, variant="floor"):
    p = np.pad(b.astype(np.int64), ((0, 1), (0, 1), (0, 0)), mode="edge")
    a, bb, c, d = p[:-1, :-1], p[:-1, 1:], p[1:, :-1], p[1:, 1:]
    if variant == "floor":
        return ((a + bb) // 2 + (c + d) // 2) // 2
    if variant == "round":
        return ((a + bb + 1) // 2 + (c + d + 1) // 2 + 1) // 2
    return (a + bb + c + d) / 4.0


def ref_monitor(bufs, bil_chips, variant="floor"):
    p = [ref_bil(b, variant) if c in bil_chips else b.astype(np.int64) for c, b in enumerate(bufs)]
    return np.floor((p[0] + p[1]) / 4).astype(np.int64) + np.floor((p[2] + p[3]) / 4).astype(np.int64)


def ideal(pos, bil_chips):
    """r08's kernel on the continuous scene: each chip 1/4, a bilinear chip's
    four corners s + {0, 1}^2 at 1/16"""
    ys, xs = np.mgrid[0:H, 0:W].astype(np.float64)
    acc = np.zeros((H, W, 3))
    for c, (sx, sy) in enumerate(pos):
        taps = [(sx + 16 * dx, sy + 16 * dy, 1 / 16) for dy in (0, 1) for dx in (0, 1)] \
            if c in bil_chips else [(sx, sy, 1 / 4)]
        for tx, ty, w in taps:
            acc += w * scene(xs + 0.5 + tx / 16.0, ys + 0.5 + ty / 16.0) * 255.0
    return acc


# --------------------------------------------------------------------------- #
# 1. end to end
# --------------------------------------------------------------------------- #

@pytest.mark.parametrize("layout", ["stock", "qx_sharp", "qx_smooth"])
def test_end_to_end_equals_the_independent_reference_and_the_kernel(tmp_path, layout):
    if layout == "stock":
        regs, bil = STOCK, set()
    elif layout == "qx_sharp":
        regs, bil = SHARP_LL, {1}
    else:
        regs, bil = T.q4_regs("qx_smooth", True), {1, 3}
        assert [s_of(r) for r in regs] == SMOOTH_POS
    bufs = make_set(tmp_path / "dumps", layout, regs)
    out = tmp_path / "out"
    rc, log = run_tool(tmp_path / "dumps", "--out", out, "--filter", layout)
    assert rc == 0, log
    got = predicted(out, layout)
    ref = ref_monitor(bufs, bil)
    assert np.array_equal(got, ref), "the tool's picture is not the closed form's"
    rep = json.loads((out / "report.json").read_text())
    r = rep["reconstructions"][layout]
    assert r["matched_positions"] and r["buffers_carry"] == layout
    assert r["label"].startswith("PREDICTED (model), not a capture")
    assert ("UNVERIFIED" in r["label"]) == bool(bil)
    assert r["kernel"]["centroid_s16"] == [0, 0] or np.allclose(r["kernel"]["centroid_s16"], 0)
    # against the ideal kernel: within quantisation + the floors (and a bilinear's floor)
    mask = np.load(out / r["mask"])
    err = got - ideal([s_of(x) for x in regs], bil)
    assert np.abs(err[mask]).max() <= 2.6, np.abs(err[mask]).max()
    assert err[mask].mean() < 0.2           # the floors bias low, never high
    if bil:
        assert not mask[-1, :].any() and not mask[:, -1].any(), "the read past the buffer is masked"


def test_a_wrong_neighbour_direction_would_be_caught(tmp_path):
    """the kernel check bites: the bilinear taken towards x-1/y-1 instead of
    x+1/y+1 puts sharp edges far outside the bound"""
    bufs = [render(s_of(r)) for r in SHARP_LL]
    p = [b.astype(np.int64) for b in bufs]
    q = np.pad(p[1], ((1, 0), (1, 0), (0, 0)), mode="edge")
    p[1] = ((q[1:, 1:] + q[1:, :-1]) // 2 + (q[:-1, 1:] + q[:-1, :-1]) // 2) // 2
    wrong = (p[0] + p[1]) // 4 + (p[2] + p[3]) // 4
    err = wrong - ideal([s_of(x) for x in SHARP_LL], {1})
    assert np.abs(err[1:-1, 1:-1]).max() > 8


def test_the_filter_on_the_wrong_feeder_would_be_caught():
    bufs = [render(s_of(r)) for r in SHARP_LL]
    wrong = ref_monitor(bufs, {3})
    err = wrong - ideal([s_of(x) for x in SHARP_LL], {1})
    assert np.abs(err[1:-2, 1:-2]).max() > 8


def test_impulses_give_r08s_weights(tmp_path):
    """single-pixel impulses through the tool's model: a point chip 1/4 on the
    pixel, a filtered chip 1/16 on the four pixels around it"""
    z = np.zeros((H, W, 3), dtype=np.uint8)
    imp = z.copy()
    imp[20, 30] = 255
    m, undef = T.monitor([imp, z, z, z], ["point", "bilinear", "point", "point"])
    assert m[20, 30, 0] == 63 and m.sum() == 63 * 3
    m, undef = T.monitor([z, imp, z, z], ["point", "bilinear", "point", "point"])
    hits = {(y, x) for y, x in zip(*np.nonzero(m[:, :, 0]))}
    assert hits == {(19, 29), (19, 30), (20, 29), (20, 30)}
    assert all(m[y, x, 0] == 15 for y, x in hits)          # floor(63/4): 255/16 = 15.9
    assert undef[-1, :].all() and undef[:, -1].all() and not undef[:-1, :-1].any()


# --------------------------------------------------------------------------- #
# 2. the numpy model = the C reference
# --------------------------------------------------------------------------- #

def _c_model(tmp_path):
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the numpy model was NOT checked against aafscan_model.h")
    src = tmp_path / "mirror.c"
    src.write_text(r'''
#include <stdio.h>
#include <stdlib.h>
#include <math.h>
#include "%s"
/* argv: w h kinds(4 chars p/b) variant(f/r/e) divide(f/r) ramp(0/1); stdin: 4 frames w*h*3,
 * then 3*256 ramp bytes when ramp=1; stdout: w*h*3 monitor values as unsigned short */
int main(int argc, char **argv)
{
  int w = atoi(argv[1]), h = atoi(argv[2]), x, y, k, c;
  const char *kinds = argv[3];
  char var = argv[4][0], div = argv[5][0];
  int useRamp = atoi(argv[6]);
  unsigned char *b = malloc((size_t) 4 * w * h * 3);
  unsigned ramp[3][256];
  if (fread(b, 1, (size_t) 4 * w * h * 3, stdin) != (size_t) 4 * w * h * 3) return 2;
  if (useRamp) for (k = 0; k < 3; k++) for (x = 0; x < 256; x++) ramp[k][x] = (unsigned) getchar();
  for (y = 0; y < h; y++) for (x = 0; x < w; x++) for (k = 0; k < 3; k++) {
    double pd[4]; unsigned p[4]; unsigned short m;
    for (c = 0; c < 4; c++) {
      const unsigned char *B = b + (size_t) c * w * h * 3;
      int x1 = x + 1 < w ? x + 1 : x, y1 = y + 1 < h ? y + 1 : y;
      unsigned a = B[(y * w + x) * 3 + k], bb = B[(y * w + x1) * 3 + k],
               cc = B[(y1 * w + x) * 3 + k], d = B[(y1 * w + x1) * 3 + k];
      if (kinds[c] == 'b') {
        p[c] = var == 'r' ? aafs_bil_round(a, bb, cc, d) : aafs_bil_floor(a, bb, cc, d);
        pd[c] = aafs_bil_exact(a, bb, cc, d);
      } else { p[c] = a; pd[c] = a; }
    }
    if (var == 'e') {
      unsigned d0 = (unsigned) floor((pd[0] + pd[1] + (div == 'r' ? 2.0 : 0.0)) / 4.0);
      unsigned d2 = (unsigned) floor((pd[2] + pd[3] + (div == 'r' ? 2.0 : 0.0)) / 4.0);
      m = (unsigned short) (useRamp ? aafs_clut7(ramp[k], d0) + aafs_clut7(ramp[k], d2)
                                    : aafs_clut7_identity(d0) + aafs_clut7_identity(d2));
    } else
      m = (unsigned short) aafs_monitor(p[0], p[1], p[2], p[3], useRamp ? ramp[k] : 0, div == 'r');
    fwrite(&m, 2, 1, stdout);
  }
  return 0;
}
''' % MODEL_H)
    exe = tmp_path / "mirror"
    r = subprocess.run([cc, "-std=c11", "-O1", "-Wall", str(src), "-lm", "-o", str(exe)], capture_output=True,
                       text=True)
    assert r.returncode == 0, r.stderr
    return exe


@pytest.mark.parametrize("variant", ["floor", "round", "exact"])
@pytest.mark.parametrize("divide", ["floor", "round"])
def test_the_numpy_model_is_the_c_reference(tmp_path, variant, divide):
    exe = _c_model(tmp_path)
    rng = np.random.default_rng(7)
    w, h = 23, 17
    for kinds in (["point"] * 4, ["point", "bilinear", "point", "point"],
                  ["point", "bilinear", "point", "bilinear"], ["bilinear"] * 4):
        for use_ramp in (0, 1):
            bufs = [rng.integers(0, 256, (h, w, 3), dtype=np.uint8) for _ in range(4)]
            bufs[0][:4, :4] = 255                     # the extremes
            bufs[1][:4, :4] = 255
            ramp = np.clip(np.floor(255 * (np.arange(256) / 255.0) ** (1 / 1.4) + 0.5), 0, 255).astype(np.uint8)
            stdin = b"".join(b.tobytes() for b in bufs) + (ramp.tobytes() * 3 if use_ramp else b"")
            r = subprocess.run([str(exe), str(w), str(h), "".join(k[0] for k in kinds), variant[0], divide[0],
                                str(use_ramp)], input=stdin, capture_output=True)
            assert r.returncode == 0
            want = np.frombuffer(r.stdout, dtype=np.uint16).reshape(h, w, 3).astype(np.int64)
            tables = None
            if use_ramp:
                doc = {"gamma": {"loaded": True, "v56k_dac_fix": 1, "dac_failed": 0,
                                 "ramp_r": ramp.tolist(), "ramp_g": ramp.tolist(), "ramp_b": ramp.tolist()}}
                tables, _ = T.gamma_tables(doc)
            got, _ = T.monitor(bufs, kinds, variant, divide, tables)
            assert np.array_equal(got, want), (kinds, use_ramp)


# --------------------------------------------------------------------------- #
# 3. matching, as-dumped, what-if
# --------------------------------------------------------------------------- #

def test_captures_are_matched_by_the_field_chip_0_carried_not_by_name(tmp_path):
    bufs = make_set(tmp_path / "d", "stock", STOCK)
    # rename chip 2's cell and file to "chip3", keep its field: it is still chip 2's sample
    d = tmp_path / "d" / "stock_k2"
    hd = json.loads((d / f"f{FRAME}_chip2.json").read_text())
    hd["kind"], hd["chip"], hd["stands_for"] = "chip3", 3, "stock:3"
    (d / f"f{FRAME}_chip2.json").write_text(json.dumps(hd))
    out = tmp_path / "out"
    rc, log = run_tool(tmp_path / "d", "--out", out, "--filter", "stock")
    assert rc == 0, log
    assert np.array_equal(predicted(out, "stock"), ref_monitor(bufs, set()))


def test_as_dumped_follows_the_registers(tmp_path):
    bufs = make_set(tmp_path / "d", "qx_sharp", SHARP_LL)
    out = tmp_path / "out"
    # the dump's own registers (a no-filter session): the Q4 positions with stock
    # scalers - the "not latched" prediction (= FX_GLIDE_AA_FILTER_MODE=point)
    rc, log = run_tool(tmp_path / "d", "--out", out, "--filter", "as-dumped")
    assert rc == 0, log
    rep = json.loads((out / "report.json").read_text())
    r = rep["reconstructions"]["as-dumped"]
    assert r["layout"] == "qx_sharp" and r["kinds"] == ["point"] * 4
    assert any("not latched" in n for n in r["notes"])
    assert all("A1" in sc for sc in r["scalers"])          # the stock 2x2 filter, read back
    assert np.array_equal(predicted(out, "as-dumped"), ref_monitor(bufs, set()))
    # the filtered session's registers (vcrctl aafilter during round B): Q4 sharper
    v = tmp_path / "vcrctl.json"
    v.write_text(json.dumps(vcrctl_doc({1})))
    out2 = tmp_path / "out2"
    rc, log = run_tool(tmp_path / "d", "--out", out2, "--filter", "as-dumped", "--regs", v)
    assert rc == 0, log
    rep = json.loads((out2 / "report.json").read_text())
    r = rep["reconstructions"]["as-dumped"]
    assert r["layout"] == "qx_sharp" and r["kinds"] == ["point", "bilinear", "point", "point"]
    assert "RESOLVE" in r["scalers"][1]
    assert np.array_equal(predicted(out2, "as-dumped"), ref_monitor(bufs, {1}))


def test_a_filter_without_its_positions_is_a_labelled_what_if(tmp_path):
    bufs = make_set(tmp_path / "d", "stock", STOCK)
    out = tmp_path / "out"
    rc, log = run_tool(tmp_path / "d", "--out", out, "--filter", "all")
    assert rc == 0, log
    rep = json.loads((out / "report.json").read_text())
    for f in ("qx_sharp", "qx_smooth"):
        r = rep["reconstructions"][f]
        assert not r["matched_positions"] and r["buffers_carry"] == "stock"
        assert any("SCALER-ONLY WHAT-IF" in n for n in r["notes"])
        assert "vs_stock" in r and r["vs_stock"]["differing"] > 0
    assert np.array_equal(predicted(out, "qx_smooth"), ref_monitor(bufs, {1, 3}))
    assert (out / "edge_profiles.json").is_file()
    prof = json.loads((out / "edge_profiles.json").read_text())
    assert prof and all(len(p["x"]) == 17 for p in prof)
    assert {"M stock", "M qx_sharp", "B0", "B3"} <= set(prof[0]["luma"])
    assert rep["assumptions"].keys() >= {"A1", "A2", "A3", "A4", "A5"}


# --------------------------------------------------------------------------- #
# 4. V4 - the stock merge check
# --------------------------------------------------------------------------- #

def _cfg6(tmp_path, hyp):
    root = tmp_path / "d"
    a, b = render(s_of(CFG6[0])), render(s_of(CFG6[1]))
    write_capture(root / "c6_A", "chip0", a, 7, CFG6[0], "cfg6:0")
    write_capture(root / "c6_B", "chip1", b, 7, CFG6[1], "cfg6:1")
    rb = T.cfg6_read(a, b, hyp).astype(np.uint8)
    write_capture(root / "cfg6", "glide_readback", rb, 6, CFG6[0])
    (root / "cfg6" / f"f{FRAME}_regs.json").write_text(json.dumps(regs_doc()))
    return root, a, b, rb


@pytest.mark.parametrize("hyp", ["floor", "round"])
def test_v4_passes_and_names_the_rounding(tmp_path, hyp):
    root, a, b, rb = _cfg6(tmp_path, hyp)
    out = tmp_path / "out"
    rc, log = run_tool(root, "--out", out)
    rep = json.loads((out / "report.json").read_text())
    v4 = [v for v in rep["validations"] if v["check"].startswith("V4")][0]
    assert v4["pass"] is True and v4["best"] == hyp
    assert v4["hypotheses"][hyp]["differing"] == 0 and v4["hypotheses"][hyp]["psnr_db"] == float("inf")
    other = "round" if hyp == "floor" else "floor"
    assert v4["hypotheses"][other]["differing"] > 0 and v4["hypotheses"][other]["max_abs"] == 1
    assert rc == 0, log          # V4 passed; nothing to rebuild at cfg 7 from two samples - said
    assert "none" in rep["reconstructions"]


def test_v4_fails_on_one_changed_channel_and_says_where(tmp_path):
    root, a, b, rb = _cfg6(tmp_path, "floor")
    rb2 = rb.copy()
    rb2[40, 10, 1] ^= 1                            # band 1 (rows 32..63 with a 32-line band)
    write_capture(root / "cfg6", "glide_readback", rb2, 6, CFG6[0])
    out = tmp_path / "out"
    rc, log = run_tool(root, "--out", out)
    assert rc == 1, log
    rep = json.loads((out / "report.json").read_text())
    v4 = [v for v in rep["validations"] if v["check"].startswith("V4")][0]
    assert v4["pass"] is False and v4["hypotheses"]["floor"]["differing"] == 1
    assert v4["mismatch_band1_rows"] == 1 and v4["mismatch_band0_rows"] == 0
    assert (out / "v4_mismatch.png").is_file()
    rc, log = run_tool(root, "--out", out, "--tolerance", "1")
    assert rc != 1, log


# --------------------------------------------------------------------------- #
# 5. V1/V2, the input check, V0
# --------------------------------------------------------------------------- #

def test_same_sample_same_bytes_and_the_cfg7_input_check(tmp_path):
    bufs = make_set(tmp_path / "d", "stock", STOCK)
    # V2: chip 0's own sample again, as an explicit permutation (another cell)
    write_capture(tmp_path / "d" / "own_explicit", "chip0", bufs[0], 7, STOCK[0], "stock:0")
    out = tmp_path / "out"
    rc, log = run_tool(tmp_path / "d", "--out", out, "--filter", "stock")
    assert rc == 0, log
    rep = json.loads((out / "report.json").read_text())
    same = [v for v in rep["validations"] if v["check"].startswith("V1/V2")]
    assert same and all(v["pass"] for v in same)
    inp = [v for v in rep["validations"] if v["check"].startswith("input")]
    assert len(inp) == 4 and all(v["pass"] for v in inp)
    # one frame that is not the same picture: determinism fails, exit 1
    b0 = bufs[0].copy()
    b0[5, 5, 0] ^= 0x10
    write_capture(tmp_path / "d" / "own_explicit", "chip0", b0, 7, STOCK[0], "stock:0")
    rc, log = run_tool(tmp_path / "d", "--out", tmp_path / "out2", "--filter", "stock")
    assert rc == 1, log


def test_the_same_sample_at_two_frames_is_said_not_compared(tmp_path):
    bufs = make_set(tmp_path / "d", "stock", STOCK)
    write_capture(tmp_path / "d" / "again", "chip0", bufs[0], 7, STOCK[0], "stock:0", frame=FRAME + 2)
    out = tmp_path / "out"
    rc, log = run_tool(tmp_path / "d", "--out", out, "--filter", "stock")
    assert rc == 0, log
    rep = json.loads((out / "report.json").read_text())
    said = [v for v in rep["validations"] if v["check"].startswith("V1/V2") and v["pass"] is None]
    assert said and "NOT compared" in said[0]["why"] and str(FRAME + 2) in said[0]["why"]
    rc, log = run_tool(tmp_path / "d", "--out", tmp_path / "out2", "--filter", "stock", "--any-frame")
    rep = json.loads((tmp_path / "out2" / "report.json").read_text())
    cmp_ = [v for v in rep["validations"] if v["check"].startswith("V1/V2") and v["pass"] is not None]
    assert cmp_ and all(v["pass"] for v in cmp_) and rc == 0


def test_v0_compares_the_engines_tga(tmp_path):
    from PIL import Image
    bufs = make_set(tmp_path / "d", "stock", STOCK)
    tga = tmp_path / "shot.tga"
    Image.fromarray(bufs[0], "RGB").save(tga)
    out = tmp_path / "out"
    rc, log = run_tool(tmp_path / "d", "--out", out, "--filter", "stock", "--tga", tga)
    assert rc == 0, log
    rep = json.loads((out / "report.json").read_text())
    v0 = [v for v in rep["validations"] if v["check"].startswith("V0")][0]
    assert v0["pass"] and v0["differing"] == 0
    bad = bufs[0].copy()
    bad[1, 1] = 0
    Image.fromarray(bad, "RGB").save(tga)
    rc, log = run_tool(tmp_path / "d", "--out", out, "--filter", "stock", "--tga", tga)
    assert rc == 1, log


# --------------------------------------------------------------------------- #
# 6. refusals
# --------------------------------------------------------------------------- #

def test_a_crc_mismatch_is_refused(tmp_path):
    make_set(tmp_path / "d", "stock", STOCK)
    p = tmp_path / "d" / "stock_k1" / f"f{FRAME}_chip1.raw"
    raw = bytearray(p.read_bytes())
    raw[100] ^= 1
    p.write_bytes(bytes(raw))
    rc, log = run_tool(tmp_path / "d", "--out", tmp_path / "out", "--filter", "stock")
    assert rc == 2, log
    rep = json.loads((tmp_path / "out" / "report.json").read_text())
    assert any("crc32" in e for e in rep["refused_inputs"])


def test_sixteen_bpp_is_not_modelled(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    raw = bytes(W * H * 2)
    hd = header("chip0", f"f{FRAME}_chip0.raw", None, 7, STOCK[0], "own:0", bpp=16, raw=raw)
    (d / f"f{FRAME}_chip0.raw").write_bytes(raw)
    (d / f"f{FRAME}_chip0.json").write_text(json.dumps(hd))
    rc, log = run_tool(d, "--out", tmp_path / "out", "--filter", "stock")
    assert rc == 2, log
    rep = json.loads((tmp_path / "out" / "report.json").read_text())
    assert any("16 bpp" in e for e in rep["refused_inputs"])


@pytest.mark.parametrize("why,proc", [
    ("2X video", stock_proc() | (1 << 26)),
    ("H-only scaling", (stock_proc() & ~0x3c000) | (1 << 14) | (3 << 16)),
    ("chroma key", stock_proc() | (1 << 5)),
    ("16-bit overlay", (stock_proc() & ~(7 << 21)) | (1 << 21)),
])
def test_a_scaler_state_the_model_does_not_cover_is_refused(tmp_path, why, proc):
    make_set(tmp_path / "d", "stock", STOCK)
    doc = regs_doc(procs=[stock_proc(), proc, stock_proc(), stock_proc()])
    r = tmp_path / "regs.json"
    r.write_text(json.dumps(doc))
    rc, log = run_tool(tmp_path / "d", "--out", tmp_path / "out", "--filter", "as-dumped", "--regs", r)
    assert rc == 2, (why, log)


def test_a_resolve_phase_outside_the_half_pixel_is_refused():
    ok = resolve_words(1, stock_proc())
    assert T.decode_scaler(ok, W, H)[0] == "bilinear"
    bad = dict(ok, vidOverlayDudxOffsetSrcWidth=((W * 4) << 19) | (0x40000 + W + 1))
    with pytest.raises(T.Refused):
        T.decode_scaler(bad, W, H)
    bad = dict(ok, vidOverlayDudx=0x80000)
    with pytest.raises(T.Refused):
        T.decode_scaler(bad, W, H)
    assert T.decode_scaler({"vidProcCfg": stock_proc()}, W, H)[0] == "dither"     # A1
    assert T.decode_scaler({"vidProcCfg": stock_proc() & ~(3 << 16)}, W, H)[0] == "point"


def test_a_merge_that_is_not_cfg7s_is_refused(tmp_path):
    make_set(tmp_path / "d", "stock", STOCK)
    doc = regs_doc(vc0=[0x00002011, 0x02000803, 0x02001843, 0x02000803])     # chip 2 DIV2
    r = tmp_path / "regs.json"
    r.write_text(json.dumps(doc))
    rc, log = run_tool(tmp_path / "d", "--out", tmp_path / "out", "--filter", "as-dumped", "--regs", r)
    assert rc == 2, log
    assert T.check_merge(T.chip_regs(regs_doc())) == []


def test_nothing_to_rebuild_or_validate_is_refused(tmp_path):
    d = tmp_path / "d"
    write_capture(d, "chip0", render((2, -6)), 7, STOCK[0], "own:0")
    rc, log = run_tool(d, "--out", tmp_path / "out", "--filter", "stock")
    assert rc == 2, log
