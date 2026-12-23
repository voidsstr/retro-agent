#!/usr/bin/env python3
"""g2rec2play.py - turn a g2rec log recorded with G2REC_DUMP=1 into a V2PLAY script (README.md
beside this file).

  python3 g2rec2play.py LOG --draw-frames 415-420 --out PLAY.BIN --meta play.json \\
      [--session 1] [--bisect-frame 420 --bisect-x 608-639] [--bisect-buffer 1]

What the script holds, in the log's order:
  - every setup, state and texture call of the session up to the end of the last draw frame
    (texture downloads before the first draw frame are dropped only where a later download with
    the same arguments rewrites exactly the same rows: the bytes those rows end up holding are the
    same either way);
  - every buffer swap (@swap lines), with the game's interval;
  - every draw and LFB write of the draw frames (only the window's frames carry them);
  - each grLfbReadRegion of the draw frames as a READ (the game's own snapshot reads);
  - with --bisect-frame: a READ of the band --bisect-x, whole height, after every draw of that
    frame whose vertices reach the band (and one before the frame's first draw);
  - the x87 control word the game had at each call (@cw lines), as CW records.
With --compact-state, a state call before the first draw frame is also left out where a later call
of the same function (on the same TMU, or of the same hint type) before the first draw frame sets
the same state again: only the last value reaches the first draw. That keeps a long session's
script small enough to upload; the replay's own snapshot reads, compared with the game's, are what
say the state it reached is the game's.
With --force-cw HEX every CW record carries that word instead of the game's (one more at the start),
to ask whether the pictures depend on the control word the calls are made under.
Queries are not replayed (they change no pixel), nor grLfbLock/Unlock (the bytes a game writes
through a lock pointer are not in the log - counted in the meta as 'lfb_lock_skipped').

Every data block is checked against the md5 the recorder logged before it goes in the script.
"""
import argparse
import hashlib
import json
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SIGS = os.path.join(HERE, "..", "g2rec", "sigs.txt")
OP_CALL, OP_CW, OP_READ, OP_END, OP_MARK = 1, 2, 3, 4, 5
NAMELEN = 40
SNAP = 786432.0                       # 3 * 2^18: a game's x/y snap bias, if it adds one

SETUP_REPLAY = {"grGlideInit", "grSstQueryHardware", "grSstSelect", "grSstWinOpen",
                "grGlideShamelessPlug", "grSstControl", "grSstVidMode", "grSstConfigPipeline",
                "guMPInit"}
SETUP_END = {"grSstWinClose", "grGlideShutdown"}
TEX_DL = {"grTexDownloadMipMap", "grTexDownloadMipMapLevel", "grTexDownloadMipMapLevelPartial",
          "grTexDownloadTable", "grTexDownloadTablePartial"}
# --compact-state: functions whose last call before the first draw frame is the only one that
# matters there - each sets state and nothing else. The value is the argument that keys it (the TMU,
# or the hint type); None = one state for the whole function.
COMPACT_KEY = {
    "grAlphaBlendFunction": None, "grAlphaCombine": None, "grAlphaControlsITRGBLighting": None,
    "grAlphaTestFunction": None, "grAlphaTestReferenceValue": None, "grChromakeyMode": None,
    "grChromakeyValue": None, "grClipWindow": None, "grColorCombine": None, "grColorMask": None,
    "grConstantColorValue": None, "grConstantColorValue4": None, "grCullMode": None,
    "grDepthBiasLevel": None, "grDepthBufferFunction": None, "grDepthBufferMode": None,
    "grDepthMask": None, "grDitherMode": None, "grFogColorValue": None, "grFogMode": None,
    "grHints": 0, "grTexClampMode": 0, "grTexCombine": 0, "grTexFilterMode": 0,
    "grTexLodBiasValue": 0, "grTexMipMapMode": 0, "grTexSource": 0,
}
OUT_SIZE = {"grGlideGetState": 312, "grSstQueryHardware": 4096, "grSstQueryBoards": 4096,
            "grGlideGetVersion": 128, "grTriStats": 4, "grSstPerfStats": 64}


