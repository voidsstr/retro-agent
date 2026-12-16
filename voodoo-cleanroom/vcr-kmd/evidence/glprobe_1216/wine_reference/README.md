# glprobe on the reference GL (2026-12-16)

`tools/glprobe_wine.sh --keep` on the dev host: Wine 8 in `retro-wine-gl:bookworm`
(the local `retro-wine:bookworm` plus the i386 Mesa GL libraries), Xvfb, Mesa
**llvmpipe** (LLVM 15.0.6) - OpenGL 4.5 compatibility profile, Mesa 22.3.6. The
host's RTX 5090 was off the bus (Xid 79 of 2026-12-04, `docs/host-issues-log.md`)
and the host has neither Wine nor 32-bit NVIDIA libraries, so llvmpipe - a
conformant implementation - is the reference these expected values were validated on.

The binary: `out/glprobe.exe` as `make glprobe` built it, md5 in `glprobe.md5`
(709c615f2a221122b718761210fb95f2; the build is reproducible - no PE timestamp - so a `make glprobe` of the same sources gives the same file) - the very file `glprobe_run.py` uploads.

| scenario | what | result |
|---|---|---|
| `render` | every default test, windowed 640x480, 32/24/8/8, with --dump | 43 pass, 2 info (`dot3_tex2_varying`, `dot3_doom3_varying`: exact_ok, max err 4 = their band of 3-4 + the framebuffer's 1 - LINEAR cube filtering between texels), 2 skip (`paletted`, `paletted_shared`: Mesa has no EXT_paletted_texture), 0 fail |
| `render_again` | the same | identical; `glprobe_run.py --compare` 119/119 frames identical |
| `hide_all` | `--hide-ext all` (a bare GL 1.1 ICD) | 21 pass, 26 skip, 0 fail |
| `noalpha` | `--pfd 16,16,0,0` on the 24-bit display | 35 pass, 12 skip (alpha/stencil), 0 fail |
| `rgb565` | the same on a 16-bit display: a real RGB565 framebuffer | 35 pass, 12 skip, 0 fail |
| `dll_route` | `--dll opengl32.dll` (the DLL's own wgl*) | 5/5 pass |
| `full` | `--full --res 640x480` (Xvfb refuses the CDS: -2; glprobe goes on) | 4/4 pass; the deactivation during the paced release is logged, not a loss |
| `perf` | the perf rows, 20 frames | all ran |

`results.txt` is the script's summary; `*.result` the RESULT of each scenario;
`render.log` and `full.log` the human lines. Graded DOT3 on the reference: `dot3_tex2` max err 0 and `dot3_doom3` max err 1 against the 6-bit band of 9/10 - our ICD's emulation will show its own number there. The read-back dumps (28 MB) are not kept.
