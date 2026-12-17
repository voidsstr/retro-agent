# Glide 094g - the h5 Glide integration build (2026-12-16)

Clean-room lane. Built and checked offline by the Glide integrator (no hardware access); **its
first two rounds on `.124` ran 2026-12-16 21:28-22:11 (below, "On `.124`")**; the `.124` plan, every switch and the hazards are in the design
note [`docs/research/doom3-v5/impl-glide094.md`](../../../../docs/research/doom3-v5/impl-glide094.md).

## What it is

Fork `voidsstr/retro3dfx-glide`, branch **`retro3dfx-094g`** at
`cc72588f044c465415eab924541e126215e2aa75` (pushed), from `104fa84` - the code of `.124`'s
`system32\glide3x.dll` (md5 `0fa2da0a`):

| commit | what |
|---|---|
| `d3281cd` | TLS64-GUARD: `1ac2d04` cherry-picked (the same patch as the asm track's `383140a`) |
| `275ef0a` | merge of `retro3dfx-osd` `60f2a0e` - `FX_GLIDE_OSD`, the on-screen statistics |
| `f277403` | merge of `retro3dfx-quincunx` `1addbe8` - the AA resolve filters (`FX_GLIDE_AA_FILTER`, `_AA_LOD_BIAS`, `_AA8_ROOKS`) |
| `4e66757` | merge of `retro3dfx-asm-104fa84` `7af6bd5` - PARTIALROW-4BIT (+ r2), CPU-PATH |
| `34482ec` | ONE `RETRO3DFX_CAPS` table for the whole build (`gcaps.h`; `hwcaaf.c`'s own table removed; the AA log's caps lines no longer drop markers) |
| `b9f3343` | comments only (a marker named without quotes) |
| `dd7bd26` | merge of `retro3dfx-asm-104fa84` `b11235b` - LFB-DSTALIGN: the asm build's `grLfbWriteRegion` 32 bpp row copy 8-aligns the LFB destination (`testl $4`, as 3dfx's MSVC/Watcom code), README 16.1 H11 |
| `a845115` | merge of `retro3dfx-asm-104fa84` `57fed0a` - **PARTIALROW-TEXBYTES** (final review): `grTexDownloadMipMapLevelPartialRowExt` counts the dwords it sends in `gc->stats.texBytes`; the old count went negative for a row past a quarter of its level, and the overlay's TEX line showed garbage |
| `334f795` | merge of `retro3dfx-osd` `db99bd6` - **OSD-FRAMEGATE** (final review): a texture-buffer frame is counted `texbuf`, not `front`; a single-buffered swap right after a texture render is no longer drawn into the texture |
| `cc72588` | merge of `retro3dfx-quincunx` `af8d5ce` - **AAF-KILLREAD** (final review): `Diag\AaFilter` set but not a 4-byte REG_DWORD, or unreadable, KILLS every filter (it read as absent and let the filter run) and the open line says `UNREADABLE (...)` |

No merge conflicted. Deleting the overlay's and the AA filters' marked lines from every file they
share with `104fa84` gives the asm tip `57fed0a` back byte for byte
(`tests/python/test_h5_glide_094g.py`). Each final-review fix sits on the track branch that owns
its file; all three track branches were pushed fast-forward.

## Files

