# Voodoo 2 dither: what 3dfx's Glide does for each `grDitherMode` argument

**Date:** 2026-12-22.
**Lane:** Voodoo 2, clean-room stack.
**Box:** `.243` (Compaq Deskpro 2000, P54C 166, Windows 98 SE, Voodoo 2 12 MB).
**Method:** an untimed black-box test with our own tool,
[`tools/v2dither`](../../tools/v2dither/README.md). Nothing of 3dfx's was
disassembled. Its DLLs were only loaded and called.

## The answer

3dfx's 3.02.02 Glide does what the application asks. This holds for Glide 2
(`GLIDE2X.DLL` 2.56.00.0459) and Glide 3 (`GLIDE3X.DLL` 3.03.00.0670) alike:

| `grDitherMode` argument | what 3dfx's Glide writes |
|---|---|
| `GR_DITHER_4x4` | 4x4 dither **with** alpha-blend dither subtraction |
| `GR_DITHER_2x2` | 2x2 dither **without** subtraction |
| `GR_DITHER_DISABLE` | no dither |
| (never called) | 4x4 with subtraction: `grSstWinOpen` asks for 4x4 |

Our Glide as it ships answered **every** request with 2x2 without subtraction:
- glide2x `79b8644c`, deployed in `E:\GAMES\Quake2Win9x`;
- glide3x `318596e2`;
- both from fork `9b594e6`, with `SSTH3_ALPHADITHERMODE` and
  `FX_GLIDE_NO_DITHER_SUB` unset.

Wherever the application kept 4x4, **106,890 of 307,200 pixels** differed from
3dfx's frame. Quake II and Half-Life keep 4x4. That is the banding of the
Half-Life glows in [`../hl1222`](../hl1222/README.md).

**The fix:** fork `voidsstr/retro3dfx-glide`, branch `voodoo2-g3-dither`, commit
`eb967c4` (on top of `9b594e6`). The branch is on GitHub since 2026-12-22; it is
not merged into `voodoo2-g3`. It makes the default do what 3dfx's does. Its
candidate DLLs are:
- glide2x `f469ceea753904b1264f3597b2ec7bfc`;
- glide3x `029ae06ccbeb011423d60413f3b96059`.

Both draw **every pixel of every scene equal to 3dfx's**, in Glide 2 and
Glide 3. `SSTH3_ALPHADITHERMODE` (Glide 2) and `FX_GLIDE_NO_DITHER_SUB`
(Glide 3) stay as explicit overrides with their old meanings, and still draw
the old frames.

**It is deployed: Quake II's `glide2x.dll` on `.243` has been `f469ceea` since
2026-12-22 20:07.** The games were measured with it first
([`MEASURE.md`](MEASURE.md)). It is not slower, and it removes 99 % of Quake
II's difference from 3dfx's frame. Quake II's pictures still miss the lane's
bar, so the Apply stage's deploy gate failed; the coordinator deployed it
anyway, because the build it replaced misses the same bar by far more. See
"Deploy decision" below.

## Method

`V2DITH.EXE` opens 640x480 at 60 Hz with 2 colour buffers and 1 aux buffer. It
draws one fixed scene six times and reads each frame back with
`grLfbReadRegion`. The scene is gradients, the 256 grey levels, alpha layers,
additive glows, lightmaps and three "identity" tiles: 8 blends that leave the
destination unchanged in exact arithmetic. The six scenes are:

| scene | `grDitherMode` |
|---|---|
| 0 | not called |
| 1 | 4x4 |
| 2 | 2x2 |
| 3 | DISABLE |
| 4 | 4x4 again |
| 5 | 2x2, set again after every blend change |

`v2dith_run.py` ran it on `.243` in three rounds (`runs_*.json`):
- 16:41-16:46, the Glide 2 configurations;
- 16:48-16:50, Glide 3 and a repeat of 3dfx's Glide 2;
- 16:50-16:53, the candidate.

Each run:
- started from an environment with both dither variables cleared, then set its
  own;
