# Quincunx-class AA resolve filters - the build to test (2026-12-16)

Clean-room lane. Design, switches, read-back paths, risks and the round-by-round
hardware test plan: [`docs/research/doom3-v5/impl-quincunx.md`](../../../../docs/research/doom3-v5/impl-quincunx.md).
**Rounds B and C (the first run of each filter) ran on `.124` on 2026-12-16, attended,
with the filter active in every cell and no freeze - section "Rounds B and C" below.
Rounds A, D, E and F, and B and C again untraced (B2, C2), ran unattended on 2026-12-17:
the filter costs 23 % at 1024x768x32, 5 % at 1024x768x16 and nothing at 800x600x32 -
section "The unattended batch" below.**

| file | md5 | what |
|---|---|---|
| `glide3x_h5_aaf_1addbe8_13812fea.dll` | `13812fea978ac6f80ffb726332a9a78d` | our h5 Glide, fork `voidsstr/retro3dfx-glide` branch `retro3dfx-quincunx` at `1addbe8` (the review fixes of 2026-12-16 over `52d6aed`; from `104fa84`, the `0fa2da0a` build `.124` runs), C triangle setup, built by `voodoo-cleanroom/tools/build-h5-glide-c.sh` (the build-stack.sh flags). Same 105 imports and 393 exports as `0fa2da0a` (and as the `52d6aed` build `3b713ebe` it replaces), 0 SSE2 (`tools/pe_compare.py`). Deploy as `system32\glide3x.dll`; keep `0fa2da0a` as the rollback |
| `vcrctl_aaf_60094656.exe` | `600946569b04aeffc497dfcc219d1269` | `vcr-kmd/tools/vcrctl.c` of this branch (adds `aafilter`), the Makefile's command line (`-O2 -Wall -Wextra -march=i586 ... -static -lgdi32 -luser32`). Deploy as `C:\vcr\vcrctl_aaf.exe` so the round tooling's `C:\vcr\vcrctl.exe` stays as it is |

The `52d6aed` build (`glide3x_h5_aaf_52d6aed_3b713ebe.dll`, md5 `3b713ebe...`) was
removed from this directory: it is the one the 2026-12-16 review read (in git history),
and it lacks the fixes below. Do not deploy it.

What `1addbe8` changed (review 2026-12-16): the rollback re-reads every chip and says
`BOARD STATE CHANGED` instead of "rolled back" when a leaked write left a chip changed; a
swap-time resume starts from the chips as they are then (refused when one moved); trace
steps stop with the toggle log lines; `C:\glideaa.log` is written with WriteFile on
handles opened at the open (no C runtime lock at DLL_PROCESS_DETACH) and carries a
flushed `step:` line before and after each chip's register writes (a hard freeze is
attributable without `FX_GLIDE_TRACE`); `grSstOrigin` after the open re-derives the
jitter row.

With no `FX_GLIDE_AA_FILTER` / `FX_GLIDE_AA_LOD_BIAS` / `FX_GLIDE_AA8_ROOKS` set, the
DLL behaves as `104fa84` (every new statement is behind `hwcAafOn`, which those three
switches alone set) and writes no file.

**Run it through `scripts/benchmarks/v56k_aa_round.py --aaf K=V`**, never by putting the
switches in a glide key: the round passes them in each cell's process environment (on
every row's knob tag), refuses a leftover `FX_GLIDE_AA_*` value in any key Glide or a
reboot reads, deletes them all in its disarm tail, refuses a scaler-writing filter round
that is not `--attended` (or `--filter-proven` after an attended one) and PULSE/THOLD
unless `--attended`, refuses `:allours` / Glide 2 cells the filter cannot reach, and
judges every cell by its own `C:\glideaa.log` (deleted before, downloaded after, kept as
`<cell>_glideaa.log`). Collect besides: `vcrctl_aaf.exe aafilter` output during play and
once after the game, and the user's verdict on the CRT.

## Rounds B and C on `.124` (2026-12-16 15:19-15:52, attended, cfg 7)

