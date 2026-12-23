"""v2play (voodoo-cleanroom/voodoo2/tools/v2play): the g2rec log -> replay script converter.

The replay is how the Voodoo 2 lane separates "the DLL drew it differently" from "the game called
it differently" (iter1222 Apply, Half-Life's right edge). These tests pin what the script holds:
the order of the calls, the control word, texture downloads dropped only where a later one with
the same arguments rewrites the same rows, GetState/SetState pairs kept inside the replaying DLL,
the vertex-list index rewrite, the bisect reads, the state compaction before the draw frames and
the forced control word, and the refusals (a dump that does not match its md5, data recorded
without G2REC_DUMP, a SetState block from outside the log).
"""
import hashlib
import json
import os
import struct
import subprocess
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TOOL = os.path.join(ROOT, "voodoo-cleanroom", "voodoo2", "tools", "v2play")
CONV = os.path.join(TOOL, "g2rec2play.py")


def fbits(v):
    return "%x" % struct.unpack("<I", struct.pack("<f", v))[0]


def vline(x, y):
    vals = [x, y, 0.0, 255.0, 10.5, 300.0, 1.0, 255.0, 1.0, 0.0, 0.0, 1.0, 0.0, 0.0, 1.0]
    return ".v " + " ".join(fbits(v) for v in vals)


def make_log(tmp, setstate_from_log=True, bad_md5=False, no_dump=False):
    binb = bytearray()

    def blk(b, note):
        off = len(binb)
        binb.extend(b)
        m5 = hashlib.md5(b).hexdigest()
        if bad_md5:
            m5 = "0" * 32
        return ".md5 %s n=%d %s%s" % (m5, len(b), note, "" if no_dump else " dump=%d" % off)

    lines = [
        "# g2rec 1 session=1 pid=1 tick=1 qpf=0", "# exe C:\\x.exe", "# dll C:\\glide2x.dll",
        "# log E:\\V2\\g2rec.log max=268435456 frames=3-4 outside=state dump=1 flush=0",
        "# sigs md5=x n=163 mode=proxy", "grGlideInit", "@env at grSstWinOpen",
        "@env win32 SST_GAMMA=1.3", "@env win32 get SST_DUALHEAD=(absent)", "@env win32 G2REC_FRAMES=3-4",
        "grSstWinOpen h:00001234 7 0 0 0 3 1", ".ret 1",
        "grTexDownloadMipMapLevelPartial 0 a:0 0 0 3 5 0x3 p:00bab498 0 1",
        blk(bytes(range(256)) * 2, "lod=0 256x256x1 rows=0-1"),
        "grTexDownloadMipMapLevelPartial 0 a:0 0 0 3 5 0x3 p:00bab498 5 5",
        blk(bytes(256), "lod=0 256x256x1 rows=5-5"),
        "@swap 1 interval=1 tick=1 qpc=0 qpcx=0 cw=027f calls=3",
        "grTexDownloadMipMapLevelPartial 0 a:0 0 0 3 5 0x3 p:00bab498 0 3",
        blk(bytes(1024), "lod=0 256x256x1 rows=0-3"),
        "grTexDownloadMipMap 1 a:10000 0x3 ti:8,0,3,10,p:00a4c010",
        blk(bytes(range(256)) * 4, "mip lods=0-8 aspect=3 fmt=10"),
        "grGlideGetState o:%s" % ("0012ff00" if setstate_from_log else "0012fe00"),
        "grGlideSetState p:0012ff00", blk(bytes(312), "state"),
        "grFogTable p:00400000", ".hex " + "00" * 64 + " n=64 fog",
        "@swap 2 interval=1 tick=1 qpc=0 qpcx=0 cw=027f calls=3", "@window 3",
        "@cw 007f frame=3 at=grDrawTriangle", "grDrawTriangle v v v",
        vline(600, 10), vline(639, 10), vline(620, 40),
        "grTexSource 0 a:0 0x3 ti:0,0,3,5,p:00000000",
        "grDrawPolygonVertexList 4 vn", vline(0, 0), vline(10, 0), vline(10, 10), vline(0, 10),
        "grDrawPolygon 3 in vn", ".i 5 9 2", vline(610, 0), vline(615, 5), vline(612, 9),
        "grLfbLock 1 1 0 0 0 o:0012f800", ".ret 1",
        "grBufferClear 0x0 0 65535",
        "@cw 027f frame=3 at=grLfbReadRegion", "grLfbReadRegion 0 0 0 640 480 1280 o:0012f000", ".ret 1",
        blk(bytes(640 * 480 * 2), "lfbr"),
        "@swap 3 interval=1 tick=1 qpc=0 qpcx=0 cw=027f calls=3", "grSstIdle",
        "@swap 4 interval=1 tick=1 qpc=0 qpcx=0 cw=027f calls=3",
        "@window-end 4", "grSstWinClose", "grGlideShutdown"]
    log = os.path.join(str(tmp), "g2rec.log")
    with open(log, "w", newline="\r\n") as f:
        f.write("\n".join(lines) + "\n")
    with open(log + ".bin", "wb") as f:
        f.write(binb)
    return log


