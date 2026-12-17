# impl-glide094: the h5 Glide integration build - OSD + AA resolve filters + asm setup + TLS64 guard

2026-12-16, clean-room lane. Built and checked offline by the Glide integrator, who had no
hardware access, then rebuilt after the final review's five confirmed findings were fixed
(section 2a). **On `.124` so far (2026-12-16/17): round 1, the asm-vs-C A/B's Quake stage and round
2 (the overlay)** - [README](../../../vcr-kmd/evidence/perf_1216/glide094/README.md); the A/B's DOOM 3 stage and rounds 4-6 have not run. The `.124`
plan in section 6 is for the lead.
Built files and md5s: [`vcr-kmd/evidence/perf_1216/glide094/`](../../../vcr-kmd/evidence/perf_1216/glide094/README.md).
The tracks' own notes, which this one builds on: [`impl-glideosd.md`](impl-glideosd.md),
[`impl-quincunx.md`](impl-quincunx.md), [`impl-asmglide.md`](impl-asmglide.md).

## 1. What the build is

Fork `voidsstr/retro3dfx-glide`, branch **`retro3dfx-094g`**, head `cc72588` (pushed). It starts
from `104fa84`, the code of `.124`'s `system32\glide3x.dll` (md5 `0fa2da0a`), and adds:

| commit | from | what it adds |
|---|---|---|
| `d3281cd` | `1ac2d04` (branch `retro3dfx-tls64-guard`), cherry-picked | **TLS64-GUARD.** A TLS index the build cannot use (`TLS_OUT_OF_INDEXES`, or 64 and above in the asm build) withdraws every board. `grGlideInit` then stops, and the ICD fails the context cleanly instead of running on a NULL or garbage GC. This is the same patch as the asm track's `383140a` (same `git patch-id`), so the asm merge carries it once. |
| `275ef0a` | merge of `retro3dfx-osd` `60f2a0e` | **`FX_GLIDE_OSD`**: on-screen statistics drawn at every swap as flat-shaded FIFO rectangles, plus `FX_GLIDE_OSD_KEY` and `FX_GLIDE_OSD_POS`. |
| `f277403` | merge of `retro3dfx-quincunx` `1addbe8` | **The AA resolve filters**: `FX_GLIDE_AA_FILTER=qx_sharp\|qx_smooth`, `FX_GLIDE_AA_LOD_BIAS`, `FX_GLIDE_AA8_ROOKS`, and the kill switch `Diag\AaFilter`. |
| `4e66757` | merge of `retro3dfx-asm-104fa84` `7af6bd5` | **PARTIALROW-4BIT** (with r2): a 4-bit partial row with an odd dword count gets column 1, because the asm build's MMX/3DNow! routines never ended there. **CPU-PATH**: one `cpu:` line in `RETRO_GLIDE_MAPLOG` (asm build only). |
| `34482ec` | the integration's own | **One `RETRO3DFX_CAPS` table** for the whole build (section 2). |
| `b9f3343` | the integration's own | Comments only: a marker is named without quotes. |
| `dd7bd26` | merge of `retro3dfx-asm-104fa84` `b11235b` | **LFB-DSTALIGN** (README 16.1 H11): the GCC `MMX_DSTLINE4`/`FPU_DSTLINE4` in `glfb.c` test `testl $4, %edi`, as 3dfx's MSVC and Watcom versions do, so `grLfbWriteRegion`'s 32 bpp row copy 8-aligns the LFB destination. Asm build only; the C build never expands these macros. |
| `a845115` | merge of `retro3dfx-asm-104fa84` `57fed0a` | **PARTIALROW-TEXBYTES** (final review, section 2a): `grTexDownloadMipMapLevelPartialRowExt` counts the dwords it sends in `gc->stats.texBytes`. A statistic only: the packets are the same. |
| `334f795` | merge of `retro3dfx-osd` `db99bd6` | **OSD-FRAMEGATE** (final review): a texture-buffer frame is counted `texbuf`, and the gate takes `curBuffer == backBuffer` alone. |
| `cc72588` | merge of `retro3dfx-quincunx` `af8d5ce` | **AAF-KILLREAD** (final review): `Diag\AaFilter` set but not a 4-byte REG_DWORD, or unreadable, kills every filter, and the open line says so. |

**No merge conflicted.** Six files are edited by more than one track: `fxglide.h`, `gglide.c`,
`gsst.c`, `gpci.c`, `minihwc.c` and `Makefile.mingw`. Each merged automatically. The proof that
nothing was lost or doubled is mechanical: delete the overlay's `[retro3dfx OSD]` lines and the
filters' `/* [retro3dfx AAF] */` lines from each of those files, and you get the asm tip
`57fed0a`'s file back, byte for byte. The asm tip is the one track that does not mark its lines;
it is `104fa84` plus exactly TLS64-GUARD, PARTIALROW-4BIT, CPU-PATH, LFB-DSTALIGN and
PARTIALROW-TEXBYTES (`b11235b` until the final review). `glfb.c` and `gtexdl.c` are touched by
the asm track alone and equal `57fed0a`'s. The Makefile gains exactly the three objects
`gosd.o`, `gaaf.o` and `hwcaaf.o`. `tests/python/test_h5_glide_094g.py` checks all of it.

| built file | md5 | variant |
|---|---|---|
| `glide3x_h5_094g_c_d2c099dc.dll` | `d2c099dcec69fad30b6aace6d3eecf5f` | C triangle setup, the lane `.124` runs today. This is what goes in `system32` for every round below. |
| `glide3x_h5_094g_x86_dfc09847.dll` | `dfc098478dd80227d3fa0ea95927ade6` | 3dfx's asm triangle setup, with 3DNow!/MMX/SSE chosen by CPUID. It is staged game-local, as the asm arm of the A/B (round 3). |
| `vcrctl_094g_38d545ab.exe` | `38d545ab6f7fc7f05301e6d495fedd99` | `vcrctl` with `aafilter`, which reads the scalers live. Same code as the Quincunx track's `vcrctl_aaf_60094656.exe`; only the link time and checksum differ. |

Two earlier builds of this branch are superseded; neither ran on silicon. The `dd7bd26` pair (C
`7a2f2f69`, asm `3812581d`, in git at `442ec600`) differs from this one in exactly three functions
in each variant - `_grOsdSwap`, `grTexDownloadMipMapLevelPartialRowExt` and `hwcAafOpen`, the
three the final review's fixes are in (`final_review_094g.txt`). The `b9f3343` pair before it (C
`56e37cb1`, asm `d6aaea31`) differs from `dd7bd26`'s in the two `test` immediates of
`__grLfbWriteRegion` only (`lfb_dstalign_094g.txt`).

## 2. What the integration had to decide

### In the fork

**One capability table.** Each feature branch declared its switches to the 3dfx Control Panel
with its own `"\0RETRO3DFX_CAPS 1"` blob: `gcaps.h` for the overlay, and `hwcAafCaps` in
`minihwc/hwcaaf.c` for the filters. Merged as they were, one DLL carried two format lines. The OSD
review had called that "harmless", but it is still two tables where the panel expects one.

