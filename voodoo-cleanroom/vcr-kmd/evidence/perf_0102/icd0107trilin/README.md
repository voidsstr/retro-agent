# ICD 0.1.107: `RETROGL_TRILINEAR=dither` as the default (clean-room lane, 2027-01-02)

**Status: BUILT, NOT GATED.** Only `DRY=1 bash run_step.sh` has run (`dryrun.txt`). Everything below
under "Decision" was written before any run on the box. `gatesum.py` applies those rules, and no run
changes them.

## What changed

The user decided on 2027-01-02 that the chip's LOD dither becomes the default for every GL
`*_MIPMAP_LINEAR` texture. A texture like that gets `GR_MIPMAP_NEAREST_DITHER`, and the context
gets `grEnable(GR_ALLOW_MIPMAP_DITHER)`. Before this change it was opt-in (`RETROGL_TRILINEAR=dither`,
0.1.101-cull3 onward). The cost was measured in perf_1219/trilin: -1.5 % to -8.6 %. The gain is that
the hard mip line goes away.

- **Fork:** `voidsstr/retro3dfx-gl` branch `retro3dfx-0107-trilin`, on 88d45a2 (0.1.106). It has two
  commits:
  - 2a99f6b changes the source.
  - 832dfc1 sets the build tag `[voodoo-cleanroom 0.1.107]`.
- **Source change:** `fxtrilin.h` `fxtri_mode()` now parses with `fxdm_onoff` (on unless an off word)
  where it used `fxdm_offon` (off unless an on word). `FXTRI_DEFAULT` = `FXTRI_DITHER`. The
  `fxcaps.h` marker is `RETROGL_DEFAULT:RETROGL_TRILINEAR=dither`, and the `fxtris.c` initialiser is 1.
- **Opt-out:** `RETROGL_TRILINEAR=0` (or `off`, `no`, `false`) gives 0.1.106's nearest mip level back.
  An unknown value now means the default (dither) and is logged as `[unknown value: dither applies]`.
- **Every function keeps its source line.** `fxtri_mode` is still on line 36 of `fxtrilin.h`, and every
  `.c` file keeps its line count. gcc's `-fprofile-use` checks each function's line checksum as well
  as its cfg checksum. A moved function is `-Werror=coverage-mismatch`. The first PGO build failed on
  exactly that ("source locations for function 'fxtri_mode' have changed").
- **Tests:**
  - `tests/native/test_icd_trilin_default.c` pins the new default, the opt-out and the old default.
  - `tests/native/fxtrilin_pin.h` is a byte copy of the branch's header.
  - `tests/python/test_icd_trilin_default_source.py` reads the branch and checks the header against it.

## The builds (outside git: `~/.retro-fleet/v5-builds/icd0107trilin/`)

Each build is made with `build_0107.sh <mode>`, using gcc 13 and `SOURCE_DATE_EPOCH=1798009680`. The
flags are 0.1.106's: `-O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse`.

| mode | file | md5 | notes |
|---|---|---|---|
| `ref106` | `opengl32_retail_v0.1.106_8b5f1da7.dll` | `8b5f1da7c7a72098219d5c37441ffd48` | 88d45a2 rebuilt, **byte-identical** to the 0.1.106 release, so the recipe and tree are proven |
| `plain` | `opengl32_retail_v0.1.107_82b30ae8.dll` | `82b30ae8acc5d4123d72eee3350b49c2` | 2,940,986 B, every `icdcheck.py` check passes, reproducible (same md5 twice) |
| `pgo` | `opengl32_retail_v0.1.107-pgo124h_db0685a6.dll` | `db0685a67f7ca526e6b4404667665b00` | 3,289,708 B, the same recipe as 5599d4d2 (see below), `[voodoo-cleanroom 0.1.107-pgo124h]` |

**Profile reuse:** gcc ACCEPTED the 0.1.106 profile from .124 (`perf_1223/icd0106pgo/pgo_124.tar.xz`,
145 `.gcda` files) for 0.1.107. It reported 0 coverage mismatches, 0 missing profiles, 0 missing
functions and 0 corrupted counts. The recipe is pgo124h's: `-flto` plus `-fprofile-use` with
`-fprofile-partial-training -fprofile-correction`, hot-bb 1000, and `-flto-partition=one`.

**The caveat:** that profile was trained with nearest-mip as the default. The dither-only branches
never ran during training, so they are laid out cold:
- the two `fxtri_mode_cur == FXTRI_DITHER` blocks in the filter setup (`fxddtex.c`);
- `fxdd.c`'s `grEnable`.

All of these are setup-time code, not per-pixel code, so the effect should be small. The gate measures
it. If it shows up, retrain on .124 under the new default (`perf_1223/icd0106pgo`'s PHASE T with
0.1.107) before shipping a PGO build. The plain build is the fallback.

## The question

Does 0.1.107 (the same PGO recipe, with the new default) do three things on .124?
- Draw the dither on the chip where a game asks for trilinear.
- Cost no more than the measured band there.
- Stay identical to 0.1.106-pgo124h where the default does not apply, and when opted out.

