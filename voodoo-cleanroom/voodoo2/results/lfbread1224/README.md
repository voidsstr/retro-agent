# G5 fixed on the host: `grLfbReadRegion` gets the last pixel back (2026-12-24)

Fork `voidsstr/retro3dfx-glide`, branch **`voodoo2-g3-lfbread`**, commit **`efde34c`**. It is
the deployed Glide (`e2706dd`, `cff8df2d` on `.243`) with one term removed in the Glide 2 and the
Glide 3 cvg trees. **Not yet run on `.243`**: the box has been off since 00:33 on 12-24.

## The defect

With three colour buffers, the chip hands back the third one with each 64-pixel (128-byte)
group's two 32-pixel tiles swapped. `glfb.c`'s `grLfbReadRegion` swaps them back (its `swapP`
path). The leading-slop step ended the group's second tile at
`end - kTileSize - sizeof(FxU16)` in physical memory, two bytes short. So a region that starts
part-way into a group and ends in that group's second half lost its last pixel on every row.

- x 608, width 32 got 31 pixels a row, which is what `.243` showed on 12-23
  ([`../iter1222/apply/APPLY.md`](../iter1222/apply/APPLY.md)): column 639 differed from 3dfx's
  3.02.02 in 13,279 pixel reads, and ours was always 0.
- Whole-width reads start on a group and take another path, so they were never affected. That
  covers the games' screenshots.

## The host check (`tests/python/test_voodoo2_lfbread.py`)

The `swapP` loop is sliced out of each tree's `glfb.c` and compiled on the host. The harness lays
out a 1024-pixel frame buffer tile-swapped the way the loop expects. It reads every region
(x, width) two rows at a time, at two heights, into a sentinel-filled buffer one pixel wider than
the region.

| source | reads | wrong | of which last column only | written past the region |
|---|---|---|---|---|
| deployed `e2706dd`, Glide 2 and Glide 3 | 1,049,600 | **48,640** | 48,640 | 0 |
| `efde34c`, Glide 2 and Glide 3 | 1,049,600 | **0** | 0 | 0 |

- 48,640 is exactly the case described above: 2 row pairs × 16 groups × (31 × 32 + 528) widths.
- x 608 width 32 drops its last column on `e2706dd` and is whole on `efde34c`. x 0 width 640 is
  whole on both.
- The harness reproduces what `.243` showed before it is believed about the fix.

## The binary

`build-v2.sh` links inside the fork tree with `--enable-auto-image-base`, which takes the image
base from a hash of that path. So a rebuild in another checkout gets another base and another
md5, even when nothing else differs.

**Built at one path** (`v2fork-lfbread`), the two commits differ in two bytes per DLL: the
displacement (`0xBE` → `0xC0`, that is −66 → −64) and the PE checksum.

| DLL | `e2706dd` | `efde34c` | bytes that differ |
|---|---|---|---|
| `glide2x_v2.dll` | `bbb0a00f` | `827c646e` | `0xad2d` (displacement), `0xd9` (checksum) |
| `glide2x_v2_c.dll` | `1bc3ffc9` | `e70f8e57` | 2 |
| `glide3x_v2.dll` | `a1d62849` | `741e0544` | `0x1127c` (displacement), `0xd8` (checksum) |

**Against the DLL `.243` runs:** `tools/pe_rebase_cmp.py` moves a DLL to another DLL's base by
applying its own `.reloc` table, which is what the loader does.
- The `e2706dd` rebuild, moved to `cff8df2d`'s base (3,436 relocations), **is `cff8df2d` byte for
  byte**.
- The fix moved the same way is **`dc305adb`**. It differs from `cff8df2d` at `0xad2d`
  (`be` → `c0`) and `0xd9` (checksum), and nowhere else.

## Candidates

Archived in `~/.retro-fleet/v2-evidence/2026-12-24/lfbread/` (`MD5SUMS`, both builds, their logs):
- `glide2x_v2_efde34c_at_cff8df2d_base.dll`, **`dc305adb`**: the running DLL plus the fix byte,
  at the base that is known to load on `.243`. This is the one to try first.
- `out_efde34c/glide2x_v2.dll`, `827c646e`: as linked, base `0x6c440000`.
- `out_efde34c/glide3x_v2.dll`, `741e0544`.

## Still owed on `.243`

1. Replay the iter1222 apply's C3 script through the candidate (`tools/v2play`, as in
   APPLY.md §2). Column 639 must equal 3dfx's after each of frame 422's 71 band reads, and the
   frame-422 picture must stay equal to the game's own read-back (`77bea507`), as B2's did.
2. Run the Quake II smoke exactly as the 12-23 deploy did.
3. Only then deploy, under the deploy hold, with `cff8df2d` kept for rollback.
