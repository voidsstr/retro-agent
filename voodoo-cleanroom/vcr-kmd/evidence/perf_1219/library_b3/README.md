# Library fix B3 on the fleet: no AmigaMerlin splash beside a game (2026-12-19/20, clean-room lane)

**The fix (B3, 2026-12-19).** The library shipped AmigaMerlin's 3dfx splash plugins as live files
beside two games:
- Carmageddon 2: `3DfxSpl.dll`, `3DfxSpl2.dll` and `3DfxSpl3.dll`;
- Unreal Gold: `System\3DfxSpl2.dll`.

Glide loads its splash plugin from the game's folder before system32. So on a vcr-kmd box those
copies replaced ours. The library now ships them as `<name>.dll.game`, and the launchers delete a
live copy (`scripts/fleet/stage-fleetres.py` `splash_inert`). Queue item H5 checks it on `.124`.

## `.124` (queue H5, 2026-12-20)

1. **Purge and resync** (`purge_resync.py`, `purge_resync_124.log`).
   - Both trees were removed, with the listing proving them gone. They held no savegames: the one
     `DATA\SAVEGAME\SAVE0` is the library's own file, same size and date.
   - Then `GAMESYNC RESET` + `START`. Result: state `done`, `failed_files` 0, 51 done + 176 gated =
     227 = the library's title count, 0 shortcuts changed, GAMERES verify 0 wrong and 0 absent.
   - Neither tree has a live `3DfxSpl*.dll`; both hold their `.game` copies.
   - The script itself stopped at its DOOM 3 check, because `.124`'s `C:\Games\Doom3` is the
     benchmark campaign's own tree. DOOM 3 is gated on `.124`, and that tree has no library
     launchers. The script now reports that case instead of stopping.
2. **Carmageddon 2 from `Play Carmageddon 2.bat`** (`h5_carma2/`). `b3_title_check.py` ran it with
   `FX_G2ON3_LOG` set; `splash_loop.py` captured frames around it.
   - `CARMA2_HW.EXE` holds `glide2x.dll` (g2on3), `glide3x.dll` (our h5) and `3dfxSpl3.dll`. That
     plugin can only be system32's, our vcrsplash, since the tree has none. Neither AmigaMerlin
     plugin is loaded.
   - The overlay is 640x480 with a `ramp` colour table, and the intro renders (`fb_*.png`).
   - The g2on3 log has 2 lines and 0 `g2_unsupported`.
   - It was still running 60 s after the harness's WM_CLOSE. A second WM_CLOSE, sent a few minutes
     later, closed it in about 20 s, which a forced kill would not take. On 2026-12-18 and in H9 it
     closed within 54-58 s of the first.
3. **Unreal Gold from `Play Unreal Gold.bat`** (`h5_ugold/`).
   - `Unreal.exe` holds g2on3, our h5 Glide and our vcrsplash. **`3dfxSpl2.dll` is not loaded.**
   - GlideDrv runs at 1024x768 @ 85 Hz (g2on3 log: res 12, ref 7), colour table `ramp`, and the
     castle flyby renders (`fb_25s.png`). 0 `g2_unsupported`.
4. **Both titles are recorded `verified` on `.124`** in `compat.py`, with these frames as evidence.

## Our splash, seen on the card for the first time (`h5_carma2/loop_*.png`)

**Why a loop.** The splash plays for about 1.6 s straight after the board opens. On 2026-12-18
the first capture after the open (2.6 s) was already past it (`../../perf_1218/splash/onbox/`).
So `splash_loop.py` ran `vcrctl fbshot` back to back in a batch on the box while the game started.
- **Plain reads, no `--clut`:** with a Glide overlay up, a plain capture reads no colour table, so
  it cannot race Glide's gamma load at open.
- vcrctl refuses any read under multi-chip AA, and cfg 5 has none.

**What the 40 frames show** (`loop_log.txt`, `loop.json`):

