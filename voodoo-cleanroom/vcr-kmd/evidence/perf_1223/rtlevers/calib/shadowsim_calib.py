#!/usr/bin/env python3
"""shadowsim_calib.py - a CALIBRATED COPY of perf_1222/shadowsim/shadowsim.py (md5
4996dc6ffbd1d35912a298a9d4b39347, 2026-12-23), made by perf_1223/rtlevers/calib. The original is not
touched. What this copy changes, all marked "CALIB" in the code, every default reproducing the
original exactly:
 - ShadowParams gains lead_post (the bytes a fence leaves posted beyond the CPU: a fence waits until
   the backlog is no more than that), call_cycles (a copy call's fixed CPU cost: every drain, every
   forced copy and every site that copies pays it), hook_cut (cycles taken out of the timeline at
   every session: the trace's own hook, so the replay is of an untraced run), cap_keep (None: the
   design's cap, copy down to cap - L; 0: P1 as built, copy the whole backlog) and fence_sync (a
   fence after every drain that moved bytes, as P1's _grShadowDrain does).
 - After the review (2026-12-23): ShadowParams gains min_copy (a site copies only when it can move at
   least that many bytes; 0 = the original rule), and model_shadow counts its copy calls by kind
   (n_trickled, n_icd, n_forced, n_drained, n_through, n_unlock_drained per frame).
 - model_p1: a replay of P1 AS BUILT (fork 7b4d28e): mode 2 (copies only at the cap, keep 0, and at
   the sync points) and mode 3 (a drain and a fence at every packet end), on the trace's timeline.
 - model_off: the TODAY model replayed on the same shifted timeline (with the hook cut), so a P1 or
   P3 replay can be compared with a modelled untraced frame and not only with the traced one.
 - main: --lead-post, --call-cycles, --hook-cut (cycles, or "trace" for the trace's own hook), --cap-keep,
   --fence-sync and (after the review) --min-copy set those fields for the P2/P3 report; any of them marks the costs UNMEASURED
   (calibrated). The P1 replays and the fits are driven by calib.py, not by this command line.
   CAUTION: the report's "% rate" is against the TRACED frame, hook included. With --hook-cut the
   shadow frame is an untraced one, so that rate is too high by about the hook's share (RtCW: 0.236 ms,
   about 2.4 %). Compare the printed frame ms with calib.py's baselines (calib.txt) instead.
Below is the original docstring.

shadowsim.py - the shadow-FIFO simulator for P0 of the h5 Glide shadow FIFO (clean-room lane, V5 6000).

STARTED AS A COPY of voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094l_fifostat/fifosim.py,
md5 2aab847458db74a9ed25c959541d44a7 (2026-12-22). That file belongs to the armed FIFOSTAT step and is
not touched; its reader, TODAY model and self-check, and DESIGN (b) are kept here unchanged (its own
description follows below), and `shadowsim.py fifosim ...` still runs its command line as it was.

What this file adds is sec. 7.4 "What P0 adds" of voodoo-cleanroom/docs/research/v5-1222/
shadow-fifo.md (the specification), on the same replay of the trace's own timeline:

 1. ICD site sets for P3, beside P2's sites at every room check (session start):
      sparse  - three sites in the ICD's stretch of each gap (the pipeline's start, between its
                stages, before the grDrawVertexArray chunk); the next room check is the fourth;
                each copies at most one lead;
      spread  - virtual sites every 2, 4 and 8 us over the ICD's stretch of each gap;
      marks   - sites where the trace has mark records (a grFifoStatMarkExt the ICD would call).
                The a23e3d1 format has NO mark record: such a trace reports "no marks in this
                trace" and the marks placement is not predicted - never silently replaced.
    The ICD's stretch of a gap is its LAST part, just before the next Glide burst (sec. 5.4's
    diagram) [I]; its length is the ICD's share of the frame (a profile number: --icd-frac, default
    from sec. 7.2's table by the trace's exe) spread over the frame's gaps in proportion to their
    length [I]. The frame's first stretch (the game's logic, before the first Glide call) holds no
    ICD work [I, sec. 5.4] and nothing to copy (the swap ended drained, sec. 7.1).
 2. the cap (sec. 5.3): a room check that finds more than `cap` bytes pending copies down to
    cap - L, stalling as needed; the packet it reserved room for is then written into the mirror.
    A cap that breaks one of sec. 5.3's two limits makes a mirror kind's go/no-go INVALID (below).
 3. the lock window's write-through (sec. 4.1, 4.2): while lfbLockCount != 0, every session END
    drains everything pending. The count follows the trace's grLfbLock / grLfbUnlock records the
    way glfb.c keeps it: a lock that succeeded adds one at its end; an unlock that succeeded takes
    one away at its end; and the call's OWN packets are written with the count at 0 - a nested
    lock's, an unlock's, and a region read's or write's (grLfbReadRegion / grLfbWriteRegion go
    through _grLfbLock / _grLfbUnlock and write no packet between them), so none of those is
    written through.
 4. grLfbUnlock as a drain point, at its entry and its end (sec. 4.2). An idle lock's own last
    drain comes before its idle read (sec. 4.2: "right before :1879"), so the read waits for it.
 5. the mirror's costs as parameters: the cache-miss cost per byte written into the mirror (plain:
    a 1 MB ring, every line missing; aliased: a 64 KB section mapped 16 times), the copy-out's
    issue rate, a site check's cost and a per-packet cost. The defaults are sec. 7.2's estimates
    [I] and every report marks them UNMEASURED until --costs gives the ring-cost step's
    measurements (perf_1222/ringcost/). A --costs file counts as MEASURED only when it says
    "measured": true, gives site_cycles, and was measured at the trace's own TSC rate (within 2 %);
    anything else is UNMEASURED and the report says why.
 Also [I], each with a switch to turn it off: MakeRoom's stall loop drains at its entry, the copy
 running inside the measured wait (sec. 4.2); a read of the card waits for the bytes the mirror has
 copied (the TODAY model's PCI-ordering clamp, seen from the other side); a site copies whole
 64-byte lines up to the policy's lead (896 B) and its slice (896 B) (sec. 5.2).

Each prediction is a frame-time change against the measured frames AND a frame-RATE change
(9.45 / (9.45 - net) - 1, sec. 7.1), for P2 (Glide sites) and for P3 under each placement, for a
plain and an aliased mirror. Every one carries the self-check's verdict: TODAY must reproduce the
measured stall within the tolerance, or the prediction is UNVERIFIED (FAIL, NOTHING TO CHECK and NO
FRAMES alike). The sec. 7.4 go/no-go is then evaluated for each mirror kind and printed: GO when
marks predict >= +3 %, or, with no marks, when sparse does; a spread-only +3 % means RECORD THE MARKS
FIRST; otherwise NO-GO. NO DECISION when the placement the rule decides on was not predicted (no ICD
share and no marks; a trace with marks but --placements without marks; no marks and no sparse).
INVALID for a kind whose cap breaks a sec. 5.3 limit: an aliased mirror when cap + the largest
packet >= 64 KB, both kinds when cap + 2 x the largest packet >= the FIFO - 32 (and with --no-cap);
an INVALID kind never decides the overall. The overall - the best kind's decision - carries that
kind's tags (PROVISIONAL, UNVERIFIED, information only), in the JSON and on the printed line. The
rule is RtCW's; for another title it is printed as information.

Usage:
  shadowsim.py TRACE.bin [--icd-frac F] [--cap 16384] [--costs COSTS.json | --cost-preset mid]
                         [--placements sparse,spread,marks] [--spread-us 2,4,8] [--json OUT]
                         [--csv OUT] [fifosim's --bus-mbps --lead --tol --frame-tol --fit
                         --subtract-hooks] [--no-cap --no-lock-wt --no-unlock-drain --no-mr-drain
                         --no-read-wait] [--mark-type 14|15] ...
  shadowsim.py fifosim TRACE.bin [fifosim.py's options]   (fifosim.py's own report, unchanged)

--csv writes one row a frame, and on every row the self-check's verdict (`selfcheck`) and whether
the costs were measured (`costs`: MEASURED or UNMEASURED), so a row read alone still says both.
--mark-type must be a type a23e3d1 does not define (14 or 15: the type is 4 bits); 0-13 are refused.

Exit status: 0 the trace was read and modelled and the self-check did not FAIL; 1 the self-check
FAILED (the predictions are printed, marked UNVERIFIED); 2 the trace could not be read, no frame
could be modelled, or an argument is wrong.

---- fifosim.py's own description (unchanged) ----

fifosim.py - read an FX_GLIDE_FIFOSTAT trace and model the FIFO write stall (clean-room lane).

The trace comes from OUR h5 Glide's measurement build retro3dfx-094l-fifostat (fork
voidsstr/retro3dfx-glide; format: that branch's glide3x/h5/glide3/src/h5fifostat.h). On the V5 6000
(.124) the card cannot bus-master: every command crosses PCI as the CPU's write-combined stores at
about 230 MB/s, and the CPU runs only about 940 B ahead of the bus (perf_1221/overlap2). A FIFO
write SESSION (one room check and the packet it reserved room for) that writes into a full
write-combining path stalls in its stores. The trace gives every session's start, duration and
bytes for a window of frames, the sync points (grFinish, grSstStatus, LFB, swaps) and MakeRoom's
polls.

Two models, both replayed against the trace's own timeline (the measured gaps between sessions are
kept: they are the game's and Glide's other work):

TODAY - the write-combined path as it is, as a SELF-CHECK. A session's intrinsic cost is
    I(B) = a + c*B cycles, fitted only on sessions that cannot have stalled (the bus idle at their
    start, B <= L). Its measured stall is dur - I(B) - delta, SIGNED, where delta is the clean
    sessions' mean residual: timing noise then sums to about zero, where max(0, dur - I(B)) kept
    its positive half on every session and read a stall-free trace as stalled. The model runs a
    bus at R bytes/s:
      T'  = max(T_bus, s) + B/R              the bus finishes this session's bytes
      e   = max(s + I(B), T' - L/R)          the CPU may be at most L bytes ahead
      model stall = e - (s + I(B));  T_bus = T'
    The replay is closed-loop: every session starts at its MEASURED start, so an error in one
    session's modelled stall does not shift the ones after it.
    A read of the card (a MakeRoom poll, grSstStatus, grSstIsBusy, grFinish, GR_PENDING, an idle
    grLfbLock, grLfbReadRegion, the swap's pending-swap reads) cannot complete before the posted
    writes ahead of it (PCI ordering), so T_bus is clamped to its end; the clamps are counted. The
    swap's reads end at its record's t + a: the build (v2) times a from the swap's entry. The
    model must reproduce the measured stall, in total AND frame by frame:
      |sum(model) - sum(measured)| <= tol * sum(measured)
      sum over frames |model - measured| <= frame_tol * sum(measured)   (frame_tol: 2 * tol)
    over the usable frames, or the verdict is FAIL and design (b)'s numbers are marked UNVERIFIED.
    (A model that puts the stall in the wrong frames matches the total and fails the second.
    The per-frame correlation r is reported, not judged: frames that are alike make it noise.)

DESIGN (b) - a cached shadow buffer. Packets are built in cached memory (cost: I(B) + delta, the
    measured stall removed, signed as above); at every session start up to min(slice, pending, L - Q) bytes are copied into
    the real FIFO (Q: the bus backlog, draining at R), which never stalls; at every sync point and
    swap everything pending is copied, stalling (Q + pending - L)/R when it does not fit. Copies
    cost bytes/copy-rate of CPU time, and every session start pays a fixed bookkeeping cost. The
    frame time is the measured frame - today's stall + (b)'s stall + (b)'s copies and bookkeeping.
    What it does NOT model [inferred, said in every report]: MakeRoom's waits are kept as measured
    (they wait for the card's command FIFO - the GPU - not for the bus); the GPU's own finish after
    the last byte is the same as today; the trace's own hook cost is in the measured gaps -
    --subtract-hooks takes it out of the FRAME TIMES only: both models still run on the traced
    timeline, the hooks' time between sessions included, so their stalls are the traced run's.

Usage:
  fifosim.py TRACE.bin [--bus-mbps 230] [--lead 940] [--slice 1024[,4096,...]] [--copy-mbps 2000]
                       [--trickle-cycles N] [--tol 0.25] [--frame-tol 0.5] [--fit] [--subtract-hooks]
                       [--csv FRAMES.csv] [--json SUMMARY.json] [--quiet]

Exit status: 0 the trace was read and modelled and the self-check did not FAIL; 1 the self-check
FAILED; 2 the trace could not be read or no frame could be modelled. A trace whose stall is too
small to check (under 1 % of the frame time) is "NOTHING TO CHECK", exit 0, and says so.
"""
import argparse
import bisect
import json
import math
import struct
import sys

MAGIC = b"H5FIFOST"
VERSION = 1
HEADER_BYTES = 256
REC_BYTES = 16
FRAME_BYTES = 216
FILE_BYTES = 64
BUILD_PREFIX = "retro3dfx-094l-fifostat"
# the C triangle-setup build this reader models (a23e3d1 on): v1 timed the swap's a from its loop
BUILD_C = BUILD_PREFIX + " h5 glide3x c-trisetup v2"