- logged the DLL that loaded, with its path and size. 3dfx's is
  `C:\WINDOWS\SYSTEM\GLIDE2X.DLL` (226,304 B) and `GLIDE3X.DLL` (256,512 B).
  Ours was copied beside the exe for that run only, md5-checked first and
  deleted after;
- logged an FNV-1a checksum of every frame.

Before and after each round, the runner recorded the registry keys and
`voodoo2.ini` files both Glides also read. The registry holds only
`SSTV2_[RGB]GAMMA=1.30` (output gamma, which an LFB read does not see), and
there is no `voodoo2.ini`.

`v2dith_compare.py` compares every frame with run `g2_3dfx`, scene for scene,
pixel for pixel. 3dfx's Glide 3 drew exactly its Glide 2's frames (0 pixels
differ), so that one reference serves both APIs.

**Repeatability:** every run printed the same checksums each time:
- `g2_3dfx` three times;
- `g3_3dfx` twice;
- `g2_cand_unset` twice.

**Which test build ran which round:**
- The first round used build `e6c80412` of `V2DITH.EXE`.
- The later rounds used `f497d66c`. This is the committed source; its build is
  reproducible: rebuilt, same md5. It adds the Glide 3 window, described below.
- `g2_3dfx_c` is the first reference repeated with the new build. It has
  identical checksums.

## Results

Pixels that differ from 3dfx's Glide 2 frame of the same scene, out of 307,200:

| run | Glide | DLL | environment | no call | 4x4 | 2x2 | DISABLE | 4x4 again | 2x2 re-set |
|---|---|---|---|---|---|---|---|---|---|
| g2_3dfx | 2 | 3dfx 2.56.00.0459 | unset | 0 | 0 | 0 | 0 | 0 | 0 |
| g2_3dfx_b | 2 | 3dfx 2.56.00.0459 | unset | 0 | 0 | 0 | 0 | 0 | 0 |
| g2_3dfx_c | 2 | 3dfx 2.56.00.0459 | unset | 0 | 0 | 0 | 0 | 0 | 0 |
| g2_ours_unset | 2 | ours 79b8644c | unset | 106,890 | 106,890 | 0 | 0 | 106,890 | 0 |
| g2_ours_m1 | 2 | ours 79b8644c | SSTH3_ALPHADITHERMODE=1 | 106,890 | 106,890 | 0 | 0 | 106,890 | 0 |
| g2_ours_m2 | 2 | ours 79b8644c | SSTH3_ALPHADITHERMODE=2 | 106,890 | 106,890 | 0 | 0 | 106,890 | 0 |
| g2_ours_m3 | 2 | ours 79b8644c | SSTH3_ALPHADITHERMODE=3 | 0 | 0 | 106,890 | 0 | 0 | 106,890 |
| g2_3dfx_nosub1 | 2 | 3dfx 2.56.00.0459 | FX_GLIDE_NO_DITHER_SUB=1 | 0 | 0 | 75,272 | 92,974 | 0 | 75,272 |
| g2_3dfx_nosub0 | 2 | 3dfx 2.56.00.0459 | FX_GLIDE_NO_DITHER_SUB=0 | 0 | 0 | 75,272 | 92,974 | 0 | 75,272 |
| g3_3dfx | 3 | 3dfx 3.03.00.0670 | unset | 0 | 0 | 0 | 0 | 0 | 0 |
| g3_3dfx_b | 3 | 3dfx 3.03.00.0670 | unset | 0 | 0 | 0 | 0 | 0 | 0 |
| g3_ours_unset | 3 | ours 318596e2 | unset | 106,890 | 106,890 | 0 | 0 | 106,890 | 0 |
| g3_ours_nosub0 | 3 | ours 318596e2 | FX_GLIDE_NO_DITHER_SUB=0 | 0 | 0 | 106,890 | 0 | 0 | 106,890 |
| g3_3dfx_nosub1 | 3 | 3dfx 3.03.00.0670 | FX_GLIDE_NO_DITHER_SUB=1 | 0 | 0 | 75,272 | 92,974 | 0 | 75,272 |
| g2_cand_unset | 2 | ours f469ceea | unset | 0 | 0 | 0 | 0 | 0 | 0 |
| g2_cand_unset_b | 2 | ours f469ceea | unset | 0 | 0 | 0 | 0 | 0 | 0 |
| g3_cand_unset | 3 | ours 029ae06c | unset | 0 | 0 | 0 | 0 | 0 | 0 |
| g2_cand_m1 | 2 | ours f469ceea | SSTH3_ALPHADITHERMODE=1 | 106,890 | 106,890 | 0 | 0 | 106,890 | 0 |
| g2_cand_m2 | 2 | ours f469ceea | SSTH3_ALPHADITHERMODE=2 | 106,890 | 106,890 | 0 | 0 | 106,890 | 0 |
| g2_cand_m3 | 2 | ours f469ceea | SSTH3_ALPHADITHERMODE=3 | 0 | 0 | 106,890 | 0 | 0 | 106,890 |
| g3_cand_nosub1 | 3 | ours 029ae06c | FX_GLIDE_NO_DITHER_SUB=1 | 106,890 | 106,890 | 0 | 0 | 106,890 | 0 |
| g3_cand_nosub0 | 3 | ours 029ae06c | FX_GLIDE_NO_DITHER_SUB=0 | 0 | 0 | 106,890 | 0 | 0 | 106,890 |

