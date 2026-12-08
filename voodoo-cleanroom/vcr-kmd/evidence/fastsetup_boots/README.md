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

## A2 - D3DFastSetup absent, the stale-shadow fix in (THE baseline for B-D2)

Build: the A build + d2bfd92c/ac3f1ef0 (vcrdd e8901ec5, vcrmp 93e74a88), `deploy_box.py install
--log-level 2`, boot clean (BootAttempts 0, LastPhase 303).

| run | result |
|---|---|
| `render` windowed | **42/42** |
| `render --full 1024x768x32` (the desktop's own mode: the run that left stale entries in A) | **40/40** |
| `render` windowed again | **42/42** (A: 2/42) - the flight recorder shows the fix at work: `stale tiled shadow 640000 for 40000 dropped (draw): was 1024x768 p4096` / `stale shadow 640000: block 40000 now 256x256 pitch 1024 caps 10006040`, and the old FRONT buffer's entry (the desktop's own block 3d00000) dropped at the windowed Present's blit (`caps 4200`) - before the fix that blit could have copied the old shadow onto the desktop |
| `--tests iterexact,texpersp,tex2persp,tex2persp_fogv` windowed | **12/12**, CRC32 rgb `5489afee` alpha `132b6b7e` = boot A's: the fix changes no pixel |
| `render --full 640x480x16` | **40/40** |
| System Shock 2 on the HAL (`tools/ss2_hal_run.py`, ddglide off by ini, 60 s of the tram at 1024x768x16) | see below |

**Still open:** no `VcrDdTrtForget` line (513/39) appeared for any of the session's three
shadows - the chain's `DestroySurface` never named their blocks (it is registered:
`DDHAL_SURFCB32_DESTROYSURFACE`). The ownership check makes the leftovers harmless; the Z's
entry (block 340000) keeps its 3 MB until a surface reuses the block or the PDEV goes. Why the
runtime skips it is for a later build with a DestroySurface log line.

**SS2 on the HAL, boot A2** (`A2_trt_fix/ss2_hal/vcrctl_log.txt`, D3DFeat bit 1 profile, four
full 256-frame windows; Athlon XP 2400+ = 2.0 GHz):

| per frame | A2 |
|---|---|
| frame time | 57,070 kc (28.5 ms, **~35 fps**) |
| Direct3D DP2 time | 40,820 kc (5 calls) |
| FIFO room checks | 11,490 kc, **10,085 status reads** |
| sync / Lock / tiled copies | 7,170 kc / 3,690 kc / 7,180 kc (2 copies) |
| setup words per triangle (session) | **39.4** (78,779,727 for 1,999,712) |
| session FIFO | 19,073,111 reads, 12,232,297 waits, 0 misses |

## B - D3DFastSetup 0x22 (FIFO credit + verify) - STOPPED: misses in System Shock 2

Armed line: `D3DFastSetup 22 - credit ON, reserve 10, full 31, verify ON, sARGB off, W1=W0 off`.

| run | result |
|---|---|
| d3dprobe windowed / 640x480x16 / 1024x768x32 / windowed again / explicit probes | 42/42, 40/40, 40/40, 42/42, 12/12; CRC32 = A's (5489afee, 132b6b7e); **0 misses** in all five contexts, no 513/36 |
| **System Shock 2 on the HAL** (60 s of the tram) | `context 1 FIFO: 6266893 reads, 11581 waits, 75450498 entries, **1177 misses**`; the first four 513/36 lines: `status 63ac (12 free) < credit 3 + reserve 10`, `status 63ae (14 free) < credit 5 + reserve 10` x3 - **always ONE entry short**: some write in SS2's path (not in d3dprobe's) puts one entry in the FIFO without charging the credit |

Per the plan, a miss means stop: without verify (boot C) those writes would go into a FIFO with
one entry fewer than the credit believes. Verify re-based on every miss, so boot B itself was safe.

**And the credit made SS2 slower** (full 256-frame windows, A2 7, B 6; A2's windows agree to
0.06%):

| per frame | A2 | B (0x22) |
|---|---|---|
| frame time | 57,680 kc (34.7 fps) | **59,950 kc (33.4 fps)** |
| Direct3D DP2 time | 40,860 kc | 43,406 kc |
| FIFO room time | 11,613 kc | 3,907 kc |
| status reads | 10,093 | 3,778 |

The status reads fell 63% and the time came back elsewhere in the DP2 calls - the FIFO polls
were the CPU waiting for the chip, and without them it waits in the writes (a full PCI FIFO
stalls the bus) - SS2's HAL frame is bound by the transport/chip, not by the polling. The
payload bits (0: packed sARGB, 4: TMU1 W from W0 - ~30% fewer setup words) attack the transport
itself and do not need the credit, so the next boots are **0x01** and **0x11**, credit off
(the plan's 0x03/0x13 both carry bit 1). The off-by-one is open.