def load_sigs(path=SIGS):
    sigs = {}
    for line in open(path, encoding="ascii"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        tok = line.split()
        export, cls, ret = tok[0], tok[1], tok[2]
        args = [tuple(t.split(":", 1)) for t in tok[3:] if not t.startswith("!")]
        name = export.split("@")[0][1:]
        sigs[name] = {"export": export, "cls": cls, "ret": ret, "args": args,
                      "pop": int(export.split("@")[1])}
    return sigs


def parse_log(path, session):
    """the session's header fields and events: ('call', dict) / ('at', line) / ('alarm', line)"""
    hdr, events, cur, on = {}, [], None, False
    with open(path, "rb") as f:
        for raw in f:
            ln = raw.decode("latin-1").rstrip("\r\n")
            if ln.startswith("# g2rec "):
                m = re.search(r"session=(\d+)", ln)
                on = bool(m) and int(m.group(1)) == session
                cur = None
                continue
            if not on:
                continue
            if ln.startswith("#"):
                m = re.match(r"^# log (.*) max=(\d+) frames=(\S+) outside=(\S+) dump=(\d+) flush=(\d+)$", ln)
                if m:
                    hdr.update(log=m.group(1), frames=m.group(3), outside=m.group(4), dump=int(m.group(5)))
                elif ln.startswith("# next "):
                    hdr["next"] = ln[7:]
                elif ln.startswith("# dll "):
                    hdr["dll"] = ln[6:]
                continue
            if ln.startswith("."):
                if cur is None:
                    raise SystemExit("a continuation line with no call: %r" % ln[:80])
                cur["cont"].append(ln)
            elif ln.startswith("@"):
                events.append(("at", ln))
                cur = None
            elif ln.startswith("!!!"):
                events.append(("alarm", ln))
                cur = None
            elif ln:
                if ln.endswith(" +trunc"):
                    raise SystemExit("a truncated call line: %r" % ln[:80])
                parts = ln.split(" ")
                cur = {"name": parts[0], "toks": parts[1:], "cont": [], "line": ln}
                events.append(("call", cur))
    if not hdr:
        raise SystemExit("session %d not in %s" % (session, path))
    return hdr, events


class Script:
    def __init__(self):
        self.fns, self.fidx, self.cmd, self.data = [], {}, [], bytearray()
        self.reads, self.reloc = [], []

    def fn(self, export):
        if export not in self.fidx:
            if len(export) >= NAMELEN:
                raise SystemExit("export name too long: %s" % export)
            self.fidx[export] = len(self.fns)
            self.fns.append(export)
        return self.fidx[export]

    def blob(self, b, align=8):
        while len(self.data) % align:
            self.data.append(0)
        off = len(self.data)
        self.data += b
        return off

    def call(self, export, args, ptrmask):
        self.cmd += [OP_CALL, self.fn(export), len(args), ptrmask] + [a & 0xFFFFFFFF for a in args]

    def cw(self, w):
        self.cmd += [OP_CW, w & 0xFFFF]

    def mark(self, i):
        self.cmd += [OP_MARK, i]

    def read(self, buffer, x, y, w, h, meta):
        rid = len(self.reads)
        self.cmd += [OP_READ, buffer, x, y, w, h, 0, rid]
        meta = dict(meta, id=rid, buffer=buffer, x=x, y=y, w=w, h=h)
        self.reads.append(meta)
        return rid

    def bytes(self):
        self.cmd.append(OP_END)
        head = struct.pack("<4sIIIII", b"V2P1", len(self.fns), len(self.cmd), len(self.data),
                           len(self.reloc), 0)
        names = b"".join(n.encode("ascii").ljust(NAMELEN, b"\0") for n in self.fns)
        return (head + names + struct.pack("<%dI" % len(self.cmd), *self.cmd)
                + struct.pack("<%dI" % len(self.reloc), *self.reloc) + bytes(self.data))


def num(tok):
    if tok.startswith("0x"):
        return int(tok, 16)
    return int(tok)


def vert_bytes(line):
    f = line.split()[1:]
    if f == ["null"]:
        return None
    if len(f) != 15:
        raise SystemExit("a vertex line without 15 fields: %r" % line[:80])
    return struct.pack("<15I", *[int(x, 16) for x in f])


def data_block(cont, binf, binmap):
    """the bytes of the call's .md5/.hex line, md5-checked; None for '.md5 null'"""
    for ln in cont:
        if ln.startswith(".hex "):
            parts = ln.split()
            b = bytes.fromhex(parts[1])
            return b
        if ln.startswith(".md5 "):
            parts = ln.split()
            if parts[1] == "null":
                return None
            if parts[1] == "skipped":
                raise SystemExit("data the recorder could not size: %s" % ln)
            m5, n = parts[1], int(parts[2][2:])
            dm = re.search(r" dump=(\d+)$", ln)
            if not dm:
                raise SystemExit("no dump= on %r - record with G2REC_DUMP=1" % ln[:80])
            off = int(dm.group(1))
            binf.seek(off)
            b = binf.read(n)
            if len(b) != n or hashlib.md5(b).hexdigest() != m5:
                raise SystemExit("the dump at %d does not match its md5 (%s)" % (off, ln[:80]))
            return b
    raise SystemExit("no data line for a pointer argument")


def frames_set(spec):
    out = set()
    for part in spec.split(","):
        if "-" in part:
            a, b = part.split("-")
            out.update(range(int(a), int(b) + 1))
        elif part:
            out.add(int(part))
    return out


def dl_key(name, a):
    """(key, rows) of a texture download: same key = same bytes for the same rows"""
    if name == "grTexDownloadMipMap":
        return ("mip",) + tuple(a[:3]) + tuple(a[3]), None
    if name == "grTexDownloadMipMapLevel":
        return ("lvl",) + tuple(a[:7]), None
    if name == "grTexDownloadMipMapLevelPartial":
        return ("lvl",) + tuple(a[:7]), (a[8], a[9])
    if name == "grTexDownloadTable":
        return ("tab", a[0], a[1]), None
    if name == "grTexDownloadTablePartial":
        return ("tab", a[0], a[1]), (a[3], a[4])
    return None, None


def covered(rows, later):
    """rows (None = all) inside the union of the later writes (None in later = all)"""
    if None in later:
        return True
    if rows is None:
        return False
    need = set(range(rows[0], rows[1] + 1))
    for r in later:
        need -= set(range(r[0], r[1] + 1))
        if not need:
            return True
    return not need


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("log")
    ap.add_argument("--bin", default="")
    ap.add_argument("--session", type=int, default=1)
    ap.add_argument("--draw-frames", required=True, help="first-last frame whose draws are replayed")
    ap.add_argument("--bisect-frame", type=int, default=0)
    ap.add_argument("--bisect-x", default="608-639")
    ap.add_argument("--bisect-rows", default="0-479", help="the rows each bisect read covers")
    ap.add_argument("--bisect-buffer", type=int, default=1, help="1 = GR_BUFFER_BACKBUFFER")
    ap.add_argument("--max-reads", type=int, default=2000,
                    help="refuse a script with more bisect reads than this (each is read back on the box)")
    ap.add_argument("--lock-reads", default="", metavar="WxH",
                    help="also read the locked buffer (WxH from 0,0) wherever the game takes a read lock "
                         "(grLfbLock with GR_LFB_READ_ONLY) in the draw frames: a game that reads pixels "
                         "through a lock pointer leaves no pixels in the log, so these reads are compared "
                         "with the game's own saved picture instead")
    ap.add_argument("--no-dedupe", action="store_true")
    ap.add_argument("--force-cw", default="", metavar="HEX",
                    help="make every call under this x87 control word instead of the game's (an experiment)")
    ap.add_argument("--compact-state", action="store_true",
                    help="leave out a state call before the first draw frame that a later one of the "
                         "same function (and TMU / hint type) sets again before that frame")
    ap.add_argument("--out", required=True)
    ap.add_argument("--meta", required=True)
    a = ap.parse_args()
    sigs = load_sigs()
    hdr, events = parse_log(a.log, a.session)
    window = frames_set(hdr.get("frames", ""))
    d0, d1 = [int(x) for x in a.draw_frames.split("-")]
    if not set(range(d0, d1 + 1)) <= window:
        raise SystemExit("draw frames %d-%d are not all inside the log's window %s" % (d0, d1, hdr.get("frames")))
    bx0, bx1 = [int(x) for x in a.bisect_x.split("-")]
    by0, by1 = [int(x) for x in a.bisect_rows.split("-")]
    binf = open(a.bin or a.log + ".bin", "rb")

    # pass 1: frame of every event; which texture downloads before d0 a later one makes dead
    frame, ev_frame = 1, []
    for kind, ev in events:
        ev_frame.append(frame)
        if kind == "at" and ev.startswith("@swap "):
            frame = int(ev.split()[1]) + 1
    dead = set()
    if not a.no_dedupe:
        later = {}
        for i in range(len(events) - 1, -1, -1):
            kind, ev = events[i]
            if kind != "call" or ev["name"] not in TEX_DL or ev_frame[i] >= d0:
                continue
            args = parse_plain_args(ev, sigs)
            key, rows = dl_key(ev["name"], args)
            lst = later.setdefault(key, [])
            if covered(rows, lst):
                dead.add(i)
            else:
                lst.append(rows)

    compacted = set()
    if a.compact_state:
        seen = set()
        for i in range(len(events) - 1, -1, -1):
            kind, ev = events[i]
            if kind != "call" or ev_frame[i] >= d0 or ev["name"] not in COMPACT_KEY:
                continue
            kx = COMPACT_KEY[ev["name"]]
            key = (ev["name"],) if kx is None else (ev["name"], ev["toks"][kx])
            if key in seen:
                compacted.add(i)
            else:
                seen.add(key)
    dead |= compacted

    sc = Script()
    meta = {"log": os.path.abspath(a.log), "session": a.session, "window": hdr.get("frames"),
            "draw_frames": [d0, d1], "bisect": None, "skipped": {},
            "dropped_downloads": len(dead) - len(compacted), "compacted_state_calls": len(compacted),
            "calls": 0, "alarms": [], "env": [], "snap_reads": []}
    if a.bisect_frame:
        meta["bisect"] = {"frame": a.bisect_frame, "x": [bx0, bx1], "rows": [by0, by1], "buffer": a.bisect_buffer}
    force_cw = int(a.force_cw, 16) if a.force_cw else None
    meta["force_cw"] = "%04x" % force_cw if force_cw is not None else None
    if force_cw is not None:
        sc.cw(force_cw)
    outs = {}                         # game out-pointer address -> script data offset
    last_cw = None
    bis_started = False
    ended = False

    def skip(name, why):
        k = "%s (%s)" % (name, why)
        meta["skipped"][k] = meta["skipped"].get(k, 0) + 1

    for i, (kind, ev) in enumerate(events):
        fr = ev_frame[i]
        if fr > d1:
            break
        if kind == "alarm":
            meta["alarms"].append(ev)
            continue
        if kind == "at":
            if ev.startswith("@swap "):
                m = re.search(r"interval=(\d+)", ev)
                sc.call("_grBufferSwap@4", [int(m.group(1)) if m else 1], 0)
                meta["calls"] += 1
                n = int(ev.split()[1])
                if d0 <= n + 1 <= d1:
                    sc.mark(n + 1)
            elif ev.startswith("@cw "):
                w = int(ev.split()[1], 16) if force_cw is None else force_cw
                sc.cw(w)
                last_cw = w
            if ev.startswith("@env at "):
                meta["_envat"] = ev
            elif ev.startswith("@env win32 ") and meta.get("_envat") == "@env at grSstWinOpen":
                meta["env"].append(ev[len("@env win32 "):])
            continue
        name = ev["name"]
        sig = sigs.get(name)
        if sig is None:
            raise SystemExit("not in sigs.txt: %s" % name)
        cls = sig["cls"]
        if i in dead:
            continue
        if name in SETUP_END:
            ended = True
            break
        if cls == "setup" and name not in SETUP_REPLAY:
            skip(name, "setup")
            continue
        if cls in ("query", "misc"):
            skip(name, cls)
            continue
        if cls == "draw" and not (d0 <= fr <= d1):
            skip(name, "draw outside the draw frames")
            continue
        if cls == "lfb":
            if name == "grLfbReadRegion" and d0 <= fr <= d1:
                t = ev["toks"]
                src, x, y, w, h = num(t[0]), num(t[1]), num(t[2]), num(t[3]), num(t[4])
                md = [c for c in ev["cont"] if c.startswith(".md5 ")]
                rid = sc.read(src, x, y, w, h, {"kind": "snap", "frame": fr, "event": i,
                                                "game_md5": md[0].split()[1] if md else None,
                                                "game_dump": md[0] if md else None})
                meta["snap_reads"].append(rid)
                continue
            if name == "grLfbLock" and a.lock_reads and d0 <= fr <= d1 and (num(ev["toks"][0]) & 1) == 0:
                lw, lh = [int(v) for v in a.lock_reads.lower().split("x")]
                rid = sc.read(num(ev["toks"][1]), 0, 0, lw, lh, {"kind": "snaplock", "frame": fr, "event": i,
                                                                 "game_md5": None, "game_dump": None})
                meta["snap_reads"].append(rid)
                skip(name, "lfb, read back in its place")
                continue
            if name in ("grLfbWriteRegion", "guFbWriteRegion") and d0 <= fr <= d1:
                pass                                   # replayed below with its data
            else:
                skip(name, "lfb")
                continue
        args, mask = build_args(ev, sig, sc, binf, outs)
        if (cls == "draw" or name in ("grLfbWriteRegion", "guFbWriteRegion")) and a.bisect_frame == fr:
            if not bis_started:
                sc.read(a.bisect_buffer, bx0, by0, bx1 - bx0 + 1, by1 - by0 + 1,
                        {"kind": "bisect", "frame": fr, "event": i, "after": None})
                bis_started = True
        sc.call(sig["export"], args, mask)
        meta["calls"] += 1
        if (cls == "draw" or name in ("grLfbWriteRegion", "guFbWriteRegion")) and a.bisect_frame == fr:
            xs = draw_xs(ev)
            if not xs or (max(xs) >= bx0 - 1 and min(xs) <= bx1 + 1):
                sc.read(a.bisect_buffer, bx0, by0, bx1 - bx0 + 1, by1 - by0 + 1,
                        {"kind": "bisect", "frame": fr, "event": i, "after": ev["line"][:200],
                         "xs": [min(xs), max(xs)] if xs else None, "cw": last_cw})
    nb = sum(1 for r in sc.reads if r.get("kind") == "bisect")
    if nb > a.max_reads:
        raise SystemExit("%d bisect reads, more than --max-reads %d: narrow --bisect-x/--bisect-rows" % (nb, a.max_reads))
    meta["ended_at_session_end"] = ended
    meta.pop("_envat", None)
    meta["reads"] = sc.reads
    meta["functions"] = sc.fns
    blob = sc.bytes()
    with open(a.out, "wb") as f:
        f.write(blob)
    meta["script"] = {"bytes": len(blob), "md5": hashlib.md5(blob).hexdigest(), "data": len(sc.data),
                      "cmd_words": len(sc.cmd)}
    with open(a.meta, "w") as f:
        json.dump(meta, f, indent=1)
    print(json.dumps({k: meta[k] for k in ("calls", "dropped_downloads", "compacted_state_calls", "skipped",
                                           "script", "alarms")}, indent=1))
    print("reads: %d (%d snapshot reads)" % (len(sc.reads), len(meta["snap_reads"])))


def parse_plain_args(ev, sigs):
    """the integer view of a texture download's arguments (for the dedupe key)"""
    sig = sigs[ev["name"]]
    out = []
    for (an, ty), tok in zip(sig["args"], ev["toks"]):
        if ty == "ti":
            out.append(tuple(int(x) for x in tok[3:].split(",")[:4]))
        elif ty in ("p", "o", "h", "fn") or tok.startswith(("p:", "o:")):
            out.append(0)
        elif tok.startswith("a:"):
            out.append(int(tok[2:], 16))
        elif tok.startswith("f:"):
            out.append(int(tok[2:], 16))
        else:
            out.append(num(tok))
    return out


def draw_xs(ev):
    xs = []
    for c in ev["cont"]:
        if c.startswith(".v ") and c != ".v null" and not c.startswith((".v +", ".v bad")):
            f = c.split()[1:]
            x = struct.unpack("<f", struct.pack("<I", int(f[0], 16)))[0]
            if x > SNAP / 2:
                x -= SNAP
            xs.append(x)
    return xs


def build_args(ev, sig, sc, binf, outs):
    toks, cont = ev["toks"], list(ev["cont"])
    if len(toks) != len(sig["args"]):
        raise SystemExit("%s: %d tokens for %d arguments: %r" % (ev["name"], len(toks), len(sig["args"]), ev["line"][:100]))
    vlines = [c for c in cont if c.startswith(".v")]
    ilines = [c for c in cont if c.startswith(".i")]
    args, mask = [], 0
    vi = 0
    has_in = any(ty == "in" for _, ty in sig["args"])
    nvl = None
    for k, ((an, ty), tok) in enumerate(zip(sig["args"], toks)):
        if tok in ("null",) or tok.endswith(":null"):
            args.append(0)
            continue
        if ty == "v":
            vb = vert_bytes(vlines[vi])
            vi += 1
            if vb is None:
                args.append(0)
            else:
                args.append(sc.blob(vb))
                mask |= 1 << k
        elif ty == "vn":
            rest = vlines[vi:]
            if any(r.startswith((".v +", ".v bad")) for r in rest):
                raise SystemExit("%s: a vertex list the recorder did not log whole" % ev["name"])
            vb = b"".join(vert_bytes(r) for r in rest)
            vi = len(vlines)
            nvl = len(rest)
            args.append(sc.blob(vb))
            mask |= 1 << k
        elif ty == "in":
            args.append(None)          # filled once the vertex list is known
            mask |= 1 << k
        elif ty == "ti":
            p = tok[3:].split(",")
            small, large, aspect, fmt = (int(x) for x in p[:4])
            dptr = int(p[4][2:], 16)
            data_off = 0
            if dptr and any(c.startswith((".md5 ", ".hex ")) for c in cont):
                b = data_block(cont, binf, None)
                if b is not None:
                    data_off = sc.blob(b)
            tib = struct.pack("<5I", small, large, aspect, fmt, 0)
            toff = sc.blob(tib)
            if data_off:
                # the GrTexInfo's data pointer is relocated by the replayer: store the offset and
                # mark it with a second record below
                struct.pack_into("<I", sc.data, toff + 16, data_off)
                sc.reloc.append(toff + 16)
            args.append(toff)
            mask |= 1 << k
        elif ty == "p":
            addr = int(tok[2:], 16)
            if ev["name"] == "grGlideSetState":
                if addr not in outs:
                    raise SystemExit("grGlideSetState of a block no grGlideGetState in the log wrote: "
                                     "the block is the recording DLL's own layout")
                args.append(outs[addr])
            else:
                b = data_block(cont, binf, None)
                if b is None:
                    args.append(0)
                    continue
                args.append(sc.blob(b))
            mask |= 1 << k
        elif ty == "out":
            addr = int(tok[2:], 16)
            off = sc.blob(bytes(OUT_SIZE.get(ev["name"], 4096)))
            outs[addr] = off
            args.append(off)
            mask |= 1 << k
        elif ty in ("h", "fn"):
            args.append(0)
        elif tok.startswith(("a:", "f:")):
            args.append(int(tok[2:], 16))
        elif ty == "s":
            raise SystemExit("%s: a string argument is not replayed" % ev["name"])
        else:
            args.append(num(tok))
    if has_in:
        k = [j for j, (_, ty) in enumerate(sig["args"]) if ty == "in"][0]
        if not ilines:
            raise SystemExit("%s: no index line" % ev["name"])
        n = len(ilines[0].split()) - 1
        args[k] = sc.blob(struct.pack("<%di" % n, *range(n)))
    return args, mask


if __name__ == "__main__":
    main()
