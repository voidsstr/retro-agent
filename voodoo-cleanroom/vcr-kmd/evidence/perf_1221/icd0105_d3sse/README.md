# ICD 0.1.105 candidate RETROGL_D3PALSSE: DOOM 3's DOT3 palettes with SSE1 (clean-room lane, 2026-12-21)

> **Outcome (2026-12-22): the gate ran on .124. DOOM 3 +0.69 %, faster in every cell; PASSES and goes into ICD 0.1.105.** See "Result on .124" below. The rest of this page is the candidate as written before the run.

**Status: built and host-tested, NOT yet run on .124.** The palettes are bit-exact to 0.1.104's on the
host, for every input, as the DLL's own machine code computes them. Whether the change is any faster
on the Athlon XP is not known yet, and the dev host cannot say (see "Host timing"). `run_gate.sh`
measures it on .124. `../QUEUE.txt` lists this step, and `queue_main_1221b.sh` runs it once READY exists. READY means the
coordinator has reviewed the script: **it was reviewed and made READY on 2026-12-21.**

## Result on .124 (2026-12-22 01:14-02:04): faster in every cell, PASSES; goes into 0.1.105

`d3sse_cmp.txt`, `d3sse_prof.txt`, `run_gate.log`:

| arm | DOOM 3 640x480x32 (fps from frames / seconds) | mean |
|---|---|---|
| on (SSE palettes) | 12.0201 / 12.0269 / 11.9933 | **12.0134** |
| off (`RETROGL_D3PALSSE=0`) | 11.9267 / 11.9400 / 11.9267 | 11.9311 |

- **+0.69 %, and every on cell is faster than every off cell** (spreads 0.28 % and 0.11 %).
- **The profile pair says why.** The palette code fell from 1.52 % to 0.71 % of the samples on the
  Athlon XP itself: `_fxd3_ensure` 1,650 samples, against 123 + `_fxd3s_build_ratio` 640.
- **The ICD's log proves the SSE path ran on the box:** 627,045 of the 746,857 palettes built in the
  last cell were built with SSE.
- **Pixels were not compared on the card.** They need not be: the builders are bit-exact to the
  integer builders on the host. The code uses only IEEE basic operations (mul, add, min, max,
  truncating converts; no `rcpps`/`rsqrtps`, whose results differ between CPU makers), so the
  Athlon computes the same bits.
- **Decision: adopted into ICD 0.1.105**, together with TEXROUND (and COMPACT2 if its review and the
  release gate pass). The box was left as found (`box_state_after.txt`).

## What changed, and why

Our MesaFX ICD draws DOOM 3's bump mapping by building a DOT3 lighting palette in the ICD at every
light change (fxd3pal.h, 0.1.94). The game's normal map is paletted (`image_useNormalCompression 1`).
Each palette entry is the dot product of one of its 256 normals with the light vector, quantised.
0.1.104 computes these in integer arithmetic, one entry at a time.

- **Profile.** `../../perf_1219/lsplit/prof_ls3_off.report.txt` covers DOOM 3 demo1 at 640x480x32 on
  .124. The build was the 0.1.100 RETROGL_LIGHTSPLIT candidate (`0.1.100ls3`) with its switch off;
  `git diff 0f9ba30 372aa8a` shows its `fxd3pal.h` and `fxd3_ensure` are 0.1.104's. Line 35 reads
  `1.5 % 1362 retroicd.dll!_fxd3_ensure` of 93,406 samples, idle ones included, so the share is of
  wall time. At 11.9 fps the frame is 84 ms, and 1.46 % of it is about 1.2 ms.
- **Counts.** `../../perf_1220/d3split/icdlog_d3split.log` reads `d3pal totals: RETROGL_DOT3PAL=fast -
  ... 747060 palette(s) built ... 746425 sent`. The timed demo is 2,148 frames, so 348 palettes are
  built a frame. That is about 3.5 µs a palette, roughly 7,000 cycles at 2004 MHz, or about 27 cycles
  per entry. This counts everything `fxd3_ensure` does.
- **Expected.** If the build part became ~4x cheaper, the gain would be DOOM 3 at 640x480 +1.0-1.2 %.
  That is an estimate, not a measurement.