# record types (h5fifostat.h H5FS_T_*)
T_SESSION, T_MAKEROOM, T_SWAP, T_FINISH, T_STATUS, T_ISBUSY = 0, 1, 2, 3, 4, 5
T_LFBLOCK, T_LFBUNLOCK, T_PENDING, T_FLUSH, T_OPEN, T_CLOSE = 6, 7, 8, 9, 10, 11
T_LFBREAD, T_LFBWRITE = 12, 13
TYPE_NAMES = {T_SESSION: "session", T_MAKEROOM: "makeroom", T_SWAP: "swap", T_FINISH: "finish",
              T_STATUS: "status", T_ISBUSY: "isbusy", T_LFBLOCK: "lfblock", T_LFBUNLOCK: "lfbunlock",
              T_PENDING: "pending", T_FLUSH: "flush", T_OPEN: "open", T_CLOSE: "close",
              T_LFBREAD: "lfbread", T_LFBWRITE: "lfbwrite"}
# flags
F_NOEND, F_MAKEROOM, F_FENCE, F_NESTED = 0x1, 0x2, 0x4, 0x8
# frame marks
M_OPEN, M_CLOSE, M_PARTIAL, M_WINDOW, M_WRITE = 0x01, 0x02, 0x04, 0x08, 0x10
# header flags
H_CTRISETUP, H_WINDOW_DONE, H_AT_DETACH, H_AT_WINDOW, H_AT_CLOSE, H_PARTIAL_ROW = 1, 2, 4, 8, 16, 32
GR_LFB_NOIDLE = 0x10

# events after which the card was read (PCI ordering: the read waits for the posted writes)
READS = (T_MAKEROOM, T_STATUS, T_ISBUSY, T_FINISH, T_PENDING, T_LFBREAD)
# events at which design (b) copies everything pending into the FIFO
DRAINS = (T_SWAP, T_FINISH, T_STATUS, T_ISBUSY, T_PENDING, T_LFBLOCK, T_LFBREAD, T_LFBWRITE, T_FLUSH)

ROW_FIELDS = ("t0_lo", "t0_hi", "cycles", "sessions", "bytes", "sess_cycles", "fifo_bytes", "noend",
              "empty", "idle_ends", "mr_calls", "mr_waits", "mr_wait_cycles", "mr_polls", "fences",
              "wraps", "rec_first", "rec_n", "rec_dropped", "ev_dropped", "ev_nested", "marks")
HEADER_FIELDS = (  # (name, offset, struct format)
    ("version", 8, "<I"), ("header_bytes", 12, "<I"), ("rec_bytes", 16, "<I"), ("frame_bytes", 20, "<I"),
    ("file_bytes", 24, "<I"), ("nfiles", 28, "<I"), ("first", 32, "<I"), ("count", 36, "<I"),
    ("rec_n", 40, "<I"), ("rec_cap", 44, "<I"), ("rec_dropped", 48, "<I"), ("rows", 52, "<I"),
    ("frames_seen", 56, "<I"), ("frames_lost", 60, "<I"), ("ev_cap", 64, "<I"), ("flags", 68, "<I"),
    ("tsc_hz", 72, "<Q"), ("hook_cycles", 80, "<I"), ("rdtsc_cycles", 84, "<I"), ("fifo_bytes", 88, "<I"),
    ("chips", 92, "<I"), ("width", 96, "<I"), ("height", 100, "<I"), ("bpp", 104, "<I"), ("aa", 108, "<I"),
    ("fence_limit", 112, "<I"), ("pid", 116, "<I"), ("writes", 120, "<I"), ("opens", 124, "<I"))


class TraceError(Exception):
    pass


def _cstr(b):
    return b.split(b"\0", 1)[0].decode("latin-1")


class Trace:
    """A parsed FX_GLIDE_FIFOSTAT file. h: header dict; files: the room-check source files;
    rows: one dict per frame row; recs: (t, dur, a, info) tuples. Row i is frame i - the writer
    stores rows in order until its table is full and then only counts frames_lost - except a
    PARTIAL last row (H_PARTIAL_ROW): the frame the trace ended in, frames_seen - 1."""

    def __init__(self, data, name="<bytes>"):
        self.name = name
        if len(data) < HEADER_BYTES:
            raise TraceError(f"{name}: {len(data)} bytes - shorter than the {HEADER_BYTES}-byte header")
        if data[:8] != MAGIC:
            raise TraceError(f"{name}: no {MAGIC.decode()} magic - not an FX_GLIDE_FIFOSTAT trace")
        h = {k: struct.unpack_from(f, data, o)[0] for k, o, f in HEADER_FIELDS}
        h["build"] = _cstr(data[128:192])
        h["exe"] = _cstr(data[192:256])
        if h["version"] != VERSION:
            raise TraceError(f"{name}: format version {h['version']}, this reader knows {VERSION}")
        sizes = (h["header_bytes"], h["rec_bytes"], h["frame_bytes"], h["file_bytes"])
        if sizes != (HEADER_BYTES, REC_BYTES, FRAME_BYTES, FILE_BYTES):
            raise TraceError(f"{name}: layout sizes {sizes} are not {HEADER_BYTES, REC_BYTES, FRAME_BYTES, FILE_BYTES}")
        want = HEADER_BYTES + h["nfiles"] * FILE_BYTES + h["rows"] * FRAME_BYTES + h["rec_n"] * REC_BYTES
        if len(data) != want:
            raise TraceError(f"{name}: {len(data)} bytes, the header describes {want} - truncated or torn")
        if h["frames_seen"] != h["rows"] + h["frames_lost"]:
            raise TraceError(f"{name}: frames seen {h['frames_seen']} is not rows {h['rows']} + lost "
                             f"{h['frames_lost']} - the frames cannot be numbered")
        self.h = h
        o = HEADER_BYTES
        self.files = [_cstr(data[o + i * FILE_BYTES:o + (i + 1) * FILE_BYTES]) for i in range(h["nfiles"])]
        o += h["nfiles"] * FILE_BYTES
        self.rows = []
        for i, v in enumerate(struct.iter_unpack("<54I", data[o:o + h["rows"] * FRAME_BYTES])):
            r = dict(zip(ROW_FIELDS, v[:22]))
            r["ev_n"] = list(v[22:38])
            r["ev_cycles"] = list(v[38:54])
            r["t0"] = r["t0_lo"] | (r["t0_hi"] << 32)
            r["frame"] = i
            self.rows.append(r)
        if self.rows and h["flags"] & H_PARTIAL_ROW:
            self.rows[-1]["frame"] = h["frames_seen"] - 1     # after any frames the full table lost
        o += h["rows"] * FRAME_BYTES
        self.recs = list(struct.iter_unpack("<4I", data[o:o + h["rec_n"] * REC_BYTES]))
        for r in self.rows:
            if r["rec_first"] + r["rec_n"] > len(self.recs):
                raise TraceError(f"{name}: frame {r['frame']} names records past the end of the file")

    @classmethod
    def load(cls, path):
        with open(path, "rb") as f:
            return cls(f.read(), str(path))

    def records(self, row):
        return self.recs[row["rec_first"]:row["rec_first"] + row["rec_n"]]


def rtype(info):
    return info >> 28


def rflags(info):
    return (info >> 24) & 0xF


def site(trace, info):
    """the room check's source file and line of a session record"""
    fi, line = (info >> 16) & 0xFF, info & 0xFFFF
    return (trace.files[fi - 1] if 0 < fi <= len(trace.files) else "?"), line


def usable(trace, row):
    """None when the frame can be modelled, else why not. A frame is refused when its records are
    incomplete (a full buffer, the per-type event cap) or its time holds something that is not the
    game (the file write, an open or close, the trace's end)."""
    m = row["marks"]
    if not m & M_WINDOW:
        return "outside the record window"
    if m & M_PARTIAL:
        return "PARTIAL: the trace ended inside it"
    if m & M_WRITE:
        return "WRITE: the trace file was written during it"
    if m & (M_OPEN | M_CLOSE):
        return "OPEN/CLOSE: a mode set is in it"
    if row["rec_dropped"]:
        return f"{row['rec_dropped']} records dropped (buffer full)"
    if row["ev_dropped"]:
        return f"{row['ev_dropped']} events over the per-type cap"
    return None


class Params:
    def __init__(self, hz, bus_mbps=230.0, lead=940.0, slice_bytes=1024.0, copy_mbps=2000.0,
                 trickle_cycles=None, hook_cycles=0):
        if hz <= 0:
            raise TraceError("the trace has no TSC rate (tsc_hz 0)")
        self.hz = float(hz)
        self.bus_mbps = float(bus_mbps)
        self.R = bus_mbps * 1e6 / self.hz            # bytes per cycle
        self.L = float(lead)
        self.slice = float(slice_bytes)
        self.C = copy_mbps * 1e6 / self.hz            # bytes per cycle
        self.copy_mbps = float(copy_mbps)
        self.trickle = float(trickle_cycles if trickle_cycles is not None else 0)
        self.hook = float(hook_cycles)

    def ms(self, cycles):
        return cycles * 1000.0 / self.hz


def _items(trace, row):
    """the frame's records in absolute time, sorted: ('s', start, dur, bytes, noend) for sessions,
    ('r', end) for reads of the card, ('es', start, type) and ('ee', end, type) for the start and end
    of an event at which design (b) drains."""
    t0 = row["t0"]
    out = []
    for t, dur, a, info in trace.records(row):
        ty, fl = rtype(info), rflags(info)
        ts = t0 + t
        if ty == T_SESSION:
            out.append((ts, 1, ("s", ts, dur, a, bool(fl & F_NOEND))))
            continue
        if ty == T_SWAP:
            # the pending-swap throttle reads the FIFO pointers; `a` is the cycles from the swap's
            # entry (its t) to the return of the last of those reads (the v2 build)
            out.append((ts + a, 0, ("r", ts + a)))
        elif ty == T_LFBLOCK:
            if not (a & GR_LFB_NOIDLE):
                out.append((ts + dur, 0, ("r", ts + dur)))
        elif ty in READS:
            out.append((ts + dur, 0, ("r", ts + dur)))
        if ty in DRAINS:
            out.append((ts, 2, ("es", ts, ty)))
            out.append((ts + dur, 3, ("ee", ts + dur, ty)))
    out.sort(key=lambda x: (x[0], x[1]))
    return [x[2] for x in out]


def clean_points(trace, rows, P):
    """(bytes, dur) of the sessions that cannot have stalled: B <= L, and the previous session ended
    at least L/R before this one started (its backlog, at most L, had drained), the previous one not
    NOEND"""
    drain = P.L / P.R
    pts = []
    for row in rows:
        prev_end = None
        prev_noend = True
        for t, dur, a, info in trace.records(row):
            if rtype(info) != T_SESSION:
                continue
            s = row["t0"] + t
            noend = bool(rflags(info) & F_NOEND)
            if (not noend and prev_end is not None and not prev_noend and a <= P.L
                    and s - prev_end >= drain):
                pts.append((a, dur))
            prev_end = s + dur
            prev_noend = noend
    return pts