Now `gcaps.h`'s `r3dfx_caps_blob` is the build's only table:

- It holds one header, then the overlay's 11 markers, then the filters' 17, all verbatim.
- It has external linkage. It is defined in exactly one translation unit, `gosd.c`, which sets
  `GCAPS_DEFINE` before the include; everyone else sees an `extern`. A second definition would
  be a duplicate-symbol link error. A second `static` copy, which is how the merge had it, gets
  no error at all.
- `hwcaaf.c` keeps no table of its own.

**The AA log's caps line.** The whole table is 29 markers and 1,058 characters joined. That does
not fit the AA log's one line. The branch's walker filled a 1,024-byte buffer and then `break`ed,
dropping the tail markers without a word, and `aafEmit` would have cut the line again. The walker
now starts a `caps (more):` line rather than cut a marker.

- Test that shows it: the walker is extracted from the true `hwcaaf.c` and run natively. It
  prints every marker once.
- Test that it fails on the old code: the same run over `1addbe8`'s walker drops markers.

**Hook order inside the functions the tracks share** (unchanged from each branch):

- **`_GlideInitEnvironment`**: `_grOsdEnv()` runs, then `hwcAafEnv()`, then at the end the
  asm-only `cpu:` line. Each reads its own switches through `hwcGetenv`.
- **`grSstWinOpenExt`**: the filters' `_grAafOpen` runs right after `hwcInitVideo`, the master's
  last video write. The overlay's `_grOsdOpen` runs at the end of a successful open.
- **`grBufferSwap`**: the overlay draws after the game's last draw and the logo plug, before the
  swap command. The filters' suspend/resume runs after `bufferSwaps++`.
- **`grSstWinClose`**: the filters' close runs first, behind its own context range check. The
  overlay's close runs after `setThreadValue`.

**Interactions, checked in the source:**

- **The overlay refuses every anti-aliased session** (`gosd_session`: `grPixelSample > 1`), and
  the filters act only under AA. So the panel and a filter never draw in the same frame. With both
  switches set at cfg 7, the overlay logs its session line `REFUSED - anti-aliasing` and draws
  nothing.
- **The TLS guard stops `grGlideInit` before any open**, so neither feature can touch a board
  when it fires.
- **The overlay's triangle count** (`GR_OSD_TRI`) exists in the C build only. The asm setup counts
  every triangle itself (`xdraw2.asm` STATS).
- **The map log is shared.** The overlay (`FILE_APPEND_DATA`), the filters (a `GENERIC_WRITE`
  handle held from the open) and Glide's own `hwcLogLine` (`fopen "a"`, used by CPU-PATH) all
  open `RETRO_GLIDE_MAPLOG` with read and write sharing. None of them can lock the others out.

### In the retro-agent tools (the merges of the three track branches)

The track branches each changed the bench tooling against their own copy of it. Merged, four
things needed a decision; each has a test that fails without it.

1. **`run_ab.sh` and `ab_check.py` (the asm A/B).** This branch had made the arms selectable from
   the environment (`ASM_DLL`, `C_DLL`, `AB_ASM_DLL`, `AB_C_MD5`) for `run_ab_094g.sh`; the asm
   track's second review added the ICD checks, the empty start directory and a `STAGE_OK` that
   binds host, asm DLL md5 and ICD md5. Both kept: the arms are chosen first, then the asm track's
   `ASM_MD5` is computed from whatever DLL the `allours` lanes stage. So a quake pass of the asm
   track's own pair (`9f294b84`) does **not** unlock the 094g pair's DOOM 3 stage.
2. **The follow-up a stopped A/B prints.** The asm track's `run_ab.sh` prints a
   `python3 .../ab_check.py post ...` command to run by hand after a stopped round. Run outside the
   wrapper it has no `AB_C_MD5`, compares `system32` with `0fa2da0a` and would report the 094g C
   build as a finding. The printed command now starts with `AB_C_MD5=<md5>` when the wrapper set
   one; under the asm track's own pair it is unchanged.
3. **`v56k_aa_round.py`, one cell loop with both tracks' stops.** Per cell, in this order: the
   agent alive (exit 6), then the AA filter log's verdict (exit 8, Quincunx), then `SliAALive`
   (exit 7), then a failed cell (exit 10, asm: THE BOARD IS WEDGED always, any failure with
   `--stop-on-cell-failure`). The asm track's own stop tests were written against a round tool
   without the `--aaf` work and failed on the merge (the preflight now reads the AAF keys through
   the agent); their harness now answers that read as a clean box.
4. **New: the round tool refuses a STORED `FX_GLIDE_OSD`, `_OSD_KEY`, `_OSD_POS` or
   `FX_GLIDE_NO_CPU_EXTENSIONS`.** 094g is the first DLL that reads these beside the filters'
   switches, through the same `hwcGetenv`. A stored value would put the overlay in every cell of
   rounds 1-3 (and the old DLL would not draw it), or turn the asm arm's 3DNow! off, on no row. The
   preflight already reads every key one could hide in (the AAF leftover check); it now refuses
   these too, whatever the value, and never deletes one. Cells pass them with `--env`.

## 2a. The final review: five confirmed findings, fixed (2026-12-16)

An adversarial review of this build confirmed five defects; each was verified independently.
Every Glide fix went on the track branch that owns its file (pushed fast-forward), and the
integration merged it, so the tracks' own rules still hold: the asm tip stays "`104fa84` plus
unmarked fixes", and the vendored AAF patch (`voodoo-cleanroom/patches/h5-glide-aaf/`) is
regenerated to the new Quincunx tip. Each fix has a test that fails on the code before it.

