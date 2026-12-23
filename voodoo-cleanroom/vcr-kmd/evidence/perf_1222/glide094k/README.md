# h5 Glide 094k: the H9 fix (PARTIALROW-32BIT). Gate RAN 2026-12-22 21:57-23:25: PASSED - no title slower, every cell on its arm, the box put back

**Lane:** clean-room (`voodoo-cleanroom/`), the Voodoo 5 6000 on `.124`. This is **not** the vintage `retro-3dfx` Glide.
**Status:** the gate ran in the `.124` queue (`../../perf_1221/QUEUE.txt`) and passed ([Result](#result-2026-12-22-2325)). 094k can replace 094i wherever 094i would go (deploy0104 is still held for your decision).
**Revised after an adversarial review (2026-12-22):** the gate now takes its game-local Glides away itself, and `q2_dynamic.py` reads Quake II's multitexture path. The design's stated reason is corrected. See [After the review](#after-the-review). The fork and the DLLs did not change.

## Result (2026-12-22 23:25)

One clean cfg 5 boot (4 chips, no AA), rounds i k i: 094i (`877684c2`) / 094k (`1a9c053b`) / 094i, each beside the game,
over ICD 0.1.100 (`aa5b20e2`). `ab_summary.txt` has every cell. **CHECKS: every cell ran and loaded its round's
Glide** (TSE's `+ours` lane by the bench's staged-file record, as designed).

| title | 094i (i1-i4) | 094k (k1-k4) | k/i | pairs k>i |
|---|---|---|---|---|
| Quake II 1024x768x32 | 171.7 172.0 172.1 172.1 | 172.0 172.6 171.6 171.9 | +0.03 % | 2/4 |
| Quake III 1024x768x16 | 153.2 152.9 154.1 153.9 | 154.1 153.8 153.7 154.2 | +0.28 % | 3/4 |
| RtCW 1024x768x16 | 101.1 100.0 98.9 103.7 | 103.4 102.5 103.5 103.5 | +2.28 % (094i's own runs spread 4.8 %) | 3/4 |
| Serious Sam TSE 1024x768x32 | 52.4 52.2 | 52.4 52.5 | +0.29 % | 1/2 |
| DOOM 3 640x480x32 | 12.267 12.253 | 12.232 12.225 | **-0.26 %** from frames/seconds (`ab_summary` shows -0.81 % from the one-decimal fps); the warm-ups alone span 12.225-12.281 | 0/2 |

- **No title is slower beyond its runs' own spread.** H9 changes only 32-bit row patches of exactly two dwords,
  which a timedemo sends rarely. No speed change was expected, and none is seen.
- **Quake II frames: identical** (`cmp_q2.txt`: 0.000 % cross; `q2diff.txt`: no pixel differs across the arms where
  each arm's three runs agree; 36 px are unstable run to run). Every Quake II run took the multitexture path, so
  each lightmap re-upload is a surface rectangle, H9's path (`q2_console.txt`).
  - The last frame of `demo1` holds no texel H9 changes. As the design said, identical frames do not show H9 is
    absent. The fix is proven on the TRUE `gtexdl.c` code in the host harness below.
- **The box:** no game-local Glide before or after, the system ICD and system32's Glide as found
  (`box_state_after.txt`: BOX STATE: as found).
- **Forced closes:** DOOM 3 was force-killed after all 7 of its runs and TSE after 4 of 7 (the bench's 10 s
  allowance; the bench on master now gives DOOM 3 60 s). RtCW in the rounds after those kills was not slower.
  That bears on the Counter-Strike slowdown after a forced kill (retro-3dfx FINDINGS 2026-12-22 21:15 and 23:40).

## What 094k is

| | |
|---|---|
| base | **094i**: fork `voidsstr/retro3dfx-glide` branch `retro3dfx-094i` `2b5366c`. Its DLLs are C `877684c2` and asm `12dc3edb`, and deploy0104 is about to adopt it. `.124`'s system32 still holds 094g `d2c099dc` |
| change | **one commit**, `83a06f2`, on local branch **`retro3dfx-094k-h9`** (not pushed): `gtexdl.c` +4 lines, `h5partialrow.h` +38 lines. 094j (COPYPLAN, not adopted) is **not** in it |
| build | `build-stack.sh --h5-only` from `voodoo-cleanroom/build/cand-h9/`, mingw gcc-13, the same flags as 094i. Warnings: 48 C + 47 asm = 95, the same count as 094i's build. Nothing tracked was dirtied apart from the binary `glide.res`, which was put back. No build-tag commit was needed: 094i's branch has none either |

| DLL (this folder) | md5 | bytes | what |
|---|---|---|---|
| `glide3x_h5_094k_c_1a9c053b.dll` | `1a9c053b882edd6bbd012b5e774d1a4d` | 1,111,933 | the C triangle-setup build; **the gate's candidate** (094i's gate measured `877684c2`, also a C build) |
| `glide3x_h5_094k_x86_9b869ed6.dll` | `9b869ed6ed414840265b4b14354d0ea5` | 1,175,022 | the asm (`USE_X86`, 3DNow!/MMX) build of the same source; it carries the same fix |

**Checks** (`checks/`):
- **Functions** (`fndiff_c.txt`, `fndiff_x86.txt`): 596 vs 596 (C) and 1050 vs 1050 (asm) against 094i. Exactly ONE function changed: `_grTexDownloadMipMapLevelPartialRowExt@44`, 449 -> 456 instructions.
- **Exports and imports** (`dllcheck_c.txt`, `dllcheck_x86.txt`): RESULT OK. Each build has 392 exports, and every import is present on XP SP3. Running `objdump -p` gives the same import list as 094i: 105 entries for C (against `877684c2`) and 108 for asm (against `12dc3edb`). No new dependency.
- **SSE2**: none in the C build. The asm build has one SSE2 instruction, the CPUID probe's `xorpd` in `_check_feature`, which 094i also has. The Athlon XP 2400+ has SSE1 and 3DNow!, no SSE2.

## H9, and the fix

`grTexDownloadMipMapLevelPartialRowExt` (`gtexdl.c`) aligns `min_s` down to an even texel at 32 bpp and rounds a width above one up to even. It then picks the download routine's column as `widthSel = width >> 1`.

A 32-bit row patch can be **two texels wide after that alignment**: either two texels at an even `s`, or ONE texel at an odd `s`, which gets aligned down to `s - 1`. Such a patch went to **column 1**. In every table (C, 3DNow!, MMX, SSE2), column 1 is `_grTexDownload_Default_32_1`, which writes **one dword**. So the second texel was never sent. For an odd-`s` single texel, the second texel is the very one the caller changed. 8-bit and 16-bit rows are not affected.

Our MesaFX ICD sends every `glTexSubImage2D` patch narrower than its level this way, one row per call (`fxtexman.c` `fxTMReloadSubRect`, ICD 0.1.74+, behind `RETRO3DFX_PARTIALROW`). Those 32-bit textures include Quake II's lightmaps (internal format 3 maps to ARGB8888 through TEXFMT), whose dynamic updates are such patches.

**The fix** is `h5partialrow.h` `h5PartialRow32WidthSel()`, called right after the H10 rule. A 32-bit row of exactly two dwords (`formatSel == 3 && max_s == 2`) goes to **column 2**. That is the column the whole-level download (`grTexDownloadMipmapLevelPartial`) already uses for a 2-wide 32-bit level:
- the C table gives `_grTexDownload_Default_32_WideS`: one packet-5 of two dwords at the row's address, byte masks 0;
- the 3DNow!/MMX tables give `_grTexDownload_3DNow_MMX` / `_MMX`: two dwords per step, so one step. 094i already calls these with `max_s = 2` for 4-texel 16-bit rows.

Every other row keeps its column. Because the rule only changes a column of the dispatch table, a lost context still reaches the null routine. The `texBytes` counter (H12) is unchanged, since it already counted 2 dwords for these rows.

The C and asm builds of 094k both send two dwords for an H9 row, so they draw the same frames.

## Tests (new, in the retro-agent tree, uncommitted)

| file | what | result |
|---|---|---|
| `tests/native/h5partialrow_h9_pin.h` | byte-identical copy of `83a06f2`'s `h5partialrow.h` (md5 `b4e2a53f`) | - |
| `tests/native/test_h5_partialrow_32bit.c` | model of the selection plus the proc tables. Asserts the fixed AND the 094i behaviour; exhaustive for level widths 1..256 and for every 1-texel patch up to 2048 | **6/6** |
| `tests/native/harness/h5_partialrow_32bit.c` | the **TRUE** `gtexdl.c` / `xtexdl_def.c` / `gpci.c` code, compiled against a simulated texture memory and packet FIFO (both the fix commit and 094i) | **PASSED, 0 failures** |
| `tests/python/test_h5_partialrow_32bit.py` | builds and runs that harness from the fork clone. Checks the pin against the commit, that the fix is one call plus one header function, the asm tables and routine, and the reports | **14 passed** |

The harness runs 235,090 row patches per depth (8, 16 and 32 bpp).
- **094i:** 10,239 rows miss a texel. 10,230 of them are H9 rows (all 10,230 H9 rows miss one), 9 are the tiny rows listed below, and none is anything else.
- **094k:** every texel of every row lands, except the same 9 tiny rows.
- **Witness:** a 1-texel patch at s=5, t=3 of a 128-wide level. 094k sends 1 packet of 2 dwords at +0x610, so texel 5 is sent. 094i sends 1 packet of 1 dword, so texel 5 stays stale.

**The whole h5 suite still passes with the clones as they are:**
- the 9 native `tests/native/test_h5_*.c` files: 140/140, no compiler warnings (aafilter 31, glide_094g 5, glide_guards 19, glide_hsr 23, glide_osd 31, partialrow_32bit 6, partialrow_4bit 6, sliaa_tuple 13, tlsfast 6);
- `python3 -m pytest tests/python/test_h5*.py tests/python/test_glide*.py -p no:cacheprovider`: **563 passed, 76 skipped, 0 failed.** The skips were already there: they are clone-branch skips (hsr 33, osd 29, 094g 10, and 4 others).

The existing `known_bug_h9_*` tests in `tests/native/test_h5_partialrow_4bit.c` are **left as they are**. They pin the H9 behaviour of the builds that ship today, and should change only once 094k is the shipped build.

**Mutation checks** (`checks/mutate.py`, `checks/mutate.log`). Each mutation was planted in a scratch copy, the tests were run, and the copy was thrown away. Every mutation was caught, and both controls pass.

| mutation | native fails | python fails |
|---|---|---|
| control (no change) | 0 | 0 of 11 |
| the rule removed (094i) | 6 | the fix call removed: 4; the header rule removed: 5 |
| the rule on `max_s == 1` | 6 | 6 |
| the rule picks column 3 | 5 | 2 (column 3 is the same routine in the built tables; the source pin catches it) |
| the rule on 16 bpp | 6 | - |
| the rule on `max_s <= 2` | 4 | - |
| `32_WideS` sends t0 twice | - | 3 |
| the C table's column 2 = `32_1` | - | 4 |
| the 3DNow! table's column 2 = `32_1` | - | 1 |
| the asm routine steps 4 bytes | - | 1 |
| the 16_2 start "fixed" (pins the report below) | - | 1 |
| one byte of the pin changed | - | 1 |

## The rest of README section 16.1 (the H table) against 094i

Every entry other than H9 is **already fixed in 094i**. Each fixing commit was checked with `git merge-base --is-ancestor <c> 2b5366c`.
- **H1-H7:** `839143c`. Its message names all seven; H3 is the "map" guard.
- **H8:** TLS64-GUARD, `383140a`/`d3281cd`, via the asm-104fa84 merge. It has been in the deployed **094g `cc72588`** too, so the README row's "OPEN in the deployed `104fa84`" is out of date.
  - With no TLS index, `initThreadStorage` sets `num_sst = 0`.
  - The asm build also does so for an index >= 64.
  - `grGlideInit` returns before `_grResetTriStats` when no board is left.
  - 094i's TLSFAST takes its TEB read only on NT with an index < 64 (`h5tlsfast.h` `h5tls_fast_ok`). TLS_OUT_OF_INDEXES and >= 64 go through `TlsGetValue`.
  - The tests that cover this: `test_h5_glide_tlsfast.py`, `test_h5_tlsfast.c` and `test_h5_glide_asm_build.py`.
- **H10:** `14c8192` + `7af6bd5`.
- **H11:** `b11235b`.
- **H12:** `57fed0a`.
- **H13:** `db99bd6`.
- **H14:** `af8d5ce`.
- **G3:** `694e2e3`.

**The asm line.** `retro3dfx-asm-104fa84`, its origin `57fed0a` and the local `b11235b` are all ancestors of 094i. `gtexdl.c` and `h5partialrow.h` are byte-identical in `2b5366c` and `origin/retro3dfx-asm-104fa84`, so `83a06f2` cherry-picks onto the asm line unchanged. It needs the fix: the bug is in the shared C selection, and the asm tables have `32_1` in column 1 too. 094k's own asm build (`9b869ed6`) is that line with the fix, and it builds cleanly. No separate port branch was made, because the brief names one branch.

**Found by the harness, NOT fixed (pre-existing, the same in 094i and 094k, unproven on silicon).** These are candidates for new H rows:
1. **A 2-byte row (8 bpp on a 2-wide level) at an odd `t`.** `_grTexDownload_Default_8_2` is addressed at `base + 2t`, which is 2 mod 4. 6 rows. This is the partial-row path, reachable by a 1-wide `glTexSubImage2D` into a 2-wide 8-bit mip.
2. **The same for 16 bpp on a 1-wide level** (`16_1`). 3 rows. Not reachable from our ICD.
3. **The whole-level `_grTexDownload_Default_16_2` (a 2-wide 16-bit level).** It starts at `tmuBaseAddr + (t << 1)` while its rows are 4 bytes apart. Every whole level starts at t = 0 and is right. A partial download starting at t > 0 is misplaced: 4 of 4 such rows in the harness. This is possibly reachable through a sub-level reload with `yoffset > 0` on a 2-wide 16-bit mip.

## The gate: `run_gate.sh` (written, dry-run, NOT RUN, no READY)

It compares 094k `1a9c053b` against 094i `877684c2` on `.124` in ONE clean cfg 5 boot (4 chips, no AA): the timings in an A B B A block design, the Quake II frames interleaved run by run.

**Both arms are staged beside each exe** (the `allours` / `+ours` lanes, as in 094i's B cells), and system32 is never written. So the gate measures the same thing in either reviewed box state:
- **0100:** 094g `d2c099dc` + ICD 0.1.100 `aa5b20e2` (now);
- **0104:** 094i `877684c2` + ICD 0.1.104 `c8a1f86d` (after deploy0104).

`perf_1220/trilist/gate/box_state.py` detects the state, the same way ue1prof2 does. The lanes stage that state's ICD bytes, and the end path (or the EXIT trap) puts the same bytes back (`restore_icd.py --local`). Any other state means the gate is not run.

**Why a block design.** A round runs ONE Glide. `v56k_bench` takes the Glide it stages from its own `V56K_CLEANROOM_GLIDE`. `v56k_aa_round` starts every cell's `v56k_bench` with the round's environment (`subprocess.run` with no `env=`). A cell's `--env K=V` reaches only the game's launch batch, never the Glide the bench stages. So the arm changes only between rounds, and the timings are a block design, **A B B A**, not interleaved cell by cell:

| round | Glide | boot | Q2 1024x768x32, Q3 x16, RtCW x16 | TSE 1024x768x32, DOOM 3 640x480 |
|---|---|---|---|---|
| `round_a1` (`cells_a1.json`) | i | the clean cfg 5 reboot (`safe-reboot.py` inside `v56k_aa_round.py`) | warm + i1, i2 | warm + i1 |
| `round_b` (`cells_b.json`) | k | `--no-reboot` | warm + k1..k4 | warm + k1, k2 |
| `round_a2` (`cells_a2.json`) | i | `--no-reboot` | warm + i3, i4 | warm + i2 |

That gives 4 i + 4 k on the three fast titles and 2 + 2 on TSE and DOOM 3. The cvars are 094i's B cells' (Q3 `r_ext_compressed_textures=0`; RtCW `GL_LINEAR_MIPMAP_NEAREST`, compressed, `nextdemo=quit`; DOOM 3 `--max-run 1800 image_useNormalCompression=1`). `ab_summary.py` pairs i1-k1 … i4-k4, so a drift that is linear in time cancels in the means, and it prints the drift itself (round_a2 against round_a1).

**Every cell must prove its arm.** The Glide md5 the game loaded must be the arm's, checked on the box for every lane. TSE's `+ours` lane is the exception: the box cannot hash it, so the bench's staged-file record is used and marked "staged". The ICD md5 must be the pinned one, and the row status must be ok. Otherwise `ab_summary.py` exits 1 and the A/B is void. If a round fails, the rounds after it and the frames are skipped: an A B B A with a hole is no A/B.

**Quake II frames, 32 bpp.**
- After the rounds, six captures in the same boot, in the order i k k i i k: `v56k_shots.py --configs 5 --games quake2 --res 1024x768 --depth 32 --no-reboot --stack allours`, with a per-run `V56K_CLEANROOM_GLIDE`.
- Each capture is the engine's own screenshot of the static last frame of `demo1.dm2`. That is the frame tool the TRILIST gate used for Quake II.
- H9 changes the **texels** in texture memory, not the colour table, so a pre-CLUT frame sees it. `vcrctl fbshot --clut` is needed for colour-table faults, not for this.
- Two judges:
  - `cmp_tl.py` (perf_1220): pixels that move by more than 8 levels, against the runs' own spread.
  - **`q2diff.py`** (this folder): every pixel where the runs of each arm agree and the arms differ, at any size. It gives count, tiles and bounding box, plus `<frame>_diff.png` and `<frame>_tiles.png` (A | B | |A-B|x8 crops) for a person to look at.
- The TRILIST gate's own six Q2 frames (two arms of one build) disagree run to run on **30 px**. q2diff reports those pixels as "unstable", never as a change.
- **A difference is EXPECTED** wherever a lightmap patch hit H9, and it should look like single lightmap texels. Identical frames only say that the last frame of demo1 holds no such texel; they do not say H9 is absent.

**`q2_dynamic.py`** runs first and is read-only (DOWNLOAD only). It reads Quake II's `config.cfg` and `autoexec.cfg`, plus anything either one execs one level deep, with the engine's defaults for anything unset. It decides whether the box re-uploads 32-bit lightmaps **by surface rectangle**, which is H9's path:
- `gl_dynamic`, `gl_monolightmap`, `gl_texturesolidmode`, plus `gl_flashblend` as a note;
- **`gl_ext_multitexture`** (since the review). It is read as `R_Init` sees it: after `config.cfg`, before `autoexec.cfg`. A later value only gets a note.
- Exit 0 means the multitexture path. 3 means the single-texture path ("rarely", see below). 1 means not reachable, and 2 means unreadable. Each gets its banner, and the timings run either way.
- **`--console LOG...`** reads what Quake II really did: `R_Init`'s `...using GL_SGIS_multitexture` line, which the bench keeps in every Quake II cell's log. The gate runs it on the rounds' logs before the frames (`q2_console.txt`). The 094i gate's five Quake II logs all say "using".
- `--selftest` passes 24/24 cases with no network.
- It does not read the `default.cfg` inside `pak0.pak`.

**Before and after.**
- `local_glides.py` checks that no game-local `glide3x.dll` exists in the 9 lane folders, before and after. It only reports.
- `deployhold.py` holds `.124` for 300 min. The rounds see that outer hold and leave it alone.
- **`box_cleanup`** puts the box back: `unstage_glides.py --arm <094i> --arm <094k>`, then `restore_icd.py --local`. The end path runs it (`cleanup_after.txt`). The EXIT trap runs it too if the gate ends before its end path (a stopped gate, a bash error), and then releases the hold.
- Finally: `local_glides.py` and `box_state.py --glide <system32's> --icd <the pinned ICD>`.

**Time:** about 1 h 30 min of cells (from the 094i/094j rounds: q2 ~30 s, q3_16 ~36 s, rt16 ~48 s, tse ~220 s, d3 ~285 s a cell), plus the reboot, preflights and ~2 min of Q2 shots. About **1 h 45 min** in all.

### Running it

```bash
bash voodoo-cleanroom/vcr-kmd/evidence/perf_1222/glide094k/run_gate.sh            # the real run (talks to .124)
DRY_RUN=1 [DRY_STATE=0100|0104] [DRY_OUT=<scratch dir>] bash .../run_gate.sh      # no box contact at all
```

It changes to the repo root itself, so it runs from any directory. The `.124` queue (`perf_1221/queue_main_1222.sh` reading `perf_1221/QUEUE.txt`) takes lines `<dir> <script>`, both relative to `perf_1221`. It waits for `perf_1221/<dir>/READY` and logs to `perf_1221/<script minus .sh>.log`. **The line is therefore `../perf_1222/glide094k ../perf_1222/glide094k/run_gate.sh`**: READY goes in `perf_1222/glide094k/`, and the log becomes `perf_1222/glide094k/run_gate.log`. (The line first written here, `glide094k ../perf_1222/...`, would have waited for a `perf_1221/glide094k/READY`.) It may sit before or after deploy0104, because it detects the state.

**Dry run** (`checks/dryrun.log`; `bash -n` is clean). It was run for both states and exits 0 for each.
- The three rounds' plans come from `v56k_aa_round.py --dry-run` under `checks/guard.py`, which blocks sockets, child processes and exec. Each plan has 13 / 21 / 13 bench runs, equal to its cells, and nothing left the process.
- Every option the frame step passes is in `v56k_shots.py --help`, also run under the guard.
- `cmp_tl.py` and `q2diff.py` ran end to end on the TRILIST gate's real Q2 frames: "same" and "30 unstable px, no change".
- `q2_dynamic.py --selftest` passed, and `--console` on the 094i gate's five Quake II logs says multitexture (exit 0).
- `unstage_glides.py --selftest` passed 17/17 simulated cases, with nothing leaving the process.
- `ab_summary.py` was checked on synthetic rounds (`checks/mkround.py`, built from 094i's real staged cells with the k md5s swapped in):
  - the good set passes (`checks/ab_summary_synthetic_good.txt`, exit 0);
  - five planted faults are all reported (`checks/ab_summary_synthetic_faults.txt`, exit 1): a k cell that loaded 094i, an i cell that never ran, a failed row, a cell on the wrong ICD, and a TSE warm-up that staged the wrong arm;
  - under the 0104 pin it refuses rows recorded on 0.1.100.
- Every box step is printed as `DRY (not run)`.

`q2diff.py` was also tested on planted data (a 2x2 block plus 1 px in all k runs, and 1 px in one k run): "CHANGED: 5 px, 4 strong, 2 tiles", plus 31 unstable. `cmp_tl` read the same data as "beyond spread". A missing frame gives exit 2.

## After the review

An adversarial review of this folder (2026-12-22) confirmed the H9 code and its tests, and gave the verdict **fix**, with one major and two minor findings. The fork branch, the commit `83a06f2` and both DLLs are unchanged: every finding was in the gate.

**1. MAJOR, accepted: nothing took the game-local Glides away.**
- **The hole.** The lanes stage the round's Glide (094i `877684c2` or 094k `1a9c053b`) as a `glide3x.dll` beside Quake II, Quake III, RtCW, TSE (`Bin`) and DOOM 3. A game-local `glide3x.dll` beats system32's at load time.
- **Who removed it.** `v56k_bench.unstage_local_glide` removes a cell's copy only when the campaign ends normally. Its rc 3/4/5 returns, an exception, and `v56k_aa_round`'s cell timeout (which kills `v56k_bench`) all skip it.
- **The old gate only reported.** Its EXIT trap restored the ICD, and its end path ran `local_glides.py`, which only reports. `checks/run_gate.pre-review.txt` is that gate. `test_the_reviewed_gate_never_took_a_copy_away` runs it and finds no delete in either path.
- **The fix: `unstage_glides.py`**, in local_glides.py's nine folders:
  - **What it deletes.** A `glide3x.dll` is deleted only if its md5 (DOWNLOAD, read on the host) is one of the two arms. Any other `glide3x.dll` is left exactly as it is and fails the run (exit 1).
  - **A running game.** If a game that loads from that folder is running (PROCLIST), it waits up to 300 s. It never stops a game: a forced end skips the Glide's unmap, and one came before the 2026-09-24 wedge.
  - **How "gone" is decided.** It lists the folder again after the delete. The listing decides, not the delete command's answer.
  - **A copy that stays held** is renamed to `glide3x.dll.unstaged-<md5>`, so the title starts on system32's Glide again. That is exit 3, "delete it by hand". A later run deletes the renamed copy once nothing holds it.
  - **A dead agent** is said in a banner, and nothing else is sent.
  - **The delete command** is the one `v56k_bench` has used for these files on `.124`.
- **Wiring.** `box_cleanup` (unstage, then `restore_icd.py --local`) runs in the end path and, until the end path has finished, from the EXIT trap. The trap then releases the hold.
- **Tested** by `tests/python/test_glide094k_gate.py`:
  - against a simulated box, through the real adapter's command strings;
  - by running `run_gate.sh` itself in a scratch repo with every `python3` replaced by a recorder: a failed round, a full run, a gate killed by SIGTERM mid-round, a refused hold, and a copy already there.
- **Same hole in the 094i gate.** `perf_1221/glide094i/run_gate.sh` has it too. It already ran, and its `local_glides_after.txt` says all nine folders are clean. Its folder is not this one's to edit.

**2. minor, PARTLY RIGHT: `q2_dynamic.py` never read `gl_ext_multitexture`.** id's `ref_gl` source, as published (`gl_rsurf.c`, `gl_rmain.c`):
- **With multitexture** (`GL_RenderLightmappedPoly`, gl_rsurf.c ~729-770), every lightmap change is re-uploaded as the surface's `smax x tmax` rectangle with `glTexSubImage2D`. That covers dynamic lights, animated styles and switched styles.
- **Without it** (`R_RenderBrushPoly`, ~540-560):
  - dynamic lights and the animated light styles 1-31 are rebuilt in the dynamic page and re-uploaded by `LM_UploadBlock(true)` as whole 128-texel rows (~1356-1390), which never take the partial-row path;
  - a style that changes when it is 32 or more (a switchable light) with no dynamic light on the surface still re-uploads its own rectangle.
  So the review's "H9 is impossible" without multitexture is too strong: it is "rarely, through switchable lights only".
- **Where the path is decided.** Quake II takes the multitexture path when the ICD offers `GL_SGIS_multitexture` and `gl_ext_multitexture` (default "1", archived) is not 0 **as `R_Init` runs** (gl_rmain.c ~1305-1320). That is after `config.cfg` and before `autoexec.cfg`.
- **What `q2_dynamic.py` does now.** It models that, says exit 3 for the single-texture path, and `--console` reads the path the game actually took.
- **`.124` is on the multitexture path.** Every Quake II log from it says `...using GL_SGIS_multitexture` (the 094i gate's five), and its configs carry `set gl_ext_multitexture "1"`.
- **The line varies with the ICD.** A Radeon X1950 Pro's console in `docs/evidence/2026-12-20-q2-renderer-once/` says `...GL_SGIS_multitexture not found`, which is why the gate reads the line rather than assuming it.
- **Shown on the reviewed file.** `checks/q2_dynamic.pre-review.txt` calls a `config.cfg` with `gl_ext_multitexture 0` "reachable".

**3. minor, accepted: the stated reason for A B B A was wrong, and "interleaved" was the wrong word.** The design was right. The reason is now the real constraint, in the header and above. `test_the_gates_stated_reason_for_its_block_design_is_true` checks that reason against `v56k_aa_round.py` and `v56k_bench.py`:
- `v56k_aa_round` starts every cell with the round's environment, with no `env=` on any `subprocess.run`;
- a cell's `--env` lands on `v56k_bench`'s command line, and that option feeds only the game's launch batch;
- the Glide comes from `V56K_CLEANROOM_GLIDE`.

**The review's tests.** `tests/python/test_glide094k_gate.py` has **35 passed** in about 1.4 s, and nothing in it talks to a network.
- The h5/Glide suite (`pytest tests/python/test_h5*.py tests/python/test_glide*.py`, which now includes it): **598 passed, 76 skipped, 0 failed**. The 76 skips are the same clone-branch skips as before.
- The 9 native `test_h5_*.c` files: 140/140, no warnings.
- The dry run for both states exits 0 (`checks/dryrun.log`).

**Mutation check** (`checks/mutate_review.py`, `checks/mutate_review.log`). Each mutation is a scratch copy of one tool, named to the test file in an environment variable (`GLIDE094K_MUT_*`); no file in the repo is edited. The gate's tests run `run_gate.sh` with `python3` replaced by a recorder, so no mutation can reach a box. **All 32 mutations are caught, and the 3 controls pass:**

| tool | mutations (failing tests) |
|---|---|
| `run_gate.sh` | the reviewed end path, no cleanup (3) · the reviewed trap, no cleanup (1) · only the k arm unstaged (4) · `CLEANED` never set, so the trap cleans twice (1) · the ICD restored before the Glides go (1) · the trap set before the hold, so a refused hold releases another's (1) · the trap set before the copy precheck (1) · no console check (2) · the console check reads every log (1) · its answer not said (1) · the reviewed header (1) · no single-texture banner (1) |
| `unstage_glides.py` | deletes any `glide3x.dll` (2) · does not wait for a running game (3) · trusts the delete's answer (1) · the adapter stops the game first (1) · no rename aside (4) · earlier renamed copies ignored (2) · a dead agent not noticed (2) · an unlistable folder skipped quietly (2) · DOOM 3's folder held only by `DOOM3_V5.exe` (4) · a held renamed copy reported clean (5) · a second held copy overwrites the first's aside name (2) · an unreadable copy deleted anyway (2) |
| `q2_dynamic.py` | `gl_ext_multitexture` not judged, the reviewed rule (4) · read after `autoexec.cfg` (2) · its default 0 (3) · console: the first `R_Init` line wins (1) · a single-texture run ignored (1) · no line counted as multitexture (1) · the single-texture path exits 0 (1) · the extension string counted as the path (2) |

## Files

`run_gate.sh`, `cells_a1.json`, `cells_b.json`, `cells_a2.json`, `ab_summary.py`, `q2diff.py`, `q2_dynamic.py`, `unstage_glides.py`, `local_glides.py` (copied from 094i's, with the docstring updated), the two DLLs, and in `checks/`:
- `guard.py`, copied unchanged from 094j's;
- `run_gate.pre-review.txt`, `q2_dynamic.pre-review.txt`: the reviewed files, byte for byte. The tests show the findings on them;
- `mutate_review.py`, `mutate_review.log`: the mutation check of the review's tests;
- `mkround.py`;
- `ab_summary_synthetic_{good,faults}.txt`;
- `dryrun.log`;
- `fndiff.py`, `fndiff_c.txt`, `fndiff_x86.txt`;
- `dllcheck_c.txt`, `dllcheck_x86.txt`;
- `mutate.py`, `mutate.log`.

## Not proven

- Nothing here has run on silicon. The fix is proven on the true C source over a simulated texture memory and FIFO.
- The asm routine's behaviour for these rows is modelled from its source, not executed.
- Whether Quake II's last demo1 frame shows any H9 texel is unknown until the gate runs.
- The harness sweep is exhaustive up to 256-wide levels, plus every 1-texel patch up to 2048 wide in the native model; 512- and 1024-wide levels are sampled.
- The three tiny-row findings above are harness results only.
- `unstage_glides.py` has not run against the box.
  - Its command strings and the agent's answer formats are tested.
  - Renaming a DLL that a running game holds on `.124`'s C: (the Win98 volume, so FAT) is not exercised. It is the same move-aside CLAUDE.md documents for the running agent exe on that volume, but nobody has tried it on a game's DLL. The read before it is safe: the agent's DOWNLOAD opens with `FILE_SHARE_READ | FILE_SHARE_WRITE` (`agent/src/files.c`), and a loaded DLL can be read.
  - A SIGKILL'd gate (or a power cut) runs no trap. `local_glides.py` before the next gate still refuses to start over a leftover copy.
- `q2_dynamic.py`'s single-texture verdict rests on id's published `ref_gl` source. Quake II 3.20's own binary is assumed to match it.
- Quake II may not be the only title that can show H9. GoldSrc (CS 1.6, through the system ICD) also updates its lightmaps with sub-image uploads. Whether those are 32-bit narrow rows on our ICD was not checked, and GoldSrc is not in the brief's set of titles.
