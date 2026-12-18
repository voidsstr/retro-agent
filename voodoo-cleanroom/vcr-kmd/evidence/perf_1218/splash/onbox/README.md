# vcrsplash on `.124` (2026-12-18)

**Staged:** our `3dfxspl3.dll` (`ea54675a`, fork `retro3dfx-splash` `b75f3e7`) replaced
AmigaMerlin's in system32. AmigaMerlin's is kept as `3dfxSpl3_am31.dll` (`28cb1868`).
**Rollback:** `FILECOPY C:\WINDOWS\system32\3dfxSpl3_am31.dll|C:\WINDOWS\system32\3dfxSpl3.dll`,
or set `FX_GLIDE_NO_PLUGIN=1`. No reboot is needed.

**Test:** UT 436 from `Play Unreal Tournament 436 - Voodoo.bat` (GlideDrv, then g2on3 and our h5
Glide). `splash_ab.py` ran each arm: `tasklist /m 3dfxspl3.dll`, then `fbshot --clut` 4, 8, 12 and
25 s after the board opened, then WM_CLOSE.
- **Both arms load their own plugin:** `UnrealTournament.exe ... 3dfxspl3.dll`.
- **Both arms give the game's intro on the overlay** at 640x480 with a `ramp` colour table
  (`ours/`, `am31/`). The mean brightness varies with the intro scene and when the shot lands, not
  with the arm: ours 10.6 / 0.7 / 20.1 / 18.1, AmigaMerlin's 12.3 / 21.0 / 5.8 / 28.7 (mean R).
- **UT closed in 2 s on WM_CLOSE** in both arms.

**Not yet seen:** the animation itself (about 1.6 s) on the card. The first overlay capture
(`catch0_t2.6.png`) is black, which is the splash's last frame or the game's first, and the
captures that follow are the intro. The off-box frames of what it draws are in
`../splash_640x480_timeline_0-1500ms.png`.
