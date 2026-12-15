# ICD 0.1.90 `RETROGL_COLOR16` - the pixel format a game is handed, checked off the box (2026-12-15)

Clean-room lane: our MesaFX ICD (fork `retro3dfx-gl`, branch `retro3dfx-090`,
commit `d10bcc6`), built 0.1.90 (`opengl32_retail.dll`, md5
`88cda2af6bf1469c7bd90bfa77e1baca`), against 0.1.89 (md5 `d1bcbea3...`, fork
`676acf3`). **Nothing here ran on the Voodoo 5 6000.** No fleet box was
contacted.

## What was run

`voodoo-cleanroom/tools/pfprobe_wine.sh` runs in the local `retro-wine:bookworm`
image (Wine 8):

    bash voodoo-cleanroom/tools/pfprobe_wine.sh <0.1.90 dll> <outdir>
    bash voodoo-cleanroom/tools/pfprobe_wine.sh <0.1.89 dll> <outdir> --expect 0.1.89

- `tools/pfprobe.c` LoadLibrarys the ICD by path and calls the ICD's OWN
  `wglChoosePixelFormat` and `wglDescribePixelFormat`, so Windows' opengl32 and
  its matcher are not involved.
- `tools/glide3stub_gen.py` generates a fake retail `glide3x.dll` from the ICD's
  own import table. It reports one Voodoo5 (4 chips, 64 MB, 2 TMUs, PIXEXT); every
  other call returns 0.
- The displays are two Xvfb servers: depth 24 (Windows sees 32 bpp) and depth 16
  (16 bpp). Each scenario checks that its display came up at that depth, because a
  scenario on the wrong depth would prove nothing.
- The requests (`scenarios.txt`):
  - Quake II's `ref_gl` request: 24-bit colour, 32-bit Z, `dwFlags` 0x25;
  - a 16/16 request (Quake III `r_colorbits 16`);
  - 32-bit colour with 8 alpha and 8 stencil (an SDL/GLFW default).
- `RETROGL_COLOR16` is unset, `0`, `1`, `1 ` (trailing space) or `yes`.

No context is created and no board is opened: the pixel format is chosen before
either. The probe says which format a game is HANDED. It says nothing about
Glide, the board or speed.

## Result: both builds ALL SCENARIOS MATCH their own rule

`results_0190.txt` and `results_0189.txt` hold each scenario's verdict, its
RESULT line and the ICD's own `wglChoosePixelFormat` log lines.

| scenario | display | `RETROGL_COLOR16` | request | 0.1.89 | 0.1.90 |
|---|---|---|---|---|---|
| d32_q2_unset | 32 bpp | unset | Quake II | #6 | #6 |
| d32_q2_on | 32 bpp | `1` | Quake II | #6 | #6 |
| d32_q3_on | 32 bpp | `1` | 16/16 | #2 | #2 |
| cds16_q2_on | 32 bpp, CDS to 16 refused | `1` | Quake II | #6 | #6 |
| d16_q2_unset | 16 bpp | unset | Quake II | #6 | #6 |
| d16_q2_off0 | 16 bpp | `0` | Quake II | #6 | #6 |
| d16_q2_on | 16 bpp | `1` | Quake II | #6 | **#2** |
| d16_q2_onsp | 16 bpp | `1 ` | Quake II | #6 | **#2** |
| d16_q2_yes | 16 bpp | `yes` | Quake II | #6 | #6 |
| d16_q3_unset | 16 bpp | unset | 16/16 | #2 | #2 |
| d16_q3_on | 16 bpp | `1` | 16/16 | #2 | #2 |
| d16_sdl_unset | 16 bpp | unset | 32 + alpha + stencil | #6 | #6 |
| d16_sdl_on | 16 bpp | `1` | 32 + alpha + stencil | #6 | **#4** |

- #6 is ARGB8888 with a 24-bit Z and 8-bit stencil, #2 is RGB565 with a 16-bit
  Z, #4 is ARGB1555 with a 16-bit Z.
- The two builds choose differently only where `RETROGL_COLOR16=1` meets a
  16-bpp display.
- With the switch off (unset, `0`, `yes`), and for every 16/16 request, the ICD
  writes the same log lines in both builds (timestamps, pids and the fake
  Glide's load address aside). With the switch on, 0.1.90 adds one line saying
  the display depth it read and what it matched. On a 32-bpp display that is
  32-bit, so the format stays #6.
- The check is not one that can only pass: judged against the other build's
  rule, each run fails on exactly `d16_q2_on`, `d16_q2_onsp` and `d16_sdl_on`.
- **Wine refused the CDS** (`cds_rc` -2, `DISP_CHANGE_BADMODE`), so
  `cds16_q2_on` stayed on the 32-bpp display and correctly kept #6. Quake II's
  own route - CDS to 16 bpp, then the request - therefore still needs the
  hardware run.
