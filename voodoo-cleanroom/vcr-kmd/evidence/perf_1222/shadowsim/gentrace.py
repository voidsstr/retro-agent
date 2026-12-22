#!/usr/bin/env python3
"""gentrace.py - synthetic FX_GLIDE_FIFOSTAT traces in EXACTLY the a23e3d1 format, with known answers
(clean-room lane, 2026-12-22; P0 of voodoo-cleanroom/docs/research/v5-1222/shadow-fifo.md, sec. 7.4).

The format is OUR h5 Glide's measurement build retro3dfx-094l-fifostat, fork voidsstr/retro3dfx-glide
branch retro3dfx-094l-fifostat a23e3d1: glide3x/h5/glide3/src/h5fifostat.h (pinned in this repo as
tests/native/h5fifostat_pin.h) and its glue fifostat.c. This file is ours (MIT); it copies no fork
text. Two layers:

Writer - a call-for-call port of the trace's own state machine: h5fs_init, the room check's session
    (h5fs_session_open / _stamp / _end and the close they share), h5fs_makeroom_calls / _wait,
    h5fs_ev_begin / _end with the nesting and the per-type cap, h5fs_mark, h5fs_wrap, h5fs_rebase,
    h5fs_frame_end and h5fs_serialize's file (header, file table, frame rows, a partial row, records).
    No field is invented: each is written where and how the C code writes it (u32 sums wrap,
    durations and byte counts saturate, records only inside the window and under the cap). Every
    call is also kept as one line of a REPLAY SCRIPT. tests/native/harness/h5_fifostat_replay.c feeds
    that script to the TRUE C code, and tests/python/test_shadowsim.py requires both files to be
    byte-identical - so "exactly the a23e3d1 format" is checked, not claimed.

Scene - a timeline built on a Writer the way the glue drives it, whose answer is known:
    * a session (one room check and its packet) of B bytes that starts at s takes what direct mode
      gives it: a bus of R bytes/s with a lead of L bytes and an intrinsic cost I(B) = a + c*B:
          T' = max(T, s) + B/R;  end = max(s + I(B), T' - L/R)
      (fifosim.py's TODAY model, so a scene's stall is reproduced exactly - the self-check PASSES -
      unless the scene is told to add unexplained time);
    * a read of the card (a MakeRoom poll, grSstStatus, grSstIsBusy, grFinish, GR_PENDING, an idle
      grLfbLock, grLfbReadRegion, the swap's pending-swap reads) ends no earlier than the bus finishes
      what was posted before it (PCI ordering);
    * a frame ends at a swap whose throttle reads come before its own packet (gglide.c :2763 before
      :2833, as shadow-fifo.md sec. 4.2 reads it), and the file is written when the window's last
      frame ends (partial 0, H5FS_H_AT_WINDOW, writes 1), the next frame marked WRITE - as the DLL
      does it; finish() otherwise writes at "close" with a partial row (H5FS_H_AT_CLOSE);
    * scene.answers holds what was built: per frame the sessions, bytes, the direct-mode stall, and
      every stretch with no Glide call in it (the gaps, where an ICD site could sit).

HYPOTHETICAL MARKS. The a23e3d1 format has NO mark record: grFifoStatMarkExt does not exist
(shadow-fifo.md sec. 7.4, "Wanted for P3", 2). Scene.icd_mark() writes one only when the Scene was
made with hypothetical_marks=True: a point record of an unused type (14 unless told otherwise),
through h5fs_mark - the function the glue already uses for its open and close marks - so shadowsim's
"marks" placement can be exercised. Such a file is NOT an a23e3d1 trace: Scene.a23e3d1 is then False
and the demo command says so.

Usage:
  gentrace.py demo KIND OUT.bin [--script OUT.txt] [--frames N]
      KIND: burst (a bus-bound burst, a gap, a grFinish), rtcw (RtCW-like frames: bursts and gaps,
      exe WolfMP.exe), lock (an LFB lock window with packets in it), marks (rtcw with hypothetical
      marks - NOT a23e3d1). Writes the trace, prints its known answers as JSON.
"""
import argparse
import json
import math
import struct
import sys

