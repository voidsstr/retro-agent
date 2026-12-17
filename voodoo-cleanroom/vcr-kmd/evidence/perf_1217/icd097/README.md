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

## Timed against 0.1.94 in one boot (2026-12-17 08:50-09:51, cfg 5, no AA)

`run_097.sh` (output `run_097.out`): `v56k_aa_round.py --cfg 5 --no-reboot --no-shots`, cells
`cells_097.json` on 0.1.97 then `cells_097_ref094.json` on 0.1.94 (`V56K_ALLOW_ICD_DOWNGRADE=1`),
each staged as the system ICD; logs `round_097.log`, `round_097_ref094.log`, per-cell results in
`round_097/` and `round_097_ref094/`. DOOM 3 1.3 timedemo demo1, Quake III 1.32c demo four.

| cell | 0.1.97 | 0.1.94 |
|---|---|---|
| DOOM 3 640x480x32, bump mapping (warm-up, then two timed) | 12.2 / 12.2 / 12.2 | 11.7 / 11.7 / 11.7 |
| DOOM 3 1024x768x32, bump mapping | 9.6 | 9.5 |
| DOOM 3 640x480x32, `RETROGL_CUBEMAP=face` (two runs) | 12.1 / 12.1 | - |
| DOOM 3 1024x768x32, `RETROGL_CUBEMAP=face` | 9.6 | - |
| Quake III 1024x768x32 (warm-up, then two timed) | 121.9 / 122.1 / 122.0 | 121.7 / 121.8 / 121.9 |

- **At parity or better everywhere.** The DOOM 3 gain is 0.1.95's (`RETROGL_VBO=doom3`; 0.1.95 read
  12.1-12.2 in `../d3sky/`); 0.1.96/0.1.97 change face mode only.
- **Face mode costs 0.1 fps at 640x480 (under 1 %) and nothing measurable at 1024x768.**
- The system ICD read back `679f8c11` (0.1.94) after the rounds; the lead then made 0.1.97 the
  system ICD at 09:57 (`C:\WINDOWS\system32\retroicd.dll` read back `bfe7079f`; no game running).
  Neither Quake folder held a game-local `retrogl.dll` (the bench stages one for each run).
- Face mode stays opt-in: a t offset of about two texels in the glass is open
  (`../d3ref/README.md` section 5, `../d3ref/out/st_perpixel_1700_097.txt`).
