# impl-asmglide: the asm-setup Glide for an A/B against the deployed one (r13 section D1)

2026-12-16, clean-room lane. Built and checked offline; **not yet run on silicon** - the A/B below
is for the lead. Evidence, md5s and the full verification:
[`vcr-kmd/evidence/perf_1216/asmglide/README.md`](../../../vcr-kmd/evidence/perf_1216/asmglide/README.md).
Revised the same day after an independent review (the first version, commit `bedbe9fe`, overstated
what the A/B isolates, shipped the asm build without the TLS guard, and its A/B script carried on
after a failed round).

## What

| | md5 | fork commit | role in the A/B |
|---|---|---|---|
| `glide3x_h5_x86.dll` | `15408d03` | **`c40e526`**, branch `retro3dfx-asm-104fa84` | asm arm: 3dfx's asm triangle setup + 3DNow!/MMX/SSE routines chosen by CPUID, game-local |
| `glide3x_h5.dll` | `fc681e11` | `104fa84` | proves the C arm: the same code as `.124`'s `system32\glide3x.dll` `0fa2da0a` (only the path-hashed image base, link time and checksum differ) |

The branch is `104fa84` (what `.124` runs) plus three commits; `compare_commits.txt` shows the asm
DLL is the reviewed `104fa84` asm build plus exactly five changed objects:

1. **TLS64-GUARD** (`1ac2d04`, already pushed as `retro3dfx-tls64-guard`, cherry-picked unchanged):
   the asm reads the GC from the TEB's 64 inline TLS slots, so an index >= 64 now withdraws every
   board - the ICD fails the context cleanly - instead of the first triangle jumping through
   garbage. Init only.
2. **PARTIALROW-4BIT**: `grTexDownloadMipMapLevelPartialRowExt` sent a 4- or 8-wide FXT1/DXT1
   level (`max_s` 1) to columns whose asm routines (`_grTexDownload_3DNow_MMX`, `_MMX`) copy two
   dwords a step and stop only at exactly zero - an endless FIFO write. The column is now capped at
   the dword count (`h5partialrow.h`). The C build's bytes are unchanged and every 8/16/32-bit row
   - all our ICD sends - keeps its routine (`tests/native/test_h5_partialrow_4bit.c`, exhaustive).
   One compare per partial-row call.
3. **CPU-PATH**: one line per process in the opt-in `RETRO_GLIDE_MAPLOG` naming the routines the
   CPU dispatch installed (read back from the pointers). Release builds compile `GDBG_INFO` out, so
   this is the only record on the box of which path a game ran. Init only; not in the C build.

Repo: `build-stack.sh --h5-only`; `tools/glide_dll_check.py` (XP SP3 imports, every instruction
classified, a rebased same-code comparison, `--cpu-paths`); `tools/xp_exports/ddraw.dll.txt`; the
evidence scripts `run_ab.sh`, `ab_check.py`, `compare_commits.sh`.

## Why

r13 D1 maps the article's "SSE1/2/3/4/4a optimizations" and "a new Glide3 DLL" onto our stack:
the Athlon XP 2400+ runs 3DNow!, 3DNow!+, MMX(+) and SSE1 (SSE2 and later are `#UD`), and our h5
Glide already carries 3dfx's CPUID-dispatched asm routines - but the only asm build was from
`c41b50d`, six fork commits behind the box, so an A/B against it would have changed more than the
CPU path.

## What the A/B compares - all of it

Not "C vs asm triangle setup". Any asm (`GL_X86`) build also switches C code on the CPU's
features. What the asm arm runs instead of the C arm's code (`cpu_paths.txt`: 17 routines with
MMX/3DNow! in the asm build, none in the C build):

- `grDrawTriangle` -> `xdrawtri.asm` (GC from `fs:`, a lost-context test per call) ->
  **`_trisetup_3DNow_win_cull_valid`** and its three siblings (C: `_internal_trisetup`);
- `grDrawVertexArray[Contiguous](GR_TRIANGLES)` -> **`_grDrawTriangles_3DNow`**; strips/fans ->
  **`_grDrawVertexList_3DNow_Window`**;
- texture downloads -> **`_grTexDownload_3DNow_MMX`**, which inserts a one-dword NOP packet to
  8-align the FIFO (the card draws the same; the command stream is not byte-identical);
