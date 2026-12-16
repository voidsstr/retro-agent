# impl-quincunx - Quincunx-class AA resolve filters in our h5 Glide

Implementation note for research [r08-quincunx-aa.md](r08-quincunx-aa.md), 2026-12-16.
Clean-room lane (our h5 Glide on our vcr-kmd kernel driver), NOT the vintage
retro-3dfx Glide. Nothing here has run on silicon yet: every claim below is
either a read of the source, a host test, or labelled as expected.

| what | where |
|---|---|
| fork branch | `voidsstr/retro3dfx-glide` **`retro3dfx-quincunx`**, from `104fa84` (the build `.124` runs, `0fa2da0a`) |
| pure decisions + the register sequence | `glide3x/h5/minihwc/h5aafilter.h` (pinned in this repo as `tests/native/h5aafilter_pin.h`) |
| hardware glue, switches, log, caps | `glide3x/h5/minihwc/hwcaaf.c` / `hwcaaf.h` |
| jitter row, aaClip, LOD, swap | `glide3x/h5/glide3/src/gaaf.c` |
| hooks (one marked line each) | `gpci.c` `_GlideInitEnvironment`, `gsst.c` open/close, `gglide.c` `grBufferSwap`, `gtex.c` `grTexLodBiasValue`, `minihwc.c` `hwcRestoreVideo`, `fxglide.h`, `Makefile.mingw` |
| live read-back during play | `vcrctl aafilter` (`vcr-kmd/tools/vcrctl.c`, decode `vcr-kmd/include/vcr_aafilter.h`) |
| tests | `tests/native/test_h5_aafilter.c`, `tests/native/test_vcr_kmd_aafilter.c`, `tests/python/test_h5_glide_aafilter.py` |

## What

