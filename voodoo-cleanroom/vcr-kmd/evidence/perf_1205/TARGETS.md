# V5 6000 targets for .124: published numbers, our numbers, AmigaMerlin on the same box

Generated 2026-12-05 by the perf_1205 synthesis step from the fact-checked published-benchmark rows, the unchecked extra rows, and the measured rows on `.124`. The same data, row by row, is in [`targets.json`](targets.json). Every published row carries its source URL there.

## Headlines

All numbers are fps with vsync off unless marked; our rows are the all-ours stack on 4 chips (cfg 5) unless marked `hybrid`. Section 1 has every cell.

**Beaten today (OpenGL/Glide):**
- Quake II 1024x768x32: **174.6** against ML14 131.5 (faster host) and DG21 114. Quake II 1280x960x32: **132.2** against ML14 107.1.
- Quake II 640x480x16: **201.3** against VAS 159.2 (the same CPU model), but VAS ran `crusher.dm2`, a heavier demo than our `demo1.dm2`. Stage crusher.dm2 to make it a like-for-like result.
- Counter-Strike 1.6 has no published V5 6000 number; ours, 93.1 at 1280x960x32, beats AmigaMerlin on `.124` (52.7-54.5).

**Behind, against a fair target (comparable or slower host, or a fill-bound cell):**
- Quake III 1024x768x32: **104.3** against the like-for-like `demo four` rows X86 130.3 (-20%, Barton 2800+) and GN 115.5 (-10%, Thoroughbred 2.13 GHz). AmigaMerlin on `.124`: 101.1.
- Quake III 640x480x32: **122.2** against X86 148.2 (-18%, `demo four`). 1600x1200x32: hybrid 50.0 against SUD 63 (-21%) and 1600x1200x16: hybrid 77.6 against SUD 87 (-11%); both fill-bound, so GPU-side targets. No all-ours row exists at 1600x1200 for Quake III.
- Quake II 1600x1200x16: **98.2** (60 Hz) against ML21 128 on the same `demo1.dm2` (-23%), fill-bound in ML21's own series.
- UT99 (Glide) 1024x768x16: **63.7** against DGv 84 on `UTbench.dem` (-24%; Barton 3000+, so partly a CPU target). AmigaMerlin's D3DDrv reaches 70.26 on `.124`, which puts the CPU ceiling above our Glide number.
- Serious Sam TSE 1024x768x32 (OpenGL): **41.8** against RG 50.8 (a 1.4 GHz host, another demo). Return to Castle Wolfenstein (no published number): all-ours 59.6 at 1024x768x32 against AmigaMerlin + Wicked3D 91.9 on `.124`.

**Unreachable by driver work alone** (CPU-bound on a much faster host): ML21's Quake II 800x600x16 271 and 1024x768x16 248 (Phenom II 3.7 GHz, MiniGL 1.49), ML21's Quake III 800x600x32 197, and 3DC's UT2004 51 at 2.6 GHz (~44 interpolated to 2.0 GHz, inferred). They stay listed because the user wants them beaten; a 1-chip-vs-4-chip flat result plus a CPU profile is the evidence that a cell is CPU-limited.

**Direct3D:** no published D3D cell has a comparable row from our HAL yet. The HAL draws on chip 0 only, at 0.236 px/clk for texture + Z (Glide on the same chip: 0.851); UT2003 reads 9.41 at 640x480x16 and UT2004 4-6 in `stat fps`. The D3D targets are UT2004 (3DC 32 at 1.0 GHz, 51 at 2.6 GHz), Max Payne (DGv 46, user present only), and the benchmark programs once staged: 3DMark99 (VAS 16333, same CPU), 3DMark2000 (VAS 7565, SUD 7863), 3DMark2001 SE (cUsLs 3572 on a 1991 MHz XP-M), Need for Speed: Porsche Unleashed (3DC 64.3 at 1.0 GHz), Evolva (VAS 170.6) and Expendable (SUD 150). Every other D3D title has no published number; its target is the fill/transport model (section 4).

## 0. How to read this

