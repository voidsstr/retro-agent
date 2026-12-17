# ICD 0.1.97 - face mode's split pieces 256 depth steps nearer (clean-room lane, 2026-12-17)

`opengl32_retail_v0.1.97.dll` - md5 **`bfe7079fda983a3db25ebfa22f964d7f`**, 2,875,583 bytes, stamped
`[voodoo-cleanroom 0.1.97]`, built by `build-mesafx-retail.sh` from fork `voidsstr/retro3dfx-gl`
**`972c3b9`** = 0.1.96 (`4e2927c`) + `bf613f8` (`FXCF_SPLIT_BIAS` 16 -> 256) + `972c3b9` (the build
tag). Why 256, with the bracket at 16, 64 and 256: [`../d3ref/README.md`](../d3ref/README.md)
section 5; the per-version log: `voodoo-cleanroom/CHANGELOG.md`.

Face mode only (`RETROGL_CUBEMAP=face`); with the defaults 0.1.97 draws what 0.1.95 draws. No SSE2
instruction in the disassembly (the same scan as `../icd096/README.md`: 0 matches).

**`.124`, 2026-12-17 08:02-08:17** (DOOM 3 demo1 with the faceid, black and white cube sets, untimed, no
AA; `../d3ref/logs/cubesets_v5_097.log`, the box ICD restored after each set): frame 1700's glass -X
2,592 px against the reference's 2,506, frame 1400's pane +X 3,403 against 3,412 (0.1.96: 1,014 and
2,954). The figures: `../d3ref/out/verify_097.txt`, `../d3ref/README.md` section 5.
