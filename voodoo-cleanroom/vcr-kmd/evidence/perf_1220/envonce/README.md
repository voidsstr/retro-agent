# h5 Glide ENV-ONCE on the Voodoo 5 6000 (.124): Serious Sam TSE +4.9 % (clean-room lane, 2026-12-20)

**Result.** Serious Sam: The Second Encounter, 1024x768x32, Speed preset, 4 chips with no AA
(cfg 5), one clean boot, the two Glides alternating:

| | run 1 | run 2 | run 3 | mean |
|---|---|---|---|---|
| deployed 0.94g C `d2c099dc` (system32) | 49.4 | 49.6 | 49.5 | **49.5** |
| ENV-ONCE `539da38f` (beside `Bin\SeriousSam.exe`) | 52.0 | 51.9 | 51.9 | **51.9** |

That is **+4.9 %**, and the arms do not overlap: each spreads 0.2 fps. The warm-up before them read
48.2, and a profiled ENV-ONCE run after them 51.4. Every run played the demo's full 166.1 s. The
deployed Glide drew 8,210-8,237 frames; ENV-ONCE drew 8,624-8,637.

## What it changes

3dfx's `hwcSLIReadEnable` and `hwcSLIReadDisable` (minihwc.c) began with
`GETENV("FX_GLIDE_A0_READ_ABORT")`. In our h5 Glide that is `hwcGetenv`: `getenv`, then a registry
open, query and close under HKCU, and again under HKLM. `grLfbLock`/`grLfbUnlock` call the two
toggles around every READ lock on a board in SLI, four calls per lock and unlock. TSE reads depth
back for its lens flares several times a frame. The stack profile in [`../stkprof/`](../stkprof/README.md)
put **4.9 % of the frame** under `hwcGetenv`.

The fix reads the variable once per process:

```c
static int hwcSliReadAbortState = -1;            /* -1 = not read yet */

static FxBool
hwcSliReadAbort(void)
{
  if (hwcSliReadAbortState < 0)
    hwcSliReadAbortState = (GETENV("FX_GLIDE_A0_READ_ABORT") != NULL) ? 1 : 0;
  return hwcSliReadAbortState ? FXTRUE : FXFALSE;
}
```

Both toggles call it in place of their `GETENV`. Nothing on the fleet sets the variable: the ICD's
`_putenv` defaults are `FX_GLIDE_SWAPINTERVAL`, `SST_SWAP_EN_WAIT_ON_VIDSYNC` and
`FX_GLIDE_SWAPPENDINGCOUNT`, and neither vcr-kmd nor any script sets it. The behaviour differs only
for a process that sets it after its first LFB read lock. The trace switches beside the toggles
already use the same read-once pattern (`hwcTraceCfgState`).

## Built from

[`BUILT_FROM`](BUILT_FROM): fork `voidsstr/retro3dfx-glide` branch `retro3dfx-094g-envcache`
commit `7283c45`, on the deployed 0.94g `cc72588f`. The commit changes `glide3x/h5/minihwc/minihwc.c`
only.

- **C build:** `glide3x_h5_094g_envonce_c_539da38f.dll`, the one measured.
- **asm build:** `glide3x_h5_094g_envonce_x86_16e19a40.dll`, built and not run.
- Neither DLL is committed. [`MD5SUMS`](MD5SUMS) names both.

**The build reproduces the deployed one.** `cc72588f` rebuilt unchanged at the same path equals
`d2c099dc` except for the image base. `build-stack.sh` links with `--enable-auto-image-base`, which
derives the base from the output path: here 0x6a0c0000, where the deployed DLL has 0x6e440000. All
6,309 HIGHLOW relocations differ by exactly that delta. The only other differing bytes are the
export timestamp, the `.debug_*` sections and the COFF symbols past the last section. The candidate
was built at the same path.

## Checked off the box

`tests/python/test_h5_glide_envonce.py` (5):

