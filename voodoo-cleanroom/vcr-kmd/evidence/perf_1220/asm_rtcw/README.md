# The asm h5 Glide in RtCW (and Quake III) - 2026-12-20 10:11-10:30, `.124`, cfg 5

Clean-room lane. V5 6000 on `.124`, 4-chip SLI, no AA (cfg 5). One clean boot (`after_chain3.sh`,
[`run_asm_rtcw.sh`](run_asm_rtcw.sh), 18 cells, `round_asm_rtcw/`).

Why RtCW: in the C build of our h5 Glide, triangle setup (`_internal_trisetup`) took 16.9 % of an
RtCW frame (`perf_1219/cull`). The asm stage in Quake II/III (`../asmquake/`) found the asm setup
halves its share of a Quake III frame but barely moves the frame there. RtCW is a heavier
triangle load, so it is the place the asm setup should matter most.

| arm | Glide |
|---|---|
| C | `system32\glide3x.dll` = `glide3x_h5_094g_c_d2c099dc.dll` (`.124`'s lane) |
| asm | `glide3x_h5_094g_x86_dfc09847.dll`, staged beside the game for the cell (md5 read back at load: `dfc098478dd8`) and removed after it. 3dfx's asm triangle setup, 3DNow! on the Athlon XP |

Both arms ran our ICD 0.1.100 (`aa5b20e2`, the deployed `retroicd.dll`). RtCW: bilinear,
compressed textures and `nextdemo quit`, as in `perf_1219/cull`.

## Speed

| cell | C | asm (3DNow!) | asm vs C |
|---|---|---|---|
| RtCW 1024x768x16 | 97.5, 93.8, 99.4 (mean 96.9) | 101.8, 99.8, 101.3 (mean 101.0) | **+4.2 %**: +4.4, +6.4, +1.9 % pair by pair |
| RtCW 640x480x16 | 104.5 | 106.3 | +1.7 % (one cell each) |
| RtCW 1024x768x32 | 65.9 | 67.6 | +2.6 % (one cell each) |
| Quake III 1024x768x16 | 153.3, 153.4 | 155.0, 155.1 | **+1.1 %**; each arm's spread is 0.1 % |

The asm arm is ahead in every pair. The C arm's three 1024x768x16 cells spread 5.8 %. The asm
arm's slowest (99.8) is still above the C arm's mean (96.9). The first cell of the boot,
`c_warm` (91.4, C), warms the caches and is not counted. The two profiled cells read 99.2 (C)
and 100.3 (asm). A profiled cell is not a timing.

## Where the time goes (RtCW 1024x768x16, frame-gated profile)

`icdprof`, `RETROGL_PROF_FRAME=30`: 4,339 samples (C) and 4,283 (asm) over the same demo.

| share of all samples | C | asm |
|---|---|---|
| the game (`wolfmp.exe`) | 57.2 % | 57.7 % |
| `glide3x.dll`, all of it | 16.8 % | 17.6 % |
| triangle setup | 9.5 % (412) | 10.5 % (451) |
| `grDrawTriangle` entry | 2.4 % | 1.6 % |
| triangle arrays | 1.4 % | 1.8 % |
| texture downloads | 1.5 % | 1.4 % |
| our ICD (`retroicd.dll`) | 14.0 % | 14.1 % |

**The profile does not show the asm setup costing less here.** 412 samples against 451 lies
inside the noise of a 4,300-sample profile (about ±20 samples per entry), and the frame is
57 % game code either way. So the win is measured in the fps, cell by cell, and **this profile
does not show where it comes from.** That is unlike the Quake III profile in `../asmquake/`,
where the setup share halved. Two possibilities, neither tested:
- At 16 bpp the triangle stream may be limited by the bus, not the CPU, so a faster setup waits
  in the same place.
- The gain is spread thinly across the entry points, which are cheaper in the asm build.

## What it means

The asm h5 Glide is faster than the C build everywhere it has been measured on `.124`:
- Quake II +0.2 to +0.7 % and Quake III +0.5 to +1.0 %, at 32 bpp (`../asmquake/`);
- RtCW +1.7 to +4.2 %, and Quake III +1.1 %, at 16 bpp (here).

Its pictures matched in the Quake stage (Quake III identical; Quake II 18 pixels at 1 LSB).
**It is not the default yet.** `.124`'s `system32\glide3x.dll` is still the C build `d2c099dc`.
The DOOM 3 asm stage is the user's decision and has not run (`../asmquake/ab_quake/STAGE_OK`
is its prerequisite and is written).

## Files

| file | what |
|---|---|
| `run_asm_rtcw.sh` | the round: one clean cfg 5 boot, the cell list, the two profile fetches |
| `cells_asm_rtcw.json` | the 18 cells |
| `round_asm_rtcw.log`, `round_asm_rtcw/` | the round's log, round.json, one folder and log per cell |
| `prof_c16_{C,asm}.txt`, `.report.txt` | the two frame-gated profiles and their `icdprof` reports |
| `run_asm_rtcw.log` | the whole run's output |