## Arms

- **A** = 0.1.106-pgo124h `5599d4d2`, the ship candidate (perf_1229/deploy0106pgo).
- **B** = 0.1.107-pgo124h `db0685a6`.
- **Z** = B with `RETROGL_TRILINEAR=0`.

B is the PGO build, not the plain one, because A is a PGO build. With the same recipe and the same
profile, the default is the only difference between the two arms.

## The box, before and after

`run_step.sh` refuses unless .124 is in one of two known states:
- **deployed**: system32 glide3x `1a9c053b` (094k) and ICD `5599d4d2`, deploy0106pgo kept.
- **old**: `d2c099dc` (094g) and 0.1.100 `aa5b20e2`, deploy0106pgo rolled back, as on 2026-12-31.

It also refuses if a game-local glide3x is present, if a game is running, or if the CPU clock is below
1950 MHz (`checks/hwmhz.py`). The 2026-12-31 run read 1503 MHz after a cooler failure.

The step never writes system32's Glide. Before each arm, it installs that arm's ICD as the system ICD
and as the Quake II/III `retrogl.dll` (`restore_icd.py --local`). TSE and Counter-Strike draw with the
system ICD. At the end, including from the EXIT trap, it puts the ICD it found back and reads the state
back (`box_state_after.txt`). It takes one clean cfg 5 boot (safe-reboot.py, through the first piece),
holds a deployhold and checks boxbusy.

## Cells (`checks/mkcells.py`, `pieces.txt`, `cells_*.json`)

The rounds run A1, then B, then Z, then A2. A A round runs one timed cell per title. A B round runs
two. Z rounds run on the trilinear cells only.

- **Smoke**: deploy0106pgo's seven titles with the same args.
  - Serious Sam TSE x32 sets its own filtering.
  - RtCW x16 is pinned to `GL_LINEAR_MIPMAP_NEAREST`.
  - Quake III x16 and x32 are bilinear as the bench pins them.
  - Counter-Strike 1.6 x32 is reported only.
  - UT99 Glide x16 loads no ICD. It is the drift control.
  - Quake II x32 uses its default `GL_LINEAR_MIPMAP_NEAREST`.
- **Trilinear**: `r_textureMode=GL_LINEAR_MIPMAP_LINEAR`, perf_1219/trilin's cells:
  - RtCW x16 and x32
  - Quake III x32

**Frames** (trishot.py through xshot.py: demo frozen at frame 300, `GL_LINEAR_MIPMAP_LINEAR`, fbshot
`--clut`, two captures each):
- Quake III x32: q3_A, q3_B, q3_Ar (the control: A again), q3_Z, and q3_Ad (A with `RETROGL_TRILINEAR=dither`).
- RtCW x16: rt_A, rt_B, rt_Ar.

framecmp.py compares them over the rows where each label's own two captures agree. Each piece and each
shot keeps its ICD's `C:\retrogl.log`. That log's `trilinear:` line names the mode that drew.

## Decision (written before the run; `gatesum.py` is the same rules in code)

**PROBLEMS.** Any one of these makes the result INVALID:
- **P1:** a piece has no log, or a timed cell has no fps line.
- **P2:** a row names an ICD other than its arm's, or a Glide other than system32's. A piece with no row
  naming its arm's ICD also counts.
- **P3:** an ICD log (piece or shot) has no `trilinear:` line, or has the wrong one. The right lines are:
  - A, Z, q3_A, q3_Ar, q3_Z, rt_A, rt_Ar: `=0 ... nearest mip level`
  - B, q3_B, q3_Ad, rt_B: `=dither ... LOD dither`
  - An `[unknown value` note always counts as wrong.
- **P4:** a trilinear cell's row does not record `GL_LINEAR_MIPMAP_LINEAR`.
- **P5:** HWPROFILE `cpu.mhz`, or any row's `cpu_mhz`, is below 1950.
- **P6:** UT99 Glide (no ICD) moved more than 3 % between A and B, which means the box drifted.
- **P7:** a frame pair is missing, or a control pair (q3_A/q3_Ar, rt_A/rt_Ar) differs by more than
  1,000 px.

**THE ANSWER.** It only counts when there are no problems. **PASS** needs all six rules:
- **F1** the dither reaches the chip. Quake III x32 A vs B differs by at least 20,000 px, and RtCW x16 A
  vs B by at least 5,000 px. cull3 measured 151,395 and 29,393 on the same frames.
- **F2** the opt-out is 0.1.106's picture. q3_A vs q3_Z differs by at most 1,000 px.
- **F3** 0.1.107's dither is 0.1.106's dither. q3_Ad vs q3_B differs by at most 1,000 px.
- **S1** there is no regression where the default does not apply. On Quake II x32, Quake III x16 and
  x32, and RtCW x16, B's mean is at least A's minimum x 0.99.
