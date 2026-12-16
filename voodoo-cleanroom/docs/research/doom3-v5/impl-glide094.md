# impl-glide094: the h5 Glide integration build - OSD + AA resolve filters + asm setup + TLS64 guard

2026-12-16, clean-room lane. Built and checked offline by the Glide integrator, who had no
hardware access. **Nothing here has run on silicon.** The `.124` plan in section 6 is for the lead.
Built files and md5s: [`vcr-kmd/evidence/perf_1216/glide094/`](../../../vcr-kmd/evidence/perf_1216/glide094/README.md).
The tracks' own notes, which this one builds on: [`impl-glideosd.md`](impl-glideosd.md),
[`impl-quincunx.md`](impl-quincunx.md), [`impl-asmglide.md`](impl-asmglide.md).

## 1. What the build is

Fork `voidsstr/retro3dfx-glide`, branch **`retro3dfx-094g`**, head `b9f3343` (pushed). It starts
from `104fa84`, the code of `.124`'s `system32\glide3x.dll` (md5 `0fa2da0a`), and adds:

| commit | from | what it adds |
|---|---|---|
| `d3281cd` | `1ac2d04` (branch `retro3dfx-tls64-guard`), cherry-picked | **TLS64-GUARD.** A TLS index the build cannot use (`TLS_OUT_OF_INDEXES`, or 64 and above in the asm build) withdraws every board. `grGlideInit` then stops, and the ICD fails the context cleanly instead of running on a NULL or garbage GC. This is the same patch as the asm track's `383140a` (same `git patch-id`), so the asm merge carries it once. |
| `275ef0a` | merge of `retro3dfx-osd` `60f2a0e` | **`FX_GLIDE_OSD`**: on-screen statistics drawn at every swap as flat-shaded FIFO rectangles, plus `FX_GLIDE_OSD_KEY` and `FX_GLIDE_OSD_POS`. |
| `f277403` | merge of `retro3dfx-quincunx` `1addbe8` | **The AA resolve filters**: `FX_GLIDE_AA_FILTER=qx_sharp\|qx_smooth`, `FX_GLIDE_AA_LOD_BIAS`, `FX_GLIDE_AA8_ROOKS`, and the kill switch `Diag\AaFilter`. |
| `4e66757` | merge of `retro3dfx-asm-104fa84` `7af6bd5` | **PARTIALROW-4BIT** (with r2): a 4-bit partial row with an odd dword count gets column 1, because the asm build's MMX/3DNow! routines never ended there. **CPU-PATH**: one `cpu:` line in `RETRO_GLIDE_MAPLOG` (asm build only). |
| `34482ec` | the integration's own | **One `RETRO3DFX_CAPS` table** for the whole build (section 2). |
| `b9f3343` | the integration's own | Comments only: a marker is named without quotes. |

**No merge conflicted.** Six files are edited by more than one track: `fxglide.h`, `gglide.c`,
`gsst.c`, `gpci.c`, `minihwc.c` and `Makefile.mingw`. Each merged automatically. The proof that
nothing was lost or doubled is mechanical: delete the overlay's `[retro3dfx OSD]` lines and the
filters' `/* [retro3dfx AAF] */` lines from each of those files, and you get the asm tip
`7af6bd5`'s file back, byte for byte. The asm tip is the one track that does not mark its lines;
it is `104fa84` plus exactly TLS64-GUARD, PARTIALROW-4BIT and CPU-PATH. The Makefile gains exactly
the three objects `gosd.o`, `gaaf.o` and `hwcaaf.o`. `tests/python/test_h5_glide_094g.py` checks
both facts.

| built file | md5 | variant |
|---|---|---|
| `glide3x_h5_094g_c_56e37cb1.dll` | `56e37cb1ab868309a01b2a5ed1ba109d` | C triangle setup, the lane `.124` runs today. This is what goes in `system32` for every round below. |
| `glide3x_h5_094g_x86_d6aaea31.dll` | `d6aaea312c1acaf7d1f11046ad560c92` | 3dfx's asm triangle setup, with 3DNow!/MMX/SSE chosen by CPUID. It is staged game-local, as the asm arm of the A/B (round 3). |
| `vcrctl_094g_38d545ab.exe` | `38d545ab6f7fc7f05301e6d495fedd99` | `vcrctl` with `aafilter`, which reads the scalers live. Same code as the Quincunx track's `vcrctl_aaf_60094656.exe`; only the link time and checksum differ (4 bytes). |

