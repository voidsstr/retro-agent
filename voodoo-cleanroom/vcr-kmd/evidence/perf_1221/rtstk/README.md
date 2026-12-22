# RtCW 1024x768x16 with call stacks - where the frame goes, inside the demo (2026-12-21, `.124`)

**Inside the timedemo, the drivers take 52.6 % of RtCW's frame: Glide 31.4 %, our ICD 21.2 %. One
Glide function, `__grDrawTriangleList`, takes 27.6 % on its own.** The flat profile this run was
taken to explain (`perf_1219/rtcw/prof_rtcw16q`: game 58 %, Glide 16 %, ICD 14 %, ntdll 6.7 %)
counted the level load and the frames after the demo as well. DOOM 3's profile had the same
fault (`../d3stk`).

## The run (`run_rtstk.sh`, 21:21-21:30)

- **Setup:** one clean cfg 5 boot (four chips, no AA) through `v56k_aa_round.py`. Lane
  `rtcw:allours`: ICD 0.1.104 `c8a1f86d` as the system ICD, h5 Glide 094i `877684c2` beside
  `WolfMP.exe`. RtCW at 1024x768x16 with the bench's own texture settings. This is the row that
  reads 101 fps against Wicked3D's 118 over the same Glide (`perf_1219/rtcw`).
- **Runs:**
  - warm-up: 421 frames in 4.5 s, 93.7 fps;
  - profiled (`RETROGL_PROF_STACK=1`): 4.1 s, 102.2 fps;
  - unprofiled: 4.0 s, 104.9 fps.
  The timedemo gives its time to 0.1 s, so a 421-frame demo resolves about 2.5 %. The profiler's
  cost is inside that.
- **After:** the box was put back as found: ICD `aa5b20e2` everywhere, Glide `d2c099dc`, no
  game-local `glide3x.dll` (`box_state_after.txt`, `local_glides_after.txt`).

## The demo's frames

The stack file has 953 frames with each frame's duration:

| frames | what | frame time |
|---|---|---|
| 0-82 | load, connect | up to 118 ms |
| **83-502** | **the timedemo: 421 frames, the game's own count** | **median 9.4 ms** |
| 503-952 | after the demo | 7.5 ms |

The report (`prof_rt_stk.report.txt`) is built with `--frames from:82,to:502`. That selection
holds 421 frames, 4.1 s, 2,080 samples, and 101.8 fps, matching the profiled run's 102.2.

## Where the demo's time goes

| module | share | per frame (9.74 ms) |
|---|---|---|
| `wolfmp.exe` (the game) | 36.9 % | 3.6 ms |
| **`glide3x.dll`** | **31.4 %** | **3.1 ms** |
| **`retroicd.dll`** | **21.2 %** | **2.1 ms** |
| `cgame_mp_x86.dll` | 5.6 % | 0.5 ms |
| `ntdll.dll` | 2.2 % | 0.2 ms |
| everything else | 2.7 % | 0.3 ms |

- **Glide is one function.** `__grDrawTriangleList` is 27.6 %, which is 88 % of Glide's share. It
  is the C triangle setup that TRILIST routes every `GR_TRIANGLES` list through. It assembles each
  packet and copies every vertex into the command FIFO, walking `tsuDataList` once for every float.
  The rest of Glide is small: `grTexSource` 0.5 %, `_grValidateTMUState` 0.5 %, `_grChipMask`
  0.3 %, `grDrawVertexList` 0.3 %, `_grCommandTransportMakeRoom` 0.2 %, `_grSstStatus` 0.2 %.
- **The ICD is spread out.**
  - emitters `emit_wgt0` 2.1 % and `emit_wgt0t1` 1.7 %;
  - clip test 1.9 % and SSE transform 1.8 %;
  - `fx_render_triangles_elts_batched` 1.3 %;
  - clipping (`clip_tri_4`, `clip_elt_triangles`, `interp_wgt0`) 2.2 %;
  - array binding and import (`_tnl_vb_bind_arrays`, `_ac_import_*`) 1.5 %;
  - texture and state updates (`_mesa_update_texture`, `fx_check_IsInHardware`,
    `fxSetup*TMU`, `fxDDTexBind`, `_mesa_HashLookup`) about 3 %.
- **The waits on the chip are not in the demo.** The flat profile's two biggest Glide entries,
  `_grBufferNumPending` 11.9 % and `_grSstStatus` 11.2 %, fall in the frames after the demo. Inside
  the demo, `_grSstStatus` is 0.2 % and `_grBufferNumPending` is under the top 40. So the CPU does
  not wait for the board in RtCW's demo at 1024x768x16; the frame is CPU work.
- **The kernel is not a cost:** all system modules together are 3.6 %.

## What it points at

Wicked3D reads 118 fps over the same Glide, 1.4 ms a frame less than ours. In the demo, our two
drivers spend 5.1 ms a frame between them.

- **`__grDrawTriangleList`, 2.7 ms a frame.** Glide 094j COPYPLAN (`../glide094j_copyplan`, gated on
  `.124` from 21:47) copies each vertex from a plan instead of walking the list per float. RtCW
  1024x768x16 is that gate's profiled cell, run five times in each arm.
- **Vertices sent.** The exact-strips candidate (`../icd0105_xstrips`, queued) sends k+2 vertices
  for k fan triangles instead of 3k, which shrinks both this function's copy and the bytes on the
  bus.
- **The ICD's 2.1 ms has no single target.** The largest items are the emit (3.8 %) and the
  transform/clip test (3.7 %).

## Files

- `run_rtstk.sh`, `cells_rtstk.json`: the run.
- `run_rtstk.log`: its output.
- `round/`: per-cell logs, `results.csv`, `versions.json` and the cfg 5 ring.
- `round.log`: the round's own log.
- `prof_rt_stk.txt`: the sampler's flat file.
- `prof_rt_stk.flat.txt`: the whole-run flat report.
- `prof_rt_stk.txt.stk.xz`: the stack records, xz; the raw `.stk` (487 KB, md5 `34a72b90`) is on
  the dev host in `~/.retro-fleet/v5-evidence/2026-12-21/rtstk/`.
- `prof_rt_stk.report.txt`: the demo-frames report. Made with:

      icdprof.py prof_rt_stk.txt --stacks prof_rt_stk.txt.stk.xz --frames from:82,to:502 --top 40 --callers 6 \
        --dll retroicd.dll=../icd0104/opengl32_retail_v0.1.104.dll \
        --dll glide3x.dll=../glide094i/glide3x_h5_094i_c_877684c2.dll \
        --exports ntdll.dll=... --exports kernel32.dll=... --exports msvcrt.dll=...

  The XP DLLs that name the exports are `.124`'s own, kept on the dev host in
  `~/.retro-fleet/xpdlls124/`.
- `box_state_*.txt`, `local_glides_*.txt`: the box before and after.