def convert(tmp, log, extra=()):
    out, meta = os.path.join(str(tmp), "PLAY.BIN"), os.path.join(str(tmp), "play.json")
    r = subprocess.run([sys.executable, CONV, log, "--draw-frames", "3-4", "--out", out, "--meta", meta]
                       + list(extra), capture_output=True, text=True)
    return r, out, meta


def decode(out, meta):
    m = json.load(open(meta))
    b = open(out, "rb").read()
    magic, nfn, ncmd, ndata, nrel, _ = struct.unpack_from("<4sIIIII", b, 0)
    assert magic == b"V2P1"
    assert len(b) == 24 + nfn * 40 + ncmd * 4 + nrel * 4 + ndata
    cmds = struct.unpack_from("<%dI" % ncmd, b, 24 + nfn * 40)
    rel = struct.unpack_from("<%dI" % nrel, b, 24 + nfn * 40 + ncmd * 4)
    data = b[24 + nfn * 40 + ncmd * 4 + nrel * 4:]
    ops, i = [], 0
    while i < len(cmds):
        op = cmds[i]
        if op == 1:
            fn, n, mask = cmds[i + 1:i + 4]
            ops.append(("CALL", m["functions"][fn], list(cmds[i + 4:i + 4 + n]), mask))
            i += 4 + n
        elif op in (2, 5):
            ops.append(("CW" if op == 2 else "MARK", cmds[i + 1]))
            i += 2
        elif op == 3:
            ops.append(("READ",) + tuple(cmds[i + 1:i + 8]))
            i += 8
        else:
            assert op == 4 and i == len(cmds) - 1
            ops.append(("END",))
            i += 1
    return m, ops, rel, data


def test_script_order_and_contents(tmp_path):
    log = make_log(tmp_path)
    r, out, meta = convert(tmp_path, log, ["--bisect-frame", "3"])
    assert r.returncode == 0, r.stderr
    m, ops, rel, data = decode(out, meta)
    names = [o[1] for o in ops if o[0] == "CALL"]
    # the first partial download (rows 0-1) is rewritten by the later rows 0-3: dropped; 5-5 kept
    assert m["dropped_downloads"] == 1
    parts = [o for o in ops if o[0] == "CALL" and o[1] == "_grTexDownloadMipMapLevelPartial@40"]
    assert [p[2][8:10] for p in parts] == [[5, 5], [0, 3]]
    # the window opens with the hwnd made 0 and the game's 3 colour buffers
    win = [o for o in ops if o[0] == "CALL" and o[1] == "_grSstWinOpen@28"][0]
    assert win[2] == [0, 7, 0, 0, 0, 3, 1]
    # GetState and SetState share one block of the replaying DLL
    gs = [o for o in ops if o[0] == "CALL" and o[1] == "_grGlideGetState@4"][0]
    ss = [o for o in ops if o[0] == "CALL" and o[1] == "_grGlideSetState@4"][0]
    assert gs[2] == ss[2] and gs[3] == 1 and ss[3] == 1
    # the GrTexInfo's data pointer is one relocation, pointing at the mip data
    assert len(rel) == 1
    mip = [o for o in ops if o[0] == "CALL" and o[1] == "_grTexDownloadMipMap@16"][0]
    assert rel[0] == mip[2][3] + 16
    off = struct.unpack_from("<I", data, rel[0])[0]
    assert data[off:off + 1024] == bytes(range(256)) * 4
    # the control word goes before the call it was logged for, the read keeps its place
    i_cw = ops.index(("CW", 0x7F))
    assert ops[i_cw + 1][0] == "READ" and ops[i_cw + 2][1] == "_grDrawTriangle@12"
    # grDrawPolygon gets the logged vertices and the index list 0..n-1
    poly = [o for o in ops if o[0] == "CALL" and o[1] == "_grDrawPolygon@12"][0]
    assert struct.unpack_from("<3i", data, poly[2][1]) == (0, 1, 2)
    assert struct.unpack_from("<f", data, poly[2][2])[0] == 610.0
    # bisect reads: before the frame's first draw, after the two draws reaching x 608-639 and after
    # the clear; not after the polygon list at x 0-10; then the game's snapshot read, last
    kinds = [(r["kind"], (r.get("after") or "").split(" ")[0]) for r in m["reads"]]
    assert kinds == [("bisect", ""), ("bisect", "grDrawTriangle"), ("bisect", "grDrawPolygon"),
                     ("bisect", "grBufferClear"), ("snap", "")]
    assert m["snap_reads"] == [4]
    # what is not replayed is counted, never silent
    assert m["skipped"].get("grLfbLock (lfb)") == 1 and m["skipped"].get("grSstIdle (query)") == 1
    assert names[-1] == "_grBufferSwap@4" and ops[-1] == ("END",)
    assert "SST_GAMMA=1.3" in m["env"]


