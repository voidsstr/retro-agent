# Unreal Gold and Deus Ex: timed by the engine's own TimeDemo (queue H8)

**Clean-room lane, 2026-12-20.** UE1's `-benchmark -seconds=N` never exits, so until now
`v56k_bench.py` had no row for Unreal Gold or Deus Ex. (UT 436 has its own demo, UTbench.dem.)
Both engines carry a timedemo of their own. This folder proves how to drive each one without a
keypress, apart from one F10 for Deus Ex. It then runs H8: our Glide 2 translator against
AmigaMerlin's in both titles on the Voodoo 5 6000.

**Hardware results: pending.** `run_h8.sh` writes them into `round_*` here; the table goes below.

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

The two resolutions give the same picture in both titles:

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