# ---- h5fifostat.h (a23e3d1) constants: the same numbers, typed from the header ----
MAGIC = b"H5FIFOST"
VERSION = 1
HEADER_BYTES, REC_BYTES, FRAME_BYTES, FILE_BYTES = 256, 16, 216, 64
MAXFILES, NTYPES, BUILD_BYTES, EXE_BYTES = 64, 16, 64, 64
T_SESSION, T_MAKEROOM, T_SWAP, T_FINISH, T_STATUS, T_ISBUSY = 0, 1, 2, 3, 4, 5
T_LFBLOCK, T_LFBUNLOCK, T_PENDING, T_FLUSH, T_OPEN, T_CLOSE = 6, 7, 8, 9, 10, 11
T_LFBREAD, T_LFBWRITE = 12, 13
F_NOEND, F_MAKEROOM, F_FENCE, F_NESTED = 0x1, 0x2, 0x4, 0x8
M_OPEN, M_CLOSE, M_PARTIAL, M_WINDOW, M_WRITE = 0x01, 0x02, 0x04, 0x08, 0x10
H_CTRISETUP, H_WINDOW_DONE, H_AT_DETACH, H_AT_WINDOW, H_AT_CLOSE, H_PARTIAL_ROW = 1, 2, 4, 8, 16, 32
GR_LFB_NOIDLE = 0x10
BUILD_C = "retro3dfx-094l-fifostat h5 glide3x c-trisetup v2"
# the record type the hypothetical marks use: a23e3d1 defines 0-13; 14 and 15 are unused
MARK_TYPE_HYPOTHETICAL = 14

U32 = 0xFFFFFFFF
ROW_FIELDS = ("t0_lo", "t0_hi", "cycles", "sessions", "bytes", "sess_cycles", "fifo_bytes", "noend",
              "empty", "idle_ends", "mr_calls", "mr_waits", "mr_wait_cycles", "mr_polls", "fences",
              "wraps", "rec_first", "rec_n", "rec_dropped", "ev_dropped", "ev_nested", "marks")


def sat32(v):
    """h5fs_sat32"""
    return U32 if v > U32 else int(v)


def info(ty, flags, low24):
    """h5fs_info"""
    return ((ty << 28) | ((flags & 0xF) << 24) | (low24 & 0xFFFFFF)) & U32


def _row():
    r = dict.fromkeys(ROW_FIELDS, 0)
    r["ev_n"] = [0] * NTYPES
    r["ev_cycles"] = [0] * NTYPES
    return r


def _row_copy(r):
    c = dict(r)
    c["ev_n"] = list(r["ev_n"])
    c["ev_cycles"] = list(r["ev_cycles"])
    return c


def _put_str(n, s):
    """h5fs_put_str: n bytes, NUL padded, at most n - 1 characters"""
    b = (s or "").encode("latin-1")[:n - 1]
    return b + b"\0" * (n - len(b))


