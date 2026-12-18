# g2on3 as `.124`'s system32 `glide2x.dll` (2026-12-18, clean-room lane)

On 2026-12-18 the user chose to install our Glide 2 layer in system32 ("swap it now").
- **Installed:** `glide2x.dll` = g2on3 `2902ff25` (fork branch `retro3dfx-g2on3` `79983c9`; the DLL is
  `../../perf_1217/g2on3/glide2x_g2on3_79983c9.dll`).
- **Rollback:** AmigaMerlin's DLL is kept beside it as `glide2x_am31.dll` (`a0d0841a`).
  `FILECOPY C:\WINDOWS\system32\glide2x_am31.dll|C:\WINDOWS\system32\glide2x.dll` puts it back.
  Glide 2 is a user-mode DLL, so no reboot is needed.
- **Setup for every run below:** each title starts from its own desktop launcher; cfg 5; four
  chips; no reboot.

| title, launcher | log | picture (`fbshot --clut`) |
|---|---|---|
| Unreal Gold, `Play Unreal Gold - Voodoo.bat` | `Found Glide: ... g2on3 0.1` **twice** (the 320x200 open, shutdown, re-open) | intro scene, 640x480, colour table `ramp`, 22 flips (`ug_g2on3_a/`) |
| UT 436, `Play Unreal Tournament 436 - Voodoo.bat` | g2on3, `grSstOpen Res=7 Ref=6 (X: 640 Y: 480)`, `Glide shut down` on WM_CLOSE | intro flyby, 640x480, colour table `ramp` (`ut_launcher/`) |
| Deus Ex, `Play Deus Ex.bat` | g2on3, opened at 1024x768 (`Res=12`) and again at 800x600 (`Res=8`) | logo scene, 1024x768, 61 flips (`dx_launcher/`) |
| Carmageddon 2, `Play Carmageddon 2 - Voodoo.bat` (`CARMA2_HW.EXE`, BRender's Glide 2 driver) | no game log; the launcher refuses to start without a system32 `glide2x.dll`, and here it found ours | intro movie written to the linear framebuffer, 640x480, colour table `ramp`; WM_CLOSE closed it in 54 s (`carma2_g2on3/`) |

**Unreal Gold's re-open, A/B in the same session.** `ug_ab.py`: launcher start, 90 s watch,
fbshot at 60 s, WM_CLOSE.

| arm | `Found Glide` | frame | WM_CLOSE |
|---|---|---|---|
| g2on3 (`ug_g2on3_a/`) | 2 | 640x480, 22 flips | ignored at the intro, killed after 60 s |
| AmigaMerlin (`ug_am_a/`) | 2 | 640x480, 19 flips | the same |

Both translators survive the re-open on today's stack. AmigaMerlin's hang in its second
`grSstWinOpen` (retro-3dfx FINDINGS 2026-09-28) did not reproduce on this vcr-kmd + Glide 094 C
stack. The intro ignoring WM_CLOSE is the game, not either DLL.

**A finding about the test, not the driver.** The first sequenced run (`run_launchers.sh`)
started UT's launcher console while Unreal Gold was still running. The console took the focus and
Unreal raised `Assertion failed: RenDev ... UWindowsViewport::EndFullscreen <- WM_KILLFOCUS`.
Taking the focus away from a fullscreen UE1 game crashes it. Never start the next title until the
previous one has gone. `ug_ab.py` waits for that.

`title_run.py` is the generic form of `ug_ab.py`, taking label, md5, dir, launcher, image and log.
