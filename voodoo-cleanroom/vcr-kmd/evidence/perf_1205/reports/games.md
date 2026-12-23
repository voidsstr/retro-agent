# `.124` game test matrix and benchmark routes for all-chip Direct3D (perf_1205)

2026-12-05. Clean-room lane: `vcr-kmd` (miniport `vcrmp.sys`, display DLL `vcrdd.dll` with the DX7-level
Direct3D HAL), our h5 Glide and ICD 0.1.84, on the Voodoo 5 6000 (4x VSA-100) in `.124`.

This is a read-only report. Its sources are the repo, the local compatibility DB
(`python3 scripts/fleet/compat.py status --box .124` and `... matrix`) and the read-only share mount
`/mnt/retro-share`. No fleet box was contacted. Nothing was built, measured, deployed or changed. Every number
comes from the file named beside it. Anything else is marked *inferred*. The sibling reports in this folder
cover the D3D numbers and the build order (`perf.md`) and 3dfx's own all-chip D3D driver (`vendor.md`). This one
covers the games: which title can measure what, how, and at what quality.

| alias | path (relative to the repo root unless absolute) |
|---|---|
| `KMD` | `voodoo-cleanroom/vcr-kmd` |
| `EV` | `KMD/evidence` |
| `D3DPLAN` | `KMD/docs/d3d-plan.md` |
| `DES/Gnn` | `EV/d3dplan_1112/designs/Gnn.md` |
| `PRIOR` | `EV/d3dplan_1112/reports/games.md` (the 11-12 per-title D3D requirement report) |
| `ONBOX` | `EV/d3dplan_1112/onbox/README.md` (the 11-12 on-box D3D runs) |
| `SS2` | `EV/ss2_1204/INDEX.md` |
| `NOTES` | `EV/lan_20261205/NOTES.md` |
| `GT` | `EV/gametune_1001/README.md` |
| `PLAN` | `docs/v56k-benchmark-plan.md` |
| `SPEC` | `docs/specpicks-voodoo5-6000.md` |
| `BENCH` | `scripts/benchmarks` |
| `RES` | `scripts/benchmarks/results` |
| `LPT` | `scripts/fleet/lanparty_titles.json` |
| `LIB` | `/mnt/retro-share/Files/Games-Library` |
| `BTD` | `/mnt/retro-share/Files/Games/Benchmarks & Tech Demos` |
| `DSW` | `/mnt/retro-share/Files/Games/Demos & Shareware` |
| `WXP` | `/mnt/retro-share/Files/Games/Windows XP` |

---

## 0. What this means for all-chip D3D (10 lines)

1. **15 staged titles route to our D3D HAL on `.124`, and that HAL draws on one VSA-100 of four.** 13 of them reach at least their menu on our HAL; AvP and BF1942 are blocked before a device exists (`PRIOR:121-139`; `LPT` `d3d124` flags, lines 252-1443). Glide and OpenGL already run cfg 5. The D3D baseline writes `chipMask = ALL` and `sliCtrl = 0` before every draw, with a comment saying G51 must replace exactly those two writes (`KMD/include/vcr_3dseq.h:248-261`). The only way into SLI is Glide's `SLI_AA_REQUEST` escape (`KMD/display/vcrdd_escape.c:229-251`).
2. **Two titles are measurably fill-bound today, so four chips pay there first.** System Shock 2's fps follows the core clock: 0.891 for a clock ratio of 0.898, about 9.8 clocks per screen pixel (`SS2:36-39,53-55`). Jedi Knight runs as fast bilinear as point-sampled: 22.1 vs 22.3-22.9 fps at ~280 triangles a frame (`NOTES:163-166,191-192`). UT2003, UT2004 and Halo are transport-bound: 95 % of UT2003's frame is inside DrawPrimitive, with 18,586 HAL triangles a frame (`DES/G46.md:42-48`). For those three, G52/G48/G53/G49/G47 come first (`D3DPLAN:231-242`). SLI pays only where fill is still the limit (`DES/G51.md:203-218`).
3. **Per chip, the HAL fills at a fraction of Glide's rate on the same silicon.** Texture+Z is 0.236 vs 0.851 px/clk (3.6x), Z 0.360 vs 0.941, one texture 0.452 vs 0.938 (`SS2:75-81,123-128`). The likely cause is that the HAL renders into linear targets and Glide into tiled ones (`SS2:91-99,138-139`; `BS_LINEAR_STRIDE` at `vcr_3dseq.h:74-76`). The tiled-buffer lab would prove it (`vcrctl lab set <hex>`: 1 = Z tiled, 2 = colour, 3 = both; `fillrun.py --lab <hex>`, `EV/ss2_1204/tools/fillrun.py:3-16`). It lives only on the unmerged branch `origin/worktree-tiledlab` (bbc33b02) and has never run on silicon.
4. **G51 fixes chip count and buffer layout together** (`DES/G51.md:232-560`): Glide's cfg-5 shape through `vcr_sli_set_ex(..., 0)`, a private tiled SLI flip chain shown through the overlay, and a drop back to one chip in lock-heavy sessions. It comes with a four-boot on-box plan (`DES/G51.md:739-756`). None of it is built: no `D3DSli` exists anywhere in `KMD`. A model, *inferred* from `SS2:53-55` and Glide's measured 3.4x (`DES/G51.md:205-208`): SS2 at 1024x768x16 takes ~48 ms a frame today (1.7 ms + 59 ns x 786,432 px). That becomes ~15 ms on four chips, and ~7 ms if tiling also lifts the per-chip rate to Glide's. In fps, 21 rises to the refresh rate.
5. **Instruments that exist today:** UT2003's own flyby log, 9.41 avg / 2.07 min fps at 640x480x16 with the CPU at 2007 MHz (`EV/d3dplan_1112/onbox/games/UT2003_flyby/avgfps-2026-11-12-10-28-15.log`); UT2004's `stat fps`, 4 current / 6 average at 1280x960x16 (`ONBOX:44`); and for every other D3D title the flight-recorder session counters, i.e. flips, triangles and DP2 calls (`EV/ss2_1204/tools/fpsring.py`; `NOTES:149,163-165,191`). G78's frame record and G46's `D3DStats`, `D3DPerfTest` and `d3dperf.py` are designs only: none of them exists under `KMD/tools` or `KMD/include`.
6. **The only same-card D3D reference is UE1 D3DDrv on AmigaMerlin 3.1-R11's HAL.** UT 436 UTbench ran 70.26 / 70.04 / 68.59 fps at 640x480 / 800x600 / 1024x768 x16 on ONE chip, and the same on two and four chips, so it is game- or CPU-bound (`DES/G82.md:64-68,160-175`; rows in `RES/v56k_titles_192.168.1.124/results.csv`). Its "dies at 1280x960 and above" was wrong. At three modes the Z buffer would not attach and the game fell back to SoftDrv; at the two x32 modes the demo outlasted the harness's wait (`DES/G82.md:79-84`). `v56k_bench.py --titles ut99:d3d` runs it, but G82's harness fixes are not built (`DES/G82.md:306-322`): restore the player's inis, read `fps.txt`, classify fallbacks, refuse `serioussam:d3d`.
7. **Correctness blocks "highest quality" before speed in the D3D8/9 titles.** All open (`D3DPLAN:63-69,195-203,302,306,324`): MODULATE2X drawn as MODULATE (G05, UE2 half-bright), split mip chains (G07, block noise), X8R8G8B8 never created (G17, Halo's glows), textures beyond 8:1 aspect refused (G18, UE2's white sky; Halo's 2048x128 and 1024x32 surfaces were refused 131 times each while it loaded on 12-04, `EV/stability_1204/notes.json` `d3d_halo_timedemo`), UT2003's blue grass (G44), ZBIAS ignored (G22: decals z-fight in UE2, H&D and the UE1 D3D renderers, `D3DPLAN:69`), no trilinear (G26). The only driver commits since the plan are 822716f3 (M0.1 allocation table), 593668cc plus three review rounds (G01), 36b88c7e (G03), cebccb6e (G01 + G03 together) and 2e73adc5 (G08, the DX5 texture states) (`git log --since=2026-11-12 -- voodoo-cleanroom/vcr-kmd/{display,include,miniport}`). G01 and G03 are stability work; only G08 changes what a game looks like.
8. **Some quality ceilings belong to the game, not the driver.** Retail Dark (SS2, Thief Gold) is 16 bpp only (`SS2:204-215`). UE2 picks 16 bpp, and UT2003 640x480, on vendor 0x121a (G19, `D3DPLAN:299`); the plan keeps 16 bpp until M4 (`D3DPLAN:262-264`). 32 bpp costs 0.53x fill on today's HAL (`SS2:181-186`). One confounded run showed 16 bpp DirectDraw flips at about half the refresh (G59 P3, `D3DPLAN:339`; `KMD/README.md:674-681`), while d3dprobe later held 85.1 fps at 640x480x16@85 (`ONBOX:38`): settle which is true before it caps a 16-bit title once SLI lifts the fill limit.
9. **Supervision rules** (`D3DPLAN:159-165`; `LPT:2`): D3D titles run only with someone watching. Max Payne runs only with the user present and stays blocked until M1.1 (G01) and M1.3 (G02) are verified; G02 has not landed (`D3DPLAN:185-188,257-258`). No `vcrctl`, `vcrlog` or `fbshot` while a D3D title runs. Of the titles here, the menus of Halo, SoF2, Descent 3 and Deus Ex cannot be driven by the agent's synthetic input (the repo's CLAUDE.md: its Halo section and its "TRIAGE FIRST" table). AvP and BF1942 stay out (`PRIOR:138-139`).
10. **"Better than the online benchmarks for the 6000" has no number in this repo.** The outside sources it mentions are qualitative: the theoretical 4 x 333 Mpix/s fill (`SPEC:35-38`), one published test's 16-vs-32-bit ratio, 1.03x on the reference driver against 1.20x on community drivers (`SPEC:662-665`), and x86-secret's 2005 note that 2x/4x/8x AA worked (`PLAN:1555`). The V5 6000 fps figures it does hold are AmigaMerlin 3.1-R11 runs on this box (`SPEC:184-190,517-519`; `RES/v56k_titles_192.168.1.124/results.csv`) and our own published SpecPicks series (`SPEC:455-460`). Pick the reference set before the loop starts; without it, "done" cannot be decided.

