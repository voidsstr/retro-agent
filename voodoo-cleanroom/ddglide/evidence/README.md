# ddglide on `.124`: the runs that brought System Shock 2 up on Glide (2026-12-07)

Box: `.124`, Athlon XP 2400+, Voodoo 5 6000 on vcr-kmd. SS2 is the staged retail 1.0 tree. The
scene is the standard arm: New Game, Start, then the opening tram ride at 1024x768x16. Glide ran
4-chip SLI (cfg 5, the box's unattended Glide setting). Each run's `ddglide.log` is the
translator's own log.

| run | build / change | what happened |
|---|---|---|
| run1 | first build | SS2 enumerated our device and Glide opened 640x480@120 Hz. The menu draws by locking the primary (front buffer). GDI shows it shifted, because GDI reads Glide's memory through its own mapping. Found: texture address 0 taken as "full", no frame grab without flips, no gamma control interface |
| run2 | address-0 fix, gamma control, front-buffer grabs | New Game screen correct (GDI view). `grLfbReadRegion` returns four squashed bands in SLI, so grabs moved to the read lock. **SS2 gave up at the 3D start: `IDirect3D3::CreateMaterial` was a stub** |
| run3 | Material3 + viewport background | textures created and loaded. SS2 stopped with "ERROR: Direct3d device driver does not accurately report texture memory usage" (read with `tools/winsnoop.exe`) |
| run4 | free video memory = pool - textures held | **in game: 99.9 fps (the 100 Hz cap)**, 1,056 triangles and ~510 draws a frame, 43 downloads, 0 evictions, no unimplemented call, clean exit. Frame vs our D3D HAL's: mean diff 0.52/255, 100 % of pixels within 8 levels |
| run5_launcher | the library's own launcher and DLL (prelaunch hook gated on `vcrmp` RUNNING) | the hook copied the DLL into place; 99.9 fps through 60 s of the tram ride; frame correct |
| run6_novsync | `ddglide.ini` swapinterval=0 (benchmark only; removed after) | **131.6 fps uncapped** (131.1-132.2 per 256 frames) |
| run7_3dnow_novsync | the 3DNow!/asm h5 `glide3x.dll` staged beside the game, swapinterval=0 (benchmark only; both removed after) | 132.4 fps uncapped (130.0-133.3): +0.6 %, noise. SS2 is now bound by the game's own CPU work |
| run8_movie | the main menu's Intro (and its hotkey 5) under the translator | no movie and no video DLL loaded (`tasklist /m`). **The off switch was broken:** with `ddglide.ini` enable=0 SS2 said "Your video card is not compatible with System Shock 2" (`h01_offswitch_not_compatible.png`) - the Direct3D runtimes import ddraw.dll's internal entry points, and in the game's process that name is this DLL |
| run9_passthrough | ddglide with all 22 of the system ddraw's exports (`ddg_fwd.c`), enable=0 | menu and the tram ride's 3D view on our Direct3D HAL (`p23_ingame_hal.png`), D3DIM.DLL loaded, AcquireDDThreadLock/ReleaseDDThreadLock forwarded. Intro and Credits start no movie on this path either, with the LG Video Renderer (`LGVID.AX`) registered or not: the movie fault is not the translator's. The menu offers 640x480, 800x600 and 1024x768 only (`p09_res_6.png`) |
| run10_1280x960 | `cam.cfg` game_screen_size 1280 960, translator on | the engine rejected it and ran the game at 640x480 (119.6-120.5 fps at the 120 Hz cap): the retail engine takes only its own three modes. Box `cam.cfg` restored to 1024 768 after |

Against the same scene on our Direct3D HAL (`vcr-kmd/evidence/perf_1207/prof`): 32.3 fps in all,
33.5 steady, vsync on. Uncapped is ~4x.
