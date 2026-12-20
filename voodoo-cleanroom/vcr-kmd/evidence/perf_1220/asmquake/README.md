# Glide 094g asm Quake stage, refreshed (queue H10 c) - 2026-12-20 09:39-09:50, `.124`, cfg 5

Clean-room lane. V5 6000 on `.124`, 4-chip SLI, no AA (cfg 5). One clean boot
(`after_chain2.sh` step 3,
[`perf_1216/glide094/run_ab_094g.sh quake`](../../perf_1216/glide094/run_ab_094g.sh) with
`OUTROOT` here).

The two arms:

| arm | Glide |
|---|---|
| C | `system32\glide3x.dll` = `glide3x_h5_094g_c_d2c099dc.dll` (`.124`'s lane) |
| asm | `glide3x_h5_094g_x86_dfc09847.dll`, game-local (3dfx's asm triangle setup, 3DNow!/MMX/SSE chosen by CPUID) |

Both arms ran our ICD 0.1.100 (`aa5b20e2`) as `retrogl.dll`.

**`ab_quake/STAGE_OK` is written** (09:49:57, every check passed). It was the prerequisite for the
DOOM 3 asm stage, which stays **the user's decision**: it has not been run.

## Speed

Quake II demo1, Quake III demo four:

| cell | C | asm (3DNow!) | asm vs C |
|---|---|---|---|
| Quake II 640x480x32 | 211.6, 211.8 | 213.1, 213.4 | **+0.7 %**, beyond the C arm's 0.1 % spread |
| Quake II 1024x768x32 | 172.3 | 172.6 | +0.2 % (one cell each) |
| Quake III 640x480x32 | 143.3, 145.1 | 144.0, 147.2 | +1.0 %, inside the C arm's 1.2 % spread |
| Quake III 1024x768x32 | 121.0 | 121.6 | +0.5 % (one cell each) |

The same asm arm with its CPU extensions off (plain x86) read 207.5 in Quake II at 640x480 (-2.0 %
against C) and 147.3 in Quake III (+2.1 %).

**The asm triangle setup halves its share of the frame** (Quake III 1024x768x32, `icdprof`): 6.9 %
of all samples in the C arm, 3.8 % in the asm arm. The frame barely moves (+0.5 %), because neither
game is limited by triangle setup at 32 bpp on four chips.

| share of all samples | C | asm |
|---|---|---|
| triangle setup | 6.9 % | 3.8 % |
| `grDrawTriangle` entry | 1.2 % | 0.9 % |
| triangle arrays | 1.1 % | 1.1 % |
| strips/fans | 0.7 % | 0.0 % |
| texture downloads | 1.4 % | 0.0 % |

## Pictures

- Quake III 640x480x32: identical, 0 pixels differ.
- Quake II 640x480x32: 18 pixels differ by 1 LSB, in one 15x8 box (0.0059 % of the frame). That is
  inside the asm-rounding tolerance (at most 1 LSB in every channel, at most 0.05 % of the frame),
  so it is rounding, not a finding.

## Files

| file | what |
|---|---|
| `ab_quake/ab_report.txt` | the stage's verdict, speeds, profile split, shots |
| `ab_quake/STAGE_OK` | the stage's stamp: host, asm Glide md5, ICD md5, time |
| `ab_quake/prof_q3_*.report.txt` | `icdprof` reports of the two profiled cells |
| `ab_quake/*.log`, `ab_quake/*/` | one log and one result folder per cell |
| `ab_quake.out` | the whole run's output |