1. **The round tool ignored the Glide's own failure lines** (major; `v56k_aa_round.py`). Only
   `BOARD STATE CHANGED` was a write failure. A read-back MISMATCH that the rollback re-read
   clean writes no banner (the open says `NOT active - rolled back`); a close-time restore the
   chip did not take, a chip that no longer held the filter at the close, a skipped restore and
   a failed resume were not looked at. The round went on (the next cell is a new process that
   repeats the same scaler writes) and exited 0 when any other cell went ACTIVE. `close_proof`
   was a whole-log substring test: in `qx_smooth`, chip 1's `ok (stock scaler)` covered chip 3's
   failed restore. Now `AAF_FAIL_RE` names every failure line the DLL writes; any one fails the
   cell and stops the round (exit 8). The close must prove EVERY filtered chip on its own lines
   (the open's `filtered chips 0x..`; still the filter, then restored and read back). Any AAF
   launch that failed its verdict fails the round (exit 8, `aaf_cells_failed`). Tests: the
   Quincunx track's real round B/C logs from `.124`, edited with the DLL's own strings
   (`tests/python/aaf_q4_logs.py`), and an `--aaf` round end to end.
2. **The filter rounds' screenshot phase made six more filter-on Glide opens nothing judged**
   (minor; the same tool). `v56k_shots` ran Quake III and II at 640x480 (in no cell), 800x600
   and 1024x768 with the filter switches, and nothing deleted, read or judged `C:\glideaa.log`
   for them. The filter acts at scan-out, so no engine screenshot shows it. Now an `--aaf` round
   takes no screenshots unless `--aaf-shots`, which runs one `v56k_shots` launch per game and
   resolution, each wrapped like a cell (the same two helpers, `aaf_before_launch` and
   `aaf_judge_launch`, so the rules cannot drift).
3. **The `Diag\AaFilter` kill switch failed open** (minor; fork `retro3dfx-quincunx` `af8d5ce`).
   It counted only a 4-byte REG_DWORD; a REG_SZ `"0"` (`reg add ... /d 0` without `/t`, while the
   remedy the DLL printed named no type), REG_BINARY, a QWORD or a failed open read as ABSENT: the
   filter ran and the open line said `Diag\AaFilter=(absent)0`. Now `h5AafDiagState` makes such a
   value UNREADABLE, which kills; the open line says `UNREADABLE (type t, n bytes, open e, query
   e): read as 0, the kill switch`, the REFUSED line says which refusal it is, and both
   `BOARD STATE CHANGED` remedies say `Diag\AaFilter=0 (REG_DWORD)`. Absent stays `(absent)0`.
4. **The overlay's TEX line was garbage under Quake II** (minor; fork
   `retro3dfx-asm-104fa84` `57fed0a`, PARTIALROW-TEXBYTES). `grTexDownloadMipMapLevelPartialRowExt`
   added `(max_s-min_s)*rows*4` with min_s in BYTES and max_s in DWORDS: negative for a row past
   about a quarter of its level, which every sub-rectangle our ICD sends this way is (Quake II's
   lightmaps). The overlay's `gosd_delta32` reads a counter that went backwards as a
   `grResetTriStats`, so `full` showed 219, 175, 131, 87, then ~135,000 KB a frame for 4. The
   counter now adds the dwords it sends, as `grTexDownloadMipmapLevelPartial` does. Upstream code
   (in `104fa84` too); a statistic only - the download is the same, proven by running both
   versions of the function's block side by side.
5. **A texture-buffer frame was never counted `texbuf`** (minor; fork `retro3dfx-osd`
   `db99bd6`, OSD-FRAMEGATE). tbext sets `curBuffer = 0xffffffff`, so such a frame never had
   toBackBuffer, and `gosd_frame` tested that first: the frame was counted `front`. It now
   checks the texture buffer first. The gate also passed `|| num_buffers < 2`, which in a
   single-buffered session decided nothing but the tbext states - and there made a swap right
   after leaving tbext, with no draw since, a DRAWN frame: the panel's rectangles into texture
   memory. The gate takes `curBuffer == backBuffer` alone. Our ICD never uses tbext, so no
   planned cell reaches either.

The rebuild from `cc72588` differs from the `dd7bd26` pair in exactly those three functions
(`final_review_094g.txt`); imports, exports, the capability table and the asm build's CPU
paths are unchanged.

## 3. What OFF is

"Off" means no `FX_GLIDE_OSD*`, `FX_GLIDE_AA_*` or `FX_GLIDE_NO_CPU_EXTENSIONS` value is set
anywhere `hwcGetenv` looks: the process environment, then HKCU, then the HKLM glide key. In that
state the **C variant** is `104fa84` plus:

- **TLS64-GUARD.** In the C build this is only the `TLS_OUT_OF_INDEXES` check and `grGlideInit`'s
  early return. It runs at init only; the asm-only 64-slot check is not compiled in.
- **PARTIALROW-4BIT.** One compare per partial-row download. In the C build the packets are the
  same as before (`test_h5_partialrow_4bit.c`, `c_build_writes_the_same_dwords_as_before`).
- **PARTIALROW-TEXBYTES.** The same function's statistic line counts the dwords it sends: one
  multiply fewer, the same packets (`test_h5_partialrow_texbytes.py`).
- **One load, test and branch per swap** for each feature: `_grOsdMode` and `hwcAafOn`, both 0.
- **One per C-setup `grDrawTriangle`** (`_grOsdTriCount`, 0). It sits before `TRISETUP`, which is
  still a tail jump.
- **One per `grTexLodBiasValue`** (`_grAafLodAdd`, 0), and one per open, close and `grSstOrigin`.
- **Seven reads at init**: three `hwcGetenv` for the overlay and three for the filters (each the
  environment, then HKCU and HKLM), plus the overlay's `getenv("RETRO_GLIDE_MAPLOG")`. The filters'
  `FX_GLIDE_AA_LOG` and map-log reads happen only when one of their switches is set.

No file is written and no register is touched. The kill switch is read only at an open with a
filter switch set (`hwcAafOpen` returns at once while `hwcAafOn` is 0). The **asm variant** is
the asm track's A/B arm `9f294b84` (fork `b11235b`) plus PARTIALROW-TEXBYTES's counter line and
the same never-taken tests. Its MMX/3DNow! routines are the same 17 routines with the same
instructions (`cpu_paths_094g.txt`).

## 4. Every switch, and its default

All are read through `hwcGetenv` (process environment, then HKCU, then HKLM at the glide key
`getRegPath()` picks), unless the row says otherwise. **Never store one in a registry key for a
benchmark**: a stored value reaches every Glide program, the benches included, and
`v56k_aa_round.py`'s preflight refuses it (section 2). Pass switches in each cell's environment,
as the rounds below do.

