#!/usr/bin/env python3
"""
aaf_scanout.py - rebuild the Voodoo 5 6000's SCAN-OUT picture in software from
our h5 Glide's per-chip AA sample dumps (RETRO_GLIDE_AA_DUMP), and validate the
model where a hardware read-back exists. Clean-room lane. Design note:
voodoo-cleanroom/docs/research/doom3-v5/impl-aafscan.md.

WHY. At 4-sample AA (SSTH3_SLI_AA_CONFIGURATION 7) every chip holds the whole
frame at its own sample offset; feeders 1 and 3 stream their pixels into
chips 0 and 2 (DIV4), and chips 0 and 2 add in the analog domain. The
Quincunx resolve filters (FX_GLIDE_AA_FILTER=qx_sharp/qx_smooth) act there
too, in a feeder's overlay scaler. No framebuffer read shows that picture: at
cfg 7 the proven read (our ICD's glReadPixels) returns chip 0's sample, raw.
So the picture is PREDICTED here from each chip's sample buffer and the
scaler/merge registers - labelled as a prediction, never as a capture.

INPUTS. Dump directories (searched recursively) holding the Glide's files:
  f<frame>_chip<n>.raw/.json      a chip's sample buffer (chip 0's, carrying the
                                  offset of the sample it stands for - chips 1-3
                                  come from separate processes, FX_GLIDE_AA4_
                                  OFFSET_X0/_Y0 = their offsets)
  f<frame>_glide_readback.raw/.json  what glReadPixels returned (cfg 6: the
                                  pair's read merge - the one hardware merge a
                                  read can see)
  f<frame>_regs.json              the registers read back (or --regs: a dump
                                  regs.json, or `vcrctl aafilter` JSON taken
                                  during a filtered session)
Captures are matched to chips by the aaCtrl field chip 0 REALLY carried (the
header's sample.reg_x/reg_y), not by their names.

THE MODEL (cfg 7, 1X video, 32 bpp; voodoo-cleanroom/tools/aafscan_model.h is
the C reference, tests/native/test_aaf_scanout_model.c its hand-checked cases):
  P_c = B_c for a point chip (and - assumption A1 - the stock 2x2/4x1 dither
        filters at 32 bpp), or the RESOLVE bilinear: the mean of B_c over
        (x..x+1, y..y+1), integer variant floor | round | exact;
  D_d = floor((P_d + P_{d+1}) / 4) on DAC chips 0 and 2 (A2: truncation);
  M   = T[D_0] + T[D_2], T the 7-bit CLUT Glide loads (identity ramp: T[i]=i;
        A3: chip 2's CLUT is chip 0's; A4: equal DAC gains; A5: the feeder
        streams are pixel-aligned - a filtered feeder's latency ghost cannot
        be predicted from memory).
The last row and column of a bilinear chip read past the buffer (QX's
"faint bottom line"): computed with a clamp, MASKED, excluded from metrics.

VALIDATION (the design's V-checks a dump can carry out):
  V4  the STOCK MERGE check: a cfg 6 glide_readback R against the model of its
      read merge, from cfg 7 captures A' (row 10 sample A, chips 0/2) and B'
      (sample B, chips 1/3): R = floor((A+B)/2) or floor((A+B+1)/2). Pass: one
      hypothesis differs in 0 channels across the whole frame (--tolerance N
      allows N). Max/mean error and PSNR are reported for both.
  V1/V2 any two chip captures of the same sample (same aaCtrl field, frame,
      size) must be byte-identical: determinism, and the permutation's
      exactness (an explicit X0/Y0 = chip 0's own string vs none). Captures of
      one sample at DIFFERENT frames are reported as not compared (pass null)
      unless --any-frame.
  input  a cfg 7 glide_readback is chip 0's own buffer: identical to the
      chip file of its process (an INPUT check - R6: never a merge check).
  V0  --tga: the engine's own lossless TGA of the same lock vs the dump.
Exit 0 = every check that ran passed; 1 = a check failed its bound; 2 = the
inputs were refused (16 bpp, an unknown scaler state, a CRC mismatch, ...).

USAGE
  aaf_scanout.py --out DIR [--filter as-dumped|stock|qx_sharp|qx_smooth|all]
                 [--variant floor|round|exact] [--divide floor|round]
                 [--frame N | --any-frame] [--regs FILE] [--tga FILE]
                 [--profiles N] [--tolerance N] SRC [SRC ...]
"""
import argparse
import json
import math
import re
import sys
import zlib
from pathlib import Path

import numpy as np

FORMAT = "retro-aadump 1"
LABEL = "PREDICTED (model), not a capture"
UNVERIFIED = ("scan-out UNVERIFIED: registers and inputs verified at most - the scaler's "
              "behaviour needs an external capture of the analog output (V6c)")