---

## 1. The box and the stack every number belongs to

- **Box.** `.124` = `NSC-C543575F526`, XP SP3, Athlon XP 2400+, 255 MB RAM (`NOTES:21-22`), a 1998 CRT. The CPU is
  back at **2004 MHz** on 12-05. During the 12-04 stability campaign it ran at 1503 MHz after a BIOS reset
  (`NOTES:3-6`; commit 5cbfd671). **Rows from 12-04 and from 12-05 are not comparable.** The 11-12 UT2003 flyby
  ran at 2007 MHz (its `avgfps` log header, path in §0.5). Today's UT 436 bench row records `cpu_mhz` 2004
  (`EV/perf_1205/ut99/glide_vsync_box/results.csv`).
- **Desktop and vsync.**
  - On 12-05 the desktop is 1024x768x32@100, so FLEETRES hands every title 1024x768. On 12-04 it was
    1280x1024x32@85, and the 11-08 sweep staged 1280x960@85 (`NOTES:3-6`; `PRIOR:115-119`).
  - Vsync is on machine-wide for Glide/OpenGL (`FX_GLIDE_SWAPINTERVAL=1`, the user's choice since 10-03;
    `NOTES:5-6`).
  - The agent's own environment lacks that variable. A run started through the agent without `--env` therefore
    measures vsync OFF (`BENCH/d3_timetest.py:18-22`).
- **Driver on the box since 12-05 evening:**
  - vcrmp `a89cd341` and vcrdd `e8fb8d88` (G01 guard, G03 baseline, DX5 legacy texture states), `Diag\D3DSafe`=3.
  - h5 Glide `07c96fd9`, ICD 0.1.84 `be518e43`, glide2x = the GlideXP wrapper `a0d0841a`.
  - Rollback copies are on the box in `C:\vcr\prev_95678704` and `C:\vcr\am31` (`NOTES:168-176`).
  - The rest of the Diag set (`D3D32=1`, `D3DBigTex=7`, `SliAA=0`) is recorded in
    `EV/stability_1204/plan.json` for the 12-04 build. It is not re-read here for 12-05 (open question 6).
- **Chips and AA.** 4 chips, `SSTH3_SLI_AA_CONFIGURATION` = 5, `Diag\SliAA` = 0. Every in-game
  `SLI_AA_REQUEST` reads `4 chips, analog 1, sample 0`. This is the user's explicit 12-05 setting: all four
  chips, FSAA off (`NOTES:107-125`).
- **The compatibility DB is stale for this card.**
  - Every `.124` row is flagged `stale: true`.
  - Most D3D rows were measured **2026-08-31**, when `.124` still had the GeForce2 GTS (the V5 6000 was first
    reported on 09-01, per the repo's CLAUDE.md fleet note). That covers JK, MotS, AvP, H&D, Thief Gold,
    Thief II, UT2004, Shogo and Red Faction (`compat.py status --box .124 --json`, `measured_at`).
  - Only SS2, Max Payne and Serious Sam carry 09-29 rows, the first vcr-kmd sweep.
  - **A "verified" in `docs/staged-library.md` for a D3D title on `.124` is not evidence about our HAL.**

---

## 2. Titles that draw through our Direct3D HAL (one chip today)

### 2.1 Matrix

"Bound" is the measured limit; "?" means never split. "Instrument" is what gives an fps number today. The
LAN column uses `LPT`'s `mode`. Every one of these titles has `d3d124: true`, so `.124` is left out of its LAN
batch files.

| # | title | API | instrument today | highest quality on `.124` | person | LAN mode | bound | first blocker |
|---|---|---|---|---|---|---|---|---|
| D1 | System Shock 2 | DX6 (Dark `lgd3d`) | `timedrun.sh` + ring (`fpsring.py`), menus driven by absolute clicks | 1280x1024x16 (`game_screen_size`); 16 bpp is the engine's ceiling | watch only | sp_only | **fill** | none: it runs. Needs SLI + tiling |
| D2 | Jedi Knight DF2 | DX5 execute buffers | ring flips (`ring_jk_*.tsv`), JK's own F12 shots | 1280x960x16, bilinear | watch only | not in `LPT` | **fill** | none |
| D3 | Mysteries of the Sith | DX5 | ring flips | 1280x960x16 | watch | peer_box_host | fill (*inferred*: same engine as JK) | none |
| D4 | Thief II (NewDark 1.18) | D3D9 `use_d3d_display` | ring flips | 1280x960x32, D3D32 + BigTex bits 0+2 | watch | sp_only | ? | ignores WM_CLOSE (12-04 CHECK: force-closed) |
| D5 | Thief Gold | DX6 (Dark) | ring flips | 16 bpp only; no `game_screen_size` staged (640x480) | watch | sp_only | ? (*inferred* fill, as SS2) | ignores WM_CLOSE |
| D6 | Unreal Tournament 2003 | D3D8 | **its own flyby / botmatch** (`avgfps-*.log`) | ini asks 32 bpp, trilinear, detail, cube maps, DXT lightmaps; gets 16 bpp and 640x480 (G19) | watch; console exit | host_server | **transport** | G05, G07, G18, G44, G19 |
| D7 | Unreal Tournament 2004 | D3D8 | `stat fps` exec + console exit | same as UT2003; needs BigTex | watch | host_server | **transport** (~2x UT2003 per triangle) | as UT2003; the `-benchmark` botmatch never ends |
| D8 | Halo CE 1.10 | D3D9 | none that ends (`-timedemo` unfinished at 485 s); ring flips | `-vidmode 1280,960,85`, `-novideo` | **yes** (menu not drivable) | peer_box_host | transport (*inferred*) | G17; the timedemo never ends |
| D9 | Hidden & Dangerous Deluxe | D3D8 (LS3D) | ring flips | 1280x960x32 (forced by the launcher) | watch | mp_not_automatable | ? | in-game never checked on vcr-kmd |
| D10 | Shogo | DX6 (LithTech 1.0) | ring flips | 1280x960x16 (`screendepth 16`) | watch | host_server | ? | no P8 textures (falls back to 16-bit) |
| D11 | Rainbow Six (GOG) | DX5/6 via DirectDraw | ring flips | 640x480x16 (its own pick) | watch | peer_box_host | ? | "RAINBOW SIX ERROR" with the D3D switches armed |
| D12 | Red Faction 1.00 | D3D8 | ring flips | 1280x960x32 written to HKLM but never honoured: runs 640x480x16 (G66) | watch | peer_box_host | ? | black frame 09-29; menu since 11-08 |
| D13 | Max Payne 1.05 | D3D8 | ring flips only | 1280x960x32 | **user present** | sp_only | ? | froze the box 10-04; blocked until M1.1 + M1.3 |
| D14 | Counter-Strike: Source v34 (added 2026-12-23) | D3D9 at **dxlevel 60** | **Valve's Video Stress Test** (`+sv_cheats 1 +map test_hardware`, console "Average framerate") + ring `prof` | 800x600x32 (25.5 fps); 640x480 28.8, 1280x960 14.6 | no (runs unattended; quits via the console) | a v34 listen server (the host's `css-server` is the current srcds; v34 against it untested) | **fill** at 1280x960, **CPU** (23 ms software T&L + game) at 640x480 | de_dust2 drew untextured until the 4,096-slot surface handle table could grow (G42, fixed and verified 2026-12-23: `include/vcr_htab.h`, run 7 textured, 3.4-4.6 fps with 6 bots at 800x600); four 16:1 DXT5 textures refused (the TMU stops at 8:1); `SETRENDERTARGET` refused (Z pitch vs RT texture) - harmless at dx60; `EV/perf_1223/css_v5/README.md` |
| - | Aliens vs Predator Gold | DX5/6 | - | - | out | broken_known | - | never reached a D3D device on `.124` |
| - | Battlefield 1942 | D3D8 | - | - | out | - | - | SafeDisc 2.80 in `Mods\bf1942\Mod.dll` |

