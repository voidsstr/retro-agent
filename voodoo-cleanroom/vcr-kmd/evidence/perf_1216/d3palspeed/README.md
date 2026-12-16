# ICD 0.1.94 (experimental) "d3palspeed": the DOT3 palette made cheap - NOT YET RUN

Clean-room lane. Fork `retro3dfx-094-palette` `c1c575c` on 0.1.93 r8 (`975be02`). Design, proofs,
expected numbers and what to look at: `voodoo-cleanroom/docs/research/doom3-v5/impl-d3palspeed.md`.

- `opengl32_retail_v0.1.94_d3pal.dll` - md5 `75e5f43fa10adba355a4ee87269ebf13`, 2,830,360 bytes,
  stamped `[voodoo-cleanroom 0.1.94]`. Against 0.1.93 r8 (`d72360b1`): the same 189 imports and 966
  exports, no SSE2 instruction, and 5,882 of 5,892 functions instruction-identical after
  address/padding normalisation - the ones that differ are the ones whose source changed
  (`fxd3_ensure` with `fxd3_download` inlined, `fxd3PaletteForDraw`, `fxd3_palette_for_setup`,
  `fxDoom3ReadSwitches`, `fxDDTexPalette`, `fxDDTexDel`, `fxMesaCreateContext`,
  `fxMesaDestroyContext`, `gl3DfxSetPaletteEXT`) and `fxDDChooseTextureFormat` (one alignment
  padding instruction).
- `cells_d3pal.json`, `run_d3pal.sh` - three matched-frame captures (`fast`, `0`, `nodl`) and one
  clean-boot round on `.124` (cfg 5): A-B-A-B at 640x480, `nodl`, the default normal maps, A-B at
  1024x768. Add `"RETROGL_DOT3PAL": ""` to `v56k_bench.py`'s `ICD_ENV_PINS` first.

Written by an agent without hardware access: nothing here has run on the box yet.
