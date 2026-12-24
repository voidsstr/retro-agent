# Fork provenance

Our two forks are real GitHub forks under `voidsstr`. `build-stack.sh` clones
them into `build/` (gitignored) and builds them; the rest of our work lives in
this repo. The full picture is in [`README.md`](README.md) — §5, §6 and §15.

| Our fork | Upstream | Fork point | Our branch / head |
|---|---|---|---|
| [voidsstr/retro3dfx-gl](https://github.com/voidsstr/retro3dfx-gl) | [sezero/MesaFX-6.2](https://github.com/sezero/MesaFX-6.2) | sezero's `fd191eb` (2023-02-02) — one commit behind upstream's head at fork time: `f991518` (2026-07-15, mingw build fixes) was already upstream and is not merged | `master` at `0faa1de` (ICD 0.1.100, 2026-12-19); every branch: "Branch heads" below |
| [voidsstr/retro3dfx-glide](https://github.com/voidsstr/retro3dfx-glide) | [sezero/glide](https://github.com/sezero/glide) | `ee38094805f778566cc752c6d854f058253234de` | `glide-devel-sezero` at `104fa84` (2026-12-14, the samemode release); every branch: "Branch heads" below |

## Where our changes live

| Change set | Lives in |
|---|---|
| ICD 0.1.1 → 0.1.33 (codegen, batching, state shadow, swap interval, LOD bias, gamma/dither/alpha formats, windowed Glide, keep-Glide-alive, `retrogl.log` tracer) | fork commits `8da4e93` … `492a0d8` |
| ICD 0.1.41 → 0.1.60 (Voodoo 2 lane: SGIS shim, `wglGetProcAddress` order, `point_parameters` withdrawn, `-static-libgcc`, `grTexCombine` shadow, `FX_PROFILE`) | **`patches/mesafx-voodoo2-icd.patch`** in this repo, applied to the clone by `build-stack.sh` |
| ICD version stamp (`[voodoo-cleanroom 0.1.N]`) | injected at build time by `build-mesafx-retail.sh` |
| Glide: P6FENCE; h3 zero-base guard, GETLINEARADDR prime, TLS accessor + lost-context + `grGetString` guard | fork commits `d378d44`, `033912b`, `2387787`, `8b6eb5f`, `a73a159`, `a71eb3f` |
| Glide: four-form exports (`grFoo`, `grFoo@N`, `_grFoo@N`, `_grFoo`), `-static-libgcc`, P3/SSE flags, lane naming | `build-stack.sh` in this repo (applied at build time) |
| Glide h5 ports of the h3 fixes | fork `839143c` (`glide-devel-sezero`, 2026-09-24: `TlsGetValue` accessor, `grGetString` guard); `patches/h5-bringup-wip.patch` is superseded and applied by nothing |
| Glide h5 `hwcMapBoard` zero-base guard | fork `839143c` (`glide-devel-sezero`, 2026-09-24; an uncommitted edit in the local clone from 2026-09-12 until then) |
| Glide 2 **cvg (Voodoo 2) for a plain Pentium**: volatile MMIO + gcc fence, bounded FBI idle, CPUID-gated MTRRs, `fxgasm_cross.sh`, x87 `pow`, `FX_V2_TRACE`, filter threshold 0x180c18 (2026-12-05, `.243`) | fork branch **`voodoo2`** at `83ca6d9` (from `0401004`); built by `voodoo2/build-v2.sh` - see [`voodoo2/README.md`](voodoo2/README.md) |
| Glide 2 **and Glide 3** cvg (Voodoo 2), `voodoo2-g3` (2026-12-19): every P54C fix above in Glide 3 too; OUR splash compiled into both Glides (no splash plugin, 3dfx's `splshdat.c`/`banner.inc` deleted, `GLIDE_PLUG` off, build fails on any of 3dfx's art - `voodoo2/art-signatures.txt`); every chip wait bounded, counting only polls where the chip's FIFO read pointer did not move; `FX_V2_SHOT` frame capture; Glide 3's alpha-only packed colour also sets `SST_SETUP_RGB` (86Box sized that packet one word a vertex short and stopped - 3dfx's shipped Glide 3 never sends it). Quake II through `3dfxvgl` verified in the Win98 VM, then **on `.243` on 2026-12-21** (built from `7ab0eb3`, `voodoo2/results/batch_20261221-143327_ab1220`: Glide 3 `39d495a5` 14.8 fps under 3dfxvgl against 3dfx's kit's 14.9, Glide 2 `12edd324` 21.7 / 22.0 under the MiniGL against 21.6 / 21.3) | fork branch **`voodoo2-g3`** at `e2706dd` (2026-12-22; it holds `be6b321` = `efd5787` + the packed-colour and wait fixes, on `voodoo2`); `.243`'s Quake II runs its Glide 2 `cff8df2d`, game-local, since 2026-12-23 01:07; built by `voodoo2/build-v2.sh` - see [`voodoo2/README.md`](voodoo2/README.md) |
| Glide h5 **SAMEMODE-TRUECOLOR** (2026-12-14): the DDraw same-mode hack asks for a truecolour depth the desktop is not at instead of 8 bpp (on vcr-kmd an 8 bpp PDEV's palette shares colour-table bank 0 with the Glide overlay - the inverted colours on `.124`); `FX_GLIDE_SAMEMODE_BPP=8` restores 3dfx's. **Verified on `.124` 2026-12-15** (Quake III got a 1024x768x16 PDEV, its 2x ramp through our gamma hook, right colours at full brightness; Quake II right too); `.124`'s `system32\glide3x.dll` was this build, md5 0fa2da0a (C triangle setup, build-stack.sh flags), until about 21:54 on 2026-12-16, when the 094 C build `d2c099dc` replaced it; it is kept on the box as `C:\vcr\glide3x_0fa2da0a.dll` (README §1) | fork `104fa84` (from `0401004`), **fast-forwarded into `glide-devel-sezero` 2026-12-15** after it ran on `.124` - see `vcr-kmd/evidence/colours_1214/README.md` |
| Glide h5 **STATS** (2026-12-15, measurement only, off unless `FX_GLIDE_STATS` is set): one JSON line per fullscreen session - triangles by path, culls, vertex/FIFO bytes, MakeRoom/swap/idle waits, texture downloads, validates, status reads; whole session and `steady` (the longest download-free run) - README §9.2. **Ran on `.124` on 2026-12-15** (build `40a967cb`, Quake III 1024x768x32: 108.4 fps unset, 108.1 set, against 107.8 / 108.4 on `0fa2da0a`; `vcr-kmd/evidence/perf_1215/README.md`, round 1) | fork branch **`retro3dfx-stats`** at `04f57c2` (`d19a6b7` + review fixes, off `104fa84`; **not merged** into `glide-devel-sezero`; merged with PIXSTATS onto 094g as `retro3dfx-094g-stats` `0a391c6`, below); the whole change also captured as `patches/h5-glide-stats/` (patch + its `gstats.h`), which `tests/native/test_glide_stats.c` and `tests/python/test_glide_stats.py` use where the branch is not checked out, pinned to the branch |
| Glide h5 **PIXSTATS** (2026-12-15, measurement only, off unless `FX_GLIDE_STATS` is set): the card's own pixel counters on every chip - pixels in, chroma/depth/alpha fails, pixels out, `z_fail_ratio`, `depth_complexity`, `by_chip` - in the STATS line and its `steady` block; `FX_GLIDE_STATS_PIXELS=0` leaves the registers alone - README §9.2. **Ran on `.124` on 2026-12-15** (build `deb3a584`: TFE depth complexity 3.46 with 20.6 % of its pixels rejected by the depth test, Quake III 1024x768x32 3.10 and 19.7 %; the counters cost under 1 %; `vcr-kmd/evidence/perf_1215/reinventfx/README.md`) | fork branch **`retro3dfx-pixstats`** at `b187da7` (on `retro3dfx-stats` `04f57c2`, off `104fa84`; **not merged** into `glide-devel-sezero`; merged onto 094g as `retro3dfx-094g-stats` `0a391c6` (2026-12-19, built `6f7937a6`), which ran in the RtCW rounds of 2026-12-19, `vcr-kmd/evidence/perf_1219/rtcw/`); captured as `patches/h5-glide-pixstats/` (patch from `104fa84` + its `gstats.h`), used by `tests/native/test_glide_pixstats.c` and `tests/python/test_glide_pixstats.py` where the branch is not checked out, pinned to the branch |
| Glide h5 **HSR** (2026-12-15, the ReinventFX "geometry management" question): an opt-in CPU-side hidden-geometry culler, `FX_GLIDE_HSR=<level>` (1 large primitives, 2 all, 3 all + edge-sharing pairs), `FX_GLIDE_HSR_SLI=1`, `FX_GLIDE_HSR_MINAREA`, `FX_GLIDE_HSR_STATS=<file>`. A 32x32-tile occlusion grid of integer depth bounds; a triangle/strip/fan is dropped only if every tile its samples can fall in is bounded below its lowest possible fragment (LESS/LEQUAL, plain Z, no bias, stencil off, no AA/TAA, fullscreen). Unset = 104fa84 call for call (one getenv at init); same imports/exports as 0fa2da0a, 0 SSE2. `4429ef6` (review fix): the sample tolerance `GHSR_JIT` 0.25 -> 1.0 px, so a stale `aaCtrl` left by a killed 2x/4x/8x client (per-chip vertex offsets up to 14/16 px, traced on .124) cannot make it drop a visible pixel; a border tile is no longer bounded by an occluder clipped exactly to the screen; an A/B still needs a clean `aaCtrl` (vcr-kmd `Diag\SliOffAaCtrl`=1 or a reboot - a killed 8x client's AA_ENABLE is outside the model). **`be8c774`, the first build (DLL `f3ed938c`), ran on `.124` on 2026-12-15** with no AA: correct, and a net loss - TFE -14.5 % at level 2 and -19.6 % at level 3, Quake III 1024x768x32 -3.7 % / -7.2 %, level 1 no better (`vcr-kmd/evidence/perf_1215/reinventfx/README.md`, `run_hsr_noaa.sh`). **The review fix `4429ef6` has not run on silicon** | fork branch **`retro3dfx-hsr`** at `4429ef6` (from `104fa84`; `be8c774` the first build; in no integration branch); `glide3x/h5/glide3/src/ghsr.h` (model, pinned as `tests/native/ghsr_pin.h`), `ghsr.c` (glue); built by `tools/build-h5-glide-c.sh` |
| Glide h5 **AAF** (2026-12-16, research `docs/research/doom3-v5/r08-quincunx-aa.md`, note `docs/research/doom3-v5/impl-quincunx.md`): Quincunx-class anti-aliasing RESOLVE filters. `FX_GLIDE_AA_FILTER=qx_sharp|qx_smooth` - on the 4-chip V5 6000 at cfg 7 "Q4 sharper" (feeder chip 1's overlay scaler a half-phase bilinear filter over a corner-sampled layer) / "Q4 smoother" (chips 1 and 3); on 2 chips at cfg 3 Quincunx sharper/smoother (Quincunx 1.1's GPL recipe, ported); every other layout refused and logged. `FX_GLIDE_AA_LOD_BIAS=auto|<n>` (r08 section 9), `FX_GLIDE_AA8_ROOKS=1` (cfg 8 jitter only); kill switch vcr-kmd `Diag\AaFilter`=0. Scalers written after `hwcInitVideo`, read back, rolled back, restored at every close before the SLI/AA disable; `C:\glideaa.log` lists every chip's written and read-back words; `vcrctl aafilter` (this repo) reads them live. Unset = 104fa84 call for call; same imports/exports as 0fa2da0a, 0 SSE2. Review fixes 2026-12-16 (`1addbe8`): a rollback re-reads every chip (BOARD STATE CHANGED, never a false "rolled back"), a swap-time resume starts from the chips as they are, trace steps stop with the toggle lines, the log is WriteFile on handles opened at the open (no C runtime lock at DLL_PROCESS_DETACH) with a flushed `step:` line around each chip's writes, `grSstOrigin` after the open re-derives the jitter row; run through `v56k_aa_round.py --aaf` (the first filter rounds `--attended`). **Ran on `.124`** (`1addbe8`'s build `13812fea`): rounds B and C attended on 2026-12-16, A, D, E, F, B2 and C2 unattended on 2026-12-17, no freeze; the filter costs 23 % at 1024x768x32, 5 % at 1024x768x16 and nothing at 800x600x32 (`vcr-kmd/evidence/perf_1216/quincunx/README.md`) | fork branch **`retro3dfx-quincunx`** at `af8d5ce` (2026-12-16: `1addbe8` + AAF-KILLREAD, the `Diag\AaFilter` kill switch failing closed; from `104fa84`; **merged into `retro3dfx-094g` `cc72588`**, the code of `.124`'s system32 `glide3x.dll` `d2c099dc`, and so into 094h-094m; not in `glide-devel-sezero`; vendored for the tests as `patches/h5-glide-aaf/h5-glide-aaf.patch`, tip `af8d5ce`); `glide3x/h5/minihwc/h5aafilter.h` (decisions + the register sequence, pinned as `tests/native/h5aafilter_pin.h`), `minihwc/hwcaaf.c` (glue), `glide3/src/gaaf.c` (jitter row, LOD, swap); built by `tools/build-h5-glide-c.sh`; the build and `vcrctl_aaf` in `vcr-kmd/evidence/perf_1216/quincunx/` |

## Branch heads (read 2026-12-24)

Read with `git for-each-ref refs/remotes/origin` in the clones under `build/`,
whose last fetch was 2026-12-23 23:02. A push from a clone also moves its ref:
`voodoo2-g3-lfbread` was pushed on 2026-12-24 at 02:19 (the ref's reflog).
"In" comes from `git merge-base --is-ancestor` on those refs. A deployment is
named only where this repo records it (README §1, §15). Branches that exist
only in a local clone are left out: by the rule under "Lost", a fork change is
not done until it is pushed or captured under `patches/`.

**`retro3dfx-gl`** (our MesaFX ICD):

| branch | head | date | what | where it stands |
|---|---|---|---|---|
| `master` (= `retro3dfx-0100-lightsplit`) | `0faa1de` | 2026-12-19 | ICD 0.1.100 | **`.124`'s system ICD `aa5b20e2`, with every game-local copy, since 2026-12-20 02:28** (README §15.2) |
| `retro3dfx-0100-stkprof`, `-0101-cull`, `-0102-strips`, `-0103-ubcolor` | `e257237`, `c5ffa25`, `920ded0`, `dfcd559` | 2026-12-20 | the 0.1.100-0.1.103 candidates | all four are in `retro3dfx-0104` (CHANGELOG 0.1.104) |
| `retro3dfx-0104` | `372aa8a` | 2026-12-21 | ICD 0.1.104 (`c8a1f86d`) | release gate passed 2026-12-21 (`vcr-kmd/evidence/perf_1221/icd0104/`); **not deployed** - `perf_1221/deploy0104/` waits for the user |
| `retro3dfx-0105-texround`, `-0105-d3sse`, `-0105-compact2` | `088f007`, `3e1020c`, `75bdf70` | 2026-12-21/22 | the 0.1.105 candidates TEXROUND, D3PALSSE, COMPACT2 | in 0.1.105 as README §15.2 records it (the candidate branches are not its ancestors) |
| `retro3dfx-0105-xstrips` | `24232e6` | 2026-12-21 | exact strips (xstrips3) | not in 0.1.105 (README §15.2) |
| `retro3dfx-0105` | `b42ed8d` | 2026-12-22 | ICD 0.1.105 (`a73eb2b5`) | release candidate; gate 2026-12-22 (README §15.1); not deployed |
| `retro3dfx-0106-quality` | `455aae9` | 2026-12-22 | 0.1.106-quality (`7cc87709`): I4, I5, I8, I10, the FXT1 fetch row | gate passed 2026-12-23 (`vcr-kmd/evidence/perf_1222/icd0106q/`); not deployed |
| `retro3dfx-0106` | `88d45a2` | 2026-12-23 | the 0.1.106 merge (`8b5f1da7`) | gate NOT passed 2026-12-23 08:14 (`vcr-kmd/evidence/perf_1223/icd0106/`) |
| `retro3dfx-0106-pgo` | `b71c1e2` | 2026-12-23 | 0.1.106 PGO hooks (`fxpgo.c`, `fxaudit.c`) | `vcr-kmd/evidence/perf_1223/icd0106pgo/` |
| `retro3dfx-0107-nv10` | `6406e7a` | 2026-12-23 | DOOM 3's NV10 back end, stages S1-S4, on 0.1.105 | host and Wine (`vcr-kmd/evidence/perf_1222/icdnv10*/`, `perf_1223/icdnv10s4/`); an S4 step on `.124` on 2026-12-23 was INVALID, a person took over the box (`perf_1223/icdnv10s6a/`) |
| `retro3dfx-texgen` | `db9b3d2` | 2026-12-19 | `RETROGL_TEXREVAL` | rejected on `.124` (CHANGELOG) |
| `retro3dfx-099-facedefault` | `7018a68` | 2026-12-18 | ICD 0.1.99 (`b28e5e02`) | ran on `.124` 2026-12-18 (`vcr-kmd/evidence/perf_1218/icd099/`); in master |
| `retro3dfx-098-fxt1` | `5dbd112` | 2026-12-17 | the FXT1 encoder (ICD 0.1.98) | ran on `.124` 2026-12-17 ([`docs/fxt1-encoder.md`](docs/fxt1-encoder.md)); in master |
| `retro3dfx-096-cubedepth`, `-095-vboguard`, `-094` | `972c3b9`, `d966fc8`, `867a435` | 2026-12-16/17 | ICD 0.1.97, 0.1.95, 0.1.94 | CHANGELOG, each under its version |
| `retro3dfx-strips`, `-statetex`, `-089`, `-090`, `-091`, `-092`, `-093`, `-093-fixes`, `-093-fixes2`, `-094-cube`, `-094-compactfix`, `-094-reuse`, `-094-palette` | `7024674`, `583e3a8`, `eda63f9`, `d10bcc6`, `841ae17`, `a82c7e1`, `975be02`, `26d6ee5`, `46f8330`, `21ecaae`, `56d102b`, `6caafb4`, `c1395e9` | 2026-12-15/16 | the 0.1.87-0.1.94 tracks | CHANGELOG, each under its version |

**`retro3dfx-glide`** (our Glide):

| branch | head | date | what | where it stands |
|---|---|---|---|---|
| `glide-devel-sezero` (= `retro3dfx-samemode`) | `104fa84` | 2026-12-14 | SAMEMODE-TRUECOLOR, the h5 release | the release `0fa2da0a`, kept on `.124` as `C:\vcr\glide3x_0fa2da0a.dll` (README §1) |
| `retro3dfx-094g` | `cc72588` | 2026-12-16 | the 094 C build: `retro3dfx-osd`, `retro3dfx-asm-104fa84` and `retro3dfx-quincunx` merged | **`.124`'s system32 `glide3x.dll` `d2c099dc` since about 21:54 on 2026-12-16** (README §1; `vcr-kmd/evidence/perf_1219/rtcw/BUILT_FROM`) |
| `retro3dfx-osd`, `retro3dfx-asm-104fa84`, `retro3dfx-quincunx` | `db99bd6`, `57fed0a`, `af8d5ce` | 2026-12-16 | OSD; the asm triangle setup and PARTIALROW-TEXBYTES; AAF | in `retro3dfx-094g` and 094h-094m |
| `retro3dfx-094g-tlsfast`, `-094g-envcache` | `a4b432b`, `7283c45` | 2026-12-20 | TLSFAST, ENV-ONCE | in `retro3dfx-094h` and later |
| `retro3dfx-094h` | `e184014` | 2026-12-20 | 094g + TLSFAST + ENV-ONCE | superseded by 094i (README §15.3) |
| `retro3dfx-094g-trilist` | `4fcb241` | 2026-12-20 | TRILIST | in `retro3dfx-094i` and later |
| `retro3dfx-094i` | `2b5366c` | 2026-12-21 | 094h + TRILIST (C `877684c2`) | passed its gates; **not deployed** - waits for `perf_1221/deploy0104/` with ICD 0.1.104 ([`docs/remaining-work.md`](docs/remaining-work.md)) |
| `retro3dfx-094j-copyplan` | `de073c8` | 2026-12-21 | COPYPLAN, on 094i | not adopted (README §15.3) |
| `retro3dfx-094k-h9` | `83a06f2` | 2026-12-22 | 094i + H9 (C `1a9c053b`, asm `9b869ed6`) | gate passed 2026-12-22 23:25; can replace 094i in deploy0104 (`docs/remaining-work.md`) |
| `retro3dfx-094l-fifostat` | `a23e3d1` | 2026-12-22 | FIFOSTAT | measurement only (README §15.3) |
| `retro3dfx-094m-shadow` | `7b4d28e` | 2026-12-23 | SHADOWFIFO P1 over 094k and 094l (C `f202aa9a`) | its `.124` gate on 2026-12-23 lost on every title (`docs/remaining-work.md`) |
| `retro3dfx-094g-stats` | `0a391c6` | 2026-12-19 | `retro3dfx-pixstats` merged onto 094g (`6f7937a6`) | ran in the RtCW rounds of 2026-12-19 (`vcr-kmd/evidence/perf_1219/rtcw/`); in no other branch |
| `retro3dfx-stats`, `retro3dfx-pixstats`, `retro3dfx-hsr` | `04f57c2`, `b187da7`, `4429ef6` | 2026-12-15 | STATS, PIXSTATS, HSR | the table above |
| `retro3dfx-g2on3` | `79983c9` | 2026-12-17 | our Glide 2 over the h5 glide3x | **`.124`'s system32 `glide2x.dll` `2902ff25` since 2026-12-18** (README §1) |
| `retro3dfx-splash` | `b75f3e7` | 2026-12-18 | our splash plugin `vcrsplash`, on 094g | **`.124`'s system32 `3dfxSpl3.dll` `ea54675a` since 2026-12-18** (`vcr-kmd/evidence/perf_1218/splash/onbox/README.md`); not on an integration branch or in `build-stack.sh` (`docs/remaining-work.md`) |
| `retro3dfx-aafscan` | `c638eb9` | 2026-12-16 | AAD review fixes (`Diag\AaDumpSlaveRegs`; its commit) | in no integration branch |
| `retro3dfx-tls64-guard` | `1ac2d04` | 2026-12-07 | TLS64-GUARD (H8) | cherry-picked as `383140a` onto `104fa84` for the asm A/B build (README §16.1, H8) |
| `tbuffer-slicount` | `cabede4` | 2026-10-07 | `grTBufferWriteMaskExt`'s not-SLI test | in no integration branch |
| `voodoo2` | `83ca6d9` | 2026-12-05 | Glide 2 cvg for a plain Pentium | ran `.243`'s Voodoo 2 from 2026-12-05 (README §1) |
| `voodoo2-g3` (= `voodoo2-g3-iter`) | `e2706dd` | 2026-12-22 | Glide 2 and 3 cvg | **`.243`'s Quake II `glide2x.dll` `cff8df2d`, game-local, since 2026-12-23 01:07** ([`voodoo2/README.md`](voodoo2/README.md)) |
| `voodoo2-g3-dither` | `eb967c4` | 2026-12-22 | `grDitherMode` as the application asks | in `voodoo2-g3` |
| `voodoo2-g3-fiforate` | `89b4e25` | 2026-12-23 | the FIFO write-rate measurement, `e2706dd` merged in | `voodoo2/results/20261222-100457_fiforate` |
| `voodoo2-g3-xport`, `voodoo2-g3-xport2` | `26b5243`, `bd0cd78` | 2026-12-23 | the MiniGL's packet transport; `xport2` = it on the unpacked-colour Glide | host only (`docs/remaining-work.md`) |
| `voodoo2-g3-lfbread` | `efde34c` | 2026-12-24 | G5: `grLfbReadRegion` gets the last pixel of a third-buffer region | **fixed on the host only, not yet run on `.243`** (README §16.2, G5; `voodoo2/results/lfbread1224/`) |

**Lost** (never committed or pushed, gone after the clone was re-created on
2026-09-04): ICD 0.1.34 (monitor-max refresh), ICD 0.1.35 (software cursor,
`FX_DUMP_FRONT`) and glide2x fork commit `79ee51e` (XP bring-up guards). See
README §15.4. The rule since: a fork change is not done until it is pushed or
captured under `patches/`.

## Licenses (upstream, preserved)

- **Glide:** 3dfx Glide Source Code General Public License — 3dfx's genuine
  1999–2000 open release (h3 from November 1999, cvg from December 1999, h5/Napalm from June 2000).
- **MesaFX:** MIT / Mesa license (Brian Paul et al.).

Both allow redistribution; the forks keep the upstream license files.

## Not forks — written by us

- **`vcr-disp/`** is original code modelled on the open Device3Dfx (Linux
  kernel driver), RISCyVoodoo (NT) and vmdisp9x (9x); **fxD3D
  (`../scripts/3dfx/`)** is original code on the public DDK/DDI, with vmdisp9x,
  RISCyVoodoo and triatomic as host-driver templates. Both were read for
  structure, not copied.
- **`vcr-disp-h5/dist/`** is *not* ours and not clean-room: a prebuilt vintage
  H5 driver package from the `retro-3dfx` lane, kept as a stopgap.
