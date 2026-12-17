# impl-asmglide: the asm-setup Glide for an A/B against the deployed one (r13 section D1)

2026-12-16, clean-room lane. Built and checked offline; **not yet run on silicon** - the A/B below
is for the lead. Evidence, md5s and the full verification:
[`vcr-kmd/evidence/perf_1216/asmglide/README.md`](../../../vcr-kmd/evidence/perf_1216/asmglide/README.md).
Revised the same day after an independent review (the first version, commit `2fb4f01b` - read by
the review as `bedbe9fe`, before a rebase - overstated
what the A/B isolates, shipped the asm build without the TLS guard, and its A/B script carried on
after a failed round), and again after a second review: the round itself carried on after a cell
said THE BOARD IS WEDGED, nothing checked the ICD the round overwrites, a re-run mixed attempts,
`STAGE_OK` was a bare timestamp, the plain-x86 path was called proven on silicon, and the GCC LFB
write copies never aligned their 8-byte stores (LFB-DSTALIGN).

## What

| | md5 | fork commit | role in the A/B |
|---|---|---|---|
| `glide3x_h5_x86.dll` | `9f294b84` | **`b11235b`**, branch `retro3dfx-asm-104fa84` (pushed) | asm arm: 3dfx's asm triangle setup + 3DNow!/MMX/SSE routines chosen by CPUID, game-local |
| `glide3x_h5.dll` | `fc681e11` | `104fa84` | proves the C arm: the same code as `.124`'s `system32\glide3x.dll` `0fa2da0a` (only the path-hashed image base, link time and checksum differ) |

The branch is `104fa84` (what `.124` runs) plus five commits, which only add lines but for
LFB-DSTALIGN's two immediates changed in place; `compare_commits.txt` shows the asm DLL is the
reviewed `104fa84` asm build plus exactly six changed objects:

1. **TLS64-GUARD** (`1ac2d04`, pushed to GitHub as `retro3dfx-tls64-guard` - the first version of this
   note called it unpushed, which was wrong - cherry-picked unchanged as `383140a`):
   the asm reads the GC from the TEB's 64 inline TLS slots, so an index >= 64 now withdraws every
   board - the ICD fails the context cleanly - instead of the first triangle jumping through
   garbage. Init only.
2. **PARTIALROW-4BIT** (`14c8192`) and its **r2** (`7af6bd5`): `grTexDownloadMipMapLevelPartialRowExt`
   sent a 4- or 8-wide FXT1/DXT1 level (`max_s` 1) to columns whose asm routines
   (`_grTexDownload_3DNow_MMX`, `_MMX`) copy two dwords a step and stop only at exactly zero - an
   endless FIFO write. Now a 4-bit row with an ODD dword count goes to column 1, the Default proc
   `_grTexDownload_Default_4_8` in every table (`h5partialrow.h`; a table column rather than a direct
   call, so a lost context still gets the null routine). The C build sends the same packets as before
   and every even count and every 8/16/32-bit row - all our ICD sends - keeps its routine
   (`tests/native/test_h5_partialrow_4bit.c`, exhaustive). r1 capped the column at `max_s`, which also
   moved `max_s` 2; r2 is the rule the review asked for. One compare per partial-row call. README
   16.1 H10.
3. **CPU-PATH**: one line per process in the opt-in `RETRO_GLIDE_MAPLOG` naming the routines the
   CPU dispatch installed (read back from the pointers). Release builds compile `GDBG_INFO` out, so
   this is the only record on the box of which path a game ran. Init only; not in the C build.
