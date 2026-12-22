# ICD 0.1.105 release on `.124` - BUILT; gate written and dry-run, NOT RUN (2026-12-22, clean-room lane)

**0.1.105 is 0.1.104 with the three candidates that passed or were proven on the host since: TEXROUND,
D3PALSSE and COMPACT2.** Each has its own switch, on by default. The DLL is built and checked on the host.
The `.124` gate that decides whether it replaces 0.1.100/0.1.104 is in this folder, validated without
the box, and has not run. **Nothing here is measured on hardware yet.**

## What 0.1.105 is

| switch (on unless `0` or an off word) | what it does | evidence for the candidate | fork sources |
|---|---|---|---|
| `RETROGL_TEXROUND` | a 16-bit texel (565/4444/1555) is stored as the code nearest its source under the TMU's MSB replication, not truncated | [`../icd0105tr`](../icd0105tr/README.md): gate PASSED - Quake III's 16-bit-texture frames 2.1-3.3 dB closer to the 32-bit-texture reference, equal speed | `54b8096` (its tag `088f007` not used) |
| `RETROGL_D3PALSSE` | DOOM 3's DOT3 palettes built four entries at a time with SSE1/MMX, bit-exact to `fxd3pal.h`; only where CPUID reports SSE | [`../icd0105_d3sse`](../icd0105_d3sse/README.md): gate PASSED - DOOM 3 640x480x32 +0.69 %, faster in every cell; palette code 1.52 % -> 0.71 % of the samples; 627,045 of 746,857 palettes built with SSE | `23cec7e` (its tag `3e1020c` not used) |
| `RETROGL_COMPACT2` | `glDrawElements` compaction in fewer passes, the same draws byte for byte | [`../icd0105_compact2`](../icd0105_compact2/README.md): host proof only (model-checked counters, real-Mesa streams against 0.1.104's); **never run on the card** | `a3ae636`, `e4ab146`, `75bdf70` (its tag `472d311` not used) |

`retro3dfx-0105-xstrips` is **not** in the release.

## The fork: `voidsstr/retro3dfx-gl` branch `retro3dfx-0105` (local clone only, NOT pushed)

On `origin/retro3dfx-0104` `372aa8a` (0.1.104), worktree `voodoo-cleanroom/build/cand-0105/build/retro3dfx-gl`
(gitignored), source commits only, no candidate build tag:

| commit | what |
|---|---|
| `13a3694` | merge `54b8096` (TEXROUND sources) |
| `a9981a0` | merge `23cec7e` (D3PALSSE sources) |
| `fe42fab` | merge `e4ab146` (COMPACT2 `a3ae636` + `e4ab146`) |
| `f2bf8de` | cherry-pick of `75bdf70` (COMPACT2's counter of thrown-away numberings; it sits on the candidate's tag, so it could not be merged without the tag). Same `git patch-id` as `75bdf70` |
| `01a3850` | the three switches declared in `fxcaps.h` (`RETROGL_CAP:<VAR>=0`, `=1`, `DEFAULT=1`), as the candidates read them |
| `b42ed8d` | the 0.1.105 build tag (only `fxdd.c`'s tag line: `[voodoo-cleanroom 0.1.105]`) |

`retro3dfx-0105-compact2` (`a3ae636`..`75bdf70`) is not on `origin` either. Push both when 0.1.105 is deployed.

## The build

- **`opengl32_retail_v0.1.105_a73eb2b5.dll`**: md5 `a73eb2b53d134e16d83e492016f6dbf2`, 2,940,243 B, from
  the release worktree with the retail build script, no `DRVSUFFIX` (543 compiler warnings). It is not
  committed and lives on the dev host only (`MD5SUMS`).
- **Imports: identical to 0.1.104's** (`objdump -p`): 195 entries - GDI32 17, glide3x 67, KERNEL32 43,
  msvcrt 52, USER32 16.
- **No SSE2** (`objdump -d`, both DLLs): 0 instructions, so `.124`'s Athlon XP (SSE1 + 3DNow!, no SSE2) can
  run it. New SIMD is SSE1/MMX only: `prefetcht0` 1 -> 5, `cvttps2pi` 0 -> 6, `cvtpi2ps` 0 -> 2,
  `packssdw` 0 -> 2, `punpcklwd` 0 -> 2, `emms` 5 -> 7, `addps` +7, `mulps` +10, `shufps` +11.
- **Each candidate's hot functions are machine-code identical to that candidate's own DLL**
  (`d5f799ba`, `68ab24f1`, `aef9f5ec`): the release runs the code each candidate was judged on.

## Host tests

- **New: `tests/python/test_icd_0105_release_source.py`** (12 tests). It checks:
  - the release branch's history, and that its tree equals the three candidates' sources merged over 0.1.104;
  - the switches commit and the tag commit touch only what they say;
  - the DLL names 0.1.105 and declares the three switches;
  - imports equal 0.1.104's, and no SSE2 (with a classifier self-check);
  - the candidates' functions are byte-identical to their DLLs;
  - `MD5SUMS`.
- **Edited: `tests/python/test_icd_caps_source.py`**: three `PARSERS` rows (TEXROUND and COMPACT2 through
  `fxdm_onoff`; D3PALSSE through `fxd3s_mode` in `fxd3psse.h`).
- **With the clones as they are now** (`tests/run_all.sh`'s compile line, `pytest -p no:cacheprovider`):
  - native `tests/native/test_icd_*.c`: 19 of 19;
  - `tests/python/test_icd*.py`: 809 passed, 1 skipped. The skip is the main-tree pending-pin check, which
    a worktree cannot make.
- **Pointed at the release worktree**, where a test supports it:
  - native: 19 of 19;
  - Python: 796 passed, 1 failed, 1 skipped (run before the new file existed). The failure is
    `test_the_pin_is_the_forks_fxcaps_byte_for_byte`: `tests/native/fxcaps_pin.h` is still 0.1.104's.
  - With the release's `fxcaps.h` as the pin (simulated in scratch): the caps and panel tests read
    112 passed, 1 skipped, and native `test_3dfxctl_logic` 39 of 39.
- **The candidates' own tests pass against the release tree.** One caveat: `test_icd_compact2_source.py` and
  `test_icd_compact2_real_mesa.py` read COMPACT2 from its candidate branch in the shared object store, not
  from `retro3dfx-0105`.
- **Mutation checks (each planted in a scratch copy, seen to fail, restored):**
  - the `PARSERS` rows: 5 mutants (a wrong value, a missing DEFAULT, a renamed reader, a missing row, a
    misspelt word);
  - the new test's history checks, against 9 planted fork chains: the candidate tag merged instead of its
    sources, an evil merge, a switches commit that touches `fxapi.c`, a dropped `DEFAULT` marker, a tag
    commit that touches `fxsetup.c`, XSTRIPS merged, the picked counter commit changed by whitespace and
    by one token - each fails 2 to 4 of the 12 tests. The control is the same chain re-made with
    identical trees and new SHAs: only the commit-identity test fails, as it must;
  - the new test's DLL checks: 8 mutants - the TEXROUND and COMPACT2 candidate DLLs and 0.1.104's in place
    of the release, one SSE2 opcode (`movss` -> `movsd`), one renamed import, a file name without its md5,
    and an `MD5SUMS` that is wrong or does not name the DLL.

## The gate (`run_gate.sh`; verdict `gatesum.py` -> `summary.txt`)

**What it does:**
- **Before:** checks every DLL's md5 and the box's starting state (`box_state.py`, `local_glides.py`).
  Expected: system ICD and the games' `retrogl.dll` 0.1.100 `aa5b20e2`, system32 Glide 094g `d2c099dc`, no
  game-local Glide. These are the script's three `FOUND_*` values.
- **Boot:** holds autodeploy for 240 min, then takes ONE clean cfg 5 boot through `v56k_aa_round.py`.
- **Arms:** our h5 Glide 094i `877684c2` beside every game (`V56K_CLEANROOM_GLIDE`).
  - r: 0.1.105 as built;
  - c: r with `RETROGL_COMPACT2=0`;
  - t: r with `RETROGL_TEXROUND=0`;
  - o: 0.1.104 `c8a1f86d`.
- **Order:** the bench stages one ICD per process, so the arms alternate by round, r o r, A B B A per title.
- **After:** puts the box back exactly as found, at the end and from the EXIT trap:
  - every 094i copy it left beside a game is removed;
  - `restore_icd.py --local` puts back `FOUND_DLL`;
  - `box_state.py` and `local_glides.py` read the box afterwards.

| step | what | cells |
|---|---|---|
| 1 | Quake III 1024x768 16 and 32 bpp (compression off), Quake II 1024x768x32, RtCW 1024x768x16 (each timed run with frame records: demo-body fps) | `main_105a` (the boot), `main_104`, `main_105b`: 4 r + 4 o per title |
| 2 | Quake III pictures, frame 300 frozen, no HUD, `vcrctl fbshot --clut` x2 (`trishot.py`) | r32 o32 o32b r32b, r16 o16 t16 t16b o16b r16b |
| 3 | DOOM 3 640x480x32, `image_useNormalCompression 1`, ~5 min a run | `doom3_105a` (r1 c1), `doom3_104` (o1 o2), `doom3_105b` (c2 r2, then `d3_proof`: untimed, profiled, so DOOM 3 gets 60 s to exit and the ICD's totals reach the log) |
| 4 | DOOM 3 frames, COMPACT2 on vs off: seven screenshots of `demo1` a run (`d3frames.py` = `d3shots_tl.py` writing here) | on1 off1 off2 on2 |
| 5 | CS 1.6 and Serious Sam TSE 1024x768x32 through the SYSTEM ICD (`restore_icd.py` before each round). CS warms up 3-4 times a round (its fps climbs with run order) | `sys_105a`, `sys_104`, `sys_105b`: CS 4 r + 4 o, TSE 2 + 2 |

C:\retrogl.log is cleared before, and fetched after, every round, every shot and every frame run.

About 2.6 h:

| step | minutes |
|---|---|
| boot | 5 |
| main rounds | 30 |
| shots | 12 |
| DOOM 3 speed | 50 |
| DOOM 3 frames | 16 |
| CS + TSE | 40 |
| restore | 2 |

A round that does not finish ends the gate, which then restores the box.

**Criteria.** One PASS / FAIL / NO VERDICT line each. The exact rules are in `gatesum.py`'s docstring.
- **speed, per title:** mean(r) / mean(o) - 1 >= -noise, where noise is the larger arm spread.
  - RtCW uses demo-body fps.
  - A CS round still warming up gives NO VERDICT.
- **doom3 pairs:** r faster than its c partner in both rounds.
- **cells:** each cell ran on its arm's ICD md5 and on 094i, and its game log names the right build.
- **icd log:** each process's switch lines are its arm's.
  - Main and DOOM 3 rounds keep only their last process, because those lanes delete the log each run.
  - CS and TSE keep every process, matched by exe.
- **pictures**, judged in rows against the frame's measured run-to-run noise of 3 rows
  (`../../perf_1220/trilist`):
  - 32 bpp: r = o;
  - 16 bpp: r != o (the positive control);
  - 16 bpp: t = o;
  - a repeat beyond the noise gives NO VERDICT, never a wider allowance.
- **doom3 frames:** a frame both arms repeat exactly must be identical across them.
  - "Beyond spread" on a drifting frame is listed to look at, not a FAIL. With two runs per arm it
    happens about 2 times in 3 with nothing changed.
  - No repeating frame gives NO VERDICT, which does not fail the gate.
- **doom3 exit** (informational): `d3_proof`'s `compact2 totals` and `d3palsse totals` lines.
- **box restored.**

The gate PASSES only when every deciding criterion is PASS.

**Validated without the box (2026-12-22):**
- `bash -n run_gate.sh`.
- `gatesum.py --plan`: PLAN OK, 9 rounds, 79 cells.
- `v56k_aa_round.py --dry-run` on all nine cells files: rc 0 each; the bench argv was read.
- The six lanes instantiated on the host.
- The bench reads both DLLs' versions, and its downgrade guard needs `V56K_ALLOW_ICD_DOWNGRADE=1` exactly
  where the script sets it.
- `gatesum.py` was run on 17 synthetic gate folders built from real formats (the rtmodes runs' frame
  records and game lines, the hardware ICD log lines):
  - **all good:** PASS;
  - **12 planted faults, each NOT PASSED on the right criterion:**
    - Quake III 3 % slower;
    - a DOOM 3 pair not faster;
    - CS still climbing;
    - a wrong `icd_md5`;
    - switch lines in a 0.1.104 block;
    - an extra `hl.exe`;
    - 10 changed rows at 32 bpp;
    - TEXROUND moving 0 rows;
    - TEXROUND moving only 2 rows;
    - a t shot that is really r;
    - a DOOM 3 frame changed in one arm;
    - the box not restored;
  - **4 tolerated cases that pass:**
    - 2 noise rows;
    - DOOM 3 frames that never repeat;
    - RtCW without frame records (falls back to the game's fps);
    - `d3_proof` killed by force.

## Expected before the run (written 2026-12-22, before any cell ran)

- **Quake III 16/32, Quake II, CS 1.6: equal within noise.** TEXROUND acts only while textures load.
  D3PALSSE runs only in DOOM 3. COMPACT2 never acts in Quake III: every Quake III ICD log so far reads
  `0 gathered`.
- **RtCW 16 bpp:** equal within about 1 % (demo-body fps); COMPACT2 may help it a little.
- **TSE:** equal, or COMPACT2 slightly faster.
- **DOOM 3:** r faster than o (D3PALSSE alone measured +0.69 %) and r faster than c in both pairs.
  - COMPACT2 targets the 8.1 % of DOOM 3's samples in `tnl_compact_drawelements` (`../d3stk`). Its gain on
    the card is unknown.
  - DOOM 3's run spread was 0.11-0.28 % in the d3sse gate. **If COMPACT2's real gain is below that, the
    pairs criterion is a coin toss per pair and will fail about 3 times in 4.**
- **Pictures:**
  - 32 bpp r = o, within 3 rows. 32-bit textures reach no 16-bit packer. This is an expectation, not
    something a gate has shown: the texround gate's "32 bpp" was the framebuffer over 16-bit textures.
  - 16 bpp r != o in hundreds of rows. The texround gate measured 18 % of the pixels.
  - t16 = o16.
- **DOOM 3 frames:** frames 5 and 6 (1800 and 2100 of `demo1`) repeat exactly, as in the trilist gate, and
  are identical across the arms. Frames 0 and 2 (300 and 900) may repeat too, as in perf_1217's reference.
  The rest drift.

## Open

- **The gate has not run.** Speed and pixels on the card are unproven, and COMPACT2 has never run on the
  card.
- **The box's baseline must match the `FOUND_*` values when the gate runs.** A queue step that deploys
  0.1.104 first would leave a different state, and the precheck would then refuse to start. Before running,
  set `FOUND_DLL`/`FOUND_ICD`/`FOUND_GLIDE` to the baseline the box really has.
- **The Quake III and Quake II timed cells' switch lines are proven only through their ICD md5.** Their
  lanes delete C:\retrogl.log every run, so only the round's last process (an RtCW cell) is read. The
  shots' own logs cover Quake III.
- **The exit totals need a clean exit.** A `d3_proof` closed by force gives NO VERDICT there, which does
  not decide the gate.
- **The pin moves with the push.** `fxcaps_pin.h` should become the release's `fxcaps.h`, and
  `PENDING_ICD_PIN_REF` should become `origin/retro3dfx-0105`, only once `retro3dfx-0105` is on `origin`.
  Until then the q2once clone (at `088f007`, not an ancestor of the release) cannot judge the release's pin.

## Files

**The gate:**
- `run_gate.sh`;
- `cells_{main,doom3,sys}_{105a,104,105b}.json`;
- `gatebox.py`: profiles and game-local Glides, on the box;
- `d3frames.py`;
- `gatesum.py`.

**The build:**
- `opengl32_retail_v0.1.105_a73eb2b5.dll`, not committed;
- `MD5SUMS`.

**Written by the gate when it runs:**
- `round_*/`, `round_*.log`;
- `icdlog_*.log`;
- `prof/`, `prof_*.txt`;
- `shots/`, `trishot_*.log`, `framecmp.txt`;
- `shots_d3/`, `d3frames_*.log`, `cmp_d3.txt`;
- `box_state_{before,after}.txt`, `local_glides_{before,after}.txt`, `glides_after.txt`;
- `gatesum.log`, `summary.txt`.