| file | md5 | what |
|---|---|---|
| `glide3x_h5_094g_c_d2c099dc.dll` | `d2c099dcec69fad30b6aace6d3eecf5f` | C triangle setup (the `.124` lane today). Deploy as `system32\glide3x.dll`; keep `0fa2da0a` as the rollback |
| `glide3x_h5_094g_x86_dfc09847.dll` | `dfc098478dd80227d3fa0ea95927ade6` | 3dfx's asm triangle setup + 3DNow!/MMX/SSE chosen by CPUID: the asm arm of `run_ab_094g.sh`, staged game-local |
| `vcrctl_094g_38d545ab.exe` | `38d545ab6f7fc7f05301e6d495fedd99` | `vcr-kmd/tools/vcrctl.c` with `aafilter` (the Quincunx track's change), the Makefile's command line; the same code as `../quincunx/vcrctl_aaf_60094656.exe`. Deploy as `C:\vcr\vcrctl_aaf.exe` |

Also here:

- `MD5SUMS`, `BUILT_FROM` (the fork commit, the variants' build flags);
- `check_094g.txt` (`tools/glide_dll_check.py` on both DLLs, against the asm track's builds);
- `cpu_paths_094g.txt` (the asm build's MMX/3DNow! routines);
- `final_review_094g.txt` (this pair against the `dd7bd26` pair it replaces, function by function);
- `lfb_dstalign_094g.txt` (the step before: the `dd7bd26` pair against the `b9f3343` pair, what
  LFB-DSTALIGN changed, byte for byte);
- `run_ab_094g.sh` (the asm-vs-C A/B of this pair, through the asm track's `run_ab.sh`);
- the rounds' cells: `cells_094g_off.json` (round 1, off = old), `cells_094g_osd.json` (round 2,
  the overlay) and `cells_094g_aa.json` (rounds 4-6: the round tool's own `AAF_CELLS`, so the stock
  control round runs exactly the filter rounds' cells).

Superseded pairs, kept in git: the `dd7bd26` pair (`glide3x_h5_094g_c_7a2f2f69.dll`,
`glide3x_h5_094g_x86_3812581d.dll`) at `442ec600`, the `b9f3343` pair (`..._c_56e37cb1.dll`,
`..._x86_d6aaea31.dll`) at `c3f5e2a9`. Neither ran on silicon.

## What was checked (offline)

- **Build:** `voodoo-cleanroom/build-stack.sh --h5-only` (the same H5ARGS as a full run: `-O2
  -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse`, `FXGASM_CROSS=1`, the dual-ABI
  relink) from a clean checkout of `cc72588`. 95 warnings over both variants, all in 3dfx's own
  code; none in `gosd.c`, `gcaps.h`, `gaaf.c`, `hwcaaf.c`, `h5aafilter.h`, `h5partialrow.h` or
  `gtexdl.c`'s changed function.
- **What the final review's fixes changed in the code** (`final_review_094g.txt`): in both
  variants exactly three functions differ from the `dd7bd26` build - `__grOsdSwap`,
  `_grTexDownloadMipMapLevelPartialRowExt@44` and `_hwcAafOpen` (the kill-switch read and its
  formatter are inlined there). Every other function, 592 of 595 in the C build and 1047 of 1050
  in the asm build, is instruction for instruction the same once addresses are taken out.
- **Exports:** 392, names and ordinals equal to `104fa84`'s build (`../asmglide/glide3x_h5.dll`
  `fc681e11`) in both variants.
- **Imports:** the C variant's are `fc681e11`'s exactly; the asm variant's are the asm track's
  `9f294b84`'s (fork `b11235b`) exactly: the C set + `_setjmp3`, `longjmp`, `signal` (the CPUID
  probe). Every one exported by XP SP3. The kill switch's new read uses the registry calls and
  `_snprintf` the DLL already imported.
- **Instruction sets:** the C variant has no SSE2, MMX, 3DNow! or CPUID; the asm variant's only
  SSE2 instruction is the CPUID-guarded probe (`_check_feature xorpd %xmm0,%xmm0`), never reached
  on the Athlon XP. Its MMX/3DNow! routines are `9f294b84`'s 17, instruction for instruction
  (`cpu_paths_094g.txt`).
- **The capability table:** one `RETRO3DFX_CAPS 1`, 29 markers, every one a whole NUL-delimited
  string that the 3dfx Control Panel's scanner (`ctl_logic.h ctl_caps_collect`) collects.
- **Each track's code in its build:** the overlay's and the AA filters' log formats in both,
  including the kill switch's `UNREADABLE (...)` field and its REFUSED line (absent from the
  `dd7bd26` pair); the TLS64 message for the asm setup, the CPU-PATH line and
  `FX_GLIDE_NO_CPU_EXTENSIONS` in the asm variant only.
- **vcrctl:** `tools/vcrctl.c` has not changed since this exe was built. Rebuilt from this
  branch with the same command line, it differs only in the PE link time and checksum (5 bytes),
  so the exe is kept.

Tests: `tests/native/test_h5_glide_094g.c`, `tests/python/test_h5_glide_094g.py`, the final
review's `tests/python/test_h5_partialrow_texbytes.py`, and the tracks' own tests
(`test_h5_glide_osd.*`, `test_h5_aafilter.c`, `test_h5_glide_aafilter.py`,
`test_h5_partialrow_4bit.c`, `test_h5_lfb_dstalign.py`, `test_h5_glide_asm_*.py`,
`test_vcr_kmd_aafilter.c`, `test_v56k_aa_round*.py`) run against this integration.

## On `.124` (2026-12-16, unattended, 4 chips cfg 5, no AA, ICD 0.1.93 r10 `def82204`)

**Round 1 - the new switches off against the released Glide** (`r1_off/`, `r1_off.log`; cells
`cells_094g_off.json`; `retrogl` lanes = system32's released `0fa2da0a`, `allours` lanes = the 094
C build `d2c099dc` beside the game). Pre- and postflight clean (`preflight_r1.json`,
`postflight_r1.json`). fps:

| cell | released `0fa2da0a` | 094 C `d2c099dc` |
|---|---|---|
| Quake III 1024x768x32 | 121.0 / 121.9 / 122.1 | 121.1 / 121.8 / 121.7 |
| Quake II 1024x768x16 | 173.5 / 173.3 | 173.5 / 173.3 |
| DOOM 3 (`DOOM3_V5.exe`) 640x480x32 | 12.4 | 12.4 |

Identical within noise, as it must be with `FX_GLIDE_OSD*` and `FX_GLIDE_AA_*` unset. After it the
094 C build was installed as system32's `glide3x.dll` (read back `d2c099dc`; the released
`0fa2da0a` saved on the box as `C:\vcr\glide3x_0fa2da0a.dll`) with `vcrctl` `38d545ab` as
`C:\vcr\vcrctl_aaf.exe`.

**asm-vs-C A/B, Quake stage** (`run_ab_094g.sh quake` -> `ab_quake/`, `ab_quake.out`; C = system32
`d2c099dc`, asm = `glide3x_h5_094g_x86_dfc09847.dll` beside the game). Every cell played the whole
demo (Quake II 688 frames, Quake III 1260). fps (`ab_quake/ab_report.txt`):

| cell | C | asm (3DNow! on the Athlon XP) | gain |
|---|---|---|---|
| Quake III 640x480x32 | 145.5 / 145.8 | 146.2 / 148.5 | +1.2 % (beyond the C spread) |
| Quake III 1024x768x32 | 121.7 | 122.4 | +0.6 % (one cell each) |
| Quake III 1024x768x32, profiled | 120.4 | 122.1 | +1.4 % |
| Quake II 640x480x32 | 213.1 / 212.8 | 215.9 / 216.1 | +1.4 % (beyond the C spread) |
| Quake II 1024x768x32 | 173.5 | 174.3 | +0.5 % (one cell each) |

The asm build with `FX_GLIDE_NO_CPU_EXTENSIONS=1` (plain x86 setup): Quake III 640 148.8, Quake II
640 210.3 - so in Quake II the gain is the 3DNow! path's; Quake III's plain-x86 cell is within its
own noise. Profile share (`icdprof`): triangle setup C 7.2 % against asm 3.5 %.

**Matched frames:** Quake III identical (0 pixels). Quake II: **18 pixels differ, by at most 1 LSB**,
all in (571,142)-(584,148), on a small distant model - 17 in one channel and one in two, every
difference +1 in the asm arm. `ab_check.py` then stopped on any differing pixel, so the script
reported `RESULT: PROBLEMS`, ran nothing more on the box and wrote no `ab_quake/STAGE_OK`. The
lead's judgement: an expected rounding difference between the asm arm's 3DNow! code and the C
build, invisible at 8x zoom - not a rendering defect. Both arms compute in single precision (the C
build's floats go through SSE), and which routine moved these pixels has not been traced
(`../asmglide/README.md`, "What proves it worked" item 6).

**`ab_check.py` now says so itself** (same day, after the round): each matched frame is identical,
ROUNDING or a PROBLEM. ROUNDING is the tolerance named `asm-rounding` - every differing pixel within
1 LSB in every channel AND at most 0.05 % of the frame (153 px at 640x480), listed with its count,
largest delta and bbox, not a finding; anything more is a PROBLEM, and `--exact-shots` (or
`AB_EXACT_SHOTS=1` in `run_ab_094g.sh`'s environment) demands identical frames. Why that cap, and
what it cannot tell from rounding: `../asmglide/README.md`, "What proves it worked" item 6. The
stage's last report re-run on a copy of `ab_quake/` (host only, `ab_quake_recheck.out`): Quake II
ROUNDING (18 px, max delta 1, bbox `(571, 142, 585, 149)` - PIL's, right/bottom exclusive, so the
same (571,142)-(584,148) as above), Quake III identical, `RESULT: OK` - every
other line as the round printed it, so the frame was its only PROBLEM
(`tests/python/test_h5_glide_asm_ab_shots.py` re-runs this on every suite run). The round's own
files are unchanged, so there is still no `ab_quake/STAGE_OK`: the DOOM 3 stage needs a quake stage
that passes first (its `STAGE_OK` names the host, the asm DLL and the ICD, and the DOOM 3 stage
refuses any other). A new quake stage moves this `ab_quake/` aside whole, to
`ab_quake.prev-<time>-<pid>` (`run_ab.sh`).

**Still to run (attended):** the overlay round (`cells_094g_osd.json`; someone watches its first
cell), the A/B's DOOM 3 stage (`SUPERVISED=1`), the Quincunx rounds on this build at cfg 7
(`cells_094g_aa.json`), then the landing.

## Rollback

With no Glide program running, copy the saved `0fa2da0a` back over `system32\glide3x.dll` and read
its md5 back. A game-local `glide3x.dll` left beside a game exe shadows system32 - delete it.
