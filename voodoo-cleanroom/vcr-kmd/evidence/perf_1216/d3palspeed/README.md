# ICD 0.1.94 (experimental) "d3palspeed": the DOT3 palette made cheap - NOT YET RUN

Clean-room lane. Fork `retro3dfx-094-palette` `c1395e9` (= `3c5398e` the palette work + `c1395e9` the
four open audit findings of the palette path and the cheaper per-vertex loop) on 0.1.93 r10
(`26d6ee5`). Design, proofs, expected numbers and what to look at:
`voodoo-cleanroom/docs/research/doom3-v5/impl-d3palspeed.md`.

- `opengl32_retail_v0.1.94_d3pal.dll` - md5 `d473a9a61fc9233c34803a95d934462b`, 2,831,576 bytes,
  stamped `[voodoo-cleanroom 0.1.94]`. Rebuilt from `c1395e9` by a second agent: the same bytes but
  six (the PE and export-directory time stamps and the PE checksum). Against 0.1.93 r10 (`def82204`,
  `../../perf_1215/doom3_093/opengl32_retail_v0.1.93_r10.dll`): the same 5,894 functions, 5,883
  instruction-identical after address/padding normalisation; the ones that differ are the ones whose
  source changed (`fxd3_ensure` with `fxd3_download` inlined - r10's `fxd3_download` symbol is gone -
  `fxd3PaletteForDraw`, `fxd3_palette_for_setup`, `fxDoom3ReadSwitches`, `fxDDTexPalette`,
  `fxDDTexDel`, `fxMesaCreateContext`, `fxMesaDestroyContext`, `gl3DfxSetPaletteEXT`) and their two
  callers `fxSetupSingleTMU_NoLock` / `fxSetupDoubleTMU_NoLock` (one instruction each). No SSE2
  instruction (the xmm mnemonics are all SSE1, the same set as r10); `fxd3PaletteForDraw` keeps
  `rsqrtss`. (Supersedes `75e5f43f`, the never-run first build from `c1c575c` on r8.)
- `cells_d3pal.json` (round A, this ICD, one clean boot): a warm-up, A-B-A-B at 640x480
  (`RETROGL_DOT3PAL=0` against `fast`), `nodl`, the default normal maps, A-B at 1024x768. Every bump
  arm names its value, so the bench's `ICD_ENV_PINS` (which does not carry `RETROGL_DOT3PAL`) needs
  no edit.
- `cells_d3pal_r10ref.json` (round B, the r10 ICD, the same boot): a warm-up, bump on and the default
  maps - round A's `ref`/`default` against these is the per-vertex loop's own gain (exact, so no
  switch).
- `run_d3pal.sh` - round A, round B (with `V56K_ALLOW_ICD_DOWNGRADE=1`: r10 is older than the 0.1.94
  round A leaves as the system ICD, and the bench refuses a downgrade otherwise), the captures
  (`fast`, `0`, `nodl`; their `C:\retrogl.log` is where the ICD's totals are - the bench deletes that
  log before every cell), then r10 put back as the system ICD and read back.
  `../../perf_1215/doom3_093/split_retrogl.py` now keeps the `d3pal totals:` line.

Written by agents without hardware access: nothing here has run on the box yet.

## Off the box: the compiled DLL under Wine (2026-12-16) - PASS

`wine_d473a9a6/` (`results.txt`, each run's probe output `*.out` and the ICD's own
`C:\retrogl.log` `*.icdlog`), made by `voodoo-cleanroom/tools/d3pal_wine.sh <this DLL> <out>
../../perf_1215/doom3_093/opengl32_retail_v0.1.93_r10.dll`: `tools/d3pal_probe.c` draws 14 steps of
DOOM 3-shaped DOT3 bump draws (a paletted normal map through the shared palette, unit 1 a cube
under COMBINE DOT3_RGBA over per-vertex light vectors) through the ICD over a RECORDING fake
glide3x (`tools/glide3pal_gen.py`: a Voodoo5 with no hardware) that hashes, per step, the vertex
bytes the ICD sends and, at every draw call, the palette table AS THE CARD WOULD HOLD IT after h5
Glide's 6666 conversion (with the table type and both TMUs' texture sources).

- `fast` (unset), `fast` (named) and `0`: the same vertices and the same table at every draw, in
  all 14 steps; the same for `fast` and `0` under `RETROGL_DOT3=draw`. So the integer builders, the
  flat-palette key and the skipped downloads change nothing the card holds when it draws.
- Against the 0.1.93 r10 release (`def82204`): every step the same, vertices included, except the
  two the audit fixes change - a constant (stride-0) light vector (r10 kept the previous draw's
  palette and gave no per-vertex term) and a texture's own palette rewritten in place (r10 kept
  the table built from the old entries) - which differ, as they must. The rewritten per-vertex loop
  therefore sends the card r10's bytes on the compiled code (`rsqrtss` path, the one-colour cube,
  the per-vertex cube lookup, a 2-component light vector, incoherent draws), not only in the host
  test.
- `nodl` sends the same vertices and a different table in 12 of 14 steps: the comparison sees a
  stale palette.
- Palette table downloads (the fake's count, including the real table put back): vertex mode
  `fast` 20 against `0` 26 (the flat run 1 against 5; the rebuild after a texture deletion is
  equal at 6666 precision and not sent: `fast` 1, `0` 2, r10 1; a map whose own palette holds the
  shared palette's entries: `fast` 1, `0` 2), draw mode 24 against 26. The ICD's
  totals agree (`fast`: 4 flat keeps, 2 built but not sent, 4 source palettes decoded, 1 draw with a
  constant light vector; `0`: every palette built is sent), its `caps:` log is two lines ending
  `RETROGL_DEFAULT:RETROGL_DOT3PAL=fast`, and the cube kinds read `1 normalisation / 1 one colour / 1
  per-vertex lookup` in the vertex mode.

It proves what the card would be sent and hold, not speed and not a real board or Glide.
