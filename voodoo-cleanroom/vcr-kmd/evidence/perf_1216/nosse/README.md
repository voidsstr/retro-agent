# Mesa's SSE vs 3DNow! vertex paths on the Athlon XP (2026-12-16) - no difference

The ReinventFX article lists "SSE1-4a optimizations"; research r07 (T9a) named the zero-code A/B:
Mesa 6.2 installs its 3DNow! transforms on an AMD CPU and then lets the SSE ones override them
(`src/mesa/x86/common_x86.c`); `MESA_NO_SSE=1` keeps the 3DNow! ones. ICD 0.1.93 r8 (`d72360b1`) on
`.124` (V5 6000, 4 chips no AA, 32-bit, Athlon XP 2400+), one clean boot, A-B-A (`cfg5/`, `cells.json`):

| title | SSE (default) | `MESA_NO_SSE=1` (3DNow!) | SSE again |
|---|---|---|---|
| DOOM 3 1.3 stock exe, bump pass skipped, 640x480 | 13.2 | 13.4 | 13.3 |
| Quake III timedemo, 1024x768, uncompressed | 122.1 | 122.1 | 122.0 |

Within the A-B-A spread in both: the vertex path's instruction set is not what limits this CPU
(DOOM 3's CPU time is spread over Mesa's pipeline, emit and state validation - `../../perf_1215/doom3/`).
Nothing to change; a panel row for it would offer a choice that does nothing.
