# A/B: the PREVIOUS glprobe.exe on the Mesa 6.2.2 reference - one tnl run for sixteen lights (2026-12-16)

`tools/glprobe_mesaref.sh <dir> --exe <old glprobe.exe>`: the same Mesa 6.2.2 DLL as
`../mesa622_reference/` (md5 cf4e2237), driven by the glprobe.exe of 17376e3e (md5
`c8f97961cefdae59517cbc7d2ce89d0b`, rebuilt byte for byte from that commit), the one the
first review validated.

Our ICD gives a DOT3 bump draw ONE palette per tnl pipeline run (fork `fxvb.c`
`fxCheckTexSizes` -> `fxsetup.c` `fxd3PaletteForDraw`: the light texel at the mean of
the run's unit-1 vectors). The old glprobe drew each constant-light bump pass as
sixteen `glBegin(GL_QUADS)`/`glEnd` cells with no state change between them, and Mesa
6.2's tnl buffers those into ONE run - so on the card the sixteen cells would have
shared one palette (the mean light's). Where the cells have sixteen different lights
(`dot3_tex2`, `_rgb8`, `dot3_flatmap`, `dot3_doom3`) that is wrong in nearly every cell,
by a margin that would have read as an ICD regression in the first silicon run; the
ambient rows' cells share one texel, but their coherence would have been judged over
all 64 vectors, not a cell's four (predicted from the ICD's rule; never drawn on the card).

The stub's counter (`-Wl,--wrap=_tnl_run_pipeline`) says it directly:

| test | old exe (c8f97961) | new exe (ee73c21f) |
|---|---|---|
| `dot3_tex2`, `dot3_tex2_rgb8`, `dot3_ambient`, `dot3_ambient_spread`, `dot3_flatmap` | 1 DOT3 run of 64 vertices (16 primitives) | 16 runs of 4 vertices |
| `dot3_doom3` (pass B of the interaction) | 1 run of 64 | 16 runs of 4 |
| `dot3_tex2_varying`, `dot3_doom3_varying` | 1 run of 64 | 1 run of 64 (one draw by design) |

`results.txt`: the script FAILS the old exe - 7 problems: those six DOT3 rows, and the
default run running the two rows the second review made named-only. Mesa 6.2.2's own
swrast draws DOT3 per pixel, so both builds PASS the DOT3 comparisons there; only the
run count shows what the card would have drawn. `mesa_runs_*.stats` are the counters.