| variable | read | values | default | build |
|---|---|---|---|---|
| `FX_GLIDE_OSD` | once, at Glide init | absent / `0` / `off` = off. `fps` (or `1`) = frame rate. `full` (or `2`) = frame rate, average and longest frame time, triangles and texture downloads per frame, chips/SLI/AA, the mode. Anything else = off, logged. | off | both |
| `FX_GLIDE_OSD_KEY` | once, at init. Polled once a swap, reading both `GetAsyncKeyState` bits; primed at the session open. | a virtual-key code 1-254, decimal or `0x` hex, that shows and hides the panel. `0` = no key; anything else = no key, logged. | no key | both |
| `FX_GLIDE_OSD_POS` | once, at init | `tl`, `tr`, `bl`, `br`. Anything else = `tl`, logged. | `tl` | both |
| `FX_GLIDE_AA_FILTER` | once per process, at init | absent = the feature off, hooks inert. `stock` / `0` / `off` = 3dfx's box merge (hooks on, logged). `qx_sharp`: "Q4 sharper", chip 1 filtered at cfg 7; Quincunx sharper on 2 chips at cfg 3. `qx_smooth`: "Q4 smoother", chips 1 and 3; Quincunx smoother on 2 chips. Any other layout is refused and logged. | absent | both |
| `FX_GLIDE_AA_LOD_BIAS` | once, at init | absent = off. `0` / `off` = no bias. `auto` = -0.5 (stock, 2-chip Quincunx, 8x), -0.75 (Q4 sharper), -1.0 (Q4 smoother). A number in [-2, 0], to the nearest quarter. Applied only while the game renders more than one sample; it adds to the ICD's `RETROGL_AA_LOD_BIAS`. | absent | both |
| `FX_GLIDE_AA8_ROOKS` | once, at init | `0`; `1` = 8-rooks jitter at cfg 8 (jitter only, no scaler write) | `0` | both |
| `HKLM\SYSTEM\CurrentControlSet\Services\vcrmp\Diag\AaFilter` (REG_DWORD) | at **every** game start | absent = allowed. `0` = kill switch: every filter and the rooks table refused, stock jitter, nothing written. A value that is set but is NOT a 4-byte REG_DWORD (a REG_SZ `"0"`: `reg add` without `/t`), or a read that fails with anything but not-found, is UNREADABLE and kills too (final review, `af8d5ce`; the open line names its type, size and errors). Delete the VALUE (`reg delete ... /v AaFilter`), never the Diag key. | absent | both |
| `FX_GLIDE_AA_LOG` | once, at init | a path. `0` / `off` = no file, which `v56k_aa_round.py` refuses: the log is its pass condition. | `C:\glideaa.log`, only when a filter switch is set; at most 4,000 lines a process | both |
| `FX_GLIDE_AA_FILTER_MODE` / `_PULSE` / `_THOLD` / `_PHASE_X` / `_PHASE_Y` | at game start, only when a filter is about to be written | diagnostics: `bilinear\|point`; `0\|1` (restarts a live feeder's video processor); `master\|0-63`; a 0.19 start phase. PULSE and THOLD only `--attended`. | bilinear / 0 / as the kernel wrote it / the half pixel | both |
| `FX_GLIDE_NO_CPU_EXTENSIONS` | once, at `grGlideInit` | unset / `0` = CPUID dispatch (3DNow! on the Athlon XP). Non-zero = no CPU extension anywhere: plain x86 setup and strips, C downloads, x87 LFB copies. | unset | **asm only**; the C build never reads it |
| `RETRO_GLIDE_MAPLOG` | process environment only, once | a path: the overlay's lines (switches, caps table, session, totals), the filters' lines prefixed `aaf: `, and the asm build's `cpu:` line | unset (the bench's all-ours lanes set it) | both |
| `FX_GLIDE_TRACE`, `FX_GLIDE_TRACE_FILE` | existing (AA-TRACE) | `v56k_aa_round.py` adds `FX_GLIDE_TRACE=2` with `FX_GLIDE_TRACE_FILE=C:\glideaa_trace.log` to the first, not yet proven, rounds of a filter | off | both |

**Capability markers**, for the panel: one table of 29 markers.

- **Header:** `RETRO3DFX_CAPS 1`.
- **Overlay:** `FX_GLIDE_OSD` = `0` / `fps` / `full`, default `0`. `FX_GLIDE_OSD_KEY` = `*`,
  default `0`. `FX_GLIDE_OSD_POS` = `tl` / `tr` / `bl` / `br`, default `tl`.
- **Filters:** `FX_GLIDE_AA_FILTER` = `stock` / `qx_sharp` / `qx_smooth`, default `stock`.
  `FX_GLIDE_AA_LOD_BIAS` = `0` / `auto` / `-0.25` / `-0.5` / `-0.75` / `-1.0` / `-1.5` / `-2.0` /
  `*`, default `0`. `FX_GLIDE_AA8_ROOKS` = `0` / `1`, default `0`.

Every value is one its own parser knows, and every default is what that parser does when the
variable is absent (`tests/native/test_h5_glide_094g.c`).

**Which panel can use them:**

- **Panel 2.3.0, the one on master,** collects only `RETROGL_` markers. Its list buffer
  (`CTL_CAPS_MAX` 1536) would hold this table: renamed, it is about 1,000 bytes.
- **Panel 2.4.x** (branch `worktree-panel24`, 2.4.2 there, not on master) reads `RETRO3DFX_`
  markers, with an 8 KB buffer. Its comments still name `hwcaaf.c` as a marker source, which is no
  longer true from 094g on.
- `FX_GLIDE_NO_CPU_EXTENSIONS` has no marker. The asm track's proposed panel row gates it on the
  name being in the DLL: it is in the asm variant and not in the C one.

## 5. Build and offline checks

