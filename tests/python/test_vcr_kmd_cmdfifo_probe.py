"""vcr-kmd: the Direct3D command FIFO's probe tests and the runner's ring
verdict (design evidence/d3dplan_1112/designs/G47.md section 5, 2026-12-22,
clean-room lane; NOT YET RUN on the 86Box bed or on silicon).

  - tools/d3dprobe.c fifolap / fifosync: the colour helpers from their TRUE
    source, compiled on the host - every fifolap tile unique in its layer,
    every layer its own, none black (the clear); every fifosync T_i unique;
    a right pixel compares equal at 16 bpp (bit-replicated read back), at 32
    bpp through an iterator a count or two off, and on a 1555 back buffer -
    and a raw 888 compare would have failed every right pixel at 16 bpp;
  - the two checks and perf --scene setup are explicit (never in the default
    list), and d3dprobe.exe refuses a scene it cannot mean;
  - d3dprobe_run.py --expect-fifo on|off: cmdfifo_verdict() on synthetic
    flight-recorder slices, every way a run can fail it, and the runner's own
    main path against a fake agent (the ring read BEFORE the upload and AFTER
    the probe exits, never during it; an unreadable ring refuses the run).

The 515 numbers and the count line's text come from the driver's own source,
so a renumbering or a reworded line fails here, not on the bed.
"""
import argparse
import asyncio
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
KMD = REPO / "voodoo-cleanroom" / "vcr-kmd"
sys.path.insert(0, str(KMD / "tools"))

import d3dprobe_run  # noqa: E402  (imports the client; nothing here connects anywhere)
import vcrlog  # noqa: E402


@pytest.fixture(autouse=True)
def _nothing_connects(monkeypatch):
    """the runner's main path runs here against a fake agent: a socket opened
    from these tests is recorded and FAILS the test instead of reaching a box"""
    tried = []

    def refuse(what):
        def boom(*a, **k):
            tried.append(what)
            raise OSError(f"network blocked in the G47 probe tests ({what})")
        return boom

    async def aboom(*a, **k):
        tried.append("open_connection")
        raise OSError("network blocked in the G47 probe tests (open_connection)")
    monkeypatch.setattr(socket.socket, "connect", refuse("connect"))
    monkeypatch.setattr(socket.socket, "connect_ex", refuse("connect_ex"))
    monkeypatch.setattr(socket, "create_connection", refuse("create_connection"))
    monkeypatch.setattr(asyncio, "open_connection", aboom)
    yield
    assert not tried, f"a test tried to reach the network: {tried}"


def _read(rel):
    return (KMD / rel).read_text(encoding="latin-1")


def _code(src):
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.S)
    return re.sub(r"//[^\n]*", "", src)


def _fn(src, sig):
    m = re.search(r"^" + re.escape(sig), src, re.M)
    assert m, f"no definition starting with {sig!r}"
    return src[m.start():src.index("\n}\n", m.start()) + 3]


PROBE = _read("tools/d3dprobe.c")
RUN = _read("tools/d3dprobe_run.py")
IOCTL = _read("include/vcr_ioctl.h")
CFC = _read("display/vcrdd_cmdfifo.c")


# ---- d3dprobe.c: the colour helpers, from their true source ----------------------------