- **S2** the dither's cost stays in its band. On RtCW x16 and x32, Quake III x32 trilinear, and TSE,
  B's mean is at least A's mean x 0.90. The cull3 band was -1.5 to -8.6 %.
- **S3** the opt-out costs nothing. On the trilinear cells, Z's mean is at least A's minimum x 0.99.

Counter-Strike's fps is printed, not judged, because its cells climb from run to run. Any failed rule
gives NOT-PASS, with every failed rule named. gatesum.py exits 0 for PASS, 1 for NOT-PASS and 2 for
INVALID.

A PASS means 0.1.107-pgo124h may replace 0.1.106-pgo124h as the ship candidate. Deploying it is a
separate, explicit 3dfx driver change.

## Run

```bash
DRY=1 bash voodoo-cleanroom/vcr-kmd/evidence/perf_0102/icd0107trilin/run_step.sh   # host only
bash voodoo-cleanroom/vcr-kmd/evidence/perf_0102/icd0107trilin/run_step.sh         # the gate, about 3 h, touches .124
```

Run both from the repo root, or any directory inside it. The real run refuses if evidence of an earlier
run is still in this folder. `PGO_ARCHIVE` and `B_DIR` override where A and B are read from.

## Run of 2027-01-02 02:32-04:24: VALID, NOT-PASS

CPU 2004 MHz (`hwprofile.txt`), one clean boot, every piece logged, every row naming its arm's ICD and
system32's 094k Glide, every ICD log carrying the right `trilinear:` line. `.124` was put back on
`5599d4d2` at every site (`box_state_after.txt`: "as found"). Full output: `gatesum.txt`, `run_0102.log`.

| cell | A (A1, A2) | B | B-A | rule | |
|---|---|---|--:|---|---|
| Quake II x32 | 175.3 175.2 | 161.2 161.1 | **-8.05 %** | S1 | **fail** |
| Quake III x16 | 164.4 164.6 | 164.8 159.0 | -1.58 % | S1 | **fail** (one B run) |
| Quake III x32 | 121.3 123.1 | 123.2 123.0 | +0.74 % | S1 | pass |
| RtCW x16 | 102.8 104.5 | 107.7 106.6 | +3.38 % | S1 | pass |
| RtCW x16 trilinear | 91.5 99.3 | 89.0 104.8 | +1.57 % | S2 | pass |
| RtCW x32 trilinear | 67.8 52.2 | 64.5 62.9 | +6.17 % | S2 | pass |
| Quake III x32 trilinear | 139.0 141.2 | 137.1 136.8 | -2.25 % | S2 | pass |
| TSE | 54.3 54.3 | 54.3 54.3 | 0.00 % | S2 | pass |
| Z (opt-out) on the three trilinear cells | | 106.5 104.7 / 68.8 67.3 / 139.4 139.6 | +10.7 / +13.4 / -0.4 % vs A | S3 | pass |
| UT99 Glide (control) | 65.5 65.2 | 65.6 65.8 | +0.54 % | P6 | no drift |

Frames: q3 A/B 146,630 px and rt A/B 29,759 px (F1: the dither reaches the chip); q3 A/Z 0 px (F2: the
opt-out is 0.1.106's picture); q3 Ad/B 0 px (F3: 0.1.107's dither is 0.1.106's dither); controls 12 and 0 px.

**What it means.** The picture half passed outright, and the dither costs nothing measurable in the
RtCW and Quake III trilinear cells. B is within A's spread everywhere there, and RtCW x32 A2 (52.2) is a noisy run,
not a trend. What failed is Quake II x32: both B runs sit 8 % under both A runs. S1 assumed Quake II requests no
trilinear. **It does.** `.124`'s archived `baseq2\config.cfg` has `gl_texturemode "GL_LINEAR_MIPMAP_LINEAR"`,
and the bench sets no texture mode, so Quake II was a trilinear cell. `../q2attrib/` shows the same loss with the
plain builds (P7 vs P6 -6.64 %), so the PGO profile is not the cause. The loss is the dither's cost, inside the
1.5-8.6 % band known before the decision; S2's 0.90 band would have passed it. The verdict stays NOT-PASS, because
these rules do not change after a run. The premise was wrong, not the build. `.124` stays on 0.1.106-pgo124h
until a deploy step, with rules that classify each title by the texture mode it really requests, puts 0.1.107
on it.

## Files

- `build_0107.sh`: the three builds above (`ref106`, `plain`, `pgo`; `PGO_LENIENT=1` is a diagnostic only).
- `icdcheck.py`: perf_1223/icd0106pgo's `pgocheck.py` with a `--version` option.
- `run_step.sh`: the gate.
- `gatesum.py`: the verdict, with `--selftest`.
- `checks/mkcells.py`: the plan, written as `pieces.txt` and `cells_*.json` (`--check`).
- `checks/hwmhz.py`: the CPU clock check.
- `dryrun.txt`: output of the DRY run.
- `MD5SUMS`: the DLLs first (outside git), then this folder's files.