4. **LFB-DSTALIGN** (`b11235b`, second review): the GCC versions of `MMX_DSTLINE4` and
   `FPU_DSTLINE4` - `grLfbWriteRegion`'s 32 bpp row copy in the asm build - tested `testl $1,
   %edi`, where 3dfx's MSVC and Watcom versions test `edi, 4`; a dword-aligned LFB pointer never has
   bit 0 set, so the one-dword step that 8-aligns the destination never ran and a row at an odd pixel
   stored every `movq`/`fistpq` 4 mod 8 (right pixels, two bus writes each). Two immediates in
   place: the A/B DLL differs from the previous one (`44c63e2e`, `7af6bd5`) in exactly those two
   bytes of code (`lfb_dstalign_vs_44c63e2e.txt`). Not reached by this A/B (our ICD never calls
   `grLfbWriteRegion`); fixed because this DLL would become the system Glide. README 16.1 H11;
   `tests/python/test_h5_lfb_dstalign.py` runs both macros, from the commit, in a 32-bit
   freestanding program with EFLAGS.AC set - exact rows, no misaligned access, and `7af6bd5`'s
   versions caught.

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
- `_grLfbWriteRegion` -> MMX/x87, the 32-bit rows 8-aligned since LFB-DSTALIGN (our ICD never
  calls it); the AA readback helpers -> MMX (not at cfg 5);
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
   refuses without `SUPERVISED=1` and a passed quake stage of the same host, asm DLL and ICD.
   **The plain-x86 path is new on silicon too**: the 2026-09-25 A/B (`c41b50d`, commit `6180d437`)
   ran only the CPUID-dispatched 3DNow! path, and nothing records a run of `xdraw2.asm`/`xdraw3.asm`
   without `GL_AMD3D` (`_trisetup_Default_*`, `_drawvertexlist`) or of the x87 LFB copies on `.124`.
   Its two cells run LAST in the unattended quake stage, and the round stops after any failed cell
   (`--stop-on-cell-failure`, exit 10), so a defect there costs no other cell and launches nothing
   more on that board.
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
8. **A stopped round can leave the asm DLL beside a game exe** (`v56k_bench` removes it only when
   its cell list finishes). The next preflight refuses while it is there; `run_ab.sh`'s stop message
   names the read-only `ab_check.py post` that lists it.
9. **The ICD**: the lanes overwrite their ICD file - Quake II/III's game-local `retrogl.dll`, DOOM
   3's `system32\retroicd.dll` - whenever its md5 differs from `ICD`, and their downgrade guard
   cannot tell 0.1.93 r1 from r10. The preflight refuses a box file that is not `ICD`
   (`ALLOW_ICD_RESTAGE=1`: a warning) and `post` requires it after.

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
- **Variable / store:** `FX_GLIDE_NO_CPU_EXTENSIONS`, `CTL_ST_GLIDE` (REG_SZ under the Glide key the
  panel already picks by `getRegPath()`'s rule, `ctl_glide_regpath`:
  `HKLM\SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide` when HKLM has `3dfxvs\Device0`,
  else the `banshee` one). The row must SHOW the value the
  games will read: Glide takes the process environment first, then HKCU's key before HKLM's, so a
  value under either key (the HKCU one too) or in the persisted environment is displayed, and
  "Plain x86" is never left set by accident - it silently changes every asm-Glide game (the A/B's
  preflight refuses to start while it is set; the CPU-PATH line names what ran).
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
ICD=voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093/opengl32_retail_v0.1.93_r10.dll \
  bash voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/run_ab.sh quake
ICD=<same> SUPERVISED=1 bash voodoo-cleanroom/vcr-kmd/evidence/perf_1216/asmglide/run_ab.sh doom3
```

