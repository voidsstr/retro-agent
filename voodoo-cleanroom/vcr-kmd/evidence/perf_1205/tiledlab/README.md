# The tiled buffer lab on silicon: tiled colour + depth buffers double our D3D fill on one VSA-100 (2026-12-06)

These are **LAB rows, never product rows.** A tiled colour buffer scans out scrambled; the fill
numbers are the 3D engine's own.

- **Lane:** clean-room (vcr-kmd).
- **Build:** branch `worktree-tiledlab-port` c61ae05c = master 7caf4083 (with the SS2 flip wait)
  plus the lab's three commits. vcrdd 27ffa4bc, vcrmp b732701e, vcrctl 05847fc8. Deployed
  with `deploy_box.py` (`192.168.1.124_*_install/`).
- **Box:** `.124`, Voodoo 5 6000, ONE chip for D3D, master core clock 166.806 MHz (read before
  every set).
- **Probe:** `d3dprobe perf --fill 8 --full --novsync`, 1024x768x16 (SS2's mode: pitch 2048 =
  16 tiles, 768 = 24 tile rows, so neither buffer is refused), 120 frames, 8 layers, paced
  5 s + 6 s.
- **Tool:** `fillrun.py` (from `ss2_1204/tools`, writing here). `--lab N` arms `vcrctl lab set N`
  before the runs, reads `vcrctl lab` after each, and sets 0 at the end, reading it back.
  Every lab run reports its targets tiled (`rt 2/0 z 2/0`: tiled/refused) and 0 refusals.

| case | memory streams | linear | Z tiled (`lab 1`) | Z + colour tiled (`lab 3`) | lab 3 / linear |
|---|---|---|---|---|---|
| 1 texture + Z (`--tex 1 --zt`) | texture, Z r/w, colour | 0.252 | 0.301 | **0.563** | **2.23x** |
| Z only (`--tex 0 --zt`) | Z r/w, colour | 0.488 | 0.607 | **0.928** | **1.90x** |
| 1 texture (`--tex 1`) | texture, colour | 0.493 | - | **0.799** | **1.62x** |
| flat (`--tex 0`) | colour | 0.972 | - | 0.970 | 1.00x |
| alpha blend (`--tex 0 --blend`) | colour r/w | 0.576 | - | **0.954** | **1.66x** |

px/clk = Mpix/s / 166.806. Raw rows: `fill_linear.jsonl`, `fill_tiled.jsonl` (each names the
d3dprobe md5 and the lab state). Logs: `run_*.log`.

**What it settles.** The linear buffer layout costs this HAL about half its fill on every
case that touches memory twice. **Colour tiling is most of the gain:** with Z alone tiled,
texture + Z rises only from 0.252 to 0.301. A flat fill, a single write stream, does not
change. Our Glide on the same chip reads 0.851 for texture + Z
(`../../ss2_1204/INDEX.md`). The remaining gap from 0.563 is not explained yet; 2PPC was
already ruled out at 1PPC there.

**What it means.** SS2 at 1024x768x16 is fill-bound (~10 GPU clocks per screen pixel,
`../../ss2_1204/INDEX.md` §2), so tiled targets roughly halve its GPU time. The vendor's own
4-chip SLI layout is tiled too (`../reports/vendor.md`). The product work the lab README
lists:
- tiled allocation (4 KB-aligned surfaces, pitch in tiles, the last tile row);
- scan-out of a tiled colour buffer (the video unit's tiled desktop/overlay stride, as
  Glide's fullscreen does);
- a CPU view that untiles (the LFB's tiled aperture for Lock);
- the 2D engine's tiled flag for Blt.
