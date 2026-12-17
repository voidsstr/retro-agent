# Quincunx-class AA resolve filters - the build to test (2026-12-16)

Clean-room lane. Design, switches, read-back paths, risks and the round-by-round
hardware test plan: [`docs/research/doom3-v5/impl-quincunx.md`](../../../../docs/research/doom3-v5/impl-quincunx.md).
**Rounds B and C (the first run of each filter) ran on `.124` on 2026-12-16, attended,
with the filter active in every cell and no freeze - section "Rounds B and C" below.
Rounds A, D, E and F have not run.**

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
  runs on this setup.
- **What this does not show - the picture.** The filter acts at scan-out, so no
  screenshot can show it (`impl-quincunx.md`, "Read-back paths"). The user watched the
  CRT; their verdict is not recorded here yet.
- **Next, per the plan:** with B clean, rounds A (control), D (LOD bias,
  `--filter-proven`), E (8-rooks) and F (the cfg 6 refusal) may run unattended.

The box's `C:\glideaa.log` after these rounds is round C's last cell: read on 2026-12-17
it was still byte-identical to `C_qx_smooth_cfg7/q3_1024x16_glideaa.log` (md5
`80e9f6da92cc6dc9fbb1b43bdef82f9c`), last written 15:52 on 12-16 - nothing wrote it
afterwards (Glide 094 round 2's read-back, `../glide094/r2_post/state_*.json`).
