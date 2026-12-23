"""shotmatch.py: the pixel check of mglx's shot windows (voodoo-cleanroom/voodoo2/tools/shotmatch.py;
plan voodoo-cleanroom/docs/v2-minigl-plan.md section 6.6, steps 1-5 and 7, WP1), on synthetic frames.

Each run is a folder of frames the way v2run.py leaves them (shot_NNNN.png, or FX_V2_SHOT's raw
S_NNNN.bmp). A synthetic scene moves a block and changes a bar every frame, so neighbouring frames
differ in about 500 pixels, like Quake II's demo; a console cursor blinks on a run's own clock;
particles and defects are single pixels put where a test wants them.

What must hold, each with the right value AND the value the bug would give:
- frames are matched by content within +-3 swaps, so a run whose numbering is shifted still
  passes, and the frame whose counterpart was not captured is an edge frame, not a failure;
- a match that is not clearly better than its second is AMBIGUOUS, never a pass;
- R1 against R2 decides clean and noisy; the cursor blink is learnt and masked, a lone
  difference seen once is not;
- a clean frame where M1 or M2 differs by one pixel FAILS, with the count, the largest channel
  delta and the box; a noisy frame is reported and flagged for a person, never passed or failed;
- a defect cannot hide in an M frame between duplicates (the reverse check);
- coverage is read from an mglspy log - each COVERAGE item from the shape Quake II gives that
  draw, and not from the near misses - including a log the real recorder wrote (PE harness);
- the verdict JSON is the one gate.py's pixel_verdict reads, and a batch folder is read the way
  v2batch.py writes it.
"""
import json
import os
import struct
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
V2 = ROOT / "voodoo-cleanroom" / "voodoo2"
sys.path.insert(0, str(V2 / "tools"))
sys.path.insert(0, str(V2))
sys.path.insert(0, str(Path(__file__).resolve().parent))

np = pytest.importorskip("numpy", reason="!!! shotmatch NOT tested: numpy is missing")
Image = pytest.importorskip("PIL.Image", reason="!!! shotmatch NOT tested: Pillow is missing")
import shotmatch as S  # noqa: E402

W, H = 80, 60
CURSOR = (8, 48, 6, 6)
WIN = range(340, 366)                     # 26 swaps, like plans/mglx_shot.json's 340-365


def scene(t, cursor=False, dots=(), stamp=()):
    a = np.zeros((H, W, 3), np.uint8)
    yy, xx = np.mgrid[0:H, 0:W]
    a[..., 0] = (xx * 3) % 256
    a[..., 1] = (yy * 4) % 256
    a[..., 2] = 90
    x0 = (5 * t) % (W - 20)
    a[10:30, x0:x0 + 20] = (200, 50, 50)
    a[40:44, :] = ((t * 37) % 256, 128, 30)
    if cursor:
        x, y, w, h = CURSOR
        a[y:y + h, x:x + w] = (255, 255, 255)
    for (x, y) in dots:
        a[y, x] = (255, 0, 0)
    for (x, y, rgb) in stamp:
        a[y, x] = rgb
    return a


def write_run(d, frames, fmt="png"):
    d.mkdir(parents=True, exist_ok=True)
    for n, a in frames.items():
        name = ("shot_%04d.png" if fmt == "png" else "S_%d.bmp") % n
        Image.fromarray(a).save(d / name)
    return str(d)