class Writer:
    """h5fifostat.h's h5fs_state and its functions, in Python. script: the replay lines."""

    def __init__(self, first, count, ev_cap, t0, pos0=0, rec_cap=1 << 20, frm_cap=16384):
        self.script = [f"init {first} {count} {ev_cap} {t0} {pos0} {rec_cap} {frm_cap}"]
        self.first, self.count, self.ev_cap = first & U32, count & U32, ev_cap & U32
        self.rec_cap, self.frm_cap = rec_cap, frm_cap
        self.rec = []                   # (t, dur, a, info)
        self.rec_dropped = 0
        self.frm = []
        self.frames_lost = 0
        self.frame = 0
        self.in_window = 0
        self.window_done = 0
        self.open = 0
        self.s_t0 = self.s_pos = 0
        self.s_site = self.s_flags = 0
        self.depth = self.nest = 0
        self.lap = 0
        self.files = []
        self._frame_begin(t0, pos0)

    # -- the state (h5fs_frame_begin, h5fs_window_has) --
    def _window_has(self, frame):
        return frame >= self.first and ((frame - self.first) & U32) < self.count

    def _frame_begin(self, t0, pos0):
        self.cur = _row()
        self.ev_seen = [0] * NTYPES
        self.frame_t0 = t0
        self.frame_pos0 = pos0
        self.cur["t0_lo"] = t0 & U32
        self.cur["t0_hi"] = (t0 >> 32) & U32
        self.cur["rec_first"] = len(self.rec) & U32
        self.in_window = 1 if self._window_has(self.frame) else 0
        if self.in_window:
            self.cur["marks"] |= M_WINDOW

    def _add(self, k, v):
        self.cur[k] = (self.cur[k] + v) & U32

    def pos(self, off):
        """h5fs_pos"""
        return self.lap + off

    def wrap(self, off):
        """h5fs_wrap"""
        self.script.append(f"wrap {off}")
        self.lap += off
        self._add("wraps", 1)

    def rebase(self, pos, off):
        """h5fs_rebase"""
        self.script.append(f"rebase {pos} {off}")
        self.lap = pos - off

    def file_index(self, f):
        """h5fs_file_index, by text (Python strings have no pointer identity to compare first)"""
        if f is None:
            return 0
        if f in self.files:
            return self.files.index(f) + 1
        if len(self.files) >= MAXFILES:
            return 0
        self.files.append(f)
        return len(self.files)

    def _put(self, t0, t1, a, inf):
        """h5fs_put"""
        if not self.in_window:
            return
        if len(self.rec) >= self.rec_cap:
            self.rec_dropped = (self.rec_dropped + 1) & U32
            self._add("rec_dropped", 1)
            return
        t = sat32(t0 - self.frame_t0) if t0 > self.frame_t0 else 0
        dur = sat32(t1 - t0) if t1 > t0 else 0
        self.rec.append((t, dur, a & U32, inf))
        self._add("rec_n", 1)

    def _close(self, t1, pos, noend):
        """h5fs_close"""
        self.open = 0
        nbytes = pos - self.s_pos if pos > self.s_pos else 0
        if nbytes == 0:
            self._add("empty", 1)
            return
        dur = 0 if noend else (sat32(t1 - self.s_t0) if t1 > self.s_t0 else 0)
        flags = self.s_flags | (F_NOEND if noend else 0)
        self._add("sessions", 1)
        self._add("bytes", sat32(nbytes))
        self._add("sess_cycles", dur)
        if noend:
            self._add("noend", 1)
        self._put(self.s_t0, self.s_t0 + dur, sat32(nbytes), info(T_SESSION, flags, self.s_site))

    def room_check(self, off, f, line, flags):
        """the glue's session start: h5fs_file_index + h5fs_session_open at h5fs_pos(off)"""
        self.script.append(f"open {off} {line} {flags} {f}")
        fi = self.file_index(f)
        pos = self.pos(off)
        if self.open:
            self._close(0, pos, 1)
        if flags & F_FENCE:
            self._add("fences", 1)
        self.open = 1
        self.s_t0 = 0
        self.s_pos = pos
        self.s_site = ((fi & 0xFF) << 16) | (line & 0xFFFF)
        self.s_flags = flags & (F_MAKEROOM | F_FENCE)

    def stamp(self, now):
        """h5fs_session_stamp"""
        self.script.append(f"stamp {now}")
        self.s_t0 = now

    def end(self, now, off):
        """h5fs_session_end at h5fs_pos(off)"""
        self.script.append(f"end {now} {off}")
        if not self.open:
            self._add("idle_ends", 1)
            return
        self._close(now, self.pos(off), 0)

    def makeroom_calls(self, n):
        """h5fs_makeroom_calls"""
        self.script.append(f"mrcalls {n}")
        self._add("mr_calls", n)

    def makeroom_wait(self, t0, t1, polls, wedge=0):
        """h5fs_makeroom_wait"""
        self.script.append(f"mrwait {t0} {t1} {polls} {1 if wedge else 0}")
        dur = sat32(t1 - t0) if t1 > t0 else 0
        self._add("mr_waits", 1)
        self._add("mr_wait_cycles", dur)
        self._add("mr_polls", polls)
        self._put(t0, t1, polls, info(T_MAKEROOM, F_NESTED if self.depth else 0, 1 if wedge else 0))

    def ev_begin(self):
        """h5fs_ev_begin"""
        self.script.append("evbegin")
        if self.depth == 0:
            self.nest = 0
        else:
            self.nest = (self.nest + 1) & U32
            self._add("ev_nested", 1)
        self.depth += 1

    def ev_end(self, ty, t0, t1, a):
        """h5fs_ev_end"""
        self.script.append(f"evend {ty} {t0} {t1} {a & U32}")
        if self.depth:
            self.depth -= 1
        if self.depth:
            return
        ty &= NTYPES - 1
        dur = sat32(t1 - t0) if t1 > t0 else 0
        self.cur["ev_n"][ty] = (self.cur["ev_n"][ty] + 1) & U32
        self.cur["ev_cycles"][ty] = (self.cur["ev_cycles"][ty] + dur) & U32
        seen = self.ev_seen[ty]
        self.ev_seen[ty] = (seen + 1) & U32
        if seen >= self.ev_cap:
            self._add("ev_dropped", 1)
            return
        self._put(t0, t1, a, info(ty, 0, self.nest))

    def mark(self, ty, now):
        """h5fs_mark"""
        self.script.append(f"mark {ty} {now}")
        if ty == T_OPEN:
            self.cur["marks"] |= M_OPEN
        elif ty == T_CLOSE:
            self.cur["marks"] |= M_CLOSE
        self._put(now, now, 0, info(ty, 0, 0))

    def cur_marks(self, bits):
        """the glue's own `s->cur.marks |= ...` (the WRITE mark after the window's file is written)"""
        self.script.append(f"curmarks {bits}")
        self.cur["marks"] |= bits

    def frame_end(self, now, off):
        """h5fs_frame_end at h5fs_pos(off); 1 = the window's last frame ended"""
        self.script.append(f"frameend {now} {off}")
        pos = self.pos(off)
        if self.open:
            self._close(now, pos, 1)
        self.cur["cycles"] = sat32(now - self.frame_t0) if now > self.frame_t0 else 0
        self.cur["fifo_bytes"] = sat32(pos - self.frame_pos0) if pos > self.frame_pos0 else 0
        if len(self.frm) < self.frm_cap:
            self.frm.append(self.cur)
        else:
            self.frames_lost = (self.frames_lost + 1) & U32
        done = 1 if (self.in_window and self.count and
                     ((self.frame - self.first) & U32) == self.count - 1) else 0
        if done:
            self.window_done = 1
        self.frame += 1
        self._frame_begin(now, pos)
        return done

    def _partial_row(self, now, pos):
        """h5fs_partial_row"""
        r = _row_copy(self.cur)
        r["cycles"] = sat32(now - self.frame_t0) if now > self.frame_t0 else 0
        r["fifo_bytes"] = sat32(pos - self.frame_pos0) if pos > self.frame_pos0 else 0
        r["marks"] |= M_PARTIAL
        return r

    @staticmethod
    def _pack_row(r):
        return struct.pack("<54I", *([r[k] & U32 for k in ROW_FIELDS] + r["ev_n"] + r["ev_cycles"]))

    def serialize(self, meta, partial, now, off):
        """h5fs_serialize (with h5fs_header and h5fs_file_entry): the whole file. meta: dict with
        flags tsc_hz hook_cycles rdtsc_cycles fifo_bytes chips width height bpp aa fence_limit pid
        writes opens build exe (h5fs_meta)"""
        m = meta
        self.script.append(" ".join(["meta"] + [str(int(m[k])) for k in (
            "flags", "tsc_hz", "hook_cycles", "rdtsc_cycles", "fifo_bytes", "chips", "width", "height",
            "bpp", "aa", "fence_limit", "pid", "writes", "opens")]))
        self.script.append(f"build {m['build']}")
        self.script.append(f"exe {m['exe']}")
        self.script.append(f"serialize {1 if partial else 0} {now} {off}")
        h = bytearray(HEADER_BYTES)
        h[0:8] = MAGIC
        flags = m["flags"] | (H_WINDOW_DONE if self.window_done else 0) | (H_PARTIAL_ROW if partial else 0)
        p = 1 if partial else 0
        for o, v in ((8, VERSION), (12, HEADER_BYTES), (16, REC_BYTES), (20, FRAME_BYTES), (24, FILE_BYTES),
                     (28, len(self.files)), (32, self.first), (36, self.count), (40, len(self.rec)),
                     (44, self.rec_cap), (48, self.rec_dropped), (52, len(self.frm) + p),
                     (56, len(self.frm) + self.frames_lost + p), (60, self.frames_lost), (64, self.ev_cap),
                     (68, flags), (72, m["tsc_hz"] & U32), (76, (m["tsc_hz"] >> 32) & U32),
                     (80, m["hook_cycles"]), (84, m["rdtsc_cycles"]), (88, m["fifo_bytes"]), (92, m["chips"]),
                     (96, m["width"]), (100, m["height"]), (104, m["bpp"]), (108, m["aa"]),
                     (112, m["fence_limit"]), (116, m["pid"]), (120, m["writes"]), (124, m["opens"])):
            struct.pack_into("<I", h, o, v & U32)
        h[128:192] = _put_str(BUILD_BYTES, m["build"])
        h[192:256] = _put_str(EXE_BYTES, m["exe"])
        out = [bytes(h)]
        for f in self.files:
            base = f
            for i, ch in enumerate(f):
                if ch in "/\\":
                    base = f[i + 1:]
            out.append(_put_str(FILE_BYTES, base))
        out += [self._pack_row(r) for r in self.frm]
        if partial:
            out.append(self._pack_row(self._partial_row(now, self.pos(off))))
        out += [struct.pack("<4I", *r) for r in self.rec]
        return b"".join(out)

    def script_text(self):
        return "\n".join(self.script) + "\n"


