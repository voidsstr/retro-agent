# voodoo-cleanroom — an open-source driver stack for 3dfx Voodoo cards

A driver stack for **3dfx Voodoo 2, 3, 4 and 5** cards on Windows XP, built
entirely from source we can read: 3dfx's own **Glide** (released under the 3dfx
Glide Source Code GPL in 1999–2000), **Mesa 6.2.2**'s Glide driver (MIT, Brian Paul, via
sezero's MesaFX), and **our own display-driver code**. Every layer is source we
can fix, instrument and optimize. A retail binary gives us none of that.

This page is the whole documentation for the stack: what is in this directory,
how each layer works, how to build, deploy, debug and test it, what it
measured, every optimization and fix with its date, the known bugs, and where
it can run today. The other files in this directory are the detailed working
logs it links to.

> **Two 3dfx codebases live in this project; do not mix them up.** This
> directory is the **clean-room** stack. The sibling repo `~/development/retro-3dfx`
> holds the **vintage** stack, built from 3dfx's own leaked H5/Napalm driver
> source. That is a different display driver, a different OpenGL ICD (SGI/3dfx
> "SGL", versions 0.1.0–0.5.0) and a different build (Wine + MSVC). Both lanes
> are ours to build, deploy, fix and optimize (user directive 2026-09-23), and
> every fix, deploy and benchmark row must say which lane it belongs to. See
> [Telling the stacks apart](#18-telling-the-stacks-apart) and the Driver Stack
> Map in [`../CLAUDE.md`](../CLAUDE.md).

---

## Contents

1. [Status at a glance](#1-status-at-a-glance)
2. [Where it can run today](#2-where-it-can-run-today)
3. [Architecture](#3-architecture)
4. [What is in this directory](#4-what-is-in-this-directory)
5. [Layer 3 — the OpenGL ICD (MesaFX fork)](#5-layer-3--the-opengl-icd-mesafx-fork)
6. [Layer 2 — Glide (3dfx GPL fork)](#6-layer-2--glide-3dfx-gpl-fork)
7. [Layer 1 — the display driver tracks](#7-layer-1--the-display-driver-tracks)
8. [Building](#8-building)
9. [Configuration reference](#9-configuration-reference)
10. [Deploying](#10-deploying)
11. [Debugging](#11-debugging)
12. [Tests](#12-tests)
13. [Benchmarks](#13-benchmarks)
14. [Screenshots](#14-screenshots)
15. [Change history — optimizations, fixes and changes, with dates](#15-change-history--optimizations-fixes-and-changes-with-dates)
16. [Known bugs and open issues](#16-known-bugs-and-open-issues)
17. [Roadmap](#17-roadmap)
18. [Telling the stacks apart](#18-telling-the-stacks-apart)
19. [Provenance and licenses](#19-provenance-and-licenses)
20. [Document index](#20-document-index)

---

## 1. Status at a glance

State as of **2026-12-23** (the ICD, h5 Glide, Voodoo 2, mglx and g2on3 rows, and the summary below; other rows carry their own dates). The hardware in this fleet moves between boxes. Ask
the box (`HWPROFILE`) or regenerate
[`../docs/fleet-inventory.md`](../docs/fleet-inventory.md) — its last render
(2026-09-01) is already stale for `.124` (the V5 6000 host changed for the
benchmark campaign; see [`../docs/v56k-benchmark-plan.md`](../docs/v56k-benchmark-plan.md))
and for `.171`, whose Voodoo 2 moved to `.243` in 2026-09.

| Component | Current build | State | Last proven on hardware |
|---|---|---|---|
| **OpenGL ICD** (MesaFX 6.2.2 fork) | **0.1.100** (fork master `0faa1de`, built `aa5b20e2`, 2026-12-19): `RETROGL_LIGHTSPLIT=1`, opt-in, cuts a DOOM 3 triangle where the chip interpolates the per-vertex light term badly. Unset is 0.1.99's draw, at 0.1.99's fps: DOOM 3 640x480 12.1, 1024x768 9.5, Quake III 1024x768x32 133.9 (`vcr-kmd/evidence/perf_1219/icd0100/`). **Passed their gates, not deployed (2026-12-23):** 0.1.104 (fork `retro3dfx-0104` `372aa8a`, built `c8a1f86d`; gate 2026-12-21, Quake III 1024x768x16 +2.8 %, Serious Sam TSE +1.8 %, `vcr-kmd/evidence/perf_1221/icd0104/`) waits on `deploy0104`, which is the user's decision (`vcr-kmd/evidence/perf_1221/deploy0104/`). 0.1.106-quality (`7cc87709`, gate 2026-12-23: the same pixels as 0.1.104, five defects fixed, Quake II 0.45 % slower; `vcr-kmd/evidence/perf_1222/icd0106q/`) also passed. 0.1.105 (`a73eb2b5`) passes 15 of its gate's 16 criteria, with DOOM 3 2.42 % faster and RtCW +0.25 % (an RtCW run the gate called a stall had been read from the wrong frame window, 2026-12-23); Counter-Strike has no verdict (`vcr-kmd/evidence/perf_1222/icd0105_rtcs/`). **Gate ran, not passed:** the 0.1.106 merge (fork `retro3dfx-0106` `88d45a2`, `8b5f1da7`; 2026-12-23 06:12-08:14: Quake III 1024x768x16 -0.25 % and Serious Sam TSE -0.27 % against 0.1.105, every picture the same; `vcr-kmd/evidence/perf_1223/icd0106/`). **Being built:** DOOM 3's NV10 back end, on the host, in Wine and in Docker only (S1-S4 on fork `retro3dfx-0107-nv10` `6406e7a`; S5, the specular pass in the ratio mode, on `retro3dfx-0108-nv10s5` `30e2152`, DLL `f4cc1a6b`, 2026-12-24, `vcr-kmd/evidence/perf_1223/icdnv10s5/`; the reduced S6 step on `.124` on 2026-12-23 ran only its warm-up, with `RETROGL_NV10` unset, and is INVALID: `vcr-kmd/evidence/perf_1223/icdnv10s6a/`). All of them: [§15.2](#152-opengl-icd-mesafx-fork). **0.1.99** (fork `7018a68`, built `b28e5e02`, 2026-12-18): face mode is DOOM 3's default, at the same fps as 0.1.98 (`vcr-kmd/evidence/perf_1218/icd099/`). **0.1.98** (`c52be77`, built `c5816ebb`, 2026-12-17): 0.1.97 plus a new FXT1 encoder ([`docs/fxt1-encoder.md`](docs/fxt1-encoder.md)) - textures a game asks to compress keep both colour channels (DOOM 3 glass: t bias -0.026 -> 0.000; real textures +3.86 dB), the same fps and load time (`vcr-kmd/evidence/perf_1217/icd098/`). Its successor 0.1.99 makes face mode DOOM 3's default (`RETROGL_CUBEMAP` unset = `doom3`: face inside `RETROGL_EMULATE`'s scope, skip elsewhere; until 0.1.98 face mode was opt-in). **0.1.97** (fork master `972c3b9`, built `bfe7079f`, 2026-12-17): 0.1.95 plus two depth fixes in `RETROGL_CUBEMAP=face` (0.1.96: split pieces pass under GL_LEQUAL too, after a depth-only pass of the whole triangle where the draw writes depth; 0.1.97: drawn 256 depth steps nearer, not 16, for the chip's sliver setup) - DOOM 3's glass reflections now match a full-OpenGL reference (`vcr-kmd/evidence/perf_1217/d3ref/`); face mode only, the defaults draw what 0.1.95 draws. **0.1.95** (fork `d966fc8`, built `67f20412`, 2026-12-17): 0.1.94 plus a vertex-buffer guard in every process (no draw reads past the end of a buffer object) and `RETROGL_VBO` (default `doom3`: DOOM 3 is not offered vertex buffers, which ended its outdoor crash and its rainbow-tinted terrain blends); 51 capability markers - the 3dfx Control Panel 2.4.4 lists them, with a Vertex buffers row. **0.1.94** (built `679f8c11`, 2026-12-16): DOOM 3-class features for `doom3*.exe` (`RETROGL_EMULATE`): cube maps + one-pass DOT3 (the light per vertex, the bumps by palette; a cheaper palette by default, `RETROGL_DOT3PAL`) + two-sided stencil emulated; constant polygon offset in hardware and `glDrawElements` compaction for every game; opt-in `RETROGL_CUBEMAP=face` (DOOM 3's skies and reflections drawn on the card, face by face) and `RETROGL_TNL_REUSE` (no gain); AA-only LOD bias opt-in; 47 capability markers (2.3.0's 1,536-byte list cannot hold them). 0.1.94 is 0.1.93 r10 (which fixed the two DOT3 defects the 0.1.93 audit found) plus the audit's remaining fixes (two-sided stencil and the depth bias per raster primitive, the vertex-mode DOT3 gate, a use-after-free in the `glDrawElements` compaction, the cube path's four findings) | **Runs the V5 6000 on `.124`** as the system ICD (`retroicd.dll`, **0.1.107-pgo124h `db0685a6` since 2027-01-02 11:19** with every game-local `retrogl.dll` (Quake II, Quake III/Team Arena, RtCW): trilinear by default (`RETROGL_TRILINEAR=dither`), paired against 0.1.106-pgo124h in one boot, `vcr-kmd/evidence/perf_0102/deploy0107c/`; 0.1.106-pgo124h `5599d4d2` from 2027-01-02 01:04 (smoke round 14/14 at 2004 MHz, `vcr-kmd/evidence/perf_1229/deploy0106pgo/`); before that 0.1.100 since 2026-12-20 02:28, read back `aa5b20e2`, and every game-local `retrogl.dll` the same DLL; 0.1.99 from 2026-12-18 11:05; 0.1.98 from 2026-12-17 12:51; 0.1.97 from 09:57; 0.1.94 from 2026-12-16 22:40, and 0.1.95-0.1.97 per run before the switch) and game-local (`retrogl.dll`, staged by the bench for each run; on 2026-12-17 no copy sat in the Quake II or III folder). **0.1.97 against 0.1.94 in the same boot** (`vcr-kmd/evidence/perf_1217/icd097/`): DOOM 3 640x480 with bump mapping 12.2 / 12.2 fps (0.1.94: 11.7 / 11.7), 1024x768 9.6 (9.5); with `RETROGL_CUBEMAP=face` 12.1 / 12.1 and 9.6; Quake III 1024x768x32 122.1 / 122.0 (121.8 / 121.9). **0.1.95 against 0.1.94 in the same boot** (`vcr-kmd/evidence/perf_1217/d3sky/`): DOOM 3 640x480 with bump mapping 12.1 / 12.2 fps (0.1.94: 11.7; 11.7 again with `RETROGL_VBO=1`), 1024x768 9.6; Quake III 1024x768x32 121.9 / 122.0 (121.9 / 121.9); no crash at the two outdoor viewpoints that killed 0.1.94. 0.1.94 against r10 in the same boot, at parity (`vcr-kmd/evidence/perf_1216/icd094/`): **the stock DOOM 3 1.3 exe runs** with bump mapping at 11.6 / 9.5 fps at 640x480 / 1024x768 (r10: 11.6 / 9.4), with DOOM 3's default normal maps at 12.4 (12.4) and with the bump pass skipped at 13.5 (13.3); Quake III 1024x768x32 121.6 (122.1); face mode drew 4,512 cube draws of a demo run with nothing dropped. Across every 100th frame of that demo (21 frames, 640x480, judged by eye, `vcr-kmd/evidence/perf_1216/facesky/`) its only visible change is glass: reflections the default leaves out at frames 1400, 1500 and 1700. At 1700 the pane is a large interior window; the lighter vertical band at its left edge is that face's content (settled against a full-OpenGL reference on 2026-12-17), and the dark strip beside it was a depth fault fixed in 0.1.96/0.1.97 (`vcr-kmd/evidence/perf_1217/d3ref/`). The demo never goes outdoors; at viewpoints found from the map data face mode draws the sky the default leaves black (`vcr-kmd/evidence/perf_1217/d3sky/`). Earlier builds (`vcr-kmd/evidence/perf_1215/`): 0.1.91 Quake III 1024x768x32 121.8 fps and Quake II real 16-bit 219.7 (`aa_rounds/icd091_cfg5/`); 0.1.92 forced FXT1 +9 to +31 % (`forcefxt1/`); 0.1.93 build r4 DOOM 3 with the bump pass skipped 13.3 / 11.0, where 0.1.92 needed a patched exe for 12.7 / 10.7 (`doom3_093/`) | `.124`, 2026-12-23 (0.1.100 under the Glide 094l trace runs, `vcr-kmd/evidence/perf_1222/glide094l_fifostat/`; under the Glide 094k gate 2026-12-22); the candidates 0.1.106-quality and the 0.1.106 merge (gate not passed), 2026-12-23 |
| **Glide 3, Voodoo 3 (`h3`)** | `glide3x_h3.dll` = `glide3x.dll`, 855,150 B, built 2026-09-12 | Works: renders Quake III (2026-07-22) at parity with retail Glide (2026-07-23). **This rebuild has never been run on hardware** | Voodoo 3, `.124`, 2026-07-22 – 2026-08-03 (the 787,186 B build) |
| **Glide 3, Voodoo 4/5 (`h5`)** | `glide3x.dll` md5 `0fa2da0a` (fork `glide-devel-sezero` `104fa84`, the samemode build) is the release (kept on `.124` as `C:\vcr\glide3x_0fa2da0a.dll`); **since 2027-01-02 01:04 `.124`'s system32 runs 094k C `1a9c053b`** (deployed with ICD 0.1.106-pgo124h, `vcr-kmd/evidence/perf_1229/deploy0106pgo/`); from about 21:54 on 2026-12-16 until then it ran the Glide 094 C build `d2c099dc` (fork branch `retro3dfx-094g`, under test - at parity with `0fa2da0a` (fps within noise) with its new switches off; its overlay `FX_GLIDE_OSD` drew on the card in Quake II, Quake III and DOOM 3 on 2026-12-16/17, the frame counter costing about 0.4 % in Quake II and nothing measurable in Quake III, the full panel 1.4 % (Quake III) to 2.1 % (Quake II); `vcr-kmd/evidence/perf_1216/glide094/`); opt-in research branches `retro3dfx-stats`/`retro3dfx-pixstats` (FX_GLIDE_STATS + the chip's pixel counters) and `retro3dfx-hsr` (`FX_GLIDE_HSR` culler - `be8c774` measured a net loss on this CPU without AA on 2026-12-15, `vcr-kmd/evidence/perf_1215/reinventfx/`; its review fix `4429ef6` has not run on the board). **Passed their gates, not deployed (2026-12-23):** 094i (fork branch `retro3dfx-094i` `2b5366c` = 094g + TLSFAST + ENV-ONCE + TRILIST, C build `877684c2`; no-AA and AA gates 2026-12-21, UE1 gate 2026-12-22; Serious Sam TSE +6.3 %, RtCW +5.7 %, `vcr-kmd/evidence/perf_1221/glide094i/`) waits on `deploy0104`, the user's decision. 094k (`retro3dfx-094k-h9` `83a06f2`, C `1a9c053b`: 094i plus the H9 fix) passed on 2026-12-22 and can replace 094i in that deploy (`vcr-kmd/evidence/perf_1222/glide094k/`). 094l (`448c4535`) is a FIFO-trace build, for measurement only. **Next:** the shadow FIFO's phase 1 ([§17](#17-roadmap)) | **Drives the V5 6000** under our kernel driver: 4-chip SLI and 2x/4x/8x AA (`perf_1215/aa_rounds/`), Quake III / Quake II / RtCW / Serious Sam / DOOM 3 | `.124`, 2026-12-23 (094 C `d2c099dc` under every round of the 0.1.106-quality gate, `vcr-kmd/evidence/perf_1222/icd0106q/`; arm A of the UE1 gate 2026-12-22); the candidate 094k 2026-12-22, the trace build 094l 2026-12-23; the release `0fa2da0a` 2026-12-16 |
| **Glide 2 and Glide 3, Voodoo 2 (`cvg`) for a plain Pentium** | `glide2x_v2.dll` / `glide3x_v2.dll` (fork branch `voodoo2-g3`, at `e2706dd` since 2026-12-23, fast-forwarded from `eb967c4`; built by [`voodoo2/build-v2.sh`](voodoo2/README.md), P54C-safe, our own splash in both). **Quake II on `.243` runs glide2x `cff8df2d`**, game-local, since 2026-12-23 01:07 (built from `e2706dd`): Quake II's frames are 3dfx's 3.02.02 bit for bit. The build pin `V2_PIN` moved to `e2706dd` the same day: a `voodoo2/out/` built before that is stale, and its `glide2x_v2.dll` must not be deployed ([`docs/remaining-work.md`](docs/remaining-work.md)) | **Glide 2 runs `.243`'s Voodoo 2** (Pentium 166, Windows 98 SE) game-local under 3dfx's MiniGL: Quake II demo1 25.2 fps against 3dfx's own Glide's 24.0, SiN at parity in a test (2026-12-05, fork `voodoo2`). Since 2026-12-28 every Glide 2 title `.243` can start runs it, game-local (11 titles, `voodoo2/results/deploy_all_1228/`); Glide 3 titles run 3dfx's 3.02.02. **Quake II's build since 2026-12-23 01:07 is `cff8df2d`** (fork `e2706dd`): it hands the chip each vertex colour unpacked, through setup procs of its own, where our Glide 2 had packed it into one word (R, G and A lost their fraction, B was rounded). Quake II's fixed-clock frames equal 3dfx's in all 28 (0 pixels off), and every black-box scene equals 3dfx's (21 frames with points and lines, and the six dither scenes). Demo1 runs 26.025 fps against 25.700 for the build before with sound (+1.3 %), 30.200 against 29.900 renderer only (+1.0 %). 3dfx's own Glide is still ahead: 26.350 / 30.400, 1.2 % with sound and 0.7 % with sound off ([`voodoo2/results/iter1222/`](voodoo2/results/iter1222/README.md)). The build before, `f469ceea` (fork `eb967c4`, from 2026-12-22 20:07), drew 3dfx's dither for every `grDitherMode` request and cut the pixels more than 8 levels off 3dfx's in Quake II from a median of 15,313 to 127, at the same speed ([`voodoo2/results/dither1222/`](voodoo2/results/dither1222/README.md)). **Glide 3 ran on the card itself on 2026-12-21**, under 3dfx's OpenGL ICD: Quake II demo1 14.8 fps against 3dfx's glide3x 14.9 (`voodoo2/results/batch_20261221-143327_ab1220/`). Glide 3, under 3dfx's OpenGL ICD (`3dfxvgl`), runs Quake II's timedemo in the Win98 86Box VM after the packed-colour fix of 2026-12-19, and since `26547be` offers COMMAND_TRANSPORT, so the ICD draws its own strips: 35.4 fps against 3dfx's glide3x 35.7 there (33.2 without it). All of it: [`voodoo2/README.md`](voodoo2/README.md) | Glide 2: `.243`, Quake II, 2026-12-23; Glide 3: `.243`, Quake II, 2026-12-21 |
| **MiniGL for Voodoo 2 - `mglx`** (to replace 3dfx's `3dfxgl.dll` under Quake II) | `mglx.dll` 0.1.1, built by [`minigl/Makefile`](minigl/README.md) (MIT, P54C-safe, no C runtime) | **Milestone 1, host and Wine only:** 3dfx's 368 exports at 3dfx's ordinals, 58 GL entry points implemented, the rest loud stubs; Quake II demo1 runs over it under Wine and two runs send identical Glide streams. **WP8's step C (our own FIFO packets) is built, host and Wine only (2026-12-23):** a C emitter and x87 loops for the 7- and 9-word layouts. It runs only over a Glide that exports the fork's transport (`voodoo2-g3-xport` `26b5243`); over 3dfx's Glide every draw goes through step B (Glide calls). **Timed on `.243`'s P54C (2026-12-23, pkttime PASS):** the emitter as built costs 2.83M clocks a frame, 51.4 % of Quake II's 30.2 fps frame. x87 bodies for every unpacked layout would save 10.6 %, so that body (F7) comes next. The bus side is measured on the card: a FIFO word costs 7.56 clocks back to back and 1.64 when spread between FP work, about 0.08M clocks a frame (`voodoo2/results/20261222-100457_fiforate`). **Not yet run:** its milestone-1 gate on `.243` in Glide-call mode, against Quake II's own MiniGL `332ee07b` (`voodoo2/plans/mglx_gate.json`, Quake II demo1). The 2026-12-23 attempt stopped at the first safe-reboot, which left `.243` dark. Step C stays off the card until it has run clean in the 86Box Win98 VM ([§17](#17-roadmap)) | never (its milestone-1 gate on `.243` has not run yet) |
| Glide 3, Voodoo 2 (`cvg`), the August build | `glide3x_cvg.dll`, 845,530 B (`build-stack.sh`, Pentium III flags for `.171`) | Never deployed; the Voodoo 2 left `.171` in 2026-09 (it is in `.243` now), and these flags do not run on its Pentium 166 | never |
| **Glide 2, Voodoo 4/5 (`h5`) - `g2on3`** | `glide2x.dll` 78,848 B, md5 `2902ff25` (fork branch `retro3dfx-g2on3` `79983c9`, 2026-12-17; kept as `vcr-kmd/evidence/perf_1217/g2on3/glide2x_g2on3_79983c9.dll`) | **`.124`'s system32 `glide2x.dll` since 2026-12-18; replaced AmigaMerlin's translator.** Our own Glide 2 API as a thin layer over our h5 glide3x: 123 functions, every one of the 79 Glide 2 names the staged library imports; the game's vertices are passed through, never copied. Native tests 17/17, Wine smoke 38/38; plan and gaps: [`docs/glide2-h5-plan.md`](docs/glide2-h5-plan.md). Timed by each engine's own timedemo against AmigaMerlin's translator (2026-12-20): 2.6 % faster in Unreal Gold at 1024x768 (180.25 against 175.6 fps), 3.5 % at 640x480, level in Deus Ex (`vcr-kmd/evidence/perf_1220/ue1_timedemo/`). It takes under 1 % of the frame in UT, Unreal Gold and Deus Ex (`vcr-kmd/evidence/perf_1221/ue1prof/`). It loads its Glide 3 by full path, never from the game's folder | first on-box run 2026-12-17 (UT99 436, `vcr-kmd/evidence/perf_1217/g2on3/`); every cell of the UE1 gate 2026-12-22 (`vcr-kmd/evidence/perf_1221/ue1gate/`); last 2026-12-23, UT99 in the Glide 094l trace runs (`vcr-kmd/evidence/perf_1222/glide094l_fifostat/`) |
| **Kernel driver - `vcr-kmd`** (miniport `vcrmp.sys` + display `vcrdd.dll`) | built from [`vcr-kmd/`](vcr-kmd/README.md) | **Drives the V5 6000 on `.124` since 2026-09-26**: every vendor mode, 4-chip SLI, 2x/4x/8x AA, DirectDraw and a DX7 D3D HAL, DDC/EDID, a flight recorder | `.124`, daily |
| **Glide 2** (`h3`, `cvg`) | `glide2x.dll` 798,501 B · `glide2x_cvg.dll` 831,246 B | Built. A 2026-08-04 build ran Unreal Gold's Glide renderer on `.124`, but its XP bring-up guards (`79ee51e`) were never pushed and **the current build lacks them** ([§15.4](#154-what-was-lost-and-why)) | Voodoo 3, `.124`, 2026-08-04 (a build that no longer exists) |
| **Display driver — `vcr-disp`** | none (cannot compile) | **Skeleton.** Escape server written but its request layout does not match Glide's; no GDI chassis | never |
| **Display driver + D3D HAL — fxD3D** (`../scripts/3dfx/`) | no artifact in the repo (every recorded build came from the dev-host Wine DDK harness, now gone; last reported ~45 KB) | **Code-complete through milestone M4c-2, host-tested only.** Voodoo 3 register backend only | never |
| **Stopgap display driver — `vcr-disp-h5`** | prebuilt `3dfxv3d.dll` / `3dfxv3m.sys` | Vintage H5 source, **Voodoo 3 INF only** (`DEV_0005`) | Voodoo 3, `.124`, July–August 2026 |

**In one sentence:** on the Voodoo 5 6000 in `.124` every layer from the game to the
card is ours (the ICD, the h5 Glide with our Glide 2 layer and splash, the vcr-kmd kernel driver), the Voodoo 3 Glide works,
and on the Voodoo 2 in `.243` our own Glide 2 runs Quake II under 3dfx's MiniGL, with frames equal to 3dfx's own Glide
in every pixel since 2026-12-23. Since 2026-12-28 the same Glide 2 (`cff8df2d`) is game-local in all 11 Glide 2 titles that
`.243` can start, and each one rendered through it from its own launcher ([`voodoo2/results/deploy_all_1228/`](voodoo2/results/deploy_all_1228/README.md)).
Glide 3 titles keep 3dfx's 3.02.02: our Glide 3 for the Voodoo 2 ran on the card on 2026-12-21, 0.7 % behind 3dfx's under
3dfx's OpenGL ICD.

**AmigaMerlin removal (user directive 2026-12-17: no AmigaMerlin dependency in the clean-room
stack, optimized and tested, visually and in speed at least as good).** As of 2026-12-18 no
AmigaMerlin binary is in any game's path on `.124`:
- **Glide 2 games** load our `g2on3` from system32 since 2026-12-18 (AmigaMerlin's translator is kept
  as `glide2x_am31.dll`). UT99 runs 2.5-3.1 % faster on it, and UT99, Unreal Gold, Deus Ex and
  Carmageddon 2 run from their own launchers (`vcr-kmd/evidence/perf_1218/g2on3_sys32/`). It holds
  under 2x, 4x and 8x AA: UT99 1024x768x16 on four chips at 59.2, 43.0 and 24.4 fps, no wedge
  (2026-12-20, `vcr-kmd/evidence/perf_1219/g2on3_gates/aa/`). Timed by each engine's own
  timedemo on one boot against AmigaMerlin's translator, it is 2.6 % faster in Unreal Gold at
  1024x768 (180.25 against 175.6 fps) and 3.5 % at 640x480, in every run, and ties it in Deus Ex
  (134.2 against 134.4; that title's runs vary by about 4 %) (2026-12-20,
  `vcr-kmd/evidence/perf_1220/ue1_timedemo/`). Still to run: 1-chip, a same-boot AA
  comparison with AmigaMerlin's translator, and Descent 3 (gates in
  [`docs/glide2-h5-plan.md`](docs/glide2-h5-plan.md) section 5).
- **The ICD's Glide import library** is no longer an issue: since 2026-12-17 the ICD links
  `glide-implib/libglide3x_h5_icd.dll.a`, generated from our own h5 glide3x's exports, with an
  import list identical to 0.1.97's (the old `libglide3x_retail.dll.a` was made from 3dfx's GPL
  h3 `.def`, not from AmigaMerlin, as it turned out).
- **The splash plugin** is ours since 2026-12-18: `vcrsplash`, original art, 8 KB, in place of
  AmigaMerlin's `3dfxSpl3.dll` (kept as `3dfxSpl3_am31.dll`; `vcr-kmd/evidence/perf_1218/splash/`).
  Glide loads its splash plugin from the GAME'S folder before system32, and the library shipped
  AmigaMerlin's copies beside two games (Carmageddon 2's three, Unreal Gold's `3DfxSpl2.dll`).
  Since 2026-12-19 those ship only as `<name>.game` and the launchers delete a live copy, so
  every Glide game shows ours (`scripts/fleet/stage-fleetres.py` `splash_inert`).
  **AmigaMerlin's Glide 2 splash, system32 `3dfxSpl2.dll`, is retired since 2026-12-20** (kept as
  `3dfxSpl2_am31.dll`). Nothing loaded it. After a clean boot, UT 436, Unreal Gold, Deus Ex and
  Carmageddon 2 ran from their launchers with no AmigaMerlin DLL in their module lists
  (`vcr-kmd/evidence/perf_1219/am_cleanup/`).
- **The rest is not loaded by our stack:** AmigaMerlin's ICD, its Glide 3 and its display
  driver are still installed but unused.
- **Plan:** the full inventory, the order of removal (one class of file per clean boot) and the
  gates are in [`docs/amigamerlin-removal.md`](docs/amigamerlin-removal.md). The 3dfx Control
  Panel's icon is AmigaMerlin's art; that is a question for the user.

---

## 2. Where it can run today

```mermaid
flowchart LR
    classDef ours fill:#1f6f43,stroke:#0d3b22,color:#ffffff
    classDef borrowed fill:#8a6d1c,stroke:#4d3c0f,color:#ffffff
    classDef blocked fill:#7a2330,stroke:#3d1118,color:#ffffff
    classDef gone fill:#555555,stroke:#2b2b2b,color:#ffffff

    S243["<b>.243</b> · Pentium 166, Windows 98 SE<br/>3dfx Voodoo 2, 12 MB, 3D-only<br/>2D on a Cirrus 5436"]:::ours
    S124["<b>.124</b> · Athlon XP 2400+<br/>Voodoo 5 6000 AGP, 4 chips<br/>our vcr-kmd kernel driver"]:::ours
    S143["<b>.143</b> · Athlon 1 GHz<br/>Voodoo 5 5500, second adapter<br/>behind a GeForce 6800"]:::borrowed
    V3["Voodoo 3<br/>no box has one since 2026-08-11"]:::gone

    S243 --> R243["OUR Glide 2 under 3dfx's MiniGL<br/>proven: Quake II 25.2 fps, 3dfx's Glide 24.0 · 2026-12-05<br/>Quake II frames equal 3dfx's · 2026-12-23<br/>(our Glide 3: first on the card 2026-12-21)"]
    S124 --> R124["every layer ours: ICD 0.1.100 + h5 Glide + vcr-kmd<br/>proven: Quake III 1024x768x32 133.9 fps, DOOM 3 12.1 fps · 2026-12-20"]
    S143 --> R143["vintage lane box<br/>our ICD and our h5 Glide each failed there · 2026-08-14"]
    V3 --> RV3["the lane our Glide h3, fxD3D, vcr-disp-h5<br/>and ICD 0.1.1–0.1.35 were built on"]
```

| Box | Card | Can our stack run there? |
|---|---|---|
| **`.243`** | Voodoo 2, 12 MB (4 MB frame buffer + 2 × 4 MB texture), 3D-only, in a Compaq Deskpro 2000 (Pentium P54C 166, no MMX, Windows 98 SE). INF `Class=MEDIA`, so it never shows as a display adapter. The card was in `.171` (Pentium 4, XP) until 2026-09; the BIOS leaves it unconfigured and the agent's `PCIRESCAN` re-enumerates it at every start | **Yes, Glide 2 since 2026-12-05:** our `glide2x_v2.dll`, game-local, under 3dfx's MiniGL runs Quake II, the one `.243` title deployed on it. SiN ran on it at parity with 3dfx's own Glide in a 2026-12-05 test. Quake II ran ahead of it on 2026-12-05 (25.2 against 24.0 fps) and 2026-12-21 (+1.6 %), and 1.2 % behind it with sound in the 2026-12-23 batch, where its frames equal 3dfx's in every pixel (`voodoo2/results/iter1222/`). Every other `.243` title, SiN included, runs 3dfx's 3.02.02. Our Glide 3 for it (`glide3x_v2.dll`, under 3dfx's OpenGL ICD) is verified in the Win98 86Box VM and ran on the box on 2026-12-21 (Quake II 14.8 fps against 3dfx's 14.9; `voodoo2/results/batch_20261221-143327_ab1220/`). Our MesaFX ICD is not used here: its builds target SSE, which a P54C lacks. The lane's doc: [`voodoo2/README.md`](voodoo2/README.md). History on `.171`: our ICD 0.1.60 over 3dfx's Glide 3.03.00, Quake II 57.2 fps (2026-08-29, [§13.2](#132-voodoo-2-171-pentium-4-28-ghz-2026-08-28--29)) |
| **`.124`** | Voodoo 5 6000 (Strange God AGP reproduction, `121A:0009`, 4 VSA-100 chips) | **Every layer, yes:** our ICD (the system ICD, [§10.5](#105-as-the-system-icd-0163)), our h5 Glide with our Glide 2 layer and splash, and our vcr-kmd kernel driver (since 2026-09-26): 4-chip SLI, 2x/4x/8x AA, Quake II, Quake III, DOOM 3, UT99 and more ([§1](#1-status-at-a-glance)). The ICD first ran here on 2026-09-24, game-local over AmigaMerlin 3.1-R11's Glide and display driver ([§13.3](#133-voodoo-5-6000-124-athlon-xp-2400-2026-09-24)); RtCW still forces its bundled Wicked3D driver on a Voodoo |
| **`.143`** | Voodoo 5 5500, second adapter behind a GeForce 6800 | The vintage lane's box. On 2026-08-14 **both open layers failed there, independently**: our ICD over the known-good retail Glide stopped at the mode set (I11); our h5 Glide (then a 920,669 B build) hung at Glide init under our ICD 0.1.31; and under the known-good vintage ICD our h5 Glide made the game fall back to Microsoft's Direct3D GL (`retro-3dfx/OPEN-STACK-ON-VSA100.md` §7) |
| none | Voodoo 3 | The card this stack was built on (`.124`, July–August 2026) was **removed 2026-08-11**. Every Voodoo 3 result below is historical until one is refitted |

---

## 3. Architecture

### 3.1 The three layers

```mermaid
flowchart TB
    classDef ours fill:#1f6f43,stroke:#0d3b22,color:#ffffff
    classDef wip fill:#2d4f7c,stroke:#16273e,color:#ffffff,stroke-dasharray: 5 3
    classDef borrowed fill:#8a6d1c,stroke:#4d3c0f,color:#ffffff
    classDef app fill:#3b3b3b,stroke:#1a1a1a,color:#ffffff

    subgraph APPS["Games"]
        GLAPP["OpenGL games<br/>Quake II · Quake III · RtCW · MOHAA · CS 1.6"]:::app
        GLIDEAPP["Native Glide games<br/>UT99 / Unreal GlideDrv · Descent 3 · Carmageddon 2"]:::app
    end

    subgraph L3["Layer 3 — OpenGL ICD"]
        ICD["MesaFX 6.2.2 fork · 0.1.61<br/>retrogl.dll or game-local opengl32.dll"]:::ours
    end

    subgraph L2["Layer 2 — Glide"]
        G3H["glide3x h3<br/>Banshee / Voodoo 3"]:::ours
        G3H5["glide3x h5<br/>Voodoo 4 / 5 — broken"]:::wip
        G3C["glide3x cvg<br/>Voodoo 2"]:::ours
        G2["glide2x h3 / cvg"]:::ours
    end

    subgraph L1["Layer 1 — display driver, DirectDraw / D3D HAL, miniport"]
        BORROW["borrowed today:<br/>vintage H5 3dfxv3d.dll (Voodoo 3)<br/>AmigaMerlin 3dfxvs (Voodoo 5)"]:::borrowed
        FXD3D["fxD3D fxd3ddd.dll<br/>M4c-2, never on silicon"]:::wip
        VCR["vcr-disp<br/>skeleton"]:::wip
    end

    HW[("Voodoo 2 · 3 · 4 · 5")]

    GLAPP -- "gl* / wgl*" --> ICD
    ICD -- "gr* calls" --> G3H & G3H5 & G3C
    GLIDEAPP --> G2 & G3H
    G3H -- "ExtEscape 0x3df3 · HWCEXT" --> BORROW
    G3H5 -- "ExtEscape 0x3df3 · HWCEXT" --> BORROW
    G3C -- "pcilib → fxgpio.sys / fxptl.sys<br/>stock 3dfx kernel helpers, no display driver" --> HW
    BORROW --> HW
    FXD3D -. "planned replacement" .-> HW
    VCR -. "planned replacement" .-> HW
```

Green is ours and working, blue-dashed is ours and unfinished, amber is
borrowed from someone else's driver.

- **Layer 3 — the OpenGL ICD.** Turns OpenGL into Glide calls. Mesa does the
  transform and lighting on the CPU; the Voodoo only rasterizes. It is built as
  a drop-in `opengl32.dll`, not a real Windows ICD ([§5](#5-layer-3--the-opengl-icd-mesafx-fork)).
- **Layer 2 — Glide.** 3dfx's own low-level API, one build per chip family.
  On the Voodoo 3/4/5 it cannot touch the card by itself: it asks the display
  driver, through `ExtEscape`, for the card's details and for the card's memory
  mapped into the game's process ("HWCEXT", [§6.2](#62-how-glide-finds-the-card-on-windows-xp)).
  The Voodoo 2 build needs no display driver: its PCI library maps the card
  through 3dfx's stock kernel helpers `fxgpio.sys` (`\\.\GpdDev`) and
  `fxptl.sys` (`\\.\MAPMEM`) from the Voodoo 2 Windows 2000 driver kit.
- **Layer 1 — the display driver.** Owns the card, the desktop, mode changes,
  DirectDraw and Direct3D, and answers Glide's escapes. We do not have a working
  one of our own yet ([§7](#7-layer-1--the-display-driver-tracks)).

### 3.2 How a frame gets from a game to the card

```mermaid
sequenceDiagram
    autonumber
    participant Game
    participant WGL as fxwgl.c (WGL entry)
    participant Mesa as Mesa core + TNL
    participant FX as fx* driver files
    participant Glide as glide3x.dll
    participant Card as Voodoo

    Game->>WGL: ChoosePixelFormat / DescribePixelFormat
    WGL->>FX: pfd_tablen → fxMesaSelectCurrentBoard → fxQueryHardware
    FX->>Glide: grGlideInit + FX_grSstQueryHardware (grGet, grSstSelect, grGetString) — once per process
    Game->>WGL: SetPixelFormat / wglCreateContext
    WGL->>FX: fxMesaCreateBestContext → fxMesaCreateContext
    FX->>Glide: grSstWinOpen(hWnd, res, 60 Hz, ABGR, lower-left, 2 buffers, aux)
    Glide->>Card: mode set + command FIFO setup
    loop every frame
        Game->>Mesa: glBegin/glVertex, glDrawElements, glTexImage2D …
        Mesa->>FX: flush → fxRunPipeline (validate state first)
        FX->>Mesa: _tnl_run_pipeline
        Mesa->>Mesa: transform (SSE asm), clip (x86 asm), light (C), fog, texgen
        Mesa->>FX: render stage
        FX->>FX: fxsetup.c turns GL state into Glide state (shadowed, sent only on change)
        FX->>FX: fxvb.c builds GrVertex structs (fx_pack_ub SSE colour pack)
        FX->>Glide: grDrawVertexArrayContiguous / grDrawVertexArray (batched)
        Glide->>Card: command FIFO packets
        Game->>WGL: SwapBuffers
        WGL->>FX: fxMesaSwapBuffers
        FX->>Glide: grBufferSwap(swapInterval)
    end
    Game->>WGL: wglDeleteContext
    WGL->>FX: fxMesaDestroyContext — Glide stays initialised (0.1.31)
```

---

## 4. What is in this directory

Tracked in git:

| Path | What it is |
|---|---|
| `README.md` | This page |
| `VERSION`, `.buildnum` | Version = `VERSION` (`0.1`) + `.` + `.buildnum` (now `61`). `build-mesafx-retail.sh` increments `.buildnum` on every build |
| `build-stack.sh` | Clones the two forks into `build/`, builds every Glide lane, applies `patches/mesafx-*.patch`, builds the ICD. [§8.2](#82-build-stacksh--every-glide-lane-and-the-icd) |
| `build-mesafx-retail.sh` | Rebuilds only the ICD, stamps the next `0.1.N` into `GL_VERSION` (`GL_RENDERER` until 0.1.82), links the retail Glide naming. [§8.3](#83-build-mesafx-retailsh--the-shipping-icd) |
| `patches/mesafx-voodoo2-icd.patch` | **All ICD work from 0.1.41 to 0.1.60** (the Voodoo 2 lane). Applied to the fork clone by `build-stack.sh`; it is not in any fork commit |
| `patches/h5-bringup-wip.patch` | Three h3 fixes ported to the h5 Glide tree. **Superseded** by fork `839143c` (2026-09-24) and applied by nothing (§16) |
| `tools/glideprobe.c` | Step-by-step Glide bring-up probe that survives a machine lock-up ([§11.3](#113-glideprobe--which-glide-call-hung-the-machine)) |
| `tools/glide2probe.c` | The Glide 2 API through `glide2x.dll` (on a V5: AmigaMerlin's translator over our glide3x), step by step, flushed. `--ue1` replays Unreal Gold's re-open (13:0 3+1 ABGR, then 8:0 2+1 inside `WM_KILLFOCUS`, as WinDrv's EndFullscreen does); logs every focus message; a watchdog dumps the stuck main thread's stack (`--timeout`, `--hard-timeout`); every switch paced by `vcr-kmd/tools/vcr_pace.h`. Header = the evidence |
| `tools/glide2stub.c`, `tools/glide2probe_wine.sh` | A fake `glide2x.dll` and a Wine run (local `retro-wine` image) that check glide2probe's harness off the box - never a driver |
| `deploy/deploy171.py` | Stages the ICD (and optionally our Voodoo 2 Glide) into Quake II's folder on `.171`, verifies each upload by md5, `--rollback` |
| `deploy/q2bench171.py` | Quake II timedemo A/B on `.171`, quiesced, median of runs 2..N, writes JSON to `deploy/bench-results/` (gitignored) |
| `deploy/q2bench.py` | Older Quake II timedemo runner (kills the game and deletes the log first, parses only the last session) |
| `deploy/gfxbench_voodoo3_baseline.csv` | A 30-frame `gfxbench` Glide sweep from the Voodoo 3 — proof the Glide path works, not a performance number ([§13](#13-benchmarks)) |
| `vcr-kmd/` | **Our XP kernel driver pair** (miniport `vcrmp.sys` + display `vcrdd.dll`) with its debug harness — [its README](vcr-kmd/README.md) |
| `vcr-disp/` | Our own display-driver skeleton ([§7.1](#71-vcr-disp--our-cooperative-display-driver-skeleton)) | — superseded by `vcr-kmd/`
| `vcr-disp-h5/` | Prebuilt vintage H5 display driver package used as a stopgap on the Voodoo 3 ([§7.3](#73-vcr-disp-h5--the-stopgap)) |
| `CHANGELOG.md` | ICD version-by-version log with measurements (0.1.1 → 0.1.61; 0.1.61 is a re-stamp) |
| `OPTIMIZATIONS.md` | Voodoo 3 optimization log (`.124`, July 2026) |
| `OPTIMIZATIONS-VOODOO2.md` | Voodoo 2 optimization log (`.171`, August 2026) — the most current working log |
| `OPTIMIZATION-RESEARCH.md` | Research notes behind the optimization choices |
| `REVIEW-FINDINGS.md` | A code review of the ICD and what came of each item |
| `DEBUGGING-NOTES.md` | The long-form debugging trail (ICD + Glide bring-up) |
| `RUNNING-GAMES.md` | The first per-game recipes (2026-07-16; historical) |
| `TOOLCHAIN-BOOTSTRAP.md` | Installing the mingw cross toolchain without root |
| `FORKS.md` | Fork provenance and licenses |

Not tracked (gitignored, created by the build scripts):

| Path | What it is |
|---|---|
| `build/retro3dfx-gl/` | Clone of [`voidsstr/retro3dfx-gl`](https://github.com/voidsstr/retro3dfx-gl) (MesaFX). Driver code in `src/mesa/drivers/glide/fx*.c` |
| `build/retro3dfx-glide/` | Clone of [`voidsstr/retro3dfx-glide`](https://github.com/voidsstr/retro3dfx-glide), branch `glide-devel-sezero` |
| `build/nasm-install/` | nasm 2.16.03, built from source when the host has none |
| `out/` | Build outputs ([§8.4](#84-build-outputs)) and `out/sdk/` (Glide 3 headers + import libraries) |

Elsewhere in the repo:

| Path | What it is |
|---|---|
| `../scripts/3dfx/` | **fxD3D** — our clean-room display driver + DirectDraw/Direct3D HAL + kernel Glide backend (`fxd3ddd.dll`), plus `gfxbench/` and `glide-sdk/` (headers, and the retail-spelling import library `libglide3x_retail.dll.a` the ICD linked until 2026-12-17 - now `glide-implib/`). `3dfxctl/` is the **3dfx Control Panel**: since 2026-09-28 it detects this stack (vcr-kmd answering `VCR_ESC_INFO`) and writes only what our Glide, ICD and kernel read, with no reboot - vsync, frame queue, refresh, dithering, filter, gamma, SLI/AA (experimental AA behind a confirmation that arms `Diag\SliAA`), texture compression (2.2.0: `RETROGL_TEXCOMPRESS`, default the game decides - Quake III, its desktop ioquake3 included, does not ask; read by ICD 0.1.89+, and the panel says which installed ICD - the system one or a game's own `retrogl.dll` - does not read it), the 2D switches, the desktop refresh - and keeps the vintage driver's rows for that lane (`3dfxctl/DEPLOY.md` has every setting with the source line that reads it). One thing there is **not** this stack: `build-glide.sh` (run by a plain `make`) is a second Glide build from **upstream** sezero/glide — none of our fork's fixes — that copies the h5 build to `scripts/3dfx/out/glide3x.dll`. Never deploy from `scripts/3dfx/out/`; use `make test` for the host tests |
| `../tests/native/test_fx_*.c`, `test_glide*.c` | Host regression tests for ICD and Glide fixes ([§12](#12-tests)) |
| `../tests/python/test_glide_artifact_naming.py`, `test_voodoo2_cvg_stack.py` | Build-pipeline regression tests |
| `../benchmarks/` | Per-run JSON of `driver-bench` runs through 2026-07-24 — this stack's `.124` runs **and** vintage-lane `.143` runs — plus quality screenshots (`README.md` method, `SUMMARY.md` Voodoo 3 summary to 0.1.22, `ingest.py` → SpecPicks). The Voodoo 2 lane's results are not here (§13.4) |
| `../.claude/skills/voodoo3-driver-dev/`, `driver-install/`, `driver-bench/` | The operating procedures for building, deploying and benchmarking this stack |
| `../docs/3dfx-d3d-hal-design.md`, `../docs/3dfx-gbkernel-design.md` | fxD3D and kernel-Glide design documents |
| `../scripts/voodoo2/` | Voodoo 2 platform tooling: `install_voodoo2.py` (detect `VEN_121A&DEV_0002` — never `VEN_1102&DEV_0002`, a SB Live!; force `fxgpio`/`fxptl`/`Ntremap` to Start=1), `fix_glide_games.py` (UE1 GlideDrv, nGlide swap), README (board identity, SLI rules) |
| `../docs/machines/192.168.1.171-NSC-5B996B81319.md` | The one proven box: its benchmarks and Voodoo 2 quirks |
| `../provisioning/ddk/` | `provision_ddk.py` / `build_driver.py` — build `fxd3ddd.dll` on a fleet box |
| `../scripts/benchmarks/v56k_bench.py`, `v56k_diag.py` | The V5 6000 campaign runner (refuses our h5 Glide) and its recorders |
| `screenshots/` | A Quake III menu frame from our ICD 0.1.19, recovered from git history (§14) |

---

## 5. Layer 3 — the OpenGL ICD (MesaFX fork)

### 5.1 What it is

A fork of **Mesa 6.2.2's Glide driver** (`src/mesa/drivers/glide/`), from
sezero's [MesaFX-6.2](https://github.com/sezero/MesaFX-6.2), forked at sezero's
last commit `fd191eb` (2023-02-02). Our changes sit on top as fork commits up to
`492a0d8` (0.1.33), then as `patches/mesafx-voodoo2-icd.patch` (0.1.41–0.1.60).

**It is not a real Windows ICD.** It is built with `FX=1`, which produces a
**drop-in `opengl32.dll`** that exports `gl*`, `wgl*` and the GDI pixel-format
functions itself; it has no `Drv*` entry points and is never registered under
`OpenGLDrivers`. A game uses it because it is loaded **by name**:

- as a game-local `opengl32.dll` — a DLL next to the exe wins over `system32`
  **unless `opengl32` is listed under `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\KnownDLLs`**.
  It was absent on `.124` (checked 2026-07-24), so game-local copies loaded
  there; on `.171` (2026-09-01) ioquake3 ignored a game-local `opengl32.dll` and
  FINDINGS records `opengl32` as a KnownDLL on that box. Read the key before
  relying on this route; or
- as `retrogl.dll`, named by the game's own driver cvar (`r_glDriver` in id
  Tech 3, `gl_driver` in Quake II).

The renderer string identifies every build:

```
Mesa Glide v0.62 Voodoo3 (tm) [voodoo-cleanroom 0.1.61]
Mesa Glide v0.62 Voodoo2 [voodoo-cleanroom 0.1.61]
```

Builds before the directory rename stamped `[retro3dfx 0.1.N]`. The "Mesa"
prefix is kept on purpose: QuakeWorld keys off it.

### 5.2 Source files

All in `build/retro3dfx-gl/src/mesa/drivers/glide/`.

| File | Responsibility |
|---|---|
| `fxwgl.c` | WGL and GDI entry points: the pixel-format table, `wglCreateContext`/`DeleteContext`/`MakeCurrent`, `wglGetProcAddress` (our table first, then Mesa's), gamma and swap-control WGL extensions, font bitmaps, the `DllMain` load marker |
| `fxapi.c` | Glide bring-up (`fxQueryHardware`), board selection, resolution choice, board open (`grSstWinOpen`/`Ext`), destroy, swap, `fxCloseHardware`; our default gamma, dither and swap settings |
| `fxdd.c` | Mesa driver hooks: clear, bitmap, read/draw pixels, `GetString` (renderer and extension string), context init (texture limits, pending buffers, pipeline), the extension list, the "can the hardware do this?" check |
| `fxtris.c` | Primitive rasterization tables, clipped-polygon path, software fallbacks, `fxRunPipeline`; our batched submission (0.1.3) |
| `fxvb.c`, `fxvbtmp.h` | Build Glide `GrVertex` structs from Mesa's vertex buffers; `fx_pack_ub` colour packing (0.1.2) |
| `fxsetup.c`, `fxsetup.h` | GL state → Glide state: texture, combiners, blend, depth, stencil, fog; our shadow cache (0.1.5, 0.1.52); `FX_PROFILE` counters; Voodoo 4/5 combiner paths in `fxsetup.h` |
| `fxddtex.c` | Texture formats, `TexImage`/`SubImage`, `TexEnv` (applies `GL_TEXTURE_LOD_BIAS_EXT`), palettes |
| `fxtexman.c` | Texture memory manager: per-TMU allocator, least-recently-used eviction, split and both-TMU placement, unified texture memory on Voodoo 4/5 |
| `fxddspan.c` | Span functions for the software fallbacks (frame buffer, Z16/Z24, stencil) |
| `fxglidew.c/h` | Glide wrappers: board type from `GR_HARDWARE`, capability flags from `GR_EXTENSION` |
| `fxg.c/h` | Optional Glide call tracer (`FX_TRAP_GLIDE`, compile-time) and resolution of Glide extension functions |
| `fxwindow.c` | Ours: windowed Glide through DirectDraw (opt-in, unfinished) |
| `fxrlog.h` | Ours: the crash-safe `C:\retrogl.log` tracer |
| `fxdrv.h` | `fxMesaContext` and driver-wide declarations (`rendererString[96]` since 0.1.5; the widening `sed` in `build-mesafx-retail.sh` is a no-op leftover) |
| `fxopengl.def`, `fx.rc` | Export list and version resource |

`patches/mesafx-voodoo2-icd.patch` also edits files outside the driver: both
`Makefile.mgw`s (`TUNE`, `-static-libgcc`), `main/extensions.c` and
`main/mtypes.h` (the `SGIS_multitexture` flag), `tnl/t_vtx_api.c` (the `fxp_*`
`FX_PROFILE` counters — see I9) and `tnl/t_context.c` (a comment on
`MESA_CODEGEN` only). Anyone
re-basing the patch must carry those too.

### 5.3 Pixel formats

| # | Colour | Buffers | Depth | Stencil | Alpha | Offered on |
|---|---|---|---|---|---|---|
| 1 | RGB565 | single | 16 | – | – | all |
| 2 | RGB565 | double | 16 | – | – | all |
| 3 | ARGB1555 | single | 16 | – | 1-bit | all (ours; upstream offered only 1–2 below Voodoo 4) |
| 4 | ARGB1555 | double | 16 | – | 1-bit | all (ours) |
| 5 | ARGB8888 | single | 24 | 8 | 8 | Voodoo 4/5 only |
| 6 | ARGB8888 | double | 24 | 8 | 8 | Voodoo 4/5 only |

A 24/32-bit request becomes 32-bit on Voodoo 4/5 and 16-bit on everything
older, whatever the display's depth. Quake II asks every ICD for 24-bit colour,
and its `gl_bitdepth` only sets the display depth, so it renders 32-bit on a
Voodoo 4/5 even at `gl_bitdepth 16`. Since 0.1.90, `RETROGL_COLOR16=1` (opt-in)
matches that request as 16-bit when the display is 16 bpp or less: format 2,
RGB565 with a 16-bit Z, as the period ICDs did ([CHANGELOG](CHANGELOG.md)).
**Known bug:** formats 3–4 are chosen for apps that ask for alpha, but on
a Voodoo 2 or Voodoo 3 (any board without Glide's PIXEXT extension) the board
can only be opened as RGB565, so context creation then fails ([§16](#16-known-bugs-and-open-issues)).

### 5.4 Extensions

| Extension | When advertised |
|---|---|
| `EXT_secondary_color`, `ARB_point_sprite`, `EXT_texture_lod_bias`, `EXT_blend_func_separate`, `EXT_texture_env_add`, `EXT_stencil_wrap`, `EXT_multi_draw_arrays`, `IBM_multimode_draw_arrays`, `ARB_vertex_buffer_object` | always |
| `WGL_3DFX_gamma_control`, `WGL_EXT_swap_control`, `WGL_EXT/ARB_extensions_string` | always (appended to the string) |
| `EXT_paletted_texture`, `EXT_shared_texture_palette` | default on; `FX_NO_PALETTED_TEXTURE` hides them |
| `ARB_multitexture` | two TMUs and no `FX_NO_MULTITEXTURE` |
| `EXT_point_parameters` | **off since 0.1.44** (not accelerated; withdrawing it gave +12.2% on the Voodoo 2); `FX_POINT_PARAMS` restores it |
| `SGIS_multitexture` | off; `FX_SGIS_MULTITEXTURE` opts in (0.1.41), only where `ARB_multitexture` is advertised (two TMUs, no `FX_NO_MULTITEXTURE`) |
| `ARB/EXT_texture_env_combine` | **only with Glide's COMBINE extension, i.e. Voodoo 4/5.** Never on a Voodoo 3 — lightmap/overbright games render dark there ([§16](#16-known-bugs-and-open-issues)) |
| `EXT_blend_subtract`, `EXT_blend_equation_separate` | Voodoo 4/5 (PIXEXT) |
| `ARB_texture_compression`, `3DFX_texture_compression_FXT1`, `EXT_texture_compression_s3tc`, `S3_s3tc`, `NV_blend_square` | Voodoo 4/5 |
| `SGIS_generate_mipmap` | older than Voodoo 4 (Voodoo 2, Voodoo 3) |
| `ARB_texture_mirrored_repeat` | Glide reports TEXMIRROR (the cvg, h3 and h5 lanes all do) |
| `EXT_fog_coord` | Voodoo 2 and later |
| `ARB/NV_vertex_program` | only with `MESA_FX_ALLOW_VP` |

### 5.5 What differs per card

| | Voodoo 2 (`cvg`) | Voodoo 3 (`h3`) | Voodoo 4/5 (`h5`, Napalm) |
|---|---|---|---|
| Colour depth | 16-bit | 16-bit | 16 or 32-bit |
| Board open | `grSstWinOpen`, RGB565 | `grSstWinOpen`, RGB565 | `grSstWinOpenExt` with a pixel format that encodes AA |
| TMUs | 2 (ARB_multitexture) | 2 | 2 per chip — Glide reports `GR_NUM_TMU=2` on Napalm (1 only on a 4 MB board or with `FX_GLIDE_NUM_TMU=1`), so ARB_multitexture is advertised |
| Colour order | BGR | RGB | RGB |
| Texture size limit | queried (`GR_MAX_TEXTURE_SIZE`, 256) | queried (256) | queried (2048) |
| Multi-chip | Voodoo 2 SLI appends " SLI" to the renderer string | – | `SSTH3_SLI_AA_CONFIGURATION` × chip count selects SLI/AA and the pixel format; no " SLI" suffix |

### 5.6 Windowed Glide (opt-in, unfinished)

`FX_WINDOWED=1` (or `MESA_GLX_FX=w…`) renders into DirectDraw surfaces through
Glide's `grSurface*Ext` functions and blits to the window on each swap
(`fxwindow.c`, 0.1.23–0.1.30, for GoldSrc/Counter-Strike). All surfaces must be
created **before** the rendering surface is set, or it faults. The path is
incomplete — `grSurfaceSetAux` faulted, the back buffer is always 565, the swap
interval is ignored — and Counter-Strike ended up running fullscreen instead.
It is off by default and falls back to fullscreen if it fails.

---

## 6. Layer 2 — Glide (3dfx GPL fork)

### 6.1 The lanes

3dfx's tree has one Glide per chip family. We build five of them:

| Output | Tree | Chip family | Talks to the card through |
|---|---|---|---|
| `glide3x_h3.dll` (= `glide3x.dll`) | `glide3x/h3` | Banshee / Voodoo 3 ("Avenger") | the display driver (HWCEXT escapes) |
| `glide3x_h5.dll` | `glide3x/h5` | Voodoo 4 / 5 ("Napalm", VSA-100) | the display driver (HWCEXT escapes) |
| `glide3x_cvg.dll` | `glide3x/cvg` | Voodoo 2 | `swlibs/newpci/pcilib` (`fxnt.c`), through the stock 3dfx Voodoo 2 kernel services `fxgpio.sys` (`\\.\GpdDev`) and `fxptl.sys` (`\\.\MAPMEM`) — the Windows 2000 1.02.00 package must be installed, with `fxgpio`, `fxptl` and `Ntremap` at Start=1 (the INF's Start=2 fails silently; `../scripts/voodoo2/install_voodoo2.py`) |
| `glide2x.dll` | `glide2x/h3` (`H4=1`) | Banshee / Voodoo 3, Glide 2 API | the display driver |
| `glide2x_cvg.dll` | `glide2x/cvg` | Voodoo 2, Glide 2 API | same as `glide3x_cvg` |

`sst1` (Voodoo Graphics / Rush) exists in the tree and is not built. Every DLL
exports **all four symbol spellings** of each function — `grFoo`, `grFoo@N`,
`_grFoo@N` and `_grFoo` — so it can be loaded by our ICD, by retail MSVC-built
games that import `_grFoo@N` (Unreal's GlideDrv, Carmageddon 2), and by anything
else ([§8.2](#82-build-stacksh--every-glide-lane-and-the-icd)).

> **h3 and h5 export exactly the same names.** That is why dropping the h5 DLL
> in as `glide3x.dll` on a Voodoo 3 "works" at load time and then hangs in
> `grGlideInit` — the 2026-07-25 naming trap. `out/glide3x.dll` is always the
> h3 build now, enforced by `../tests/python/test_glide_artifact_naming.py`.

### 6.2 How Glide finds the card on Windows XP

On XP the h3 and h5 builds never touch PCI. Everything goes through
`ExtEscape` calls to the display driver ("HWCEXT", defined in
`minihwc/hwcext.h`). Escape codes: `0x3df3`, `0xfd3` (old), and `0x13df3`
(the XP-legal code).

```mermaid
sequenceDiagram
    autonumber
    participant App as Game / ICD
    participant G as glide3x (minihwc.c)
    participant D as Display driver (3dfxvs / 3dfxv3d)
    participant K as Miniport / kernel

    App->>G: grGlideInit
    G->>G: _GlideInitEnvironment → _grSstDetectResources
    G->>D: EnumDisplayMonitors + ExtEscape GETDEVICECONFIG
    Note right of G: h3 tries 0x3df3, 0xfd3, 0x13df3<br/>h5 tries only 0x3df3, 0xfd3
    D-->>G: vendor 0x121A, device, fbRam, chipRev, numChips (1–4)
    G->>D: GETLINEARADDR {board, process id}
    D->>K: map registers + frame buffer into this process
    D-->>G: numBaseAddrs, baseAddresses[]
    Note over G,D: h3 fix 2387787 (2026-07-22): a zero base is a failure, not a pointer.<br/>The h5 port is only an uncommitted edit in the local clone
    alt more than one chip (Voodoo 5)
        G->>D: GET_SLAVE_REGS for chips 1..n-1
    end
    App->>G: grSstWinOpen
    G->>D: HWCSETEXCLUSIVE, VIDTIMING
    G->>D: SLI_AA_REQUEST (h5, multi-chip)
    G->>D: CONTEXT_DWORD_NT (lost-context flag)
    G->>K: command FIFO live — rendering starts
```

What Glide needs from any display driver, ours included:

- answer **GETDEVICECONFIG** with vendor `0x121A`;
- return **non-zero bases mapped into the calling process** from **GETLINEARADDR**;
- answer **HWCSETEXCLUSIVE** with `resStatus` 1 — both lanes treat a failure as fatal in `grSstWinOpen`;
- on multi-chip boards, answer **GET_SLAVE_REGS** and **SLI_AA_REQUEST**, and on h5 **PCI_OP** (per-chip PCI config read/write, used for AA/SLI setup);
- optionally **CONTEXT_DWORD_NT** (both lanes fall back to a dummy flag) and **VIDTIMING** (a failure is ignored).

Both the h3 and h5 Win32 paths also send `LINEAR_MAP_OFFSET`, `FIFOINFO`, `EXECUTEFIFO`,
`GETAGPINFO`, `SHARE_CONTEXT_DWORD` and `UNMAP_MEMORY`; some are tolerated if
refused — check each one before relying on a driver that refuses it.

The request is `{contextID, which, optData}` and the result is
`{resStatus, optData}`. Our own `vcr-disp` currently gets this layout wrong
([§7.1](#71-vcr-disp--our-cooperative-display-driver-skeleton)).

**Order matters on the vintage H5 driver:** its `hwcAllocContext` creates the
per-process state without mapping memory, so the h3 lane sends one
`GETLINEARADDR` **before** `ALLOCCONTEXT` (fix `8b6eb5f`, 2026-07-22; base0 went
from `0` to `0x07090000` on `.124`). The h5 lane sends no `ALLOCCONTEXT` during
init, so it does not need that step.

### 6.3 Multi-chip, SLI and anti-aliasing (h5 only)

Glide — not the display driver — reads the topology from
`SSTH3_SLI_AA_CONFIGURATION` (`gpci.c`) and then asks the driver to program it
with `SLI_AA_REQUEST`:

| Value | 3dfx's label | What the code actually does (`gpci.c`, `gsst.c`) |
|---|---|---|
| 0 | force single chip | single chip |
| 1 | single chip, 2× AA | single chip, 2 samples |
| 2 | 2-way SLI enabled, AA disabled | **Glide's default when the value is unset** — all chips in SLI, no AA |
| 3 / 4 | 2× / 4× AA (2-chip) | 2 / 4 samples |
| 5 | 4-way SLI (4-chip) | falls through to the default: all chips SLI |
| 6 | 4-way SLI + 2× AA | **same as 3** (2 samples) → on a 4-chip board, 2-way SLI + 2× AA. 4-way SLI + 2× only with `FX_GLIDE_FORCE_OLD_AA`, which the source marks "doesn't work yet" |
| 7 | 2-way SLI + 4× AA | **same as 4** (4 samples) → on a 4-chip board, 4× AA with **no** SLI (1 sample per chip) |
| 8 | 8× AA, no SLI | 8 samples (2 per chip on a 4-chip board) |

`FX_GLIDE_AA_SAMPLE` and `FX_GLIDE_NUM_CHIPS` override the value. **The ICD
reads the same variable** (through Glide's own reader, default 0, `fxapi.c`
~459) to choose its pixel format. Unset, both layers end up with all chips in
SLI and no AA. They disagree for explicit values the ICD's per-chip-count
switch does not map — for example 1 on a 2- or 4-chip board, 3 or 4 on a
4-chip board, 5–8 on a 2-chip board — where the ICD asks for a non-AA format
while Glide turns AA on. **None of the multi-chip path has
worked in our build yet** — see the h5 bugs in [§16](#16-known-bugs-and-open-issues).

### 6.4 Where Glide reads its settings

The process environment first, then the registry (HKCU, then HKLM):

| Lane | Registry key |
|---|---|
| h5 on XP | `HKLM\SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide`, or `...\banshee\Device0\glide` if there is no `3dfxvs` service |
| h3 on XP | `HKLM\SYSTEM\CurrentControlSet\Services\3Dfx\Device0\glide` |
| cvg | environment first, then `HKLM\Software\3Dfx Interactive\Voodoo2\Glide`, then `HKLM\Software\3Dfx Interactive\Voodoo2` (REG_SZ or REG_DWORD; HKLM only) |

**AmigaMerlin's settings do not reach our Glide.** AmigaMerlin 3.1-R11 and its
3dfx Tools panel keep Glide settings under the display-class instance key,
`HKLM\SYSTEM\CurrentControlSet\Control\Class\{4D36E968-E325-11CE-BFC1-08002BE10318}\NNNN\Settings\Glide`
(with `Single/Dual/QuadChipAASLI` subkeys). Our h5 Glide never reads that key,
so a topology chosen in AmigaMerlin's panel — or written there by the V5
campaign's `v56k_bench.py` — reaches our Glide only through the environment
(`v56k_bench.py` sets both).

---

## 7. Layer 1 — the display driver tracks

Every Voodoo we build for except the Voodoo 2 needs a display driver (the
Voodoo Graphics, `sst1`, is also a pass-through card but is not built), and we
do not yet have a working one of our own. Three things live in this layer:

```mermaid
flowchart TB
    classDef done fill:#1f6f43,stroke:#0d3b22,color:#ffffff
    classDef open fill:#7a2330,stroke:#3d1118,color:#ffffff
    classDef stop fill:#8a6d1c,stroke:#4d3c0f,color:#ffffff

    subgraph FX["fxD3D — scripts/3dfx · the primary track"]
        direction LR
        M1["M1–M3<br/>gfxbench, host D3D → Glide core,<br/>GDI chassis + first link"]:::done
        M4a["M4a / M4b<br/>real DX7 DP2 parser ·<br/>kernel Glide backend"]:::done
        M4c["M4c-1 / M4c-2<br/>backend attach + FXDBG ladder ·<br/>DirectDraw surface/present"]:::done
        M4d["M4d<br/>first boot on silicon"]:::open
        M5["M5<br/>games"]:::open
        M1 --> M4a --> M4c --> M4d --> M5
    end
    subgraph VCR["vcr-disp — voodoo-cleanroom/vcr-disp"]
        direction LR
        E["escape server<br/>wrong request layout"]:::open
        B["BAR mapper<br/>DDK only"]:::open
        C["GDI chassis, mode set, miniport — missing<br/>INF broken"]:::open
        E ~~~ B ~~~ C
    end
    subgraph H5["vcr-disp-h5 — borrowed stopgap"]
        direction LR
        P["prebuilt vintage H5 3dfxv3d.dll<br/>Voodoo 3 INF only, pre-BSOD-fix build"]:::stop
    end
    FX ~~~ VCR ~~~ H5
```

### 7.1 `vcr-disp` — our cooperative display-driver skeleton

The idea: a display driver of our own whose main job is to **answer Glide's
HWCEXT escapes**, so our unmodified Glide can drive the card while Windows keeps
the desktop through us. Modelled on the open Device3Dfx (Linux), RISCyVoodoo
(NT) and vmdisp9x — read for structure, not copied.

What exists (2026-09-23):

| File | Contents |
|---|---|
| `vcr_hwcext.h` | The escape contract: codes `0x3df3`/`0xfd3`/`0x13df3`, opcodes, device IDs `0003`/`0005`/`0009` |
| `disp_escape.c` | `r3dfx_escape_dispatch()` — answers GETDRIVERVERSION, GETDEVICECONFIG, GETLINEARADDR, ALLOCCONTEXT, exclusive/restore and context queries; everything else fails. `DrvEscape` wrapper under `HAVE_DDK` |
| `disp_hw.c` | Under `HAVE_DDK`: reads BAR0/BAR1, maps BAR0 with `MmMapIoSpace`, maps both into the caller through `\Device\PhysicalMemory` + `ZwMapViewOfSection`. Hard-codes Voodoo 3 values (16 MB) |
| `SOURCES`, `disp.def`, `vcr-disp.inf` | DDK build file, export list (`DrvEnableDriver`), INF binding `DEV_0005`/`DEV_0009` |

What is wrong or missing — it **cannot compile and would not work if it did**:

1. **The request/response layout does not match Glide's** (`{contextID, which, optData}` in, `{resStatus, optData}` out). It reads `contextID` as the opcode and writes results with no `resStatus`.
2. It **does not answer** `LINEAR_MAP_OFFSET` or `FIFOINFO`, which Glide sends.
3. `SOURCES` lists `disp_enable.c` and `disp_modeset.c`, **which do not exist**; `disp.def` exports a `DrvEnableDriver` that is not written; function names between the two `.c` files do not match; `PDEV_context` is defined nowhere.
4. A GDI display DLL may import only `win32k.sys`, but `disp_hw.c` calls `Zw*`/`MmMapIoSpace` — that code belongs in a miniport, which does not exist.
5. The INF copies a `retro3dfx-mp.sys` that does not exist and has no `InstalledDisplayDrivers`.
6. No test covers any of it.

`../scripts/3dfx/driver/nt/chassis.c` already has a clean-room GDI chassis that
could be reused here. It is DDK-only and links into `fxd3ddd.dll`, but no host
test builds it (fxD3D's pure-logic parts are host-tested), and it has never
become the active driver: the one deploy on `.124` (2026-07-24) could not tell
"did not load" from "loaded and failed init".

### 7.2 fxD3D (`../scripts/3dfx/`) — the fuller clean-room display driver

`fxd3ddd.dll` is a real DirectX 6/7 **Direct3D + DirectDraw HAL** with a
**kernel-mode Glide backend** (it programs the card from the display driver
itself, no HWCEXT, no user-mode Glide). Milestones M1 to M4c-2 are done and
host-tested; it links (~45 KB). It has **never run on a card**: one deploy attempt on `.124` (2026-07-24)
never became the active driver (M4d not done),
and its register backend (`gbkernel.c`, `hw/h3hw.h`) is **Voodoo 3 only** —
there is no Voodoo 3 in the fleet now and no H5 backend, so M4d currently has
no hardware to run on.

- Build: every recorded build came from the dev-host Wine harness `clfxd3d.bat`, which **no longer exists**. To recreate it: put the harness back in `$RETRO3DFX_TC/prefix/drive_c/` (default `~/retro3dfx-toolchain`); the Windows 2000 DDK is still at `$RETRO3DFX_TC/devtools/w2kddk`, and the DX7 DDK must be installed into `devtools/dx7ddk` from the share's `3dfx-build-toolchain/downloads/dx7ddk.exe`. A fleet-box route (`provisioning/ddk/build_driver.py` → `build_fxd3d.bat`) is scripted but has never been used — its DDK package (`winddk-3790.zip`) is not staged on the share. It must be a NATIVE-subsystem image importing only `WIN32K.SYS`; never cross-build it with mingw.
- Host tests: `make -C ../scripts/3dfx test` (DP2 parser, D3D→Glide translation, kernel-backend packet/layout/state/FIFO/surface logic). Note this target also rebuilds a tracked test binary and cross-builds `fxdbg.exe`.
- Load selector: `InstalledDisplayDrivers` under the **active PnP Display-class instance key** (`...\Control\Class\{4D36E968-E325-11CE-BFC1-08002BE10318}\NNNN`). Editing `Services\...\Device0` or `Control\Video` does nothing.
- On-card bring-up tool: `fxdbg` escapes `FXDBG_PROBE/CLEAR/TRI/TEX/READBACK`. **Known bug:** `FXDBG_TEX` is `0x3DF3`, the same code as Glide's HWCEXT escape ([§16](#16-known-bugs-and-open-issues)).
- Design: [`../docs/3dfx-d3d-hal-design.md`](../docs/3dfx-d3d-hal-design.md), [`../docs/3dfx-gbkernel-design.md`](../docs/3dfx-gbkernel-design.md), [`../scripts/3dfx/README.md`](../scripts/3dfx/README.md).

### 7.3 `vcr-disp-h5` — the stopgap

A prebuilt **vintage** H5 display-driver package, kept here so the Voodoo 3
stack could be deployed from one place: `3dfxv3d.dll` (display, WFP-safe
rename), `3dfxv3m.sys` (miniport), `voodoo3-wfp.inf`, `updrv.exe`
(byte-identical to `retro-3dfx/toolchain-3dfx/dist/3dfx-voodoo3-wfp-20260722/`).
It is **not clean-room code**, its INF binds **only the Voodoo 3** (`DEV_0005`),
and its source is not vendored here (the `src/` directory the old README
mentioned is gitignored and absent). Rebuild it in `retro-3dfx`.

---

## 8. Building

### 8.1 Prerequisites

- Linux host with the **mingw cross toolchain** `i686-w64-mingw32-gcc` (gcc 13)
  and a host `gcc`. No root? [`TOOLCHAIN-BOOTSTRAP.md`](TOOLCHAIN-BOOTSTRAP.md)
  installs it under `$HOME/toolchain-mingw` with `apt-get download` + `dpkg -x`.
- `nasm` — built automatically (2.16.03) if missing.
- `git`, network access to GitHub for the first clone.
- The ICD's glide3x import library `glide-implib/libglide3x_h5_icd.dll.a` (tracked), generated
  from the export table of our own h5 `glide3x.dll` by `glide-implib/mkimplib.py` (it writes the
  `.def` beside it; `mkimplib.py --check --dll <a new h5 build>` says whether it is still current).
  Until 2026-12-17 the ICD linked `../scripts/3dfx/glide-sdk/lib/libglide3x_retail.dll.a` instead
  (`cd534f6e`, no generating script; it is the upstream sezero h3 build's def run through
  `dlltool -U`). Both carry the same 196 `_grFoo`/`_grFoo@N` names; an ICD built against either
  imports the same 190 names, and only the 67 glide3x import hints differ
  (`../tests/python/test_icd_glide_implib.py`).

### 8.2 `build-stack.sh` — every Glide lane and the ICD

```bash
cd voodoo-cleanroom
./build-stack.sh               # default work dir ./build, outputs in ./out
./build-stack.sh --debug       # glide3x lanes with GDBG debug logging (§11.4)
./build-stack.sh --h5-only     # only out/glide3x_h5.dll + out/glide3x_h5_x86.dll (same H5ARGS), then stop
```

`--h5-only` (2026-12-16) is for the asm-vs-C A/B on the V5 6000: both h5
variants from one checkout, with their import libs and the SDK headers, and no
h3/cvg/glide2x lane, no MesaFX build and no `retro3dfx-gl` clone. The asm
variant assembles with `nasm`: `<workdir>/nasm-install/` when present, else the
one on `PATH`, else 2.16.03 is downloaded and built there. Each link's image base comes from a
hash of its OUTPUT PATH (`--enable-auto-image-base`), so two checkouts never
give the same md5 for the same code: compare builds with
`tools/glide_dll_check.py --same-code <ref>`, which relocates one onto the
other's base first.

```mermaid
flowchart TD
    classDef step fill:#2d4f7c,stroke:#16273e,color:#ffffff
    classDef out fill:#1f6f43,stroke:#0d3b22,color:#ffffff
    classDef warn fill:#7a2330,stroke:#3d1118,color:#ffffff

    A["check i686-w64-mingw32-gcc<br/>build nasm 2.16.03 if missing"]:::step
    B["clone retro3dfx-glide + retro3dfx-gl if absent<br/>(never fetches — builds what is checked out)"]:::step
    C["link swlibs, apply P6FENCE fix"]:::step
    D["glide3x h5 → dual_abi_relink"]:::step
    E["glide3x h3 → dual_abi_relink"]:::step
    F["glide3x cvg (+ pcilib) → dual_abi_relink"]:::step
    G["glide2x h3 · glide2x cvg → dual_abi_relink2"]:::step
    H["apply patches/mesafx-*.patch<br/>copy SDK, make FX=1 X86=1 CPU=pentium3"]:::step
    O1["out/glide3x_h5.dll — DO NOT SHIP<br/>out/sdk/lib/libglide3x.dll.a (h5 import lib)"]:::warn
    O2["out/glide3x_h3.dll → copied to out/glide3x.dll"]:::out
    O3["out/glide3x_cvg.dll"]:::out
    O4["out/glide2x.dll · out/glide2x_cvg.dll"]:::out
    O5["out/opengl32.dll"]:::out

    A --> B --> C --> D --> E --> F --> G --> H
    D --> O1
    E --> O2
    F --> O3
    G --> O4
    H --> O5
```

What each step does, and the traps it encodes:

- **Dual-ABI relink** (`dual_abi_relink`, 2026-07-21). `build-stack.sh`'s
  `LDFLAGS` override (`-Wl,--add-stdcall-alias`) gives each function two names
  (`grFoo`, `grFoo@N`). The relink adds `_grFoo@N` (and the
  linker's `_grFoo` alias) — the names MSVC-built games and the retail ICD ABI
  import — and relinks every object with **`-static-libgcc`**, because the
  retro boxes have no `libgcc_s_dw2-1.dll` (Glide lanes since 0.1.60, ICD since
  0.1.52).
- **Compiler flags**: `-O2 -ffast-math -march=pentium3 -mtune=pentium3 -mfpmath=sse`
  for the glide3x h3/h5 lanes and the `build-stack.sh` ICD; `-mtune=pentium4`
  for both cvg lanes (glide2x cvg gets them through `CPU=`, since the glide2x
  Makefiles have no `OPTFLAGS`) and for the retail ICD. **Exception:**
  `glide2x.dll` (h3) is handed an `OPTFLAGS=` it ignores, so it builds with the
  stock `-O2 -ffast-math -mtune=pentium` and has **no SSE** — the only Glide/ICD DLL
  in `out/` that would run on an SSE-less CPU (`glideprobe.exe` has none either) (a latent slip at
  `build-stack.sh:182`). **Everything else needs SSE**: it faults (`c000001d`)
  on an SSE-less CPU such as a K7 "Thunderbird"/K75, and lowering `-mfpmath`
  alone does not remove SSE — `-march` must be lowered too
  (`../tests/python/test_voodoo2_cvg_stack.py`).
- **The cvg relink must include the `pcilib` objects**, or it emits no DLL.
- **No header dependency tracking** in the Glide Makefiles: after editing a
  header, delete the `.o` files or the change does not reach the DLL.
- **It never fetches or checks out.** An existing clone is built as it stands,
  uncommitted edits included — which is how the h5 `hwcMapBoard` guard reached
  `out/glide3x_h5.dll` (2026-09-12) while it was still an uncommitted hand edit;
  it has been committed since 2026-09-24 (fork `839143c`, H3 in §16).
- **The ICD step does not `make clean`.** On 2026-09-12 nothing had changed, so
  it re-copied the previous retail-ABI build: today `out/opengl32.dll` is
  byte-identical to `out/opengl32_retail.dll` (md5 `bcf0b1bd…`). Because every one
  of our Glide lanes exports all four spellings, either ICD link works with any of
  our Glides; only the retail-ABI link (`opengl32_retail.dll`) also binds
  retail/AmigaMerlin Glide, which exports only `_grFoo@N`.
- **Failures that look like success:** a failed MesaFX `make` prints "MesaFX
  build needs iteration" and the script still exits 0 with the previous
  `out/opengl32.dll` in place; a `patches/mesafx-*.patch` that no longer applies
  is skipped as "already applied (or does not fit)"; and the fork tracks build
  products (`.o` files, `lib/opengl32.dll` from 0.1.33), so the clone always
  looks dirty and a stale `lib/opengl32.dll` can be copied.
- Logs: `/tmp/mesa_build.log`, `/tmp/dual_abi_relink*.log`.

### 8.3 `build-mesafx-retail.sh` — the shipping ICD

```bash
./build-stack.sh               # once: SDK headers + patched fork
./build-mesafx-retail.sh       # → out/opengl32_retail.dll, next 0.1.N
```

1. Checks the cross compiler, the glide3x import library (`glide-implib/`) and `out/sdk/include`.
2. Clones `retro3dfx-gl` if missing (it does **not** apply the patches — run
   `build-stack.sh` first).
3. Copies the SDK headers and `glide-implib/libglide3x_h5_icd.dll.a` (made from our
   h5 glide3x's exports, retail `_grFoo@N` lookup names) into the fork.
4. Bumps `.buildnum` and refreshes `[voodoo-cleanroom 0.1.N]` in `fxdd.c`'s
   `rgl_build_tag`, which `GL_VERSION` reports (aborts if the injection fails,
   or if a tag is left in `fxapi.c`'s renderer string - since 0.1.83 that string
   is the same for every build, because id Tech 3 and Torque reset their
   graphics whenever it changes).
5. `make clean` then `make -f Makefile.mgw FX=1 X86=1 CPU=pentium3 TUNE=pentium4`.
6. Copies the result to `out/opengl32_retail.dll`, `out/opengl32_retail_v0.1.N.dll`
   and `out/opengl32_retail.dll.ver`.
7. Checks with `objdump -p` that `_grBufferSwap@4` is imported — **but only
   warns**: the outputs are already overwritten and the script exits 0. Step 4
   bumps `.buildnum` before building, so a failed build still burns a number.

Effective flags: `-Wall -O2 -ffast-math -march=pentium3 -mtune=pentium4 -mfpmath=sse
-DNDEBUG -DBUILD_GL32 -D_OPENGL32_ -DFX -DUSE_X86_ASM -DUSE_MMX_ASM -DUSE_SSE_ASM
-DUSE_3DNOW_ASM -I<glide3>/include`, linked `-shared -static-libgcc
-Wl,--no-undefined -Wl,--enable-auto-image-base -Wl,--kill-at
-Wl,-enable-stdcall-fixup` with `drivers/glide/fxopengl.def`, against `gdi32`
and `glide3x`.

**Always check the artifact, not the flags:**

```bash
i686-w64-mingw32-objdump -p out/opengl32_retail.dll | grep "DLL Name"
#   glide3x.dll  GDI32.dll  KERNEL32.dll  msvcrt.dll  USER32.dll   <- nothing else
strings -a out/opengl32_retail.dll | grep voodoo-cleanroom
#   Mesa %s v0.62 %s%s [voodoo-cleanroom 0.1.61]
```

A stray `libgcc_s_dw2-1.dll` import — like a Glide symbol-naming mismatch —
makes `LoadLibrary` fail on a retro box, and nothing names the missing piece.
The symptom depends on how the game loads the ICD, not on the cause: through
`gl_driver`, Quake II reports only `could not load "retrogl"` (CHANGELOG 0.1.52);
a game that goes through the system `opengl32` silently falls back to another
renderer (Microsoft's "Direct3D GL 1.1", or the registered ICD).

### 8.4 Build outputs

Current contents of `out/` (built on the dev host; md5 prefixes let you check a
deployed copy):

| File | Size | Built | md5 | What it is |
|---|---|---|---|---|
| `opengl32_retail.dll` | 2,757,140 | 2026-09-04 | `bcf0b1bd` | **The ICD, 0.1.61** — deploy this one |
| `opengl32_retail_v0.1.61.dll` | 2,757,140 | 2026-09-04 | `bcf0b1bd` | versioned copy for rollback |
| `opengl32_retail.dll.ver` | 7 | 2026-09-04 | `a6ce0091` | version sidecar, contains `0.1.61` |
| `opengl32.dll` | 2,757,140 | 2026-09-12 | `bcf0b1bd` | same bytes (see §8.2) |
| `glide3x.dll` | 855,150 | 2026-09-12 | `218d52ce` | = `glide3x_h3.dll` |
| `glide3x_h3.dll` | 855,150 | 2026-09-12 | `218d52ce` | Voodoo 3 Glide 3 — not yet run on hardware since this rebuild |
| `glide3x_h5.dll` | 989,027 | 2026-09-12 | `1f1473bd` | Voodoo 4/5 — **do not ship** |
| `glide3x_cvg.dll` | 845,530 | 2026-09-12 | `19eab086` | Voodoo 2 Glide 3 (adds `grTexDownloadTableExt`) |
| `glide2x.dll` | 798,501 | 2026-09-12 | `d9507504` | Voodoo 3 Glide 2 |
| `glide2x_cvg.dll` | 831,246 | 2026-09-12 | `234d4015` | Voodoo 2 Glide 2 |
| `glideprobe.exe` | 444,819 | 2026-09-12 | `854b6da9` | built by hand, see §11.3 |
| `sdk/include/*.h`, `sdk/lib/libglide3x.dll.a`, `libglide3x_cvg.dll.a` | | 2026-09-12 | | Glide 3 SDK (headers from the h5 tree; the h5 import library — h3 and h5 export identical names; cvg adds `grTexDownloadTableExt`, which is why `libglide3x_cvg.dll.a` exists) |

The Glide DLLs keep their symbol tables (release builds, not stripped), which
is why they are ~800 KB.

---

## 9. Configuration reference

### 9.1 ICD environment variables

The ICD reads the process environment. Values marked "(Glide)" are read through
Glide's `grGetRegistryOrEnvironmentStringExt`, so they can also live in the
Glide registry key (§6.4).

| Variable | Default | Effect |
|---|---|---|
| `FX_GLIDE_SWAPINTERVAL` | `0` | Swap interval passed to `grBufferSwap`, read with the ICD's own C runtime (0.1.6) so that unset means 0 rather than Glide's vsync-on default. **No effect over retail/AmigaMerlin Glide**, which ignores the argument and reads this variable from its own DLL-load snapshot — there, set it in the launcher or in `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment`, and look there for a stray machine-wide `FX_GLIDE_SWAPINTERVAL=1` (found on `.124`; it capped 1024×768 at 38.7 fps) |
| `SST_SWAP_EN_WAIT_ON_VIDSYNC` | `0` if unset (0.1.4) | Glide waits for vsync on swap; the ICD sets it with `_putenv` before `grGlideInit`, which is inert over a Glide that snapshots its environment at load |
| `FX_GLIDE_SWAPPENDINGCOUNT` (Glide) | `2` (0–6) | `grSetNumPendingBuffers` |
| `FX_GLIDE_NUM_TMU` (Glide) | hardware | `1` disables the second TMU (and multitexture) |
| `SSTH3_SLI_AA_CONFIGURATION` (Glide) | `0` | Voodoo 4/5 SLI/AA topology (§6.3) → pixel format |
| `FX_GLIDE_SHUTDOWN` | unset | Set: call `grGlideShutdown` when the last context goes (pre-0.1.31 behaviour) |
| `FX_GAMMA` | `1.3` | Gamma ramp at context creation; `1.0` or `0` leaves the ramp alone; identity restored on exit. A game that sets its own ramp replaces it: DOOM 3 does, through `SetDeviceGammaRamp`, and the DAC then holds exactly the game's ramp (read from the colour table with `vcrctl fbshot --clut`, 2026-12-20, `vcr-kmd/evidence/perf_1220/d3_clut/`) |
| `FX_DITHER` | 4×4 | `0` keeps Glide's 2×2 dither |
| `FX_LOD_BIAS` | unset (no bias since 0.1.86; `-0.5` before) | Forces a texture LOD bias at every texture setup; unset, the application's own `GL_TEXTURE_LOD_BIAS_EXT` stands (CHANGELOG 0.1.86) |
| `FX_NO_PALETTED_TEXTURE` | unset | Hide the paletted-texture extensions |
| `FX_NO_MULTITEXTURE` | unset | Hide `ARB_multitexture` (and SGIS) |
| `FX_POINT_PARAMS` | unset | Re-advertise `EXT_point_parameters` |
| `FX_SGIS_MULTITEXTURE` | unset | Advertise `GL_SGIS_multitexture` (needs two TMUs) |
| `FX_SGIS_NO_CLIENTTEX` | unset | SGIS shim skips `glClientActiveTextureARB` |
| `FX_WINDOWED` / `MESA_GLX_FX=w` | off | Windowed Glide (§5.6) |
| `FX_WINDOWED_LOG` = path | off | Trace `fxWinOpen` to a file |
| `FX_WINDOWED_NOAUX`, `FX_WINDOWED_ZAUX` | off | No aux surface / DirectDraw Z-buffer as aux |
| `FX_PROFILE` | off | Per-frame cost breakdown to `C:\retrogl.log` every 100 frames (§11.2) |
| `FX_TRACE_TEX` | off | Texture uploads and unsupported formats to stderr |
| `MESA_FX_INFO` | off | Verbose stats; value starting `r` also redirects stderr to `%TEMP%\MESA.LOG`. Costs frame rate |
| `MESA_FX_ALLOW_VP` | off | Advertise vertex programs |
| `MESA_FX_IGNORE_PALEXT` / `PIXEXT` / `TEXFMT` / `CMBEXT` / `MIREXT` / `TEXUMA` / `TEXUS2` | off | Mask a Glide extension capability (upstream switches) |
| `MESA_FX_NOSNAP`, `MESA_FX_POINTCAST`, `MESA_FX_MAXLOD` | off | Upstream compatibility switches |
| `MESA_CODEGEN`, `MESA_NO_ASM`, `MESA_NO_MMX`, `MESA_NO_3DNOW`, `MESA_NO_SSE`, `MESA_FORCE_SSE`, `MESA_NO_DITHER`, `MESA_INFO`, `MESA_DEBUG`, `MESA_VERBOSE`, `LIBGL_DEBUG` | | Mesa core switches. `MESA_NO_SSE` only turns off Mesa's SSE transform assembly — the DLL is still compiled with `-mfpmath=sse` and faults on an SSE-less CPU regardless |

**The `RETROGL_*` switches** are read once, at the first board open, from the
process environment. The 3dfx Control Panel's rows write them to
`HKCU\Environment`. Every value the ICD understands is declared in its
`fxcaps.h` (readable from the DLL with `strings`). A value word matches in either
case, with blanks around it ignored. A value that is none of a switch's words
means its default, and `C:\retrogl.log` names it. The default is listed first, in
bold.

| Variable | Values | Effect |
|---|---|---|
| `RETROGL_TEXCOMPRESS` | **`game`**, `0`, `force` | `game`: a texture the game asks to compress is stored as FXT1 on a Voodoo 4/5 (0.1.89). `0`: never compressed. `force` (0.1.92): plain RGB/RGBA levels too, except while the game updates them in place |
| `RETROGL_COLOR16` | **`0`**, `1` | `1` (0.1.90): a game on a 16-bit display gets a 16-bit colour buffer, as the period ICDs gave it |
| `RETROGL_EXT_SHADOW` | **`1`**, `0` | Skips a Napalm combine-extension call (and the STW vertex-layout hints) whose arguments equal the last ones sent; `0` is 0.1.86's path (0.1.88, on since 0.1.89) |
| `RETROGL_EAGER_TEX` | **unset**, `1` | `1` (0.1.88): a texture is downloaded once its specification is done, not at its first bind. No gain measured |
| `RETROGL_EMULATE` | **`doom3`**, `all`, `0` | Which process is offered the emulated cube maps, DOT3 and two-sided stencil: an image named `doom3*.exe`, every process, or none (0.1.93) |
| `RETROGL_DOT3` | **`vertex`**, `draw`, `skip`, `0` | DOOM 3's bump pass. `vertex`: the light per vertex, the bump detail in the palette. `draw`: one light direction per draw. `skip`: every DOT3 draw dropped. `0`: DOT3 not offered, so DOOM 3 does not start (0.1.93) |
| `RETROGL_CUBEMAP` | **`doom3`**, `face`, `skip`, `0` | `doom3` is `face` inside `RETROGL_EMULATE`'s scope and `skip` outside it (0.1.99). `face`: skies and reflections drawn on the card face by face (0.1.94). `skip`: those draws dropped. `0`: cube maps not offered |
| `RETROGL_STENCIL2S` | **`1`**, `0` | Two-sided stencil: one transform, walked twice, back faces then front faces (0.1.93) |
| `RETROGL_ZBIAS` | **`1`**, `0` | A constant `glPolygonOffset` becomes the chip's own depth bias, so the draw stays on the batched path (0.1.93) |
| `RETROGL_LIGHTSPLIT` | **`0`**, `1` | `1` (0.1.100): in `RETROGL_DOT3=vertex`, a triangle is cut where the chip would interpolate the per-vertex light term badly. Closer to a full-OpenGL reference; DOOM 3 5-12 % slower on `.124` |
| `RETROGL_DOT3PAL` | **`fast`**, `0`, `nodl` | How a DOT3 palette is built: `fast` from cached decoded normals, bit-exact to 0.1.93's (0.1.94); `0` with 0.1.93's builders and download policy, for an A/B; `nodl` is a measurement value that draws a wrong picture |
| `RETROGL_TNL_COMPACT` | **`1`**, `0` | `glDrawElements` without Mesa 6.2's per-index loopback (0.1.93) |
| `RETROGL_TNL_REUSE` | **`0`**, `doom3`, `1` | The next draw that transforms the same vertices the same way reuses the positions (0.1.94). No gain measured on `.124` |
| `RETROGL_VBO` | **`doom3`**, `1`, `0` | Vertex buffer objects offered to every process except the ones `RETROGL_EMULATE` names, to all, or to none (0.1.95). The vertex-buffer guard runs in every mode |
| `RETROGL_AA_LOD_BIAS` | **`0`**, `auto`, a number in [-2, 0] | A texture LOD bias forced only while a context renders with AA; `auto` is -0.5. A non-zero `FX_LOD_BIAS` wins |
| `RETROGL_PROF` | unset, a file path | The render thread's sampling profiler (0.1.67) |

Documented in older logs but **not in the current source**:
`FX_GLIDE_REFRESH_RATE`, `SSTV2_REFRESH_RATE`, `MESA_FX_REFRESH`, `FX_CURSOR`,
`FX_DUMP_FRONT` (from 0.1.34/0.1.35, see §15.4).

### 9.2 Glide environment variables worth knowing

| Variable | Lane | Effect |
|---|---|---|
| `GDBG_FILE`, `GDBG_LEVEL` | all | Debug output file and levels. `GDBG_FILE` captures `GDBG_ERROR` output in every build; the level-based `GDBG_INFO` trace exists only in `--debug` builds (§11.4) |
| `FX_GLIDE_NO_SPLASH` | all | No 3dfx splash |
| `FX_GLIDE_REFRESH` | h3/h5 | Refresh rate — overrides the ICD's fixed 60 Hz (I1) |
| `FX_GLIDE_NUM_CHIPS` | h5 | Lower the chip count the driver reported |
| `FX_GLIDE_AA_SAMPLE`, `FX_GLIDE_FORCE_OLD_AA`, `FX_GLIDE_ANALOG_SLI`, `FX_GLIDE_SLI_BAND_HEIGHT` | h5 | AA/SLI overrides |
| `FX_GLIDE_V56K_DAC_FIX` | h5 | Voodoo 5 6000 DAC gamma fix (on by default for 4 chips with ≥4 samples) |
| `FX_GLIDE_BPP` | h5 | Forced output depth — **always reset to 0 by a bug** (§16) |
| `FX_GLIDE_DEVICEID` | h5 | Override the detected device ID |
| `FX_GLIDE_HSR` | h5 (fork `retro3dfx-hsr`) | CPU-side hidden-geometry culling, process environment only. Unset/`0` = off (the 104fa84 code, call for call); `1` tests primitives whose sample rectangle is at least `FX_GLIDE_HSR_MINAREA` px (default 1024); `2` tests all; `3` = `2` + two consecutive edge-sharing occluders bound their union (a quad's diagonal; assumes watertight shared edges). Plain Z with LESS/LEQUAL, no bias, stencil off, one sample a pixel, fullscreen only - `glide3x/h5/glide3/src/ghsr.h` states the hardware model. Its sample tolerance (`GHSR_JIT` 1.0 px since fork `4429ef6`; `be8c774` had 0.25) covers a stale `aaCtrl`: a non-AA open never writes it, so a KILLED 2x/4x/8x client leaves its per-chip vertex offsets - up to 14/16 px, traced on `.124` - on every chip; the price is that a tile on the screen's border is never bounded by an occluder clipped exactly to the screen edge. **An A/B on `.124` still needs a clean `aaCtrl`** - vcr-kmd `Diag\SliOffAaCtrl`=1, or a reboot since the last AA client - because a killed 8x client also leaves AA_ENABLE (every triangle drawn a second time into the dead session's secondary buffers) and a killed client's `FX_GLIDE_AA*_OFFSET_*` overrides can reach 4 px: both are outside the model (and break the off arm too) |
| `FX_GLIDE_HSR_SLI`, `FX_GLIDE_HSR_MINAREA`, `FX_GLIDE_HSR_STATS` | h5 (`retro3dfx-hsr`) | `=1`: also cull in an SLI session (no AA; unset, SLI is left alone); level 1's threshold in pixels; `=<file>`: one JSON line per fullscreen session - triangles and strips/fans seen, tested, dropped, recorded, grid resets by reason, CPU time in the culler (rdtsc calibrated by QueryPerformanceCounter) |
| `FX_GLIDE_FBRAM`, `FX_GLIDE_TMU_MEMSIZE` | h3/h5 | Override detected memory sizes |
| `FX_GLIDE_STATS` | h5 (fork branch `retro3dfx-stats`, `04f57c2`; not yet in a deployed DLL) | `<file>` (absolute path; blanks and one pair of surrounding quotes are removed, so `set FX_GLIDE_STATS="C:\vcr\gs.jsonl"` works): append ONE JSON line per fullscreen session (successful `grSstWinOpen` → `grSstWinClose`; `"end":"reopen"` / `"detach"` otherwise) — mode, frames, seconds, fps, and `{"total","per_frame"}` of triangles by path (`tris_drawtri`/`_array`/`_strip`/`_fan`/`_other`), Glide's software culls, a lost context (`tris_lost_context`, not a cull), vertices and vertex bytes, command-FIFO bytes (exact across ring wraps), MakeRoom / swap-throttle / `grFinish` waits (rdtsc cycles and ms, calibrated at open against QPC), every `grTexDownload*` entry point with texel/table bytes and the frames that had a download, `_grValidateState` calls, status reads. **The whole-session averages include the menu and the level load; read `steady`**: the same metrics over the session's longest run of frames with no texel download (`first_frame`, `last_frame`, `frames`, `seconds`, `fps`) — in a Quake III timedemo that is the demo, and `steady.fps` should match the timedemo's own figure; `null` when every frame uploads (texture thrash: then read `texdl_frames`). Only the GC that opened the session is counted. The file is opened when the session starts: a path that cannot be written is reported in `glidestats.err` in the game's current directory (else `%TEMP%`) and that session is not counted. Process environment only, read once at the first open; unset or empty = off (every hook one test of `_grStatsOn`, imports unchanged). Off means today's code: `tests/python/test_glide_stats.py` |
| `FX_GLIDE_STATS` "pixels", `FX_GLIDE_STATS_PIXELS` | h5 (fork branch `retro3dfx-pixstats`, `b187da7` = `retro3dfx-stats` + the counters; built C variant md5 `deb3a584`, run on `.124` on 2026-12-15: `vcr-kmd/evidence/perf_1215/reinventfx/pixstats_cfg5/`) | With `FX_GLIDE_STATS` set, the line also carries the card's own pixel counters - fbiPixelsIn, fbiChromaFail, fbiZfuncFail, fbiAfuncFail, fbiPixelsOut, read on **every chip** when the session starts and at every counted swap, never reset (each read adds the advance mod 2^24; the card runs up to `FX_GLIDE_SWAPPENDINGCOUNT` frames behind the CPU, so a run's totals are its own frames' to within that many frames at each end - nothing is lost or counted twice between reads). `pixels`: `chips`, `samples_per_chip`, `screen_samples` (width x height x AA samples), `reads`, `wrap_unsure` (reads >40 ms apart, where a 24-bit counter could have come round twice: a whole 2^24 may be missing there - read `steady`, where it should be 0), `app_resets`, `{"total","per_frame"}` of `pixels_in` (pixels the triangle walker drew, buffer clears not included), `chroma_fail`, `z_fail` (drawn, then rejected by the depth test - the VSA-100 has no early depth test, so each cost its full fill), `a_fail`, `pixels_out` (written to a colour buffer, clears and LFB writes through the pipeline included), `z_fail_ratio` = z_fail / pixels_in, `depth_complexity` = pixels_in per screen sample per frame, `by_chip` (chip 0 = the master = what `grGet(GR_STATS_PIXELS_*)` reads; in 4-chip SLI each chip counts its own bands of lines, under AA its own samples); the same without the board fields inside `steady`. **The decisive numbers are `steady.pixels.z_fail_ratio` and `depth_complexity`**: the fill a perfect hidden-geometry culler could save is at most the depth-test rejects, plus the opaque overdraw that passed. `FX_GLIDE_STATS_PIXELS=0` (process environment) leaves the registers alone (`{"sampled":false,...}`), for a box where a register read is suspected. A session counted by a build without them has no block. Off means 104fa84's code: `tests/python/test_glide_pixstats.py` |
| `FX_GLIDE_OSD`, `FX_GLIDE_OSD_KEY`, `FX_GLIDE_OSD_POS` | h5 (fork branch `retro3dfx-osd`, `60f2a0e`, its C build `6de3cc7d` not run on silicon as that build; origin's branch head is the review fix `db99bd6`. Both are merged into the 094 C build `d2c099dc` (`retro3dfx-094g`: `275ef0a`, `334f795`), `.124`'s system32 Glide since 2026-12-16, and the overlay drew on the card there in Quake III, Quake II and DOOM 3 on 2026-12-16/17: `vcr-kmd/evidence/perf_1216/glide094/`, Round 2) | On-screen statistics drawn by Glide at every swap - in Glide games and in OpenGL games on our ICD. `fps` (or `1`): the frame rate; `full` (or `2`): also the average and longest frame time, triangles and texture downloads (count, KB) per frame, chips/SLI/AA and the mode, as 500 ms averages. Unset/`0`/`off` = off: one test of a global per hook, 104fa84 line for line outside the marked hook lines. `FX_GLIDE_OSD_KEY=<virtual-key code>` (decimal or 0x hex) shows/hides it - both `GetAsyncKeyState` bits, so the agent's `UIKEY` (down and up between two swaps) toggles it too; `FX_GLIDE_OSD_POS=tl/tr/bl/br`. Read with hwcGetenv (environment, then the HKCU/HKLM glide key). Drawn as flat-shaded FIFO rectangles inside a save/restore of exactly the registers it changes, from Glide's own shadows - no LFB access, no grFinish; **refused under any AA** (the session line says so). Log lines: `RETRO_GLIDE_MAPLOG`, debugger, `FX_GLIDE_TRACE`. Starts the Glide `RETRO3DFX_CAPS` table (`gcaps.h`, one NUL-led blob: every marker a whole C string for the panel's scanner). Design, costs, test plan (engine screenshots, not GDI): `docs/research/doom3-v5/impl-glideosd.md`; tests `test_h5_glide_osd` |
| `SSTH3_GRXCLOCK`, `SSTH3_MEMCLOCK`, `SSTH3_*GAMMA` | h3/h5 | Clocks and gamma |
| `SSTV2_*` (~90) | cvg | Voodoo 2 init, video and timing overrides, including `SSTV2_SCREENREFRESH` / `SSTV2_REFRESH_<res>` (refresh). `SSTV2_INITDEBUG=1` + `SSTV2_INITDEBUG_FILE` work **only with the stock retail Glide** — our cvg build compiles that code out (no `INIT_OUTPUT` on Win32) |
| `SSTV2_MISMATCHED_SLI` | cvg | Only in our cvg builds (`glide3x_cvg.dll`, `glide2x_cvg.dll`; absent from the stock 3dfx 3.03.00 / 2.56 DLLs): bypasses the `fbiBoardID` check so two Voodoo 2s with different board straps run SLI. SLI compares TMU count, `fbiBoardID` and video struct only — not RAM — so 8 MB + 12 MB runs as 2 × 8 MB |

---

## 10. Deploying

### 10.1 The rule that decides everything: game-local wins

Windows loads a DLL from the game's own folder before `system32` — unless the
name is listed under `Session Manager\KnownDLLs`. `opengl32` was not a KnownDLL
on `.124` (2026-07-24) but FINDINGS records it as one on `.171` (2026-09-01),
where a game-local `opengl32.dll` was ignored; read that key on each box, or use
the `retrogl.dll` + driver-cvar route, which avoids the question. Where it
applies, **the copy next to the game is the one that runs.** Deploy to every place a game will look, keep a backup of what you
replace, and verify with the renderer string, never with the file size.

```mermaid
flowchart TD
    classDef q fill:#2d4f7c,stroke:#16273e,color:#ffffff
    classDef a fill:#1f6f43,stroke:#0d3b22,color:#ffffff

    S{"Which engine?"}:::q
    S -->|"id Tech 3<br/>Quake III, RtCW, MOHAA"| T3["retrogl.dll in the game folder or system32<br/>+ seta r_glDriver retrogl<br/>(MOHAA: game-local opengl32.dll)"]:::a
    S -->|"id Tech 2 ref_gl<br/>Quake II, verified"| T2["game-local retrogl.dll or 3dfxgl.dll<br/>+ set gl_driver retrogl"]:::a
    S -->|"SiN"| SIN["keep its bundled 3dfx MiniGL<br/>our ICD fails its demo playback"]:::q
    S -->|"GLQuake engine<br/>Hexen II glh2.exe"| HX["game-local opengl32.dll = our ICD<br/>the bundled 1997 MiniGL crashes"]:::a
    S -->|"GoldSrc<br/>Half-Life, CS 1.6"| GS["game-local opengl32.dll<br/>(GoldSrc imports opengl32 directly)"]:::a
    S -->|"native Glide<br/>UT99 / Unreal GlideDrv"| GL["glide2x.dll / glide3x.dll next to the exe<br/>and remove any nGlide wrapper"]:::a
    T3 & T2 & GS & HX --> G{"Voodoo 3 / 4 / 5?"}:::q
    G -->|"yes"| GG["also drop the matching glide3x.dll in the game folder<br/>(h3 for Voodoo 3; on .124 our h5 Glide is system32's)"]:::a
    G -->|"Voodoo 2"| V2["our glide2x_v2.dll / glide3x_v2.dll next to the exe<br/>(voodoo2/README.md); system32 keeps 3dfx's"]:::a
```

Heretic II was never installed or tested. Never touch `system32\opengl32.dll`
or its `dllcache` copy — that is Windows' own OpenGL and is protected by WFP.

**Deploy and run rules** — each of these has cost a power cycle or a false
result:

1. **Never `taskkill /f` a fullscreen Glide game.** Killing a Glide 2 game
   mid-FIFO-packet wedged `.124` past every bounded wait (power cycle,
   2026-08-04). Leave through the game's own quit path.
2. **Kill every process holding the DLL before replacing it.** A loaded DLL is
   locked and `copy /Y` fails. Verify each replaced DLL by DOWNLOAD + md5 (as
   `deploy171.py` and `game_sweep.py` do) or by the renderer string — never by
   cmd's "1 file(s) copied".
3. **Where a 3dfx display driver is installed, `system32\glide3x.dll` is
   WFP-protected**: seed `dllcache\glide3x.dll` first, or stay game-local.
4. **After a driver install, read `Session Manager\PendingFileRenameOperations`
   before any A/B.** A queued `3dfxvs.dll` means every 3D result until the
   reboot is noise.
5. **Change resolution by relaunching.** 0.1.31 made `vid_restart` safe on the
   Voodoo 3 only.
6. **Reboots go through `scripts/fleet/safe-reboot.py`** after a `LICSTATUS`
   check — never a bare `REBOOT` (see `../CLAUDE.md`).

### 10.2 Voodoo 2 (`.243`) — the current lane

The Voodoo 2 is in `.243` (Pentium 166, Windows 98 SE) since 2026-09. Its Glides
are built by `voodoo2/build-v2.sh` for that CPU and staged **game-local**, beside
the exe; system32 keeps 3dfx's 3.02.02 kit, which the box's own logon calls.

```bash
# Quake II through 3dfx's MiniGL on our Glide 2, on .243 (games on E:)
python3 voodoo2/v2run.py --host 192.168.1.243 --game-dir 'E:\GAMES\Quake2Win9x' \
    --dll voodoo2/out/glide2x_v2.dll --label q2-ours
# ... through 3dfx's OpenGL ICD on our Glide 3
python3 voodoo2/v2run.py --host 192.168.1.243 --game-dir 'E:\GAMES\Quake2Win9x' \
    --gl-driver 3dfxvgl --dll3 voodoo2/out/glide3x_v2.dll --label q2-g3
# the same in the Win98 build VM (86Box, agent on 127.0.0.1:19930)
python3 voodoo2/v2run.py --port 19930 --dll3 voodoo2/out/glide3x_v2.dll --gl-driver 3dfxvgl
```

`v2run.py` copies the DLL into the game folder for the run, keeps and puts
back what was there (md5-checked), and brings home the timedemo, the
`FX_V2_TRACE` log and any `FX_V2_SHOT` frames. Rollback = delete the
game-local DLL. Reboot `.243` with `scripts/fleet/safe-reboot.py` between
benchmark batches. Build, results, the VM test bed and every fix:
[`voodoo2/README.md`](voodoo2/README.md).

**History: `.171`, August 2026.** The card was in `.171` (Pentium 4, XP), where
`deploy/deploy171.py` staged our ICD (and optionally `glide3x_cvg.dll`) into
Quake II's folder, md5-checking each upload; `--rollback` removed both and
restored `config.cfg` (`--glide` kept no backup of a game-local
`glide3x.dll`). Those results are in [§13.2](#132-voodoo-2-171-pentium-4-28-ghz-2026-08-28--29).

### 10.3 Every game on a box — `driver-install`

The `driver-install` skill's `game_sweep.py <host> --flavor cleanroom
[--apply --kill]` finds every `opengl32`/`3dfxgl`/`3dfxogl`/`glide2x`/`glide3x`/`ddraw`
copy on drive C by default (`--drives C D` for more — on `.124` games live on
both), skipping the Windows, agent and driver trees, classifies each by md5,
replaces GL loaders with our ICD (keeping `.pre` backups), replaces Glide
shadows with ours, retires wrapper DLLs and switches UT99 to GlideDrv. **Its
built-in artifact paths are stale** (`game_sweep.py:65-70`), and it needs all
three artifacts or exits 2, so pass them explicitly:
`--icd out/opengl32_retail.dll --glide2 out/glide2x.dll --glide3 out/glide3x.dll`
(on a Voodoo 2, the `_cvg` Glides).

### 10.4 Display driver

Only relevant when a clean-room display driver exists (fxD3D M4d). The load
selector is `InstalledDisplayDrivers` under the active Display-class instance
key; the durable route is a proper Display INF installed through SetupAPI
(`updrv.exe`) — the `deploy-3dfx-driver` skill automates that for the vintage
package. **Check activation (`LICSTATUS`) and use `scripts/fleet/safe-reboot.py`
for the reboot** — never a bare `REBOOT` (see `../CLAUDE.md`).

### 10.5 As the system ICD (0.1.63+)

Games that link the system `opengl32.dll` (GoldSrc / Counter-Strike 1.6, UT99
OpenGLDrv, and most titles that take no driver name) cannot use a game-local
copy — `opengl32` is a KnownDLL on XP. Since 0.1.63 the DLL carries the 17
`Drv*` entry points Microsoft's `opengl32` calls (`fxicd.c`), so it can be
registered as the display driver's ICD instead. Nothing is overwritten:

```bat
copy out\opengl32_retail.dll C:\WINDOWS\system32\retroicd.dll
reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\OpenGLDrivers\3dfx" /v DLL /t REG_SZ /d retroicd.dll /f
rem rollback (AmigaMerlin on .124):
reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\OpenGLDrivers\3dfx" /v DLL /t REG_SZ /d 3dfxOGL.dll /f
```

The subkey name (`3dfx` here) is whatever the installed display driver
registered — read `OpenGLDrivers` first. Use `reg.exe`: the agent's `REGWRITE`
splits on the space in "Windows NT". `C:\retrogl.log` shows
`ICD: DrvValidateVersion ... (loaded as the system ICD)` when it took. GoldSrc
also needs `MESA_FORCE_SSE=1` on any Mesa-based ICD, ours included (its own
exception handler catches Mesa's deliberate SSE probe trap —
`../docs/v56k-benchmark-plan.md`). Microsoft's pixel-format chooser, not ours,
picks the format in this mode; on the V5 it picks our 32-bit ARGB8888 format.

---

## 11. Debugging

### 11.1 `C:\retrogl.log` — the ICD tracer

`fxrlog.h` appends one line per event and **opens, flushes and closes the file
on every line**, so the log survives a crash. It records:

- a `DllMain` PROCESS_ATTACH line — tells "the game never loaded our ICD" apart
  from "loaded but failed before any GL call" (GoldSrc resolves exports with
  `GetProcAddress`, invisible to per-call tracing);
- a banner with process id, host exe and **which `glide3x.dll` was loaded**;
- every step of pixel-format selection and context creation;
- the exact `grSstWinOpen` arguments and return value — the usual failure point;
- every failure branch.

It is always on (there is no switch) and writes to the root of `C:`. This
tracer root-caused the whole July games bring-up.

### 11.2 `FX_PROFILE=1` — where the frame goes

Every 100 frames, a `PROF` line in `C:\retrogl.log`: texture-setup calls and
double-TMU setups per frame, pipeline runs and vertices, vertex-format fixups,
`glBegin` count and immediate-mode vertex size, and rdtsc cycle costs (in
thousands) of setup, pipeline and immediate mode. Two limits: single-TMU and
`grTexCombine` issued/skipped counts are gathered but **never printed**, and the
swap is timed **only in windowed mode** (`FX_WINDOWED`), so `KCYC_SWAP` reads 0
for every fullscreen game.

It showed every ICD-side metric identical between SGIS-off (57.2 fps) and
SGIS-on (32.0 fps) Quake II on the Voodoo 2. 0.1.58 read that as "the cost is not
in our driver"; **0.1.60 retracted it** — the stock MiniGL takes the same SGIS
path at 90.7 fps, so the extra ~14 ms per frame (31.2 − 17.5 ms) is in our stack, and with the ICD DLL ruled out
the remaining suspect is `glide3x.dll`, which has never been instrumented.

### 11.3 `glideprobe` — which Glide call hung the machine

`tools/glideprobe.c` calls Glide one step at a time and writes each step to disk
with `FlushFileBuffers` **before** the next call, so after a hard lock-up the
last line names the call that did it. It loads Glide at run time, so it works
with AmigaMerlin's DLL or ours.

```bash
# build (dev host)
i686-w64-mingw32-gcc -O1 -o out/glideprobe.exe tools/glideprobe.c \
    -Iout/sdk/include -lgdi32 -luser32
# run (on the box)
glideprobe.exe --noopen                         # safe board-health check: stops before grSstWinOpen
glideprobe.exe --res 1024x768 --refresh 85      # full open, 3 clear+swap, close
glideprobe.exe --dll C:\path\glide3x.dll --log C:\glideprobe.log
```

Steps: load the DLL → `grGlideGetVersion` → `grGlideInit` → board count →
`grSstSelect(0)` → chips (`GR_NUM_FB`) → `grGetString` → (unless `--noopen`)
a message-pumping window → `grSstWinOpen` → clear/swap ×3 → close → shutdown.
Last line `RESULT: ok` / `probe-ok-noopen` / `winopen-refused`.

Caveats: `--aa` sets `SSTH3_SLI_AA_CONFIGURATION` in-process, which msvcrt's
`getenv` probably does not see (set it before launch, or for our h5 Glide in
`HKLM\SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide`).
`--nowindow` passes `hWnd=0` on purpose, to reproduce a trap that applies to
**any** harness driving Glide: with no window, Glide creates its own and waits
on messages a console program never pumps, so `grSstWinOpen` never returns —
which produced a phantom "every cfg 0–7 hangs" result on the V5 6000 on
2026-09-12 until the probe created a `WS_POPUP` window and pumped messages
(`830183e`).
Against **our** h5 DLL even `--noopen` is not safe — `grGlideInit` itself hits
the TLS bug (§16). The V5 6000 benchmark sweep uses `glideprobe --noopen` as its
board-health check with AmigaMerlin's Glide.

### 11.4 Glide's own debug trace (`GDBG`)

```bash
./build-stack.sh --debug      # glide3x lanes built with -DGDBG_INFO_ON -DGLIDE_DEBUG
```

then on the box, in the environment (h3, cvg) or — for h5 only — also the
Glide registry key (§6.4): `GDBG_FILE=C:\glide.log` and `GDBG_LEVEL=80` (levels
0–80: minihwc HWCEXT traffic, `grSstSelect`, `grGlideInit`) or
`80,+280-281` (the same plus resource detection). Lines are `fflush`ed but not
`FlushFileBuffers`ed, so a hard lock-up can lose the last few — pair it with
glideprobe. **Release builds (everything in `out/`) compile the level trace
out**; `GDBG_FILE` still captures their error output.

### 11.5 Other tools

- **Voodoo 5 per-chip register recorder** — `../scripts/benchmarks/v56k_diag.py ring`
  runs `fxscan2` (from `retro-3dfx/tools/v56k`), which reads each chip's scanout
  registers over the driver's `HWCEXT_GET_SLAVE_REGS` escape. The only recorder
  that sees a Glide fullscreen session on AmigaMerlin. Start it before the game.
- **Dr Watson** — `v56k_diag.py watson` decodes a crash; `quiet` suppresses the
  crash dialog that otherwise sits behind the fullscreen surface and makes a
  crash look like a hang.
- **`gfxbench`** (`../scripts/3dfx/gfxbench/`, `push_gfxbench.py`) — headless
  Glide sweep across modes.

### 11.6 Screenshot capture on Glide

GDI capture of a Glide fullscreen surface is unreliable (it reads the desktop
frame buffer, not the 3D scanout): the engine must take the picture —
`screenshotJPEG` in Quake III, `Shot` in UE1. Prove rendering with the
in-engine `GL_RENDERER`, a timedemo, or `C:\retrogl.log`, not with a GDI grab.

---

## 12. Tests

```bash
bash ../tests/run_all.sh          # everything we own, natively, in seconds
make -C ../scripts/3dfx test      # fxD3D host tests
```

The native tests copy the fixed logic into the test (the forks are not built
in the test environment) and cite the source file. Most also assert the old
buggy behaviour (`test_fx_best_refresh.c`, `test_fx_cursor_overlay.c`,
`test_glide2x_mapboard_guards.c`); `test_fx_pack_ub.c` and
`test_glide_linaddr_guard.c` assert the fixed behaviour only. The six
`*_source.py` rows of 2026-12-24 read the forks' own source with `git show`,
and nothing is copied here: the ICD at 0.1.100 (`0faa1de`, `.124`'s system
ICD) and at the pending 0.1.104, and Glide at the h5 release `104fa84` and at
094g `cc72588` (`.124`'s system32). They and `test_glideprobe_window.py` also
run each check on the fix's parent commit, where it must fail:

| Test | Fix it protects | Version / date |
|---|---|---|
| `tests/native/test_fx_pack_ub.c` | Branchless SSE colour pack equals the old round-and-clamp (`fxvbtmp.h`) | ICD 0.1.2 |
| `tests/python/test_icd_batching_source.py` | One `grDrawVertexArrayContiguous` per vertex buffer, indexed triangles in 768-vertex `grDrawVertexArray` chunks, no `grDrawTriangle` per triangle | ICD 0.1.3 (fork `3a4e790`) |
| `tests/python/test_icd_swap_defaults_source.py` | The three swap defaults are set with `_putenv` and `SetEnvironmentVariableA` before `grGlideInit`, never over the user's value; `FX_GLIDE_SWAPINTERVAL` is read with `getenv`, default 0, not through Glide's `grGetRegistryOrEnvironmentStringExt`. Both were measured inert over the retail Glide, which reads its environment at DLL load (CHANGELOG 0.1.4, 0.1.6) | ICD 0.1.4 (`424bd32`), 0.1.6 (`06497b2`) |
| `tests/python/test_icd_gamma_dither_pfd_source.py` | Gamma 1.3 ramp after the board opens (`FX_GAMMA`), the identity back before `grSstWinClose`; 4x4 dither unless `FX_DITHER=0`; a pre-Napalm board is shown 4 formats, ARGB1555 among them, no 32-bit one; the 24/32-bit remap tests the board type, not `qt_valid_pix > 2` | ICD 0.1.20–0.1.22 (`007a478`, `942514e`) |
| `tests/python/test_icd_vidrestart_source.py` | In `fxapi.c`, `grGlideShutdown` is called only in the exit handler `cleangraphics` and in `fxCloseHardware` at process exit or with `FX_GLIDE_SHUTDOWN` set; `grGlideInit` runs only while Glide is not initialised | ICD 0.1.31 (`b3dcce9`); the exit case, 0.1.62 (in `a30d353`) |
| `tests/native/test_fx_best_refresh.c` | Monitor-max refresh snapped to Glide's rates | ICD 0.1.34 — **code lost**, see §15.4 |
| `tests/native/test_fx_cursor_overlay.c` | Software cursor never writes transparent pixels, clips at edges | ICD 0.1.35 — **code lost**, see §15.4 |
| `tests/native/test_glide_linaddr_guard.c` | h3 `hwcMapBoard` rejects `rv≤0`, `resStatus≠1`, zero base | Glide `2387787`, 2026-07-22 |
| `tests/python/test_h3_glide_tls_source.py` | h3: the gcc `getThreadValueFast` returns `TlsGetValue(_GlideRoot.tlsIndex)` with no `%fs` read; the NT lost-context dword falls back to `dummyContextDWORD`; `grGetString(GR_HARDWARE)` tests `gc` and `gc->bInfo` | Glide `a71eb3f`, 2026-07-22 |
| `tests/native/test_glide2x_mapboard_guards.c` | glide2x h3 guards + clearing `linearInfo.initialized` on reject | glide2x `79ee51e`, 2026-08-04 — **code lost**, see §15.4 |
| `tests/python/test_h5_mapboard_guard_source.py` | h5 `hwcMapBoard`: `ctxRes` zeroed before the escape, an escape return ≤ 0 or a zero `baseAddresses[0]` becomes `resStatus` 0 and the map is refused; `grGetString(GR_EXTENSION)` tests `gc->bInfo` | Glide `839143c`, 2026-09-24 |
| `tests/python/test_glide_artifact_naming.py` | `out/glide3x.dll` is always the h3 build | naming trap, 2026-07-25 |
| `tests/python/test_voodoo2_cvg_stack.py` | `-mfpmath=387` alone keeps SSE; cvg relink needs pcilib; SGIS stays opt-in; the Voodoo 2 patch shape | 0.1.41–0.1.60, 2026-08-29 |
| `scripts/3dfx` `make test` | fxD3D DP2 parser, D3D→Glide glue, kernel-backend packets/layout/state/FIFO/surfaces — **not run by `run_all.sh`** | M1–M4c-2 |
| `tests/python/test_glideprobe_window.py` | glideprobe opens Glide on a `WS_POPUP` window of its own (hWnd=0 hangs), pumps messages around the open and after every swap, and destroys the window at the end; hWnd=0 reaches Glide only with `--nowindow`, or after a failed `CreateWindow`, which the log names (`glideprobe.c` lines 306–316) | glideprobe `830183ed`, 2026-09-12 |
| `tests/python/test_v56k_bench.py` | since 2026-12-24 the bench moves a game-local nGlide aside only when its md5 is nGlide 2.61's, leaves any other same-size DLL in place and refuses the title, and still refuses the 989,027-byte open `glide3x_h5.dll` by size, naming its md5 | 2026-09-12; 2026-12-24 (§16.5 T4) |
| `tests/python/test_voodoo2_install.py`, `test_voodoo2_unreal_glide.py`, `test_q3_voodoo2_gl.py` | `.171` platform facts the Voodoo 2 lane depends on (`DEV_0002` identity, Start=1 services, SLI matching, UE1 GlideDrv, ioquake3 cannot reach the card) | 2026-08-28 → 09-01 |

**Fixes that still have no test (2026-12-24):** the Quake II Glide binding
(0.1.16–0.1.19). It is a deploy step, not ICD code: 0.1.16 stages AmigaMerlin's
344,064-byte `glide3x.dll` beside `quake2.exe` (CHANGELOG, "Q2 support"), and
the `driver-bench` skill still copies one there (`run_bench.py` lines 466–471).
A test would pin a hazard: a Glide left beside a game replaced the box's own in
normal play, found on `.124` on 2026-10-01 (`v56k_bench.py`
`unstage_local_glide`). The message pump added before `grSstWinOpen` changed
nothing on its own (§15.2). LOD bias (0.1.11) needs no test of its own: 0.1.86
removed its −0.5 default, and `test_icd_lodbias_default.py` asserts the 0
default and the `FX_LOD_BIAS` reader. The h5 lane's H1–H7 are
`test_h5_glide_fixes.py`'s, except H2's `grGetString(GR_EXTENSION)` guard, which
is `test_h5_mapboard_guard_source.py`'s (§16.1). (`wglGetProcAddress` order,
`point_parameters`, `-static-libgcc` and the SSE warning are covered by
`test_voodoo2_cvg_stack.py`.)

> **Three tests guard code that no longer exists.** `test_fx_best_refresh.c`,
> `test_fx_cursor_overlay.c` and `test_glide2x_mapboard_guards.c` copy the
> logic of fixes that were lost (§15.4), so they pass while the shipped build
> lacks the fix. They document the intended behaviour; they are not evidence
> the build has it.

---

## 13. Benchmarks

**Every number for this stack was measured on hardware it no longer runs on,
except `.171`'s Voodoo 2.** The Voodoo 3 left `.124` on 2026-08-11, and the
stack has never produced a number on a Voodoo 5. Treat this section as the
record of what the code achieved, not of what a box does today.

All rows are 16-bit colour. The stack labels:

```mermaid
flowchart LR
    classDef ours fill:#1f6f43,stroke:#0d3b22,color:#ffffff
    classDef borrowed fill:#8a6d1c,stroke:#4d3c0f,color:#ffffff
    classDef unsure fill:#555555,stroke:#2b2b2b,color:#ffffff

    subgraph HY["Hybrid · July, Voodoo 3"]
        direction TB
        H1["our ICD, retail-linked"]:::ours --> H2["AmigaMerlin retail glide3x<br/>344,064 B"]:::borrowed --> H3["AmigaMerlin or vintage H5<br/>display driver"]:::borrowed
    end
    subgraph SB["Self-built · 2026-07-17"]
        direction TB
        S1["our ICD"]:::ours --> S2["H5-source glide3x recorded —<br/>a game-local AmigaMerlin copy<br/>may have shadowed it"]:::unsure --> S3["H5-source display driver<br/>vintage lane"]:::borrowed
    end
    subgraph OG["Our Glide · from 2026-07-22"]
        direction TB
        O1["our ICD"]:::ours --> O2["our h3 glide3x<br/>787,186 B then"]:::ours --> O3["vintage H5 3dfxv3d.dll<br/>957,456 B"]:::borrowed
    end
    subgraph V2["Voodoo 2 lane · 2026-08-29"]
        direction TB
        V21["our ICD"]:::ours --> V22["stock 3dfx Glide 3.03.00"]:::borrowed --> V23["no display driver<br/>fxgpio / fxptl kernel helpers"]:::borrowed
    end
    HY ~~~ SB ~~~ OG ~~~ V2
```

**Hybrid** = our ICD over AmigaMerlin's retail `glide3x` and a borrowed display
driver (the usual July configuration). **Self-built** = our ICD over the
display driver built from the *vintage* H5 source (the 2026-07-17
"ALL-RETRO3DFX" milestone); the run records an H5-built `glide3x`, but a
game-local AmigaMerlin copy in the Quake III folder may have shadowed it, so
the Glide layer of those numbers is unconfirmed. **Our Glide** = our ICD over
our own h3 Glide fork.

### 13.1 Voodoo 3 (`.124`, Pentium III 845 MHz, July–August 2026)

| Game / demo | Resolution | Stack | ICD | fps | Source |
|---|---|---|---|---|---|
| Quake III `timedemo four` | 640×480 | self-built | 0.1.6 | **58.8** | `../benchmarks/*allours-retro3dfx-0.1.6.json`, CHANGELOG |
| Quake III four | 1024×768 | self-built | 0.1.6 | **51.3** | same |
| Quake III four | 640×480 | hybrid | 0.1.31 | 58.6 (median of 22 runs) | `../benchmarks/` |
| Quake III four | 800×600 | hybrid | 0.1.31 | 58.3 | `../benchmarks/` |
| Quake III four | 1024×768 | hybrid | 0.1.31 | 50.9 typical / 51.1 best | `../benchmarks/` |
| Quake III four | 1152 / 1280×1024 / 1600×1200 | hybrid | 0.1.30 | 42.7 / 33.2 / 22.9 | `../benchmarks/` |
| Quake III four, sound off, quiet box | 640×480 | our Glide | 0.1.31 | 66–67 | OPTIMIZATIONS.md |
| Quake III four, sound on, **our Glide** | 640 / 800 / 1024 | our Glide | 0.1.31 | 46.0 / 44.3 / 39.2 | `retro-3dfx/DRIVER-STACK-ASSESSMENT.md` §3 |
| Quake III four, sound on, same-conditions A/B | 640×480 | our Glide vs retail Glide | 0.1.31 | **46.0 vs 46.3** | OPTIMIZATION-RESEARCH.md (2026-07-23) |
| Quake II `demo1` | 640×480 | hybrid | 0.1.31 | **96.8** best / 96.3 typical | `../benchmarks/` |
| Quake II demo1 | 800 / 960 / 1024 | hybrid | 0.1.30–31 | 69.5 / 51.1 / 47.1 | `../benchmarks/` |
| Quake II demo1 | 1152 / 1280×960 / 1600×1200 | hybrid | 0.1.30 | 38.3 / 31.6 / 20.8 | `../benchmarks/` |
| Quake II demo1, **our Glide** | 640×480 | our Glide | 0.1.31 | 88.4 | DRIVER-STACK-ASSESSMENT §3 |
| RtCW `wolfbench` | 640 / 800 / 1024 | hybrid | 0.1.31 | 56.3 / 48.1 / 31.9 | `../benchmarks/` |
| UT99 UTbench (OpenGLDrv) | 640 / 800 / 1024 | hybrid | 0.1.31 | 35.6 / 31.0 / 27.4 best | `../benchmarks/` |
| UT99 DM-Deck16][ in game | 1024×768 | hybrid | 0.1.22 | ~67 | DEBUGGING-NOTES, `../benchmarks/SUMMARY.md` |
| Hexen II timedemo (`glh2.exe`) | 640 / 1024 | hybrid | 0.1.31 | 109.9 / 48.7 | FINDINGS 2026-07-21 — the bundled MiniGL crashes |
| RtCW wolfbench, **our Glide** | 640 / 1024 | our Glide | 0.1.32 | 44.4 / 25.2 | `../benchmarks/` (2026-07-24) |
| *Comparison:* Quake III four, the **vintage** SGL ICD on the same box | 640×480 | vintage lane | — | 53.5 (ours ~58) | FINDINGS 2026-07-21 |

SiN: our ICD cannot play its demos (it stalls at GL init); the bundled MiniGL
does 29.5 fps at 640.

What the Voodoo 3 numbers say:

- **The ICD is the lever.** With our ICD fixed on top, swapping the kernel
  driver and Glide between AmigaMerlin and the vintage H5 build changes almost
  nothing (Quake III 640: 58.9–59.1 vs 59.1; Quake II 640: 96.6 vs 96.7). Quake
  II at 640×480 is **96.7 fps on our ICD vs 75.7 on the stock 3dfx MiniGL
  (+28%)**. (RtCW at 1024 reads 31.9 on ICD 0.1.31 over retail Glide and 25.2 on
  0.1.32 over our Glide three days later — a Glide difference, not ICD progress.)
- **Our Glide is at parity with retail Glide** when measured under the same
  conditions (46.0 vs 46.3 fps, 2026-07-23). An earlier "78–94% of retail"
  figure compared runs taken under different conditions — see §15.6.
- **Overriding a machine-wide `FX_GLIDE_SWAPINTERVAL=1` with 0 was worth +32% at
  1024×768** (38.7 → 51.0/51.3) — first in the launcher environment, then in
  `Session Manager\Environment`. The 0.1.6 ICD-side change by itself did nothing
  over retail Glide, which ignores the swap argument (§15.2).
- Era reference: a Voodoo 3 3000 with 3dfx's own ICD, Quake III 1024: 44.3.

### 13.2 Voodoo 2 (`.171`, Pentium 4 2.8 GHz, 2026-08-28 → 29)

Quake II `demo1`, vsync off (`gl_swapinterval 0`, `cl_maxfps 1000`), 689 frames,
median of runs 2..N:

| Renderer | 512×384 | 640×480 | 800×600 |
|---|---|---|---|
| stock 3dfx MiniGL (`3dfxgl`) — the bar | | **90.7** (91.1 at first measure) | |
| our ICD at first run (0.1.41) | | 51.0 | |
| **our ICD 0.1.60** (code identical to the shipping 0.1.61) over stock Glide 3.03.00 | 80.5 | **57.2** | 37.2 |
| our ICD 0.1.60, `r_fullbright 1` (ceiling test) | | 92.9 | |
| Intel 865G onboard (control, different GPU) | | 58.8 | |
| our ICD, SGIS single-pass on (0.1.58) | | 32.0 | |

Cost isolation at 640×480 (0.1.60): `r_drawentities 0` → 66.3 (entities
2.40 ms) · `r_drawworld 0` → 206.6 (world 12.64 ms) · `gl_dynamic 0` → 57.6
(lightmap uploads, +0.7% ceiling). With SGIS on, the frame rate is flat across
resolution (32.9 / 32.7 / 32.1 at 320×240 / 512×384 / 640×480, against
121.0 / 80.6 / 54.3 without, in the profiling build). **Every Voodoo 2 Quake II
measurement taken before vsync was forced off (2026-08-28) was capped at
~59 fps — always force `gl_swapinterval 0` and `cl_maxfps 1000`.**

The frame is 2.4 ms of CPU and 15.1 ms of fill; Quake II touches each pixel
about 5 times and the CPU is idle ~69% of the time. **The card's fill rate is
the wall**, and the remaining gap to the MiniGL is the lightmap pass
(6.72 ms, 38% of the frame), which the MiniGL does in a single multitexture
pass. Detail: [`OPTIMIZATIONS-VOODOO2.md`](OPTIMIZATIONS-VOODOO2.md).

### 13.3 Voodoo 5 6000 (`.124`, Athlon XP 2400+, 2026-09-24)

**First Voodoo 5 numbers for this stack.** ICD 0.1.61/0.1.62 as game-local
`retrogl.dll` over **AmigaMerlin 3.1-R11's** `glide3x` and display driver
(roadmap §17.1 Step 1), against AmigaMerlin's own Mesa 6.3 ICD on the same box,
same boot discipline (one SLI/AA config per clean boot, `v56k_bench.py`,
renderer string read back on every row). fps, 16-bit / 32-bit:

| | 1600×1200 | 1280×960 | 1024×768 | 800×600 | 640×480 |
|---|---|---|---|---|---|
| **Quake II, 4 chips (cfg 5) — ours** | 64.4 / 64.5 | 93.1 / 76.3 | 130.2 / 130.2 | 181.9 / 182.5 | **214.8 / 221.3** |
| Quake II, 4 chips — AmigaMerlin ICD | 60.1 / 60.1 | 83.8 / 84.7 | 113.6 / 113.4 | 148.6 / 152.1 | 168.4 / 175.2 |
| **Quake II, 1 chip (cfg 0) — ours** | 14.8 / 14.8 | 24.5 / 24.5 | 38.7 / 38.7 | 61.5 / 61.5 | **90.6 / 90.6** |
| Quake II, 1 chip — AmigaMerlin ICD | 14.5 / 14.5 | 22.7 / 23.8 | 37.1 / 37.1 | 57.2 / 57.3 | 81.5 / 69.1 |
| **Quake III, 4 chips — ours** | 77.6 / 49.8 | 120.0 / 76.9 | 123.9 / 103.9 | 131.7 / 117.9 | **133.1 / 125.7** |
| Quake III, 4 chips — AmigaMerlin ICD | 79.0 / 51.3 | 116.3 / 75.1 | 120.4 / 101.1 | 119.9 / 110.3 | 122.3 / 115.0 |
| **Quake III, 1 chip — ours** | 24.5 / 7.3 | 37.6 / 15.8 | 56.8 / 30.5 | 84.5 / 50.8 | 119.7 / 75.3 |
| Quake III, 1 chip — AmigaMerlin ICD | hung / 7.3 | 38.8 / 16.0 | 54.9 / 32.8 | 88.1 / 52.9 | 117.9 / 78.8 |

- Quake II is faster on ours in every cell (+2 % fill-bound on one chip, up to
  **+26 %** at 640×480 on four). Quake III is level on one chip and ahead on
  four at 1280×960 and below. cfg 2 ("Dual Chip") reads the same as cfg 5 on
  both ICDs, as it does for every title in the campaign.
- The 32-bit Quake II rows equal the 16-bit ones on both ICDs. **Both ICDs
  render Quake II 32-bit whatever `gl_bitdepth` says** (§5.3): 154 of the
  campaign's 155 Quake II 16-bit logs read `GL PFD: color(32-bits) Z(24-bit)`
  after `using gl_bitdepth of 16`, and the other logged no pixel format. So the
  Quake II "16-bit" column is a 32-bit render on a 16-bpp display mode, not a
  16-bit one (found 2026-12-15; `RETROGL_COLOR16=1`, ICD 0.1.90, is the 16-bit
  route).
- Every Quake II number from before 2026-09-24 in the campaign ran at
  640×480×16 whatever it was labelled (the staged `autoexec.cfg` reset the mode);
  the rows above are the re-measured, mode-verified ones.
- An intermittent crash in AmigaMerlin's `grGlideInit` (dead board mapping)
  hits roughly 1 launch in 10 after long sessions on either ICD; the runner
  retries once and keeps the failed row.
- Raw rows: `../scripts/benchmarks/results/v56k_cleanroom_192.168.1.124/`
  (gitignored, like every campaign CSV); campaign notes:
  [`../docs/v56k-benchmark-plan.md`](../docs/v56k-benchmark-plan.md).

**All ours — the full table, 2026-09-25 (ICD 0.1.75; cfg 0 rows on 0.1.74, the
same code for these paths).** Our ICD + our h5 Glide (C triangle setup) +
AmigaMerlin's display driver, Voodoo 5 6000 on `.124`, fps 16-bit / 32-bit,
generated from `results/…/allours-0175-cfg5/`, `allours-0175-cfg2/`,
`allours-0174-cfg0/`. Quake II "single-pass" is 0.1.75's default
(GL_SGIS_multitexture); "two-pass" is `FX_SGIS_MULTITEXTURE=0`.

| | cfg | 1600×1200 | 1280×960 | 1024×768 | 800×600 | 640×480 |
|---|---|---|---|---|---|---|
| **Quake II single-pass** | 5 (4 chips) | 98.6 / 98.8 | 140.1 / 140.4 | 176.8 / 176.2 | 193.4 / 193.4 | 201.5 / 202.0 |
| **Quake II single-pass** | 2 | 89.6 / 89.8 | 126.5 / 127.6 | 160.4 / 159.9 | 174.4 / 174.7 | 183.7 / 173.3 |
| **Quake II single-pass** | 0 (1 chip) | 25.3 / 25.3 | 40.0 / 40.0 | 63.6 / 63.6 | 101.1 / 101.1 | 147.9 / 147.9 |
| Quake II two-pass | 5 (4 chips) | 64.3 / 64.3 | 92.8 / 92.8 | 132.1 / 132.2 | 186.9 / 187.0 | 228.0 / 225.1 |
| Quake II two-pass | 2 | 58.1 / 58.0 | 83.0 / 83.5 | 119.8 / 119.4 | 166.8 / 169.8 | 206.4 / 206.7 |
| Quake II two-pass | 0 (1 chip) | 14.8 / 14.8 | 23.6 / 23.6 | 37.9 / 37.9 | 61.1 / 61.1 | 90.9 / 90.9 |
| **Quake III** | 5 (4 chips) | 77.6 / 50.0 | 119.2 / 76.0 | 128.6 / 102.9 | 130.1 / 118.4 | 131.5 / 122.1 |
| **Quake III** | 2 | 69.6 / 44.9 | 107.4 / 68.3 | 115.7 / 92.8 | 117.1 / 106.4 | 115.7 / 111.1 |
| **Quake III** | 0 (1 chip) | 24.6 / 7.1 | 37.1 / 14.9 | 56.2 / 30.7 | 83.8 / 50.0 | 118.6 / 74.5 |
| **RtCW** (system ICD) | 5 (4 chips) | 45.9 / 29.4 | — | 97.6 / 64.0 | 102.1 / 80.0 | 102.5 / 87.8 |
| **RtCW** (system ICD) | 2 | 41.7 / 26.3 | — | 87.9 / 56.1 | 91.0 / 72.3 | 90.1 / 78.1 |
| **RtCW** (system ICD) | 0 (1 chip) | 14.6 / 4.0 | — | 33.2 / 18.5 | 48.7 / 29.3 | 70.4 / 37.5 |

- Quake II single-pass on four chips is **+64 % over AmigaMerlin's own ICD at
  1600×1200** (98.6 vs 60.1) and +53 % over this stack two-pass.
- **cfg 2 vs cfg 5 is the boot, not Glide.** In the Glide source
  (`gpci.c`) `SSTH3_SLI_AA_CONFIGURATION` 2 and 5 are the same `default:` case -
  every chip in SLI, no AA - and our Glide asks the miniport for `chips=4` at
  both. On the cfg 5 boot, telling our Glide "2" or "5" gives **77.6 fps in all
  four alternating runs** (Quake III 1600×1200×16); the cfg 2 BOOT gives 69.6.
  So what the registry value changes is how the display driver sets the board up
  at boot, and the published "cfg 2 beats cfg 5" (AmigaMerlin's Glide) and our
  "cfg 5 beats cfg 2" are two Glides meeting the same two boot states.

**All ours (roadmap §17.1 Steps 4-5, 2026-09-24/25): our ICD over OUR h5
Glide** (game-local `glide3x.dll`) and AmigaMerlin's display driver only - no
AmigaMerlin Glide or ICD in the path, confirmed per row by `retrogl.log` naming
the game-local `glide3x.dll`. **Four chips work on our Glide**: the first open
(`glideprobe`, cfg 5) logged `SLI_AA_REQUEST(open) retVal=1 resStatus=1 chips=4
sliEn=1 nlines=8` and every cfg 5 cell below completed. ICD 0.1.66 (1 chip) /
0.1.68 (4 chips), Glide C-trisetup build; fps 16-bit / 32-bit, with the
ICD-over-AmigaMerlin-Glide rows from above for scale:

| | 1600×1200 | 1280×960 | 1024×768 | 800×600 | 640×480 |
|---|---|---|---|---|---|
| **Quake II, 4 chips (cfg 5) — all ours** | 63.9 / 63.8 | 91.7 / 91.7 | 129.3 / 129.3 | 180.8 / 180.9 | **216.8 / 216.6** |
| Quake II, 4 chips — our ICD over AmigaMerlin Glide | 64.4 / 64.5 | 93.1 / 76.3 | 130.2 / 130.2 | 181.9 / 182.5 | 214.8 / 221.3 |
| **Quake III, 4 chips (cfg 5) — all ours** | 77.5 / 50.0 | 118.7 / 75.2 | 128.7 / 102.9 | 130.2 / 118.1 | 128.5 / 123.8 |
| Quake III, 4 chips — our ICD over AmigaMerlin Glide | 77.6 / 49.8 | 120.0 / 76.9 | 123.9 / 103.9 | 131.7 / 117.9 | 133.1 / 125.7 |
| **RtCW, 4 chips — all ours** (ICD 0.1.74 as the system ICD) | 47.5 / 29.7 | — (no 1280×960 mode) | 97.6 / 62.4 | 101.9 / 80.4 | 102.8 / 87.4 |
| RtCW, 4 chips — Wicked3D `openglv5` over AmigaMerlin Glide | crashes | — | 117.9 / 91.9 | 113.3 / 111.5 | — |
| **Quake II, 1 chip — all ours** | 14.8 / 14.8 | 22.3 / 23.5 | 37.7 / 37.7 | 60.6 / 60.6 | 89.3 / 89.6 |
| Quake II, 1 chip — our ICD over AmigaMerlin Glide | 14.8 / 14.8 | 24.5 / 24.5 | 38.7 / 38.7 | 61.5 / 61.5 | 90.6 / 90.6 |
| **Quake III, 1 chip — all ours** | 24.6 / 7.1 | 37.1 / 14.9 | 56.2 / 30.7 | 83.8 / 49.9 | 118.7 / 68.2 |
| Quake III, 1 chip — our ICD over AmigaMerlin Glide | 24.5 / 7.3 | 37.6 / 15.8 | 56.8 / 30.5 | 84.5 / 50.8 | 119.7 / 75.3 |

- **RtCW reaches an ICD only as the SYSTEM ICD on a 3dfx card**: with
  `r_glIgnoreWicked3D 0` (the default) it forces its bundled Wicked3D
  `gl/openglv5.dll`, with 1 it forces `opengl32` - `r_glDriver` never stands
  (WolfMP.exe 0x477ff6/0x478042, read out 2026-09-25). Every earlier RtCW row
  "on" another ICD ran on Wicked3D; the runner now sets the cvar and stages
  `system32\retroicd.dll`. Ours trails Wicked3D there (−17 % at 1024×768×16),
  and **RtCW is GPU-bound on four chips**: ~19 % of the CPU sits in
  `grBufferSwap`'s pending-swap wait (`_grSstStatus` + `_grBufferNumPending`),
  so CPU-side work is not the lever. Two knobs, measured: a 3-deep swap queue
  changes nothing; our default **LOD bias −0.5** (a Voodoo 3-era sharpening
  choice, `FX_LOD_BIAS`) costs 2 % at 16-bit and **9 % at 1024×768×32** - left
  as the default because every earlier row of ours was measured with it. The
  32-bit gap is not like-for-like: **Wicked3D renders 16-bit colour at every
  requested depth** (RtCW's own log: `color(16-bits) Z(16-bit)`), ours renders
  32-bit colour with a 24-bit Z-buffer.
- **Every RtCW row on OUR ICD in this section very probably ran with
  COMPRESSED textures and bilinear filtering** (noted 2026-12-15; the
  Wicked3D row too, as far as its ICD offers compression): WolfMP.exe registers
  `r_ext_compressed_textures` "1", our ICD advertised S3TC (stored as FXT1),
  and .124's `wolfconfig_mp.cfg` held "1" and `GL_LINEAR_MIPMAP_NEAREST`
  until `v56k_tune.py`'s first run on 2026-10-02 (the 0.1.76-era snapshot,
  whose log says `compressed textures: enabled`; these rows' own logs are not
  in the repo). Every RtCW row since runs uncompressed and, since 2026-12-05,
  trilinear - pinned by `v56k_bench.py` from 2026-12-15 - so these are not
  like-for-like with later RtCW rows (`docs/v56k-benchmark-plan.md` ground
  rule 11).
- Level within 3 % almost everywhere; the gaps worth chasing are Quake II
  1280×960 (−9 %) and Quake III 640×480×32 (−9 %).
- Two Quake III launches (of ~40 on our Glide) "hung" inside `grGlideInit`.
  The runner's new `ntsd -pv` stack capture showed it was not a hang: our h5
  Glide had refused a **stale board mapping** and reported it through Glide's
  default callback, `MessageBox(NULL, …)`, hidden behind the fullscreen window.
  The stale slots came from the benchmark runner itself: every Quake II cell
  ended in a force-kill (its `nextserver` was wiped by `demomap`), and a
  force-killed process never unmaps, so the display driver handed its dead
  mapping to the next process that reused the PID. Fixed three ways: the runner
  lets Quake II quit (verified: `UNMAP9x … retVal=1` at exit), the ICD logs a
  fatal Glide error and fails cleanly instead of a dialog (0.1.67), and our
  Glide unmaps under the PID it mapped with (fork `5439bb8`).
- **Quake II on ONE chip, all ours (0.1.74): single-pass 25.3 / 40.0 / 63.6 /
  101.1 / 147.9 fps vs two-pass 14.8 / 23.6 / 37.9 / 61.1 / 90.9** (1600×1200 →
  640×480) - +63..71 % everywhere, so **0.1.75 makes single-pass the default**
  (`FX_SGIS_MULTITEXTURE=0` for two-pass). Quake III (16-bit 24.6 / 37.1 / 56.2 /
  83.8 / 118.6) and RtCW (14.6 / — / 33.2 / 48.7 / 70.4) one-chip rows:
  `results/…/allours-0174-cfg0/`.
- **Quake II single-pass multitexture (ICD 0.1.71-0.1.74, `FX_SGIS_MULTITEXTURE=1`),
  four chips:** 49.3 → **176.3** fps at 1024×768 and 50.8 → **197.5** at 640×480
  after four profiler-found fixes (CHANGELOG 0.1.71-0.1.74). At 1024×768 that
  beats two-pass (132.1) by 33 %; at 640×480 two-pass still leads (228.5, itself
  up from ~215 thanks to 0.1.71). All pixel-identical on the box.
- **CPU-bound, one chip at 320×240** (where four chips sit at 640×480): Quake II
  221.9 fps with Glide's C triangle setup, 225.5 with 3dfx's asm + 3DNow! setup
  (`glide3x_h5_x86.dll`, built with target-derived offsets, fork `c41b50d`);
  Quake III 133.2 vs 133.8. The Glide triangle setup is not where the frame
  time goes. The ICD's own sampling profiler (0.1.67, `RETROGL_PROF`) on that
  Quake III cell: `quake3.exe` 46.8 %, our ICD 20.5 %, our Glide 17.3 % (of
  which triangle submission ~10.7 %), QVM code 6.9 %, `ntdll` 6.5 % - spread
  over many small costs, with no single hot spot (CHANGELOG 0.1.67).

Earlier Voodoo 5 history: on the V5 5500 (2026-08-14) the vintage lane's tuned 0.4.0 ICD
scored 159.5 fps in Quake II 640 against 93.5 for AmigaMerlin's own ICD (itself
Mesa 6.3); our ICD produced no number there — neither over retail Glide nor over
our h5 Glide. On the V5 6000 the box hard-froze during a run of our ICD over
our h5 Glide (2026-09-04) — though that Glide build faulted inside `grGlideInit`
(H1) and never reached board open, so the freeze followed its teardown rather
than any rendering (§16.1). The V5 6000 campaign's reference numbers, which our stack will be
compared against, are AmigaMerlin 3.1-R11 on `.124`
([`../docs/v56k-benchmark-plan.md`](../docs/v56k-benchmark-plan.md)).

### 13.4 How results are recorded

The `driver-bench` skill (`../.claude/skills/driver-bench/run_bench.py`) writes
each run to the SpecPicks database — one row per measurement in
`retro_benchmark_runs` with a `driver_stack` JSON (display driver, glide3x, ICD,
ICD version, `GL_RENDERER`, `stack_composition` = `ALL-RETRO3DFX` or `HYBRID`
from system32 fingerprints, or a `--stack-name` override, and whatever
`--changes` text was passed, often empty) — plus a JSON copy in
`../benchmarks/`. **Its `glide3x` field is wrong in every record**: the
fingerprint loop overwrites it with the `3dfxv5d.dll` probe (hence
`unrecognized (None B)`), and it never looks at the game-local Glide that
actually loads.

**The Voodoo 2 lane is not in either place.** `deploy/q2bench171.py` writes JSON
to the gitignored `deploy/bench-results/` and never to SpecPicks; only six early
2026-08-29 runs survive (in the `cvg` worktree), and the shipping numbers
(57.2 / 80.5 / 37.2 / 92.9) exist only as prose — `OPTIMIZATIONS-VOODOO2.md`,
the CHANGELOG, `retro-3dfx/FINDINGS.md` and the `.171` machine doc. No JSON or
SpecPicks row holds them.

**Known bug (T1):** `driver-bench`'s version regex still expects
`[retro3dfx x.y.z]`, so a current build is recorded as `driver_version=unknown`
unless `--driver-version` is passed (§16).

---

## 14. Screenshots

Every frame below was **rendered by our OpenGL ICD on the Voodoo 3 in `.124`**
and captured by the game engine itself (Quake's `screenshot`/`timedemo`
capture, 640×480, 16-bit). Their provenance was re-derived on 2026-09-23 from
the commit that added each file and the benchmark JSON of the run that wrote
it, and a second reviewer tried and failed to refute each attribution.

**Two honest limits.** In all of them the Glide underneath was **not our Glide
fork**: for the 0.1.5, 0.1.16, 0.1.19 and 0.1.30 frames it was AmigaMerlin's
retail `glide3x.dll` (the "hybrid" stack of July); for the 0.1.6 frame the run
recorded a vintage-H5-built `glide3x`, though a game-local AmigaMerlin copy may
have shadowed it. And **no screenshot exists of our own Glide rendering, or of anything on
the Voodoo 2** — capturing those is on the list for the next hardware session.
The ICD's default gamma 1.3 is loaded into the card's DAC, so it is not visible
in an engine capture; these frames show geometry, texturing and filtering, not
the gamma change. What the DAC really applies is read with `vcrctl fbshot --clut`
(since 2026-12-15): for DOOM 3, which sets its own ramp, the table holds that ramp
exactly ([`vcr-kmd/evidence/perf_1220/d3_clut/`](vcr-kmd/evidence/perf_1220/d3_clut/README.md)).

<table>
<tr>
<td width="50%"><img src="../benchmarks/quality_192.168.1.124_q3dm1_retro3dfx-0.1.5.png" alt="Quake III q3dm1 on our ICD 0.1.5"/></td>
<td width="50%"><img src="../benchmarks/quality_192.168.1.124_q3dm1_allours-0.1.6.png" alt="Quake III q3dm1 on our ICD 0.1.6"/></td>
</tr>
<tr>
<td><b>Quake III Arena, q3dm1 — ICD 0.1.5, 2026-07-16.</b> Our ICD over AmigaMerlin's XP display driver and <code>glide3x</code>. The "pristine" reference every later capture was diffed against.</td>
<td><b>Quake III Arena, q3dm1 — ICD 0.1.6, 2026-07-17.</b> The self-built-stack milestone: our ICD over the vintage H5 display driver built from source, with a non-clean-room <code>glide3x</code> (most likely the AmigaMerlin copy in the game folder). Mean difference from 0.1.5: 4.1/255 (animation only).</td>
</tr>
<tr>
<td><img src="../benchmarks/quality_q3dm1_0.1.30_stable.png" alt="Quake III q3dm1 on our ICD 0.1.30"/></td>
<td><img src="../benchmarks/q2_retrogl_0.1.16_base1_640x480_quality.png" alt="Quake II base1 on our ICD 0.1.16"/></td>
</tr>
<tr>
<td><b>Quake III Arena, q3dm1 — ICD 0.1.30, 2026-07-18.</b> The "stable quality baseline" after the review round (gamma/dither defaults, alpha formats, −0.5 LOD bias), over AmigaMerlin's <code>glide3x</code> and the vintage H5 display driver.</td>
<td><b>Quake II, base1 — ICD 0.1.16, 2026-07-18.</b> The first Quake II frames on our ICD (<code>gl_driver retrogl</code>), over AmigaMerlin's <code>glide3x</code> staged next to <code>quake2.exe</code>. The two console lines at the top are the engine confirming its own capture.</td>
</tr>
<tr>
<td><img src="screenshots/q3-menu-icd-0.1.19-voodoo3-2026-07-18.png" alt="Quake III main menu on our ICD 0.1.19"/></td>
<td></td>
</tr>
<tr>
<td><b>Quake III Arena, main menu — ICD 0.1.19, 2026-07-18.</b> The release-quality check (<code>[retro3dfx 0.1.19]</code>, commit <code>0d78252</code>), over AmigaMerlin's <code>glide3x</code>. Recovered from git history: <code>driver-bench</code> writes fixed file names, and the vintage lane overwrote <code>quality_menu.png</code> the next day.</td>
<td></td>
</tr>
</table>

Also ours but not shown: `quality_q3dm1_0.1.22_gamma-dither.png` (ICD
0.1.21/0.1.22, 2026-07-18) and `quality_q3dm1.png` (most likely 0.1.31,
2026-07-21) are near-identical q3dm1 frames; `quality_shot.png` is our ICD
from the unmerged 0.1.10 `opt/sse-emit` experiment. **`driver-bench
--screenshot` writes fixed names with no box or version, so the two lanes
overwrite each other — rename every capture.**

Other images in `../benchmarks/` and `~/development/retro-3dfx/optimized/` look
similar but are **not** this stack: `quality_q3dm1_16bit_max.png`,
`_32bit_max.png`, `_exp32.png` and `quality_menu.png` are the vintage SGL ICD on
the Voodoo 5 5500 (`.143`); everything in `retro-3dfx/optimized/` — including
files named `…_0.1.1.png` to `…_0.1.4.png`, which use the vintage lane's own
early 0.1.x numbering — is the vintage lane.

---

## 15. Change history — optimizations, fixes and changes, with dates

Every change, fix, optimization and rejected experiment, with its date, the
version it shipped in, what it measurably did, and whether it is in the build
today. Compiled on 2026-09-23 from the fork histories, this repo's history,
`CHANGELOG.md`, the optimization logs, the benchmark JSONs and
`retro-3dfx/FINDINGS.md`, and every date was re-checked against its source by a
second reviewer. Measurements are Quake III `timedemo four` or Quake II
`demo1`, 16-bit; "V3" = `.124`'s Voodoo 3 (Pentium III 845 MHz), "V2" =
`.171`'s Voodoo 2 (Pentium 4 2.8 GHz). The 2026-09-24..27 rows (the h5 Glide
on the Voodoo 5 6000 and our kernel driver `vcr-kmd`) were added on 2026-09-27
from `git log`, the fork's log and [`vcr-kmd/README.md`](vcr-kmd/README.md);
"V5 6000" = `.124`'s Voodoo 5 6000 (Athlon XP 2400+).

**Status key:** ✅ in the current build · ⚙️ in the build, off by default ·
❌ rejected / reverted · ⚠️ **lost** — shipped once, in no source today ·
📝 written, not applied · 📌 historical event · 🧩 in the fork's source, in no
deployed DLL yet (it may be built, and may have run on a board: the row says
which). Corrected 2026-12-24: it read "in no built or deployed DLL", while
rows such as 0.1.104 and 094i, built and gated on `.124`, carry 🧩.

### 15.1 Timeline

```mermaid
timeline
    title July 15 to 20 · from nothing to a self-built stack
    07-15 : Open Glide cross-builds on Linux : fxD3D milestones M1 and M2
    07-16 : Forks created : Quake III runs on our ICD : ICD 0.1.1 to 0.1.6
    07-17 : Self-built stack beats AmigaMerlin, 58.8 fps : SSE experiments rejected
    07-18 : Quake II, UT99 and CS 1.6 on our ICD : review round 0.1.20 to 0.1.30
    07-20 : 0.1.31 keeps Glide alive across vid_restart
```

```mermaid
timeline
    title July 21 to 28 · our own Glide renders
    07-21 : Renamed voodoo-cleanroom : dual-ABI Glide exports
    07-22 : Our Glide renders Quake III
    07-23 : Our Glide at parity with retail : deployed on .124
    07-24 : retrogl.log tracer : CS 1.6 and MOHAA OpenGL : fxD3D M4a to M4c-1
    07-25 : glide3x naming trap found : fxD3D M4c-2
```

```mermaid
timeline
    title August · new cards and lost code
    08-03 : 0.1.34 refresh and 0.1.35 cursor, later lost
    08-04 : Our glide2x runs Unreal Gold
    08-11 : Voodoo 3 removed from .124
    08-14 : First Voodoo 5 5500 attempt fails
    08-29 : Voodoo 2 lane on .171 : 0.1.41 to 0.1.60 : 51.0 to 57.2 fps
```

```mermaid
timeline
    title September · the Voodoo 5 6000
    09-04 : Voodoo 5 6000 attempt freezes the box : fork clone re-created
    09-12 : All Glide lanes rebuilt : glideprobe
    09-15 : Voodoo 5 6000 moved into .124
    09-23 : h5 TLS bug found : retro-3dfx opened for work : this page
```

```mermaid
timeline
    title September 24 to 27 · the whole stack is ours
    09-24 : h5 Glide fixes H1 to H7 and G3 open the V5 6000 : ICD 0.1.62 to 0.1.66
    09-25 : All ours on four chips : ICD 0.1.67 to 0.1.75
    09-26 : vcr-kmd drives the V5 6000 in 123 of 123 modes : Quake II on our ICD, Glide and kernel : 4-chip SLI at parity : AA cfg 1, 3 and 7 wedge the box
    09-27 : AA safety net in the kernel and the Glide fork : flip completion rule : integration build on the 86Box Voodoo 3
```

```mermaid
timeline
    title September 28 to December 8 · AA in games, and System Shock 2 on Glide
    09-30 : In-game AA 2x, 4x and 8x on four chips
    12-05 : cvg Glide 2 for a 166 MHz Pentium
    12-06 : ICD 0.1.86 drops the forced LOD bias, RtCW 21.5 percent faster
    12-07 : ddglide puts System Shock 2 on Glide, 99.9 fps against 32 on Direct3D
    12-08 : ddglide renders it at 1280x960 in 32 bpp
```

```mermaid
timeline
    title December 15 to 20 · DOOM 3 on a 2000-era chip
    12-15 : fbshot shows the colours the monitor gets : ICD 0.1.89 compresses textures by default : ICD 0.1.93 runs the stock DOOM 3
    12-16 : ICD 0.1.94 : Glide 094 becomes system32's Glide
    12-17 : ICD 0.1.95 to 0.1.98, DOOM 3 at 12.1 fps : its glass matches a full-OpenGL reference : a new FXT1 encoder : Glide's on-screen statistics
    12-18 : ICD 0.1.99 draws skies and reflections : our g2on3 is system32's Glide 2 : our own splash
    12-19 : Voodoo 2 Glide 3 with our splash, in the VM : DOOM 3 launchers keep the bump relief : 16-bit textures worth 7 to 12 percent at 32 bpp
    12-20 : ICD 0.1.100 is the system ICD, DOOM 3 12.1 and Quake III 133.9 fps : the Voodoo 2 bench stops killing Quake II
```

```mermaid
timeline
    title December 21 to 23 · gates on the V5 6000, 3dfx's picture on the Voodoo 2
    12-21 : ICD 0.1.104 and Glide 094i pass their gates, not deployed : our Glide 3 runs on the Voodoo 2 itself : rounded 16-bit texels pass their gate : the magenta stripes under 3dfx's MiniGLs were our Glide's, fixed
    12-22 : ICD 0.1.105 gate, DOOM 3 2.42 percent faster : Glide 094k and the UE1 gate pass : the CPU writes 940 bytes ahead of the bus : the Voodoo 2 draws 3dfx's dither, deployed for Quake II
    12-23 : ICD 0.1.106-quality passes its gate : Quake II on the Voodoo 2 equals 3dfx's frames in every pixel : the shadow FIFO's measurements say go, RtCW 13.8 percent predicted
```

None of the December 21 to 23 builds for `.124` is deployed. ICD 0.1.104 with Glide 094i (or 094k) is
step `deploy0104`, held for the user's decision (`vcr-kmd/evidence/perf_1221/deploy0104/`).
On the Voodoo 2, only Quake II runs our Glide 2; every other `.243` title runs 3dfx's 3.02.02.

### 15.2 OpenGL ICD (MesaFX fork)

| Date | Version | Change | Kind | Measured effect | Status |
|---|---|---|---|---|---|
| 2026-07-16 | — | Forked MesaFX-6.2 at `fd191eb`; builds with mingw gcc 13 (`8da4e93`) | build | — | ✅ |
| 2026-07-16 | — | **Retail-ABI relink** (`build-mesafx-retail.sh`): the ICD binds retail `glide3x`'s `_grFoo@N` names | fix | Quake III on the V3 moves from Microsoft's software GL to hardware — first accelerated frame through our ICD | ✅ |
| 2026-07-16 | 0.1.1 | Version stamp in `GL_RENDERER`; baseline | build | Q3 53.7 / 50.4 / 38.7 fps at 640 / 800 / 1024 (hybrid, untuned) | ✅ |
| 2026-07-16 | 0.1.2 | `-march=pentium3 -mfpmath=sse`; branchless SSE colour pack `fx_pack_ub` (7 sites) | optimization | Q3 640: 53.7 → 54.2 (+0.9%); 1024 flat. **The ICD now needs SSE** | ✅ tested |
| 2026-07-16 | 0.1.3 | Batched triangles: one `grDrawVertexArrayContiguous` per buffer; 768-vertex indexed chunks | optimization | Q3 640: 57.6 → 58.1 (+0.9%, tuned env). Not a "vertex cache" — that label belongs to the vintage lane's 0.1.3 | ✅ |
| 2026-07-16 | 0.1.4 | Set swap defaults with `_putenv` before `grGlideInit` | optimization | **None** — retail Glide snapshots its environment at DLL load | ✅ (inert) |
| 2026-07-16 | 0.1.5 | Glide state shadow cache (clamp, filter, mipmap, source, colour/alpha combine) | optimization | Q3 640: 54.2 → 54.9 (+1.3%; the CHANGELOG says +0.7%) | ✅ |
| 2026-07-16 | 0.1.6 | Read `FX_GLIDE_SWAPINTERVAL` with our own C runtime, default 0 | fix | **None over the hybrid** (Q3 1024 stayed 38.7): retail Glide ignores the swap argument. The +32% (38.7 → 51.0/51.3) came from forcing `FX_GLIDE_SWAPINTERVAL=0` over a machine-wide `=1` — first in the launcher environment (51.0), then in `Session Manager\Environment` on `.124`; the 07-17 self-built 51.3 was measured after that change | ✅ (inert on hybrid) |
| 2026-07-17 | 0.1.6 | 📌 "ALL-RETRO3DFX" milestone: our ICD + H5-source `glide3x` + H5-source display driver replace AmigaMerlin | milestone | Q3 **58.8** @640, **51.3** @1024 — +32.6% over the untuned hybrid at 1024, +16% over the era 3dfx ICD (44.3) | 📌 |
| 2026-07-17 | 0.1.7 | `-O3 -funroll-loops` | experiment | 58.7 vs 58.8 — nothing | ❌ |
| 2026-07-17 | 0.1.8 | SSE 4-wide clip test + `rcpps` perspective divide | experiment | **37.9 vs 58.8 (−35%)** | ❌ |
| 2026-07-17 | 0.1.9 | Same, transpose-load fixed | experiment | 38.8 @640 — still a regression | ❌ |
| 2026-07-17 | 0.1.10 | SSE `movaps` viewport emit | experiment | 58.5–58.7 vs 58.8 — nothing | ❌ |
| 2026-07-17 | 0.1.11 | Default −0.5 texture LOD bias (`FX_LOD_BIAS`) | quality | Sharper textures, no fps cost | ✅ (bug I4) |
| 2026-07-18 | 0.1.12–0.1.19 | Quake II `ref_gl` hang: diagnostic traces; pump window messages before `grSstWinOpen` | fix | Pump kept (no change on its own); a display-mode reset tried and reverted | ✅ / ❌ |
| 2026-07-18 | 0.1.16 | Quake II: stage the known-good `glide3x.dll` beside `quake2.exe` | deploy fix | Q2 640: **95.5 on our ICD vs 75.7 on the stock 3dfx MiniGL (+26%)** | 📌 |
| 2026-07-18 | 0.1.16–0.1.20 | `FX_NO_PALETTED_TEXTURE`, `FX_NO_MULTITEXTURE`, `FX_TRACE_TEX` knobs | diagnostic | — | ⚙️ |
| 2026-07-18 | 0.1.20–0.1.21 | Code review round: default gamma 1.3, forced 4×4 dither, ARGB1555 pixel formats, `wglUseFontBitmapsW`, `MESA.LOG` guard, debug output gated | quality/fix | Gamma and dither cost nothing (Q3 59.1 @640 on 0.1.21; later knob sweeps Q3 58.6–58.9, Q2 95.5–96.6). **The alpha formats dropped Quake II to 76.8 fps @640** — fixed in 0.1.22 | ✅ (bug I3) |
| 2026-07-18 | 0.1.22 | Fix the Quake II regression the alpha formats caused: map 24/32-bit requests by board type | fix | Q2 640: 76.8 → 95.4/96.7 | ✅ |
| 2026-07-18 | 0.1.22 | UT99 on our ICD (`System\opengl32.dll`) instead of Microsoft's software GL | deploy | ~67 fps in game at 1024 vs single digits | 📌 |
| 2026-07-18 | 0.1.23–0.1.30 | Windowed Glide path (`fxwindow.c`, `FX_WINDOWED`, `FX_WINDOWED_LOG`) | feature | Fullscreen unaffected; the windowed path never completed | ⚙️ |
| 2026-07-20 | 0.1.31 | **Keep Glide initialised across context re-creation** (`vid_restart` wedge); `FX_GLIDE_SHUTDOWN=1` restores the old behaviour | fix | No regression (Q2 96.0, Q3 58.7 @640) | ✅ |
| 2026-07-21 | 0.1.31 | 📌 Stability campaign, 4 engines × 3 resolutions, zero crashes | validation | Q2 96.5/69.5/47.1 · Q3 ~58/~58/50.9 · RtCW 56.0/48.1/31.8 · UT99 35.6/24.4/23.0 | 📌 |
| 2026-07-21 | 0.1.31 | 📌 Hexen II runs on our ICD where its bundled MiniGL crashes | validation | 109.9 fps @640, 48.7 @1024 | 📌 |
| 2026-07-21 | 0.1.32 | Renderer brand `[retro3dfx 0.1.N]` → `[voodoo-cleanroom 0.1.N]` | build | — | ✅ |
| 2026-07-24 | 0.1.32 | `C:\retrogl.log` crash-safe tracer | diagnostic | Root-caused the July games bring-up | ✅ (always on, I7) |
| 2026-07-24 | 0.1.33 | `DllMain` load marker → **CS 1.6 and MOHAA OpenGL on our ICD** via a game-local `opengl32.dll` | diagnostic | `grSstWinOpen` + `wglCreateContext` succeed for `hl.exe` and `MOHAA.exe` | ✅ |
| 2026-08-03 | 0.1.34 | Fullscreen at the monitor's highest refresh instead of 60 Hz (`fxBestRefresh`) | fix | CS 1.6: 60 → 100 Hz | ⚠️ **lost** |
| 2026-08-03 | 0.1.35 | Software cursor in fullscreen Glide (`fxDrawCursorOverlay`, `FX_CURSOR`) + `FX_DUMP_FRONT` | fix | CS 1.6 menu cursor visible | ⚠️ **lost** |
| 2026-08-04 | 0.1.35 | 19 stale game-local ICD copies found and updated on `.124` | deploy | every updated game reports `[voodoo-cleanroom 0.1.35]` (SiN deliberately kept on its bundled MiniGL) | 📌 |
| 2026-08-29 | 0.1.41 | **Voodoo 2 lane**: the ICD runs on `.171` over the stock Glide 3.03.00; `GL_SGIS_multitexture` shim (opt-in) | milestone | Q2 640: 51.0 (stock MiniGL 91.1, re-verified at 90.7 in 0.1.42; Intel 865G 58.8) | ✅ / ⚙️ |
| 2026-08-29 | 0.1.42 | `wglGetProcAddress` searches our table before Mesa's (glapi invents stubs for unknown names) | fix | SGIS path goes from never finishing to 30.9 fps | ✅ |
| 2026-08-29 | 0.1.44 | **Stop advertising `GL_EXT_point_parameters`** (not accelerated) | optimization | Q2 V2 640: **51.0 → 57.2 (+12.2%)**, zero variance | ✅ |
| 2026-08-29 | 0.1.52 | `-static-libgcc`; separate `-march`/`-mtune`; `grTexCombine` shadowed; `FX_PROFILE` | build/diag | Neutral (57.2); prevents a silent `LoadLibrary` failure | ✅ |
| 2026-08-29 | 0.1.52 | Five theories for the multitexture cost: TMU thrash (34.0 → 34.1), client-texture flush (32.0 → 32.9), per-vertex texcoords (31.9 → 32.3), redundant `grTexCombine` (profiler: 0 issued per frame), `MESA_CODEGEN` (30.2 vs 30.5). Separately, a partial-texture-download idea for the two-pass path was retired by its +0.7% ceiling | experiments | none explains it | ❌ |
| 2026-08-29 | 0.1.58 | Whole-frame profiler: SGIS off 17.5 ms vs on 31.2 ms; "cost is not in our driver" — **retracted in 0.1.60** | diagnostic | — | ⚙️ |
| 2026-08-29 | 0.1.60 | Ceiling tests: `r_fullbright 1` → 92.9 fps; the lightmap pass is 6.72 ms, 38% of the frame | diagnostic | Single-pass multitexture would beat the MiniGL (+62% ceiling) | 📌 |
| 2026-09-04 | 0.1.61 | Renderer re-stamp only (no code change); the fork clone was re-created the same day | build | — | ✅ |

Build numbers 0.1.36–0.1.40, 0.1.43, 0.1.45–0.1.51, 0.1.53–0.1.57 and 0.1.59
were consumed by experiment builds (every `.buildnum` bump is one build,
successful or not) and have no CHANGELOG entry; the refuted experiments are
summarised in the 0.1.52 and 0.1.58 rows. `FX_PROFILE` first shipped in 0.1.52
(`OPTIMIZATIONS-VOODOO2.md` says 0.1.53+), was extended to the whole frame in
0.1.58 and to `glBegin`..`glEnd` in 0.1.60.

0.1.62–0.1.75 (2026-09-24/25, the first Voodoo 5 6000 numbers through Quake II
single-pass multitexture by default) and 0.1.76–0.1.82 are in
[`CHANGELOG.md`](CHANGELOG.md) and §13.3; they are not tabulated here yet.
**0.1.83 (2026-10-03) moved the build tag from `GL_RENDERER` to `GL_VERSION`**
(`1.2 Mesa 6.2.2 [voodoo-cleanroom 0.1.83]`). id Tech 3 and Torque remember
the renderer string and drop to their low graphics preset when it changes, so
every earlier build reset Quake III, RtCW, SoF II, JKA and Tribes 2 on update.
**0.1.84 (2026-10-03) hands Glide the drawable's top-level window**: DirectDraw
exclusive mode refuses a WS_CHILD, so a game drawing into a child of its window
(Serious Sam TFE with `ogl_bExclusive=0`) got no context and exited.
**0.1.85 (2026-10-03)** was an `-mtune=athlon-xp` A/B build of the same source:
at most +0.6%, not adopted. **0.1.86 (2026-12-06) stops forcing a -0.5 LOD bias
at every texture setup.** The spec's mip choice and the game's own
`GL_TEXTURE_LOD_BIAS_EXT` now stand, and `FX_LOD_BIAS` still forces one. On the
V5 6000 (4 chips, 1024x768x32) RtCW went 52.5 → 63.6 fps and Quake III
94.0 → 97.5. **0.1.87 (2026-12-15, `RETROGL_STRIPS`)** sent triangle strips or
exact fans and gained nothing (off 108.3, fans 106.6, strips 108.5 fps); it was
dropped and no later build carries it. **0.1.88 (2026-12-15)** added two opt-in switches:
- `RETROGL_EXT_SHADOW=1` skips a Napalm combine-extension call or STW hint that
  repeats the last one Glide got: Quake III 1024x768x32 109.7 fps against 0.1.86's
  107.8 / 108.4 (+1.3-1.6%).
- `RETROGL_EAGER_TEX=1` downloads a texture when it is specified: 107.8, no gain.

**0.1.89 (2026-12-15) turns the state shadow on by default** (off: `0` / `off`).
It adds `RETROGL_TEXCOMPRESS`:
- the default, "game decides", stores a game's request for a specific compressed
  format (S3TC/DXTn, FXT1) as FXT1;
- `0` stores it uncompressed;
- the 3dfx Control Panel (2.2.0 on) has the row.

It ran on `.124` (`d1bcbea3`): Quake III 109.7 fps uncompressed, 116.7
compressed, 107.8 with the shadow off; Quake II 1024x768x32 read 171.3.
**0.1.90 (2026-12-15)** adds `RETROGL_COLOR16=1` (opt-in): a 24/32-bit
pixel-format request on a display of 16 bpp or less is matched 16-bit, so Quake
II's `gl_bitdepth 16` renders 16-bit (every earlier Quake II "x16" row was a
32-bit render). **0.1.91 (2026-12-15) is 0.1.90 plus the 0.1.89 review fixes**
(fork `retro3dfx-091` `841ae17` = `d10bcc6` + `eda63f9`; built `ecfe084e`, NOT yet
run on hardware). The review found that Mesa's `FX_TC_NAPALM` block was compiled
into no build, so a game asking through `GL_ARB_texture_compression`'s generic
formats (Serious Sam's "Compressed" texture quality) got 32-bit textures in every
build up to 0.1.90. 0.1.91 makes that test at run time on a Voodoo4/5 2D texture,
counts every compressed request in the log, and reads `false` / `no` as shadow-off
words too, naming a value the switch does not know. One build of these fixes
(`2358bd33`) was made as a second "0.1.89" and never shipped. Details:
[`CHANGELOG.md`](CHANGELOG.md).

**The candidates after 0.1.100 (2026-12-19 to 2026-12-23), in date order.** None of them is
deployed: `.124`'s system ICD and every game-local copy was 0.1.100 (`aa5b20e2`) until 2027-01-02, when 0.1.106-pgo124h (`5599d4d2`) replaced it (`vcr-kmd/evidence/perf_1229/deploy0106pgo/`), and 0.1.107-pgo124h (`db0685a6`, trilinear by default) replaced that at 11:19 (`vcr-kmd/evidence/perf_0102/deploy0107c/`). Each gate
ran on `.124` in one clean boot, cfg 5 (4 chips, no AA), with its arms interleaved, unless the row
says host. Evidence folders are under `vcr-kmd/evidence/`; the CHANGELOG has not caught up with
these builds yet.

| Date | Version | Change | Kind | Measured effect | Status |
|---|---|---|---|---|---|
| 2026-12-19 | 0.1.101-cull1 | `RETROGL_CULL=1`: the ICD drops a back face before Glide sees it, only when the sign of its area is beyond rounding doubt; `RETROGL_PROF_FRAME` keeps only the profile samples of frames under a time limit (fork `retro3dfx-0101-cull` `6783591`, test build `2feaecd3`) | optimization | 940,800 of 3,180,660 triangles (29.6 %) dropped in the ICD, and no speed change: Quake III 1024x768x16 152.6 / 152.1 against 152.3 / 152.5, RtCW the same. Glide's own cull was already cheap (`perf_1219/cull/`) | ❌ not shipped; the switch stays in later candidates, off unless set |
| 2026-12-20 | 0.1.101-cull3 | `RETROGL_TRILINEAR=dither`: a `*_MIPMAP_LINEAR` texture drawn with the chip's LOD dither (`grEnable(GR_ALLOW_MIPMAP_DITHER)`), the way Wicked3D's RtCW ICD draws trilinear (fork `c5ffa25`, `36a5455b`). The cull2 build (`7d7a37e3`) never reached the chip, so its "free" result measured nothing | quality | the hard mip line on Quake III's floor becomes a band of stipple (151,395 px differ at 32 bpp), at a cost of 1.5-8.6 %: RtCW 32 bpp -8.6 %, RtCW 16 bpp -2.4 %, Quake III 32 bpp -1.5 % (`perf_1219/trilin/`) | 🧩 opt-in; whether the band is worth the cost is the user's decision |
| 2026-12-20 | 0.1.100-stkprof1 | `RETROGL_PROF_STACK`: the frame-gated profiler also walks each sample's stack (fork `retro3dfx-0100-stkprof` `e257237`, `c5d20c52`) | diagnostic | 4.9 % of Serious Sam TSE's demo frame was registry reads of `FX_GLIDE_A0_READ_ABORT` inside our h5 Glide, four per LFB read lock and unlock; that became Glide's ENV-ONCE ([§15.3](#153-glide-fork-and-build-pipeline)). It also showed that the earlier TSE profile counted the level load (`perf_1220/stkprof/`) | 🧩 in 0.1.104, off unless set |
| 2026-12-20 | 0.1.102-strips1 | `RETROGL_STRIPS`: an indexed chunk sent as strips where the game's triangle lists chain (fork `retro3dfx-0102-strips` `920ded0`, `98837d9c`) | optimization | no gain at the default chains of 4: Quake III -0.7 %, RtCW -0.1 %, with 30 % of RtCW's listed triangles sent as strips; strips of 2 read +0.9 % and +3.3 % in one cell each; 3 px at 32 bpp moved 2 LSB. `glidelab tris` says why: the triangle path is bound by the bytes it sends, about 230 MB/s, and from strips of 4 up the chip's setup stops at 3.78 M triangles/s (`perf_1220/strips/`, `perf_1220/tris/`) | 🧩 opt-in, off |
| 2026-12-20 | 0.1.103-ubcolor1 | `RETROGL_UBCOLOR`: a `GL_UNSIGNED_BYTE` colour array goes into the vertex as its own bytes when only the emit reads it, instead of the round trip through floats (fork `retro3dfx-0103-ubcolor` `dfcd559`, `b8beea1c`) | optimization | Quake III 1024x768x16 +2.8 % (152.45 → 156.75), RtCW +2.9 %, RtCW 640x480 +4.7 % (104.2 → 109.1), the same pixels; TSE about +1.5 %; Quake II and Counter-Strike never take the path. DOOM 3 ran 3.4 % slower with `RETROGL_STRIPS=2` also on, and the strips alone were that loss (`perf_1220/ubcolor/`, `perf_1221/d3stk/`) | 🧩 on by default from 0.1.104 |
| 2026-12-21 | **0.1.104** | 0.1.103-ubcolor1 + the stack profiler, with `RETROGL_UBCOLOR` on by default; `RETROGL_CULL`, `RETROGL_TRILINEAR`, `RETROGL_STRIPS` and `RETROGL_PROF_STACK` off unless set (fork `retro3dfx-0104` `372aa8a`, `c8a1f86d`, 2,930,718 B) | release candidate | **gate passed**: against the same DLL with the switch off, Quake III 1024x768x16 +2.8 % (156.4-156.7 against 152.2-152.3), TSE +1.8 % (50.1-50.2 against 49.1-49.3), Quake III 32 bpp +0.4 %, the rest equal; the 32 bpp frames are 0 px apart (`perf_1221/icd0104/`) | 🧩 passed, **not deployed**: `deploy0104` waits on the user |
| 2026-12-21 | 0.1.105 candidate TEXROUND | `RETROGL_TEXROUND`: 16-bit texels rounded for the texture unit's MSB replication, not truncated (fork `retro3dfx-0105-texround` `54b8096`, `088f007`; `d5f799ba`) | quality | **gate passed** (21:30-21:47): speed -0.02 % at 1024x768x16 and -0.39 % at 800x600x16, inside the spread; Quake III's 16-bit-texture frames closer to the 32-bit-texture reference by 3.32 dB at 32 bpp (43.23 against 39.90) and 2.06 dB at 16 bpp (37.27 against 35.21), the dark bias gone (`perf_1221/icd0105tr/`) | 🧩 in 0.1.105 |
| 2026-12-21/22 | 0.1.105 candidate xstrips3 | `RETROGL_STRIPS` with an exact rule, on by default: strips (fans) only where they draw the list path's own pixels (fork `retro3dfx-0105-xstrips`, `d8de66ed`) | optimization | gate 23:38 → 01:14: Quake III 16 bpp -1.5 %, RtCW 640x480 -1.5 %, TSE -1.2 %. Its fans average 2.06 triangles in Quake III and 2.01 in TSE, too short to pay for themselves (`perf_1221/icd0105_xstrips/`) | ❌ not adopted |
| 2026-12-22 | 0.1.105 candidate D3PALSSE | DOOM 3's DOT3 palettes built with SSE1, bit-exact to the integer builders on the host (`RETROGL_D3PALSSE`; fork `23cec7e`, `68ab24f1`) | optimization | **gate passed** (01:14-02:04): DOOM 3 640x480x32 +0.69 % (12.0134 against 11.9311 fps), every on cell faster than every off cell; the palette code 1.52 % → 0.71 % of the samples; in the last cell on the box, 627,045 of 746,857 palettes were built with SSE (`perf_1221/icd0105_d3sse/`) | 🧩 in 0.1.105 |
| 2026-12-22 | 0.1.105 candidate COMPACT2 | `RETROGL_COMPACT2`: the `glDrawElements` compaction in fewer passes over memory. One pass over the indices finds the range and numbers a one-chunk gather, which copies in blocks of 32 vertices with `prefetcht0` (fork `retro3dfx-0105-compact2` `a3ae636`, `e4ab146`, `75bdf70`; `aef9f5ec`) | optimization | host: it hands Mesa 0.1.104's draws on every one of 91,758. The first build (`73ab8da8`) had no prefetch at all: GCC 13 had deleted the calls (fixed in `e4ab146`). On the card, in 0.1.105's gate: DOOM 3 +1.66 % (`perf_1221/icd0105_compact2/`, `perf_1222/icd0105_d3redo/`) | 🧩 in 0.1.105 |
| 2026-12-22 | **0.1.105** | 0.1.104 + TEXROUND + D3PALSSE + COMPACT2; the exact strips are not in it (fork `retro3dfx-0105` `b42ed8d`, `a73eb2b5`, 2,940,243 B, no SSE2) | release candidate | gate 16:50-21:04, its DOOM 3 rounds again 21:04-21:57 (a force-killed run had lost DOOM 3's CD key file): **14 of 16 criteria pass, and no cell that ran undisturbed shows it slower or wrong.** DOOM 3 640x480x32 12.536 against 12.239 fps (+2.42 %, faster in every cell; COMPACT2 alone +1.66 %), Quake II +0.30 % (173.50 against 172.98), Quake III 16 bpp +0.27 %, 32 bpp equal, TSE -0.17 % (inside the noise); 16 bpp pictures differ only where TEXROUND rounds. RtCW and Counter-Strike had no verdict: one 0.1.104 RtCW run "stalled", and Counter-Strike ran 22-32 % slower for the rest of the boot after Serious Sam was force-killed (`perf_1221/icd0105/`, `perf_1222/icd0105_d3redo/`). **2026-12-23: the "stall" was a misread** - the frame window held the map load; re-read against the game's own clock, RtCW passes, +0.25 % (`perf_1222/icd0105_d3redo/reread_1223_summary.txt`) | 🧩 **not deployed**; Counter-Strike open |
| 2026-12-23 | 0.1.105, RtCW and Counter-Strike | the gate's two open verdicts in a boot with no forced kill before them, then the forced-kill slowdown diagnosed across two more boots | gate | ran 01:58-03:11. RtCW: two 0.1.104 frame records read from the wrong window (44.9 and 44.1 fps for 105.8 and 105.9); `gatesum.py` now checks each window against the game's clock, and the re-read PASSES, 105.92 against 105.80 fps (+0.11 %). Counter-Strike: no verdict - after each of three reboots it needed about eight runs to reach full speed (43 -> 130 fps), with no forced kill before it. The diagnosis: no forced kill happened (TSE closed by itself both times), so no contrast (`perf_1222/icd0105_rtcs/`) | done; CS open |
| 2026-12-22/23 | **0.1.106-quality** | five defects fixed on 0.1.104: I4 (one LOD-bias rule for both TMU paths; the application's own bias wins), I5 (the classic combine shadows went stale behind an Ext combine), I8 (`FX_TRACE_TEX` read once), I10 (the window procedure goes back to the window it was taken from) and the FXT1 fetch row (the block-rounded width in every texel fetch); I7 and the double cull need no change ([§16.4](#164-opengl-icd)) (fork `retro3dfx-0106-quality` `455aae9`, pushed 2026-12-22; `7cc87709`) | fix | **gate passed** (23:25 → 01:09, against 0.1.104 over 094g): 0 px of its own in Quake III 32 and 16 bpp and RtCW, where a forced-bias control differs by 10,388 px; no log growth (DOOM 3's 143 lines are the most, 0.067 a frame); Quake II -0.45 % in every pair, the other titles level or noise (`perf_1222/icd0106q/`) | 🧩 passed, **not deployed**; ships in the 0.1.106 merge |
| 2026-12-23 | 0.1.106 (the merge) | 0.1.105 + 0.1.106-quality, with Quake II's -0.45 % addressed: a one-flag early exit in `fxSetupLodBias` and I4's fields moved to the end of the context struct; its gate measures Quake II against 0.1.105 (fork `retro3dfx-0106` `88d45a2`, `8b5f1da7`) | release candidate | **gate ran 2026-12-23 06:12-08:14 and did NOT pass** on two speed criteria of about a quarter of a percent: Quake III 1024x768x16 -0.25 % and Serious Sam TSE -0.27 % against 0.1.105, every picture the same; Quake II's -0.45 % is gone (+0.10 %) (`vcr-kmd/evidence/perf_1223/icd0106/`). A PGO + LTO build of the same source was stepped on `.124` the same afternoon (`vcr-kmd/evidence/perf_1223/icd0106pgo/`) | 🧩 not deployed |
| 2026-12-22 | 0.1.107-nv10 S1 | DOOM 3's NV10 back end, stage 1: `GL_NV_register_combiners` state behind `RETROGL_NV10` (the 13 entry points, enable, get, attrib, display lists and the errors); every draw under combiners takes a defined fallback. Unset, the extension string is 0.1.105's (fork `retro3dfx-0107-nv10` `cff1231`, `3451e92b`) | feature | host and Wine only. Two ICD defects found and fixed: `COLOR_SUM_CLAMP_NV` started FALSE where the spec says TRUE (the review's F1, `ab396af`), and a combiner count of 0.49999997 was taken as 1 (found beside the review, `cff1231`) (`perf_1222/icdnv10/`) | 🧩 host only |
| 2026-12-23 | 0.1.107-nv10 S2, S3 | S2 classifies every draw under combiners and counts the kind and the reason (`RETROGL_NV10_TRACE`); S3 is the hardware setup for its passes (P1, P2, P3/P5 and the ambient pass); S0e traces DOOM 3 itself under Wine | feature | being built, host and Wine only; no result yet. The design estimates DOOM 3 at 640x480 at 9.2-10.7 fps on this back end, against 12.1 today; in exchange it draws the specular highlights today's path leaves out (`docs/remaining-work.md`) | 🧩 |

**0.1.100 (2026-12-19; fork master `0faa1de`, built `aa5b20e2`; `.124`'s system ICD since 2026-12-20 02:28, with every game-local copy, after its round in `vcr-kmd/evidence/perf_1219/icd0100/`: DOOM 3 12.1 fps unset as 0.1.99, Quake III 133.9)** adds `RETROGL_LIGHTSPLIT=1`, opt-in (ICD queue B1). In `RETROGL_DOT3=vertex`, the default, the chip interpolates DOOM 3's per-vertex light term linearly, which over a big triangle near a light reads 0.73 of the per-pixel value. With the switch on, such a triangle is cut at perspective-correct edge midpoints, and each new vertex takes the term of its own light vector. Only edges two triangles of the draw share are cut, so every pixel is still drawn once. On `.124` the picture is closer to the full-OpenGL reference on every frame that holds still between captures, with no seam or speck. It costs DOOM 3 12.0 → 10.6 fps at 640x480 and 9.5 → 9.0 at 1024x768, and revisions 2, 3 and 4 measured the same. The profile puts about 44 % of the extra time in the split's own code and most of the rest, by inference, in the chip drawing 38 % more triangles. Unset, an off word or an unknown word is 0.1.99's draw: against revision 4's test build, 5,955 of 5,958 functions are identical, the others being the switch reader and compiler outlining. Evidence: [`vcr-kmd/evidence/perf_1219/lsplit/`](vcr-kmd/evidence/perf_1219/lsplit/README.md); details: [`CHANGELOG.md`](CHANGELOG.md).

**Rejected 2026-12-19: `RETROGL_TEXREVAL`** (fork branch `retro3dfx-texgen` `c4bbd9e` + `db9b3d2`, test build `49bc99d3` stamped `0.1.100-texreval2`; not released, fork master unchanged). It skipped the hardware check, render-state and vertex-state choices when a texture-state update changed nothing they read. On `.124`, in one boot: DOOM 3 640x480 bump 11.8 / 11.8 fps either way, 1024x768 9.5 / 9.5, Quake III and Quake II within 0.1 %. The ICD's own counters say why: in DOOM 3's demo1 only 6,749 of about 3.3 million hardware checks could be skipped (0.2 %, about three a frame), not the ~4,872 a frame the idea assumed. Evidence: [`vcr-kmd/evidence/perf_1219/icd100/`](vcr-kmd/evidence/perf_1219/icd100/README.md).

**0.1.99 (2026-12-18; fork master `7018a68`, built `b28e5e02`; `.124`'s system ICD from 11:05 that day, 12.1 fps in DOOM 3 like 0.1.98 and 133.4 in Quake III against 133.5)** makes face mode DOOM 3's default: an unset `RETROGL_CUBEMAP` is now the value `doom3`, which draws skies and reflections face by face inside `RETROGL_EMULATE`'s scope (by default `doom3*.exe`) and skips them everywhere else (`fxdoom3.h` `fxcm_active`). Until 0.1.98 face mode was opt-in. It became the default because since 0.1.97 the glass matches a full-OpenGL reference, 0.1.98 fixed the last texel offset, and it costs about 0.1 fps (`vcr-kmd/evidence/perf_1217/d3ref/`, `perf_1217/icd097/`). `RETROGL_CUBEMAP=skip` gives 0.1.98's picture. The 3dfx Control Panel 2.4.6 offers that skip value and says what the default is. Details: [`CHANGELOG.md`](CHANGELOG.md).

**0.1.98 (2026-12-17; fork master `c52be77`, built `c5816ebb`; `.124`'s system ICD from 12:51 the same day)** replaces Mesa 6.2's FXT1 encoder, which the ICD uses for every texture a game asks to compress (DOOM 3's S3TC images, Quake III with `r_ext_compressed_textures`). The old encoder kept one colour channel per block; on DOOM 3's glass that was the -0.026 t offset left after 0.1.97, and `RETROGL_TEXCOMPRESS=0` removed it entirely. The new one fits each block on its principal colour axis, rounds the endpoints, indexes the decoded palette, refits and picks the best mode. Results: the glass bias goes to 0.000 on the card, and real textures gain +3.86 dB on the host. Fps and load time are unchanged in the same boot as 0.1.97, although encoding is 12.6x slower on the host. `RETROGL_FXT1ENC=mesa` restores the old bytes. Details: [`CHANGELOG.md`](CHANGELOG.md), [`docs/fxt1-encoder.md`](docs/fxt1-encoder.md), `vcr-kmd/evidence/perf_1217/icd098/`.

**0.1.96 and 0.1.97 (2026-12-17; fork master `972c3b9`, built `bfe7079f`; on `.124` the same day)** fix the holes `RETROGL_CUBEMAP=face` left in DOOM 3's glass, found by rendering the same demo frames on a full OpenGL (Mesa llvmpipe under Wine, `vcr-kmd/evidence/perf_1217/d3ref/`). A triangle the binner splits along face boundaries gets its z from new vertices. DOOM 3 draws the glass's reflection GL_LEQUAL with depth writes right after `makealpha` wrote the surface's depth, and a piece behind that depth failed. 0.1.96 relaxes the pieces under GL_LEQUAL as well as GL_EQUAL, after a depth-only pass of each split triangle where the draw writes depth (a host replay of the true binner: 275 px lost on 0.1.95, none on 0.1.96). On the chip 0.1.96 still left holes: the V5 sets up a thin sliver's z plane in its own fixed point, so 0.1.97 draws the pieces 256 depth steps nearer instead of 16 (frame 1700's glass: 1,014 / 2,303 / 2,487 of the reference's 2,506 -X pixels at 16 / 64 / 256). Face mode only. Details: [`CHANGELOG.md`](CHANGELOG.md).

**0.1.95 (2026-12-17, the release; fork master `d966fc8`, built `67f20412`; on `.124` the same day: no crash, DOOM 3 12.1-12.2 fps against 0.1.94's 11.7)** fixes the crash DOOM 3 hit in 0.1.94 at its outdoor Mars viewpoints: DOOM 3's ARB interaction path sets its vertex-colour pointer (offset 56, stride 60) while the light's 12-byte-a-vertex lighting cache is the bound vertex buffer, so with `GL_ARB_vertex_buffer_object` the colour is read from the wrong buffer - rainbow-tinted terrain blends - and, from vertex 800, past the end of its store, which our software T&L copies and faults on. A **vertex-buffer guard** in every process checks each enabled array in a buffer object against the buffer's size before a draw (an array that would read past it reads its current value for that draw; positions past theirs drop the draw), and **`RETROGL_VBO`** (default `doom3`) withholds the extension from DOOM 3, which then passes its own memory and draws the right colours. Its review fixed glDrawRangeElements' range path (a legal `end` past a buffer its indices stay inside was dropped) and a NULL call in Mesa 6.2 itself, made for every edge-flag array drawn with unfilled polygons in every build up to 0.1.94. The same captures showed `RETROGL_CUBEMAP=face` drawing DOOM 3's sky. **On `.124`** (4 chips, no AA): no crash at either viewpoint; face mode took all five viewpoints, `delta1`'s sky through the glass included; with `RETROGL_VBO=1` the guard caught DOOM 3's slip on its first draw and gave 10,850 draws their current colour, which keeps DOOM 3 alive but leaves its terrain blends wrong - so `doom3` stays the default. In the `skip` arm DOOM 3 ended by itself right after `delta1` loaded (no fault, no Dr. Watson entry; retest with memory logging queued). **Timedemo against 0.1.94 in the same boot:** DOOM 3 640x480 with bump mapping 12.1 / 12.1 / 12.2 fps against 11.7 - and 11.7 again with `RETROGL_VBO=1`, so the gain is DOOM 3 keeping its vertices in its own memory - 1024x768 9.6 (0.1.94: 9.5 on 12-16); Quake III 1024x768x32 121.5 / 121.9 / 122.0 against 121.3 / 121.9 / 121.9. Details: [`CHANGELOG.md`](CHANGELOG.md), [`vcr-kmd/evidence/perf_1217/d3sky/README.md`](vcr-kmd/evidence/perf_1217/d3sky/README.md).

**0.1.94 (2026-12-16, the release; fork master `867a435`, built `679f8c11`; run on `.124` the same day)** integrates four tracks on 0.1.93 r10 - the 0.1.93 audit's "auditfix" group, the vertex-reuse track with the audit's "reuse" group, the DOT3 palette speed-up and the cube-face track - with the merge's own fixes and a final review's three. Every DOOM 3 run gets the DOT3 palette built from cached decoded normals in integer arithmetic (bit-exact to 0.1.93's builders), a flat palette keyed without its light texel and no resend of a palette the card already holds (`RETROGL_DOT3PAL`, default `fast`; `0` is 0.1.93's), two-sided stencil and the depth bias set per raster primitive, the vertex-mode DOT3 gate, `glPopAttrib` of both stencil faces and deleted cube maps freed; every OpenGL process gets the compaction's use-after-free on a failed grow fixed, SUBTRACT/ADD_SIGNED with a ONE_MINUS Arg1 mapped exactly and `RETROGL_ZBIAS` on triangles only. Opt-in: `RETROGL_CUBEMAP=face` draws DOOM 3's skies and reflections on the card - each cube face also kept as a hidden 2D texture, the face picked per triangle, a triangle that crosses a face edge split - and `RETROGL_TNL_REUSE` (no gain, next paragraph). **On `.124`, against r10 in the same boot** (`vcr-kmd/evidence/perf_1216/icd094/`): at parity - DOOM 3 640x480 with bump mapping 11.6 / 11.6 fps, default normal maps 12.4 / 12.4, bump pass skipped 13.5 / 13.3, 1024x768 9.5 / 9.4, Quake III 1024x768x32 121.6 / 122.1. The palette speed-up is +0.1 fps with 5.6 % fewer palette downloads, and dropping every download (`nodl`, a wrong picture) gains only 0.2 fps more: the palette is no longer where the frame goes. Face mode costs nothing at 640x480 and drew 4,512 cube draws of a demo run (320,114 triangles, 99,172 of them split) with nothing dropped (the defaults drop 4,752 before T&L; the 240 between are not a loss - face mode counts a draw at its render start, after the clip test, which a draw clipped away whole never reaches: settled from the source in `vcr-kmd/evidence/perf_1216/icd094/`); its picture is judged by eye only: at demo frame 1500 one window gains a glass reflection the default leaves out, with no visible seams, and the whole-demo sweep (`vcr-kmd/evidence/perf_1216/facesky/`, every 100th frame) finds glass the only change - that window and a large interior one at frame 1700 - and no sky, since `demo1` never goes outdoors; the sky needs another map. The release declares 47 capability markers, which overflow the 3dfx Control Panel 2.3.0's 1,536-byte list; panel 2.4.2 (8,192 bytes) landed with it. Details: [`CHANGELOG.md`](CHANGELOG.md), `docs/research/doom3-v5/impl-icd094.md`.

**0.1.94 (2026-12-16, experimental; fork branch `retro3dfx-094-reuse` on 0.1.93 r10, built `dfce8fe3`)** adds `RETROGL_TNL_REUSE` (default off; `doom3` = only where `RETROGL_EMULATE` applies, `1` = every process): a draw that transforms the same buffer-object vertices with the same transform as the draw before it reuses that draw's clip and projected coordinates and clip codes - DOOM 3's second and third light-interaction passes - so the picture is the same bits. **Measured on `.124`: no gain** (DOOM 3 11.1 fps off against 11.0-11.1 on at 640x480, 9.4 against 9.4 at 1024x768; `vcr-kmd/evidence/perf_1216/tnlreuse/`), so it stays off. It also fixes the 0.1.93 audit's "reuse" group (not yet on hardware; the same fixes without the switch are fork branch `retro3dfx-094-compactfix`, built `b7ee55df`): a failed scratch grow in `RETROGL_TNL_COMPACT` left a freed block in use (`_mesa_realloc` frees the old block when it fails: a use-after-free, then a double free), the compaction's 32-bit sums wrapped, the gather called `_mesa_memcpy` per vertex, and a dropped DOT3/cube draw set its texture units up (downloading its normal map) before being dropped. Off the box, under Wine: the vertex stream and the Glide state every draw sees are the same bits with reuse off, on and `doom3`, and with reuse unset the same as the 0.1.93 r10 release's; with `RETROGL_DOT3=skip` the vertices are the same and the state differs only in a palette no later draw samples (the dropped bump pass no longer downloads its normal map's palette) (`vcr-kmd/evidence/tnlreuse_1216/`). **Landing:** merged with the palette and cube tracks, the reuse branch's capability table needs 1561 bytes of the 3dfx Control Panel's list - panel 2.3.0, the published one, holds 1536 and then offers no gated choice at all - so land `retro3dfx-094-compactfix` (1425 bytes with both) or publish panel 2.4.x first (impl note 12.4). **(Done 2026-12-16:** these fixes landed in the 0.1.94 release together with panel 2.4.2, and that release ran on `.124` the same day - the paragraph above.) Details: [`CHANGELOG.md`](CHANGELOG.md), `docs/research/doom3-v5/impl-tnlreuse.md`.

**0.1.93 (2026-12-15) runs the stock DOOM 3** (fork `retro3dfx-093`, landed on fork master `975be02`; built `d72360b1`). DOOM 3 1.3 needs cube maps and DOT3, which the VSA-100 cannot do; 0.1.93 advertises them - and `GL_EXT_stencil_two_side` - to `doom3*.exe` only, draws the bump pass in ONE pass with a per-draw palette whose alpha is GL's DOT3 of each palette normal with the light (the TMU's palette lookup is the dot product), the light's cosine computed per vertex (one direction per draw lit the player's hand black), keeps cube faces in system memory for that and drops other cube draws before T&L, emulates two-sided stencil by walking one transform twice with the card culling each facing, maps constant polygon offsets to the chip's depth bias, removes Mesa 6.2's per-index `glDrawElements` loopback, and declares every value to the 3dfx Control Panel (panel 2.3.0 offers them). On `.124`: the stock exe 13.3 fps at 640x480 with the bump pass skipped, 12.1 with bump mapping, two-sided stencil +3 %; the compaction measured nothing. Details: [`CHANGELOG.md`](CHANGELOG.md), evidence `vcr-kmd/evidence/perf_1215/doom3_093/`, research `docs/research/doom3-v5/`. **0.1.93 r10 (2026-12-16, fork master `26d6ee5`, built `def82204`)** fixes the two defects an adversarial audit of 0.1.93 found: a bump draw emitted unit 1's light vector on the TMU that samples the normal map (the bump detail came from the light, not the surface), and cube faces were stored through a 3-bytes-a-texel copy into a 4-byte layout (DOOM 3's normalisation cube garbled, its shortcut never firing); bump ON 11.6 fps (r8 11.3, same boot), default maps 12.4 (`CHANGELOG.md` 0.1.93 r10).

**0.1.92 (2026-12-15) adds `RETROGL_TEXCOMPRESS=force`** (fork `retro3dfx-092`
`3200a5f` + the review fix `a82c7e1`; built `e51a87e9`, which replaces the
first build `8b4be19e`; NOT yet run on hardware). FXT1 is what lifted Quake III
by 25-27 % at 2x/4x/8x AA on `.124`, but Quake II, Counter-Strike 1.6 and most
titles never ask for compression. Under `force`:
- a plain RGB/RGBA level of a 2D texture on a Voodoo4/5 is stored as FXT1 too,
  as an S3TC request is;
- a texture the game updates in place is turned back to uncompressed (decoded:
  the picture the card showed) and stays so while the game keeps writing it.
  That covers a `glTexSubImage2D` / `glCopyTexSubImage2D` into it, caught by
  dispatch wrappers BEFORE Mesa refuses or mis-stores the update, a
  `glCopyTexImage2D`, and a same-size re-upload within 64 SwapBuffers of the
  last one;
- a specification more than 64 swaps after the texture's last write is a
  reload, decided afresh (the review fix). The first build never forced such a
  texture again, and Quake II re-specifies every lightmap page at each map load
  and never deletes one, so from the second map no page was FXT1. Now a Quake
  II lightmap page is FXT1 from every map load until the game writes it in
  place;
- a texture is forced whole or not at all, so it completes exactly as under
  0.1.91.

Unset, `1` and `game` are 0.1.91 call for call: 5,864 of its functions are
instruction-identical in the build, and the 5 that differ are the ones whose
source changed. The Control Panel row keeps two choices: its ICD check is per
setting name, so it cannot tell an ICD that ignores `force` from one that reads
it. Details: [`CHANGELOG.md`](CHANGELOG.md).

### 15.3 Glide fork and build pipeline

| Date | Where | Change | Kind | Measured effect | Status |
|---|---|---|---|---|---|
| 2026-07-15 | `scripts/3dfx/build-glide.sh` | First cross-build of 3dfx's GPL Glide on Linux; `--add-stdcall-alias`, no `dlltool -U` | build/fix | `gfxbench.exe` loads and `grGlideInit` runs on the V3 | ✅ |
| 2026-07-15 | docs | Diagnosis: our Glide's NT path needs HWCEXT escapes the 2001 retail XP driver does not answer | diagnostic | `grGlideInit` fails in detection | 📌 |
| 2026-07-16 | fork `d378d44` | Fork created at `ee38094`; P6FENCE fix for 64-bit build hosts | build | host offset generator builds | ✅ |
| 2026-07-16 | fork `033912b` | `.gitignore` build artifacts; drop the `.o`/`.def`/generated headers swept into `d378d44` | build | — | ✅ |
| 2026-07-21 | `build-stack.sh` `15f4dad` | **Dual-ABI relink** — every Glide exports `grFoo`, `grFoo@N`, `_grFoo@N`, `_grFoo` (392 exports for glide3x) | fix | our ICD loads over our Glide (65 imports satisfied) | ✅ |
| 2026-07-22 | fork `2387787` | h3 `hwcMapBoard`: a failed escape or zero base is an error | fix | fault at `0x14717` becomes a clean error | ✅ tested |
| 2026-07-22 | fork `8b6eb5f` | h3: `GETLINEARADDR` before `ALLOCCONTEXT` | fix | base0 `0` → `0x07090000` | ✅ |
| 2026-07-22 | fork `a73a159` | minihwc/gsst: strip the debug logging used to find the zero base | cleanup | — | ✅ |
| 2026-07-22 | fork `a71eb3f` | h3: `TlsGetValue` accessor, NT lost-context fallback, `grGetString` guard | fix | **Quake III renders on our ICD over our Glide** | ✅ |
| 2026-07-23 | `build-stack.sh` `dcb71c4` | Glide built `-march=pentium3 -mfpmath=sse` | optimization | neutral (46.0 vs 46.0) | ✅ |
| 2026-07-23 | — | Same-conditions A/B: **our Glide 46.0 vs retail 46.3** (sound on) → our Glide becomes `.124`'s deployed Glide. CS 1.6 needs it: only ours exports `grAADrawTriangle@24` | milestone | parity; 66–67 fps with sound off, box quiet | 📌 |
| 2026-07-23 | — | Cull-aware triangle de-batch; MMX texture download | experiments | 67.0/67.5 vs 67.5/67.2; 27/27/28 ms both ways | ❌ |
| 2026-07-25 | — | **Naming trap**: `out/glide3x.dll` was the h5 build and hung `grGlideInit` on the V3 | diagnostic | games render again with the 787,186 B h3 build | 📌 |
| 2026-07-28 | `build-stack.sh` `906ad02` | h5 ships only as `glide3x_h5.dll`; the deploy name is always the h3 copy | fix | — | ✅ tested |
| 2026-08-04 | `build-stack.sh` `809c567` | glide2x dual-ABI relink | fix | Unreal Gold's GlideDrv binds our glide2x | ✅ |
| 2026-08-04 | fork `79ee51e` | glide2x h3 XP bring-up guards (prime, zero-base, clear `initialized`) | fix | Unreal Gold's Glide renderer ran on the V3 (then wedged under load) | ⚠️ **lost — never pushed** |
| 2026-08-14 | `31e753c` | Rootless toolchain bootstrap; h5 ports parked in `patches/h5-bringup-wip.patch` | build | — | 📝 |
| 2026-08-29 | `fe76ba4` | Voodoo 2 lanes `glide3x_cvg.dll`, `glide2x_cvg.dll`; the relink must include `pcilib` | feature | built, never deployed | ✅ tested |
| 2026-08-29 | `b15a75d` | `-static-libgcc` on every Glide relink | fix | no `libgcc_s_dw2-1.dll` import | ✅ tested |
| 2026-08-29 | `a9d8e42` | Documented: `-mfpmath=387` alone still emits SSE; `-march` must drop too | build | `glide3x_cvg` has 2,840 SSE instructions | ✅ tested |
| 2026-09-04 | — | Fork clone re-created from GitHub; whole stack rebuilt | build | — | 📌 |
| 2026-09-12 | working tree → `839143c` | h5 `hwcMapBoard` zero-base guard (an uncommitted hand edit at first; committed 2026-09-24 in fork `839143c` with H1-H6, §16) | fix | init verified on the V5 6000 (`839143c`) | ✅ |
| 2026-09-12 | `out/` | All Glide lanes rebuilt; `glide3x.dll` is now 855,150 B | build | not yet run on hardware | ✅ |
| 2026-09-23 | review | h5 TLS inline-asm bug (H1) and five more h5 init defects (H3–H7) | diagnostic | — | open (§16) |
| 2026-09-24 | fork `839143c` | h5: TLS accessor (H1), `grGetString` guard, map/slave/SLI-AA guards, XP escape, `FX_GLIDE_BPP` (H1–H7) | fix | `glideprobe`: our h5 Glide initialises on the V5 6000 | ✅ |
| 2026-09-24 | fork `694e2e3` | h5 G3: the FIFO `makeRoom` stall and `grSstIdle` busy-wait bounded | fix | a wedged chip is an error, not a hung process | ✅ |
| 2026-09-24 | fork `215a9e7`, `468609e` | h5 audit: bounded idle wait, `FX_GLIDE_NUM_CHIPS` clamp, live-mapping validation, 32-bit escape field, swap-pending bookkeeping | fix | the 09-04 freeze claim corrected | ✅ |
| 2026-09-25 | fork `c41b50d`, `5439bb8` | asm struct offsets from the target compiler; the app's error callback survives `grGlideInit`; unmap by the PID the mapping was filed under | fix | the `grGlideInit` "hang" explained and fixed (with ICD 0.1.67/0.1.68) | ✅ |
| 2026-09-25 | fork `d161bd4` | `grTexDownloadMipMapLevelPartialRowExt` aligns `min_s` down; `RETRO3DFX_PARTIALROW` advertised | fix | Q2 single-pass +7–8 % (ICD 0.1.74) | ✅ |
| 2026-09-26 | `tools/glidelab` | `glidelab`: fill / bands / cycle / abandon on any SLI/AA config; its settings reach Glide through `_putenv` (`68ef24c`) | tooling | our kernel + our h5 Glide = AmigaMerlin's fill: cfg 2/5 on four chips 1124.6 / 1122.4 vs 1124.5 / 1121.7 Mpix/s, 0 bad band lines (`c5d6817`) | ✅ |
| 2026-09-27 | fork `0b21976` | AA-TRACE: opt-in, disk-flushed step trace of the SLI/AA open, LFB read and close (`FX_GLIDE_TRACE`); `glidelab --trace` / `--collect` bring it home | diagnostic | — | ⚙️ in the release `0fa2da0a` (`104fa84`) and the deployed 094 C build `d2c099dc` (`cc72588`), off unless `FX_GLIDE_TRACE` is set |
| 2026-09-27 | fork `631221b`, `7736039`, `e767d89` | SLIAA-GUARD: refuse SLI/AA requests no kernel can program, honour the escape's answer, refuse multi-chip AA LFB reads (`RETRO_GLIDE_AA_LFB_READ=1` opts in), no master reset on a busy multi-chip board; `GR_EXTENSION` markers | fix | refusals proven on the 86Box bed, then **on `.124` on 2026-09-27** (`e767d89`'s build `38a891e8`): a cfg 1 open was refused before any mode set or kernel write, no wedge (`vcr-kmd/evidence/glidelab/aa_supervised/README.md`, step A). All three commits are in the release `0fa2da0a` (`104fa84`) and in the deployed 094g (`cc72588`) | ✅ |
| 2026-12-15 | fork `d19a6b7` (branch `retro3dfx-stats` off `104fa84`) | STATS: `FX_GLIDE_STATS=<file>` per-session JSON statistics (§9.2) for the Quake III 1024x768x32 card/bus-bound question (97.5 fps vs GamersNexus' 115.5; ~17 % of the render thread in Glide waiting on the card). Off by default: off-path code of `grDrawTriangle` = `104fa84`'s plus one flag test (objdump), 19 of 30 objects byte-identical, imports/exports identical | diagnostic | — built (C variant), not run on silicon as this build; its review successor `04f57c2` (build `40a967cb`) ran on `.124` on 2026-12-15 (next row) | 🧩 |
| 2026-12-15 | fork `04f57c2` (branch `retro3dfx-stats`) | STATS review fixes: a lost context counted as the setup proc decides it (its own `*lostContext` test; `contextP` stays true through an alt-tab), `steady` = the longest download-free run (the load and a menu upload are not the demo), only the session's own GC counted, MakeRoom's poll loop identical to `104fa84`'s when off (polls from Glide's `fifoStalls`, not a newly live `checks`), the file opened at session start and written with WriteFile (no CRT lock under the loader lock), every failure in `glidestats.err`; tests run on any checkout via `patches/h5-glide-stats/` | diagnostic | — built (C variant, imports/exports identical to the deployed `0fa2da0a`); its build `40a967cb` **ran on `.124` on 2026-12-15** in Quake III 1024x768x32: 108.4 fps with `FX_GLIDE_STATS` unset and 108.1 set, against 107.8 / 108.4 on `0fa2da0a` (`vcr-kmd/evidence/perf_1215/README.md`, round 1, `opt_round1/`) | 📌 measurement only |
| 2026-12-15 | fork `b187da7` (branch `retro3dfx-pixstats` on `retro3dfx-stats`) | PIXSTATS: `FX_GLIDE_STATS` reads the VSA-100's pixel counters on every chip at the session's start and every counted swap (never reset: the reset is a FIFO packet, the read is immediate) and writes `pixels` - in, chroma/depth/alpha fails, out, `z_fail_ratio`, `depth_complexity`, `by_chip` - into the line and `steady` (§9.2), to measure how much fill a CPU-side hidden-geometry culler (ReinventFX's "HSR") could save on this card. Off: compiled out, every C object = `104fa84`'s byte for byte; compiled in, every function's calls outside the stats code = `104fa84`'s; exports/imports = the deployed `0fa2da0a`'s | diagnostic | — built (C variant, md5 `deb3a584`); **ran on `.124` on 2026-12-15** (one clean boot, 4 chips, no AA): TFE depth complexity 3.46 with 20.6 % of its pixels rejected by the depth test, Quake III 1024x768x32 3.10 and 19.7 %; the instrumented Glide costs under 1 % (`vcr-kmd/evidence/perf_1215/reinventfx/README.md`, `pixstats_cfg5/`) | 📌 measurement only |
| 2026-12-15 | fork `be8c774` (branch `retro3dfx-hsr`) | HSR: opt-in CPU-side hidden-geometry culler (`FX_GLIDE_HSR`), a 32x32-tile grid of depth bounds; drops a primitive only when the chip's LESS/LEQUAL test would reject every fragment it could write; off = 104fa84 call for call | optimization | proven offline against a worst-case per-pixel chip model (`tests/native/test_h5_glide_hsr.c`). **Ran on `.124` on 2026-12-15** (DLL `f3ed938c`, one clean boot, 4 chips, no AA, ICD 0.1.91): correct (Quake II's demo-end frame bit-identical in four runs) and a **net loss** - TFE -14.5 % (level 2) / -19.6 % (level 3), Quake III 1024x768x32 -3.7 % / -7.2 %, Quake II -4.5 %, Quake III 1600x1200 break-even; level 1 does not rescue it. Under AA it switches itself off, so that regime is unmeasured (`vcr-kmd/evidence/perf_1215/reinventfx/README.md`, "Measured: the hidden-geometry culler itself") | ❌ not adopted |
| 2026-12-15 | fork `4429ef6` (branch `retro3dfx-hsr`) | HSR review fix: `GHSR_JIT` 0.25 -> 1.0 - the sample tolerance claimed to cover a stale `aaCtrl` and did not (a killed 2x/4x/8x client leaves rows 10/11/12's per-chip vertex offsets, +2/16..+14/16 px, traced on `.124`; with 0.25 a visible pixel could be dropped); only the constant and the model's comments change. The price, offline (`tools/hsr_jit_cost.c`, irregular 1024x768 wall meshes): about a quarter to a third fewer of the hidden triangles dropped (160-px cells: level 2 12.7 -> 8.8 %, level 3 36.9 -> 28.4 %) | fix | `stale_aactrl_*` tests fail against `be8c774` and pass (0 of ~100K stale-row primitives, 136,990 recorded 1024x768 tiles checked at +-14/16 px); same imports/exports as `0fa2da0a`, 0 SSE2; **not yet on silicon** | 🧩 |
| 2026-12-16 | fork `6b8968e` + `7889f81` + `60f2a0e` (branch `retro3dfx-osd` off `104fa84`) | OSD: `FX_GLIDE_OSD=fps/full` on-screen statistics (r10 R14, r13 C1) with `FX_GLIDE_OSD_KEY` / `FX_GLIDE_OSD_POS`: flat-shaded FIFO rectangles queued at swap time after the game's last draw, every register put back from its shadow, refused under AA; starts the Glide `RETRO3DFX_CAPS` table. Off: 104fa84 line for line + one test per hook (the C `grDrawTriangle` keeps its tail call); imports and export names identical. `60f2a0e` (review fixes): the hotkey also reads `GetAsyncKeyState`'s "pressed since" bit (7889f81 could not see a `UIKEY`), the caps table is one NUL-led blob (7889f81's `FX_GLIDE_OSD=0` marker sat after a pointer table, invisible to the panel), `GR_OSD_TRI` braced | diagnostic | — built (C variant md5 `6de3cc7d`; 7889f81's `cad72fe6` superseded), **not yet run on silicon** as this build; the OSD code, with the review fix `db99bd6`, drew on the card in Quake III, Quake II and DOOM 3 on 2026-12-16/17 (Round 2, 23:45 to 00:28) inside the 094 C build `d2c099dc` (`retro3dfx-094g`; `vcr-kmd/evidence/perf_1216/glide094/`) | ⚙️ in the deployed 094 C build `d2c099dc`, off unless `FX_GLIDE_OSD` is set |
| 2026-12-16 | fork `104fa84` (no change); `build-stack.sh --h5-only`; `tools/glide_dll_check.py` | The asm triangle-setup Glide rebuilt from the DEPLOYED commit (`glide3x_h5_x86.dll` `08255677`, 3DNow!/MMX/SSE by CPUID: `_trisetup_3DNow_*` on the Athlon XP) beside the C build (`fc681e11`), which is `.124`'s `0fa2da0a` but for the path-hashed image base, the link time and the checksum (relinked at its base: 9 bytes). Every import on XP SP3; nothing past SSE1 but `cpuid.c`'s CPUID-guarded SSE2 probe; the asm offsets equal `fxgasm.c` run on `.124`. Evidence and the A/B round: `vcr-kmd/evidence/perf_1216/asmglide/` | build | - built, **not yet on silicon** (the `c41b50d` asm build: +1.6 % Quake II / +0.5 % Quake III at 320x240 one chip, 2026-09-25) | 🧩 |
| 2026-12-16 | fork branch `retro3dfx-asm-104fa84` `b11235b` (`104fa84` + TLS64-GUARD + PARTIALROW-4BIT r2 + CPU-PATH + LFB-DSTALIGN); `scripts/benchmarks/v56k_aa_round.py`; the A/B's `run_ab.sh`/`ab_check.py` | The asm A/B after two reviews: the asm DLL `9f294b84` (= the `104fa84` asm build + 6 objects, `compare_commits.txt`); the round stops after a failed cell (THE BOARD IS WEDGED always, any failure with `--stop-on-cell-failure`: exit 10); the preflight refuses an ICD file the round would overwrite; each attempt starts empty; `STAGE_OK` binds host/DLL/ICD; a profile must be this round's; the plain-x86 cells last (that path never ran on silicon either); H11 fixed. `vcr-kmd/evidence/perf_1216/asmglide/` | build + bench tooling | - built; **not on silicon as this build** (`9f294b84`). Its code ran on `.124` inside the 094g asm build `dfc09847` (`cc72588`, merge `dd7bd26`): the asm-vs-C Quake stage on 2026-12-16 (21:28-22:11, with round 1; `vcr-kmd/evidence/perf_1216/glide094/`) and again on 2026-12-20 (`vcr-kmd/evidence/perf_1220/asmquake/`) | 🧩 |
| 2026-12-05 | fork branch `voodoo2` `38d0bfc`, `83ca6d9`; `voodoo2/build-v2.sh` | cvg Glide 2 for a plain Pentium (`.243`, P54C 166, Windows 98 SE): volatile MMIO + gcc fence (every `grSstQueryBoards` had hung: gcc hoisted the status read out of the idle loop), bounded FBI idle, CPUID-gated MTRRs, target-compiler asm offsets, an x87 `pow` (libmingwex's carries CMOV/FCOMI), `FX_V2_TRACE`, video filter threshold 0x180c18 | fix | Quake II under 3dfx's MiniGL 25.2 fps demo1 (3dfx's own Glide 24.0); SiN at parity (`voodoo2/results/`) | ✅ |
| 2026-12-19 | fork branch `voodoo2-g3` `efd5787`, `be6b321` | cvg Glide 3 with every P54C fix; OUR splash in both Glides (3dfx's art deleted, the build fails on any of it); every chip wait bounded, counting only polls where the FIFO read pointer did not move; `FX_V2_SHOT`; Glide 3's alpha-only packed colour also sets `SST_SETUP_RGB` (86Box sized that packet one word a vertex short and stopped at Quake II's first triangle; 3dfx's shipped Glide 3 never sends it). Found by reading the frozen emulator's command FIFO (`voodoo2/tools/vmsup.py`) | fix + tooling | Quake II through `3dfxvgl` runs its timedemo in the Win98 86Box VM; **not yet run on `.243`** as this build. Both commits are in `7ab0eb3`, which ran on `.243` on 2026-12-21 (`voodoo2/results/batch_20261221-143327_ab1220`; the batch of 2026-12-20 stopped before its first cell), and both are ancestors of `e2706dd`, whose glide2x `cff8df2d` is Quake II's on `.243` since 2026-12-23 01:07 (last row) | ✅ the Glide 2 half in `cff8df2d` (Quake II only); the Glide 3 half in no deployed DLL |
| 2026-12-19 | fork branch `voodoo2-g3` `26547be` | cvg Glide 3 offers COMMAND_TRANSPORT (`grCommandTransportInfoExt2` / `MakeRoomExt2`, the struct's first eleven fields in 3dfx's published order, offsets pinned at compile time): 3dfx's own Voodoo 2 ICD `3dfxvgl` writes its strips into the FIFO only through it, and without it fell back to one `grDrawTriangle` a triangle. InfoExt2 flushes Glide's pending state first; `FX_V2_CMD_TRANSPORT=0` withdraws it | optimization | Quake II through `3dfxvgl` in the Win98 86Box VM: 33.2 → 35.4 fps against 3dfx's glide3x 35.7; 32.9 with the switch off; the FIFO holds the same kinds of packet as under 3dfx's Glide ([voodoo2](voodoo2/README.md)). **Not yet run on `.243`** as this build; the commit is in `7ab0eb3`, which ran there on 2026-12-21 (`voodoo2/results/batch_20261221-143327_ab1220`) | 🧩 Glide 3 only, and no cvg Glide 3 is deployed (§1: every `.243` title but Quake II runs 3dfx's 3.02.02) |
| 2026-12-20 | fork branch `retro3dfx-094g-tlsfast` `a4b432b` (on the deployed 0.94g `cc72588`) | TLSFAST: `GR_DCL_GC` reads Glide's thread-local GC straight from the TEB on NT (`fs:[tlsOffset]`, the address 3dfx's asm triangle setup always read) instead of calling `TlsGetValue` on every entry point, twice a triangle on the C path; decided once after `TlsAlloc` (not 9x, index below 64, `FX_GLIDE_TLSFAST` not 0) and cleared before `TlsFree`. Evidence `vcr-kmd/evidence/perf_1220/tlsfast/` | optimization | `.124`, cfg 5, one boot: Quake III 1024x768x16 +0.8 %, RtCW 1024x768x16 about +1 %; **not deployed** (it ships in 094h if 094h is adopted) | 🧩 |
| 2026-12-20 | fork branch `retro3dfx-094g-envcache` `7283c45` (on `cc72588`) | ENV-ONCE: 3dfx's `hwcSLIReadEnable`/`Disable` read `FX_GLIDE_A0_READ_ABORT` (`getenv` + registry opens under HKCU and HKLM) on every call, four calls per SLI LFB read lock and unlock; now read once per process. Found by the ICD's stack profiler (`vcr-kmd/evidence/perf_1220/stkprof/`): 4.9 % of Serious Sam TSE's frame. Evidence `vcr-kmd/evidence/perf_1220/envonce/` | optimization | `.124`, cfg 5, one boot, TSE 1024x768x32 Speed: 49.4 / 49.6 / 49.5 -> **52.0 / 51.9 / 51.9 fps (+4.9 %)**; `hwcGetenv` 4.88 -> 0.00 % of the frame; **not deployed** | 🧩 |
| 2026-12-20 | fork branch `retro3dfx-094h` `e184014` | 094h = the deployed 0.94g + TLSFAST + ENV-ONCE (clean merges, different files). Before it ships: its gate on the board, and `test_h5_glide_fixes.py`'s H1 guard (at most 2 raw TEB reads) must learn to tell TLSFAST's 282 gated reads from the H1 bug. Evidence `vcr-kmd/evidence/perf_1220/glide094h/` | build | - built (C `f2214f62`, asm `b8c2f406`), **not yet on silicon**; superseded by 094i, and the H1 guard learned TLSFAST's gated reads (`9ee8e7c0`) | 🧩 superseded by 094i |
| 2026-12-20 | fork branch `retro3dfx-094g-trilist` `4fcb241` (on the deployed 0.94g `cc72588`) | TRILIST: a `GR_TRIANGLES` list from the ICD goes as one `_grDrawTriangleList`: the state flushed once, each triangle culled with `_grTriCull`'s own arithmetic, the survivors sent five to a packet, every word the one `_internal_trisetup` writes; `FX_GLIDE_TRILIST=0` restores the old loop. C build only. Evidence `vcr-kmd/evidence/perf_1220/trilist/` | optimization | `.124`, cfg 5, one boot (`63ef9874`): RtCW 1024x768x16 +2.3 % (100.95 → 103.25), Quake III 32 bpp +0.4 % (inside the spread), RtCW 32 bpp fill-bound (67.9 off, 67.2 on, one cell each); **not deployed** (it ships in 094i) | 🧩 |
| 2026-12-20 | fork `retro3dfx-094g`, asm build `dfc09847` (3dfx's asm triangle setup, 3DNow! on the Athlon XP) against the deployed C build `d2c099dc` | The asm stage for Quake II, Quake III and RtCW, over ICD 0.1.100. Evidence `vcr-kmd/evidence/perf_1220/asmquake/`, `vcr-kmd/evidence/perf_1220/asm_rtcw/` | measurement | Quake II 640x480x32 +0.7 %, Quake III +0.5 to +1.0 % at 32 bpp and +1.1 % at 1024x768x16, RtCW 1024x768x16 +4.2 % (96.9 → 101.0), 640x480 +1.7 %, 32 bpp +2.6 %. `STAGE_OK` is written; the DOOM 3 asm stage is the user's decision and has not run | 📌 |
| 2026-12-21 | fork branch `retro3dfx-094i` `2b5366c` | 094i = 094h + TRILIST: the deployed 0.94g + TLSFAST + ENV-ONCE + TRILIST (C `877684c2`, asm `12dc3edb`). Evidence `vcr-kmd/evidence/perf_1221/glide094i/` | build | **no-AA gate passed**: TSE +6.3 % (49.0 → 52.1, in all three pairs), RtCW 1024x768x16 +5.7 % (95.7 → 101.2), Quake III 16 bpp +1.1 %, DOOM 3 +1.7 % (12.1 → 12.3), no title slower. **AA gate passed** (18:10-19:42): every title the same in both arms at 2x, 4x and 8x. Its UE1 rows compared 0.94g with 0.94g (g2on3 loads its Glide 3 from system32), so they are void; see the next row. **Not deployed**: `deploy0104` waits on the user | 🧩 |
| 2026-12-21 | fork branch `retro3dfx-094j-copyplan` `de073c8` (on 094i) | COPYPLAN (094j): fewer instructions around `__grDrawTriangleList`'s vertex copy (`71b714bf`). Evidence `vcr-kmd/evidence/perf_1221/glide094j_copyplan/` | optimization | gate 22:30-23:22, 57 cells: RtCW +0.81 % (inside its spread), every other title equal. The loop is bound by its stores. Its UE1 row also compared 0.94g with itself | ❌ not adopted |
| 2026-12-22 | `scripts/benchmarks/v56k_bench.py`; the UE1 gate | The UE1 gate: `FX_G2ON3_GLIDE3` points g2on3 at the staged Glide, and g2on3's own log proves which Glide each cell ran. Evidence `vcr-kmd/evidence/perf_1221/ue1gate/`, `vcr-kmd/evidence/perf_1221/benchfix_ue1/` | gate | **094i passes under UT 436, Unreal Gold and Deus Ex** (14:23-16:11, 20 timed cells): UT 436 +0.2 % (65.44 → 65.58), Unreal Gold +0.3 % (180.33 → 180.88, every 094i run above every 0.94g run), Deus Ex +1.5 % (noise: 0.94g alone spans 131.7-153.5); the pictures right through the colour table | 📌 |
| 2026-12-22 | fork branch `retro3dfx-094k-h9` `83a06f2` (on 094i) | 094k: the H9 fix. A 32-bit partial row two texels wide now sends both texels, not one dword (C `1a9c053b`, asm `9b869ed6`); exactly one function changes ([§16.1](#161-blocking-the-voodoo-45-h5-glide)). Evidence `vcr-kmd/evidence/perf_1222/glide094k/` | fix | **gate passed** (21:57-23:25, against 094i over ICD 0.1.100): Quake II +0.03 %, Quake III +0.28 %, RtCW +2.28 % (094i's own runs spread 4.8 %), TSE +0.29 %, DOOM 3 -0.26 % (inside its spread); Quake II's frames identical. It can replace 094i in `deploy0104`; **not deployed** | 🧩 |
| 2026-12-23 | fork branch `retro3dfx-094l-fifostat` `a23e3d1` | 094l FIFOSTAT: a trace build that records every FIFO write session (when it starts, how long it takes, how many bytes), for the shadow-FIFO model (`448c4535`). Evidence `vcr-kmd/evidence/perf_1222/glide094l_fifostat/` | diagnostic | traces 01:09-01:54. Measured stall a frame: RtCW 16 bpp 1.576 of 9.740 ms (the model within 11 %, PASS), TSE 0.999 of 25.540, Quake III 0.302 of 6.395, UT 436 0.337 of 10.282 (the model fails its self-check); DOOM 3's traced frames were not its timedemo. Tracing cost 2-10 % | 📌 measurement only |
| 2026-12-21 | fork branch `voodoo2-g3` `9b594e6` | cvg Glide 2 and 3: `grLfbReadRegion` of the third colour buffer switched the chip to "3 colour, 0 aux" before `grLfbLock`'s idle, so whatever was still queued drew with no depth buffer and its depth writes landed in colour memory. Glide 2 now fences and idles first; Glide 3 idles before both the change and the read. Evidence [`voodoo2/README.md`](voodoo2/README.md) "the magenta stripes" | fix | the magenta bands over every third frame under 3dfx's MiniGL 1.45, 1.48 and SiN's: 3-8 striped frames of 26-32 → 0 of 32 each (`79b8644c`) | ✅ in every later build |
| 2026-12-22 | fork branch `voodoo2-g3-dither` `eb967c4` (on `9b594e6`); `voodoo2-g3` fast-forwarded to it | cvg dither: 3dfx's Glide draws what the application asks (4x4 with subtraction, 2x2 without, or none), and ours answered every `grDitherMode` request with 2x2; now it does what 3dfx's does, in Glide 2 and 3. Six black-box scenes equal 3dfx's (glide2x `f469ceea`, glide3x `029ae06c`). Evidence [`voodoo2/results/dither1222/`](voodoo2/results/dither1222/README.md) | fix | Quake II demo1 25.525 fps against 25.625 for the build before (`79b8644c`), with sound: not slower. Pixels more than 8 off 3dfx's in its fixed-clock frames: median 15,313 → 127 (max 605). That still missed the lane's bar (median 0), so its deploy gate failed; the coordinator deployed it because the build it replaced missed the bar by far more. Quake II's `glide2x.dll` on `.243` from 2026-12-22 20:07 to 2026-12-23 01:07 | ✅ in `cff8df2d` (Quake II only) |
| 2026-12-22 | fork branch `voodoo2-g3-fiforate` `deaaaa4` (pushed 2026-12-22; `9e3a84c6`) | WP13: the Voodoo 2's FIFO write rate, measured on `.243` for mglx's step C. Evidence `voodoo2/results/20261222-100457_fiforate/` | measurement | 7.56 clocks a word back to back, whether the chip is idle or behind clears (about 88 MB/s); 1.64 clocks exposed when spread over 6.09 clocks of x87 work. So step C's stores cost about 0.08M clocks a frame, not the pessimistic 0.3M, provided its emit loop keeps them between FP instructions | 📌 |
| 2026-12-23 | fork branch `voodoo2-g3-iter` `e2706dd` (pushed, on `eb967c4`) | cvg Glide 2 vertex colour: our Glide 2 packed each vertex colour into one word (R, G and A lost their fraction, B was rounded), where 3dfx's hands the chip the float. The colour now goes unpacked, through setup procs of its own (glide2x `cff8df2d`, 238,606 B). A first build that unpacked through the generic walk (`3184842`, `593e9493`) was 3-5 % slower. Evidence [`voodoo2/results/iter1222/`](voodoo2/results/iter1222/README.md) | fix | Quake II's fixed-clock frames equal 3dfx's in all 28; v2iter 21 of 21 frames and the six dither scenes equal. Demo1 26.025 against 25.700 fps with sound (+1.3 %), 30.200 against 29.900 renderer only (+1.0 %); 3dfx's own Glide 26.350 / 30.400. **Quake II's `glide2x.dll` on `.243` since 2026-12-23 01:07** | ✅ (Quake II only) |

### 15.4 What was lost, and why

Three changes shipped and verified on hardware are **in no source today** —
only in the CHANGELOG and in regression tests that copy the logic
(`test_fx_best_refresh.c`, `test_fx_cursor_overlay.c`,
`test_glide2x_mapboard_guards.c`), so those tests stay green while the fixes are
missing:

| Change | Shipped | Why it is gone |
|---|---|---|
| ICD 0.1.34 `fxBestRefresh` — monitor-max refresh (CS 1.6: 60 → 100 Hz) | 2026-08-03 | Never committed to the fork or to a patch. The Voodoo 2 lane was built from a fresh GitHub clone (`cvg` worktree, 2026-08-28), so every build from 0.1.36 on passes `GR_REFRESH_60Hz` again; the 2026-09-04 re-clone removed the last local copy of the source |
| ICD 0.1.35 `fxDrawCursorOverlay` + `FX_DUMP_FRONT` | 2026-08-03 | same |
| Glide fork `79ee51e` — glide2x XP bring-up guards | 2026-08-04 | Never pushed; absent from both local clones and from GitHub |

**2026-09-29: the rest of the ICD was one re-clone from the same fate.** The
main tree's `build/retro3dfx-gl` held every change from 0.1.36 through the
deployed **0.1.78** as uncommitted edits (fork HEAD was still `492a0d8`, 0.1.33).
They are now committed and pushed as fork **`a30d353`** - the source exactly as
built into the 0.1.78 `opengl32.dll` on `.124` (no source file newer than the
build). The clone's remote is HTTPS with no credentials, which is how the push
kept being skipped; its push URL is now SSH. That commit also carries a restored
`fxBestRefresh` (0.1.34's monitor-max refresh, `fxapi.c`), so the 0.1.34 row
above is no longer lost; 0.1.35's `fxDrawCursorOverlay`/`FX_DUMP_FRONT` is still
in no source.

**Lesson, now a rule:** a fork change is not done until it is pushed to the
fork or captured in `patches/`; `build-stack.sh` builds whatever is checked out
and a re-clone silently drops the rest. The h5 `hwcMapBoard` guard was exposed
to exactly this from 2026-09-12 until it was committed on 2026-09-24 (fork
`839143c`).

### 15.5 Display driver, tooling and hardware

| Date | Change | Status |
|---|---|---|
| 2026-07-15 | fxD3D M1 (`gfxbench` harness) and M2 (D3D → Glide HAL core); DDK provisioning so a fleet box can build `fxd3ddd.dll` | ✅ |
| 2026-07-16 | `vcr-disp` escape server and BAR mapper written; first `gfxbench` sweep on the V3 (48.7–62.1 fps, on AmigaMerlin's Glide) | 📝 |
| 2026-07-16 | `benchmarks/ingest.py` + SpecPicks tracking; `deploy-3dfx-driver` skill and `updrv.exe` (vintage package installer) | ✅ |
| 2026-07-17 | `driver-bench` skill: one-command benchmark/optimize/track loop | ✅ |
| 2026-07-21 | Directory renamed `retro3dfx/` → `voodoo-cleanroom/`, `retro3dfx-disp` → `vcr-disp`; `vcr-disp-h5` stopgap created; regression suite created | ✅ |
| 2026-07-19 | `play_q2.bat` moved from the unstable stock `gl_driver 3dfxgl` to `retrogl`; all five Quake II launchers rewritten to name `retrogl` explicitly with the right `gl_mode` (3/4/6/8 = 640/800/1024/1280) (`981c1e9`) | 📌 |
| 2026-07-21 | `driver-bench` multi-game resolution matrix + DAEMON Tools ISO mount for MOHAA (`61b0194`) | ✅ |
| 2026-07-21 | `voodoo3-wfp.inf` rename package makes the vintage H5 display driver load durably under our ICD (games back: Q2 96.6, Q3 58.6 @640) | 📌 vintage enabler |
| 2026-07-23 | fxD3D M3: `fxd3ddd.dll` links against the Windows 2000 + DX7 DDK under Wine | ✅ |
| 2026-07-24 | fxD3D M4a (real DP2 stream translator, fuzz-clean), M4b (kernel Glide backend), M4c-1 (attach + escape ladder). M4d attempt #1: `fxd3ddd.dll` deployed and named in `InstalledDisplayDrivers` (both the `Video\{GUID}\0000` and `Services\3dfxvs\Device0` keys) but never became active over two reboots — `DrvEscape` never reached; cause undiagnosed (suspects: `iDriverVersion`, the need for a PnP install) | ✅ / 📌 |
| 2026-07-25 | fxD3D M4c-2: DirectDraw surfaces and present — code-complete, never on a card | ✅ |
| 2026-07-27 | `fxdbg.exe` bring-up tool | ✅ |
| 2026-07-28 | fxD3D's M4a–M4c work committed (`906ad02`; fxD3D itself has been in git since 2026-07-15, `05b8c57`/`bdc04cd`); `driver-install` skill with per-game sweep; a BSOD 0x8E traced to the vintage `3dfxv3d.dll` — the copy in `vcr-disp-h5/dist/` is still the pre-fix build | ✅ / 📌 |
| 2026-07-27 | Verification sweep: Quake III, Quake II, RtCW, MOHAA, CS 1.6 and UT99 run sustained on our ICD; Descent 3 CD-locked; Heretic II and SiN not installed | 📌 |
| 2026-07-28 | UT99 moved to GlideDrv: UT's own OpenGLDrv Z-fights (a UT bug, not the ICD) | 📌 |
| 2026-08-04 | nGlide wrappers neutralised in Unreal Gold and Carmageddon 2; our glide2x wedges `.124` under load and at 800×600 (§16.2) | 📌 |
| 2026-08-04 | `voodoo3-driver-dev` skill; "never edit `retro-3dfx`" policy (withdrawn 2026-09-23) | ✅ / ❌ |
| 2026-08-11 | **Voodoo 3 removed from `.124`** — the Voodoo 3 lane loses its hardware | 📌 |
| 2026-08-14 | First Voodoo 5 5500 attempt (`.143`): our ICD over retail Glide **and** the vintage ICD over our h5 Glide both fail — the two open layers fail independently on VSA-100 | 📌 |
| 2026-08-28 | A second Voodoo 2 fitted to `.171` for SLI; with both cards in, Glide hung, and it was removed (later records disagree on the count). Voodoo 2 detection and the `fxgpio`/`fxptl`/`Ntremap` Start=1 fix (`581d4da`) | 📌 / ✅ |
| 2026-09-04 | **Our ICD + our h5 Glide hard-froze the Voodoo 5 6000** (then in `.191`); power cycle needed. Caveats from the record: the ICD in that cell was `build-stack.sh`'s open-linked build (2,775,311 B), not 0.1.61; an md5 check reported a mismatch on all three staged files; the AmigaMerlin baseline cell was never measured; and the cell that isolates the Glide (retail ICD + our h5 Glide) never ran — **which layer caused the freeze is not established** | 📌 |
| 2026-09-12 | `glideprobe`; finding that AmigaMerlin 3.1-R11's own OpenGL ICD is also MesaFX (Mesa 6.3) | ✅ |
| 2026-09-15 | Voodoo 5 6000 moved into `.124` (the benchmark campaign's host 2) | 📌 |
| 2026-09-23 | `retro-3dfx` opened for build/deploy/fix work; fxD3D `0x3DF3` escape collision found; this README rewritten from a code audit | ✅ |
| 2026-09-26 | **`vcr-kmd`** — our XP miniport `vcrmp.sys` + display DLL `vcrdd.dll` (mingw, every import checked against XP SP3), flight recorder, flushed phases, boot-loop breaker, `Diag\Disable`; the safety net proven in the QEMU bed (`7a479e6`) | ✅ |
| 2026-09-26 | Mode math byte-identical to AmigaMerlin's in all 123 modes; installed on `.124`: 123/123 vendor modes pass on silicon, registers read back = the vendor's (`e76a6bd`, `de52867`) | ✅ |
| 2026-09-26 | **The whole stack ours**: Quake II on our ICD + h5 Glide + `vcr-kmd`, 146.8 fps at 640×480×16 on one chip (147.9 over AmigaMerlin's kernel) (`e54ae9c`) | 📌 |
| 2026-09-26 | Four chips on our kernel: SLI config space identical to AmigaMerlin's, the HiNT bridge clock programmed; Quake II 201.3 vs 201.5 fps at 640×480 (`9837e88`); 173.4 fps at 1024×768×16 all open (`b1fd3f3`) | ✅ |
| 2026-09-26 | DDC/EDID: the mode list inside the monitor's ranges, the monitor child for XP; `GAMERES` sees the monitor again (`dfc09a2`) | ✅ |
| 2026-09-26 | DirectDraw HAL (VM), the 2D engine, flips latched at vsync, the 86Box Voodoo 3 bed; a DX7 Direct3D HAL - `d3dprobe` 26/26 on 86Box, Unreal Gold renders (`b5058d2` … `0e15a7f`) | ✅ |
| 2026-09-26 | D3D HAL on VSA-100 silicon: 40/40 fullscreen (`0d361cc`); `DDCAPS2_FLIPNOVSYNC` - `d3dprobe perf --novsync` 85.0 → 151.2 fps (`f6ed831`, `eebb3da`) | ✅ |
| 2026-09-26 | Live testing paced for `.124`'s 1998 CRT (`vcr_pace.h`: floor, cap, range gate) (`0594e6b`) | ✅ |
| 2026-09-26 | AA cfg 1, 3 and 7 deep-wedge `.124` after our kernel's SLI/AA setup (cfg 3 fill renders: 4 chips 2-sample, 625 Mpix/s) (`904a145`; post-mortem `93fed90`, `2442117`) | 📌 |
| 2026-09-26/27 | 32 bpp Direct3D targets on the VSA-100 (`5be6a59`), hardened and put behind `Diag\D3D32`, default off (`64829cb`, `f55e2f9`, `0ea0e87`) | ✅ verified on silicon 2026-09-28 (d3dprobe 40/40 fullscreen 640x480x32 and 1024x768x32, 42/42 windowed; H&D Deluxe starts) - still default off (vcr-kmd README §roadmap 6) |
| 2026-09-27 | Kernel AA safety net: no-video-mux shapes refused, the `Diag\SliAA` kill switch, `PCI_OP` writes judged, the vendor AA recipe flag-gated, `vcrctl sliaa` (`3dd5629`, `bc04201`, `79718f3`, `8413e3c`) | ⚙️ refusals proven on 86Box only |
| 2026-09-27 | Flip completion rule in `include/vcr_flip.h`, flip counters, the opt-in achieved-refresh deadline (`Diag\FlipDeadline`), `GetScanLine` never unset (`d0e6af7`, `556e2f9`, `8fdcd94`) | ✅ / ⚙️ |
| 2026-09-27 | Integration build verified on the 86Box Voodoo 3 bed - plan steps 5, 7 and 13 (`2fc3de5`) | 📌 |
| 2026-12-20 | UE1 timed by its own timedemo (`timedemo 1` from an `-EXEC=` file in Unreal Gold, Deus Ex's timedemo), so the bench has rows for both: our g2on3 beats AmigaMerlin's translator by 2.6 % in Unreal Gold at 1024x768 (180.25 against 175.6 fps) and 3.5 % at 640x480, and ties it in Deus Ex (134.2 against 134.4) (`vcr-kmd/evidence/perf_1220/ue1_timedemo/`) | 📌 |
| 2026-12-21 | `sliband`: the SLI band height on four chips. The default (32 lines at 768 lines or more) is right: 16 lines is the same speed, 8 lines 1.1-1.8 % slower in Quake III 32 bpp; nothing changes (`vcr-kmd/evidence/perf_1221/sliband/`) | 📌 |
| 2026-12-21/22 | `swappend2`: 1, 2 and 4 pending swaps (`FX_GLIDE_SWAPPENDINGCOUNT`) read the same in every title; the default 2 stays. The first sweep's "2 is slow in RtCW" was RtCW's two speeds (`vcr-kmd/evidence/perf_1221/swappend2/`) | 📌 |
| 2026-12-21 | `aafilt`, cfg 7 (4x AA): point sampling the video output instead of the default 2x2 box filter is faster below 1024 px wide (Quake III 640x480x32 +7.5 %, 76.6 → 82.3; 800x600x32 +15 %, 46.8 → 53.8; Quake II 800x600x16 +15.7 %, 71.5 → 82.7; UT99 +2 %) and the same at 1024x768; the AA LOD dither off is 2.6-3.6 % slower. No default changes: multi-chip AA cannot be photographed, so the picture is a call for the user at the CRT (`vcr-kmd/evidence/perf_1221/aafilt/`) | 📌 |
| 2026-12-21 | `d3stk`: DOOM 3's 5.3 % in `ntdll` was the game's own `Sleep` after the timedemo. Inside the demo's frames the system modules take 1.1 %; the ICD 51 %, our Glide 24 %, the game 23 %. The research item "8 % of the frame blocked in the kernel" has nothing to remove (`vcr-kmd/evidence/perf_1221/d3stk/`) | 📌 |
| 2026-12-21 | `rtstk`: inside RtCW's demo the drivers take 52.6 % of the frame (Glide 31.4 %, ICD 21.2 %), and `__grDrawTriangleList` 27.6 % on its own. The flat profile it explains had counted the level load too (`vcr-kmd/evidence/perf_1221/rtstk/`) | 📌 |
| 2026-12-21/22 | `tsestk`, `tsestk2`: Serious Sam TSE's frame on ICD 0.1.104 + Glide 094i is the game 44 %, the ICD 22.5 %, Glide 22.5 %, and 5.2 % in `grFinish` (about 1 ms of 20.2 ms) waiting for the chips before a depth read-back for the lens flares; no driver change is planned for it. UBCOLOR removed `trans_4_GLubyte_4f_raw` (1.2 % on 0.1.100). `tsestk` itself ran 0.1.100, flat (`vcr-kmd/evidence/perf_1221/tsestk/`, `vcr-kmd/evidence/perf_1221/tsestk2/`) | 📌 |
| 2026-12-22 | `ue1prof`, `ue1prof2`, `ue1prof3`: UE1's busiest thread sampled from outside the process. The game's modules take 71-80 %, our Glide 14-23 %, g2on3 under 1 %, `TlsGetValue` 2.2-2.8 %. ue1prof2 had run 0.94g, which its own module check caught. On 094i (ue1prof3) `TlsGetValue` is gone, but most of its time moved into our Glide (most likely, by inference, into the entry points that make the lookup): Glide + kernel32 18.0 / 25.4 / 16.5 % → 17.1 / 25.7 / 16.2 % in UT, Unreal Gold and Deus Ex (`vcr-kmd/evidence/perf_1221/ue1prof/`, `ue1prof3/`) | 📌 |
| 2026-12-22 | `rtmodes`: RtCW's "two speeds" are its first demo frame, which the timedemo clock includes: it moves a run between 100.7 and 104.9 fps, while the other 419 frames run 105.2-106.3 fps (1.0 % spread, against 4.2 % in the game's figures). The 0.1.105 gate and its RtCW re-run judge RtCW by the demo body; the Glide 094k and 0.1.106-quality gates still read the game's own figure (`vcr-kmd/evidence/perf_1221/rtmodes/`) | 📌 |
| 2026-12-22 | `overlap`, `overlap2` (`glidelab`): the CPU runs about 940 B (4.1 microseconds of bus time) ahead of the V5 6000's bus, for every group size and on 1 chip and 4; one triangle a call runs at 230-231 MB/s. That is 2-4x the earlier estimate. A shadow FIFO trickled into the card must cut RtCW's frame into slices of at most about 940 B with 4.1 microseconds of other CPU work after each: at least 650 slices to hide its 2.66 ms stall (`vcr-kmd/evidence/perf_1221/overlap/`, `vcr-kmd/evidence/perf_1221/overlap2/`) | 📌 |
| 2026-12-23 | **The shadow FIFO's P0 says GO for P1** (design [`docs/research/v5-1222/shadow-fifo.md`](docs/research/v5-1222/shadow-fifo.md): Glide writes its packets into a cached copy of the command FIFO, and a copy-out moves them to the card only as fast as the bus takes them without stalling the CPU). The FIFOSTAT traces (§15.3) and the ring costs measured on the Athlon XP (`ringcost`: a 700 KB frame costs 1.011 ms into a plain 1 MB ring, 0.097 ms into a 64 KB section mapped 16 times; XP refuses write-combined user memory) replayed through `shadowsim.py` predict RtCW +13.8 % with the aliased mirror (+13.2 to +14.3 % over every cost variant; +4.2 % with a plain one), Quake III +2.4 %, TSE +1.9 %, UT +1.7 % (its model fails its self-check), DOOM 3 0 (its traced frames were not its timedemo). The plain mirror's misses cost 0.914 ms a frame and make Quake III and TSE slower, so P1 builds the aliased mirror (`vcr-kmd/evidence/perf_1222/shadowsim/`, `vcr-kmd/evidence/perf_1222/ringcost/`) | 📌 a prediction, not a measurement |
| 2026-12-23 | **Counter-Strike: Source v34 runs on `vcr-kmd`'s Direct3D HAL** (dxlevel 60, staged launcher, clean quit; Valve's stress test 28.8 fps 640x480, 25.5 at 800x600, 14.6 at 1280x960 on one VSA-100). Its de_dust2 drew untextured: the HAL's 4,096-slot surface handle table filled (G42). The table now grows to 65,536 slots (`vcr-kmd/include/vcr_htab.h`), a destroyed texture leaves every context, and the same six-bot match draws textured at 3.4-4.6 fps, 6,116 names at peak (`vcr-kmd/evidence/perf_1223/css_v5/`) | ✅ verified on silicon 2026-12-23 |
| 2026-12-24 | **`vcr-kmd`'s Direct3D HAL can send strips and fans as strips and fans** (G49 part A, `Diag\D3DFastSetup` bit 2, 0x04): TRIANGLESTRIP, TRIANGLEFAN, their indexed forms and TRIANGLEFAN_IMM go to the setup unit as one BEGIN and one DRAW a triangle (n + 2 vertices where the walk sends 3n), a fan with sSetupMode's fan bit set and put back, the rest of a primitive as STARTs once a vertex passes 256 in S/W or T/W. Not in the default 0x11. Host-proven only: `tests/python/test_vcr_kmd_strip_a.py` runs the base build's drawing path and this one on the same DP2 streams - with the bit clear the register writes are byte-identical; with it a setup-unit model forms the same triangles and culling from fewer vertex writes. The `.124` plan is written and NOT RUN (`vcr-kmd/evidence/g49a_1224/README.md`); part B (autostripped indexed lists, bit 3) is not built | ⚙️ in the build, off by default; not on silicon |

### 15.6 Corrections to earlier claims

Kept here so an old number is not re-quoted:

- **"Our Glide runs at 78–94% of retail."** That compared our Glide's
  2026-07-22 sweep against reference runs taken under other conditions. The
  same-ICD, same-conditions A/B on 2026-07-23 measured **46.0 vs 46.3 fps —
  parity**.
- **"0.1.3 = vertex cache."** 0.1.3 is batched triangle submission. The vertex
  cache is the vintage lane's 3dfxopt 0.1.3.
- **The 2026-07-17 "all ours" milestone** used an H5-source `glide3x` from the
  vintage tree, not our Glide fork, which first rendered five days later.
- **0.1.5's gain** was +1.3% (54.2 → 54.9), not +0.7%.
- **Gamma/dither/alpha formats** landed around 0.1.20–0.1.22, not 0.1.30 as
  `OPTIMIZATIONS.md` says; 0.1.30 was the windowed path.
- **"One 0.1.104 RtCW run stalled"** (the 0.1.105 gate, 2026-12-21, and
  three more runs since). None stalled. The demo-body reader takes the
  map load to be the last long frame followed by one under 1 ms; where the
  frame after the load took longer, it took an earlier load, and the window
  held the loading screen (41-46 fps for 105-106 fps demos). `gatesum.py`
  now checks the window against the game's own clock (`RT_ALIGN_MAX`,
  2026-12-23), which moves exactly those four records and nothing else, and
  0.1.105's RtCW verdict is PASS, +0.25 %
  (`vcr-kmd/evidence/perf_1222/icd0105_rtcs/README.md`, "Result").

---

## 16. Known bugs and open issues

Found by code review and, where stated, confirmed on the binary. "Found" is the
date the defect was first written down.

### 16.1 Blocking the Voodoo 4/5 (h5 Glide)

How H1 stops the h5 Glide before any rendering — the target of roadmap Step 2:

```mermaid
sequenceDiagram
    participant App as Game / ICD / glideprobe
    participant GI as grGlideInit
    participant SEL as grSstSelect(0)
    participant TLS as getThreadValueFast()
    App->>GI: grGlideInit()
    GI->>GI: _GlideInitEnvironment → detect board (HWCEXT)
    GI->>SEL: grSstSelect(0)
    SEL->>TLS: GR_DCL_GC — "which Glide context is mine?"
    Note over TLS: mov %fs:(%eax),%eax — eax is whatever was left in it<br/>add $0x18,%eax — the TEB constant, not tlsOffset<br/>mov (%eax),%eax — garbage context pointer
    TLS-->>SEL: garbage gc
    SEL->>SEL: first gc-> dereference faults or wedges
    Note over App,SEL: grSstWinOpen is never reached.<br/>h3 fixed the same asm in a71eb3f with TlsGetValue(_GlideRoot.tlsIndex)
```

**Status 2026-09-24: H1–H7 are fixed** in fork `voidsstr/retro3dfx-glide` `839143c`
(`tests/python/test_h5_glide_fixes.py`); the table below records what each was.
Rebuilding after a header-only fix needs `make clean` — the Makefile does not
track header dependencies, and the first rebuild of H1 silently reused the old
objects (339 broken reads still in the DLL).

| # | Defect | Where | Found | Effect |
|---|---|---|---|---|
| H1 | **(FIXED `839143c`.)** **`getThreadValueFast()` inline asm is broken.** With `"=a"(t)` as operand `%0`, the asm reads `fs:[eax]` from whatever is in `eax`, adds the TEB constant `0x18` where `_GlideRoot.tlsOffset` belongs, and never uses the TLS offset. Confirmed in `out/glide3x_h5.dll`: `mov %fs:(%eax),%eax; add $0x18,%eax; mov (%eax),%eax` — **365** such reads (plus 2 ordinary C-runtime `%fs` reads; the h3 build has only those 2) | `glide3x/h5/glide3/src/fxglide.h` ~2760 | 2026-09-23 (disassembly) | Every `GR_DCL_GC` reads a garbage pointer. h5's `grSstSelect` runs one **inside `grGlideInit`**, so the h5 DLL faults or wedges before any rendering. The same asm was the real cause of the Voodoo 3 crash that `a71eb3f` fixed by switching h3 to `TlsGetValue` (whose comment gives a different, wrong reason). **Correction (audit, 2026-09-24):** H1 is why the 09-04 cell could not render, not a proven cause of the freeze. That build faulted in `grSstSelect` inside `grGlideInit` and never reached `grSstWinOpen`, so "hard-froze at open" is unsupported. Every other observation of the H1 fault alone (h3 on the Voodoo 3, `.143`, `glideprobe` on `.124`) left the box up. What the 09-04 freeze followed was that fault's teardown: the second H1 fault in `DLL_PROCESS_DETACH` skipped `HWCEXT_UNMAP_MEMORY`, leaving the 4-chip mappings with the driver, while Quake II held a fullscreen mode |
| H2 | **(FIXED `839143c`.)** The h3 fixes were not in h5: the `TlsGetValue` accessor and the `grGetString` `gc->bInfo` guard. `patches/h5-bringup-wip.patch` carried them and was **applied by nothing** (its third hunk conflicted with the then-uncommitted `hwcMapBoard` guard); `839143c` ports both, so the patch is superseded | `patches/h5-bringup-wip.patch` | 2026-07-25 (the missing ports were noted with the naming trap; parked as the patch 2026-08-14) | As H1 |
| H3 | A failed board map is reported through the Glide error callback, and init continues if that callback returns. **Latent today:** `_GlideInitEnvironment` installs the default callback just before detection (which runs once), and the default shows a **modal MessageBox** before `exit(1)` — which has hung headless runs. The continue-into-`hwcInitRegisters`-with-a-zero-base path matters only if that forced reset is ever removed | `gpci.c` ~1100, ~1299 | 2026-09-23 | A modal dialog instead of a clean error; latent fault |
| H4 | `GET_SLAVE_REGS` result is not zeroed, its return is not checked, zero slave bases are accepted | `minihwc.c` ~1936 | 2026-09-23 | Multi-chip boards map garbage for chips 1–3 |
| H5 | `SLI_AA_REQUEST`'s return value is ignored and the log prints a constant `ExtEscape retVal=1` (`retVal` is initialised to `FXTRUE` and never assigned) | `minihwc.c` ~4797 | 2026-09-23 | A refused SLI/AA setup looks like success |
| H6 | `monitorEnum` probes only escapes `0x3df3` and `0xfd3`, never the XP code `0x13df3` (h3 tries all three) | `minihwc.c` ~1199 | 2026-09-23 | A driver answering only the XP code shows no board |
| H7 | `outputBpp != 32 \|\| outputBpp != 15` is always true, so `FX_GLIDE_BPP` is always reset to 0 | `gpci.c` ~1783 | 2026-09-23 | Forcing 32-bpp (or 15-bpp) output via `FX_GLIDE_BPP` never works; `FX_GLIDE_AA_SAMPLE` on 16-bit apps is unaffected |
| H8 | **OPEN in the deployed `104fa84`; guarded in the asm A/B build** (the guard is fork branch `retro3dfx-tls64-guard`, `1ac2d04` over `0401004`, pushed to GitHub - an earlier wording here called it local and unpushed, which was wrong; cherry-picked unchanged as `383140a` onto `104fa84` in branch `retro3dfx-asm-104fa84`, whose `b11235b` built the A/B's `glide3x_h5_x86.dll` `9f294b84` (`7af6bd5`'s `44c63e2e` before LFB-DSTALIGN, H11)). `initThreadStorage()` only REPORTS a failed `TlsAlloc` or an index >= 64 and carries on when the error callback returns, which our ICD's does (0.1.67). No index: `grGlideInit`'s `_grResetTriStats()` writes through a NULL GC (both builds). Index >= 64 in the asm build (`glide3x_h5_x86.dll`): `xdrawtri.asm`/`xdraw3.asm` read the GC at `[fs:18h]` + `tlsOffset`, past the TEB's 64 inline `TlsSlots`; the C build reads it with `TlsGetValue` and takes any index. With the guard such a process gets no board and the ICD fails the context cleanly. Land it on `glide-devel-sezero` before the asm build becomes the system Glide (`vcr-kmd/evidence/perf_1216/asmglide/`) | `gthread.c` `initThreadStorage`, `diglide.c` `grGlideInit` | 2026-12-07 (review) | Latent: `.124` has handed out low indices (h3 measured 18) |
| H9 | **(FIXED in Glide 094k, C and asm builds: fork `retro3dfx-094k-h9` `83a06f2`, gate passed 2026-12-22, `vcr-kmd/evidence/perf_1222/glide094k/`. Not deployed: `.124`'s system32 0.94g still has it.)** `grTexDownloadMipMapLevelPartialRowExt` sends a 32-bit row patch that is two texels wide after its 64-bit alignment - two texels at an even `s`, or ONE texel at an odd `s` (aligned down to `s - 1`) - to column 1 (`widthSel = width >> 1`), `_grTexDownload_Default_32_1` in every table, which writes ONE dword: the second texel - for an odd-`s` single texel, the one that changed - is never sent. 8/16-bit rows are not affected (`tests/native/test_h5_partialrow_4bit.c` `known_bug_h9_*`, exhaustive) | `gtexdl.c` `grTexDownloadMipMapLevelPartialRowExt` | 2026-12-16 (asm A/B review fixes) | A narrow 32-bit `glTexSubImage2D` through our ICD's sub-row path (`fxTMReloadSubRect`) can leave one stale texel |
| H10 | **FIXED on branch `retro3dfx-asm-104fa84` (`14c8192` + r2 `7af6bd5`), not in the deployed `104fa84`** - asm builds only. The same function picks the column with `widthSel = width >> 1` for FXT1/DXT1 too, where `width` is the whole level's and `max_s = width >> 3` is clamped to 1, so a 4- or 8-wide level reached columns 2-4 with `max_s` 1: harmless in the C build (`_grTexDownload_Default_4_WideS` loops `s < max_s`), an endless FIFO write in the asm build (`_grTexDownload_3DNow_MMX` / `_MMX` copy two dwords a step and stop only at exactly zero bytes). Now an odd 4-bit dword count goes to column 1, `_grTexDownload_Default_4_8` (`h5partialrow.h`); the C build's packets are unchanged | `gtexdl.c`, `xtexdl.asm` | 2026-12-16 (review of the asm A/B build) | Unreachable from our ICD (it sends no compressed level as sub-rows); any other caller of the extension with FXT1/DXT1 on the asm build would have hung or overrun the FIFO |
| H11 | **FIXED on branch `retro3dfx-asm-104fa84` (`b11235b` LFB-DSTALIGN), not in the deployed `104fa84`** - asm builds only, pre-existing in every GCC build of `glfb.c`. `grLfbWriteRegion`'s 32 bpp row copy (`SET_LFB_STRAIGHT && GL_X86`: `MMX_DSTLINE4`, or `FPU_DSTLINE4` without MMX) aligns the destination with one dword when it is 4 mod 8, then copies 8 bytes a step - in 3dfx's MSVC (`test edi, 4`) and Watcom versions. The GCC versions tested `testl $1, %edi`: a dword-aligned LFB pointer never has bit 0 set, so the step never ran and a row starting at an odd pixel stored every `movq`/`fistpq` 4 mod 8, two bus writes each on the V5's LFB; the pixels were right. Fixed in place (two immediates: the A/B DLL `9f294b84` differs from `44c63e2e` in exactly those two code bytes, `vcr-kmd/evidence/perf_1216/asmglide/lfb_dstalign_vs_44c63e2e.txt`; the C build's `glfb.o` is unchanged) | `glfb.c` `MMX_DSTLINE4`, `FPU_DSTLINE4` (GCC) | 2026-12-16 (second review of the asm A/B) | Not reached by our ICD (it never calls `grLfbWriteRegion`); a Glide 3 title writing 32-bit LFB rows at an odd x on the asm build as the system Glide. `tests/python/test_h5_lfb_dstalign.py` runs both macros from the commit in a 32-bit freestanding program with EFLAGS.AC set: exact rows, no misaligned access; `7af6bd5`'s raise #AC |
| H12 | **FIXED on branch `retro3dfx-asm-104fa84` (`57fed0a` PARTIALROW-TEXBYTES) and in the 094g integration (`cc72588`), not in the deployed `104fa84`** - both builds, upstream code. `grTexDownloadMipMapLevelPartialRowExt` added `(max_s-min_s)*(max_t-t+1)*4` to `gc->stats.texBytes` after converting min_s to BYTES and setting max_s in DWORDS: NEGATIVE for a row starting past about a quarter of its level. A statistic only - the download is the same (`tests/python/test_h5_partialrow_texbytes.py` runs both versions of the block side by side) | `gtexdl.c` `grTexDownloadMipMapLevelPartialRowExt` | 2026-12-16 (094g final review) | `FX_GLIDE_OSD=full`'s TEX line under Quake II's lightmap rows: 219, 175, 131, 87, then ~135,000 KB a frame for 4 (`gosd_delta32` reads a counter that went backwards as a `grResetTriStats`) |
| H13 | **FIXED on branch `retro3dfx-osd` (`db99bd6` OSD-FRAMEGATE) and in the 094g integration** - the overlay only. tbext sets `gc->curBuffer = 0xffffffff`, so a texture-buffer frame never had toBackBuffer and `gosd_frame` counted it `front` (`texbuf` was unreachable with 2-3 buffers); and `|| num_buffers < 2` made a single-buffered swap right after leaving tbext, with no draw since, a DRAWN frame - the panel into texture memory | `gosd.h` `gosd_frame`, `gosd.c` `_grOsdSwap` | 2026-12-16 (094g final review) | The totals line's reasons; the single-buffered draw (from code reading; our ICD never uses tbext) |
| H14 | **FIXED on branch `retro3dfx-quincunx` (`af8d5ce` AAF-KILLREAD) and in the 094g integration** - the AA filters only. The `Diag\AaFilter` kill switch counted only an exact 4-byte REG_DWORD: a REG_SZ `"0"` (`reg add ... /d 0` without `/t`), REG_BINARY, a QWORD or a failed open read as ABSENT - the filter ran and the open line said `(absent)0`. Now such a value is UNREADABLE, which kills, and the open line says so | `hwcaaf.c` `aafDiagAaFilter`, `h5aafilter.h` `h5AafDiagState` | 2026-12-16 (094g final review) | A kill switch set the wrong way after a freeze would not have stopped the next scaler write |
| H15 | **OPEN.** At a CLEAN DOOM 3 exit, command FIFO 0 was still on when our h5 Glide released its views, and the kernel ring shows `engine reset (stale command FIFO)`: the stale-FIFO guard (G01) turned the FIFO off and reset the engine, the same lines a force-killed process leaves. Whether Glide should stop its FIFO at close, rather than leave it to the guard, is open | h5 Glide close path; vcr-kmd's stale command FIFO guard | 2026-12-22 (retro-3dfx FINDINGS 23:40; ring `vcr-kmd/evidence/perf_1222/icd0105_d3redo/round_doom3_105b/ring_cfg5.txt`) | The one clean exit read so far ends in the same engine reset as a forced kill. So the reset alone cannot explain the Counter-Strike slowdown after a forced kill (H16) |
| H16 | **OPEN, cause unknown; maybe no forced-kill effect at all.** After a game is force-killed, Counter-Strike 1.6 runs 22-32 % slower for the rest of the boot: in the ICD 0.1.105 gate the same DLL ran 130.1 and 130.5 fps before Serious Sam was force-killed and 88.5 and 93.4 after it. Quake III and DOOM 3 were unchanged after kills; RtCW ran lower after them in one gate (95.6-104.3 fps against 102.9-107.8) and faster after them in the Glide 094k gate (FINDINGS 23:40) | unknown; the candidates are the kernel-driver state the reset leaves, the display mode or refresh, and memory or the file cache | 2026-12-22 (retro-3dfx FINDINGS 21:15; `vcr-kmd/evidence/perf_1221/icd0105/`) | A speed cell is comparable only with cells that ran before any forced kill in its boot. A player who kills a hung game may get a slower machine until the next boot. The diagnosis (2026-12-23, `vcr-kmd/evidence/perf_1222/icd0105_rtcs/`) forced no kill, but found the same slow climb after every safe-reboot with no kill before it (43, 56, 60, 61, 70, 80, 87 fps, full speed by run 8) and a shorter one after a TSE run that closed by itself (63, 108, 133): H16's slow runs may be that warm-up |

### 16.2 Glide h3 and glide2x

| # | Defect | Found |
|---|---|---|
| G1 | Our glide2x wedges the Voodoo 3 under sustained load: a 640×480 Unreal Gold `-benchmark` wedged `.124` about 20 s in; only the 96 s intro flyby at 640×480 @ 100 Hz ran clean | 2026-08-04 |
| G2 | 800×600 fullscreen Glide 2 wedged `.124` twice (a TDR back to VGA, then a hard wedge) | 2026-08-04 |
| G3 | **(FIXED for h5 in fork `694e2e3`, 2026-09-24; h3/cvg still unbounded.)** **No lane of our Glide fork bounds its FIFO `makeRoom` / `grSstIdle` spins** (no `WEDGE` bound anywhere in the fork). The vintage glide2 got WEDGE-BREAK bounds in `retro-3dfx` `2b3e832` (2026-08-03). A stalled chip spins forever — a candidate contributor to the V5 6000 freeze | 2026-09-23 |
| G4 | `out/glide2x.dll` lacks the lost `79ee51e` XP bring-up guards (§15.4) — do not set any box to launch a Glide 2 game on it | 2026-09-23 |
| G5 | **Fixed on the host 2026-12-24, not yet on `.243`.** The cvg (Voodoo 2) `grLfbReadRegion` dropped the last column of some reads: with three colour buffers, reading the third, a region that starts part-way into a 64-pixel group and ends in its second half got one pixel short a row (x 608, width 32 got 31); 3dfx's Glide returns all 32. In a replay of Half-Life's calls, column 639 differed in 13,279 pixel reads. Whole-width reads (the games' screenshots) were not affected. The cause was one term, `end - kTileSize - sizeof(FxU16)`, in both cvg trees' `glfb.c`. Fork `voodoo2-g3-lfbread` `efde34c` removes it. On the host all 1,049,600 reads are right, where the deployed source gets 48,640 wrong. The candidate `dc305adb` is the running `cff8df2d` plus that one byte ([`voodoo2/results/lfbread1224/`](voodoo2/results/lfbread1224/README.md)) | 2026-12-23 |
| G6 | **OPEN, cvg Glide 2.** Half-Life's frames 419-421 still depart from 3dfx's in game runs (258-271 px more than 8 off, most at the right edge; 3dfx against itself 43-53), while a replay of a 3dfx-recorded call stream draws 3dfx's picture exactly. The game's calls vary from run to run, and why they differ more beside our DLL is not known. Half-Life keeps 3dfx's Glide. Also untested since the colour fix: the AA and polygon paths, which neither game calls; and the fork's `Makefile.DJ`, `Makefile.win32` and `Makefile.linux` still build Glide 2 packed ([`voodoo2/results/iter1222/`](voodoo2/results/iter1222/README.md)) | 2026-12-23 |

### 16.3 Display driver

| # | Defect | Where | Found |
|---|---|---|---|
| D1 | `vcr-disp` request/response layout does not match Glide's HWCEXT structs; does not compile (missing files, mismatched names, undefined `PDEV_context`); kernel calls in a GDI DLL; no miniport; no test | `vcr-disp/` | 2026-09-23 |
| D2 | fxD3D's `FXDBG_TEX` escape is `0x3DF0+3 = 0x3DF3` — **Glide's HWCEXT code.** With `fxd3ddd` active, any Glide app's probe would draw a test quad | `scripts/3dfx/driver/nt/gbkdebug.h` | 2026-09-23 |
| D3 | `fxd3d.inf` is unusable: undecorated services section, no `InstalledDisplayDrivers`/DefaultSettings, copies files that are never built | `scripts/3dfx/driver/fxd3d.inf` | acknowledged in `chassis.c` |
| D4 | fxD3D's kernel backend, `vcr-disp`'s constants and `vcr-disp-h5`'s INF are **Voodoo 3 only**; there is no Voodoo 3 in the fleet | several | 2026-08-11 onward |

### 16.4 OpenGL ICD

| # | Defect | Where | Effect |
|---|---|---|---|
| I1 | **(FIXED in 0.1.64, 2026-09-24 — `fxBestRefresh()` re-implemented; verified 100 Hz @1024×768 / 120 Hz @640×480 on the V5 6000. The 0.1.35 cursor is still lost.)** **Refresh is hard-coded to 60 Hz**, and the 0.1.34 fix (monitor-max refresh) and 0.1.35 software cursor **exist in no source** — only in the CHANGELOG and in their tests | `fxapi.c` ~342 | Every fullscreen game runs at 60 Hz unless a Glide refresh override is set (`FX_GLIDE_REFRESH` on h3/h5, `SSTV2_REFRESH_*` on cvg) |
| I2 | No `texture_env_combine` on the Voodoo 3 (h3 Glide has no COMBINE extension and nobody implemented it) | `fxdd.c` | Lightmap/overbright games (Quake III overbright, SoF, JK2) render dark (REVIEW-FINDINGS C2) |
| I3 | The ARGB1555 pixel formats (3–4) are picked for alpha requests, but a Voodoo 3 can only open RGB565, so context creation fails later | `fxwgl.c`, `fxapi.c` ~709 | The "alpha PFD" compat fix moved the failure instead of removing it |
| I4 | **(FIXED in 0.1.106-quality, fork `retro3dfx-0106-quality` `455aae9`, gate passed 2026-12-23 (`vcr-kmd/evidence/perf_1222/icd0106q/`); not deployed, it ships with the 0.1.106 merge. One LOD-bias rule for both TMU paths: the application's own bias wins, then a forced bias, then the bias the board's Glide opened the TMU with.)** Default LOD bias −0.5 is re-applied on every single-TMU setup (overwriting a bias the app set) and **not** applied on the two-TMU path | `fxsetup.c` | Inconsistent sharpness between single- and multi-texture passes |
| I5 | **(FIXED in 0.1.106-quality, fork `retro3dfx-0106-quality` `455aae9`, gate passed 2026-12-23 (`vcr-kmd/evidence/perf_1222/icd0106q/`); not deployed, it ships with the 0.1.106 merge. Present only with `RETROGL_EXT_SHADOW=0`.)** The `grTexCombine` shadow (0.1.52) can go stale on Voodoo 4/5, where `grTex*CombineExt` writes the same registers without updating it | `fxsetup.h` ~665 | A later identical combine call can be skipped wrongly |
| I6 | Windowed path: a later init failure calls `grSstWinClose` instead of `fxWinClose` (leaks DirectDraw); back buffer always 565; swap interval ignored | `fxapi.c` ~909, `fxwindow.c` | Only when `FX_WINDOWED` is set |
| I7 | `C:\retrogl.log` is always on, with no switch | `fxrlog.h` | A write to `C:\` on every event. **Measured 2026-12-22: no line is written per frame by default** (every call is init, teardown or gated); a process writes 43-146 lines whatever its frame count, so 0.1.106-quality changes no code for it (`vcr-kmd/evidence/perf_1222/icd0106q/`) |
| I8 | **(FIXED in 0.1.106-quality, fork `retro3dfx-0106-quality` `455aae9`, gate passed 2026-12-23 (`vcr-kmd/evidence/perf_1222/icd0106q/`); not deployed, it ships with the 0.1.106 merge. `FX_TRACE_TEX` is read once; the SGIS shim has cached its read since 0.1.72.)** `getenv` on every call in the SGIS shim and in `TexImage2D` (`FX_TRACE_TEX`) | `fxwgl.c`, `fxddtex.c` | Small per-call cost |
| I9 | The patch puts `fxp_*` counters into core Mesa (`tnl/t_vtx_api.c`), so a non-FX build no longer links; the Makefile default `CPU=pentium` contradicts `-mfpmath=sse` | patch, `Makefile.mgw` | Build hygiene |
| I10 | **(FIXED in 0.1.106-quality, fork `retro3dfx-0106-quality` `455aae9`, gate passed 2026-12-23 (`vcr-kmd/evidence/perf_1222/icd0106q/`); not deployed, it ships with the 0.1.106 merge. The procedure goes back to the window it was taken from.)** The window procedure is restored from `WindowFromDC` of a possibly stale HDC | `fxwgl.c` ~457 | REVIEW-FINDINGS B3/B4 |
| I11 | **(Does not reproduce on the V5 6000 with 0.1.61/0.1.62, 2026-09-24 — kept for the V5 5500 record.)** **On a Voodoo 4/5 the ICD stops after the mode set even over known-good retail Glide.** Quake II logs `...calling CDS: ok` and nothing further, three runs: no fps, no `GL_RENDERER`, no crash. Measured on `.143` (V5 5500) on 2026-08-14 with a retail-linked build stamped v0.1.2 (2,749,065 B, ~0.1.33 source) over the 344,064 B retail `glide3x` that runs the vintage ICD at 159.5 fps. Not the ABI — all 65 imports resolve. Cause unknown | ICD init on VSA-100 | Stopped our ICD (a ~0.1.33-source build) on the V5 5500; expect the same with 0.1.61, including in §17.1 Step 1, until measured |
| I12 | **(Very likely FIXED in 0.1.66, 2026-09-24: a stack overflow in `_mesa_unpack_color_span_chan`'s 80 KB frame under a Quake II-engine texture upload; SiN Gold now runs on the V5 6000. The demo-playback timing itself is not yet re-measured.)** SiN's demo playback stalls at GL init on our ICD (2026-07-21); the bundled MiniGL plays it at 29.5 fps @640 | — | SiN stays on its MiniGL |
| I13 | **OPEN, candidate only.** 0.1.106-quality runs Quake II 1024x768x32 0.45 % slower than 0.1.104: all four of its runs (172.7-173.0) below all four of 0.1.104's (173.3-173.8), with 0.1.104 run on both sides. Two of its changes can cost a CPU-bound title: I4's rule now runs at every texture setup (two `fxSetupLodBias` calls per two-TMU setup, about 20 cycles each), and I4's three fields sit in the middle of the context struct, moving every field after them. Which one it is is not measured | `fxlodbias.h`, `fxsetup.c`, `fxdrv.h` (`retro3dfx-0106-quality`) | The 0.1.106 merge adds a one-flag early exit to `fxSetupLodBias` and moves the fields to the end of the struct; its gate measures Quake II against 0.1.105 (`vcr-kmd/evidence/perf_1222/icd0106q/`) |

### 16.5 Tooling and documentation

| # | Defect | Where |
|---|---|---|
| T1 | **Fixed 2026-12-24.** `driver-bench` parsed the version with `\[retro3dfx ([0-9.]+)\]` from GL_RENDERER. Since 0.1.83 the tag is `[voodoo-cleanroom …]` and it sits in GL_VERSION, so runs recorded `driver_version=unknown` and `ingest.py` recorded `unversioned`. Each of `run_bench.py`'s six runners now reads the GL_VERSION line too. Both files read GL_VERSION first, accept either tag, and record `gl_version` on each row. Test: `tests/python/test_bench_version_parse.py` | `.claude/skills/driver-bench/run_bench.py`, `benchmarks/ingest.py` |
| T2 | `game_sweep.py` looks for the ICD and Glide in paths that no longer exist, so it stops with "no icd artifact found - pass --icd". **Open, and the obvious fix is wrong:** pointing it at `voodoo-cleanroom/out/` would copy that folder's September builds into every game, because `out/` is not kept current. The deployed builds are pinned by md5 in the deploy steps and archived under `~/.retro-fleet/`. Until a manifest of the deployed builds exists, pass `--icd`/`--glide2`/`--glide3` | `.claude/skills/driver-install/game_sweep.py:65-70` |
| T3 | `build-stack.sh` never fetches, builds uncommitted edits, does not `make clean` the ICD, reports a failed MesaFX make or a patch that no longer applies without failing, hands glide2x h3 an `OPTFLAGS` it ignores, and labels that build "(Napalm)"; `build-mesafx-retail.sh` burns a build number on a failed build and only warns on a wrong-ABI link (§8.2, §8.3) | `build-stack.sh`, `build-mesafx-retail.sh` |
| T4 | **Fixed 2026-12-24.** `v56k_bench.py`'s game-local Glide guard worked by size alone. (1) The refusal of the 989,027-byte open `glide3x_h5.dll` from before H1-H7, which hard-freezes the board, **stays keyed on size, on purpose**. A rebuild of that source keeps its size, not its md5: two such builds are on record. The refusal now names the md5. Our current h5 Glide is another size (094g `d2c099dc`: 1,096,413 B) and was never refused. (2) The nGlide move-aside renamed **any** 1,310,720-byte glide DLL beside a game to `.v56kbak`, and missed nGlide's 1,331,200-byte `glide3x.dll`. It now acts only on nGlide 2.61's md5s (pinned to `stage-fleetres.py` `NGLIDE_MD5`). A same-size file with another md5 is left in place and the title is refused. (3) `--allow-open-glide` was accepted and ignored; it now does what its help says. Tests: `tests/python/test_v56k_bench.py`; 6 new or changed tests fail on the old guard | `../scripts/benchmarks/v56k_bench.py` (`preflight_title_dlls`) |
| T5 | Commit `79ee51e` cited by the CHANGELOG for the glide2x bring-up is not in the fork on GitHub | CHANGELOG |
| T6 | Several docs still describe `.124` as a Voodoo 3 (see the index in §20), including the `voodoo3-driver-dev` skill, which also documents the lost `FX_DUMP_FRONT` as available. `../tests/README.md` names `patches/mesafx-sgis-multitexture.patch`, which does not exist (it was renamed `mesafx-voodoo2-icd.patch` in `ec8d329`; the CHANGELOG was corrected 2026-09-23) | various |
| T7 | **A clean DOOM 3 exit on `.124` takes about 10 s after the desktop mode is back**, and the bench allows a game 10 s after WM_CLOSE, so almost every DOOM 3 run there is force-killed: after all 7 of its runs in both the Glide 094k gate and the 0.1.106-quality gate (TSE after 4 of 7 in each), 44 DOOM 3 kills counted since 2026-12-19. The driver's part of the exit takes milliseconds. Likely cause (unproven): `.124` has 255 MB of RAM against DOOM 3's 384 MB minimum, so its heap is paged out and freed at exit; a page-read count before and after a DOOM 3 cell would settle it. The bench on `master` (`73092078`) gives DOOM 3 60 s; the gates of 2026-12-22 and 23 ran a copy that still allowed 10 s. A forced kill may also disturb the later cells of its boot (H16) (`vcr-kmd/evidence/perf_1222/glide094k/`, `vcr-kmd/evidence/perf_1222/icd0106q/`) | `scripts/benchmarks/v56k_bench.py` `graceful_kill`; retro-3dfx FINDINGS 2026-12-22 23:40 |

---

## 17. Roadmap

**Next, as of 2026-12-23.** The running list, with the evidence for each item, is
[`docs/remaining-work.md`](docs/remaining-work.md). Nothing below is deployed, and nothing
reaches `.124`'s system drivers without the user's go (item 7).

1. **ICD 0.1.105: 15 of 16.** `vcr-kmd/evidence/perf_1222/icd0105_rtcs/` ran 2026-12-23
   01:58-03:11. RtCW passes on the re-read (+0.11 % there, +0.25 % in the release gate's own runs)
   once the frame window is checked against the game's clock. Counter-Strike has no verdict: after a
   reboot it takes about eight runs to reach full speed. The 0.1.106 merge's gate measures it again.
2. **The ICD 0.1.106 merge and its gate.** 0.1.105 plus 0.1.106-quality, with Quake II's
   0.45 % (I13) addressed: a one-flag early exit in `fxSetupLodBias` and the new fields at the
   end of the context struct. Built (fork `retro3dfx-0106` `88d45a2`, `8b5f1da7`); its gate ran on
   `.124` on 2026-12-23, 06:12-08:14, and did NOT pass: Quake III 1024x768x16 -0.25 % and TSE
   -0.27 %, every picture the same, Quake II's 0.45 % gone (`vcr-kmd/evidence/perf_1223/icd0106/`;
   corrected 2026-12-24).
3. **DOOM 3's NV10 back end on the card** (`RETROGL_NV10`, opt-in). Done on the host and in Wine,
   each stage with its own review: the classifier and `RETROGL_NV10_TRACE` (S2), the hardware setup
   for P1, P2, P3/P5 and the ambient pass (S3), DOOM 3's own trace under Wine (S0e), the specular
   pass in the flat mode (S4, `retro3dfx-0107-nv10` `6406e7a`) and in the ratio mode (S5,
   `retro3dfx-0108-nv10s5` `30e2152`, 2026-12-24) (`vcr-kmd/evidence/perf_1222/icdnv10s2/`,
   `perf_1223/icdnv10s4/`, `perf_1223/icdnv10s5/`). Next: one candidate with 0.1.106's fixes
   (`retro3dfx-0108-int`, being built, `perf_1224/icd0108/`), then S6 on `.124`. The reduced S6
   step of 2026-12-23 ran only its warm-up, with `RETROGL_NV10` unset, and is INVALID
   (`vcr-kmd/evidence/perf_1223/icdnv10s6a/`).
4. **The shadow FIFO, phase 1** ([`docs/research/v5-1222/shadow-fifo.md`](docs/research/v5-1222/shadow-fifo.md)
   §9.2): the aliased mirror (a 64 KB section mapped 16 times), the drains at every sync point,
   the wrap, a lost context and the write-through while an LFB lock is held, behind
   `FX_GLIDE_SHADOWFIFO`, off by default, then its gate (frames identical, the off / mode 2 /
   mode 3 cells). P2 (trickle at Glide's own sites) is a measurement, not a release. P3 (the ICD
   hook) is the first phase meant to be faster: it passes only if RtCW's body fps rises by at
   least twice the off arm's spread in at least 4 of 5 pairs. The 13.8 % in §15.5 is a prediction.
5. **mglx on the Voodoo 2.** Its milestone-1 gate on `.243` in Glide-call mode (step B, against
   Quake II's own MiniGL `332ee07b`, `voodoo2/plans/mglx_gate.json`) is being run (workflow
   `v2-mglx-m1-243`). Step C (our own FIFO packets) runs first in the 86Box Win98 VM, then
   attended on `.243`: a packet the chip misreads can freeze the box.
6. **Adopt the Voodoo 2 colour fix everywhere.** Build `voodoo2/out/` from `e2706dd`
   (`build-v2.sh`; an `out/glide2x_v2.dll` from an older pin must never be deployed), merge `e2706dd` into
   `voodoo2-g3-xport` and `voodoo2-g3-fiforate` once the mglx workflow ends (either would
   otherwise bring the packed colour and the 2x2 dither default back), and fast-forward
   `voodoo2-g3` if the lane keeps one branch.
7. **Waiting on the user** (remaining-work's 14 items, grouped):
   1. **`deploy0104` first:** make ICD 0.1.104 and Glide 094i `.124`'s system drivers. The step
      stages both, runs a smoke round and rolls both back by itself if any title reads low; it
      runs when its folder gets a `READY` file. Rollback: 0.1.100 `aa5b20e2` + 0.94g `d2c099dc`
      (`vcr-kmd/evidence/perf_1221/deploy0104/`). 094k can stand in for 094i.
   2. AmigaMerlin removal steps 3 (`3dfxOGL.dll`) and 5 (the display driver, the miniport and
      the `3dfxvs` key; needs the user present).
   3. Trilinear on the V5 (`RETROGL_TRILINEAR=dither`, 1.5-8.6 % slower): wanted, and the
      default?
   4. Picture verdicts at the CRT: the quincunx AA filters, the video filter under 4x AA
      (`aafilt`), the Voodoo 2 output filter threshold `0x180c18`, the Voodoo 2 splash.
   5. The 85 Hz refresh A/B (attended); the compressed-texture "as-played" rows; the Control
      Panel's icon; the fate of fxD3D and `vcr-disp`; the 12-17 plan draft.
   6. The Voodoo 2 deploy route beyond Quake II, and Quake II at 800x600 on `.243` once seen on
      its monitor.
   7. The 86Box Voodoo 3 bed's XP is at its activation prompt, so G47's A/B cannot run there.
   8. Where mglx's first step C runs: in W98BUILD, which another session uses, or on `.243` with
      the user there.

### 17.1 Voodoo 5 6000 bring-up (after the AmigaMerlin campaign on `.124`)

`.124` is the reference box for the AmigaMerlin benchmark campaign, so nothing
here runs until that campaign's matrix is done or the user frees the box. Each
gate uses the least risky change first, and every attempt runs with the
flight recorders armed (`glideprobe` log, `v56k_diag.py ring` and `quiet`), so a
hang names its call instead of costing a blind power cycle.

```mermaid
flowchart TD
    classDef safe fill:#1f6f43,stroke:#0d3b22,color:#ffffff
    classDef work fill:#2d4f7c,stroke:#16273e,color:#ffffff
    classDef risk fill:#7a2330,stroke:#3d1118,color:#ffffff

    C["Step 1 · DONE 2026-09-24 · our ICD over AmigaMerlin's own Glide + display driver<br/>game-local retrogl.dll only — nothing in system32<br/>Quake II faster, Quake III level-to-ahead (§13.3)"]:::safe
    F["Step 2 · fix the h5 Glide on the dev host<br/>H1 TLS accessor · H2 grGetString guard · reconcile the hwcMapBoard guard<br/>H3–H7 · native tests for each · --debug build"]:::work
    P["Step 3 · glideprobe --noopen with our h5 Glide<br/>GDBG_FILE + fxscan ring armed"]:::risk
    O["Step 4 · glideprobe open 640×480<br/>cfg 0 single chip → cfg 2 → cfg 5 four-way SLI"]:::risk
    Q["Step 5 · our ICD over our h5 Glide<br/>Quake III / Quake II timedemos, labelled ALL-OURS-GLIDE"]:::risk
    C --> F --> P --> O --> Q
```

**Step 1 ran on 2026-09-24 and passed** ([§13.3](#133-voodoo-5-6000-124-athlon-xp-2400-2026-09-24)): no stall at the mode set, no
wedge, and the lock-ups seen on this box follow AmigaMerlin's own stack (Quake
III and RtCW on the retail ICD), not ours. What it said before it ran:
Step 1 is also the cheapest experiment on the V5 6000 lock-ups: if the stalls
follow AmigaMerlin's Glide with our ICD on top, the fault is below the ICD.
**But expect I11:** this pairing already stopped at the mode set on the V5 5500
(2026-08-14), with a build from ~0.1.33 source, so 0.1.61 may do the same. Arm
`C:\retrogl.log` and run `glideprobe --noopen` with AmigaMerlin's Glide first;
treat a stop at the mode set as I11, not as the V5 6000 lock-up, and record the
`grSstWinOpen` arguments `retrogl.log` shows.

### 17.2 Voodoo 2 (`.243`)

1. **A/B the `voodoo2-g3` builds on `.243`** against 3dfx's 3.02.02 kit, game-local
   (`voodoo2/v2run.py`): Quake II demo1, demo2 and crusher through the MiniGL (Glide 2)
   and through `3dfxvgl` (Glide 3), SiN, GLQuake, Hexen II. At least five runs an arm,
   the same sound settings, `scripts/fleet/safe-reboot.py` between batches. Photograph
   our splash on the box (`FX_V2_SHOT`). **Quake II's part ran on 2026-12-21**
   (`voodoo2/results/batch_20261221-143327_ab1220`, with sound): demo1 through the MiniGL and
   Glide 2 +1.6 %, through `3dfxvgl` and Glide 3 -0.7 %, demo2 equal.
2. **Optimize the CPU side.** The box is CPU-bound (800x600 costs nothing at 640x480's
   fps), so what Glide spends per triangle on a P54C is the lever. 3dfx's asm triangle
   setup against our C build (`glide2x_v2.dll` vs `glide2x_v2_c.dll`) is the first
   measurement.
3. **Judge the video filter by eye** (0x180c18 against 3dfx's 0x080408): there is no
   capture of the analog output, and `FX_V2_SHOT` sees the frame before the filter.
4. The `.171` items (the ICD's lightmap pass, SGIS multitexture, occlusion culling,
   paletted textures; August 2026) were about our ICD on a Pentium 4. They do not apply
   while the card is in a Pentium 166 that our SSE builds of the ICD cannot run on.

### 17.3 ICD

1. Restore 0.1.34/0.1.35 (monitor-max refresh, software cursor) from the logic
   their tests still carry.
2. Fix I3 (alpha formats on Voodoo 3). I4 (LOD bias on both TMU paths) and I5 are fixed in
   candidate 0.1.106-quality, and I7 needs no change: the log writes no line per frame
   (`vcr-kmd/evidence/perf_1222/icd0106q/`). They ship with the 0.1.106 merge.
3. Add tests for the fixes listed at the end of §12.
4. `texture_env_combine` on the Voodoo 3 (I2), if a Voodoo 3 returns to the fleet.

### 17.4 Display driver

1. Decide between fxD3D and `vcr-disp` — fxD3D is far ahead; `vcr-disp` could
   reuse its GDI chassis.
2. Fix D2 (move the `fxdbg` escapes out of `0x3DF0..0x3DF4` — `FXDBG_READBACK`
   `0x3DF4` also equals h5's `EXT_HWC_SHARE_CPUTYPE`) and D3 (a real Display INF).
3. An H5 (VSA-100) backend for the kernel Glide, so M4d has hardware to run on.

### 17.5 Tooling

Fix T1 (`driver-bench` version regex) and T2 (`game_sweep.py` paths) before the
next benchmark or deploy of this stack, and add bounded waits to our Glide's
FIFO spins (G3) before the next Voodoo 5 attempt.

---

## 18. Telling the stacks apart

| | **This stack** — clean-room MesaFX | **Vintage lane** — `retro-3dfx` SGL |
|---|---|---|
| Origin | Mesa 6.2.2 (Brian Paul, MIT) + 3dfx GPL Glide | 3dfx's leaked/released H5 source; SGI 1991–97 OpenGL |
| ICD files | `src/mesa/drivers/glide/fx*.c` | `SST_*.c`, `sst_export.c`, `__glSST*` |
| Build | mingw gcc 13 on Linux | Wine + MSVC / Windows 2000 DDK |
| ICD size / version | ~2.7 MB / **0.1.x** | ~704 KB / **0.1.0–0.5.0** (the version is in the renderer string from 0.2.0) |
| Renderer string | `Mesa Glide v0.62 <board>`; the build is in `GL_VERSION` `… [voodoo-cleanroom 0.1.N]` since 0.1.83 (in the renderer string before; older: `[retro3dfx 0.1.N]`) | `3Dfx … [retro3dfx 0.x]` |
| Display driver | fxD3D / vcr-disp (unfinished); borrows H5 or AmigaMerlin | its own H5 display driver + D3D HAL + miniport |
| Tests | `../tests/` | `retro-3dfx/tests/` (`predeploy.sh`, `d3dlab` goldens) |

**AmigaMerlin** (3.1-R11 on `.124`) is a third, retail driver — the stable
yardstick both lanes are measured against. Its own OpenGL ICD reports
`Mesa Glide v0.63` (Mesa 6.3); ours reports `v0.62`.

---

## 19. Provenance and licenses

| Our repository | Upstream | Fork point | License |
|---|---|---|---|
| [voidsstr/retro3dfx-gl](https://github.com/voidsstr/retro3dfx-gl) | [sezero/MesaFX-6.2](https://github.com/sezero/MesaFX-6.2) | `fd191eb` (2023-02-02) — one commit behind upstream's head at fork time: `f991518` (2026-07-15, mingw build fixes) was already upstream and is not merged | MIT / Mesa |
| [voidsstr/retro3dfx-glide](https://github.com/voidsstr/retro3dfx-glide) | [sezero/glide](https://github.com/sezero/glide) | `ee38094` | 3dfx Glide Source Code General Public License (3dfx's 1999–2000 open release: h3 from November 1999, cvg from December 1999, h5/Napalm from June 2000) |
| `vcr-disp/`, `../scripts/3dfx/` | — | — | our original code, modelled on Device3Dfx, RISCyVoodoo and vmdisp9x |
| `vcr-disp-h5/dist/` | 3dfx H5 driver source (vintage lane) | — | **not clean-room** — a borrowed stopgap |

Both upstream licenses allow redistribution; the forks keep the upstream
license files. Details: [`FORKS.md`](FORKS.md).

---

## 20. Document index

| Document | Covers | Current? |
|---|---|---|
| [`CHANGELOG.md`](CHANGELOG.md) | ICD 0.1.1 → 0.1.61, with measurements | yes (0.1.34/0.1.35 entries describe lost code) |
| [`OPTIMIZATIONS-VOODOO2.md`](OPTIMIZATIONS-VOODOO2.md) | Voodoo 2 lane on `.171` | **yes — most current** |
| [`OPTIMIZATIONS.md`](OPTIMIZATIONS.md) | Voodoo 3 lane on `.124` | historical (card gone) |
| [`OPTIMIZATION-RESEARCH.md`](OPTIMIZATION-RESEARCH.md) | Research behind the optimizations | historical |
| [`REVIEW-FINDINGS.md`](REVIEW-FINDINGS.md) | ICD code review | partly done (§16) |
| [`DEBUGGING-NOTES.md`](DEBUGGING-NOTES.md) | ICD + Glide bring-up trail | historical, still the best narrative |
| [`RUNNING-GAMES.md`](RUNNING-GAMES.md) | First per-game recipes | historical (2026-07-16) |
| [`TOOLCHAIN-BOOTSTRAP.md`](TOOLCHAIN-BOOTSTRAP.md) | Rootless mingw toolchain | yes, as a fallback — the dev host now uses the system `gcc-mingw-w64-i686` package (installed 2026-08-24) |
| [`FORKS.md`](FORKS.md) | Fork provenance | yes |
| [`vcr-disp/README.md`](vcr-disp/README.md), [`vcr-disp-h5/README.md`](vcr-disp-h5/README.md) | Pointers into §7 | yes |
| [`../scripts/3dfx/README.md`](../scripts/3dfx/README.md) | fxD3D build and test | partly stale (says `.124` = Voodoo 3) |
| [`../docs/3dfx-d3d-hal-design.md`](../docs/3dfx-d3d-hal-design.md), [`../docs/3dfx-gbkernel-design.md`](../docs/3dfx-gbkernel-design.md) | fxD3D design | design current; hardware targets stale |
| [`../docs/3dfx-glide-hardware-init.md`](../docs/3dfx-glide-hardware-init.md) | Why our Glide could not init on the 2001 retail driver (July) | historical |
| [`../docs/game-render-modes.md`](../docs/game-render-modes.md) | Game × renderer matrix on the Voodoo 3 | historical |
| `~/development/retro-3dfx/FINDINGS.md` | The running findings log for both lanes | yes |
| `~/development/retro-3dfx/DRIVER-STACK-ASSESSMENT.md` | Our stack vs AmigaMerlin vs vintage (2026-08-14) | historical — box assignments, its "never run / never benchmarked" items and its "78–94% of retail" Glide figure are superseded (§15.6, FINDINGS 2026-09-04) |
| `../.claude/skills/voodoo3-driver-dev/SKILL.md` | Build/deploy procedure for this stack | stale (T6) |
| `../.claude/skills/driver-bench/`, `driver-install/` | Benchmark and per-game deploy | work, with bugs T1/T2 |
| `../benchmarks/SUMMARY.md` | Voodoo 3 results to 0.1.22 | historical |
| `../docs/machines/192.168.1.171-NSC-5B996B81319.md`, `../scripts/voodoo2/README.md` | The Voodoo 2 box and its board rules | yes |
