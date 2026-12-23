# Counter-Strike: Source v34 on .124 (V5 6000, vcr-kmd D3D HAL): research, corrected after review

> **Note (2026-12-23, 16:30).** Written by a research workflow before run 7. Where it says "another session", it
> means this folder's own runs. The handle-table blocker it ranks is fixed and verified: see `README.md`, run 7.
> The rings over 500 KB are kept xz-compressed (`ring_runs5to6.txt.xz`, `ring_r56.tsv.xz`, `pre/ring_before.txt.xz`).

Lane: **clean-room** (the vcr-kmd kernel driver and its DX7-level Direct3D HAL, driven by the Direct3D 9
runtime). Results belong to that stack.

Written 2026-12-23, about 15:30, on the dev host. This step contacted no fleet box. It wrote nothing to the share
and changed no repo file. It wrote only this file and `PLAN.md` beside it.

**Status.** The synthesis that this file corrects was written as a prediction. While it was under review, another
session ran the title on .124 under its own hold. The hold file is `~/.retro-fleet/autodeploy-holds/192.168.1.124.json`:
by "deployhold.py (voidsstr)", why "CS:Source v34 D3D test on the V5 6000 (operator: launch it, unattended OK)",
until 2026-12-23 17:01:16. Its six runs (14:31-15:14) answer most of the synthesis's questions.

Every result below is either that session's measurement, cited to the file that holds it, or arithmetic on those
files with its inputs shown. I ran nothing on the box. That session's own write-up is in progress in `E/README.md`.

| shorthand | absolute path |
|---|---|
| `Q` | `/home/voidsstr/development/retro-agent/.claude/worktrees/q2once` (this file is `Q/voodoo-cleanroom/vcr-kmd/evidence/perf_1223/css_v5/RESEARCH.md`) |
| `R` | `/home/voidsstr/development/retro-agent/.claude/worktrees/css-v5` (HEAD 31088869, which is on no remote branch yet; origin/master is 9defe940) |
| `V` | `R/voodoo-cleanroom/vcr-kmd` (line numbers below are from this tree) |
| `E` | `V/evidence/perf_1223/css_v5`: the other session's evidence, untracked in `R` |
| `L` | `/mnt/retro-share/Files/Games-Library/CounterStrikeSourceV34` |
| `F` | `/home/voidsstr/development/retro-3dfx/FINDINGS.md` |

`E` and this folder have the same relative path in two worktrees. Merge them when committing. No file names
collide: `E` holds README.md, css_bots.py, css_run1..6, pre/ and ring_*, and this folder holds RESEARCH.md and PLAN.md.

## Facts checked on the host

- **The profile hash is `dec95d42ad08a34d`, not `ee277ab842acd71b`.**
  - Source: `/mnt/retro-share/Utility/Retro Automation/fleet-inventory/NSC-C543575F526.json`, written 2026-12-23
    10:29:58 by agent 1.106.2. It reports 255 MB and a 1280x1024x32@85 desktop.
  - `R/docs/fleet-inventory.md:105` is stale: it is the 12-19 snapshot, taken while the saved desktop was 1024x768.
  - `_gamegate/dec95d42ad08a34d.txt` (11:43:31) has CS:S `run` on line 11 (the TEST override) and Halo `run` on
    line 175. The old hash's file still refuses the title: `_gamegate/ee277ab842acd71b.txt:11` reads "no
    CounterStrikeSourceV34 ram_mb not enough RAM (have 255 MB, needs 512) [rule]".
- **The D3D heap is about 61 MB, on chip 0.** Sources: `V/evidence/silicon/256mb/ddlab_vidmem.txt` (vidmem_total
  63959040) and the ring at each launch, "DirectDraw HAL: heap 0-3aff000 (60412 KB), primary at 3b00000"
  (`E/ring_runs5to6.txt` seq 121415).
- **The Diag values in the brief were read back on the box at 11:43:** D3D32=1, D3DBigTex=7, D3DSafe=19, D3DFeat=3,
  SliAA=0 and no D3DCmdFifo (`E/pre/precheck_1430.txt`). LogEntries and LogLevel were not read. The ring holds 16384
  entries (header of `E/ring_runs5to6.txt`), against a default of 1024 (`V/include/vcr_log.h:33`; the miniport reads
  LogEntries at boot, range 64-16384, `V/miniport/vcrmp_log.c:284-286`). So LogEntries is very probably 16384 on .124,
  set by someone else. This is UNVERIFIED until read.

## A. Answer

**Short version.** Everything in this list was measured by the other session.
- **It runs.** It starts from the staged desktop launcher and reaches its menu fullscreen at 1280x960x32@85 in
  about 30 s (`E/css_run1_bat/run.json`; frame `E/css_run1_bat/css_run1_bat_030s.png`).
- Source picks **dxlevel 60** (`DXLevel_V1` 60 in `E/css_run1_bat/reg_cstrike_Settings.json`).
- Valve's Video Stress Test (map `test_hardware`) needs `+sv_cheats 1` and runs at:
  - **14.64 fps** at 1280x960x32@85;
  - **25.49 fps** at 800x600x32@120;
  - **28.82 fps** at 640x480x32@120.
- **de_dust2 with 6 bots** at 800x600x32@120 loads and draws, but:
  - **most textures are missing**: geometry, models and HUD text are drawn white or as solid blocks;
  - it runs at **about 3-4 fps**.
  - The missing textures are gap **G42**: the HAL's 4096-entry surface handle table fills (B2).
- Every run closed through the game's own console, and left the desktop at 1280x1024x32@85 with no dialog.
- In six launches there was no freeze, no ContextCreate refusal, and no engine give-up.

