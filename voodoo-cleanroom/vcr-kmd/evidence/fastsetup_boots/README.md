# Diag\D3DFastSetup on `.124` - the vertex diet's boots (2026-12-08)

Box: `.124`, Athlon XP 2400+, Voodoo 5 6000 on vcr-kmd. Build: branch `worktree-vertex-diet`
rebased on master bbc8501b (vcrdd 94ee23c9, vcrmp 86ae679e), installed with
`tools/deploy_box.py install 192.168.1.124 --log-level 2`. Diag at install: D3DSafe=19,
D3DFeat=3 (tiled render targets + profile), D3D32=1, D3DBigTex=7, SliAA=0, LogLevel=2.
Pre-boot checks (plan): `pciInit0` = 01841328, bits 6:2 = **10**; no `SST_PCI_LOWTHRESH` under
HKLM/HKCU 3dfxvs or banshee `Device0\glide`, none in the environment.

## A - D3DFastSetup absent (the new build's baseline)

| run | result |
|---|---|
| `render` windowed (first run after boot) | **42/42**, command FIFO clean |
| `render --full 640x480x16` | **40/40** |
| `render --full 1024x768x32` | **40/40** |
| `--tests iterexact,texpersp,tex2persp,tex2persp_fogv` windowed, AFTER the fullscreen runs | 1/12: every pixel black - see below |
| `--tests gouraud,iterexact,gouraud`, `--tests clear,gouraud,iterexact` | `gouraud` and `clear` black too |
| `render` windowed again | **2/42** - the default list that passed 42/42 an hour earlier |
| `render --full 640x480x16`, then `--tests clear,gouraud,iterexact,texpersp,tex2persp,tex2persp_fogv` windowed | **18/18**: iterexact exact at all 8 corners, CRC32 rgb `5489afee` alpha `132b6b7e` (windowed 1024x768x32 desktop); texpersp, tex2persp, tex2persp_fogv 0 mismatches - **the probes are valid** |

**The windowed failures were a TILED RENDER TARGET bug (D3DFeat bit 0, master since 12-06), not
the diet and not the probes.** The flight recorder (`A_absent/vcrctl_log_after_windowed_fail.txt`):
the 1024x768x32 fullscreen session's back buffer was block 0x300000 with tiled shadow 0x900000;
that session ran at the desktop's own mode, so no mode change ran `DrvDisableDirectDraw`, which is
the only thing that clears the shadow table - and the entry outlived its surface. Every later
windowed device's back buffer was allocated on block 0x300000 and its context logged
`0 shadows, 5 resolves`: each Lock resolved the old fullscreen frame over it. The 640x480x16
session's mode change cleared the table and windowed rendering came back (18/18). Fixed by
ownership checks on every use (`include/vcr_tiledrt.h` `vcr_trt_owns`, `display/vcrdd_trt.c`).