HARNESS = r'''
#include <stdio.h>
#include <string.h>
typedef unsigned long DWORD;
typedef int D3DFORMAT;
enum { D3DFMT_R5G6B5 = 23, D3DFMT_X1R5G5B5 = 24, D3DFMT_A1R5G5B5 = 25, D3DFMT_X8R8G8B8 = 22 };
#define _snprintf snprintf
static D3DFORMAT g_fmt;
#define LAP_LAYERS @LAP_LAYERS@
#define SYNC_N @SYNC_N@
/*@FUNCS@*/
static int fails;
#define CHECK(c, ...) do { if (!(c)) { fails++; printf("FAIL " __VA_ARGS__); printf("\n"); } } while (0)

/* a 16 bpp read back of the drawn colour: the chip keeps the top bits (dither
 * off), d3dprobe's expand() replicates them */
static DWORD rb565(DWORD c) { return pix888(pix565(c)); }
static DWORD rb555(DWORD c)
{
    DWORD r = c >> 19 & 31, g = c >> 11 & 31, b = c >> 3 & 31;
    return (r << 3 | r >> 2) << 16 | (g << 3 | g >> 2) << 8 | (b << 3 | b >> 2);
}
static DWORD add(DWORD c, int dr, int dg, int db)   /* an iterator a count or two off */
{
    int r = (int)(c >> 16 & 255) + dr, g = (int)(c >> 8 & 255) + dg, b = (int)(c & 255) + db;
    r = r < 0 ? 0 : r > 255 ? 255 : r; g = g < 0 ? 0 : g > 255 ? 255 : g;
    b = b < 0 ? 0 : b > 255 ? 255 : b;
    return (DWORD)r << 16 | (DWORD)g << 8 | (DWORD)b;
}

int main(void)
{
    static unsigned char seen565[65536], seen555[32768];
    int tx, ty, k, i, j, collide555 = 0, raw_wrong16 = 0, design_edge = 0;
    for (k = 0; k < LAP_LAYERS; k++) {
        memset(seen565, 0, sizeof seen565);
        for (ty = 0; ty < 64; ty++)
            for (tx = 0; tx < 64; tx++) {
                DWORD c = lap_color(tx, ty, k) & 0xffffff;
                int r5, g6, b5;
                lap_565(tx, ty, k, &r5, &g6, &b5);
                /* the design's formula: r5 = tx & 31, g6 = ty, b5 = 8 | tx >> 5 | k << 1 */
                CHECK(r5 == (tx & 31) && g6 == ty && b5 == (8 | tx >> 5 | k << 1), "formula %d %d %d", tx, ty, k);
                CHECK(pix565(c) == (DWORD)(r5 << 11 | g6 << 5 | b5), "bucket %d %d %d", tx, ty, k);
                g_fmt = D3DFMT_R5G6B5;
                CHECK(!seen565[pix_q(c)], "tile %d,%d not unique in layer %d", tx, ty, k);
                seen565[pix_q(c)] = 1;
                CHECK(pix_q(c) != 0, "tile %d,%d of layer %d is the clear", tx, ty, k);
                /* 16 bpp: the read back compares equal, and shows its own layer */
                CHECK(pix_q(rb565(c)) == pix_q(c), "16 bpp %d %d %d", tx, ty, k);
                CHECK(!strcmp(lap_seen(tx, ty, rb565(c)), (char[]){'l','a','y','e','r',' ','0' + k, 0}),
                      "seen %d %d %d: %s", tx, ty, k, lap_seen(tx, ty, rb565(c)));
                if (rb565(c) != c)
                    raw_wrong16++;              /* a raw 888 compare: a right pixel "wrong" */
                /* 32 bpp: an iterator up to 3 counts off (1 on the 6-bit green) stays put */
                g_fmt = D3DFMT_X8R8G8B8;
                CHECK(pix_q(add(c, 3, 1, 3)) == pix_q(c) && pix_q(add(c, -3, -2, -3)) == pix_q(c),
                      "32 bpp margin %d %d %d", tx, ty, k);
                /* the design's bit replication sits at a step's edge: r5 < 4 drops a step at -1 */
                {
                    DWORD rep = pix888(pix565(c));
                    if (pix565(add(rep, -1, 0, 0)) != pix565(c))
                        design_edge++;
                }
                /* 1555: compared at 555 - layers still apart, rows 2m/2m+1 merge */
                g_fmt = D3DFMT_X1R5G5B5;
                CHECK(pix_q(rb555(c)) == pix_q(c), "555 %d %d %d", tx, ty, k);
                for (j = 0; j < k; j++)
                    CHECK(pix_q(lap_color(tx, ty, j) & 0xffffff) != pix_q(c), "555 layers %d/%d", j, k);
            }
    }
    /* a black pixel is the clear; a colour no layer drew is "other" */
    g_fmt = D3DFMT_R5G6B5;
    CHECK(!strcmp(lap_seen(5, 7, 0), "clear"), "clear");
    CHECK(!strcmp(lap_seen(5, 7, 0xffffff), "other"), "other");
    CHECK(!strcmp(lap_seen(5, 7, lap_color(6, 7, 3) & 0xffffff), "other"), "neighbour tile");
    memset(seen555, 0, sizeof seen555);
    for (i = 0; i < SYNC_N; i++) {
        DWORD v = sync_565(i);
        /* the design's formula: r5 = i & 31, g6 = (5i) & 63, b5 = 16 | i >> 5 */
        CHECK(v == (DWORD)((i & 31) << 11 | (5 * i & 63) << 5 | (16 | i >> 5)), "T_%d", i);
        CHECK(v != 0 && pix565(pix888(v)) == v, "T_%d round trip", i);
        g_fmt = D3DFMT_R5G6B5;
        CHECK(sync_seen(pix888(v)) == i, "T_%d seen as %d", i, sync_seen(pix888(v)));
        g_fmt = D3DFMT_X1R5G5B5;
        CHECK(sync_seen(rb555(pix888(v))) == i, "T_%d at 555 seen as %d", i, sync_seen(rb555(pix888(v))));
        if (seen555[pix_q(pix888(v))]++)
            collide555++;
    }
    g_fmt = D3DFMT_R5G6B5;
    CHECK(sync_seen(0) == -1 && sync_seen(0xffffff) == -1, "no T_j");
    printf("RAW_WRONG16 %d\nDESIGN_EDGE %d\nCOLLIDE555 %d\n", raw_wrong16, design_edge, collide555);
    printf(fails ? "FAILED: %d\n" : "PASSED: %d failure(s)\n", fails);
    return fails != 0;
}
'''