| run | what | result | source |
|---|---|---|---|
| 1 | the staged `Play Counter-Strike Source v34.bat` | menu at 30 s; frames 30-300 s md5-identical (a static menu); console exit | `E/css_run1_bat/` |
| 2 | `+map test_hardware`, no sv_cheats | map drew; "Can't use cheat command bench_start in multiplayer, unless the server has sv_cheats set to 1" | `E/css_run2_vst/NOTES.md` |
| 3 | `+sv_cheats 1 +map test_hardware`, 1280x960x32@85 | "Average framerate: 14.64" | `E/css_run3_vst1280/console.log:185`, frame `_400s.png` |
| 4 | the same, 640x480x32@120 | "Average framerate: 28.82" | `E/css_run4_vst640/console.log:279`, frame `_380s.png` |
| 6 | the same, 800x600x32@120 | "Average framerate: 25.49" | `E/css_run6_vst800/console.log:373` |
| 5 | `+bot_quota 6 +bot_join_after_player 0 +cl_showfps 1 +map de_dust2`, 800x600x32@120, spectating | draws untextured; about 4.3 fps, then 3.3 fps (B3) | `E/css_run5_dust2_800/`, `E/ring_runs5to6.txt` |

**Prediction for what is still open.** This is not measured, and confidence is low.
- **After a G42 fix** the textures should come back. de_dust2 with 6 bots should still run at roughly **3-7 fps at
  any resolution**.
  - The reason: about 145 ms of each frame is spent outside the driver (B3).
  - That time is Source, its bots and the Direct3D 9 runtime's software transform and lighting. It does not depend
    on the driver or on the resolution.
- **With no bots** the map should run faster. How much faster is the main open number (`PLAN.md` step 6).
- **A playable match** (25 fps or more, sustained) on .124 as it is: no, under 5%.

**Why the frame rate is low.**
- **Stress test.** The figures come from the driver's per-256-frame profile (`E/ring_profile_vst.txt`; TSC
  1.954-1.956 GHz):

| | 1280x960 | 640x480 |
|---|---|---|
| frame | 67.9 ms | 34.6 ms |
| inside the HAL's D3D calls | 28.3 ms (FIFO-room waits 8.2) | 8.0 ms (room 1.1) |
| flips | 16.1 ms | 3.4 ms |
| outside the HAL | 23.4 ms | 23.2 ms |
| triangles per frame | 594 | 594 |

  - At 1280x960 the limit is single-chip fill: one VSA-100 of four renders (G51), at about 1 textured pixel per
    clock (G50).
  - At 640x480 the limit is the CPU. The 23 ms outside the HAL does not change with resolution. It caps the stress
    test at about 43 fps whatever the driver does (1000 / 23.2).
- **de_dust2, 6 bots, 800x600.** The figures are my arithmetic on the profile entries at the end of
  `E/ring_runs5to6.txt`, at 1.955 GHz.
  - **The 256-frame window** (seq 106513-106517) took 117,820,994 kc, which is 60.3 s:
    - 235 ms per frame (4.25 fps) in all;
    - about 86 ms inside the HAL's D3D calls (42,876,636 kc), of which about 10 ms were FIFO-room waits;
    - about 3.4 ms in flips (1,724,818 kc);
    - about **146 ms outside the HAL**;
    - 14,006 triangles and 32.5 DrawPrimitives2 calls per frame;
    - about 6.1 µs per triangle inside the HAL. That figure includes the full-table lookups of B2.
  - **The last 109 frames** (seq 121392) took 32.7 s by the ring's own timestamps (17184.614 s to 17217.348 s),
    which is **3.3 fps**.
  - **Reading:** the scene has about 24 times the stress test's triangles, and the time outside the HAL is about
    6 times as long. On this single 2 GHz Athlon XP without SSE2, Source, six bots, the listen server and the
    runtime's software vertex processing share one core.