Each stage is one clean safe-reboot round (`v56k_aa_round.py --cfg 5`): 4 chips no AA, 32-bit,
vsync off, the same ICD in both arms (pass the build the box runs). A stage starts from an empty
directory (an earlier attempt is moved aside, whole). The script checks every step's exit status
and stops at the first failure: `ab_check.py commands` (prints the read-only agent commands the
checks send - the eight `REGREAD`/`EXEC set` reads of `FX_GLIDE_NO_CPU_EXTENSIONS` are listed in
the evidence README, to run by hand first if wanted) -> `ab_check.py preflight` (the switch must
not read as on in the Glide key `hwcGetenv` picks, the persisted environment or the agent's;
`system32\glide3x.dll` = `0fa2da0a`; no stray game-local `glide3x.dll`; every lane's ICD file =
`ICD`; the `prof_q3_*.txt` already on the box recorded) -> the round with
`--stop-on-cell-failure` (its exit 4/6/7, and 10 after a failed cell - nothing more launched -
stop everything) -> `post` (this round's `cpu:` lines, nothing left behind, the ICD still `ICD`)
-> `report` (SUSPECT stops too) -> (quake) the two profiles and the matched frames -> `report`
again (a profile that is empty, sample-less or the box's old file is refused) ->
`ab_quake/STAGE_OK` (host, asm DLL md5, ICD md5 - the doom3 stage requires all three). Tested
without a box (`tests/python/test_h5_glide_asm_ab.py`, `tests/python/test_v56k_aa_round_stop.py`);
never run against `.124`.

| cells | C arm (system32 `0fa2da0a`) | asm arm (game-local `9f294b84`) |
|---|---|---|
| Quake III 1.32c `demo four` timedemo, uncompressed | `quake3:retrogl` 640x480 x2, 1024x768 x1 | `quake3:allours` 640x480 x2, 1024x768 x1, + 640x480 with `FX_GLIDE_NO_CPU_EXTENSIONS=1` (last in the round) |
| Quake II timedemo | `quake2:retrogl` same | `quake2:allours` same, + the plain-x86 cell (last in the round) |
| which routines ran | `q3_c_prof` (`RETROGL_PROF`) | `q3_x86_prof` |
| DOOM 3 1.3 `timedemo demo1 usecache`, Low spec (second stage) | `doom3v5:retrogl` 640x480 x2 | `doom3v5:allours` 640x480 x2 |

**What proves it worked** (`ab_check.py report` checks each; exit 0 only if all hold):

1. every cell has fps, and every row's `glide3x_md5` is its arm's DLL (`retrogl` `0fa2da0a...`,
   `allours` `9f294b84...`), and every cell of a title played the same demo frame count;
2. a `cpu:` line for every asm launch naming `triangles 3DNow!, triangle arrays 3DNow!,
   strips/fans 3DNow!, texture downloads 3DNow!+MMX, LFB copies MMX` (plain-x86 cells:
   `x86 asm, C, x86 asm, C, x87`);
3. the asm profile has `__trisetup_3DNow_*` and no `_internal_trisetup`; the C profile has
   `_internal_trisetup`; both arms' shares of every routine group that differs (incl.
   `_grLfbReadRegionOrigin`) are listed side by side;
4. per title and size, the asm mean against the C mean beyond the spread of the C cells; no asm
   cell more than 5 % over C (SUSPECT otherwise);
5. the Quake frames of the two arms pixel-identical - or, since 2026-12-16, differing only within
   the tolerance `asm-rounding` (every differing pixel within 1 LSB in every channel, on at most
   0.05 % of the frame; `vcr-kmd/evidence/perf_1216/asmglide/README.md` item 6);
6. no `glide3x.dll` left in a game directory; `system32\glide3x.dll` still `0fa2da0a`; every lane's
   ICD still `ICD`; the two profiles written by this round.

**Decision:** deploy the asm build only if it beats C beyond the noise with identical frames (or
frames within `asm-rounding`) - and remember that as the system Glide it would run every Glide 3
title through these routines, a wider test than this A/B.

## After this note: PARTIALROW-TEXBYTES on this branch (2026-12-16, the 094g final review)

The branch `retro3dfx-asm-104fa84` moved on after the A/B arm was built: `57fed0a`
(PARTIALROW-TEXBYTES) makes `grTexDownloadMipMapLevelPartialRowExt` count the dwords it hands the
download routine in `gc->stats.texBytes`. The old line, upstream code, counted
`(max_s-min_s)*rows*4` with min_s in bytes and max_s in dwords, which is negative for a row past a
quarter of its level; only `FX_GLIDE_OSD`'s TEX line (094g) and Glide's debug statistics read it.
The packets are the same (`tests/python/test_h5_partialrow_texbytes.py` runs the function's block
from both commits side by side). **The A/B arm `9f294b84` is still `b11235b`'s build** and its
evidence (`vcr-kmd/evidence/perf_1216/asmglide/BUILT_FROM`) is unchanged; the 094g integration
merged `57fed0a` (`impl-glide094.md` section 2a), so the 094g pair carries it.