def fit_intrinsic(trace, rows, P, min_clean=30):
    """I(B) = a + c*B from the clean sessions (clean_points). Robust: the median duration per
    byte-size bin, then a line weighted by the bins' counts. delta: the clean sessions' MEAN
    residual dur - I(B) - what an unstalled session's timing noise adds on average, taken out of
    every session's measured stall so that noise sums to about zero. Returns (a, c, n_clean, delta)."""
    pts = clean_points(trace, rows, P)
    if len(pts) < min_clean:
        raise TraceError(f"only {len(pts)} sessions certainly not stalled (need {min_clean}): "
                         "the intrinsic cost cannot be fitted")
    bins = {}
    for b, d in pts:
        bins.setdefault(max(0, int(math.log2(max(b, 1)) * 4)), []).append((b, d))
    xs, ys, ws = [], [], []
    for v in bins.values():
        v.sort(key=lambda p: p[1])
        bs = sorted(p[0] for p in v)
        xs.append(bs[len(bs) // 2])
        ys.append(v[len(v) // 2][1])
        ws.append(len(v))
    W = sum(ws)
    mx = sum(w * x for w, x in zip(ws, xs)) / W
    my = sum(w * y for w, y in zip(ws, ys)) / W
    sxx = sum(w * (x - mx) ** 2 for w, x in zip(ws, xs))
    c = (sum(w * (x - mx) * (y - my) for w, x, y in zip(ws, xs, ys)) / sxx) if sxx > 0 else 0.0
    c = max(0.0, c)
    a = max(0.0, my - c * mx)
    delta = sum(d - (a + c * b) for b, d in pts) / len(pts)
    return a, c, len(pts), delta


def _intr(intr):
    """(a, c, delta) from (a, c) or (a, c, delta)"""
    return intr[0], intr[1], (intr[2] if len(intr) > 2 else 0.0)


def model_today(trace, rows, P, intr):
    """per-frame measured and modelled stall (cycles) of today's write-combined path. intr: (a, c)
    or (a, c, delta); a session's measured stall is dur - I(B) - delta, signed."""
    a, c, delta = _intr(intr)
    out = []
    T = None
    prev_frame = None
    for row in rows:
        if prev_frame is None or row["frame"] != prev_frame + 1:
            T = row["t0"]                     # backlog unknown: assume the bus idle at the frame start
        prev_frame = row["frame"]
        meas = mod = 0.0
        n = noend_bytes = clamps = 0
        clamp_cycles = 0.0
        per_session = []
        for it in _items(trace, row):
            if it[0] == "s":
                _, s, d, B, noend = it
                if noend:
                    T = max(T, s) + B / P.R
                    noend_bytes += B
                    continue
                I = a + c * B
                Tp = max(T, s) + B / P.R
                e = max(s + I, Tp - P.L / P.R)
                sm, sx = e - (s + I), d - I - delta
                mod += sm
                meas += sx
                per_session.append((sx, sm))
                n += 1
                T = Tp      # max(Tp, s + d) would add nothing: the next session starts after s + d
            elif it[0] == "r":
                if T > it[1]:
                    clamps += 1
                    clamp_cycles += T - it[1]
                    T = it[1]
        out.append({"frame": row["frame"], "cycles": row["cycles"], "sessions": n,
                    "meas_stall": meas, "model_stall": mod, "noend_bytes": noend_bytes,
                    "clamps": clamps, "clamp_cycles": clamp_cycles, "per_session": per_session})
    return out


def selfcheck(today, P, tol, frame_tol=None):
    """PASS needs the total within tol AND the frames within frame_tol (default 2 * tol): the sum
    over frames of |model - measured| against the measured total. r is reported only."""
    frame_tol = 2.0 * tol if frame_tol is None else frame_tol
    meas = sum(f["meas_stall"] for f in today)
    mod = sum(f["model_stall"] for f in today)
    cyc = sum(f["cycles"] for f in today)
    res = {"meas_stall_cycles": meas, "model_stall_cycles": mod, "frame_cycles": cyc,
           "rel_err": None, "frame_err": None, "r": None, "verdict": None, "tol": tol,
           "frame_tol": frame_tol, "failed_on": []}
    if not today or cyc <= 0:
        res["verdict"] = "NO FRAMES"
        return res
    if meas < 0.01 * cyc:
        res["verdict"] = "NOTHING TO CHECK"
        res["rel_err"] = (abs(mod - meas) / meas) if meas > 0 else None
        return res
    res["rel_err"] = abs(mod - meas) / meas
    res["frame_err"] = sum(abs(f["model_stall"] - f["meas_stall"]) for f in today) / meas
    xs = [f["meas_stall"] for f in today]
    ys = [f["model_stall"] for f in today]
    if len(xs) >= 3:
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        sx = math.sqrt(sum((x - mx) ** 2 for x in xs))
        sy = math.sqrt(sum((y - my) ** 2 for y in ys))
        if sx > 0 and sy > 0:
            res["r"] = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / (sx * sy)
    if res["rel_err"] > tol:
        res["failed_on"].append("total")
    if res["frame_err"] > frame_tol:
        res["failed_on"].append("frames")
    res["verdict"] = "FAIL" if res["failed_on"] else "PASS"
    return res


def _push(Q, n, P):
    """copy n bytes into a write path holding Q bytes of backlog (capacity L, draining at R) at the
    copy rate C: (elapsed cycles, of them waiting on the bus, new backlog)."""
    if n <= 0:
        return 0.0, 0.0, Q
    t_copy = n / P.C
    excess = Q + n - P.L
    t = max(t_copy, excess / P.R) if excess > 0 else t_copy
    return t, t - t_copy, max(0.0, Q + n - P.R * t)


def model_b(trace, rows, P, intr):
    """per-frame design (b): stall (bus waits in drains), copy and bookkeeping cycles, frame cycles.
    (b)'s timeline is the measured one shifted by `off` (b time - measured time), carried across
    consecutive frames; a frame's (b) time is its measured time plus the change of `off` over it.
    A session's removed stall is today's measured one, dur - I(B) - delta (signed)."""
    a, c, delta = _intr(intr)
    out = []
    st = {"Q": 0.0, "tq": 0.0, "off": 0.0, "pending": 0.0}
    prev_frame = None
    for row in rows:
        if prev_frame is None or row["frame"] != prev_frame + 1:
            st = {"Q": 0.0, "tq": float(row["t0"]), "off": 0.0, "pending": 0.0}
        prev_frame = row["frame"]
        off0 = st["off"]
        acc = {"stall": 0.0, "copy": 0.0, "book": 0.0, "removed": 0.0, "trickled": 0.0, "drained": 0.0,
               "trickle_stall": 0.0}
        sessions = 0

        def decay(t_meas):
            tb = t_meas + st["off"]
            if tb > st["tq"]:
                st["Q"] = max(0.0, st["Q"] - P.R * (tb - st["tq"]))
                st["tq"] = tb

        def push(n, key):
            t, w, st["Q"] = _push(st["Q"], n, P)
            acc["stall"] += w
            if key == "trickled":
                acc["trickle_stall"] += w     # 0 by construction: a trickle never exceeds L - Q
            acc["copy"] += t - w
            acc[key] += n
            st["pending"] -= n
            st["off"] += t
            st["tq"] += t

        for it in _items(trace, row):
            if it[0] == "s":
                _, s, d, B, noend = it
                decay(s)
                sessions += 1
                st["off"] += P.trickle
                st["tq"] += P.trickle
                acc["book"] += P.trickle
                n = min(P.slice, st["pending"], max(0.0, P.L - st["Q"]))
                if n > 0:
                    push(n, "trickled")
                if not noend:
                    gone = d - (a + c * B) - delta
                    acc["removed"] += gone
                    st["off"] -= gone
                st["pending"] += B
            elif it[0] in ("es", "ee"):
                decay(it[1])
                if st["pending"] > 0:
                    push(st["pending"], "drained")
        frame_b = row["cycles"] + (st["off"] - off0)
        out.append({"frame": row["frame"], "cycles": row["cycles"], "frame_b": frame_b,
                    "removed": acc["removed"], "stall_b": acc["stall"], "copy_b": acc["copy"],
                    "book_b": acc["book"], "trickled": acc["trickled"], "drained": acc["drained"],
                    "trickle_stall": acc["trickle_stall"],
                    "sessions": sessions, "pending_end": st["pending"]})
    return out


def fit_bus(trace, rows, P0, intr, rates=None, leads=None):
    """grid search of (R, L) minimising the squared per-session stall error of today's model.
    Returns [(err, mbps, lead)] sorted."""
    rates = rates or [150 + 10 * i for i in range(19)]
    leads = leads or [256, 384, 512, 640, 768, 896, 1024, 1280, 1536, 2048, 3072, 4096]
    res = []
    for mb in rates:
        for L in leads:
            P = Params(P0.hz, mb, L)
            err = 0.0
            for f in model_today(trace, rows, P, intr):
                err += sum((sx - sm) ** 2 for sx, sm in f["per_session"])
            res.append((err, mb, L))
    res.sort()
    return res


def analyse(trace, P, slices, tol=0.25, do_fit=False, frame_tol=None):
    h = trace.h
    rows_all = trace.rows
    refused = []
    rows = []
    for r in rows_all:
        why = usable(trace, r)
        if why is None:
            rows.append(r)
        elif r["marks"] & M_WINDOW:
            refused.append((r["frame"], why))
    summ = {"trace": trace.name, "build": h["build"], "exe": h["exe"], "tsc_hz": h["tsc_hz"],
            "build_ok": h["build"] == BUILD_C, "frames": len(rows_all),
            "frames_lost": h["frames_lost"], "window": [h["first"], h["count"]],
            "window_done": bool(h["flags"] & H_WINDOW_DONE), "records": h["rec_n"],
            "records_dropped": h["rec_dropped"], "usable": [r["frame"] for r in rows],
            "refused": refused, "params": {"bus_mbps": P.bus_mbps, "lead": P.L, "copy_mbps": P.copy_mbps,
                                           "trickle_cycles": P.trickle, "hook_cycles": P.hook}}
    if not rows:
        summ["error"] = "no usable frame in the window"
        return summ, [], {}
    a, c, nclean, delta = fit_intrinsic(trace, rows, P)
    summ["intrinsic"] = {"a_cycles": a, "c_cycles_per_byte": c, "clean_sessions": nclean,
                         "delta_cycles": delta}
    today = model_today(trace, rows, P, (a, c, delta))
    chk = selfcheck(today, P, tol, frame_tol)
    summ["selfcheck"] = chk
    summ["clamps"] = sum(f["clamps"] for f in today)
    summ["clamp_ms"] = P.ms(sum(f["clamp_cycles"] for f in today))
    if do_fit:
        fit = fit_bus(trace, rows, P, (a, c, delta))
        summ["fit"] = [{"err": e, "bus_mbps": mb, "lead": L} for e, mb, L in fit[:5]]
    bres = {}
    hook = P.hook
    for sl in slices:
        Pb = Params(P.hz, P.bus_mbps, P.L, sl, P.copy_mbps, P.trickle, P.hook)
        bres[sl] = model_b(trace, rows, Pb, (a, c, delta))
    n = len(rows)
    hooks = sum(r["sessions"] + r["empty"] for r in rows)   # one start + end pair per room check
    meas_frame = sum(r["cycles"] for r in rows) - hook * hooks
    summ["today"] = {"frame_ms": P.ms(meas_frame / n), "stall_ms": P.ms(chk["meas_stall_cycles"] / n),
                     "model_stall_ms": P.ms(chk["model_stall_cycles"] / n),
                     "sessions_per_frame": sum(r["sessions"] for r in rows) / n,
                     "hook_ms": P.ms(trace.h["hook_cycles"] * hooks / n), "hooks_subtracted": bool(hook),
                     "bytes_per_frame": sum(r["bytes"] for r in rows) / n,
                     "mr_wait_ms": P.ms(sum(r["mr_wait_cycles"] for r in rows) / n)}
    summ["b"] = {}
    for sl, fr in bres.items():
        fb = sum(f["frame_b"] for f in fr) - hook * hooks
        summ["b"][str(int(sl))] = {
            "frame_ms": P.ms(fb / n), "stall_ms": P.ms(sum(f["stall_b"] for f in fr) / n),
            "copy_ms": P.ms(sum(f["copy_b"] for f in fr) / n), "book_ms": P.ms(sum(f["book_b"] for f in fr) / n),
            "removed_ms": P.ms(sum(f["removed"] for f in fr) / n),
            "trickled_share": (sum(f["trickled"] for f in fr) /
                               max(1.0, sum(f["trickled"] + f["drained"] for f in fr))),
            "change_pct": 100.0 * (fb - meas_frame) / meas_frame if meas_frame else None,
            "verified": chk["verdict"] in ("PASS",)}
    return summ, today, bres


def report(summ, P, out=None):
    w = (out or sys.stdout).write
    h = summ
    w(f"trace {h['trace']}\n  build \"{h['build']}\"{'' if h['build_ok'] else '  <-- NOT ' + BUILD_C}\n")
    w(f"  exe {h['exe']}  TSC {h['tsc_hz'] / 1e6:.1f} MHz  hook {P.hook:.0f} cycles/session\n")
    w(f"  frames {h['frames']} (lost {h['frames_lost']})  window {h['window'][0]}+{h['window'][1]}"
      f" ({'done' if h['window_done'] else 'NOT done'})  records {h['records']} (dropped {h['records_dropped']})\n")
    w(f"  usable window frames {len(h['usable'])}; refused {len(h['refused'])}\n")
    for f, why in h["refused"][:8]:
        w(f"    frame {f}: {why}\n")
    if "error" in h:
        w(f"  ERROR: {h['error']}\n")
        return
    i = h["intrinsic"]
    w(f"  intrinsic I(B) = {i['a_cycles']:.1f} + {i['c_cycles_per_byte']:.3f}*B cycles"
      f" ({i['clean_sessions']} sessions certainly not stalled; their mean residual {i['delta_cycles']:.1f}"
      f" cycles is taken out of every session's measured stall)\n")
    c = h["selfcheck"]
    t = h["today"]
    w(f"TODAY (R {P.bus_mbps:.0f} MB/s, L {P.L:.0f} B): frame {t['frame_ms']:.3f} ms, "
      f"{t['sessions_per_frame']:.0f} sessions, {t['bytes_per_frame'] / 1024:.1f} KiB, "
      f"MakeRoom waits {t['mr_wait_ms']:.3f} ms\n")
    w(f"  the trace's own hooks: ~{t['hook_ms']:.3f} ms/frame "
      f"({'taken out of the frame times; the stalls are still the traced timeline' if t['hooks_subtracted'] else 'IN the frame times; --subtract-hooks takes them out'})\n")
    rel = "n/a" if c["rel_err"] is None else f"{100 * c['rel_err']:.1f} %"
    fe = "n/a" if c.get("frame_err") is None else f"{100 * c['frame_err']:.1f} %"
    r = "n/a" if c["r"] is None else f"{c['r']:.2f}"
    why = f" (failed on: {', '.join(c['failed_on'])})" if c.get("failed_on") else ""
    w(f"  self-check: measured stall {t['stall_ms']:.3f} ms/frame, model {t['model_stall_ms']:.3f} ms/frame,"
      f" total error {rel} (tol {100 * c['tol']:.0f} %), per-frame error {fe} (tol "
      f"{100 * c['frame_tol']:.0f} %), per-frame r {r} -> {c['verdict']}{why}\n")
    w(f"  clamps (a read came before the model's bus finished): {h['clamps']}, {h['clamp_ms']:.3f} ms in all\n")
    if "fit" in h:
        best = h["fit"][0]
        w(f"  fit: best R {best['bus_mbps']} MB/s, L {best['lead']} B (sq. err {best['err']:.3g})\n")
    for sl, b in h["b"].items():
        tag = "" if b["verified"] else "  [UNVERIFIED: the self-check did not PASS]"
        w(f"DESIGN (b) slice {sl} B (copy {P.copy_mbps:.0f} MB/s, {P.trickle:.0f} cycles/session): frame "
          f"{b['frame_ms']:.3f} ms ({b['change_pct']:+.1f} %): stall removed {b['removed_ms']:.3f}, drain stall "
          f"{b['stall_ms']:.3f}, copy {b['copy_ms']:.3f}, bookkeeping {b['book_ms']:.3f} ms; "
          f"{100 * b['trickled_share']:.0f} % trickled{tag}\n")
    w("  not modelled [inferred]: MakeRoom waits kept as measured; the GPU's finish after the last byte as today\n")


def write_csv(path, today, bres, P):
    with open(path, "w") as f:
        cols = ["frame", "frame_ms", "meas_stall_ms", "model_stall_ms", "clamps"]
        sls = sorted(bres)
        for sl in sls:
            cols += [f"b{int(sl)}_frame_ms", f"b{int(sl)}_stall_ms", f"b{int(sl)}_copy_ms"]
        f.write(",".join(cols) + "\n")
        for k, t in enumerate(today):
            v = [t["frame"], P.ms(t["cycles"]), P.ms(t["meas_stall"]), P.ms(t["model_stall"]), t["clamps"]]
            for sl in sls:
                b = bres[sl][k]
                v += [P.ms(b["frame_b"]), P.ms(b["stall_b"]), P.ms(b["copy_b"])]
            f.write(",".join(f"{x:.4f}" if isinstance(x, float) else str(x) for x in v) + "\n")


def main_fifosim(argv=None):
    """fifosim.py's main, unchanged but for its name"""
    ap = argparse.ArgumentParser(description="fifosim.py's command line (DESIGN (b))")
    ap.add_argument("trace")
    ap.add_argument("--bus-mbps", type=float, default=230.0)
    ap.add_argument("--lead", type=float, default=940.0, help="bytes the CPU can run ahead of the bus")
    ap.add_argument("--slice", default="1024", help="design (b) trickle slice(s), bytes, comma-separated")
    ap.add_argument("--copy-mbps", type=float, default=2000.0, help="design (b) shadow->FIFO copy rate")
    ap.add_argument("--trickle-cycles", type=float, default=None,
                    help="design (b) bookkeeping per session start (default: the trace's rdtsc cost + 20)")
    ap.add_argument("--tol", type=float, default=0.25, help="the self-check's tolerance on the total stall")
    ap.add_argument("--frame-tol", type=float, default=None,
                    help="the self-check's tolerance on the per-frame stalls (sum of |model - measured| over the "
                         "frames against the measured total; default 2 * --tol)")
    ap.add_argument("--fit", action="store_true", help="grid-fit R and L to the measured stalls")
    ap.add_argument("--subtract-hooks", action="store_true",
                    help="take the trace's own hook cost (header hook_cycles per session) out of the frame times "
                         "(not out of the timeline the stalls are modelled on)")
    ap.add_argument("--csv")
    ap.add_argument("--json")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    try:
        tr = Trace.load(a.trace)
        trick = a.trickle_cycles if a.trickle_cycles is not None else tr.h["rdtsc_cycles"] + 20
        P = Params(tr.h["tsc_hz"], a.bus_mbps, a.lead, 0, a.copy_mbps, trick,
                   tr.h["hook_cycles"] if a.subtract_hooks else 0)
        slices = [float(x) for x in a.slice.split(",") if x.strip()]
        summ, today, bres = analyse(tr, P, slices, a.tol, a.fit, a.frame_tol)
    except (OSError, TraceError, ValueError) as e:
        print(f"fifosim: {e}", file=sys.stderr)
        return 2
    if not a.quiet:
        report(summ, P)
    if a.csv and today:
        write_csv(a.csv, today, bres, P)
    if a.json:
        with open(a.json, "w") as f:
            json.dump(summ, f, indent=1, default=str)
    if "error" in summ:
        return 2
    return 1 if summ["selfcheck"]["verdict"] == "FAIL" else 0



# =====================================================================================================
# P0 of shadow-fifo.md (sec. 7.4): the shadow FIFO model, the ICD site sets, the costs and the go/no-go.
# Everything above this line is fifosim.py as it was (but main's name); everything below is new.
# =====================================================================================================
LINE_BYTES = 64                 # a K7 cache line: the policy copies whole lines (sec. 5.2)
POLICY_LEAD = 896.0             # the policy's L, 14 lines, under the measured ~940 (sec. 5.2)
SLICE_BYTES = 896.0             # FX_GLIDE_SHADOWFIFO_SLICE's default
CAP_BYTES = 16384.0             # FX_GLIDE_SHADOWFIFO_CAP's default (sec. 5.3)
ALIAS_LIMIT = 65536             # an aliased mirror needs cap + the largest packet < 64 KB (sec. 5.3)
FIFO_MARGIN = 32                # and every mirror cap + 2 x the largest packet < the FIFO - 32 (sec. 5.3)
MARK_TYPE = 14                  # a23e3d1 defines record types 0-13; a mark record would need a new one
TYPE_BITS = 4                   # a record's type is info >> 28: 0-15
TSC_TOL = 0.02                  # a costs file measured more than 2 % off the trace's TSC rate is not its machine's
GO_PCT = 3.0                    # sec. 7.4: go at +3 % frame rate
SPREAD_US = (2.0, 4.0, 8.0)     # sec. 7.4's spread periods
SPARSE_SITES = 3                # sec. 7.4: three or four sites a gap - the next room check is the fourth
GAP_MIN_US = 1.0                # a gap shorter than this is packing inside a burst, not ICD work [I]
NO_MARKS = "no marks in this trace"

# Sec. 7.2's cost estimates [I], per 700 KB frame (699,926 B, RtCW) at the measured 2004.55 MHz,
# turned into cycles a byte (misses), MB/s (the copy's issue rate) and cycles a check (site checks:
# 0.03-0.05 ms for about 2,000 checks a frame, sec. 5.2). UNMEASURED until the ring-cost step runs.
_REF_BYTES, _REF_HZ = 699926.0, 2004.55e6


def _cpb(ms):
    return ms * 1e-3 * _REF_HZ / _REF_BYTES


def _mbps(ms):
    return _REF_BYTES / (ms * 1e-3) / 1e6


COST_PRESETS = {
    # misses: 0.2-0.8 ms plain, about 0.05 ms aliased; copy: 0.05-0.2 ms (movq at the low end)
    "low": {"miss_cpb": {"plain": _cpb(0.2), "aliased": _cpb(0.05)}, "copy_mbps": _mbps(0.05),
            "site_cycles": 30.0, "session_cycles": 0.0},
    "mid": {"miss_cpb": {"plain": _cpb(0.5), "aliased": _cpb(0.05)}, "copy_mbps": _mbps(0.125),
            "site_cycles": 40.0, "session_cycles": 0.0},
    "high": {"miss_cpb": {"plain": _cpb(0.8), "aliased": _cpb(0.05)}, "copy_mbps": _mbps(0.2),
             "site_cycles": 50.0, "session_cycles": 0.0},
}

# The ICD's share of the frame, by the trace's exe (sec. 7.2), lower case. None: the design gives no
# number - P3 needs --icd-frac.
ICD_SHARES = {
    "wolfmp.exe": (2.04 / 9.45, "RtCW: the ICD's 2.04 of 9.45 ms (shadow-fifo.md sec. 7.1/7.2)"),
    "wolfsp.exe": (2.04 / 9.45, "RtCW: the ICD's 2.04 of 9.45 ms (shadow-fifo.md sec. 7.1/7.2)"),
    "serioussam.exe": (4.5 / 20.2, "Serious Sam TSE: the ICD's 4.5 of 20.2 ms (sec. 7.2) - the same exe "
                                   "name as TFE, for which the design has no number"),
    "doom3.exe": (0.51, "DOOM 3: the ICD's 51 % (sec. 7.2)"),
    "unrealtournament.exe": (0.0, "UE1 via g2on3: the hook adds nothing (sec. 7.2), so P3 = P2"),
    "unreal.exe": (0.0, "UE1 via g2on3: the hook adds nothing (sec. 7.2), so P3 = P2"),
    "deusex.exe": (0.0, "UE1 via g2on3: the hook adds nothing (sec. 7.2), so P3 = P2"),
    "quake3.exe": (None, "Quake III: sec. 7.2 gives no ICD share; a candidate is retrogl.dll's 16.3 % of "
                         "the samples in perf_1216/glide094/ab_quake/prof_q3_c.report.txt (x32, older "
                         "builds) - give --icd-frac"),
    "quake2.exe": (None, "Quake II: card- or game-bound, sec. 7.2 expects 0 and gives no ICD share"),
    "hl.exe": (None, "CS 1.6: card- or game-bound, sec. 7.2 expects 0 and gives no ICD share"),
}
RTCW_EXES = ("wolfmp.exe", "wolfsp.exe")


def icd_share(exe):
    """(fraction or None, where it came from) for the trace's exe"""
    k = (exe or "").strip().lower()
    if k in ICD_SHARES:
        return ICD_SHARES[k]
    return None, f"the exe {exe!r} is not in sec. 7.2's table - give --icd-frac"


class ShadowParams:
    """The shadow mode's policy and costs. Everything set to off/0/inf with policy_lead = the bus lead,
    slice = fifosim's slice and line 0 is DESIGN (b) of fifosim.py exactly (a test holds that)."""

    def __init__(self, cap=CAP_BYTES, policy_lead=POLICY_LEAD, slice_bytes=SLICE_BYTES, line=LINE_BYTES,
                 miss_cpb=0.0, site_cycles=40.0, session_cycles=0.0, lock_wt=True, unlock_drain=True,
                 mr_drain=True, read_wait=True, lead_post=None, call_cycles=0.0, hook_cut=0.0,
                 cap_keep=None, fence_sync=False, min_copy=0.0):
        # CALIB: lead_post None = no fence effect; call_cycles 0; hook_cut 0; cap_keep None = the
        # design's cap (down to cap - L); fence_sync False; min_copy 0: the original model exactly
        self.min_copy = float(min_copy)   # CALIB (review): a site copies only when it can move this many bytes
        self.lead_post = None if lead_post is None else float(lead_post)
        self.call_cycles = float(call_cycles)
        self.hook_cut = float(hook_cut)
        self.cap_keep = None if cap_keep is None else float(cap_keep)
        self.fence_sync = bool(fence_sync)
        self.cap = float(cap)
        self.policy_lead = float(policy_lead)
        self.slice = float(slice_bytes)
        self.line = int(line)
        self.miss_cpb = float(miss_cpb)
        self.site = float(site_cycles)
        self.session = float(session_cycles)
        self.lock_wt = bool(lock_wt)
        self.unlock_drain = bool(unlock_drain)
        self.mr_drain = bool(mr_drain)
        self.read_wait = bool(read_wait)

    def copy(self, **kw):
        s = ShadowParams.__new__(ShadowParams)
        s.__dict__.update(self.__dict__)
        for k, v in kw.items():
            if not hasattr(s, k):
                raise AttributeError(k)
            setattr(s, k, v)
        return s

    def as_dict(self):
        return dict(self.__dict__)


def _items_shadow(trace, row, S, sites=()):
    """fifosim's _items (the same order and keys for the same records) plus what the shadow model
    needs: ('mw', start, dur) a MakeRoom wait's start; ('ls', start) and ('lk', end) a lock that
    succeeded; ('us', start) and ('ue', end) an unlock that succeeded; ('rs', start) and ('re', end) a
    region read or write (a lock inside it); ('i', t) an ICD site; and grLfbUnlock's start and end as
    drains when S.unlock_drain. Two keys differ from _items: an idle lock's read and a region read's
    reads are ordered AFTER the call's own end drain (key 3.5, not 0) - _grLfbLock drains right
    before its idle block, after the last of its packets (sec. 4.2), and a region read reads after
    its inner _grLfbLock, so the read waits for the call's own packets (for a region read, also its
    inner unlock's few, which come after the reads: the cautious side). fifosim's design (b) has no
    read waits, so its numbers do not move."""
    t0 = row["t0"]
    out = []
    for t, dur, a, info in trace.records(row):
        ty, fl = rtype(info), rflags(info)
        ts = t0 + t
        if ty == T_SESSION:
            out.append((ts, 1, ("s", ts, dur, a, bool(fl & F_NOEND))))
            continue
        if ty == T_SWAP:
            out.append((ts + a, 0, ("r", ts + a)))
        elif ty == T_LFBLOCK:
            if not (a & GR_LFB_NOIDLE):
                out.append((ts + dur, 3.5, ("r", ts + dur)))    # after the lock's last drain (key 3)
        elif ty == T_LFBREAD:                                   # its reads follow its inner lock's drain
            out.append((ts + dur, 3.5, ("r", ts + dur)))
        elif ty in READS:
            out.append((ts + dur, 0, ("r", ts + dur)))
        if ty in DRAINS:
            out.append((ts, 2, ("es", ts, ty)))
            out.append((ts + dur, 3, ("ee", ts + dur, ty)))
        if ty == T_MAKEROOM:
            out.append((ts, 2, ("mw", ts, dur)))
        elif ty == T_LFBLOCK:
            if (a >> 16) & 1:                                   # it succeeded: lfbLockCount + 1 at its end
                out.append((ts, 2.05, ("ls", ts)))              # its own packets with the count at 0
                out.append((ts + dur, 4, ("lk", ts + dur)))
        elif ty == T_LFBUNLOCK:
            if (a >> 16) & 1:                                   # glfb.c: a failed unlock leaves the count
                out.append((ts, 1.9, ("us", ts)))
                out.append((ts + dur, 4, ("ue", ts + dur)))
            if S.unlock_drain:
                out.append((ts, 2, ("es", ts, ty)))
                out.append((ts + dur, 3, ("ee", ts + dur, ty)))
        elif ty in (T_LFBREAD, T_LFBWRITE):
            out.append((ts, 2.1, ("rs", ts)))
            out.append((ts + dur, 2.9, ("re", ts + dur)))
    for t in sites:
        out.append((t, 0.5, ("i", t)))
    out.sort(key=lambda x: (x[0], x[1]))
    return [x[2] for x in out]


def model_shadow(trace, rows, P, intr, S, sites=None):
    """Per-frame shadow mode (module docstring, additions 1-5). P: the bus (R, L) and the copy rate C;
    S: ShadowParams; sites: {frame: [ICD site times, absolute TSC]} or None (P2: Glide's sites only).
    Like model_b, the shadow timeline is the measured one shifted by `off`, carried across consecutive
    frames; a session's removed stall is today's measured one, dur - I(B) - delta (signed)."""
    a, c, delta = _intr(intr)
    out = []
    st = None
    prev_frame = None
    keys = ("stall", "copy", "book", "removed", "miss", "read_wait", "mr_extra", "mr_hidden", "trickled",
            "icd", "forced", "drained", "through", "mr_drained", "unlock_drained", "sites", "icd_sites",
            "read_waits", "forced_n", "through_n", "trickle_stall", "icd_stall",
            "fence_stall", "calls", "hook",                   # CALIB
            "n_trickled", "n_icd", "n_forced", "n_drained", "n_through", "n_unlock_drained")  # CALIB: copy calls by kind
    for row in rows:
        if prev_frame is None or row["frame"] != prev_frame + 1:
            # lock: lfbLockCount; zero: the calls under way that write their own packets with the count
            # at 0 (glfb.c saves it and clears it: _grLfbLock :1610/:1613, _grLfbUnlock :2094/:2097, and
            # a region read or write through both). A depth, not a saved copy: one call's end and the
            # next call's start can share a time stamp, and the starts sort first
            st = {"Q": 0.0, "tq": float(row["t0"]), "off": 0.0, "pending": 0.0, "lock": 0, "zero": 0}
        prev_frame = row["frame"]
        off0 = st["off"]
        acc = dict.fromkeys(keys, 0.0)
        sessions = 0
        peak = 0.0

        def decay(t_meas):
            tb = t_meas + st["off"]
            if tb > st["tq"]:
                st["Q"] = max(0.0, st["Q"] - P.R * (tb - st["tq"]))
                st["tq"] = tb

        def push(n, key, fence=False):
            _calib_call(st, acc, P, S)                        # CALIB: 0 by default
            t, w, st["Q"] = _push(st["Q"], n, P)
            acc["stall"] += w
            if key == "trickled":
                acc["trickle_stall"] += w     # 0 by construction: a trickle never exceeds L - Q
            elif key == "icd":
                acc["icd_stall"] += w
            acc["copy"] += t - w
            acc[key] += n
            acc["n_" + key] += 1                           # CALIB: copy calls by kind
            st["pending"] -= n
            st["off"] += t
            st["tq"] += t
            _calib_fence(st, acc, P, S, fence)                # CALIB: no fence by default

        def site(key):
            st["off"] += S.site
            st["tq"] += S.site
            acc["book"] += S.site
            n = min(S.slice, st["pending"], max(0.0, S.policy_lead - st["Q"]))
            if S.line > 0:
                n = math.floor(n / S.line) * S.line
            if n > 0 and n >= S.min_copy:                     # CALIB: min_copy 0 = the original rule
                push(n, key)

        ex = row["frame"] in sites if sites else False
        for it in _items_shadow(trace, row, S, sites.get(row["frame"], ()) if ex else ()):
            k = it[0]
            if k == "s":
                _, s, d, B, noend = it
                if S.hook_cut:                                  # CALIB: the trace's own hook out
                    st["off"] -= S.hook_cut
                    acc["hook"] += S.hook_cut
                decay(s)
                sessions += 1
                acc["sites"] += 1
                site("trickled")
                if st["pending"] > S.cap:                       # the cap: copy down to cap - L, stalling
                    keep = max(0.0, S.cap - S.policy_lead) if S.cap_keep is None else S.cap_keep   # CALIB
                    n = st["pending"] - keep
                    acc["forced_n"] += 1
                    push(n, "forced")
                I = a + c * B
                if not noend:
                    gone = d - I - delta
                    acc["removed"] += gone
                    st["off"] -= gone
                extra = B * S.miss_cpb + S.session            # the packet goes into the mirror
                acc["miss"] += extra
                st["off"] += extra
                st["pending"] += B
                peak = max(peak, st["pending"])
                if S.lock_wt and st["lock"] > 0 and st["zero"] == 0:     # lfbLockCount != 0 (sec. 4.2)
                    decay(s + (d if not noend else I + delta))   # the packet's end
                    if st["pending"] > 0:
                        acc["through_n"] += 1
                        push(st["pending"], "through", S.fence_sync)
            elif k == "i":
                decay(it[1])
                acc["icd_sites"] += 1
                site("icd")
            elif k in ("es", "ee"):
                decay(it[1])
                if st["pending"] > 0:
                    push(st["pending"], "unlock_drained" if it[2] == T_LFBUNLOCK else "drained", S.fence_sync)
            elif k == "mw":
                if S.mr_drain and st["pending"] > 0:
                    decay(it[1])
                    n = st["pending"]
                    t, w, st["Q"] = _push(st["Q"], n, P)
                    extra = max(0.0, t - it[2])                 # the copy runs inside the measured wait
                    acc["mr_extra"] += extra
                    acc["mr_hidden"] += t - extra
                    acc["mr_drained"] += n
                    st["pending"] = 0.0
                    st["off"] += extra
                    st["tq"] += t
            elif k == "r":
                if S.read_wait:
                    decay(it[1])
                    tb = it[1] + st["off"]
                    w = st["tq"] + st["Q"] / P.R - tb
                    if w > 0:
                        acc["read_wait"] += w
                        acc["read_waits"] += 1
                        st["off"] += w
                        st["Q"] = 0.0
                        st["tq"] = tb + w
            elif k in ("ls", "us", "rs"):                       # its own packets with the count at 0
                st["zero"] += 1
            elif k == "lk":
                st["zero"] = max(0, st["zero"] - 1)
                st["lock"] += 1
            elif k == "ue":
                st["zero"] = max(0, st["zero"] - 1)
                st["lock"] = max(0, st["lock"] - 1)
            elif k == "re":                                     # a region's lock and unlock: the count as it was
                st["zero"] = max(0, st["zero"] - 1)
        frame_b = row["cycles"] + (st["off"] - off0)
        r = {"frame": row["frame"], "cycles": row["cycles"], "frame_b": frame_b, "sessions": sessions,
             "pending_end": st["pending"], "pending_peak": peak, "lock_end": st["lock"]}
        for kk in keys:
            r[kk] = acc[kk]
        # model_b's names, so the two compare field for field
        r["stall_b"], r["copy_b"], r["book_b"] = acc["stall"], acc["copy"], acc["book"]
        out.append(r)
    return out


# ---- where the ICD runs: the gaps between Glide's calls ----
def busy_intervals(trace, row, mark_type=MARK_TYPE):
    """the frame's Glide time, merged: every session [s, s + dur] and every event and MakeRoom wait
    [t, t + dur]; marks (and other point records) are not CPU work"""
    t0 = row["t0"]
    iv = []
    for t, dur, a, info in trace.records(row):
        ty = rtype(info)
        if ty == mark_type or ty in (T_OPEN, T_CLOSE) or ty not in TYPE_NAMES:
            continue
        iv.append((t0 + t, t0 + t + dur))
    iv.sort()
    merged = []
    for s, e in iv:
        if merged and s <= merged[-1][1]:
            if e > merged[-1][1]:
                merged[-1][1] = e
        else:
            merged.append([s, e])
    return [(s, e) for s, e in merged]


def frame_gaps(trace, row, gap_min, include_first=False, mark_type=MARK_TYPE):
    """[(start, end, first)] the stretches of the frame with no Glide call, gap_min cycles or longer.
    first: the stretch before the frame's first Glide call (excluded unless include_first)"""
    start, end = row["t0"], row["t0"] + row["cycles"]
    out = []
    cur = start
    first = True
    for s, e in busy_intervals(trace, row, mark_type):
        if s > cur and s - cur >= gap_min and (include_first or not first):
            out.append((cur, s, first))
        first = False
        cur = max(cur, e)
    if end > cur and end - cur >= gap_min and (include_first or not first):
        out.append((cur, end, first))
    return out


def icd_stretches(trace, row, frac, gap_min, include_first=False, mark_type=MARK_TYPE):
    """The ICD's stretch of each gap: the last `share` of it, before the next Glide call (sec. 5.4)
    [I]; share = the ICD's time (frac of the frame) over the gaps' total, at most 1.
    Returns (stretches, info)."""
    gaps = frame_gaps(trace, row, gap_min, include_first, mark_type)
    total = float(sum(e - s for s, e, _ in gaps))
    want = frac * row["cycles"]
    share = min(1.0, want / total) if total > 0 else 0.0
    st = [(e - share * (e - s), e) for s, e, _ in gaps] if share > 0 else []
    return st, {"gaps": len(gaps), "gap_cycles": total, "icd_cycles": want, "share": share,
                "clamped": want > total}


def sites_sparse(stretches, n=SPARSE_SITES):
    out = []
    for s, e in stretches:
        out += [s + k * (e - s) / n for k in range(n)]
    return out


def sites_spread(stretches, period):
    out = []
    for s, e in stretches:
        t = s
        while t < e:
            out.append(t)
            t += period
    return out


def mark_times(trace, row, mark_type=MARK_TYPE):
    t0 = row["t0"]
    return [t0 + t for t, dur, a, info in trace.records(row) if rtype(info) == mark_type]


def unknown_types(trace, rows):
    """{type: count} of record types a23e3d1 does not define"""
    out = {}
    for row in rows:
        for t, dur, a, info in trace.records(row):
            ty = rtype(info)
            if ty not in TYPE_NAMES:
                out[ty] = out.get(ty, 0) + 1
    return out


def placement_sites(trace, rows, P, placement, frac, gap_min_us=GAP_MIN_US, include_first=False,
                    mark_type=MARK_TYPE, sparse_n=SPARSE_SITES):
    """{frame: [site times]} and the per-frame stretch info for one placement: "sparse", "spread:<us>"
    or "marks" (None when the trace has no marks)"""
    gap_min = gap_min_us * P.hz / 1e6
    sites, info = {}, []
    if placement == "marks":
        n = 0
        for row in rows:
            m = mark_times(trace, row, mark_type)
            n += len(m)
            sites[row["frame"]] = m
        return (sites if n else None), {"marks": n}
    for row in rows:
        st, inf = icd_stretches(trace, row, frac, gap_min, include_first, mark_type)
        info.append(inf)
        if placement == "sparse":
            sites[row["frame"]] = sites_sparse(st, sparse_n)
        elif placement.startswith("spread:"):
            sites[row["frame"]] = sites_spread(st, float(placement.split(":", 1)[1]) * P.hz / 1e6)
        else:
            raise ValueError(f"unknown placement {placement!r}")
    n = len(info) or 1
    return sites, {"gaps_per_frame": sum(i["gaps"] for i in info) / n,
                   "share_mean": sum(i["share"] for i in info) / n,
                   "clamped_frames": sum(1 for i in info if i["clamped"]),
                   "sites_per_frame": sum(len(v) for v in sites.values()) / n}


def placement_label(pl):
    """"spread:2" -> "spread 2 us"; "sparse" and "marks" as they are"""
    return f"spread {pl.split(':', 1)[1]} us" if pl.startswith("spread:") else pl


# ---- the go/no-go (sec. 7.4) ----
RANK = {"GO": 2, "RECORD THE MARKS FIRST": 1, "NO-GO": 0}    # NO DECISION and INVALID never rank
NO_DECISION, INVALID = "NO DECISION", "INVALID"


def gonogo(rate_pct, go_pct=GO_PCT):
    """rate_pct: {placement: frame-rate change %} for ONE mirror kind; "marks" absent or None when the
    trace has no marks. GO when marks >= go_pct; with no marks, GO when sparse >= go_pct; a spread
    placement alone >= go_pct means RECORD THE MARKS FIRST; otherwise NO-GO. With no marks and no
    sparse prediction the rule has nothing to decide on: NO DECISION (never NO-GO - an answer nobody
    predicted). Returns (decision, why)."""
    mk = rate_pct.get("marks")
    if mk is not None:
        if mk >= go_pct:
            return "GO", f"marks predict {mk:+.1f} % >= +{go_pct:g} %"
        return "NO-GO", f"marks predict {mk:+.1f} % < +{go_pct:g} %"
    sp = rate_pct.get("sparse")
    if sp is None:
        return NO_DECISION, ("neither marks nor sparse was predicted: sec. 7.4 decides on the marks, or "
                             "without marks on sparse")
    if sp >= go_pct:
        return "GO", f"no marks; sparse predicts {sp:+.1f} % >= +{go_pct:g} %"
    spread = {k: v for k, v in rate_pct.items() if k.startswith("spread") and v is not None}
    best = max(spread.items(), key=lambda kv: kv[1]) if spread else None
    if best and best[1] >= go_pct:
        return ("RECORD THE MARKS FIRST", f"no marks; sparse {sp:+.1f} % < +{go_pct:g} %, only {best[0]} "
                f"reaches it ({best[1]:+.1f} %) - spread sites are the assumption the gain rests on")
    return "NO-GO", (f"no marks; sparse {sp:+.1f} % and every spread placement < +{go_pct:g} %"
                     if spread else f"no marks; sparse {sp:+.1f} % < +{go_pct:g} %")


def cap_limits(cap, largest, fifo):
    """sec. 5.3's two limits on the cap: {kind: why} for each mirror kind the cap breaks it for.
    cap + 2 x the largest packet < the FIFO - 32 (MakeRoom runs before the cap is enforced: both
    kinds); cap + the largest packet < 64 KB (an aliased mirror). No cap (inf) breaks both; a trace
    that gives no FIFO size cannot be checked, so it breaks the first."""
    out = {}
    if not math.isfinite(cap):
        both = (f"no cap (--no-cap): sec. 5.3 needs cap + 2 x the largest packet < the FIFO - {FIFO_MARGIN}, "
                "and a backlog with no bound breaks it")
        alias = "no cap (--no-cap): an ALIASED mirror needs cap + the largest packet < 64 KB (sec. 5.3)"
    else:
        if fifo <= 0:
            both = ("the trace gives no FIFO size: sec. 5.3's cap + 2 x the largest packet < the FIFO - "
                    f"{FIFO_MARGIN} cannot be checked")
        elif not cap + 2 * largest < fifo - FIFO_MARGIN:
            both = (f"cap {cap:.0f} + 2 x the largest packet {largest} >= the FIFO's {fifo} - {FIFO_MARGIN} "
                    "(sec. 5.3: MakeRoom runs before the cap is enforced)")
        else:
            both = None
        alias = (f"cap {cap:.0f} + the largest packet {largest} >= 64 KB: an ALIASED mirror cannot hold it "
                 "(sec. 5.3)" if not cap + largest < ALIAS_LIMIT else None)
    for kind, whys in (("plain", [both]), ("aliased", [both, alias])):
        whys = [w for w in whys if w]
        if whys:
            out[kind] = "; ".join(whys)
    return out


def costs_state(costs, tsc_hz=None):
    """(measured, why not): MEASURED only when the costs say "measured": true (the bool), nothing in them
    was flagged unmeasured, and - when they carry the TSC rate they were measured at - it is the trace's
    within TSC_TOL: cycles from another clock are another machine's"""
    why = list(costs.get("unmeasured") or [])
    if costs.get("measured") is not True:
        why.insert(0, costs.get("unmeasured_reason") or "the costs do not say \"measured\": true")
    hz = costs.get("tsc_hz")
    if tsc_hz and isinstance(hz, (int, float)) and not isinstance(hz, bool) and hz > 0 \
            and abs(hz / tsc_hz - 1.0) > TSC_TOL:
        why.append(f"measured at {hz / 1e6:.2f} MHz, the trace ran at {tsc_hz / 1e6:.2f} MHz: another clock's cycles")
    return (not why), why


def load_costs(path):
    """the ring-cost step's costs (rcstep.py costs ... --out): {"measured": true, "miss_cpb": {"plain",
    "aliased"}, "copy_mbps", "site_cycles"?, "session_cycles"?, "source"}"""
    with open(path) as f:
        c = json.load(f)
    if not isinstance(c, dict) or "miss_cpb" not in c or "copy_mbps" not in c:
        raise ValueError(f"{path}: not a ring-cost file (needs miss_cpb and copy_mbps)")
    for k in ("plain", "aliased"):
        if not isinstance(c["miss_cpb"].get(k), (int, float)):
            raise ValueError(f"{path}: miss_cpb.{k} missing")
    return c


def file_costs(c, path):
    """the costs from a ring-cost file (load_costs's dict), for analyse_shadow. MEASURED only when the
    file says "measured": true (the bool - a missing key, false or "yes" is not a measurement), gives
    site_cycles (without it the site check's cost is sec. 7.2's estimate) and the TSC rate its cycles
    were counted at (costs_state then compares it with the trace's). Each gap is named, never hidden."""
    unm = []
    if "site_cycles" not in c:
        unm.append(f"{path} has no site_cycles: the site check's {COST_PRESETS['mid']['site_cycles']:.0f} cycles "
                   "are sec. 7.2's estimate")
    hz = c.get("tsc_hz")
    if not (isinstance(hz, (int, float)) and not isinstance(hz, bool) and hz > 0):
        unm.append(f"{path} gives no tsc_hz: the clock its cycles were counted on is unknown")
    reason = None
    if c.get("measured") is not True:
        said = f"it says {json.dumps(c['measured'])}" if "measured" in c else "it has no \"measured\" key"
        reason = c.get("unmeasured_reason") or f"{path} does not say \"measured\": true ({said})"
    return {"measured": c.get("measured") is True, "source": c.get("source", path),
            "unmeasured_reason": reason, "unmeasured": unm, "tsc_hz": hz if not isinstance(hz, bool) else None,
            "miss_cpb": {"plain": float(c["miss_cpb"]["plain"]), "aliased": float(c["miss_cpb"]["aliased"])},
            "copy_mbps": float(c["copy_mbps"]),
            "site_cycles": float(c.get("site_cycles", COST_PRESETS["mid"]["site_cycles"])),
            "session_cycles": float(c.get("session_cycles", 0.0))}


def analyse_shadow(trace, P, S, costs, icd_frac=None, icd_src=None, placements=("sparse", "spread", "marks"),
                   spread_us=SPREAD_US, tol=0.25, frame_tol=None, gap_min_us=GAP_MIN_US,
                   include_first=False, mark_type=MARK_TYPE, sparse_n=SPARSE_SITES, do_fit=False,
                   go_pct=GO_PCT):
    """TODAY and its self-check (fifosim's analyse), then P2 and P3 for a plain and an aliased mirror.
    costs: {"measured": bool, "source": str, "miss_cpb": {kind: cpb}, "copy_mbps": x,
    "site_cycles": n, "session_cycles": n, "tsc_hz"?: Hz, "unmeasured"?: [why]} (costs_state says
    whether they count as measured). Returns (summ, today, results)."""
    S = S.copy(site=float(costs.get("site_cycles", S.site)), session=float(costs.get("session_cycles", S.session)))
    summ, today, _ = analyse(trace, P, [], tol, do_fit, frame_tol)
    if "error" in summ:
        return summ, today, {}
    rows = [r for r in trace.rows if usable(trace, r) is None]
    a, c, delta = summ["intrinsic"]["a_cycles"], summ["intrinsic"]["c_cycles_per_byte"], summ["intrinsic"]["delta_cycles"]
    verdict = summ["selfcheck"]["verdict"]
    measured, unmeasured_why = costs_state(costs, trace.h["tsc_hz"])
    n = len(rows)
    hooks = sum(r["sessions"] + r["empty"] for r in rows)
    meas = sum(r["cycles"] for r in rows) - P.hook * hooks
    Pc = Params(P.hz, P.bus_mbps, P.L, S.slice, costs["copy_mbps"], S.site, P.hook)
    largest = max((rec[2] for r in rows for rec in trace.records(r) if rtype(rec[3]) == T_SESSION), default=0)
    fifo = trace.h["fifo_bytes"]
    invalid = cap_limits(S.cap, largest, fifo)
    warn = []
    for why in invalid.values():
        for w1 in why.split("; "):
            if w1 not in warn:
                warn.append(w1)
    unk = unknown_types(trace, rows)
    marks_n = sum(1 for r in rows for rec in trace.records(r) if rtype(rec[3]) == mark_type)
    summ["shadow"] = {
        "costs": {"measured": measured, "unmeasured_why": unmeasured_why, "source": costs.get("source", "?"),
                  "miss_cpb": dict(costs["miss_cpb"]), "copy_mbps": costs["copy_mbps"],
                  "site_cycles": S.site, "session_cycles": S.session, "tsc_hz": costs.get("tsc_hz")},
        "policy": {"cap": S.cap, "policy_lead": S.policy_lead, "slice": S.slice, "line": S.line,
                   "lock_wt": S.lock_wt, "unlock_drain": S.unlock_drain, "mr_drain": S.mr_drain,
                   "read_wait": S.read_wait, "bus_mbps": P.bus_mbps, "bus_lead": P.L},
        "largest_packet": largest, "fifo_bytes": fifo, "cap_warnings": warn, "invalid": invalid,
        "icd": {"frac": icd_frac, "source": icd_src, "gap_min_us": gap_min_us,
                "include_first_stretch": include_first},
        "marks": {"type": mark_type, "count": marks_n, "note": None if marks_n else NO_MARKS,
                  "left_out": bool(marks_n) and "marks" not in placements},
        "unknown_record_types": {str(k): v for k, v in unk.items() if k != mark_type},
        "selfcheck_verdict": verdict, "verified": verdict == "PASS",
        "rtcw": trace.h["exe"].strip().lower() in RTCW_EXES,
        "frames": n, "meas_frame_ms": P.ms(meas / n),
        "kinds": {}, "gonogo": {}}
    plist = []
    if icd_frac is not None:
        for pl in placements:
            if pl == "spread":
                plist += [f"spread:{u:g}" for u in spread_us]
            elif pl in ("sparse", "marks"):
                plist.append(pl)
            else:
                raise ValueError(f"unknown placement {pl!r}")
    elif "marks" in placements:
        plist.append("marks")                 # marks need no ICD share
    site_sets = {}
    for pl in plist:
        site_sets[pl] = placement_sites(trace, rows, P, pl, icd_frac or 0.0, gap_min_us, include_first,
                                        mark_type, sparse_n)
    # the tags every decision carries: they are the run's, so the same for each kind
    tags = []
    if not measured:
        tags.append("PROVISIONAL: costs UNMEASURED")
    if verdict != "PASS":
        tags.append(f"UNVERIFIED: the self-check said {verdict}")
    if not summ["shadow"]["rtcw"]:
        tags.append("information only: the sec. 7.4 rule is RtCW's")
    results = {}
    for kind, miss in costs["miss_cpb"].items():
        Sk = S.copy(miss_cpb=float(miss))
        per = {"P2": (model_shadow(trace, rows, Pc, (a, c, delta), Sk, None), None)}
        for pl in plist:
            sites, inf = site_sets[pl]
            if sites is None:
                continue
            per["P3 " + pl] = (model_shadow(trace, rows, Pc, (a, c, delta), Sk, sites), inf)
        results[kind] = per
        ks = {}
        rates = {}
        for name, (fr, inf) in per.items():
            fb = sum(f["frame_b"] for f in fr) - P.hook * hooks
            tot = lambda key: sum(f[key] for f in fr) / n
            ent = {"frame_ms": P.ms(fb / n), "change_pct": 100.0 * (fb - meas) / meas,
                   "rate_pct": 100.0 * (meas / fb - 1.0) if fb > 0 else None,
                   "removed_ms": P.ms(tot("removed")), "stall_ms": P.ms(tot("stall")),
                   "read_wait_ms": P.ms(tot("read_wait")), "mr_extra_ms": P.ms(tot("mr_extra")),
                   "copy_ms": P.ms(tot("copy")), "miss_ms": P.ms(tot("miss")), "sites_ms": P.ms(tot("book")),
                   "bytes": {k2: tot(k2) for k2 in ("trickled", "icd", "forced", "drained", "through",
                                                    "mr_drained", "unlock_drained")},
                   "forced_per_frame": tot("forced_n"), "through_per_frame": tot("through_n"),
                   "icd_sites_per_frame": tot("icd_sites"), "pending_peak": max(f["pending_peak"] for f in fr),
                   "verdict": verdict, "verified": verdict == "PASS",
                   "costs": "MEASURED" if measured else "UNMEASURED"}
            if inf:
                ent["placement"] = inf
            ks[name] = ent
            if name.startswith("P3 "):
                rates[placement_label(name[3:])] = ent["rate_pct"]
        summ["shadow"]["kinds"][kind] = ks
        gp = rates
        if kind in invalid:
            dec, why = INVALID, invalid[kind]
        elif marks_n and "marks" not in plist:
            dec, why = NO_DECISION, (f"the trace has {marks_n} marks, but --placements leaves marks out: sec. 7.4 "
                                     "decides on the marks")
        elif marks_n and rates.get("marks") is None:
            dec, why = NO_DECISION, f"the trace has {marks_n} marks, but the marks placement gave no frame rate"
        elif not marks_n and summ["shadow"]["unknown_record_types"]:
            dec, why = NO_DECISION, (f"no records of the mark type {mark_type}, but the trace has records of a type "
                                     f"a23e3d1 does not define ({summ['shadow']['unknown_record_types']}): marks "
                                     "under another --mark-type? sec. 7.4 decides on the marks")
        elif icd_frac is None and not marks_n:
            dec, why = NO_DECISION, "no ICD share for this exe (--icd-frac) and no marks: P3 was not predicted"
        else:
            dec, why = gonogo(gp, go_pct)
        summ["shadow"]["gonogo"][kind] = {"decision": dec, "why": why, "tags": list(tags), "rates": gp}
    # the overall: the best kind that decided; NO DECISION and INVALID never decide it
    gg = summ["shadow"]["gonogo"]
    ranked = [(kind, g) for kind, g in gg.items() if g["decision"] in RANK]
    if ranked:
        kind_o, g = max(ranked, key=lambda kg: RANK[kg[1]["decision"]])
        dec_o, why_o = g["decision"], g["why"]
        rest = [f"the {k} mirror is {g2['decision']}" for k, g2 in gg.items() if g2["decision"] not in RANK]
        text = f"{dec_o} ({kind_o} mirror{'; ' + ', '.join(rest) if rest else ''})"
    else:
        kind_o = None
        nd = [g for g in gg.values() if g["decision"] == NO_DECISION]
        if nd or not gg:
            dec_o, why_o = NO_DECISION, (nd[0]["why"] if nd else "no mirror kind was modelled")
            bad = [f"the {k} mirror is {INVALID}" for k, g2 in gg.items() if g2["decision"] == INVALID]
            text = NO_DECISION + (f" ({', '.join(bad)})" if bad else "")
        else:
            dec_o, why_o = INVALID, "every mirror kind breaks a sec. 5.3 cap limit"
            text = f"{INVALID} ({why_o})"
    otags = list(gg[kind_o]["tags"]) if kind_o else list(tags)
    summ["shadow"].update({
        "gonogo_overall": text + (f"  [{'; '.join(otags)}]" if otags else ""),
        "gonogo_overall_decision": dec_o, "gonogo_overall_kind": kind_o, "gonogo_overall_why": why_o,
        "gonogo_overall_tags": otags})
    return summ, today, results


def report_shadow(summ, P, out=None):
    w = (out or sys.stdout).write
    h = summ
    w(f"trace {h['trace']}\n  build \"{h['build']}\"{'' if h['build_ok'] else '  <-- NOT ' + BUILD_C}\n")
    w(f"  exe {h['exe']}  TSC {h['tsc_hz'] / 1e6:.1f} MHz\n")
    w(f"  frames {h['frames']} (lost {h['frames_lost']})  window {h['window'][0]}+{h['window'][1]}"
      f" ({'done' if h['window_done'] else 'NOT done'})  records {h['records']} (dropped {h['records_dropped']})\n")
    w(f"  usable window frames {len(h['usable'])}; refused {len(h['refused'])}\n")
    for f, why in h["refused"][:8]:
        w(f"    frame {f}: {why}\n")
    if "error" in h:
        w(f"  ERROR: {h['error']}\n")
        return
    c = h["selfcheck"]
    t = h["today"]
    i = h["intrinsic"]
    rel = "n/a" if c["rel_err"] is None else f"{100 * c['rel_err']:.1f} %"
    fe = "n/a" if c.get("frame_err") is None else f"{100 * c['frame_err']:.1f} %"
    why = f" (failed on: {', '.join(c['failed_on'])})" if c.get("failed_on") else ""
    w(f"TODAY (R {P.bus_mbps:.0f} MB/s, L {P.L:.0f} B): frame {t['frame_ms']:.3f} ms, "
      f"{t['sessions_per_frame']:.0f} sessions, {t['bytes_per_frame'] / 1024:.1f} KiB; I(B) = "
      f"{i['a_cycles']:.1f} + {i['c_cycles_per_byte']:.3f}*B ({i['clean_sessions']} clean sessions)\n")
    w(f"  self-check: measured stall {t['stall_ms']:.3f} ms/frame, model {t['model_stall_ms']:.3f}, total "
      f"error {rel}, per-frame error {fe} -> {c['verdict']}{why}\n")
    sh = h["shadow"]
    co = sh["costs"]
    tag = "MEASURED" if co["measured"] else "UNMEASURED"
    w(f"SHADOW costs ({tag}: {co['source']}): misses {co['miss_cpb']['plain']:.3f} cycles/B plain, "
      f"{co['miss_cpb']['aliased']:.3f} aliased; copy {co['copy_mbps']:.0f} MB/s; site check "
      f"{co['site_cycles']:.0f} cycles; per packet {co['session_cycles']:.0f} cycles\n")
    for wn in co.get("unmeasured_why") or []:
        w(f"  UNMEASURED: {wn}\n")
    po = sh["policy"]
    capt = "none" if not math.isfinite(po["cap"]) else f"{po['cap']:.0f} B"
    w(f"  policy: cap {capt}, policy lead {po['policy_lead']:.0f} B, slice {po['slice']:.0f} B, lines "
      f"{po['line']} B; lock write-through {'on' if po['lock_wt'] else 'OFF'}, unlock drain "
      f"{'on' if po['unlock_drain'] else 'OFF'}, MakeRoom drain {'on' if po['mr_drain'] else 'OFF'}, read "
      f"waits {'on' if po['read_wait'] else 'OFF'}; largest packet {sh['largest_packet']} B\n")
    for wn in sh["cap_warnings"]:
        w(f"  WARNING: {wn}\n")
    ic = sh["icd"]
    if ic["frac"] is None:
        w(f"  ICD share: NONE - {ic['source']}; P3 (sparse, spread) not predicted\n")
    else:
        w(f"  ICD share {100 * ic['frac']:.1f} % of the frame ({ic['source']}); gaps >= {ic['gap_min_us']:g} us,"
          f" the frame's first stretch {'included' if ic['include_first_stretch'] else 'excluded'}\n")
    mk = sh["marks"]
    if mk["count"]:
        w(f"  marks (record type {mk['type']}): {mk['count']}"
          + (" - LEFT OUT by --placements: no decision\n" if mk.get("left_out") else "\n"))
    else:
        w(f"  marks (record type {mk['type']}): {NO_MARKS} - the marks placement is not predicted\n")
    if sh["unknown_record_types"]:
        w(f"  records of a type a23e3d1 does not define: {sh['unknown_record_types']} (ignored)\n")
    vtag = "" if sh["verified"] else f"  [UNVERIFIED: the self-check said {sh['selfcheck_verdict']}]"
    for kind, ks in sh["kinds"].items():
        itag = f"  [INVALID: {sh['invalid'][kind]}]" if kind in sh.get("invalid", {}) else ""
        w(f"{kind.upper()} mirror ({tag} costs){vtag}{itag}\n")
        for name, e in ks.items():
            extra = ""
            if "placement" in e:
                pi = e["placement"]
                if "sites_per_frame" in pi:
                    extra = (f"; {pi['sites_per_frame']:.0f} sites/frame in {pi['gaps_per_frame']:.0f} gaps, "
                             f"ICD covers {100 * pi['share_mean']:.0f} % of each"
                             + (f", CLAMPED in {pi['clamped_frames']} frames" if pi["clamped_frames"] else ""))
                else:
                    extra = f"; {pi.get('marks', 0)} marks"
            b = e["bytes"]
            w(f"  {name:<14} frame {e['frame_ms']:.3f} ms ({e['change_pct']:+.1f} % time, {e['rate_pct']:+.1f} % "
              f"rate): stall removed {e['removed_ms']:.3f}, drain stall {e['stall_ms']:.3f}, read waits "
              f"{e['read_wait_ms']:.3f}, MakeRoom {e['mr_extra_ms']:.3f}, copy {e['copy_ms']:.3f}, misses "
              f"{e['miss_ms']:.3f}, sites {e['sites_ms']:.3f} ms; KiB/frame trickled {b['trickled'] / 1024:.1f}, "
              f"icd {b['icd'] / 1024:.1f}, forced {b['forced'] / 1024:.1f}, drained {b['drained'] / 1024:.1f}, "
              f"through {b['through'] / 1024:.1f}{extra}\n")
    for kind, g in sh["gonogo"].items():
        tags = f"  [{'; '.join(g['tags'])}]" if g["tags"] else ""
        w(f"GO/NO-GO ({kind} mirror, sec. 7.4): {g['decision']} - {g['why']}{tags}\n")
    w(f"GO/NO-GO overall: {sh['gonogo_overall']}\n")
    w("  not modelled [inferred]: MakeRoom waits and every other event keep their measured length; the GPU's "
      "finish after the last byte as today; MakeRoom's wrap drain (the trace has no wrap times); the forced-"
      "32-bpp LFB lock path (no record); the policy's feedback (the bus model is taken as exact)\n")


# =====================================================================================================
# CALIB (perf_1223/rtlevers/calib): a copy call's cost and a fence; P1 as built; the TODAY model on the
# shifted timeline. Nothing above calls these unless a CALIB field of ShadowParams is set.
# =====================================================================================================
P1_KEYS = ("stall", "copy", "book", "removed", "miss", "read_wait", "mr_extra", "mr_hidden", "forced",
           "drained", "packet", "through", "mr_drained", "unlock_drained", "forced_n", "packet_n",
           "drain_n", "through_n", "fence_stall", "calls", "hook", "fence_n")


def _calib_call(st, acc, P, S):
    """a copy call's fixed CPU cost (entry, the range, the loop's set-up): the bus drains meanwhile"""
    if S.call_cycles:
        st["off"] += S.call_cycles
        st["tq"] += S.call_cycles
        st["Q"] = max(0.0, st["Q"] - P.R * S.call_cycles)
        acc["calls"] = acc.get("calls", 0.0) + S.call_cycles


def _calib_fence(st, acc, P, S, fence):
    """a fence after a copy that moved bytes (P1's h5sfDrainAll). A locked instruction empties the
    CPU's own write-combining buffers [I: P6/K7 behaviour, shadow-fifo.md sec. 3.3]: their bytes must
    leave the CPU, so the CPU waits until the backlog fits in the posted buffers BEYOND the CPU
    (lead_post of the measured lead L). lead_post None: no fence effect."""
    if not fence:
        return
    acc["fence_n"] = acc.get("fence_n", 0.0) + 1
    if S.lead_post is not None and st["Q"] > S.lead_post:
        w = (st["Q"] - S.lead_post) / P.R
        st["off"] += w
        st["tq"] += w
        st["Q"] = S.lead_post
        acc["fence_stall"] = acc.get("fence_stall", 0.0) + w


def model_p1(trace, rows, P, intr, S, mode):
    """P1 AS BUILT (fork 7b4d28e; h5shadowx.h read for its behaviour, not copied) on the trace's
    timeline, like model_shadow: every packet goes into the mirror (its measured stall removed,
    B * miss_cpb + S.session added). mode 2: the room check copies the WHOLE backlog when it exceeds the
    cap (keep 0; P1's cap copy does not fence); every sync point drains (DRAINS, the unlock, the lock
    window's write-through) and fences when it moved bytes; MakeRoom drains inside its measured wait.
    mode 3: also a drain and a fence at every packet end. No trickle sites. Fences cost only when
    S.fence_sync and S.lead_post are set; every copy call costs S.call_cycles."""
    if mode not in (2, 3):
        raise ValueError("mode is 2 or 3")
    a, c, delta = _intr(intr)
    out = []
    st = None
    prev_frame = None
    for row in rows:
        if prev_frame is None or row["frame"] != prev_frame + 1:
            st = {"Q": 0.0, "tq": float(row["t0"]), "off": 0.0, "pending": 0.0, "lock": 0, "zero": 0}
        prev_frame = row["frame"]
        off0 = st["off"]
        acc = dict.fromkeys(P1_KEYS, 0.0)
        sessions = 0
        peak = 0.0

        def decay(t_meas):
            tb = t_meas + st["off"]
            if tb > st["tq"]:
                st["Q"] = max(0.0, st["Q"] - P.R * (tb - st["tq"]))
                st["tq"] = tb

        def push(n, key, fence):
            _calib_call(st, acc, P, S)
            t, w, st["Q"] = _push(st["Q"], n, P)
            acc["stall"] += w
            acc["copy"] += t - w
            acc[key] += n
            st["pending"] -= n
            st["off"] += t
            st["tq"] += t
            _calib_fence(st, acc, P, S, fence and S.fence_sync)

        for it in _items_shadow(trace, row, S, ()):
            k = it[0]
            if k == "s":
                _, s, d, B, noend = it
                if S.hook_cut:
                    st["off"] -= S.hook_cut
                    acc["hook"] += S.hook_cut
                decay(s)
                sessions += 1
                if st["pending"] > S.cap:                       # P1's cap: the whole backlog, no fence
                    acc["forced_n"] += 1
                    push(st["pending"], "forced", False)
                I = a + c * B
                if not noend:
                    gone = d - I - delta
                    acc["removed"] += gone
                    st["off"] -= gone
                extra = B * S.miss_cpb + S.session
                acc["miss"] += extra
                st["off"] += extra
                st["pending"] += B
                peak = max(peak, st["pending"])
                if mode == 3 and not noend:                     # the packet's end: drain, fence
                    decay(s + d)
                    if st["pending"] > 0:
                        acc["packet_n"] += 1
                        push(st["pending"], "packet", True)
                elif S.lock_wt and st["lock"] > 0 and st["zero"] == 0:
                    decay(s + (d if not noend else I + delta))
                    if st["pending"] > 0:
                        acc["through_n"] += 1
                        push(st["pending"], "through", True)
            elif k in ("es", "ee"):
                decay(it[1])
                if st["pending"] > 0:
                    acc["drain_n"] += 1
                    push(st["pending"], "unlock_drained" if it[2] == T_LFBUNLOCK else "drained", True)
            elif k == "mw":
                if S.mr_drain and st["pending"] > 0:
                    decay(it[1])
                    n = st["pending"]
                    t, w, st["Q"] = _push(st["Q"], n, P)
                    extra = max(0.0, t - it[2])                 # the copy runs inside the measured wait
                    acc["mr_extra"] += extra
                    acc["mr_hidden"] += t - extra
                    acc["mr_drained"] += n
                    st["pending"] = 0.0
                    st["off"] += extra
                    st["tq"] += t
            elif k == "r":
                if S.read_wait:
                    decay(it[1])
                    tb = it[1] + st["off"]
                    w = st["tq"] + st["Q"] / P.R - tb
                    if w > 0:
                        acc["read_wait"] += w
                        st["off"] += w
                        st["Q"] = 0.0
                        st["tq"] = tb + w
            elif k in ("ls", "us", "rs"):
                st["zero"] += 1
            elif k == "lk":
                st["zero"] = max(0, st["zero"] - 1)
                st["lock"] += 1
            elif k == "ue":
                st["zero"] = max(0, st["zero"] - 1)
                st["lock"] = max(0, st["lock"] - 1)
            elif k == "re":
                st["zero"] = max(0, st["zero"] - 1)
        r = {"frame": row["frame"], "cycles": row["cycles"], "frame_b": row["cycles"] + (st["off"] - off0),
             "sessions": sessions, "pending_end": st["pending"], "pending_peak": peak}
        r.update(acc)
        out.append(r)
    return out


def model_off(trace, rows, P, intr, S):
    """TODAY's write-combined path on the SHIFTED timeline (the hook cut, S.hook_cut, taken out at every
    session): each packet's measured stall is replaced by the model's - the packing I(B) races the bus,
    elapsed = max(I, (Q + B - L) / R), the TODAY model's rule written in backlog form - and a read of the
    card waits for the bus as in model_shadow (S.read_wait). With hook_cut 0 its stall is the TODAY
    model's; the difference from the measured frame is then the model's error, not a prediction."""
    a, c, delta = _intr(intr)
    out = []
    st = None
    prev_frame = None
    for row in rows:
        if prev_frame is None or row["frame"] != prev_frame + 1:
            st = {"Q": 0.0, "tq": float(row["t0"]), "off": 0.0}
        prev_frame = row["frame"]
        off0 = st["off"]
        acc = {"stall": 0.0, "removed": 0.0, "read_wait": 0.0, "hook": 0.0}

        def decay(t_meas):
            tb = t_meas + st["off"]
            if tb > st["tq"]:
                st["Q"] = max(0.0, st["Q"] - P.R * (tb - st["tq"]))
                st["tq"] = tb

        for it in _items_shadow(trace, row, S, ()):
            k = it[0]
            if k == "s":
                _, s, d, B, noend = it
                if S.hook_cut:
                    st["off"] -= S.hook_cut
                    acc["hook"] += S.hook_cut
                decay(s)
                if noend:                                       # no end time: its bytes join the backlog
                    st["Q"] += B
                    continue
                I = a + c * B
                gone = d - I - delta
                ex = st["Q"] + B - P.L
                t = max(I, ex / P.R) if ex > 0 else I
                w = t - I
                st["Q"] = max(0.0, st["Q"] + B - P.R * t)
                st["tq"] += t
                st["off"] += w - gone
                acc["stall"] += w
                acc["removed"] += gone
            elif k == "r":
                if S.read_wait:
                    decay(it[1])
                    tb = it[1] + st["off"]
                    w = st["tq"] + st["Q"] / P.R - tb
                    if w > 0:
                        acc["read_wait"] += w
                        st["off"] += w
                        st["Q"] = 0.0
                        st["tq"] = tb + w
        r = {"frame": row["frame"], "cycles": row["cycles"], "frame_b": row["cycles"] + (st["off"] - off0)}
        r.update(acc)
        out.append(r)
    return out


def calib_frames(trace, P, rows=None, tol=0.25, frame_tol=None, do_fit=False):
    """(rows, (a, c, delta), summ): the usable rows and the TODAY fit, as analyse_shadow takes them"""
    summ, today, _ = analyse(trace, P, [], tol, do_fit, frame_tol)
    if "error" in summ:
        raise TraceError(summ["error"])
    rows = [r for r in trace.rows if usable(trace, r) is None] if rows is None else rows
    i = summ["intrinsic"]
    return rows, (i["a_cycles"], i["c_cycles_per_byte"], i["delta_cycles"]), summ


def mean_ms(P, fr, key="frame_b"):
    return P.ms(sum(f[key] for f in fr) / len(fr))


def write_csv_shadow(path, today, results, P, summ):
    """one row a frame; every row carries the self-check's verdict and the costs' state, so a row read
    alone (a plot, a spreadsheet) still says whether the numbers beside it are verified and measured"""
    sh = summ.get("shadow", {})
    verdict = summ["selfcheck"]["verdict"]
    cstate = "MEASURED" if sh.get("costs", {}).get("measured") else "UNMEASURED"
    with open(path, "w") as f:
        cols = ["frame", "selfcheck", "costs", "frame_ms", "meas_stall_ms", "model_stall_ms"]
        names = [(k, n) for k, per in results.items() for n in per]
        cols += [f"{k}:{n}_frame_ms".replace(" ", "_") for k, n in names]
        f.write(",".join(cols) + "\n")
        for i, t in enumerate(today):
            v = [t["frame"], verdict, cstate, P.ms(t["cycles"]), P.ms(t["meas_stall"]), P.ms(t["model_stall"])]
            for k, n in names:
                v.append(P.ms(results[k][n][0][i]["frame_b"]))
            f.write(",".join(f"{x:.4f}" if isinstance(x, float) else str(x) for x in v) + "\n")


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0] == "fifosim":
        return main_fifosim(argv[1:])
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("trace")
    ap.add_argument("--bus-mbps", type=float, default=230.0)
    ap.add_argument("--lead", type=float, default=940.0, help="the bus: bytes the CPU can run ahead of it")
    ap.add_argument("--tol", type=float, default=0.25)
    ap.add_argument("--frame-tol", type=float, default=None)
    ap.add_argument("--fit", action="store_true")
    ap.add_argument("--subtract-hooks", action="store_true")
    ap.add_argument("--cap", type=float, default=CAP_BYTES)
    ap.add_argument("--no-cap", action="store_true")
    ap.add_argument("--policy-lead", type=float, default=POLICY_LEAD)
    ap.add_argument("--slice", type=float, default=SLICE_BYTES)
    ap.add_argument("--line", type=int, default=LINE_BYTES)
    ap.add_argument("--no-lock-wt", action="store_true")
    ap.add_argument("--no-unlock-drain", action="store_true")
    ap.add_argument("--no-mr-drain", action="store_true")
    ap.add_argument("--no-read-wait", action="store_true")
    ap.add_argument("--costs", help="the ring-cost step's costs.json (makes the costs MEASURED)")
    ap.add_argument("--cost-preset", choices=sorted(COST_PRESETS), default="mid",
                    help="sec. 7.2's estimates when there is no --costs (UNMEASURED)")
    ap.add_argument("--miss-cpb-plain", type=float)
    ap.add_argument("--miss-cpb-aliased", type=float)
    ap.add_argument("--copy-mbps", type=float)
    ap.add_argument("--site-cycles", type=float)
    ap.add_argument("--session-cycles", type=float)
    ap.add_argument("--icd-frac", type=float, help="the ICD's share of the frame (0-1); default by exe")
    ap.add_argument("--placements", default="sparse,spread,marks")
    # CALIB: the calibrated fields of ShadowParams (defaults = the original model)
    ap.add_argument("--lead-post", type=float, default=None, help="CALIB: bytes a fence leaves posted")
    ap.add_argument("--call-cycles", type=float, default=0.0, help="CALIB: cycles a copy call costs")
    ap.add_argument("--hook-cut", default="0", help="CALIB: cycles cut at every session, or 'trace' (the report's rate then still uses the traced frame)")
    ap.add_argument("--cap-keep", type=float, default=None, help="CALIB: bytes a cap copy leaves (P1: 0)")
    ap.add_argument("--fence-sync", action="store_true", help="CALIB: a fence after every sync drain")
    ap.add_argument("--min-copy", type=float, default=0.0,
                    help="CALIB (review): a P3 site copies only when it can move this many bytes (0: the design)")
    ap.add_argument("--spread-us", default=",".join(f"{u:g}" for u in SPREAD_US))
    ap.add_argument("--sparse-sites", type=int, default=SPARSE_SITES)
    ap.add_argument("--gap-min-us", type=float, default=GAP_MIN_US)
    ap.add_argument("--include-first-stretch", action="store_true")
    ap.add_argument("--mark-type", type=int, default=MARK_TYPE)
    ap.add_argument("--go-pct", type=float, default=GO_PCT)
    ap.add_argument("--json")
    ap.add_argument("--csv")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.icd_frac is not None and not 0.0 <= a.icd_frac <= 1.0:
            raise ValueError("--icd-frac must be between 0 and 1")
        if a.mark_type in TYPE_NAMES:
            raise ValueError(f"--mark-type {a.mark_type}: a23e3d1 already defines record type {a.mark_type} "
                             f"({TYPE_NAMES[a.mark_type]}) - its records would be read as marks")
        if not 0 <= a.mark_type < (1 << TYPE_BITS):
            raise ValueError(f"--mark-type {a.mark_type}: a record's type is {TYPE_BITS} bits (0-15)")
        if a.costs:
            costs = file_costs(load_costs(a.costs), a.costs)
        else:
            p = COST_PRESETS[a.cost_preset]
            costs = {"measured": False, "source": f"shadow-fifo.md sec. 7.2 estimates, preset {a.cost_preset} [I]",
                     "unmeasured_reason": f"no --costs: sec. 7.2's estimates (preset {a.cost_preset})",
                     "miss_cpb": dict(p["miss_cpb"]), "copy_mbps": p["copy_mbps"],
                     "site_cycles": p["site_cycles"], "session_cycles": p["session_cycles"]}
        hand = False
        for k, v in (("plain", a.miss_cpb_plain), ("aliased", a.miss_cpb_aliased)):
            if v is not None:
                costs["miss_cpb"][k] = v
                hand = True
        for k, v in (("copy_mbps", a.copy_mbps), ("site_cycles", a.site_cycles), ("session_cycles", a.session_cycles)):
            if v is not None:
                costs[k] = v
                hand = True
        if hand:
            costs["measured"] = False
            costs["source"] += "; hand-set values on the command line (UNMEASURED)"
            if costs.get("unmeasured_reason"):
                costs.setdefault("unmeasured", []).append("values hand-set on the command line")
            else:
                costs["unmeasured_reason"] = "values hand-set on the command line"
        tr = Trace.load(a.trace)
        P = Params(tr.h["tsc_hz"], a.bus_mbps, a.lead, 0, costs["copy_mbps"], 0,
                   tr.h["hook_cycles"] if a.subtract_hooks else 0)
        S = ShadowParams(math.inf if a.no_cap else a.cap, a.policy_lead, a.slice, a.line, 0.0, costs["site_cycles"],
                         costs["session_cycles"], not a.no_lock_wt, not a.no_unlock_drain, not a.no_mr_drain,
                         not a.no_read_wait)
        # CALIB: the calibrated fields; any of them set makes the costs calibrated, not measured
        hook_cut = float(tr.h["hook_cycles"]) if a.hook_cut.strip().lower() == "trace" else float(a.hook_cut)
        S.lead_post, S.call_cycles, S.hook_cut = a.lead_post, float(a.call_cycles), hook_cut
        S.cap_keep, S.fence_sync = a.cap_keep, bool(a.fence_sync)
        S.min_copy = float(a.min_copy)                                   # CALIB (review)
        if (a.lead_post is not None or a.call_cycles or hook_cut or a.cap_keep is not None
                or a.fence_sync or a.min_copy):
            costs["measured"] = False
            costs["source"] += (f"; CALIB fields lead_post {a.lead_post}, call {a.call_cycles:g} cycles, "
                                f"hook cut {hook_cut:g}, cap keep {a.cap_keep}, fence_sync {a.fence_sync}, "
                                f"min copy {a.min_copy:g} (calibrated on P1, UNMEASURED)")
            costs.setdefault("unmeasured", []).append("CALIB fields set on the command line")
            costs.setdefault("unmeasured_reason", "CALIB fields set on the command line")
        if a.icd_frac is not None:
            frac, src = a.icd_frac, "--icd-frac"
        else:
            frac, src = icd_share(tr.h["exe"])
        pls = [x.strip() for x in a.placements.split(",") if x.strip()]
        spread = [float(x) for x in a.spread_us.split(",") if x.strip()]
        summ, today, results = analyse_shadow(tr, P, S, costs, frac, src, pls, spread, a.tol, a.frame_tol,
                                              a.gap_min_us, a.include_first_stretch, a.mark_type,
                                              a.sparse_sites, a.fit, a.go_pct)
    except (OSError, TraceError, ValueError) as e:
        print(f"shadowsim: {e}", file=sys.stderr)
        return 2
    if not a.quiet:
        report_shadow(summ, P)
    if a.csv and today:
        write_csv_shadow(a.csv, today, results, P, summ)
    if a.json:
        with open(a.json, "w") as f:
            json.dump(summ, f, indent=1, default=str)
    if "error" in summ:
        return 2
    return 1 if summ["selfcheck"]["verdict"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
