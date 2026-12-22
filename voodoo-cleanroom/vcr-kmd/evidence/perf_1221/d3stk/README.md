# d3stk: where DOOM 3's demo frames go on four chips (2026-12-21, `.124`, clean-room lane)

**Result: the "unattributed kernel time" was not in the demo.** In the flat profile, 5.3 % of
the samples were in `ntdll.dll`. That time is DOOM 3's own `Sleep` (`ZwDelayExecution` <-
`SleepEx` <- `Sleep`, called from `doom3.exe`), and it runs after the timedemo, while the console
or menu runs at the engine's 60 Hz cap (16.5 ms frames). Within the demo's own frames, all
system modules together take 1.1 % of the samples, and `KiFastSystemCallRet` about 0.2 %. Research
item P2 (`voodoo-cleanroom/docs/research/v5-1219/01-doom3.md`: "about 8 % of the frame blocked in
the kernel, unattributed", from a flat profile) therefore has no kernel cost to remove: the flat
profile counted the frames after the demo. The demo's time goes to our ICD (51 %), our Glide
(24 %) and the game (23 %).

## What was run

`run_d3stk.sh`, one clean cfg 5 boot (four chips, no AA) inside the queue. ICD 0.1.104
(`c8a1f86d`, carrying `RETROGL_PROF_STACK`) was the system ICD, and h5 Glide 094i (`877684c2`) sat
beside `DOOM3.exe`. DOOM 3's timedemo ran at 640x480x32 with `image_useNormalCompression=1`.

| run | fps |
|---|---|
| warm-up | 12.2 |
| profiled (`RETROGL_PROF_STACK=1`, `RETROGL_PROF_FRAME=1000`) | 12.0 |
| unprofiled | 12.2 |

The profiler costs 1.6 %. The box was as found before and after (`box_state_*.txt`,
`run_d3stk.log`).

## Reading the demo frames

The `.stk` holds every frame. Frame times show the run's shape (`icdprof.parse_stk` `durs`):
- frames 0-2152: load and menu, 3-4 ms;
- frames 2153-2154: the load hitch, 584 ms and 545 ms;
- frames 2155-4300: **the demo**, 2,146 frames in 178.2 s = 12.0 fps, the timedemo's own number;
- frames 4302-4809: the console after the demo, 16.5 ms each, the 60 Hz cap.

`steady:400` selects almost the whole run, so the report uses the frame numbers:

    python3 scripts/benchmarks/icdprof.py prof_d3_stk.txt --stacks prof_d3_stk.txt.stk.xz \
        --frames from:2155,to:4300 --top 40 --callers 6 \
        --dll retroicd.dll=../icd0104/opengl32_retail_v0.1.104.dll \
        --dll glide3x.dll=../glide094i/glide3x_h5_094i_c_877684c2.dll \
        --exports ntdll.dll=<.124's ntdll.dll>  (also kernel32, msvcrt)

The report is `prof_d3_stk.report.txt`. The XP DLLs used for export names are not committed;
they are on the dev host in `~/.retro-fleet/xpdlls124/`. The raw `.stk` (9.1 MB) is in
`~/.retro-fleet/v5-evidence/2026-12-21/d3stk/`, and the repo keeps it as `.xz`.

## Where the demo's time goes (91,123 samples)

| what | share | functions |
|---|---|---|
| Glide's triangle setup (C) | 11.7 % | `__grDrawTriangleList` |
| the ICD compacting index lists | 8.1 % | `tnl_compact_drawelements` |
| clipping | 6.7 % | `clip_tri_4` 4.0, `interp_wg` 1.6, `clip_elt_triangles` 1.1 |
| transform and clip test | 5.3 % | `_mesa_sse_transform_points3/4_general` 3.6, `_mesa_x86_cliptest_points4` 1.7 |
| vertex emitters | 4.8 % | `emit_wg`, `emit_wgt0`, `emit_wgpt0`, `emit_wgpt0t1` |
| the DOT3 palette path | 4.0 % | `fxd3_ensure` 1.8, `fxd3PaletteForDraw` 1.1, `grTexDownloadPalette` 1.1 |
| Glide state validation | 1.8 % | `_grValidateState`, `_grValidateTMUState` |
| frame-buffer reads (DOOM 3's `_currentRender` copies) | 1.5 % | `grLfbReadRegionOrigin` |
| the game itself | 23.4 % | `doom3.exe` |
| all system modules | 1.1 % | `ntdll` 0.4, `opengl32` 0.5, `msvcrt` 0.2 |

## What it means for the candidates

- COPYPLAN (Glide 094j) targets the C triangle setup, the largest single driver item.
- D3SSE (ICD 0.1.105) targets the palette path's 4 %.
- XSTRIPS targets the triangle stream; the strips alone were DOOM 3's 3.4 % (chain 6, 2026-12-21).

Clipping and compaction together are 14.8 %, and no candidate touches them yet. They are the
next targets: clipping is research item P3 (a guard band; same document, expected +1.5 to
+3.5 %), and it was 7.2 % in 0.1.91 against 6.7 % here.
