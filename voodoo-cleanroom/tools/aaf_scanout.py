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
  f<frame>_regs.json              the registers read back and the session's
                                  state (colour buffers, SSTH3_OVERLAYMODE, the
                                  gamma ramp); --regs: a dump regs.json or a
                                  `vcrctl aafilter` JSON taken during a filtered
                                  session - for the SCALERS only: the gamma is
                                  always the dumps' own
  *.tga                           the engine's own screenshot of the same lock,
                                  in the cell's directory (v56k_aa_round keeps it
                                  under <cell>/shot/) - V0, per cell
A capture is identified by the aaCtrl field chip 0 REALLY carried (the header's
sample.reg_x/reg_y), never by its name - together with what else changes the
bytes: FX_GLIDE_AA_CLIP (row 0 / column 0 undrawn), the AAF LOD bias, the
session's SSTH3_OVERLAYMODE, the frame (unless --any-frame). Where several
captures carry one field (D7's qx_sharp_k3 and cfg6_A are both 04/04), a set
prefers the capture whose stands_for names it.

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

VALIDATION (the design's V-checks a dump can carry out; only a check that
PASSED or FAILED counts - "not run" and "not comparable" never do):
  V0  each cell's own TGA (found under the dump directories, or --tga) against
      the read-back IN THAT CELL'S DIRECTORY: 0 differing channels. Any V0
      failure marks everything below UNTRUSTED.
  V1/V2 captures of the same sample (same field, clip, LOD, overlay mode,
      size, frame) must be byte-identical: determinism, and the permutation's
      exactness. The same field under a different clip/LOD is reported as not
      comparable, never as a failure.
  V2b captures of DIFFERENT chip-0 fields must differ (else the read is not
      chip 0's sample, or the override never took), and V2c their measured
      displacements (edge-free least squares, the aggregate over every pair)
      must follow the field differences: slope 0.6..1.4 on each axis.
  A1  the a1 cells (SSTH3_OVERLAYMODE=-1) render the same bytes as the stock
      cells - the overlay mode changes the scan-out only, so the a1 session's
      picture is the model's exactly (no A1) and the stock session's is not.
  V4  the STOCK MERGE check: a cfg 6 glide_readback R against the model of its
      read merge, from cfg 7 captures A' (row 10 sample A) and B' (sample B)
      with R's clip and LOD, from sessions with R's colour-buffer count (and
      frame, unless --any-frame): R = floor((A+B)/2) or floor((A+B+1)/2).
      Pass: one hypothesis differs in 0 channels (--tolerance N allows N).
  file consistency (not a validation): a cfg 7 read-back and its own chip
      file are copies of one buffer (R6: never a merge check).
Exit 0 = every check that ran passed (the verdict says when none ran);
1 = a check failed its bound; 2 = the inputs were refused, or there was nothing
to rebuild and nothing to validate (NOTHING VALIDATED).

USAGE
  aaf_scanout.py --out DIR [--filter as-dumped|stock|qx_sharp|qx_smooth|all]
                 [--variant floor|round|exact] [--divide floor|round]
                 [--frame N | --any-frame] [--regs FILE] [--tga FILE ...]
                 [--no-tga-search] [--profiles N] [--tolerance N] SRC [SRC ...]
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
          "on a 5500 slave only; 4x1 - stock 4x at 1024x768x32 in our fork - never) - the a1 cells "
          "(SSTH3_OVERLAYMODE=-1) run the same buffers with point filters: their picture is the model's "
          "exactly, and an external capture of both sessions settles A1",
    "A2": "the DAC chip's divide truncates (DIV4 of the 9-bit pair sum)",
    "A3": "chip 2's CLUT equals chip 0's (slaves snoop the master's DAC writes)",
    "A4": "chips 0 and 2 drive the analog sum with equal gain",
    "A5": "the feeder and DAC streams are pixel-aligned (a filtered feeder's extra latency - a "
          "ghost - cannot be predicted from memory)",
}
RESOLVE_STEP = 0x000FFFFF
HALF_PHASE = 0x00040000
# Glide's FX_GLIDE_AA_CLIP default is 1 (gpci.c); a filtered open turns it off,
# so the round captures the Q4 positions with FX_GLIDE_AA_CLIP=0
LAYOUT_CLIP = {"stock": True, "cfg6": True, "qx_sharp": False, "qx_smooth": False}
# V2c: the aggregate displacement slope bound, and the edge-free estimate's knobs
SLOPE_BOUND = (0.6, 1.4)
EDGE_LEVEL = 12.0           # luma levels per pixel: stronger gradients are edges (aliased)
MIN_SMOOTH_PIXELS = 500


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
        self.tag = self.hdr.get("tag")
        # what else changes the bytes chip 0 renders, beside its field
        self.aa_clip = bool(jit.get("aa_clip"))
        self.lod = int(jit.get("aaf_lod_quarters") or 0)
        self.session = {}           # attach_sessions: the same cell's f<frame>_regs.json

    @property
    def is_chip(self):
        return self.kind.startswith("chip")

    @property
    def overlay(self):
        """the session's SSTH3_OVERLAYMODE as Glide read it ("-1": the a1 cells,
        point filters; None: unset, or no regs.json recorded it)"""
        v = self.session.get("overlaymode")
        return None if v in (None, "") else str(v).strip()

    @property
    def is_a1(self):
        return self.overlay == "-1"

    def ident(self, any_frame):
        """everything that decides the bytes chip 0 renders (V1/V2's identity)"""
        return (self.reg, self.lower_left, self.width, self.height, self.bpp, self.aa_clip, self.lod,
                self.overlay, None if any_frame else self.frame)

    def describe(self):
        return {"file": str(self.raw_path), "kind": self.kind, "frame": self.frame, "cfg": self.cfg,
                "size": f"{self.width}x{self.height}x{self.bpp}", "aactrl_field": self.reg,
                "stands_for": self.stands_for, "origin": self.hdr.get("origin"),
                "aa_clip": self.aa_clip, "aaf_lod_quarters": self.lod, "overlaymode": self.overlay,
                "n_col_buffers": self.session.get("n_col_buffers"),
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


def decode_scaler(r, width, height, chip=None):
    """('point' | 'dither' | 'bilinear', note) - or Refused: any state the model
    does not cover (r08 3.3 / h5aafilter.h's resolve words), and any register it
    needs that was NOT READ (a read that failed is never "as modelled")"""
    who = f"chip {chip}: " if chip is not None else ""
    if r is None or "vidProcCfg" not in r:
        raise Refused(f"{who}no vidProcCfg read for this chip (RETRO_GLIDE_AA_DUMP_REGS=0, or the read failed)")
    if "vidScreenSize" not in r:
        raise Refused(f"{who}vidScreenSize was not read - the scaler cannot be checked against the capture")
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
    size = r["vidScreenSize"]
    if (size & 0xfff) != width or ((size >> 12) & 0xfff) != height:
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
    """differences of every chip's cfgVideoCtrl0 from cfg 7's table (empty = as
    modelled); a chip whose cfgVideoCtrl0 was NOT READ is a difference too"""
    out = []
    for c in range(4):
        r = chips[c] if c < len(chips) else None
        if not r or "cfgVideoCtrl0" not in r:
            out.append(f"chip {c}: cfgVideoCtrl0 was not read (a read that failed is never 'as modelled')")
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
        return [ident, ident, ident], "ASSUMED identity: no ramp recorded (no regs.json, or Glide loaded none)"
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


def feeder_shifted(buffers, kinds, dx, variant="floor", divide="floor", tables=None, axis=1):
    """the 'ghost' prediction: every filtered feeder's stream dx pixels late
    (+1) or early (-1) against its DAC chip (A5 broken) - along a line
    (axis 1) or a whole line late / early (axis 0, a vertical phase or tap
    error); the column / row the shift empties is undefined"""
    p, undef = scaled(buffers, kinds, variant)
    for c, k in enumerate(kinds):
        if k == "bilinear":
            p[c] = np.roll(p[c], dx, axis=axis)
    undef = undef.copy()
    if axis == 1:
        if dx > 0:
            undef[:, :dx] = True
        elif dx < 0:
            undef[:, dx:] = True
    else:
        if dx > 0:
            undef[:dx, :] = True
        elif dx < 0:
            undef[dx:, :] = True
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
# the run: sessions, identity, sets
# --------------------------------------------------------------------------- #

def attach_sessions(caps, regs_files):
    """each capture's own session - its cell's f<frame>_regs.json: the colour
    buffers, SSTH3_OVERLAYMODE, the master's vidProcCfg at the open, the gamma"""
    by_dir = {}
    for f, d in regs_files:
        if d.get("kind") == "regs":
            by_dir.setdefault(Path(f).resolve().parent, []).append((f, d))
    for c in caps:
        here = [(f, d) for f, d in by_dir.get(c.json_path.resolve().parent, [])
                if int(d.get("frame", -1)) == c.frame]
        if not here:
            continue
        f, d = here[0]
        sw = d.get("software") or {}
        chips = d.get("chip") or []
        at_open = ((chips[0] if chips else {}).get("at_open") or {}).get("vidProcCfg")
        c.session = {"regs": str(f), "n_col_buffers": sw.get("n_col_buffers"),
                     "overlaymode": sw.get("SSTH3_OVERLAYMODE"),
                     "master_vidproccfg_at_open": at_open, "doc": d}


def _prefers(cap, layout, c):
    """does this capture's stands_for name chip c of the layout (own:0 is stock's chip 0)"""
    sf = str(cap.stands_for or "")
    return sf == f"{layout}:{c}" or (layout == "stock" and c == 0 and sf in ("own", "own:0"))


def chip_sets(caps, frame, any_frame, a1=False):
    """{(layout, origin): [Capture x4]} of every complete set - by the aaCtrl
    field chip 0 carried, never by a name; one clip and LOD bias for all four
    (FX_GLIDE_AA_CLIP leaves row 0 / column 0 undrawn: a set mixing them is no
    one session's picture); where several captures carry one field (D7's
    qx_sharp_k3 and cfg6_A are both 04/04), the one whose stands_for names
    that chip of that layout. a1: the a1 cells' sets (SSTH3_OVERLAYMODE=-1)"""
    chips = [c for c in caps if c.is_chip and c.reg is not None and c.cfg == 7 and c.bpp == 32
             and c.is_a1 == a1]
    if not any_frame:
        chips = [c for c in chips if c.frame == frame]
    sets = {}
    for layout in FILTERS:
        for ll in (True, False):
            regs = layout_regs(layout, ll)
            best = None
            for variant in sorted({(c.aa_clip, c.lod) for c in chips}):
                got, named = [], 0
                for ci, want in enumerate(regs):
                    cand = sorted((c for c in chips if c.reg == want and c.lower_left == ll
                                   and (c.aa_clip, c.lod) == variant), key=lambda c: str(c.raw_path))
                    pref = [c for c in cand if _prefers(c, layout, ci)]
                    got.append((pref or cand or [None])[0])
                    named += bool(pref)
                if not all(got) or len({(c.width, c.height) for c in got}) != 1:
                    continue
                score = (named, variant[0] == LAYOUT_CLIP[layout], variant[1] == 0)
                if best is None or score > best[0]:
                    best = (score, got)
            if best:
                sets[(layout, ll)] = best[1]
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


def set_gamma(caps):
    """the CLUT of a capture set: its chip-0 cell's own recorded ramp (always the
    dumps' own, also when --regs supplies the scalers); said when the cells
    disagree or recorded none"""
    docs = [c.session.get("doc") for c in caps]
    have = [d for d in docs if d]
    tables, note = gamma_tables(have[0] if have else None)
    sigs = {json.dumps(d.get("gamma"), sort_keys=True) for d in have}
    if len(sigs) > 1:
        note += " - !! the cells' recorded gamma ramps DIFFER: chip 0's cell's is used"
    if len(have) < len(caps):
        note += f" - {len(caps) - len(have)} of {len(caps)} cell(s) recorded no regs.json"
    return tables, note


# --------------------------------------------------------------------------- #
# the checks
# --------------------------------------------------------------------------- #

def _clip_lod_text(k1, k2):
    names = (("aa_clip", 5), ("aaf_lod_quarters", 6), ("overlaymode", 7))
    return [f"{n} {k1[i]!r} vs {k2[i]!r}" for n, i in names if k1[i] != k2[i]]


def check_same_sample(caps, a, report):
    """V1/V2: captures with the same identity hold the same bytes; the same
    field under another clip / LOD bias is said NOT COMPARABLE (never a
    failure); the same sample at different frames is said not compared"""
    status = 0
    groups = {}
    for c in caps:
        if c.is_chip and c.reg is not None:
            groups.setdefault(c.ident(a.any_frame), []).append(c)
    for key, group in groups.items():
        group.sort(key=lambda c: str(c.raw_path))
        for other in group[1:]:
            same = other.raw == group[0].raw
            v = {"check": "V1/V2 same sample, same bytes", "a": str(group[0].raw_path),
                 "b": str(other.raw_path), "aactrl_field": list(key[0]), "aa_clip": key[5],
                 "aaf_lod_quarters": key[6], "pass": same}
            if not same and group[0].rgb is not None and other.rgb is not None:
                v.update(compare(other.rgb, group[0].rgb))
            report["validations"].append(v)
            if not same:
                status = 1
    fields = {}
    for key, group in groups.items():
        fields.setdefault((key[:5], key[8]), []).append((key, group[0]))
    for _, idents in fields.items():
        idents.sort(key=lambda kc: str(kc[1].raw_path))
        for k2, c2 in idents[1:]:
            k1, c1 = idents[0]
            what = _clip_lod_text(k1, k2)
            if not what or what[0].startswith("overlaymode") and len(what) == 1:
                continue            # an overlay-mode-only difference is the A1 check's
            report["validations"].append({
                "check": "V1/V2 same sample, same bytes", "aactrl_field": list(k1[0]), "a": str(c1.raw_path),
                "b": str(c2.raw_path), "pass": None,
                "why": f"NOT COMPARABLE - the same aaCtrl field, but {', '.join(what)}: a different rendering "
                       f"(FX_GLIDE_AA_CLIP leaves row 0 and column 0 undrawn), not a determinism failure"})
    if not a.any_frame:
        frames = {}
        for c in caps:
            if c.is_chip and c.reg is not None:
                frames.setdefault(c.ident(True), set()).add(c.frame)
        for key, fs in frames.items():
            if len(fs) > 1:
                report["validations"].append({
                    "check": "V1/V2 same sample, same bytes", "aactrl_field": list(key[0]), "pass": None,
                    "why": f"captures of this sample at frames {sorted(fs)}: NOT compared - the frame index "
                           f"differs between processes; --any-frame compares their bytes (V1 decides "
                           f"whether they are the same picture)"})
    return status


def _grads(g):
    gx = np.zeros_like(g)
    gy = np.zeros_like(g)
    gx[:, 1:-1] = (g[:, 2:] - g[:, :-2]) / 2
    gy[1:-1, :] = (g[2:, :] - g[:-2, :]) / 2
    return gx, gy


def _dilate(m, r):
    out = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            out |= np.roll(np.roll(m, dy, 0), dx, 1)
    return out


def displacement(a, b):
    """B(x) ~ A(x + d): the global shift (px; x right, y down) between two
    renders of one frame, by least squares on the luma gradients of the pixels
    AWAY from every edge - an aliased edge or a thin line jumps by whole pixels
    and would dominate. -> ((dx, dy), smooth pixels) or (None, n) when too few"""
    la, lb = luma(a), luma(b)
    gxa, gya = _grads(la)
    gxb, gyb = _grads(lb)
    strong = (np.hypot(gxa, gya) > EDGE_LEVEL) | (np.hypot(gxb, gyb) > EDGE_LEVEL) | \
        (np.abs(lb - la) > EDGE_LEVEL)
    m = ~_dilate(strong, 2)
    m[:2, :] = m[-2:, :] = False
    m[:, :2] = m[:, -2:] = False
    n = int(m.sum())
    if n < MIN_SMOOTH_PIXELS:
        return None, n
    gx, gy = (gxa + gxb)[m] / 2, (gya + gyb)[m] / 2
    it = (lb - la)[m]
    A = np.array([[gx @ gx, gx @ gy], [gx @ gy, gy @ gy]])
    if abs(np.linalg.det(A)) < 1e-9 * max(1.0, float(np.trace(A)) ** 2):
        return None, n
    d = np.linalg.solve(A, np.array([gx @ it, gy @ it]))
    return (float(d[0]), float(d[1])), n


def check_premise(caps, a, report):
    """V2b / V2c: the cfg 7 read IS chip 0's sample - captures of different
    chip-0 fields differ, and move by the field difference (the aggregate
    slope of the measured displacements against the fields', per axis)"""
    status = 0
    chips = [c for c in caps if c.is_chip and c.reg is not None and c.cfg == 7 and c.rgb is not None
             and not c.is_a1]
    groups = {}
    for c in sorted(chips, key=lambda c: str(c.raw_path)):
        k = (c.lower_left, c.width, c.height, c.aa_clip, c.lod, None if a.any_frame else c.frame)
        groups.setdefault(k, {}).setdefault(c.reg, c)       # one capture per field
    for k, byfield in groups.items():
        caps_ = list(byfield.values())
        if len(caps_) < 2:
            continue
        pairs = [(x, y) for i, x in enumerate(caps_) for y in caps_[i + 1:]]
        same = [[str(x.raw_path), str(y.raw_path), [list(x.reg), list(y.reg)]] for x, y in pairs if x.raw == y.raw]
        report["validations"].append({
            "check": "V2b different chip-0 fields give different frames (the read follows chip 0's sample)",
            "fields": [list(r) for r in byfield], "aa_clip": k[3], "pairs": len(pairs), "identical": same,
            "pass": not same,
            **({"why": "two different chip-0 fields gave the same bytes: the read is not chip 0's sample (another "
                       "chip's buffer?) or FX_GLIDE_AA4_OFFSET_X0/_Y0 never reached the chip"} if same else {})})
        if same:
            status = 1
        E, D, rows = [], [], []
        for x, y in pairs:
            sx = (s16(x.reg[0], False, x.lower_left), s16(x.reg[1], True, x.lower_left))
            sy = (s16(y.reg[0], False, y.lower_left), s16(y.reg[1], True, y.lower_left))
            e = ((sy[0] - sx[0]) / 16.0, (sy[1] - sx[1]) / 16.0)
            d, n = displacement(x.rgb, y.rgb)
            rows.append({"a": list(x.reg), "b": list(y.reg), "expected_px": list(e),
                         "measured_px": None if d is None else [round(d[0], 4), round(d[1], 4)], "smooth_pixels": n})
            if d is not None and (e[0] or e[1]):
                E.append(e)
                D.append(d)
        v = {"check": "V2c the frames move by the field difference (aggregate least-squares slope per axis)",
             "bound": f"slope in [{SLOPE_BOUND[0]}, {SLOPE_BOUND[1]}] on each axis the fields vary along, "
                      f"correlation > 0.5", "aa_clip": k[3], "pairs": rows, "slope": {}, "correlation": {}}
        if len(E) < 3:
            v.update({"pass": None, "why": f"{len(E)} pair(s) measurable (too few smooth pixels, or fields that do "
                                           f"not differ) - not decided"})
        else:
            E_, D_ = np.array(E), np.array(D)
            ok = True
            for ax, name in ((0, "x"), (1, "y")):
                ee = E_[:, ax] @ E_[:, ax]
                if ee == 0:
                    continue
                slope = float((D_[:, ax] @ E_[:, ax]) / ee)
                corr = float(np.corrcoef(D_[:, ax], E_[:, ax])[0, 1]) if np.std(D_[:, ax]) > 0 and \
                    np.std(E_[:, ax]) > 0 else 0.0
                v["slope"][name] = round(slope, 4)
                v["correlation"][name] = round(corr, 4)
                ok = ok and SLOPE_BOUND[0] <= slope <= SLOPE_BOUND[1] and corr > 0.5
            v["pass"] = ok
            if not ok:
                v["read_it"] = ("a slope near -1 on an axis: the field->screen convention (s16) is mirrored there; "
                                "near 0.5: the read is a merge of two chips, not chip 0's sample; near 0: the "
                                "frames do not follow chip 0's field")
                status = 1
        report["validations"].append(v)
    return status


def _filter_mode(v):
    if v is None:
        return None
    m = (reg16(v) >> 16) & 3
    return {0: "00 point", 1: "01 2x2 dither-subtract", 2: "10 4x1 dither-subtract", 3: "11 bilinear"}[m]


def check_a1(caps, a, report):
    """A1: the a1 cells (SSTH3_OVERLAYMODE=-1) render the same bytes as their
    stock twins - the overlay filter acts at scan-out only - so the a1 session's
    picture is exactly the model's, and A1 is the one difference between it and
    the stock session's (only an external capture can show that difference)"""
    a1 = [c for c in caps if c.is_chip and c.reg is not None and c.is_a1]
    if not a1:
        return 0
    status = 0
    stock = [c for c in caps if c.is_chip and c.reg is not None and not c.is_a1]
    for c1 in sorted(a1, key=lambda c: str(c.raw_path)):
        twins = sorted((c for c in stock if c.ident(a.any_frame)[:7] == c1.ident(a.any_frame)[:7]
                        and (a.any_frame or c.frame == c1.frame)), key=lambda c: str(c.raw_path))
        v = {"check": "A1 an a1 cell renders its stock twin's bytes (SSTH3_OVERLAYMODE changes the scan-out only)",
             "a1": str(c1.raw_path), "aactrl_field": list(c1.reg)}
        if not twins:
            v.update({"pass": None, "why": "no stock capture of this field with the same clip / LOD / frame"})
        else:
            same = twins[0].raw == c1.raw
            v.update({"stock": str(twins[0].raw_path), "pass": same})
            if not same:
                v.update(compare(c1.rgb, twins[0].rgb) if c1.rgb is not None and twins[0].rgb is not None else {})
                status = 1
        report["validations"].append(v)
    st = [c for c in stock if c.cfg == 7 and c.session.get("master_vidproccfg_at_open")]
    a1s = [c for c in a1 if c.session.get("master_vidproccfg_at_open")]
    report["a1"] = {
        "stock_session_master_filter": sorted({_filter_mode(c.session["master_vidproccfg_at_open"]) for c in st}),
        "a1_session_master_filter": sorted({_filter_mode(c.session["master_vidproccfg_at_open"]) for c in a1s}),
        "note": "the model treats the stock 2x2/4x1 modes as point (A1): predicted_stock is the a1 session's "
                "picture exactly; the stock session's differs from it only by what its filter mode does at "
                "scan-out - compare external captures of the two sessions (V6c) to settle A1"}
    return status


def check_consistency(caps, report):
    """NOT a validation: a cfg 7/8 read-back and its own process's chip file are
    two copies of one buffer (R6: never a merge check) - their files, nothing more"""
    status = 0
    for r in [c for c in caps if c.kind == "glide_readback" and c.cfg in (7, 8)]:
        for t in [c for c in caps if c.is_chip and c.json_path.parent == r.json_path.parent and c.frame == r.frame]:
            same = t.raw == r.raw
            report["validations"].append({
                "check": "file consistency: a cfg 7/8 read-back and its own chip file hold the same bytes "
                         "(two copies of one buffer - not a validation, R6)",
                "kind": "consistency", "readback": str(r.raw_path), "chip_file": str(t.raw_path), "pass": same})
            if not same:
                status = 1
    return status


def find_tgas(srcs):
    out = []
    for s in srcs:
        p = Path(s)
        if p.is_dir():
            out += sorted(x for x in p.rglob("*") if x.is_file() and x.suffix.lower() == ".tga")
    return out


def cell_readbacks(tga, readbacks):
    """the read-back(s) of the TGA's OWN cell: the nearest directory above the
    TGA that holds a glide_readback header (v56k_aa_round: <cell>/shot/*.tga
    beside <cell>/f<F>_glide_readback.json) -> ([Capture], that directory)"""
    d = Path(tga).resolve().parent
    while True:
        here = [r for r in readbacks if r.json_path.resolve().parent == d]
        if here or d.parent == d:
            return here, d
        d = d.parent


def check_v0(caps, a, report):
    """V0, per cell: the engine's own lossless TGA of the same lock vs the
    read-back of THAT cell - 0 differing channels"""
    from PIL import Image
    status, failed = 0, []
    readbacks = [c for c in caps if c.kind == "glide_readback" and c.rgb is not None]
    explicit = [Path(t) for t in (a.tga or [])]
    found = [] if a.no_tga_search else find_tgas(a.src)
    seen, covered = set(), set()
    for t in explicit + found:
        if t.resolve() in seen:
            continue
        seen.add(t.resolve())
        here, d = cell_readbacks(t, readbacks)
        v = {"check": "V0 the dump decodes what the engine read", "tga": str(t)}
        if not here:
            v.update({"pass": False if t in explicit else None,
                      "why": "no read-back in the TGA's own cell directory (or above it) - a TGA is never "
                             "compared with another cell's read-back"})
            if t in explicit:
                status, failed = 1, failed + [str(t)]
            report["validations"].append(v)
            continue
        if len(here) > 1:
            v.update({"pass": None, "cell": str(d),
                      "why": f"{len(here)} read-backs in this cell (RETRO_GLIDE_AA_DUMP_MAX > 1): which lock the "
                             f"engine's screenshot read cannot be told - not compared"})
            report["validations"].append(v)
            continue
        r = here[0]
        covered.add(r.json_path.resolve().parent)
        tga = np.array(Image.open(t).convert("RGB"))
        v.update({"cell": str(d), "capture": str(r.raw_path)})
        if tga.shape != r.rgb.shape:
            v.update({"pass": False, "why": f"the TGA is {tga.shape[1]}x{tga.shape[0]}, the read-back "
                                           f"{r.width}x{r.height}"})
        else:
            cmp = compare(r.rgb, tga)
            v.update({"pass": cmp["differing"] == 0, **cmp})
        if v["pass"] is False:
            status = 1
            failed.append(str(d))
        report["validations"].append(v)
    report["v0_not_run"] = sorted(str(r.json_path.parent) for r in readbacks
                                  if r.json_path.resolve().parent not in covered)
    if failed:
        report["untrusted"] = (f"V0 FAILED for {len(failed)} cell(s) ({', '.join(failed[:4])}"
                               f"{' ...' if len(failed) > 4 else ''}): the dump does not decode what the engine "
                               f"read, so nothing below rests on known inputs - every prediction is UNTRUSTED")
    return status


def check_v4(caps, regs_files, a, report, out):
    """V4, the stock merge check: a cfg 6 read-back vs the model of its read
    merge from cfg 7 captures of row 10's samples - same clip, LOD bias and
    colour-buffer count as the read-back's session (and frame, unless
    --any-frame); a mismatch is refused (not comparable), never compared"""
    status = 0
    for r in [c for c in caps if c.kind == "glide_readback" and c.cfg == 6 and c.rgb is not None]:
        chips7 = [c for c in caps if c.is_chip and c.cfg == 7 and c.rgb is not None and not c.is_a1
                  and (a.any_frame or c.frame == r.frame) and c.rgb.shape == r.rgb.shape]
        v = {"check": "V4 stock merge: cfg 6 read-back vs the model of its read merge",
             "readback": str(r.raw_path), "bound": f"one hypothesis with <= {a.tolerance} differing channels"}

        def pick(reg, idx):
            cand = sorted((c for c in chips7 if c.reg == reg), key=lambda c: str(c.raw_path))
            same = [c for c in cand if c.aa_clip == r.aa_clip and c.lod == r.lod]
            pref = [c for c in same if str(c.stands_for or "") == f"cfg6:{idx}"]
            return (pref or same or [None])[0], cand

        A, candA = pick(CFG6_REGS[0], 0)
        B, candB = pick(CFG6_REGS[1], 1)
        if not A or not B:
            if (candA and not A) or (candB and not B):
                c = (candA if not A else candB)[0]
                why = (f"NOT COMPARABLE - row 10's sample was captured with aa_clip {c.aa_clip} / LOD {c.lod}, the "
                       f"read-back's session ran aa_clip {r.aa_clip} / LOD {r.lod}")
            else:
                why = ("no cfg 7 capture of row 10's sample A (04/04) and B (0c/0c) at this frame - run the cfg6:0 / "
                       "cfg6:1 cells")
            v.update({"pass": None, "why": why})
            report["validations"].append(v)
            continue
        v.update({"a": str(A.raw_path), "b": str(B.raw_path)})
        ncb = {"readback": r.session.get("n_col_buffers"), "a": A.session.get("n_col_buffers"),
               "b": B.session.get("n_col_buffers")}
        v["n_col_buffers"] = ncb
        v["frames"] = {"readback": r.frame, "a": A.frame, "b": B.frame}
        if any(x is None for x in ncb.values()):
            v.update({"pass": None, "why": "a session recorded no colour-buffer count (no regs.json beside it): "
                                           "whether the screenshots read the same demo frame is unknown - not "
                                           "compared"})
            report["validations"].append(v)
            continue
        if len(set(ncb.values())) > 1:
            v.update({"pass": None, "why": f"NOT COMPARABLE - the sessions ran different colour-buffer counts {ncb}: "
                                           f"Quake III's screenshot reads frame N-2 or N-3 depending on it, so the "
                                           f"read-back is another demo frame than A'/B'"})
            report["validations"].append(v)
            continue
        if len({r.frame, A.frame, B.frame}) > 1:
            v["note"] = (f"the frame indices differ ({v['frames']}) - compared only because --any-frame was given: "
                         f"V1 must show those frames are one picture")
        v["hypotheses"] = {}
        best = None
        for hyp in ("floor", "round"):
            cmp = compare(cfg6_read(A.rgb, B.rgb, hyp), r.rgb)
            v["hypotheses"][hyp] = cmp
            if best is None or cmp["differing"] < v["hypotheses"][best]["differing"]:
                best = hyp
        v["best"] = best
        v["pass"] = v["hypotheses"][best]["differing"] <= a.tolerance
        if not v["pass"]:
            diff = np.abs(cfg6_read(A.rgb, B.rgb, best).astype(np.int64) - r.rgb).sum(axis=2) > 0
            rows = np.nonzero(diff.any(axis=1))[0]
            sw = (r.session.get("doc") or {}).get("software") or {}
            band = int(sw.get("sli_band_height") or 32)
            v["band_height"] = band
            v["mismatch_rows"] = int(len(rows))
            v["mismatch_band0_rows"] = int(sum(1 for y in rows if (y // band) % 2 == 0))
            v["mismatch_band1_rows"] = int(sum(1 for y in rows if (y // band) % 2 == 1))
            v["read_the_map"] = ("only band-1 lines: chips 2/3; only at edges: sample positions; +-1 at odd "
                                 "sums everywhere: the other rounding; scattered: back to V1 (determinism)")
            save_png(out / "v4_mismatch.png", np.repeat((diff * 255).astype(np.uint8)[:, :, None], 3, axis=2))
            status = 1
        report["validations"].append(v)
    return status


# --------------------------------------------------------------------------- #
# the run
# --------------------------------------------------------------------------- #

def run(a):
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    caps, regs_files, errors = gather(a.src)
    attach_sessions(caps, regs_files)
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

    status = max(status, check_v0(caps, a, report))
    status = max(status, check_same_sample(caps, a, report))
    status = max(status, check_premise(caps, a, report))
    status = max(status, check_a1(caps, a, report))
    status = max(status, check_consistency(caps, report))
    status = max(status, check_v4(caps, regs_files, a, report, out))

    # ---- reconstruction
    frame = a.frame if a.frame is not None else pick_frame(caps)
    sets = chip_sets(caps, frame, a.any_frame) if frame is not None else {}
    report["frame"] = frame
    report["complete_sets"] = {f"{k[0]} ({'lower' if k[1] else 'upper'}-left)": [str(c.raw_path) for c in v]
                               for k, v in sets.items()}
    regs_path, regs_doc = regs_for(regs_files, a.regs, frame)
    report["scaler_regs"] = str(regs_path) if regs_path else None
    wanted = list(FILTERS) + ["as-dumped"] if a.filter == "all" else [a.filter]
    if not sets:
        report["reconstructions"]["none"] = ("no complete cfg 7 set of four chip samples at this frame "
                                             "(stock: fields 06/02 0a/0e 02/0a 0e/06; Q4: the tables') with one "
                                             "clip and LOD bias: nothing to rebuild")
    built = {}                     # filter -> (image, mask, the capture set)
    for f in wanted:
        try:
            rec = reconstruct_one(f, sets, regs_doc, a, out, report.get("untrusted"))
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

    # ---- the verdict: only a check that PASSED or FAILED counts
    real = [v for v in report["validations"] if v.get("kind", "validation") == "validation"]
    ran = [v for v in real if v.get("pass") in (True, False)]
    failed = [v for v in ran if v["pass"] is False]
    report["validated"] = sorted({v["check"].split(" ")[0] for v in ran if v["pass"] is True})
    report["not_decided"] = len(real) - len(ran)
    if report["verdict"] is None:
        refusals = [f"{k}: {v['refused']}" for k, v in report["reconstructions"].items()
                    if isinstance(v, dict) and "refused" in v]
        if failed:
            status = max(status, 1)
        if status == 2:
            report["verdict"] = ("REFUSED - " + ("; ".join(refusals) or "the inputs") +
                                 (" - and FAILED: " + "; ".join(sorted({v["check"] for v in failed}))
                                  if failed else ""))
        elif status == 1:
            report["verdict"] = ("FAILED - " + "; ".join(sorted({v["check"] for v in failed})) if failed
                                 else "FAILED - a file consistency check")
            if report.get("untrusted"):
                report["verdict"] += " - UNTRUSTED: V0 failed"
        elif not ran and not built:
            status = 2
            report["verdict"] = ("NOTHING VALIDATED - nothing to rebuild and no check passed or failed "
                                 f"({report['not_decided']} not decided: see each one's 'why')")
        elif not ran:
            report["verdict"] = ("OK - PREDICTIONS ONLY: no check passed or failed (V0, V1/V2, V2b/V2c, A1, V4 "
                                 f"- {report['not_decided']} not decided)")
        else:
            report["verdict"] = "OK - validated: " + ", ".join(report["validated"])
    report["exit"] = status
    (out / "report.json").write_text(json.dumps(report, indent=1, default=str))
    print(json.dumps({"verdict": report["verdict"], "exit": status, "frame": frame,
                      "sets": list(report["complete_sets"]),
                      "validations": [{k: v.get(k) for k in ("check", "pass", "best")} for v in report["validations"]],
                      "reconstructions": {k: (v.get("label") if isinstance(v, dict) else v)
                                          for k, v in report["reconstructions"].items()},
                      "report": str(out / "report.json")}, indent=1, default=str))
    return status


def reconstruct_one(f, sets, regs_doc, a, out, untrusted=None):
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
        decoded = [decode_scaler(r, size.width, size.height, c) for c, r in enumerate(regs[:4])]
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
        merge_diffs = check_merge(regs)
        if merge_diffs:
            raise Refused("as-dumped: the merge registers are not cfg 7's table - " + "; ".join(merge_diffs))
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
    tables, gamma_note = set_gamma(caps)
    m, undef = monitor([c.rgb for c in caps], kinds, a.variant, a.divide, tables)
    aa_clip = any(c.aa_clip for c in caps)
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
        for name, (img, u) in (
                ("not_latched", monitor(bufs, ["point"] * 4, a.variant, a.divide, tables)),
                ("feeder+1", feeder_shifted(bufs, kinds, 1, a.variant, a.divide, tables)),
                ("feeder-1", feeder_shifted(bufs, kinds, -1, a.variant, a.divide, tables)),
                ("feeder_dy+1", feeder_shifted(bufs, kinds, 1, a.variant, a.divide, tables, axis=0)),
                ("feeder_dy-1", feeder_shifted(bufs, kinds, -1, a.variant, a.divide, tables, axis=0))):
            alt_png = f"predicted_{f}_{name}.png"
            save_png(out / alt_png, img)
            alts[name] = {"png": alt_png, "vs_acting": compare(img, m, mask & ~u)}
    pos = [(s16(c.reg[0], False, ll), s16(c.reg[1], True, ll)) for c in caps]
    taps = kernel_taps(pos, kinds)
    cx = sum(x * w for x, y, w in taps)
    cy = sum(y * w for x, y, w in taps)
    assumptions = ["A2", "A3", "A4"] + (["A5"] if "bilinear" in kinds else []) + \
        (["A1"] if any("A1" in s for s in scal) or f != "as-dumped" else [])
    label = LABEL + ("; " + UNVERIFIED if "bilinear" in kinds else "") + \
        (" - UNTRUSTED: V0 failed (the dump did not decode what the engine read)" if untrusted else "")
    rep = {"label": label, "png": png, "mask": f"mask_{f}.npy", "layout": layout,
           "buffers_carry": key[0], "matched_positions": matched,
           "origin": "lower-left" if ll else "upper-left", "variant": a.variant, "divide": a.divide,
           "aa_clip": aa_clip, "aaf_lod_quarters": caps[0].lod, "gamma": gamma_note,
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
    ap.add_argument("--regs", default=None,
                    help="the SCALER registers for as-dumped: a dump regs.json or `vcrctl aafilter` JSON "
                         "(the gamma stays the dumps' own)")
    ap.add_argument("--tga", action="append", default=[],
                    help="an engine TGA for V0 beyond those found under the sources - compared only with the "
                         "read-back of its own cell directory (the nearest one above it)")
    ap.add_argument("--no-tga-search", action="store_true",
                    help="do not look for the cells' TGAs under the sources (V0 then runs for --tga only)")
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