## 2. What the integration had to decide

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

## 3. What OFF is

"Off" means no `FX_GLIDE_OSD*`, `FX_GLIDE_AA_*` or `FX_GLIDE_NO_CPU_EXTENSIONS` value is set
anywhere `hwcGetenv` looks: the process environment, then HKCU, then the HKLM glide key. In that
state the **C variant** is `104fa84` plus:

- **TLS64-GUARD.** In the C build this is only the `TLS_OUT_OF_INDEXES` check and `grGlideInit`'s
  early return. It runs at init only; the asm-only 64-slot check is not compiled in.
- **PARTIALROW-4BIT.** One compare per partial-row download. In the C build the packets are the
  same as before (`test_h5_partialrow_4bit.c`, `c_build_writes_the_same_dwords_as_before`).
- **One load, test and branch per swap** for each feature: `_grOsdMode` and `hwcAafOn`, both 0.
- **One per C-setup `grDrawTriangle`** (`_grOsdTriCount`, 0). It sits before `TRISETUP`, which is
  still a tail jump.
- **One per `grTexLodBiasValue`** (`_grAafLodAdd`, 0), and one per open, close and `grSstOrigin`.
- **Seven reads at init**: three `hwcGetenv` for the overlay and three for the filters (each the
  environment, then HKCU and HKLM), plus the overlay's `getenv("RETRO_GLIDE_MAPLOG")`. The filters'
  `FX_GLIDE_AA_LOG` and map-log reads happen only when one of their switches is set.

No file is written and no register is touched. The **asm variant** is the asm track's A/B arm
`44c63e2e` (fork `7af6bd5`) plus the same never-taken tests. Its MMX/3DNow! routines are the same
17 routines with the same instructions (`cpu_paths_094g.txt`).

## 4. Every switch, and its default

All are read through `hwcGetenv` (process environment, then HKCU, then HKLM at the glide key
`getRegPath()` picks), unless the row says otherwise. **Never store one in a registry key for a
benchmark**: a stored value reaches every Glide program, the benches included. Pass switches in
each cell's environment, as the rounds below do.

| variable | read | values | default | build |
|---|---|---|---|---|
| `FX_GLIDE_OSD` | once, at Glide init | absent / `0` / `off` = off. `fps` (or `1`) = frame rate. `full` (or `2`) = frame rate, average and longest frame time, triangles and texture downloads per frame, chips/SLI/AA, the mode. Anything else = off, logged. | off | both |
| `FX_GLIDE_OSD_KEY` | once, at init. Polled once a swap, reading both `GetAsyncKeyState` bits; primed at the session open. | a virtual-key code 1-254, decimal or `0x` hex, that shows and hides the panel. `0` or anything else = no key; anything else is also logged. | no key | both |
| `FX_GLIDE_OSD_POS` | once, at init | `tl`, `tr`, `bl`, `br`. Anything else = `tl`, logged. | `tl` | both |
| `FX_GLIDE_AA_FILTER` | once per process, at init | absent = the feature off, hooks inert. `stock` / `0` / `off` = 3dfx's box merge (hooks on, logged). `qx_sharp`: "Q4 sharper", chip 1 filtered at cfg 7; Quincunx sharper on 2 chips at cfg 3. `qx_smooth`: "Q4 smoother", chips 1 and 3; Quincunx smoother on 2 chips. Any other layout is refused and logged. | absent | both |
| `FX_GLIDE_AA_LOD_BIAS` | once, at init | absent = off. `0` / `off` = no bias. `auto` = -0.5 (stock, 2-chip Quincunx, 8x), -0.75 (Q4 sharper), -1.0 (Q4 smoother). A number in [-2, 0], to the nearest quarter. Applied only while the game renders more than one sample; it adds to the ICD's `RETROGL_AA_LOD_BIAS`. | absent | both |
| `FX_GLIDE_AA8_ROOKS` | once, at init | `0`; `1` = 8-rooks jitter at cfg 8 (jitter only, no scaler write) | `0` | both |
| `HKLM\SYSTEM\CurrentControlSet\Services\vcrmp\Diag\AaFilter` (REG_DWORD) | at **every** game start | absent = allowed. `0` = kill switch: every filter and the rooks table refused, stock jitter, nothing written. Delete the VALUE (`reg delete ... /v AaFilter`), never the Diag key. | absent | both |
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

