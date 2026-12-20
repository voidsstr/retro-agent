# Unreal Gold and Deus Ex: timed by the engine's own TimeDemo (queue H8)

**Clean-room lane, 2026-12-20.** UE1's `-benchmark -seconds=N` never exits, so until now
`v56k_bench.py` had no row for Unreal Gold or Deus Ex. (UT 436 has its own demo, UTbench.dem.)
Both engines carry a timedemo of their own. This folder proves how to drive each one without a
keypress, apart from one F10 for Deus Ex. It then runs H8: our Glide 2 translator against
AmigaMerlin's in both titles on the Voodoo 5 6000.

**Hardware result (2026-12-20, `.124`, 4 chips, 16 bpp, no AA): our g2on3 beats AmigaMerlin's
translator in Unreal Gold by 2.6 % at 1024x768 and 3.5 % at 640x480, in every round, and ties it
in Deus Ex (134.2 against 134.4 fps, inside that title's ±4 % run-to-run spread).** Tables below
([Results](#results-on-124-2026-12-20)).

## The two methods (proven under Wine, software renderer)

### Unreal Gold 226: the castle flyby (`v56k_bench.UnrealGoldFlyby`)

    Unreal.exe Unreal.unr -nosound -EXEC=V56KTD.TXT        V56KTD.TXT:  timedemo 1 0 3

- UE1's launcher runs the `-EXEC=` file on the viewport once the map is up.
- `Engine.TimeDemo.DoSetup` (its script text is in the staged `Engine.u`) finds the flyby's
  `Path` point at Position 0. It splices in a `TimeDemoInterpolationPoint`, which calls
  `StartCycle` each time the camera passes it.
- Every pass after the first logs `Cycle #k: F FPS (N frames, S seconds)`. After cycle n the engine
  runs `exit` itself, with no keypress and never WM_CLOSE. (WM_CLOSE drops GlideDrv into a windowed
  re-open that fails: `perf_1219/library_b3`.)
- The row is the warm cycles (#2 and later), frames over seconds. Cycle #1 carries the texture
  uploads and goes in the notes.

| Wine run | cycles logged | exit |
|---|---|---|
| 640x480, `wine_unrealgold_640x480.log` | #1 535.0 fps (10381 frames, 19.40 s), #2 525.9 fps (10383, 19.74 s) | `appRequestExit(0)` |
| 1600x1200, `wine_unrealgold_1600x1200.log` | #1 124.2 fps (6448, 51.91 s), #2 124.0 fps (6437, 51.91 s) | `appRequestExit(0)` |
| bare command line, `wine_unrealgold_nomap_upack.log` | **none**, after 14 min | never (quit by hand) |

**Name the map.** The same bare command line (`Unreal.exe -nosound -EXEC=...`) opened `Unreal.unr` once
and `UPack.unr` the next time, although the ini says `LocalMap=Unreal.unr`. `UPack.unr` is Return
to Na Pali's intro: its flyby has no `Path` point at Position 0, so `DoSetup` finds nothing, no cycle
is logged and the game never exits. The bench always names `Unreal.unr`.

### Deus Ex 1.112fm: the opening cinematic (`v56k_bench.DeusExIntro`)

    DeusEx.exe -nosound -EXEC=V56KTD.TXT                    V56KTD.TXT:  timedemo 1
                                                                         open 00_Intro

- **Deus Ex ignores a map on its command line.** `DeusEx.exe 00_Intro ...` and `00_Intro.dx` both
  started at `DX.dx`, the menu (`wine_deusex_cmdline_map_ignored.log`, `wine_deusex_open_intro_640x480.log`).
- **From the exec file only an engine command acts.** `ShowIntro`, the player's own exec function,
  did nothing (`wine_deusex_showintro_ignored.log`). `open 00_Intro` loaded the intro at once.
- The console's TimeDemo (`Engine.Console`) logs `N frames rendered in S seconds. Min .. Max ..
  Avg F fps.` at every level change. So the intro's summary lands as it hands over to `dxonly`. It
  leaves out frames over half a second (loads), from the count and the time alike.
- F10, bound to `Exit` for the run only, quits the game cleanly. The bench keeps `User.ini` in a
  keep file and puts it back byte for byte after the cell, so F10 is the player's augmentation key
  again.

| Wine run | the intro's summary |
|---|---|
| 640x480, `wine_deusex_open_intro_640x480.log` | 26717 frames in 49.12 s, avg 543.87 fps |
| 1600x1200, `wine_deusex_open_intro_1600x1200.log` | 18615 frames in 133.55 s, avg 139.37 fps |

## How long a run takes: real time below 200 fps

Under Wine the two resolutions give the same picture in both titles (the V5 6000's own cycle times
are in [Results](#results-on-124-2026-12-20): shorter, and not fixed):

- Below 200 fps the flyby cycle is **51.9 s** and the intro **133.6 s** of real time.
- Above 200 fps the engine advances game time by 5.0 ms a frame, whatever the real interval:
  - Unreal Gold: 10381 frames x 5.0 ms = 51.9 s.
  - Deus Ex: 26717 frames x 5.0 ms = 133.6 s.
  - So at Wine's 500+ fps the same flyby takes 19 s of real time, and the intro 49 s.

The 5.0 ms floor is inferred from these numbers, not read from the engine's code. It agrees to
three figures in both titles. Every rate a Voodoo reaches is below 200 fps, so the waits are sized
from the slow figures:

- Unreal Gold: three cycles (one cold, two timed) and a 600 s budget. Past the budget the game is
  quit through its console.
- Deus Ex: F10 300 s after the launch. That covers start-up, two map loads and the 134 s intro.

## H8 on `.124`

`run_h8.sh` runs one clean cfg 5 boot (four chips, no AA) through `v56k_aa_round.py`, holding
autodeploy off the box for the whole run. The arms alternate ours, AmigaMerlin, ours, AmigaMerlin:

- **ours:** system32 `glide2x.dll`, our g2on3 `2902ff25`.
- **AmigaMerlin:** its translator, `system32\glide2x_am31.dll` `a0d0841a`, copied beside each game's
  exe by `stage_glide2.py` for that arm only (a game-local DLL wins) and removed again. The script
  refuses while a UE1 game runs and reads every copy back.

Cells, in every arm: an Unreal Gold warm-up, Unreal Gold 1024x768x16 and 640x480x16, a Deus Ex warm-up,
Deus Ex 1024x768x16. Each arm is its own `v56k_aa_round.py` run, and the round tool requires every
title's first cell to be a `*_warm` (a cold first run reads low).
Each game's own `Found Glide:` line names the DLL that really ran: `versions.json` names only system32.

## Results on `.124` (2026-12-20)

One clean cfg 5 boot, four chips, 16 bpp, no AA, 0.1.100 ICD not involved (both titles are
Glide 2 games). Rounds ran 05:57-07:18 in the order ours, AmigaMerlin, ours, AmigaMerlin. Every
cell's own log names the DLL that ran: ours `Found Glide: 2.60.00.0415 g2on3 0.1 (glide3
3.10.00.40404)`, AmigaMerlin's `Found Glide: 2.70 1.00.01.0106GXP`. Logs: `round_*/<cell>/`.

### Unreal Gold 226, castle flyby (fps = mean of cycles 2 and 3; cycle 1 is the cold one)

| arm | warm-up 1024x768 | 1024x768 | 640x480 |
|---|---|---|---|
| ours, round a | 180.2 | 180.4 | 207.2 |
| AmigaMerlin, round a | 175.3 | 175.8 | 200.2 |
| ours, round b | 180.3 | 180.1 | 207.3 |
| AmigaMerlin, round b | 175.8 | 175.5 | 200.2 |
| **ours / AmigaMerlin** | | **+2.6 %** (180.25 / 175.6, four runs each) | **+3.5 %** (207.25 / 200.2) |

The two arms never overlap: our slowest 1024x768 run (180.1) is 4.3 fps above AmigaMerlin's
fastest (175.8), and repeat runs agree within 0.3 fps. Every cycle of every run:
ours 179.8-182.3 at 1024x768 and 207.0-210.7 at 640x480, AmigaMerlin 175.2-177.2 and 199.8-203.1.

### Deus Ex 1.112fm, opening cinematic (one ~130 s pass, the engine's own Min/Max/Avg)

| arm, cell | frames | Avg | Min | Max |
|---|---|---|---|---|
| ours a, warm-up | 16948 | 129.5 | 40.7 | 335.7 |
| ours a, 1024x768 | 17618 | 134.9 | 47.8 | 334.1 |
| AmigaMerlin a, warm-up | 17192 | 131.3 | 47.4 | 372.9 |
| AmigaMerlin a, 1024x768 | 17329 | 132.4 | 53.0 | 374.7 |
| ours b, warm-up | 18135 | 140.1 | 51.7 | 335.2 |
| ours b, 1024x768 | 17297 | 132.3 | 41.3 | 339.3 |
| AmigaMerlin b, warm-up | 17488 | 133.7 | 49.3 | 372.2 |
| AmigaMerlin b, 1024x768 | 18295 | 140.3 | 50.6 | 366.8 |
| **mean of the four runs** | | **ours 134.2, AmigaMerlin 134.4** | | |

- **A tie.** The two arms' means differ by 0.2 %. Our runs span 129.5-140.1 and AmigaMerlin's
  131.3-140.3: a run of the same arm on the same boot varies by ±4 %, twenty times the difference. The warm-up cells count
  here because Deus Ex's warm-up is the same full intro pass as the timed cell.
- **The peak differs and the average does not.** AmigaMerlin reaches 366-375 fps in the intro's
  lightest frames and ours 334-339. Those frames are a few milliseconds each and barely move a
  130 s average. Our translator's fixed cost per frame is the likely reason; this round does not
  prove it.

### Summary

fps on `.124`, four chips, no AA. AmigaMerlin's translator is its Glide 2 to Glide 3 wrapper
(GlideXP, `glide2x_am31.dll` `a0d0841a`, staged beside each game's exe). Ours is g2on3
`2902ff25` in system32. Both run over the same h5 Glide and vcr-kmd, so the two arms differ
only in that one DLL. Unreal Gold: the mean of every run above (four at 1024x768, warm-ups included, and
two at 640x480). Deus Ex: the mean of its four runs.

| title | cell | AmigaMerlin's GlideXP | our g2on3 | ours against theirs |
|---|---|---|---|---|
| Unreal Gold 226 | 1024x768x16 | 175.6 | 180.25 | +2.6 % |
| Unreal Gold 226 | 640x480x16 | 200.2 | 207.25 | +3.5 % |
| Deus Ex 1.112fm | 1024x768x16 | 134.4 | 134.2 | -0.2 %, a tie |

### What the cycle times show about the method

On the V5 6000 a flyby cycle took 48.1-48.9 s at 175-182 fps and 42.7-44.1 s at 200-211 fps,
not Wine's 51.9 s, and a faster run drew more frames per cycle (8710-8770 at 1024x768 against
8550-8620 for AmigaMerlin). So a cycle is not a fixed amount of game time on hardware either.
The comparison is unaffected: both arms ran the same flyby and the engine computes each cycle's
fps from its own frame count and clock. The 600 s budget held for every cell.