| frames | time | what |
|---|---|---|
| 1-6 | 03:10:11-18 | the desktop, 1280x1024 |
| 7 | 03:10:19.8 | the desktop at 640x480 |
| 8 | 03:10:20.0 | stopped: "the SLI units changed during the read". This is the board opening |
| **9** | **03:10:20.9** | **the overlay, 8 flips during the read: the splash animation** |
| 10-37 | 03:10:22-32 | the overlay, black, no flips: the game loading |
| 38-40 | 03:10:38 on | the intro film |

Frame 9 shows the splash's opening phase. The amber square comes in from the lower-left corner and
the green one from the lower-right, in our art's colours
(`../../perf_1218/splash/splash_640x480_timeline_0-1500ms.png`). The upper half is black because
the read spans 8 flips: the top rows were read before those frames drew there. One frame per launch
is what this method gets. A clean frame of the logo itself needs a faster read or a held frame.

## Unreal Gold does not "ignore WM_CLOSE": it leaves fullscreen, and its GlideDrv cannot

Every Unreal Gold log since 2026-12-18 has the same lines:
- `WM_DisplayChange`, `WM_KILLFOCUS` and `EndFullscreen`;
- `Shutting down Glide`, then `Found Glide` again.

In each run the fullscreen frames were taken before the harness sent WM_CLOSE, and these lines first
appear in the log read after it. **INFERRED:** the WM_CLOSE sets them off. Neither the ordering nor
the logs prove it.

That includes `../../perf_1218/g2on3_sys32/ug_am_a/` on AmigaMerlin's translator, `ug_g2on3_a/`,
`ug_launcher/` and `../am_cleanup/h9_ug/`. Each of those logs was downloaded while the game still
ran, so none shows how the session ends. This one was read again after the game ended
(`h5_ugold/game_after_close.log`):
- g2on3 reopens Glide at 800x600, the windowed viewport's size (g2on3 log `res 8`).
- UE1 then logs `3d hardware initialization failed` and `Assertion failed: RenDev`
  (`WinViewport.cpp` line 1938). The stack runs through `WM_KILLFOCUS` / `EndFullscreen`.
- It ends with a critical error and `appExit`.

So, by that inference, WM_CLOSE makes UE1 leave fullscreen. GlideDrv cannot render windowed, and
Unreal Gold has no software fallback. AmigaMerlin's translator stopped in the same reopen on 2026-12-18. **This is
UE1's design, not g2on3's.** A harness must quit a UE1 Glide title through the game (its menu,
or `exit` at the console), never with WM_CLOSE. A player alt-tabbing out of it would meet the
same path. The UT 436 cells avoid it with their F10 `Exit` bind.

## The other boxes (2026-12-19/20)

- **`.133` and `.143` (2026-12-19):** purged and resynced, PASS (`purge_resync_133.log`,
  `purge_resync_143_184.log`).
- **`.184`:** the run on 2026-12-19 ended in `ConnectionResetError`. The box was off on 2026-12-20.
- **`.110`, `.145`, `.171`, `.186` and `.240` (2026-12-20 03:18):**
  - Each already had both titles' launchers byte-identical to the library's, and the `.game`
    copies. A sync since 2026-12-19 had delivered them.
  - Each still held the old live copies, because GAMESYNC never deletes.
  - None has 3dfx silicon, so nGlide runs there and never loads them. The launchers would also
    delete them at first launch.
  - Rather than purge two trees on boxes people play on (a purge takes any savegames with it),
    the four files were deleted directly and the folders listed: no live copy, `.game` copies
    intact (`live_plugins_cleared_1220.log`).
- **Not done:** `.123`, `.133`, `.143`, `.184`, `.197` (off), and `.243`, which belongs to the
  Voodoo 2 lane. Deleting the live copies on those can wait for their next start: their launchers
  delete them at launch anyway.

## Files

- `purge_resync.py`: the purge and resync, with every post-condition checked.
- `b3_title_check.py`: one title from its staged launcher, with `FX_G2ON3_LOG` set through a wrapper
  batch, `tasklist /m`, `fbshot --clut`, WM_CLOSE never forced, and both logs.
- `splash_loop.py`: back-to-back plain fbshots on the box around a `b3_title_check.py` run.
- `d3launch_check.py`: the B2 DOOM 3 launcher check.