The candidate adds `drivers/glide/fxd3psse.h`, which builds four entries per iteration with SSE1 and
MMX only. .124's Athlon XP 2400+ has no SSE2.

- **The data.** The source palette's 256 normals are decoded once into structure-of-arrays floats
  (x, y and z arrays). They sit in 16-byte-aligned cache slots that mirror `fxd3p_cache_t`.
- **The dot product.** `s = nx*lx + ny*ly + nz*lz` is exact in float in any order. Decoded normals and
  the light are odd integers in [-255, 255], so |s| <= 195,075 < 2^24. K7 has no FMA.
- **The clamp.** `maxps`/`minps` clamp s to [0, 65025].
- **Plain palette** (`RETROGL_DOT3=draw`): `d = trunc((s + 127.5) * fl(1/255))`. This equals
  `fxd3p_div255(s + 127)` because (s + 127.5)/255 is at least 1/510 from every integer. The float
  error is below 9.2e-5, about 5 % of that margin.
- **Ratio palette** (`RETROGL_DOT3=vertex`, DOOM 3's default): `v = trunc((255 d + z + 0.5) *
  fl(1/(2z)))`, which equals `fxd3p_ratio`. The margin is 1/(4z) and the error is about 7 % of it.
  The `min(255, .)` comes from `packuswb`'s saturation, and z = max(32, flat z) is computed in
  integers as 0.1.104 does.
- **Rounding.** Both margins hold in every MXCSR rounding mode, with FTZ/DAZ, and under -ffast-math.
  No step relies on reassociation, and each product and sum is exact or bounded.
- **The finish.** Two `cvttps2pi` turn four results into integers. The ratio builder does this
  twice: it turns d back into floats with `cvtpi2ps` before the second step. Then `packssdw`,
  `packuswb` and `punpcklbw`/`punpck[lh]wd` replicate each value into the palette format. Two
  unaligned 8-byte stores follow, then `emms` before returning.
- **What it never uses:** SSE2, `rcpps`/`rsqrtps`, double, or x87.
- **Guard rails.** The builders are `noipa` (not inlined, so their code can be compared). The only
  aligned loads read cache slots, and `fxd3s_slot` rounds each slot up to 16 bytes inside a buffer
  four floats larger than it needs.
- **A note on the build.** mingw gcc 13 emitted `movups` for those loads anyway. The only aligned
  memory operands in the built code are four 16-byte-aligned `.rdata` constants.

`fxd3s_prepare` mirrors `fxd3p_prepare` line for line: the same keys, cache, generations, flat-palette
rule and "same as the table" check. The flat palette (0x80808080) is still built by the scalar
builder.

## The switch

`RETROGL_D3PALSSE` is read once, with the other DOOM 3 switches, in `fxDoom3ReadSwitches`. That
function returns at once when `fxem_mode_cur >= 0`, so it runs once per process.

- **Default: on** wherever CPUID reports SSE and MMX (leaf 1 EDX bits 25 and 23).
- `0`, `off`, `no` or `false` restore 0.1.104's integer builders, which stay in the DLL unchanged.
- An unknown word applies 1 and says so in the log.
- `RETROGL_DOT3PAL=0` (0.1.93's builders) takes precedence. The switch then does not apply.
- **Log.** Every context creation prints `d3palsse: RETROGL_D3PALSSE=<0|1> (fxd3psse.h) - <who builds
  the palettes>`. At context destroy, while DOOM 3 is in RETROGL_EMULATE's scope, the ICD prints
  `d3palsse totals: RETROGL_D3PALSSE=<n> - <N> of the <M> palette(s) built above were built with
  SSE`.
- **CPU check.** It is CPUID only and does not check OS support for SSE. That is not a new risk: the
  whole ICD is already built `-mfpmath=sse`.

## Fork

`voidsstr/retro3dfx-gl`, branch **`retro3dfx-0105-d3sse`**, pushed. Base: `origin/retro3dfx-0104`
372aa8a (ICD 0.1.104).

| commit | what |
|---|---|
| `23cec7eb65541250044f45993d82cae1a4d433bb` | sources: `fxd3psse.h` (new, 299 lines), `fxsetup.c` (+28/-4: the switch, the CPU check, the `if (fxd3s_on) fxd3s_prepare(...) else fxd3p_prepare(...)`, the counter), `fxdrv.h` (+5, externs), `fxapi.c` (+16, the two log lines) |
| `3e1020c8e7d0d8af8912a2509725090faf35cc07` | build stamp: `fxdd.c` `rgl_build_tag` 0.1.104 -> `0.1.105-d3sse`, nothing else |

- **Merging with texround.** `git merge-tree --write-tree origin/retro3dfx-0105-texround
  origin/retro3dfx-0105-d3sse` conflicts in one file, `fxdd.c`: the `rgl_build_tag` line both stamp
  commits change. The sources commit `23cec7e` alone merges onto texround with no conflict.
- **Capability markers.** `fxcaps.h`/`fxdoom3.h` are untouched.

## Build

`opengl32_retail_v0.1.105-d3sse_68ab24f1.dll`. The DLL is never committed: it lives on the dev host
only. MD5SUMS lists it.

- md5 `68ab24f1cca857afb71498e125c7b8e3`, 2,933,049 bytes, `.ver` `0.1.105-d3sse`.
- GL_VERSION `1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.105-d3sse]`. The bench's `CLEANROOM_TAG` reads it
  as `0.1.105-d3sse`, and its downgrade guard ignores a suffixed version.
- Built in `voodoo-cleanroom/build/cand-d3sse` with `DRVSUFFIX=-d3sse MESA_LOG=$R/mesa.log bash
  $R/build-mesafx-retail.sh`, using the shipping flags `-O2 -ffast-math -march=pentium3
  -mtune=pentium4 -mfpmath=sse`. The root's `.buildnum` went from 104 to 105. To rebuild, reset it
  to 104.
- `_fxd3s_build` is at 0x634b5da8 (0xdb bytes) and `_fxd3s_build_ratio` at 0x634b6c28 (0x15f
  bytes). Image base 0x63380000.
- In `_fxDoom3ReadSwitches.part.0` the CPU check is inlined: an EFLAGS-ID test, CPUID leaf 0, leaf
  1, then `and $0x2800000,%edx`.

## What is proven exact, and how

**Proven:** the palette bytes, for every input either builder can receive, as the DLL's own machine
code computes them, equal 0.1.104's integer builders. **Not proven:** pixels on .124. The gate
compares no frames (see "Open risks").

1. **`tests/native/test_icd_d3palsse.c`** compiles the pinned header against the pinned 0.1.104
   reference (`fxd3pal_pin.h`, unchanged). It requires `memcmp`-equal palettes:
   - **plain:** 2,352,006 sums, from every s in [-196,000, 196,000] at each of 6 MXCSR settings
     (the 4 rounding modes, plus FTZ+DAZ) — 0 entries differ;
   - **ratio:** 90,049,344 (s, z) pairs, every z the flat-normal rule can produce (224 of 224) over
     s in [-1,000, 66,000] at the same 6 settings — 0 entries differ;
   - **DOOM 3 data:** 20,480 palettes from DOOM 3's own normal palette, every cube texel and a light
     lattice — 0 entries differ;
   - **random:** 10,240,000 random (normal, light) pairs per builder;
   - **the rest:** output at every 4-byte offset (with nothing else written), cache-slot alignment
     wherever the cache sits, the cache and the `prepare` mirror across 240,000 draws in 6 modes,
     and timing.

   Result: 13/13 at -O0 as `run_all.sh` builds it (2.1 s), and 13/13 at -O2 -ffast-math -msse.
2. **`tests/native/harness/icd_d3palsse_x86_obj.c` + `icd_d3palsse_x86.c`** run the builders as
   mingw builds them. The object is compiled with the ICD's exact flags. Its `nm -u` is empty. It is
   converted to ELF and linked into a freestanding 32-bit program. A trampoline calls each builder
   under every MXCSR setting at four stack misalignments, and checks after every call that MXCSR,
   the x87 control word and the x87 tag word are untouched. That last check is the `emms` proof; a
   control run without `emms` is caught.
   - Plain: 2,352,006 sums. Ratio: 90,049,344 pairs. DOOM 3: 20,480 palettes. Random: 10,240,000
     pairs per builder. Every output offset, and 4 cache placements. That is 461,856 builder calls,
     with 0 differences and the state kept.
3. **The DLL runs that code.** `test_the_candidate_dll_runs_the_harness_code` compares both builders
   in the DLL byte for byte with the harness's object. It masks the 9 relocated constant references
   and compares each constant's value, which also proves the four vector constants are 16-byte
   aligned in the DLL.

## Host tests run (all in the q2once worktree, the clones as they are: retro3dfx-gl on texround 088f007)

| command | result |
|---|---|
| `gcc -std=c11 -O0 -g -Wall -Itests/native -Itests/native/stubs tests/native/test_icd_d3palsse.c -lm` | 13/13 passed, 0 warnings, 2.1 s |
| same at `-O2 -ffast-math -msse`, three runs | 13/13 each |
| `python3 -m pytest tests/python/test_icd_d3palsse_source.py -p no:cacheprovider` | 15 passed (it reads the fork at `origin/retro3dfx-0105-d3sse`) |
| every `tests/native/test_icd_*.c` (18 files) as `run_all.sh` builds them, `test_icd_d3palspeed` 22/22 and `test_icd_doom3` 25/25 among them | 18 passed, no compiler output |
| `python3 -m pytest tests/python/test_icd*.py -p no:cacheprovider` (34 files) | 708 passed, 1 skipped (`test_icd_caps_source.py:322`: this checkout reads its own clone, not the main tree's), 0 failed |
| earlier, the 24 native and 38 python files that read the touched fork files | native all rc 0; python 546 passed, 1 skipped |
| `python3 -m pytest tests/python/test_readme_lists_every_test.py` | **FAILS**: `tests/README.md` does not name `test_icd_d3palsse.c` or `test_icd_d3palsse_source.py` (nor nine other sessions' new files). That file is the coordinator's; the rows to add are in this step's structured output |

**Retargeted runs.** The same 24 native and 38 python files were also run in three scratch roots
whose `voodoo-cleanroom/build/retro3dfx-gl` pointed at a worktree at a given commit:

- **372aa8a (0.1.104):** 538 passed, 9 skipped.
- **23cec7e (sources):** 538 passed, 9 skipped, identical test by test to the base.
- **3e1020c (the stamp):** 537 passed, 9 skipped, 1 failed. The failure is
  `test_icd_build_tag_source::test_gl_version_is_mesas_answer_plus_the_tag`, whose regex accepts
  only the release form `[voodoo-cleanroom N.N.N]`. Any suffixed candidate stamp fails it the same
  way (the xstrips candidate's f8ddc65 is `0.1.105-xstrips`). An integrated release stamp
  `0.1.105`, like texround's 088f007, passes it.
- **The skips:** 8 are `test_icd_texround_source` (this branch is not based on texround) and 1 is
  the caps test above.
- **Native:** all 24 passed identically in all three roots.

## Mutation check (every test can fail)

- **Native test, 12 mutants, each on a scratch copy of the pin: all FAIL.** Unmutated, it passes
  13/13. The mutants:
  - 127.5 -> 126.5; drop the +0.5; nudge 1/255; `cvtt` -> `cvt` (rounding);
  - 1/(2z+1); a decode off by one;
  - slot rounded down instead of up; vertex mode using the plain builder;
  - "active" ignoring the CPU check; the switch ignoring off words;
  - the cache ignoring its generation; storing only 2 of 4 entries.
- **The optimised build catches it too.** The 127.5 -> 126.5 mutant, built at `-O2 -ffast-math
  -msse` in a scratch copy, fails 6 of the 13 native tests; with the real pin back, 13/13.
- **Python test, fake root with the pin mutated 127.5 -> 126.5:** rc 1. Both
  `test_the_pin_is_the_forks_header_byte_for_byte` and `test_the_native_test_passes_at_the_icds_
  optimisation` fail. The real pin is untouched (md5 `bcfdc6da…`).
- **Header mutants fed through the python test's mingw tests** (harness, SSE1/MMX-only check, DLL
  compare). Unmutated, all 3 pass. Each mutant:
  - no `emms` -> all 3 fail;
  - 126.5 -> harness and DLL fail;
  - no +0.5 -> harness and DLL fail;
  - a `(double)` -> SSE1 check (x87 `flds`) and DLL fail;
  - `_mm_rcp_ps` -> all 3 fail;
  - `cvtps` -> all 3 fail;
  - slot rounded down -> harness fails.
- **One mutant is equivalent by design:** dropping `max(., 0)` changes nothing, because `packuswb`
  saturates negatives to 0.

## Host timing, and why it says little about .124

These runs are on the dev host (Core Ultra 9 285K), x86-64 at -O2 -ffast-math -msse, 60,000 palettes
each, three runs that agree within 0.2 ns:

| builder | integer | SSE | speedup |
|---|---|---|---|
| plain | 145.1 ns/palette | 100.3 ns/palette | x1.45 |
| ratio (DOOM 3's default) | 210.8 ns/palette | 199.4 ns/palette | x1.06 |

The ratio builder is the one DOOM 3 uses by default, and on this host it is barely faster. The host
is not a model of the target for this code:

- **The host's integer path is cheap.** The ratio builder takes 0.82 ns an entry on the host, about
  4.7 cycles at its 5.7 GHz boost clock. .124's profile gives about 27 cycles an entry for all of
  `fxd3_ensure`.
- **The SSE path is heavy in legacy operations.** The ratio loop holds 4 `cvttps2pi`, 2 `cvtpi2ps`,
  3 `mov[hl]ps` and 5 MMX packs per 4 entries. A modern core probably runs those on few ports; that
  is a guess, not measured.
- **The K7 is different again.** It runs each 128-bit SSE operation as two 64-bit halves on its FADD
  and FMUL pipes, and its `movups` loads are VectorPath.

The candidate's real speed is unknown until the gate's profile pair measures it.

## The gate on .124 (`run_gate.sh`, cells `cells_d3sse.json`)

The gate takes one clean safe-reboot boot through `scripts/benchmarks/v56k_aa_round.py --cfg 5` (4
chips, no AA, vsync off). A DOOM 3 cell took 4 min 40 s to 4 min 50 s in 0.1.104's gate
(`icd0104/round_main.log`), so the 9 cells take about 43 minutes; with the boot, roughly 50-55
minutes.

1. **Checks before anything:**
   - the md5 of every DLL: the candidate is 68ab24f1, `perf_1219/icd0100`'s 0.1.100 is aa5b20e2, and
     `perf_1216/glide094`'s system32 Glide (used for symbols) is d2c099dc;
   - the candidate's build tag;
   - every helper is present;
   - `box_state.py` (perf_1220/trilist/gate) says the system ICD and every existing game-local
     retrogl.dll are aa5b20e2, system32's Glide is d2c099dc, and no game folder holds its own
     glide3x.dll. If the release on .124 has moved on by the time this step runs, the gate stops here
     and changes nothing;
   - then a deployhold.
2. **Round d3sse.**
   - The cells are DOOM 3 640x480x32 with `image_useNormalCompression 1`: `d3_warm`, then `d3_off1
     d3_on1 d3_on2 d3_off2 d3_off3 d3_on3` (3 per arm, interleaved), then `d3p_off d3p_on` under the
     ICD's profiler (`RETROGL_PROF`, `RETROGL_PROF_FRAME=1000`, not counted in the A/B).
   - Off is `--env RETROGL_D3PALSSE=0`; on is the default.
   - DOOM 3 is opengl32-linked, so the bench stages `V56K_CLEANROOM_ICD` as the system ICD
     (`system32\retroicd.dll`, md5 read back after the upload), not as a game-local copy.
3. **`d3sse_cmp.py`.** It reads fps = frames / seconds from each cell's own `N frames rendered in S
   seconds` line. round.json's fps is rounded to 0.1, which is 0.8 % at 11.9 fps; the seconds are to
   0.1 s, which is 0.06 %. It prints both arms' means, spreads and whether they separate. Run on
   0.1.104's gate (`icd0104/round_main`), it finds that round's four timed DOOM 3 cells within
   0.11 % of each other (180.3-180.5 s), so a 1 % effect is well clear of the noise.
4. **The profiles.**
   - `icdprof.py --fetch` brings back both profiles and resolves them against the candidate's
     symbols and the d2c099dc Glide's.
   - `d3sse_prof.py` then compares the palette code's samples on .124's own CPU. Off, that is
     `_fxd3_ensure`. On, it is `_fxd3_ensure + _fxd3s_build_ratio + _fxd3s_build`.
   - icdprof was checked to resolve the new builders in this DLL from a synthetic profile.
5. **The last cell's ICD log.** The bench deletes `C:\retrogl.log` at every cell, so only `d3p_on`'s
   block survives.
   - It must say `RETROGL_D3PALSSE=1 ... four at a time with SSE`.
   - Its totals must count palettes built with SSE. Together these prove the SSE path ran on the
     Athlon XP.
6. **Restore.** `restore_icd.py --icd <perf_1219/icd0100's 0.1.100> --want aa5b20e2 --local` puts
   0.1.100 back as the system ICD and every existing game-local retrogl.dll. It also runs from the
   EXIT trap, on any early exit. Then `box_state.py` checks the box again.