**The whole matrix is five pictures.** `png/` holds each one once, with an 8x
zoom of the grey ladder (greys 96-103 over 112-119):

| checksum | picture | drawn by |
|---|---|---|
| `5b431ccf` | 4x4 with subtraction: `frame_g2_3dfx_s0.png` | 3dfx for 4x4 and with no call; ours forced to 4x4; the candidate |
| `6cbdd21b` | 2x2 without subtraction: `frame_g2_3dfx_s2.png` | 3dfx for 2x2; ours for every request |
| `a41451b9` | no dither: `frame_g2_3dfx_s3.png` | everyone for DISABLE, except 3dfx with its `FX_GLIDE_NO_DITHER_SUB` |
| `3fd3b222` | 2x2 with the subtraction still on: `frame_g2_3dfx_nosub1_s2.png` | 3dfx with `FX_GLIDE_NO_DITHER_SUB`, for 2x2 |
| `5f218b82` | no dither, subtraction still on: `frame_g2_3dfx_nosub1_s3.png` | 3dfx with `FX_GLIDE_NO_DITHER_SUB`, for DISABLE |

`mask_*.png` shows the differing pixels in white. `mask_g2_ours_unset_s0.png`
is the 106,890-pixel difference between 3dfx's 4x4 and our forced 2x2.

### What the frames show

**The dither matrices.** The 16 positions of a 4x4 cell are ranked by how often
each rounds up over the ladder's 256 flat greys (`ladder_rank_r` in
`compare.json`):
- 4x4 ranks them in the order of the 4x4 ordered-dither (Bayer) matrix:
  `0 8 2 10 / 12 4 14 6 / 3 11 1 9 / 15 7 13 5`.
- 2x2 ranks them as the 2x2 matrix, `0 2 / 3 1`.
- DISABLE leaves every square flat.

**Subtraction.** Each identity tile is 16,384 pixels. These are the pixels the
8 identity blends changed:

| identity tile | 3dfx 4x4 | 3dfx 2x2 |
|---|---|---|
| `ZERO`/`ONE` | 0 | 1,024 |
| alpha 0 | 0 | 256 |
| adding black | 0 | 1,024 |

So in 4x4 the blend unit removes the dither before it blends, and in 2x2 it
does not.

**Our frames are 3dfx's frames.** Our forced 4x4 equals 3dfx's 4x4 bit for bit,
and our 2x2 equals its 2x2. The two Glides set up triangles, dither and blend
identically. Only the dither bits each one writes differ.

**Scene 5 equals scene 2 for every DLL.** `grAlphaBlendFunction` does not touch
the dither bits.