The plan's first run of each filter (`impl-quincunx.md`, "Hardware test plan"), with the
user at the box: `v56k_aa_round.py --cfg 7 --aaf FX_GLIDE_AA_FILTER=<filter> --attended`,
each round on its own `safe-reboot.py` boot, `Diag\SliAA` armed for that round only (read
back 1) and disarmed after it (`SliAA 0`, `SliAALive 0` read back). The round added
`FX_GLIDE_TRACE=2` to every cell, as it does for a filter not yet `--filter-proven`.

- **Builds:** `system32\glide3x.dll` `13812fea` (this directory's DLL); Quake III's own
  `retrogl.dll` `79ebc029` - the ICD 0.1.94 T&L-reuse build left there by the
  `perf_1216/tnlreuse/` experiment (`RETROGL_TNL_REUSE` unset in these cells), not the
  0.1.94 release (`versions.json` of each cell).
- **No preflight leftovers:** no `FX_GLIDE_AA_*` value in any key Glide or a reboot reads
  (`aaf_leftovers_before: []` in both `round.json`).

| cell | res | B `qx_sharp` fps | C `qx_smooth` fps |
|---|---|---|---|
| `q3_warm` | 1024x768x32 | 25.2 | 25.4 |
| `q3_800x32` | 800x600x32 | 46.5 | 46.7 |
| `q3_1024x32` | 1024x768x32 | 25.2 | 25.4 |
| `q3_1024x16` | 1024x768x16 | 57.3 | 57.5 |

- **Every cell's own `C:\glideaa.log` (kept as `<cell>_glideaa.log`)** reads the filter
  active: round B `ACTIVE Q4 sharper (4 chips, cfg 7, chip 1 filtered) (5 register
  writes)`, round C `ACTIVE Q4 smoother (4 chips, cfg 7, chips 1 and 3 filtered) (10
  register writes)`. No cell logged `BOARD STATE CHANGED`, and every close restored the
  stock scaler and read it back (`board_changed: false`, `close_proof: true` on every
  row). The trace of each cell is kept as `<cell>_glidetrace.log`.
- **No freeze.** Both rounds ran to their disarm, the agent answering throughout.
- **What this does not show - the filter's cost.** Round A, the control on the same
  build, has not run. The plan's reference, the published 4x row, is 32.9 fps at
  1024x768x32; these cells read 25.2 and 25.4. That row ran on a different ICD, and these
  cells also carry `FX_GLIDE_TRACE=2`, so the gap is not the filter's cost until round A
  runs on this setup. (It did on 2026-12-17: A 32.8, untraced B2 and C2 25.3 - next section.)
- **What this does not show - the picture.** The filter acts at scan-out, so no
  screenshot can show it (`impl-quincunx.md`, "Read-back paths"). The user watched the
  CRT; their verdict is not recorded here yet.
- **Next, per the plan:** with B clean, rounds A (control), D (LOD bias,
  `--filter-proven`), E (8-rooks) and F (the cfg 6 refusal) may run unattended - they
  ran on 2026-12-17, next section.

The box's `C:\glideaa.log` after these rounds is round C's last cell: read on 2026-12-17
it was still byte-identical to `C_qx_smooth_cfg7/q3_1024x16_glideaa.log` (md5
`80e9f6da92cc6dc9fbb1b43bdef82f9c`), last written 15:52 on 12-16 - nothing wrote it
afterwards (Glide 094 round 2's read-back, `../glide094/r2_post/state_*.json`).

## The unattended batch on `.124` (2026-12-17 04:03-05:00, cfg 7 / 8 / 6)

`run_qx_unattended.sh` (output `run_qx.out`, one `<round>.log` and `<round>/` each): the rounds
`impl-quincunx.md` allows without anyone at the box once round B ran clean, plus B and C again
`--filter-proven` (untraced, B2 and C2), so the cfg-7 rounds compare like for like.

- **Builds:** ICD 0.1.94 release `679f8c11` in every round (game-local `retrogl.dll`, staged by
  the bench from `V56K_CLEANROOM_ICD` - not the T&L-reuse build `79ebc029` of attended B and
  C); `system32\glide3x.dll` = this directory's `13812fea` for the batch, and the box's own Glide
  094 C `d2c099dc` put back at the end (`run_qx.out`: `13812fea... -> d2c099dc... (ok)`, read
  back, no game running).
- **Each round on its own `safe-reboot.py` boot**, `Diag\SliAA` armed for that round only (read
  back 1) and disarmed after it (`SliAA 0`, `SliAALive 0` read back); no `FX_GLIDE_AA_*` value
  left in any key Glide or a reboot reads before any round (`aaf_leftovers_before: []`).

Quake III 1.32c, `demo four` timedemo, `r_ext_compressed_textures 0` (`aaf_cells_q3.json`);
`q3_warm` (the warm-up cell) read the same as `q3_1024x32` in every round:

| round | switches | cfg | 1024x768x32 | 800x600x32 | 1024x768x16 | every cell's own `glideaa.log` |
|---|---|---|---|---|---|---|
| A control | none | 7 (4x) | **32.8** | 46.7 | 60.4 | none written (no switch set - as designed) |
| B2 | `qx_sharp` | 7 | 25.3 | 46.7 | 57.5 | `ACTIVE Q4 sharper (4 chips, cfg 7, chip 1 filtered) (5 register writes)` |
| C2 | `qx_smooth` | 7 | 25.3 | 46.7 | 57.5 | `ACTIVE Q4 smoother (... chips 1 and 3 filtered) (10 register writes)` |
| D | `qx_sharp` + `FX_GLIDE_AA_LOD_BIAS=auto` (-0.75) | 7 | 21.8 | 38.9 | 50.6 | `ACTIVE Q4 sharper`, the bias added inside every `grTexLodBiasValue` |
| E | `FX_GLIDE_AA8_ROOKS=1` | 8 (8x) | 12.9 | 24.1 | 29.0 | `ACTIVE 8-rooks 8x (4 chips, cfg 8, jitter only) - no scaler write` |
| F | `qx_sharp` | 6 (2x) | 61.7 | 92.7 | 103.7 | `REFUSED - 4 chips with 2 samples is banded SLI (cfg 6) ...; the stock merge stays` |

- **The controls agree with the published rows** (`docs/v56k-benchmark-plan.md`: Quake III
  1024x768x32 61.7 / 32.9 / 12.9 at 2x / 4x / 8x): A 32.8, F 61.7 (the refusal leaves stock
  2x), E 12.9.
- **The filter's cost, B2/C2 against A:** -23 % at 1024x768x32 (25.3 vs 32.8), -5 % at
  1024x768x16 (57.5 vs 60.4), **none** at 800x600x32 (46.7 vs 46.7). `qx_sharp` (one chip
  filtered) and `qx_smooth` (two) cost the same to the tenth. The trace was not the cost:
  attended, traced B and C read 25.2 and 25.4.
- **The cost does not follow scan-out bandwidth alone.** The kernel ring
  (`<round>/ring_cfg*.txt`) has every cell's mode: 1024x768 at 100.04 Hz (PLL 113.35 MHz),
  800x600 at 119.96 Hz (83.92 MHz) - after the game's first set at 85 Hz each time. A chip's
  scan-out reads 453 MB/s at 1024x768x32, 336 at 800x600x32 and 227 at 1024x768x16, yet
  the middle one pays nothing and the smallest pays 5 %. **The cause is unproven.** The test
  that separates it: the same B2/A pair at 1024x768x32 with the refresh pinned at 85 Hz
  (94.5 MHz, -17 % scan-out) - if the cost falls with the refresh, read bandwidth is part of it.
- **The LOD bias costs as much again:** D against B2, -14 % / -17 % / -12 %. `auto` resolves
  to -0.75 (three quarter steps) at this sample count - sharper textures, more texels fetched.
- **8-rooks costs nothing measurable** (12.9 = the stock 8x row): it moves sample positions
  (the jitter) and writes no scaler register.
- **The cfg 6 refusal holds on the hardware:** every F cell refused with the banded-SLI reason
  and ran at the stock 2x speed; the stock merge stayed.
- **Every scaler-writing cell (B2, C2, D) restored the stock scaler at its close and read it
  back** (`board_changed: false`, `close_proof: true`, 12 of 12); E and F wrote no scaler
  register, so their `close_proof: false` means "nothing to restore". No cell logged
  `BOARD STATE CHANGED`. No freeze: every round ran to its disarm.
- **What it does not show:** the picture. The filters act at scan-out, so no screenshot can
  show them, and the user's CRT verdict on attended B and C is still not recorded here.