- **Build.** `build-stack.sh --h5-only`, run from a clean checkout of `cc72588`, with the main
  tree's nasm 2.16.03 on `PATH`. It builds both variants with the shipping flags (`-O2
  -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse`, `FXGASM_CROSS=1`, the dual-ABI
  relink). There are 95 warnings over the two variants, all in 3dfx's own code. None is in
  `gosd.c`, `gcaps.h`, `gaaf.c`, `hwcaaf.c`, `h5aafilter.h`, `h5partialrow.h` or the changed
  `gtexdl.c` function. The final `make clean` deletes the tracked `glide.res`; it was restored
  from git afterwards.
- **What the final review changed in the code** (`final_review_094g.txt`): against the `dd7bd26`
  pair, three functions differ in each variant (`_grOsdSwap`,
  `grTexDownloadMipMapLevelPartialRowExt`, `hwcAafOpen`); every other function is the same,
  instruction for instruction, once addresses are taken out.
- **DLL checks** (`tools/glide_dll_check.py`, `check_094g.txt`):
  - Exports: 392 in each variant, with the names and ordinals of `104fa84`'s build (`fc681e11`).
  - Imports: the C variant's are exactly `fc681e11`'s. The asm variant's are exactly `9f294b84`'s
    (the asm track's `b11235b` build): the C set plus `_setjmp3`, `longjmp` and `signal`, the
    CPUID probe's. All are in XP SP3.
  - Instructions: the C variant has no SSE2, MMX, 3DNow! or CPUID. The asm variant's only SSE2
    instruction is the CPUID-guarded probe, which is never reached on the Athlon XP.
  - LFB-DSTALIGN: the asm variant's `__grLfbWriteRegion` tests `%edi` with `2 4 2 4 4 4`; the
    `b9f3343` build tested `2 4 2 4 1 1`. The C variant has none of these tests.
- **The tables in the DLLs.** Each DLL holds one format line and 29 whole-string markers, and the
  panel's own scanner collects all 29.
- **Each track's code in its build:**
  - The overlay's and the filters' log formats are in both DLLs, the kill switch's
    `UNREADABLE (...)` field and its REFUSED line included (not in the `dd7bd26` pair).
  - The asm-only TLS64 message, the `cpu:` format and the `FX_GLIDE_NO_CPU_EXTENSIONS` name are
    only in the asm DLL.
- **vcrctl.** Its source has not changed since `38d545ab` was built; a rebuild differs only in
  the PE link time and checksum (5 bytes).
- **How the per-track tests know about the integration.** `tests/python/h5_glide_integration.py`
  (a helper) tells them when the fork clone they read is the integration. There, their off-path
  rule compares against the asm tip `57fed0a` instead of `104fa84`.
- **The A/B tooling.** `asmglide/run_ab.sh` and `ab_check.py` take the arms from the environment
  (`ASM_DLL`, `C_DLL`, `AB_ASM_DLL`, `AB_C_MD5`). Unset, they behave exactly as the asm track's own
  version, and its tests pass.

## 6. The `.124` test plan (the lead runs it)

V5 6000 on vcr-kmd, ICD 0.1.93 r10 (`opengl32_retail_v0.1.93_r10.dll`, md5 `def82204`, in
`vcr-kmd/evidence/perf_1215/doom3_093/`). Every round is one clean `scripts/fleet/safe-reboot.py`
boot, run through `scripts/benchmarks/v56k_aa_round.py`. That tool does the boot, its preflight,
the cells, and the disarm. Its preflight refuses:

- a running Glide program;
- `Diag\SliAALive` 1 or `Diag\SliPersistAll` 1;
- an `FX_GLIDE_AA_*` value in a glide or environment key;
- a stored `FX_GLIDE_OSD*` or `FX_GLIDE_NO_CPU_EXTENSIONS` (section 2);
- a key it could not read.

One setting per round. Throughout:

```
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094
ICD=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093/opengl32_retail_v0.1.93_r10.dll
```

**Step 0 - read-only, before anything.**

1. Check the files: `( cd $E && md5sum -c MD5SUMS )`.
2. Run the asm track's read-only preflight, with the deployed Glide expected in `system32`:

   ```
   python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/ab_check.py preflight \
     --host 192.168.1.124 --out $E/step0 --games quake3,quake2,doom3v5 --icd $ICD
   ```

   It sends only `REGREAD`, `EXEC set`, `DIRLIST` and `DOWNLOAD` (`ab_check.py commands` prints
   them). Exit 0 means:
   - `system32\glide3x.dll` reads md5 `0fa2da0a`;
   - no `glide3x.dll` sits beside `quake3.exe`, `quake2.exe` or `DOOM3_V5.exe`;
   - every lane's ICD file is r10: Quake II and III's game-local `retrogl.dll`, and
     `system32\retroicd.dll`. The rounds' lanes OVERWRITE a different one, and their downgrade
     guard cannot tell r1 from r10. An ABSENT file is refused too; `--allow-icd-restage` turns
     a difference into a warning when the re-stage is meant;
   - `FX_GLIDE_NO_CPU_EXTENSIONS` reads as off everywhere `hwcGetenv` looks: a non-zero value in
     a glide key, the persisted environment or the agent's environment refuses (a stored `0` is
     a warning).

**Round 1 - off = old (cfg 5, unattended).** `system32` stays `0fa2da0a` (the `retrogl` lanes).
The 094g C build is staged game-local (the `allours` lanes), with the same ICD in both. This is
the 094g DLL's first run on silicon, so any failed cell stops the round
(`--stop-on-cell-failure`, exit 10) instead of launching the new DLL again:

```
V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$PWD/$E/glide3x_h5_094g_c_d2c099dc.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --stop-on-cell-failure --cell-timeout 2400 --cells-file $E/cells_094g_off.json --outdir $E/r1_off
```

After an exit 10, safe-reboot first, then delete any `glide3x.dll` the stopped cell left beside a
game exe (`ab_check.py preflight` from step 0 lists it).

The cells are Quake III 1024x768x32 A-B three times, Quake II 1024x768x16 A-B twice, and DOOM 3
640x480 A-B once. It passes when all of these hold:

- Every `retrogl` row's `glide3x_md5` is `0fa2da0a...` and every `allours` row's is
  `d2c099dc...`.
- Each pair is within the spread of its own arm.
- `C:\RETRO_AGENT\cr\maplog.txt` gained no `osd`, `OSD` or `aaf:` line.
- No `C:\glideaa.log` appeared.
- No `glide3x.dll` is left in a game directory.

**Deploy** (no reboot; a user-mode DLL). With no Glide program running (`PROCLIST`):

1. Save `system32\glide3x.dll` as `C:\vcr\glide3x_0fa2da0a.dll` for the rollback.
2. `UPLOAD` `glide3x_h5_094g_c_d2c099dc.dll` over `system32\glide3x.dll` and read its md5 back.
3. `UPLOAD` `vcrctl_094g_38d545ab.exe` to `C:\vcr\vcrctl_aaf.exe` and read its md5 back.

**Round 2 - the overlay, Quake III and DOOM 3 (cfg 5).** Someone watches the first overlay cell
(hazard 3; on 2026-12-16 nobody did, and it passed). The clean boot also gives the overlay a clean `aaCtrl`: no AA client has run since.

```
V56K_CLEANROOM_ICD=$ICD python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 \
  --no-shots --stop-on-cell-failure --cell-timeout 2400 --cells-file $E/cells_094g_osd.json \
  --outdir $E/r2_osd
```

A failed overlay cell stops the round (exit 10): run nothing more with `FX_GLIDE_OSD` until it is
understood (hazard 3).

The cells:

- Quake III 1024x768x32: off, `fps` and `full`, three of each, interleaved (the cost).
- Quake II 1024x768x16: `fps` and `full`.
- DOOM 3 640x480: off and `full`.

Every cell logs to the map log (`RETRO_GLIDE_MAPLOG` in its environment).

**What proves it:**

- The off cells match round 1's new-arm cells.
- `fps` costs under 1 %, `full` under 3 % (`impl-glideosd.md` section 4).
- The map log holds one session line per overlay cell:
  `OSD session ... drawn (timer QueryPerformanceCounter, ...)`.
- Each overlay cell ends with an `OSD totals (close)` line (swaps, drawn, the frames skipped by
  reason, key toggles, text rebuilds, rectangles and FIFO bytes a drawn frame):
  - `drawn` = swaps minus hidden frames,
  - `front`, `texbuf`, `lfb` and `masked` all 0,
  - the FIFO bytes a drawn frame, for the cost (`impl-glideosd.md` section 4).
- The off cells wrote no OSD line.
- The totals line counts no triangles. DOOM 3's `TRI` (the indexed path, counted by
  `GR_OSD_TRI`) is read off the panel, in tens of thousands, only where a capture shows it.

**Pictures, in the same boot** (cfg 5, so `--no-reboot` is safe after the checked round), judged
only from the engines' own screenshots. `SCREENSHOT 0` (GDI) is never evidence here.

```
for m in fps full; do
  python3 scripts/benchmarks/v56k_shots.py --host 192.168.1.124 --configs 5 --games quake2 \
    --res 1024x768 --depth 16 --stack retrogl --no-reboot --env FX_GLIDE_OSD=$m \
    --env 'RETRO_GLIDE_MAPLOG=C:\RETRO_AGENT\cr\maplog.txt' --outdir $E/r2_osd/shots_q2_$m
done
python3 scripts/benchmarks/v56k_shots.py --host 192.168.1.124 --configs 5 --games quake3 --res 1024x768 \
  --depth 32 --stack retrogl --no-reboot --env FX_GLIDE_OSD=full --outdir $E/r2_osd/shots_q3_full