- **Panel 2.3.0, the deployed one,** collects only `RETROGL_` markers. Its list buffer
  (`CTL_CAPS_MAX` 1536) would hold this table: renamed, it is about 1,000 bytes.
- **Panel 2.4.0** (branch `worktree-panel24`, not landed) reads `RETRO3DFX_` markers, with an
  8 KB buffer. Its comment still names `hwcaaf.c` as a marker source, which is no longer true from
  094g on.
- `FX_GLIDE_NO_CPU_EXTENSIONS` has no marker. The asm track's proposed panel row gates it on the
  name being in the DLL: it is in the asm variant and not in the C one.

## 5. Build and offline checks

- **Build.** `build-stack.sh --h5-only`, run from a clean checkout of `b9f3343`, with the main
  tree's nasm 2.16.03 on `PATH`. It builds both variants with the shipping flags (`-O2
  -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse`, `FXGASM_CROSS=1`, the dual-ABI
  relink). There are 95 warnings over the two variants, all in 3dfx's own code. None is in
  `gosd.c`, `gcaps.h`, `gaaf.c`, `hwcaaf.c`, `h5aafilter.h` or `h5partialrow.h`.
- **DLL checks** (`tools/glide_dll_check.py`, `check_094g.txt`):
  - Exports: 392 in each variant, with the names and ordinals of `104fa84`'s build (`fc681e11`).
  - Imports: the C variant's are exactly `fc681e11`'s. The asm variant's are exactly `44c63e2e`'s:
    the C set plus `_setjmp3`, `longjmp` and `signal`, the CPUID probe's. All are in XP SP3.
  - Instructions: the C variant has no SSE2, MMX, 3DNow! or CPUID. The asm variant's only SSE2
    instruction is the CPUID-guarded probe, which is never reached on the Athlon XP.
- **The tables in the DLLs.** Each DLL holds one format line and 29 whole-string markers, and the
  panel's own scanner collects all 29.
- **Each track's code in its build:**
  - The overlay's and the filters' log formats are in both DLLs.
  - The asm-only TLS64 message, the `cpu:` format and the `FX_GLIDE_NO_CPU_EXTENSIONS` name are
    only in the asm DLL.
- **Tests**, all green on the integration:
  - Native: `test_h5_glide_094g.c` (5), `test_h5_glide_osd.c` (31), `test_h5_aafilter.c` (30),
    `test_h5_partialrow_4bit.c` (6), `test_vcr_kmd_aafilter.c` (3).
  - Python: `test_h5_glide_094g.py`, `test_h5_glide_osd.py`, `test_h5_glide_aafilter.py` (also
    with `GLIDE_AAF_TEST_VENDORED=1`, the standalone branch), `test_h5_glide_asm_build.py`,
    `test_h5_glide_asm_ab.py`, `test_v56k_aa_round.py` and `test_readme_lists_every_test.py`.
  - Mutation checks: the new native test was run on four broken tables and failed each: the
    merge's OSD-only `gcaps.h`, a second format line, a wrong default and a split group.
  - The Python test fails on the plain two-table merge (`4e66757`).
  - The A/B wrapper test fails when `run_ab.sh` ignores `ASM_DLL`.
- **How the per-track tests know about the integration.** `tests/python/h5_glide_integration.py`
  (a helper) tells them when the fork clone they read is the integration. There, their off-path
  rule compares against `7af6bd5` instead of `104fa84`.
- **The A/B tooling.** `asmglide/run_ab.sh` and `ab_check.py` now take the arms from the
  environment (`ASM_DLL`, `C_DLL`, `AB_C_MD5`). Unset, they behave exactly as before, and the asm
  track's 110 tests still pass.

## 6. The `.124` test plan (the lead runs it)

V5 6000 on vcr-kmd, ICD 0.1.93 r10 (`opengl32_retail_v0.1.93_r10.dll`, md5 `def82204`, in
`vcr-kmd/evidence/perf_1215/doom3_093/`). Every round is one clean `scripts/fleet/safe-reboot.py`
boot, run through `scripts/benchmarks/v56k_aa_round.py`. That tool does the boot, its preflight
(it refuses a running Glide program, `SliAALive`, or an `FX_GLIDE_AA_*` leftover), the cells, and
the disarm. One setting per round.

Throughout:

```
E=voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094
ICD=$PWD/voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093/opengl32_retail_v0.1.93_r10.dll
```

**Step 0 - read-only, before anything.**

1. Check the files: `( cd $E && md5sum -c MD5SUMS )`.
2. On the box, `system32\glide3x.dll` reads md5 `0fa2da0a`.
3. No `glide3x.dll` sits beside `quake3.exe`, `quake2.exe` or `DOOM3_V5.exe`.
4. `REGREAD` finds no `FX_GLIDE_OSD*`, `FX_GLIDE_AA_*` or `FX_GLIDE_NO_CPU_EXTENSIONS` value in:
   - HKLM and HKCU `SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide`,
   - the `banshee` key,
   - `HKCU\Environment`,
   - `HKLM\...\Session Manager\Environment`.

   `python3 voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/ab_check.py commands` prints
   the reads for the third variable.

**Round 1 - off = old (cfg 5, unattended).** `system32` stays `0fa2da0a` (the `retrogl` lanes).
The 094g C build is staged game-local (the `allours` lanes), with the same ICD in both:

```
V56K_CLEANROOM_ICD=$ICD V56K_CLEANROOM_GLIDE=$PWD/$E/glide3x_h5_094g_c_56e37cb1.dll \
  python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 --no-shots \
  --cell-timeout 2400 --cells-file $E/cells_094g_off.json --outdir $E/r1_off
