# Fork provenance

Our two forks are real GitHub forks under `voidsstr`. `build-stack.sh` clones
them into `build/` (gitignored) and builds them; the rest of our work lives in
this repo. The full picture is in [`README.md`](README.md) — §5, §6 and §15.

| Our fork | Upstream | Fork point | Our branch / head |
|---|---|---|---|
| [voidsstr/retro3dfx-gl](https://github.com/voidsstr/retro3dfx-gl) | [sezero/MesaFX-6.2](https://github.com/sezero/MesaFX-6.2) | sezero's `fd191eb` (2023-02-02) — one commit behind upstream's head at fork time: `f991518` (2026-07-15, mingw build fixes) was already upstream and is not merged | `master` at `492a0d8` (ICD 0.1.33) |
| [voidsstr/retro3dfx-glide](https://github.com/voidsstr/retro3dfx-glide) | [sezero/glide](https://github.com/sezero/glide) | `ee38094805f778566cc752c6d854f058253234de` | `glide-devel-sezero` at `a71eb3f` |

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
| Glide h5 **SAMEMODE-TRUECOLOR** (2026-12-14): the DDraw same-mode hack asks for a truecolour depth the desktop is not at instead of 8 bpp (on vcr-kmd an 8 bpp PDEV's palette shares colour-table bank 0 with the Glide overlay - the inverted colours on `.124`); `FX_GLIDE_SAMEMODE_BPP=8` restores 3dfx's. **Verified on `.124` 2026-12-15** (Quake III got a 1024x768x16 PDEV, its 2x ramp through our gamma hook, right colours at full brightness; Quake II right too); `.124`'s `system32\glide3x.dll` is this build, md5 0fa2da0a (C triangle setup, build-stack.sh flags) | fork `104fa84` (from `0401004`), **fast-forwarded into `glide-devel-sezero` 2026-12-15** after it ran on `.124` - see `vcr-kmd/evidence/colours_1214/README.md` |
| Glide h5 **STATS** (2026-12-15, measurement only, off unless `FX_GLIDE_STATS` is set): one JSON line per fullscreen session - triangles by path, culls, vertex/FIFO bytes, MakeRoom/swap/idle waits, texture downloads, validates, status reads; whole session and `steady` (the longest download-free run) - README §9.2 | fork branch **`retro3dfx-stats`** at `04f57c2` (`d19a6b7` + review fixes, off `104fa84`; **not merged** into `glide-devel-sezero`); the whole change also captured as `patches/h5-glide-stats/` (patch + its `gstats.h`), which `tests/native/test_glide_stats.c` and `tests/python/test_glide_stats.py` use where the branch is not checked out, pinned to the branch |
| Glide h5 **PIXSTATS** (2026-12-15, measurement only, off unless `FX_GLIDE_STATS` is set): the card's own pixel counters on every chip - pixels in, chroma/depth/alpha fails, pixels out, `z_fail_ratio`, `depth_complexity`, `by_chip` - in the STATS line and its `steady` block; `FX_GLIDE_STATS_PIXELS=0` leaves the registers alone - README §9.2 | fork branch **`retro3dfx-pixstats`** at `b187da7` (on `retro3dfx-stats` `04f57c2`, off `104fa84`; **not merged**); captured as `patches/h5-glide-pixstats/` (patch from `104fa84` + its `gstats.h`), used by `tests/native/test_glide_pixstats.c` and `tests/python/test_glide_pixstats.py` where the branch is not checked out, pinned to the branch |
| Glide h5 **HSR** (2026-12-15, the ReinventFX "geometry management" question): an opt-in CPU-side hidden-geometry culler, `FX_GLIDE_HSR=<level>` (1 large primitives, 2 all, 3 all + edge-sharing pairs), `FX_GLIDE_HSR_SLI=1`, `FX_GLIDE_HSR_MINAREA`, `FX_GLIDE_HSR_STATS=<file>`. A 32x32-tile occlusion grid of integer depth bounds; a triangle/strip/fan is dropped only if every tile its samples can fall in is bounded below its lowest possible fragment (LESS/LEQUAL, plain Z, no bias, stencil off, no AA/TAA, fullscreen). Unset = 104fa84 call for call (one getenv at init); same imports/exports as 0fa2da0a, 0 SSE2. `4429ef6` (review fix): the sample tolerance `GHSR_JIT` 0.25 -> 1.0 px, so a stale `aaCtrl` left by a killed 2x/4x/8x client (per-chip vertex offsets up to 14/16 px, traced on .124) cannot make it drop a visible pixel; a border tile is no longer bounded by an occluder clipped exactly to the screen; an A/B still needs a clean `aaCtrl` (vcr-kmd `Diag\SliOffAaCtrl`=1 or a reboot - a killed 8x client's AA_ENABLE is outside the model). **NOT yet run on silicon** | fork branch **`retro3dfx-hsr`** at `4429ef6` (from `104fa84`; `be8c774` the first build); `glide3x/h5/glide3/src/ghsr.h` (model, pinned as `tests/native/ghsr_pin.h`), `ghsr.c` (glue); built by `tools/build-h5-glide-c.sh` |
| Glide h5 **AAF** (2026-12-16, research `docs/research/doom3-v5/r08-quincunx-aa.md`, note `docs/research/doom3-v5/impl-quincunx.md`): Quincunx-class anti-aliasing RESOLVE filters. `FX_GLIDE_AA_FILTER=qx_sharp|qx_smooth` - on the 4-chip V5 6000 at cfg 7 "Q4 sharper" (feeder chip 1's overlay scaler a half-phase bilinear filter over a corner-sampled layer) / "Q4 smoother" (chips 1 and 3); on 2 chips at cfg 3 Quincunx sharper/smoother (Quincunx 1.1's GPL recipe, ported); every other layout refused and logged. `FX_GLIDE_AA_LOD_BIAS=auto|<n>` (r08 section 9), `FX_GLIDE_AA8_ROOKS=1` (cfg 8 jitter only); kill switch vcr-kmd `Diag\AaFilter`=0. Scalers written after `hwcInitVideo`, read back, rolled back, restored at every close before the SLI/AA disable; `C:\glideaa.log` lists every chip's written and read-back words; `vcrctl aafilter` (this repo) reads them live. Unset = 104fa84 call for call; same imports/exports as 0fa2da0a, 0 SSE2. Review fixes 2026-12-16 (`1addbe8`): a rollback re-reads every chip (BOARD STATE CHANGED, never a false "rolled back"), a swap-time resume starts from the chips as they are, trace steps stop with the toggle lines, the log is WriteFile on handles opened at the open (no C runtime lock at DLL_PROCESS_DETACH) with a flushed `step:` line around each chip's writes, `grSstOrigin` after the open re-derives the jitter row; run through `v56k_aa_round.py --aaf` (the first filter rounds `--attended`). **NOT yet run on silicon** | fork branch **`retro3dfx-quincunx`** at `1addbe8` (from `104fa84`; **not merged**; vendored for the tests as `patches/h5-glide-aaf/h5-glide-aaf.patch`); `glide3x/h5/minihwc/h5aafilter.h` (decisions + the register sequence, pinned as `tests/native/h5aafilter_pin.h`), `minihwc/hwcaaf.c` (glue), `glide3/src/gaaf.c` (jitter row, LOD, swap); built by `tools/build-h5-glide-c.sh`; the build and `vcrctl_aaf` in `vcr-kmd/evidence/perf_1216/quincunx/` |
| Glide h5 **AAD** (2026-12-16, note `docs/research/doom3-v5/impl-aafscan.md`): the per-chip AA SAMPLE DUMP, `RETRO_GLIDE_AA_DUMP` + `RETRO_GLIDE_AA_LFB_READ=1` (both, plain getenv), the inputs `tools/aaf_scanout.py` rebuilds the V5 6000's scan-out picture from. Reads only through the AA read proven on .124 (our ICD's READ lock of the back buffer), after checking every chip's cfgAALfbCtrl / cfgAADepthBufferAperture against the vendor recipe; chips 1-3 by permutation (`RETRO_GLIDE_AA_DUMP_AS`, checked against the field chip 0 carried); writes no register; kill switch vcr-kmd `Diag\AaDump`=0. Review fixes `c638eb9`: `RETRO_GLIDE_AA_DUMP_REGS` defaults to 0 and the slaves' video registers need `Diag\AaDumpSlaveRegs`=1 (after Round B), the guard refuses every READ lock of an open found unsafe (the engine's too), `ENVELOPE_OFF` split from `ATTENDED`, `swap:<n>` attended only, a running scaler refused at the open, one flushed line per register. Unset = the AAF build `1addbe8` call for call; same imports/exports, 0 SSE2. Run through `scripts/benchmarks/v56k_aa_round.py --aa-dump` (attended first). **NOT yet run on silicon** | fork branch **`retro3dfx-aafscan`** at `c638eb9` (from `retro3dfx-quincunx` `1addbe8`; **not merged**; vendored as `patches/h5-glide-aafscan/h5-glide-aafscan.patch`); `glide3x/h5/minihwc/h5aadump.h` (decisions, pinned as `tests/native/h5aadump_pin.h`), `glide3/src/gaadump.c` (glue); the build in `vcr-kmd/evidence/perf_1216/aafscan/` |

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