def blink(phase):
    return lambda n: ((n + phase) // 2) % 2 == 0


def make(tmp, r1=None, r2=None, m1=None, m2=None, shift=None, nums=WIN, t0=0):
    """four runs of the same demo, each capturing the swaps `nums`; each role may be given its own
    frame function f(n) -> array, and its own swap shift (its swap n shows what R1's swap
    n - shift shows)"""
    shift = shift or {}
    cur = {"r1": blink(0), "r2": blink(1), "m1": blink(3), "m2": lambda n: False}
    given = {"r1": r1, "r2": r2, "m1": m1, "m2": m2}
    dirs = {}
    for role in S.ROLES:
        sh = shift.get(role, 0)
        f = given[role] or (lambda n, role=role: scene(n - 340 + t0, cursor=cur[role](n)))
        dirs[role] = write_run(tmp / role, {n: f(n - sh) for n in nums})
    return dirs


def check(dirs, *extra, spy=None):
    argv = []
    for r in S.ROLES:
        argv += ["--" + r, dirs[r]]
    if spy:
        argv += ["--spy", spy]
    out = Path(dirs["r1"]).parent / "verdict.json"
    rc = S.main(argv + ["-o", str(out)] + list(extra))
    res = json.loads(out.read_text())
    return rc, res, res["windows"][0]


def frame(w, n):
    return next(f for f in w["frames"] if f["r1"] == n)


# ---- matching, classification, the verdict --------------------------------------------------------
def test_four_runs_of_the_same_demo_pass_with_the_cursor_masked(tmp_path):
    dirs = make(tmp_path)
    rc, res, w = check(dirs)
    assert rc == 0 and res["verdict"] == "PASS" and w["pass"], S.text_report(res)
    assert (w["clean_frames"], w["noisy_frames"], w["ambiguous_frames"], w["differing_pixels"]) == (26, 0, 0, 0)
    assert w["mask"] == [list(CURSOR)] and w["name"] == "340-365"
    assert w["offsets"] == {"r2": 0, "m1": 0, "m2": 0}
    # without the cursor mask the blink makes R1 and R2 differ: those frames are noisy, the
    # frames where only an M run blinks differently fail - never a pass
    rc, res, w = check(dirs, "--no-auto-cursor")
    assert rc == 1 and not w["pass"] and w["noisy_frames"] > 0 and w["differing_pixels"] > 0
    assert w["mask"] == []


def test_a_one_pixel_defect_in_a_clean_frame_fails_with_its_box(tmp_path):
    bad = (61, 5, (0, 0, 0))
    dirs = make(tmp_path, m2=lambda n: scene(n - 340, stamp=[bad] if n == 350 else ()))
    rc, res, w = check(dirs)
    assert rc == 1 and res["verdict"] == "FAIL" and not w["pass"]
    assert w["differing_pixels"] == 1 and w["clean_frames"] == 26
    f = frame(w, 350)
    assert f["kind"] == "clean" and f["pass"] is False
    assert f["m2"]["pixels"] == 1 and f["m2"]["boxes"] == [[61, 5, 1, 1, 1]]
    r1px = scene(10)[5, 61]
    assert f["m2"]["max_delta"] == int(max(r1px)) and f["m2"]["max_delta"] > 0
    assert frame(w, 351)["pass"] is True and f["m1"]["pixels"] == 0
    assert "1 differing pixel(s) in 1 clean frame(s): 350" in w["why"][0]


def test_runs_numbered_differently_are_matched_by_content(tmp_path):
    # M1's swap n shows demo frame n-1: every frame still finds its counterpart, and R1's last
    # frame, whose counterpart (366) was not captured, is an edge frame - not a failure
    dirs = make(tmp_path, shift={"m1": 1})
    rc, res, w = check(dirs)
    assert w["offsets"]["m1"] == 1 and w["offsets"]["r2"] == 0
    assert frame(w, 350)["m1"]["frame"] == 351 and frame(w, 350)["m1"]["pixels"] == 0
    assert frame(w, 365)["kind"] == "edge" and w["edge_frames"] == 1
    assert rc == 0 and w["pass"] and w["clean_frames"] == 25
    # --window 0 matches by swap number alone, as asked: every frame then differs by a whole
    # frame of motion, and that is a failure the person asked to see
    rc, res, w = check(dirs, "--window", "0")
    assert rc == 1 and w["differing_pixels"] > 25 * 400 and w["ambiguous_frames"] == 0
    assert not any("one candidate" in n for n in w["notes"])


def test_an_ambiguous_match_is_not_a_pass(tmp_path):
    # a still scene: neighbouring frames differ in 3 pixels, and M1 differs from R1 in 2 - no
    # frame of M1 is clearly R1's, so the frame is ambiguous, whatever the closest one says
    still = lambda n: scene(0, dots=[(70 + (n - 340) % 3, 55)])          # noqa: E731
    dirs = make(tmp_path, r1=still, r2=still, m2=still,
                m1=lambda n: scene(0, dots=[(70 + (n - 340) % 3, 55)], stamp=[(1, 1, (9, 9, 9))]))
    rc, res, w = check(dirs)
    assert rc == 3 and res["verdict"] == "INSUFFICIENT" and not w["pass"]
    assert w["ambiguous_frames"] == 26 and w["differing_pixels"] == 0
    assert frame(w, 345)["m1"]["match"] == "ambiguous"
    # the same defect with neighbours that are clearly other frames: a plain FAIL
    dirs = make(tmp_path / "moving", m1=lambda n: scene(n - 340, stamp=[(1, 1, (9, 9, 9))]))
    rc, res, w = check(dirs)
    assert rc == 1 and w["ambiguous_frames"] == 0 and w["differing_pixels"] == 26


def test_noisy_frames_are_reported_never_passed_and_flagged_for_a_person(tmp_path):
    noisy = {345: [(3, 3), (70, 20)], 346: [(50, 50)]}
    dirs = make(tmp_path,
                r2=lambda n: scene(n - 340, cursor=blink(1)(n), dots=noisy.get(n, ())),
                m1=lambda n: scene(n - 340, dots=[(33, 33)] if n == 345 else ()),
                m2=lambda n: scene(n - 340, dots=[(x, 58) for x in range(0, 79, 1)] if n == 346 else ()))
    rc, res, w = check(dirs)
    assert (w["clean_frames"], w["noisy_frames"]) == (24, 2)
    assert rc == 0 and w["pass"], S.text_report(res)     # 24 clean frames, all equal
    f345, f346 = frame(w, 345), frame(w, 346)
    assert f345["kind"] == f346["kind"] == "noisy" and "pass" not in f345
    assert f345["r2"]["pixels"] == 2 and f345["m1"]["pixels"] == 1
    # M1's dot is where R2 differs nowhere: a person looks; M2's 79 pixels are 2 x 1 + 64 over
    assert any("outside R2's differences" in r for r in f345["review"])
    assert any("M2 differs in 79 pixels against R2's 1" in r for r in f346["review"])
    assert w["noisy_to_review"] == [345, 346]
    out = S.text_report(res)
    assert "!!! swap 345 (noisy) needs a person" in out
    # with fewer clean frames than the gate needs the window cannot pass
    rc, res, w = check(dirs, "--min-clean", "25")
    assert rc == 3 and not w["pass"] and "24 clean frame(s), 25 needed" in w["why"]


def test_a_difference_seen_once_is_not_learnt_as_the_cursor(tmp_path):
    # a 2x2 speck where R1 and R2 differ in one frame only: not masked, so the frame is noisy
    dirs = make(tmp_path, r2=lambda n: scene(n - 340, cursor=blink(1)(n),
                                             stamp=[(30, 50, (1, 2, 3))] if n == 352 else ()))
    rc, res, w = check(dirs)
    assert w["mask"] == [list(CURSOR)]
    assert frame(w, 352)["kind"] == "noisy" and w["noisy_frames"] == 1
    assert w["mask_learnt"][0]["frames"] and len(w["mask_learnt"][0]["frames"]) >= 2


def test_a_defect_cannot_hide_between_duplicate_frames(tmp_path):
    # demo frames 9-11 are the same picture; M1's swap 350 (its frame 10) is defective, and
    # R1 350 finds an exact copy in M1 349 - the forward match alone would PASS this
    def demo(n):
        return 10 if 349 <= n <= 351 else n - 340
    good = lambda n: scene(demo(n), cursor=False)                         # noqa: E731
    dirs = make(tmp_path, r1=good, r2=good, m2=good,
                m1=lambda n: scene(demo(n), stamp=[(2, 2, (1, 1, 1))] if n == 350 else ()))
    rc, res, w = check(dirs)
    f = frame(w, 350)
    assert f["m1"]["frame"] == 349 and f["m1"]["pixels"] == 0           # the forward match
    assert f["kind"] == "ambiguous" and f["skipped_m1"] == 350
    assert rc == 3 and not w["pass"] and w["ambiguous_frames"] == 1


def test_bmp_frames_and_a_window_of_frames(tmp_path):
    dirs = make(tmp_path)
    bmp = write_run(tmp_path / "m2bmp", {n: scene(n - 340) for n in WIN}, fmt="bmp")
    dirs["m2"] = bmp
    rc, res, w = check(dirs, "--frames", "345-364", "--name", "w")
    assert rc == 0 and w["name"] == "w" and w["clean_frames"] == 20 and w["swaps"] == [345, 364]
    rc, res, w = check(dirs, "--frames", "345-363")
    assert rc == 3 and w["clean_frames"] == 19


def test_frames_that_cannot_be_compared(tmp_path):
    dirs = make(tmp_path)
    write_run(tmp_path / "small", {n: scene(0)[:30] for n in WIN})
    dirs["m1"] = str(tmp_path / "small")
    rc, res, w = check(dirs)
    assert rc == 3 and not w["pass"] and "M1 is 80x30, R1 80x60: not the same mode" in w["why"][0]
    # one frame of another size inside a run: the window cannot be judged, and says which
    dirs = make(tmp_path / "one")
    Image.fromarray(scene(5)[:30]).save(Path(dirs["m2"]) / "shot_0345.png")
    rc, res, w = check(dirs)
    assert rc == 3 and w["why"][0].startswith("M2 swap 345 is 80x30, R1 swap ")
    assert w["why"][0].endswith(" 80x60: not the same mode")
    assert S.main(["--r1", dirs["r1"]]) == 2                              # usage
    assert S.main(["--r1", "/nonexistent", "--r2", dirs["r2"], "--m1", dirs["m1"],
                   "--m2", dirs["m2"]]) == 2
    assert S.main(["--r1", dirs["r1"], "--r2", dirs["r2"], "--m1", dirs["r1"], "--m2", dirs["r2"],
                   "--mask", "1,2,3"]) == 2


def test_a_sparse_capture_is_ambiguous_never_a_failure(tmp_path):
    # every 100th swap: one candidate per frame, so a different demo frame and a defect look
    # alike. M1 shows the next demo frame each time - in a dense capture that is a frame offset,
    # here it cannot be told from a defect: AMBIGUOUS with the reason, never FAIL
    sparse = (150, 250, 350)
    same = lambda n: scene(n - 340)                                       # noqa: E731
    dirs = make(tmp_path, nums=sparse, r1=same, r2=same, m2=same, m1=lambda n: scene(n - 339))
    rc, res, w = check(dirs, "--min-clean", "1")
    assert rc == 3 and w["ambiguous_frames"] == 3 and w["differing_pixels"] == 0
    assert frame(w, 250)["why"].startswith("M1's only candidate (swap 250) differs in ")
    assert any(n.startswith("!!! 3 frame(s) have one candidate") for n in w["notes"])
    # the same runs captured densely: the offset is found and every frame passes
    dense = make(tmp_path / "dense", m1=lambda n: scene(n - 339))
    rc, res, w = check(dense)
    assert w["offsets"]["m1"] == -1 and not any("one candidate" in n for n in w["notes"])
    assert w["ambiguous_frames"] == 0 and w["edge_frames"] == 1 and rc == 0


def test_boxes_join_touching_tiles_only():
    d = np.zeros((40, 40), bool)
    d[1, 1] = d[2, 9] = True               # tiles (0,0) and (0,1) touch: one box
    d[30:32, 30:33] = True                 # a separate region
    assert S.boxes_of(d) == [[30, 30, 3, 2, 6], [1, 1, 9, 2, 2]]
    assert S.boxes_of(np.zeros((8, 8), bool)) == []
    e = np.zeros((16, 64), bool)
    e[0, 63] = e[8, 0] = True              # the last tile of row 0 and the first of row 1: apart
    assert len(S.boxes_of(e)) == 2


# ---- coverage from an mglspy log ---------------------------------------------------------------
def hx(x):
    return "f:%08x" % struct.unpack("<I", struct.pack("<f", x))[0]


def dx(x):
    return "d:%016x" % struct.unpack("<Q", struct.pack("<d", x))[0]


def arr(*xs):
    return "[" + ",".join("%08x" % struct.unpack("<I", struct.pack("<f", x))[0] for x in xs) + "]"


class Spy:
    """an mglspy log, line by line, the way the recorder writes it"""

    def __init__(self, frames="all", outside="state"):
        self.lines = ["# mglspy 1 session=1 pid=1 tick=1 qpf=0000000000123456",
                      "# exe C:\\GAMES\\QUAKE2\\quake2.exe",
                      "# log E:\\SPY LOGS\\SPY.LOG max=268435456 frames=%s outside=%s dump=0 flush=0"
                      % (frames, outside), "@window 1"]
        self.n = 1

    def __call__(self, *line):
        self.lines.append(" ".join(str(x) for x in line))
        return self

    def swap(self):
        self.lines.append("@swap %d qpc=0000000100001770 cw=027f calls=1" % self.n)
        self.n += 1
        self.lines.append("@window %d" % self.n)

    def write(self, path):
        Path(path).write_bytes(("\r\n".join(self.lines) + "\r\n").encode("latin-1"))
        return str(path)


def three_d(s):
    """R_SetupGL and R_Clear: the frustum, then blend and alpha test off, depth test on"""
    s("glMatrixMode", "0x1701")("glLoadIdentity")("glFrustum", *[dx(v) for v in (-1, 1, -1, 1, 4, 4096)])
    s("glMatrixMode", "0x1700")("glLoadIdentity")("glEnable", "0x0de1")
    s("glDisable", "0x0be2")("glDisable", "0x0bc0")("glEnable", "0x0b71")
    s("glDepthRange", dx(0), dx(1))


def two_d(s):
    s("glMatrixMode", "0x1701")("glLoadIdentity")("glOrtho", *[dx(v) for v in (0, 640, 480, 0, -99999, 99999)])
    s("glMatrixMode", "0x1700")("glLoadIdentity")("glDisable", "0x0b71")("glEnable", "0x0bc0")


def quad2d(s, x, y, w, h, s0, t0, s1, t1):
    s("glBegin", "0x0007")
    for (vx, vy, ts, tt) in ((x, y, s0, t0), (x + w, y, s1, t0), (x + w, y + h, s1, t1), (x, y + h, s0, t1)):
        s("glTexCoord2f", hx(ts), hx(tt))("glVertex2f", hx(vx), hx(vy))
    s("glEnd")


def tri(s, mode, n=3, tc=True, color=False, mt=False, xyz=(1, 2, 3)):
    s("glBegin", mode)
    for i in range(n):
        if mt:
            s("glMTexCoord2fSGIS", "0x835e", hx(0.5), hx(0.5))("glMTexCoord2fSGIS", "0x835f", hx(0.1), hx(0.1))
        elif tc:
            s("glTexCoord2f", hx(0.25 * i), hx(0.5))
        if color:
            s("glColor4f", hx(0.5), hx(0.5), hx(0.5), hx(1))
        s("glVertex3f", hx(xyz[0] + i), hx(xyz[1]), hx(xyz[2]))
    s("glEnd")


def quake2_frame(s):
    """one frame drawing every COVERAGE item, each the way Quake II 3.20 draws it"""
    three_d(s)
    s("glDisable", "0x0be2")
    tri(s, "0x0009", n=4, mt=True)                                        # world
    s("glTexSubImage2D", "0x0de1", 0, 1, 1, 2, 2, "0x1908", "0x1401", "p:30000150")   # dynamic light
    s(".md5 e65a4e666b1fce8f4bb72a8c252f3c2b n=16 texsubimage2d 2x2 fmt=0x1908 type=0x1401 align=4 row=0 skip=0,0")
    s("glBegin", "0x0007")                                                # sky
    for st in ((0.01, 0.2), (0.01, 0.9), (0.99, 0.9), (0.99, 0.2)):
        s("glTexCoord2f", hx(st[0]), hx(st[1]))("glVertex3f", hx(1), hx(2), hx(3))
    s("glEnd")
    s("glColor4f", hx(0.5), hx(0.5), hx(0.5), hx(1))
    tri(s, "0x0006", n=5)                                                 # warp
    s("glEnable", "0x0be2")("glColor4f", hx(0.5), hx(0.5), hx(0.5), hx(0.33))
    tri(s, "0x0009")                                                      # alpha surface
    s("glDisable", "0x0be2")
    tri(s, "0x0005", n=6, color=True)                                     # alias model
    s("glDepthRange", dx(0), dx(0.3))
    tri(s, "0x0005", n=4, color=True)                                     # weapon
    s("glDepthRange", dx(0), dx(1))
    s("glEnable", "0x0bc0")("glBegin", "0x0007")                          # sprite
    for st in ((0, 1), (0, 0), (1, 0), (1, 1)):
        s("glTexCoord2f", hx(st[0]), hx(st[1]))("glVertex3f", hx(5), hx(6), hx(7))
    s("glEnd")("glDisable", "0x0bc0")
    s("glDisable", "0x0bc0")("glEnable", "0x0be2")("glDisable", "0x0b71")("glDisable", "0x0de1")
    s("glLoadIdentity")("glRotatef", hx(-90), hx(1), hx(0), hx(0))
    s("glColor4fv", arr(1, 0, 0, 0.3))("glBegin", "0x0007")              # polyblend
    for v in ((10, 100, 100), (10, -100, 100), (10, -100, -100), (10, 100, -100)):
        s("glVertex3f", *[hx(x) for x in v])
    s("glEnd")("glDisable", "0x0be2")("glEnable", "0x0de1")
    two_d(s)
    quad2d(s, 16, 400, 24, 24, 0, 0, 1, 1)                                # hud icon
    quad2d(s, 64, 64, 256, 128, 0, 0, 1, 1)                               # a 2D picture
    quad2d(s, 8, 8, 8, 8, 0.0625, 0.125, 0.125, 0.1875)                   # a console character


def near_misses(s):
    """draws that look like an item and are not"""
    three_d(s)
    tri(s, "0x0005", n=4, color=True)                       # alias at the full depth range: no weapon
    s("glBegin", "0x0007")                                  # corner texcoords, no alpha test or blend
    for st in ((0, 1), (0, 0), (1, 0), (1, 1)):
        s("glTexCoord2f", hx(st[0]), hx(st[1]))("glVertex3f", hx(5), hx(6), hx(7))
    s("glEnd")
    s("glEnable", "0x0be2")("glDisable", "0x0de1")("glBegin", "0x0007")   # depth test on: no polyblend
    for v in ((10, 100, 100), (10, -100, 100), (10, -100, -100), (10, 100, -100)):
        s("glVertex3f", *[hx(x) for x in v])
    s("glEnd")("glDisable", "0x0be2")("glEnable", "0x0de1")
    two_d(s)
    quad2d(s, 8, 8, 8, 8, 0.0, 0.0, 0.125, 0.125)           # 8x8 but a 1/8 texcoord step: hud, not text
    s("glTexSubImage2D", "0x0de1", 0, 0, 0, 2, 2, "0x1908", "0x1401", "p:30000150")    # in 2D


def other_projections(s):
    """a projection that is not ONE glOrtho/glFrustum onto the identity is no kind the table knows"""
    s("glMatrixMode", "0x1701")("glLoadIdentity")("glFrustum", *[dx(v) for v in (-1, 1, -1, 1, 4, 4096)])
    s("glOrtho", *[dx(v) for v in (0, 640, 480, 0, -99999, 99999)])     # an ortho times a frustum
    s("glMatrixMode", "0x1700")
    quad2d(s, 16, 400, 24, 24, 0, 0, 1, 1)                  # would be HUD under an ortho
    ident = [1.0 if i % 5 == 0 else 0.0 for i in range(16)]
    s("glMatrixMode", "0x1701")("glLoadMatrixf", arr(*ident))("glMatrixMode", "0x1700")
    tri(s, "0x0009", n=4, mt=True)                          # would be world under a frustum


def test_coverage_items_from_quake_iis_draw_shapes(tmp_path):
    s = Spy()
    quake2_frame(s)
    s.swap()
    near_misses(s)
    s.swap()
    other_projections(s)
    s.swap()
    sp = S.SpyLog(s.write(tmp_path / "spy.log"))
    assert sp.frames[1] == set(S.COVERAGE)
    assert sp.frames[2] == {"alias_model", "hud"}
    assert sp.frames[3] == set()
    assert not sp.notes and not sp.alarms


def test_coverage_needs_the_frames_logged_in_full(tmp_path):
    s = Spy(frames="2", outside="state")
    s.lines.remove("@window 1")
    quake2_frame(s)
    s.lines.append("@swap 1 qpc=0 cw=027f calls=1")
    s.lines.append("@window 2")
    s.n = 2
    three_d(s)
    tri(s, "0x0009", n=3)
    s.swap()
    sp = S.SpyLog(s.write(tmp_path / "spy.log"))
    assert 1 not in sp.frames and sp.frames[2] == {"world"}


def test_coverage_in_the_verdict_and_gate_reads_it(tmp_path):
    import gate
    assert S.COVERAGE == gate.COVERAGE and S.MIN_CLEAN == gate.MIN_CLEAN
    s = Spy()
    for n in WIN:
        s.n = n
        if n == 340:
            s.lines[-1] = "@window 340"
        (quake2_frame if n == 350 else near_misses)(s)
        s.swap()
    spy = s.write(tmp_path / "spy.log")
    dirs = make(tmp_path)
    rc, res, w = check(dirs, spy=spy)
    assert rc == 0 and w["covers"] == list(S.COVERAGE) and w["covers_clean"] == list(S.COVERAGE)
    assert w["covers_frames"]["weapon"] == [350] and w["coverage_source"] == spy
    assert res["coverage_missing"] == []
    v = gate.pixel_verdict(gate.load_shots([str(Path(dirs["r1"]).parent / "verdict.json")]))
    assert v["pass"] and v["missing"] == [], v
    # read 16 frames off (--spy-offset), the window's swaps meet only the near-miss frames of the
    # log: the items are missing, and the gate says which
    rc, res, w = check(dirs, "--spy-offset", "16", spy=spy)
    assert w["covers"] == ["alias_model", "hud"] and "weapon" in res["coverage_missing"]
    v = gate.pixel_verdict(gate.load_shots([str(Path(dirs["r1"]).parent / "verdict.json")]))
    assert not v["pass"] and "weapon" in v["missing"]
    # no log: coverage unknown, and the gate fails on it
    rc, res, w = check(dirs)
    assert w["covers"] == [] and w["coverage_source"] is None and rc == 0
    assert not gate.pixel_verdict(res["windows"])["pass"]
    # a failing window fails the gate whatever it covers
    dirs = make(tmp_path / "bad", m1=lambda n: scene(n - 340, stamp=[(1, 1, (0, 0, 0))]))
    rc, res, w = check(dirs, spy=spy)
    assert rc == 1 and not gate.pixel_verdict(res["windows"])["pass"]


def test_a_log_the_recorder_wrote(tmp_path):
    """mglspy built and run in the PE harness on a Quake II-shaped frame: the coverage parser reads
    the real recorder's lines (float bits, doubles, inline arrays, wglGetProcAddress lines)"""
    import recorder_support as R
    miss = R.missing_tools()
    if miss or not __import__("shutil").which("gcc"):
        pytest.skip("!!! the mglspy PE harness NOT run: missing %s" % ", ".join(miss or ["gcc"]))
    import test_mglspy as T
    rows, order, _ = R.gen().build_model("mglspy", str(T.SIGS), str(R.GLLIST))
    text, rc = R.build("mglspy", tmp_path)
    assert rc == 0, text[-2000:]
    pool = R.Pool()
    s = T.Script(rows, pool)
    f = R.f32

    def d(x):
        lo, hi = struct.unpack("<II", struct.pack("<d", x))
        return [lo, hi]

    def proj(kind, vals):
        s("glMatrixMode", 0x1701)("glLoadIdentity")
        s(kind, *[w for v in vals for w in d(v)])
        s("glMatrixMode", 0x1700)("glLoadIdentity")
    proj("glFrustum", (-1, 1, -1, 1, 4, 4096))
    s("glEnable", 0x0DE1)("glEnable", 0x0B71)("glDepthRange", *d(0), *d(1))
    s("glBegin", 9)                                                      # world (multitexture)
    for i in range(3):
        s.ext("glMTexCoord2fSGIS", 0x835E, f(0.5), f(0.25))
        s.ext("glMTexCoord2fSGIS", 0x835F, f(0.5), f(0.25))
        s("glVertex3f", f(1 + i), f(2), f(3))
    s("glEnd")
    s("glTexSubImage2D", 0x0DE1, 0, 1, 1, 2, 2, 0x1908, 0x1401, pool.region(64))
    s("glDepthRange", *d(0), *d(0.3))
    s("glBegin", 5)                                                      # the weapon
    for i in range(4):
        s("glTexCoord2f", f(0.1), f(0.2))("glColor4f", f(1), f(1), f(1), f(1))("glVertex3f", f(i), f(0), f(0))
    s("glEnd")("glDepthRange", *d(0), *d(1))
    s("glEnable", 0x0BE2)("glDisable", 0x0B71)("glDisable", 0x0DE1)
    s("glColor4fv", pool.put(struct.pack("<4f", 1, 0, 0, 0.3)))("glBegin", 7)
    for v in ((10, 100, 100), (10, -100, 100), (10, -100, -100), (10, 100, -100)):
        s("glVertex3f", *[f(x) for x in v])
    s("glEnd")("glDisable", 0x0BE2)("glEnable", 0x0DE1)
    proj("glOrtho", (0, 640, 480, 0, -99999, 99999))
    s("glBegin", 7)                                                      # a console character
    for (x, y, ts, tt) in ((8, 8, 0.0625, 0.125), (16, 8, 0.125, 0.125), (16, 16, 0.125, 0.1875),
                           (8, 16, 0.0625, 0.1875)):
        s("glTexCoord2f", f(ts), f(tt))("glVertex2f", f(x), f(y))
    s("glEnd")("wglSwapBuffers", 0x1100)
    S_ = [dict(name="q2", env=["MGLSPY_LOG=" + T.LOG], calls=s.calls)]
    nexts = [(r.name, r.pop, False, order[r.export] is None) for r in rows]
    htext = R.header((tmp_path / "mglspy.dll").read_bytes(), "mglspy.dll", nexts, S_, pool, T.ENV_BLOCK)
    try:
        exe = R.compile_harness(htext, tmp_path / "h")
    except RuntimeError as e:
        if "-m32" in str(e) or "gnu/stubs-32" in str(e) or "elf_i386" in str(e):
            pytest.skip("!!! the mglspy PE harness NOT run: no 32-bit host toolchain (%s)" % str(e)[:200])
        raise
    r = R.run(exe, "q2")
    log = tmp_path / "SPY.LOG"
    log.write_bytes(("\r\n".join(r.lines) + "\r\n").encode("latin-1"))
    sp = S.SpyLog(str(log))
    assert sp.frames == {1: {"world", "dynamic_light", "alias_model", "weapon", "polyblend",
                             "console_text"}}, "\n".join(r.lines)


# ---- a v2batch.py batch ------------------------------------------------------------------------------
def test_a_batch_folder(tmp_path):
    root = tmp_path / "v2"
    cells, n = [], 0
    for g, nums in (("s340", WIN), ("w140", range(140, 161))):
        for role in ("r1", "m1", "r2", "m2"):
            run = "results/2026_%s_%s" % (role, g)
            sh = 0
            cur = {"r1": blink(0), "r2": blink(1), "m1": blink(3), "m2": lambda k: False}[role]
            write_run(root / run, {k + sh: scene(k - nums[0], cursor=cur(k)) for k in nums})
            # a run with no results.json is no evidence (gate.py's rule, which --batch applies to
            # each window since 2026-12-23): these are 332ee07b-style runs, nothing unverified
            (root / run / "results.json").write_text(json.dumps({"gl_driver": "mgl332", "unverified": []}))
            n += 1
            cells.append({"cell": n, "label": "%s_%s" % (role, g), "run": run})
    cells.append({"cell": n + 1, "label": "z_restore", "run": "results/2026_z"})
    cells.append({"cell": n + 2, "label": "r1_lonely", "run": "results/2026_r1_s340"})
    bdir = root / "results" / "batch_x"
    bdir.mkdir(parents=True)
    (bdir / "summary.json").write_text(json.dumps({"name": "mglx_shot", "cells": cells}))
    s = Spy()
    s.lines[-1] = "@window 140"
    s.n = 140
    for k in range(140, 161):
        quake2_frame(s)
        s.swap()
    s.write(root / "results/2026_r1_w140" / "mglspy.log")
    out = tmp_path / "v.json"
    rc = S.main(["--batch", str(bdir), "--root", str(root), "-o", str(out)])
    res = json.loads(out.read_text())
    names = [w["name"] for w in res["windows"]]
    assert names == ["s340 340-365", "w140 140-160", "lonely"]
    s340, w140, lonely = res["windows"]
    assert s340["pass"] and w140["pass"] and w140["clean_frames"] == 21
    assert w140["covers"] == list(S.COVERAGE) and s340["covers"] == []
    assert not lonely["pass"] and "no R2/M1/M2 run of window lonely" in lonely["why"][0]
    assert rc == 3 and res["verdict"] == "INSUFFICIENT"
    assert S.main(["--batch", str(tmp_path / "nothing")]) == 2
    assert S.main(["--batch", str(bdir), "--r1", "x"]) == 2
    # one run's results.json gone, or carrying an unverified line: that window is no evidence
    (root / "results/2026_m2_w140" / "results.json").unlink()
    (root / "results/2026_r2_s340" / "results.json").write_text(json.dumps({"unverified": ["!!! pins"]}))
    S.main(["--batch", str(bdir), "--root", str(root), "-o", str(out)])
    res = json.loads(out.read_text())
    s340, w140 = res["windows"][:2]
    assert not s340["pass"] and not w140["pass"] and res["verdict"] == "INSUFFICIENT"
    assert "UNVERIFIED" in " ".join(s340["why"]) and "!!! pins" in " ".join(s340["why"])
    assert "no readable results.json" in " ".join(w140["why"])
