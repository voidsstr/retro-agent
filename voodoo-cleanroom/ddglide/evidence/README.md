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

Against the same scene on our Direct3D HAL (`vcr-kmd/evidence/perf_1207/prof`): 32.3 fps in all,
33.5 steady, vsync on. Uncapped is ~4x.