# the stock rows Glide builds (gpci.c strings through GLIDE_34GETENV), chip c's
# primary aaCtrl field; origin-independent (a stock row is never flipped)
STOCK_REGS = [(0x06, 0x02), (0x0a, 0x0e), (0x02, 0x0a), (0x0e, 0x06)]          # row 11
CFG6_REGS = [(0x04, 0x04), (0x0c, 0x0c), (0x04, 0x04), (0x0c, 0x0c)]           # row 10
# r08 7.3 sample positions s (1/16 px, y down) and the filtered chips
Q4 = {
    "qx_sharp": ([(-4, 0), (-8, -8), (0, 4), (4, -4)], {1}),
    "qx_smooth": ([(-2, 2), (-10, -10), (2, -2), (-6, -6)], {1, 3}),
}
FILTERS = ("stock", "qx_sharp", "qx_smooth")
ASSUMPTIONS = {
    "A1": "the stock 2x2/4x1 dither-subtract overlay filters do nothing at 32 bpp (measured 2x2 "
          "on a 5500 slave only; 4x1 never) - SSTH3_OVERLAYMODE=-1 removes it",
    "A2": "the DAC chip's divide truncates (DIV4 of the 9-bit pair sum)",
    "A3": "chip 2's CLUT equals chip 0's (slaves snoop the master's DAC writes)",
    "A4": "chips 0 and 2 drive the analog sum with equal gain",
    "A5": "the feeder and DAC streams are pixel-aligned (a filtered feeder's extra latency - a "
          "ghost - cannot be predicted from memory)",
}
RESOLVE_STEP = 0x000FFFFF
HALF_PHASE = 0x00040000


class Refused(Exception):
    """the inputs cannot be modelled - exit 2, with the reason"""


def reg16(v):
    """'0x...' or an int -> int"""
    if isinstance(v, int):
        return v
    return int(str(v), 0)


def q4_regs(name, lower_left):
    """a Q4 layout's aaCtrl fields: v = -s, v_y = +s_y lower-left (h5aafilter.h)"""
    pos, _ = Q4[name]
    out = []
    for sx, sy in pos:
        vx, vy = -sx, (sy if lower_left else -sy)
        out.append(((vx + 8) & 0x7f, (vy + 8) & 0x7f))
    return out


def layout_regs(layout, lower_left):
    if layout == "stock":
        return list(STOCK_REGS)
    if layout == "cfg6":
        return list(CFG6_REGS)
    return q4_regs(layout, lower_left)


def s16(reg, y_axis, lower_left):
    """an aaCtrl field -> the sample's screen position in 1/16 px (y down)"""
    r = reg & 0x7f
    if r >= 64:
        r -= 128
    v = r - 8
    return v if (y_axis and lower_left) else -v


# --------------------------------------------------------------------------- #
# loading
# --------------------------------------------------------------------------- #