**Checked offline, without touching the box:**

- `v56k_aa_round.py --dry-run` on the cells, with sockets and child processes blocked in the
  interpreter: rc 0, 9 timed cells, no connection attempted.
- `bash -n` passes.
- The whole script was run against stubs in a scratch fake root. It made the right calls in the right
  order and restored once. It also behaved correctly when:
  - the last cell ran without SSE (2 `!!!` lines);
  - the round failed (it continued, restored and released);
  - the box was not as expected (stopped, nothing touched);
  - the DLL md5 was wrong (stopped before any call);
  - the profile cells did not finish (warned);
  - it was killed by SIGTERM mid-round (the trap restored and released).
- `d3sse_cmp.py` and `d3sse_prof.py` were also run on real earlier rounds and reports, including
  their failure paths.

**Reading it:**

- **The profile.** If the SSE builders were ~4x cheaper on the K7, the palette code's share would
  fall from ~1.4 % to about 0.4 %. The profile pair measures what they are really worth there.
- **The A/B.** It says whether the saving reaches the frame. 31,319 of the 93,406 profile samples
  were idle, so CPU time saved while the CPU waits for the card shortens nothing.
- **If neither moves, or on is slower,** the default should be off (or the change dropped).
  `RETROGL_D3PALSSE=0` is the 0.1.104 path.

