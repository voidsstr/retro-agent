"""Our Voodoo 2 (cvg) Glide's grLfbReadRegion returns every pixel of a region in the third
colour buffer - G5 in voodoo-cleanroom/README.md section 16, fixed 2026-12-24.

The chip hands back the third colour buffer of a triple-buffered mode with each 64-pixel
(128-byte) group's two 32-pixel tiles swapped, and glfb.c's grLfbReadRegion swaps them back
for the caller (the `swapP` path). Its leading-slop step computed the end of the group's
second tile as `end - kTileSize - sizeof(FxU16)`, two bytes short. So a region that starts
part-way into a group and ends in that group's second half lost its last pixel on every row:
x 608, width 32 got 31 pixels a row, and the last column kept whatever the caller's buffer
held. Found on .243 2026-12-23: in a replay of Half-Life's calls, column 639 differed from
3dfx's Glide in 13,279 pixel reads. Whole-width reads (the games' screenshots) start on a
group, take another path and were never affected. The same line is in the Glide 3 cvg tree.

Fork voidsstr/retro3dfx-glide branch `voodoo2-g3-lfbread` (LFBREAD_PIN): the deployed Glide
(fork_source_support.V2_PIN e2706dd, cff8df2d on .243) with that term removed in both trees.

How it is checked, with no hardware: the fork's own `swapP` loop, sliced out of glfb.c at
the pin, is compiled on the host into a harness that lays a frame buffer out tile-swapped
the way that loop expects. It then reads every region (x, width) of a 1024-pixel row, two
rows at a time, at two heights, into a sentinel-filled buffer one pixel wider than the
region. The same harness on the deployed source must show the defect exactly: 48,640 of
1,049,600 reads, each missing the last column and nothing else. So the harness is known to
reproduce what .243 showed before it is believed about the fix. The buffers are mapped
below 4 GB (MAP_32BIT) because the loop casts pointers to FxU32; a host that cannot do that
SKIPS, loudly. The test compiles the GPL fork's code from the gitignored clone at run time;
none of it is copied into this repository.

Not yet on hardware: a replay on .243 of the Half-Life calls (decision 11 keeps Half-Life
itself on 3dfx's Glide) must show column 639 equal to 3dfx's.
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fork_source_support as fss  # noqa: E402

CR = Path(__file__).resolve().parents[2] / "voodoo-cleanroom"

LFBREAD_PIN = "efde34cf89f96dbee4563f5d1ea8747f2d419a2c"
LFBREAD_BRANCH = "voodoo2-g3-lfbread"
LFBREAD_CLONES = ("v2fork-lfbread", "retro3dfx-glide-v2", "retro3dfx-glide")
GLFB = ("glide2x/cvg/glide/src/glfb.c", "glide3x/cvg/glide3/src/glfb.c")

READS = 1049600          # 2 row pairs x every (x, width) with x + width <= 1024
DROPPED = 48640          # 2 x 16 groups x (31 x 32 + 528): start inside a group, end in its 2nd half


def _lfbread_fork():
    tried = []
    for sub in LFBREAD_CLONES:
        clone = fss.clone_root(sub, "glide2x/cvg", CR.parent)
        if clone is None:
            continue
        if not fss.has_ref(clone, LFBREAD_PIN):
            tried.append(str(clone))
            continue
        if fss.is_ancestor(clone, LFBREAD_PIN, "HEAD"):
            return clone, clone, None
        dest = CR / "build" / ("v2fork-" + LFBREAD_PIN[:12])
        return fss.export_tree(clone, LFBREAD_PIN, dest, fss.V2_EXPORT_PATHS), clone, None
    if tried:
        return None, None, ("no clone holds the grLfbReadRegion fix %s (branch %s; looked in %s - "
                            "git -C <clone> fetch origin %s)"
                            % (LFBREAD_PIN[:7], LFBREAD_BRANCH, ", ".join(tried), LFBREAD_BRANCH))
    return None, None, ("no retro3dfx-glide clone under voodoo-cleanroom/build/ (%s)"
                        % ", ".join(LFBREAD_CLONES))


LFORK, LFORK_GIT, LFORK_WHY = _lfbread_fork()
DFORK, DFORK_GIT, DFORK_WHY = fss.v2_fork(CR.parent)      # the deployed Glide, fss.V2_PIN


def swap_block(text):
    """The `if (swapP) { while(scanline--) { ... } }` statement of grLfbReadRegion."""
    i = text.find("if (swapP) {\n        while(scanline--)")
    assert i >= 0, "grLfbReadRegion's swapP loop moved - update this test's slice"
    depth, j = 0, text.index("{", i)
    while True:
        if text[j] == "{":
            depth += 1
        elif text[j] == "}":
            depth -= 1
            if depth == 0:
                return text[i:j + 1]
        j += 1


HARNESS = r'''
#define _GNU_SOURCE
#include <stdio.h>
#include <sys/mman.h>
typedef unsigned int FxU32; typedef unsigned short FxU16; typedef unsigned char FxU8; typedef int FxBool;
#define MIN(a,b) ((a)<(b)?(a):(b))
#define GR_GET(s)   (*(volatile FxU32 *)&(s))
#define GR_GET16(s) ((FxU16)(*(volatile FxU16 *)&(s)))
#define kTileSize (32 * sizeof(FxU16))
#define kTileMask (kTileSize - 1)
#define kPageMask ((kTileSize << 1) - 1)
static void swapread(const FxU32 *srcData, FxU32 *dstData, FxU32 scanline, FxU32 length,
                     FxU32 dstJump, FxU32 srcJump) {
  const FxBool swapP = 1;
  @BLOCK@
}
#define STRIDE 2048u
#define ROWS 4
#define W 1024
static FxU16 v(int r, int c) { return (FxU16)((r << 10) | c); }   /* never 0xDEAD for r < 4 */
int main(void) {
  FxU8 *lfb = mmap(0, STRIDE * ROWS + 4096, PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANONYMOUS|MAP_32BIT, -1, 0);
  FxU16 *dst = mmap(0, 1 << 16, PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANONYMOUS|MAP_32BIT, -1, 0);
  if (lfb == MAP_FAILED || dst == MAP_FAILED) { puts("MMAP FAILED"); return 2; }
  /* the third colour buffer as the chip returns it: each 128-byte group's 32-pixel tiles swapped */
  for (int r = 0; r < ROWS; r++) for (int c = 0; c < W; c++) {
    unsigned L = 2u * c, g = L / 128, off = L % 128, ph = off < 64 ? off + 64 : off - 64;
    *(FxU16 *)(lfb + r * STRIDE + g * 128 + ph) = v(r, c);
  }
  long reads = 0, bad = 0, last = 0, overrun = 0, other = 0;
  const int h = 2;
  for (int y = 0; y + h <= ROWS; y += 2)
  for (int x = 0; x < W; x++) for (int w = 1; x + w <= W; w++) {
    unsigned dstride = 2u * w + 4, total = dstride * h + 16;
    for (unsigned k = 0; k < total / 2; k++) dst[k] = 0xDEAD;
    swapread((const FxU32 *)(lfb + y * STRIDE + 2u * x), (FxU32 *)dst, h, 2u * w,
             dstride - 2u * w, STRIDE - 2u * w);
    reads++;
    int fail = 0, lastonly = 1, over = 0;
    for (int r = 0; r < h; r++) {
      FxU16 *row = (FxU16 *)((FxU8 *)dst + r * dstride);
      for (int i = 0; i < w; i++)
        if (row[i] != v(y + r, x + i)) { fail = 1; if (i != w - 1 || row[i] != 0xDEAD) lastonly = 0; }
      if (row[w] != 0xDEAD || row[w + 1] != 0xDEAD) { fail = 1; over = 1; lastonly = 0; }
    }
    if (dst[(dstride * h) / 2] != 0xDEAD) { fail = 1; over = 1; lastonly = 0; }
    if (fail) { bad++; if (over) overrun++; else if (lastonly) last++; else other++; }
    if (y == 0 && ((x == 608 && w == 32) || (x == 0 && w == 640)))
      printf("x%dw%d %s\n", x, w, fail ? (lastonly ? "last-column-dropped" : "wrong") : "ok");
  }
  printf("reads %ld bad %ld last_column_only %ld overrun %ld other %ld\n", reads, bad, last, overrun, other);
  return 0;
}
'''


def run_harness(glfb_text):
    cc = shutil.which("gcc")
    if not cc:
        pytest.skip("no host gcc - grLfbReadRegion's tile-swapped read NOT run")
    src = HARNESS.replace("@BLOCK@", swap_block(glfb_text))
    with tempfile.TemporaryDirectory() as d:
        c, exe = Path(d) / "lfbread.c", Path(d) / "lfbread"
        c.write_text(src)
        r = subprocess.run([cc, "-O2", "-w", str(c), "-o", str(exe)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-3000:]
        r = subprocess.run([str(exe)], capture_output=True, text=True, timeout=600)
    if "MMAP FAILED" in r.stdout:
        pytest.skip("this host cannot map below 4 GB (MAP_32BIT) - grLfbReadRegion's loop casts "
                    "pointers to FxU32, so it was NOT run")
    assert r.returncode == 0, r.stdout + r.stderr
    m = re.search(r"reads (\d+) bad (\d+) last_column_only (\d+) overrun (\d+) other (\d+)", r.stdout)
    assert m, r.stdout
    cases = dict(re.findall(r"^(x\d+w\d+) (\S+)$", r.stdout, re.M))
    return dict(zip(("reads", "bad", "last", "overrun", "other"), map(int, m.groups()))), cases


def _text(root, rel, why):
    if root is None:
        pytest.skip(why + " - grLfbReadRegion's tile-swapped read NOT checked")
    return (root / rel).read_text(errors="replace")


@pytest.mark.parametrize("rel", GLFB)
def test_the_fixed_read_returns_every_pixel_of_every_region(rel):
    got, cases = run_harness(_text(LFORK, rel, LFORK_WHY))
    assert got == {"reads": READS, "bad": 0, "last": 0, "overrun": 0, "other": 0}
    assert cases == {"x608w32": "ok", "x0w640": "ok"}


@pytest.mark.parametrize("rel", GLFB)
def test_the_deployed_read_dropped_the_last_column_and_nothing_else(rel):
    """The harness on the deployed Glide shows .243's defect: x 608 width 32 short by its last
    column, whole-width reads fine, and nothing else wrong anywhere."""
    got, cases = run_harness(_text(DFORK, rel, DFORK_WHY))
    assert got == {"reads": READS, "bad": DROPPED, "last": DROPPED, "overrun": 0, "other": 0}
    assert cases == {"x608w32": "last-column-dropped", "x0w640": "ok"}


def test_the_branch_is_the_deployed_glide_plus_this_one_term():
    if LFORK_GIT is None:
        pytest.skip(LFORK_WHY + " - the branch's diff against the deployed Glide NOT checked")
    if not fss.has_ref(LFORK_GIT, fss.V2_PIN):
        pytest.skip("%s lacks the deployed pin %s (git -C <clone> fetch origin)"
                    % (LFORK_GIT, fss.V2_PIN[:7]))
    assert fss.is_ancestor(LFORK_GIT, fss.V2_PIN, LFBREAD_PIN), "built on the deployed Glide"
    r = subprocess.run(["git", "-C", str(LFORK_GIT), "diff", "-U0", fss.V2_PIN, LFBREAD_PIN],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    files = re.findall(r"^\+\+\+ b/(\S+)$", r.stdout, re.M)
    assert sorted(files) == sorted(GLFB)
    removed = [l[1:] for l in r.stdout.splitlines() if l.startswith("-") and not l.startswith("---")]
    # the only code removed, in each tree, is the term that made the tile end two bytes short
    assert len(removed) == 2 and all("end - kTileSize - sizeof(FxU16)" in l for l in removed)
    added = [l[1:] for l in r.stdout.splitlines() if l.startswith("+") and not l.startswith("+++")]
    code = [l for l in added if l.strip() and not l.strip().startswith(("/*", "*"))]
    assert len(code) == 2 and all(re.search(r"end - kTileSize\);\s*$", l) for l in code)
