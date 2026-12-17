# impl-quincunx - Quincunx-class AA resolve filters in our h5 Glide

Implementation note for research [r08-quincunx-aa.md](r08-quincunx-aa.md), 2026-12-16.
Clean-room lane (our h5 Glide on our vcr-kmd kernel driver), NOT the vintage
retro-3dfx Glide. Nothing here has run on silicon yet: every claim below is
either a read of the source, a host test, or labelled as expected.

| what | where |
|---|---|
| fork branch | `voidsstr/retro3dfx-glide` **`retro3dfx-quincunx`** at `1addbe8` (review fixes of 2026-12-16 over `52d6aed`), from `104fa84` (the build `.124` runs, `0fa2da0a`); vendored for the tests as `voodoo-cleanroom/patches/h5-glide-aaf/h5-glide-aaf.patch` |
| pure decisions + the register sequence | `glide3x/h5/minihwc/h5aafilter.h` (pinned in this repo as `tests/native/h5aafilter_pin.h`) |
| hardware glue, switches, log, caps | `glide3x/h5/minihwc/hwcaaf.c` / `hwcaaf.h` |
| jitter row, aaClip, LOD, swap | `glide3x/h5/glide3/src/gaaf.c` |
| hooks (one marked line each) | `gpci.c` `_GlideInitEnvironment`, `gsst.c` open/close, `gglide.c` `grBufferSwap`, `gtex.c` `grTexLodBiasValue`, `distate.c` `grSstOrigin`, `minihwc.c` `hwcRestoreVideo`, `fxglide.h`, `Makefile.mingw` |
| live read-back during play | `vcrctl aafilter` (`vcr-kmd/tools/vcrctl.c`, decode `vcr-kmd/include/vcr_aafilter.h`) |
| tests | `tests/native/test_h5_aafilter.c`, `tests/native/test_vcr_kmd_aafilter.c`, `tests/python/test_h5_glide_aafilter.py`, `tests/python/test_v56k_aa_round.py` (the `--aaf` round) |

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
     mismatch restores every filtered chip, keeps the stock jitter and reads EVERY chip
     again: "rolled back" is said only when every chip reads what it held - an unfiltered
     chip a leaked write left changed (the rollback's own writes can leak too) is a
     `!!! BOARD STATE CHANGED` banner that names the chip and register and tells the
     operator to set `Diag\AaFilter=0` and reboot; nothing more is written then (the
     register map is evidently not what the code assumes);
   - on success the jitter row Glide picked for the open (row 11 / 5) is written over
     with the table (saved, put back at the close and before the next open - process
     memory), `FX_GLIDE_AA_CLIP` goes off for the open unless the user set it (Quincunx
     1.1: the clip leaves row 0 / column 0 undrawn), and the LOD bias is set.
3. `grBufferSwap`, once a frame: `GR_AA_MULTI_SAMPLE` disabled by the application (or
   by `FX_GLIDE_AA_TOGGLE_KEY`) takes the filter off exactly as the close does; enabled
   again puts it back (no pulse). At the swap, not inside `grEnable`/`grDisable`: the
   filter acts on the whole scanned frame, so an application that toggles around its
   HUD every frame costs one compare and the filter follows the state at the frame
   boundary. Log lines AND the flushed step lines (a `FlushFileBuffers` each) stop after
   16 toggles per open (counted, reported at the close). A resume starts from the chips
   as they are THEN: every chip of the layout is read and checked again as the open
   checks it, and the filtered chips' words are computed from that read - never the
   open's whole `vidProcCfg`/`vidOverlayDudxOffsetSrcWidth` written back over a state
   that moved; a chip that changed (a processor off, a format or geometry the master no
   longer shares), or a suspend whose own restore did not read back, refuses the resume
   (logged) and the filter stays off for the rest of the open.
3a. `grSstOrigin` after the open (`distate.c`, after its `STOREARG`): the table's y
   offsets were negated for the open's origin, so the other origin would mirror every
   sample - the filtered chip's corner sample to the corner below. The row is made again
   for the new origin (an explicit `FX_GLIDE_AA*_OFFSET_*` still wins) and `aaCtrl`
   programmed from it at once when the chips use the row (AA enabled, no texture
   buffer). Our ICD opens lower-left and never calls `grSstOrigin`; a native Glide title
   may.
4. `hwcRestoreVideo` (every close, including `DLL_PROCESS_DETACH` and Glide's fatal-error
   paths via `grGlideShutdown`; every exit of the open after the hook that the h5 build
   compiles also goes through it - `test_h5_glide_aafilter.py` checks that on the
   preprocessed source), after the idle check and BEFORE the SLI/AA disable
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
   Opened at the open and written with `WriteFile` (resolved through `GetProcAddress`,
   like `SetFilePointer` and msvcrt's `_vsnprintf`: the imports are unchanged) - never C
   runtime stdio, because the close's lines are also written at `DLL_PROCESS_DETACH`,
   under the loader lock after `ExitProcess` killed every other thread, where an `fopen`
   can wait forever on a lock a killed thread held. Before and after each chip's
   register writes a `step:` line is pushed to the disk (`FlushFileBuffers`), so after a
   hard freeze the log's last line names the chip being written, with or without
   `FX_GLIDE_TRACE`.
   Per open: the switches and `Diag\AaFilter` as read, the open's shape, every chip as
   found, every filtered chip's written words and read-back, every unfiltered chip's
   "unchanged", `ACTIVE <mode> (<n> register writes)`, the jitter row and each chip's
   `aaCtrl` word, the LOD bias; per toggle the suspend/resume; at the close each
   filtered chip read BEFORE the restore ("still the resolve filter" / "NOT what the
   open wrote") and after it ("ok (stock scaler)"). The first open of a process also
   prints the capability table. Every line is ALSO appended, prefixed `aaf: ` and
   without the timestamp, to `RETRO_GLIDE_MAPLOG` when that is set in the process
   environment (read once, at Glide's init) - the file Glide's other opt-in lines go to, which the bench's all-ours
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
  (Q4 sharper: 5 writes; smoother: 10), a registry read (`Diag\AaFilter`), a few log
  lines and two flushed step lines per filtered chip (a `FlushFileBuffers` each, ~15-30
  ms on `.124`'s disk: ~50 ms at the open and at the close of Q4 sharper). At each swap:
  one compare (plus ~40 MMIO reads and ~6 writes on a toggle; the first 16 toggles of an
  open also flush their step lines).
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
| `Diag\AaFilter` (HKLM `...\Services\vcrmp\Diag`, DWORD) | `0` = kill switch; a value that is set but is not a 4-byte REG_DWORD (a REG_SZ `"0"` from `reg add` without `/t`), or a read that fails, kills too and the open line says `UNREADABLE (...)` (094g final review, fork `af8d5ce`; before, it read as absent) | absent = allowed | every open |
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
(its preflight and its always-disarm tail).

**NOT unattended at first (review 2026-12-16).** The user's authorisation for
unsupervised AA rounds (2026-12-15) predates this filter and covers the restart process
the round tool follows; the review asks that the first FILTER rounds be attended anyway,
and the round tool enforces it (overriding it is an explicit `--filter-proven`, meant
for after an attended round). A resolve filter writes feeder chips 1/3's overlay scalers in the live analog+digital 4-chip merge:
H+V bilinear scaling and a second-line fetch (with the desktop overlay on, three fetch
streams at 32 bpp) - a video state never run on a V5 6000 (Quincunx 1.1 proved it on a
5500 slave only). This board has hard-frozen the whole PC, NIC dead until a power cycle,
from ONE slave video-timing field (retro-3dfx `FINDINGS.md`: `cfgSliAaMisc`
`vga_vsync_offset` 31 px). So:

- **rounds B and C (the first of each filter) run with someone at the box** -
  `v56k_aa_round.py --attended` - and with `FX_GLIDE_TRACE=2` from the start (the round
  adds `FX_GLIDE_TRACE=2` and `FX_GLIDE_TRACE_FILE=C:\glideaa_trace.log` to every cell of
  a scaler-writing round not yet `--filter-proven`, and downloads it after each cell);
  the tool refuses a scaler-writing `--aaf` round that is neither `--attended` nor
  `--filter-proven`. After an attended round of a filter ran clean, later rounds of it
  may run `--filter-proven` (unattended, untraced);
- **`FX_GLIDE_AA_FILTER_PULSE` and `FX_GLIDE_AA_FILTER_THOLD` run ONLY `--attended`,
  never in a sweep**: the pulse restarts a LIVE feeder's video processor mid-session (the
  vendor sequence, vcr-kmd `copy_video`, pulses a slave only inside the SLI/AA enable),
  THOLD changes its pixel FIFO; `--filter-proven` does not lift that;
- rounds A (control), D (LOD bias - no scaler beyond B's), E (8-rooks: jitter only, the
  same `aaCtrl` register class as stock 8x) and F (a refusal: nothing written) may run
  unattended once B has run clean.

**Deploy (once):** keep `system32\glide3x.dll` (`0fa2da0a`) as the rollback copy; put
`vcr-kmd/evidence/perf_1216/quincunx/glide3x_h5_aaf_1addbe8_13812fea.dll` (fork
`retro3dfx-quincunx` `1addbe8`, C triangle setup, md5 `13812fea978ac6f80ffb726332a9a78d`;
same 105 imports / 393 exports as `0fa2da0a`, 0 SSE2) in `system32\glide3x.dll`, and
`vcrctl_aaf_60094656.exe` (md5 `600946569b04aeffc497dfcc219d1269`) at
`C:\vcr\vcrctl_aaf.exe`. The ICD is unchanged. With no `FX_GLIDE_AA_*` set the DLL is
`104fa84`'s behaviour; check that first.

**The switches go through the round tool, never the registry:**
`v56k_aa_round.py --cfg 7 --aaf FX_GLIDE_AA_FILTER=qx_sharp --attended --outdir ...` puts
each `--aaf K=V` into every cell's process environment (`--env`; Glide's `hwcGetenv`
reads the environment FIRST), so the switches end with the game and every row's knob tag
names them. A `FX_GLIDE_AA_*` VALUE found in the glide keys (HKLM and HKCU
`...\3dfxvs\Device0\glide`, the class key), `HKCU\Software\3Dfx Interactive\Voodoo5\glide`
or the environment keys is a leftover that would silently apply to every later AA open
and reach no row: the preflight REFUSES it (`--remove-aaf-leftovers` deletes it and reads
it back absent), and the disarm tail ALWAYS deletes every one (`reg delete ... /v`, a
value, never the key - deleting the key takes `SSTH3_SLI_AA_CONFIGURATION` with it) and
reads them back.

**Lanes:** only the `:retrogl` lanes (system32 Glide) and other titles that load our
glide3x. An `:allours` title stages `V56K_CLEANROOM_GLIDE` (default
`voodoo-cleanroom/out/glide3x_h5.dll`, NOT the AAF build) beside the game, which shadows
system32: the round refuses it unless `V56K_CLEANROOM_GLIDE` is an AAF build (it checks
the bytes for the `RETRO3DFX_CAP:FX_GLIDE_AA_FILTER=` marker). A Glide 2 lane
(`ut99:glide` - glide2x.dll) never reaches the filter: refused. With `--aaf` and no
`--cells-file`, the round runs `AAF_CELLS` (Quake III on our ICD: a warm-up, 800x600x32,
1024x768x32, 1024x768x16).

**Each cell is judged by `C:\glideaa.log`**: the round deletes it before the cell and
DOWNLOADs it after (kept as `<cell>_glideaa.log`, the verdict on the row as `aaf`). No
log = the AAF Glide never ran there: the round STOPS. A `BOARD STATE CHANGED` line: the
round STOPS. A filter asked for and neither `open: ACTIVE` nor an `open: ... REFUSED -`
line: the cell fails. A scaler-writing round in which no cell went ACTIVE fails as a
whole (exit 8). A 1600x1200 cell is expected to REFUSE (2x video mode) - said on the row.

**Since the 094g final review (2026-12-16)** - this tool, now in `worktree-glide094` - the
round also STOPS (exit 8) on any register failure the Glide logs without the banner
(`AAF_FAIL_RE`): a chip that did not read back what was written (`-> MISMATCH`), an open
that rolled back clean (`read-back MISMATCH`, `<layout> NOT active - rolled back`), a chip a
write was not for that changed, a close that found something else than the open wrote
(`NOT what the open wrote`), a restore the chip did not take or that was skipped (`the
filtered chips were NOT restored`), a failed resume - the next cell is a new process that
repeats the same writes. A cell whose game closed Glide must prove EVERY filtered chip on
the close's own lines (still the filter, then restored and read back: before, chip 1's
`ok (stock scaler)` covered a qx_smooth chip 3 that failed). Any AAF cell that failed its
verdict fails the round (exit 8) even when another went ACTIVE. And an `--aaf` round takes
no screenshots unless `--aaf-shots` (each is a filter-on Glide open no cell judges, and the
filter acts at scan-out, so no shot shows it); with it, every capture is its own launch,
judged like a cell.

| round | `v56k_aa_round.py` | what proves it |
|---|---|---|
| A control | `--cfg 7` (no `--aaf`) | no `C:\glideaa.log` is created; Quake III 1024x768x32 within noise of the published 4x row (32.9 fps); `vcrctl_aaf aafilter` during play: every chip `stock` |
| B Q4 sharper | `--cfg 7 --aaf FX_GLIDE_AA_FILTER=qx_sharp --attended` | per cell: `open: ACTIVE Q4 sharper`, `chip1 feeder -> chip 0 BILINEAR wrote ... -> ok`, chips 0/2/3 `unchanged`, `jitter: row 11 now carries ...`, the `step:` lines; at the close `still the resolve filter` then `ok (stock scaler)`; during play `vcrctl_aaf aafilter` -> chip 1 `RESOLVE (bilinear, 1:1, half phase)`, `"resolve_chips":"2"`; fps -2..-4 % vs A at 32 bpp |
| C Q4 smoother | `--cfg 7 --aaf FX_GLIDE_AA_FILTER=qx_smooth --attended` | as B with chips 1 and 3, `"resolve_chips":"a"`; fps a little lower than B |
| D LOD | `--cfg 7 --aaf FX_GLIDE_AA_FILTER=qx_sharp --aaf FX_GLIDE_AA_LOD_BIAS=auto --filter-proven` (after B) | log `FX_GLIDE_AA_LOD_BIAS=auto -> -0.75 (-3 quarter steps)`; textures visibly crisper than B; fps vs B |
| E 8-rooks | `--cfg 8 --aaf FX_GLIDE_AA8_ROOKS=1` | log `ACTIVE 8-rooks 8x ... no scaler write`; `vcrctl_aaf aafilter`: every chip `stock`; fps = stock 8x |
| F refusal | `--cfg 6 --aaf FX_GLIDE_AA_FILTER=qx_sharp` | log `REFUSED - 4 chips with 2 samples is banded SLI (cfg 6)`; nothing written; the game runs as stock 2x |

Cells: Quake III (our ICD) 1024x768x32, 800x600x32 and 1024x768x16 (the 16-bit cell
shows the dither-filter interaction, r08 risk 5); then DOOM 3 (`doom3v5:retrogl`, a
`--cells-file`) at 640x480 / 800x600 with cfg 7 + `qx_sharp` (+ `r_skipCopyTexture 1`,
r08 section 10). After each game: the desktop must be intact and `vcrctl_aaf aafilter`
must show no chip still `RESOLVE`.

**Ask the user to look** (rounds A/B/C on the CRT, same scene): edges should look
smoother than A (B), smoother still with softer textures (C); look for a 1-pixel ghost or
double edge (feeder latency against chip 0's merge - r08 risk 2), a faint bottom line (the
filter reads one line past the screen - expected, Quincunx 1.1), sparkle or break-up (the
slave pixel FIFO starving - try `FX_GLIDE_AA_FILTER_THOLD=master` next, ATTENDED), flicker.

**If B shows the registers right but no visible change:** one ATTENDED boot with
`--aaf FX_GLIDE_AA_FILTER_PULSE=1` (Quincunx 1.1's exact sequence: the feeder's video
processor pulsed). **If the image is wrong:** `--aaf FX_GLIDE_AA_FILTER_MODE=point` keeps
the Q4 jitter and drops the averaging (separates "the samples" from "the filter").

**If the box freezes:** the round stops (the agent stops answering). After the power
cycle, DOWNLOAD `C:\glideaa.log` (and `C:\glideaa_trace.log`): their last flushed line
names the register write the board died in. vcr-kmd's boot guard (`SliAALive` ->
`SliAA` = 0, cfg back to plain SLI) disarms AA by itself, which also leaves the filter
nothing to apply to.

**Kill / rollback:** `REGWRITE HKLM SYSTEM\CurrentControlSet\Services\vcrmp\Diag AaFilter
REG_DWORD 0` (read it back) refuses every filter at the next open; `0fa2da0a` back in
system32 removes the code.

## Risks

0. **A hard freeze - the PC dead, NIC down, until someone power-cycles it** (review
   2026-12-16). The filter puts feeders 1/3 of the live 4-chip analog+digital merge into
   a video-pipeline state never run on a V5 6000: H+V bilinear scaling and a second-line
   fetch (three fetch streams at 32 bpp with the desktop overlay on, which the spec puts
   above the 1x mode's bandwidth). This board has frozen the whole PC from ONE slave
   video-timing field before (retro-3dfx `FINDINGS.md`: `cfgSliAaMisc` `vga_vsync_offset`
   31 px). No code defect is known that would hang it; the risk is the hardware's. Hence
   the ATTENDED first rounds, `FX_GLIDE_TRACE=2` from the start, the flushed `step:`
   lines in `C:\glideaa.log`, and PULSE/THOLD only with someone at the box.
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

- `tests/native/test_h5_aafilter.c` (30 tests): r08 7.1/7.3 register values for both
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
  restore did not read back is retried by the close; and the 2026-12-16 review fixes: a
  one-way leak that leaves the DAC chip changed is a BOARD STATE CHANGED banner (never
  "rolled back"), a resume writes the format and width the chips have NOW and refuses a
  chip that changed, 200 toggles make 32 trace steps (each would be a
  `FlushFileBuffers`), not 400 - all three fail on `52d6aed`'s header.
- `tests/native/test_vcr_kmd_aafilter.c`: `vcrctl aafilter`'s decode reads every word
  the Glide header writes as RESOLVE, at every resolution.
- `tests/python/test_h5_glide_aafilter.py` (42 tests): the pin, off = `104fa84` call for
  call, every hook's place and order (the `grSstOrigin` hook included), every exit of the
  open after the hook that the h5 build COMPILES going through `hwcRestoreVideo` (i686
  `-E` with the Makefile's CDEFS; a dropped restore is caught), the switch reads, the kill
  switch, the accessor's register map, the caps blob (each value run through its parser),
  nothing newly imported (and every C-library/Win32 call the glue makes is on
  `0fa2da0a`'s import list), no C runtime stdio in the log (WriteFile resolved through
  GetProcAddress, files opened only at the open), the flushed step lines around every
  chip's writes, the log mirrored to `RETRO_GLIDE_MAPLOG`, the trace anchors, this note.
  It reads the fork clone's working tree when it carries the branch, else base `104fa84`
  + `voodoo-cleanroom/patches/h5-glide-aaf/` (pinned to the branch) - so off the branch
  nothing skips (`GLIDE_AAF_TEST_VENDORED=1` forces that path).
- `tests/python/test_v56k_aa_round.py` (the `--aaf` lane, 13 tests): only our switches,
  attended until proven, PULSE/THOLD attended only, the first rounds traced, the switches
  on every cell's environment and row knob tag, leftovers refused with the `reg delete`
  line, Glide 2 and non-AAF `:allours` cells refused, the per-cell `glideaa.log` verdict,
  the disarm deleting every AAF value (a fake agent registry that answers an absent key as
  the agent does, `Cannot open key: error N`) and reading it back - all fail on the round
  tool before the fix; and (second pass, same day) a read that FAILED is never "nothing
  there": a key the agent did not answer refuses the preflight and fails the disarm's
  read-back (`aaf_unreadable`), a `DOWNLOAD` that failed is "unknown", never a deleted or
  missing `C:\glideaa.log`, and an empty log is said as EMPTY - both new tests fail on
  `92450c5a`'s tool, which returned "deleted" and a disarm `ok` with
  `FX_GLIDE_AA_FILTER=qx_sharp` still set when the check itself failed.
- The C-variant DLL: same imports and exports as `0fa2da0a`, 0 SSE2 (`tools/pe_compare.py`).

## Review of 2026-12-16 - what changed, and what did not

| finding | resolution |
|---|---|
| plan said "unattended is fine"; no hard-freeze risk (major) | Risk 0; first B/C rounds `--attended` + `FX_GLIDE_TRACE=2`, PULSE/THOLD attended only - enforced by `v56k_aa_round.py`; the AA log flushes a `step:` line before/after each chip's writes |
| `FX_GLIDE_AA_*` values outlive the round, on no row (major) | switches through `--aaf` (process environment, row knob tag); preflight refuses leftovers in every key Glide or a reboot reads; the disarm deletes every one and reads it back. Second pass: a key whose read FAILED (3 tries; anything but the agent's JSON or its own `Cannot open key`) is UNREADABLE - the preflight refuses it and the disarm is not `ok` - where the first pass had counted it as an empty key |
| `:allours` cells shadow the system32 AAF DLL | refused unless `V56K_CLEANROOM_GLIDE` is an AAF build; Glide 2 lanes refused; `C:\glideaa.log` per cell is the pass condition. Second pass: a file is absent only on the agent's `Cannot open file: error 2/3` - a check that failed neither proves the log deleted before a cell nor reads as "no log" after one (the round stops: the cell cannot be judged) |
| rollback over-claims after a cross-chip write | every unfiltered chip re-read; BOARD STATE CHANGED banner, `st->boardChanged`, never "rolled back" |
| resume writes stale full words | resume re-reads, re-checks and recomputes from the chips as they are; refused when a chip moved |
| CRT stdio in the log at DLL detach | WriteFile on handles opened at the open; no fopen/getenv after it; imports unchanged |
| Y flip stale after `grSstOrigin` | `distate.c` hook: the row made again for the new origin, `aaCtrl` reprogrammed |
| trace flushes uncapped on toggles | no trace callback past 16 toggles |
| open-failure exits leave the filter on | **not so in this build**: the four exits named (`gsst.c` 2577/2618/2661/2739) are in `#elif defined( GLIDE_INIT_HAL )` / `#else /* !defined( USE_PACKET_FIFO ) */`, which the h5 build (`GLIDE_INIT_HWC`, `USE_PACKET_FIFO=1`) does not compile; every compiled exit after the hook calls `hwcRestoreVideo` - now a test on the preprocessed source |
| off-by-one in `_grAafClose`'s range check | `<` |
| "read at grSstWinOpen" in the implementer's report | the three switches are read ONCE per process, at Glide's init (`grGlideInit` -> `_GlideInitEnvironment` -> `hwcAafEnv`); `Diag\AaFilter` and the `FX_GLIDE_AA_FILTER_*` diagnostics at every open (the switch table here always said so) |
| python checks skip off the branch | vendored patch + base 104fa84; 0 skips off the branch |