### 2.2 Per title

**D1 System Shock 2** (`LPT:1167-1173`, sp_only)
- API: Dark engine DX6 `lgd3d`. The game is inside the SafeDisc-v1 `SHOCK2.ICD`. The staged launcher mounts
  the disc image through DAEMON Tools 3.47 (`PRIOR:133`; `PLAN:654`).
- On vcr-kmd, measured in game:

  | resolution | scene | fps | source |
  |---|---|---|---|
  | 640x480 | MedSci | 45.4 | `SS2:48` |
  | 1024x768x16@100 | after Q3 | 21.81 (1416 flips) | `NOTES:149` |
  | 1280x1024x16@85 | | 12.71 | `SS2:36,51` |

  After Quake II, the d3dsafe driver draws full textures: G03 is fixed on silicon (`NOTES:179-180`).
- Bound by fill. The fps ratio equals the clock ratio, the triangle count is constant (~1057 a frame), and the
  frame time is ≈ 1.7 ms + 59 ns per screen pixel (`SS2:36-39,53-55`). This is the best single D3D yardstick
  for G51.
- Route:
  1. `EV/ss2_1204/tools/timedrun.sh <tag> <ingame_seconds>`. It launches SS2, clicks New Game (489,51) and
     Start (375,297), waits, presses ESC and quits through the menu (`timedrun.sh:1-16`).
  2. `ss2.py ring <after> <name>` dumps the ring, with no title running.
  3. `fpsring.py <ring.tsv>` turns the ring into fps (`fpsring.py:1-2`). Its fps uses SS2's 1057 tris/frame
     constant, and it also prints the flips.
  - The scene is chosen with `first_level medsci1.mis` (`SS2:216-217`). The resolution comes from the box's
    `cam.cfg` `game_screen_size`: the user's file holds 1024 768 (`SS2:206-209,229`). The library's `cam.cfg`
    stages none.
- Highest quality: 16 bpp is the ceiling of the retail Dark engine. With depth 32 in both cfgs it falls back to
  640x480x16 (`SS2:204-215`). 32-bit exists only through NewDark, which is not staged for SS2.
- Problems:
  - A GDI `SCREENSHOT` can catch a back buffer mid-render (`SS2:240-243`).
  - It ignores WM_CLOSE (`PRIOR:370-371`). The 12-04 shortcut sweep had to force-close it
    (`RES/v56k_stability_1204/010_sw_system_shock_2/done.json`). Quit through the menu, as `timedrun.sh` does.

**D2 Jedi Knight: Dark Forces II** (not in `LPT`)
- API: DX5 execute buffers. The menus are 8 bpp DirectDraw (`PRIOR:390-402`).
- On vcr-kmd it plays fullscreen at 1024x768.
  - Point-sampled: 22.3 / 22.9 fps (`ring_jk_sysbb1.tsv` / `ring_jk_sysbb0.tsv`).
  - Bilinear: 22.1 fps (2452 flips / 110.9 s) after commit 2e73adc5 mapped the DX5 TEXTUREMAG/MIN states
    (`NOTES:163-166,191-192`).
- Bound by fill: about 280 triangles a frame, and filtering costs nothing (`NOTES:165-166,192`).
- Route: ring flips per session (`EV/lan_20261205/ring_jk_*.tsv`), and JK's own F12 screenshots for frames.
- Highest quality: 1280x960x16. It played there on 09-28, after the DP2 D3DOP_EXIT fix (`PRIOR:136`;
  `PLAN:728`). Bilinear now works.
- 12-04 shortcut sweep: PASS (`RES/v56k_stability_1204/004_sw_jedi_knight_dark_forces_ii/done.json`).

**D3 Mysteries of the Sith** (`LPT:775-781`, peer_box_host)
- PASS in D3D at 1280x960, with a clean quit: 7,014 DP2, 342k triangles, 0 unparsed (`PRIOR:137`;
  `PLAN:729`). This was before the 11-08 fixes. 12-04 sweep: PASS
  (`RES/v56k_stability_1204/006_sw_jedi_knight_mysteries_of_the_sith/done.json`).
- Route: ring flips, as JK.

**D4 Thief II, NewDark 1.18** (`LPT:1367-1373`, sp_only)
- Display path: D3D9 `use_d3d_display`, only when D3D32 and `D3DBigTex` bits 0+2 are armed. Otherwise the
  launcher moves `cam_ext.cfg` aside and the game falls back to DX6 (`PRIOR:135,373-388`).
- Status: in a mission at 1280x960x32 on 09-28 (`PRIOR:135`). In the 12-04 shortcut sweep it was a CHECK
  because it had to be force-closed (`RES/v56k_stability_1204/014_sw_thief_ii_the_metal_age/done.json`).
- The staged `LIB/Thief2/cam_ext.cfg` asks for more than the HAL offers:
  - MSAA 8 (`:211`), which relies on NewDark retrying without it. The user wants no AA anyway.
  - 16x aniso and trilinear (`:149,152`), neither of them advertised (G26).
  - Distortion FX render targets (`:255`), and ATOC (`:259`).
- G51 E2 names Thief II among the titles whose fill/transport split must be measured first
  (`DES/G51.md:717-721`).

**D5 Thief Gold** (`LPT:966-972`, sp_only)
- Dark DX6, 640x480 with no resolution staged, 16 bpp. Force-closed in every sweep (`PRIOR:134,359-372`).
- SS2's tools apply after adapting their click coordinates. Fill-bound like SS2 is *inferred* (same engine).

**D6 Unreal Tournament 2003** (`LPT:587-593`, host_server)
- Staged D3DDrv settings (`PRIOR:190-197`):
  - `Use16bit=False`, `UseCompressedLightmaps=True`.
  - `DetailTextures`, `UseTrilinear`, `UseCubemaps`.
  - `DefaultTexMipBias=-0.5`, `UseVSync=False`.
  - Needs D3D32 + BigTex=7 (`PRIOR:125`).
- Measured (`ONBOX:41`; `avgfps-2026-11-12-10-28-15.log`):
  - Ran at 640x480x16@120, because G19 picks the mode, not FLEETRES.
  - avg 9.41, min 2.07, score 9.42.
  - 123 ms a frame, 116.7 ms of it in DrawPrimitive.
  - Rendering defects: block noise, blue grass, white polygons, checkerboard, dark.
- Route:

  ```
  python3 voodoo-cleanroom/vcr-kmd/evidence/d3dplan_1112/onbox/gamerun.py --name UT2003_flyby \
    --dir C:\Games\UT2003\Benchmark --exe ..\System\ut2003.exe \
    --args "dm-antalus?game=engine.gameinfo exec=..\Benchmark\Stuff\flybyexec.txt -benchmark -seconds=77 -nosound" \
    --shots 30,60,90,120 --wait-exit 150 --console-exit --outdir <dir>
  ```

  - The flyby does not exit by itself. Close it from the console. The 12-04 campaign step closed it at about
    4 minutes (`RES/v56k_stability_1204/030_d3d_ut2003_flyby/stdout.log`).
  - The game writes `avgfps-*.log` (min / avg / max fps, Score), `benchlog-*.log` and `stats-*.csv.gz`.
    The 11-12 copies are in `EV/d3dplan_1112/onbox/games/UT2003_flyby/`.
  - The library also stages seven other flyby maps (`flyby-*.bat`) and eight botmatch scripts
    (`botmatch-*.bat`, 12 bots; `LIB/UT2003/Benchmark/`).
    - The botmatch scripts are the CPU-heavy variant.
    - Same-map pairs separate CPU from graphics. For example:
      - `flyby-antalus.bat`: `..\System\ut2003.exe dm-antalus?game=engine.gameinfo exec=..\Benchmark\Stuff\flybyexec.txt -benchmark -seconds=77 -nosound %1`
      - `botmatch-antalus.bat`: `..\System\ut2003 dm-antalus?spectatoronly=true?numbots=12?quickstart=true?attractcam=true -benchmark -seconds=77 -exec=..\Benchmark\Stuff\botmatchexec.txt %1`