def _const(name):
    m = re.search(rf"#define {name}\s+(\d+)", PROBE)
    assert m, name
    return m.group(1)


def test_the_fifo_checks_colours_from_their_true_source(tmp_path):
    cc = shutil.which("gcc") or shutil.which("cc")
    if not cc:
        pytest.skip("no host C compiler - the fifolap / fifosync colour helpers were NOT run")
    funcs = [_fn(PROBE, sig) for sig in (
        "static void lap_565(", "static DWORD lap_color(", "static DWORD pix565(",
        "static DWORD pix_q(", "static DWORD pix888(", "static DWORD sync_565(",
        "static const char *lap_seen(", "static int sync_seen(")]
    prog = (HARNESS.replace("@LAP_LAYERS@", _const("LAP_LAYERS")).replace("@SYNC_N@", _const("SYNC_N"))
            .replace("/*@FUNCS@*/", "\n".join(funcs)))
    src = tmp_path / "fifocolours.c"
    src.write_text(prog)
    exe = tmp_path / "fifocolours"
    r = subprocess.run([cc, "-std=gnu11", "-O1", "-Wall", str(src), "-o", str(exe)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert "warning" not in r.stderr, r.stderr
    r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
    out = r.stdout + r.stderr
    assert r.returncode == 0 and "PASSED: 0 failure(s)" in out and "FAIL " not in out, out
    got = dict(ln.split(" ", 1) for ln in out.splitlines() if " " in ln)
    # the trap pix_q() avoids: a raw 888 compare calls every right 16 bpp pixel wrong
    assert int(got["RAW_WRONG16"]) == 4 * 64 * 64
    # ... and the design's bit-replicated colour sits at a step's edge: one
    # count down leaves the step for r5 1-3 (r5 0 is black, clamped) - 6 of the
    # 64 columns, every row and layer
    assert int(got["DESIGN_EDGE"]) == 4 * 64 * 6
    assert got["COLLIDE555"] == "0"
    # the sizes the design asks for: 4 x 64 x 64 x 2 = 32768 a frame, 3 frames, 64 cells
    assert (_const("LAP_TILES"), _const("LAP_LAYERS"), _const("LAP_BATCH"), _const("LAP_FRAMES"),
            _const("SYNC_N")) == ("64", "4", "1024", "3", "64")


def test_the_fifo_checks_are_explicit_and_pixel_exact():
    pm = _code(_fn(PROBE, "int main("))
    default = re.search(r'\*tests = "([^"]*)"', pm).group(1).split(",")
    assert "fifolap" not in default and "fifosync" not in default
    rt = _code(_fn(PROBE, "static void run_test("))
    assert re.search(r'!strcmp\(t, "fifolap"\)\) \{\s*test_fifolap\(t\);', rt)
    assert re.search(r'!strcmp\(t, "fifosync"\)\) \{\s*test_fifosync\(t\);', rt)
    lap = _code(_fn(PROBE, "static void test_fifolap("))
    # every tile centre of every frame against the TOP layer, and a short read back is no pass
    assert "want = lap_color(tx, ty, LAP_LAYERS - 1) & 0xffffff;" in lap
    assert "if (pix_q(got) != pix_q(want) && wrong++ == 0) {" in lap
    assert "ok = frames == LAP_FRAMES && checked == LAP_FRAMES * LAP_TILES * LAP_TILES * 4 && !wrong;" in lap
    # a state packet before every batch: alpha blending switched, ONE/ZERO
    assert "D3DRS_ALPHABLENDENABLE" in lap and "D3DBLEND_ONE" in lap and "D3DBLEND_ZERO" in lap
    assert "D3DPT_TRIANGLELIST" in lap and "frame_begin(0)" in lap
    sync = _code(_fn(PROBE, "static void test_fifosync("))
    assert "D3DFMT_R5G6B5, D3DPOOL_MANAGED" in sync and "D3DTEXF_POINT" in sync
    assert sync.index("IDirect3DTexture8_LockRect(tx, 0, &lr, NULL, 0)") < \
        sync.index("IDirect3DTexture8_UnlockRect(tx, 0)") < sync.index("quad_t(")
    assert sync.count("frame_begin(0)") == 1             # 64 uploads in ONE frame
    assert "ok = drawn == SYNC_N && checked == SYNC_N && !wrong;" in sync


def test_perf_scene_setup_is_refused_where_it_cannot_mean_what_it_says():
    pm = _code(_fn(PROBE, "int main("))
    assert 'else if (!strcmp(a, "--scene") && v) {' in pm
    assert 'else if (!strcmp(a, "--tris") && v) { g_tris = atoi(v); g_tris_given = 1; i++; }' in pm
    refusal = re.search(r"if \(bad_scene \|\| .*?return 2;", pm, re.S).group(0)
    for cond in ('strcmp(mode, "perf")', "g_fill >= 0", "g_fill_tex < 0", "g_fill_tex > 1",
                 "!g_scene_setup", "g_tris < 1", "g_tris > 100000"):
        assert cond in refusal, cond
    # refused before any device: the refusal comes before Direct3DCreate8
    assert pm.index(refusal) < pm.index("Direct3DCreate8(")
    ps = _code(_fn(PROBE, "static int perf_setup("))
    assert "ntri = g_tris_given ? g_tris : SETUP_TRIS_DEFAULT;" in ps
    assert re.search(r"#define SETUP_TRIS_DEFAULT 20000\b", PROBE)
    # the vertices are made before the clock starts; one Clear and one Present a frame
    assert ps.index("seed = seed * 1664525u + 1013904223u;") < ps.index("t_start = now_s();")
    loop = ps[ps.index("t_start = now_s();"):ps.index("dt = now_s() - t_start;")]
    assert loop.count("IDirect3DDevice8_Clear(") == 1 and loop.count("IDirect3DDevice8_Present(") == 1
    assert '\\"tris_s\\":%.0f' in ps and '\\"sub\\":\\"setup\\"' in ps
    assert str(d3dprobe_run.SCENE_TRIS_MAX) == "100000"


# ---- d3dprobe_run.py: the scene's arguments ----------------------------------------------

BASE = dict(mode="perf", res="640x480", bpp=16, frames=200, full=False, novsync=True, tests="",
            zfmt=None, noz=False, pace=None, fill=None, tex=1, zt=False, blend=False, point=False,
            minify=1, scene=None, tris=None, expect_fifo=None,
            expect_wraps=d3dprobe_run.LAP_WRAPS_DEFAULT)


def test_the_scene_arguments_pass_through_only_when_given():
    ns = argparse.Namespace(**BASE)
    assert d3dprobe_run.lab_args(ns, "L") == "perf --res 640x480 --bpp 16 --frames 200 --log L --novsync"
    ns = argparse.Namespace(**dict(BASE, scene="setup", tex=0, tris=5000))
    assert d3dprobe_run.lab_args(ns, "L") == \
        "perf --res 640x480 --bpp 16 --frames 200 --log L --novsync --scene setup --tex 0 --tris 5000"
    ns = argparse.Namespace(**dict(BASE, scene="setup"))
    assert d3dprobe_run.lab_args(ns, "L").endswith("--novsync --scene setup --tex 1")
    # --expect-fifo is the host's: d3dprobe.exe never sees it
    ns = argparse.Namespace(**dict(BASE, mode="render", tests="fifolap", expect_fifo="on"))
    assert "expect" not in d3dprobe_run.lab_args(ns, "L") and "wraps" not in d3dprobe_run.lab_args(ns, "L")


@pytest.mark.parametrize("extra, why", [
    (dict(mode="render", scene="setup"), "--scene with render"),
    (dict(scene="setup", fill=4), "--scene with --fill"),
    (dict(scene="setup", tex=2), "--tex 2 with --scene setup"),
    (dict(scene="setup", tris=0), "--tris 0"),
    (dict(scene="setup", tris=100001), "--tris 100001"),
    (dict(tris=5000), "--tris without --scene"),
    (dict(tex=0), "--tex"),                             # without --fill or --scene: as before
    (dict(tex=2), "--tex"),
    (dict(zt=True), "--zt"),
    (dict(mode="caps", expect_fifo="on"), "--expect-fifo with caps"),
    (dict(mode="render", expect_wraps=-1), "--expect-wraps -1"),
])
def test_the_runner_refuses_a_scene_it_cannot_mean(extra, why):
    assert why in (d3dprobe_run.arg_refusal(argparse.Namespace(**dict(BASE, **extra))) or "")


def test_the_runner_accepts_the_scene_and_the_expectation():
    for extra in (dict(scene="setup"), dict(scene="setup", tex=0, tris=1),
                  dict(scene="setup", tris=100000), dict(mode="render", expect_fifo="off"),
                  dict(mode="render", tests="fifolap,fifosync", expect_fifo="on", expect_wraps=2)):
        assert d3dprobe_run.arg_refusal(argparse.Namespace(**dict(BASE, **extra))) is None, extra


# ---- d3dprobe_run.py --expect-fifo: the ring verdict ----------------------------------------

def test_the_runner_reads_the_drivers_own_numbers():
    whats = {m.group(1): int(m.group(2)) for m in
             re.finditer(r"#define VCR_CFE_(\w+)\s+(\d+)u", IOCTL)}
    r = d3dprobe_run
    assert (r.CF_FIRST_ARM, r.CF_REFUSED, r.CF_FAILED, r.CF_PRINT, r.CF_RESET, r.CF_COUNT_A,
            r.CF_COUNT_B, r.CF_COUNT_C, r.CF_SWITCH, r.CF_DISARMS) == tuple(
        whats[n] for n in ("FIRST_ARM", "REFUSED", "FAILED", "PRINT", "RESET", "COUNT_A", "COUNT_B",
                           "COUNT_C", "SWITCH", "DISARMS"))
    assert r.CF_EVENT == int(re.search(r"VCR_EVENT\(VCR_EV_DD_CMDFIFO,\s*(\d+)",
                                       _read("include/vcr_events.h")).group(1))
    # the count lines as cf_report() writes them: a = what, b/c/d = the fields
    # the verdict reads (arms; refusals and failures), the wraps in the text
    rep = re.sub(r"\s+", " ", _fn(CFC, "static void cf_report("))
    assert ("VCR_CFE_COUNT_A, k[VCR_CF_C_ARMS], k[VCR_CF_C_DISARMS], k[VCR_CF_C_DRAINS], "
            '"command FIFO: %u arms, %u disarms, %u drains, %u wraps", '
            "k[VCR_CF_C_ARMS], k[VCR_CF_C_DISARMS], k[VCR_CF_C_DRAINS], k[VCR_CF_C_WRAPS]") in rep
    assert ("VCR_CFE_COUNT_C, k[VCR_CF_C_REFUSALS], k[VCR_CF_C_FENCES], k[VCR_CF_C_FAILS], "
            '"command FIFO: %u refused, %u fences, %u stalls, %u failed"') in rep
    text = "command FIFO: %u arms, %u disarms, %u drains, %u wraps" % ((4294967295,) * 4)
    assert d3dprobe_run._wraps({"msg": text}) == 4294967295 and len(text) <= 95


def _tsv(rows, next_seq=None):
    """`vcrctl log` text, as cmd_log() prints it: a #vcrlog header, then seq ms
    src level code pid a b c d (hex) msg"""
    seqs = [r[0] for r in rows]
    ns = next_seq if next_seq is not None else max(seqs or [0])
    out = [f"#vcrlog boot_count=7 version=10000 entries=1024 next_seq={ns} created=0000000000000000"]
    for seq, code, a, b, c, d, msg in rows:
        out.append(f"{seq}\t{seq * 10}\t2\t2\t{code}\t0\t{a:08x}\t{b:08x}\t{c:08x}\t{d:08x}\t{msg}")
    return "\n".join(out) + "\n"


def _ent(rows):
    return vcrlog.parse_tsv(_tsv(rows))[1]


def SW(seq, on=1):
    return (seq, 515, 9, 3, on, 0xff000, "command FIFO: Diag\\D3DCmdFifo 3, " +
            ("on" if on else "unused"))


def ARM(seq):
    return (seq, 515, 1, 0x18000, 0xff000, 0x1fe, "command FIFO armed: base 18000, 1020 KB")


def CA(seq, arms, wraps, disarms=0, drains=0):
    return (seq, 515, 6, arms, disarms, drains,
            f"command FIFO: {arms} arms, {disarms} disarms, {drains} drains, {wraps} wraps")


def CC(seq, refusals=0, fails=0, fences=0):
    return (seq, 515, 8, refusals, fences, fails,
            f"command FIFO: {refusals} refused, {fences} fences, 0 stalls, {fails} failed")


def OTHER(seq):
    return (seq, 513, 2, 0, 0, 0, "context gone")


def _verdict(pre, post, after, expect="on", frames=3, per=3):
    return d3dprobe_run.cmdfifo_verdict(_ent(pre), _ent(post), after, expect, frames, per)


def test_on_windowed_counts_what_the_run_added_to_the_desktop_pdev():
    pre = [SW(1), ARM(2), CA(3, 5, 4), CC(4), OTHER(5)]
    post = [OTHER(6), CA(7, 6, 14), CC(8)]
    v = _verdict(pre, post, 5)
    assert v["ok"] and v["why"] == [] and v["arms"] == 1 and v["wraps"] == 10 and not v["first_arm"]
    # too few wraps for 3 fifolap frames: 9 needed
    v = _verdict(pre, [OTHER(6), CA(7, 6, 12), CC(8)], 5)
    assert not v["ok"] and "8 wrap(s) of the ring for 3 fifolap frame(s) - at least 9" in v["why"][0]
    # with D3DFastSetup's packed colour about 2 a frame: --expect-wraps 2
    assert _verdict(pre, [OTHER(6), CA(7, 6, 12), CC(8)], 5, per=2)["ok"]
    # fifosync alone: no wraps asked for
    assert _verdict(pre, [OTHER(6), CA(7, 6, 4), CC(8)], 5, frames=0)["ok"]


def _define(src, name):
    m = re.search(rf"#define {name}\s+(\w+)", src)
    assert m, name
    return int(m.group(1).rstrip("uU"), 0)


def test_the_wrap_default_is_what_a_packed_fifolap_frame_makes():
    """--expect-wraps' default from the TRUE sources (review 2026-12-22): a
    fifolap frame is LAP_TRIS triangles (d3dprobe.c), each ONE packet 3 of a
    header and three untextured vertices (RGB, A, Z, Wfbi - include/
    vcr_vtxplan.h's table: 27 writes a triangle with float colour, 18 with
    D3DFastSetup bit 0's packed colour, each the vertex's words and its
    command, three times), and a lap of the ring is VCR_CF_SIZE less
    VCR_CF_END_ADJUST (include/vcr_cmdfifo.h). A frame wraps the ring at least
    floor(bytes / lap) times whether it starts the ring afresh or not - 3 with
    float colour, but 2 packed: the old default of 3 failed every correct
    packed run. The default must be met by both."""
    tris = eval(re.search(r"#define LAP_TRIS (\([^)]*\))", PROBE).group(1),
                {"__builtins__": {}}, {n: int(_const(n)) for n in ("LAP_LAYERS", "LAP_TILES")})
    assert tris == 32768
    cfh = _read("include/vcr_cmdfifo.h")
    lap = _define(cfh, "VCR_CF_SIZE") - _define(cfh, "VCR_CF_END_ADJUST")
    assert lap == 1044448
    table = _read("include/vcr_vtxplan.h")
    writes = {}
    for form, label in (("float", "off (the proven)"), ("packed", "0x01 packed")):
        m = re.search(re.escape(label) + r"\s+(\d+)\s+(\d+)\s+(\d+)", table)
        assert m, label
        writes[form] = int(m.group(1))                  # the untextured column
    assert writes == {"float": 27, "packed": 18}
    # a packet 3: a header and three vertices, each a vertex's writes less its command
    pk3 = {f: 1 + 3 * (w // 3 - 1) for f, w in writes.items()}
    assert pk3 == {"float": 25, "packed": 16}
    assert "a packet 3 of 25 dwords" in PROBE           # the probe's own account agrees
    floor = {f: tris * dw * 4 // lap for f, dw in pk3.items()}
    assert floor == {"float": 3, "packed": 2}
    assert d3dprobe_run.LAP_WRAPS_DEFAULT == min(floor.values()) == 2
    # the runner's every fallback is the constant, never a literal
    for site in ('getattr(a, "expect_wraps", LAP_WRAPS_DEFAULT)',
                 "wraps_per_frame=LAP_WRAPS_DEFAULT", "default=LAP_WRAPS_DEFAULT"):
        assert site in RUN, site
    assert not re.search(r'getattr\(a, "expect_wraps", \d', RUN)
    # and a correct packed run passes with it: 3 frames of 2.008 laps = 6 wraps
    pre = [SW(1), ARM(2), CA(3, 5, 4), CC(4)]
    v = d3dprobe_run.cmdfifo_verdict(_ent(pre), _ent([CA(5, 6, 10), CC(6)]), 4, "on", 3)
    assert v["ok"] and v["wraps"] == 6, v
    # one short of that does not
    v = d3dprobe_run.cmdfifo_verdict(_ent(pre), _ent([CA(5, 6, 9), CC(6)]), 4, "on", 3)
    assert not v["ok"] and "at least 6 expected (2 a frame)" in v["why"][0], v


def test_on_fullscreen_a_new_pdev_counts_from_zero_not_from_the_old_one():
    pre = [SW(1), ARM(2), CA(3, 40, 90), CC(4)]
    post = [SW(5), ARM(6), CA(7, 1, 10), CC(8), SW(9)]
    v = _verdict(pre, post, 4)
    assert v["ok"] and v["arms"] == 1 and v["wraps"] == 10 and v["first_arm"]
    # an old, un-armed desktop PDEV's later line in its own segment changes nothing
    v = _verdict([SW(1), CA(2, 3, 0), CC(3)], [CA(4, 3, 0), CC(5), SW(6), ARM(7), CA(8, 2, 9), CC(9)], 3)
    assert v["ok"] and v["arms"] == 2 and v["wraps"] == 9


@pytest.mark.parametrize("post, says", [
    ([SW(5), ARM(6), (7, 515, 3, 2, 0x18000, 0x1f, "command FIFO failure 2"), CA(8, 1, 10),
      CC(9, fails=1)], "a failure (515/3)"),
    ([SW(5), ARM(6), (7, 515, 5, 1, 1, 0, "engine reset"), CA(8, 1, 10), CC(9, fails=1)],
     "an engine reset (515/5)"),
    ([SW(5), (6, 515, 2, 7, 0x1fe, 0, "command FIFO arm refused: FOREIGN"), ARM(7), CA(8, 1, 10),
      CC(9, refusals=1)], "a refusal (515/2)"),
    ([SW(5), ARM(6), CA(7, 1, 10), CC(8, refusals=3)], "3 refusal(s) counted during the run"),
    ([SW(5), ARM(6), CA(7, 1, 10), CC(8, fails=1)], "1 failure(s) counted during the run"),
    ([SW(5, on=0)], "never armed"),
    ([OTHER(5)], "never armed"),
])
def test_on_is_not_met_by(post, says):
    v = _verdict([OTHER(1), OTHER(2), OTHER(3), OTHER(4)], post, 4)
    assert not v["ok"] and any(says in w for w in v["why"]), v["why"]


def test_a_switch_line_saying_unused_is_reported_with_the_never_armed():
    v = _verdict([OTHER(1)], [SW(2, on=0)], 1)
    assert not v["ok"] and "the switch line said" in v["why"][0] and "unused" in v["why"][0]


def test_a_ring_that_wrapped_during_the_run_is_not_a_pass():
    v = _verdict([OTHER(9)], [OTHER(15), SW(16), ARM(17), CA(18, 1, 10), CC(19)], 9)
    assert not v["ok"] and "the ring lost 5 entries" in v["why"][0]
    v = _verdict([OTHER(9)], [OTHER(15)], 9, expect="off")
    assert not v["ok"] and "the ring lost 5 entries" in v["why"][0]


def test_off_means_no_event_515_at_all():
    assert _verdict([OTHER(1)], [OTHER(2), OTHER(3)], 1, expect="off")["ok"]
    v = _verdict([OTHER(1)], [OTHER(2), SW(3, on=0)], 1, expect="off")
    assert not v["ok"] and "event 515 is in the ring" in v["why"][0]
    # a 515 logged before the run is not this run's
    assert _verdict([SW(1), ARM(2)], [OTHER(3)], 2, expect="off")["ok"]


def test_the_fifolap_frames_come_from_the_result():
    res = {"checks": [{"test": "clear", "ok": 1},
                      {"test": "fifolap", "at": "tiles", "frames": 3, "ok": 1},
                      {"test": "fifosync", "at": "cells", "ok": 1}]}
    assert d3dprobe_run.lap_frames_of(res) == 3
    assert d3dprobe_run.lap_frames_of({"checks": [{"test": "fifosync"}]}) == 0
    assert d3dprobe_run.lap_frames_of({"mode": "perf"}) == 0 and d3dprobe_run.lap_frames_of(None) == 0


def test_the_run_starts_at_the_headers_next_seq():
    hdr, ents = vcrlog.parse_tsv(_tsv([OTHER(3), OTHER(4)], next_seq=6))
    assert d3dprobe_run.ring_mark(hdr, ents) == 6
    hdr, ents = vcrlog.parse_tsv(_tsv([OTHER(3), OTHER(9)], next_seq=6))
    assert d3dprobe_run.ring_mark(hdr, ents) == 9
    assert d3dprobe_run.ring_mark({}, []) == 0


# ---- d3dprobe_run.py --expect-fifo: the runner's own main path, against a fake agent ------

class FakeAgent:
    """answers d3dprobe_run's call / call_st: the ring (before, after), the
    upload, the probe's EXECW and its log; records every command in order"""

    def __init__(self, ring_before, ring_after, result, ring_ok=True):
        self.cmds, self.ring_before, self.ring_after = [], ring_before, ring_after
        self.result, self.ring_ok, self.probe_ran = result, ring_ok, False

    async def call(self, a, cmd, payload=None, timeout=60):
        self.cmds.append(cmd)
        if cmd.startswith("EXECW"):
            self.probe_ran = True
            return b"[EXECW exit 0]"
        if cmd.startswith("DOWNLOAD"):
            return ("plan\nRESULT " + self.result + "\n").encode()
        return b"OK"

    async def call_st(self, a, cmd, timeout=60):
        self.cmds.append(cmd)
        if " log " in cmd:
            if not self.ring_ok:
                return 0, "vcrctl: log: VCR_ESC_LOG_READ refused"
            return 0, self.ring_after if self.probe_ran else self.ring_before
        if cmd == "PROCLIST":
            return 0, "[]"
        return 0, ""


def _run(monkeypatch, tmp_path, fake, **extra):
    (tmp_path / "out").mkdir(exist_ok=True)
    (tmp_path / "out" / "d3dprobe.exe").write_bytes(b"MZ")
    monkeypatch.setattr(d3dprobe_run, "KMD", tmp_path)
    monkeypatch.setattr(d3dprobe_run, "call", fake.call)
    monkeypatch.setattr(d3dprobe_run, "call_st", fake.call_st)
    args = dict(BASE, mode="render", novsync=False, tests="fifolap,fifosync", expect_fifo="on",
                host="127.0.0.1", port=19920, timeout=180, tool=r"C:\vcr\vcrctl.exe",
                test_bed=False, verbose=False, monitor_info=None)
    args.update(extra)
    a = argparse.Namespace(**args)
    return asyncio.run(d3dprobe_run.main_async(a))


LAP_OK = ('{"mode":"render","checks":[{"test":"fifolap","at":"tiles","frames":3,"tris_per_frame":32768,'
          '"batch":1024,"checked":49152,"wrong":0,"ok":1},{"test":"fifosync","at":"cells","uploads":64,'
          '"checked":64,"wrong":0,"ok":1}],"pass":2,"fail":0,"skipped":0}')


def test_the_ring_is_read_before_the_upload_and_after_the_probe(monkeypatch, tmp_path, capsys):
    before = _tsv([SW(1), ARM(2), CA(3, 5, 4), CC(4)], next_seq=4)
    after = _tsv([CA(5, 6, 14), CC(6)], next_seq=6)
    fake = FakeAgent(before, after, LAP_OK)
    assert _run(monkeypatch, tmp_path, fake) == 0
    out = capsys.readouterr().out
    logs = [i for i, c in enumerate(fake.cmds) if " log " in c]
    up = next(i for i, c in enumerate(fake.cmds) if c.startswith("UPLOAD"))
    ex = next(i for i, c in enumerate(fake.cmds) if c.startswith("EXECW"))
    assert len(logs) == 2 and logs[0] < up and ex < logs[1]
    assert fake.cmds[logs[0]].endswith(" log 0") and fake.cmds[logs[1]].endswith(" log 4")
    assert '"expect_fifo": {"expect": "on"' in out and '"ok": true' in out


def test_an_unmet_expectation_fails_the_run_and_says_why(monkeypatch, tmp_path, capsys):
    before = _tsv([OTHER(1)], next_seq=1)
    fake = FakeAgent(before, _tsv([OTHER(2)], next_seq=2), LAP_OK)
    assert _run(monkeypatch, tmp_path, fake) == 1
    out = capsys.readouterr().out
    assert "EXPECT-FIFO ON NOT MET" in out and "never armed" in out
    # off on a ring that has the FIFO in it: the same
    fake = FakeAgent(before, _tsv([SW(2), ARM(3)], next_seq=3), LAP_OK)
    assert _run(monkeypatch, tmp_path, fake, expect_fifo="off") == 1
    assert "EXPECT-FIFO OFF NOT MET" in capsys.readouterr().out
    # a probe failure stays a failure with the ring fine
    bad = LAP_OK.replace('"wrong":0,"ok":1}', '"wrong":7,"ok":0}', 1).replace('"fail":0', '"fail":1')
    fake = FakeAgent(_tsv([SW(1)], next_seq=1), _tsv([ARM(2), CA(3, 1, 10), CC(4)], next_seq=4), bad)
    assert _run(monkeypatch, tmp_path, fake) == 1


def test_a_ring_that_cannot_be_read_refuses_the_run_before_the_upload(monkeypatch, tmp_path, capsys):
    fake = FakeAgent("", "", LAP_OK, ring_ok=False)
    assert _run(monkeypatch, tmp_path, fake) == 2
    assert not any(c.startswith(("UPLOAD", "EXECW", "MKDIR")) for c in fake.cmds), fake.cmds
    assert "--expect-fifo needs vcr-kmd's flight recorder" in capsys.readouterr().out


def test_without_the_expectation_the_ring_is_never_read(monkeypatch, tmp_path):
    fake = FakeAgent("", "", LAP_OK)
    assert _run(monkeypatch, tmp_path, fake, expect_fifo=None) == 0
    assert not any(" log " in c for c in fake.cmds), fake.cmds


def test_the_runner_documents_and_parses_the_options():
    for opt in ('"--scene", choices=("setup",)', '"--tris", type=int', '"--expect-fifo", choices=("on", "off")',
                '"--expect-wraps", type=int, default=LAP_WRAPS_DEFAULT'):
        assert opt in RUN, opt
    start = RUN.index('"""')
    doc = RUN[start:RUN.index('"""', start + 3)]
    assert "--expect-fifo on|off" in doc and "--scene setup" in doc
    ex = RUN[RUN.index("\ndef exit_code("):RUN.index("\ndef main():")]
    assert 'ef = res.get("expect_fifo")' in ex and 'not ef.get("ok")' in ex
    # ... and the runner's exit code says so even if a caller dropped the "error"
    a = argparse.Namespace(**dict(BASE, mode="render"))
    assert d3dprobe_run.exit_code(a, {"pass": 2, "expect_fifo": {"ok": False, "why": ["x"]}}) == 1
    assert d3dprobe_run.exit_code(a, {"pass": 2, "expect_fifo": {"ok": True, "why": []}}) == 0