**The facts this rests on:**
1. **v34 is Source 2006 and still ships the DX6 path.**
   - `L/bin/stdshader_dx6.dll` defines LightmappedGeneric, VertexLitGeneric, UnlitGeneric, WorldVertexTransition,
     Water, Sprite and DecalModulate. I checked with `strings -a`, matching whole lines.
   - `L/bin/dxsupport.cfg` level "60" (lines 53-100) sets "Unsupported" "1" (:56), "DefaultRes" "640" (:57) and
     "MaxDxLevel" "60" (:58).
   - Measured: Source chose 60 on .124. `E/README.md` gives the build as 3698.
   - Valve's wiki says dx60 and dx70 exist only on the 2004 and 2006 branches
     (https://developer.valvesoftware.com/wiki/Source_2006, https://developer.valvesoftware.com/wiki/Dxlevel). I read
     these only through search summaries (the pages return 403), so rate them "likely".
   - The Vogons posts p551741 and p551746 (a Voodoo 4 running HL2 "in DX6 mode") are UNVERIFIED (403).
   - A V5 6000 running HL2 at 1024x768: thread title only,
     https://hardforum.com/threads/3dfx-voodoo5-6000-agp-1024x768-2xfsaa-half-life-2-valve-corporation-2004-gameplay.1963038/
     (content UNVERIFIED).
2. **Our caps lead to level 60.**
   - The input that holds is the cube-map cap: there are no cube maps (TextureCaps 0x4007, `V/display/vcrdd_d3d.c:2434-2435`).
   - The extended caps are zeroed (`:2553`). With software vertex processing the runtime does the vertex blending,
     though, so whether Source checks this cap is UNVERIFIED.
   - There is no hardware T&L (DevCaps 0x0008ae50 in `V/evidence/d3dplan_1112/caps_124.txt`; `:2466-2470`).
   - There are 2 texture stages and 2 simultaneous textures (`:2569-2570`).
   - Source's rule as recalled from the shaderapi lineage: 70 needs cube maps, and 60 needs at least 2 stages and
     mipmapping. This is UNVERIFIED for this closed build.
   - The Voodoo 4/5 entry's "Unsupported" "1" (`dxsupport.cfg:7127-7135`) is inert.
     - No v34 binary contains the key name as a standalone string. I searched case-insensitively, in ASCII and UTF-16.
     - The word does occur inside longer messages, for example "Unsupported image format" in engine.dll,
       MaterialSystem.dll and shaderapidx9.dll.
     - Run 1 confirms it: autoconfig ran with VendorID 4634 (0x121A) and DeviceID 9, and chose 60.
   - Level "50" (`dxsupport.cfg:4-52`) also carries "Unsupported" "1" (:7), with "MaxDxLevel" "50" (:9).
3. **Direct3D 9 titles had already run on this HAL at 32 bpp**, with D3D32 and D3DBigTex armed.
   - Halo PC 1.10: `/mnt/retro-share/Files/Games-Library/Halo/halo.exe` contains "d3d9.dll" and "Direct3DCreate9".
     It reached its menu once `DisableRenderTargets` was set, rendered for 13 minutes, and closed on WM_CLOSE.
   - Thief II NewDark ran in-mission at 1280x960x32.
   - Sources: `F:3569` (heading "2026-09-28 (23:50) - Halo and Thief II on the V5 6000 (vcr-kmd, clean-room lane)")
     and `V/evidence/stability_1204/notes.json`.
   - 13 of the 15 titles that route to this HAL reach their menu (`V/evidence/perf_1205/reports/games.md:38`).
   - Microsoft: "The DirectX 9.0 runtime will supply hardware acceleration if the display driver is a DirectX 7.0
     or later driver" (https://learn.microsoft.com/en-us/windows-hardware/drivers/display/required-directx-9-0-driver-support).
4. **The HAL's throughput ceiling.**
   - One chip renders (G51).
   - By default there is no command FIFO (G47). Each triangle costs 27-45 uncached PIO stores and at least 3
     status reads (`V/evidence/d3dplan_1112/reports/perf.md:29-34`). For the PIO writes alone that is about 5-8 µs
     per textured triangle, an inference (`perf.md:29-31`).
   - The measured whole-DrawPrimitive cost is about 4 µs per triangle, covering software vertex processing and the
     HAL together (`.../reports/onbox.md:244-246`: "These numbers do not separate the two").
   - It fills about 1 textured pixel per clock (G50).
   - UT2003's flyby ran at 9.41 fps average and 2.07 fps minimum at 640x480x16, with 116.7 ms of every 123 ms in
     DrawPrimitive (`V/docs/d3d-plan.md:105`).
   - D3DCmdFifo was built on 2026-12-22. It is off by default and has never run on the card.
5. **RAM.**
   - The box has 255 MB, against the 512 MB in `requires.json`. 512 MB is Valve's **later** Steam figure (1.7 GHz,
     512 MB, DirectX 8.1: https://www.systemrequirementslab.com/cyri/requirements/counter-strike-source/11371).
   - The 2004 launch minimum was reportedly 1.2 GHz, 256 MB and a DirectX 7-level card. This is UNVERIFIED: I have
     only search snippets of https://www.techspot.com/news/14144-half-life-2-specs-revealed.html and
     https://developer.valvesoftware.com/wiki/Half-Life_2, and both pages return 403.
   - The gate's rules refuse the title on RAM (`_gamegate/ee277ab842acd71b.txt:11`). It is `run` in
     `dec95d42ad08a34d.txt:11` only through the TEST override (`R/scripts/gamegate/overrides.txt:10`).
   - Measured: both test_hardware and de_dust2 loaded at 255 MB.
6. **Where v34 has run.**
   - It joined a live internet server in game, fullscreen, on 192.168.4.138 on 2026-12-16. Sources: fleetbook change
     351, and recipe 137 `cs-source-internet-play-on-xp-use-the-v34-build-with-a-2019-` ("Proven: joined [v34] ...
     in-game fullscreen").
   - GAMESYNC deployed it to .110, .123, .145, .171, .186, .240 and .252 on 2026-12-19 (changes 361-364 and 366-368).
   - `R/docs/staged-title-patches.md:52` is a different build: the 2004 non-Steam HL2 rip, run with
     `-steam -steamlocal` on .240.
   - It had not run on .124 before today: `HKCU\Software\Valve\Source\cstrike\Settings` was absent at 14:30
     (`E/pre/precheck_1430.txt`).
   - The compat tables in `~/.retro-fleet/fleetbook.db` hold no CS:S rows (read with mode=ro).

**Checked and not a blocker:**
- Every import of hl2.exe and of every DLL in bin/ and cstrike/bin is either an XP SP3 system DLL or ships in the
  tree. The one exception is bugreporter's trktooln.dll, which is never used.
- The RevEmu Steam.dll and steamclient.dll import only system DLLs, so their C runtime is linked in statically.
- The renderer uses d3d9.dll only; there is no d3dx9.
- The Valve binaries were built with VS2003 (linker 7.10), and the RevEmu pair with VS2010.
- Whether RevEmu needs SSE2 is settled: it ran on a CPU without SSE2, whose features read "AuthenticAMD SSE MMX
  3DNow RDTSC CMOV FCMOV" (`E/css_run2_vst/console.log:21`).
- The listen server contacts the public masters, for example "Adding master server ..."
  (`E/css_run3_vst1280/console.log:50-53`). That does no harm in a test. `sv_lan` exists in engine.dll, so local
  tests should pass `+sv_lan 1`.

**The "minimum requirement of DirectX 7.0" message is not a capabilities verdict.**
- It is the last of the video-mode failure strings in `L/bin/engine.dll`.
- Users have seen it on a GeForce4 Ti 4200, a DX8 card
  (https://forums.tomshardware.com/threads/video-card-failing-at-counter-strike-source-startup.1050073/).
- It has not appeared on .124.

## B. Blockers, ranked

Ranked by cost times likelihood, with the stall first by cost, as the review asked. B2 was measured after the review.

1. **A stall or freeze of the Direct3D path** (likelihood unknown; highest cost).
   - **Evidence:**
     - The only Direct3D freeze on this HAL was Max Payne on 2026-10-04.
       - `V/evidence/d3dplan_1112/reports/history.md:67-76`: "The cause is not established. Because of it, .124 is
         "blk" for every Direct3D title".
       - The hypotheses H1-H6 are still open (`:372-377`), and the ring was not captured (`:352`).
       - Plain `taskkill` (WM_CLOSE) "did not return within 60 s; two taskkill processes left waiting" (`:347`).
         Only "taskkill /f at high priority ended the game in ~3 s" (`:351`).
     - Max Payne stays blocked until M1.4 (G04) (`V/docs/d3d-plan.md:161-163`, commit 31088869).
     - CS:S has had six launches and about 40 minutes of Direct3D play with no freeze (`E/README.md`, "Driver notes").
   - **What a script sees:**
     - PING unanswered for more than 120 s while TCP 139 answers;
     - the console exit and one WM_CLOSE leave hl2.exe alive;
     - with bots on the map, consecutive frames are identical.
   - **Fix:** none known, because the cause is unknown.
     - Never run vcrctl, vcrlog or fbshot while hl2.exe exists (`d3d-plan.md:164`).
     - Close with one bounded WM_CLOSE, then one high-priority forced kill, then PROCKILL by PID, and never re-send
       any of them (`PLAN.md` step 5).
     - A wedged agent on .124 has needed a person before.
2. **Textures missing in a real map: the surface handle table fills (G42)** (certain in de_dust2; measured).
   - **Evidence:**
     - Run 5's last 16,384 ring entries hold:
       - 114 "surface handle table full" warnings, for handles 6042-6155 between 17198.6 s and 17216.0 s
         (`vcrdd_d3d.c:129`);
       - 16,215 "texture N refused: surf 00000000" warnings, for 134 distinct handles in 4717-6148
         (`E/ring_runs5to6.txt`).
     - The table has 4096 entries (`MAX_HANDLES`, `vcrdd_d3d.c:50`), and it names every mip level
       (`V/evidence/d3dplan_1112/designs/G42.md` §0).
     - A handle that is missing from the table is drawn untextured (compute_regs, `vcrdd_d3d.c:940-964`).
     - The frames agree: the world and the models are white, and the HUD text is solid blocks
       (`E/css_run5_dust2_800/css_run5_dust2_800_00.png`, `_04.png`).
     - A lookup of a missing handle in a full table visits all 4096 slots (`vcrdd_d3d.c:137-149`; G42.md §0 item
       3), so the refused textures also cost CPU time inside the HAL.
     - The warnings filled the ring: 16,329 of its last 16,384 entries are WRN. The start of run 5 was lost: its
       load, its ContextCreate and its Z-pitch lines.
     - The menu and the stress test were textured (`E/css_run1_bat/css_run1_bat_030s.png`,
       `E/css_run2_vst/css_run2_vst_090s.png`). They create fewer surfaces.
   - **What you would see:** white world surfaces and block text in screenshots, and these two warnings in the ring
     after exit. `cl_showfps` cannot be read, because its font texture is refused too.
   - **Fix:** in the driver only.
     - G42 is listed at `V/docs/d3d-plan.md:338` as fixable, P2, size M, "not reviewed".
     - The proposed fix (`V/evidence/d3dplan_1112/reports/hal.md:202-212`): do not name mip sub-levels, grow the
       table, and log a high-water mark.
     - CS:S is the first title measured to hit G42, so its priority should be raised.
     - On the game side nothing is verified. mat_picmip is already 2.
3. **Speed** (certain; measured; see A).
   - **Evidence:** the stress-test figures, and de_dust2's roughly 146 ms per frame outside the HAL.
   - **What you would see:** the ring's `prof 256 frames` entries after exit; the engine's "Average framerate" line
     in console.log after a `+sv_cheats 1` stress test.
   - **Driver-side levers** (`V/display/vcrdd_d3d.c`, `vcrdd_3d.c`):
     - G42, which also removes the 4096-slot scans;
     - D3DCmdFifo on the card (G47);
     - strips and fans sent as strips and fans (P9, `V/evidence/d3dplan_1112/reports/runtime.md:559`);
     - two pixels per clock (G50);
     - SLI for Direct3D (G51, an XL job).
     - None of them removes the CPU time outside the HAL.
   - **Game-side levers:**
     - fewer bots (`PLAN.md` step 6 measures none);
     - 800x600, which gives 1.56 times 640x480's pixels for 12% fewer fps in the stress test.
     - The convars r_rootlod, r_3dsky, r_decals and mat_reducefillrate and the `-nosound` switch exist in these
       binaries; their effect is UNVERIFIED. Use `-nosound` for measurement only.
4. **RAM and paging during the map load** (likely to slow it; a small chance a map never loads).
   - **Evidence:**
     - Before run 1 the box had 255 MB with 124 MB available, a 384 MB pagefile, and 619 MB committed
       (`E/pre/precheck_1430.txt`).
     - The engine reports "Heap: 256.00 Mb" (`E/css_run2_vst/console.log:3`).
     - dxsupport puts the box in its lowest memory band (`L/bin/dxsupport.cfg:370-374`: "memory [0-250)", max 270 MB),
       which sets mat_picmip 2 and r_rootlod 1.
     - XP had 133-144 MB free when the agent started, and 75 MB with Halo running
       (`V/evidence/stability_1204/agent_death_1144/agent_log_excerpts.txt:18,32,86`).
     - CS 1.6 already pages on this box. Slow runs wait on the disk (about 90 MB read at about 4.8 ms per read,
       r = -0.95), and each run takes 71-84k demand-zero faults (`V/evidence/perf_1223/cswarm/README.md:46,51,71`;
       commit 8cecfee1, on origin/master).
     - The engine has the strings "Available memory less than 128MB!!! %i" and "Failed to allocate minimum memory
       requirement for game (%d MB)", and the switches `-heapsize` and `-minmemory`. What those switches change is
       UNVERIFIED.
     - Measured: both maps loaded. Run 5's first screenshot, at 193 s, already shows the map. Its load time was not recorded:
       there is no console.log and no load-time sample in `E/css_run5_dust2_800/`.
     - Paging may be part of the 146 ms (UNVERIFIED).
   - **What you would see:** minutes on the loading screen with the disk busy; hitching; the "Available memory" line
     in console.log; at worst a fatal dialog with one of those texts.
   - **Fix:**
     - The RAM upgrade. At 512 MB dxsupport moves the box to "memory [256-512)" (min 270, max 550 MB), which sets
       mat_picmip 1 and r_rootlod 1 (`dxsupport.cfg:376-382`). At 384 MB or more the gate's rules treat RAM as
       marginal.
     - Quiescing the box. A pagefile exists.
5. **Z-pitch render-target refusals** (certain; not fatal at dxlevel 60).
   - **Evidence:**
     - Every launch logs five of "SETRENDERTARGET (not drawn) refused: the Z buffer (pitch) does not fit a 32 bpp
       target" (`E/css_run1_bat/ring_run1.txt` seq 7751 and 7753-7756; 15 in `E/ring_runs2to4.txt`).
     - The fields (`vcrdd_d3d.c:1050-1063, 1155-1163`): why 3 means pitch; the Z pitch is 0x1400 (5120 bytes) at
       1280x960 and 0xa00 at 640x480.
     - So the refused target is wider than the screen's Z row. Which of Source's render targets it is, is UNVERIFIED.
     - A refused SETRENDERTARGET leaves that target undrawn (`vcrdd_d3d.c:2090`).
     - Nothing visible was missing at dxlevel 60 (`E/README.md`, "Driver notes").
     - The tiled targets read "3 shadows, 9264 resolves, 4 unresolves, 0 failed, 0 refused" (`ring_run1.txt` seq 7994).
   - **Fix:** in the driver, G10, G36 and G17: render-target textures with their own depth (`V/include/vcr_rtfmt.h:8-53`,
     `V/evidence/d3dplan_1112/designs/G10.md`). These are needed before any dxlevel above 60.
6. **Rendering defects that do not stop play** (likely; several). They cannot be judged in a real map until G42 is
   fixed.
   - **Mip "confetti"** on distant surfaces: split mip chains (G07). It was seen in UT2003, UT2004 and on some Halo
     rock (`d3d-plan.md:63,196`). `mat_mipmaptextures 0` exists in MaterialSystem.dll; whether it helps is UNVERIFIED.
   - **Flatter lighting:** there is no MODULATE2X (G05). TextureOpCaps is at `vcrdd_d3d.c:2565-2568`, and the op is
     drawn as MODULATE at `:733`. Source reads the capability ("m_SupportsOverbright"). The stress-test frames look
     dark (`css_run2_vst_090s.png`); whether that is G05 is UNVERIFIED.
   - **Decals may z-fight:** there is no ZBIAS (G22). Source reads "m_ZBiasAndSlopeScaledDepthBiasSupported" and may
     work around it; UNVERIFIED.
   - **Lines and points are not drawn** (G16; `:2041, 2046`).
   - **Textures more than 8:1 wide are refused** (G18; the aspect cap is at `:2559`). Source reads
     "m_MaxTextureAspectRatio" and may adapt.
   - **No stencil** (G35); level 60 does not use it.
   - The DX6 path reports missing materials it does not have: LightmappedGeneric_dx8, ShatteredGlass,
     ColorCorrection and Occlusion (`E/README.md`).
   - The driver work is milestone M2 (`d3d-plan.md:194-200`). The shortcut's `-novid` avoids the slow video path (G56).
   - Colour judgements from the agent's SCREENSHOT are provisional, because `vcrctl fbshot --clut` is forbidden
     while a Direct3D game runs.
7. **Video mode, for modes not yet tried** (low likelihood).
   - **Measured working:** 1280x960x32@85, 800x600x32@120 and 640x480x32@120. The device was created with a Z buffer:
     "ContextCreate 1: target e10000 (1280x960 pitch 5120, 32 bpp 3D), z 12c0000, pid 1892" (`ring_run1.txt` seq 7749).
   - **Untried:** 1024x768@100, any 16 bpp mode, and `-window`.
   - **Each launch makes three mode sets.** The game sets 60 Hz first and then the `-freq` rate 0.3-1.1 s later, and
     sets the desktop mode again at exit. Sources: `ring_run1.txt` seq 7667, 7712 and 7960; `E/ring_runs2to4.txt`
     seq 8009-9191. Those are the game's own switches, outside vcr_pace, so keep launches few.
   - **What you would see on a failure:**
     - engine.dll's sequence: "Failed to set video mode - resetting to defaults." / "Game will now restart with the
       new video settings." / "Failed to set video mode - falling back to safe mode settings." / "Failed to set video
       mode." / "This game has a minimum requirement of DirectX 7.0 compatible hardware." / "Video mode error";
     - #32770 dialogs;
     - hl2.exe restarting itself.
     - X8R8G8B8 with D16 is refused by ContextCreate (G10; `V/evidence/d3dplan_1112/onbox/README.md` run #4 returned
       0x8876086c with "ContextCreate refused: 32 bpp target with a 16-bit Z").
   - **Fix:**
     - Use only modes GAMERES lists (`E/pre/gameres.json`).
     - `-window` is a diagnosis, not a pass.
     - In the driver: G10 (`V/include/vcr_rtfmt.h:8-53`, ContextCreate in `vcrdd_d3d.c`).
8. **The 3D engine gives up, or a stale FIFO** (low likelihood; not seen).
   - **Evidence:**
     - This happened in the 11-12 session (G01, G02; onbox README runs #5-#8).
     - Today there was no give-up line, and the tiled targets read "0 failed, 0 refused" (`ring_run1.txt` seq 7994;
       `E/ring_runs2to4.txt` seq 8276, 8603 and 9225; `E/ring_runs5to6.txt` seq 121436).
     - D3DSafe bit 0 (the FIFO guard) is armed: "armed: Diag\D3DSafe 13" (`E/pre/ring_before.txt` seq 7505 and 7627;
       `E/ring_runs5to6.txt` seq 121409).
   - **What you would see:** black or partial frames while hl2.exe and the agent are both healthy.
   - **Recovery,** once hl2.exe is gone, in this order:
     1. `vcrctl fifo` (it only reads);
     2. `vcrctl fifo --guard`, which resets an ownerless FIFO (`V/tools/vcrctl.c:22-32`; `V/README.md:117`);
     3. as a last resort, the run #9 recipe, `EXECW 120 C:\vcr\vcrctl.exe modeseq 6000 1024 768 32 85`. It switches to
        a mode other than the desktop's, and the recovery came from the engine reset at that real mode set
        (`V/evidence/d3dplan_1112/onbox/README.md:34`).
9. **Settings persist** (certain).
   - **Evidence:**
     - Run 1 used no switches and still wrote the full autoconfig into `HKCU\Software\Valve\Source\cstrike\Settings`
       (`E/css_run1_bat/reg_cstrike_Settings.json`): AutoConfigVersion 1, ScreenWidth 1280, ScreenHeight 960,
       ScreenWindowed 0, ScreenMSAA 0, mat_picmip 2, mat_antialias 0, r_rootlod 1, r_shadowrendertotexture 0,
       r_waterforceexpensive 0, mat_hdr_level 0, VendorID 4634, DeviceID 9, DXLevel_V1 60.
     - The key also holds two empty "User Token" values.
     - `-dxlevel` rewrites the mat_* values as well, so deleting DXLevel_V1 alone does not restore the earlier state.
     - `-autoconfig` is another Direct3D launch with mode sets, not an undo.
   - **Undo:** restore the snapshot taken before the test, or delete that one key (`PLAN.md` step 10).
   - **The other key:** `HKCU\Software\Valve\Source\Settings` holds only two empty values, "User Token 2" and "User
     Token 3" (`E/css_run1_bat/reg_Source_Settings.json`). `L/bin/GameUI.dll` contains "EncryptedCDKey" (`strings -a`,
     case-insensitive, 1 hit), so never delete that key.
10. **The gate hash changes** (certain after a RAM change or a change of the saved desktop mode).
    - **Evidence:** the hash includes RAM in 16 MB steps and, on this box, the saved desktop mode: ee277ab8 at
      1024x768 on 12-19, and dec95d42 at 1280x1024 today.
    - **What you would see:** `publish_all.py --verify-only` reports 0 rows. The next GAMESYNC then refuses CS:S on RAM
      and loses Halo's override.
    - **Fix:** `@follows` lines (`PLAN.md` step 2), published before the next sync.

**Dropped: "RevEmu needs SSE2".** Refuted, because RevEmu ran on a CPU without SSE2. The swap to the 2009 pair is
dropped with it.

## D. Evidence, the library, and the CD key

**The evidence is already in `E`**, written by the other session:
- per run: run.json (no run.json for run 2), the PNGs, and the wrapper .bat;
- the flight-recorder dumps `ring_run1.txt`, `ring_runs2to4.txt`, `ring_runs5to6.txt` and `ring_r56.tsv`;
- the profile summaries `ring_profile_vst.txt` and `ring_profile_summary.txt`;
- `pre/`: gameres.json, precheck_1430.txt, proclist_before.json, ring_before.txt and vcrctl_info_before.txt;
- the Settings reads, which hold video values only;
- console.log copies, the runner `css_bots.py`, and `README.md`, the verdict in progress.

**Missing so far:**
- run 5's console.log and load time;
- a `.gitignore` containing `*.dmp`;
- `vcrctl reg` before and after.

New runs go in `E/plan/` (`PLAN.md`).

**Then record it in:**
- a newest-first entry in `F`;
- `V/evidence/perf_1205/reports/games.md`, which `R` already has modified, uncommitted;
- `V/docs/d3d-plan.md`: raise G42 with the run-5 evidence;
- the compat database, through `scripts/fleet/compat.py`.
  - Mark the title `verified` only from a fullscreen screenshot. Runs 1-6 are fullscreen GDI captures.
  - Say that de_dust2 draws without most of its textures.
  - Then run `python3 scripts/fleet/gen-staged-library.py`.
- the fleetbook: `scripts/retro_fleetbook.py log --host 192.168.1.124 --summary ...`.

Commit explicit paths from the worktree that owns each file, rebase on origin/master first, and push. Also log
the deployhold finding (`R/scripts/fleet/deployhold.py:63-65, 115, 119-120`):
- every CLI hold carries the holder name "deployhold.py (USER)", so a second CLI hold silently replaces the first;
- `release` lifts anyone's hold.

**What the result changes in the library:**
- **The current case is "runs, but not playable in a match".**
  - The other session keeps the override, and has reworded line 10's reason in `R`, uncommitted
    (`git -C R diff scripts/gamegate/overrides.txt`). The new text says "maps load and draw" and gives the
    stress-test figures.
  - de_dust2 draws without most of its textures, at 3-4 fps. Before line 10 is committed, either its reason should
    say so, or the user should choose to delete it.
  - Deleting it means: delete the line and republish; remove the tree from .124 by hand, because GAMESYNC never
    deletes (`rd /s /q`, check that the folder is gone, remove the shortcut); and file the cause under G42.
- **`requires.json`:** leave it alone. Its 512 MB is Valve's later figure, and one run at 255 MB does not justify
  changing how the rest of the fleet is gated.
- **A per-box setting**, if one is ever needed:
  - a ceiling for this one title: `HKLM\Software\RetroAgent\ResCap\CounterStrikeSourceV34` with W and H DWORDs
    (agent 1.105.0+);
  - or a launcher change. Nothing generates this launcher: a case-insensitive grep of `R/scripts` and
    `R/provisioning` for the title found only `overrides.txt` and `scripts/gamegate/evidence/spark_eval_2026-12-23.json`.
    So the route through `stage-fleetres.py` that the synthesis named does not exist for this title yet.
- **Any hash change:** add `@follows` lines and publish before the next sync.
- **`L/bin/vidcfg.bin`** is 20 bytes: the build PC's adapter GUID plus a DWORD.
  - Run 1 came up with this box's own adapter (VendorID 0x121A, DeviceID 9), so the file did not impose the build
    PC's settings. Its role is still UNVERIFIED.
  - Open question: whether the game rewrites `bin\vidcfg.bin` or `cstrike\cfg\config.cfg` on a box (`PLAN.md`
    step 7). GAMESYNC compares size and write time, so it would copy such a file again on every sync, and the box
    would never report 0 files written (CLAUDE.md, GAMESYNC section). That would affect all eight boxes that carry v34.

**The CD key ("also move that cd key to the azure keyvault if it works"):** nothing was done; this step was read-only.
- **No Counter-Strike: Source key was found anywhere I looked:**
  - not in the staged tree (searched case-insensitively);
  - not in the two install READMEs on the share (0 key-shaped strings);
  - not in the vault (no CS:S entry).
- **On .124 there is no key:** `HKCU\Software\Valve\Source\Settings` holds only the two empty User Token values
  (`E/css_run1_bat/reg_Source_Settings.json`).
- **The key found in four committed Dr Watson dumps is the Half-Life key.** It is vaulted as
  `fleet-gamekey-half-life-goty`. The master commit is 2f0cc5e0; 8da6103e is the same change on worktree-q2once.
- **This test cannot prove any key works.** v34 runs on the RevEmu Steam emulator, which never checks a CD key (an
  inference from the staged tree), so do not tag a key as verified on the strength of these runs.
- **If the user has the key they mean,** store it with:
  `python3 scripts/fleet/keyvault.py set fleet-gamekey-counter-strike-source --file <temp file, mode 0600> --tag game="Counter-Strike: Source" --tag verified=pending`
  - `--stdin` works instead of `--file`.
  - Check it with `keyvault.py show`, which prints metadata only, then delete the temp file.
  - Never put the key on a command line, never echo it, and never use `aisleprompt-kv`.

## Review

All 25 issues were checked against the files and accepted. One correction was adjusted. One premise of the task
was out of date: "nothing has run on the box yet" stopped being true at 14:31. I handled that by reporting the
other session's results with citations and inventing none.

| # | issue | resolution |
|---|---|---|
| 1 | [blocker] the plan collides with the test already running | Fixed. `PLAN.md` step 1 treats the live hold as someone else's test: touch nothing on the box, coordinate with the holder, use new names (`plan_*` in `E/plan/`). Adjusted: the read-only PROCLIST is allowed only if the holder cannot be asked. That session's six runs are now the evidence in A and B. |
| 2 | [major] deployhold "extend" and "release only if yours" | Fixed (steps 1 and 10). Extend only to a later `until`, keeping the reason. Release only if `why` and `until_text` still match what you wrote; otherwise leave the hold and tell its holder. |
| 3 | [major] the kernel stall is ranked and handled too lightly | Fixed. It is B1, by cost, with its likelihood unknown. The close (step 5) sends one bounded WM_CLOSE (`EXECW 20`), then `cmd /c start "" /high taskkill /f /pid` once, then PROCKILL, with no retries. Max Payne stays blocked (31088869). |
| 4 | [major] the "someone watches" precondition is obsolete | Fixed. Dropped, citing `d3d-plan.md:161-163` and 31088869. The STOP list now holds only checks a script can make. Identical frames are not used as a stall signal on a static scene. The variant ladder runs only with the user's go-ahead (step 9). |
| 5 | [major] the LogEntries change has no safe revert | Fixed. There is no instrumented boot. Step 3 records LogEntries and LogLevel. Any revert is `REGWRITE` to the recorded value, or `reg delete ... /v LogEntries /f` if it was absent, then read back; never REGDELETE. |
| 6 | [major] a restarted hl2.exe escapes the "game gone" check | Fixed. "Gone" now means PROCLIST shows no hl2.exe (case-insensitive) twice, 10 s apart, before any vcrctl or vcrlog. |
| 7 | [major] the extra watcher connection breaks one-connection-at-a-time | Fixed. One runner polls PROCLIST, WINLIST and PING sequentially, as css_bots.py does. There is no second poller. |
| 8 | [major] the desktop-mode restore has no named tool and skips the pace stamp | Fixed (step 5): `vcrctl pace-mark`, wait at least 5 s, `DISPLAYCFG get`, and `EXECW 60 vcrctl restore` only if the mode is wrong. hl2.exe's absence from the watchdog list (`R/agent/src/watchdog.c:38-40`, rescue at `:90-94`) is stated as a safety property. |
| 9 | [minor] the B.6 recovery changes the proven recipe | Fixed (B8, step 9): `fifo`, then `fifo --guard`, then run #9's modeseq to 1024x768. |
| 10 | [minor] no check for a killed Glide client | Fixed (step 3): `vcrctl info` exclusive_pid, and the ring checked for an HWCSETEXCLUSIVE with no HWCRLSEXCLUSIVE. Noted: the ring has wrapped (next_seq 121439, 16384 entries), so it can no longer show the whole boot. `pre/ring_before.txt` showed all 28 Glide sessions paired before run 1. |
| 11 | [major] the SliAA wording is ambiguous | Fixed: "any Diag change other than LogEntries; SliAA is never touched in this test". mat_antialias and ScreenMSAA stay 0 (run 1 wrote 0). |
| 12 | [major] the ranking and predictions are contradicted by measurement | Fixed. B is re-ranked as the review proposed: B.7 dropped, B.1 kept only for untried modes (B7), the Z-pitch refusals as B5. Added B2 (G42), which run 5 measured after the review, and replaced the prediction table with measurements. |
| 13 | [major] the fps measurement would be refused | Fixed. fps comes from the ring's `prof` entries after exit (D3DFeat bit 1 is armed), stress tests use `+sv_cheats 1`, and local runs add `+sv_lan 1`. cl_showfps cannot be read until G42 is fixed. |
| 14 | [minor] wrong resolution in the prediction | Fixed: 1280x960@85 is the target (GAMERES, `pre/gameres.json`); 1280x1024 is the desktop. |
| 15 | [minor] the 4 µs figure is misattributed | Fixed: 4 µs is the measured whole-DrawPrimitive cost including software vertex processing (`onbox.md:244-246`), and 5-8 µs for the PIO writes is an inference (`perf.md:29-31`). |
| 16 | [minor] wrong evidence for where Source has run | Fixed: fleetbook change 351, recipe 137, changes 361-368. `staged-title-patches.md:52` is a different build. |
| 17 | [minor] 512 MB is the later Steam figure | Fixed: labelled as the later spec, with its URL; the 2004 figure is marked UNVERIFIED. |
| 18 | [minor] fact 2's wording and reasoning are loose | Fixed: "no standalone key string"; the dxlevel argument rests on the cube-map cap; level 50's "Unsupported" "1" is noted. |
| 19 | [minor] citations and commit ids | Fixed: HEAD 31088869 and origin/master 9defe940 (the SPARK fallback); 2f0cc5e0 on master against 8da6103e on worktree-q2once; fa0edf3b noted as an unrelated Voodoo 2 README commit; `d3d-plan.md:161`, `vcrdd_d3d.c:2565-2568`, `F:3569`; the full hardforum URL; Vogons UNVERIFIED. |
| 20 | [minor] C1(d)'s fallback does not apply after a RAM change; the clock reset is missed | Fixed (step 2): the ee277ab8 line applies only while RAM is unchanged. After the swap: check the BIOS clock at the console (`F:3566`, `F:3618`) and run LICSTATUS again. |
| 21 | [minor] the B.7 swap has no undo | Fixed by dropping the swap: B.7 is refuted. |
| 22 | [minor] the GAMESYNC post-condition is incomplete | Fixed (step 3): read-only `GAMESYNC STATUS`, quoting titles_skipped. No RESET+START, which re-walks every title and re-merges every install.reg, Halo's key included. It is already satisfied (`pre/precheck_1430.txt`). |
| 23 | [minor] the baseline ring fetch is one huge EXEC reply | Fixed: `--after <seq>` for small reads. A whole-ring read goes to a file on the box and comes back with DOWNLOAD. |
| 24 | [minor] the console-exit focus check runs only once | Fixed: the runner checks the foreground before every key (css_bots.py `keys()`). |
| 25 | [minor] B.9's undo is too narrow | Fixed (B9, step 10): snapshot `cstrike\Settings` and restore it, or delete that one key. `-autoconfig` is not an undo. `Source\Settings` is never deleted. |

The review's "checked and correct" list was not touched: the import analysis, dxsupport lines 53-100, 370-374 and
7127-7135, the engine.dll strings, the hash and gate lines, the caps values, the 61 MB heap, `d3d-plan.md:63/:105`,
`games.md:38`, `runtime.md:206-229/:559`, `agent_log_excerpts.txt:18/32/86`, `cswarm/README.md:46/51/71`, the
config.cfg, server.cfg and de_dust2.nav details, the PXE `--arm` hold of 21600 s, .124's MAC, the keyvault syntax,
the Tom's Hardware thread and Microsoft's DX7-driver statement.