```

The cells are Quake III 1024x768x32 A-B three times, Quake II 1024x768x16 A-B twice, and DOOM 3
640x480 A-B once. It passes when all of these hold:

- Every `retrogl` row's `glide3x_md5` is `0fa2da0a...` and every `allours` row's is
  `56e37cb1...`.
- Each pair is within the spread of its own arm.
- `C:\RETRO_AGENT\cr\maplog.txt` gained no `osd`, `OSD` or `aaf:` line.
- No `C:\glideaa.log` appeared.
- No `glide3x.dll` is left in a game directory.

**Deploy** (no reboot; a user-mode DLL). With no Glide program running (`PROCLIST`):

1. Save `system32\glide3x.dll` as `C:\vcr\glide3x_0fa2da0a.dll` for the rollback.
2. `UPLOAD` `glide3x_h5_094g_c_56e37cb1.dll` over `system32\glide3x.dll` and read its md5 back.
3. `UPLOAD` `vcrctl_094g_38d545ab.exe` to `C:\vcr\vcrctl_aaf.exe` and read its md5 back.

**Round 2 - the overlay (cfg 5).** Someone watches the first overlay cell (hazard 3).

```
V56K_CLEANROOM_ICD=$ICD python3 scripts/benchmarks/v56k_aa_round.py --host 192.168.1.124 --cfg 5 \
  --no-shots --cell-timeout 2400 --cells-file $E/cells_094g_osd.json --outdir $E/r2_osd