class Capture:
    """one dump file pair: the header and the frame (RGB, top-down)"""

    def __init__(self, json_path):
        self.json_path = Path(json_path)
        self.hdr = json.loads(self.json_path.read_text())
        if self.hdr.get("format") != FORMAT:
            raise Refused(f"{json_path}: not a {FORMAT} header")
        self.kind = self.hdr["kind"]
        self.frame = int(self.hdr["frame"])
        self.cfg = int(self.hdr.get("cfg", 0))
        self.width, self.height = int(self.hdr["width"]), int(self.hdr["height"])
        self.bpp = int(self.hdr["bpp"])
        self.lower_left = self.hdr.get("origin") == "lower-left"
        self.raw_path = self.json_path.with_name(self.hdr["raw"])
        raw = self.raw_path.read_bytes()
        want = self.width * self.height * (self.bpp // 8)
        if len(raw) != want:
            raise Refused(f"{self.raw_path}: {len(raw)} bytes, the header says {want}")
        crc = "0x%08x" % (zlib.crc32(raw) & 0xffffffff)
        if crc != str(self.hdr.get("crc32", "")).lower():
            raise Refused(f"{self.raw_path}: crc32 {crc}, the header says {self.hdr.get('crc32')}")
        self.raw = raw
        self.rgb = None
        if self.bpp == 32:
            a = np.frombuffer(raw, dtype=np.uint8).reshape(self.height, self.width, 4)
            self.rgb = a[:, :, [2, 1, 0]].copy()           # file bytes B, G, R, A
            self.alpha = a[:, :, 3].copy()
        smp = self.hdr.get("sample")
        jit = self.hdr.get("jitter") or {}
        if smp:
            self.reg = (int(smp["reg_x"]) & 0x7f, int(smp["reg_y"]) & 0x7f)
        elif jit.get("x") and jit.get("y"):
            self.reg = (int(jit["x"][0]) & 0x7f, int(jit["y"][0]) & 0x7f)
        else:
            self.reg = None
        self.stands_for = self.hdr.get("stands_for")

    @property
    def is_chip(self):
        return self.kind.startswith("chip")

    def describe(self):
        return {"file": str(self.raw_path), "kind": self.kind, "frame": self.frame, "cfg": self.cfg,
                "size": f"{self.width}x{self.height}x{self.bpp}", "aactrl_field": self.reg,
                "stands_for": self.stands_for, "origin": self.hdr.get("origin"),
                "tag": self.hdr.get("tag"), "crc32": self.hdr.get("crc32")}


def gather(srcs):
    caps, regs, errors = [], [], []
    for s in srcs:
        p = Path(s)
        files = sorted(p.rglob("*.json")) if p.is_dir() else [p]
        for f in files:
            try:
                d = json.loads(f.read_text())
            except (ValueError, OSError):
                continue
            if isinstance(d, dict) and d.get("cmd") == "aafilter":
                regs.append((f, d))
                continue
            if not isinstance(d, dict) or d.get("format") != FORMAT:
                continue
            if d.get("kind") == "regs":
                regs.append((f, d))
                continue
            try:
                caps.append(Capture(f))
            except Refused as e:
                errors.append(str(e))
            except (KeyError, ValueError, OSError) as e:
                errors.append(f"{f}: {type(e).__name__}: {e}")
    return caps, regs, errors


# --------------------------------------------------------------------------- #
# the registers -> each chip's scaler, the merge
# --------------------------------------------------------------------------- #

def chip_regs(regs_doc):
    """[{name: int}] per chip from a dump regs.json or a vcrctl aafilter JSON"""
    out = []
    if regs_doc.get("cmd") == "aafilter":
        for ch in regs_doc.get("chip", []):
            if not ch.get("mapped"):
                out.append(None)
                continue
            r = {k: int(v, 16) for k, v in ch.items()
                 if k.startswith(("vid", "cfg")) and isinstance(v, str)}
            m = re.fullmatch(r"(\d+)x(\d+)", ch.get("screen", ""))
            if m:
                r["vidScreenSize"] = int(m.group(1)) | (int(m.group(2)) << 12)
            out.append(r)
        return out
    for ch in regs_doc.get("chip", []):
        r = {k: reg16(v) for k, v in (ch.get("io") or {}).items()}
        r.update({k: reg16(v) for k, v in (ch.get("cfg") or {}).items()})
        out.append(r)
    return out


def decode_scaler(r, width, height):
    """('point' | 'dither' | 'bilinear', note) - or Refused: any state the model
    does not cover (r08 3.3 / h5aafilter.h's resolve words)"""
    if r is None or "vidProcCfg" not in r:
        raise Refused("no vidProcCfg read for this chip")
    cfg = r["vidProcCfg"]
    if not cfg & 1:
        raise Refused(f"vidProcCfg {cfg:08x}: video processor off")
    if cfg & (1 << 26):
        raise Refused(f"vidProcCfg {cfg:08x}: 2X video mode - no bilinear filter there, out of the model")
    if cfg & (1 << 5):
        raise Refused(f"vidProcCfg {cfg:08x}: chroma key on - the overlay does not cover the desktop")
    if cfg & ((1 << 4) | (1 << 3) | (1 << 2)):
        raise Refused(f"vidProcCfg {cfg:08x}: half / interlaced / stereo video")
    if not cfg & (1 << 8):
        raise Refused(f"vidProcCfg {cfg:08x}: overlay off")
    if ((cfg >> 21) & 7) != 3:
        raise Refused(f"vidProcCfg {cfg:08x}: overlay format {(cfg >> 21) & 7} is not RGB32 - 16 bpp "
                      f"is refused (the dither filters act there by design)")
    size = r.get("vidScreenSize")
    if size is not None and ((size & 0xfff) != width or ((size >> 12) & 0xfff) != height):
        raise Refused(f"vidScreenSize {size:08x} is not the capture's {width}x{height}")
    mode, hs, vs = (cfg >> 16) & 3, (cfg >> 14) & 1, (cfg >> 15) & 1
    if not hs and not vs:
        if mode == 0:
            return "point", "filter mode 00 (point)"
        if mode in (1, 2):
            return "dither", (f"filter mode {mode:02b} ({'2x2' if mode == 1 else '4x1'} dither-subtract) "
                              f"- modelled as point: assumption A1")
        raise Refused(f"vidProcCfg {cfg:08x}: bilinear filter mode without scaling")
    if hs and vs and mode == 3:
        dudx = r.get("vidOverlayDudx", 0) & 0xfffff
        dvdy = r.get("vidOverlayDvdy", 0) & 0xfffff
        phx = r.get("vidOverlayDudxOffsetSrcWidth", 0) & 0x7ffff
        phy = r.get("vidOverlayDvdyOffset", 0) & 0x7ffff
        if dudx != RESOLVE_STEP or dvdy != RESOLVE_STEP:
            raise Refused(f"scaled, but steps {dudx:05x}/{dvdy:05x} are not 1:1 (0xfffff)")
        if not (HALF_PHASE <= phx <= HALF_PHASE + width) or not (HALF_PHASE <= phy <= HALF_PHASE + height):
            raise Refused(f"bilinear 1:1 with phases {phx:05x}/{phy:05x}: not a half pixel "
                          f"(FX_GLIDE_AA_FILTER_PHASE_*?) - not modelled")
        return "bilinear", f"RESOLVE (bilinear, 1:1, phases {phx:05x}/{phy:05x})"
    raise Refused(f"vidProcCfg {cfg:08x}: a scaling state the model does not cover "
                  f"(H {hs}, V {vs}, mode {mode:02b})")


# cfg 7's video mux as vcr-kmd writes it (miniport/vcrmp_sli.c, D:1140-1187)
CFG7_MUX = {  # chip: (EN, SLV, localmux, othermux true, othermux false, divide code)
    0: (1, 0, 0, 1, 0, 2),
    1: (1, 1, 0, 0, 0, 0),
    2: (1, 1, 0, 0, 1, 2),
    3: (1, 1, 0, 0, 0, 0),
}


def check_merge(chips):
    """differences of every read cfgVideoCtrl0 from cfg 7's table (empty = as modelled)"""
    out = []
    for c, r in enumerate(chips[:4]):
        if not r or "cfgVideoCtrl0" not in r:
            continue
        v = r["cfgVideoCtrl0"]
        got = (v & 1, (v >> 1) & 1, (v >> 3) & 1, (v >> 4) & 3, (v >> 6) & 3, (v >> 12) & 7)
        if got != CFG7_MUX[c]:
            out.append(f"chip {c}: cfgVideoCtrl0 {v:08x} -> (EN, SLV, localmux, othermux T/F, divide) "
                       f"{got}, cfg 7's {CFG7_MUX[c]}")
    return out


def gamma_tables(regs_doc):
    """(T per channel - the 7-bit CLUT Glide loads, note) - identity when the
    regs carry no ramp"""
    g = (regs_doc or {}).get("gamma") or {}
    ramps = [g.get(k) for k in ("ramp_r", "ramp_g", "ramp_b")]
    if not g.get("loaded") or not all(isinstance(x, list) and len(x) == 256 for x in ramps):
        ident = np.minimum(np.arange(256), 127)
        return [ident, ident, ident], "identity (no ramp recorded)"
    if int(g.get("dac_failed", 0)):
        note = f"!! {g['dac_failed']} CLUT entries never read back - the table is not what the DAC holds"
    else:
        note = "Glide's ramp"
    tabs = []
    for ramp in ramps:
        ramp = np.array(ramp, dtype=np.int64) & 0xff
        if int(g.get("v56k_dac_fix", 1)):
            t = np.empty(256, dtype=np.int64)
            t[0] = ramp[0]
            t[1:128] = ramp[3:256:2] >> 1
            t[128:] = t[127]
        else:
            t = ramp
            note += " (no V56K DAC fix: the 8-bit table - the model's divide does not fit it)"
        tabs.append(t)
    ident = all(np.array_equal(t, np.minimum(np.arange(256), 127)) for t in tabs)
    return tabs, (note + (" = identity" if ident else ""))


# --------------------------------------------------------------------------- #
# the model
# --------------------------------------------------------------------------- #

def bilinear(b, variant):
    """the resolve of one chip's buffer: the mean of (x..x+1, y..y+1); the last
    column and row read past the buffer (clamped here) -> undefined"""
    bi = b.astype(np.int32)
    r = np.concatenate([bi[:, 1:], bi[:, -1:]], axis=1)
    d = np.concatenate([bi[1:], bi[-1:]], axis=0)
    dr = np.concatenate([r[1:], r[-1:]], axis=0)
    if variant == "floor":
        p = (((bi + r) >> 1) + ((d + dr) >> 1)) >> 1
    elif variant == "round":
        p = (((bi + r + 1) >> 1) + ((d + dr + 1) >> 1) + 1) >> 1
    elif variant == "exact":
        p = (bi + r + d + dr) / 4.0
    else:
        raise ValueError(variant)
    undef = np.zeros(b.shape[:2], dtype=bool)
    undef[-1, :] = True
    undef[:, -1] = True
    return p, undef


def scaled(buffers, kinds, variant="floor"):
    """every chip's overlay output P_c, and the undefined mask"""
    h, w = buffers[0].shape[:2]
    undef = np.zeros((h, w), dtype=bool)
    p = []
    for b, k in zip(buffers, kinds):
        if k == "bilinear":
            x, u = bilinear(b, variant)
            undef |= u
        else:
            x = b.astype(np.int32)
        p.append(x)
    return p, undef


def merge(p, divide="floor", tables=None):
    """the pair merges (DIV4 on chips 0 and 2), the 7-bit CLUT, the analog sum"""
    h, w = p[0].shape[:2]
    out = np.zeros((h, w, 3), dtype=np.int64)
    for d0, d1 in ((0, 1), (2, 3)):
        s = p[d0] + p[d1]
        if isinstance(s, np.ndarray) and s.dtype.kind == "f":
            dd = np.floor((s + (2.0 if divide == "round" else 0.0)) / 4.0).astype(np.int64)
        else:
            dd = (s + (2 if divide == "round" else 0)) >> 2
        dd = np.clip(dd, 0, 255)
        if tables is None:
            out += np.minimum(dd, 127)
        else:
            for ch in range(3):
                out[:, :, ch] += tables[ch][dd[:, :, ch]]
    return out


def monitor(buffers, kinds, variant="floor", divide="floor", tables=None):
    """M (H, W, 3) int, 0..254 with the identity CLUT; the undefined mask"""
    p, undef = scaled(buffers, kinds, variant)
    return merge(p, divide, tables), undef


def feeder_shifted(buffers, kinds, dx, variant="floor", divide="floor", tables=None):
    """the 'ghost' prediction: every filtered feeder's stream dx pixels late
    (+1) or early (-1) against its DAC chip (A5 broken); the column the shift
    empties is undefined"""
    p, undef = scaled(buffers, kinds, variant)
    for c, k in enumerate(kinds):
        if k == "bilinear":
            p[c] = np.roll(p[c], dx, axis=1)
    undef = undef.copy()
    if dx > 0:
        undef[:, :dx] = True
    elif dx < 0:
        undef[:, dx:] = True
    return merge(p, divide, tables), undef


def cfg6_read(a, b, rounding):
    """cfg 6's read merge of the owning pair: (2A + 2B) >> 2, or the round hypothesis"""
    ai, bi = a.astype(np.int32), b.astype(np.int32)
    return (ai + bi + (1 if rounding == "round" else 0)) >> 1


def kernel_taps(positions, kinds):
    """the layout's taps (1/16 px, weights summing to 1): each chip 1/4, a
    bilinear chip's four corners s + {0,16}^2 at 1/16"""
    taps = []
    for (sx, sy), k in zip(positions, kinds):
        if k == "bilinear":
            taps += [(sx + dx, sy + dy, 1 / 16) for dy in (0, 16) for dx in (0, 16)]
        else:
            taps.append((sx, sy, 1 / 4))
    return taps


# --------------------------------------------------------------------------- #
# metrics, pictures, profiles
# --------------------------------------------------------------------------- #

def luma(img):
    f = img.astype(np.float64)
    return 0.299 * f[:, :, 0] + 0.587 * f[:, :, 1] + 0.114 * f[:, :, 2]


def valid_mask(h, w, undef, aa_clip):
    m = ~undef.copy() if undef is not None else np.ones((h, w), dtype=bool)
    if aa_clip:                 # row 0 and column 0 are never drawn with FX_GLIDE_AA_CLIP
        m[0, :] = False
        m[:, 0] = False
    return m


def edge_energy(img, mask):
    y = luma(img)
    gx = np.abs(np.diff(y, axis=1))[:-1, :]
    gy = np.abs(np.diff(y, axis=0))[:, :-1]
    m = mask[:-1, :-1] & mask[1:, :-1] & mask[:-1, 1:]
    return float(((gx + gy)[m]).mean()) if m.any() else 0.0


def compare(pred, got, mask=None):
    """channel-level differences of two (H, W, C) images"""
    d = pred.astype(np.int64) - got.astype(np.int64)
    if mask is not None:
        d = d[mask]
    a = np.abs(d)
    mse = float((d.astype(np.float64) ** 2).mean()) if d.size else 0.0
    return {"channels": int(d.size), "differing": int((a > 0).sum()), "max_abs": int(a.max()) if a.size else 0,
            "mean_abs": float(a.mean()) if a.size else 0.0,
            "psnr_db": float("inf") if mse == 0 else 10 * math.log10(255.0 ** 2 / mse)}


def save_png(path, img):
    from PIL import Image
    a = np.clip(img, 0, 255).astype(np.uint8)
    Image.fromarray(a, "RGB" if a.ndim == 3 else "L").save(path, optimize=True)


def edge_profiles(images, mask, n=4, half=8):
    """n scanlines across the strongest horizontal edges of the first image:
    the luma of every image over x0-half .. x0+half"""
    first = luma(next(iter(images.values())))
    h, w = first.shape
    gx = np.zeros_like(first)
    gx[:, :-1] = np.abs(np.diff(first, axis=1))
    m = mask.copy()
    m[:, :half + 1] = False
    m[:, w - half - 2:] = False
    m[:half, :] = False
    m[h - half:, :] = False
    gx[~m] = 0
    out, used_rows = [], []
    order = np.argsort(gx, axis=None)[::-1]
    for idx in order:
        y, x = divmod(int(idx), w)
        if gx[y, x] <= 0 or len(out) >= n:
            break
        if any(abs(y - r) < 8 for r in used_rows):
            continue
        used_rows.append(y)
        xs = list(range(x - half, x + half + 1))
        out.append({"row": y, "edge_x": x, "x": xs,
                    "luma": {k: [round(float(v), 2) for v in luma(img)[y, x - half:x + half + 1]]
                             for k, img in images.items()}})
    return out


def plot_profiles(path, profiles):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:
        return False
    fig, axes = plt.subplots(len(profiles), 1, figsize=(8, 2.6 * max(1, len(profiles))), squeeze=False)
    for ax, p in zip(axes[:, 0], profiles):
        for k, v in p["luma"].items():
            ax.plot(p["x"], v, marker=".", label=k)
        ax.set_title(f"row {p['row']}, edge at x={p['edge_x']} (luma)")
        ax.legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(path, dpi=90)
    plt.close(fig)
    return True


# --------------------------------------------------------------------------- #
# the run
# --------------------------------------------------------------------------- #

def chip_sets(caps, frame, any_frame):
    """{(layout, origin): [Capture x4]} of every complete set; by the aaCtrl
    field chip 0 carried, never by a name"""
    chips = [c for c in caps if c.is_chip and c.reg is not None and c.cfg == 7 and c.bpp == 32]
    if not any_frame:
        chips = [c for c in chips if c.frame == frame]
    sets = {}
    for layout in FILTERS:
        for ll in (True, False):
            regs = layout_regs(layout, ll)
            got = []
            for want in regs:
                m = [c for c in chips if c.reg == want and c.lower_left == ll]
                got.append(m[0] if m else None)
            if all(got):
                sizes = {(c.width, c.height) for c in got}
                if len(sizes) == 1:
                    sets[(layout, ll)] = got
    return sets


def pick_frame(caps):
    """the frame with the most chip captures (V1's determinism decides whether
    frames of different processes are the same picture)"""
    counts = {}
    for c in caps:
        if c.is_chip:
            counts[c.frame] = counts.get(c.frame, 0) + 1
    return max(counts, key=lambda f: (counts[f], -f)) if counts else None


def regs_for(regs_files, explicit, frame):
    if explicit:
        d = json.loads(Path(explicit).read_text())
        return Path(explicit), d
    for f, d in regs_files:
        if d.get("kind") == "regs" and int(d.get("frame", -1)) == frame:
            return f, d
    return (regs_files[0] if regs_files else (None, None))


def run(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    caps, regs_files, errors = gather(a.src)
    report = {"label": LABEL, "inputs": [c.describe() for c in caps], "refused_inputs": errors,
              "assumptions": dict(ASSUMPTIONS), "reconstructions": {}, "validations": [],
              "verdict": None}
    status = 0
    if errors:
        report["verdict"] = "REFUSED - " + "; ".join(errors)
        status = 2
    sixteen = [c for c in caps if c.bpp != 32]
    if sixteen:
        report["refused_inputs"].append("16 bpp captures are not modelled (the dither filters act there "
                                        "by design): " + ", ".join(str(c.raw_path) for c in sixteen))

    # ---- V1/V2: captures of the same sample must be the same bytes
    seen = {}
    for c in caps:
        if not c.is_chip or c.reg is None:
            continue
        key = (c.reg, c.lower_left, c.width, c.height, c.bpp, c.frame if not a.any_frame else None)
        seen.setdefault(key, []).append(c)
    for key, group in seen.items():
        for other in group[1:]:
            same = other.raw == group[0].raw
            v = {"check": "V1/V2 same sample, same bytes", "a": str(group[0].raw_path),
                 "b": str(other.raw_path), "aactrl_field": list(key[0]), "pass": same}
            if not same and group[0].rgb is not None and other.rgb is not None:
                v.update(compare(other.rgb, group[0].rgb))
            report["validations"].append(v)
            if not same:
                status = max(status, 1)

    # the same sample at DIFFERENT frames is not compared above - said, never silent
    if not a.any_frame:
        frames = {}
        for c in caps:
            if c.is_chip and c.reg is not None:
                frames.setdefault((c.reg, c.lower_left, c.width, c.height, c.bpp), set()).add(c.frame)
        for key, fs in frames.items():
            if len(fs) > 1:
                report["validations"].append({
                    "check": "V1/V2 same sample, same bytes", "aactrl_field": list(key[0]), "pass": None,
                    "why": f"captures of this sample at frames {sorted(fs)}: NOT compared - the frame index "
                           f"differs between processes; --any-frame compares their bytes (V1 decides "
                           f"whether they are the same picture)"})

    # ---- input check: a cfg 7 read-back is chip 0's own buffer
    for r in [c for c in caps if c.kind == "glide_readback" and c.cfg in (7, 8)]:
        twins = [c for c in caps if c.is_chip and c.json_path.parent == r.json_path.parent
                 and c.frame == r.frame]
        for t in twins:
            same = t.raw == r.raw
            report["validations"].append({
                "check": "input: a cfg 7/8 read-back is chip 0's buffer (R6: not a merge check)",
                "readback": str(r.raw_path), "chip_file": str(t.raw_path), "pass": same})
            if not same:
                status = max(status, 1)

    # ---- V0: the engine's own TGA of the same lock
    if a.tga:
        from PIL import Image
        tga = np.array(Image.open(a.tga).convert("RGB"))
        cand = [c for c in caps if c.rgb is not None and c.rgb.shape == tga.shape]
        if not cand:
            report["validations"].append({"check": "V0 TGA", "pass": False,
                                          "why": f"no capture of the TGA's size {tga.shape}"})
            status = max(status, 1)
        else:
            c = sorted(cand, key=lambda c: (c.kind != "glide_readback", c.frame))[0]
            cmp = compare(c.rgb, tga)
            ok = cmp["differing"] == 0
            report["validations"].append({"check": "V0 the dump decodes what the engine read",
                                          "tga": str(a.tga), "capture": str(c.raw_path), "pass": ok, **cmp})
            if not ok:
                status = max(status, 1)

    # ---- V4: the stock merge check (cfg 6's read merge)
    for r in [c for c in caps if c.kind == "glide_readback" and c.cfg == 6 and c.rgb is not None]:
        chips = [c for c in caps if c.is_chip and c.cfg == 7 and c.rgb is not None
                 and (a.any_frame or c.frame == r.frame) and c.rgb.shape == r.rgb.shape]
        A = [c for c in chips if c.reg == CFG6_REGS[0]]
        B = [c for c in chips if c.reg == CFG6_REGS[1]]
        v = {"check": "V4 stock merge: cfg 6 read-back vs the model of its read merge",
             "readback": str(r.raw_path), "bound": f"one hypothesis with <= {a.tolerance} differing channels"}
        if not A or not B:
            v.update({"pass": None, "why": "no cfg 7 capture of row 10's sample A (04/04) and B (0c/0c) "
                      "at this frame - run the cfg6:0 / cfg6:1 cells"})
            report["validations"].append(v)
            continue
        A, B = A[0], B[0]
        v.update({"a": str(A.raw_path), "b": str(B.raw_path), "hypotheses": {}})
        best = None
        for hyp in ("floor", "round"):
            pred = cfg6_read(A.rgb, B.rgb, hyp)
            cmp = compare(pred, r.rgb)
            v["hypotheses"][hyp] = cmp
            if best is None or cmp["differing"] < v["hypotheses"][best]["differing"]:
                best = hyp
        v["best"] = best
        v["pass"] = v["hypotheses"][best]["differing"] <= a.tolerance
        if not v["pass"]:
            diff = np.abs(cfg6_read(A.rgb, B.rgb, best).astype(np.int64) - r.rgb).sum(axis=2) > 0
            rows = np.nonzero(diff.any(axis=1))[0]
            own = [d for f, d in regs_files if d.get("kind") == "regs" and f.parent == r.json_path.parent
                   and int(d.get("frame", -1)) == r.frame]
            band = int(((own[0] if own else {}).get("software") or {}).get("sli_band_height") or 32)
            v["band_height"] = band
            v["mismatch_rows"] = int(len(rows))
            v["mismatch_band0_rows"] = int(sum(1 for y in rows if (y // band) % 2 == 0))
            v["mismatch_band1_rows"] = int(sum(1 for y in rows if (y // band) % 2 == 1))
            v["read_the_map"] = ("only band-1 lines: chips 2/3; only at edges: sample positions; +-1 at odd "
                                 "sums everywhere: the other rounding; scattered: back to V1 (determinism)")
            save_png(out / "v4_mismatch.png", np.repeat((diff * 255).astype(np.uint8)[:, :, None], 3, axis=2))
            status = max(status, 1)
        report["validations"].append(v)

    # ---- reconstruction
    frame = a.frame if a.frame is not None else pick_frame(caps)
    sets = chip_sets(caps, frame, a.any_frame) if frame is not None else {}
    report["frame"] = frame
    report["complete_sets"] = [f"{k[0]} ({'lower' if k[1] else 'upper'}-left)" for k in sets]
    regs_path, regs_doc = regs_for(regs_files, a.regs, frame)
    report["regs"] = str(regs_path) if regs_path else None
    tables, gamma_note = gamma_tables(regs_doc if regs_doc and regs_doc.get("kind") == "regs" else None)
    report["gamma"] = gamma_note
    wanted = list(FILTERS) + ["as-dumped"] if a.filter == "all" else [a.filter]
    if not sets:
        report["reconstructions"]["none"] = ("no complete cfg 7 set of four chip samples at this frame "
                                             "(stock: fields 06/02 0a/0e 02/0a 0e/06; Q4: the tables'): "
                                             "nothing to rebuild")
        if not report["validations"] and status == 0:
            status = 2
            report["verdict"] = report["verdict"] or "REFUSED - nothing to rebuild and nothing to validate"
    built = {}                     # filter -> (image, mask, the capture set)
    for f in wanted:
        try:
            rec = reconstruct_one(f, sets, regs_doc, tables, a, out)
        except Refused as e:
            report["reconstructions"][f] = {"refused": str(e)}
            if a.filter != "all":
                status = max(status, 2)
            continue
        if rec is not None:
            report["reconstructions"][f] = rec["report"]
            built[f] = (rec["image"], rec["mask"], rec["caps"])
    if built:
        mask = np.logical_and.reduce([m for _, m, _ in built.values()])
        images = {f"M {f}": img for f, (img, _, _) in built.items()}
        for c, cap in enumerate(next(iter(built.values()))[2]):
            images[f"B{c}"] = cap.rgb
        prof = edge_profiles(images, mask, n=a.profiles)
        (out / "edge_profiles.json").write_text(json.dumps(prof, indent=1))
        report["edge_profiles"] = {"json": "edge_profiles.json",
                                   "png": "edge_profiles.png" if plot_profiles(out / "edge_profiles.png", prof)
                                   else None}
        if "stock" in built:
            for f, (img, _, _) in built.items():
                if f == "stock":
                    continue
                d = np.abs(img.astype(np.int64) - built["stock"][0].astype(np.int64))
                save_png(out / f"diff_{f}_vs_stock.png", np.minimum(d * 8, 255))
                report["reconstructions"][f]["vs_stock"] = compare(img, built["stock"][0], mask)
    if report["verdict"] is None:
        report["verdict"] = {0: "OK", 1: "FAILED - a validation is beyond its bound", 2: "REFUSED"}[status]
    report["exit"] = status
    (out / "report.json").write_text(json.dumps(report, indent=1, default=str))
    print(json.dumps({"verdict": report["verdict"], "exit": status, "frame": frame,
                      "sets": report["complete_sets"],
                      "validations": [{k: v.get(k) for k in ("check", "pass", "best")} for v in report["validations"]],
                      "reconstructions": {k: (v.get("label") if isinstance(v, dict) else v)
                                          for k, v in report["reconstructions"].items()},
                      "report": str(out / "report.json")}, indent=1, default=str))
    return status


def reconstruct_one(f, sets, regs_doc, tables, a, out):
    """one filter's predicted monitor image -> {"report": ..., "image": ...}"""
    if not sets:
        return None
    note = []
    if f == "as-dumped":
        if not regs_doc:
            raise Refused("as-dumped: no register file (f<frame>_regs.json, or --regs)")
        regs = chip_regs(regs_doc)
        if len(regs) < 4:
            raise Refused(f"as-dumped: {len(regs)} chip(s) of registers, cfg 7 needs 4")
        size = next(iter(sets.values()))[0]
        decoded = [decode_scaler(r, size.width, size.height) for r in regs[:4]]
        kinds = ["bilinear" if k == "bilinear" else "point" for k, _ in decoded]
        filt = {1: "qx_sharp", 2: "qx_smooth"}.get(sum(1 for k in kinds if k == "bilinear"))
        if filt and kinds[0] == "point" and kinds[2] == "point" and \
                {c for c, k in enumerate(kinds) if k == "bilinear"} == Q4[filt][1]:
            layout = filt
        elif "bilinear" in kinds:
            raise Refused(f"as-dumped: the bilinear chips {[c for c, k in enumerate(kinds) if k == 'bilinear']}"
                          f" are no Q4 layout's (chip 1, or chips 1 and 3)")
        else:
            layout = None           # no filter running: any captured positions are its picture
        scal = [n for _, n in decoded]
        merge = check_merge(regs)
        if merge:
            raise Refused("as-dumped: the merge registers are not cfg 7's table - " + "; ".join(merge))
    else:
        layout = f
        kinds = ["bilinear" if c in Q4[f][1] else "point" for c in range(4)] if f in Q4 else ["point"] * 4
        scal = [("RESOLVE (canonical h5AafScaler words)" if k == "bilinear" else "stock (point; A1)")
                for k in kinds]
    # the sample buffers: the set carrying this layout's positions, else the
    # stock set (a scaler-only what-if); with no filter running (as-dumped),
    # the stock set, else any captured set - "the filter not latched"
    chosen = [k for k in sets if layout is not None and k[0] == layout]
    if layout is None:
        chosen = [k for k in sets if k[0] == "stock"] or list(sets)
        key, matched = chosen[0], True
        layout = key[0]
        if layout != "stock":
            note.append(f"the {layout} positions with no filter running: the 'not latched' prediction "
                        f"(= FX_GLIDE_AA_FILTER_MODE=point)")
    elif chosen:
        key, matched = chosen[0], True
    else:
        stock = [k for k in sets if k[0] == "stock"]
        if not stock:
            raise Refused(f"{f}: no capture set carries {layout}'s positions, and no stock set to run its "
                          f"scaler over")
        key, matched = stock[0], False
        note.append(f"SCALER-ONLY WHAT-IF: the buffers carry the stock samples, not {layout}'s - a true "
                    f"{layout} prediction needs captures at its positions (RETRO_GLIDE_AA_DUMP_AS="
                    f"{layout}:<c>)")
    caps = sets[key]
    ll = key[1]
    m, undef = monitor([c.rgb for c in caps], kinds, a.variant, a.divide, tables)
    aa_clip = any(bool((c.hdr.get("jitter") or {}).get("aa_clip")) for c in caps)
    mask = valid_mask(m.shape[0], m.shape[1], undef, aa_clip)
    png = f"predicted_{f}.png"
    save_png(out / png, m)
    np.save(out / f"mask_{f}.npy", mask)
    for c, cap in enumerate(caps):
        p = out / f"chip{c}_{key[0]}.png"
        if not p.exists():
            save_png(p, cap.rgb)
    alts = {}
    if matched and "bilinear" in kinds:
        # V6c: what an external capture of the analog output is compared with
        bufs = [c.rgb for c in caps]
        for name, (img, u) in (("not_latched", monitor(bufs, ["point"] * 4, a.variant, a.divide, tables)),
                               ("feeder+1", feeder_shifted(bufs, kinds, 1, a.variant, a.divide, tables)),
                               ("feeder-1", feeder_shifted(bufs, kinds, -1, a.variant, a.divide, tables))):
            alt_png = f"predicted_{f}_{name}.png"
            save_png(out / alt_png, img)
            alts[name] = {"png": alt_png, "vs_acting": compare(img, m, mask & ~u)}
    pos = [(s16(c.reg[0], False, ll), s16(c.reg[1], True, ll)) for c in caps]
    taps = kernel_taps(pos, kinds)
    cx = sum(x * w for x, y, w in taps)
    cy = sum(y * w for x, y, w in taps)
    assumptions = ["A2", "A3", "A4"] + (["A5"] if "bilinear" in kinds else []) + \
        (["A1"] if any("A1" in s for s in scal) or f != "as-dumped" else [])
    label = LABEL + ("; " + UNVERIFIED if "bilinear" in kinds else "")
    rep = {"label": label, "png": png, "mask": f"mask_{f}.npy", "layout": layout,
           "buffers_carry": key[0], "matched_positions": matched,
           "origin": "lower-left" if ll else "upper-left", "variant": a.variant, "divide": a.divide,
           "scalers": scal, "kinds": kinds, "samples_s16": pos,
           "kernel": {"taps_s16": taps, "centroid_s16": [cx, cy]},
           "assumptions_in_play": sorted(set(assumptions)),
           "undefined": "bottom row and right column of a bilinear chip (read past the buffer): masked"
           if "bilinear" in kinds else None,
           "edge_energy": edge_energy(m, mask),
           "notes": note,
           "v6c_alternatives": alts or None,
           "inputs": [str(c.raw_path) for c in caps]}
    return {"report": rep, "image": m, "mask": mask, "caps": caps}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", nargs="+", help="dump directories (recursive) or header files")
    ap.add_argument("--out", required=True)
    ap.add_argument("--filter", default="all", choices=("as-dumped", "stock", "qx_sharp", "qx_smooth", "all"))
    ap.add_argument("--variant", default="floor", choices=("floor", "round", "exact"),
                    help="the bilinear's integer arithmetic (unknown on the chip: the three bracket it)")
    ap.add_argument("--divide", default="floor", choices=("floor", "round"), help="the DAC divide (A2)")
    ap.add_argument("--frame", type=int, default=None)
    ap.add_argument("--any-frame", action="store_true",
                    help="match samples across frames (only after V1 showed the frames are the same)")
    ap.add_argument("--regs", default=None, help="a dump regs.json or `vcrctl aafilter` JSON")
    ap.add_argument("--tga", default=None, help="the engine's lossless TGA of the same lock (V0)")
    ap.add_argument("--profiles", type=int, default=4)
    ap.add_argument("--tolerance", type=int, default=0,
                    help="V4: differing channels allowed (the design's bound is 0)")
    a = ap.parse_args(argv)
    try:
        return run(a)
    except Refused as e:
        print(json.dumps({"verdict": f"REFUSED - {e}", "exit": 2}))
        return 2


if __name__ == "__main__":
    sys.exit(main())