def default_meta(hz, exe="WolfMP.exe", flags=H_CTRISETUP | H_AT_WINDOW, fifo_bytes=1 << 20, build=BUILD_C,
                 hook_cycles=50, rdtsc_cycles=30):
    return {"flags": flags, "tsc_hz": int(hz), "hook_cycles": hook_cycles, "rdtsc_cycles": rdtsc_cycles,
            "fifo_bytes": fifo_bytes, "chips": 4, "width": 1024, "height": 768, "bpp": 16, "aa": 1,
            "fence_limit": 0x10000, "pid": 4242, "writes": 1, "opens": 1, "build": build, "exe": exe}


class Scene:
    """A trace built on a timeline whose answer is known (module docstring). Times are TSC cycles
    (ints); us(x) converts. T is the direct-mode bus: when it finishes what was posted."""

    def __init__(self, hz=2_004_550_000, R_mbps=230.0, L=940.0, a=60.0, c=0.5, first=1, count=4,
                 ev_cap=8192, exe="WolfMP.exe", fifo=1 << 20, t0=10 ** 9, rec_cap=1 << 20, frm_cap=16384,
                 hypothetical_marks=False, mark_type=MARK_TYPE_HYPOTHETICAL, hook_cycles=50,
                 rdtsc_cycles=30):
        self.hz = float(hz)
        self.R = R_mbps * 1e6 / self.hz          # bytes a cycle
        self.L = float(L)
        self.a, self.c = float(a), float(c)
        self.fifo = fifo
        self.exe = exe
        self.hook_cycles, self.rdtsc_cycles = hook_cycles, rdtsc_cycles
        self.t = int(t0)
        self.T = float(t0)
        self.off = 4096
        self.w = Writer(first, count, ev_cap, int(t0), self.off, rec_cap, frm_cap)
        self.hypothetical_marks = hypothetical_marks
        self.mark_type = mark_type
        self.a23e3d1 = True
        self.data = None                          # the file, once written
        self.done = False
        self.answers = {"frames": [], "hz": self.hz, "R_bytes_per_cycle": self.R, "L": self.L,
                        "a": self.a, "c": self.c}
        self._frame_answers()

    def us(self, x):
        return int(round(x * self.hz / 1e6))

    def _frame_answers(self):
        self.fa = {"frame": self.w.frame, "t0": self.t, "sessions": 0, "bytes": 0, "stall": 0.0,
                   "gaps": [], "session_list": []}
        self._last_busy_end = self.t

    def _busy(self, start, end):
        if start > self._last_busy_end:
            self.fa["gaps"].append((self._last_busy_end, start))
        self._last_busy_end = max(self._last_busy_end, end)

    # -- the CPU's own work: no Glide call --
    def gap(self, cycles=None, us=None):
        self.t += int(cycles if cycles is not None else self.us(us))

    # -- one room check and its packet --
    def session(self, nbytes, f="gdraw.c", line=100, fence=False, mr_wait=None, extra=0, noend=False):
        """One packet of nbytes. mr_wait=(cycles, polls): MakeRoom polls first (a read: it ends no
        earlier than the bus). extra: cycles the direct model does not explain (a self-check that
        must FAIL). noend: the packet's end is never seen (closed by the next room check, NOEND)."""
        flags = F_FENCE if fence else 0
        if mr_wait is not None:
            wc, polls = mr_wait
            self.w.makeroom_calls(1)
            w0 = self.t
            w1 = max(self.t + int(wc), int(math.ceil(self.T)))
            self.w.makeroom_wait(w0, w1, polls, 0)
            self._busy(w0, w1)
            self.t = w1
            flags |= F_MAKEROOM
        if self.off + nbytes + 64 > self.fifo:      # MakeRoom wraps first (as the C harness does)
            self.w.makeroom_calls(1)
            self.w.wrap(self.off + 4)
            self.off = 0
        self.w.room_check(self.off, f, line, flags)
        s = self.t
        self.w.stamp(s)
        I = self.a + self.c * nbytes
        Tp = max(self.T, s) + nbytes / self.R
        e = max(s + I, Tp - self.L / self.R)
        dur = int(round(e - s)) + int(extra)
        self.off += nbytes
        self.T = Tp
        if noend:
            self.t = s + int(round(I))             # the CPU goes on; no end is recorded
            self.fa["session_list"].append((s, 0, nbytes, True))
            self._busy(s, s)
        else:
            self.w.end(s + dur, self.off)
            self.t = s + dur
            self.fa["stall"] += (e - (s + I))
            self.fa["session_list"].append((s, dur, nbytes, False))
            self._busy(s, s + dur)
        self.fa["sessions"] += 1
        self.fa["bytes"] += nbytes
        return s, dur

    def burst(self, n, nbytes, gap_cycles=0, f="gdraw.c", line=200):
        """n packets back to back (gap_cycles of packing between them)"""
        for k in range(n):
            if k and gap_cycles:
                self.gap(gap_cycles)
            self.session(nbytes, f=f, line=line)

    def clean(self, n, sizes=(16, 32, 64, 128, 256, 512), space_us=6.0, f="gstate.c", line=300):
        """n small packets that cannot stall (B <= L, the bus drained before each): what fifosim's
        intrinsic fit learns a and c from"""
        for k in range(n):
            self.gap(max(self.us(space_us), int(math.ceil(self.T - self.t + self.L / self.R)) + 10))
            self.session(sizes[k % len(sizes)], f=f, line=line + k % 7)

    # -- sync points --
    def event(self, ty, dur, a=0, read=None, sessions=()):
        """a timed Glide call; read (default: as fifosim reads the type): it ends no earlier than the
        bus. sessions: packets written inside it, after its start"""
        reads = (T_MAKEROOM, T_STATUS, T_ISBUSY, T_FINISH, T_PENDING, T_LFBREAD)
        if read is None:
            read = ty in reads or (ty == T_LFBLOCK and not (a & GR_LFB_NOIDLE))
        self.w.ev_begin()
        t0 = self.t
        for b in sessions:
            self.gap(20)
            self.session(b, f="glfb.c", line=1600)
        t1 = max(self.t, t0 + int(dur))
        if read:
            t1 = max(t1, int(math.ceil(self.T)))
        self.w.ev_end(ty, t0, t1, a)
        self._busy(t0, t1)
        self.t = t1
        return t0, t1

    def lock(self, ok=True, noidle=False, lock_type=1, buffer=1, dur=400):
        a = (lock_type | (GR_LFB_NOIDLE if noidle else 0)) & 0xFF | ((buffer & 0xFF) << 8) | ((1 if ok else 0) << 16)
        return self.event(T_LFBLOCK, dur, a)

    def unlock(self, ok=True, lock_type=1, buffer=1, dur=300):
        a = (lock_type & 0xFF) | ((buffer & 0xFF) << 8) | ((1 if ok else 0) << 16)
        return self.event(T_LFBUNLOCK, dur, a, read=False)

    def icd_mark(self):
        """a HYPOTHETICAL mark (module docstring): refused unless the Scene allows them"""
        if not self.hypothetical_marks:
            raise ValueError("the a23e3d1 format has no mark record: make the Scene with "
                             "hypothetical_marks=True to write one (the file is then NOT a23e3d1)")
        self.a23e3d1 = False
        self.w.mark(self.mark_type, self.t)
        self.fa.setdefault("marks", []).append(self.t)

    def swap(self, read_cycles=2000, packet=16, tail=3000):
        """grBufferSwap: its throttle reads (they end no earlier than the bus), its packet, its
        return; the frame ends there. tail: cycles from the packet to the return"""
        self.w.ev_begin()
        ts = self.t
        read_end = max(ts + int(read_cycles), int(math.ceil(self.T)))
        self.t = read_end
        self.gap(30)
        self.session(packet, f="gglide.c", line=2833)
        te = self.t + int(tail)
        self.w.makeroom_calls(0)
        self.w.ev_end(T_SWAP, ts, te, read_end - ts)
        self._busy(ts, te)
        self.t = te
        self.fa["cycles"] = te - self.fa["t0"]
        self.answers["frames"].append(self.fa)
        if self.w.frame_end(te, self.off):
            self._write(partial=False, why=H_AT_WINDOW)
            self.w.cur_marks(M_WRITE)
        self._frame_answers()

    def _write(self, partial, why):
        if self.data is not None:
            return
        meta = default_meta(self.hz, self.exe, H_CTRISETUP | why, self.fifo, BUILD_C,
                            self.hook_cycles, self.rdtsc_cycles)
        self.data = self.w.serialize(meta, partial, self.t, self.off)
        self.script = self.w.script_text()

    def finish(self):
        """the file: the window's copy, or (the window never ended) what grSstWinClose writes"""
        if self.data is None:
            self.w.mark(T_CLOSE, self.t)
            self._write(partial=True, why=H_AT_CLOSE)
        self.answers["a23e3d1"] = self.a23e3d1
        return self.data


