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

## D1' - D3DFastSetup 0x01 (packed sARGB colour; credit off)

Armed line: `D3DFastSetup 1 - credit off, reserve 0, full 31, verify off, sARGB ON, W1=W0 off`.

| run | result |
|---|---|
| d3dprobe windowed / 640x480x16 / 1024x768x32 / windowed again | 42/42, 40/40, 40/40, 42/42 |
| `--tests iterexact,texpersp,tex2persp,tex2persp_fogv` | 12/12, **CRC32 = boot A's (5489afee, 132b6b7e)**: the packed colour iterates the same integers, every pixel of the quad |
| System Shock 2 on the HAL | frame **56,774 kc (35.2 fps, +1.6% on A2)**, DP2 39,887 kc, room 6,872 kc, 5,330 status reads; **30.4 setup words per triangle (A2 39.4, -23%)**; FIFO 69,090,822 entries (A2 85,904,850), 0 misses; the tram renders as on A2 (`D1_0x01/ss2_hal/s4_tram_end.png`) |

A quarter fewer words on the bus bought 1.6%: the chip, not the CPU's writes, sets SS2's HAL
frame (as boot B's credit already suggested).

## D2' - D3DFastSetup 0x11 (packed sARGB + TMU1 W from W0; credit off)

Armed line: `D3DFastSetup 11 - credit off, reserve 0, full 31, verify off, sARGB ON, W1=W0 ON`.

| run | result |
|---|---|
| d3dprobe windowed / 640x480x16 / 1024x768x32 / windowed again | 42/42, 40/40, 40/40, 42/42 |
| `--tests iterexact,texpersp,tex2persp,tex2persp_fogv` | 12/12: texpersp, tex2persp, tex2persp_fogv 0 mismatches; CRC32 = boot A's |
| System Shock 2 on the HAL | frame **56,665 kc (35.3 fps, +1.8% on A2)**, DP2 39,814 kc, room 3,724 kc, **3,662 status reads (-64%)**, **29.3 setup words per triangle (-26%)**, 0 misses |

The tram frame against A2, D1' and B: 0.01-0.02% of pixels differ in every pair - B (no payload
change) included - so that is the scene's own animation, not the bits: the payload bits are
pixel-exact in the game as in the probes.

## The verdict (System Shock 2 on the HAL, 1024x768x16, tiled targets on)

| boot | D3DFastSetup | frame kc | fps | status reads | words/tri | misses |
|---|---|---|---|---|---|---|
| A2 | absent | 57,680 | 34.7 | 10,093 | 39.4 | 0 |
| B | 0x22 credit + verify | 59,950 | 33.4 | 3,778 | 39.4 | **1177** |
| D1' | 0x01 packed colour | 56,774 | 35.2 | 5,330 | 30.4 | 0 |
| D2' | 0x11 + TMU1 W from W0 | 56,665 | **35.3** | 3,662 | 29.3 | 0 |

- **0x11 is the candidate:** pixel-exact, +1.8%, a quarter fewer words on the bus, and the
  status reads the credit was meant to save fall as far without it.
- **The credit (bit 1) stays off:** one FIFO entry short somewhere in SS2's path (1177 misses
  in 60 s), and slower even when verified.
- **The HAL frame is the chip's:** 26% fewer words bought 1.8%. The next real win for D3D
  titles is in what the chip does per triangle, not the transport.
- `D3DFastSetup` was deleted again afterwards (`reg delete ... /v D3DFastSetup /f`; the rest of
  Diag read back intact). Default-on for 0x11 waits for a multi-game check.
- **2026-12-23:** the multi-game check was Counter-Strike: Source's timedemo
  (`../perf_1223/css_fs/`): 0x11 was 5.2 % faster, with the same d3dprobe exactness results.
  Since then vcrmp.sys reads an ABSENT `D3DFastSetup` as 0x11 (`include/vcr_ioctl.h`
  `VCR_FS_DEFAULT`). "Absent" in the tables above meant 0 on the builds measured here; to
  repeat an A arm on a later build, write `D3DFastSetup` = 0.
