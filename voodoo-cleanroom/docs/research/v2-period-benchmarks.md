# Voodoo 2 lane: period benchmarks and the fair targets for `.243`

These are the published Voodoo 2 frame rates our Voodoo 2 stack must beat on `.243`, a Compaq Deskpro 2000 with a 166 MHz Pentium without MMX (P54C), one 12 MB Voodoo 2 and Windows 98 SE. The fair targets all come from one source, Phil's Computer Lab's Pentium 166 runs at 640x480: Quake II `demo1` 26.7 fps, GLQuake `demo1` 60.5, Unreal 17.06 and Incoming 23.02. Every other published row is on a faster CPU, so it is a ceiling, not a target, and for those titles the honest test is our Glide against 3dfx's own 3.02.02 kit on the same box. With sound off, Quake II on `.243` already beats its target with both Glides (ours 30.2, 3dfx's kit 30.4); the other three have not been run the published way yet.

**Status, 2026-12-23.** This is research only: nothing here was measured for this document. `.243` went down in a safe-reboot at 07:07 on 2026-12-23 and needs someone at the machine (`docs/remaining-work.md`, "Waiting on you", item 0). The bench list at the end waits on that.

## Summary

| title on `.243` | fair published target | where `.243` stands |
|---|---|---|
| Quake II (`Quake2Win9x`) | [S2] Phil's Computer Lab, Pentium 166, `demo1`, 640x480, no sound: **26.7 fps**. Second check: [S3] soldcentralfl.com, P-166, sound off: 25.8 | Beaten on the cached box by both Glides with sound off: 3dfx's kit 30.4, ours 30.2 (MiniGL 1.48). So this target no longer tells the two Glides apart. |
| GLQuake (`Quake1`) | [S2] Pentium 166, `+timedemo demo1 -nosound -nocdaudio`, 640x480: **60.5 fps** | Not run without sound. With its own sound on: 51.5 (MiniGL 1.48, 3dfx's Glide). |
| Unreal Gold (`UnrealGold`) | [S2] Pentium 166, Unreal 2.26 `timedemo 1`, cycle #2, defaults, Glide, 640x480: **17.06 fps** (sound not stated) | Not run. The runner `voodoo2/ue1run.py` and its plan `voodoo2/plans/ue1p1224.json` are ready (2026-12-24); so far they have run only against a fake box. |
| Incoming (`Incoming`) | [S2] Pentium 166, game index with `-nosound`, 640x480: **23.02 fps** | Not run. It is Direct3D on `.243`, so it rates the box, not our Glide. Its launcher needs DAEMON Tools, which `.243` does not have. |
| SiN, Half-Life, Turok 2, Shogo, Unreal Tournament 436 | None. Every row is on a faster CPU, or uses a different demo. | Compare ours with 3dfx's kit on the box (the ab1220 method). |
| 23 more Glide titles on `.243` | None. No published Voodoo 2 number was found. | The same. |

## How to read the tables

- There is one table per title. During the research a checking pass read every row back against its source and confirmed or corrected it. The corrections are applied. No row was dropped (Appendix A).
- Rows are sorted by CPU clock as run. An overclocked CPU sits at the clock it ran at. At the same clock the order is Pentium, Pentium MMX, AMD and Cyrix, then Pentium Pro/II/III and Celeron; then test, then resolution. A Cyrix 6x86MX PR200 runs at 150 or 166 MHz; it is sorted at 150 [I]. GameStar's SLI table names no CPU; it is sorted at 333 MHz, the CPU it most likely ran on [I].
- Where a source ran one setup at several Voodoo 2 clocks, one row holds the values in clock order.
- Paths that start with `voodoo2/` or `docs/remaining-work.md` are under `voodoo-cleanroom/`. `scripts/` and `docs/machines/` are at the repo root.
- `res`: 512 = 512x384, 640 = 640x480, 800 = 800x600, 1024 = 1024x768. A Voodoo 2 renders 16-bit colour only, so every row is 16-bit.
- `SLI` means two Voodoo 2 boards. `.243` has one.
- German decimal commas are converted to points. Numbers keep the precision the source printed.
- "not stated" means the source does not say. **[I]** marks an inference of ours.
- The source column names the publication and its date, and links to the page. Appendix C lists every source with its setup notes.
- S2, S5, S31, S32 and S34 were measured years later on period hardware. They are kept, and their source label says "modern". S33 is an undated public sheet.
- The fair-target row is marked **(target)** in the CPU column, with its fps in bold. [S3]'s P-166 row at 640x480 is marked (second check).

Rows kept per title:

| title | rows kept | on `.243` | fair target |
|---|---|---|---|
| Quake II | 235 | yes (`Quake2Win9x`, `Quake2Complete`) | [S2] P166 26.7; [S3] P-166 25.8 |
| GLQuake | 69 | yes (`Quake1`) | [S2] P166 60.5 |
| Unreal / Unreal Gold | 59 | yes (`UnrealGold`) | [S2] P166 17.06 |
| Incoming | 50 | yes (Direct3D) | [S2] P166 23.02, a box calibration |
| SiN | 18 | yes (`SiNGold`) | none |
| Half-Life | 7 | yes (`HalfLife1`) | none |
| Turok 2 | 10 | multiplayer exe only | none |
| Shogo | 12 | yes (Direct3D) | none |
| Unreal Tournament 436 | 3 | yes | none |
| Forsaken | 55 | no (not staged) | [S2] P166 55.02, if staged |
| Turok | 49 | no (not in the library) | none |
| Heretic II | 6 | no (not in the library) | none |
| Quake III Arena | 3 | no | none |
| QuakeWorld | 2 | no (no client staged) | none |
| all titles | 578 | | |

## `.243` and what it has measured

### The box

Sources: `voodoo2/research/2026-12-19/01-243-inventory.md`, the repo's `docs/machines/192.168.1.243-N5R5L9.md`, and the hardware record the box published on 2026-12-21.

- **CPU:** Pentium P54C 166 (family 5, model 2, 165 MHz by its TSC). It has no MMX, CMOV, FCOMI, SSE or MTRRs.
- **Chipset and memory:** Intel 430HX. Its L2 cache covers only the first 64 MB of the 128 MB. Since 2026-12-21, `MaxPhysPage=4000` in `SYSTEM.INI` keeps Windows inside those 64 MB. This document calls that "the cached box". It was worth 5.8-7.1 % in Quake II with sound off (`mpp1221a/b`). Before it ("uncached"), the same sound-off Quake II run read anywhere from 24.8 to 27.8 fps, depending on where the game's memory landed.
- **Software:** Windows 98 SE, DirectX 7.0 (4.07.00.0700). A Sound Blaster 16 Plug-and-Play (ISA) on Windows' own `sb16.vxd`. A Cirrus GD5436 for 2D, desktop 800x600x16.
- **Voodoo 2:** one board, 12 MB (4 MB frame buffer, two 4 MB texture units). 3dfx's 3.02.02 reference kit is in `C:\WINDOWS\SYSTEM`: Glide 2 2.56.00.0459 (`glide2x` md5 `33688d39`), Glide 3 3.03.00.0670, and the Direct3D HAL `3DFX32V2.DLL` 4.12.01.1151. No `SST_*`, `SSTV2_*` or `FX_*` variables are set. The registry sets gamma 1.30.
- **No disc image mounter:** the box reported `disc_mount: false` on 2026-12-21 (agent 1.106.2).
- **Games** are in `E:\GAMES`. The re-sync of 2026-12-21 copied all 179 titles the gate allows (178 `run` plus Kingpin `marginal`), with 0 failed files. Descent 3 is the one Glide title not on the box (an operator override).

### Which Glide and MiniGL each title uses

- **Our Glide 2** (fork `voidsstr/retro3dfx-glide`, branch `voodoo2-g3-iter`, commit `e2706dd`, glide2x md5 `cff8df2d`) is deployed only as `E:\GAMES\Quake2Win9x\glide2x.dll`, since 2026-12-23 01:07. Every other title uses 3dfx's kit.
- **MiniGL builds:** since 2026-12-21, Kingpin's 3dfx MiniGL 1.48 (`4cfb7da7`) is the `3dfxgl.dll` of both Quake II trees and the `VOODOO\OPENGL32.DLL` of GLQuake and Hexen II. Quake II 3.20's own MiniGL is `332ee07b`. Half-Life keeps its MiniGL 1.45 (`d3d7c67f`). SiN keeps its own (`226edb25`).

### Quake II on `.243`

Quake II 3.20, `timedemo` of `demo1` (688 frames), 640x480x16, unless a cell says otherwise. Two numbers are two runs. Sources: `voodoo2/README.md`, `docs/remaining-work.md`, and the fleet's compatibility records for 2026-09-25.

| when, batch | box | sound | MiniGL | 3dfx's kit | ours (glide2x) |
|---|---|---|---|---|---|
| 2026-09-25, compatibility record | uncached | not recorded | `332ee07b` [I] | 24.9; 800x600 25.5 [I: 3dfx's kit] | - |
| 2026-12-05, `results/q2.csv` | uncached | labelled 11 kHz 8-bit | `332ee07b` [I] | 24.0; demo2 23.4; 800x600 24.1 | `38d0bfc`: 25.2; demo2 23.6; 800x600 24.2 |
| 2026-12-05, `results/q2.csv` | uncached | labelled 22 kHz 16-bit; the README concludes it was 11 kHz with 16-bit samples | `332ee07b` [I] | - | `83ca6d9`: 24.4; demo2 23.3 |
| 2026-12-21, `ab1220` | uncached | DirectSound 22 kHz 16-bit | `332ee07b` [I] | 21.6 / 21.3; demo2 20.7 | `12edd324`: 21.7 / 22.0; demo2 20.7 |
| 2026-12-21, `ab1220`, 3dfx's OpenGL ICD `3dfxvgl` over Glide 3 | uncached | DirectSound 22 kHz 16-bit | - | 14.9 / 14.9 | Glide 3 `39d495a5`: 14.8 / 14.8 |
| 2026-12-21, `snd1221` | uncached | off | `332ee07b` [I] | 24.8 / 24.9 | `12edd324`: 25.0 / 25.1 |
| 2026-12-21, `mpp1221a/b`, as found | uncached | off | `332ee07b` [I] | 27.8 / 27.4 | `12edd324`: 27.7 / 27.3 |
| 2026-12-21, `mpp1221a/b` | cached | off | `332ee07b` [I] | 29.3 / 29.1 | `12edd324`: 29.4 / 29.5 |
| 2026-12-21, `mpp1221a/b`, as found | uncached | DirectSound 22 kHz 16-bit | `332ee07b` [I] | 23.7 / 22.8 | `12edd324`: 23.5 / 23.3 |
| 2026-12-21, `mpp1221a/b` | cached | DirectSound 22 kHz 16-bit | `332ee07b` [I] | 25.1 / 25.3 | `12edd324`: 25.0 / 25.2 |
| 2026-12-21, `mgl1221` | cached | off | `332ee07b` | 29.3 / 29.1 | 29.2 / 29.0 |
| 2026-12-21, `mgl1221` | cached | off | SiN's | 29.5 / 29.5 | 28.5 / 28.9 |
| 2026-12-21, `mgl1221` | cached | off | 1.45 | 29.4 / 29.7 | 29.3 / 29.1 |
| 2026-12-21, `mgl1221` | cached | off | 1.48 | 30.6 / 30.6 | 30.5 / 30.2 |
| 2026-12-21, `q2q1221` | cached | DirectSound 22 kHz 16-bit | `332ee07b` | - | `12edd324`: 25.1 / 24.4; 800x600 25.0 / 25.0; `gl_dynamic 0` 27.2 / 27.8 |
| 2026-12-21, `ship148_1221` | cached | the launcher's (DirectSound 22 kHz 16-bit) | `332ee07b` / 1.48 | - | `79b8644c`: mean 25.3 / mean 25.6 |
| 2026-12-22, `iter1222` | cached | DirectSound 22 kHz 16-bit | 1.48 | 26.350 | `cff8df2d`: 26.025 |
| 2026-12-22, `iter1222` | cached | off | 1.48 | **30.400** | `cff8df2d`: **30.200** |

- 800x600 costs Quake II nothing on `.243` (`q2q1221`): the frame is CPU-bound.
- Sound costs Quake II 13-15 % here: 24.85 off against 21.55 with DirectSound 22 kHz 16-bit on the uncached box (`snd1221` to `snd1221c`), and 29.3 against 25.05 on the cached box (`snd1221e`).

### Other titles on `.243`

| title and test | when, batch | box | sound | results |
|---|---|---|---|---|
| GLQuake 0.97 as `Q1V640.BAT` runs it, `demo1` / `demo2`, 640x480x16, 3dfx's Glide | 2026-12-21 night, `glq148_1221` | cached | its own sound on | MiniGL `332ee07b`: 50.1 / 51.3; MiniGL 1.48: 51.5 / 52.2 |
| GLQuake, demo not recorded, 3dfx's Glide [I], MiniGL `332ee07b` [I] | 2026-09-25, compatibility record | uncached | not recorded | 46.5; 800x600 44.6 |
| Hexen II, `VOODOO\GLH2.EXE` with the launcher's switches, `demo1` / `demo2`, 640x480x16, 3dfx's Glide | 2026-12-21 night, `glh148_1221` | cached [I] | not recorded | MiniGL `332ee07b`: 24.7 / 20.1; MiniGL 1.48: 28.9 / 23.1 |
| SiN 1.11, SiN's MiniGL, `demo1` / `demo2`, 640x480x16 | 12-05 era, `results/sin.csv` | uncached | labelled 22 kHz 16-bit | kit: 11.6 / 11.6 (half-size 8-bit textures) and 12.0 / 11.5 (full-size 16-bit); ours `83ca6d9`: `demo1` 11.9 (half-size), 12.0 (full-size) |
| Half-Life 1.1.0.8, our own demo `v2hl1.dem` (1,102 frames), MiniGL 1.45, 640x480x16 | 2026-12-22, `hl1222` | cached [I] | renderer only (`-nosound`, `FX_GLIDE_SWAPINTERVAL=0`) / as played | kit 25.44 / 19.86; ours `79b8644c` 25.19 / 20.22; MiniGL 1.48 over the kit 25.35 / 20.27; 800x600 (kit [I]) 25.51 / 19.56; software renderer 10.02 / 8.48 |

## Quake II

**On `.243`:** `Quake2Win9x` (Quake II 3.20 from `Play Quake II - Voodoo.bat`, which starts it with 22 kHz sound; the only title on our Glide) and `Quake2Complete` (the base game, The Reckoning and Ground Zero, on 3dfx's Glide). Quake2Win9x is verified fullscreen on the box.

**The fair target: [S2] Phil's Computer Lab, Pentium 166 without MMX, `demo1`, 640x480: 26.7 fps.** It is the closest published run:

- It is the same CPU. The PDF lists "P 166" and "P MMX 166" as separate rows.
- It uses the same Glide build as `.243`'s kit. Phil's "V2-1000" driver set reports WinGlide 2.56.00.0459 and Glide3 3.03.00.0670, the same build numbers `.243`'s Glide 2 and Glide 3 carry. [I] So most likely the same Glide code, under a different package name.
- It ran Windows 98 SE with DirectX 7, as `.243` does.
- V-sync was off. The PDF does not state the sound setting, but its Quake II console shows "dsound init failed", so the run most likely had no sound [I].

**The second check: [S3] soldcentralfl.com, P-166, 25.8 fps.** Quake II 3.14 or later, `demo1.dm2`, sound handler off, Vsync off, viewsize 100; Windows 95, 64 MB, a FIC PT-2003 board and a Creative 12 MB board. [I] The page writes "P-233 MMX" where a CPU has MMX, so its "P-166" has none.

**What `.243` must match** to compare with Phil's row:

| | Phil's P166 run | `.243` | matched |
|---|---|---|---|
| CPU | Pentium 166, no MMX | Pentium P54C 166 | yes |
| Glide | V2-1000: Glide 2.56.00.0459 | kit arm: 2.56.00.0459. Ours: `cff8df2d` | the kit arm |
| MiniGL | not stated | 1.48 (`4cfb7da7`) staged; Quake II's own `332ee07b` on hand | unknown: run both |
| game version | 3.06 | 3.20 | **no** |
| demo | `timedemo 1` + `map demo1.dm2` | `timedemo 1` + `demomap demo1.dm2` (`v2run.py`). The demo is `baseq2\pak0.pak` `demos/demo1.dm2`: 132,293 bytes, network protocol 26. The tree's `pak1` and `pak2` hold no demos. So the period runs most likely played this same file [I] | likely |
| resolution | 640x480, 16-bit | 640x480x16 (`gl_mode 3`) | yes |
| sound | none [I] | `s_initsound 0` | when set |
| vsync | off | `gl_swapinterval 0`, which `v2run.py` writes into its `bench.cfg` | yes |
| 8-bit textures | "no" | left to the box's `config.cfg`. [I] The menu's "8-bit textures" is `gl_ext_palettedtexture` | set it to 0 |
| Voodoo 2 clock | 90 MHz (vsync turned off with Voodoo 2 Tweaker) | the kit's default; no `SSTV2_GRXCLK` is set [I: 90 MHz] | likely |
| board and memory | DFI K6XV3+/66 (VIA MVP3), conservative memory timings | Intel 430HX, Windows held to the cached 64 MB | **no** |

**Where `.243` stands:**

- Cached box, sound off, MiniGL 1.48 (`iter1222`): 3dfx's kit 30.4, ours 30.2. That is 13.9 % and 13.1 % above Phil's 26.7, and 17.8 % and 17.1 % above soldcentral's 25.8.
- Cached box, sound off, Quake II's own MiniGL (`mgl1221`): 29.0-29.5 with either Glide.
- Before `MaxPhysPage`, sound off: 24.8-25.1 in `snd1221`, below 26.7; 27.3-27.8 in the "as found" runs of `mpp1221`, above it.

**What it means:** both Glides clear the target, so it no longer tells our Glide from 3dfx's. The board, the game version and maybe the MiniGL differ from Phil's run, so the 13-14 % margin is a fact about the box and the game version, not about the Glide [I]. The Glide comparison stays ours against 3dfx's kit on the same box: 30.2 against 30.4 with sound off (-0.7 %), and 26.025 against 26.350 with the launcher's sound (-1.2 %), both from `iter1222`.

**Not run yet:** the 512x384 and 800x600 cells with sound off. Their targets are Phil's 26.5 and 26.7, and soldcentral's 26.2 and 25.5. See the bench list.

**Quake2Complete** (the mission packs) has no published number of its own.

| CPU | MHz | test | res | fps | board, RAM, OS | Voodoo 2, driver | sound | source |
|---|---|---|---|---|---|---|---|---|
| Pentium 100 | 100 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 19.2 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| P-120 | 120 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 512 | 20.3 | FIC PT-2003; 64 MB; Win95 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| P-120 | 120 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 640 | 20.5 | FIC PT-2003; 64 MB; Win95 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| P-120 | 120 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 800 | 20.6 | FIC PT-2003; 64 MB; Win95 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium 133 | 133 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 23.7 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| P-133 | 133 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 512 | 22.7 | FIC PT-2003; 64 MB; Win95 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| P-133 | 133 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 512 | 25.9 | FIC PA-2007; 64 MB; Win95 | Creative 8 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| P-133 | 133 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 640 | 22.9 | FIC PT-2003; 64 MB; Win95 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| P-133 | 133 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 800 | 23.0 | FIC PT-2003; 64 MB; Win95 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium II 266 at 133 (66x2) | 133 | Q2 demo1, vsync off | 640 | 30.3 / 30.3 / 30.4 / 30.5 / 30.9 | ABit BX6; 64 MB PC100; OS not stated | Creative V2 8 MB at 90 / 95 / 100 / 105 / 109 MHz; driver not stated | not stated (Monster Sound MX200 fitted) | [S18: Tweak3D, 1999-04-20][S18] |
| Cyrix 6x86MX PR200 | 150 or 166 [I] | Q2 demo1, vsync off | 640 | 19.8 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7b] |
| Cyrix 6x86MX PR200 | 150 or 166 [I] | Q2 demo1, vsync off | 800 | 19.8 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7b] |
| Pentium 166 | 166 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 512 | 26.5 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 **(target)** | 166 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | **26.7** | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 26.8 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | two STB 12 MB, SLI, 90 MHz; V2-1000 | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 800 | 26.7 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 1024 (printed "1024 x 786") | 26.8 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | two STB 12 MB, SLI, 90 MHz; V2-1000 | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| P-166 | 166 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 512 | 26.2 | FIC PT-2003; 64 MB; Win95 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| P-166 (second check) | 166 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 640 | 25.8 | FIC PT-2003; 64 MB; Win95 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| P-166 | 166 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 800 | 25.5 | FIC PT-2003; 64 MB; Win95 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium MMX 166 | 166 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 32.7 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 200 | 200 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 512 | 29.6 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 200 | 200 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 29.5 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 200 | 200 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 800 | 29.5 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| P-200 | 200 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 512 | 29.1 | FIC PT-2003; 64 MB; Win95 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| P-200 | 200 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 512 | 35.7 | FIC PA-2007; 64 MB; Win95 | Creative 8 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| P-200 | 200 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 640 | 28.9 | FIC PT-2003; 64 MB; Win95 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| P-200 | 200 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 800 | 28.8 | FIC PT-2003; 64 MB; Win95 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium MMX 200 | 200 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 37 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium MMX 200 | 200 | Q2 3.13, `timedemo 1` + `demomap demo1.dm2` | 640 | 36 | not stated | single, 12 MB; MiniGL 3dfxgl 1.1 or later | not stated (the FAQ advises turning it off) | [S1: 3dfx FAQ, Usenet, 1998-02-27][S1] |
| Pentium MMX 200 | 200 | Q2 Demo 1 (OpenGL); 5 runs, high and low dropped; 75 Hz, vsync off, trilinear forced | 640 | 37.4 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Creative 12 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Q2 Demo 1 (OpenGL); 5 runs, high and low dropped; 75 Hz, vsync off, trilinear forced | 640 | 36.1 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Creative 8 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Q2 Demo 1 (OpenGL); 5 runs, high and low dropped; 75 Hz, vsync off, trilinear forced | 640 | 35.6 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Diamond Monster 3D 2 X100 8 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Q2 Demo 1 (OpenGL); 5 runs, high and low dropped; 75 Hz, vsync off, trilinear forced | 640 | 37.0 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Miro Hiscore2 3D 12 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Q2 Demo 1 (OpenGL); 5 runs, high and low dropped; 75 Hz, vsync off, trilinear forced | 640 | 35.8 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Typhoon 3D Max 2 (memory not stated), 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Q2 Demo 1 (OpenGL); 5 runs, high and low dropped; 75 Hz, vsync off, trilinear forced | 800 | 36.8 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Creative 12 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Q2 Demo 1 (OpenGL); 5 runs, high and low dropped; 75 Hz, vsync off, trilinear forced | 800 | 35.9 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Creative 8 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Q2 Demo 1 (OpenGL); 5 runs, high and low dropped; 75 Hz, vsync off, trilinear forced | 800 | 34.8 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Diamond Monster 3D 2 X100 8 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Q2 Demo 1 (OpenGL); 5 runs, high and low dropped; 75 Hz, vsync off, trilinear forced | 800 | 36.1 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Miro Hiscore2 3D 12 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Q2 Demo 1 (OpenGL); 5 runs, high and low dropped; 75 Hz, vsync off, trilinear forced | 800 | 35.5 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Typhoon 3D Max 2 (memory not stated), 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Q2 crusher, vsync off | 640 | 12.5 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| Pentium MMX 200 | 200 | Q2 crusher, vsync off | 800 | 12.4 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| Pentium MMX 200 | 200 | Q2 demo1, vsync off | 640 | 39.8 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7b] |
| Pentium MMX 200 | 200 | Q2 demo1, vsync off | 640 | 22.8 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| Pentium MMX 200 | 200 | Q2 demo1, vsync off | 800 | 39 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7b] |
| Pentium MMX 200 | 200 | Q2 demo1, vsync off | 800 | 22.4 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| Pentium MMX 200 | 200 | Q2 massive1 | 640 | 26.6 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6c] |
| Pentium MMX 200 | 200 | Q2 massive1 | 640 [I] | 26.6 | not stated | two Diamond Monster 3D II, SLI; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6c] |
| Pentium MMX 200 | 200 | Q2 massive1 | 800 | 26.5 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6c] |
| Pentium MMX 200 | 200 | Q2 massive1.dm2, vsync off | 640 | 29.6 | 64 MB; board and OS not stated | Creative 3D Blaster V2 12 MB; WinGlide 2.5 | not stated | [S8: Tom's Hardware, 1998-02-27][S8d] |
| Pentium MMX 200 | 200 | Q2 massive1.dm2, vsync off | 800 | 29.4 | 64 MB; board and OS not stated | Creative 3D Blaster V2 12 MB; WinGlide 2.5 | not stated | [S8: Tom's Hardware, 1998-02-27][S8d] |
| Pentium MMX 200 | 200 | `demo1.dm2`; a user report the FAQ quotes | 640 | 38.5 | Micron Millennia; 80 MB EDO; OS not stated | two Creative 12 MB, SLI; driver not stated | not stated | [S1: 3dfx FAQ, Usenet, 1998-02-27][S1] |
| Pentium MMX 200 | 200 | `demo1.dm2`; a user report the FAQ quotes | 800 | 39.0 | Micron Millennia; 80 MB EDO; OS not stated | two Creative 12 MB, SLI; driver not stated | not stated | [S1: 3dfx FAQ, Usenet, 1998-02-27][S1] |
| Pentium MMX 200 | 200 | `demo1.dm2`; a user report the FAQ quotes | 1024 | 38.2 | Micron Millennia; 80 MB EDO; OS not stated | two Creative 12 MB, SLI; driver not stated | not stated | [S1: 3dfx FAQ, Usenet, 1998-02-27][S1] |
| Pentium MMX 200 | 200 | `demo1`, "totally tweaked" (the tweaks are not described) | 800 | 47.5 | board and OS not stated; 64 MB SDRAM | Diamond Monster 3D II 8 MB; driver not stated | not stated | [S19: Usenet, 1998-04-25][S19] |
| Pentium MMX 200 | 200 | `demo1`, untweaked | 800 | 39.3 | board and OS not stated; 64 MB SDRAM | Diamond Monster 3D II 8 MB; driver not stated | not stated | [S19: Usenet, 1998-04-25][S19] |
| Pentium MMX 200 | 200 | `demo2.dm2`; a user report the FAQ quotes | 640 | 36.0 | Micron Millennia; 80 MB EDO; OS not stated | two Creative 12 MB, SLI; driver not stated | not stated | [S1: 3dfx FAQ, Usenet, 1998-02-27][S1] |
| Pentium MMX 200 | 200 | `demo2.dm2`; a user report the FAQ quotes | 800 | 36.2 | Micron Millennia; 80 MB EDO; OS not stated | two Creative 12 MB, SLI; driver not stated | not stated | [S1: 3dfx FAQ, Usenet, 1998-02-27][S1] |
| Pentium MMX 200 | 200 | `demo2.dm2`; a user report the FAQ quotes | 1024 | 36.1 | Micron Millennia; 80 MB EDO; OS not stated | two Creative 12 MB, SLI; driver not stated | not stated | [S1: 3dfx FAQ, Usenet, 1998-02-27][S1] |
| K6 200 | 200 | Q2 crusher, vsync off | 640 | 11 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| K6 200 | 200 | Q2 crusher, vsync off | 800 | 10.8 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| K6 200 | 200 | Q2 demo1, vsync off | 640 | 21.5 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| K6 200 | 200 | Q2 demo1, vsync off | 800 | 20.7 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| Pentium Pro 200 | 200 | Q2 3.14, updated MiniGL, best of 3, vsync off, `demo1.dm2`, HVQ cfg V.92 | 640 | 45.0 | board not stated; 128 MB; Win95 OSR2 | Creative 3D Blaster V2 12 MB, 95 MHz; 3dfx "Gold" | on, low quality | [S17: Voodoo Extreme, 1998-04-28][S17] |
| Pentium Pro 200 | 200 | Q2 3.14, updated MiniGL, best of 3, vsync off, `demo1.dm2`, HVQ cfg V.92 | 640 | 34.8 | board not stated; 128 MB; Win95 OSR2 | Diamond Monster 3D II 8 MB, 95 MHz; 4.10.01.0200 | on, low quality | [S17: Voodoo Extreme, 1998-04-28][S17] |
| Pentium Pro 200 | 200 | Q2 3.14, updated MiniGL, best of 3, vsync off, `demo1.dm2`, default cfg | 640 | 46.4 | board not stated; 128 MB; Win95 OSR2 | Creative 3D Blaster V2 12 MB, 95 MHz; 3dfx "Gold" | on, low quality | [S17: Voodoo Extreme, 1998-04-28][S17] |
| Pentium Pro 200 | 200 | Q2 3.14, updated MiniGL, best of 3, vsync off, `demo1.dm2`, default cfg | 640 | 46.2 | board not stated; 128 MB; Win95 OSR2 | Diamond Monster 3D II 8 MB, 95 MHz; 4.10.01.0200 | on, low quality | [S17: Voodoo Extreme, 1998-04-28][S17] |
| Pentium Pro 200 | 200 | Q2 3.14, updated MiniGL, best of 3, vsync off, `massive1.dm2`, default cfg | 640 | 32.8 | board not stated; 128 MB; Win95 OSR2 | Creative 3D Blaster V2 12 MB, 95 MHz; 3dfx "Gold" | on, low quality | [S17: Voodoo Extreme, 1998-04-28][S17] |
| Pentium II 266 at 200 (66x3) | 200 | Q2 demo1, vsync off | 640 | 49.7 / 49.7 / 49.7 / 50.0 / 50.5 | ABit BX6; 64 MB PC100; OS not stated | Creative V2 8 MB at 90 / 95 / 100 / 105 / 109 MHz; driver not stated | not stated (Monster Sound MX200 fitted) | [S18: Tweak3D, 1999-04-20][S18] |
| Pentium MMX 200 at 225 (75 MHz bus) | 225 | `demo1`; Q2 "2.17" as posted; PCI bus +4.5 MHz | 640 | 41 | Asus TX-97MB; 64 MB SDRAM; OS not stated | Creative 12 MB, stock; 3dfx reference "from july" | on, high (SB16 PnP) | [S20: Usenet, 1998-10-19][S20] |
| Pentium MMX 200 at 225 (75 MHz bus) | 225 | `demo1`; Q2 "2.17" as posted; PCI bus +4.5 MHz | 800 | 40 | Asus TX-97MB; 64 MB SDRAM; OS not stated | Creative 12 MB, stock; 3dfx reference "from july" | on, high (SB16 PnP) | [S20: Usenet, 1998-10-19][S20] |
| Pentium MMX 233 | 233 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 40.1 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| P-233 MMX | 233 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 512 | 47.0 | FIC PA-2007; 128 MB SDRAM; Win98 | Creative 8 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| P-233 MMX | 233 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 640 | 47.1 | FIC PA-2007; 128 MB SDRAM; Win98 | Creative 8 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| P-233 MMX | 233 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 800 | 46.8 | FIC PA-2007; 128 MB SDRAM; Win98 | Creative 8 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium MMX 233 | 233 | `demo1.dm2` | 640 | 31.3 | Epox P55 VP3; RAM and OS not stated | 8 MB; driver not stated | on (SB Live) | [S5: Vogons, 2019-08-12, modern][S5] |
| Pentium MMX 233 | 233 | `demo1.dm2`, 8-bit textures off | 640 | 40.2 | Epox P55 VP3; RAM and OS not stated | 8 MB; driver not stated | off | [S5: Vogons, 2019-08-12, modern][S5] |
| Pentium MMX 233 | 233 | `demo1.dm2`, 8-bit textures off; second-hand, from a video; confidence unclear | 640 | 40.6 | Epox P55 VP3; RAM and OS not stated | 8 MB; driver not stated | on (SB PCI128) | [S5: Vogons, 2019-08-12, modern][S5] |
| Pentium MMX 233 | 233 | `demo1` | 640 | about 34 | board and OS not stated; 120 MB EDO | Canopus Pure3D II; driver not stated | on | [S20: Usenet, 1998-10-19][S20] |
| Pentium MMX 233 | 233 | `demo1` | 800 | about 33.2 | board and OS not stated; 120 MB EDO | Canopus Pure3D II; driver not stated | on | [S20: Usenet, 1998-10-19][S20] |
| K6 233 | 233 | Q2 demo1, vsync off | 640 | 29.7 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7b] |
| K6 233 | 233 | Q2 demo1, vsync off | 800 | 29.6 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7b] |
| Pentium II 233 (Klamath) | 233 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 56.40 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 233 (the 400, clocked down) | 233 | Q2 crusher, vsync off, 16-bit textures off | 640 | 24.6 | board not stated; 256 MB; Win98 | STB Black Magic 12 MB; 4.10.01.0180-2.17 | not stated (PCI sound card fitted) | [S15: Blue's News, undated, likely 1999-02][S15] |
| Pentium II 233 (the 400, clocked down) | 233 | Q2 crusher, vsync off, 16-bit textures off | 800 | 24.4 | board not stated; 256 MB; Win98 | STB Black Magic 12 MB; 4.10.01.0180-2.17 | not stated (PCI sound card fitted) | [S15: Blue's News, undated, likely 1999-02][S15] |
| Pentium II 233 (the 400, clocked down) | 233 | Q2 demo1, vsync off, 16-bit textures off | 640 | 54.2 | board not stated; 256 MB; Win98 | STB Black Magic 12 MB; 4.10.01.0180-2.17 | not stated (PCI sound card fitted) | [S15: Blue's News, undated, likely 1999-02][S15] |
| Pentium II 233 (the 400, clocked down) | 233 | Q2 demo1, vsync off, 16-bit textures off | 800 | 50.5 | board not stated; 256 MB; Win98 | STB Black Magic 12 MB; 4.10.01.0180-2.17 | not stated (PCI sound card fitted) | [S15: Blue's News, undated, likely 1999-02][S15] |
| Pentium II 233 | 233 | Q2 massive1 | 640 | 41.7 | Supermicro P6DBS (440BX); 64 MB PC100; Win95 OSR 2.1 [I] | Creative 3D Blaster V2 PCI; driver not stated | not stated | [S10: Tom's Hardware, 1998-04-27][S10] |
| Pentium II 233 | 233 | Q2 massive1 | 640 | 41.7 | Supermicro P6DBS (440BX); 64 MB PC100; Win95 OSR 2.1 [I] | two Creative 3D Blaster V2, SLI; driver not stated | not stated | [S10: Tom's Hardware, 1998-04-27][S10] |
| Pentium II 233 (66) | 233 | Q2 massive1 | 640 | 41.6 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9a] |
| Pentium II 233 (the 400, clocked down) | 233 | Q2 massive1, vsync off, 16-bit textures off | 640 | 39.2 | board not stated; 256 MB; Win98 | STB Black Magic 12 MB; 4.10.01.0180-2.17 | not stated (PCI sound card fitted) | [S15: Blue's News, undated, likely 1999-02][S15] |
| Pentium II 233 (the 400, clocked down) | 233 | Q2 massive1, vsync off, 16-bit textures off | 800 | 37.8 | board not stated; 256 MB; Win98 | STB Black Magic 12 MB; 4.10.01.0180-2.17 | not stated (PCI sound card fitted) | [S15: Blue's News, undated, likely 1999-02][S15] |
| Pentium II 233 | 233 | Q2, demo not named | 640 | 49.1 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| Pentium II 233 | 233 | `demo1` | 640 | 49.5 | board and OS not stated; 64 MB SDRAM | Creative 12 MB; driver not stated | not stated (AWE64 fitted) | [S19: Usenet, 1998-04-25][S19] |
| Pentium II 233 | 233 | `demo1` | 800 | 41.5 | board and OS not stated; 64 MB SDRAM | Creative 12 MB; driver not stated | not stated (AWE64 fitted) | [S19: Usenet, 1998-04-25][S19] |
| Pentium II 233 at 262 | 262 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 512 | 55.1 | Asus P2L97; 64 MB; Win98 | Quantum3D Obsidian2 PCI 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium II 233 at 262 | 262 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 640 | 50.6 | Asus P2L97; 64 MB; Win98 | Quantum3D Obsidian2 PCI 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium II 233 at 262 | 262 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 800 | 49.0 | Asus P2L97; 64 MB; Win98 | Quantum3D Obsidian2 PCI 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium MMX 200 at 263 | 263 | `demo1` | 800 | 50 | board not stated; 64 MB; Win95, DX6 | 12 MB; driver not stated | on (the poster says it costs 4-5 fps) | [S21: Usenet, 1998-09-30][S21] |
| K6-2 266 | 266 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off; "3DNow! Quake2 miniport" | 512 | 57.4 | board not stated; 128 MB; Win98 | Diamond Monster 3D II 8 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| K6-2 266 | 266 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off; "3DNow! Quake2 miniport" | 640 | 65.3 | board not stated; 128 MB; Win98 | Diamond Monster 3D II 8 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| K6-2 266 | 266 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off; "3DNow! Quake2 miniport" | 800 | 57.5 | board not stated; 128 MB; Win98 | Diamond Monster 3D II 8 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| K6 266 | 266 | Q2, demo not named | 640 | 30.4 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| Pentium II 266 | 266 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 512 | 45.0 | board not stated; 64 MB; Win95 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Celeron 266 | 266 | Q2 demo1 | 640 | 60 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11e] |
| Celeron 266 | 266 | Q2 demo1 | 800 | 53 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11e] |
| Celeron 266 | 266 | Q2 massive1 | 640 | 45 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11f] |
| Celeron 266 (66) | 266 | Q2 massive1 | 640 | 40.6 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9a] |
| Pentium II 266 (66) | 266 | Q2 massive1 | 640 | 46.7 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9a] |
| Celeron 266 | 266 | Q2 massive1 | 800 | 42 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11f] |
| Celeron 266 | 266 | Q2, demo not named | 640 | 48.2 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| Pentium II 266 | 266 | Q2, demo not named | 640 | 55.3 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| Pentium II 233 at 266 | 266 | demo not named; confidence unclear | 640 | 60 | not stated | Monster 3D II 8 MB; driver not stated | not stated | [S19: Usenet, 1998-04-25][S19] |
| Pentium II 233 at 266 | 266 | demo not named; confidence unclear | 800 | 56 | not stated | Monster 3D II 8 MB; driver not stated | not stated | [S19: Usenet, 1998-04-25][S19] |
| K6-2 300 (AFR) | 300 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 42.3 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-2 300 | 300 | Q2 crusher, standard, vsync off | 640 | 16.3 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| K6-2 300 | 300 | Q2 crusher, standard, vsync off | 800 | 16.2 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| K6-2 300 | 300 | Q2 crusher, with 3DNow!, vsync off | 640 | 33.9 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| K6-2 300 | 300 | Q2 crusher, with 3DNow!, vsync off | 800 | 30.6 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| K6-2 300 | 300 | Q2 demo1, standard, vsync off | 640 | 30.8 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| K6-2 300 | 300 | Q2 demo1, with 3DNow!, vsync off | 640 | 73.2 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| K6 300 (100) | 300 | Q2 massive1 | 640 | 29.7 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9a] |
| K6 300 (66) | 300 | Q2 massive1 | 640 | 27.1 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9a] |
| K6-2 300 (100) | 300 | Q2 massive1; "new 3Dfx/3DNow! driver" | 640 | 55.4 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9a] |
| K6 300 | 300 | Q2, demo not named | 640 | 32.0 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| K6-2 300 | 300 | Q2, demo not named; p.178: AMD supplies a Q2 build with adapted drivers, and which build ran is not stated | 640 | 65.3 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| Celeron 300 (Covington) | 300 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 57.90 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 300 | 300 | Q2 3.13, `timedemo 1` + `demomap demo1.dm2` | 640 | 67 | not stated | single, 12 MB; MiniGL 3dfxgl 1.1 or later | not stated (the FAQ advises turning it off) | [S1: 3dfx FAQ, Usenet, 1998-02-27][S1] |
| Pentium II 300 | 300 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 512 | 67.3 | Soyo 6BA; 128 MB SDRAM; Win98 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium II 300 | 300 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 640 | 66.3 | Soyo 6BA; 128 MB SDRAM; Win98 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium II 300 | 300 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 800 | 54.8 | Soyo 6BA; 128 MB SDRAM; Win98 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium II 300 | 300 | Q2 3.14, `timedemo 1` + `map demo1.dm2`, detail high, 8-bit palette off | 640 | 64.7 | Asus P2L97; 128 MB SDRAM; Win95 4.00.950 C, DX5 | Creative 3D Blaster V2 12 MB; 4.10.01.0079 | on, high quality | [S30: PC User (AU) 07/1998][S30] |
| Pentium II 300 | 300 | Q2 3.14, `timedemo 1` + `map demo1.dm2`, detail high, 8-bit palette off | 640 | 63.9 | Asus P2L97; 128 MB SDRAM; Win95 4.00.950 C, DX5 | Monster 3D II 8 MB; 4.10.01.0200 | on, high quality | [S30: PC User (AU) 07/1998][S30] |
| Pentium II 300 | 300 | Q2 3.14, `timedemo 1` + `map demo1.dm2`, detail high, 8-bit palette off | 800 | 52.5 | Asus P2L97; 128 MB SDRAM; Win95 4.00.950 C, DX5 | Creative 3D Blaster V2 12 MB; 4.10.01.0079 | on, high quality | [S30: PC User (AU) 07/1998][S30] |
| Pentium II 300 | 300 | Q2 3.14, `timedemo 1` + `map demo1.dm2`, detail high, 8-bit palette off | 800 | 54.8 | Asus P2L97; 128 MB SDRAM; Win95 4.00.950 C, DX5 | Monster 3D II 8 MB; 4.10.01.0200 | on, high quality | [S30: PC User (AU) 07/1998][S30] |
| Pentium II 300 (66) | 300 | Q2 Demo 1, vsync off | 800 | 58.0 | Shuttle HOT-641 (BX); RAM and OS not stated | Monster 3D II 12 MB, memory 93 MHz; driver not stated | not stated | [S22: AnandTech, 1998-05-27][S22] |
| Pentium II 266 at 300 (100x3) | 300 | Q2 demo1, vsync off | 640 | 72.2 / 72.5 / 73.1 / 75.6 / 77.1 | ABit BX6; 64 MB PC100; OS not stated | Creative V2 8 MB at 90 / 95 / 100 / 105 / 109 MHz; driver not stated | not stated (Monster Sound MX200 fitted) | [S18: Tweak3D, 1999-04-20][S18] |
| Pentium II 300 | 300 | Q2 demo1, vsync off | 640 | 69 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7b] |
| Pentium II 300 | 300 | Q2 demo1, vsync off | 800 | 54.1 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7b] |
| Celeron 300 (66) | 300 | Q2 massive1 | 640 | 44.2 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9a] |
| Pentium II 300 | 300 | Q2 massive1 | 640 | 50.8 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6c] |
| Pentium II 300 (66) | 300 | Q2 massive1 | 640 | 52.7 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9a] |
| Pentium II 300 | 300 | Q2 massive1 | 800 | 46.3 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6c] |
| Pentium II 300 | 300 | Q2 massive1.dm2, vsync off | 640 | 52.6 | 64 MB; board and OS not stated | Creative 3D Blaster V2 12 MB; WinGlide 2.5 | not stated | [S8: Tom's Hardware, 1998-02-27][S8d] |
| Pentium II 300 | 300 | Q2 massive1.dm2, vsync off | 800 | 47.4 | 64 MB; board and OS not stated | Creative 3D Blaster V2 12 MB; WinGlide 2.5 | not stated | [S8: Tom's Hardware, 1998-02-27][S8d] |
| Celeron 300 | 300 | Q2, demo not named | 640 | 53.0 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| Pentium II 300 | 300 | Q2, demo not named | 640 | 60.3 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| K6-2 333 (95 MHz bus) | 333 | Q2 Demo 1, vsync off, with the 3DNow! drivers | 800 | 59.4 | MSI MS-5169 (Aladdin V); 64 MB PC100; OS not stated | Monster 3D II 12 MB, memory 93 MHz; driver not stated | not stated | [S22: AnandTech, 1998-05-27][S22] |
| K6-2 333 (95 MHz bus) | 333 | Q2 Demo 1, vsync off, without the 3DNow! drivers | 800 | 42.8 | MSI MS-5169 (Aladdin V); 64 MB PC100; OS not stated | Monster 3D II 12 MB, memory 93 MHz; driver not stated | not stated | [S22: AnandTech, 1998-05-27][S22] |
| K6-2 333 (66 MHz bus) | 333 | `q2-314-demo-x86.exe` (the Q2 3.14 demo); demo command not stated | 640 | 43.4 | Asus TX97-E (430TX); 64 MB PC66; Win98 SE | Diamond Monster 3D II 12 MB PCI; driver 4.10.01 / 3.03.00 as printed | not stated | [S33: Google Sheet, undated][S33] |
| K6-2 333 (66 MHz bus) | 333 | `q2-314-demo-x86.exe` (the Q2 3.14 demo); demo command not stated | 640 | 41.7 | Asus TX97-E (430TX); 64 MB PC66; Win98 | Diamond Monster 3D II 12 MB PCI; driver default / 3.01.01 as printed | not stated | [S33: Google Sheet, undated][S33] |
| K6-2 333 (95 MHz bus) | 333 | `q2-314-demo-x86.exe` (the Q2 3.14 demo); demo command not stated | 640 | 46.0 | Asus P5A (Aladdin V); 64 MB PC100; Win98 SE; 3DP-V3000 PCI for 2D | Diamond Monster 3D II 12 MB PCI; driver 4.10.01 / 3.03.00 as printed | not stated | [S33: Google Sheet, undated][S33] |
| K6-2 333 (95 MHz bus) | 333 | `q2-314-demo-x86.exe` (the Q2 3.14 demo); demo command not stated | 640 | 45.3 | Asus P5A (Aladdin V); 64 MB PC100; Win98 SE; AGP-V3000 for 2D | Diamond Monster 3D II 12 MB PCI; driver 4.10.01 / 3.03.00 as printed | not stated | [S33: Google Sheet, undated][S33] |
| K6-2 333 (95 MHz bus) | 333 | `q2-314-demo-x86.exe` (the Q2 3.14 demo); demo command not stated | 640 | 43.8 | Asus P5A (Aladdin V); 64 MB PC100; Win98; AGP-V3000 for 2D | Diamond Monster 3D II 12 MB PCI; driver default / 3.01.01 as printed | not stated | [S33: Google Sheet, undated][S33] |
| K6-2 333 (66 MHz bus) | 333 | `q2-314-demo-x86.exe` (the Q2 3.14 demo); demo command not stated | 800 | 42.9 | Asus TX97-E (430TX); 64 MB PC66; Win98 SE | Diamond Monster 3D II 12 MB PCI; driver 4.10.01 / 3.03.00 as printed | not stated | [S33: Google Sheet, undated][S33] |
| K6-2 333 (66 MHz bus) | 333 | `q2-314-demo-x86.exe` (the Q2 3.14 demo); demo command not stated | 800 | 38.8 | Asus TX97-E (430TX); 64 MB PC66; Win98 | Diamond Monster 3D II 12 MB PCI; driver default / 3.01.01 as printed | not stated | [S33: Google Sheet, undated][S33] |
| K6-2 333 (95 MHz bus) | 333 | `q2-314-demo-x86.exe` (the Q2 3.14 demo); demo command not stated | 800 | 45.0 | Asus P5A (Aladdin V); 64 MB PC100; Win98 SE; 3DP-V3000 PCI for 2D | Diamond Monster 3D II 12 MB PCI; driver 4.10.01 / 3.03.00 as printed | not stated | [S33: Google Sheet, undated][S33] |
| K6-2 333 (95 MHz bus) | 333 | `q2-314-demo-x86.exe` (the Q2 3.14 demo); demo command not stated | 800 | 44.4 | Asus P5A (Aladdin V); 64 MB PC100; Win98 SE; AGP-V3000 for 2D | Diamond Monster 3D II 12 MB PCI; driver 4.10.01 / 3.03.00 as printed | not stated | [S33: Google Sheet, undated][S33] |
| K6-2 333 (95 MHz bus) | 333 | `q2-314-demo-x86.exe` (the Q2 3.14 demo); demo command not stated | 800 | 40.0 | Asus P5A (Aladdin V); 64 MB PC100; Win98; AGP-V3000 for 2D | Diamond Monster 3D II 12 MB PCI; driver default / 3.01.01 as printed | not stated | [S33: Google Sheet, undated][S33] |
| Celeron 333 | 333 | Q2 3.19 or later, `timedemo 1` + `demo1.dm2`; vsync off advised | 640 | 64.8 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| Celeron 333 | 333 | Q2 3.19 or later, `timedemo 1` + `demo1.dm2`; vsync off advised | 800 | 52.5 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| Pentium II 333 | 333 | Q2 Demo 1 (OpenGL); 5 runs, high and low dropped; 75 Hz, vsync off, trilinear forced | 640 | 66.9 | Asus P2L97; 96 MB SDRAM; OS not stated | Creative 12 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium II 333 | 333 | Q2 Demo 1 (OpenGL); 5 runs, high and low dropped; 75 Hz, vsync off, trilinear forced | 800 | 47.6 | Asus P2L97; 96 MB SDRAM; OS not stated | Creative 12 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium II 333 (83) | 333 | Q2 Demo 1, vsync off | 800 | 59.8 | Shuttle HOT-641 (BX); RAM and OS not stated | Monster 3D II 12 MB, memory 93 MHz; driver not stated | not stated | [S22: AnandTech, 1998-05-27][S22] |
| not printed [I: Pentium II 333] | 333 | SLI table; demo not named; its single-card column equals the Pentium II 333 chart | 640 | 65.3 | Asus P2L97 [I]; 96 MB SDRAM [I] | Diamond Monster 3D 2, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| not printed [I: Pentium II 333] | 333 | SLI table; demo not named; its single-card column equals the Pentium II 333 chart | 640 | 72.9 | Asus P2L97 [I]; 96 MB SDRAM [I] | two Diamond Monster 3D 2, SLI, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| not printed [I: Pentium II 333] | 333 | SLI table; demo not named; its single-card column equals the Pentium II 333 chart | 800 | 70.3 | Asus P2L97 [I]; 96 MB SDRAM [I] | two Diamond Monster 3D 2, SLI, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| not printed [I: Pentium II 333] | 333 | SLI table; demo not named; its single-card column equals the Pentium II 333 chart | 1024 | 56.0 | Asus P2L97 [I]; 96 MB SDRAM [I] | two Diamond Monster 3D 2, SLI, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Celeron 300A at 338 (4.5x75) | 338 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 512 | 79.6 | ABit LX6; 64 MB SDRAM; Win95 | Guillemot Maxi Gamer V2 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium II 300 at 338 | 338 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 512 | 75.9 | Soyo 6BA; 128 MB SDRAM; Win98 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Celeron 300A at 338 (4.5x75) | 338 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 640 | 76.3 | ABit LX6; 64 MB SDRAM; Win95 | Guillemot Maxi Gamer V2 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium II 300 at 338 | 338 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 640 | 73.9 | Soyo 6BA; 128 MB SDRAM; Win98 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Celeron 300A at 338 (4.5x75) | 338 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 800 | 56.7 | ABit LX6; 64 MB SDRAM; Win95 | Guillemot Maxi Gamer V2 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium II 300 at 338 | 338 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 800 | 56.8 | Soyo 6BA; 128 MB SDRAM; Win98 | Creative 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| K6-2 350 at 375 (5x75) | 375 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 512 | 75.0 | Asus TX97XE; 128 MB; Win98 | two Guillemot Maxi Gamer 12 MB, SLI; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| K6-2 350 at 375 (5x75) | 375 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 640 | 75.4 | Asus TX97XE; 128 MB; Win98 | two Guillemot Maxi Gamer 12 MB, SLI; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| K6-2 350 at 375 (5x75) | 375 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 800 | 71.0 | Asus TX97XE; 128 MB; Win98 | two Guillemot Maxi Gamer 12 MB, SLI; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| K6-2 350 at 375 (5x75) | 375 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 1024 | 64.1 | Asus TX97XE; 128 MB; Win98 | two Guillemot Maxi Gamer 12 MB, SLI; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| K6-III+ 400 (ATZ) | 400 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 55.8 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-2 400 | 400 | Q2 3.19 or later, `timedemo 1` + `demo1.dm2`; vsync off advised | 640 | 66.9 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| K6-2 400 | 400 | Q2 3.19 or later, `timedemo 1` + `demo1.dm2`; vsync off advised | 800 | 37.5 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| Pentium II 400 (Deschutes) | 400 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 84.60 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 400 (Deschutes) | 400 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 800 | 59.30 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 400 | 400 | Q2 3.14, updated MiniGL, best of 3, vsync off, `demo1.dm2`, HVQ cfg | 640 [I] | 74.1 | board not stated; 128 MB; Win95 OSR2 | Creative 3D Blaster V2 12 MB, 95 MHz; 3dfx "Gold" | on, low quality | [S17: Voodoo Extreme, 1998-04-28][S17] |
| Pentium II 400 | 400 | Q2 3.14, updated MiniGL, best of 3, vsync off, `demo1.dm2`, default cfg | 640 | 83.6 | board not stated; 128 MB; Win95 OSR2 | Creative 3D Blaster V2 12 MB, 95 MHz; 3dfx "Gold" | on, low quality | [S17: Voodoo Extreme, 1998-04-28][S17] |
| Pentium II 400 (100) | 400 | Q2 Demo 1, vsync off | 800 | 60.7 | Shuttle HOT-641 (BX); RAM and OS not stated | Monster 3D II 12 MB, memory 93 MHz; driver not stated | not stated | [S22: AnandTech, 1998-05-27][S22] |
| Pentium II 400 | 400 | Q2 crusher, vsync off, 16-bit textures off | 640 | 41.2 | board not stated; 256 MB; Win98 | Canopus Pure3D II 12 MB, 90 MHz; 3Dfx reference (DX5) | not stated (A3D card fitted) | [S14: Blue's News, 1998-08-12][S14] |
| Pentium II 400 | 400 | Q2 crusher, vsync off, 16-bit textures off | 640 [I] | 41.2 | board not stated; 256 MB; Win98 | STB Black Magic 12 MB; 4.10.01.0180-2.17 | not stated (PCI sound card fitted) | [S15: Blue's News, undated, likely 1999-02][S15] |
| Pentium II 400 | 400 | Q2 crusher, vsync off, 16-bit textures off | 800 | 35.2 | board not stated; 256 MB; Win98 | Canopus Pure3D II 12 MB, 90 MHz; 3Dfx reference (DX5) | not stated (A3D card fitted) | [S14: Blue's News, 1998-08-12][S14] |
| Pentium II 400 | 400 | Q2 demo1, vsync off, 16-bit textures off | 640 | 84.6 | board not stated; 256 MB; Win98 | Canopus Pure3D II 12 MB, 90 MHz; 3Dfx reference (DX5) | not stated (A3D card fitted) | [S14: Blue's News, 1998-08-12][S14] |
| Pentium II 400 | 400 | Q2 demo1, vsync off, 16-bit textures off | 640 | 85.2 | board not stated; 256 MB; Win98 | STB Black Magic 12 MB; 4.10.01.0180-2.17 | not stated (PCI sound card fitted) | [S15: Blue's News, undated, likely 1999-02][S15] |
| Pentium II 400 | 400 | Q2 demo1, vsync off, 16-bit textures off | 640 | 91.3 | board not stated; 256 MB; Win98 | two Pure3D II 12 MB, SLI, 90 MHz; 3Dfx reference (DX5) | not stated (A3D card fitted) | [S14: Blue's News, 1998-08-12][S14] |
| Pentium II 400 | 400 | Q2 demo1, vsync off, 16-bit textures off | 800 | 59.7 | board not stated; 256 MB; Win98 | Canopus Pure3D II 12 MB, 90 MHz; 3Dfx reference (DX5) | not stated (A3D card fitted) | [S14: Blue's News, 1998-08-12][S14] |
| Pentium II 400 | 400 | Q2 demo1, vsync off, 16-bit textures off | 800 | 59.8 | board not stated; 256 MB; Win98 | STB Black Magic 12 MB; 4.10.01.0180-2.17 | not stated (PCI sound card fitted) | [S15: Blue's News, undated, likely 1999-02][S15] |
| Pentium II 400 | 400 | Q2 massive1 | 640 | 64.5 | Supermicro P6DBS (440BX); 64 MB PC100; Win95 OSR 2.1 | Creative 3D Blaster V2 PCI; driver not stated | not stated | [S10: Tom's Hardware, 1998-04-27][S10] |
| Pentium II 400 | 400 | Q2 massive1 | 640 | 67.6 | Supermicro P6DBS (440BX); 64 MB PC100; Win95 OSR 2.1 | two Creative 3D Blaster V2, SLI; driver not stated | not stated | [S10: Tom's Hardware, 1998-04-27][S10] |
| Pentium II 400 (100) | 400 | Q2 massive1 | 640 | 64.1 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9a] |
| Pentium II 400 | 400 | Q2 massive1, vsync off, 16-bit textures off | 640 | 64.4 | board not stated; 256 MB; Win98 | Canopus Pure3D II 12 MB, 90 MHz; 3Dfx reference (DX5) | not stated (A3D card fitted) | [S14: Blue's News, 1998-08-12][S14] |
| Pentium II 400 | 400 | Q2 massive1, vsync off, 16-bit textures off | 640 [I] | 64.5 | board not stated; 256 MB; Win98 | STB Black Magic 12 MB; 4.10.01.0180-2.17 | not stated (PCI sound card fitted) | [S15: Blue's News, undated, likely 1999-02][S15] |
| Pentium II 400 | 400 | Q2 massive1, vsync off, 16-bit textures off | 800 | 49.7 | board not stated; 256 MB; Win98 | Canopus Pure3D II 12 MB, 90 MHz; 3Dfx reference (DX5) | not stated (A3D card fitted) | [S14: Blue's News, 1998-08-12][S14] |
| Pentium II 400 | 400 | Q2, demo not named | 640 | 74.9 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| Pentium II 400 | 400 | `crusher.dm2`, HP cfg, particles off, vsync off | not stated | 64.2 | board not stated; 128 MB; OS not stated | two Creative 12 MB, SLI, 90 MHz; driver not stated | on, low quality | [S16: crusher.dm2 readme, 1998-07-15][S16] |
| Pentium II 400 | 400 | `crusher.dm2`, HP cfg, vsync off | 640 | 53.9 | board not stated; 128 MB; OS not stated | two Creative 12 MB, SLI, 90 MHz; driver not stated | on, low quality | [S16: crusher.dm2 readme, 1998-07-15][S16] |
| Pentium II 400 | 400 | `crusher.dm2`, HP cfg, vsync off | 800 | 53.5 | board not stated; 128 MB; OS not stated | two Creative 12 MB, SLI, 90 MHz; driver not stated | on, low quality | [S16: crusher.dm2 readme, 1998-07-15][S16] |
| Pentium II 400 | 400 | `crusher.dm2`, HP cfg, vsync off | 1024 | 46.0 | board not stated; 128 MB; OS not stated | two Creative 12 MB, SLI, 90 MHz; driver not stated | on, low quality | [S16: crusher.dm2 readme, 1998-07-15][S16] |
| Pentium II 400 | 400 | `crusher.dm2`, HVQ cfg, vsync off | 640 | 30.3 | board not stated; 128 MB; OS not stated | two Creative 12 MB, SLI, 90 MHz; driver not stated | on, low quality | [S16: crusher.dm2 readme, 1998-07-15][S16] |
| Pentium II 400 | 400 | `crusher.dm2`, HVQ cfg, vsync off | 800 | 30.2 | board not stated; 128 MB; OS not stated | two Creative 12 MB, SLI, 90 MHz; driver not stated | on, low quality | [S16: crusher.dm2 readme, 1998-07-15][S16] |
| Pentium II 400 | 400 | `crusher.dm2`, HVQ cfg, vsync off | 1024 | 27.8 | board not stated; 128 MB; OS not stated | two Creative 12 MB, SLI, 90 MHz; driver not stated | on, low quality | [S16: crusher.dm2 readme, 1998-07-15][S16] |
| Pentium II 400 at 448 | 448 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 512 | 116.9 | AOpen AX6B; 128 MB; Win95 | Creative 8 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium II 400 at 448 | 448 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 640 | 98.7 | AOpen AX6B; 128 MB; Win95 | Creative 8 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium II 400 at 448 | 448 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 800 | 63.4 | AOpen AX6B; 128 MB; Win95 | Creative 8 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Celeron 300A at 450 (4.5x100) | 450 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 512 | 98.3 | Asus P2B; 64 MB; Win98 | Quantum3D Obsidian2 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Celeron 300A at 450 (4.5x100) | 450 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 640 | 90.0 | Asus P2B; 64 MB; Win98 | Quantum3D Obsidian2 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Celeron 300A at 450 (4.5x100) | 450 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off | 800 | 58.9 | Asus P2B; 64 MB; Win98 | Quantum3D Obsidian2 12 MB; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium II 450 | 450 | Q2 3.19 or later, `timedemo 1` + `demo1.dm2`; vsync off advised | 640 | 80.2 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| Pentium II 450 | 450 | Q2 3.19 or later, `timedemo 1` + `demo1.dm2`; vsync off advised | 800 | 52.0 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| Pentium III 500 (Katmai) | 500 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 89.10 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium III 500E (Coppermine; labelled "iBX440") | 500 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 89.20 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 [I] | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium III 500 | 500 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off; a "560" row repeats these numbers | 512 | 128.8 | Abit BX6; 128 MB; OS not stated | two Metabyte Wicked3D 12 MB, SLI; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium III 500 | 500 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off; a "560" row repeats these numbers | 640 | 127.7 | Abit BX6; 128 MB; OS not stated | two Metabyte Wicked3D 12 MB, SLI; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium III 500 | 500 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off; a "560" row repeats these numbers | 800 | 117.7 | Abit BX6; 128 MB; OS not stated | two Metabyte Wicked3D 12 MB, SLI; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| Pentium III 500 | 500 | Q2 3.14 or later, `demomap demo1.dm2`, TEST 2 (3Dfx OpenGL), viewsize 100, vsync off; a "560" row repeats these numbers | 1024 | 87.0 | Abit BX6; 128 MB; OS not stated | two Metabyte Wicked3D 12 MB, SLI; driver not stated | off (sound handler off) | [S3: soldcentralfl.com, 2000-03-22][S3] |
| K6-2 550 (AGR) | 550 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 61.5 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-2+ 550 (ACZ) | 550 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 66.3 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-III+ 550 (ATZ) | 550 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 67.9 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium III 700E (Coppermine) | 700 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 90.80 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium III 800EB (Coppermine) | 800 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off; the PDF names this CPU only as reaching the 90.80 plateau | 640 | 90.80 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium III 900E (Coppermine) | 900 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off; the PDF names this CPU only as reaching the 90.80 plateau | 640 | 90.80 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium III 1000EB (Coppermine) | 1000 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off; the PDF names this CPU only as reaching the 90.80 plateau | 640 | 90.80 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium III 1.1 GHz | 1100 | Q2, demo not named, vsync off | 512 | 126.7 | AOpen AX6BC; 2x128 MB PC133 CL2; Win98 SE, DX9 | single; latest 3dfx reference drivers | not stated | [S32: Phil's Computer Lab, undated, modern][S32] |
| Pentium III 1.1 GHz | 1100 | Q2, demo not named, vsync off | 640 | 91.60 | AOpen AX6BC; 2x128 MB PC133 CL2; Win98 SE, DX9 | single; latest 3dfx reference drivers | not stated | [S32: Phil's Computer Lab, undated, modern][S32] |
| Tualatin 1133 | 1133 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off; the PDF names this CPU only as reaching the 90.80 plateau | 640 | 90.80 | AOpen MX3S-T (815E); 128 MB [I]; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Tualatin 1400 | 1400 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 512 | 126.50 | AOpen MX3S-T (815E); 128 MB [I]; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Tualatin 1400 | 1400 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 640 | 90.80 | AOpen MX3S-T (815E); 128 MB [I]; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Tualatin 1400 | 1400 | Q2 3.06, `timedemo 1` + `map demo1.dm2`, defaults, 8-bit textures off, vsync off | 800 | 59.50 | AOpen MX3S-T (815E); 128 MB [I]; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | none in effect ("dsound init failed") | [S2: Phil's Computer Lab, 2014-07, modern][S2] |

## GLQuake

**On `.243`:** `Quake1`, launcher `Q1V640.BAT`. It runs GLQuake 0.97 as `VOODOO\GLQUAKE.EXE -width 640 -bpp 16`, with MiniGL 1.48 as `VOODOO\OPENGL32.DLL`, over 3dfx's system Glide 2. GLQuake has no game-local Glide. It is verified fullscreen on the box.

**The fair target: [S2] Pentium 166, `glquake.exe +timedemo demo1 -width 640 -height 480 -nosound -nocdaudio`: 60.5 fps.** It is the same CPU and the same Glide build, on Windows 98 SE with DirectX 7, and the command line turns sound off. No other source has a Pentium 166 without MMX. [S34]'s MMX 166 reads 64.8, but that source names no timedemo, and the CPU has MMX and a larger L1 cache.

**What `.243` must match:**

| | Phil | `.243` |
|---|---|---|
| GLQuake version | not stated | 0.97 |
| demo | `demo1` | `ID1\PAK0.PAK` `demo1.dem`, 184,471 bytes |
| sound | `-nosound -nocdaudio` | `Q1V640.BAT` plays sound. Add both switches (`glquake_win9x_bench.py --game-args`) |
| MiniGL | not stated | 1.48; `332ee07b` on hand |
| resolution | 640x480, 16-bit | 640x480x16 |
| vsync | off | not set by the launcher, and `glquake_win9x_bench.py` has no option for an environment variable. [S4] and [S34] turn vsync off with `FX_GLIDE_SWAPINTERVAL=0` |
| board | VIA MVP3 | Intel 430HX, cached |

**Where `.243` stands:** it has never run GLQuake without sound. With its own sound, on 2026-12-21 (`glq148_1221`), `demo1` read 51.5 with MiniGL 1.48 and 50.1 with `332ee07b`. That is 14.9 % and 17.2 % under 60.5. Sound costs Quake II 13-15 % on this box, so a silent run may land near the target [I].

| CPU | MHz | test | res | fps | board, RAM, OS | Voodoo 2, driver | sound | source |
|---|---|---|---|---|---|---|---|---|
| Pentium 100 | 100 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 44.8 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 133 | 133 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 55.1 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium MMX 133 | 133 | `glquake.exe -width 640 -height 480 -bpp 16 +exec glquake.cfg`; no timedemo named, confidence unclear; r_shadows 1, GL_LINEAR_MIPMAP_NEAREST | 640 | 57.8 | Iwill XA100; 384 MiB PC133; Win98 | Creative V2; FX_GLIDE_SWAPINTERVAL=0, SSTV2_SCREENREFRESH=72, SSTV2_FASTMEM=1, SSTV2_FASTPCIRD=1 | not stated | [S34: Fabien Sanglard, 2026-01-14, modern][S34] |
| Pentium II 266 at 133 (66x2) | 133 | GLQuake demo2, vsync off | 640 | 64.6 / 64.8 / 64.8 / 64.9 / 65.0 | ABit BX6; 64 MB PC100; OS not stated | Creative V2 8 MB at 90 / 95 / 100 / 105 / 109 MHz; driver not stated | not stated (Monster Sound MX200 fitted) | [S18: Tweak3D, 1999-04-20][S18] |
| Cyrix 6x86MX PR200 | 150 or 166 [I] | GLQuake bigass1, vsync off | 640 | 23.5 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7b] |
| Cyrix 6x86MX PR200 | 150 or 166 [I] | GLQuake bigass1, vsync off | 800 | 23.5 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7b] |
| Pentium 166 **(target)** | 166 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | **60.5** | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 62.5 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | two STB 12 MB, SLI, 90 MHz; V2-1000 | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 800 | 57.9 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 1024 (printed "1024 x 786") | 59.3 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | two STB 12 MB, SLI, 90 MHz; V2-1000 | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off; the 512x384 command adds `-window` | 512 | 61.8 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium MMX 166 | 166 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 75.7 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium MMX 166 | 166 | `glquake.exe -width 640 -height 480 -bpp 16 +exec glquake.cfg`; no timedemo named, confidence unclear; r_shadows 1, GL_LINEAR_MIPMAP_NEAREST | 640 | 64.8 | Iwill XA100; 384 MiB PC133; Win98 | Creative V2; FX_GLIDE_SWAPINTERVAL=0, SSTV2_SCREENREFRESH=72, SSTV2_FASTMEM=1, SSTV2_FASTPCIRD=1 | not stated | [S34: Fabien Sanglard, 2026-01-14, modern][S34] |
| P-200 | 200 | GLQuake 0.97, `timedemo demo2`, TEST 2 (defaults), viewsize 110, 60 Hz; vsync not stated off, and 59.3 is near the 60 Hz cap | 512 | 59.3 | board not stated; 64 MB; Win95 | Creative V2; Glide 2.43 | not stated | [S4: soldcentralfl.com, 1999-01-28][S4] |
| P-200 | 200 | GLQuake 0.97, `timedemo demo2`, TEST 4 "Ultimate FPS", vsync off | 512 | 49.4 | board not stated; 64 MB; Win95 | Creative V2 12 MB; Glide 2.43 | not stated | [S4: soldcentralfl.com, 1999-01-28][S4] |
| P-200 | 200 | GLQuake 0.97, `timedemo demo2`, TEST 4 settings, transparent water, VIS-patched maps (1024: "na") | 512 | 45.3 | board not stated; 64 MB; Win95 | Creative V2 12 MB; Glide 2.43 | not stated | [S4: soldcentralfl.com, 1999-01-28][S4] |
| P-200 | 200 | GLQuake 0.97, `timedemo demo2`, TEST 4 settings, transparent water, VIS-patched maps (1024: "na") | 640 | 44.3 | board not stated; 64 MB; Win95 | Creative V2 12 MB; Glide 2.43 | not stated | [S4: soldcentralfl.com, 1999-01-28][S4] |
| P-200 | 200 | GLQuake 0.97, `timedemo demo2`, TEST 4 settings, transparent water, VIS-patched maps (1024: "na") | 800 | 44.3 | board not stated; 64 MB; Win95 | Creative V2 12 MB; Glide 2.43 | not stated | [S4: soldcentralfl.com, 1999-01-28][S4] |
| Pentium 200 | 200 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 67.7 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 200 | 200 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 800 | 62.7 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 200 | 200 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off; the 512x384 command adds `-window` | 512 | 69.4 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium MMX 200 | 200 | GLQuake bigass1 | 640 | 45 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6d] |
| Pentium MMX 200 | 200 | GLQuake bigass1 | 800 | 43.8 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6d] |
| Pentium MMX 200 | 200 | GLQuake bigass1, vsync off | 640 | 47.6 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7b] |
| Pentium MMX 200 | 200 | GLQuake bigass1, vsync off | 800 | 44.7 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7b] |
| Pentium MMX 200 | 200 | GLQuake demo2 | 640 | 88.4 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6d] |
| Pentium MMX 200 | 200 | GLQuake demo2 | 800 | 65 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6d] |
| Pentium MMX 200 | 200 | GLQuake: `map`, then `timedemo demo1`; MiniGL OpenGL32.DLL 1.1 or later | 640 | 93 | not stated | single, 12 MB | not stated (the FAQ advises turning it off) | [S1: 3dfx FAQ, Usenet, 1998-02-27][S1] |
| Pentium MMX 200 | 200 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 83.9 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium MMX 200 | 200 | `glquake.exe -width 640 -height 480 -bpp 16 +exec glquake.cfg`; no timedemo named, confidence unclear; r_shadows 1, GL_LINEAR_MIPMAP_NEAREST | 640 | 72.9 | Iwill XA100; 384 MiB PC133; Win98 | Creative V2; FX_GLIDE_SWAPINTERVAL=0, SSTV2_SCREENREFRESH=72, SSTV2_FASTMEM=1, SSTV2_FASTPCIRD=1 | not stated | [S34: Fabien Sanglard, 2026-01-14, modern][S34] |
| Pentium II 266 at 200 (66x3) | 200 | GLQuake demo2, vsync off | 640 | 93.4 / 95.2 / 98.5 / 100.1 / 102.5 | ABit BX6; 64 MB PC100; OS not stated | Creative V2 8 MB at 90 / 95 / 100 / 105 / 109 MHz; driver not stated | not stated (Monster Sound MX200 fitted) | [S18: Tweak3D, 1999-04-20][S18] |
| Pentium MMX 233 | 233 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 90.1 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium MMX 233 | 233 | `glquake.exe -width 640 -height 480 -bpp 16 +exec glquake.cfg`; no timedemo named, confidence unclear; r_shadows 1, GL_LINEAR_MIPMAP_NEAREST | 640 | 78.3 | Iwill XA100; 384 MiB PC133; Win98 | Creative V2; FX_GLIDE_SWAPINTERVAL=0, SSTV2_SCREENREFRESH=72, SSTV2_FASTMEM=1, SSTV2_FASTPCIRD=1 | not stated | [S34: Fabien Sanglard, 2026-01-14, modern][S34] |
| K6 233 | 233 | GLQuake bigass1, vsync off | 640 | 34.4 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7b] |
| K6 233 | 233 | GLQuake bigass1, vsync off | 800 | 34 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7b] |
| Pentium II 233 (the 400, clocked down) | 233 | GLQuake bigass1, vsync off | 640 | 60.0 | board not stated; 256 MB; Win98 | STB Black Magic 12 MB; 4.10.01.0180-2.17 | not stated (PCI sound card fitted) | [S15: Blue's News, undated, likely 1999-02][S15] |
| Pentium II 233 (the 400, clocked down) | 233 | GLQuake demo1, vsync off | 640 | 101.2 | board not stated; 256 MB; Win98 | STB Black Magic 12 MB; 4.10.01.0180-2.17 | not stated (PCI sound card fitted) | [S15: Blue's News, undated, likely 1999-02][S15] |
| Pentium II 233 (the 400, clocked down) | 233 | GLQuake demo1, vsync off | 800 | 72.4 | board not stated; 256 MB; Win98 | STB Black Magic 12 MB; 4.10.01.0180-2.17 | not stated (PCI sound card fitted) | [S15: Blue's News, undated, likely 1999-02][S15] |
| Pentium II 233 (the 400, clocked down) | 233 | GLQuake demo2, vsync off | 640 | 101.7 | board not stated; 256 MB; Win98 | STB Black Magic 12 MB; 4.10.01.0180-2.17 | not stated (PCI sound card fitted) | [S15: Blue's News, undated, likely 1999-02][S15] |
| Pentium II 233 | 233 | GLQuake, demo not named | 640 | 60.5 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| Pentium II 233 (Klamath) | 233 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 102.90 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 266 (page: "PII 266 MMX") | 266 | GLQuake 0.97, `timedemo demo2`, TEST 4 "Ultimate FPS", vsync off | 512 | 80.2 | board and OS not stated; 80 MB | Creative V2 12 MB; Glide 2.43 | not stated | [S4: soldcentralfl.com, 1999-01-28][S4] |
| Celeron 266 | 266 | GLQuake, demo not named | 640 | 55.6 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| K6-2 300 | 300 | GLQuake, demo not named | 640 | 44.3 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| K6-2 300 (AFR) | 300 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 87.3 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 300 | 300 | GLQuake bigass1 | 640 | 76.9 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6d] |
| Pentium II 300 | 300 | GLQuake bigass1 | 800 | 59 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6d] |
| Pentium II 300 | 300 | GLQuake bigass1, vsync off | 640 | 74.4 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7b] |
| Pentium II 300 | 300 | GLQuake bigass1, vsync off | 800 | 55 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7b] |
| Pentium II 300 | 300 | GLQuake demo2 | 640 | 98.5 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6d] |
| Pentium II 300 | 300 | GLQuake demo2 | 800 | 64.1 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6d] |
| Celeron 300 | 300 | GLQuake, demo not named | 640 | 65.5 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| Pentium II 300 | 300 | GLQuake: `map`, then `timedemo demo1`; MiniGL OpenGL32.DLL 1.1 or later | 640 | 120 | not stated | single, 12 MB | not stated (the FAQ advises turning it off) | [S1: 3dfx FAQ, Usenet, 1998-02-27][S1] |
| Celeron 300 (Covington) | 300 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 103.70 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-III+ 400 (ATZ) | 400 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 102.8 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 400 | 400 | GLQuake bigass1, vsync off | 640 | 90.2 | board not stated; 256 MB; Win98 | Canopus Pure3D II 12 MB, 90 MHz; 3Dfx reference (DX5) | not stated (A3D card fitted) | [S14: Blue's News, 1998-08-12][S14] |
| Pentium II 400 | 400 | GLQuake demo1, vsync off | 640 | 111.9 | board not stated; 256 MB; Win98 | Canopus Pure3D II 12 MB, 90 MHz; 3Dfx reference (DX5) | not stated (A3D card fitted) | [S14: Blue's News, 1998-08-12][S14] |
| Pentium II 400 | 400 | GLQuake demo1, vsync off | 640 | 172.3 | board not stated; 256 MB; Win98 | two Pure3D II 12 MB, SLI, 90 MHz; 3Dfx reference (DX5) | not stated (A3D card fitted) | [S14: Blue's News, 1998-08-12][S14] |
| Pentium II 400 | 400 | GLQuake demo2, vsync off | 640 | 107.9 | board not stated; 256 MB; Win98 | Canopus Pure3D II 12 MB, 90 MHz; 3Dfx reference (DX5) | not stated (A3D card fitted) | [S14: Blue's News, 1998-08-12][S14] |
| Pentium II 400 (Deschutes) | 400 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 108.80 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium III 500 (Katmai) | 500 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 108.90 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-2 550 (AGR) | 550 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 105.5 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-2+ 550 (ACZ) | 550 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 107.2 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-III+ 550 (ATZ) | 550 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 107.5 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium III 1.1 GHz | 1100 | GLQuake, demo not named, vsync off | 512 | 154.8 | AOpen AX6BC; 2x128 MB PC133 CL2; Win98 SE, DX9 | single; latest 3dfx reference drivers | not stated | [S32: Phil's Computer Lab, undated, modern][S32] |
| Pentium III 1.1 GHz | 1100 | GLQuake, demo not named, vsync off | 640 | 109.00 | AOpen AX6BC; 2x128 MB PC133 CL2; Win98 SE, DX9 | single; latest 3dfx reference drivers | not stated | [S32: Phil's Computer Lab, undated, modern][S32] |
| Pentium III 1.1 GHz | 1100 | GLQuake, demo not named, vsync off | 800 | 71.30 | AOpen AX6BC; 2x128 MB PC133 CL2; Win98 SE, DX9 | single; latest 3dfx reference drivers | not stated | [S32: Phil's Computer Lab, undated, modern][S32] |
| Tualatin 1400 | 1400 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 640 | 108.90 | AOpen MX3S-T (815E); 128 MB [I]; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Tualatin 1400 | 1400 | `glquake.exe +timedemo demo1 -width W -height H -nosound -nocdaudio`, vsync off | 800 | 71.30 | AOpen MX3S-T (815E); 128 MB [I]; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |

## Unreal Gold

**On `.243`:** `UnrealGold`, shortcut "Unreal Gold - 3dfx Voodoo" (`Play Unreal Gold - Voodoo.bat`). The launcher deletes any game-local `System\GLIDE2X.DLL` (the library ships nGlide's wrapper inert, as `glide2x.dll.nglide`) and any `System\3DFXSPL2.DLL` (3dfx's splash plugin, shipped inert as `3DfxSpl2.dll.game`). It then copies `Voodoo.tpl` to `Voodoo.ini` and runs `Unreal.exe -INI=Voodoo.ini`, so the game renders through `GlideDrv` on 3dfx's system Glide 2. `Voodoo.tpl` sets 640x480x16, DirectSound at 11025 Hz, `HighDetailActors=False`, `DetailTextures=False` and `DetailBias=-1.5`. The launcher's comment calls that "lighter detail and 11 kHz sound: Epic's own advice for a non-MMX Pentium 166". The title is recorded as running on the box (2026-10-03). It has never been timed.

**The fair target: [S2] Pentium 166, Unreal 2.26, `timedemo 1`, cycle #2, default settings, Glide, 640x480: 17.06 fps** (512x384: 17.78; 800x600: 15.97). The sound setting is not stated. The nearest other row is [S23]'s Pentium MMX 200 at 21.58, a different test (FPSTimedemo, renderer not stated).

**What `.243` must match:**

| | Phil | `.243` |
|---|---|---|
| game version | Unreal 2.26 | Unreal Gold, engine 226: [V] `.243`'s log says `Init: Version: 226`, and `ue1run.py` accepts a run only when its own log says so. Gold's log loads the map with `Class=UPak.UPakFemaleOne`, Return to Na Pali's player class. Whether that, or any other Na Pali content, changes the flyby's cost was not checked |
| test | `timedemo 1` on the intro flyby, cycle #2 | the same. [V] The engine writes every cycle to `Unreal.log` as `ScriptLog: Cycle #k: F FPS (N frames, S seconds)` and ends the game itself after the last one (`vcr-kmd/evidence/perf_1220/ue1_timedemo`, `.124`). The map must be named: started bare, the game once opened `UPack.unr`, which logs no cycle and never exits |
| settings | Unreal's defaults | `ue1run.py` does not use `Voodoo.tpl`. It writes `V2UE1.INI` from the box's own `Default.ini`, whose md5 it checks against the library's, and changes eight keys: the three render devices to `GlideDrv`, the resolution, 16 bit, `StartupFullscreen=True` and `DisableVSync=True`. [I] What Unreal's first run set on Phil's P166 is not known: [S2] says only "defaults" |
| resolution | 640x480, 16-bit, Glide | the same. [V] Each run checks it in the log's `grSstOpen` line. GlideDrv 226 swaps that line's labels: `Ref=` is the resolution (7 = 640x480) and `Res=` the refresh |
| sound | not stated | Both are measured. `--sound off` adds `-nosound`, and the log must show no Galaxy. `--sound on` uses `Default.ini`'s audio settings (DirectSound, 22050 Hz), not `Voodoo.tpl`'s 11025. Its log must show `Galaxy initialized`, and a Galaxy that fell back to WinMM gets a `!!!` line |
| Glide | V2-1000: 2.56.00.0459 | kit arm: yes. It is the system kit (md5 `33688d39`), and the log must say `Found Glide: 2.56.00.0459`. Our arm copies our DLL in as `System\GLIDE2X.DLL`, and the log must say `Found Glide: 2.56`. [V] `2.56` is the `@#%` string in the deployed DLL's bytes and in the fork source (`diglide.c` `glideIdent`, `rcver.h` `VERSIONSTR`; `grGlideGetVersion` copies `glideIdent+3`). [I] That GlideDrv prints it that way, until a `.243` log shows it. `ue1run.py` starts `Unreal.exe` directly, because the launcher deletes that file |

**Where `.243` stands:** not run. The runner is ready (2026-12-24): `voodoo2/ue1run.py`, the plan `voodoo2/plans/ue1p1224.json`, and the commands in `voodoo2/README.md` ("Unreal Gold's castle flyby"). So far it has run only against `tests/python/test_v2_ue1run.py`'s fake Win98 box. What building it found:

- [V] **Vsync.** GlideDrv 226 takes its swap interval from `DisableVSync` (`grBufferSwap(DisableVSync == 0)`, from the disassembly of the library's `GlideDrv.dll`). The library's `Default.ini` does not set it, so the staged defaults run with vsync on, and [S2] ran with it off. The run ini sets `DisableVSync=True`, and `--vsync on` is recorded as not [S2]'s setup.
- [V] **The resolution line.** `.243`'s own log reads `grSstOpen Res=0 Ref=7`: 60 Hz at 640x480, with the labels swapped.
- [V] **Sound.** `-nosound` keeps the audio subsystem from starting at all: `.124`'s `-nosound` log has no Galaxy or audio line. `.243`'s log with sound shows `Bound to Galaxy.dll`, `Galaxy is using DirectSound` and `Galaxy initialized`.
- [V] **The splash plugin.** `.243`'s `System` held an active `3DfxSpl2.dll` (3dfx's splash; the library ships it inert) in the 2026-11-11 listing (`.claude/evidence-readiness-2026-11-11/scout-UnrealGold/probe_243.json`). The launcher deletes it, so every run sets it aside and puts it back.
- [V] **Version.** The log carries `Init: Version: 226`, so the runner reads the version from there, not from `FirstRun`.
- [V] **The machine, at the time of the run.** A figure counts as [S2]'s only when the run's own reads say the box is [S2]'s kind: `HWPROFILE` a GenuineIntel family 5 at 150-180 MHz with no MMX (Phil's P166 had none; his Pentium MMX 166 row reads 21.67, not 17.06), the log's `CPU Speed` in that band, `ram_mb` at most 64 (the cached box), no Glide setting in the Voodoo 2 registry keys both Glides read beyond the `SSTV2_*GAMMA` colour values `.243` carries, a live deployhold, and no poll that found the game up during the flyby. A run that misses one is still recorded, with `period_comparable: false` and the reason. Each `v2batch.py` row carries the cell's `cpu_mhz` and `ram_mb`.
- [V] **A stale log cannot pass.** Each run's exec file is `V2Tnnnnn.TXT`, named from the second the run started; the log must name that file on its command line and in its `Execing` line, so an earlier run's `Unreal.log` (which the runner deletes, and proves gone, before the launch) cannot be read as this run's.
- [V] `.243`'s one Unreal start on record logged `Startup time: 26.237502 seconds`. [I] A cold disk is the likely cause, so the plan opens each sound setting with one untimed warm-up cell.

| CPU | MHz | test | res | fps | board, RAM, OS | Voodoo 2, driver | sound | source |
|---|---|---|---|---|---|---|---|---|
| Pentium 100 | 100 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 13.16 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 133 | 133 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 15.43 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 512 | 17.78 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 **(target)** | 166 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | **17.06** | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 16.5 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | two STB 12 MB, SLI, 90 MHz; V2-1000 | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 800 | 15.97 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 1024 (printed "1024 x 786") | 15.18 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | two STB 12 MB, SLI, 90 MHz; V2-1000 | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium MMX 166 | 166 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 21.67 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 200 | 200 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 512 | 19.07 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 200 | 200 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 18.02 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 200 | 200 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 800 | 17.35 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium MMX 200 | 200 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 23.83 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium MMX 200 | 200 | Unreal FPSTimedemo; renderer not stated | 640 | 21.58 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| Pentium MMX 200 | 200 | Unreal FPSTimedemo; renderer not stated | 800 | 18.76 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| K6 200 | 200 | Unreal FPSTimedemo; renderer not stated | 640 | 23.91 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| K6 200 | 200 | Unreal FPSTimedemo; renderer not stated | 800 | 20.9 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| Pentium MMX 233 | 233 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 25.46 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 233 (Klamath) | 233 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 37.51 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 266 | 266 | Unreal FPSTimedemo | 640 | 37.05 | ABIT BH6; 64 MB PC100; Win98 | single; reference drivers | not stated | [S24: AnandTech, 1998-10-12][S24] |
| Pentium II 266 | 266 | Unreal FPSTimedemo | 800 | 24.59 | ABIT BH6; 64 MB PC100; Win98 | single; reference drivers | not stated | [S24: AnandTech, 1998-10-12][S24] |
| K6-2 300 | 300 | Unreal (original release), Glide, demo not named | 640 | 34 | Asus P5A; 128 MB PC100; Win98, 85 Hz | single; 4.10.01.0180-2.17 | not stated | [S13: Tom's Hardware, 1998-10-07][S13] |
| K6-2 300 | 300 | Unreal (original release), Glide, demo not named | 800 | 25 | Asus P5A; 128 MB PC100; Win98, 85 Hz | single; 4.10.01.0180-2.17 | not stated | [S13: Tom's Hardware, 1998-10-07][S13] |
| K6-2 300 (AFR) | 300 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 35.41 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-2 300 (AFR) | 300 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 800 | 32.48 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-2 300 | 300 | Unreal FPSTimedemo; renderer not stated | 640 | 34.17 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| K6-2 300 | 300 | Unreal FPSTimedemo; renderer not stated | 800 | 24.32 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| Celeron 300A | 300 | Unreal (original release), Glide, demo not named | 640 | 42 | board not stated; 128 MB PC100; Win98, 85 Hz | single; 4.10.01.0180-2.17 | not stated | [S13: Tom's Hardware, 1998-10-07][S13] |
| Celeron 300A | 300 | Unreal (original release), Glide, demo not named | 800 | 26 | board not stated; 128 MB PC100; Win98, 85 Hz | single; 4.10.01.0180-2.17 | not stated | [S13: Tom's Hardware, 1998-10-07][S13] |
| Celeron 300 (Covington) | 300 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 34.24 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Celeron 333 | 333 | Unreal, `timedemo 1`, average of cycles 2-4 | 640 | 48.8 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| Celeron 333 | 333 | Unreal, `timedemo 1`, average of cycles 2-4 | 800 | 40.6 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| K6-III+ 400 (ATZ) | 400 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 47.31 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-2 400 | 400 | Unreal, `timedemo 1`, average of cycles 2-4 | 640 | 49.3 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| K6-2 400 | 400 | Unreal, `timedemo 1`, average of cycles 2-4 | 800 | 42.0 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| Pentium II 400 | 400 | Unreal (original release), Glide, demo not named | 640 | 50 | Asus P2B; 128 MB PC100; Win98, 85 Hz | single; 4.10.01.0180-2.17 | not stated | [S13: Tom's Hardware, 1998-10-07][S13] |
| Pentium II 400 | 400 | Unreal (original release), Glide, demo not named | 800 | 27 | Asus P2B; 128 MB PC100; Win98, 85 Hz | single; 4.10.01.0180-2.17 | not stated | [S13: Tom's Hardware, 1998-10-07][S13] |
| Pentium II 400 (Deschutes) | 400 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 58.18 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 400 | 400 | Unreal FPSTimedemo | 640 | 43.77 | ABIT BH6; 64 MB PC100; Win98 | single; reference drivers | not stated | [S24: AnandTech, 1998-10-12][S24] |
| Pentium II 400 | 400 | Unreal FPSTimedemo | 800 | 25.58 | ABIT BH6; 64 MB PC100; Win98 | single; reference drivers | not stated | [S24: AnandTech, 1998-10-12][S24] |
| Pentium II 450 | 450 | Unreal, `timedemo 1` | 640 | 50.49 | not stated | Helios 3D V2 12 MB; driver not stated | not stated | [S31: thandor.net, undated, modern][S31a] |
| Pentium II 450 | 450 | Unreal, `timedemo 1` | 640 | 45.92 | not stated | Maxi Gamer 3D2 8 MB; driver not stated | not stated | [S31: thandor.net, undated, modern][S31a] |
| Pentium II 450 | 450 | Unreal, `timedemo 1` | 800 | 43.31 | not stated | Helios 3D V2 12 MB; driver not stated | not stated | [S31: thandor.net, undated, modern][S31a] |
| Pentium II 450 | 450 | Unreal, `timedemo 1` | 800 | 42.02 | not stated | Maxi Gamer 3D2 8 MB; driver not stated | not stated | [S31: thandor.net, undated, modern][S31a] |
| Pentium II 450 | 450 | Unreal, `timedemo 1`, average of cycles 2-4 | 640 | 59.1 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| Pentium II 450 | 450 | Unreal, `timedemo 1`, average of cycles 2-4 | 800 | 48.7 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| Pentium III 500 (Katmai) | 500 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 63.19 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium III 500E (Coppermine; labelled "iBX440") | 500 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 66.46 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 [I] | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-2 550 (AGR) | 550 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 47.62 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-2+ 550 (ACZ) | 550 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 54.98 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-III+ 550 (ATZ) | 550 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 56.01 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium III 700E (Coppermine) | 700 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 72.60 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium III 1.1 GHz | 1100 | Unreal Gold 226, demo not named, vsync off | 512 | 102.68 | AOpen AX6BC; 2x128 MB PC133 CL2; Win98 SE, DX9 | single; latest 3dfx reference drivers | not stated | [S32: Phil's Computer Lab, undated, modern][S32] |
| Pentium III 1.1 GHz | 1100 | Unreal Gold 226, demo not named, vsync off | 640 | 75.35 | AOpen AX6BC; 2x128 MB PC133 CL2; Win98 SE, DX9 | single; latest 3dfx reference drivers | not stated | [S32: Phil's Computer Lab, undated, modern][S32] |
| Pentium III 1.1 GHz | 1100 | Unreal Gold 226, demo not named, vsync off | 800 | 47.28 | AOpen AX6BC; 2x128 MB PC133 CL2; Win98 SE, DX9 | single; latest 3dfx reference drivers | not stated | [S32: Phil's Computer Lab, undated, modern][S32] |
| Tualatin 1400 | 1400 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 512 | 106.66 | AOpen MX3S-T (815E); 128 MB [I]; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Tualatin 1400 | 1400 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 640 | 75.85 | AOpen MX3S-T (815E); 128 MB [I]; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Tualatin 1400 | 1400 | Unreal 2.26, `timedemo 1`, cycle #2, defaults, Glide 16-bit, vsync off | 800 | 47.77 | AOpen MX3S-T (815E); 128 MB [I]; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (Glide 2.56.00.0459) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium III 1400 | 1400 | Unreal, `timedemo 1` | 640 | 76.77 | not stated | Helios 3D V2 12 MB; driver not stated | not stated | [S31: thandor.net, undated, modern][S31a] |
| Pentium III 1400 | 1400 | Unreal, `timedemo 1` | 800 | 48.06 | not stated | Helios 3D V2 12 MB; driver not stated | not stated | [S31: thandor.net, undated, modern][S31a] |

## Incoming

**On `.243`:** `Incoming`, launcher `INCOMV.BAT`. It runs the retail `incoming.exe` on the Voodoo 2's Direct3D HAL under DirectX 7. Neither Glide is on this path: `3DFX32V2.DLL` does not import Glide. The launcher mounts `_DISC\INCOMING.CUE` with DAEMON Tools 3.47, and `.243` reports no mounter. So as staged it will print "MOUNT FAILED: no DAEMON Tools 3.47 - Incoming will say CD not present" [I: read from the launcher, not tried on the box]. Incoming is verified only in the Win98 build VM (2026-12-15).

**The fair target: [S2] Pentium 166, Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, read from `fps.txt`, 640x480: 23.02 fps** (512x384: 22.4; 800x600: 23.47).

**What `.243` must match:**

| | Phil | `.243` |
|---|---|---|
| build | demo 1.0 with `gameindex.exe` | the retail game. The strings in its exe include `-gameindex`, `-secondary`, `-screenmode`, `-nosound`, `-framerate` and `fps.txt`. [I] Whether the retail game index plays the same sequence as the demo's is not known |
| renderer | Direct3D, 3dfx D3D 4.11.01.1151 beta | Direct3D, 3dfx's DirectX 7 driver 4.12.01.1151: a different version number with the same build number |
| sound | `-nosound` | add `-nosound` |
| resolution | 640x480. The command passes `-screenmode` with no value; how it picks the mode is not stated | the launcher passes no switches |
| disc | none [I: a demo] | needs its disc mounted: install DAEMON Tools 3.47 on `.243` first |

**What it is for:** it cannot rate our Glide, but it can calibrate the box. Quake II on `.243` is 13-14 % over Phil's P166. If Incoming, with no Glide in the path, shows a similar margin, then that margin belongs to the box [I].

| CPU | MHz | test | res | fps | board, RAM, OS | Voodoo 2, driver | sound | source |
|---|---|---|---|---|---|---|---|---|
| Pentium 100 | 100 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 17.81 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 133 | 133 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 21.42 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 512 | 22.4 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 **(target)** | 166 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | **23.02** | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 23.65 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | two STB 12 MB, SLI, 90 MHz; V2-1000 | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 800 | 23.47 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 1024 (printed "1024 x 786") | 25.19 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | two STB 12 MB, SLI, 90 MHz; V2-1000 | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium MMX 166 | 166 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 28.55 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 200 | 200 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 512 | 25.54 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 200 | 200 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 26.06 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 200 | 200 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 800 | 26.44 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium MMX 200 | 200 | Incoming OEM version, vsync off | 640 | 39.5 | 64 MB; board and OS not stated | Creative 3D Blaster V2 12 MB; D3D 4.10.01.0052-RC1, WinGlide 2.5 | not stated | [S8: Tom's Hardware, 1998-02-27][S8a] |
| Pentium MMX 200 | 200 | Incoming OEM version, vsync off | 800 | 41 | 64 MB; board and OS not stated | Creative 3D Blaster V2 12 MB; D3D 4.10.01.0052-RC1, WinGlide 2.5 | not stated | [S8: Tom's Hardware, 1998-02-27][S8a] |
| Pentium MMX 200 | 200 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 31.46 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium MMX 200 | 200 | Incoming, "Lux et Robur" | 640 | 28 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6a] |
| Pentium MMX 200 | 200 | Incoming, "Lux et Robur" | 800 | 28.7 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6a] |
| Pentium MMX 233 | 233 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 34.08 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 233 (66) | 233 | Incoming GameIndex | 640 | 60.3 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Pentium II 233 (Klamath) | 233 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 60.50 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Celeron 266 (66) | 266 | Incoming GameIndex | 640 | 51.3 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Pentium II 266 (66) | 266 | Incoming GameIndex | 640 | 68.1 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Celeron 266 | 266 | Incoming game index, 16-bit | 640 | 54 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11c] |
| Celeron 266 | 266 | Incoming game index, 16-bit | 800 | 51 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11c] |
| K6 300 (100) | 300 | Incoming GameIndex | 640 | 44.1 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| K6 300 (66) | 300 | Incoming GameIndex | 640 | 39.6 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| K6-2 300 (100) | 300 | Incoming GameIndex | 640 | 55.2 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| K6-2 300 (AFR) | 300 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 53.32 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Celeron 300 (66) | 300 | Incoming GameIndex | 640 | 55.2 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Pentium II 300 (66) | 300 | Incoming GameIndex | 640 | 74.1 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Pentium II 300 | 300 | Incoming OEM version, vsync off | 640 | 88 | 64 MB; board and OS not stated | Creative 3D Blaster V2 12 MB; D3D 4.10.01.0052-RC1, WinGlide 2.5 | not stated | [S8: Tom's Hardware, 1998-02-27][S8a] |
| Pentium II 300 | 300 | Incoming OEM version, vsync off | 800 | 66.1 | 64 MB; board and OS not stated | Creative 3D Blaster V2 12 MB; D3D 4.10.01.0052-RC1, WinGlide 2.5 | not stated | [S8: Tom's Hardware, 1998-02-27][S8a] |
| Celeron 300 (Covington) | 300 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 51.29 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 300 | 300 | Incoming game index | 640 | 61.18 | Asus P2L97; 128 MB SDRAM; Win95 4.00.950 C, DX5 | Creative 3D Blaster V2 12 MB; 4.10.01.0079 | not stated | [S30: PC User (AU) 07/1998][S30] |
| Pentium II 300 | 300 | Incoming game index | 800 | 54.52 | Asus P2L97; 128 MB SDRAM; Win95 4.00.950 C, DX5 | Creative 3D Blaster V2 12 MB; 4.10.01.0079 | not stated | [S30: PC User (AU) 07/1998][S30] |
| Pentium II 300 | 300 | Incoming, "Lux et Robur" | 640 | 68.4 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6a] |
| Pentium II 300 | 300 | Incoming, "Lux et Robur" | 800 | 54.4 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6a] |
| K6-III+ 400 (ATZ) | 400 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 71.53 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 400 (100) | 400 | Incoming GameIndex | 640 | 83.3 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Pentium II 400 (Deschutes) | 400 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 82.53 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 400 | 400 | Incoming game index, 16-bit | 640 | 83 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11c] |
| Pentium II 400 | 400 | Incoming game index, 16-bit | 800 | 57 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11c] |
| Pentium III 500 (Katmai) | 500 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 84.97 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium III 500E (Coppermine; labelled "iBX440") | 500 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 84.85 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 [I] | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-2 550 (AGR) | 550 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 73.18 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-2+ 550 (ACZ) | 550 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 80.47 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-III+ 550 (ATZ) | 550 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 82.35 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium III 700E (Coppermine) | 700 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 85.00 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Tualatin 1400 | 1400 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 512 | 116.27 | AOpen MX3S-T (815E); 128 MB [I]; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Tualatin 1400 | 1400 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 640 | 85.18 | AOpen MX3S-T (815E); 128 MB [I]; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Tualatin 1400 | 1400 | Incoming demo 1.0, `gameindex.exe -secondary -screenmode -nosound`, Direct3D, fps.txt | 800 | 57.70 | AOpen MX3S-T (815E); 128 MB [I]; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (D3D 4.11.01.1151 beta) | `-nosound` | [S2: Phil's Computer Lab, 2014-07, modern][S2] |

## Titles with published rows but no fair target

For each title below, no published row is on a CPU near ours, or the rows use a different demo. The published numbers are a ceiling set by a faster CPU, not a target. The honest comparison is our Glide against 3dfx's own 3.02.02 kit on the same box, with the arms interleaved in one clean boot: the ab1220 method (`voodoo2/results/batch_20261221-143327_ab1220`).

### SiN (`SiNGold`)

**On `.243`:** `SiNGold`'s Voodoo launcher runs SiN 1.11 as `sin.exe +set gl_driver 3dfxgl +set gl_mode 3`, with SiN's own MiniGL (`226edb25`) over 3dfx's Glide 2. It runs on the box (2026-10-03). It was timed in the 12-05 era (`results/sin.csv`): kit 11.6 and 12.0, ours 11.9 and 12.0 (`demo1`, half-size and full-size textures).

**Why there is no target:** the slowest CPU in the rows is a Pentium MMX 200 ([S23]), and it ran 3Fingers' Rocket demo, not SiN's `demo1`. It read 7.3 fps, which is below `.243`'s 11.6-12.0. So the two demos differ in load, and that row is not even usable as a ceiling.

| CPU | MHz | test | res | fps | board, RAM, OS | Voodoo 2, driver | sound | source |
|---|---|---|---|---|---|---|---|---|
| Pentium MMX 200 | 200 | SiN, Rocket demo | 640 | 7.3 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| Pentium MMX 200 | 200 | SiN, Rocket demo | 800 | 7.5 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| K6 200 | 200 | SiN, Rocket demo | 640 | 10.6 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| K6 200 | 200 | SiN, Rocket demo | 800 | 10.2 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| Celeron 266 | 266 | SiN demo, `killer.dm2` | 640 | 30 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11a] |
| Celeron 266 | 266 | SiN demo, `killer.dm2` | 800 | 28 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11a] |
| Pentium II 266 | 266 | SiN, Rocket demo | 640 | 34 | ABIT BH6; 64 MB PC100; Win98 | single; reference drivers | not stated | [S24: AnandTech, 1998-10-12][S24] |
| Pentium II 266 | 266 | SiN, Rocket demo | 800 | 31.5 | ABIT BH6; 64 MB PC100; Win98 | single; reference drivers | not stated | [S24: AnandTech, 1998-10-12][S24] |
| K6-2 300 | 300 | SiN, Rocket demo | 640 | 16.9 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| K6-2 300 | 300 | SiN, Rocket demo | 800 | 16.1 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| Pentium II 400 | 400 | SiN demo, `killer.dm2` | 640 | 49.6 | board not stated; 128 MB; Win95 OSR2.1, DX6 | Monster 3D II 12 MB; driver not stated | not stated | [S12: Tom's Hardware, 1998-09-02][S12] |
| Pentium II 400 | 400 | SiN demo, `killer.dm2` | 640 | 49.3 | board not stated; 128 MB; Win95 OSR2.1, DX6 | Monster 3D II 8 MB; driver not stated | not stated | [S12: Tom's Hardware, 1998-09-02][S12] |
| Pentium II 400 | 400 | SiN demo, `killer.dm2` | 640 | 46 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11a] |
| Pentium II 400 | 400 | SiN demo, `killer.dm2` | 800 | 37.4 | board not stated; 128 MB; Win95 OSR2.1, DX6 | Monster 3D II 12 MB; driver not stated | not stated | [S12: Tom's Hardware, 1998-09-02][S12] |
| Pentium II 400 | 400 | SiN demo, `killer.dm2` | 800 | 36.1 | board not stated; 128 MB; Win95 OSR2.1, DX6 | Monster 3D II 8 MB; driver not stated | not stated | [S12: Tom's Hardware, 1998-09-02][S12] |
| Pentium II 400 | 400 | SiN demo, `killer.dm2` | 800 | 35 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11a] |
| Pentium II 400 | 400 | SiN, Rocket demo | 640 | 47.9 | ABIT BH6; 64 MB PC100; Win98 | single; reference drivers | not stated | [S24: AnandTech, 1998-10-12][S24] |
| Pentium II 400 | 400 | SiN, Rocket demo | 800 | 38.1 | ABIT BH6; 64 MB PC100; Win98 | single; reference drivers | not stated | [S24: AnandTech, 1998-10-12][S24] |

### Half-Life (`HalfLife1`)

**On `.243`:** Half-Life 1.1.0.8 runs `hl.exe -gl -gldrv 3dfxgl.dll -w 640 -h 480`, with MiniGL 1.45 over 3dfx's Glide 2. It was timed in `hl1222` on our own demo (`v2hl1.dem`): kit 25.44, ours 25.19 (renderer only).

**Why there is no target:** the only rows ([S31], modern) are `timerefresh` at the Hazard Course start on a Pentium II 450 (176 fps at 640x480). That is a ceiling from a CPU with 2.7 times our clock. `timerefresh` is also not a demo [I: it renders one spot while turning in place]. No 1998-99 Voodoo 2 gameplay figure for Half-Life was found.

| CPU | MHz | test | res | fps | board, RAM, OS | Voodoo 2, driver | sound | source |
|---|---|---|---|---|---|---|---|---|
| Pentium II 450 | 450 | Half-Life 1.1.1.0, 3Dfx Mini Driver, `timerefresh` at the Hazard Course start, best of several | 640 | 176.10 | not stated | Helios 3D V2 12 MB; driver not stated | not stated | [S31: thandor.net, undated, modern][S31b] |
| Pentium II 450 | 450 | Half-Life 1.1.1.0, 3Dfx Mini Driver, `timerefresh` at the Hazard Course start, best of several | 640 | 176.15 | not stated | Maxi Gamer 3D2 8 MB; driver not stated | not stated | [S31: thandor.net, undated, modern][S31b] |
| Pentium II 450 | 450 | Half-Life 1.1.1.0, 3Dfx Mini Driver, `timerefresh` at the Hazard Course start, best of several | 640 | 270.44 | not stated | two Helios 3D V2 12 MB, SLI; driver not stated | not stated | [S31: thandor.net, undated, modern][S31b] |
| Pentium II 450 | 450 | Half-Life 1.1.1.0, 3Dfx Mini Driver, `timerefresh` at the Hazard Course start, best of several | 800 | 98.47 | not stated | Helios 3D V2 12 MB; driver not stated | not stated | [S31: thandor.net, undated, modern][S31b] |
| Pentium II 450 | 450 | Half-Life 1.1.1.0, 3Dfx Mini Driver, `timerefresh` at the Hazard Course start, best of several | 800 | 98.52 | not stated | Maxi Gamer 3D2 8 MB; driver not stated | not stated | [S31: thandor.net, undated, modern][S31b] |
| Pentium II 450 | 450 | Half-Life 1.1.1.0, 3Dfx Mini Driver, `timerefresh` at the Hazard Course start, best of several | 800 | 210.14 | not stated | two Helios 3D V2 12 MB, SLI; driver not stated | not stated | [S31: thandor.net, undated, modern][S31b] |
| Pentium II 450 | 450 | Half-Life 1.1.1.0, 3Dfx Mini Driver, `timerefresh` at the Hazard Course start, best of several | 1024 | 130.52 | not stated | two Helios 3D V2 12 MB, SLI; driver not stated | not stated | [S31: thandor.net, undated, modern][S31b] |

### Turok 2 (`Turok2`)

**On `.243`:** only the multiplayer exe runs. `T2MPV.BAT` starts `Turok2MPEnglish.exe` on its own Glide 3 back end (`Video_3DFx.dll` over the kit's `glide3x.dll`). The single-player `TUROK2.EXE` is CD-gated, and the library has no disc image for it. Turok 2 is verified only in the build VM.

**Why there is no target:** the slowest CPU in the rows is a Celeron 333 ([S29], 40.5 fps), then a Pentium III 500 ([S26]). Both are ceilings. And the published test, `TUROK2.EXE -benchmark`, cannot run on `.243` as staged.

| CPU | MHz | test | res | fps | board, RAM, OS | Voodoo 2, driver | sound | source |
|---|---|---|---|---|---|---|---|---|
| Celeron 333 | 333 | `TUROK2.EXE -benchmark` | 640 | 40.5 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| Celeron 333 | 333 | `TUROK2.EXE -benchmark` | 800 | 39.9 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| K6-2 400 | 400 | `TUROK2.EXE -benchmark` | 640 | 32.5 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| K6-2 400 | 400 | `TUROK2.EXE -benchmark` | 800 | 32.0 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| Pentium II 450 | 450 | `TUROK2.EXE -benchmark` | 640 | 45.4 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| Pentium II 450 | 450 | `TUROK2.EXE -benchmark` | 800 | 44.3 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| Pentium III 500 | 500 | Turok 2 T2MARK; the chart says "Direct3D/Glide", no API per bar, vsync off | 640 | 70.7 | ABIT BX6 2.0; 64 MB SDRAM; Win98 | Monster 3D II 12 MB; driver not stated | not stated | [S26: AnandTech, 1999-04-03][S26] |
| Pentium III 500 | 500 | Turok 2 T2MARK; the chart says "Direct3D/Glide", no API per bar, vsync off | 640 | 73.1 | ABIT BX6 2.0; 64 MB SDRAM; Win98 | two Monster 3D II 12 MB, SLI; driver not stated | not stated | [S26: AnandTech, 1999-04-03][S26] |
| Pentium III 500 | 500 | Turok 2 T2MARK; the chart says "Direct3D/Glide", no API per bar, vsync off | 800 | 68.1 | ABIT BX6 2.0; 64 MB SDRAM; Win98 | Monster 3D II 12 MB; driver not stated | not stated | [S26: AnandTech, 1999-04-03][S26] |
| Pentium III 500 | 500 | Turok 2 T2MARK; the chart says "Direct3D/Glide", no API per bar, vsync off | 800 | 70.2 | ABIT BX6 2.0; 64 MB SDRAM; Win98 | two Monster 3D II 12 MB, SLI; driver not stated | not stated | [S26: AnandTech, 1999-04-03][S26] |

### Shogo (`Shogo`)

**On `.243`:** `SHOGOV.BAT` runs `Client.exe` on the Voodoo 2's Direct3D under DirectX 7. No Glide is on its path. Shogo is verified only in the build VM.

**Why there is no target:** the slowest CPU in the rows is an AMD K6 266 ([S25], 33.1 fps at 800x600, Direct3D). That is a ceiling. Even a fair row would rate the box, not our Glide.

| CPU | MHz | test | res | fps | board, RAM, OS | Voodoo 2, driver | sound | source |
|---|---|---|---|---|---|---|---|---|
| K6 266 | 266 | Shogo RevDemo, Direct3D | 800 | 33.1 | ASUS P5A; 64 MB SDRAM; Win98 | single; driver not stated | not stated | [S25: AnandTech, 1999-04-10][S25] |
| Pentium II 266 | 266 | Shogo 2.2 RevDemo, Direct3D, mean of 3, vsync off | 640 | 52.9 | ABIT BX6 2.0; 64 MB SDRAM; Win98 | Monster 3D II 12 MB; driver not stated | not stated | [S26: AnandTech, 1999-04-03][S26] |
| Celeron 266 | 266 | Shogo 2.2 RevDemo, Direct3D, mean of 3, vsync off | 800 | 39.6 | ABIT BX6 2.0; 64 MB SDRAM; Win98 | Monster 3D II 12 MB; driver not stated | not stated | [S26: AnandTech, 1999-04-03][S26] |
| Pentium II 266 | 266 | Shogo 2.2 RevDemo, Direct3D, mean of 3, vsync off | 800 | 49.0 | ABIT BX6 2.0; 64 MB SDRAM; Win98 | Monster 3D II 12 MB; driver not stated | not stated | [S26: AnandTech, 1999-04-03][S26] |
| K6-2 300 | 300 | Shogo RevDemo, Direct3D | 640 | 38.3 | ASUS P5A; 64 MB SDRAM; Win98 | single; driver not stated | not stated | [S25: AnandTech, 1999-04-10][S25] |
| K6-2 300 | 300 | Shogo RevDemo, Direct3D | 800 | 38.7 | ASUS P5A; 64 MB SDRAM; Win98 | single; driver not stated | not stated | [S25: AnandTech, 1999-04-10][S25] |
| Celeron 333 | 333 | Shogo 2.2 RevDemo, Direct3D, mean of 3, vsync off | 640 | 61.9 | ABIT BX6 2.0; 64 MB SDRAM; Win98 | Monster 3D II 12 MB; driver not stated | not stated | [S26: AnandTech, 1999-04-03][S26] |
| Celeron 333 | 333 | Shogo 2.2 RevDemo, Direct3D, mean of 3, vsync off | 800 | 50.3 | ABIT BX6 2.0; 64 MB SDRAM; Win98 | Monster 3D II 12 MB; driver not stated | not stated | [S26: AnandTech, 1999-04-03][S26] |
| Pentium II 400 | 400 | Shogo 2.2 RevDemo, Direct3D, mean of 3, vsync off | 640 | 60.3 | ABIT BX6 2.0; 64 MB SDRAM; Win98 | Monster 3D II 12 MB; driver not stated | not stated | [S26: AnandTech, 1999-04-03][S26] |
| Pentium II 400 | 400 | Shogo 2.2 RevDemo, Direct3D, mean of 3, vsync off | 800 | 59.2 | ABIT BX6 2.0; 64 MB SDRAM; Win98 | Monster 3D II 12 MB; driver not stated | not stated | [S26: AnandTech, 1999-04-03][S26] |
| Pentium III 500 | 500 | Shogo 2.2 RevDemo, Direct3D, mean of 3, vsync off | 640 | 68.7 | ABIT BX6 2.0; 64 MB SDRAM; Win98 | Monster 3D II 12 MB; driver not stated | not stated | [S26: AnandTech, 1999-04-03][S26] |
| Pentium III 500 | 500 | Shogo 2.2 RevDemo, Direct3D, mean of 3, vsync off | 800 | 61.0 | ABIT BX6 2.0; 64 MB SDRAM; Win98 | Monster 3D II 12 MB; driver not stated | not stated | [S26: AnandTech, 1999-04-03][S26] |

### Unreal Tournament 436 (`UnrealTournament436`)

**On `.243`:** its Voodoo launcher runs `System\UnrealTournament.exe -INI=Voodoo.ini` (`GlideDrv`, 640x480x16, `DetailTextures=False`, DirectSound at 22050 Hz) over 3dfx's Glide 2. It is deployed, and has never been tested on the box.

**Why there is no target:** the only rows ([S32], modern) are on a Pentium III 1.1 GHz. That is a ceiling.

| CPU | MHz | test | res | fps | board, RAM, OS | Voodoo 2, driver | sound | source |
|---|---|---|---|---|---|---|---|---|
| Pentium III 1.1 GHz | 1100 | UT 436, demo not named, vsync off | 512 | 79.99 | AOpen AX6BC; 2x128 MB PC133 CL2; Win98 SE, DX9 | single; latest 3dfx reference drivers | not stated | [S32: Phil's Computer Lab, undated, modern][S32] |
| Pentium III 1.1 GHz | 1100 | UT 436, demo not named, vsync off | 640 | 73.26 | AOpen AX6BC; 2x128 MB PC133 CL2; Win98 SE, DX9 | single; latest 3dfx reference drivers | not stated | [S32: Phil's Computer Lab, undated, modern][S32] |
| Pentium III 1.1 GHz | 1100 | UT 436, demo not named, vsync off | 800 | 51.16 | AOpen AX6BC; 2x128 MB PC133 CL2; Win98 SE, DX9 | single; latest 3dfx reference drivers | not stated | [S32: Phil's Computer Lab, undated, modern][S32] |

## Published rows for titles that are not on `.243`

These are kept so the research is complete. None of them can be run on `.243` today.

### Forsaken

Forsaken is not in the library. It is work in progress in the `voodoo2-lane` worktree and has not been pushed (`docs/remaining-work.md`). If it is staged for `.243`, [S2]'s Pentium 166 row is a fair target: patch 1.01, the Nuke demo, the "3DfxVoodoo2" profile, 640x480, 55.02 fps, sound not stated. [I] If that build draws through Direct3D, it would rate the box, as Incoming does, not our Glide.

| CPU | MHz | test | res | fps | board, RAM, OS | Voodoo 2, driver | sound | source |
|---|---|---|---|---|---|---|---|---|
| Pentium 100 | 100 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 44.25 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 133 | 133 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 52.03 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 512 | 55.26 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 **(target)** | 166 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | **55.02** | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 58.43 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | two STB 12 MB, SLI, 90 MHz; V2-1000 | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 800 | 54.71 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 166 | 166 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 1024 (printed "1024 x 786") | 58.43 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | two STB 12 MB, SLI, 90 MHz; V2-1000 | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium MMX 166 | 166 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 66.66 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 200 | 200 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 512 | 64.35 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 200 | 200 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 63.95 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium 200 | 200 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 800 | 62.39 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium MMX 200 | 200 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 72.56 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium MMX 200 | 200 | Forsaken Nuke, Direct3D | 800 | 72.77 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| Pentium MMX 200 | 200 | Forsaken benchmark demo, Direct3D | 640 | 81.6 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Creative 12 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Forsaken benchmark demo, Direct3D | 800 | 73.0 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Creative 12 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Forsaken benchmark demo, Glide | not stated | 82.8 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Creative 12 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Forsaken playable demo, vsync off | 640 | 68.5 | 64 MB; board and OS not stated | Creative 3D Blaster V2 12 MB; D3D 4.10.01.0052-RC1, WinGlide 2.5 | not stated | [S8: Tom's Hardware, 1998-02-27][S8b] |
| Pentium MMX 200 | 200 | Forsaken playable demo | 640 | 62.9 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6b] |
| Pentium MMX 200 | 200 | Forsaken playable demo, vsync off | 800 | 65.4 | 64 MB; board and OS not stated | Creative 3D Blaster V2 12 MB; D3D 4.10.01.0052-RC1, WinGlide 2.5 | not stated | [S8: Tom's Hardware, 1998-02-27][S8b] |
| Pentium MMX 200 | 200 | Forsaken playable demo | 800 | 61.6 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6b] |
| K6 200 | 200 | Forsaken Nuke, Direct3D | 800 | 76.32 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| Pentium MMX 233 | 233 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 78.72 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 233 (Klamath) | 233 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 119.61 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 233 (66) | 233 | ForsakenMark, Direct3D | 640 | 134.5 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Celeron 266 | 266 | ForsakenMark | 640 | 126 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11d] |
| Celeron 266 | 266 | ForsakenMark | 800 | 94 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11d] |
| Celeron 266 (66) | 266 | ForsakenMark, Direct3D | 640 | 123.1 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Pentium II 266 (66) | 266 | ForsakenMark, Direct3D | 640 | 142.1 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| K6-2 300 (AFR) | 300 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 120.54 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-2 300 | 300 | Forsaken Nuke, Direct3D | 800 | 84.21 | FIC PA-2013 (VIA MVP3); 64 MB PC100; Win98 | single, 90 MHz; reference drivers | not stated | [S23: AnandTech, 1998-10-25][S23] |
| K6 300 (100) | 300 | ForsakenMark, Direct3D | 640 | 117.3 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| K6 300 (66) | 300 | ForsakenMark, Direct3D | 640 | 109.1 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| K6-2 300 (100) | 300 | ForsakenMark, Direct3D | 640 | 133.6 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Celeron 300 (Covington) | 300 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 104.87 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 300 (66) | 300 | Forsaken Nuke demo (DX6 v5.1) | 800 | 92.26 | Shuttle HOT-641 (BX); RAM and OS not stated | Monster 3D II 12 MB, memory 93 MHz; driver not stated | not stated | [S22: AnandTech, 1998-05-27][S22] |
| Pentium II 300 | 300 | Forsaken demo | 640 | 108.70 | Asus P2L97; 128 MB SDRAM; Win95 4.00.950 C, DX5 | Creative 3D Blaster V2 12 MB; 4.10.01.0079 | not stated | [S30: PC User (AU) 07/1998][S30] |
| Pentium II 300 | 300 | Forsaken demo | 800 | 86.95 | Asus P2L97; 128 MB SDRAM; Win95 4.00.950 C, DX5 | Creative 3D Blaster V2 12 MB; 4.10.01.0079 | not stated | [S30: PC User (AU) 07/1998][S30] |
| Pentium II 300 | 300 | Forsaken playable demo, vsync off | 640 | 118.8 | 64 MB; board and OS not stated | Creative 3D Blaster V2 12 MB; D3D 4.10.01.0052-RC1, WinGlide 2.5 | not stated | [S8: Tom's Hardware, 1998-02-27][S8b] |
| Pentium II 300 | 300 | Forsaken playable demo | 640 | 117.4 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6b] |
| Pentium II 300 | 300 | Forsaken playable demo, vsync off | 800 | 90.3 | 64 MB; board and OS not stated | Creative 3D Blaster V2 12 MB; D3D 4.10.01.0052-RC1, WinGlide 2.5 | not stated | [S8: Tom's Hardware, 1998-02-27][S8b] |
| Pentium II 300 | 300 | Forsaken playable demo | 800 | 90.2 | not stated | Diamond Monster 3D II; driver not stated | not stated | [S6: Tom's Hardware, 1998-02-04][S6b] |
| Celeron 300 (66) | 300 | ForsakenMark, Direct3D | 640 | 128.3 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Pentium II 300 (66) | 300 | ForsakenMark, Direct3D | 640 | 147.7 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| K6-2 333 (95 MHz bus) | 333 | Forsaken Nuke demo (DX6 v5.1); the "with 3DNow!" row | 800 | 90.37 | MSI MS-5169 (Aladdin V); 64 MB PC100; OS not stated | Monster 3D II 12 MB, memory 93 MHz; driver not stated | not stated | [S22: AnandTech, 1998-05-27][S22] |
| Pentium II 333 (83) | 333 | Forsaken Nuke demo (DX6 v5.1) | 800 | 93.86 | Shuttle HOT-641 (BX); RAM and OS not stated | Monster 3D II 12 MB, memory 93 MHz; driver not stated | not stated | [S22: AnandTech, 1998-05-27][S22] |
| K6-III+ 400 (ATZ) | 400 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 139.84 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 400 (Deschutes) | 400 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 145.55 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Pentium II 400 (100) | 400 | Forsaken Nuke demo (DX6 v5.1) | 800 | 95.09 | Shuttle HOT-641 (BX); RAM and OS not stated | Monster 3D II 12 MB, memory 93 MHz; driver not stated | not stated | [S22: AnandTech, 1998-05-27][S22] |
| Pentium II 400 (100) | 400 | ForsakenMark, Direct3D | 640 | 155.2 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Pentium III 500 (Katmai) | 500 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 148.19 | AOpen AX6BC (440BX); 128 MB; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-2 550 (AGR) | 550 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 138.47 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-2+ 550 (ACZ) | 550 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 143.62 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| K6-III+ 550 (ATZ) | 550 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 145.51 | DFI K6XV3+/66 (VIA MVP3), BIOS defaults; 128 MB PC133; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Tualatin 1400 | 1400 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 640 | 149.11 | AOpen MX3S-T (815E); 128 MB [I]; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |
| Tualatin 1400 | 1400 | Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile | 800 | 93.44 | AOpen MX3S-T (815E); 128 MB [I]; Win98 SE, DX7 | STB 12 MB, 90 MHz; V2-1000 (WinGlide 2.56.00.0459, D3D 4.11.01.1151 beta) | not stated | [S2: Phil's Computer Lab, 2014-07, modern][S2] |

### Turok

Turok is not in the library. There is no fair target: the nearest rows are a Cyrix 6x86MX PR200, which is a different core, and Pentium MMX 200s.

| CPU | MHz | test | res | fps | board, RAM, OS | Voodoo 2, driver | sound | source |
|---|---|---|---|---|---|---|---|---|
| Cyrix 6x86MX PR200 | 150 or 166 [I] | Turok TMARK, Direct3D | 640 | 32.4 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; D3D 4.10.01.0031-Beta | not stated | [S7: Tom's Hardware, 1998-02-01][S7a] |
| Cyrix 6x86MX PR200 | 150 or 166 [I] | Turok TMARK, Direct3D | 800 | 31.6 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; D3D 4.10.01.0031-Beta | not stated | [S7: Tom's Hardware, 1998-02-01][S7a] |
| Cyrix 6x86MX PR200 | 150 or 166 [I] | Turok TMARK, Glide | not stated | 41.3 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7a] |
| Pentium MMX 200 | 200 | Turok TMARK, Direct3D | 640 | 49.1 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; D3D 4.10.01.0031-Beta | not stated | [S7: Tom's Hardware, 1998-02-01][S7a] |
| Pentium MMX 200 | 200 | Turok TMARK, Direct3D | 800 | 43.7 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; D3D 4.10.01.0031-Beta | not stated | [S7: Tom's Hardware, 1998-02-01][S7a] |
| Pentium MMX 200 | 200 | Turok TMARK, Glide | not stated | 64.6 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7a] |
| Pentium MMX 200 | 200 | Turok playable demo, API not stated, vsync off | 640 | 66.8 | 64 MB; board and OS not stated | Creative 3D Blaster V2 12 MB; D3D 4.10.01.0052-RC1, WinGlide 2.5 | not stated | [S8: Tom's Hardware, 1998-02-27][S8c] |
| Pentium MMX 200 | 200 | Turok, Direct3D | 640 | 32.9 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Creative 12 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Turok, Direct3D | 640 | 32.7 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Creative 8 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Turok, Direct3D | 640 | 33.2 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Diamond Monster 3D 2, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Turok, Direct3D | 800 | 32.7 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Creative 12 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Turok, Direct3D | 800 | 32.6 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Creative 8 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Turok, Direct3D | 800 | 32.4 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Diamond Monster 3D 2, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Turok, Glide | not stated | 46.2 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Creative 12 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Turok, Glide | not stated | 46.0 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Creative 8 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium MMX 200 | 200 | Turok, Glide | not stated | 45.7 | Asus P55T2P4 (Intel 430HX [I]); 64 MB EDO; OS not stated | Diamond Monster 3D 2, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| K6 233 | 233 | Turok TMARK, Direct3D | 640 | 44.1 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; D3D 4.10.01.0031-Beta | not stated | [S7: Tom's Hardware, 1998-02-01][S7a] |
| K6 233 | 233 | Turok TMARK, Direct3D | 800 | 40.7 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; D3D 4.10.01.0031-Beta | not stated | [S7: Tom's Hardware, 1998-02-01][S7a] |
| K6 233 | 233 | Turok TMARK, Glide | not stated | 63.5 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7a] |
| Pentium II 233 (66) | 233 | Turok TMark, Direct3D | 800 | 57.8 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Pentium II 233 | 233 | Turok | 640 | 55.7 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| K6 266 | 266 | Turok | 640 | 41.1 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| Celeron 266 | 266 | Turok TMark, Direct3D | 640 | 67 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11b] |
| Celeron 266 | 266 | Turok TMark, Direct3D | 800 | 56 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11b] |
| Celeron 266 (66) | 266 | Turok TMark, Direct3D | 800 | 54.8 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Pentium II 266 (66) | 266 | Turok TMark, Direct3D | 800 | 59.7 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Celeron 266 | 266 | Turok TMark, Glide | 640 | 93 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11b] |
| Celeron 266 | 266 | Turok | 640 | 50.9 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| Pentium II 266 | 266 | Turok | 640 | 59.5 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| K6 300 (100) | 300 | Turok TMark, Direct3D | 800 | 53.8 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| K6 300 (66) | 300 | Turok TMark, Direct3D | 800 | 50.7 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| K6-2 300 (100) | 300 | Turok TMark, Direct3D | 800 | 55.2 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| K6 300 | 300 | Turok | 640 | 45.0 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| K6-2 300 | 300 | Turok | 640 | 46.2 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| Pentium II 300 | 300 | Turok TMARK, Direct3D | 640 | 77.5 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; D3D 4.10.01.0031-Beta | not stated | [S7: Tom's Hardware, 1998-02-01][S7a] |
| Pentium II 300 | 300 | Turok TMARK, Direct3D | 800 | 54.1 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; D3D 4.10.01.0031-Beta | not stated | [S7: Tom's Hardware, 1998-02-01][S7a] |
| Pentium II 300 | 300 | Turok TMARK, Glide | not stated | 84.7 | not stated | Monster 3D II 8 MB final beta, memory 83 MHz; WinGlide 2.5 | not stated | [S7: Tom's Hardware, 1998-02-01][S7a] |
| Celeron 300 (66) | 300 | Turok TMark, Direct3D | 800 | 56.5 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Pentium II 300 (66) | 300 | Turok TMark, Direct3D | 800 | 60.9 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Pentium II 300 | 300 | Turok playable demo, API not stated, vsync off | 640 | 91.7 | 64 MB; board and OS not stated | Creative 3D Blaster V2 12 MB; D3D 4.10.01.0052-RC1, WinGlide 2.5 | not stated | [S8: Tom's Hardware, 1998-02-27][S8c] |
| Celeron 300 | 300 | Turok | 640 | 53.8 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| Pentium II 300 | 300 | Turok | 640 | 62.1 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| Pentium II 333 | 333 | Turok, Glide | not stated | 127.2 | Asus P2L97; 96 MB SDRAM; OS not stated | Creative 12 MB, 90 MHz; driver not stated | not stated | [S27: GameStar 06/1998][S27] |
| Pentium II 350 | 350 | Turok | 640 | 67.8 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |
| Pentium II 400 | 400 | Turok TMark, Direct3D | 640 | 91 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11b] |
| Pentium II 400 | 400 | Turok TMark, Direct3D | 800 | 63 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11b] |
| Pentium II 400 (100) | 400 | Turok TMark, Direct3D | 800 | 62.5 | not stated | Voodoo 2, single; driver not stated | not stated | [S9: Tom's Hardware, 1998-05-28][S9b] |
| Pentium II 400 | 400 | Turok TMark, Glide | 640 | 94 | not stated | Voodoo 2 12 MB, single; driver not stated | not stated | [S11: Tom's Hardware, 1998-08-18][S11b] |
| Pentium II 400 | 400 | Turok | 640 | 71.9 | not stated (three boards, same peripherals) | Diamond Monster 3D II; driver not stated | not stated | [S28: GameStar 09/1998][S28] |

### Heretic II

Heretic II is not in the library. Every row is on a CPU of 333 MHz or more: ceilings.

| CPU | MHz | test | res | fps | board, RAM, OS | Voodoo 2, driver | sound | source |
|---|---|---|---|---|---|---|---|---|
| Celeron 333 | 333 | Heretic II, `BENCH1.HD2`, `timedemo 1` | 640 | 53.5 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| Celeron 333 | 333 | Heretic II, `BENCH1.HD2`, `timedemo 1` | 800 | 47.8 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| K6-2 400 | 400 | Heretic II, `BENCH1.HD2`, `timedemo 1` | 640 | 46.9 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| K6-2 400 | 400 | Heretic II, `BENCH1.HD2`, `timedemo 1` | 800 | 39.8 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| Pentium II 450 | 450 | Heretic II, `BENCH1.HD2`, `timedemo 1` | 640 | 65.5 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |
| Pentium II 450 | 450 | Heretic II, `BENCH1.HD2`, `timedemo 1` | 800 | 50.9 | board and OS not stated; 64 MB | single, card not named; driver not stated | not stated | [S29: GameStar 05/1999][S29] |

### Quake III Arena

Quake III is not on `.243`; the gate's operator list keeps it off. The rows are modern, all on a Pentium III 1.1 GHz.

| CPU | MHz | test | res | fps | board, RAM, OS | Voodoo 2, driver | sound | source |
|---|---|---|---|---|---|---|---|---|
| Pentium III 1.1 GHz | 1100 | Quake III, demo not named, vsync off | 512 | 69.4 | AOpen AX6BC; 2x128 MB PC133 CL2; Win98 SE, DX9 | single; latest 3dfx reference drivers | not stated | [S32: Phil's Computer Lab, undated, modern][S32] |
| Pentium III 1.1 GHz | 1100 | Quake III, demo not named, vsync off | 640 | 50.00 | AOpen AX6BC; 2x128 MB PC133 CL2; Win98 SE, DX9 | single; latest 3dfx reference drivers | not stated | [S32: Phil's Computer Lab, undated, modern][S32] |
| Pentium III 1.1 GHz | 1100 | Quake III, demo not named, vsync off | 800 | 32.10 | AOpen AX6BC; 2x128 MB PC133 CL2; Win98 SE, DX9 | single; latest 3dfx reference drivers | not stated | [S32: Phil's Computer Lab, undated, modern][S32] |

### QuakeWorld

No QuakeWorld client is staged in `Quake1`. Both rows are on a Pentium II.

| CPU | MHz | test | res | fps | board, RAM, OS | Voodoo 2, driver | sound | source |
|---|---|---|---|---|---|---|---|---|
| Pentium II 233 (the 400, clocked down) | 233 | QuakeWorld GL, `overkill` demo, vsync off | 640 | 35.0 | board not stated; 256 MB; Win98 | STB Black Magic 12 MB; 4.10.01.0180-2.17 | not stated (PCI sound card fitted) | [S15: Blue's News, undated, likely 1999-02][S15] |
| Pentium II 400 | 400 | QuakeWorld GL, `overkill` demo, vsync off | 640 | 60.1 | board not stated; 256 MB; Win98 | STB Black Magic 12 MB; 4.10.01.0180-2.17 | not stated (PCI sound card fitted) | [S15: Blue's News, undated, likely 1999-02][S15] |

## Glide titles on `.243` with no published Voodoo 2 number

No 1998-99 Voodoo 2 frame rate was found for these titles (Appendix B). For each one, the only comparison is ours against 3dfx's kit on the box.

- "VM" means verified in the Win98 build VM (W98BUILD) on 2026-12-15, not on `.243`.
- "Needs its disc" means the launcher mounts an image with DAEMON Tools 3.47, which `.243` does not have. [I] So its disc check will fail there.
- "Direct3D HAL" means 3dfx's DirectX 7 driver, `3DFX32V2.DLL`, which does not load Glide.

| title | what draws on `.243` | state on `.243` |
|---|---|---|
| Carmageddon2 | `CARMA2_HW.EXE` over the kit's Glide 2 | runs (2026-10-03) |
| DieByTheSword | `WINDIE.EXE -3dfx -nocd`, `rl3dfx.dll` over Glide 2 | runs (2026-10-03) |
| DOS-GTA | the DOS Glide overlay `GLIDE2X.OVL`. DOS Glide is outside this lane | deployed, untested |
| DOS-TombRaider | the DOS software renderer only: the staged tree dropped the 3dfx exe | not a Glide title on this box |
| DungeonKeeperGold | `keepd3d.exe`, Direct3D HAL | VM |
| HexenII | `GLH2.EXE`, MiniGL 1.48 over Glide 2 | verified; timed with the kit only (`glh148_1221`) |
| JediKnightDF2 | `JK.EXE`, Direct3D HAL | VM |
| JediKnightMotS | `JKM.EXE`, Direct3D HAL | VM |
| Kingpin | its `3dfxgl.dll` (MiniGL 1.48) over Glide 2 [I] | VM; needs its disc; the gate says `marginal` (165 MHz against a 166 MHz floor) |
| MidtownMadness | `midtown.exe`, Direct3D HAL | VM; needs its disc |
| Motorhead | `motor.exe` over Glide 2 | VM; needs its disc |
| NeedForSpeed2SE | `NFS2SEA.EXE` over Glide 2 | VM; needs its disc |
| NeedForSpeed3 | `nfs3.exe`. The tree has `VOODOO2A.DLL` (Glide 2), and the library note names the Modern Patch's Glide 3 "thrash" driver. Which one `nfs3.ini` picks was not checked | VM |
| PODGold | `WPOD3DFX.EXE` over Glide 2 | VM; needs its disc |
| Quake2Complete | the mission packs, MiniGL 1.48 over Glide 2 | runs; the base-game Quake II rows do not cover the packs |
| RainbowSix | `RainbowSix.exe`, Direct3D HAL. The game has no Glide path at all | VM |
| ReVolt | `revolt.exe -device 1`, Direct3D HAL | VM; needs its disc |
| RogueSquadron | `Rogue Squadron.EXE` over Glide 2 | runs (2026-10-03) |
| Starsiege | `Starsiege.exe` on Glide (which version was not checked) | VM; its missions need the disc |
| ThiefGold | `THIEF.EXE`, Direct3D HAL | VM |
| TombRaider2 | `Tomb2.exe`, Direct3D HAL | VM |
| TombRaider3 | `tomb3.exe`, Direct3D HAL | VM |
| WCProphecy | `PROPHECY.EXE`, `GL_00002.DLL` over Glide 2 | runs (2026-10-03) |

Descent 3 is a Glide title in the library, but it is not on `.243` (operator override: not wanted there).

## What to bench next on `.243`

This list holds only titles that are on `.243` and have a fair published target. Every item waits for `.243` to come back.

For every batch:

- Use one clean boot (`scripts/fleet/safe-reboot.py`), interleave the arms, and run each arm at least twice, as ab1220 did.
- Hold autodeploy for the batch with `python3 scripts/fleet/deployhold.py hold 192.168.1.243 <minutes> "<why>"`, and release it afterwards, as `voodoo2/plans/glq148_1221.sh` does.
- Stop `RETRO_CHAT.EXE`, and check that `MaxPhysPage=4000` is still in `SYSTEM.INI`.
- Check the md5 of the Glide each arm used. The kit's `glide2x` is `33688d39`. Ours is `cff8df2d`, which was `voodoo-cleanroom/voodoo2/out/glide2x_v2.dll` when this was written.

1. **Quake II, sound off, at 512x384 and 800x600.** The targets are [S2] P166 26.5 and 26.7, and [S3] P-166 26.2 and 25.5. Add one 640x480 pair with 8-bit textures off, to match Phil's settings exactly. Put the cells in a plan file and run them with `v2batch.py`, as `voodoo2/plans/ab1220.json` does. One cell, for the kit:
   ```
   python3 voodoo-cleanroom/voodoo2/v2run.py --host 192.168.1.243 --game-dir 'E:\GAMES\Quake2Win9x' \
     --gl-driver 3dfxgl --dll3 keep --dll stock --mode 512x384 --demo demo1 --cvar s_initsound=0 --label s2_512
   ```
   - Our arm uses `--dll` with our `glide2x_v2.dll` (the plans give the path relative to `voodoo-cleanroom/voodoo2/`, as `out/glide2x_v2.dll`).
   - Then repeat with `--mode 800x600`.
   - For the 640x480 pair, add `--pin gl_ext_palettedtexture=0`. `--pin` sets a renderer cvar through `baseq2\config.cfg` and puts the file back after the run.
2. **GLQuake without sound.** The target is [S2] P166 60.5 (512x384: 61.8; 800x600: 57.9). For the kit arm:
   ```
   python3 scripts/benchmarks/glquake_win9x_bench.py --host 192.168.1.243 --basedir 'E:\GAMES\Quake1' \
     --matrix '640x480:demo1;512x384:demo1;800x600:demo1' --runs 2 --game-args='-nosound -nocdaudio' \
     --expect-renderer '3Dfx Interactive Voodoo^2(tm)'
   ```
   - Our arm adds `--stage GLIDE2X.DLL=voodoo-cleanroom/voodoo2/out/glide2x_v2.dll`. The runner puts the file beside `GLQUAKE.EXE` and restores the original afterwards.
   - Vsync is the one setting this cannot match yet: the runner has no option for an environment variable, so it cannot set `FX_GLIDE_SWAPINTERVAL=0`. Record that with the result.
3. **Unreal Gold, `timedemo 1`, cycle #2, 640x480x16 Glide, default detail.** The target is [S2] P166 17.06 (512x384: 17.78; 800x600: 15.97).
   - The runner is `voodoo2/ue1run.py` (2026-12-24). It runs each figure with sound off and on, for 3dfx's kit and for ours, and puts `System` back itself (`voodoo2/README.md`). The whole ABBA set is one plan:
   ```
   python3 voodoo-cleanroom/voodoo2/v2batch.py --host 192.168.1.243 --plan voodoo-cleanroom/voodoo2/plans/ue1p1224.json
   ```
   - First copy our build into `voodoo2/out/`, which is not tracked. The plan's `why` gives the `cp` line, and its md5 pin refuses any other file.
   - The plan is 640x480 only. For 512x384 or 800x600, pass `--res` to single `ue1run.py` runs.
4. **Incoming game index, without sound.** The target is [S2] P166 23.02.
   - This only works after DAEMON Tools 3.47 is installed on `.243`, because the launcher needs it.
   - Run `incoming.exe -gameindex -secondary -screenmode -nosound` in `E:\GAMES\Incoming`, after the launcher's mount and CD-drive steps, and read `fps.txt`. [I: the switches come from the strings in the retail exe; its game index has never been run.]
   - One arm is enough: no Glide is involved. The run calibrates the box against Phil's P166.

The list leaves out SiN, Half-Life, Turok 2, Shogo and Unreal Tournament 436, which have no fair target, and Forsaken, which is not staged.

## Appendix A: dropped rows

None. Every row the research found was checked against its source and kept, either confirmed or corrected. Anything left out never became a row; Appendix B lists it as a dead end.

## Appendix B: dead ends

**Sources that could not be read, or only in part**

- vogons.org answered 403, refused connections or timed out on every thread. Only the Wayback copy of thread 68570 was read ([S5]). An image in a Voodoo 2 SLI Half-Life thread there is gone.
- bluesnews.com answered 403; its Wayback copies worked ([S14], [S15]).
- web.archive.org refused the fetch tool, so Wayback pages were read with curl. The Wayback CDX API was unreliable and takes no wildcards in the middle of a URL. archive.ph wants a CAPTCHA.
- AnandTech's live site redirects to its forums, so its pages were read through Wayback (`2016id_` / `2016im_`, with retries). `images.anandtech.com` is gone, so the chart GIFs were decoded from Wayback and their labels read from the pixels with Pillow (no OCR tool was installed). The at-web1 mirror timed out. `show/272`, `show/254`, `show/201` and `show/178` were not read. `print/200` and `show/200/2` (a Pentium MMX 233 Quake II page) redirect.
- Tom's Hardware's current pages carry the charts as images only, with no driver, RAM or sound details. `img.tomshardware.com` is gone; the charts are on `cdn.mos.cms.futurecdn.net`, and a URL without its slug is a 404. The September 1998 review ([S12]) was read only in part: page 85-5 was empty, and the setup text says Pentium II 400, 128 MB, DX6, Quake II 3.17, the SiN demo and 85 Hz. The text of `,55-3` was navigation only. The ForsakenMark Pentium II 400 chart (`dL3biF87Vvigifz5STb6g3.gif`) is a 404. Of `3dnow,109-3` (1999-06-14) only the setup was read.
- GameSpot's "Voodoo 2 Motion Sickness" hit Cloudflare, and its Wayback copy was empty. A search snippet ("96.2 ... PII 266 pre-alpha drivers") was not used.
- Phil's PDF ([S2]) was read with pdftotext. Its RAM and boards appear only in photos.
- PCGH had no Voodoo 2, and its Sonderheft PDF was 0 bytes. hardforum and hothardware answered 403, digitec/galaxus timed out, and evl.uic.edu was a 404.
- Brian Hook's .plan was not found.

**Sources read with no usable Voodoo 2 row**

- Tom's Hardware: "CPU Performance from Socket 7 to Slot 1" (`,63`) has only Quake II and Incoming. The search that read it was after other titles, so its rows were not extracted. "CPU Performance Overview Q1/1999" and `,97-7` used a TNT, not a Voodoo 2. On `nvidia,87-4`, the Shogo demo had no benchmark mode and Half-Life could not be benchmarked yet. The `87-9` chart was unreadable. The first chart on the K6-2 article's page 3 gives percentages only (Quake II Massive1 87 %, Incoming 25 %, Forsaken 14 %, Turok 3 %).
- AnandTech `print/200` (JPG charts), `print/332`, `/333` and `/402` had no usable Voodoo 2 rows. `print/190` has no Unreal timedemo. Its single-card rows are Quake II and Forsaken at 800x600 only. Its Turok rows are SLI only (TMark, 640x480: K6-2 333 with 3DNow! 81.4, Pentium II 300 113.9, Pentium II 333 129.5, Pentium II 400 154.8), so they were not kept.
- AnandTech's April 1999 Super7 review has no K6 266 640x480 Shogo chart, and its scaling charts carry no values. The Voodoo3 review's 1024x768 Shogo charts show SLI only, and it has no Celeron 266 640x480 chart. No AnandTech 1024x768 chart has a single Voodoo 2.
- AnandTech's Super7 "K6-2 300, 800x600, demo1" slot links a Forsaken chart, and `quake2-8x6-k62300.gif` is a 404. So that cell could not be read.
- GameStar 04/99 used a TNT. Its 05/99 and 07/99 chip articles are Voodoo3/TNT2. The 01/99 PDF lacks its benchmark pages. The 06/98 "Voodoo 2 zu Voodoo 1" table gives percentages only (P166: +26 %), and the issue mentions Hexen II only in words. In the 09/98 issue the Pentium II 333 Turok row is misprinted ("PII/233 55,7"), so it was skipped. Its bracketed software-renderer and DOS Quake figures are not Voodoo 2 numbers.
- Phil's other pages have no Voodoo 2 frame rates. His drivers page lists `voodoo2-30202.exe`, which is 3.02.02. His K6 PDF used a Voodoo 3. thandor's `benchmark/40` is software Quake II only. Fabien Sanglard's part 8 (Quake II on Voodoo 2 SLI) is not published, and his `quake.exe` rows are ambiguous.
- vintage3d.org's page is a Voodoo Rush review. The "Benchmarks PVR" sheet has no Voodoo 2. Column 30 of the benchmark sheet ([S33]: Monster 3D II 12 MB, Quake II 3.14 demo, 58.4 / 46.3) names no CPU, board or OS, so it was not kept. That sheet's P166 on a 430HX had only an ET6000. dosreloaded thread 2123 is a K5 with a Voodoo 1. The 35 fps in a Banshee thread is a Voodoo 1.
- An oocities page on a Pentium Pro 200 (Creative V2 12 MB, Quake II 3.14, "3Dfx Gold Drivers (RC3)", sound disabled) has its values only in images. Its text says the rate "never drops below about 34".
- On Usenet, "mid 70's" (trent) and "about 53" (Kennedy) are too vague to keep.
- Reddit, hw-museum, nerdlypleasures, dosdays, 3dcenter, computerbase and hardwareluxx gave nothing usable.

**Titles with no period Voodoo 2 number**

- No 1998-99 single Voodoo 2 frame rate was found for Hexen II, Kingpin, Descent 3, Quake III Test, Motorhead, Need for Speed III, Tomb Raider II and III, Carmageddon 2, Rogue Squadron, Starsiege, Thief, Die by the Sword, Re-Volt, POD, Midtown Madness, Rainbow Six, or Jedi Knight and Mysteries of the Sith. Nothing was found for the other Glide titles on `.243` either.
- Half-Life has no 1998-99 Voodoo 2 gameplay figure. 3Fingers' Blowout demo needs Half-Life 1.0.0.5 or older. Only thandor's modern `timerefresh` rows exist.
- None of the 1998 magazine reviews read (Tom's Hardware, AnandTech, GameStar, PC User) tested a Pentium 166 without MMX. Only Phil's 2014 PDF and soldcentralfl.com did.

## Appendix C: sources

- **S1.** "3dfx Voodoo2 Support Guide & FAQ", Tony Tamasi (3dfx), Usenet `3dfx.products.voodoo2`, 1998-02-27. Vendor figures for a single 12 MB board at 640x480; RAM, board and OS not stated. The guide's tips say to turn off sound (tip 8) and vsync (tip 1); whether its own figures used them is not stated. The FAQ also quotes a user report (a Micron Millennia P200MMX, 80 MB EDO, two Creative 12 MB boards in SLI). [S1]
- **S2.** "Voodoo 2 Processor Scaling Project" (PDF), Phil's Computer Lab, July 2014 (modern). An STB Voodoo 2 12 MB at 90 MHz (set with Voodoo 2 Tweaker), V-sync off; 3dfx's "V2-1000" drivers (WinGlide 2.56.00.0459, Glide3 3.03.00.0670, D3D 4.11.01.1151 beta); Windows 98 SE, DirectX 7, a GeForce MX 440 for 2D; 128 MB Infineon PC133 CAS 3 (seen in photos). Socket 7 CPUs ran on a DFI K6XV3+/66 (VIA MVP3) at BIOS defaults with conservative memory timings, Slot 1 CPUs on an AOpen AX6BC (440BX), and Tualatins on an AOpen MX3S-T (815E). Tests: Quake II 3.06 `timedemo 1` + `map demo1.dm2` with defaults and 8-bit textures off; GLQuake `+timedemo demo1 -nosound -nocdaudio`; Unreal 2.26 `timedemo 1`, cycle #2, defaults, Glide 16-bit; Incoming demo 1.0 `gameindex.exe -secondary -screenmode -nosound`; Forsaken 1.01, Nuke demo, "3DfxVoodoo2" profile. The PDF never mentions 3DNow!. [S2]
- **S3.** "Comparison Frame rates in Quake 2", Robert Osorio ("Flying Penguin"), soldcentralfl.com, last updated 2000-03-22. Quake II 3.14 or later, `DEMOMAP DEMO1.DM2`, TEST 2 (3Dfx OpenGL mode), viewsize 100, Vsync off, sound handler off; MiniGL not stated. Reader-submitted systems, one per row. [S3]
- **S4.** "Comparison of Frame-rates in WinQuake and GLQuake", Robert Osorio, soldcentralfl.com, last updated 1999-01-28. WinQuake 1.09, GLQuake 0.97, "3Dfx Glide Drivers v2.43", `TIMEDEMO DEMO2`, viewsize 110, 60 Hz. TEST 4 ("Ultimate FPS") turns Vsync off for the Voodoo 2, which the page equates with `FX_GLIDE_SWAPINTERVAL=0` and `SST_SWAP_EN_WAIT_ON_VSYNC=0`. The multi-resolution table's text says "same as Test 3" but names Test 4's settings. [S4]
- **S5.** "Quake 2 on Pentium MMX + Voodoo 2 8MB", Vogons, 2019-08-12 (modern), read from Wayback. [S5]
- **S6.** "The Influence of CPU on Voodoo 2 Performance", Thomas Pabst, Tom's Hardware, 1998-02-04. A Diamond Monster 3D II, single; driver, RAM and sound not stated. Pages: Incoming [S6a], Forsaken [S6b], Quake II [S6c], GLQuake [S6d].
- **S7.** "Diamond Monster 3D II - More Than a Worthy Successor", Thomas Pabst, Tom's Hardware, 1998-02-01. Monster 3D II 8 MB final beta, memory at 83 MHz; WinGlide 2.5 and D3D 4.10.01.0031-Beta; "Don't Synch to Refresh Rate". Sound not stated. Pages: Turok [S7a], GLQuake and Quake II [S7b].
- **S8.** "Creative Labs 3D Blaster Voodoo2", Tom's Hardware, 1998-02-27. 3D Blaster V2 12 MB (reference design), single; 64 MB; D3D 4.10.01.0052-RC1, WinGlide 2.5; vsync off. Sound not stated. Pages: Incoming [S8a], Forsaken [S8b], Turok [S8c], Quake II [S8d].
- **S9.** "AMD's New K6-2 Processor", Tom's Hardware, 1998-05-28. A 3Dfx Voodoo 2, board and memory not stated, single, 640x480 unless noted. Pages: Quake II [S9a]; Incoming, Forsaken and Turok [S9b].
- **S10.** "Graphic Chips Review April 98", Thomas Pabst, Tom's Hardware, 1998-04-27. Creative 3D Blaster V2 PCI. [S10]
- **S11.** "New 3D Chips - Banshee, G200, RIVA TNT And Savage3D", Tom's Hardware, 1998-08-18. A 3Dfx Voodoo 2 12 MB, single. Pages: SiN [S11a], Turok [S11b], Incoming [S11c], Forsaken [S11d], Quake II demo1 [S11e], Quake II massive1 [S11f]. The SiN charts are `wu2MTKPSpLygCPGX5XP8gY.gif` (Pentium II 400) and `brTngaz8MjorFaNisrLZod.gif` (Celeron 266).
- **S12.** "Voodoo2 Accelerator Review September 1998", Tom's Hardware, 1998-09-02. Pentium II 400, 128 MB, Windows 95 OSR2.1, DX6. [S12]
- **S13.** "NVIDIA vs. 3Dfx - TNT vs. the Voodoos", Tom's Hardware, 1998-10-07. Voodoo 2 single, driver 4.10.01.0180-2.17, 128 MB PC100, Windows 98, 85 Hz. [S13]
- **S14.** "TNT / Voodoo2 Quake & Quake II Benchmarks", Blue's News, 1998-08-12, read from Wayback. Pentium II 400, Canopus Pure3D II 12 MB at 90 MHz, 256 MB, the latest 3Dfx reference drivers (DX5) with no tweaks, Windows 98, V-Sync off, 16-bit textures off. An A3D sound card is fitted; the sound setting is not stated. [S14]
- **S15.** "Benchmarks, Current Results", Blue's News, undated (the page shows "What's New: February 18" [I: 1999]), read from Wayback. STB Black Magic 12 MB, 256 MB, 3Dfx reference drivers 4.10.01.0180-2.17, V-Sync off, 16-bit textures off, Windows 98. A PCI sound card is fitted; the sound setting is not stated. The "PII-233" is the PII-400 clocked down. [S15]
- **S16.** `crusher.txt`, the readme of the crusher.dm2 demo, Brett "3 Fingers" Jacobs, 1998-07-15. [S16]
- **S17.** "Voodoo II 8MB vs. 12MB", 3 Fingers, voodooextreme.com, 1998-04-28, read from Wayback. [S17]
- **S18.** "Overclocking your Voodoo2", Dan "Tweak Monkey" Kennedy, Tweak3D.net, 1999-04-20, read from Wayback. Its test system 1 is undated; its system 2 says 12-31-98. [S18]
- **S19.** "Quake 2 fps with Voodoo 2", Usenet `3dfx.products.voodoo2`, 1998-04-25. Three user posts. [S19]
- **S20.** "Voodoo 2 in my computer?", Usenet `alt.games.quake2`, 1998-10-19. Two user posts. Part of one poster's setup comes from his follow-up of 1998-10-20. [S20]
- **S21.** "Quake 2 and Voodoo Banshee...any good?", Usenet `3dfx.games.glquake`, 1998-09-30. One user post. [S21]
- **S22.** "AMD K6-2 Processor Review", Anand Lal Shimpi, AnandTech, 1998-05-27, read from Wayback. [S22]
- **S23.** "October 1998 Super7 3D Video Accelerator Comparison", AnandTech, 1998-10-25, read from Wayback. Chart labels were read from the GIF pixels. Charts: `https://web.archive.org/web/2024im_/http://images.anandtech.com/old/video/october98-super7video/graphs/<name>.gif`. [S23]
- **S24.** "October '98 Video Accelerator Comparison", AnandTech, 1998-10-12, read from Wayback. [S24]
- **S25.** Super7 video accelerator comparison, AnandTech, 1999-04-10, read from Wayback. [S25]
- **S26.** "3dfx Voodoo3", AnandTech, 1999-04-03, read from Wayback. [S26]
- **S27.** "Der Voodoo 2: Hit oder Hype?", GameStar, June 1998. Charts on p.201, test systems on p.194. [S27]
- **S28.** GameStar, September 1998, CPU feature. The chart is on p.183; the p.177 text says "Seite 182". [S28]
- **S29.** "Die wichtigsten Spiele-Benchmarks", GameStar, May 1999, p.225. [S29]
- **S30.** "3D graphics cards: the details", Julian Schoffel, PC User (Australia), July 1998. Quake II was run with high-quality sound on. [S30]
- **S31.** thandor.net benchmark pages, undated (modern): Unreal [S31a], Half-Life [S31b].
- **S32.** "3dfx Voodoo shootout project", Phil's Computer Lab, undated (modern). [S32]
- **S33.** "The very big benchmark table (dos + w9x)", a public Google Sheet that credits facebook.com/mylittleretrocomputerworld, undated; its date rows (1998.05, 1998.06) give the hardware's era. [S33]
- **S34.** "Building a Quake PC: GLQuake", Fabien Sanglard, 2026-01-14 (modern). [S34]

[S1]: https://groups.google.com/g/3dfx.products.voodoo2/c/5BFm3u-je6U
[S2]: https://www.philscomputerlab.com/uploads/3/7/2/3/37231621/phils_voodoo_2_processor_scaling_project.pdf
[S3]: https://www.soldcentralfl.com/quakecoop/compare2.htm
[S4]: https://www.soldcentralfl.com/quakecoop/compare1.htm
[S5]: https://web.archive.org/web/20240609175220/https://www.vogons.org/viewtopic.php?t=68570
[S6a]: https://www.tomshardware.com/reviews/influence-cpu-voodoo,55.html
[S6b]: https://www.tomshardware.com/reviews/influence-cpu-voodoo,55-2.html
[S6c]: https://www.tomshardware.com/reviews/influence-cpu-voodoo,55-3.html
[S6d]: https://www.tomshardware.com/reviews/influence-cpu-voodoo,55-4.html
[S7a]: https://www.tomshardware.com/reviews/diamond-monster-3d-ii,52-4.html
[S7b]: https://www.tomshardware.com/reviews/diamond-monster-3d-ii,52-5.html
[S8a]: https://www.tomshardware.com/reviews/creative-labs-3d-blaster-voodoo2,59-2.html
[S8b]: https://www.tomshardware.com/reviews/creative-labs-3d-blaster-voodoo2,59-3.html
[S8c]: https://www.tomshardware.com/reviews/creative-labs-3d-blaster-voodoo2,59-4.html
[S8d]: https://www.tomshardware.com/reviews/creative-labs-3d-blaster-voodoo2,59-5.html
[S9a]: https://www.tomshardware.com/reviews/amd,68-3.html
[S9b]: https://www.tomshardware.com/reviews/amd,68-4.html
[S10]: https://www.tomshardware.com/reviews/graphic-chips-review-april-98,64-5.html
[S11a]: https://www.tomshardware.com/reviews/3d-chips,83-10.html
[S11b]: https://www.tomshardware.com/reviews/3d-chips,83-5.html
[S11c]: https://www.tomshardware.com/reviews/3d-chips,83-6.html
[S11d]: https://www.tomshardware.com/reviews/3d-chips,83-4.html
[S11e]: https://www.tomshardware.com/reviews/3d-chips,83-7.html
[S11f]: https://www.tomshardware.com/reviews/3d-chips,83-8.html
[S12]: https://www.tomshardware.com/reviews/voodoo,85-23.html
[S13]: https://www.tomshardware.com/reviews/nvidia,87-10.html
[S14]: https://web.archive.org/web/20020427230954/http://www.bluesnews.com:80/articles/3dbenchmarks2.html
[S15]: https://web.archive.org/web/20020427231124/http://www.bluesnews.com/benchmarks/
[S16]: https://www.quaddicted.com/files/idgames2/quake2/misc/crusher.txt
[S17]: https://web.archive.org/web/20010211121000/http://www.voodooextreme.com/3Fingers/stuff/v2_8vs12.htm
[S18]: https://web.archive.org/web/20010223174939/http://www.tweak3d.net/tweak/v2oc/
[S19]: https://groups.google.com/g/3dfx.products.voodoo2/c/584pvhIMVEw/m/jrLgHiQKcmgJ
[S20]: https://groups.google.com/g/alt.games.quake2/c/_4WkITvDi3U/m/0JHX_uv3uP8J
[S21]: https://groups.google.com/g/3dfx.games.glquake/c/mLBR1FqTpHY
[S22]: https://web.archive.org/web/2016id_/http://www.anandtech.com/print/160
[S23]: https://web.archive.org/web/20240903101600/https://www.anandtech.com/print/194
[S24]: https://web.archive.org/web/2024/https://www.anandtech.com/print/197/
[S25]: https://web.archive.org/web/2024/https://www.anandtech.com/print/277/
[S26]: https://web.archive.org/web/2024/https://www.anandtech.com/print/272/
[S27]: https://download.gamestar.de/public/33500/33589/06_1998_hwschwerpunkt.pdf
[S28]: https://download.gamestar.de/public/33400/33463/09_1998_hwschwerpunkt.pdf
[S29]: https://download.gamestar.de/public/33000/33091/05_1999_benchmarks.pdf
[S30]: https://discmaster.textfiles.com/file/36791/Image.iso/offline/archives/july_98/3drev1.htm?html=true
[S31a]: https://thandor.net/benchmark/2
[S31b]: https://thandor.net/benchmark/10
[S32]: https://www.philscomputerlab.com/3dfx-voodoo-shootout-project.html
[S33]: https://docs.google.com/spreadsheets/d/1eXksIjli6f0JetBpih-XuR7PJrAJry4GLwFq7x3MVZU
[S34]: https://fabiensanglard.net/quake_pc/glquake/
