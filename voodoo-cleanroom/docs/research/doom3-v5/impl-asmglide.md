# impl-asmglide: the asm triangle-setup Glide from the deployed commit (r13 section D1)

2026-12-16, clean-room lane. Built and checked offline; **not yet run on silicon** - the A/B below
is for the lead. Evidence, md5s and the full verification:
[`vcr-kmd/evidence/perf_1216/asmglide/README.md`](../../../vcr-kmd/evidence/perf_1216/asmglide/README.md).

## What

Both h5 Glide variants built from fork `voidsstr/retro3dfx-glide` **`104fa84`** - the commit
`.124` runs (`system32\glide3x.dll` `0fa2da0a`) - with `build-stack.sh`'s own arguments:

| | md5 | triangle setup |
|---|---|---|
| `glide3x_h5_x86.dll` | `08255677` | 3dfx's asm + 3DNow!/MMX/SSE specialisations, chosen at run time by CPUID |
| `glide3x_h5.dll` | `fc681e11` | C (`GLIDE_USE_C_TRISETUP`) - the same code as the deployed `0fa2da0a` |

No Glide source changed and there is no fork branch. Repo changes: `build-stack.sh --h5-only`
(only the two h5 variants, no gl clone), `tools/glide_dll_check.py` (XP SP3 imports,
instruction sets, a rebased same-code comparison), `tools/xp_exports/ddraw.dll.txt` (XP SP3
ddraw exports from the fleet image), `tests/python/test_h5_glide_asm_build.py`.

## Why

r13 D1 maps the article's "SSE1/2/3/4/4a optimizations" and "a new Glide3 DLL" onto our stack:
the Athlon XP 2400+ can run 3DNow!, 3DNow!+, MMX(+) and SSE1 (SSE2 and later are `#UD`), and our
h5 Glide already has 3dfx's CPUID-dispatched asm setup - but the only asm build, the main tree's
`out/glide3x_h5_x86.dll` from 2026-09-25 (`c41b50d`), predates six fork commits the box now runs,
so it could not be A/B'd against the deployed DLL without changing more than the setup.

The C build is proved to be the deployed DLL (the md5 differs only by ld's path-hashed auto image
base, the link time and the checksum: relinked at `0x6f6c0000`, 9 bytes differ, all of them in those
fields), so the A/B isolates exactly one thing: C vs asm triangle setup.

## What the Athlon XP runs

`gpci.c` installs the specialisations in source order MMX, SSE, 3DNow!, SSE2 (SSE2 not built), so
on a CPU with both SSE and 3DNow! the 3DNow! set wins:

- `grDrawTriangle` -> `xdrawtri.asm` -> **`_trisetup_3DNow_win_cull_valid`** (or `_win_nocull_valid`,
  `_win_cull_invalid`, `_win_nocull_invalid` by cull mode and state validity);
- `grDrawVertexArray(GR_TRIANGLES)` / `grDrawVertexArrayContiguous(GR_TRIANGLES)` ->
  **`_grDrawTriangles_3DNow`**; strips and fans -> **`_grDrawVertexList_3DNow_Window`**;
- texture downloads -> **`_grTexDownload_3DNow_MMX`** (all but the narrowest mip levels).

The C build runs `_trisetup_Default_*` -> `_internal_trisetup`, `_grDrawTriangles_Default`,
`_grDrawVertexList`, `_grTexDownload_Default_*`.

## Cost: CPU vs card

- **CPU only.** The setup computes the cull sign and copies each vertex into the command FIFO;
  3DNow! does the arithmetic two floats at a time and moves the vertex data through MMX registers.
  The packets the card receives should be the same (same vertex data, same packet headers), so it
  draws the same pixels at the same cost - the matched frames below check that rather than assume
  it.
- **Ceiling.** Quake III 1024x768x32 on four chips: Glide 33.3 % of the render thread, of which
  `_internal_trisetup` 7.0 % (+ `grDrawTriangle` 1.8 %, `grDrawVertexArray` 1.4 %,
  `_grTexDownload_Default_32_WideS` 1.3 %); the rest waits on the card
  (`_grCommandTransportMakeRoom` 6.3 %, `_grSstStatus` 6.1 %). DOOM 3 640x480: triangle
  submission 9.3 % (r07). A good part of the setup time is the FIFO stores, which 3DNow! does not
  shorten.
- **Expected:** 0 to +3 % where the CPU limits (Quake II and III at 640x480 on four chips), about
  0 where the card limits. On 2026-09-25 the `c41b50d` asm build gave Quake II 221.9 -> 225.5 fps
  (+1.6 %) and Quake III 133.2 -> 133.8 (+0.5 %) at 320x240 on one chip, and was within 3 % at four
  chips.

## Risks

1. **TLS index >= 64.** The asm reads the GC straight from the TEB's 64 inline TLS slots
   (`[fs:18h] + 0xE10 + 4*index`). `initThreadStorage()` only reports a larger index through the
   error callback, and our ICD's callback returns, so Glide would carry on and the first triangle
   would jump through garbage. `.124` has handed out low indices (h3 measured 18). The fix exists
   on the unpushed local branch `retro3dfx-tls64-guard` (`1ac2d04`, over `0401004`); **port it to
   `104fa84` before this build becomes the system Glide.** Not in this build on purpose (it would
   no longer be `104fa84`).
2. **This exact build has not run on silicon.** Nothing in the triangle path changed since
   `c41b50d`, which ran Quake II/III matrices on 1 and 4 chips with 0 failed cells; the asm struct
   offsets are identical to the ones `fxgasm.c` printed when run on `.124`.
