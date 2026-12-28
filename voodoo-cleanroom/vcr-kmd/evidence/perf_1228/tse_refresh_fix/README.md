# Serious Sam's refresh must exist at the mode it runs at (2026-12-28, `.124`)

Fix: `agent/shared/gameres.h` `gr_se1_rate()` - FR_SE1HZ / `%SE1HZ%` is the desktop
rate only where the driver lists exactly that rate at FR_W x FR_H, else the per-target
FR_HZW (when listed), else 0. Before this, both writers handed Serious Engine 1 the
persisted desktop rate unconditionally; at a mode that lacks it the engine's mode set
fails (DISP_CHANGE_BADMODE) and it runs its 640x480 "recovery mode 0". The failing case
on this box is in `../matrix_gaps/` (TSE asked for 1600x1200 at the desktop's 100 Hz;
the driver lists 70 at most there).

After: FLEETRES.EXE `1640cb78...` published to the library (46 titles) by
`stage-fleetres.py`; TFE + TSE purged on `.124` and redeployed by GAMESYNC (state done,
failed_files 0, 52 copied + 176 gated = 228 = the library; gameres_verify_wrong 0).
Every launch below is from the title's own `Play ... .bat`; frames are `vcrctl fbshot
--clut` (what the monitor gets), halved for size.

| file | desktop persisted | launcher wrote | engine log | live mode |
|---|---|---|---|---|
| `tse_1600x1200_launcher.png` | 1600x1200@70 | `sam_iScreenSize 1600x1200`, `gap_iRefreshRate=70` | `CDS: mode set to 1600x1200x0` | 1600x1200@70, window "Serious Sam (FullScreen 1600x1200)" |
| `tse_1280x960_launcher.png` | 1280x1024@85 (the box's normal) | 1280x960, 85 | `CDS: mode set to 1280x960x0` | 1280x960@85 |
| `tfe_1280x960_launcher.png` | 1280x1024@85 | 1280x960, `gfx_iRefreshRate=85` | `CDS: mode set to 1280x960x0` | 1280x960@85 |

The desktop was put back at 1280x1024x32@85 with `DISPLAYCFG set` afterwards.
Note: on this box the launcher's own target never produced the bad pair (a tube's target
is the largest 4:3 mode at or below the desktop, and the driver lists the desktop rate
there); the fleet cases the fix covers are a non-native LCD desktop (1024x768@75 on a
1080p60 panel -> native target, 75 not listed) and a 5:4 desktop over a 4:3 target whose
rates differ - both pinned in `tests/native/test_gameres.c::t_ssam_rate_is_listed_at_the_run_mode`.
A resolution chosen later in the game's own Video menu is still not covered.
The TSE tree's main menu shows "THE FIRST ENCOUNTER" under the logo on a fresh
PersistentSymbols.ini - observed, not investigated.
