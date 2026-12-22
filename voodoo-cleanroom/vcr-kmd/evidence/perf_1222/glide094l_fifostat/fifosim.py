#!/usr/bin/env python3
"""fifosim.py - read an FX_GLIDE_FIFOSTAT trace and model the FIFO write stall (clean-room lane).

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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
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


if __name__ == "__main__":
    sys.exit(main())