- **The box.** `.124` is an Athlon XP 2400+ (Thoroughbred, 2004 MHz, FSB266, 256 KB L2, no SSE2) with 255 MB RAM, Windows XP SP3, a 1998 CRT, and the Voodoo 5 6000 (Strange God AGP reproduction) at 166.8 MHz. The fleet inventory and `docs/v56k-benchmark-plan.md` hold the details.
- **Usable targets** are rows whose fact-check verdict is `confirmed` or `corrected`. Rows marked `not_found`, `unverifiable`, or `unchecked` (the EXTRA set) are **context only**, and are labelled so wherever they appear.
- **Every published number is vsync OFF.** Vsync is ON box-wide on `.124` by the user's choice (`FX_GLIDE_SWAPINTERVAL=1`), so a 2-buffer chain shows 100/n at 100 Hz. Compare published numbers against our vsync-off runs; report the vsync-on number beside it.
- **Published numbers come from other hosts.** The CPU column classes each host against `.124`: `same` (VAS, an identical CPU model), `comparable` (an XP 2600+/2800+ class at 1.99-2.14 GHz), `faster` (Barton 3000+, the 2.6 GHz Mobile Barton, a Pentium D), `much-faster` (Phenom II 3.7, Xeons, i7, E8400), and `slower`/`much-slower` (XP 1600+, the 1.0 GHz Barton, PIII 800, Celeron 1000). Barton hosts have twice `.124`'s L2 and a faster bus, so "comparable" understates them in CPU-bound cells.
- **Cell shape** (inferred) comes from the source's own resolution series. The elasticity e = ln(v_lower / v) / ln(pixels / pixels_lower) gives `fill` at e >= 0.6, `cpu` at e <= 0.3, and `mixed` between. A lowest cell is `cpu` if the next step up has e <= 0.3.
- **CPU flag**, per row: a CPU-bound cell from a faster host is **UNREACHABLE by driver work alone**; a CPU-bound cell from a slower host is **TRIVIAL if the stack works**; a fill-bound cell is a GPU-side target whatever the host. A card run above 166 MHz (3DCenter and DGv's Wicked3D rows at 183, the hwbot overclocks at 200-201) inflates fill-bound cells by the clock ratio. The user still wants every listed number beaten; the flags say which ones driver work can reach.
- **Columns.** *Fair target* is the best usable value from a same, comparable or slower host, or from any host where the cell is fill-bound. *Like-for-like* is the best usable row that ran **our** demo. *Best credible* is the best usable value from any host.
- **Cell labels.** `16(22pf)` is 16-bit colour with 3dfx's 22-bit post-filter, as the source labelled it. `depth n/s` and `res n/s` mean the source did not state it. Benchmark programs with no stated settings were assigned their defaults (3DMark99 800x600x16, 3DMark2000 1024x768x16, 3DMark2001 SE 1024x768x32); those rows carry `inferred` in `targets.json`.
- **FSAA rows are marked** and listed separately. FSAA stays OFF for speed (and AA is supervised-only on this card), so they are not primary targets. A 2x row is an inferred floor for no-AA on that host.
- **Ours** prefers the all-ours stack (our ICD + our h5 Glide + vcr-kmd). A `hybrid` row (our ICD over AmigaMerlin's Glide and kernel, September) is shown only where no all-ours row exists. D3D rows on `.124` today are the vcr-kmd HAL on **chip 0 only**.

## 1. Scoreboard: runnable titles, no-AA cells with a usable target

| title | cell | fair target | like-for-like | best credible (any host) | ours, vsync off / on | AmigaMerlin on .124 | status |
|---|---|---|---|---|---|---|---|
| Quake III Arena | 640x480x32 | 148.2 X86 (comparable, confirmed/corrected) | 148.2 X86 | 148.2 X86 (comparable, confirmed/corrected) | 122.2 / - | 115 | behind -18% vs fair X86 |
| Quake III Arena | 800x600x32 | 141.8 X86 (comparable, confirmed/corrected) | 141.8 X86 | 197 ML21 (much-faster, confirmed) | 118.4 / - (hybrid) | 110.3 | behind -17% vs fair X86, hybrid only |
| Quake III Arena | 1024x768x16 | 192 SUD (comparable, confirmed) | - | 192 SUD (comparable, confirmed) | 128.6 / - (hybrid) | 120.4 | behind -33% vs fair SUD, hybrid only, other demo |
| Quake III Arena | 1024x768x32 | 144 RG (slower, confirmed) | 130.3 X86 | 160 DGv (faster, confirmed) | 104.3 / 74.6 | 101.1 | behind -28% vs fair RG, other demo; vs like-for-like 130.3 X86: -20% |
| Quake III Arena | 1024x768, depth n/s | 90 FS (much-slower, confirmed) | - | 90 FS (much-slower, confirmed) | - | - | not measured |
| Quake III Arena | 1280x1024x16 | 84.1 VE (much-slower, confirmed) | - | 84.1 VE (much-slower, confirmed) | - | - | not measured |
| Quake III Arena | 1280x1024x32 | 103.9 RG (slower, confirmed) | 92.1 X86 | 103.9 RG (slower, confirmed) | - | - | not measured |
| Quake III Arena | 1600x1200x16 | 87 SUD (comparable, confirmed) | - | 87 SUD (comparable, confirmed) | 77.6 / - (hybrid) | 79 | behind -11% vs fair SUD, hybrid only, other demo |
| Quake III Arena | 1600x1200x32 | 63 SUD (comparable, confirmed) | - | 63 SUD (comparable, confirmed) | 50 / - (hybrid) | 51.3 | behind -21% vs fair SUD, hybrid only, other demo |
| Quake III Arena | 1600x1200x32 | - | - | 60 PCW (unknown, confirmed) | 50 / - (hybrid) | 51.3 | behind -17% vs best PCW, hybrid only, other demo |
| Quake III Arena | 1600x1200, depth n/s | 68.2 FS (much-slower, confirmed) | - | 68.2 FS (much-slower, confirmed) | - | - | not measured |
| Quake III Team Arena | 1024x768x32 | - | - | 106 ML14 (faster, confirmed) | - | - | not measured |
| Quake III Team Arena | 1280x960x32 | - | - | 71 ML14 (faster, corrected) | - | - | not measured |
| Quake III Team Arena | 1280x1024x32 | 71 ML14 (faster, confirmed) | - | 71 ML14 (faster, confirmed) | - | - | not measured |
| Quake II | 640x480x16 | 159.2 VAS (same, confirmed) | - | 159.2 VAS (same, confirmed) | 201.3 / - | 168.4 | BEATEN +26% vs fair VAS, other demo |
| Quake II | 800x600x16 | - | 271 ML21 | 271 ML21 (much-faster, confirmed) | 191.4 / - | 148.6 | behind -29% vs best ML21 |
| Quake II | 1024x768x16 | 200 DG21 (much-slower, confirmed) | 248 ML21 | 248 ML21 (much-faster, confirmed) | 177.9 / - | 113.6 | behind -11% vs fair DG21, other demo; vs like-for-like 248 ML21: -28% |
| Quake II | 1024x768x16(22pf) | 138.9 VAS (same, corrected) | - | 138.9 VAS (same, corrected) | - | - | not measured |
| Quake II | 1024x768x32 | 114 DG21 (much-slower, confirmed) | - | 131.5 ML14 (faster, confirmed) | 174.6 / - | - | BEATEN +53% vs fair DG21, other demo |
| Quake II | 1280x960x32 | - | - | 107.1 ML14 (faster, confirmed) | 132.2 / - | 84.7 | BEATEN +23% vs best ML14, other demo |
| Quake II | 1280x1024x32 | - | - | 107.1 ML14 (faster, confirmed) | - | - | not measured |
| Quake II | 1600x1200x16 | 128 ML21 (much-faster, confirmed) | 128 ML21 | 128 ML21 (much-faster, confirmed) | 98.2 / - | 60.1 | behind -23% vs fair ML21 |
| GLQuake | 640x480, depth n/s | 313 DG21 (much-slower, confirmed) | - | 313 DG21 (much-slower, confirmed) | - | - | not measured |
| GLQuake | 800x600, depth n/s | 304 DG21 (much-slower, confirmed) | - | 304 DG21 (much-slower, confirmed) | - | - | not measured |
| GLQuake | 1024x768, depth n/s | 247 DG21 (much-slower, confirmed) | - | 247 DG21 (much-slower, confirmed) | - | - | not measured |
| Unreal Tournament (UT99) | 640x480x16 | 163.11 VAS (same, confirmed) | - | 163.11 VAS (same, confirmed) | - | 70.26 | not measured |
| Unreal Tournament (UT99) | 800x600x16 | 206 RG (slower, confirmed) | - | 206 RG (slower, confirmed) | - | - | not measured |
| Unreal Tournament (UT99) | 1024x768x16 | 187 RG (slower, confirmed) | 84 DGv | 187 RG (slower, confirmed) | 63.69 / 62.9 | 64.97 | behind -66% vs fair RG, other demo, target host slower and CPU-bound there: trivial on the same demo; vs like-for-like 84 DGv: -24% |
| Unreal Tournament (UT99) | 1024x768x16(22pf) | 136.33 VAS (same, confirmed) | - | 136.33 VAS (same, confirmed) | - | - | not measured |
| Unreal Tournament (UT99) | 1024x768x32 | 95 3DC (slower, confirmed) | - | 133 3DC (faster, confirmed) | 57.01 / - | - | behind -40% vs fair 3DC, other demo |
| Unreal Tournament (UT99) | 1280x1024x16 | 149.9 RG (slower, confirmed) | - | 149.9 RG (slower, confirmed) | - | - | not measured |
| Unreal Tournament (UT99) | 1280x1024x32 | - | - | 54.3 ML14 (faster, confirmed) | - | - | not measured |
| Unreal Tournament (UT99) | 1600x1200x16 | 74 3DC (slower, confirmed) | - | 85 3DC (faster, confirmed) | - | - | not measured |
| Unreal Tournament (UT99) | 1600x1200x32 | 67 3DC (faster, confirmed) | - | 67 3DC (faster, confirmed) | - | - | not measured |
| Unreal Tournament 2004 | 1024x768x16 | 32 3DC (slower, confirmed) | - | 51 3DC (faster, confirmed) | - | - | not measured |
| Max Payne | 1024x768x32 | - | - | 46 DGv (faster, confirmed) | - | - | not measured |
| Serious Sam TSE | 800x600x32 | 52.2 RG (slower, confirmed) | - | 52.2 RG (slower, confirmed) | - | - | not measured |
| Serious Sam TSE | 1024x768x16 | 50.7 3DC (slower, confirmed) | - | 80.2 3DC (faster, confirmed) | - | - | not measured |
| Serious Sam TSE | 1024x768x32 | 50.8 RG (slower, confirmed) | 104 DGv | 104 DGv (faster, corrected) | 41.8 / - | - | behind -18% vs fair RG, other demo, target host slower and CPU-bound there: trivial on the same demo; vs like-for-like 104 DGv: -60% |
| Serious Sam TSE | 1280x1024x16 | 45.2 RG (slower, confirmed) | - | 45.2 RG (slower, confirmed) | - | - | not measured |
| Serious Sam TSE | 1600x1200x16 | 42.1 3DC (slower, confirmed) | - | 46.5 3DC (faster, confirmed) | - | - | not measured |
| Serious Sam (edition not stated) | 1024x768x32 | 125 SUD (comparable, confirmed) | - | 125 SUD (comparable, confirmed) | - | - | not measured |
| Serious Sam (edition not stated) | 1600x1200x32 | 63 SUD (comparable, confirmed) | - | 63 SUD (comparable, confirmed) | - | - | not measured |
| Descent 3 | 800x600x16 | - | - | 301 ML21 (much-faster, confirmed) | - | - | not measured |
| Descent 3 | 1024x768x16 | - | - | 268 ML21 (much-faster, confirmed) | - | - | not measured |
| Descent 3 | 1600x1200x16 | 135 ML21 (much-faster, confirmed) | - | 135 ML21 (much-faster, confirmed) | - | - | not measured |
| Turok 2 | 1024x768x32 | - | - | 35 ML14 (faster, confirmed) | - | - | not measured |
| Turok 2 | 1280x1024x32 | - | - | 35 ML14 (faster, confirmed) | - | - | not measured |
| Half-Life | res n/s, depth n/s | 119 LTT (comparable-slower, corrected) | - | 119 LTT (comparable-slower, corrected) | - | - | not measured |

Notes on the scoreboard:
- "BEATEN" and "behind" compare our best vsync-off number with the *fair target* (or the best credible row where no fair target exists). Rows whose demo differs from ours are not like-for-like even when the numbers line up; the per-title notes below say which.
- Where we have no row at the published resolution, the per-title notes give our nearest cell (for example 1280x960 against 1280x1024).

## 2. Runnable on .124 today

### 2.1 Quake III Arena

- **On .124:** OpenGL (ICD 0.1.84) -> h5 Glide, 4 chips. Library: Quake3Arena (retail 1.32c, ioquake3).
- **Route:** retail 1.32c `demo four`: `python3 scripts/benchmarks/v56k_bench.py --host 192.168.1.124 --titles quake3:allours --resolutions 1024x768,1280x1024,1600x1200 --depths 16,32 --configs 5`; desktop route `lan_check.py --titles q3 --env FX_GLIDE_SWAPINTERVAL=0`
- **Demo match:** GN (FOUR.DM_68, Maximum) and X86 (`timedemo four`) ran our demo. DGv used "the only demo supplied" (probably four, inferred). ML21 used Q3 1.11 demo1, which 1.32c probably cannot play (inferred). RG "Timedemo 1", SUD, VE, FS, DG21 do not name it.
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:328`
- **Ours (all rows, vsync off / on):** 1024x768x32 104.2 / - [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-10-01; retail 1.32c demo four, v56k_bench quake3:allours (game-local ICD 0.1.76); `vcr-kmd/evidence/clock_oc_1001/README.md:11-15; vcr-kmd/evidence/clock_oc_1001/stock_b/results.csv`; picmip 0, the honest row; the first run after that boot read 123.2 with picmip 1, a setting change, not a boot effect (reports/oglglide.md:207-212)]; 1024x768x32 104.3 / 74.6 [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-10-02; retail 1.32c demo four, system ICD 0.1.82; `vcr-kmd/evidence/gametune_1001/README.md:136-140`; vsync-on column was 2 buffers at 85 Hz]; 1280x960x32 76.8 / 55.4 [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-10-02; retail 1.32c demo four, system ICD 0.1.82; `vcr-kmd/evidence/gametune_1001/README.md:136-139`; nearest measured cell to 1280x1024x32]; 640x480x32 122.2 / - [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-10-03; retail 1.32c demo four, retrogl lane; `vcr-kmd/evidence/gametune_1001/icd_tune_athlonxp/README.md:13-16`; 0.1.85 -mtune=athlon-xp experiment; 0.1.84 read 121.5/121.3]; 1024x768x32 (inferred) 93.3 / 67 [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-12-05; ioquake3 desktop shortcut -> system ICD 0.1.84, lan_check q3 (four.dm_68); `vcr-kmd/evidence/lan_20261205/NOTES.md:8-14`; the lan_check route: ioquake3 plays vertex-lit with stencil 0, so it is NOT like-for-like with the retail rows (reports/oglglide.md:83-113, 285-288); vsync on = 2 buffers at 100 Hz]; 1600x1200x16 77.6 / - [hybrid: our ICD over AmigaMerlin 3.1-R11 Glide + kernel, 4 chips, cfg 5 (Sept); 2026-09; demo four; `vcr-kmd/evidence/perf_1205/reports/oglglide.md:120-126`; hybrid row; no all-ours 1600x1200 row exists]; 1600x1200x32 50 / - [hybrid: our ICD over AmigaMerlin 3.1-R11 Glide + kernel, 4 chips, cfg 5 (Sept); 2026-09; demo four; `vcr-kmd/evidence/perf_1205/reports/oglglide.md:120-126`; hybrid row]; 1280x960x16 119.2 / - [hybrid: our ICD over AmigaMerlin 3.1-R11 Glide + kernel, 4 chips, cfg 5 (Sept); 2026-09; demo four; `vcr-kmd/evidence/perf_1205/reports/oglglide.md:120-126`; hybrid row]; 1024x768x16 128.6 / - [hybrid: our ICD over AmigaMerlin 3.1-R11 Glide + kernel, 4 chips, cfg 5 (Sept); 2026-09; demo four; `vcr-kmd/evidence/perf_1205/reports/oglglide.md:120-126`; hybrid row]; 1024x768x32 102.9 / - [hybrid: our ICD over AmigaMerlin 3.1-R11 Glide + kernel, 4 chips, cfg 5 (Sept); 2026-09; demo four; `vcr-kmd/evidence/perf_1205/reports/oglglide.md:120-126`; hybrid row]; 800x600x16 130.1 / - [hybrid: our ICD over AmigaMerlin 3.1-R11 Glide + kernel, 4 chips, cfg 5 (Sept); 2026-09; demo four; `vcr-kmd/evidence/perf_1205/reports/oglglide.md:120-126`; hybrid row]; 800x600x32 118.4 / - [hybrid: our ICD over AmigaMerlin 3.1-R11 Glide + kernel, 4 chips, cfg 5 (Sept); 2026-09; demo four; `vcr-kmd/evidence/perf_1205/reports/oglglide.md:120-126`; hybrid row]; 640x480x16 131.5 / - [hybrid: our ICD over AmigaMerlin 3.1-R11 Glide + kernel, 4 chips, cfg 5 (Sept); 2026-09; demo four; `vcr-kmd/evidence/perf_1205/reports/oglglide.md:120-126`; hybrid row]
- **AmigaMerlin on .124:** 1600x1200x16 79 (cfg 5, demo four; `docs/v56k-benchmark-plan.md:93,1411`); 1600x1200x32 51.3 (cfg 5; `docs/v56k-benchmark-plan.md:93,1411`); 1280x960x16 116.3 (cfg 5; `docs/v56k-benchmark-plan.md:1411`); 1280x960x32 75.1 (cfg 5 (cfg 2: 78.5); `docs/v56k-benchmark-plan.md:1411,805`); 1024x768x16 120.4 (cfg 5; `docs/v56k-benchmark-plan.md:1411`); 1024x768x32 101.1 (cfg 5; `docs/v56k-benchmark-plan.md:93,1411`); 800x600x16 119.9 (cfg 5; `docs/v56k-benchmark-plan.md:1411`); 800x600x32 110.3 (cfg 5; `docs/v56k-benchmark-plan.md:1411`); 640x480x16 122.3 (cfg 5; `docs/v56k-benchmark-plan.md:1411`); 640x480x32 115 (cfg 5; `docs/v56k-benchmark-plan.md:1411`)

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 640x480x32 | fps | 148.2 X86 (comparable, confirmed/corrected) | 148.2 X86 | 148.2 X86 (comparable, confirmed/corrected) | 122.2 / - | 115 | behind -18% vs fair X86 | X86 148.2 (`demo four`): CPU-bound on a Barton with twice our L2. Partly a CPU target; the gap (122.2 ours) is the ICD's per-frame CPU cost plus the host. |
| 800x600x32 | fps | 141.8 X86 (comparable, confirmed/corrected) | 141.8 X86 | 197 ML21 (much-faster, confirmed) | 118.4 / - hybrid | 110.3 | behind -17% vs fair X86, hybrid only | X86 141.8 (`demo four`). Ours: hybrid only (118.4); AmigaMerlin 110.3. |
| 1024x768x16 | fps | 192 SUD (comparable, confirmed) | - | 192 SUD (comparable, confirmed) | 128.6 / - hybrid | 120.4 | behind -33% vs fair SUD, hybrid only, other demo | SUD 192 names no demo; the same host reads 141 at 32-bit, so a lighter demo is likely (inferred). No like-for-like 16-bit row. Context only: 168.3 VAQ (not_found), 155.1 VAQ (not_found) |
| 1024x768x32 | fps | 144 RG (slower, confirmed) | 130.3 X86 | 160 DGv (faster, confirmed) | 104.3 / 74.6 | 101.1 | behind -28% vs fair RG, other demo; vs like-for-like 130.3 X86: -20% | Like-for-like (`demo four`): X86 130.3 (Barton 2800+ @2142: 512 KB L2 and FSB333 against .124's 256 KB and FSB266, so a CPU-bound stretch) and GN 115.5 (Thoroughbred 2.133 GHz, Win98SE: the fairest pair). RG 144, SUD 141 and DGv 160/134 used other or unnamed demos; DGv 160 had the card at 183 MHz and Wicked3D. Ours: 104.2/104.3 with picmip 0. The 123.2 "boot-fresh" row was a picmip 1 run, not a hardware effect (`reports/oglglide.md:207-212`), so it is not a result. The 12-05 lan_check 93.3 is ioquake3 vertex-lit and is not like-for-like either. Context only: 128.7 VAQ (not_found) |
| 1024x768, depth n/s | fps | 90 FS (much-slower, confirmed) | - | 90 FS (much-slower, confirmed) | - | - | not measured | Context only: 32 GN (confirmed, single-chip control) |
| 1280x1024x16 | fps | 84.1 VE (much-slower, confirmed) | - | 84.1 VE (much-slower, confirmed) | - | - | not measured |  |
| 1280x1024x32 | fps | 103.9 RG (slower, confirmed) | 92.1 X86 | 103.9 RG (slower, confirmed) | - | - | not measured | X86 92.1 (`demo four`; e=0.68 in its series, so fill-leaning: a GPU-side target). We have no 1280x1024 row: r_mode 7 must be EDID-checked and paced on the CRT. Nearest: 1280x960x32 all-ours 76.8, AmigaMerlin 75.1. |
| 1600x1200x16 | fps | 87 SUD (comparable, confirmed) | - | 87 SUD (comparable, confirmed) | 77.6 / - hybrid | 79 | behind -11% vs fair SUD, hybrid only, other demo | SUD 87 (demo not named). Hybrid 77.6, AmigaMerlin 79.0: a GPU-side gap of ~12%. |
| 1600x1200x32 | fps | 63 SUD (comparable, confirmed) | - | 63 SUD (comparable, confirmed) | 50 / - hybrid | 51.3 | behind -21% vs fair SUD, hybrid only, other demo | Fill-bound in every series. SUD 63 (comparable CPU, demo not named), ML21 59/47 (demo1), VE 58.7 (PIII 800). Hybrid 50.0, AmigaMerlin 51.3. A real GPU-side gap of ~26%. |
| 1600x1200x32 | fps | - | - | 60 PCW (unknown, confirmed) | 50 / - hybrid | 51.3 | behind -17% vs best PCW, hybrid only, other demo | AA not stated. Fill-bound in every series. SUD 63 (comparable CPU, demo not named), ML21 59/47 (demo1), VE 58.7 (PIII 800). Hybrid 50.0, AmigaMerlin 51.3. A real GPU-side gap of ~26%. |
| 1600x1200, depth n/s | fps | 68.2 FS (much-slower, confirmed) | - | 68.2 FS (much-slower, confirmed) | - | - | not measured |  |

<details><summary>Usable no-AA rows (34)</summary>

**640x480x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 148.2  | X86 | Athlon XP 2800+ Barton @ 2142 MHz (16x133. (comparable) | 166 | Amigamerlin 3.1 R6 + MesaFX 6.2.0.2 | timedemo four | same demo (four) | confirmed/corrected | cpu (0.1) | fair: comparable CPU | 52,323,191 |

**800x600x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 197  | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | Raziel64 Evolution 1.01.16 (+3dfx Tool | Q3A v1.11 demo1 | different (Q3 1.11 demo1) | confirmed | single | stretch: shape unknown on a faster host; PCI card, Windows ME | 210,415,572 |
| 151  | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | demo1 | different (Q3 1.11 demo1) | confirmed | lowest (next step e=0.66) (0.66) | stretch: shape unknown on a faster host; PCI card, Windows ME | 569 |
| 141.8  | X86 | Athlon XP 2800+ Barton @ 2142 MHz (comparable) | 166 | Amigamerlin 3.1 R6 + MesaFX 6.2.0.2 | timedemo four | same demo (four) | confirmed/corrected | cpu (0.1) | fair: comparable CPU | 53,327,192 |

**1024x768x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 192  | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | timedemo (not named) | demo not named / different | confirmed | lowest (next step e=0.89) (0.89) | fair: comparable CPU | 32 |
| 88.4  | VE | Pentium III 800 (dual-P3 box, Win98 uses o (much-slower) | 166 | 3dfx V5-6000 reference drivers (pre-re | timedemo (demo not named) | demo not named / different | confirmed | cpu (0.1) | TRIVIAL if the stack works: CPU-bound on a slower host | 9 |
| 81  | DG21 | Celeron 1000MHz (much-slower) | 166 | last available 3dfx driver | not stated | demo not named / different | confirmed | single | should be beatable: slower host | 407 |

**1024x768x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 160  | DGv | Athlon XP Barton 3000+ (faster) | 183 | Metabyte Wicked3D GL | timedemo 1, the only demo supplied | probably four (inferred) | confirmed | single | stretch: shape unknown on a faster host; card at 183 MHz (x1.10 our 166.8 on fill-bound work) | 392 |
| 144  | RG | AMD Athlon XP 1600+ (slower) | 166 | leaked Voodoo5 6000 reference drivers | 'Timedemo 1' | demo not named / different | confirmed | lowest (next step e=0.64) (0.64) | should be beatable: slower host | 24 |
| 141  | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | timedemo (not named) | demo not named / different | confirmed | lowest (next step e=0.90) (0.9) | fair: comparable CPU | 33 |
| 139  | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | Raziel64 1.01.16 | Q3A v1.11 demo1 | different (Q3 1.11 demo1) | confirmed | lowest (next step e=0.96) (0.96) | stretch: shape unknown on a faster host; PCI card, Windows ME | 211,416,573 |
| 134  | DGv | Athlon XP Barton 3000+ (faster) | 166 | last 3dfx reference driver | timedemo 1, the only demo supplied | probably four (inferred) | confirmed | single | stretch: shape unknown on a faster host | 389 |
| 130.3  | X86 | Athlon XP 2800+ Barton @ 2142 MHz (comparable) | 166 | Amigamerlin 3.1 R6 + MesaFX 6.2.0.2 | timedemo four | same demo (four) | confirmed/corrected | cpu (0.17) | fair: comparable CPU | 54,331,193 |
| 115.5  | GN | Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable) | 166 | Voodoo5 6000 Resource Group 1.05.04 (V | timedemo 1, FOUR.DM_68 | same demo (four) | confirmed | single | fair: comparable CPU | 137,183,292 |
| 113.4  | GN | Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable) | 166 | Amigamerlin 2.9 | timedemo 1, FOUR.DM_68 | same demo (four) | confirmed | single | fair: comparable CPU | 138,184,293 |
| 111  | GN | Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable) | 166 | Raziel64 1.01.16 | timedemo 1, FOUR.DM_68 | same demo (four) | confirmed | single | fair: comparable CPU | 139,294 |
| 110.6  | GN | Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable) | 166 | Voodoo5 6000 Resource Group 1.05.04 (V | timedemo 1, FOUR.DM_68 | same demo (four) | confirmed | single | fair: comparable CPU | 140,295 |
| 109  | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | demo1 | different (Q3 1.11 demo1) | confirmed | fill (0.66) | reachable: GPU-side target (fill-bound on that host); PCI card, Windows ME | 570 |
| 101.4  | GN | Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable) | 166 | Amigamerlin 2.9 | timedemo 1, FOUR.DM_68 | same demo (four) | confirmed | single | fair: comparable CPU | 141,296 |
| 86.1  | VE | Pentium III 800 (dual-P3 box, Win98 uses o (much-slower) | 166 | 3dfx V5-6000 reference drivers (pre-re | timedemo (demo not named) | demo not named / different | confirmed | cpu (0.17) | TRIVIAL if the stack works: CPU-bound on a slower host | 0 |
| 77  | DG21 | Celeron 1000MHz (much-slower) | 166 | last available 3dfx driver | not stated | demo not named / different | confirmed | single | should be beatable: slower host | 408 |

**1024x768, depth n/s, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 90  | FS | Pentium III 800E (3dfx/Quantum3D demo syst (much-slower) | 166 | 3dfx pre-release (not stated) | timedemo (not named), 3dfx Comdex suite | demo not named / different | confirmed | lowest (next step e=0.31) (0.31) | should be beatable: slower host | 19 |

**1280x1024x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 84.1  | VE | Pentium III 800 (dual-P3 box, Win98 uses o (much-slower) | 166 | 3dfx V5-6000 reference drivers (pre-re | timedemo (demo not named) | demo not named / different | confirmed | cpu (0.1) | TRIVIAL if the stack works: CPU-bound on a slower host | 13 |

**1280x1024x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 103.9  | RG | AMD Athlon XP 1600+ (slower) | 166 | leaked Voodoo5 6000 reference drivers | 'Timedemo 1' | demo not named / different | confirmed | fill (0.64) | fair: GPU-side target (fill-bound) | 25 |
| 92.1  | X86 | Athlon XP 2800+ Barton @ 2142 MHz (comparable) | 166 | Amigamerlin 3.1 R6 + MesaFX 6.2.0.2 | timedemo four | same demo (four) | confirmed/corrected | fill (0.68) | fair: comparable CPU | 55,335,194 |
| 78.8  | VE | Pentium III 800 (dual-P3 box, Win98 uses o (much-slower) | 166 | 3dfx V5-6000 reference drivers (pre-re | timedemo (demo not named) | demo not named / different | confirmed | cpu (0.17) | TRIVIAL if the stack works: CPU-bound on a slower host | 5 |

**1600x1200x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 87  | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | timedemo (not named) | demo not named / different | confirmed | fill (0.89) | fair: comparable CPU | 34 |
| 66.8  | VE | Pentium III 800 (dual-P3 box, Win98 uses o (much-slower) | 166 | 3dfx V5-6000 reference drivers (pre-re | timedemo (demo not named) | demo not named / different | confirmed | fill (0.6) | fair: GPU-side target (fill-bound) | 16 |

**1600x1200x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 63  | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | timedemo (not named) | demo not named / different | confirmed | fill (0.9) | fair: comparable CPU | 35 |
| 59  | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | Raziel64 1.01.16 | Q3A v1.11 demo1 | different (Q3 1.11 demo1) | confirmed | fill (0.96) | reachable: GPU-side target (fill-bound on that host); PCI card, Windows ME | 212,417,574 |
| 58.7  | VE | Pentium III 800 (dual-P3 box, Win98 uses o (much-slower) | 166 | 3dfx V5-6000 reference drivers (pre-re | timedemo (demo not named) | demo not named / different | confirmed | fill (0.77) | fair: GPU-side target (fill-bound) | 7 |
| 47  | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | demo1 | different (Q3 1.11 demo1) | confirmed | fill (0.94) | reachable: GPU-side target (fill-bound on that host); PCI card, Windows ME | 571 |

**1600x1200x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 60 fps (claimed lower bound: 'more than 60 fps') | PCW | n/s (unknown) | 166 |  | not stated (news claim) | demo not named / different | confirmed | single | host CPU not stated | 23 |

**1600x1200, depth n/s, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 68.2  | FS | Pentium III 800E (3dfx/Quantum3D demo syst (much-slower) | 166 | 3dfx pre-release (not stated) | timedemo (not named), 3dfx Comdex suite | demo not named / different | confirmed | mixed (0.31) | should be beatable: slower host | 22 |

</details>

**FSAA rows (marked FSAA; not primary targets, FSAA stays off):**

| cell | AA | rows (value source CPU-class verdict) |
|---|---|---|
| 640x480x16  | **FSAA 8** | 51.6 VE much-slower confirmed |
| 640x480x32  | **FSAA 4** | 84.1 X86 comparable confirmed/corrected; 78.9 VE much-slower confirmed |
| 640x480x32  | **FSAA 2** | 143.8 X86 comparable confirmed/corrected |
| 640x480x32  | **FSAA 8** | 43.9 X86 comparable confirmed/corrected |
| 800x600x32  | **FSAA 4** | 63 ML21 much-faster confirmed; 56.6 VE much-slower confirmed; 54.6 X86 comparable confirmed/corrected; 44 ML21 much-faster confirmed |
| 800x600x32  | **FSAA 2** | 111 ML21 much-faster confirmed; 99.6 X86 comparable confirmed/corrected; 80 ML21 much-faster confirmed |
| 800x600x32  | **FSAA 8** | 31 ML21 much-faster confirmed; 27.8 X86 comparable confirmed/corrected; 22 ML21 much-faster confirmed |
| 1024x768x16  | **FSAA 2** | 79.9 VE much-slower confirmed; 79 DG21 much-slower confirmed |
| 1024x768x16  | **FSAA 4** | 63 DG21 much-slower confirmed; 42.5 VE much-slower confirmed |
| 1024x768x16  | **FSAA 8** | 31 DG21 much-slower confirmed |
| 1024x768x32  | **FSAA 2** | 85 DGv faster confirmed; 75 ML21 much-faster confirmed; 74 DGv faster confirmed; 70 DG21 much-slower confirmed; 69.9 VE much-slower confirmed; 66.6 X86 comparable confirmed/corrected; 55 ML21 much-faster confirmed |
| 1024x768x32  | **FSAA 4** | 49 DGv faster confirmed; 39 ML21 much-faster confirmed; 38 DGv faster confirmed; 38 DG21 much-slower confirmed; 37 X86 comparable confirmed/corrected; 35.7 VE much-slower confirmed; 28 ML21 much-faster confirmed |
| 1024x768x32  | **FSAA 8** | 18 ML21 much-faster confirmed; 17 DG21 much-slower confirmed; 14.2 X86 comparable confirmed/corrected; 12 ML21 much-faster confirmed |
| 1024x768, depth n/s  | **FSAA 2** | 89.3 FS much-slower confirmed |
| 1024x768, depth n/s  | **FSAA 4** | 86.9 FS much-slower confirmed |
| 1280x1024x16  | **FSAA 2** | 52.2 VE much-slower confirmed |
| 1280x1024x16  | **FSAA 4** | 24.6 VE much-slower confirmed |
| 1280x1024x32  | **FSAA 2** | 44.4 VE much-slower confirmed; 41 X86 comparable confirmed/corrected |
| 1280x1024x32  | **FSAA 4** | 20.6 X86 comparable confirmed/corrected |
| 1600x1200x16  | **FSAA 2** | 34.7 VE much-slower confirmed |
| 1600x1200x16  | **FSAA 4** | 15.3 VE much-slower confirmed |
| 1600x1200x32  | **FSAA 2** | 30 ML21 much-faster confirmed; 29.8 VE much-slower confirmed; 23 ML21 much-faster confirmed |
| 1600x1200x32  | **FSAA 4** | 14 ML21 much-faster confirmed; 7 ML21 much-faster confirmed |

### 2.2 Quake III Team Arena

- **On .124:** OpenGL (ICD) -> h5 Glide. Library: Quake3-TeamArena.
- **Route:** no Team Arena timedemo route built (games.md:328 covers Q3 and TA together); build one with a TA demo
- **Demo match:** ML14 names no demo.
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:328`
- **Ours:** no fps row on `.124` yet.

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 1024x768x32 | fps | - | - | 106 ML14 (faster, confirmed) | - | - | not measured |  |
| 1280x960x32 | fps | - | - | 71 ML14 (faster, corrected) | - | - | not measured |  |
| 1280x1024x32 | fps | 71 ML14 (faster, confirmed) | - | 71 ML14 (faster, confirmed) | - | - | not measured |  |

<details><summary>Usable no-AA rows (3)</summary>

**1024x768x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 106  | ML14 | Pentium D 960 3.6GHz (faster) | 166 | newest Amigamerlin + WickedGL beta | not stated | route not built | confirmed | lowest (next step e=0.78) (0.78) | stretch: shape unknown on a faster host | 495,710 |

**1280x960x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 71  | ML14 | Intel Pentium D 960 3.6 GHz (faster) | 166 | newest Amigamerlin + Metabyte WickedGL | ModLabs run | route not built | corrected | single | stretch: shape unknown on a faster host | 715 |

**1280x1024x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 71  | ML14 | Pentium D 960 3.6GHz (faster) | 166 | newest Amigamerlin + WickedGL beta | not stated | route not built | confirmed | fill (0.78) | reachable: GPU-side target (fill-bound on that host) | 500 |

</details>

**FSAA rows (marked FSAA; not primary targets, FSAA stays off):**

| cell | AA | rows (value source CPU-class verdict) |
|---|---|---|
| 1024x768x32  | **FSAA 4** | 31.7 ML14 faster confirmed |
| 1280x960x32  | **FSAA 4** | 14.5 ML14 faster corrected |
| 1280x1024x32  | **FSAA 4** | 14.5 ML14 faster confirmed |

### 2.3 Quake II

- **On .124:** OpenGL (ICD) -> h5 Glide, 4 chips. Library: Quake2Complete.
- **Route:** Q2 3.20 `timedemo 1` + `demomap demo1.dm2`: `v56k_bench.py --titles quake2:allours` (scripts/benchmarks/v56k_bench.py:656,700) or `lan_check.py --titles q2`
- **Demo match:** ML21 ran Q2 3.20 demo1.dm2, our demo, but through 3dfx MiniGL 1.49, not an ICD. VAS ran crusher.dm2, not on the share. DG21 and ML14 do not name a demo.
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:329`
- **Ours (all rows, vsync off / on):** 640x480x16 201.3 / - [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-09-26; Q2 3.20 demo1.dm2 (v56k_bench quake2:allours; scripts/benchmarks/v56k_bench.py:656,700); `vcr-kmd/evidence/glide_q2_4chip_cfg5_vcrkmd_build1.csv`; monitor at its best refresh]; 640x480x32 201.2 / - [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-09-26; demo1.dm2; `vcr-kmd/evidence/glide_q2_4chip_cfg5_vcrkmd_build1.csv`]; 800x600x16 191.4 / - [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-09-26; demo1.dm2; `vcr-kmd/evidence/glide_q2_4chip_cfg5_vcrkmd_build1.csv`]; 800x600x32 191.4 / - [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-09-26; demo1.dm2; `vcr-kmd/evidence/glide_q2_4chip_cfg5_vcrkmd_build1.csv`]; 1024x768x16 177.9 / - [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-09-28; demo1.dm2; `vcr-kmd/evidence/v5-7_q2_allours_guard/results.csv`; 169.8 at best refresh (09-26), 174.5 at 60 Hz, 173.4 (09-26 16:48)]; 1024x768x32 174.6 / - [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-10-01; demo1.dm2; `vcr-kmd/evidence/clock_oc_1001/stock_games/results.csv`; 169.8 on 09-26 at best refresh]; 1024x768, depth n/s (lan_check) 155 / 99.6 [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-12-05; Quake2Complete desktop shortcut, lan_check q2 demo1, staged max-quality config; `vcr-kmd/evidence/lan_20261205/NOTES.md:8-14`; the staged config differs from v56k_bench (games.md:329 lists gl_ext_palettedtexture 0)]; 1280x960x16 141.3 / - [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-09-26; demo1.dm2, 60 Hz; `vcr-kmd/evidence/glide_q2_4chip_cfg5_vcrkmd_60hz.csv`; 133.6 at best refresh]; 1280x960x32 132.2 / - [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-09-26; demo1.dm2; `vcr-kmd/evidence/glide_q2_4chip_cfg5_vcrkmd_build1.csv`; Sept lan_check at 1280x960x32: 138.5 (docs/v56k-benchmark-plan.md:794)]; 1600x1200x16 98.2 / - [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-09-26; demo1.dm2, 60 Hz; `vcr-kmd/evidence/glide_q2_4chip_cfg5_vcrkmd_60hz.csv`; 93.6 at best refresh: scanout bandwidth costs ~5%]; 1600x1200x32 92.9 / - [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-09-26; demo1.dm2; `vcr-kmd/evidence/glide_q2_4chip_cfg5_vcrkmd_build1.csv`]
- **AmigaMerlin on .124:** 1600x1200x16 60.1 (AmigaMerlin's ICD, 4 chips (1 chip: 14.5); `vcr-kmd/evidence/perf_1205/reports/oglglide.md:139`); 1280x960x16 83.8 (4 chips (1 chip: 22.7); `vcr-kmd/evidence/perf_1205/reports/oglglide.md:139`); 1024x768x16 113.6 (4 chips (1 chip: 37.1); `vcr-kmd/evidence/perf_1205/reports/oglglide.md:139`); 800x600x16 148.6 (4 chips (1 chip: 57.2); `vcr-kmd/evidence/perf_1205/reports/oglglide.md:139`); 640x480x16 168.4 (4 chips (1 chip: 81.5); `vcr-kmd/evidence/perf_1205/reports/oglglide.md:139`); 1280x960x32 84.7 (lan_check, Sept; `docs/v56k-benchmark-plan.md:805`)

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 640x480x16 | fps | 159.2 VAS (same, confirmed) | - | 159.2 VAS (same, confirmed) | 201.3 / - | 168.4 | BEATEN +26% vs fair VAS, other demo | VAS 159.2 (same CPU) ran crusher.dm2, which is heavier and not staged. Our 201.3 is demo1: stage crusher.dm2 for a like-for-like row. |
| 640x480x16 | fps | - | - | - | 201.3 / - | 168.4 | no usable target | AA not stated. VAS 159.2 (same CPU) ran crusher.dm2, which is heavier and not staged. Our 201.3 is demo1: stage crusher.dm2 for a like-for-like row. Context only: 310.4 VAF (not_found) |
| 800x600x16 | fps | - | 271 ML21 | 271 ML21 (much-faster, confirmed) | 191.4 / - | 148.6 | behind -29% vs best ML21 | ML21 271/268 (demo1, MiniGL 1.49, 3.7 GHz): CPU-bound on a much faster host. Ours 191.4. |
| 1024x768x16 | fps | 200 DG21 (much-slower, confirmed) | 248 ML21 | 248 ML21 (much-faster, confirmed) | 177.9 / - | 113.6 | behind -11% vs fair DG21, other demo; vs like-for-like 248 ML21: -28% | DG21 200 (Celeron 1000, "CPU-bound" per the page): a Celeron at 200 fps implies a lighter demo than demo1 (inferred). ML21 248/233 ran our demo1.dm2 through MiniGL 1.49 on a 3.7 GHz Phenom: CPU-bound there, unreachable here. Ours: 1 chip 63.6, 4 chips 169.8-177.9. |
| 1024x768x16 | fps | - | - | - | 177.9 / - | 113.6 | no usable target | AA not stated. DG21 200 (Celeron 1000, "CPU-bound" per the page): a Celeron at 200 fps implies a lighter demo than demo1 (inferred). ML21 248/233 ran our demo1.dm2 through MiniGL 1.49 on a 3.7 GHz Phenom: CPU-bound there, unreachable here. Ours: 1 chip 63.6, 4 chips 169.8-177.9. Context only: 261.6 VAF (not_found) |
| 1024x768x16(22pf) | fps | 138.9 VAS (same, corrected) | - | 138.9 VAS (same, corrected) | - | - | not measured |  |
| 1024x768x32 | fps | 114 DG21 (much-slower, confirmed) | - | 131.5 ML14 (faster, confirmed) | 174.6 / - | - | BEATEN +53% vs fair DG21, other demo | Beaten: ours 174.6 against ML14 131.5 and DG21 114. |
| 1280x960x32 | fps | - | - | 107.1 ML14 (faster, confirmed) | 132.2 / - | 84.7 | BEATEN +23% vs best ML14, other demo | Beaten: ours 132.2 (138.5 by lan_check in Sept) against ML14 107.1. |
| 1280x1024x32 | fps | - | - | 107.1 ML14 (faster, confirmed) | - | - | not measured |  |
| 1600x1200x16 | fps | 128 ML21 (much-faster, confirmed) | 128 ML21 | 128 ML21 (much-faster, confirmed) | 98.2 / - | 60.1 | behind -23% vs fair ML21 | ML21 128 (Raziel64) and 114 (AmigaMerlin 2.9) on our demo1.dm2. Fill-bound in its series (e=0.74), so reachable from a faster host. Ours 98.2 at 60 Hz, 93.6 at the best refresh: a ~30% gap, the clearest OpenGL/Glide fill target. |

<details><summary>Usable no-AA rows (13)</summary>

**640x480x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 159.2  | VAS | Athlon XP 2400+ 2.0GHz (same) | 166 | Amigamerlin 2.9 | crusher timedemo | crusher.dm2 (not staged) | confirmed | single | fair: same CPU as .124 | 357 |

**800x600x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 271  | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 + MiniGL 1.49 | Quake II v3.20, demo1.dm2 | same demo (demo1.dm2), MiniGL 1.49 | confirmed | single | stretch: shape unknown on a faster host; PCI card, Windows ME | 233,438,591 |
| 268  | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | Raziel64 Evolution 1.01.16 + 3dfx Tool | demo1.dm2 | same demo (demo1.dm2), MiniGL 1.49 | confirmed | single | stretch: shape unknown on a faster host; PCI card, Windows ME | 594 |

**1024x768x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 248  | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | Raziel64 1.01.16 + MiniGL 1.49 | Quake II v3.20, demo1.dm2 | same demo (demo1.dm2), MiniGL 1.49 | confirmed | lowest (next step e=0.74) (0.74) | stretch: shape unknown on a faster host; PCI card, Windows ME | 234,439,595 |
| 233  | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | demo1.dm2 | same demo (demo1.dm2), MiniGL 1.49 | confirmed | lowest (next step e=0.80) (0.8) | stretch: shape unknown on a faster host; PCI card, Windows ME | 592 |
| 200  | DG21 | Celeron 1000MHz (much-slower) | 166 | last available 3dfx driver | not stated | demo not named | confirmed | single | should be beatable: slower host | 404 |

**1024x768x16(22pf), fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 138.9  | VAS | Athlon XP 2400+ 2.0GHz (same) | 166 | Amigamerlin 2.9 | crusher timedemo | crusher.dm2 (not staged) | corrected | single | fair: same CPU as .124 | 358 |

**1024x768x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 131.5  | ML14 | Pentium D 960 3.6GHz (faster) | 166 | newest Amigamerlin | not stated | demo not named | confirmed | lowest (next step e=0.40) (0.4) | stretch: shape unknown on a faster host | 494,709 |
| 114  | DG21 | Celeron 1000MHz (much-slower) | 166 | last available 3dfx driver | not stated | demo not named | confirmed | single | should be beatable: slower host | 405 |

**1280x960x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 107.1  | ML14 | Intel Pentium D 960 3.6 GHz (faster) | 166 | newest Amigamerlin + Metabyte WickedGL | ModLabs run | demo not named | confirmed | single | stretch: shape unknown on a faster host | 714 |

**1280x1024x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 107.1  | ML14 | Pentium D 960 3.6GHz (faster) | 166 | newest Amigamerlin | not stated | demo not named | confirmed | mixed (0.4) | stretch: partly CPU-bound on a faster host | 499 |

**1600x1200x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 128  | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | Raziel64 1.01.16 + MiniGL 1.49 | Quake II v3.20, demo1.dm2 | same demo (demo1.dm2), MiniGL 1.49 | confirmed | fill (0.74) | reachable: GPU-side target (fill-bound on that host); PCI card, Windows ME | 235,440,596 |
| 114  | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | demo1.dm2 | same demo (demo1.dm2), MiniGL 1.49 | confirmed | fill (0.8) | reachable: GPU-side target (fill-bound on that host); PCI card, Windows ME | 593 |

</details>

**FSAA rows (marked FSAA; not primary targets, FSAA stays off):**

| cell | AA | rows (value source CPU-class verdict) |
|---|---|---|
| 800x600x16  | **FSAA 2** | 212 ML21 much-faster confirmed; 129 ML21 much-faster confirmed |
| 800x600x16  | **FSAA 4** | 129 ML21 much-faster confirmed; 118 ML21 much-faster confirmed |
| 800x600x16  | **FSAA 8** | 67 ML21 much-faster confirmed; 60 ML21 much-faster confirmed |
| 1024x768x16  | **FSAA 2** | 157 ML21 much-faster confirmed; 114 DG21 much-slower confirmed; 85 ML21 much-faster confirmed |
| 1024x768x16  | **FSAA 4** | 86 ML21 much-faster confirmed; 78 ML21 much-faster confirmed |
| 1024x768x16  | **FSAA 8** | 43 ML21 much-faster confirmed; 38 ML21 much-faster confirmed |
| 1024x768x32  | **FSAA 4** | 60.7 ML14 faster confirmed |
| 1280x960x32  | **FSAA 4** | 44.7 ML14 faster confirmed |
| 1280x1024x32  | **FSAA 4** | 44.7 ML14 faster confirmed |
| 1600x1200x16  | **FSAA 2** | 73 ML21 much-faster confirmed; 37 ML21 much-faster confirmed |
| 1600x1200x16  | **FSAA 4** | 38 ML21 much-faster confirmed; 35 ML21 much-faster confirmed |
| 1600x1200x16  | **FSAA 8** | 17 ML21 much-faster confirmed; 16 ML21 much-faster confirmed |

### 2.4 GLQuake

- **On .124:** OpenGL (system ICD). Library: Quake1.
- **Route:** `lan_check.py --titles q1` (`timedemo demo1`, scripts/benchmarks/lan_check.py:966-977)
- **Demo match:** DG21 names no demo and used pak files "redone for clear water".
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:336`
- **Ours:** no fps row on `.124` yet.

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 512x384x16 | fps | - | - | - | - | - | no usable target | AA not stated. Context only: 250.6 VAF (not_found) |
| 640x480, depth n/s | fps | 313 DG21 (much-slower, confirmed) | - | 313 DG21 (much-slower, confirmed) | - | - | not measured | AA not stated. |
| 800x600, depth n/s | fps | 304 DG21 (much-slower, confirmed) | - | 304 DG21 (much-slower, confirmed) | - | - | not measured | AA not stated. |
| 1024x768, depth n/s | fps | 247 DG21 (much-slower, confirmed) | - | 247 DG21 (much-slower, confirmed) | - | - | not measured |  |

<details><summary>Usable no-AA rows (3)</summary>

**640x480, depth n/s, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 313  | DG21 | Celeron 1000MHz (much-slower) | 166 | last available 3dfx driver | not stated | demo not named | confirmed | cpu (0.07) | TRIVIAL if the stack works: CPU-bound on a slower host | 400 |

**800x600, depth n/s, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 304  | DG21 | Celeron 1000MHz (much-slower) | 166 | last available 3dfx driver | not stated | demo not named | confirmed | cpu (0.07) | TRIVIAL if the stack works: CPU-bound on a slower host | 401 |

**1024x768, depth n/s, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 247  | DG21 | Celeron 1000MHz (much-slower) | 166 | last available 3dfx driver | not stated | demo not named | confirmed | single | should be beatable: slower host | 402 |

</details>

**FSAA rows (marked FSAA; not primary targets, FSAA stays off):**

| cell | AA | rows (value source CPU-class verdict) |
|---|---|---|
| 1024x768, depth n/s  | **FSAA 2** | 157 DG21 much-slower confirmed |

### 2.5 Unreal Tournament (UT99)

- **On .124:** Glide (GlideDrv -> GlideXP glide2x -> h5 Glide); OpenGLDrv and D3DDrv also run. Library: UnrealTournament436.
- **Route:** `v56k_bench.py --titles ut99` (UTbench.dem, 1024x768x16@85); D3DDrv: `scripts/benchmarks/utbench_sweep.py`
- **Demo match:** DGv ran UTbench.dem, our demo. GN ran cityintro (a flyby we can build). VAS ran benchmark.dem, RG "Castle Flyby", ML21 CTF-Face with 16 bots; none of these is staged.
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:302,339`
- **Ours (all rows, vsync off / on):** 1024x768x16 63.69 / 62.31 [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5 via GlideXP glide2x; 2026-12-05; UT 436 UTbench.dem, GlideDrv, v56k_bench ut99:glide; off = arm F, on = as played after agent 1.101.1 set RefreshRate=100Hz; `vcr-kmd/evidence/perf_1205/ut99/refresh_ab/README.md:12-19,38; vcr-kmd/evidence/perf_1205/ut99/refresh_ab/results.csv`; the staged 60Hz had capped vsync-on play at 55.36 (arm A); past 100 Hz the CPU is the limit (README.md:23-27)]; 1024x768x16 63.36 / 62.9 [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5 via GlideXP glide2x; 2026-10-03 / 2026-12-05; UT 436 UTbench.dem, GlideDrv; `vcr-kmd/evidence/gametune_1001/ut436_renderer/results.csv; vcr-kmd/evidence/perf_1205/ut99/glide_vsync_box/results.csv`; 63.62 at 85 Hz (gametune_1001/ut436_glide_85hz); flat across resolution = CPU-bound]; 1024x768x32 57.01 / - [all-ours, OpenGLDrv -> our ICD; 2026-10-03; UTbench, OpenGLDrv; `vcr-kmd/evidence/gametune_1001/ut436_renderer/results.csv`; Glide 2 has no 32-bit framebuffer; 32 bpp needs OpenGLDrv or D3DDrv]; 1280x960x16 56.97 / - [all-ours, OpenGLDrv -> our ICD; 2026-10-03; UTbench, OpenGLDrv; `vcr-kmd/evidence/gametune_1001/ut436_renderer/results.csv`; nearest measured cell to 1280x1024x16]; 1280x960x32 55.97 / - [all-ours, OpenGLDrv -> our ICD; 2026-10-03; UTbench, OpenGLDrv; `vcr-kmd/evidence/gametune_1001/ut436_renderer/results.csv`]
- **AmigaMerlin on .124:** 1024x768x16 64.97 (GlideDrv, cfg 5, UTbench; `vcr-kmd/evidence/perf_1205/reports/games.md:302`); 640x480x16 70.26 (D3DDrv on AmigaMerlin's HAL, UTbench (70.04 / 68.59 at the next modes; 69.33 / 67.74 at 32 bpp); `vcr-kmd/evidence/perf_1205/reports/games.md:43`)

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 640x480x16 | fps | 163.11 VAS (same, confirmed) | - | 163.11 VAS (same, confirmed) | - | 70.26 | not measured | VAS 163.11 (same CPU, benchmark.dem, not staged). AmigaMerlin's D3DDrv on .124 reads 70.26 on UTbench. Context only: 117.44 VAF (not_found) |
| 800x600x16 | fps | 206 RG (slower, confirmed) | - | 206 RG (slower, confirmed) | - | - | not measured |  |
| 1024x768x16 | fps | 187 RG (slower, confirmed) | 84 DGv | 187 RG (slower, confirmed) | 63.69 / 62.9 | 64.97 | behind -66% vs fair RG, other demo, target host slower and CPU-bound there: trivial on the same demo; vs like-for-like 84 DGv: -24% | Like-for-like (UTbench.dem): DGv 84 on a Barton 3000+ (2.167 GHz, 512 KB L2, FSB333), single cell, a stretch. RG 187 (Castle Flyby) and VAS 136.33 (benchmark.dem) used lighter demos. Ours 63.69 vsync off and 62.31 as played with vsync on at 100 Hz (2026-12-05, `vcr-kmd/evidence/perf_1205/ut99/refresh_ab/README.md:12-19,38`); flat across resolution and past 100 Hz CPU-bound. AmigaMerlin: Glide 64.97, D3DDrv 70.26 at 640x480. D3DDrv beating Glide on the same box is the lead to follow. Context only: 111.24 VAF (not_found) |
| 1024x768x16(22pf) | fps | 136.33 VAS (same, confirmed) | - | 136.33 VAS (same, confirmed) | - | - | not measured |  |
| 1024x768x32 | fps | 95 3DC (slower, confirmed) | - | 133 3DC (faster, confirmed) | 57.01 / - | - | behind -40% vs fair 3DC, other demo |  |
| 1280x1024x16 | fps | 149.9 RG (slower, confirmed) | - | 149.9 RG (slower, confirmed) | - | - | not measured | GN 117.5 (cityintro, comparable Thoroughbred, Win98SE) is the like-for-like route to build (the UT CityIntro flyby). RG 149.9: Castle Flyby on a 1.4 GHz CPU. Context only: 40.9 GN (confirmed, single-chip control) |
| 1280x1024x32 | fps | - | - | 54.3 ML14 (faster, confirmed) | - | - | not measured |  |
| 1600x1200x16 | fps | 74 3DC (slower, confirmed) | - | 85 3DC (faster, confirmed) | - | - | not measured |  |
| 1600x1200x32 | fps | 67 3DC (faster, confirmed) | - | 67 3DC (faster, confirmed) | - | - | not measured |  |

<details><summary>Usable no-AA rows (29)</summary>

**640x480x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 163.11  | VAS | Athlon XP 2400+ 2.0GHz (FSB133) (same) | 166 | Amigamerlin 2.9 | benchmark.dem | benchmark.dem (not staged) | confirmed | single | fair: same CPU as .124 | 353 |

**800x600x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 206  | RG | AMD Athlon XP 1600+ (slower) | 166 | leaked Voodoo5 6000 reference drivers | Castle Flyby demo | different / not named | confirmed | cpu (0.2) | TRIVIAL if the stack works: CPU-bound on a slower host | 29 |
| 175  | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | UT v432, CTF-Face with 16 bots (Avg) | different / not named | confirmed | lowest (next step e=0.45) (0.45) | stretch: shape unknown on a faster host; PCI card, Windows ME | 221,426,614 |
| 118  | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | Raziel64 Evolution 1.01.16 + 3dfx Tool | CTF-Face, 16 bots (avg) | different / not named | confirmed | cpu (0.07) | UNREACHABLE by driver work alone: CPU-bound on a faster host; PCI card, Windows ME | 617 |

**1024x768x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 187  | RG | AMD Athlon XP 1600+ (slower) | 166 | leaked Voodoo5 6000 reference drivers | Castle Flyby demo | different / not named | confirmed | cpu (0.2) | TRIVIAL if the stack works: CPU-bound on a slower host | 30 |
| 152  | 3DC | Mobile Athlon XP 2600+ Barton @ 2.6 GHz (faster) | 183 | 3dfx Glide | benchmark demo (not named) | different / not named | confirmed | single | stretch: shape unknown on a faster host; card at 183 MHz (x1.10 our 166.8 on fill-bound work) | 126,154,317,551 |
| 140  | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | UT v432, CTF-Face with 16 bots (Avg) | different / not named | confirmed | mixed (0.45) | stretch: partly CPU-bound on a faster host; PCI card, Windows ME | 222,427,615 |
| 114  | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | Raziel64 Evolution 1.01.16 + 3dfx Tool | CTF-Face, 16 bots (avg) | different / not named | confirmed | cpu (0.07) | UNREACHABLE by driver work alone: CPU-bound on a faster host; PCI card, Windows ME | 618 |
| 96  | 3DC | Mobile Athlon XP 2600+ Barton @ 1.0 GHz (slower) | 166 | 3dfx Glide | benchmark demo (not named) | different / not named | confirmed | single | should be beatable: slower host | 127,552 |
| 84  | DGv | Athlon XP Barton 3000+ (faster) | 166 | last 3dfx reference driver | UTbench.dem | same demo (UTbench.dem) | confirmed | single | stretch: shape unknown on a faster host | 386 |
| 63.1  | GN | Pentium III 800 (much-slower) | 166 | Raziel64 1.01.16, 128MB | cityintro, Maximum preset | CityIntro flyby (buildable) | confirmed/corrected | single | should be beatable: slower host | 306,148,189 |

**1024x768x16(22pf), fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 136.33  | VAS | Athlon XP 2400+ 2.0GHz (same) | 166 | Amigamerlin 2.9 | benchmark.dem | benchmark.dem (not staged) | confirmed | single | fair: same CPU as .124 | 354 |

**1024x768x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 133  | 3DC | Mobile Athlon XP 2600+ Barton @ 2.6 GHz (faster) | 166 | 3dfx Glide | benchmark demo (not named) | different / not named | confirmed | lowest (next step e=0.77) (0.77) | stretch: shape unknown on a faster host | 129,155,319,554 |
| 95  | 3DC | Mobile Athlon XP 2600+ Barton @ 1.0 GHz (slower) | 166 | 3dfx Glide | benchmark demo (not named) | different / not named | confirmed | lowest (next step e=0.44) (0.44) | should be beatable: slower host | 130,555 |
| 61.1  | ML14 | Intel Pentium D 960 3.6 GHz (faster) | 166 | newest Amigamerlin | ModLabs run | different / not named | confirmed | cpu (0.23) | UNREACHABLE by driver work alone: CPU-bound on a faster host | 711,496 |

**1280x1024x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 149.9  | RG | AMD Athlon XP 1600+ (slower) | 166 | leaked Voodoo5 6000 reference drivers | Castle Flyby demo | different / not named | confirmed | mixed (0.43) | should be beatable: slower host | 31 |
| 117.5  | GN | Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable) | 166 | Voodoo5 6000 Resource Group 1.05.04 (V | cityintro | CityIntro flyby (buildable) | confirmed | single | fair: comparable CPU | 142,185,298 |
| 117.4  | GN | Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable) | 166 | Voodoo5 6000 Resource Group 1.05.04 (V | cityintro | CityIntro flyby (buildable) | confirmed | single | fair: comparable CPU | 143 |
| 114.4  | GN | Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable) | 166 | Amigamerlin 2.9 | cityintro | CityIntro flyby (buildable) | confirmed | single | fair: comparable CPU | 144,186,299 |
| 114.3  | GN | Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable) | 166 | Amigamerlin 2.9 | cityintro | CityIntro flyby (buildable) | confirmed | single | fair: comparable CPU | 145 |
| 112.2  | GN | Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable) | 166 | Raziel64 1.01.16 | cityintro | CityIntro flyby (buildable) | confirmed | single | fair: comparable CPU | 146,300 |
| 112  | GN | Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable) | 166 | Raziel64 1.01.16 | cityintro | CityIntro flyby (buildable) | confirmed | single | fair: comparable CPU | 147 |

**1280x1024x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 54.3  | ML14 | Intel Pentium D 960 3.6 GHz (faster) | 166 | newest Amigamerlin | ModLabs run | different / not named | confirmed | cpu (0.23) | UNREACHABLE by driver work alone: CPU-bound on a faster host | 716,501 |

**1600x1200x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 85  | 3DC | Mobile Athlon XP 2600+ @2.6GHz (faster) | 166 | not stated | not stated | different / not named | confirmed | single | stretch: shape unknown on a faster host | 321,557 |
| 76  | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | Raziel64 1.01.16 | UT v432, CTF-Face with 16 bots (Avg) | different / not named | confirmed | single | stretch: shape unknown on a faster host; PCI card, Windows ME | 223,428,619 |
| 75  | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | CTF-Face, 16 bots (avg) | different / not named | confirmed | single | stretch: shape unknown on a faster host; PCI card, Windows ME | 616 |
| 74  | 3DC | Mobile Athlon XP Barton 2600+ @1.0 GHz (slower) | 183 | 3dfx Glide (review driver set SFFT Alp | 3DCenter UT run (v436) | different / not named | confirmed | single | should be beatable: slower host; card at 183 MHz (x1.10 our 166.8 on fill-bound work) | 558 |

**1600x1200x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 67  | 3DC | Mobile Athlon XP 2600+ Barton @ 2.6 GHz (faster) | 166 | 3dfx Glide | benchmark demo (not named) | different / not named | confirmed | fill (0.77) | reachable: GPU-side target (fill-bound on that host) | 131,158,322,559 |
| 64  | 3DC | Mobile Athlon XP 2600+ Barton @ 1.0 GHz (slower) | 166 | 3dfx Glide | benchmark demo (not named) | different / not named | confirmed | mixed (0.44) | should be beatable: slower host | 132,560 |

</details>

**FSAA rows (marked FSAA; not primary targets, FSAA stays off):**

| cell | AA | rows (value source CPU-class verdict) |
|---|---|---|
| 800x600x16  | **FSAA 2** | 89 ML21 much-faster confirmed; 72 ML21 much-faster confirmed |
| 800x600x16  | **FSAA 4** | 71 ML21 much-faster confirmed; 60 ML21 much-faster confirmed |
| 800x600x16  | **FSAA 8** | 41 ML21 much-faster confirmed; 33 ML21 much-faster confirmed |
| 1024x768x16  | **FSAA 4** | 51 ML21 much-faster confirmed; 50 3DC faster confirmed; 44 DGv faster confirmed; 44 ML21 much-faster confirmed |
| 1024x768x16  | **FSAA 2** | 81 ML21 much-faster confirmed; 63 DGv faster confirmed; 49 ML21 much-faster confirmed |
| 1024x768x16  | **FSAA 8** | 27 ML21 much-faster confirmed; 24 ML21 much-faster confirmed |
| 1024x768x32  | **FSAA 4** | 36 3DC faster confirmed/unverifiable; 30.3 ML14 faster confirmed |
| 1280x1024x32  | **FSAA 4** | 22.9 ML14 faster confirmed |
| 1600x1200x16  | **FSAA 2** | 42 ML21 much-faster confirmed; 23 ML21 much-faster confirmed |
| 1600x1200x16  | **FSAA 4** | 23 ML21 much-faster confirmed; 21 ML21 much-faster confirmed |
| 1600x1200x16  | **FSAA 8** | 12 ML21 much-faster confirmed; 10 ML21 much-faster confirmed |

### 2.6 Unreal Tournament 2004

- **On .124:** D3D8 on the vcr-kmd HAL (chip 0). Library: UT2004.
- **Route:** `stat fps` botmatch via gamerun.py (games.md:214-219); NO flyby staged (games.md:225). Build the v3369 Flyby route to match 3DC.
- **Demo match:** 3DC: v3369 Flyby, all details, 16-bit (the Voodoo driver refuses 32-bit), SFFT Alpha 41 on Windows XP.
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:100,214-225`
- **Ours (all rows, vsync off / on):** 1280x960x16 - / - [vcr-kmd D3D HAL, chip 0 only; 2026-11; stat fps, botmatch spectator; `vcr-kmd/evidence/perf_1205/reports/games.md:42`; stat fps read 4 (current) / 6]

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 1024x768x16 | fps | 32 3DC (slower, confirmed) | - | 51 3DC (faster, confirmed) | - | - | not measured | 3DC: 51 at 2.6 GHz, 32 at 1.0 GHz (card at 183 MHz, SFFT Alpha 41, WinXP). A linear interpolation to .124's 2.0 GHz gives ~44 (inferred). Ours: the D3D HAL on chip 0 reads 4-6 in `stat fps` at 1280x960x16, and the flyby route is not staged. |

<details><summary>Usable no-AA rows (2)</summary>

**1024x768x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 51  | 3DC | Mobile Athlon XP 2600+ Barton @ 2.6 GHz (faster) | 183 | SFFT Alpha 41 | UT2004 v3369 Flyby | v3369 Flyby (not staged) | confirmed | single | stretch: shape unknown on a faster host; card at 183 MHz (x1.10 our 166.8 on fill-bound work) | 159,561,133 |
| 32  | 3DC | Mobile Athlon XP 2600+ Barton @ 1.0 GHz (slower) | 166 | SFFT Alpha 41 | Flyby | v3369 Flyby (not staged) | confirmed | single | should be beatable: slower host | 134,562 |

</details>

**FSAA rows (marked FSAA; not primary targets, FSAA stays off):**

| cell | AA | rows (value source CPU-class verdict) |
|---|---|---|
| 1024x768x16  | **FSAA 2** | 35 3DC faster confirmed; 26 3DC slower confirmed |

### 2.7 Unreal Tournament 2003

- **On .124:** D3D8 on the vcr-kmd HAL (chip 0). Library: UT2003.
- **Route:** its own flyby: `gamerun.py --name UT2003_flyby` (games.md:191-206), avgfps log
- **Demo match:** 3DFXZ read FSAA rows only, from Fraps instantaneous readings (corrected rows).
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:99,191-206`
- **Ours (all rows, vsync off / on):** 640x480x16 9.41 / - [vcr-kmd D3D HAL, chip 0 only; 2026-11-12; its own flyby (-benchmark), avgfps log; `vcr-kmd/evidence/perf_1205/reports/games.md:42`; min 2.07; the game picks 640x480x16 on vendor 0x121a (G19)]

**FSAA rows (marked FSAA; not primary targets, FSAA stays off):**

| cell | AA | rows (value source CPU-class verdict) |
|---|---|---|
| 1024x768, depth n/s  | **FSAA 2** | 47 3DFXZ comparable corrected; 46 3DFXZ comparable corrected |
| 1024x768, depth n/s  | **FSAA 4** | 52 3DFXZ comparable corrected; 33 3DFXZ comparable corrected |
| 1024x768, depth n/s  | **FSAA 8** | 18 3DFXZ comparable corrected; 16 3DFXZ comparable corrected |

### 2.8 Max Payne

- **On .124:** D3D8 on the vcr-kmd HAL (chip 0). Library: MaxPayne (1.05).
- **Route:** ring flips only, USER PRESENT ONLY, blocked until M1.1 + M1.3 (games.md:106,276). The 3DCenter Max Payne benchmark mod is not staged.
- **Demo match:** DGv used the 3DCenter Max Payne benchmark mod.
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:106`
- **Ours:** no fps row on `.124` yet.

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 1024x768x32 | fps | - | - | 46 DGv (faster, confirmed) | - | - | not measured | DGv 46 (3DCenter benchmark mod, Barton 3000+). User present only; blocked until M1.1 + M1.3. |

<details><summary>Usable no-AA rows (1)</summary>

**1024x768x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 46  | DGv | Athlon XP Barton 3000+ (faster) | 166 | last 3dfx non-beta reference driver | 3DCenter Max Payne benchmark mod | route not built | confirmed | single | stretch: shape unknown on a faster host | 381 |

</details>

**FSAA rows (marked FSAA; not primary targets, FSAA stays off):**

| cell | AA | rows (value source CPU-class verdict) |
|---|---|---|
| 1024x768x32  | **FSAA 2** | 26 DGv faster confirmed |
| 1024x768x32  | **FSAA 4** | 19 DGv faster confirmed |

### 2.9 Medal of Honor: Allied Assault

- **On .124:** OpenGL (ICD). Library: MOHAA (staged 2026-11-23).
- **Route:** no .124 row and no route (games.md:480); build a timedemo route
- **Demo match:** 3DFXZ: Fraps readings, FSAA only.
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:480`
- **Ours:** no fps row on `.124` yet.

**FSAA rows (marked FSAA; not primary targets, FSAA stays off):**

| cell | AA | rows (value source CPU-class verdict) |
|---|---|---|
| 1024x768, depth n/s  | **FSAA 2** | 34 3DFXZ comparable corrected; 31 3DFXZ comparable corrected |
| 1024x768, depth n/s  | **FSAA multi:4,8** | 28 3DFXZ comparable corrected |
| 1024x768, depth n/s  | **FSAA 8** | 16 3DFXZ comparable corrected; 15 3DFXZ comparable corrected |

### 2.10 Serious Sam TSE

- **On .124:** OpenGL (ICD), 4 chips. Library: SeriousSamSecondEncounter.
- **Route:** `v56k_bench.py --titles serioussam2:opengl-quality` (first auto-demo); 1024x768x32 and 1280x960x32
- **Demo match:** DGv used the first demo with /dem_bprofile=1 (our route) but the Speed preset. RG used the Cathedral demo at Max Details; 3DC used v1.07 "Tal des Jaguars" at Normal.
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:340`
- **Ours (all rows, vsync off / on):** 640x480x32 52.2 / - [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-10-03; first auto-demo, Normal preset; `vcr-kmd/evidence/gametune_1001/serioussam_preset/README.md:17; vcr-kmd/evidence/gametune_1001/icd_tune_athlonxp/README.md:17`]; 1024x768x32 41.8 / - [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-10-03; first auto-demo, Normal preset; `vcr-kmd/evidence/gametune_1001/serioussam_preset/README.md:17`]; 1280x960x32 36.2 / - [all-ours (our ICD + our h5 Glide + vcr-kmd), 4 chips, cfg 5; 2026-10-03; first auto-demo, Normal preset (Quality 33.9); `vcr-kmd/evidence/gametune_1001/serioussam_preset/results.csv`; the staged resolution]

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 800x600x32 | fps | 52.2 RG (slower, confirmed) | - | 52.2 RG (slower, confirmed) | - | - | not measured |  |
| 1024x768x16 | fps | 50.7 3DC (slower, confirmed) | - | 80.2 3DC (faster, confirmed) | - | - | not measured |  |
| 1024x768x32 | fps | 50.8 RG (slower, confirmed) | 104 DGv | 104 DGv (faster, corrected) | 41.8 / - | - | behind -18% vs fair RG, other demo, target host slower and CPU-bound there: trivial on the same demo; vs like-for-like 104 DGv: -60% | Ours 41.8 (Normal, first auto-demo) trails RG's 50.8 on a 1.4 GHz CPU (Cathedral, Max Details) and 3DC's 49.1 at 1.0 GHz (Tal des Jaguars, Normal). 3DC interpolated to 2.0 GHz gives ~63.5 (inferred). DGv 104 ran our route (first demo) with the Speed preset. A real gap. |
| 1280x1024x16 | fps | 45.2 RG (slower, confirmed) | - | 45.2 RG (slower, confirmed) | - | - | not measured |  |
| 1600x1200x16 | fps | 42.1 3DC (slower, confirmed) | - | 46.5 3DC (faster, confirmed) | - | - | not measured |  |

<details><summary>Usable no-AA rows (10)</summary>

**800x600x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 52.2  | RG | AMD Athlon XP 1600+ (slower) | 166 | leaked Voodoo5 6000 reference drivers | Cathedral demo | different demo | confirmed | cpu (0.06) | TRIVIAL if the stack works: CPU-bound on a slower host | 26 |

**1024x768x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 80.2  | 3DC | Mobile Athlon XP 2600+ Barton @ 2.6 GHz (faster) | 183 | WickedGL 3.02 | Tal des Jaguars (Valley of the Jaguar) | different demo | confirmed | single | stretch: shape unknown on a faster host; card at 183 MHz (x1.10 our 166.8 on fill-bound work) | 114,161,531 |
| 50.7  | 3DC | Mobile Athlon XP 2600+ Barton @ 1.0 GHz (slower) | 166 | WickedGL 3.02 | Tal des Jaguars | different demo | confirmed | cpu (0.21) | TRIVIAL if the stack works: CPU-bound on a slower host | 115,532 |

**1024x768x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 104  | DGv | Athlon XP Barton 3000+ (faster) | 166 | last 3dfx reference driver | first demo, /dem_bprofile=1 | same route (first demo), Speed preset | corrected | single | stretch: shape unknown on a faster host | 384 |
| 72.2  | 3DC | Mobile Athlon XP 2600+ Barton @ 2.6 GHz (faster) | 166 | WickedGL 3.02 | Tal des Jaguars | different demo | confirmed | single | stretch: shape unknown on a faster host | 116,162,533 |
| 50.8  | RG | AMD Athlon XP 1600+ (slower) | 166 | leaked Voodoo5 6000 reference drivers | Cathedral demo | different demo | confirmed | cpu (0.06) | TRIVIAL if the stack works: CPU-bound on a slower host | 27 |
| 49.1  | 3DC | Mobile Athlon XP 2600+ Barton @ 1.0 GHz (slower) | 166 | WickedGL 3.02 | Tal des Jaguars | different demo | confirmed | single | should be beatable: slower host | 117,534 |

**1280x1024x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 45.2  | RG | AMD Athlon XP 1600+ (slower) | 166 | leaked Voodoo5 6000 reference drivers | Cathedral demo | different demo | confirmed | single | should be beatable: slower host | 28 |

**1600x1200x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 46.5  | 3DC | Mobile Athlon XP 2600+ Barton @ 2.6 GHz (faster) | 166 | WickedGL 3.02 | Tal des Jaguars | different demo | confirmed | single | stretch: shape unknown on a faster host | 118,165,535 |
| 42.1  | 3DC | Mobile Athlon XP 2600+ Barton @ 1.0 GHz (slower) | 166 | WickedGL 3.02 | Tal des Jaguars | different demo | confirmed | cpu (0.21) | TRIVIAL if the stack works: CPU-bound on a slower host | 119,536 |

</details>

**FSAA rows (marked FSAA; not primary targets, FSAA stays off):**

| cell | AA | rows (value source CPU-class verdict) |
|---|---|---|
| 1024x768x16  | **FSAA 4** | 34.6 3DC faster confirmed |
| 1024x768x32  | **FSAA 4** | 34 DGv faster corrected; 22 3DC faster confirmed; 20.6 3DC slower confirmed |

### 2.11 Serious Sam (edition not stated)

- **On .124:** OpenGL (ICD). Library: SeriousSamFirstEncounter / SeriousSamSecondEncounter.
- **Route:** as Serious Sam TSE/TFE
- **Demo match:** SUD names neither the edition nor the demo: context for both TFE and TSE.
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:340`
- **Ours:** no fps row on `.124` yet.

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 1024x768x32 | fps | 125 SUD (comparable, confirmed) | - | 125 SUD (comparable, confirmed) | - | - | not measured |  |
| 1600x1200x32 | fps | 63 SUD (comparable, confirmed) | - | 63 SUD (comparable, confirmed) | - | - | not measured |  |

<details><summary>Usable no-AA rows (2)</summary>

**1024x768x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 125  | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | benchmark (not named) | route not built | confirmed | lowest (next step e=0.77) (0.77) | fair: comparable CPU | 49 |

**1600x1200x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 63  | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | benchmark (not named) | route not built | confirmed | fill (0.77) | fair: comparable CPU | 50 |

</details>

### 2.12 Descent 3

- **On .124:** OpenGL (ICD) today; D3D (PreferredRenderer 3) also staged; ML21 ran Glide. Library: Descent3.
- **Route:** `d3_timetest.py --demo Secret2.dem --width 1280 --height 960 --extra "-framecap 200"`
- **Demo match:** ML21 names no demo.
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:307,341,406`
- **Ours (all rows, vsync off / on):** 1280x960x16 79 / 63.9 [all-ours, OpenGL renderer; 2026-10; d3_timetest.py Secret2.dem; -framecap 200 (off) / 85 (on); `vcr-kmd/evidence/perf_1205/reports/games.md:307`; OpenGL path is 16-bit only (scripts/benchmarks/v56k_tune.py:91-93)]

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 800x600x16 | fps | - | - | 301 ML21 (much-faster, confirmed) | - | - | not measured |  |
| 1024x768x16 | fps | - | - | 268 ML21 (much-faster, confirmed) | - | - | not measured |  |
| 1600x1200x16 | fps | 135 ML21 (much-faster, confirmed) | - | 135 ML21 (much-faster, confirmed) | - | - | not measured | ML21 135/127 (Glide, test not named) is fill-bound in its series: a GPU-side target. Ours: OpenGL 1280x960x16 79.0 vsync off; no 1600x1200 row; Glide is not measured on .124. |

<details><summary>Usable no-AA rows (6)</summary>

**800x600x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 301  | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | Descent 3 (Avg/Min, test not named) | route not built | confirmed | single | stretch: shape unknown on a faster host; PCI card, Windows ME | 245,462,637 |
| 296  | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | Raziel64 Evolution 1.01.16 + 3dfx Tool | ModLabs Descent 3 run (avg) | route not built | confirmed | single | stretch: shape unknown on a faster host; PCI card, Windows ME | 640 |

**1024x768x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 268  | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | Raziel64 1.01.16 | Descent 3 (Avg/Min) | route not built | confirmed | lowest (next step e=0.77) (0.77) | stretch: shape unknown on a faster host; PCI card, Windows ME | 246,463,641 |
| 264  | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | ModLabs Descent 3 run (avg) | route not built | confirmed | lowest (next step e=0.82) (0.82) | stretch: shape unknown on a faster host; PCI card, Windows ME | 638 |

**1600x1200x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 135  | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | Raziel64 1.01.16 | Descent 3 (Avg/Min) | route not built | confirmed | fill (0.77) | reachable: GPU-side target (fill-bound on that host); PCI card, Windows ME | 247,464,642 |
| 127  | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | ModLabs Descent 3 run (avg) | route not built | confirmed | fill (0.82) | reachable: GPU-side target (fill-bound on that host); PCI card, Windows ME | 639 |

</details>

**FSAA rows (marked FSAA; not primary targets, FSAA stays off):**

| cell | AA | rows (value source CPU-class verdict) |
|---|---|---|
| 800x600x16  | **FSAA 2** | 202 ML21 much-faster confirmed |
| 800x600x16  | **FSAA 4** | 128 ML21 much-faster confirmed |
| 800x600x16  | **FSAA 8** | 66 ML21 much-faster confirmed; 63 ML21 much-faster confirmed |
| 800x600x16  | **FSAA multi:2,4** | 61 ML21 much-faster confirmed |
| 1024x768x16  | **FSAA 2** | 156 ML21 much-faster confirmed |
| 1024x768x16  | **FSAA 4** | 84 ML21 much-faster confirmed; 82 ML21 much-faster confirmed |
| 1024x768x16  | **FSAA 8** | 42 ML21 much-faster confirmed; 39 ML21 much-faster confirmed |
| 1024x768x16  | **FSAA multi:2,4** | 38 ML21 much-faster confirmed |
| 1600x1200x16  | **FSAA 2** | 71 ML21 much-faster confirmed |
| 1600x1200x16  | **FSAA 4** | 36 ML21 much-faster confirmed; 35 ML21 much-faster confirmed |
| 1600x1200x16  | **FSAA 8** | 16 ML21 much-faster confirmed; 15 ML21 much-faster confirmed |
| 1600x1200x16  | **FSAA multi:2,4** | 16 ML21 much-faster confirmed |

### 2.13 Turok 2

- **On .124:** Glide 3 (Video_3DFx.dll), 4 chips; D3D (Video_D3D.dll DX6) also present. Library: Turok2.
- **Route:** `lan_check.py --titles turok2` (MP); no SP route (needs a disc image the fleet lacks)
- **Demo match:** ML14 rows are D3D and sit at the engine cap.
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:308,342`
- **Ours:** no fps row on `.124` yet.

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 1024x768x32 | fps | - | - | 35 ML14 (faster, confirmed) | - | - | not measured | ML14 35 is the engine cap (D3D): trivial once the title runs fullscreen on our stack. |
| 1280x1024x32 | fps | - | - | 35 ML14 (faster, confirmed) | - | - | not measured | The engine cap, as above. |

<details><summary>Usable no-AA rows (2)</summary>

**1024x768x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 35  | ML14 | Pentium D 960 3.6GHz (faster) | 166 | newest Amigamerlin | not stated | route not built | confirmed | cpu (0.0) | UNREACHABLE by driver work alone: CPU-bound on a faster host | 493,708 |

**1280x1024x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 35  | ML14 | Pentium D 960 3.6GHz (faster) | 166 | newest Amigamerlin | not stated | route not built | confirmed | cpu (0.0) | UNREACHABLE by driver work alone: CPU-bound on a faster host | 498,713 |

</details>

**FSAA rows (marked FSAA; not primary targets, FSAA stays off):**

| cell | AA | rows (value source CPU-class verdict) |
|---|---|---|
| 1024x768x32  | **FSAA 4** | 28 ML14 faster confirmed |
| 1280x1024x32  | **FSAA 4** | 22 ML14 faster confirmed |

### 2.14 Half-Life

- **On .124:** OpenGL (`-gl`) -> ICD. Library: HalfLife1 (WON) / CounterStrike16.
- **Route:** `lan_check.py --titles dmc,tfc`; CS 1.6 `cs16_bench.dem`
- **Demo match:** LTT: "Space Blowout" timedemo, not staged; low confidence (a video transcript).
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:330,344`
- **Ours:** no fps row on `.124` yet.

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| res n/s, depth n/s | fps | 119 LTT (comparable-slower, corrected) | - | 119 LTT (comparable-slower, corrected) | - | - | not measured | AA not stated. LTT 119, Space Blowout, low confidence (a video transcript), XP 2200+. The demo is not staged. CS 1.6 on our stack reads 88.5 (cs16_bench.dem). |

<details><summary>Usable no-AA rows (1)</summary>

**res n/s, depth n/s, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 119  | LTT | Athlon XP 2200+ (comparable-slower) | 166 | not stated | Space Blowout timedemo | route not built | corrected | n/a | fair: comparable CPU | 379 |

</details>

## 3. Runnable once staged (benchmark programs and demos on the share, never installed on .124)

`reports/games.md` §5 (lines 348-386) lists these as installers or demo archives; none is recorded as installed on `.124`. They are installed in the build VM and staged like any title (CLAUDE.md, "INSTALL IN THE BUILD VM"). Until then their rows are targets without an instrument.

### 3.1 3DMark99 MAX

- **On .124:** D3D6. Library: installer only (BTD/3DMark_99_MAX_Pro_DX6.zip).
- **Route:** stage in the build VM, then `benchmark_runner.py` (scripts/benchmarks/benchmarks.json:202-218)
- **Demo match:** defaults = 800x600x16 (inferred where a row omits it)
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:357`
- **Ours:** no fps row on `.124` yet.

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 800x600x16 | overall score | 16333 VAS (same, confirmed) | - | 23039 HWB (much-faster, corrected) | - | - | not measured | VAS 16333 on .124's own CPU model (Win98SE, AmigaMerlin 2.9). Context only: 12364 VAF (not_found), 18291 TORMI (not_found), 18247 TORMI (not_found), 15535 TORMI (not_found), 15488 TORMI (not_found), 15365 TORMI (not_found), 15362 TORMI (not_found) |
| 1024x768x16 | overall score | 5924 GN (much-slower, corrected) | - | 5924 GN (much-slower, corrected) | - | - | not measured |  |
| 1280x1024x16 | overall score | 11043 GN (comparable, confirmed) | - | 11043 GN (comparable, confirmed) | - | - | not measured | Context only: 2816 GN (confirmed, single-chip control) |
| 1280x1024x16 | rasterizer score | 8071 GN (comparable, confirmed) | - | 8071 GN (comparable, confirmed) | - | - | not measured |  |

<details><summary>Usable no-AA rows (14)</summary>

**800x600x16, overall score**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 23039 score | HWB | Xeon X5687 @ 3.6 GHz (much-faster) | 166 | not stated | 3DMark 99 Max overall | route not built | corrected | single | stretch: shape unknown on a faster host | 287,375 |
| 22142 score | HWB | Xeon X5698 @ 4.4 GHz (much-faster) | 200 | not stated | 3DMark 99 Max overall | route not built | corrected | single | stretch: shape unknown on a faster host; card at 200 MHz (x1.20 our 166.8 on fill-bound work) | 288 |
| 17321 score | ML14 | Pentium D 960 3.6GHz (faster) | 166 | newest Amigamerlin | 3DMarks, default settings | route not built | confirmed | single | stretch: shape unknown on a faster host | 489,727 |
| 17064 score | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | Raziel64 1.01.16 | 3DMark99 MAX overall, default settings | route not built | confirmed | single | stretch: shape unknown on a faster host; PCI card, Windows ME | 277,482,702 |
| 16887 score | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | 3DMark99 MAX (3D marks) | route not built | confirmed | single | stretch: shape unknown on a faster host; PCI card, Windows ME | 701 |
| 16333 score | VAS | Athlon XP 2400+ 2.0GHz (same) | 166 | Amigamerlin 2.9 | 3DMarks, defaults | route not built | confirmed | single | fair: same CPU as .124 | 356 |

**1024x768x16, overall score**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 5924 score | GN | Pentium III 800 MHz (Dell Dimension XPS T6 (much-slower) | 166 | not stated in text | overall 3DMark score | route not built | corrected | single | should be beatable: slower host | 153 |
| 5923 score | GN | Pentium III 800 MHz (much-slower) | 166 | Raziel64, 128MB mode | 3DMark99 Max overall | route not built | confirmed | single | should be beatable: slower host | 190,307 |

**1280x1024x16, overall score**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 11043 score | GN | Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable) | 166 | Amigamerlin 2.9 | overall 3DMark score | route not built | confirmed | single | fair: comparable CPU | 149,187,302 |
| 11015 score | GN | Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable) | 166 | Amigamerlin 2.9 | overall 3DMark score | route not built | confirmed | single | fair: comparable CPU | 150 |
| 8625 score | GN | Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable) | 166 | Voodoo5 6000 Resource Group 1.05.04 (V | overall 3DMark score | route not built | confirmed | single | fair: comparable CPU | 151,303 |
| 7114 score | GN | Athlon XP 2600+ 2.13GHz (comparable) | 166 | Raziel64 1.01.16, 256MB | overall 3DMarks | route not built | confirmed | single | fair: comparable CPU | 304 |
| 7095 score | GN | Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable) | 166 | Raziel64 1.01.16 | overall 3DMark score | route not built | confirmed | single | fair: comparable CPU | 152 |

**1280x1024x16, rasterizer score**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 8071 score | GN | Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable) | 166 | AmigaMerlin, 256MB mode | 3DMark99 Max rasterizer score | route not built | confirmed | single | fair: comparable CPU | 188 |

</details>

### 3.2 3DMark2000

- **On .124:** D3D7. Library: installer only (BTD/3DMark2000_Pro_v1.1_DX7).
- **Route:** stage in the build VM (benchmarks.json:219-235)
- **Demo match:** defaults = 1024x768x16 (inferred where a row omits it)
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:358`
- **Ours:** no fps row on `.124` yet.

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 1024x768x16 | overall score | 7863 SUD (comparable, confirmed) | - | 12740 HWB (much-faster, corrected) | - | - | not measured | VAS 7565 (same CPU) and SUD 7863 (comparable). Context only: 8539 TORMI (not_found), 8480 TORMI (not_found), 8474 TORMI (not_found), 8472 TORMI (not_found), 8411 TORMI (not_found), 8410 TORMI (not_found), 8408 TORMI (not_found) |
| 1024x768x32 | overall score | 6426 SUD (comparable, confirmed) | - | 6426 SUD (comparable, confirmed) | - | - | not measured |  |

<details><summary>Usable no-AA rows (9)</summary>

**1024x768x16, overall score**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 12740 score | HWB | Xeon X5698 @ 4.4 GHz (much-faster) | 200 | not stated | 3DMark2000 overall | route not built | corrected | single | stretch: shape unknown on a faster host; card at 200 MHz (x1.20 our 166.8 on fill-bound work) | 284,376 |
| 9810 score | HWB | Xeon X5687 @ 3.6 GHz (much-faster) | 166 | not stated | 3DMark2000 overall | route not built | corrected | single | stretch: shape unknown on a faster host | 285 |
| 9050 score | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | Raziel64 1.01.16 | 3DMark2000 v1.1 overall, default setting | route not built | confirmed | single | stretch: shape unknown on a faster host; PCI card, Windows ME | 278,483,700 |
| 8917 score | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | 3DMark2000 v1.1, default (3D marks) | route not built | confirmed | single | stretch: shape unknown on a faster host; PCI card, Windows ME | 699 |
| 8685 score | ML14 | Pentium D 960 3.6GHz (faster) | 166 | newest Amigamerlin | 3DMarks, default settings | route not built | confirmed | single | stretch: shape unknown on a faster host | 490,728 |
| 7863 score | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | overall score | route not built | confirmed | single | fair: comparable CPU | 36 |
| 7565 score | VAS | Athlon XP 2400+ 2.0GHz (same) | 166 | Amigamerlin 2.9 | 3DMarks, free-version defaults | route not built | confirmed | single | fair: same CPU as .124 | 355 |
| 6366 score | HWB | Pentium III-S 1400 (slower) | 166 | not stated | 3DMark2000 overall | route not built | corrected | single | should be beatable: slower host | 286 |

**1024x768x32, overall score**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 6426 score | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | overall score | route not built | confirmed | single | fair: comparable CPU | 37 |

</details>

### 3.3 3DMark2001 SE

- **On .124:** D3D8. Library: installer only (BTD/3DMark2001_SE_DX8.zip).
- **Route:** stage in the build VM (benchmarks.json:236-252); Nature is N/A on a VSA-100
- **Demo match:** defaults = 1024x768x32 (inferred where a row omits it)
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:359`
- **Ours:** no fps row on `.124` yet.

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 1024x768x32 | Car Chase High (fps) | 20.1 X86 (comparable, confirmed/corrected) | - | 20.1 X86 (comparable, confirmed/corrected) | - | - | not measured | cUsLs 3572 on an XP-M 2800+ at 1991 MHz, .124's clock: the fairest single target. |
| 1024x768x32 | Car Chase Low (fps) | 50.1 X86 (comparable, confirmed/corrected) | - | 50.1 X86 (comparable, confirmed/corrected) | - | - | not measured | cUsLs 3572 on an XP-M 2800+ at 1991 MHz, .124's clock: the fairest single target. |
| 1024x768x32 | Dragothic High (fps) | 15.9 X86 (comparable, confirmed/corrected) | - | 15.9 X86 (comparable, confirmed/corrected) | - | - | not measured | cUsLs 3572 on an XP-M 2800+ at 1991 MHz, .124's clock: the fairest single target. |
| 1024x768x32 | Dragothic Low (fps) | 48.9 X86 (comparable, confirmed/corrected) | - | 48.9 X86 (comparable, confirmed/corrected) | - | - | not measured | cUsLs 3572 on an XP-M 2800+ at 1991 MHz, .124's clock: the fairest single target. |
| 1024x768x32 | Fill rate multi-texturing (MTexel/s) | 964.8 X86 (comparable, confirmed/corrected) | - | 964.8 X86 (comparable, confirmed/corrected) | - | - | not measured | cUsLs 3572 on an XP-M 2800+ at 1991 MHz, .124's clock: the fairest single target. |
| 1024x768x32 | Fill rate single-texturing (MTexel/s) | 634.2 X86 (comparable, confirmed/corrected) | - | 634.2 X86 (comparable, confirmed/corrected) | - | - | not measured | cUsLs 3572 on an XP-M 2800+ at 1991 MHz, .124's clock: the fairest single target. |
| 1024x768x32 | High polygon 1 light (MTri/s) | 4.9 X86 (comparable, confirmed/corrected) | - | 4.9 X86 (comparable, confirmed/corrected) | - | - | not measured | cUsLs 3572 on an XP-M 2800+ at 1991 MHz, .124's clock: the fairest single target. |
| 1024x768x32 | High polygon 8 lights (MTri/s) | 2 X86 (comparable, confirmed/corrected) | - | 2 X86 (comparable, confirmed/corrected) | - | - | not measured | cUsLs 3572 on an XP-M 2800+ at 1991 MHz, .124's clock: the fairest single target. |
| 1024x768x32 | Lobby High (fps) | 40.6 X86 (comparable, confirmed/corrected) | - | 40.6 X86 (comparable, confirmed/corrected) | - | - | not measured | cUsLs 3572 on an XP-M 2800+ at 1991 MHz, .124's clock: the fairest single target. |
| 1024x768x32 | Lobby Low (fps) | 86.4 X86 (comparable, confirmed/corrected) | - | 86.4 X86 (comparable, confirmed/corrected) | - | - | not measured | cUsLs 3572 on an XP-M 2800+ at 1991 MHz, .124's clock: the fairest single target. |
| 1024x768x32 | Point sprites (MSprite/s) | 1 X86 (comparable, confirmed/corrected) | - | 1 X86 (comparable, confirmed/corrected) | - | - | not measured | cUsLs 3572 on an XP-M 2800+ at 1991 MHz, .124's clock: the fairest single target. |
| 1024x768x32 | Vertex shader (fps) | 22.4 X86 (comparable, confirmed/corrected) | - | 22.4 X86 (comparable, confirmed/corrected) | - | - | not measured | cUsLs 3572 on an XP-M 2800+ at 1991 MHz, .124's clock: the fairest single target. |
| 1024x768x32 | overall score | 3572 cUsLs (comparable, confirmed) | - | 6477 TM (much-faster, corrected) | - | - | not measured | cUsLs 3572 on an XP-M 2800+ at 1991 MHz, .124's clock: the fairest single target. Context only: 3882 TORMI (not_found), 3870 TORMI (not_found), 3827 TORMI (not_found), 3826 TORMI (not_found), 3805 TORMI (not_found), 3801 TORMI (not_found) |

<details><summary>Usable no-AA rows (24)</summary>

**1024x768x32, Car Chase High (fps)**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 20.1  | X86 | Athlon XP 2800+ Barton @ 2142 MHz (comparable) | 166 | Amigamerlin 3.1 R6 | Car Chase - High Detail | route not built | confirmed/corrected | single | fair: comparable CPU | 72,342 |

**1024x768x32, Car Chase Low (fps)**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 50.1  | X86 | Athlon XP 2800+ Barton @ 2142 MHz (comparable) | 166 | Amigamerlin 3.1 R6 | Car Chase - Low Detail | route not built | confirmed/corrected | single | fair: comparable CPU | 71,341 |

**1024x768x32, Dragothic High (fps)**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 15.9  | X86 | Athlon XP 2800+ Barton @ 2142 MHz (comparable) | 166 | Amigamerlin 3.1 R6 | Dragothic - High Detail | route not built | confirmed/corrected | single | fair: comparable CPU | 74,344 |

**1024x768x32, Dragothic Low (fps)**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 48.9  | X86 | Athlon XP 2800+ Barton @ 2142 MHz (comparable) | 166 | Amigamerlin 3.1 R6 | Dragothic - Low Detail | route not built | confirmed/corrected | single | fair: comparable CPU | 73,343 |

**1024x768x32, Fill rate multi-texturing (MTexel/s)**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 964.8 MTexels/s | X86 | Athlon XP 2800+ Barton @ 2142 MHz (comparable) | 166 | Amigamerlin 3.1 R6 | Fill Rate - Multi-Texturing | route not built | confirmed/corrected | single | fair: comparable CPU | 78,348 |

**1024x768x32, Fill rate single-texturing (MTexel/s)**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 634.2 MTexels/s | X86 | Athlon XP 2800+ Barton @ 2142 MHz (comparable) | 166 | Amigamerlin 3.1 R6 | Fill Rate - Single-Texturing | route not built | confirmed/corrected | single | fair: comparable CPU | 77,347 |

**1024x768x32, High polygon 1 light (MTri/s)**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 4.9 MTriangles/s | X86 | Athlon XP 2800+ Barton @ 2142 MHz (comparable) | 166 | Amigamerlin 3.1 R6 | High Polygon Count - 1 light | route not built | confirmed/corrected | single | fair: comparable CPU | 79,349 |

**1024x768x32, High polygon 8 lights (MTri/s)**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 2 MTriangles/s | X86 | Athlon XP 2800+ Barton @ 2142 MHz (comparable) | 166 | Amigamerlin 3.1 R6 | High Polygon Count - 8 lights | route not built | confirmed/corrected | single | fair: comparable CPU | 80,350 |

**1024x768x32, Lobby High (fps)**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 40.6  | X86 | Athlon XP 2800+ Barton @ 2142 MHz (comparable) | 166 | Amigamerlin 3.1 R6 | Lobby - High Detail | route not built | confirmed/corrected | single | fair: comparable CPU | 76,346 |

**1024x768x32, Lobby Low (fps)**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 86.4  | X86 | Athlon XP 2800+ Barton @ 2142 MHz (comparable) | 166 | Amigamerlin 3.1 R6 | Lobby - Low Detail | route not built | confirmed/corrected | single | fair: comparable CPU | 75,345 |

**1024x768x32, Point sprites (MSprite/s)**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 MSprites/s | X86 | Athlon XP 2800+ Barton @ 2142 MHz (comparable) | 166 | Amigamerlin 3.1 R6 | Point Sprites | route not built | confirmed/corrected | single | fair: comparable CPU | 82,352 |

**1024x768x32, Vertex shader (fps)**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 22.4  | X86 | Athlon XP 2800+ Barton @ 2142 MHz (comparable) | 166 | Amigamerlin 3.1 R6 | Vertex Shader | route not built | confirmed/corrected | single | fair: comparable CPU | 81,351 |

**1024x768x32, overall score**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 6477 score | TM | Core i7-2600K @ 5 GHz (much-faster) | 201 | Koolsmoky beta drivers | 3DMark2001 SE overall | route not built | corrected | single | stretch: shape unknown on a faster host; card at 201 MHz (x1.21 our 166.8 on fill-bound work) | 290 |
| 6472 score | HWB | Xeon X5698 @ 4.4 GHz (much-faster) | 200 | not stated | 3DMark2001 SE overall | route not built | corrected | single | stretch: shape unknown on a faster host; card at 200 MHz (x1.20 our 166.8 on fill-bound work) | 280,377 |
| 6016 score | HWBF | Core 2 Duo E8400 (much-faster) | 200 | Koolsmoky beta drivers | 3DMark2001 SE overall | route not built | confirmed | single | stretch: shape unknown on a faster host; card at 200 MHz (x1.20 our 166.8 on fill-bound work) | 289 |
| 5453 score | HWB | Xeon X5687 @ 3.6 GHz (much-faster) | 166 | not stated | 3DMark2001 SE overall | route not built | confirmed | single | stretch: shape unknown on a faster host | 281 |
| 4269 score | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | 3DMark2001 SE v330 overall, default sett | route not built | confirmed/corrected | single | stretch: shape unknown on a faster host; PCI card, Windows ME | 279,484,697 |
| 4085 score | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | Raziel64 Evolution 1.01.16 + 3dfx Tool | 3DMark2001 SE build 330, default (3D mar | route not built | confirmed | single | stretch: shape unknown on a faster host; PCI card, Windows ME | 698 |
| 3851 score | ML14 | Pentium D 960 3.6GHz (faster) | 166 | newest Amigamerlin | 3DMarks, default settings | route not built | confirmed | single | stretch: shape unknown on a faster host | 491,729 |
| 3572 score | cUsLs | Athlon XP-M 2800+ @ 1991 MHz (12x166) (comparable) | 166 | not stated | 3DMark2001 SE overall | route not built | confirmed | single | fair: comparable CPU | 282 |
| 3434 score | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | overall score | route not built | confirmed | single | fair: comparable CPU | 38 |
| 3422 score | 3DFXZ | Athlon XP 2600+ Thoroughbred (166x12.5) (comparable) | 166 | Amigamerlin 2.9 | overall score | route not built | confirmed | single | fair: comparable CPU | 51,291,732 |
| 3384 score | X86 | Athlon XP 2800+ Barton @ 2142 MHz (comparable) | 166 | Amigamerlin 3.1 R6 | overall score | route not built | confirmed/corrected | single | fair: comparable CPU | 67,206,338 |
| 2380 score | HWB | Pentium III-S 1400 (slower) | 166 | not stated | 3DMark2001 SE overall | route not built | confirmed/corrected | single | should be beatable: slower host | 283,378 |

</details>

**FSAA rows (marked FSAA; not primary targets, FSAA stays off):**

| cell | AA | rows (value source CPU-class verdict) |
|---|---|---|
| 1024x768x32 Car Chase High (fps) | **FSAA 2** | 18.4 X86 comparable confirmed |
| 1024x768x32 Car Chase High (fps) | **FSAA 4** | 12.3 X86 comparable confirmed |
| 1024x768x32 Car Chase Low (fps) | **FSAA 2** | 45 X86 comparable confirmed |
| 1024x768x32 Car Chase Low (fps) | **FSAA 4** | 26.3 X86 comparable confirmed |
| 1024x768x32 Dragothic High (fps) | **FSAA 2** | 15.6 X86 comparable confirmed |
| 1024x768x32 Dragothic High (fps) | **FSAA 4** | 11.8 X86 comparable confirmed |
| 1024x768x32 Dragothic Low (fps) | **FSAA 2** | 46.4 X86 comparable confirmed |
| 1024x768x32 Dragothic Low (fps) | **FSAA 4** | 29.2 X86 comparable confirmed |
| 1024x768x32 Fill rate multi-texturing (MTexel/s) | **FSAA 2** | 568.7 X86 comparable confirmed |
| 1024x768x32 Fill rate multi-texturing (MTexel/s) | **FSAA 4** | 261.3 X86 comparable confirmed |
| 1024x768x32 Fill rate single-texturing (MTexel/s) | **FSAA 2** | 314.2 X86 comparable confirmed |
| 1024x768x32 Fill rate single-texturing (MTexel/s) | **FSAA 4** | 137.5 X86 comparable confirmed |
| 1024x768x32 Lobby High (fps) | **FSAA 2** | 31 X86 comparable confirmed |
| 1024x768x32 Lobby High (fps) | **FSAA 4** | 15.7 X86 comparable confirmed |
| 1024x768x32 Lobby Low (fps) | **FSAA 2** | 66.2 X86 comparable confirmed |
| 1024x768x32 Lobby Low (fps) | **FSAA 4** | 29.3 X86 comparable confirmed |
| 1024x768x32 overall score | **FSAA 2** | 2876 X86 comparable confirmed/corrected |
| 1024x768x32 overall score | **FSAA 4** | 1643 X86 comparable confirmed/corrected |
| 1024x768x32 overall score | **FSAA 8 (not applied, per the source)** | 1639 X86 comparable confirmed |

### 3.4 Final Reality

- **On .124:** DX5/6 (inferred). Library: installer only (BTD/FinalReality.exe).
- **Route:** stage in the build VM
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:361`
- **Ours:** no fps row on `.124` yet.

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| n/sx16 | score | - | - | 31.42 ML21 (much-faster, confirmed) | - | - | not measured |  |
| res n/s, depth n/s | score | - | - | 20.97 ML14 (faster, confirmed) | - | - | not measured |  |

<details><summary>Usable no-AA rows (3)</summary>

**n/sx16, score**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 31.42 score | ML21 | Phenom II X4 980 3.7GHz (much-faster) | 166 | Raziel64 1.01.16 | default settings, 5 repeats | route not built | confirmed | n/a | stretch: shape unknown on a faster host; PCI card, Windows ME | 486,704 |
| 30.03 score | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | Final Reality 1.01 (score) | route not built | confirmed | n/a | stretch: shape unknown on a faster host; PCI card, Windows ME | 703 |

**res n/s, depth n/s, score**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 20.97 score | ML14 | Pentium D 960 3.6GHz (faster) | 166 | newest Amigamerlin (version not stated | default settings | route not built | confirmed | n/a | stretch: shape unknown on a faster host | 487,731 |

</details>

### 3.5 Expendable

- **On .124:** D3D (inferred). Library: demo archive only (DSW/expendabledemo.zip).
- **Route:** stage the demo in the build VM; its timedemo route is not researched
- **Demo match:** ML21: built-in test; SUD: not named
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:367`
- **Ours:** no fps row on `.124` yet.

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 800x600x32 | fps | - | - | 178 ML21 (much-faster, confirmed) | - | - | not measured |  |
| 1024x768x16 | fps | 150 SUD (comparable, confirmed) | - | 150 SUD (comparable, confirmed) | - | - | not measured |  |
| 1024x768x32 | fps | 133 SUD (comparable, confirmed) | - | 134 ML21 (much-faster, confirmed) | - | - | not measured |  |
| 1600x1200x16 | fps | 86 SUD (comparable, confirmed) | - | 86 SUD (comparable, confirmed) | - | - | not measured |  |
| 1600x1200x32 | fps | 83 SUD (comparable, confirmed) | - | 83 SUD (comparable, confirmed) | - | - | not measured |  |

<details><summary>Usable no-AA rows (10)</summary>

**800x600x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 178  | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | Raziel64 1.01.16 | Expendable built-in test (Avg/Min) | route not built | confirmed | lowest (next step e=0.58) (0.58) | stretch: shape unknown on a faster host; PCI card, Windows ME | 257,450,662 |
| 148  | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | ModLabs Expendable run (avg) | route not built | confirmed | lowest (next step e=0.48) (0.48) | stretch: shape unknown on a faster host; PCI card, Windows ME | 659 |

**1024x768x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 150  | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | benchmark (not named) | route not built | confirmed | lowest (next step e=0.62) (0.62) | fair: comparable CPU | 43 |

**1024x768x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 134  | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | Raziel64 1.01.16 | Expendable built-in test (Avg/Min) | route not built | confirmed | mixed (0.58) | stretch: partly CPU-bound on a faster host; PCI card, Windows ME | 258,451,663 |
| 133  | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | benchmark (not named) | route not built | confirmed | lowest (next step e=0.53) (0.53) | fair: comparable CPU | 44 |
| 117  | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | ModLabs Expendable run (avg) | route not built | confirmed | mixed (0.48) | stretch: partly CPU-bound on a faster host; PCI card, Windows ME | 660 |

**1600x1200x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 86  | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | benchmark (not named) | route not built | confirmed | fill (0.62) | fair: comparable CPU | 45 |

**1600x1200x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 83  | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | benchmark (not named) | route not built | confirmed | mixed (0.53) | fair: comparable CPU | 46 |
| 68  | ML21 | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | 166 | Raziel64 1.01.16 | Expendable built-in test (Avg/Min) | route not built | confirmed | fill (0.76) | reachable: GPU-side target (fill-bound on that host); PCI card, Windows ME | 259,452,664 |
| 63  | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | AmigaMerlin R2.9 | ModLabs Expendable run (avg) | route not built | confirmed | fill (0.69) | reachable: GPU-side target (fill-bound on that host); PCI card, Windows ME | 661 |

</details>

**FSAA rows (marked FSAA; not primary targets, FSAA stays off):**

| cell | AA | rows (value source CPU-class verdict) |
|---|---|---|
| 800x600x32  | **FSAA 2** | 100 ML21 much-faster confirmed; 89 ML21 much-faster confirmed |
| 800x600x32  | **FSAA 4** | 55 ML21 much-faster confirmed; 49 ML21 much-faster confirmed |
| 800x600x32  | **FSAA 8** | 27 ML21 much-faster confirmed; 26.1 ML21 much-faster confirmed |
| 1024x768x32  | **FSAA 2** | 71 ML21 much-faster confirmed; 64 ML21 much-faster confirmed |
| 1024x768x32  | **FSAA 4** | 36 ML21 much-faster confirmed; 32 ML21 much-faster confirmed |
| 1024x768x32  | **FSAA 8** | 17.2 ML21 much-faster confirmed |
| 1600x1200x32  | **FSAA 2** | 36 ML21 much-faster confirmed; 33 ML21 much-faster confirmed |
| 1600x1200x32  | **FSAA 4** | 17 ML21 much-faster confirmed; 16 ML21 much-faster confirmed |
| 1600x1200x32  | **FSAA 8** | 17.4 ML21 much-faster confirmed; 16.1 ML21 much-faster confirmed |

### 3.6 Evolva

- **On .124:** D3D (inferred). Library: demo archive only (DSW/evolvademo.zip).
- **Route:** stage the demo; its rolling-demo route is not researched
- **Demo match:** VAS: Level4Playback13
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:370`
- **Ours:** no fps row on `.124` yet.

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 640x480x16 | fps | 170.6 VAS (same, confirmed) | - | 170.6 VAS (same, confirmed) | - | - | not measured |  |
| 1024x768x16 | fps | 175 SUD (comparable, confirmed) | - | 175 SUD (comparable, confirmed) | - | - | not measured |  |
| 1024x768x32 | fps | 149 SUD (comparable, confirmed) | - | 149 SUD (comparable, confirmed) | - | - | not measured |  |
| 1600x1200x16 | fps | 91 SUD (comparable, confirmed) | - | 91 SUD (comparable, confirmed) | - | - | not measured |  |
| 1600x1200x32 | fps | 70 SUD (comparable, confirmed) | - | 70 SUD (comparable, confirmed) | - | - | not measured |  |

<details><summary>Usable no-AA rows (6)</summary>

**640x480x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 170.6  | VAS | Athlon XP 2400+ 2.0GHz (same) | 166 | Amigamerlin 2.9 | Level4Playback13 | route not built | confirmed | single | fair: same CPU as .124 | 361 |

**1024x768x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 175  | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | benchmark (not named) | route not built | confirmed | lowest (next step e=0.73) (0.73) | fair: comparable CPU | 39 |

**1024x768x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 149  | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | benchmark (not named) | route not built | confirmed | lowest (next step e=0.85) (0.85) | fair: comparable CPU | 40 |
| 138  | VAS | Athlon XP 2400+ 2.0GHz (same) | 166 | Amigamerlin 2.9 | Level4Playback13 | route not built | confirmed | single | fair: same CPU as .124 | 362 |

**1600x1200x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 91  | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | benchmark (not named) | route not built | confirmed | fill (0.73) | fair: comparable CPU | 41 |

**1600x1200x32, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 70  | SUD | Athlon XP 2600+ (333 MHz FSB) (comparable) | 166 | 3DHQ 1.09.04 (community) | benchmark (not named) | route not built | confirmed | fill (0.85) | fair: comparable CPU | 42 |

</details>

### 3.7 Need for Speed: Porsche Unleashed

- **On .124:** D3D. Library: full game in WXP/ (games.md:383), never installed.
- **Route:** install in the build VM; Fraps-like timing needs an instrument (ring flips)
- **Demo match:** 3DC: Schwarzwald, Fraps
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:383`
- **Ours:** no fps row on `.124` yet.

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| 1024x768x16 | fps | 64.3 3DC (slower, confirmed) | - | 78 3DC (faster, confirmed) | - | - | not measured |  |

<details><summary>Usable no-AA rows (2)</summary>

**1024x768x16, fps**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 78  | 3DC | Mobile Athlon XP Barton 2600+ @2.6 GHz (faster) | 183 | SFFT Alpha 41 | Schwarzwald track | route not built | confirmed | single | stretch: shape unknown on a faster host; card at 183 MHz (x1.10 our 166.8 on fill-bound work) | 527 |
| 64.3  | 3DC | Mobile Athlon XP Barton 2600+ @1.0 GHz (slower) | 183 | SFFT Alpha 41 | Schwarzwald track | route not built | confirmed | single | should be beatable: slower host; card at 183 MHz (x1.10 our 166.8 on fill-bound work) | 528 |

</details>

**FSAA rows (marked FSAA; not primary targets, FSAA stays off):**

| cell | AA | rows (value source CPU-class verdict) |
|---|---|---|
| 1024x768x16  | **FSAA 4** | 36.1 3DC faster confirmed; 25 3DC slower confirmed |

### 3.8 WizMark3D

- **On .124:** D3D. Library: not found on the share (not recorded in games.md §5).
- **Route:** find it first
- **Source for the route:** `vcr-kmd/evidence/perf_1205/reports/games.md:348-386`
- **Ours:** no fps row on `.124` yet.

| cell | metric | fair target | like-for-like | best credible | ours (off / on) | AmigaMerlin .124 | status | note |
|---|---|---|---|---|---|---|---|---|
| n/sx16 | score | - | - | 510622 ML21 (much-faster, confirmed) | - | - | not measured |  |
| res n/s, depth n/s | score | - | - | 369478 ML14 (faster, confirmed) | - | - | not measured |  |

<details><summary>Usable no-AA rows (3)</summary>

**n/sx16, score**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 510622 score | ML21 | Phenom II X4 980 3.7GHz (much-faster) | 166 | Amigamerlin R2.9 | default settings | route not built | confirmed | n/a | stretch: shape unknown on a faster host; PCI card, Windows ME | 485,705 |
| 495540 score | ML21 | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) | 166 | Raziel64 Evolution 1.01.16 + 3dfx Tool | WizMark3D (score) | route not built | confirmed | n/a | stretch: shape unknown on a faster host; PCI card, Windows ME | 706 |

**res n/s, depth n/s, score**

| value | source | host CPU (class) | card MHz | driver | test / demo | like-for-like | verdict | shape (e) | CPU flag | row ids |
|---|---|---|---|---|---|---|---|---|---|---|
| 369478 score | ML14 | Pentium D 960 3.6GHz (faster) | 166 | newest Amigamerlin | default settings | route not built | confirmed | n/a | stretch: shape unknown on a faster host | 488,730 |

</details>

## 4. Titles we run with NO published V5 6000 number

The target is AmigaMerlin on `.124` where we have it, otherwise "beat our current number by the fill/transport model" (`reports/perf.md` §6.2, lines 538-568).

| title | API | target |
|---|---|---|
| Counter-Strike 1.6 | OpenGL | AmigaMerlin on .124: 52.7-54.5 at 1280x960x32 (docs/v56k-benchmark-plan.md:805). Already beaten (93.1). Keep it as a regression guard; LTT's Half-Life 119 is context. |
| Return to Castle Wolfenstein | OpenGL | AmigaMerlin on .124 with Wicked3D: 117.9 / 91.9 at 1024x768 16/32, 113.3 / 111.5 at 800x600, 128.4 at 640x480x16 (oglglide.md:149). NOT beaten: all-ours 59.6 at 1024x768x32, hybrid 97.6 at 1024x768x16. |
| System Shock 2 | D3D (DX6 Dark) | fill/transport model (perf.md §6.2): 21.8 today -> 33-50 shown after the tiled chain -> 50-100 after 4 chips (vsync on, 100 Hz). |
| Jedi Knight DF2 | D3D (DX5) | model: 22.1 today -> 33-50 after tiling -> 100 (the 100 Hz cap) after 4 chips (perf.md §6.2). |
| Mysteries of the Sith | D3D (DX5) | model as Jedi Knight (same engine, inferred). |
| Thief II (NewDark) | D3D9 | beat our current number (none yet: ring flips only) by the model; ignores WM_CLOSE. |
| Thief Gold | D3D (DX6 Dark) | model as SS2 (inferred fill-bound). |
| Hidden & Dangerous Deluxe | D3D8 | beat our current number (none yet). |
| Shogo | D3D (DX6) | beat our current number (none yet). |
| Rainbow Six | D3D (DX5/6) | beat our current number (none yet); errors with the D3D switches armed. |
| Red Faction | D3D8 | beat our current number (none yet); runs 640x480x16 (G66). |
| Halo CE | D3D9 | needs an instrument first: the timedemo never ends (games.md:101). |
| UT2003 | D3D8 | published rows are FSAA only (3DFXZ): model 9.41 -> 13-17 after M1 -> 30-45 after M4-M5 (perf.md §6.2); the 2x-FSAA row of 47 at 1024x768 is an inferred no-AA floor on that host. |
| SoF2, Jedi Academy, SoF, SiN Gold, Hexen II, Tribes 2 | OpenGL | beat our current number; most have no fps route yet (games.md:331-338). |
| Unreal Gold, Deus Ex | Glide | beat our current number (none recorded); CPU-bound like UT99. |
| Carmageddon 2 | Glide | beat our current number (none recorded). Its D3D path must not be used. |

## 5. Not runnable on .124: context only

These titles have published V5 6000 rows but are not in `.124`'s runnable set (`reports/games.md` §2, §4, §5). Their rows are context, not targets.

| title | rows (cell: value source verdict [AA]) |
|---|---|
| Doom 3 | 640x480, depth n/s: 20 DGv confirmed |
| Heavy Metal FAKK2 | 1024x768x16 FSAA 4: 56.1 3DC confirmed; 1024x768x16 FSAA 4: 55.1 3DC confirmed; 1024x768x32: 126.1 3DC confirmed; 1024x768x32: 76.2 3DC confirmed; 1024x768x32 FSAA 4: 39 3DC confirmed; 1024x768x32 FSAA 4: 38.9 3DC confirmed; 1600x1200x16: 76.6 3DC confirmed; 1600x1200x32: 64.7 3DC confirmed |
| Jedi Knight II | 1024x768x32: 129 DGv corrected; 1024x768x32: 105 SUD confirmed; 1024x768x32 FSAA 2: 96 DGv corrected; 1024x768x32 FSAA 4: 51 DGv corrected; 1600x1200x32: 66 SUD confirmed |
| Ultima IX | 1024x768x16: 47 3DC confirmed; 1024x768x16: 25 3DC confirmed; 1024x768x16 FSAA 2: 40 3DC confirmed; 1024x768x16 FSAA 2: 25 3DC confirmed; 1024x768x32: 47 3DC confirmed; 1024x768x32: 25 3DC confirmed; 1024x768x32 FSAA 2: 37 3DC confirmed; 1024x768x32 FSAA 2: 25 3DC confirmed; 1600x1200x16: 40 3DC confirmed/unverifiable; 1600x1200x16: 25 3DC confirmed; 1600x1200x32: 30 3DC confirmed/unverifiable; 1600x1200x32: 24 3DC confirmed |
| Incoming | 800x600x32: 251.4 ML21 confirmed; 800x600x32: 251 ML21 corrected; 800x600x32: 215.41 ML21 confirmed; 800x600x32 FSAA 2: 126 ML21 confirmed; 800x600x32 FSAA 2: 123 ML21 confirmed; 800x600x32 FSAA 4: 75 ML21 confirmed; 800x600x32 FSAA 4: 60 ML21 confirmed; 800x600x32 FSAA 8: 29 ML21 confirmed; 800x600x32 FSAA 8: 27 ML21 confirmed; 1024x768x32: 170.1 ML21 confirmed/corrected; 1024x768x32: 170 ML21 corrected; 1024x768x32: 163.79 ML21 confirmed; 1024x768x32 FSAA 2: 89 ML21 confirmed; 1024x768x32 FSAA 4: 50 ML21 confirmed; 1024x768x32 FSAA 4: 37 ML21 confirmed; 1024x768x32 FSAA 8: 21 ML21 confirmed; 1024x768x32 FSAA 8: 16 ML21 confirmed |
| Star Wars: Rogue Squadron | 1024x768x32: 137 ML14 confirmed; 1024x768x32 FSAA 4: 121 ML14 confirmed; 1280x1024x32: 126 ML14 confirmed; 1280x1024x32 FSAA 4: 82 ML14 confirmed |
| American McGee's Alice | 640x480x16: 75.5 VAS confirmed; 1024x768x16(22pf): 30.2 VAS corrected |
| Dungeon Siege 2 | 800x600x32: 29.5 3DC confirmed; 800x600x32: 18.8 3DC confirmed; 800x600x32 FSAA 2: 25.4 3DC confirmed; 800x600x32 FSAA 2: 17.9 3DC confirmed |
| Max Payne 2 | 1024x768x32 FSAA 4: 36 3DC confirmed; 1024x768x32 FSAA 4: 35 3DC confirmed; 1024x768x32: 100 3DC confirmed; 1024x768x32: 53 3DC confirmed; 1600x1200x32: 6 3DC confirmed |
| PC Player D3D Benchmark | 640x480x16: 393.3 VAF not_found |
| Turok (demo) | 640x480, depth n/s: 426 DG21 confirmed |
| composites / averages (OTHER) | 640x480 16: 142.1 VAS (composite index); 1024x768 16(22pf): 110.86 VAS (composite index); 1024x768 32: 86.1 VE (Voodoo Extreme preview, Dec 2000 (relaye); 1024x768 mixed: 84.1 3DC (3DCenter CPU-scaling summary, average fp); 1024x768 mixed: 50.5 3DC (3DCenter CPU-scaling summary, average fp); 1024x768 mixed: 36.6 3DC (3DCenter CPU-scaling summary, average fp); 1024x768 mixed: 30.7 3DC (3DCenter CPU-scaling summary, average fp) |

## 6. Source register

| key | source | host CPU (class) | card / OS / board (as reported) | drivers seen | rows |
|---|---|---|---|---|---|
| ML21 | ModLabs.net - Return of the King! zx-c64 Voodoo 5 6000 Revie | AMD Phenom II X4 980 BE 3.7 GHz (much-faster); AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster); Phenom II X4 980 3.7GHz (much-faster) | ASRock AM2NF3-VSTA (nForce3), 2 GB DDR2-800, Windows ME; zx-c64 V5 6000 PCI reproduction 1 | AmigaMerlin R2.9; AmigaMerlin R2.9 + MiniGL 1.49; Amigamerlin R2.9 | 143 |
| 3DC | 3DCenter - 3dfx Voodoo5 6000 Review | Mobile Athlon XP 2600+ @2.6GHz (faster); Mobile Athlon XP 2600+ Barton @ 1.0 GHz (slower); Mobile Athlon XP 2600+ Barton @ 2.6 GHz (faster) | KT333; V5 6000 AGP at 183/183 MHz | 3dfx Glide; 3dfx Glide (3DCenter Voodoo set); 3dfx Glide (SFFT-era driver set) | 60 |
| X86 | x86-secret - Retro-test: Voodoo 5 6000 | Athlon XP 2800+ Barton @ 2142 MHz (16x13 (comparable); Athlon XP 2800+ Barton @ 2142 MHz (comparable) | GA-7VRX (KT333), 512MB, WinXP Pro SP2; rev 3700A 166 MHz | Amigamerlin 3.1 R6; Amigamerlin 3.1 R6 + MesaFX 6.2.0.2 | 47 |
| ML14 | ModLabs V5 6000 AGP review ch.2 2014 | Intel Pentium D 960 3.6 GHz (faster); Pentium D 960 3.6GHz (faster) | AGP card via AGP2PCI; i865G; Win9x | newest Amigamerlin; newest Amigamerlin (version not stated); newest Amigamerlin + Metabyte WickedGL l | 29 |
| GN | GamersNexus - Back from the Dead: 3dfx's Unreleased Voodoo5  | Athlon XP 2600+ 2.13GHz (comparable); Athlon XP 2600+ Thoroughbred (2.133 GHz) (comparable); Pentium III 800 (much-slower) | Dell XPS T600, 2x256MB PC133; Strange God AGP | AmigaMerlin, 256MB mode; Amigamerlin 2.9; Raziel64 1.01.16 | 23 |
| VE | VoodooExtreme - Voodoo 5 6000 Preview | Pentium III 800 (dual-P3 box, Win98 uses (much-slower); dual Pentium III 800 (per thread #5) (much-slower) | Quantum3D AAlchemy QX 4232A, 256MB PC100, Windows 98 | 3dfx V5-6000 reference drivers (pre-rele; period 3dfx driver (not stated) | 20 |
| SUD | Sudhian - 3dfx Voodoo 5 6000 Review (Joel Hruska) | Athlon XP 2600+ (333 MHz FSB) (comparable) | EPoX 8K3A+ (KT333), 512MB DDR, Windows 2000 SP2 | 3DHQ 1.09.04 (community) | 19 |
| TORMI | VoodooAlert.de forum (DE), Snow White thread, post #37 by To | Athlon XP 3000+ (333 MHz FSB) (faster) | Chaintech 7VJL Apogee (KT333), 512 MB DDR, Win98SE, VIA 4in1 '1435v', standard AGP; Anthon | 3dfx Reference 1.04.01-beta; Amigamerlin 2.9; Raziel Evolution 1.00.09 | 19 |
| DGv | The Dodge Garage V6K benchmark brawl | Athlon XP Barton 3000+ (faster) | 3700-A @183MHz; KT333; Win98SE | Daniel Borca's OpenGL driver for 3dfx (p; Metabyte Wicked3D GL; last 3dfx non-beta reference driver | 18 |
| DG21 | The Dodge Garage 21-card shootout | Celeron 1000MHz (much-slower); Celeron Coppermine 1000MHz (much-slower) | BX; Win98SE | last available 3dfx driver | 16 |
| 3DFXZ | 3dfxzone.it - The First Review of 3dfx Voodoo5 6000 128Mb | Athlon XP 2600+ Thoroughbred (166x12.5) (comparable); Athlon XP 2600+ Thoroughbred @2.08 GHz (comparable) | Abit KX7-333, 512 MB DDR, Windows 98 SE; original V5 6000 128 MB | Amigamerlin 2.9 | 12 |
| VAS | VoodooAlert Shootout DX5-DX8.1 (Tweakstone) | Athlon XP 2400+ 2.0GHz (FSB133) (same); Athlon XP 2400+ 2.0GHz (same) | Epox 8KA3+ KT333; 512MB PC400@266; Win98SE DX8.1 | Amigamerlin 2.9 | 12 |
| RG | Voodoo 5 6000 Resource Group benchmarks (3dfx-interactive.co | AMD Athlon XP 1600+ (slower) | Gigabyte GA-7DX, 512MB DDR, SB Live, Windows 98 SE; V5 6000 at 166 MHz | leaked Voodoo5 6000 reference drivers | 8 |
| HWB | HWBOT submission by White | Pentium III-S 1400 (slower); Xeon X5687 @ 3.6 GHz (much-faster); Xeon X5698 @ 4.4 GHz (much-faster) | Intel D815EEA2 | not stated | 8 |
| VAF | VoodooAlert 'We are the Fleet' (Tweakstone) | Athlon XP 2600+ @2.13GHz (16x133) (comparable); Athlon XP 2600+ @2.13GHz (comparable) | 3700A; Biostar; OS n/s | not stated | 7 |
| FS | FiringSquad - Comdex '00 Report Part 3 | Pentium III 800E (3dfx/Quantum3D demo sy (much-slower) |  | 3dfx pre-release (not stated) | 4 |
| VAQ | VoodooAlert 'Quake 3 und Verwandte' (feinripp #14) | Athlon XP-M 2500+ @2.4GHz (18x133) (faster); Athlon XP-M 2500+ @2.4GHz (faster); Athlon XP-M 2600+ @2.5GHz (faster) | Soyo KT333 Dragon Ultra Platinum; 2x512 PC400@266; Win98SE; V5 6000 AGP @166MHz | not stated (not WickedGL) | 3 |
| PCW | PC-WELT news | n/s (unknown) |  |  | 1 |
| cUsLs | HWBOT submission by cUsLs | Athlon XP-M 2800+ @ 1991 MHz (12x166) (comparable) | EPoX 8K3A+ (KT333), 1x512MB PC3200 2-2-2-5 | not stated | 1 |
| HWBF | HWBOT forum - 'A dream come true: 3dfx Voodoo5 6000 Gold Sec | Core 2 Duo E8400 (much-faster) | Asus P5WDG2 WS Pro, 4GB DDR2, WinXP Pro | Koolsmoky beta drivers | 1 |
| TM | HWBOT forum - trevormacro thread | Core i7-2600K @ 5 GHz (much-faster) | Asus Maximus IV Extreme, 4GB DDR3, WinXP SP3 | Koolsmoky beta drivers | 1 |
| LTT | Linus Tech Tips video (transcript) | Athlon XP 2200+ (comparable-slower) | 60 Hz display | not stated | 1 |

## 7. Appendix: unchecked EXTRA rows (context only, never targets)

These 352 rows came from the research pass but were not fact-checked. They are context only. The in-scope ones (titles we run) are listed in full; the rest are counted.

| game | cell | AA | value | host CPU (class) | source | test |
|---|---|---|---|---|---|---|
| 3DMark2000 | n/sx16 | n/s | 3378 score | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | 3DMark2000 v1.1 overall, default settings - SI |
| 3DMark2000 | res n/s, depth n/s | n/s | 8991 score | Intel Core 2 Duo E8600 @ 4.0 GHz (unknown) | ModLabs.net zx-c64 Voodoo 5 6000 review | 3DMark2000 overall (author's express platform- |
| 3DMark2000 | res n/s, depth n/s | n/s | 9000 score | Intel Core 2 Extreme X6800 @ 3.0 GHz (unknown) | ModLabs.net zx-c64 Voodoo 5 6000 review | 3DMark2000 overall (author's express platform- |
| 3DMark2000 | n/sx16 | n/s | 8917 score | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | 3DMarks, default settings |
| 3DMark2000 | 1024x768x16 | n/s | 6366 score | Intel Pentium III-S 1400 MHz (Tualat (slower) | HWBOT - Vogons_Team_Acount, 3DMark2000 submiss | 3DMark score (overall) |
| 3DMark2000 | 1024x768x16 | n/s | 258.5  | Xeon X5698 @ 4.4 GHz (much-faster) | HWBot 3DMark2000 submission 5516619 (White) | Game 1 - Helicopter - Low Detail |
| 3DMark2000 | 1024x768x16 | n/s | 181.2  | Xeon X5698 @ 4.4 GHz (much-faster) | HWBot 3DMark2000 submission 5516619 (White) | Game 1 - Helicopter - Medium Detail |
| 3DMark2000 | 1024x768x16 | n/s | 74.7  | Xeon X5698 @ 4.4 GHz (much-faster) | HWBot 3DMark2000 submission 5516619 (White) | Game 1 - Helicopter - High Detail |
| 3DMark2000 | 1024x768x16 | n/s | 235.1  | Xeon X5698 @ 4.4 GHz (much-faster) | HWBot 3DMark2000 submission 5516619 (White) | Game 2 - Adventure - Low Detail |
| 3DMark2000 | 1024x768x16 | n/s | 184.6  | Xeon X5698 @ 4.4 GHz (much-faster) | HWBot 3DMark2000 submission 5516619 (White) | Game 2 - Adventure - Medium Detail |
| 3DMark2000 | 1024x768x16 | n/s | 127.5  | Xeon X5698 @ 4.4 GHz (much-faster) | HWBot 3DMark2000 submission 5516619 (White) | Game 2 - Adventure - High Detail |
| 3DMark2000 | 1024x768x16 | n/s | 9810 score | Xeon X5687 Westmere-EP @ 3.6 GHz (36 (much-faster) | HWBot 3DMark2000 submission 5863973 (lukas12p) | 3DMark2000 overall (3DMarks) |
| 3DMark2000 | 1024x768x16 | n/s | 6366 score | Pentium III-S 1400 MHz (Tualatin) (slower) | HWBot 3DMark2000 submission 3375265 (Vogons_Te | 3DMark2000 overall (3DMarks) |
| 3DMark2000 | 1024x768x16 | n/s | 749 score | Xeon X5687 @ 3600 MHz (much-faster) | HWBOT - lukas12p 3DMark2000 submission 5863973 | CPU Speed |
| 3DMark2000 | 1024x768x16 | n/s | 193.2  | Xeon X5687 @ 3600 MHz (much-faster) | HWBOT - lukas12p 3DMark2000 submission 5863973 | Game 1 - Helicopter - Low Detail |
| 3DMark2000 | 1024x768x16 | n/s | 134.5  | Xeon X5687 @ 3600 MHz (much-faster) | HWBOT - lukas12p 3DMark2000 submission 5863973 | Game 1 - Helicopter - Medium Detail |
| 3DMark2000 | 1024x768x16 | n/s | 57.5  | Xeon X5687 @ 3600 MHz (much-faster) | HWBOT - lukas12p 3DMark2000 submission 5863973 | Game 1 - Helicopter - High Detail |
| 3DMark2000 | 1024x768x16 | n/s | 184.2  | Xeon X5687 @ 3600 MHz (much-faster) | HWBOT - lukas12p 3DMark2000 submission 5863973 | Game 2 - Adventure - Low Detail |
| 3DMark2000 | 1024x768x16 | n/s | 143.2  | Xeon X5687 @ 3600 MHz (much-faster) | HWBOT - lukas12p 3DMark2000 submission 5863973 | Game 2 - Adventure - Medium Detail |
| 3DMark2000 | 1024x768x16 | n/s | 104.9  | Xeon X5687 @ 3600 MHz (much-faster) | HWBOT - lukas12p 3DMark2000 submission 5863973 | Game 2 - Adventure - High Detail |
| 3DMark2000 | 1024x768x16 | n/s | 741.8 MTexels/s | Xeon X5687 @ 3600 MHz (much-faster) | HWBOT - lukas12p 3DMark2000 submission 5863973 | Fill Rate (Single-Texturing) |
| 3DMark2000 | 1024x768x16 | n/s | 931.8 MTexels/s | Xeon X5687 @ 3600 MHz (much-faster) | HWBOT - lukas12p 3DMark2000 submission 5863973 | Fill Rate (Multi-Texturing) |
| 3DMark2000 | 1024x768x16 | n/s | 7926 KTriangles/s | Xeon X5687 @ 3600 MHz (much-faster) | HWBOT - lukas12p 3DMark2000 submission 5863973 | High Polygon Count (1 Light) |
| 3DMark2000 | 1024x768x16 | n/s | 7927 KTriangles/s | Xeon X5687 @ 3600 MHz (much-faster) | HWBOT - lukas12p 3DMark2000 submission 5863973 | High Polygon Count (4 Lights) |
| 3DMark2000 | 1024x768x16 | n/s | 12740 score | Xeon X5698 @ 4400 MHz (CPU-Z 4399.98 (much-faster) | HWBOT - White, 3DMark2000 submission 5516619 ( | 3DMark2000 overall |
| 3DMark2000 | 1024x768x16 | n/s | 6366 score | Pentium III-S 1400 MHz (Tualatin) (slower) | HWBOT - Vogons_Team_Acount, 3DMark2000 submiss | 3DMark2000 overall |
| 3DMark2000 | 1024x768x16 | n/s | 129  | Intel Pentium III-S 1400 (Tualatin-S (slower) | HWBOT 3DMark2000 submission 3375265 (Vogons_Te | Game 1 - Helicopter - Low Detail |
| 3DMark2000 | 1024x768x16 | n/s | 78.9  | Intel Pentium III-S 1400 (Tualatin-S (slower) | HWBOT 3DMark2000 submission 3375265 (Vogons_Te | Game 1 - Helicopter - Medium Detail |
| 3DMark2000 | 1024x768x16 | n/s | 30.2  | Intel Pentium III-S 1400 (Tualatin-S (slower) | HWBOT 3DMark2000 submission 3375265 (Vogons_Te | Game 1 - Helicopter - High Detail |
| 3DMark2000 | 1024x768x16 | n/s | 166.4  | Intel Pentium III-S 1400 (Tualatin-S (slower) | HWBOT 3DMark2000 submission 3375265 (Vogons_Te | Game 2 - Adventure - Low Detail |
| 3DMark2000 | 1024x768x16 | n/s | 81.5  | Intel Pentium III-S 1400 (Tualatin-S (slower) | HWBOT 3DMark2000 submission 3375265 (Vogons_Te | Game 2 - Adventure - Medium Detail |
| 3DMark2000 | 1024x768x16 | n/s | 44.6  | Intel Pentium III-S 1400 (Tualatin-S (slower) | HWBOT 3DMark2000 submission 3375265 (Vogons_Te | Game 2 - Adventure - High Detail |
| 3DMark2000 | 1024x768x16 | n/s | 12740 score | Intel Xeon X5698 @ 4.40 GHz (Westmer (much-faster) | HWBOT 3DMark2000 submission 5516619 (White), l | 3DMark2000 overall |
| 3DMark2000 | 1024x768x16 | n/s | 9810 score | Intel Xeon X5687 @ 3.60 GHz (Westmer (much-faster) | HWBOT 3DMark2000 submission 5863973 (lukas12p) | 3DMark2000 overall |
| 3DMark2001 SE | res n/s, depth n/s | 2 | 5 MTriangles/s | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000 (Stev | High Polygon Count (1 Light) |
| 3DMark2001 SE | res n/s, depth n/s | 2 | 2 MTriangles/s | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | High Polygon Count (8 Lights) |
| 3DMark2001 SE | res n/s, depth n/s | 2 | 22.3  | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | Vertex Shader |
| 3DMark2001 SE | res n/s, depth n/s | 2 | 1 MSprites/s | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | Point Sprites |
| 3DMark2001 SE | res n/s, depth n/s | multi:2,4 | 4.7 MTriangles/s | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | High Polygon Count (1 Light) |
| 3DMark2001 SE | res n/s, depth n/s | multi:2,4 | 1.9 MTriangles/s | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | High Polygon Count (8 Lights) |
| 3DMark2001 SE | res n/s, depth n/s | multi:2,4 | 18.8  | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | Vertex Shader |
| 3DMark2001 SE | res n/s, depth n/s | multi:2,4 | 1 MSprites/s | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | Point Sprites |
| 3DMark2001 SE | res n/s, depth n/s | multi:2,4,8 | 26.3  | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | Car Chase - Low Detail |
| 3DMark2001 SE | res n/s, depth n/s | multi:2,8 | 12.2  | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | Car Chase - High Detail |
| 3DMark2001 SE | res n/s, depth n/s | multi:2,8 | 29.2  | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | Dragothic - Low Detail |
| 3DMark2001 SE | res n/s, depth n/s | multi:2,8 | 11.8  | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | Dragothic - High Detail |
| 3DMark2001 SE | res n/s, depth n/s | multi:2,8 | 29.2  | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | Lobby - Low Detail |
| 3DMark2001 SE | res n/s, depth n/s | multi:2,8 | 15.6  | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | Lobby - High Detail |
| 3DMark2001 SE | res n/s, depth n/s | 8 | 137.3 MTexels/s | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | Fill Rate - Single-Texturing |
| 3DMark2001 SE | res n/s, depth n/s | 8 | 261.7 MTexels/s | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | Fill Rate - Multi-Texturing |
| 3DMark2001 SE | res n/s, depth n/s | 8 | 4.7 MTriangles/s | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | High Polygon Count (1 Light) |
| 3DMark2001 SE | res n/s, depth n/s | 8 | 1.9 MTriangles/s | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | High Polygon Count (8 Lights) |
| 3DMark2001 SE | res n/s, depth n/s | 8 | 18.9  | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | Vertex Shader |
| 3DMark2001 SE | res n/s, depth n/s | 8 | 1 MSprites/s | AMD Athlon XP 2800+ Barton @ 2142.4  (comparable) | x86-secret.com Retro-test: Voodoo 5 6000, Benc | Point Sprites |
| 3DMark2001 SE | n/sx32 | n/s | 1694 score | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | 3DMark2001 SE v330 overall, default settings - |
| 3DMark2001 SE | res n/s, depth n/s | n/s | 3572 score | AMD Athlon XP-M 2800+ (Barton) @ 199 (comparable) | HWBOT - cUsLs, 3DMark2001 SE submission 610471 | 3DMark score (overall) |
| 3DMark2001 SE | res n/s, depth n/s | n/s | 3572 score | Athlon XP-M 2800+ (Barton) @ 1991 MH (comparable) | HWBOT submission 610471 (cUsLs) | 3DMark2001 SE overall |
| 3DMark2001 SE | res n/s, depth n/s | n/s | 3572 score | AMD Athlon XP-M 2800+ (Barton) @ 199 (comparable) | HWBOT submission 610471 (cUsLs), listed in the | 3DMark2001 SE overall |
| 3DMark2001 SE | res n/s, depth n/s | n/s | 2647 score | Athlon XP 2200+ (comparable-slower) | Linus Tech Tips, 'This GPU cost $15,000 and th | 3DMark 2001 overall score |
| 3DMark2001 SE | n/sx32 | n/s | 4085 score | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | 3DMarks, default settings |
| 3DMark2001 SE | 1024x768x32 | n/s | 91.2  | Intel Xeon X5698 (Westmere-EP) @ 4.4 (much-faster) | HWBOT - White, 3DMark2001 SE submission 551661 | Game 1 - Car Chase - Low Detail |
| 3DMark2001 SE | 1024x768x32 | n/s | 37.1  | Intel Xeon X5698 (Westmere-EP) @ 4.4 (much-faster) | HWBOT - White, 3DMark2001 SE submission 551661 | Game 1 - Car Chase - High Detail |
| 3DMark2001 SE | 1024x768x32 | n/s | 120.4  | Intel Xeon X5698 (Westmere-EP) @ 4.4 (much-faster) | HWBOT - White, 3DMark2001 SE submission 551661 | Game 2 - Dragothic - Low Detail |
| 3DMark2001 SE | 1024x768x32 | n/s | 37.2  | Intel Xeon X5698 (Westmere-EP) @ 4.4 (much-faster) | HWBOT - White, 3DMark2001 SE submission 551661 | Game 2 - Dragothic - High Detail |
| 3DMark2001 SE | 1024x768x32 | n/s | 145.5  | Intel Xeon X5698 (Westmere-EP) @ 4.4 (much-faster) | HWBOT - White, 3DMark2001 SE submission 551661 | Game 3 - Lobby - Low Detail |
| 3DMark2001 SE | 1024x768x32 | n/s | 70.7  | Intel Xeon X5698 (Westmere-EP) @ 4.4 (much-faster) | HWBOT - White, 3DMark2001 SE submission 551661 | Game 3 - Lobby - High Detail |
| 3DMark2001 SE | 1024x768x32 | n/s | 5453 score | Intel Xeon X5687 (Westmere-EP) @ 3.6 (much-faster) | HWBOT - lukas12p, 3DMark2001 SE submission 558 | 3DMark score (overall) |
| 3DMark2001 SE | 1024x768x32 | 0 | 2380 score | Intel Pentium III-S 1400 MHz (Tualat (slower) | HWBOT - Vogons_Team_Acount, 3DMark2001 SE subm | 3DMark score (overall) |
| 3DMark2001 SE | 1024x768x32 | n/s | 81.7  | Xeon X5687 @ 3.6 GHz (3599 MHz per 3 (much-faster) | HWBOT submission 5583359 (lukas12p) | Game 1 Car Chase - Low Detail |
| 3DMark2001 SE | 1024x768x32 | n/s | 34.1  | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT submission 5583359 (lukas12p) | Game 1 Car Chase - High Detail |
| 3DMark2001 SE | 1024x768x32 | n/s | 99.7  | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT submission 5583359 (lukas12p) | Game 2 Dragothic - Low Detail |
| 3DMark2001 SE | 1024x768x32 | n/s | 34  | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT submission 5583359 (lukas12p) | Game 2 Dragothic - High Detail |
| 3DMark2001 SE | 1024x768x32 | n/s | 115.5  | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT submission 5583359 (lukas12p) | Game 3 Lobby - Low Detail |
| 3DMark2001 SE | 1024x768x32 | n/s | 56.2  | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT submission 5583359 (lukas12p) | Game 3 Lobby - High Detail |
| 3DMark2001 SE | 1024x768x32 | n/s | 606 MTexels/s | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT submission 5583359 (lukas12p) | Fill Rate (Single Texturing) |
| 3DMark2001 SE | 1024x768x32 | n/s | 922 MTexels/s | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT submission 5583359 (lukas12p) | Fill Rate (Multi-Texturing) |
| 3DMark2001 SE | 1024x768x32 | n/s | 7.5 MTriangles/s | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT submission 5583359 (lukas12p) | High Polygon Count (1 Lights) |
| 3DMark2001 SE | 1024x768x32 | n/s | 4.6 MTriangles/s | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT submission 5583359 (lukas12p) | High Polygon Count (8 Lights) |
| 3DMark2001 SE | 1024x768x32 | n/s | 6472 score | Xeon X5698 @ 4.4 GHz (much-faster) | HWBOT submission 5516614 (White) | 3DMark2001 SE overall |
| 3DMark2001 SE | 1024x768x32 | 0 | 2380 score | Pentium III-S 1400 MHz (Tualatin) (slower) | HWBOT submission 3375268 (Vogons_Team_Acount) | 3DMark2001 SE overall |
| 3DMark2001 SE | 1024x768x32 | n/s | 6472 score | Intel Xeon X5698 @ 4400.11 MHz (x33. (much-faster) | HWBOT submission 5516614 (White), listed on su | 3DMark2001 SE overall score (Game 1-3 Low+High |
| 3DMark2001 SE | 1024x768x32 | n/s | 5453 score | Intel Xeon X5687 @ 3600 MHz (x27.0); (much-faster) | HWBOT submission 5583359 (lukas12p), listed on | 3DMark2001 SE overall score (Game 1-3 Low+High |
| 3DMark2001 SE | 1024x768x32 | n/s | 2380 score | Intel Pentium III-S 1400 MHz (Tualat (slower) | HWBOT submission 3375268 (Vogons_Team_Acount), | 3DMark2001 SE overall score (Game 1-3 Low+High |
| 3DMark2001 SE | 1024x768x32 | 0 | 34  | Intel Pentium III-S 1400 MHz (Tualat (slower) | HWBOT submission 3375268 (Vogons_Team_Acount,  | Game 1 - Car Chase - Low Detail |
| 3DMark2001 SE | 1024x768x32 | 0 | 11.5  | Intel Pentium III-S 1400 MHz (Tualat (slower) | HWBOT submission 3375268, verification screens | Game 1 - Car Chase - High Detail |
| 3DMark2001 SE | 1024x768x32 | 0 | 34.1  | Intel Pentium III-S 1400 MHz (Tualat (slower) | HWBOT submission 3375268, verification screens | Game 2 - Dragothic - Low Detail |
| 3DMark2001 SE | 1024x768x32 | 0 | 11.5  | Intel Pentium III-S 1400 MHz (Tualat (slower) | HWBOT submission 3375268, verification screens | Game 2 - Dragothic - High Detail |
| 3DMark2001 SE | 1024x768x32 | 0 | 64.8  | Intel Pentium III-S 1400 MHz (Tualat (slower) | HWBOT submission 3375268, verification screens | Game 3 - Lobby - Low Detail |
| 3DMark2001 SE | 1024x768x32 | 0 | 29.6  | Intel Pentium III-S 1400 MHz (Tualat (slower) | HWBOT submission 3375268, verification screens | Game 3 - Lobby - High Detail |
| 3DMark2001 SE | 1024x768x32 | 0 | 2376 score | Intel Pentium III-S 1400 MHz (Tualat (slower) | HWBOT submission 3375268, verification screens | 3DMark2001 SE overall, earlier run shown in th |
| 3DMark2001 SE | 1024x768x32 | n/s | 5453 score | Intel Xeon X5687 @ 3.60 GHz (Westmer (much-faster) | HWBOT submission 5583359 (lukas12p), listed in | 3DMark2001 SE overall |
| 3DMark2001 SE | 1024x768x32 | 0 | 95  | Intel Core i7-2600K @ 5.0 GHz (CPU-Z (much-faster) | HWBOT community forum topic 37231 (trevormacro | Game 1 - Car Chase - Low Detail (sub-test of t |
| 3DMark2001 SE | 1024x768x32 | 0 | 44.5  | Intel Core i7-2600K @ 5.0 GHz (CPU-Z (much-faster) | HWBOT community forum topic 37231 (trevormacro | Game 1 - Car Chase - High Detail (sub-test of  |
| 3DMark2001 SE | 1024x768x32 | 0 | 105.5  | Intel Core i7-2600K @ 5.0 GHz (CPU-Z (much-faster) | HWBOT community forum topic 37231 (trevormacro | Game 2 - Dragothic - Low Detail (sub-test of t |
| 3DMark2001 SE | 1024x768x32 | 0 | 35  | Intel Core i7-2600K @ 5.0 GHz (CPU-Z (much-faster) | HWBOT community forum topic 37231 (trevormacro | Game 2 - Dragothic - High Detail (sub-test of  |
| 3DMark2001 SE | 1024x768x32 | 0 | 148.9  | Intel Core i7-2600K @ 5.0 GHz (CPU-Z (much-faster) | HWBOT community forum topic 37231 (trevormacro | Game 3 - Lobby - Low Detail (sub-test of the 6 |
| 3DMark2001 SE | 1024x768x32 | 0 | 69.7  | Intel Core i7-2600K @ 5.0 GHz (CPU-Z (much-faster) | HWBOT community forum topic 37231 (trevormacro | Game 3 - Lobby - High Detail (sub-test of the  |
| 3DMark2001 SE | 1024x768x32 | 0 | 6465 score | Intel Core i7-2600K @ 5.0 GHz (CPU-Z (much-faster) | HWBOT community forum topic 37231 (trevormacro | overall - Project 'Result' field (a separate s |
| 3DMark2001 SE | 1024x768x32 | 0 | 5190 score | not stated (unknown) | HWBOT community forum topic 37231 (trevormacro | overall |
| 3DMark2001 SE | 1024x768x32 | 0 | 68.5  | not stated (unknown) | HWBOT community forum topic 37231 (trevormacro | Game 1 - Car Chase - Low Detail (sub-test of t |
| 3DMark2001 SE | 1024x768x32 | 0 | 31.4  | not stated (unknown) | HWBOT community forum topic 37231 (trevormacro | Game 1 - Car Chase - High Detail (sub-test of  |
| 3DMark2001 SE | 1024x768x32 | 0 | 74.8  | not stated (unknown) | HWBOT community forum topic 37231 (trevormacro | Game 2 - Dragothic - Low Detail (sub-test of t |
| 3DMark2001 SE | 1024x768x32 | 0 | 24.3  | not stated (unknown) | HWBOT community forum topic 37231 (trevormacro | Game 2 - Dragothic - High Detail (sub-test of  |
| 3DMark2001 SE | 1024x768x32 | 0 | 138.5  | not stated (unknown) | HWBOT community forum topic 37231 (trevormacro | Game 3 - Lobby - Low Detail (sub-test of the 5 |
| 3DMark2001 SE | 1024x768x32 | 0 | 63  | not stated (unknown) | HWBOT community forum topic 37231 (trevormacro | Game 3 - Lobby - High Detail (sub-test of the  |
| 3DMark99 MAX | n/sx16 | n/s | 6621 score | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | 3DMark99 MAX overall, default settings - SINGL |
| 3DMark99 MAX | n/sx16 | n/s | 16887 score | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | 3DMarks, default settings |
| 3DMark99 MAX | 800x600x16 | n/s | 206.6  | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT 3DMark 99 Max submission 5863976 (lukas1 | Game 1 - Race |
| 3DMark99 MAX | 800x600x16 | n/s | 260.4  | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT 3DMark 99 Max submission 5863976 (lukas1 | Game 2 - First Person |
| 3DMark99 MAX | 800x600x16 | n/s | 8506 score | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT 3DMark 99 Max submission 5863976 (lukas1 | Rasterizer Score (3DRasterMarks) |
| 3DMark99 MAX | 800x600x16 | n/s | 105416 score | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT 3DMark 99 Max submission 5863976 (lukas1 | Synthetic CPU 3D Speed (CPU 3DMarks) |
| 3DMark99 MAX | 800x600x16 | n/s | 633 MTexels/s | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT 3DMark 99 Max submission 5863976 (lukas1 | Fill Rate |
| 3DMark99 MAX | 800x600x16 | n/s | 923.8 MTexels/s | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT 3DMark 99 Max submission 5863976 (lukas1 | Fill Rate With Multi-Texturing |
| 3DMark99 MAX | 800x600x16 | n/s | 996  | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT 3DMark 99 Max submission 5863976 (lukas1 | 2MB Texture Rendering Speed |
| 3DMark99 MAX | 800x600x16 | n/s | 935.6  | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT 3DMark 99 Max submission 5863976 (lukas1 | 4MB Texture Rendering Speed |
| 3DMark99 MAX | 800x600x16 | n/s | 749.7  | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT 3DMark 99 Max submission 5863976 (lukas1 | 8MB Texture Rendering Speed |
| 3DMark99 MAX | 800x600x16 | n/s | 652.2  | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT 3DMark 99 Max submission 5863976 (lukas1 | 16MB Texture Rendering Speed |
| 3DMark99 MAX | 800x600x16 | n/s | 6.5  | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT 3DMark 99 Max submission 5863976 (lukas1 | 32MB Texture Rendering Speed |
| 3DMark99 MAX | 800x600x16 | n/s | 429.5  | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT 3DMark 99 Max submission 5863976 (lukas1 | Bump Mapping Emboss, 3-pass |
| 3DMark99 MAX | 800x600x16 | n/s | 516  | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT 3DMark 99 Max submission 5863976 (lukas1 | Bump Mapping Emboss, 2-pass |
| 3DMark99 MAX | 800x600x16 | n/s | 780.8  | Xeon X5687 @ 3.6 GHz (much-faster) | HWBOT 3DMark 99 Max submission 5863976 (lukas1 | Bump Mapping Emboss, 1-pass |
| 3DMark99 MAX | 800x600x16 | n/s | 22142 score | Xeon X5698 @ 4.4 GHz (CPU-Z 4399.90  (much-faster) | HWBOT 3DMark 99 Max submission 5516630 (White) | 3DMark 99 Max overall |
| 3DMark99 MAX | 800x600x16 | n/s | 128067 score | Intel Xeon X5698 @ 4.4 GHz (CPU-Z 43 (much-faster) | HWBot - White, 3DMark 99 Max submission 551663 | 3DMark 99 Max Synthetic CPU 3D Speed (CPU 3DMa |
| 3DMark99 MAX | 800x600x16 | n/s | 23039 score | Intel Xeon X5687 @ 3.6 GHz (CPU-Z 36 (much-faster) | HWBot - lukas12p, 3DMark 99 Max submission 586 | 3DMark 99 Max overall |
| 3DMark99 MAX | 800x600x16 | n/s | 206.6  | Intel Xeon X5687 @ 3.6 GHz (much-faster) | HWBot - lukas12p submission 5863976 (linked fr | Game 1 - Race |
| 3DMark99 MAX | 800x600x16 | n/s | 260.4  | Intel Xeon X5687 @ 3.6 GHz (much-faster) | HWBot - lukas12p submission 5863976 (linked fr | Game 2 - First Person |
| 3DMark99 MAX | 800x600x16 | n/s | 105416 score | Intel Xeon X5687 @ 3.6 GHz (much-faster) | HWBot - lukas12p submission 5863976 (linked fr | Synthetic CPU 3D Speed (CPU 3DMarks) |
| 3DMark99 MAX | 800x600x16 | n/s | 8506 score | Intel Xeon X5687 @ 3.6 GHz (much-faster) | HWBot - lukas12p submission 5863976 (linked fr | Rasterizer Score (3DRasterMarks) |
| 3DMark99 MAX | 800x600x16 | n/s | 633 MTexels/s | Intel Xeon X5687 @ 3.6 GHz (much-faster) | HWBot - lukas12p submission 5863976 (linked fr | Fill Rate (single texturing) |
| 3DMark99 MAX | 800x600x16 | n/s | 923.8 MTexels/s | Intel Xeon X5687 @ 3.6 GHz (much-faster) | HWBot - lukas12p submission 5863976 (linked fr | Fill Rate With Multi-Texturing |
| 3DMark99 MAX | 800x600x16 | n/s | 996  | Intel Xeon X5687 @ 3.6 GHz (much-faster) | HWBot - lukas12p submission 5863976 (linked fr | 2MB Texture Rendering Speed |
| 3DMark99 MAX | 800x600x16 | n/s | 935.6  | Intel Xeon X5687 @ 3.6 GHz (much-faster) | HWBot - lukas12p submission 5863976 (linked fr | 4MB Texture Rendering Speed |
| 3DMark99 MAX | 800x600x16 | n/s | 749.7  | Intel Xeon X5687 @ 3.6 GHz (much-faster) | HWBot - lukas12p submission 5863976 (linked fr | 8MB Texture Rendering Speed |
| 3DMark99 MAX | 800x600x16 | n/s | 652.2  | Intel Xeon X5687 @ 3.6 GHz (much-faster) | HWBot - lukas12p submission 5863976 (linked fr | 16MB Texture Rendering Speed |
| 3DMark99 MAX | 800x600x16 | n/s | 6.5  | Intel Xeon X5687 @ 3.6 GHz (much-faster) | HWBot - lukas12p submission 5863976 (linked fr | 32MB Texture Rendering Speed |
| 3DMark99 MAX | 800x600x16 | n/s | 429.5  | Intel Xeon X5687 @ 3.6 GHz (much-faster) | HWBot - lukas12p submission 5863976 (linked fr | Bump Mapping Emboss, 3-pass |
| 3DMark99 MAX | 800x600x16 | n/s | 516  | Intel Xeon X5687 @ 3.6 GHz (much-faster) | HWBot - lukas12p submission 5863976 (linked fr | Bump Mapping Emboss, 2-pass |
| 3DMark99 MAX | 800x600x16 | n/s | 780.8  | Intel Xeon X5687 @ 3.6 GHz (much-faster) | HWBot - lukas12p submission 5863976 (linked fr | Bump Mapping Emboss, 1-pass |
| 3DMark99 MAX | 1024x768x16 | n/s | 7941 score | Pentium III 800 MHz (much-slower) | GamersNexus - Back from the Dead: 3dfx's Unrel | Rasterizer Score (3DRasterMarks) |
| 3DMark99 MAX | 1280x1024x16 | n/s | 8610.5 score | AMD Athlon XP 2600+ Thoroughbred (2. (comparable) | GamersNexus - Back from the Dead: 3dfx's Unrel | overall 3DMarks |
| 3DMark99 MAX | 1280x1024x16 | n/s | 8037.5 score | AMD Athlon XP 2600+ Thoroughbred (2. (comparable) | GamersNexus - Back from the Dead: 3dfx's Unrel | Rasterizer Score (3DRasterMarks) |
| 3DMark99 MAX | 1280x1024x16 | n/s | 8066.5 score | AMD Athlon XP 2600+ Thoroughbred (2. (comparable) | GamersNexus - Back from the Dead: 3dfx's Unrel | Rasterizer Score (3DRasterMarks) |
| 3DMark99 MAX | 1280x1024x16 | n/s | 8050.5 score | AMD Athlon XP 2600+ Thoroughbred (2. (comparable) | GamersNexus - Back from the Dead: 3dfx's Unrel | Rasterizer Score (3DRasterMarks) |
| 3DMark99 MAX | 1280x1024x16 | n/s | 8026 score | AMD Athlon XP 2600+ Thoroughbred (2. (comparable) | GamersNexus - Back from the Dead: 3dfx's Unrel | Rasterizer Score (3DRasterMarks) |
| 3DMark99 MAX | 1280x1024x16 | n/s | 7982.5 score | AMD Athlon XP 2600+ Thoroughbred (2. (comparable) | GamersNexus - Back from the Dead: 3dfx's Unrel | Rasterizer Score (3DRasterMarks) |
| 3DMark99 MAX | 1280x1024x16 | n/s | 2502 score | AMD Athlon XP 2600+ Thoroughbred (2. (comparable) | GamersNexus - Back from the Dead: 3dfx's Unrel | Rasterizer Score (3DRasterMarks), SINGLE-CHIP  |
| Descent 3 | 800x600x16 | 0 | 124  | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | Descent 3 (Avg; test not named) - SINGLE-CHIP  |
| Descent 3 | 800x600x16 | 0 | 296  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Descent 3 | 800x600x16 | 2 | 61  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Descent 3 | 800x600x16 | 4 | 128  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Descent 3 | 800x600x16 | 8 | 63  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Descent 3 | 1024x768x16 | 0 | 82  | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | Descent 3 (Avg; test not named) - SINGLE-CHIP  |
| Descent 3 | 1024x768x16 | 0 | 264  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Descent 3 | 1024x768x16 | 2 | 38  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Descent 3 | 1024x768x16 | 4 | 82  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Descent 3 | 1024x768x16 | 8 | 39  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Descent 3 | 1600x1200x16 | 0 | 35  | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | Descent 3 (Avg; test not named) - SINGLE-CHIP  |
| Descent 3 | 1600x1200x16 | 0 | 127  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Descent 3 | 1600x1200x16 | 2 | 16  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Descent 3 | 1600x1200x16 | 4 | 35  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Descent 3 | 1600x1200x16 | 8 | 15  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Expendable | 800x600x32 | 0 | 45  | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | Expendable (Avg) - SINGLE-CHIP MODE |
| Expendable | 800x600x32 | 0 | 148  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Expendable | 800x600x32 | 2 | 89  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Expendable | 800x600x32 | 4 | 49  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Expendable | 800x600x32 | 8 | 26.1  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Expendable | 1024x768x32 | 0 | 32  | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | Expendable (Avg) - SINGLE-CHIP MODE |
| Expendable | 1024x768x32 | 0 | 117  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Expendable | 1024x768x32 | 2 | 64  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Expendable | 1024x768x32 | 4 | 32  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Expendable | 1600x1200x32 | 0 | 17  | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | Expendable (Avg) - SINGLE-CHIP MODE |
| Expendable | 1600x1200x32 | 0 | 63  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Expendable | 1600x1200x32 | 2 | 33  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Expendable | 1600x1200x32 | 4 | 16  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Expendable | 1600x1200x32 | 8 | 16.1  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | benchmark run (name not given) |
| Final Reality | n/sx16 | n/s | 31.05 score | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | Final Reality v1.01 overall, default settings  |
| Final Reality | res n/s, depth n/s | n/s | 4.57 score | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | Final Reality v1.01 Bus transfer rate subtest  |
| Final Reality | n/sx16 | n/s | 30.03 score | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | default settings |
| Max Payne | 1024x768x32 | 4 | 21  | AMD Athlon XP Barton 3000+ (faster) | The Dodge Garage - Benchmark brawl: V5-6000 vs | 3DCenter Max Payne benchmark mod |
| Medal of Honor: Allied Assault | 1024x768, depth n/s | multi:4,8 | 34  | AMD Athlon XP 2600+ Thoroughbred (16 (comparable) | 3dfxzone.it - The First Review of 3dfx Voodoo5 | Fraps 1.9a on-screen counter, screenshot 2 (in |
| Need for Speed: Porsche Unleashed | 1024x768x16 | n/s | 36.1  | Athlon XP (Barton) 2600+ @ 2.6 GHz ( (faster) | PurePC.pl Historia 3Dfx VooDoo p.14 'Test VooD | Schwarzwald track |
| Need for Speed: Porsche Unleashed | 1024x768x16 | n/s | 25  | Athlon XP (Barton) 2600+ @ 1.0 GHz ( (slower) | PurePC.pl Historia 3Dfx VooDoo p.14 'Test VooD | Schwarzwald track |
| Quake II | 640x480x? | 0 | 200  | Celeron Coppermine 1000 MHz (10 x 10 (much-slower) | The Dodge Garage - 21 card benchmark shootout | not stated |
| Quake II | 800x600x16 | 0 | 115  | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | Quake II v3.20 demo1.dm2 - SINGLE-CHIP MODE |
| Quake II | 800x600x16 | 0 | 200  | Celeron Coppermine 1000 MHz (10 x 10 (much-slower) | The Dodge Garage - 21 card benchmark shootout | not stated |
| Quake II | 800x600x16 | 0 | 268  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1.dm2 |
| Quake II | 800x600x16 | 2 | 129  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1.dm2 |
| Quake II | 800x600x16 | 4 | 118  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1.dm2 |
| Quake II | 800x600x16 | 8 | 60  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1.dm2 |
| Quake II | 1024x768x16 | 0 | 78  | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | Quake II v3.20 demo1.dm2 - SINGLE-CHIP MODE |
| Quake II | 1024x768x16 | 0 | 233  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1.dm2 |
| Quake II | 1024x768x16 | 2 | 85  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1.dm2 |
| Quake II | 1024x768x16 | 4 | 78  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1.dm2 |
| Quake II | 1024x768x16 | 8 | 38  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1.dm2 |
| Quake II | 1600x1200x16 | 0 | 35  | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | Quake II v3.20 demo1.dm2 - SINGLE-CHIP MODE |
| Quake II | 1600x1200x16 | 0 | 114  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1.dm2 |
| Quake II | 1600x1200x16 | 2 | 37  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1.dm2 |
| Quake II | 1600x1200x16 | 4 | 35  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1.dm2 |
| Quake II | 1600x1200x16 | 8 | 16  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1.dm2 |
| Quake III Arena | 640x480x32 | 4 | 78.9  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (M. & T | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 640x480x16 | 8 | 51.6  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 640x480x16 | 0 | 82  | Celeron Coppermine 1000 MHz (10 x 10 (much-slower) | The Dodge Garage - 21 card benchmark shootout | not stated |
| Quake III Arena | 800x600x32 | 0 | 49  | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | Q3A v1.11 demo1 - SINGLE-CHIP MODE |
| Quake III Arena | 800x600x32 | n/s | 233.8  | Intel Core i7-2600K @ 3.4 GHz (much-faster) | HWBOT community forum topic 37231 page 2 (trev | demo001 timedemo - video caption 'In Direct3D  |
| Quake III Arena | 800x600x32 | 4 | 56.6  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 800x600x16 | 0 | 80  | Celeron Coppermine 1000 MHz (10 x 10 (much-slower) | The Dodge Garage - 21 card benchmark shootout | not stated |
| Quake III Arena | 800x600x32 | 0 | 151  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1 |
| Quake III Arena | 800x600x32 | 2 | 80  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1 |
| Quake III Arena | 800x600x32 | 4 | 44  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1 |
| Quake III Arena | 800x600x32 | 8 | 22  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1 |
| Quake III Arena | 1024x768, depth n/s | n/s | 76  | not stated (unknown) | Voodoo 5 6000 Resource Group page (3dfx-intera | unspecified QIII benchmark from a magazine art |
| Quake III Arena | 1024x768x32 | 0 | 31  | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | Q3A v1.11 demo1 - SINGLE-CHIP MODE |
| Quake III Arena | 1024x768x32 | n/s | 158.1  | Intel Core i7-2600K @ 3.4 GHz (much-faster) | HWBOT community forum topic 37231 page 2 (trev | demo001 timedemo ('timedemo 1' + 'demo demo001 |
| Quake III Arena | 1024x768x32 | n/s | 164.5  | Intel Core i7-2600K @ 3.4 GHz (much-faster) | HWBOT community forum topic 37231 page 2 (trev | demo001 timedemo - video caption 'In Direct3D  |
| Quake III Arena | 1024x768x32 | n/s | 184.6  | Intel Xeon E5-1620 @ 3.6 GHz (much-faster) | HWBOT community forum topic 37231 page 2 (trev | demo001 timedemo |
| Quake III Arena | 1024x768x32 | 8 | 176.8  | not stated (unknown) | HWBOT community forum topic 37231 page 2 (trev | demo001 timedemo |
| Quake III Arena | 1024x768x32 | 2 | 69.9  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 1024x768x32 | 4 | 35.7  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 1024x768x16 | 0 | 88.4  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 1024x768x16 | 2 | 79.9  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 1024x768x16 | 4 | 42.5  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 1024x768x32 | 4 | 43  | AMD Athlon XP Barton 3000+ (faster) | The Dodge Garage - Benchmark brawl: V5-6000 vs | timedemo 1, the only demo supplied |
| Quake III Arena | 1024x768x32 | 0 | 109  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1 |
| Quake III Arena | 1024x768x32 | 2 | 55  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1 |
| Quake III Arena | 1024x768x32 | 4 | 28  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1 |
| Quake III Arena | 1024x768x32 | 8 | 12  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1 |
| Quake III Arena | 1280x1024x32 | 0 | 78.8  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 1280x1024x32 | 2 | 44.4  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 1280x1024x16 | 0 | 84.1  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 1280x1024x16 | 2 | 52.2  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 1280x1024x16 | 4 | 24.6  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 1600x1200x32 | 0 | 8  | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | Q3A v1.11 demo1 - SINGLE-CHIP MODE |
| Quake III Arena | 1600x1200x32 | 0 | 58.7  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 1600x1200x32 | 2 | 29.8  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 1600x1200x16 | 0 | 66.8  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 1600x1200x16 | 2 | 34.7  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 1600x1200x16 | 4 | 15.3  | 2x Intel Pentium III 800 (Windows 98 (much-slower) | Voodoo Extreme - Voodoo 5 6000 Preview (12/06/ | Q3A v1.17 benchmark (timedemo not named) - Voo |
| Quake III Arena | 1600x1200x32 | 0 | 47  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1 |
| Quake III Arena | 1600x1200x32 | 2 | 23  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1 |
| Quake III Arena | 1600x1200x32 | 4 | 7  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | demo1 |
| Serious Sam TSE | 1024x768x16 | n/s | 33.9  | Mobile Athlon XP 2600+ (Barton) @ 1. (slower) | 3DCenter - 3dfx Voodoo5 6000 Review (Mr. Lolma | SS:SE v1.07 'Tal des Jaguars' (Valley of the J |
| Serious Sam TSE | 1024x768x32 | n/s | 20.6  | Mobile Athlon XP 2600+ (Barton) @ 1. (slower) | 3DCenter - 3dfx Voodoo5 6000 Review (Mr. Lolma | SS:SE v1.07 'Tal des Jaguars' (Valley of the J |
| Serious Sam TSE | 1024x768x32 | multi:2,4 | 38  | AMD Athlon XP Barton 3000+ (faster) | The Dodge Garage - Benchmark brawl: V5-6000 vs | first demo, /dem_bprofile=1 |
| Serious Sam TSE | 1024x768x32 | 0 | 72.2  | Athlon XP (Barton) 2600+ @ 2.6 GHz ( (faster) | PurePC.pl Historia 3Dfx VooDoo p.14 'Test VooD | Tal des Jaguars (Valley of the Jaguar) |
| Serious Sam TSE | 1024x768x32 | 0 | 49.1  | Athlon XP (Barton) 2600+ @ 1.0 GHz ( (slower) | PurePC.pl Historia 3Dfx VooDoo p.14 'Test VooD | Tal des Jaguars (Valley of the Jaguar) |
| Unreal Tournament (UT99) | 800x600x16 | 0 | 62  | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | UT v432, CTF-Face with 16 bots (Avg) - SINGLE- |
| Unreal Tournament (UT99) | 800x600x16 | 0 | 118  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | CTF-Face botmatch, 16 bots |
| Unreal Tournament (UT99) | 800x600x16 | 2 | 72  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | CTF-Face botmatch, 16 bots |
| Unreal Tournament (UT99) | 800x600x16 | 4 | 60  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | CTF-Face botmatch, 16 bots |
| Unreal Tournament (UT99) | 800x600x16 | 8 | 33  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | CTF-Face botmatch, 16 bots |
| Unreal Tournament (UT99) | 1024x768x16 | n/s | 50  | Mobile Athlon XP 2600+ (Barton) at 1 (slower) | 3DCenter - 3dfx Voodoo5 6000 Review (Mr. Lolma | UT 4.36 benchmark run (demo not named on the p |
| Unreal Tournament (UT99) | 1024x768x32 | n/s | 36  | Mobile Athlon XP 2600+ (Barton) at 1 (slower) | 3DCenter - 3dfx Voodoo5 6000 Review (Mr. Lolma | UT 4.36 benchmark run (demo not named on the p |
| Unreal Tournament (UT99) | 1024x768x16 | 0 | 45  | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | UT v432, CTF-Face with 16 bots (Avg) - SINGLE- |
| Unreal Tournament (UT99) | 1024x768x16 | 0 | 96  | Mobile Athlon XP 2600+ @1.0GHz (slower) | ComputerBase (charts from the 3DCenter Voodoo5 | not stated (UT v4.36, demo not named) |
| Unreal Tournament (UT99) | 1024x768x16 | n/s | 50  | Mobile Athlon XP 2600+ @1.0GHz (slower) | ComputerBase (charts from the 3DCenter Voodoo5 | not stated (UT v4.36, demo not named) |
| Unreal Tournament (UT99) | 1024x768x32 | 0 | 95  | Mobile Athlon XP 2600+ @1.0GHz (slower) | ComputerBase (charts from the 3DCenter Voodoo5 | not stated (UT v4.36, demo not named) |
| Unreal Tournament (UT99) | 1024x768x32 | n/s | 36  | Mobile Athlon XP 2600+ @1.0GHz (slower) | ComputerBase (charts from the 3DCenter Voodoo5 | not stated (UT v4.36, demo not named) |
| Unreal Tournament (UT99) | 1024x768x16 | 4 | 48  | AMD Athlon XP Barton 3000+ (faster) | The Dodge Garage - Benchmark brawl: V5-6000 vs | UTbench.dem (3DCenter), demoplay UTbench with  |
| Unreal Tournament (UT99) | 1024x768x16 | 0 | 114  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | CTF-Face botmatch, 16 bots |
| Unreal Tournament (UT99) | 1024x768x16 | 2 | 49  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | CTF-Face botmatch, 16 bots |
| Unreal Tournament (UT99) | 1024x768x16 | 4 | 44  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | CTF-Face botmatch, 16 bots |
| Unreal Tournament (UT99) | 1024x768x16 | 8 | 24  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | CTF-Face botmatch, 16 bots |
| Unreal Tournament (UT99) | 1024x768x32 | 0 | 133  | Athlon XP (Barton) 2600+ @ 2.6 GHz ( (faster) | PurePC.pl Historia 3Dfx VooDoo p.14 'Test VooD | timedemo (no demo name on chart) |
| Unreal Tournament (UT99) | 1024x768x32 | 0 | 95  | Athlon XP (Barton) 2600+ @ 1.0 GHz ( (slower) | PurePC.pl Historia 3Dfx VooDoo p.14 'Test VooD | timedemo (no demo name on chart) |
| Unreal Tournament (UT99) | 1024x768x32 | n/s | 36  | Athlon XP (Barton) 2600+ @ 2.6 GHz ( (faster) | PurePC.pl Historia 3Dfx VooDoo p.14 'Test VooD | timedemo (no demo name on chart) |
| Unreal Tournament (UT99) | 1024x768x32 | n/s | 36  | Athlon XP (Barton) 2600+ @ 1.0 GHz ( (slower) | PurePC.pl Historia 3Dfx VooDoo p.14 'Test VooD | timedemo (no demo name on chart) |
| Unreal Tournament (UT99) | 1024x768x32 | n/s | 36  | Mobile Athlon XP Barton 2600+ @2.6 G (faster) | ComputerBase Legendaere GPUs v2.0 (2019-12-22) | 3DCenter UT run (v436) |
| Unreal Tournament (UT99) | 1024x768x32 | n/s | 36  | Mobile Athlon XP Barton 2600+ @1.0 G (slower) | ComputerBase Legendaere GPUs v2.0 (2019-12-22) | 3DCenter UT run (v436) |
| Unreal Tournament (UT99) | 1024x768x16 | 0 | 152  | Mobile Athlon XP Barton 2600+ @2.6 G (faster) | ComputerBase Legendaere GPUs v2.0 (2019-12-22) | 3DCenter UT run (v436) |
| Unreal Tournament (UT99) | 1024x768x16 | 0 | 96  | Mobile Athlon XP Barton 2600+ @1.0 G (slower) | ComputerBase Legendaere GPUs v2.0 (2019-12-22) | 3DCenter UT run (v436) |
| Unreal Tournament (UT99) | 1024x768x16 | n/s | 50  | Mobile Athlon XP Barton 2600+ @2.6 G (faster) | ComputerBase Legendaere GPUs v2.0 (2019-12-22) | 3DCenter UT run (v436) |
| Unreal Tournament (UT99) | 1024x768x16 | n/s | 50  | Mobile Athlon XP Barton 2600+ @1.0 G (slower) | ComputerBase Legendaere GPUs v2.0 (2019-12-22) | 3DCenter UT run (v436) |
| Unreal Tournament (UT99) | 1024x768x32 | 0 | 133  | Mobile Athlon XP Barton 2600+ @2.6 G (faster) | ComputerBase Legendaere GPUs v2.0 (2019-12-22) | 3DCenter UT run (v436) |
| Unreal Tournament (UT99) | 1024x768x32 | 0 | 95  | Mobile Athlon XP Barton 2600+ @1.0 G (slower) | ComputerBase Legendaere GPUs v2.0 (2019-12-22) | 3DCenter UT run (v436) |
| Unreal Tournament (UT99) | 1024x768x16 | 4 | 50  | Mobile Athlon XP Barton 2600+ @1.0 G (slower) | 3DCenter.org - 3dfx Voodoo5 6000 Review (Mr. L | 3DCenter UT run (v436) |
| Unreal Tournament (UT99) | 1600x1200x16 | 0 | 85  | Mobile Athlon XP 2600+ (Barton) @ 2. (faster) | 3DCenter.org - 3dfx Voodoo5 6000 Review (Mr. L | UT 4.36 benchmark run (demo not named) |
| Unreal Tournament (UT99) | 1600x1200x16 | 0 | 74  | Mobile Athlon XP 2600+ (Barton) @ 1. (slower) | 3DCenter.org - 3dfx Voodoo5 6000 Review (Mr. L | UT 4.36 benchmark run (demo not named) |
| Unreal Tournament (UT99) | 1600x1200x16 | 0 | 21  | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | UT v432, CTF-Face with 16 bots (Avg) - SINGLE- |
| Unreal Tournament (UT99) | 1600x1200x16 | 0 | 74  | Mobile Athlon XP 2600+ @1.0GHz (slower) | ComputerBase (charts from the 3DCenter Voodoo5 | not stated (UT v4.36, demo not named) |
| Unreal Tournament (UT99) | 1600x1200x32 | 0 | 64  | Mobile Athlon XP 2600+ @1.0GHz (slower) | ComputerBase (charts from the 3DCenter Voodoo5 | not stated (UT v4.36, demo not named) |
| Unreal Tournament (UT99) | 1600x1200x16 | 0 | 75  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | CTF-Face botmatch, 16 bots |
| Unreal Tournament (UT99) | 1600x1200x16 | 2 | 23  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | CTF-Face botmatch, 16 bots |
| Unreal Tournament (UT99) | 1600x1200x16 | 4 | 21  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | CTF-Face botmatch, 16 bots |
| Unreal Tournament (UT99) | 1600x1200x16 | 8 | 10  | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | CTF-Face botmatch, 16 bots |
| Unreal Tournament (UT99) | 1600x1200x32 | 0 | 67  | Mobile Athlon XP Barton 2600+ @2.6 G (faster) | ComputerBase Legendaere GPUs v2.0 (2019-12-22) | 3DCenter UT run (v436) |
| Unreal Tournament (UT99) | 1600x1200x32 | 0 | 64  | Mobile Athlon XP Barton 2600+ @1.0 G (slower) | ComputerBase Legendaere GPUs v2.0 (2019-12-22) | 3DCenter UT run (v436) |
| Unreal Tournament 2004 | 1024x768x16 | 0 | 51  | Athlon XP (Barton) 2600+ @ 2.6 GHz ( (faster) | PurePC.pl Historia 3Dfx VooDoo p.14 'Test VooD | Flyby |
| Unreal Tournament 2004 | 1024x768x16 | 0 | 32  | Athlon XP (Barton) 2600+ @ 1.0 GHz ( (slower) | PurePC.pl Historia 3Dfx VooDoo p.14 'Test VooD | Flyby |
| Unreal Tournament 2004 | 1024x768x16 | n/s | 35  | Athlon XP (Barton) 2600+ @ 2.6 GHz ( (faster) | PurePC.pl Historia 3Dfx VooDoo p.14 'Test VooD | Flyby |
| Unreal Tournament 2004 | 1024x768x16 | n/s | 26  | Athlon XP (Barton) 2600+ @ 1.0 GHz ( (slower) | PurePC.pl Historia 3Dfx VooDoo p.14 'Test VooD | Flyby |
| WizMark3D | n/sx16 | n/s | 599199 score | AMD Phenom II X4 980 BE @ 3.7 GHz (much-faster) | ModLabs.net zx-c64 Voodoo 5 6000 review | WizMark 3D by 3dfx, default settings - SINGLE- |
| WizMark3D | n/sx16 | n/s | 495540 score | AMD Phenom II X4 980 BE 3.7 GHz (much-faster) |  | default settings |

Out-of-scope unchecked rows by title: Ultima IX 20, Max Payne 2 14, Incoming 10, Heavy Metal FAKK2 8, Dungeon Siege 2 4, Doom 3 3, Jedi Knight II 1.