python3 scripts/benchmarks/v56k_shots.py --host 192.168.1.124 --configs 5 --games quake2 --res 1024x768 \
  --depth 16 --stack retrogl --no-reboot --env FX_GLIDE_OSD=full --env FX_GLIDE_OSD_POS=br \
  --outdir $E/r2_osd/shots_q2_full_br
cd voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093
python3 d3shots_093.py --tag osd094_off  --icd opengl32_retail_v0.1.93_r10.dll
python3 d3shots_093.py --tag osd094_full --icd opengl32_retail_v0.1.93_r10.dll --env FX_GLIDE_OSD=full
```

`d3shots_093.py` writes its PNGs to that folder's `shots/` (`osd094_off_<n>.png`,
`osd094_full_<n>.png`); copy them under `$E/r2_osd/` afterwards. Its `--icd` is the ICD the box
already runs, so it restages nothing. *Since 2026-12-16 22:40 that is ICD 0.1.94: round 2's
`r2_shots.sh` passed `perf_1216/icd094/opengl32_retail_v0.1.94_icd094.dll` - run as written above,
these lines would restage r10.*

The expectation (`impl-glideosd.md` section 9) is read from the engines' code. *Round 2 measured
it ([README](../../../vcr-kmd/evidence/perf_1216/glide094/README.md), "Round 2"): every overlay capture holds the panel, DOOM 3's three included, and
Quake II's reads `1024X768X32`, not `1024X768X16` - right, since Quake II asks the ICD for 24-bit
colour.* As written before:

- **Quake II and III, `fps`:** a 114x22 box at (8,8) reading `FPS nnn.n`, within about 5 % of the
  timedemo's fps.
- **Quake II and III, `full`:** six lines, including `CHIPS 4 SLI 4 AA 1` and `1024X768X16`.
  Quake II's `TEX` line is a few KB a frame (its lightmap rows) - a build before
  PARTIALROW-TEXBYTES showed hundreds, then ~135,000 KB.
  Zoom the 222x112 panel: every row of every glyph must be there. The panel spans several SLI
  bands, so a missing stripe means a chip that did not draw.
- **`br`:** the panel sits upright at the bottom right (the lower-left origin's mirror).
- **DOOM 3:** its screenshot renders its own view, so it may not show the panel. Its
  `osd094_off` and `osd094_full` captures must show the same game image: stencil shadows, bump
  passes and the HUD. Wrong colours or missing shadows mean a register was not restored.

The hotkey (`FX_GLIDE_OSD_KEY=145` and `UIKEY SCROLLLOCK` between two Quake II screenshots) is
`impl-glideosd.md` section 9 step 6. It is optional, done by hand.

**Round 3 - the asm-vs-C A/B, both arms with the TLS guard (cfg 5).** The asm track's own A/B
(`asmglide/run_ab.sh` with its cells, checks and stop rules), pointed at the 094g pair:

- C arm: `system32`, which is the 094g C build after the deploy.
- asm arm: the 094g x86 build, staged game-local.

The asm track's `0fa2da0a`-vs-`9f294b84` pair is the same A/B without the guard in the C arm. It
is superseded here, and its preflight would refuse anyway now that `system32` is no longer
`0fa2da0a`.

```
ICD=$ICD bash $E/run_ab_094g.sh quake
ICD=$ICD SUPERVISED=1 bash $E/run_ab_094g.sh doom3     # only after $E/ab_quake/STAGE_OK; hazard 2
```

What the script does (`impl-asmglide.md` has the details):

- Each stage starts from an empty `$E/ab_<stage>/`; an earlier attempt is moved aside whole.
- `ab_check.py preflight` refuses unless:
  - `system32` is the 094g C build `d2c099dc` (the wrapper sets `AB_C_MD5`);
  - no `glide3x.dll` sits beside a game exe;
  - `FX_GLIDE_NO_CPU_EXTENSIONS` is not set;
  - every lane's ICD file is `$ICD`. `ALLOW_ICD_RESTAGE=1` turns that one into a warning, for a
    deliberate re-stage.
- The round runs with `--stop-on-cell-failure`. A failed or wedged cell stops it with exit 10 and
  launches nothing more. The stop message names the safe-reboot and a read-only
  `AB_C_MD5=... python3 .../ab_check.py post ...` that lists a `glide3x.dll` the stopped cell
  left beside a game exe. Delete that file before anything else.
- The plain-x86 cells (`FX_GLIDE_NO_CPU_EXTENSIONS=1`) run last.
- `ab_quake/STAGE_OK` names the host, the asm DLL's md5 (`dfc09847...`) and the ICD's md5. The
  DOOM 3 stage refuses any other.

**What proves it** (`ab_check.py report`, exit 0; `post`, exit 0):

- Every row's `glide3x_md5` is its arm's: `retrogl` `d2c099dc...`, `allours` `dfc09847...`.
- The demo frame count is the same within each title.
- There is a `cpu:` line for every asm launch, naming the 3DNow! routines (plain x86 in the
  `FX_GLIDE_NO_CPU_EXTENSIONS=1` cells).
- The asm profile has `__trisetup_3DNow_*`; both profiles were written by this round.
- No asm cell is more than 5 % over its C pair; a cell that is gets marked SUSPECT, and the script
  stops.
- The two arms' Quake frames are pixel-identical, or differ only within the tolerance
  `asm-rounding` (`ab_check.py` since 2026-12-16: every differing pixel within 1 LSB in every
  channel, on at most 0.05 % of the frame; ROUNDING is listed, not a finding).
- Afterwards `system32` still reads `d2c099dc...` and every lane's ICD is still `$ICD`.

On the TLS guard:

- `.124` has handed out low TLS indices (an h3 Glide measured 18), so the guard is not expected
  to fire.
- If an asm cell fails with no board, look in the ICD log for `initThreadStorage:  the asm
  triangle setup reads TLS slots 0-63 only - no board offered`. That is the guard working.
- Expect 0 to +3 % where the CPU limits.
- One small bias: the C arm's `grDrawTriangle` carries the overlay's never-taken test, and the
  asm arm's does not.

**Rounds 4-6 - the AA resolve filters (cfg 7), one clean boot each, in this order.** The switches
go through `--aaf` only, never into a key. The round tool refuses `FX_GLIDE_AA_*` leftovers, and
its disarm tail deletes them all and reads them back.

```
# 4: control, stock 4x - no C:\glideaa.log may appear
V56K_CLEANROOM_ICD=$ICD python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 7 \
  --cells-file $E/cells_094g_aa.json --outdir $E/r4_aa_stock
# 5: Q4 sharper - ATTENDED (hazard 1); the tool adds FX_GLIDE_TRACE=2
V56K_CLEANROOM_ICD=$ICD python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 7 \
  --cells-file $E/cells_094g_aa.json --aaf FX_GLIDE_AA_FILTER=qx_sharp --attended --outdir $E/r5_qx_sharp