3. **CPU probes.** `cpuid.c` probes each feature under `signal(SIGILL)` + `setjmp`/`longjmp`
   (three extra msvcrt imports, all on XP SP3). On the Athlon XP every probed feature exists and the
   SSE2 probe (the image's only SSE2 instruction, `xorpd`) is never reached, so no probe faults.
4. **Image base** `0x66cc0000` instead of the deployed `0x6f6c0000` - no per-frame effect.

## Switches

No new switch. The asm build reads one that 3dfx shipped:

| variable | values | default | read by |
|---|---|---|---|
| `FX_GLIDE_NO_CPU_EXTENSIONS` | unset/`0` = CPUID dispatch (3DNow! here); `1` = plain x86 asm (`_trisetup_Default_*` from `xdraw2.asm`, no MMX/3DNow!/SSE procs) | unset | asm build only, `hwcGetenv` (environment, then HKCU, then the Glide key under HKLM) at `grGlideInit`; the C build never reads it |

The DLL choice itself is the A/B: game-local `glide3x.dll` (v56k_bench `allours` lanes) vs
`system32`.

Panel row (for the lead to add with the others; not added here):

- **Label:** "Glide CPU path (asm Glide only)"; group "Other"; flags `CTL_F_R_GLIDE`,
  `CTL_F_EXPERIMENTAL`; when `CTL_WHEN_LAUNCH`.
- **Variable / store:** `FX_GLIDE_NO_CPU_EXTENSIONS`, `CTL_ST_GLIDE` (REG_SZ under the Glide key,
  `HKLM\SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide`).
- **Choices:** "Auto - 3DNow!/MMX/SSE by CPUID" = absent (default); "Plain x86" = `1`. No
  `RETRO3DFX_CAP` marker exists (no Glide change), but the variable NAME is in the asm build's
  image and not in the C build's (`strings`: 1 vs 0): a `mem_find` of `FX_GLIDE_NO_CPU_EXTENSIONS`
  in the Glide the games load, as `3dfxctl.c` already does for `RETRO3DFX_SLIAA_GUARD`, tells
  the two apart - say "the installed Glide (C setup) ignores this" rather than offer a value
  that changes nothing.
- **Help:** "Only the asm-setup Glide (glide3x_h5_x86.dll) reads this; the deployed C build
  ignores it. Auto: on the Athlon XP, Glide builds each triangle's packet and copies textures with
  3DNow!/MMX code. Plain x86: the same work in ordinary x86 instructions - for an A/B, or if a
  3DNow! routine misbehaves. CPU time only: the card draws exactly the same triangles either way."

## How the lead tests it on `.124`

`evidence/perf_1216/asmglide/run_ab.sh` + `cells_ab.json` (not run): **one clean safe-reboot
round** (`v56k_aa_round.py --cfg 5`), 4 chips no AA, 32-bit, vsync off, the ICD the box runs now
in both arms (`ICD=<path> bash run_ab.sh`).

| cells | C arm (system32 `0fa2da0a`) | asm arm (game-local `08255677`) |
|---|---|---|
| Quake III 1.32c `demo four` timedemo, uncompressed | `quake3:retrogl` 640x480 x2, 1024x768 x1 | `quake3:allours` 640x480 x2, 1024x768 x1, + 640x480 with `FX_GLIDE_NO_CPU_EXTENSIONS=1` |
| Quake II timedemo | `quake2:retrogl` same | `quake2:allours` same, + the plain-x86 arm |
| DOOM 3 1.3 `timedemo demo1 usecache`, Low spec | `doom3v5:retrogl` 640x480 x2 | `doom3v5:allours` 640x480 x2 |
| proof of which setup ran | `q3_c_prof` (`RETROGL_PROF`) | `q3_x86_prof` |

Cells alternate A-B-A-B after a warm-up per title. DOOM 3 runs `DOOM3_V5.exe`, the only DOOM 3
lane that stages a game-local Glide; the stock exe would need `system32\glide3x.dll` swapped
(back it up, check its md5, restore `0fa2da0a` and check again).

**What proves it worked:**

1. The `allours` rows name our h5 glide3x md5 `08255677` (game-local; the Quake II/III ones with
   an api column ending `-x86`), the `retrogl` rows `0fa2da0a` (system32).
2. `icdprof.py` (run by `run_ab.sh`): the asm profile has Glide samples in `__trisetup_3DNow_*`,
   `_grDrawTriangles_3DNow@12.*`, `_grDrawVertexList_3DNow_Window@20.*` and **no
   `_internal_trisetup`**; the C profile has `_internal_trisetup` (7.0 % on 2026-12-15).
3. fps: asm minus C at 640x480 larger than the spread between the two C cells. Expect 0 to +3 %,
   most in Quake II. The plain-x86 arm shows how much of any gain is 3DNow! rather than asm.
4. Frames: `run_ab.sh` ends with `v56k_shots.py --stack retrogl` / `--stack allours` (Quake III
   and II, 640x480x32, the engine's lossless capture at a fixed demo frame, same boot). They should
   be identical; any difference is a finding.
5. No failed cell, no fatal Glide error (`TLS index higher than 64` above all) in the ICD log,
   clean unmaps in `C:\RETRO_AGENT\cr\maplog.txt`.
6. Afterwards no `glide3x.dll` in `C:\Games\Quake3-TeamArena`, `C:\Games\Quake2Complete` or
   `C:\Games\Doom3`, and `system32\glide3x.dll` still `0fa2da0a`.

**Decision:** deploy the asm build only if it beats C beyond the noise with identical frames, and
only after the TLS64 guard is ported to it.