# ---- demo scenes (the CLI; the tests build their own) ----
def demo(kind, frames=4):
    if kind == "burst":
        sc = Scene(first=0, count=frames)
        for _ in range(frames):
            sc.clean(10)
            sc.gap(us=30)
            sc.burst(40, 480, gap_cycles=40)
            sc.gap(us=20)
            sc.event(T_FINISH, 500)
            sc.swap()
    elif kind in ("rtcw", "marks"):
        sc = Scene(first=0, count=frames, hypothetical_marks=(kind == "marks"))
        for _ in range(frames):
            sc.clean(10)
            sc.gap(us=400)                         # the game's logic and the front end: no GL call
            for _b in range(12):
                sc.gap(us=40)                      # the game's tessellation, then the ICD
                if kind == "marks":
                    for _k in range(4):
                        sc.icd_mark()
                        sc.gap(us=8)
                sc.burst(14, 478, gap_cycles=170)
            sc.swap()
    elif kind == "lock":
        sc = Scene(first=0, count=frames, exe="SeriousSam.exe")
        for _ in range(frames):
            sc.clean(10)
            sc.burst(20, 480, gap_cycles=40)
            sc.lock()
            sc.gap(us=10)
            for _k in range(3):
                sc.session(64, f="gdraw.c", line=500)
                sc.gap(us=5)
            sc.unlock()
            sc.gap(us=20)
            sc.swap()
    else:
        raise ValueError(f"unknown demo kind {kind!r}")
    data = sc.finish()
    return sc, data


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("demo", help="write a demo trace and print its known answers")
    d.add_argument("kind", choices=("burst", "rtcw", "lock", "marks"))
    d.add_argument("out")
    d.add_argument("--script", help="also write the replay script for tests/native/harness/h5_fifostat_replay.c")
    d.add_argument("--frames", type=int, default=4)
    a = ap.parse_args(argv)
    sc, data = demo(a.kind, a.frames)
    with open(a.out, "wb") as f:
        f.write(data)
    if a.script:
        with open(a.script, "w") as f:
            f.write(sc.script)
    ans = {"file": a.out, "bytes": len(data), "a23e3d1": sc.a23e3d1, "frames": [
        {k: v for k, v in fr.items() if k in ("frame", "sessions", "bytes", "stall", "cycles")}
        for fr in sc.answers["frames"]]}
    if not sc.a23e3d1:
        ans["warning"] = ("NOT an a23e3d1 trace: it carries hypothetical mark records (type "
                          f"{sc.mark_type}), which that format does not define")
    print(json.dumps(ans, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