## Open risks / not proven

- **Speed on the K7 is unmeasured.** The host shows only x1.06 for the default (ratio) builder.
- **Pixels on hardware are not compared.** The palettes are bit-exact on the host with the DLL's own
  code, so a difference on .124 would mean a CPU-level fault, which is not expected. DOOM 3's
  run-to-run frame drift on this box (perf_1217/d3ref) means a frame compare needs several runs per
  arm. `d3shots_ls.py`-style captures could add it.
- **The plain builder (`RETROGL_DOT3=draw`) is not timed by the gate.** DOOM 3's default is vertex
  (ratio). The plain builder is proven exact on the host.
- **The SSE1/MMX-only disassembly rule is toolchain-specific.** The rule (aligned memory operands
  only on `.rdata` constants) fits this mingw gcc 13. A toolchain that emits `movaps` from the slots
  would fail it even though the slots are 16-byte aligned by construction.
- **The stamp `0.1.105-d3sse` fails `test_gl_version_is_mesas_answer_plus_the_tag`** if the clone is
  moved to this branch's tip (see above). The integrated release stamp would not.
- **The texround merge** conflicts only on the `rgl_build_tag` line.

## Files

- **`cells_d3sse.json`, `run_gate.sh`:** the gate (dry-run validated only; NOT run).
- **`d3sse_cmp.py`:** fps from the timedemo lines.
- **`d3sse_prof.py`:** the palette code's samples, with SSE and without.
- **`MD5SUMS`:** the DLL's md5.
- **The DLL:** dev host only, never committed.
- **The gate writes here:** `round_d3sse/`, `round_d3sse.log`, `d3sse_cmp.txt`, `prof_d3sse_*`,
  `d3sse_prof.txt`, `icdlog_d3sse.log`, `box_state_*.txt` and `run_gate.log`.
