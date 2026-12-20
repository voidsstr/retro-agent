# ICD candidate 0.1.103-ubcolor1: `RETROGL_UBCOLOR` (clean-room lane, 2026-12-20)

**Status: built and host-tested. The `.124` A-B round (`run_ubcolor.sh`) is to run after the
`../after_h8.sh` chain. No result yet: nothing below is measured on silicon.**

## What it changes

Quake III-engine games (Quake III, RtCW, Jedi Knight II/Academy, SoF2, ...) hand every draw a
`GL_UNSIGNED_BYTE` RGBA colour array. Mesa's tnl converts it to four floats a vertex in
`_tnl_vb_bind_arrays`:

- `trans_4_GLubyte_4f_raw` computes `i / 255.0f` through `_mesa_ubyte_to_float_color_tab`.
- The fx emit then packs each float back into a byte with `fx_pack_ub` (`f * 255 + 0.5`,
  clamped, truncated).

That round trip returns the byte it started from for all 256 values. With `RETROGL_UBCOLOR` on,
the bytes go into the Glide vertex directly:

- **The deferral.** `_tnl_vb_bind_arrays` leaves such an array as the array cache's own bytes and
  makes no copy (`_ac_import_color(GL_UNSIGNED_BYTE)` returns the Raw array). The COLOR0 input
  vector is left without data.
- **The decision.** Just before the pipeline runs, `fxRunPipeline` works out from the state it
  has just validated whether only the emit reads this draw's colours. That is true only when the
  switch is on, colour is packed, and there is no software fallback, no lighting, no vertex
  program, `GL_RENDER` mode and no DOOM 3 state (`fxubcol_accept`).
- **The float copy.** Unless the draw passed that check, `_tnl_run_pipeline` makes the float
  copy before any stage runs.
- **The emit.** The emit takes the bytes only while `ColorPtr[0]` is still the deferral's
  vector. The immediate-mode and display-list paths clear the deferral.

Other details:

- **Off.** Unset, `0`, an off word or an unknown value is 0.1.102. tnl never sees the switch:
  `ColorUBDefer` is false, and the deferral returns at its first test.
- **Logging.** `C:\retrogl.log` records the setting at context creation (`ubcolor: ...`). At
  context destruction it records the totals (`ubcolor totals: ...`): how many draws were left as
  bytes, and how many of those had their floats made anyway.

**Builds and tests:**

- **Fork:** `voidsstr/retro3dfx-gl`, branch `retro3dfx-0103-ubcolor`, commit `dfcd559`. It is
  stacked on 0.1.102-strips1 (`920ded0`), so this DLL also carries `RETROGL_STRIPS`, off unless
  set.
- **DLL:** `opengl32_retail_v0.1.103ubcolor1.dll`, md5 `b8beea1c`, GL_VERSION
  `[voodoo-cleanroom 0.1.103]`. The release tag in `fxdd.c` stays 0.1.100. The DLL is not
  committed.
- **Tests:**
  - `tests/native/test_icd_ubcolor.c` checks the copy against the round trip for all 256 bytes,
    with the table made by division and by reciprocal multiply, and covers the accept table and
    the switch words.
  - `tests/python/test_icd_ubcolor_source.py` ties the native test to the fork source and lists
    every reader of the COLOR0 input.

## Why it might pay

The RtCW 1024x768x16 profile (`../../perf_1219/cull/prof_c16_ref.report.txt`) shows the cost:

- `_trans_4_GLubyte_4f_raw` takes 2.4 % of the frame.
- The emit's four packs per vertex sit inside `_emit_wgt0` (2.7 %) and `_emit_wgt0t1` (1.9 %).
- About 3-4 % of the frame is the round trip. That is the most this candidate can return, and only
  where the frame is CPU-bound.

## The round (`run_ubcolor.sh`, `cells_ubcolor.json`)

Settings:

- cfg 5, `--no-reboot`, the boot the TRILIST gate leaves.
- 1024x768x16 unless a cell says otherwise.
- RtCW cells use bilinear filtering, compressed textures and `nextdemo quit`, as in
  `../../perf_1219/cull`.

Cells, in order:

| cells | what |
|---|---|
| `q3_warm` | warm-up |
| `q3_ref` / `q3_ub` / `q3_ref_b` / `q3_ub_b` | Quake III, off-on-off-on |
| `c_warm` | warm-up |
| `c_ref` / `c_ub` ... `c_ref_c` / `c_ub_c` | RtCW, three A-B pairs |
| `c640_ref` / `c640_ub` | RtCW at 640x480 |
| `c32_ref` / `c32_ub` | RtCW at 32 bpp |
| `q3_32_ref` / `q3_32_ub` | Quake III at 32 bpp |
| `c_ub_log` | its `C:\retrogl.log` is fetched (`ubcolor totals:`) |

After the cells:

- **Pictures.** Quake III demo four is frozen at frame 300 (`../../perf_1219/trilin/trishot.py`,
  no HUD) and photographed with the switch off and on, at 16 and 32 bpp. The copy writes the same
  bytes as the round trip, so **each pair must have the same pixel md5**. The script prints
  `SAME pixels` or a `!!!` line for each pair.
- **Restore.** `restore_icd.py` puts 0.1.100 (`aa5b20e2`) back as the system ICD and the games'
  `retrogl.dll`.

## Results

(none yet)