def test_bisect_reads_cover_the_rows_asked_for_and_are_capped(tmp_path):
    log = make_log(tmp_path)
    r, out, meta = convert(tmp_path, log, ["--bisect-frame", "3", "--bisect-rows", "207-361"])
    assert r.returncode == 0, r.stderr
    m, ops, _, _ = decode(out, meta)
    reads = [o for o in ops if o[0] == "READ"]
    # READ buffer, x, y, w, h, 0, id: the bisect reads are x 608-639, rows 207-361; the snapshot keeps its own
    assert [o[1:6] for o in reads[:4]] == [(1, 608, 207, 32, 155)] * 4
    assert m["bisect"]["rows"] == [207, 361]
    r, _, _ = convert(tmp_path, log, ["--bisect-frame", "3", "--max-reads", "3"])
    assert r.returncode != 0 and "--max-reads" in (r.stderr + r.stdout)


def test_lock_reads_put_a_read_where_the_game_locks_to_read(tmp_path):
    log = make_log(tmp_path)
    # make the synthetic game's one lock (frame 3) a READ_ONLY lock of the back buffer
    with open(log, newline="") as f:
        text = f.read()
    assert text.count("grLfbLock 1 1 0 0 0") == 1
    with open(log, "w", newline="") as f:
        f.write(text.replace("grLfbLock 1 1 0 0 0", "grLfbLock 0 1 0 0 0"))
    r, out, meta = convert(tmp_path, log, ["--lock-reads", "640x480"])
    assert r.returncode == 0, r.stderr
    m, ops, _, _ = decode(out, meta)
    kinds = [x["kind"] for x in m["reads"]]
    assert kinds.count("snaplock") == 1 and m["skipped"].get("grLfbLock (lfb, read back in its place)") == 1
    rd = [o for o in ops if o[0] == "READ" and m["reads"][o[7]]["kind"] == "snaplock"][0]
    assert rd[1:6] == (1, 0, 0, 640, 480)
    # without --lock-reads the same lock is only counted
    r, out, meta = convert(tmp_path, log)
    assert r.returncode == 0 and json.load(open(meta))["skipped"].get("grLfbLock (lfb)") == 1
    assert m["reads"][rd[7]]["id"] in m["snap_reads"]


def test_refuses_a_dump_that_does_not_match(tmp_path):
    r, _, _ = convert(tmp_path, make_log(tmp_path, bad_md5=True))
    assert r.returncode != 0 and "does not match its md5" in (r.stderr + r.stdout)


def test_refuses_data_recorded_without_a_dump(tmp_path):
    r, _, _ = convert(tmp_path, make_log(tmp_path, no_dump=True))
    assert r.returncode != 0 and "G2REC_DUMP=1" in (r.stderr + r.stdout)


def test_refuses_a_setstate_block_from_outside_the_log(tmp_path):
    r, _, _ = convert(tmp_path, make_log(tmp_path, setstate_from_log=False))
    assert r.returncode != 0 and "grGlideSetState" in (r.stderr + r.stdout)


def test_draw_frames_must_be_in_the_window(tmp_path):
    log = make_log(tmp_path)
    out, meta = os.path.join(str(tmp_path), "P.BIN"), os.path.join(str(tmp_path), "p.json")
    r = subprocess.run([sys.executable, CONV, log, "--draw-frames", "2-3", "--out", out, "--meta", meta],
                       capture_output=True, text=True)
    assert r.returncode != 0 and "not all inside" in (r.stderr + r.stdout)