- The source, both ways: `cc72588f` reads the variable on every call and `7283c45` through the
  helper.
- The commit changes only that: its removed lines are exactly the two `GETENV` lines.
- The helper itself, extracted and run natively: 1,000 calls make 1 `GETENV`, and the result is
  0 unset and 1 set.
- The built DLLs (`objdump`): on the toggles' entry path `d2c099dc` calls `_hwcGetenv`; `539da38f`
  calls it only behind a `js` on the not-read-yet state.

## The profile (`tse_bstk`: ENV-ONCE + the stack-profiler ICD)

[`prof_tse_envonce.report.txt`](prof_tse_envonce.report.txt) covers the demo's frames
(`--frames steady:60`: 8,533 frames, 165.0 s, 51.7 fps). The comparison is with the deployed
Glide's profile in `../stkprof/`:

| | deployed `d2c099dc` | ENV-ONCE `539da38f` |
|---|---|---|
| `hwcGetenv` on the sample's path | 4.88 % | **0.00 %** |
| `ntdll.dll` | 6.1 % | 1.7 % |
| system calls `ZwOpenKey` / `ZwQueryValueKey` / `ZwClose` | 2.8 / 0.6 / 0.7 % | - / - / 0.04 % |
| `grFinish` on the path | 4.70 % | 5.62 % |
| `__grSstStatus` on the path | 6.08 % | 7.04 % |

The profile confirms which Glide the game loaded. Its module list has
`C:\Games\SeriousSamSecondEncounter\Bin\glide3x.dll` at 0x6a0c0000, the candidate's base; the
deployed Glide's profile has system32's at 0x6e440000.

`grFinish` and its status polls grew by about a point each. The LFB read lock still drains the
pipeline before it reads, and the CPU now reaches that drain sooner and waits there for a board whose
work has not changed. So the fps gain is the registry time less that extra wait.

**What is left in our Glide's OS time: `kernel32 for glide3x` 1.4 %.** That is `TlsGetValue` in
`GR_DCL_GC` on every entry point, and TLSFAST (`../tlsfast/`) removes it. The two are combined in
[`../glide094h/`](../glide094h/README.md).

## The harness bug this found

On every TSE `+ours` row, `v56k_bench.py` named the Glide `<root>\glide3x.dll` with md5 `-`,
although it staged the copy in `Bin\`, beside the exe, where the game loads it. Each row's engine
column did carry the staged md5, so the measurements stand, but the provenance column named a file
that was not there. Fixed in `title_driver_paths` (a title's `local_glide_dir`). Test:
`test_v56k_bench.py::test_a_title_whose_exe_sits_below_its_root_names_the_glide_it_stages`.

## The box

One clean cfg 5 boot through `v56k_aa_round.py`, with the stack-profiler ICD `c5d20c52` as the
system ICD for the round. The run's own checks afterwards:

- ICD `aa5b20e2` back as the system ICD;
- system32 Glide `d2c099dc`;
- no game-local Glide anywhere, `Bin\` included ([`tse_local_glide_after.txt`](tse_local_glide_after.txt));
- [`box_state_after.txt`](box_state_after.txt): as found.

`.124` was then shut down at the user's request to let it cool.

## Status

A candidate, not deployed; it ships inside 094h if 094h is adopted. That decision is the user's.

## Files

| file | what |
|---|---|
| `run_envonce.sh`, `cells_envonce.json`, `run_envonce.log`, `round.log`, `round/` | the run |
| `box_state_before.txt`, `box_state_after.txt`, `tse_local_glide_after.txt` | the box before and after |
| `prof_tse_envonce.txt`, `prof_tse_envonce.txt.stk.xz`, `prof_tse_envonce.flat.txt`, `prof_tse_envonce.report.txt` | the profiled run (the `.stk` is 7.7 MB raw; `icdprof.py` reads the `.xz`) |
| `BUILT_FROM`, `MD5SUMS` | the candidates' source and hashes (the DLLs are not committed) |