```

The cells:

- Quake III 1024x768x32: off, `fps` and `full`, three of each, interleaved (the cost).
- Quake II 1024x768x16: `fps` and `full`.
- DOOM 3 640x480: off and `full`.

Every cell logs to the map log.

**What proves it:**

- The off cells match round 1's new-arm cells.
- `fps` costs under 1 %, `full` under 3 % (`impl-glideosd.md` section 4).
- The map log holds one session line per overlay cell:
  `OSD session ... drawn (timer QueryPerformanceCounter, ...)`.
- Each overlay cell ends with an `OSD totals (close)` line:
  - `drawn` = swaps minus hidden frames,
  - `front`, `texbuf`, `lfb` and `masked` all 0,
  - DOOM 3's `TRI` in the tens of thousands (the indexed path, counted by `GR_OSD_TRI`).
- The off cells wrote no OSD line.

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

The expectation (`impl-glideosd.md` section 9) is read from the engines' code and **not yet
measured**:

- **Quake II and III, `fps`:** a 114x22 box at (8,8) reading `FPS nnn.n`, within about 5 % of the
  timedemo's fps.
- **Quake II and III, `full`:** six lines, including `CHIPS 4 SLI 4 AA 1` and `1024X768X16`.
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

The asm track's `0fa2da0a`-vs-`44c63e2e` pair is the same A/B without the guard in the C arm. It
is superseded here, and its preflight would refuse anyway now that `system32` is no longer
`0fa2da0a`.

```
ICD=$ICD bash $E/run_ab_094g.sh quake
ICD=$ICD SUPERVISED=1 bash $E/run_ab_094g.sh doom3     # only after $E/ab_quake/STAGE_OK; hazard 2
```

**What proves it** (`ab_check.py report`, exit 0; `impl-asmglide.md` lists the details):

- Every row's `glide3x_md5` is its arm's: `retrogl` `56e37cb1...`, `allours` `d6aaea31...`.
- The demo frame count is the same within each title.
- There is a `cpu:` line for every asm launch, naming the 3DNow! routines (plain x86 in the
  `FX_GLIDE_NO_CPU_EXTENSIONS=1` cell).
- The asm profile has `__trisetup_3DNow_*`.
- No asm cell is more than 5 % over its C pair; a cell that is gets marked SUSPECT, and the script
  stops.
- The two arms' Quake frames are pixel-identical.
- `system32` still reads `56e37cb1...` afterwards.

On the TLS guard:

- `.124` has handed out low TLS indices (18 measured), so the guard is not expected to fire.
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

The cells are the round tool's `AAF_CELLS`: Quake III on our ICD, a warm-up, then 800x600x32,
1024x768x32 and 1024x768x16. **The read-back log is the evidence.** The filter acts at scan-out,
so no screenshot shows it. The round deletes `C:\glideaa.log` before each cell and downloads it
after (`<cell>_glideaa.log`, the verdict on the row as `aaf`).

**What proves round 5, per cell:**

- `caps:` / `caps (more):` lines carrying all 29 markers.
- `open: ACTIVE Q4 sharper`.
- `chip1 feeder -> chip 0 BILINEAR wrote ... -> ok`, and chips 0, 2 and 3 `unchanged`.
- The `step:` lines around each chip's writes.
- `jitter: row 11 now carries ...`.
- At the close, `still the resolve filter`, then `ok (stock scaler)`.
- During play, `EXEC C:\vcr\vcrctl_aaf.exe aafilter` shows chip 1 as
  `RESOLVE (bilinear, 1:1, half phase)` with `"resolve_chips":"2"`. Once after the game, every
  chip reads `stock`.
- Fps 2 to 4 % below round 4 at 32 bpp.

**Round 6:** the same, with chips 1 and 3 filtered and `"resolve_chips":"a"`.

The round's own stop rules:

- A cell that ran without a log stops the round.
- A `BOARD STATE CHANGED` line stops it.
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

PULSE and THOLD run only `--attended`, and only if round 5's registers read right but nothing is
visible (PULSE), or the image sparkles (`THOLD=master`).

**Kill switch, rollback and decision.**

- **Kill switch:** `REGWRITE HKLM SYSTEM\CurrentControlSet\Services\vcrmp\Diag AaFilter REG_DWORD
  0`, then read it back. Every filter is refused at the next open.
- **Rollback:** with no Glide program running, copy `C:\vcr\glide3x_0fa2da0a.dll` back over
  `system32\glide3x.dll` and read the md5 back.
- **Decision:** keep the 094g C build as `system32`'s Glide if rounds 1 and 2 hold. Its new
  features stay off unless asked for. Use the x86 variant only if round 3 shows a gain beyond the
  noise with identical frames, both stages passed, and someone accepts that it would run every
  Glide 3 title through the asm routines, a wider test than the A/B.

## 7. Hazards that need a person watching

1. **Rounds 5 and 6, the first scaler-writing rounds: a hard freeze.** The PC dies with its NIC
   down, until a power cycle. The filter puts feeders 1 and 3 of the live 4-chip merge into a video
   state never run on a V5 6000, and this board has frozen the whole PC from one slave
   video-timing field before (`impl-quincunx.md` risk 0).
   - Someone must be at the box, ready to cut the power. The tool refuses without `--attended`.
   - After a freeze: power-cycle. vcr-kmd disarms AA by itself at the next boot (`SliAALive`).
     Then `DOWNLOAD C:\glideaa.log` and `C:\glideaa_trace.log`; their last flushed line names the
     register write the board died in.
   - PULSE and THOLD restart or reconfigure a live feeder: attended only, never in a sweep.
2. **Round 3's DOOM 3 stage is the first DOOM 3 run on an asm Glide.** `SUPERVISED=1`, with
   someone able to power-cycle `.124`. The script refuses without it, and without a passed quake
   stage.
3. **Round 2's first overlay cell** is the first time the overlay's packet shape reaches silicon:
   a 4-vertex fan with no parameters (`BDDDDD`, `0x0040010B`). Each half of it already runs
   upstream, but this combination has not. Watch that cell. If the agent stops answering, the
   round stops (exit 6); power-cycle, and run nothing more with `FX_GLIDE_OSD` until it is
   understood.
4. **The CRT verdict on rounds 4 to 6 is the user's**, and only the user can give it. The filter
   acts at scan-out, so no capture shows it.
5. **Any `UIKEY`** (the optional hotkey step): keys go to the focused window. Check `WINLIST`'s
   `foreground` first.
6. **Never leave a switch stored.** An `FX_GLIDE_OSD*`, `FX_GLIDE_AA_*` or
   `FX_GLIDE_NO_CPU_EXTENSIONS` value in a glide or environment key reaches every later Glide
   program, the benchmarks included. Read the keys before every benchmark round (step 0).
7. **Reboots only through `safe-reboot.py`**, which holds PXE and checks activation. The round
   tools call it themselves.

## 8. Open items and untested combinations

- **H9 is still open in both variants** (`voodoo-cleanroom/README.md` 16.1). A 32-bit partial row
  two texels wide after alignment sends one texel. The integration does not touch it.
- **Not built, not planned:**
  - **AA on the asm variant.** Under AA the asm build reads the frame buffer through its MMX AA
    helpers (`hwcAAReadRegion`, `hwcAAScreenShot`). Rounds 4 to 6 use the C variant for that
    reason.
  - **The overlay on the asm variant.** It was built by the OSD track (`700c4f9f`) and has never
    run.
- **The overlay's screenshots are an expectation, not a measurement.** That Quake II and III
  captures hold the panel is read from the engines' code; DOOM 3's may not hold it.
- **The panel rows** for these switches are the tracks' proposals (`impl-glideosd.md` section 10,
  `impl-quincunx.md`, `impl-asmglide.md`). They need panel 2.4.0's `RETRO3DFX_` scanner.
- **The capability table is about 1,060 bytes**, which panel 2.3.0's list buffer would hold. A
  future switch adds its group to `gcaps.h`, never a second table.
- **The fork branch is not merged into `glide-devel-sezero`.** It is a branch built for this test.
  Land it there only after the hardware rounds.

## 9. Tests

- `tests/native/test_h5_glide_094g.c` checks the one table:
  - one format line;
  - every value through its own track's parser;
  - every default equal to the parser's absent behaviour, one default per variable;
  - contiguous groups;
  - the panel's scanner over the array in 18 layouts;
  - the merge's two-table layout seen as two format lines.
- `tests/python/test_h5_glide_094g.py` checks:
  - the four tips merged;
  - the TLS pick matches `1ac2d04` by patch-id;
  - off = `7af6bd5` in every shared file;
  - nothing outside the tracks' files changed;
  - one definition and no other marker literal;
  - the AA log's caps lines, run natively from the true source, against `1addbe8`'s walker;
  - the built DLLs: table, exports, imports, ISA, each track's strings;
  - `run_ab_094g.sh` driving the asm track's A/B with this pair (stub interpreter);
  - `ab_check.py` demanding the 094g C build when `AB_C_MD5` names it;
  - the evidence folder;
  - this note.
- `tests/python/h5_glide_integration.py` is the helper the per-track tests use to read the
  integration.