def make_state_log(tmp):
    """a session whose state is set many times before the draw frame (as Half-Life does: about 600
    grTexSource and 800 grHints a frame), with one call that is not a pure setter"""
    lines = [
        "# g2rec 1 session=1 pid=1 tick=1 qpf=0", "# exe C:\\x.exe", "# dll C:\\glide2x.dll",
        "# log E:\\V2\\g2rec.log max=268435456 frames=3-4 outside=state dump=1 flush=0",
        "# sigs md5=x n=163 mode=proxy", "@cw 027f frame=1 at=grGlideInit", "grGlideInit",
        "grSstWinOpen h:00001234 7 0 0 0 3 1", ".ret 1",
        "grTexSource 0 a:0 0x3 ti:0,0,3,5,p:00000000",
        "grTexSource 1 a:100 0x3 ti:0,0,3,5,p:00000000",
        "grColorCombine 3 8 0 1 0", "grHints 0 0x10", "grFogTable p:00400000", ".hex " + "00" * 64 + " n=64 fog",
        "@swap 1 interval=1 tick=1 qpc=0 qpcx=0 cw=027f calls=3",
        "grTexSource 0 a:200 0x3 ti:0,0,3,5,p:00000000", "grColorCombine 1 0 0 1 0", "grHints 0 0x0",
        "@swap 2 interval=1 tick=1 qpc=0 qpcx=0 cw=027f calls=3", "@window 3",
        "grTexSource 0 a:300 0x3 ti:0,0,3,5,p:00000000", "grTexSource 0 a:400 0x3 ti:0,0,3,5,p:00000000",
        "grDrawTriangle v v v", vline(600, 10), vline(639, 10), vline(620, 40),
        "@swap 3 interval=1 tick=1 qpc=0 qpcx=0 cw=027f calls=3",
        "@swap 4 interval=1 tick=1 qpc=0 qpcx=0 cw=027f calls=3",
        "@window-end 4", "grSstWinClose", "grGlideShutdown"]
    log = os.path.join(str(tmp), "g2state.log")
    with open(log, "w", newline="\r\n") as f:
        f.write("\n".join(lines) + "\n")
    with open(log + ".bin", "wb") as f:
        f.write(b"")
    return log


def test_compact_state_keeps_the_last_setting_before_the_draw_frames(tmp_path):
    log = make_state_log(tmp_path)
    r, out, meta = convert(tmp_path, log)
    assert r.returncode == 0, r.stderr
    m, ops, _, _ = decode(out, meta)
    full = [(o[1], o[2][:2]) for o in ops if o[0] == "CALL"]
    assert m["compacted_state_calls"] == 0
    r, out, meta = convert(tmp_path, log, ["--compact-state"])
    assert r.returncode == 0, r.stderr
    m, ops, _, _ = decode(out, meta)
    calls = [(o[1], o[2][:2]) for o in ops if o[0] == "CALL"]
    # before the draw frame: only the last grTexSource on TMU 0 (address 0x200), the one on TMU 1,
    # the last grColorCombine and the last grHints of type 0; grFogTable is not a pure setter: kept
    assert m["compacted_state_calls"] == 3
    assert ("_grTexSource@16", [0, 0x0]) not in calls and ("_grTexSource@16", [0, 0x200]) in calls
    assert ("_grTexSource@16", [1, 0x100]) in calls
    assert ("_grColorCombine@20", [3, 8]) not in calls and ("_grColorCombine@20", [1, 0]) in calls
    assert ("_grHints@8", [0, 0x10]) not in calls and ("_grHints@8", [0, 0]) in calls
    assert any(c[0] == "_grFogTable@4" for c in calls)
    # the draw frames are never compacted: both of frame 3's grTexSource calls stay, in order
    i3 = [c for c in calls if c[0] == "_grTexSource@16" and c[1][1] in (0x300, 0x400)]
    assert i3 == [("_grTexSource@16", [0, 0x300]), ("_grTexSource@16", [0, 0x400])]
    assert len(full) - len(calls) == 3


def test_force_cw_puts_one_control_word_on_every_call(tmp_path):
    log = make_state_log(tmp_path)
    r, out, meta = convert(tmp_path, log, ["--force-cw", "007f"])
    assert r.returncode == 0, r.stderr
    m, ops, _, _ = decode(out, meta)
    assert m["force_cw"] == "007f"
    assert ops[0] == ("CW", 0x7F)
    assert {o[1] for o in ops if o[0] == "CW"} == {0x7F}
    r, out, meta = convert(tmp_path, log)
    m, ops, _, _ = decode(out, meta)
    assert m["force_cw"] is None and ops[0] == ("CW", 0x27F)


def test_replayer_source_rules():
    src = open(os.path.join(TOOL, "v2play.c")).read()
    # no C runtime, no 3dfx header: names looked up as decorated exports at run time
    assert "#include <windows.h>" in src and "glide.h" not in src
    assert "GetProcAddress(glide, name)" in src
    # esp is restored after every call, whatever the callee pops
    assert "movl %%edi, %%esp" in src
    build = open(os.path.join(TOOL, "build.sh")).read()
    assert "-nostdlib" in build and "KERNEL32.dll" in build and "cmov" in build
