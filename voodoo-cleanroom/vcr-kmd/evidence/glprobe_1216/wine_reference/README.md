# glprobe on the reference GL (2026-12-16)

`tools/glprobe_wine.sh` on the dev host: Wine 8 in `retro-wine-gl:bookworm`
(the local `retro-wine:bookworm` plus the i386 Mesa GL libraries), Xvfb, Mesa
**llvmpipe** (LLVM 15.0.6) - OpenGL 4.5 compatibility profile, Mesa 22.3.6. The
host's RTX 5090 was off the bus (Xid 79 of 2026-12-04, `docs/host-issues-log.md`)
and the host has neither Wine nor 32-bit NVIDIA libraries, so llvmpipe - a
conformant implementation - is the reference these expected values were validated on.
The SECOND reference - Mesa 6.2.2's swrast built from our ICD's fork, which draws
the paletted tests llvmpipe cannot - is `../mesa622_reference/`.

The binary: `out/glprobe.exe` as `make glprobe` built it, md5 in `glprobe.md5`
(**ee73c21f4fb5f9178bbbe6adc2ff285a**; the build is reproducible - no PE timestamp -
so a `make glprobe` of the same sources gives the same file) - the very file
`glprobe_run.py` uploads. This is the build after the SECOND review of 2026-12-16
("glprobe second-review fixes" on branch worktree-glprobe): the named-only stencil2 rows, every
constant-light DOT3 cell one glDrawElements, a deactivation counted from
wglCreateContext on, `had_foreground` in the RESULT, bounded GL-error drains. (Earlier
evidence here: 709c615f at 11:30, c8f97961 at 14:34 - in git history.)

| scenario | what | result |
|---|---|---|
| `render` | every default test (50), windowed 640x480, 32/24/8/8, with --dump | 46 pass, 2 info (`dot3_tex2_varying`, `dot3_doom3_varying`: exact_ok, max err 4), 2 skip (`paletted`, `paletted_shared`: Mesa 22 has no EXT_paletted_texture), 0 fail. Every graded DOT3 bump test max err 0 (`dot3_doom3` 1) - now drawn one glDrawElements a cell; `had_foreground` true, stage `done` |
| `render_again` | the same | identical; `glprobe_run.py --compare` 121/121 frames identical |
| `explicit` | the named-only rows (GP_EXPLICIT since the second review: our ICD's software paths) | `stencil2_ext_order` and `stencil2_ext_fallback` pass, max err 0 |
| `hide_all` | `--hide-ext all` (a bare GL 1.1 ICD) | 21 pass, 29 skip, 0 fail |
| `noalpha` | `--pfd 16,16,0,0` on the 24-bit display | 35 pass, 15 skip (alpha/stencil), 0 fail |
| `rgb565` | the same on a 16-bit display: a real RGB565 framebuffer | 35 pass, 15 skip, 0 fail |
| `dll_route` | `--dll opengl32.dll` (the DLL's own wgl*) | 5/5 pass |
| `full` | `--full --res 640x480` (Xvfb refuses the CDS: -2; glprobe goes on) | 4/4 pass |
| `pace_refused` | 7 tests while `glprobe_pacehold.exe` (a test helper) holds the `vcr-pace` lock from the moment the context's switch gave it back (`pacehold.out`) | the paced `wglDeleteContext` refused after 20 s ("pace lock busy"), exit 4, stage `teardown_refused` - and the RESULT keeps all 7 tests (pass) with the error |
| `perf` | the perf rows, 20 frames | all ran |

`results.txt` is the script's summary; `*.result` the RESULT of each scenario;
`render.log`, `full.log` and `pace_refused.log` the human lines. The read-back dumps
(28 MB) are not kept.