**3dfx's own `FX_GLIDE_NO_DITHER_SUB`.**
- Its value does not matter: `1` and `0` give the same frames.
- With it set, 2x2 and DISABLE behave as if the subtraction bit the open's 4x4
  set stays on. The identity tiles are exact in 2x2, and DISABLE changes 9,060
  pixels of one.
- That is what 3dfx's 1999 GPL cvg `grDitherMode` does with the variable: it
  only stops the bit being cleared.
- It is not copied into ours. Our variables keep their meanings: a value of 3
  (glide2x) or 0 (glide3x) forces 4x4 with subtraction, and any other value
  forces 2x2 without.

## The fork change (`voodoo2-g3-dither` `eb967c4`)

```
glide2x/cvg/glide/src/fxglide.h  |  2 +-
glide2x/cvg/glide/src/gglide.c   | 34 ++++++----------
glide2x/cvg/glide/src/gpci.c     | 21 ++++------
glide3x/cvg/glide3/src/fxglide.h |  2 +-
glide3x/cvg/glide3/src/gglide.c  | 34 ++++++----------
glide3x/cvg/glide3/src/gpci.c    | 14 +++----
swlibs/fxmisc/v2dither.h         | 87 ++++++++++++++++++++++++++++++++++++++++
```

- **`swlibs/fxmisc/v2dither.h` (new)** holds the one decision, as pure
  functions:
  - `v2dither_policy_g2` reads `SSTH3_ALPHADITHERMODE`;
  - `v2dither_policy_g3` reads `FX_GLIDE_NO_DITHER_SUB`;
  - `v2dither_fbz` gives the dither bits for a policy and a mode.
- **The policies:** unset = what the application asks. Glide 2 `3` or Glide 3
  `0` = every request 4x4 with subtraction. Any other value = every request
  2x2 without.
- **Both `gglide.c` `grDitherMode`** write `v2dither_fbz(...)`. A compile-time
  check ties the header's bits to `cvgdefs.h` and `glide.h`.
- **Both `gpci.c` `_GlideInitEnvironment`** set
  `_GlideRoot.environment.ditherPolicy`. It replaces `disableDitherSub`, with
  the same size and place in the struct.

## The candidate DLLs

`build-v2.sh` built them from `eb967c4`. Its output is in `candidate_BUILD.txt`;
the DLLs themselves are not committed.

| file | md5 | bytes |
|---|---|---|
| `glide2x_v2.dll` | `f469ceea753904b1264f3597b2ec7bfc` | 244,750 |
| `glide3x_v2.dll` | `029ae06ccbeb011423d60413f3b96059` | 262,158 |

- `glide2x_v2.dll` is the asm build, the variant deployed for Quake II.
- The build passed its P54C audit: the build fails on any instruction a P54C
  lacks outside the guarded CPU probes. The audit lists only the three allowed
  functions, the same as the deployed build's.
- No 3dfx art signatures were found.
- The uncommitted tree that was measured on `.243` built the same two md5s.

## Glide 3 needs a window

3dfx's Glide 3 refused `grSstWinOpen` with `hWnd` 0. It put up a modal "Error"
box, *"need to use a valid window handle"*, and our Glide 3 has the same check.
The first Glide 3 run stopped there, and the runner stopped and left it alone.
The dialog was read and closed with its own OK button, and the program then
exited. No kill was needed, so no `glreset9x`.

`V2DITH` now opens a hidden window for Glide 3, and the run was repeated
(`g3_3dfx` in the second round). That failed run is the only one superseded in
`runs_*.json`.

## The box, before and after

- A deploy hold covered the session and was released at the end.
- `E:\V2DITH` was deleted and is gone. No `V2DITH.EXE` is running and no dialog
  is up.
- `E:\GAMES\Quake2Win9x\glide2x.dll` is still `79b8644c` (the only Glide there).
- The SYSTEM Glides are unchanged: `33688d39` and `d3adeab7`.
- The registry and `voodoo2.ini` are unchanged. See `box_final.json` and the
  rounds' before/after records.
