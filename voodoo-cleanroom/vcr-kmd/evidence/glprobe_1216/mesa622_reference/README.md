# glprobe on the SECOND reference: Mesa 6.2.2's software renderer, from our ICD's own fork (2026-12-16)

`tools/glprobe_mesaref.sh` on the dev host. The DLL is Mesa 6.2.2's GDI `opengl32`
(the path the fork's `Makefile.mgw` still builds without `FX=1`: core + swrast +
swrast_setup + tnl, `drivers/windows/gdi/wmesa.c` + `wgl.c`), built from the ICD
fork `voidsstr/retro3dfx-gl` at **26d6ee5** (ICD 0.1.93 r10) - `git archive` of
the shared clone, its tracked FX objects deleted, and only BUILD changes: the GDI
driver's backslash includes made portable, `tools/glprobe_mesaref_stubs.c` (the
profiling counters the fork's tnl counts into, the `RETROGL_TNL_COMPACT` word the fx
driver would set, the compaction counters and the tnl pipeline-run counter written to
a stats file), and two LINK options: `-Wl,--wrap=_tnl_run_pipeline` (wmesa.c's
`tnl->Driver.RunPipeline` lands in the stub's counter, which calls the real one) and
`-Wl,--no-insert-timestamp`.

`mesa622.dll` md5 **`cf4e2237bc1807468002cedfcc2f22dd`** (`mesa622.key`: revision +
stub md5 + link options) - and a SECOND build into another directory
(`glprobe_mesaref.sh <dir> --build-only`) gave the same bytes
(`mesa622_second_build.md5`; PE header and export directory timestamps 0). Before
the second review two builds of one key gave 8c8f1ff0 and 754ab65e: the md5 the
evidence quoted could not be made again. `glprobe.exe` md5
`ee73c21f4fb5f9178bbbe6adc2ff285a` - the very build `glprobe_wine.sh` validated on
llvmpipe (`../wine_reference/`). glprobe reaches it through `--dll` (the DLL's own
wgl*), under Wine 8 in `retro-wine-gl:bookworm`. GL_VERSION `1.5 Mesa 6.2.2`, RGBA
8888, depth 16, stencil 8.

**Why.** llvmpipe (the first reference) has no `EXT_paletted_texture`: the
`paletted` pair and the DOT3 tests' PALETTED normal map - the path our ICD's DOT3
emulation takes - had never been drawn by any GL. And this is our ICD's own core:
its software fallback, `tnl/t_array_api.c`'s compaction, and what one tnl pipeline
RUN is (our ICD gives each DOT3 run one palette).

| scenario | result |
|---|---|
| `mesa_render` (every default test) | 39 pass, 2 info, 5 skip (FXT1, S3TC x3, ATI_separate_stencil: not exposed), the known Mesa 6.2.2 deviations below seen, nothing else; `had_foreground` true |
| `mesa_explicit` (the named-only rows: `stencil2_ext_order`, `stencil2_ext_fallback`) | both the known `_SWSETUP_NEW_RENDERINDEX` deviation below - 6/6 known deviations seen across the two runs |
| `paletted`, `paletted_shared` | **pass, max err 0** |
| DOT3 bump tests on the PALETTED map (`unit0: paletted_shared`) | `dot3_tex2`, `dot3_tex2_rgb8`, `dot3_doom3` pass (max err 3, band 9/10); `dot3_ambient`, `dot3_ambient_spread` pass (max err 6) |
| `mesa_runs_<test>` - each DOT3 bump test ALONE, its DOT3 pipeline runs counted (`mesa_runs_*.stats`) | every constant-light test **16 runs of 4 vertices** (one glDrawElements a cell, as DOOM 3 draws a surface); `dot3_tex2_varying` and `dot3_doom3_varying` 1 run of 64 (one draw by design). The previous glprobe.exe drew each of those sixteen-cell passes as ONE run of 64 vertices: `../mesa622_oldexe_ab/` |
| `mesa_compact0` / `mesa_compact1` (the six draw tests, `RETROGL_TNL_COMPACT=0` / `=1`) | all pass both ways; **47/47 frames identical**; the counters: off - 194 draws through the per-index loopback, nothing compacted; on - 17 on Mesa's own range path, 173 rebased, 21 gathered (69 chunks), 0 loopback |

**Mesa 6.2.2's own deviations from GL** (`KNOWN` in the script; each must be seen -
one no run reaches FAILS the script since the second review):

- `dot3_primary` approx (max err 7), `dot3_flatmap` approx (4): `swrast/s_texture.c`
  `texture_combine` computes DOT3 on 8-bit channels as `sum((a-128)(b-128)) >> 6` -
  it undershoots GL's `4(a-.5)(b-.5)` by up to ~5 at the top of the range;
- `dot3_rgba` fail (192): the same function ends with alpha = red for DOT3_RGBA - the
  red AFTER `RGB_SCALE`; GL 1.3 section 3.8.13 scales alpha by `ALPHA_SCALE` (llvmpipe
  does): wrong at RGB_SCALE 2 and 4;
- `stencil2_ext` (default run), `stencil2_ext_order`, `stencil2_ext_fallback`
  (`mesa_explicit`) fail: `swrast_setup/ss_context.c` re-picks its triangle path - the
  one that computes `ctx->_Facing` for two-sided stencil - on
  `_NEW_POLYGON|_NEW_LIGHT|_NEW_PROGRAM` (`_SWSETUP_NEW_RENDERINDEX`), not on
  `_NEW_STENCIL`: switched on with no polygon change after it, back faces take the
  FRONT state. With `_NEW_STENCIL` added to that mask (a diagnostic build, not kept)
  all three pass, max err 0. Our ICD's fx driver re-picks on ENTERING software
  (`fxtris.c` `fxCheckIsInHardware`: `_swsetup_Wakeup`), so it escapes this unless
  two-sided stencil is switched on while it is ALREADY in software - which is what
  `stencil2_ext_fallback` draws for the card (named-only: it runs the ICD's software
  span path, LFB write locks on the 4-chip board).

`results.txt` is the script's summary; `mesa_*.result` the RESULTs, `mesa_*.stats`
the counters, `mesa_render.log` the human lines. The read-back dumps (`--keep`) and
the DLL are not kept: the script rebuilds both, byte for byte.