- Bound by transport (`DES/G46.md:42-48`). This is the plan's chosen M4 measurement scene, together with Halo
  (`D3DPLAN:242`).

**D7 Unreal Tournament 2004** (`LPT:627-633`, host_server; the compat gate reads `marginal`)
- Route (`ONBOX:44`, which takes `--dir`/`--exe` from run 15, `ONBOX:40`):

  ```
  gamerun.py --name UT2004_statfps --dir C:\Games\UT2004\System --exe UT2004.exe \
    --args "DM-Antalus?spectatoronly=true?numbots=8?quickstart=true?attractcam=true -exec=C:\vcr\onbox\ut2004_statfps.txt" \
    --shots 40,60,80,100 --console-exit
  ```

  - The exec file is one line, `stat fps`. Its host copy is `EV/d3dplan_1112/onbox/games/ut2004_statfps.txt`.
    Upload it to `C:\vcr\onbox\` first.
  - Measured 4 current / 6 average at 1280x960x16, although the ini says `Use16bit=False` (`ONBOX:44`).
  - The `-benchmark -seconds=60` botmatch never ended. It ignored WM_CLOSE and was forced at 242 s with a
    0-byte log (`ONBOX:40`).
  - 12-04 shortcut sweep: PASS to the menu (`RES/v56k_stability_1204/020_sw_unreal_tournament_2004/done.json`).
  - The staged `Benchmark\Stuff\timedemo.txt` is empty, and no flyby `.bat` is staged (`LIB/UT2004/Benchmark/`).
- Without BigTex it dies at CreateTexture (`PRIOR:126`). Defects: terrain block noise and a solid white sky
  (`ONBOX:44`).

**D8 Halo: Combat Evolved 1.10** (`LPT:246-252`, peer_box_host)
- Staged as `-vidmode 1280,960,85`, plus `-novideo` because Bink runs about 10x slow (`PRIOR:127`).
- Its own benchmark never ends on this HAL:
  - `-timedemo` was still running at 485 s (`ONBOX:42`). The 11-12 run was
    `gamerun.py --name Halo_timedemo --dir C:\Games\Halo --exe halo.exe --args "-novideo -vidmode 1280,960,85 -timedemo" --shots 30,60,90,120,180 --wait-exit 300`,
    and WM_CLOSE closed it cleanly.
  - In the 12-04 campaign it rendered for 13 minutes and the timedemo again did not end
    (`EV/stability_1204/notes.json`, `d3d_halo_timedemo`). That step had to start the exe directly: the 1503 MHz
    clock had changed the box's profile hash, which gated the shortcut off
    (`RES/v56k_stability_1204/031_d3d_halo_timedemo/done.json`).
- So the fps instrument is the ring flip count over a fixed window, or G78's frame record once it is built.
  The plan still names "Halo's timedemo" as an M4 scene (`D3DPLAN:242`), which presumes this is fixed first.
- The menu takes neither synthetic keys nor absolute clicks. `halo.exe -connect <ip>:<port>` drives only a
  client (repo CLAUDE.md, Halo section).
- Multiplayer needs a distinct CD key per box. `.124`'s key was never audited (CLAUDE.md: `.124` was switched
  off at the 09-01 audit).
- Defects:
  - Glows drawn as squares (G17).
  - Render targets are switched off for `0x121a:0x0009` (`DisableRenderTargets`) in `LIB/Halo/config.txt:115-118` (`PRIOR:127`).
  - Rock block noise (`ONBOX:42`).
  - While loading, 2048x128 and 1024x32 surfaces were refused 131 times each (aspect above 8:1, G18;
    `EV/stability_1204/notes.json`).

**D9 Hidden & Dangerous Deluxe** (`LPT:1227-1233`, mp_not_automatable)
- The launcher forces 32 bpp, and the game needs D3D32 (`PRIOR:129,292-303`).
- 12-04 shortcut sweep: PASS (`RES/v56k_stability_1204/002_sw_hidden_and_dangerous_deluxe/done.json`). In game it
  was only ever checked on the GeForce2 (`PRIOR:129`).
- Route: ring flips in a mission. Reaching a mission by automation is not recorded anywhere.

**D10 Shogo** (`LPT:859-865`, host_server)
- LithTech `d3d.ren` (DX6) at 1280x960, `screendepth 16` (`PRIOR:132,345-358`).
- 12-04: PASS through the direct shortcut. Through its launcher it is a CHECK, because the launcher waits on a
  dialog (`RES/v56k_stability_1204/022_sw_shogo_mobile_armor_division/`, `.../024_sw_shogo_via_launcher_fallback/`).
- Route: ring flips.

**D11 Rainbow Six (GOG)** (`LPT:817-823`, peer_box_host)
- 640x480x16 is the game's own pick (`PRIOR:131,330-344`).
- "RAINBOW SIX ERROR" is the known cost of the armed D3D switches (`PLAN:656`).
- 12-04: PASS (`RES/v56k_stability_1204/016_sw_tom_clancy_s_rainbow_six/done.json`). Route: ring flips.

**D12 Red Faction 1.00** (`LPT:1437-1443`, peer_box_host, dedicated server on `.123`)
- The launcher writes 1280x960x32 to HKLM, but the game reads HKCU and runs 640x480x16 (G66, `D3DPLAN:247`).
- 09-29: the scanned-out frame was black (`PLAN:657`). The menu renders since 11-08 (`PLAN:163`).
- 12-04: CHECK, force-closed, because the WM_CLOSE took its keyboard
  (`RES/v56k_stability_1204/008_sw_red_faction/done.json`).
- `PLAN:657` calls it "a D3D-HAL investigation, not a party title".

**D13 Max Payne 1.05** (`LPT:1402-1408`, sp_only)
- Reached the main menu at 1280x960x32 on 09-29. It froze the box on 10-04 (`PRIOR:128,271-291`;
  `PLAN:608-611`).
- Its launcher passes `-nodialog -skipstartup` (`PRIOR:278-279`). WM_CLOSE exited it at the menu (`DES/G04.md:59`).
- Use `vcrctl fbshot --probe` to see its frames, never the plain `fbshot` (commit eafcc28e).
- Only with the user present, and blocked by the plan until M1.1 and M1.3 are verified (`D3DPLAN:188`).
  G51's game boot puts it last (`DES/G51.md:750`).

**Out:**
- AvP never reached a D3D device on `.124` (`PRIOR:138`).
  - `LPT` (generated 11-11, `LPT:2`) still calls its library tree "known broken" (`LPT:1132-1138`).
  - The tree was fixed on 11-12, and seven boxes reach its menu, `.124` not among them (`PRIOR:138`).
  - Its first real run on our HAL is still to come.
- BF1942 stops at SafeDisc 2.80 before Direct3D (`PRIOR:139`).

---

## 3. Titles with a dormant Direct3D renderer: the same-scene A/B set

These titles run on Glide or OpenGL on `.124` today, so they can measure our D3D HAL against our 4-chip Glide/
OpenGL in the same scene. G82 lists them (`DES/G82.md:113-128`). Its corrections to the record are at
`DES/G82.md:73-88`. Its rule: **never touch `HKLM\Software\RetroAgent\GlideRender`**. Use per-title, box-local
overrides with a byte-for-byte restore (`DES/G82.md:58-63`).

| title | D3D path | today on `.124` (measured) | A/B route | reference | notes |
|---|---|---|---|---|---|
| **UT 436** | `D3DDrv.dll` DX7 (`d3dim700`) | GlideDrv 4-chip, UTbench 1024x768x16: 63.4 (vsync off), 63.6 at 85 Hz (`GT:296-325`), **62.9 today** (vsync on, 2004 MHz, vcrdd e8fb8d88; `EV/perf_1205/ut99/glide_vsync_box/results.csv`). OpenGLDrv 57.0 (CPU-bound) | `python3 scripts/benchmarks/v56k_bench.py --host 192.168.1.124 --titles ut99:d3d,ut99:glide --resolutions 640x480,800x600,1024x768 --depths 16,32 --configs 5` (UTbench; F9/F10 binds; UE1 accepts synthetic keys in fullscreen, `BENCH/v56k_bench.py:1318-1325`) | AmigaMerlin D3D on one chip: 70.26 / 70.04 / 68.59 (x16), 69.33 / 67.74 (x32) (`DES/G82.md:160-172`); AmigaMerlin Glide cfg 5: 64.97 at 1024x768x16 (`RES/v56k_titles_192.168.1.124/results.csv`) | CPU/game-bound, flat across chip counts (`DES/G82.md:174-175`). It is the transport and caps test, and the one vendor comparison. All-chip gains nothing here. Harness gaps: `DES/G82.md:306-322`. `utbench_sweep.py 192.168.1.124 --devices D3DDrv.D3DRenderDevice` is the older route |
| **Unreal Gold** | `D3DDrv.dll` DX7 | GlideDrv 1024x768x16@85, 4-chip (`GT:312-325`) | `v56k_bench.py --titles unrealgold:d3d` (the `Unreal1` lane, `-benchmark -seconds=N`, `BENCH/v56k_bench.py:910-955,1288-1293`); or G82's wrapper `.bat` | none | D3DDrv renders on vcr-kmd only on 86Box so far (`KMD/README.md:639-642`). Whether `-benchmark` exits is unproven: it never does on UT 436 (`BENCH/v56k_bench.py:1318-1320`) |
| **Deus Ex** | `D3DDRV.DLL` DX7 | GlideDrv 1024x768x16@85, 4-chip (`GT:312-325`) | `v56k_bench.py --titles deusex:d3d`, or G82's wrapper `.bat`, never `Play Deus Ex.bat`, which writes GlideDrv (`DES/G82.md:118`) | none | 10-01 sweep: D3DDrv at 1280x960x32 gave pure-black frames after a forced OpenGL close, G01's signature, unproven (`DES/G82.md:73-77`). Quit from the game: an outside WM_CLOSE raises a RenDev Critical Error on Glide (`GT:327-333`) |
| **Serious Sam TSE** | `Bin/Engine.dll` D3D8 | OpenGL 4-chip: 36.2 Normal / 33.9 Quality at 1280x960x32, vsync off (`PLAN:585-587`) | `v56k_bench.py --titles serioussam2:d3d-quality,serioussam2:opengl-quality` (`sam_iGfxAPI` 1/0, the engine's demo profiler, `PersistentSymbols.ini` restored; `BENCH/v56k_bench.py:1073-1111,1149,1209`) | none | Never run on D3D on vcr-kmd. TSE is staged v1.05: no `dem_strPostExec`, and the profile report prints itself (`BENCH/v56k_bench.py:1089-1097`) |
| Serious Sam TFE | **none**: `Bin/Engine.dll` has no D3D (`DES/G82.md:85`) | OpenGL 4-chip: 78.7 Normal / 74.8 Quality (`PLAN:585-587`) | none. `serioussam:d3d` would measure OpenGL under a D3D label, and the refusal is not built (`DES/G82.md:321`) | - | - |
| **Descent 3** | `main.exe` D3D, `PreferredRenderer` 3 (`docs/game-render-modes.md:47`) | OpenGL 1280x960x16 (the engine's 16-bit limit): 63.9 fps at vsync on, `-framecap 85`; 79.0 ceiling at vsync off, `-framecap 200` (`GT:240-243`) | set `HKLM\Software\Outrage\Descent3 PreferredRenderer`=3 by hand (the staged value, `LIB/Descent3/install.reg:44`; read it first and restore it), run `python3 scripts/benchmarks/d3_timetest.py --host 192.168.1.124 --out <dir> --demo Secret2.dem --width 1280 --height 960`, then restore 2. `--renderer {2,3,4}` is designed only (`DES/G82.md:351-354`) | content only: D3D on `.123` 60.06 at 1280x960 (`DES/G82.md:196`; never compare hosts, `PLAN:25-26`) | The 10-01 sweep's D3D drew only the intro movies at 640x480 (`DES/G82.md:73-74`). GAMESYNC re-merges the staged 3 at every sync, and the launcher writes 2 wherever the 3dfx card drives the screen (`scripts/fleet/stage-fleetres.py:596-621`); `d3_timetest.py` starts `main.exe` without the launcher (`BENCH/d3_timetest.py:10-11`), so the value set by hand is the one it runs. Glide is renderer 4 (`docs/game-render-modes.md:47`) |
| Turok 2 | `Video_D3D.dll` DX6 | `Video_3DFx.dll` → Glide 3, 4 chips, 640x480 default; the `[glide]` section for 1024x768@100 is not in the library (`NOTES:67-86`) | move `Video_3DFx.dll` into `C:\Games\Turok2\_g82\`. A `.off` rename still loads (`DES/G82.md:87,125`). Multiplayer exe only | none | A Dr. Watson record of `Turok2English.exe`, an access violation in `Video_3DFx.dll` at 2026-12-05 00:56 box time, was kept by today's UT99 bench preflight (`EV/perf_1205/ut99/glide_vsync_box/diag/drwtsn32.log:425-428,949`). Not analysed here |
| Tribes 2 | `GameData/OpenGL2D3D.dll` (GL to D3D7) | OpenGL 1280x960x32, `safeModeOn 1` (`PLAN:561`; `BENCH/v56k_tune.py:54-62`; commit 129568a3) | `ClientPrefs.cs`: `$pref::Video::allowD3D = 1;` and `$pref::Video::displayDevice = "D3D";` (`DES/G82.md:124`) | none | The only staged user of DX7 state blocks (G40) |
| Half-Life (WON) | GL-over-D3D in `hw.dll` | OpenGL (`-gl`) | `hl.exe -nosierra -full -d3d -w 1280 -h 960 -toconsole`, then `map c0a0` (`DES/G82.md:121`) | none | Restore `EngineType` afterwards |
| Carmageddon 2 | BRender `d3d.bdd` | Glide, 4 chips | **do not**: `Driver=3` crashes on `.246` (`DES/G82.md:88`) | - | - |

**What this set is for.** It is not a better fallback: every one of these titles already has a user-accepted
Glide/OpenGL path (`DES/G82.md:58-63`). Its value is as a measurement. UE1 D3DDrv gives the only vendor-referenced
D3D row. Serious Sam TSE and Descent 3 give engine-timed demos that run unchanged on both APIs. So "D3D on 4
chips is as fast as our Glide/OpenGL on 4 chips" can be tested in the same frames, without screen capture.

---

## 4. Glide and OpenGL titles (four chips today): routes, numbers, quality

These already use all chips. They are listed here because the request covers OpenGL and Glide too, and because
they are the regression guard for every D3D change. The D3D runs share the board with them: G01 and G03 were found
this way.

| title | path on `.124` | latest numbers | route | highest-quality settings | known problems | LAN |
|---|---|---|---|---|---|---|
| Quake III Arena / Team Arena | ioq3 or retail 1.32c → ICD 0.1.84 → h5 Glide, cfg 5 | 12-05 at 1024x768: 67.0 vsync on / 93.3 vsync off (`NOTES:10-14`). Sept at 1280x960x32: 84.7, against AmigaMerlin's 75.1-78.5 (`PLAN:797-798`) | `python3 scripts/benchmarks/lan_check.py --host 192.168.1.124 --titles q3 [--env FX_GLIDE_SWAPINTERVAL=0]` (`demo four`, `BENCH/lan_check.py:327-432`), or `v56k_bench.py --titles quake3 --configs 5` | `v56k_tune.py` Q3HQ: `r_picmip 0`, `r_texturebits 32`, `r_colorbits 32`, `r_vertexLight 0`, trilinear, `r_subdivisions 4` (`BENCH/v56k_tune.py:48-50`) | lost-context close leaves the FIFO on (G01; guarded since 12-05). lan_check adds only the run commands, so it measures the box's own config (`BENCH/lan_check.py:366-367`). `v56k_bench` writes its own max-quality cfg and `r_swapInterval 0`, i.e. vsync off (`BENCH/v56k_bench.py:555-598`). Do not compare across them | host_server |
| Quake II (Quake2Complete) | ICD → h5 Glide | 12-05: 99.6 (pinned at 100 Hz) / 155.0 (`NOTES:10-14`). Sept at 1280x960x32: 138.5, against AmigaMerlin's 84.7. All ours: 173.4 at 1024x768x16, 201.3 at 640x480 (`RES/v56k_vcrkmd_192.168.1.124`, `RES/vcrkmd_sli_124_cfg5`) | `lan_check.py --titles q2` (`demomap demo1.dm2`, `BENCH/lan_check.py:589-655`) or `v56k_bench.py --titles quake2:allours` | `gl_ext_palettedtexture 0`, `GL_LINEAR_MIPMAP_LINEAR` (`BENCH/v56k_tune.py:45,66-69`) | `crusher.dm2` is not staged (§5) | host_server |
| Counter-Strike 1.6 | `hl.exe -gl` → ICD | best of 3: 77.0 vsync on / 88.5 off (`NOTES:20-24`). Sept: 93.1, against AmigaMerlin's 52.7-54.5 | `lan_check.py --titles cs16` (`cs16_bench.dem`, `BENCH/lan_check.py:696-775`), best of 3 | the staged config. `MESA_FORCE_SSE=1` was a run requirement for the Mesa-based AmigaMerlin ICD's SSE probe, not a quality setting (`PLAN:1413-1416`) | RAM-bound: 255 MB, and `hl.exe` takes ~169 MB, so it pages and runs vary. Use best of 3 (`NOTES:21-24`; `PLAN:1417-1420`) | host_server |
| RtCW SP/MP | ICD (`r_glIgnoreWicked3D 1`) | MP ~43 fps at 1152x864x32@100 on 12-04, with the CPU at 1503 MHz. The soak harness expects ~58 (`EV/stability_1204/notes.json`, `gl_rtcw_soak`) | `v56k_bench.py --titles rtcw:allours` (`wolfbench.dm_60`), `lan_check.py --titles rtcw` (soak only) | Q3HQ (`BENCH/v56k_tune.py:48-50,78-79`); `r_glIgnoreWicked3D 1` or it runs Wicked3D (`PLAN:1315`) | the 12-05 soak verdict was the harness's, not the driver's (`NOTES:60`) | host_server |
| SoF2 SP/MP | ICD | menu 1152x864@85 (`PLAN:655`); MP soak + 6-map cycle PASS (`PLAN:722`) | `lan_check.py --titles sof2` (soak) | Q3HQ (`BENCH/v56k_tune.py:76-77`); MP autoexec overbright 1 + picmip 0 (`PLAN:722`); `+set sys_agpmemchecked 1` is needed to start at all (`PLAN:655`) | ignores WM_CLOSE: quit from its menu (`PLAN:655`) | (not in `LPT`) |
| Jedi Academy SP/MP | ICD, disc image mounted | MP PASS: joined, clean disconnect, 6-map cycle (`PLAN:723`) | `lan_check.py --titles jka` | Q3HQ (`BENCH/v56k_tune.py:74-75`) | the 12-04 soak failed in the harness: its own ESC disconnected the client during the map load (`EV/stability_1204/notes.json`, `gl_jka_soak`) | (not in `LPT`) |
| SoF | ICD (`ref_gl`) 1280x960x32 | menu renders (`PLAN:792`) | `lan_check.py --titles sof` (now mounts the disc image) | `gl_texturemode` trilinear (`BENCH/v56k_tune.py:72`) | no level loads, single player included, without the disc image mounted. The mount template's `:finddisc` matches VOLID `SOF` inside `sofii_1` (open library bug, `EV/stability_1204/notes.json`) | peer_box_host |
| SiN Gold | ICD | - | none | the Quake II settings (`BENCH/v56k_tune.py:45,70-71`) | - | peer_box_host |
| Quake (GLQuake) | system ICD 1280x960x32 | renders, MP soak on NetQuake (`PLAN:790`) | `lan_check.py --titles q1` (`timedemo demo1`, quit by `toggleconsole` + `quit`, `BENCH/lan_check.py:966-977`) | - | `-condebug` crashed it (`PLAN:88`) | host_server |
| Hexen II | `glh2` 1280x960x32@85, 4-chip SLI | renders, clean quit (`GT:345-351`) | none | - | - | (not in `LPT`) |
| Tribes 2 | OpenGL 1280x960x32 (`PLAN:561`) | - | none (no timedemo route built) | `safeModeOn 1`, `VertexLighting 0`, vsync on (`BENCH/v56k_tune.py:54-62`) | with `safeModeOn 0` the GL context stayed at 640x480 and the screen went black (commit 129568a3) | host_server |
| UT 436 / Unreal Gold / Deus Ex | GlideDrv → GlideXP → h5 Glide, 1024x768x16@85 | UT 436 62.9-63.6 (§3) | `v56k_bench.py --titles ut99` (UTbench) | Glide 2 has no 32-bit framebuffer (`BENCH/v56k_bench.py:1312-1315`). 32 bpp would need D3DDrv | quit from the game, not with WM_CLOSE (`GT:327-333`) | host_server (UT99, UGold, DX) |
| Serious Sam TFE / TSE | ICD, 4-chip | §3 | `v56k_bench.py --titles serioussam:opengl-quality,serioussam2:opengl-quality` | Quality costs 5-6 %, so the staged preset stays Normal (`PLAN:585-587`) | the launchers write `ogl_bExclusive=1` on a 3dfx box; ICD 0.1.84 also handles a child canvas (`PLAN:587-595`) | host_server |
| Descent 3 | ICD 1280x960x16 | 63.9 (§3) | `d3_timetest.py` | the user's own maxed detail; `PredefDetailSetting` stays 4 (`BENCH/v56k_tune.py:94-96`) | the OpenGL path is 16-bit only (`BENCH/v56k_tune.py:91-93`) | host_server |
| Turok 2 | Glide 3, 4 chips, 640x480x16 (`PLAN:794`) | - | `lan_check.py --titles turok2` (MP integrated server) | a per-box `[glide]` section, not staged yet (`NOTES:70-86`) | the crash record in §3. Single player needs a disc image the fleet lacks (`PLAN:794`) | peer_box_host |
| Carmageddon 2 | Glide, nGlide moved aside, 4 chips (`PLAN:795`) | PASS in a race (`PLAN:724`) | none | - | - | host_server |
| Half-Life / DMC / TFC (WON) | `-gl` → ICD | - | `lan_check.py --titles dmc,tfc` | - | WON `config.cfg` runs after the command line and its `unbindall` wiped lan_check's binds; lan_check's `WonHLMod` works around it (`BENCH/lan_check.py:775-813`) | peer_box_host (HL) |

---

## 5. Classic benchmark programs on the share

Searched case-insensitively with `find -iname` / `ls | grep -i`, at `-maxdepth 2` under `Files/Games` and
`-maxdepth 3` in `LIB/Quake2Complete`. **None of these programs is staged in the library**: 125 titles, and none
named 3DMark/bench/Expendable/MDK/Giants/Evolva/Dagoth. None is recorded as installed on `.124`. Each one needs the
build-VM install → capture → `stage-new-title.py` path from the repo's CLAUDE.md before it can be measured here.

| program | where | API | state | route | notes |
|---|---|---|---|---|---|
| 3DMark99 MAX (Pro) | `BTD/3DMark_99_MAX_Pro_DX6.zip`, `BTD/3dmark99max.exe` | D3D6 | installer only | `BENCH/benchmarks.json:202-218` (`-batch -resultfile`, "confirm the exact flags on first run"); roots `C:\3DMark99Max`, `C:\Games\3DMark99Max` | DX6 suits our DX7-level HAL. The most era-correct D3D score for a V5 |
| 3DMark2000 Pro v1.1 | `BTD/3DMark2000_Pro_v1.1_DX7.zip`, the extracted `BTD/3DMark2000_Pro_v1.1_DX7/`, `BTD/3dmark2000v11.exe` | D3D7 | installer only | `BENCH/benchmarks.json:219-235` | the hardware T&L tests run in software (the VSA-100 has no T&L). The folder holds a serial file, deliberately not read; vault it per the `fleet-keyvault` skill if it is used |
| 3DMark2001 SE | `BTD/3DMark2001_SE_DX8.zip`, `BTD/3DMark2001-SE.exe` | D3D8 | installer only | `BENCH/benchmarks.json:236-252` | Nature needs pixel shaders, so N/A. The vertex shader tests run in software |
| 3DMark03/05/06, AquaMark3, Codecreatures | `BTD/` | DX9 | installers | none | need shaders. Out of scope for a VSA-100 |
| Final Reality | `BTD/FinalReality.exe` | DX5/6 (*inferred*: 1997 Remedy benchmark) | installer | none | an era D3D benchmark. Not checked further |
| Comanche 4 demo, X2 rolling demo | `BTD/Comanche_4_benchmark_demo__c4demox.exe`, `BTD/X2_The_Threat_Rolling_Demo_benchmark__X2_DemoWorldwide.exe` | D3D8 (*inferred*) | installers | none | probably T&L/shader heavy. Unverified |
| GLExcess 1.2 | `BTD/GLExcess_1.2_2001__v1.2full.exe` | OpenGL | installer | none | an OpenGL check for the ICD |
| UTbench | `BTD/UTbench.dem`, `BTD/unreal-tournament-utbench/` | UE1 | **in use** (committed copy in `BENCH/demos`, `BENCH/v56k_bench.py:1302`) | `ut99` / `ut99:d3d` (§3) | - |
| 3dfx tech demos | `BTD/3dfx/` (ATBRT, Grand Bleu, Racing demo, Valley of Ra, Wizard's Tower) | Glide | archives | none | no fps counter. Visual check only |
| NVIDIA demos (X-Isle GF1-2) and others | `BTD/NVIDIA/` | D3D7 (*inferred*) | archives | none | T&L showcase. Not checked |
| Expendable demo | `DSW/expendabledemo.zip` | D3D (*inferred*) | demo archive. The full game is not found | none built | its timedemo route is not researched |
| MDK2 demo | `DSW/MDK2Demo.exe`; full game in `WXP/MDK 1 & 2/` and `WXP/MDK.2.GOG.rar` | OpenGL (*inferred*) | demo installer | none built | an OpenGL title of the era |
| Giants: Citizen Kabuto demo | `DSW/GiantsCitizenKabuto_Demo.exe`. The full game is not found | D3D7 | demo installer | `BENCH/benchmarks.json:184-201` (FRAPS, `auto_quits` false) | FRAPS cannot be the instrument here. Use ring flips |
| Evolva demo | `DSW/evolvademo.zip`. The full game is not found | D3D (*inferred*) | demo archive | none | its rolling-demo benchmark is not researched |
| Dagoth Moor | **not found** (case-insensitive) | - | - | - | - |
| Quake II `crusher.dm2` | **not found** (case-insensitive, `LIB/Quake2Complete` to depth 3) | - | - | `demo1.dm2` is the staged route | - |
| Serious Sam TFE/TSE | staged titles (+ `DSW/SeriousSamDemo.exe`, `DSW/SeriousSamSEDemo.exe`) | OpenGL; TSE also D3D8 | **in use** | §3/§4 | the staged demos are `Demos/auto-demo0001-0003.dem` + `auto-demoMP0001-2.dem` |
| Quake III | staged | OpenGL | **in use** | §4 | - |
| Unreal Gold, Deus Ex, Half-Life | staged | Glide / OpenGL / D3D7 | **in use** | §3/§4 | - |
| Max Payne | staged (+ `DSW/MaxPayneDemo.exe`) | D3D8 | staged, attended only | §2 D13 | - |

Other D3D-era demos in `DSW/` that could become scenes, *inferred* APIs, none researched:
- Sacrifice, Messiah, Rune, Re-Volt, Motocross Madness, the NFS demos, NOLF 1/2 (LithTech D3D).
- Alice and Star Trek Elite Force (Q3 engine, OpenGL).
- The Unreal II demo (UE2 D3D8), the Thief 2, Tribes 2 and Turok 2 demos, `Halo_Trial.exe`, the BF1942 demo.

Full games in `WXP/`: MDK 1 & 2, Messiah, Rune, Sacrifice, Drakan, Colin McRae 2.0, NFS Porsche, Re-Volt,
Forsaken.

---

## 6. Tools and exact commands

All of these talk to `.124`. Each one needs the `.124` rules: pacing, supervision, and no `vcrctl` during a D3D
title.

| tool | what it measures | exact invocation (as committed) |
|---|---|---|
| `EV/d3dplan_1112/onbox/gamerun.py` | one game: wrapper `.bat`, LAUNCH, timed GDI shots, `--console-exit`/WM_CLOSE/forced kill **by PID**, exits 9 after 120 s of agent silence (`gamerun.py:1-22`) | §2 D6, D7, D8 |
| `EV/d3dplan_1112/onbox/d3dprobe_paced.py` | `KMD/tools/d3dprobe_run.py` with `--pace 5000` (`d3dprobe_paced.py:1-6`) | `python3 .../d3dprobe_paced.py 192.168.1.124 render --full --res 1024x768 --bpp 32 -v`; `... perf --full --res 640x480 --bpp 16 --frames 300 -v` (`ONBOX:38-39`: 85.1 / 84.4 fps, vsync) |
| `EV/ss2_1204/tools/fillrun.py` | d3dprobe `perf --fill` cases, appended to `fill_1204.jsonl`; `--lab` arms the tiled lab (lab branch only) | `fillrun.py 1280x1024 16 "--tex 0 --zt" "--tex 0 --blend"`; `fillrun.py --lab 3 1024x768 16 "--tex 1 --zt"` (`fillrun.py:3-6`) |
| `EV/ss2_1204/tools/glidefill.py` | the same fill cases on Glide | see `SS2:112-128` |
| `EV/ss2_1204/tools/ss2.py`, `timedrun.sh`, `fpsring.py`, `hudburst.py` | SS2 driven step by step; ring → fps | §2 D1 |
| `KMD/tools/vcrlog.py`, `vcrphases.py` | ring fetch/decode; boot phases after a freeze | `tools/vcrlog.py fetch 192.168.1.124 --save <file>` (`ONBOX:27`); `vcrphases.py --prev` (`DES/G51.md:753-756`) |
| `BENCH/v56k_bench.py` | Q3/Q2/GLQuake/UE1/RtCW/CS/Serious Sam timedemos with stack attribution | `python3 scripts/benchmarks/v56k_bench.py --host 192.168.1.124 --titles <list> --resolutions <list> --depths 16,32 --configs 5`. **Always pass `--configs 5`**: the default walks AA configs 0-8 (`v56k_bench.py:2922`), and AA is supervised-only. Titles: `cs16, quake3[:retrogl\|allours], quake2[:...], glquake, ut[:glide\|opengl\|d3d], ut99[:...], rtcw[:...], unrealgold[:...], deusex[:...], serioussam[:opengl\|d3d][-speed\|-normal\|-quality], serioussam2[...]` (`v56k_bench.py:2143-2161`) |
| `BENCH/v56k_sweep.py` | `v56k_bench` across configs with reboots | `--host 192.168.1.124 --configs 5 --titles quake3 --resolutions ... --depths 16,32 --attempts 3` (`v56k_sweep.py:182-204`). Its `--configs` default is also every AA config, `5,0,1,6,7,2,3,4,8` (`v56k_sweep.py:183`), so pass `--configs 5` |
| `BENCH/lan_check.py` | timedemo, shot and MP soak per LAN title | `--host 192.168.1.124 --titles q3,q2,cs16,... --server 192.168.1.196 --soak 300 --outdir scripts/benchmarks/results/v56k_lan_192.168.1.124 [--env K=V]`. Titles: `q3, rtcw, sof2, jka, dmc, tfc, q2, sof, cs16, ut99, q1, q1voodoo, ra2, turok2` (`lan_check.py:1099-1100,1363-1374`) |
| `BENCH/lan_sweep.py` | every desktop shortcut, as a person starts it | `--host 192.168.1.124 --only "<regex>"` (`lan_sweep.py:414-419`). D3D shortcuts only with a person watching |
| `BENCH/v56k_stability.py` | resumable per-title stability campaign with driver health between steps | `--host 192.168.1.124 --plan voodoo-cleanroom/vcr-kmd/evidence/stability_1204/plan.json --outdir scripts/benchmarks/results/v56k_stability_1204 [--only ...] [--start ...]` (`v56k_stability.py:478-484`) |
| `BENCH/d3_timetest.py` | Descent 3 `-timetest` → `fps.txt` | `--host 192.168.1.124 --out <dir> --demo Secret2.dem --width 1280 --height 960 [--env FX_GLIDE_SWAPINTERVAL=1] [--extra "-framecap 85"]` (`d3_timetest.py:6-8`) |
| `BENCH/utbench_sweep.py` | UE1 UTbench per device via `fps.txt` | `utbench_sweep.py 192.168.1.124 --devices OpenGLDrv.OpenGLRenderDevice,D3DDrv.D3DRenderDevice` (`utbench_sweep.py:82-86`) |
| `BENCH/v56k_tune.py` | the per-box max-quality configs (14 titles + Descent 3 registry) | `v56k_tune.py --host 192.168.1.124 [--dry-run]` (`v56k_tune.py:64-98,241-242`) |
| `BENCH/benchmark_runner.py` (`benchmarks.json`) | the retro-benchmark skill suite (Q3/UT/DX/SS/Giants/3DMark) | `--host <ip> --dry-run` first. Only dry runs exist for the V5 6000 (`RES/192.168.1.191_voodoo5-6000_20260912-093856/summary.txt`) |

**Designed, not built**, and needed for a trustworthy all-chip D3D loop:
- G78 frame record, `d3dbench.py` and `framestats.py`, and `Diag\D3DNoVsync` (`DES/G78.md:171-576`).
- G46 `D3DStats`, `D3DPerfTest`, `cputimes.c` and `d3dperf.py` (`DES/G46.md:183-406`).
- G82 harness fixes and `d3_timetest.py --renderer` (`DES/G82.md:304-366`).
- G73 scene book.
- G51 `D3DSli` (`DES/G51.md`).
- The tiled lab, which is on a branch (§0.3).

**A trap in today's instrument.** The flip counters count vsync'd flips only. All four 11-12 game sessions
logged `flips of 0` (`DES/G46.md:39-40`). So a title that presents without vsync reads 0 flips:
- UE2 stages `UseVSync=False` (G65, `D3DPLAN:246`).

For such titles, use the triangle count divided by the triangles per frame (what `fpsring.py` does for SS2) or the
game's own counter. The alternative is to stage vsync on, which is the user's choice anyway (G65).

---

## 7. Suggested order for the all-chip D3D loop (derived from the above)

1. **Host-only tooling first.** No box time, and it makes every later number trustworthy:
   - G82 §5.1 UE1 lane fixes (restore inis, read `fps.txt`, label fallbacks, refuse `serioussam:d3d`).
   - `d3_timetest.py --renderer`.
   - A generic ring-fps tool: per session, flips, or triangles over a per-title triangles-per-frame figure.
     `fpsring.py` hard-codes SS2's 1057 (`EV/ss2_1204/tools/fpsring.py:24`).
2. **One-chip baseline on the deployed driver.** This is G51 boot A (`DES/G51.md:747`). Collect it in one
   supervised session:
   - d3dprobe `render` and `perf --fill` at 1024x768 and 1280x960, x16 and x32.
   - SS2 `timedrun.sh` at 640x480 (MedSci), 1024x768 and 1280x1024.
   - JK and MotS ring runs.
   - The UT2003 flyby.
   - UT2004 `stat fps`.
   - UT 436 `ut99:d3d` against AmigaMerlin's one-chip rows.
   - Serious Sam TSE `serioussam2:d3d-quality` against `:opengl-quality`.
   - Descent 3 renderer 3 against 2.
   - A Thief II mission.

   Record the vcrdd/vcrmp md5, the Diag values, the mode, the refresh, the core clock and the CPU clock with
   every row (`DES/G51.md:758-759`).
3. **Settle the per-chip layout question.** Merge the tiled lab, run it measurement-only, and compare against
   `glidefill`. That decides whether G51's private chain must be tiled (the design assumes it is). It also decides
   how much of the 3.6x is layout.
4. **G51, S1 then S2** (`DES/G51.md:739-756`). After each, re-run the fill-bound titles first: SS2, JK, MotS,
   Thief, Shogo. Then H&D, Thief II and Red Faction. Max Payne goes last and only with the user.
5. **In parallel, the correctness and transport milestones** that UE2 and Halo need (`D3DPLAN:191-242`). There
   "highest quality" is blocked by correctness (G05/G07/G17/G18/G26/G44) and fps by transport (G52, G48, G53,
   G49, G47, G54). SLI only helps those titles once G46's split shows fill as the limit (`DES/G51.md:216-218`).
6. **After every D3D change, run the Glide/OpenGL guard:** `lan_check.py --titles q3,q2,cs16` and a
   post-GL D3D render (the 12-04 `postgl_d3d_*` steps). G01 and G03 were both found by that mix.

---

## 8. Caveats that change how a number may be used

- **Never compare hosts or stacks in one row** (`PLAN:25-26`; the repo's CLAUDE.md, "Benchmark numbers belong to the stack that produced them"). Record what ran on every row (`PLAN:30-32`), and quiesce the box first (`PLAN:33-34`). AmigaMerlin rows are a different kernel, Glide
  and HAL. The UT99 D3D rows are AmigaMerlin's HAL on one chip, from 09-16 and 09-24. `cpu_mhz` was not
  recorded in that CSV.
- **Vsync state.**
  - Glide/OpenGL: vsync on through the box-wide environment. Runs started by the agent need `--env` to match a
    desktop launch.
  - D3D: what each title asks for. UE2 stages off (G65). The user's choice is on (`PRIOR:476-485`).
  - At 100 Hz, double buffering quantises: CS 1.6's 49.0 is 100/2 (`NOTES:16-17`).
  - Decide once whether "beats the reference" is judged vsync on or off (open question 2).
- **Resolution.** FLEETRES follows the desktop, which moved from 1280x1024@85 (12-04) to 1024x768@100 (12-05).
  UT2003 picks its own 640x480 (G19). Every row must carry the mode the game actually opened, from its log or
  the ring's mode-set event.
- **Screens.** GDI cannot photograph a page-flipped D3D title reliably (`SS2:240-243`). Plain `vcrctl fbshot`
  hangs under D3D exclusive mode, so use `fbshot --probe` after the title exits, or the game's own screenshots.
  A Glide frame read through GDI is the tiled desktop surface, i.e. stripes (`BENCH/d3_timetest.py:14-18`).
- **The compat DB and `docs/staged-library.md` are 96 days stale for `.124`.** Their D3D verdicts are GeForce2
  measurements (§1). MOHAA and HaloCE have no `.124` rows at all.

---

## 9. Open questions

1. Which external V5 6000 numbers define "better than the online benchmarks"? The repo holds none. Possible
   reference sets: the AmigaMerlin 3.1-R11 rows on this box, our SpecPicks series, or period/community reviews.
   This one needs the user, or a web research step outside this read-only task.
2. Is "better" judged vsync on (the user's standing choice, and G78's method) or off (what the September and
   AmigaMerlin rows used)?
3. Does "highest quality" include FSAA? The user set FSAA off on 12-05 (`NOTES:107-111`).
   `BENCH/benchmarks.json:28-44` says "4x FSAA is the whole point - keep it in". In-game AA is supervised-only.
4. Should UE2's 16 bpp policy (G19) be overridden per box for "highest quality"? The plan recommends 16 bpp
   until M4 (`D3DPLAN:262-264`).
5. Should the 3DMark99 MAX/2000/2001 SE suites be installed in the build VM and staged, as era D3D scores? They
   need `-batch` flags confirmed and possibly registration (`BENCH/benchmarks.json:202-252`).
6. What are the deployed build's full Diag values (`D3D32`, `D3DBigTex`, `LogLevel`, `LogEntries`) after the
   12-05 d3dsafe deploy? NOTES records `D3DSafe`=3 and LogLevel 2 only (`NOTES:174-176`).
7. Why does Halo's `-timedemo` never end on this HAL, and does it end on another box? Without that, Halo has no
   engine-timed benchmark (`ONBOX:42`).
8. Is the 16 bpp half-rate flip (G59) real on silicon? It decides whether 16-bit D3D titles are capped at
   ~42-50 fps after SLI (`D3DPLAN:339`; `ONBOX:38`).
9. Does the tiled-layout explanation hold (`SS2:138-139`)? The lab is on an unmerged branch.
10. G51 states it "buys nothing today" (`DES/G51.md:29`). That is true for UE2 and Halo, but contradicted for
    SS2 and JK by the 12-04/12-05 measurements. Should G51 move ahead of G47 for the DX5/6 titles, given the
    plan's M4 order (`D3DPLAN:231-242`)?
11. Does UE1's `-benchmark -seconds=N` exit for Unreal Gold and Deus Ex? It never exits for UT 436
    (`BENCH/v56k_bench.py:1318-1320`).
12. Turok 2 crashed in `Video_3DFx.dll` at 00:56 on 12-05 (§3). Was it in the user's session or a test, and does
    it repeat?
13. The library still lacks Turok 2's `[glide]` per-box section (`NOTES:84-86`) and has the SoF VOLID collision
    (`EV/stability_1204/notes.json`). Both are staged-library fixes, outside this driver loop.
