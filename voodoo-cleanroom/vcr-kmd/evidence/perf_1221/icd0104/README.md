# ICD 0.1.104 on the V5 6000: the release gate (clean-room lane, 2026-12-21)

**Result: 0.1.104 passes.** With `RETROGL_UBCOLOR` on (its default), Quake III at 1024x768x16
is 2.8 % faster than the same DLL with the switch off, and Serious Sam TSE is 1.8 % faster. Every
other title is equal. The 32 bpp frames are identical to the switch-off arm. Deploying it is
step `../deploy0104/`, the last one in `../QUEUE.txt`.

## The candidate

| | |
|---|---|
| what | 0.1.103-ubcolor1 (`RETROGL_CULL`, `RETROGL_TRILINEAR`, `RETROGL_STRIPS`, all off unless set) + the 0.1.100-stkprof stack profiler (`RETROGL_PROF_STACK`, off unless set), with **`RETROGL_UBCOLOR` on by default**: a `GL_UNSIGNED_BYTE` colour array goes into the vertex as its own bytes when only the emit reads it, instead of the round trip through floats |
| fork | `voidsstr/retro3dfx-gl` branch `retro3dfx-0104`, `372aa8a` |
| DLL | `opengl32_retail_v0.1.104.dll`, md5 `c8a1f86d...` |
| arms | one DLL, one switch: the default (on) against `RETROGL_UBCOLOR=0`, the 0.1.100 path |

## The run

- **Setup:** the boot the 094i no-AA gate left (`../glide094i/run_gate.sh`), cfg 5 (4 chips, no
  AA), no reboot. Script `run_gate.sh`.
- **Glide:** system32's deployed 0.94g C (`d2c099dc`) in every cell.
- **ICD:** 0.1.104 as Quake II's and Quake III's `retrogl.dll`. For CS 1.6, TSE and DOOM 3,
  which draw through the system ICD, it was also `system32\retroicd.dll`.
- **Provenance:** every "off" cell's log sets `RETROGL_UBCOLOR=0` and no "on" cell's does. The
  ICD's own log (`icdlog_tse.log`, `icdlog_cs.log`) prints the switch once per load: 4 on and
  3 off in each round, one block per cell.
- **After:** 0.1.100 (`aa5b20e2`) back everywhere, the box as found (`box_state_after.txt`).

| title | mode | on (default) | off (0.1.100 path) | on vs off |
|---|---|---|---|---|
| Quake III, demo four | 1024x768x16 | 156.4 / 156.7 / 156.6 | 152.2 / 152.2 / 152.3 | **+2.8 %** |
| Quake III, demo four | 1024x768x32 | 122.3 / 122.3 | 121.9 / 121.8 | +0.4 % |
| RtCW, bilinear + compressed | 1024x768x16 | 86.4 / 100.0 / 103.6 | 99.2 / 97.1 / 97.9 | (noisy) |
| RtCW, bilinear + compressed | 640x480x16 | 102.7 / 104.9 | 103.5 / 104.0 | 0 |
| Quake II (immediate mode) | 1024x768x16 | 173.4 | 173.7 | 0, as it must be |
| DOOM 3, bump on | 640x480x32 | 11.9 / 11.9 | 11.9 / 11.9 | 0 |
| CS 1.6 (never takes the byte path: control) | 1024x768x32 | 110.3 / 132.8 / 135.8 | 136.2 / 135.8 / 133.8 | (climbs with run order) |
| Serious Sam TSE, Speed | 1024x768x32 | 50.1 / 50.2 / 50.1 | 49.3 / 49.2 / 49.1 | **+1.8 %** |

- **Quake III 16 bpp and TSE** are the clean results: every "on" run beats every "off" run.
- **RtCW 1024x768x16** has one slow "on" run (86.4). The other two pairs are +0.8 % and +5.8 %,
  so this row neither shows a regression nor proves a gain.
- **`round_q3_100`** ran 0.1.100 itself afterwards: 155.7 / 155.7 / 156.0. It was a separate
  round, and this title moves about 2 % from round to round (the "ref" arm read 152.2-152.7 in
  `../../perf_1220/ubcolor`'s gate and 154.1-154.3 in `../../perf_1220/strips`'). So only the
  interleaved arms above are a measurement. Whether the switch-off arm costs anything against
  0.1.100 is unmeasured.

## The pictures

Quake III demo four frozen at frame 300, no HUD, two `vcrctl fbshot --clut` captures per arm
(`shots/`). `framecmp.py` compares only the rows both captures of an arm agree on, because a
frozen demo still flips.

| pair | result |
|---|---|
| 32 bpp, on vs off | **0 pixels differ** in 734 of 768 rows (34 left out as flip races) |
| 16 bpp, on vs off | 99 pixels in one row (row 13, near-black, at most 2 LSB) differ, out of 734 rows. Within each arm, 19-20 rows already differ between its two captures: the frame was not still (`still: False` in both `trishot` logs) (`framecmp16.txt`) |
| 0.1.100 itself | **not captured**: `trishot.py` stages its ICD through `v56k_bench.py`, whose downgrade guard refused 0.1.100 while the box ran 0.1.104 (`trishot_q3_100_*.log`). `framecmp.py` then stopped at the first missing pair, so the 16 bpp pair was compared afterwards, on the host |

The byte path writes the bytes the float round trip wrote, so identical frames are the expected
result.
