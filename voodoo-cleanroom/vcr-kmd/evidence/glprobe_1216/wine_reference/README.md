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
(**c8f97961cefdae59517cbc7d2ce89d0b**; the build is reproducible - no PE timestamp -
so a `make glprobe` of the same sources gives the same file) - the very file
`glprobe_run.py` uploads. (The first evidence here was 709c615f, 2026-12-16 11:30,
before the r7-r10 DOT3 rows, `stencil2_ext_fallback` and the teardown fix.)

| scenario | what | result |
|---|---|---|
| `render` | every default test (52), windowed 640x480, 32/24/8/8, with --dump | 48 pass, 2 info (`dot3_tex2_varying`, `dot3_doom3_varying`: exact_ok, max err 4 = their band of 3-4 + the framebuffer's 1 - LINEAR cube filtering between texels), 2 skip (`paletted`, `paletted_shared`: Mesa 22 has no EXT_paletted_texture), 0 fail. The rows added after the first evidence - `dot3_tex2_rgb8`, `dot3_ambient`, `dot3_ambient_spread`, `dot3_flatmap`, `stencil2_ext_fallback` - max err 0 |
| `render_again` | the same | identical; `glprobe_run.py --compare` 124/124 frames identical |
| `hide_all` | `--hide-ext all` (a bare GL 1.1 ICD) | 21 pass, 31 skip, 0 fail |
| `noalpha` | `--pfd 16,16,0,0` on the 24-bit display | 35 pass, 17 skip (alpha/stencil), 0 fail |
| `rgb565` | the same on a 16-bit display: a real RGB565 framebuffer | 35 pass, 17 skip, 0 fail |
| `dll_route` | `--dll opengl32.dll` (the DLL's own wgl*) | 5/5 pass |
| `full` | `--full --res 640x480` (Xvfb refuses the CDS: -2; glprobe goes on) | 4/4 pass; the deactivation during the paced release is logged, not a loss |
| `pace_refused` | 7 tests while `glprobe_pacehold.exe` (a test helper) holds the `vcr-pace` lock from the moment the context's switch gave it back (`pacehold.out`) | the paced `wglDeleteContext` refused after 20 s ("pace lock busy"), exit 4, stage `teardown_refused` - and the RESULT keeps all 7 tests (pass) with the error |
| `perf` | the perf rows, 20 frames | all ran |

`results.txt` is the script's summary; `*.result` the RESULT of each scenario;
`render.log`, `full.log` and `pace_refused.log` the human lines. Graded DOT3 on the
reference: every bump-pass test max err 0, `dot3_doom3` max err 1, against the 6-bit
band of 9/10 - our ICD's emulation will show its own number there. The read-back
dumps (28 MB) are not kept.