- `grLfbReadRegion` -> MMX copies (`MMX_SRCLINE`), x87 `fildll`/`fistpll` copies without MMX - DOOM
  3 reaches it through `glCopyTexSubImage2D` (`_grLfbReadRegionOrigin` 1.9 % of its C profile);
- `_grLfbWriteRegion` -> MMX/x87 (our ICD never calls it); the AA readback helpers -> MMX (not at
  cfg 5);
- a lost context: the asm `grDrawTriangle` and every 3DNow! routine skip their work per call; the C
  arm notices only at its next FIFO make-room.

So a Quake delta is setup + vertex arrays/lists (+ Quake II's lightmap patches); a DOOM 3 delta
also contains the MMX LFB copy. The Quake frames are captured by `fxDDReadPixels8888` (`grLfbLock`
and plain loads in the ICD - identical in both arms), so a frame difference comes from the drawing.
The plain-x86 arm (`FX_GLIDE_NO_CPU_EXTENSIONS=1`) uses **no CPU extension anywhere** (plain asm
setup and strips, C triangle arrays and texture downloads, x87 LFB copies); it is "asm build with
vs without its 3DNow!/MMX routines", not "3DNow! setup vs plain setup".

## Cost: CPU vs card

- **CPU only.** The routines compute the cull sign and copy vertex and texel data into the
  command FIFO; 3DNow! does the arithmetic two floats at a time and moves data through MMX
  registers. The card receives the same vertex and texel data (plus alignment NOPs) and draws the
  same pixels at the same cost - the matched frames check that rather than assume it.
- **Ceiling.** Quake III 1024x768x32 on four chips: Glide 33.3 % of the render thread, of which
  `_internal_trisetup` 7.0 % (+ `grDrawTriangle` 1.8 %, `grDrawVertexArray` 1.4 %, texture
  downloads 1.3 %); the rest waits on the card. DOOM 3 640x480: triangle submission 9.3 % (r07),
  LFB reads 1.9 %. Much of the setup time is FIFO stores, which 3DNow! does not shorten.
- **Expected:** 0 to +3 % where the CPU limits (Quake II and III at 640x480 on four chips), about
  0 where the card limits. On 2026-09-25 the `c41b50d` asm build gave Quake II 221.9 -> 225.5 fps
  (+1.6 %) and Quake III 133.2 -> 133.8 (+0.5 %) at 320x240 on one chip.

## Risks

1. **Not on silicon; DOOM 3 has never run on an asm Glide.** Its cells are a separate stage that
   refuses without `SUPERVISED=1` and a passed quake stage.
2. **A lost context reads as a speed-up** in the asm arm (it stops drawing at once). `ab_check.py`
   flags an asm cell more than 5 % over its C pair SUSPECT and the script stops.
3. **A `FX_GLIDE_NO_CPU_EXTENSIONS` value in the Glide registry key** silently turns every asm cell
   into plain x86 (`hwcGetenv` falls back from the environment to HKCU and HKLM). The preflight
   refuses; the CPU-PATH lines prove what ran.
4. **TLS index >= 64**: now a clean failure (no board) instead of a crash; `.124` has handed out
   low indices (h3 measured 18).
5. **Known, not fixed here (README 16.1 H9, both builds):** a 32-bit partial row two texels wide
   after alignment sends one texel (`_grTexDownload_Default_32_1`). Fixing it in one arm would make
   the arms' frames differ; it needs its own change and A/B.
6. An SSE2 build (not built) would loop on partial rows too (`_grTexDownload_SSE2_128`).
7. Image base `0x66cc0000` instead of `0x6f6c0000`: no per-frame effect.

## Switches

No new switch. The asm build reads one that 3dfx shipped:

| variable | values | default | read by |
|---|---|---|---|
| `FX_GLIDE_NO_CPU_EXTENSIONS` | unset/`0` = CPUID dispatch (3DNow! here); non-zero = no MMX/3DNow!/SSE routine anywhere (plain x86 asm setup and strips, C downloads, x87 LFB copies) | unset | asm build only, `hwcGetenv` (environment, then HKCU, then HKLM at the Glide key) at `grGlideInit`; the C build never reads it |

The DLL choice itself is the A/B: game-local `glide3x.dll` (v56k_bench `allours` lanes) vs
`system32`.

Panel row (for the lead to add with the others; not added here):

- **Label:** "Glide CPU path (asm Glide only)"; group "Other"; flags `CTL_F_R_GLIDE`,
  `CTL_F_EXPERIMENTAL`; when `CTL_WHEN_LAUNCH`.
- **Variable / store:** `FX_GLIDE_NO_CPU_EXTENSIONS`, `CTL_ST_GLIDE` (REG_SZ under the Glide key,
  `HKLM\SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide`). The row must SHOW the value the
  games will read: Glide takes HKCU's before HKLM's, so a value under either key (the HKCU one too)
  is displayed, and "Plain x86" is never left set by accident - it silently changes every asm-Glide
  game.
- **Choices:** "Auto - 3DNow!/MMX/SSE by CPUID" = absent (default); "Plain x86" = `1`. The
  variable NAME is in the asm build's image and not in the C build's (`strings`: present vs
  absent): a `mem_find` of `FX_GLIDE_NO_CPU_EXTENSIONS` in the Glide the games load, as `3dfxctl.c`
  does for `RETRO3DFX_SLIAA_GUARD`, tells the two apart - say "the installed Glide (C setup)
  ignores this" rather than offer a value that changes nothing.
- **Help:** "Only the asm-setup Glide (glide3x_h5_x86.dll) reads this; the deployed C build ignores
  it. Auto: on the Athlon XP, Glide sets up triangles, copies vertex and texture data and reads the
  frame buffer with 3DNow!/MMX code. Plain x86: none of it - ordinary x86 and x87 instructions, for
  an A/B or if a 3DNow! routine misbehaves. CPU time only: the card draws the same pixels either
  way."

## How the lead tests it on `.124`

```bash
ICD=<the ICD build .124 runs> bash voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/run_ab.sh quake
ICD=<same> SUPERVISED=1 bash voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/run_ab.sh doom3
```

Each stage is one clean safe-reboot round (`v56k_aa_round.py --cfg 5`): 4 chips no AA, 32-bit,
vsync off, the same ICD in both arms. The script checks every step's exit status and stops at the
first failure: `ab_check.py preflight` (no `FX_GLIDE_NO_CPU_EXTENSIONS` in the Glide key,
`system32\glide3x.dll` = `0fa2da0a`, no stray game-local `glide3x.dll`) -> the round -> `post`
(this round's `cpu:` lines, nothing left behind) -> `report` -> (quake) the two profiles and the
matched frames -> `report` again -> `ab_quake/STAGE_OK`.

| cells | C arm (system32 `0fa2da0a`) | asm arm (game-local `15408d03`) |
|---|---|---|
| Quake III 1.32c `demo four` timedemo, uncompressed | `quake3:retrogl` 640x480 x2, 1024x768 x1 | `quake3:allours` 640x480 x2, 1024x768 x1, + 640x480 with `FX_GLIDE_NO_CPU_EXTENSIONS=1` |
| Quake II timedemo | `quake2:retrogl` same | `quake2:allours` same, + the plain-x86 cell |
| which routines ran | `q3_c_prof` (`RETROGL_PROF`) | `q3_x86_prof` |
| DOOM 3 1.3 `timedemo demo1 usecache`, Low spec (second stage) | `doom3v5:retrogl` 640x480 x2 | `doom3v5:allours` 640x480 x2 |

**What proves it worked** (`ab_check.py report` checks each; exit 0 only if all hold):

1. every cell has fps, and every row's `glide3x_md5` is its arm's DLL (`retrogl` `0fa2da0a...`,
   `allours` `15408d03...`);
2. a `cpu:` line for every asm launch naming `triangles 3DNow!, triangle arrays 3DNow!,
   strips/fans 3DNow!, texture downloads 3DNow!+MMX, LFB copies MMX` (plain-x86 cells:
   `x86 asm, C, x86 asm, C, x87`);
3. the asm profile has `__trisetup_3DNow_*` and no `_internal_trisetup`; the C profile has
   `_internal_trisetup`;
4. per title and size, the asm mean against the C mean beyond the spread of the C cells; no asm
   cell more than 5 % over C (SUSPECT otherwise);
5. the Quake frames of the two arms pixel-identical;
6. no `glide3x.dll` left in a game directory; `system32\glide3x.dll` still `0fa2da0a`.

**Decision:** deploy the asm build only if it beats C beyond the noise with identical frames - and
remember that as the system Glide it would run every Glide 3 title through these routines, a wider
test than this A/B.
