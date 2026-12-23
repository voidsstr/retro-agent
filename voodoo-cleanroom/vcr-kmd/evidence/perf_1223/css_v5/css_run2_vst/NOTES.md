# Run 2 - Video Stress Test without sv_cheats (2026-12-23 ~14:38-14:44)

`hl2.exe -game cstrike -novid -fullscreen -w 1280 -h 960 -freq 85 -condebug +map test_hardware`, through
gamerun.py (frames at 30-200 s). The host runner was stopped at ~200 s, once the frames showed the game back
at its menu, so there is no run.json. The game was then closed through its own console (TILDE, `exit`,
RETURN, with hl2.exe in the foreground). Desktop afterwards: 1280x1024x32 @ 85, no dialog.

- The map loaded and drew (frames 090s/120s, at dxlevel 60).
- **Nothing was measured:** `test_hardware` calls `bench_start`/`bench_end`/`bench_showstatsdialog` through a
  point_servercommand, and the console says `Can't use cheat command bench_start in multiplayer, unless the
  server has sv_cheats set to 1` (console.log). The flythrough still ran to its `disconnect`. Run 3 adds
  `+sv_cheats 1`.
- console.log also shows `Heap: 256.00 Mb` on this 255 MB box. `1 CPU, Frequency: 2.0 Ghz, Features:
  AuthenticAMD SSE MMX 3DNow RDTSC CMOV FCMOV` (no SSE2). The dx60 material errors (LightmappedGeneric_dx8,
  ShatteredGlass, ColorCorrection, Occlusion) are the shaders a dxlevel-60 run does not have.