The VSA-100's video merge only adds equal-weight copies of the same pixel. The only
cross-pixel filter on the chip is a chip's overlay scaler: run at 1:1 in bilinear
mode with a start phase of half a pixel, it outputs the mean of the 2x2 block of
that chip's own samples around each pixel. A chip whose sample sits on the pixel's
corner then contributes the mean of the 4 corners. Quincunx 1.1 (a GPL Glide patch
for the Voodoo5 5500 - [github.com/mikepedo/Quincunx-Anti-Aliasing-for-3dfx-Voodoo5-5500](https://github.com/mikepedo/Quincunx-Anti-Aliasing-for-3dfx-Voodoo5-5500)
@ `13d24aa`) proved this on a 5500. This port generalises it to the V5 6000's 4x mode,
per r08 section 7.3:

| `FX_GLIDE_AA_FILTER` | 4 chips, `SSTH3_SLI_AA_CONFIGURATION` 7 (4x, no SLI) | 2 chips, cfg 3 (2x, digital) |
|---|---|---|
| absent / `stock` / `0` | stock 4x RGSS (3dfx's rows) | stock 2x |
| `qx_sharp` | **Q4 sharper**: chips 0/2/3 point at (-1/4,0), (0,+1/4), (+1/4,-1/4); feeder **chip 1 filtered** on the corner (-1/2,-1/2) | Quincunx sharper: master centre, slave corner filtered (1/2 centre + 1/8 x 4 corners) |
| `qx_smooth` | **Q4 smoother**: chips 0/2 point at (-1/8,+1/8), (+1/8,-1/8); feeders **1 and 3 filtered** at (-5/8,-5/8), (-3/8,-3/8) | Quincunx smoother, recentred: both chips filtered at (-1/4,-1/4) and (-3/4,-3/4) |
| any other configuration | **refused, logged** (cfg 6 is banded SLI: a vertical filter would read another band's line at every band boundary; cfg 8 already fetches two buffers per chip; cfg 5 has no AA) | refused, logged |

Positions are screen space (y down) in pixels from the pixel's sample point. The jitter
strings Glide writes are `v = -s` (a vertex offset), with `v_y` negated for a lower-left
origin (MesaFX), encoded `(v*16 + 8) & 0x7f` - r08's register columns exactly, which
`test_h5_aafilter.c` asserts for both origins. Only feeder chips (1, 3) are ever
filtered on 4 chips: chips 0 and 2 drive the analog sum, and `vidOverlayDudx` means
"pixels before the hsync driver switches" on a chip in enhanced video.

The other two switches:

- **`FX_GLIDE_AA_LOD_BIAS`** = absent / `auto` / a number in [-2, 0]: added inside
  `grTexLodBiasValue` (so to every texture of every Glide and OpenGL game) while the open
  renders more than one sample. `auto` is r08 section 9's table: -0.5 for every stock
  mode, 2-chip Quincunx and 8x; Q4 sharper -0.75; Q4 smoother -1.0. It is applied in the
  tLOD shadow at the open too (`assertDefaultState` calls `grTexLodBiasValue` after the
  hook). It ADDS to the ICD's own `RETROGL_AA_LOD_BIAS` (0.1.93) and to `FX_GLIDE_LOD_BIAS`
  - set one of the two AA biases, not both (the log says so when both are set).
- **`FX_GLIDE_AA8_ROOKS=1`**: cfg 8's samples on r08 section 7.4's 8-rooks table (8
  distinct phases per axis instead of 6). Jitter only - no register beyond Glide's own
  `aaCtrl`. Refused (logged) at every other configuration.

**Kill switch:** `HKLM\SYSTEM\CurrentControlSet\Services\vcrmp\Diag`, `AaFilter`
(REG_DWORD) = `0` refuses every filter and table at the next open (no scaler write,
stock jitter). Absent or non-zero = allowed. Read at every open, as vcr-kmd reads
`SliAA` at every request.

## How it works

1. `_GlideInitEnvironment` reads the three switches with `hwcGetenv` (environment, then
   HKCU, then HKLM's glide key), like every Glide switch. All unset: `hwcAafOn` stays 0
   and every hook is skipped - the build is `104fa84` call for call (the python test
   deletes the marked lines and compares the files byte for byte).
2. `grSstWinOpenExt`, right after `hwcInitVideo` returns (the master's last video write
   is behind us - slaves snoop master writes) and BEFORE `aaCtrl` is programmed from the
   jitter row: `_grAafOpen` -> `hwcAafOpen`:
   - logs the switches and the open's shape; refuses (logged) on the kill switch,
     temporal AA (`FX_GLIDE_TAA_TOGGLE_KEY`), fewer chips driven than the board has, or a
     layout the tables do not cover;
   - checks every chip it will rely on: the master scans a full-screen, tiled, unscaled
     1x overlay (no 2x video mode, no chroma key, no half/interlace/stereo, screen = the
     Glide resolution), each filtered slave scans exactly the master's geometry (size,
     window, stride, pixel format, source width) - **a difference is refused, never
     "fixed"** (Quincunx 1.1 copied the geometry over; nothing here writes geometry);
   - saves every chip of the layout, writes each filtered chip's `vidOverlayDudx`/`Dvdy`
     (0xFFFFF), the start phases (`0x40000 + width/2`, `0x40000 + height/2` in 0.19) and
     `vidProcCfg` LAST (H+V scaling, filter mode 3, everything else as found);
   - reads every chip back: a filtered chip must read what was written, an UNfiltered
     one exactly what it held (a write that reached another chip is a failure); any
     mismatch restores every filtered chip and keeps the stock jitter;
   - on success the jitter row Glide picked for the open (row 11 / 5) is written over
     with the table (saved, put back at the close and before the next open - process
     memory), `FX_GLIDE_AA_CLIP` goes off for the open unless the user set it (Quincunx
     1.1: the clip leaves row 0 / column 0 undrawn), and the LOD bias is set.
3. `grBufferSwap`, once a frame: `GR_AA_MULTI_SAMPLE` disabled by the application (or
   by `FX_GLIDE_AA_TOGGLE_KEY`) takes the filter off exactly as the close does; enabled
   again puts it back (no pulse). At the swap, not inside `grEnable`/`grDisable`: the
   filter acts on the whole scanned frame, so an application that toggles around its
   HUD every frame costs one compare and the filter follows the state at the frame
   boundary. Log lines stop after 16 toggles per open (counted, reported at the close).
4. `hwcRestoreVideo` (every close, including `DLL_PROCESS_DETACH` and Glide's fatal-error
   paths via `grGlideShutdown`), after the idle check and BEFORE the SLI/AA disable
   escape: reads every filtered chip (the proof the filter ran the whole session: "still
   the resolve filter"), restores ONLY the fields it changed (the scaler bits of
   `vidProcCfg`, the phase bits of `vidOverlayDudxOffsetSrcWidth`, the steps, the Y
   phase) over the registers' current contents, and reads them back. A board that never
   went idle, or a close after a lost context (alt-tab), is not touched - logged.
5. **Why a missed restore is not left on screen** (a killed process, a lost context, a
   wedge): vcr-kmd's every SLI/AA enable re-copies `vidProcCfg`, `vidOverlayDudx`,
   `vidOverlayDudxOffsetSrcWidth` and `vidMaxRGBDelta` from the master into every slave
   and sets `vidPixelBufThold` (`copy_video`, `miniport/vcrmp_sli.c`), and its disable
   turns the slaves' video processors off (`sli_disable_video`). `vidOverlayDvdy` /
   `DvdyOffset` survive, and only matter with vertical scaling on, which that same copy
   of `vidProcCfg` turns off.

Departures from Quincunx 1.1, each deliberate: no geometry write (refuse instead); the
video-processor off/on pulse only with `FX_GLIDE_AA_FILTER_PULSE=1` (we change only the
scaler bits, steps and phases - registers Glide's own `hwcInitVideo` writes live on the
master with no pulse; the pulse restarts a feeder's timing in a running analog/digital
chain, which is the riskier change on a 6000); `vidPixelBufThold` left as the kernel
wrote it (0x10410) unless `FX_GLIDE_AA_FILTER_THOLD` asks (r08 12.2: an A/B); the
restore writes back only the changed fields; and grDisable/grEnable now take the filter
off and on (Quincunx 1.2's roadmap item 1).

Where r08 section 12 put it: in Glide (12.1, "the first stage of the scaler too"),
through `HWC_IO_*_SLAVE`'s pages (`slaveIOBase[chip - 1]` = the 4 KB register page
`HWCEXT_GET_SLAVE_REGS` maps, the one the "pig" loop in `hwcInitVideo` already reads
through on `.124`). The vcr-kmd route (12.2) would survive a crashed client, but point 5
above already covers that on our kernel, and it would need a kernel rebuild and a new
request field. It stays the later stage.

## Read-back paths (the filter acts at scan-out: no screenshot shows it)

1. **`C:\glideaa.log`** - written only when one of the three switches is set
   (`FX_GLIDE_AA_LOG=<path>` moves it, `0` turns it off; at most 4000 lines per process).
   Per open: the switches and `Diag\AaFilter` as read, the open's shape, every chip as
   found, every filtered chip's written words and read-back, every unfiltered chip's
   "unchanged", `ACTIVE <mode> (<n> register writes)`, the jitter row and each chip's
   `aaCtrl` word, the LOD bias; per toggle the suspend/resume; at the close each
   filtered chip read BEFORE the restore ("still the resolve filter" / "NOT what the
   open wrote") and after it ("ok (stock scaler)"). The first open of a process also
   prints the capability table. Every line is ALSO appended, prefixed `aaf: ` and
   without the timestamp, to `RETRO_GLIDE_MAPLOG` when that is set in the process
   environment - the file Glide's other opt-in lines go to, which the bench's all-ours
   titles set (`C:\RETRO_AGENT\cr\maplog.txt`) and whose tail `v56k_bench.py` keeps
   beside a failed cell. With no AA switch set nothing is added to it.
2. **`vcrctl aafilter`** - while the game runs: maps every chip's register page the way
   Glide does (GETLINEARADDR + GET_SLAVE_REGS, reads only, unmapped at exit) and prints
   per chip `"state"` (`RESOLVE (bilinear, 1:1, half phase)` / `stock` / the point
   diagnostic / a moved phase / other scaling), the filter mode, steps, phases, screen
   size, 2x bit, `cfgVideoCtrl0`, and `"resolve_chips"` (Q4 sharper: `2`, Q4 smoother:
   `a`). Built from this branch's `vcr-kmd/tools/vcrctl.c`; deploy it under its own name
   (e.g. `C:\vcr\vcrctl_aaf.exe`) so the round tooling's `C:\vcr\vcrctl.exe` is untouched.
3. **`FX_GLIDE_TRACE=2`** (existing) - Glide's own flushed trace logs each chip's
   `aaCtrl` word at the open (`aaCtrl: fifo write (reg=chip)`); the new
   `aafilter: open` step records the switches as parsed (`reg` = filter<<8 |
   rooks<<4 | kill, `val` = LOD mode<<8 | LOD quarters&0xff), and
   `aafilter: scaler writes/written/restore/restored` bracket every chip's
   register writes, so a freeze inside them is attributable.

## Cost

- **CPU:** none per frame. At each open: ~40 MMIO reads and 5 writes per filtered chip
  (Q4 sharper: 5 writes; smoother: 10), a registry read (`Diag\AaFilter`) and a few
  log lines. At each swap: one compare (plus ~6 MMIO writes on a toggle).
- **Card:** no fill beyond the base AA mode (the filter is at scan-out). Each filtered
  chip reads a second scanline: r08 estimates **-2 to -4 % vs stock 4x at 32 bpp, ~0 at
  16 bpp** for the 6000 (each chip has its own memory; the losses do not add). Measured on
  a 5500 (Quake III 1024x768x32): sharper -3.5 %, smoother -10 % vs stock 2x; 16 bpp 0 %.
  The LOD bias costs texture bandwidth (5500: -9 % at -1, -20 % at -2; our 6000 at -0.5
  without AA: Quake III -3.6 %, RtCW -17.5 %).
- **Memory:** none.

## Switches

| variable | values | default | read |
|---|---|---|---|
| `FX_GLIDE_AA_FILTER` | `qx_sharp`, `qx_smooth`; `stock`/`0`/`off` = stock | absent = stock box merge | init, `hwcGetenv` |
| `FX_GLIDE_AA_LOD_BIAS` | `auto`, a number in [-2, 0] (quarter steps, nearest); `0`/`off` = none | absent = none | init, `hwcGetenv` |
| `FX_GLIDE_AA8_ROOKS` | `1` / `0` | `0` | init, `hwcGetenv` |
| `Diag\AaFilter` (HKLM `...\Services\vcrmp\Diag`, DWORD) | `0` = kill switch | absent = allowed | every open |
| `FX_GLIDE_AA_LOG` | a path; `0`/`off` = no file | `C:\glideaa.log` (only when a switch above is set) | init |
| `FX_GLIDE_AA_FILTER_MODE` (diagnostic) | `bilinear`, `point` (the jitter alone: isolates the second-line cost) | `bilinear` | open |
| `FX_GLIDE_AA_FILTER_PULSE` (diagnostic) | `1` = Quincunx 1.1's video-processor off/on pulse | `0` | open |
| `FX_GLIDE_AA_FILTER_THOLD` (diagnostic) | `master`, `0`-`63` | absent = the kernel's value | open |
| `FX_GLIDE_AA_FILTER_PHASE_X` / `_Y` (diagnostic) | a 0.19 value, decimal or `0x` | `0x40000 + width/2` / `+ height/2` | open |
| `FX_GLIDE_AA4_OFFSET_{X,Y}<chip>`, `AA2_...`, `AA8_...` (existing) | Glide jitter strings | the table | init (Glide's own) - an explicit value wins over the table for that chip, unflipped |

Capability markers (for the 3dfx Control Panel; one NUL-separated blob in `hwcaaf.c`,
`RETRO3DFX_CAPS 1` format, the Glide twin of the ICD's `fxcaps.h`):
`RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=stock|qx_sharp|qx_smooth`,
`RETRO3DFX_DEFAULT:FX_GLIDE_AA_FILTER=stock`,
`RETRO3DFX_CAP:FX_GLIDE_AA_LOD_BIAS=0|auto|-0.25|-0.5|-0.75|-1.0|-1.5|-2.0|*`,
`RETRO3DFX_DEFAULT:FX_GLIDE_AA_LOD_BIAS=0`, `RETRO3DFX_CAP:FX_GLIDE_AA8_ROOKS=0|1`,
`RETRO3DFX_DEFAULT:FX_GLIDE_AA8_ROOKS=0`. The panel's `ctl_caps_collect` scans only the
`RETROGL_` prefixes today; it needs the `RETRO3DFX_` ones added for the Glide DLL.

## Hardware test plan (.124, V5 6000, vcr-kmd) - for the lead

Under the AA rules: one AA configuration per clean `scripts/fleet/safe-reboot.py` boot,
`Diag\SliAA` armed for that round only, through `scripts/benchmarks/v56k_aa_round.py`
(its preflight and its always-disarm tail). Unattended is fine (user, 2026-12-15).

**Deploy (once):** keep `system32\glide3x.dll` (`0fa2da0a`) as the rollback copy; put
`vcr-kmd/evidence/perf_1216/quincunx/glide3x_h5_aaf_52d6aed_3b713ebe.dll` (fork
`retro3dfx-quincunx` `52d6aed`, C triangle setup, md5 `3b713ebe1b879bc883c5399805d692e1`)
in `system32\glide3x.dll`, and `vcrctl_aaf_60094656.exe` (md5
`600946569b04aeffc497dfcc219d1269`) at `C:\vcr\vcrctl_aaf.exe`. The ICD is unchanged.
With no `FX_GLIDE_AA_*` set the DLL is `104fa84`'s behaviour; check that first:

| round | settings (both glide keys, REG_SZ, like `SSTH3_SLI_AA_CONFIGURATION`) | what proves it |
|---|---|---|
| A control | cfg 7, no `FX_GLIDE_AA_*` | no `C:\glideaa.log` is created; Quake III 1024x768x32 within noise of the published 4x row (32.9 fps); `vcrctl_aaf aafilter` during play: every chip `stock` |
| B Q4 sharper | cfg 7, `FX_GLIDE_AA_FILTER=qx_sharp` | log: `open: ACTIVE Q4 sharper`, `chip1 feeder -> chip 0 BILINEAR wrote ... -> ok`, chips 0/2/3 `unchanged`, `jitter: row 11 now carries ...`; during play `vcrctl_aaf aafilter` -> chip 1 `RESOLVE (bilinear, 1:1, half phase)`, `"resolve_chips":"2"`; at the close `still the resolve filter` then `ok (stock scaler)`; fps -2..-4 % vs A at 32 bpp |
| C Q4 smoother | cfg 7, `FX_GLIDE_AA_FILTER=qx_smooth` | as B with chips 1 and 3, `"resolve_chips":"a"`; fps a little lower than B |
| D LOD | cfg 7, `qx_sharp` + `FX_GLIDE_AA_LOD_BIAS=auto` | log `FX_GLIDE_AA_LOD_BIAS=auto -> -0.75 (-3 quarter steps)`; textures visibly crisper than B; fps vs B |
| E 8-rooks | cfg 8, `FX_GLIDE_AA8_ROOKS=1` | log `ACTIVE 8-rooks 8x ... no scaler write`; `vcrctl_aaf aafilter`: every chip `stock`; fps = stock 8x |
| F refusal | cfg 6, `FX_GLIDE_AA_FILTER=qx_sharp` | log `REFUSED - 4 chips with 2 samples is banded SLI (cfg 6)`; nothing written; the game runs as stock 2x |

Cells: Quake III (our ICD) 1024x768x32, 800x600x32 and 1024x768x16 (the 16-bit cell
shows the dither-filter interaction, r08 risk 5); then DOOM 3 at 640x480 / 800x600 with
cfg 7 + `qx_sharp` (+ `r_skipCopyTexture 1`, r08 section 10). After each game: the
desktop must be intact and `vcrctl_aaf aafilter` must show no chip still `RESOLVE`.

**Ask the user to look** (rounds A/B/C on the CRT, same scene): edges should look
smoother than A (B), smoother still with softer textures (C); look for a 1-pixel ghost or
double edge (feeder latency against chip 0's merge - r08 risk 2), a faint bottom line (the
filter reads one line past the screen - expected, Quincunx 1.1), sparkle or break-up (the
slave pixel FIFO starving - try `FX_GLIDE_AA_FILTER_THOLD=master` next), flicker.

**If B shows the registers right but no visible change:** one boot with
`FX_GLIDE_AA_FILTER_PULSE=1` (Quincunx 1.1's exact sequence: the feeder's video processor
pulsed). **If the image is wrong:** `FX_GLIDE_AA_FILTER_MODE=point` keeps the Q4 jitter
and drops the averaging (separates "the samples" from "the filter").

**After each round, take the switches out again.** `v56k_aa_round.py`'s disarm tail resets
only `SliAA` and the cfg; an `FX_GLIDE_AA_*` value left in a glide key applies again at
the next AA open, and any value at all - `0` included - turns the hooks and
`C:\glideaa.log` on (only an absent or empty value is "off"). Delete each VALUE with
`EXEC reg delete "HKLM\<glide key>" /v FX_GLIDE_AA_FILTER /f` (and `FX_GLIDE_AA_LOD_BIAS`,
`FX_GLIDE_AA8_ROOKS`), in both glide keys, then read them back absent. Never `REGDELETE`: it
deletes the whole KEY, `SSTH3_SLI_AA_CONFIGURATION` with it. Glide reads the process
environment first, then HKCU, then HKLM (`hwcGetenv`), so a stray HKCU copy also counts.

**Kill / rollback:** `REGWRITE HKLM SYSTEM\CurrentControlSet\Services\vcrmp\Diag AaFilter
REG_DWORD 0` (read it back) refuses every filter at the next open; deleting
`FX_GLIDE_AA_FILTER` does the same; `0fa2da0a` back in system32 removes the code. A
freeze in an AA round is disarmed by vcr-kmd's boot guard (`SliAALive` -> `SliAA` = 0 and
cfg back to plain SLI), which also leaves the filter with nothing to apply to.

## Risks

1. **Feeder latency in the 6000's merge** (r08 risk 2): a filtered feeder may deliver its
   pixels a little later; untested whether chip 0's AA FIFO absorbs it (Quincunx 1.1's
   slave did on the 5500). Symptom: a ghost/offset image. No register here changes
   `cfgSliAAMisc` (the kernel's "feeder lead").
2. **The pulse-free write** may not take effect on a slave (the spec says `vidProcCfg` is
   "written by the host upon reset only"; Glide writes it live on the master anyway).
   Symptom: read-back right, nothing visible. Remedy: `FX_GLIDE_AA_FILTER_PULSE=1`.
3. **The slave pixel-buffer threshold** (0x10410) may starve the second-line fetch at
   high resolution / 32 bpp (Quincunx 1.1 ran 16 slower, 56 corrupted). Remedy:
   `FX_GLIDE_AA_FILTER_THOLD=master` (or 48).
4. **Jitter centring on the 6000** (r08 Open Q1) was measured on a 5500 only; an explicit
   `FX_GLIDE_AA4_OFFSET_*` per chip overrides the table for calibration.
5. **16 bpp**: the filtered feeder loses its 2x2/4x1 dither filter (the bilinear filter
   averages most of a dither away; untested).
6. **Edge artifacts** (Quincunx 1.1): a faint bottom line, and the top/left edges take a
   quarter of the background - geometry, not a bug.
7. **T-buffer applications** (`grTBufferWriteMaskExt`) use Glide's old jitter rows; with
   the filter on, their per-sample writes are filtered too. Our ICD never calls it.
8. **Two boards in one process** share the jitter row and the LOD bias (one global each);
   the scaler state is per board. Not a configuration this fleet has.
9. **A missed restore on a NON-vcr-kmd kernel** relies on that kernel's next SLI/AA enable
   re-copying the slave video registers (3dfx's own sequence does, Quincunx 1.1 ran on the
   stock driver); untested.
10. **The panel** cannot see the Glide markers until its scanner learns `RETRO3DFX_`.
11. **A stale `aaCtrl` and the HSR branch** (`retro3dfx-hsr`, not merged): a filter
    client killed without its close leaves its `aaCtrl` behind like any AA client. The
    tables' largest hardware offsets - Q4 smoother chip 1 `0x12` (+18/16 px), 2-chip
    smoother chip 1 `0x14` (+20/16 px), upper-left origin - are beyond the 14/16 px
    the HSR culler's `GHSR_JIT` (1.0 px) was sized against. HSR is off under AA, and its
    own rule already asks for a clean `aaCtrl` before an A/B (vcr-kmd
    `Diag\SliOffAaCtrl`=1 or a reboot); if both branches are ever merged, keep it.

## Tests (host, all green)

- `tests/native/test_h5_aafilter.c` (27 tests): r08 7.1/7.3 register values for both
  origins against the stock rows (old vs new), the kernels' centring and 1-D taps, only
  feeders filtered and every uncovered layout refused, 8-rooks, Quincunx 1.1's DDA words
  simulated to stay on the half pixel, read-back/restore rules, chip checks, LOD table,
  `aaCtrl` words (and the stock row-11 words traced on `.124`), the calibration names;
  and the sequence over a mock 4-chip board: exactly five registers of chip 1 for Q4
  sharper, `vidProcCfg` last, never a geometry write, never a DAC chip, master before
  slave on 2 chips, the pulse/threshold only when asked, refusals write nothing, a write
  that reaches another chip and a register that does not latch are caught and rolled
  back, the close proves then restores only its fields, grDisable/grEnable at the swap,
  a per-frame toggler cannot flood the log, a failed resume gives up, a suspend whose
  restore did not read back is retried by the close. 35 header mutants tried, all caught.
- `tests/native/test_vcr_kmd_aafilter.c`: `vcrctl aafilter`'s decode reads every word
  the Glide header writes as RESOLVE, at every resolution.
- `tests/python/test_h5_glide_aafilter.py` (35 tests): the pin, off = `104fa84` call for
  call, every hook's place and order, the switch reads, the kill switch, the accessor's
  register map, the caps blob (each value run through its parser), nothing newly
  imported (and every C-library/Win32 call the glue makes is on `0fa2da0a`'s import
  list), the log mirrored to `RETRO_GLIDE_MAPLOG`, the trace anchors, this note.
- The C-variant DLL: same imports and exports as `0fa2da0a`, 0 SSE2 (`tools/pe_compare.py`).