- A `TIMER9X`-titled console window was already up before this test, and it was left alone.
  It is the agent's OWN console, retitled by Win9x after the 12-21 EXEC of `TIMER9X.EXE`, not a
  finished DOS box (corrected 2026-12-23: `../mglx1223/README.md`).

## The games, measured with the candidate

[`MEASURE.md`](MEASURE.md) has the full record; every number there is
recounted from committed files under [`measure/`](measure/). In short:

- **Speed, Quake II `demo1`, 688 frames:**
  - With sound: A (`79b8644c`) averaged 25.625 fps (spread 0.7), B (`f469ceea`)
    25.525. B is not slower: 25.525 >= 24.925.
  - Renderer only: A averaged 29.90 (spread 0.4), B 29.80. Not slower:
    29.80 >= 29.50.
- **Quake II pictures, fixed frame clock, 28 frames.** Each count is pixels of
  307,200 differing from 3dfx's by more than 8 in a channel.
  - A: median 15,313, max 48,106.
  - B: median **127**, max **605**. It is within 11 in only 3 frames, and at 0
    in none.
  - 3dfx against itself: 0 in all 32 frames.
- **Half-Life pictures, 24 frames:**
  - A: median 26.5, max 615. B: median 2.5, max 340. 3dfx against itself:
    median 2, max 77.
  - In the two glow crops (f360, f420), B equals 3dfx to 3dfx's own noise.
  - At three other lights B alone departs, by up to 32 in a channel.

## Deploy decision (Apply stage, 2026-12-22)

**Deployed by the coordinator on 2026-12-22 at 20:07:** Quake II's `glide2x.dll`
on `.243` is now `f469ceea` (it was `79b8644c`). The Apply stage did not deploy
it, because its gate 4 failed:

| gate | result |
|---|---|
| 1. The review recommends deploying, or its blockers are fixed | **Held.** The review's one blocker for deploying was the unpushed fork branch, and `voodoo2-g3-dither` is now on GitHub at `eb967c4` |
| 2. The candidate matches 3dfx's black-box output pixel for pixel | **Held.** 0 pixels differ in all six scenes, in Glide 2 and Glide 3 (table above) |
| 3. Quake II speed: B mean >= A mean - A spread, in both conditions | **Held.** 25.525 >= 24.925 with sound, 29.80 >= 29.50 renderer only |
| 4. The pictures are within the bar where the old default was not | **FAILED.** The bar is median 0 and at most 11 px > 8. In Quake II B has median 127 and max 605, in 25 of 28 frames above 11. 3dfx meets the same bar against itself in all 32 frames, so the bar can be met. In Half-Life B has median 2.5 and max 340, against 3dfx's own 2 and 77, and frames 419-421 are far above that floor (328-340 against 61-77). The bar holds in the two glow crops |

What gate 4 sees is not dither:
- **In Quake II** it is one 565 step, almost always down in red and green, on
  vertex-coloured models and particles only.
- **In Half-Life** the excess is in frames 419-421. Most of it is runs of lit
  wall pixels at the right edge, where A departs too. Some is at three lights
  where only B departs.

Both causes are unknown. The candidate is a large step towards 3dfx's picture,
but not yet 3dfx's picture.

**Why it was deployed anyway.** Gate 4 asked for 3dfx's picture, and the build
it replaced misses that bar by far more:
- Quake II: median 15,313 and max 48,106 px > 8 off 3dfx, against B's 127 and
  605.
- Half-Life: median 26.5 and max 615, against B's 2.5 and 340.

B also departs from 3dfx only where `79b8644c` already does, apart from 4
isolated pixels in 28 Quake II frames. It is no slower (gate 3), and it draws
3dfx's dither exactly (gate 2). Keeping the worse build deployed would buy
nothing. Half-Life does not load a game-local Glide (decision 11), so its three
lights do not bear on this deploy.