# 6: Q4 smoother - ATTENDED
V56K_CLEANROOM_ICD=$ICD python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 7 \
  --cells-file $E/cells_094g_aa.json --aaf FX_GLIDE_AA_FILTER=qx_smooth --attended --outdir $E/r6_qx_smooth
```

Do not pass `--filter-proven` on the strength of the Quincunx track's rounds: those ran its own
DLL (`13812fea`), and this one has never run on silicon.

The cells are the round tool's `AAF_CELLS`: Quake III on our ICD, a warm-up, then 800x600x32,
1024x768x32 and 1024x768x16. **The read-back log is the evidence.** The filter acts at scan-out,
so no screenshot shows it. The round deletes `C:\glideaa.log` before each cell and downloads it
after (`<cell>_glideaa.log`, the verdict on the row as `aaf`). Rounds 5 and 6 take **no
screenshots**: an `--aaf` round skips them unless `--aaf-shots` (each would be one more
filter-on open, 640x480 among them, that no cell judges); round 4 (no `--aaf`) keeps them, and
they are the frames a filter round would have photographed. With `--aaf-shots` every capture is
its own `v56k_shots` launch, judged like a cell - only after rounds 5 and 6 ran clean.

**What proves round 5, per cell.** These are the lines the Quincunx track's round B logged
with `13812fea`. 094g carries the same filter code, so only the caps lines differ:

- A `caps:` line and `caps (more):` lines: the one table's 29 markers, the overlay's group first.
- `open: FX_GLIDE_AA_FILTER=qx_sharp ...`, then each chip's `found` line.
- `open: chip1 feeder -> chip 0 BILINEAR wrote ... | read back ...`. Chips 0, 2 and 3 read
  `point (not written) read back ... -> unchanged`.
- The `step: aafilter: scaler writes` / `scaler written` lines around chip 1's writes.
- `open: ACTIVE Q4 sharper (4 chips, cfg 7, chip 1 filtered) (5 register writes)`.
- `jitter: row 11 now carries the table's samples ...`.
- At the close: `... -> still the resolve filter`, the restore's step lines, `... -> ok (stock
  scaler)` and `... done, 0 suspend/resume toggle(s)`.
- During play, `EXEC C:\vcr\vcrctl_aaf.exe aafilter` shows chip 1 as
  `RESOLVE (bilinear, 1:1, half phase)` with `"resolve_chips":"2"`. Once after the game, every
  chip reads `stock`.

**Round 6:** the same, with chips 1 and 3 filtered (10 register writes) and
`"resolve_chips":"a"`.

**The speed to expect.** The Quincunx track's rounds B and C (attended, `13812fea`, 2026-12-16)
measured these. Its evidence is in `worktree-quincunx`, not yet committed when this note was
written.

| Quake III | Q4 sharper | Q4 smoother | stock 4x, the day before |
|---|---|---|---|
| 800x600x32 | 46.5 | 46.7 | 46.8 |
| 1024x768x32 | 25.2 | 25.4 | 32.9 |
| 1024x768x16 | 57.3 | 57.5 | 60.5 |

The stock column comes from a different day's round, so it is not a same-procedure control.
r08 predicted -2 to -4 % at 32 bpp. Against that stock column, 1024x768x32 is about -23 %, which
r08 did not predict. Round 4 is the control that settles the cost: quote the filters' cost only
against round 4. Expect rounds 5 and 6 to match B and C within noise.

The round's own stop rules (exit 8 unless said):

- A cell that ran without a log stops the round.
- A log that could not be read stops it; that is not "the Glide never ran".
- A `BOARD STATE CHANGED` line stops it.
- Any register failure the Glide logged stops it (final review): a chip that did not read back
  what was written (`-> MISMATCH`), an open that rolled back (`read-back MISMATCH`,
  `NOT active - rolled back to the stock merge`), a chip a write was not for that changed, a
  close that found something else than the open wrote, a restore the chip did not take or that
  was skipped, a failed resume. The DLL writes no banner for a clean rollback, and the next cell
  would repeat the same writes.
- A cell whose close does not prove EVERY filtered chip (still the filter, then restored and
  read back, on the close's own lines) fails; so does any other failed verdict. The round goes
  on and exits 8 at its end, naming them (`aaf_cells_failed`) - never "round done" with exit 0.
- A filter round with no ACTIVE cell exits 8.

**The user's eyes on the CRT, same scene, rounds 4, 5 and 6.**

- What to expect: round 5 has smoother edges than round 4, and round 6 smoother still, with softer
  textures.
- What to look for: a one-pixel ghost or double edge, a faint bottom line (expected), sparkle or
  break-up, flicker.

**Only after round 5 ran clean** (`impl-quincunx.md`, rounds D to F):

- `--aaf FX_GLIDE_AA_LOD_BIAS=auto` with `qx_sharp --filter-proven`.
- `--cfg 8 --aaf FX_GLIDE_AA8_ROOKS=1`.
- The cfg 6 refusal.
- DOOM 3 under the filter: a cells file of `doom3v5:retrogl` at 640x480 and 800x600, cfg 7 +
  `qx_sharp`.

PULSE and THOLD run only `--attended`, and only if round 5's registers read right but nothing is
visible (PULSE), or the image sparkles (`THOLD=master`).

**Kill switch, rollback and decision.**

- **Kill switch:** `REGWRITE HKLM SYSTEM\CurrentControlSet\Services\vcrmp\Diag AaFilter REG_DWORD
  0`, then read it back. Every filter is refused at the next open. Since `af8d5ce` a value of the
  wrong type (a REG_SZ `"0"`) also kills, and the open line says `UNREADABLE`; store a DWORD
  anyway, so the line reads `Diag\AaFilter=0`.
- **Rollback:** with no Glide program running, copy `C:\vcr\glide3x_0fa2da0a.dll` back over
  `system32\glide3x.dll` and read the md5 back.
- **Decision:** keep the 094g C build as `system32`'s Glide if rounds 1 and 2 hold. Its new
  features stay off unless asked for. Use the x86 variant only if round 3 shows a gain beyond the
  noise with identical frames (or frames within `asm-rounding`), both stages passed, and someone
  accepts that it would run every Glide 3 title through the asm routines, a wider test than the
  A/B.

## 7. Hazards that need a person watching

1. **Rounds 5 and 6, the first scaler-writing rounds of this DLL: a hard freeze.** The PC dies with
   its NIC down, until a power cycle. The filter puts feeders 1 and 3 of the live 4-chip merge into a
   video state that this board has frozen the whole PC over before (one slave video-timing field,
   `impl-quincunx.md` risk 0).
   - The Quincunx track's own DLL ran that state attended twice on 2026-12-16 (rounds B and C,
     8 cells), with no freeze. 094g's filter code is the same `1addbe8` code, but this DLL has
     never run.
   - Someone must be at the box, ready to cut the power. The tool refuses without `--attended`.
   - After a freeze: power-cycle. vcr-kmd disarms AA by itself at the next boot (`SliAALive`).
     Then `DOWNLOAD C:\glideaa.log` and `C:\glideaa_trace.log`; their last flushed line names the
     register write the board died in.
   - PULSE and THOLD restart or reconfigure a live feeder: attended only, never in a sweep.
2. **Round 3's DOOM 3 stage is the first DOOM 3 run on an asm Glide.** `SUPERVISED=1`, with
   someone able to power-cycle `.124`. The script refuses without it, and without a passed quake
   stage of the same host, asm DLL and ICD. **The plain-x86 cells of the quake stage are new on
   silicon too** (no record of `_trisetup_Default_*` or the x87 LFB copies on `.124`). They run
   last, and a failure there stops the round; keep someone reachable.
3. **Round 2's first overlay cell** is the first time the overlay's packet shape reaches silicon:
   a 4-vertex fan with no parameters (`BDDDDD`, `0x0040010B`). Each half of it already runs
   upstream, but this combination has not. Watch that cell. If the agent stops answering, the
   round stops (exit 6); power-cycle, and run nothing more with `FX_GLIDE_OSD` until it is
   understood. **Passed (2026-12-16 23:52):** the first overlay cell ran unattended, and it and
   every overlay cell after it drew normally ([README](../../../vcr-kmd/evidence/perf_1216/glide094/README.md), "Round 2").
4. **The CRT verdict on rounds 4 to 6 is the user's**, and only the user can give it. The filter
   acts at scan-out, so no capture shows it.
5. **Any `UIKEY`** (the optional hotkey step): keys go to the focused window. Check `WINLIST`'s
   `foreground` first.
6. **Never leave a switch stored.** An `FX_GLIDE_OSD*`, `FX_GLIDE_AA_*` or
   `FX_GLIDE_NO_CPU_EXTENSIONS` value in a glide or environment key reaches every later Glide
   program, the benchmarks included. The round tool now refuses all of them in its preflight; a
   benchmark run some other way must read the keys first.
7. **Reboots only through `safe-reboot.py`**, which holds PXE and checks activation. The round
   tools call it themselves.

## 8. Open items and untested combinations

- **H9 is still open in both variants** (`voodoo-cleanroom/README.md` 16.1). A 32-bit partial row
  two texels wide after alignment sends one texel. The integration does not touch it.
- **LFB-DSTALIGN is not reached by these rounds.** Our ICD never calls `grLfbWriteRegion`, and
  the C variant does not contain the macros at all. Only the asm track's alignment-check harness
  has run the fixed code.
- **Not built, not planned:**
  - **AA on the asm variant.** Under AA the asm build reads the frame buffer through its MMX AA
    helpers (`hwcAAReadRegion`, `hwcAAScreenShot`). Rounds 4 to 6 use the C variant for that
    reason.
  - **The overlay on the asm variant.** It was built by the OSD track (`700c4f9f`) and has never
    run.
- **The final review's fixes are not measured on silicon either.** PARTIALROW-TEXBYTES and
  OSD-FRAMEGATE change a counter and a skip; AAF-KILLREAD's UNREADABLE path runs only when the
  kill switch is set wrongly. Round 2's Quake II `full` capture is the first place the TEX
  line can be read. *Since (round 2):* PARTIALROW-TEXBYTES's counter reads a sane value on
  silicon (Quake II `TEX 289 22KB`; not checked against an independent count), and
  OSD-FRAMEGATE's gate ran at every swap (`texbuf` 0 on every totals line). Still not run: its
  texbuf path, and AAF-KILLREAD's UNREADABLE path.
- **The overlay's screenshots were an expectation; round 2 measured them:** the Quake II and III
  captures and all three of DOOM 3's hold the panel ([README](../../../vcr-kmd/evidence/perf_1216/glide094/README.md), "Round 2").
- **The panel rows** for these switches are the tracks' proposals (`impl-glideosd.md` section 10,
  `impl-quincunx.md`, `impl-asmglide.md`). They need panel 2.4.x's `RETRO3DFX_` scanner.
- **The capability table is about 1,060 bytes**, which panel 2.3.0's list buffer would hold. A
  future switch adds its group to `gcaps.h`, never a second table.
- **The fork branch is not merged into `glide-devel-sezero`.** It is a branch built for this test.
  Land it there only after the hardware rounds. TLS64-GUARD and LFB-DSTALIGN reach the deployed
  branch with it.

## 9. Tests

- `tests/native/test_h5_glide_094g.c` checks the one table:
  - one format line;
  - every value through its own track's parser;
  - every default equal to the parser's absent behaviour, one default per variable;
  - contiguous groups;
  - the panel's scanner over the array in 18 layouts;
  - the merge's two-table layout seen as two format lines.
- `tests/python/test_h5_glide_094g.py` checks:
  - the four tips merged (the asm track's is `b11235b`);
  - the TLS pick matches `1ac2d04` by patch-id;
  - off = `b11235b` in every shared file;
  - nothing outside the tracks' files changed;
  - one definition and no other marker literal;
  - the AA log's caps lines, run natively from the true source, against `1addbe8`'s walker;
  - the built DLLs: table, exports, imports, ISA, each track's strings, and LFB-DSTALIGN's
    `%edi` tests (also run over the `b9f3343` build in git, where they read bit 0);
  - `run_ab_094g.sh` driving the asm track's A/B with this pair (stub interpreter): the arms,
    `STAGE_OK` naming the 094g asm DLL, the DOOM 3 stage refusing a pass of the other pair, and
    the printed follow-up carrying `AB_C_MD5`;
  - `ab_check.py` demanding the 094g C build when `AB_C_MD5` names it;
  - the rounds' cells files;
  - the evidence folder;
  - this note.
- `tests/python/test_v56k_aa_round.py` and `tests/python/test_v56k_aa_round_stop.py` check the
  merged round tool: both tracks' stop rules, and the refusal of a stored overlay or CPU switch
  (exit 4, no cell launched, nothing armed, the value left in place). Since the final review
  they also judge the Quincunx track's real round B/C logs (`tests/python/aaf_q4_logs.py`)
  edited with the DLL's own failure strings, and run an `--aaf` round end to end: a failure
  stops it at that cell, a close it cannot prove fails it at its end, no screenshots without
  `--aaf-shots`, and with it one judged launch per capture.
- The final review's Glide fixes: `tests/python/test_h5_partialrow_texbytes.py` (the download
  block of `gtexdl.c` and of `b11235b` run side by side, `tests/native/harness/h5_partialrow_texbytes.c`),
  `tests/native/test_h5_glide_osd.c` and `tests/python/test_h5_glide_osd.py` (the frame gate over
  Glide's buffer bookkeeping), `tests/native/test_h5_aafilter.c` and
  `tests/python/test_h5_glide_aafilter.py` (the kill switch's three states; `hwcaaf.c`'s read
  against a mock registry).
- `tests/python/h5_glide_integration.py` is the helper the per-track tests use to read the
  integration.