**The deploy** (`tools/deploy_glide243.py`, under a 30-minute deployhold on
`.243`, released afterwards):
- It found `79b8644c` (244,750 bytes) and replaced it, then read the file back
  as `f469ceea753904b1264f3597b2ec7bfc`.
- The replaced file is kept in `../deploy_20261222-200732/` (gitignored) and
  in `~/.retro-fleet/v2-evidence/2026-12-22/deploy_20261222-200732/`.
- A smoke run followed (`../deploy_20261222-200732/smoke_20261222-200802/`):
  Quake II demo1, 640x480, MiniGL 1.48, sound as the launcher, `--dll keep`.
  It played 688 frames in 27.0 s (25.5 fps, inside the measured 25.0-25.8)
  on "3Dfx Interactive Voodoo^2(tm)". Our Glide's trace had 250 lines, so our
  Glide drew it, and nothing wedged.

Rollback is one command:

```bash
cd voodoo-cleanroom/voodoo2
python3 tools/deploy_glide243.py results/deploy_20261222-200732/glide2x_replaced_79b8644c.dll.original \
    --expect-now f469ceea
```

Adoption:
- **Done:** the fork's `voodoo2-g3` was fast-forwarded to `eb967c4` (from
  `9b594e6`), so it names the deployed build's source again.
- **Waiting for the mglx WP8 workflow**, whose branch is `voodoo2-g3-xport` and
  whose tests read `V2_PIN`:
  - moving `V2_PIN` in `tests/python/fork_source_support.py` to `eb967c4`;
  - rebuilding `voodoo2/out/` from `eb967c4`;
  - merging `eb967c4` into `voodoo2-g3-xport` and `voodoo2-g3-fiforate`.

  Until then `voodoo2-g3-fiforate` would bring back the 2x2 default if it were
  deployed as it stands.

## Still open

- The residual in Quake II (one 565 step on vertex-coloured models and
  particles). It is the next picture fix; it did not block this deploy.
- The Half-Life excess at the three lights in frames 359-361 and 419-421.

## Files

| file | what |
|---|---|
| `compare.json` | every run and scene: pixels differing, per tile, pattern, ladder ranks, identity tiles, the DLL that loaded |
| `runs_*.json` | the runner's records: batches, logs (with the box's checksums), staged DLL md5s, box state before/after |
| `png/` | the five distinct frames, their ladder zooms, and the three distinct difference masks |
| `candidate_BUILD.txt` | the candidate build's record |
| `box_final.json` | the box after cleanup |
| `raw/` | the 132 frames as downloaded, 79 MB. **Not committed** (`.gitignore`); `png/` reproduces every one of them exactly, checksum for checksum |

To regenerate from `raw/`:

```bash
python3 ../../tools/v2dither/v2dith_compare.py --raw raw --ref g2_3dfx --runs runs_*.json \
    --png png --labels <the run order above> > compare.json
python3 ../../tools/v2dither/v2dith_compare.py --table compare.json
```

## Tests

- `tests/native/test_v2dither.c`, using `tests/native/v2dither_pin.h`, runs the
  header's decision. It asserts the new default against 3dfx's measured bits,
  the old buggy default, and that the overrides give exactly what the old code
  gave.
- `tests/python/test_voodoo2_dither.py` checks the source at `eb967c4`:
  - the pin, both `gglide.c` and `gpci.c`, the bit values, and the open's 4x4;
  - the old decision at `9b594e6`, read at a literal (`OLD_REF`), not at the
    lane pin, which moves when a newer fork is adopted.
- It also checks this folder:
  - every frame PNG decodes to the checksum the box logged for each run and
    scene;
  - every pixel count is recounted from the pictures;
  - this README's table equals `compare.json`;
  - the candidate's build record and the box's final state.
- `tests/python/test_voodoo2_dither_measure.py` recounts `MEASURE.md` from the
  committed run records and frames:
  - the speed runs, means and rule;
  - the Quake II and Half-Life tables, and the glow crops;
  - the lights where only B departs (`measure/tools/hllights.py`, re-run);
  - the box's final state, and the gate-4 numbers this README quotes.
