# Serious Sam TSE flat profile, ICD 0.1.100 + h5 Glide 094i (clean-room lane, `.124`, 2026-12-21 23:22-23:38)

**What this step was meant to be, and what it is.** `run_tsestk.sh` was written to take a
frame-gated profile of Serious Sam TSE 1024x768x32 (the Speed preset) on ICD 0.1.104, with call
stacks. What actually ran is **ICD 0.1.100** (`aa5b20e2`, the box's own system ICD), with h5 Glide
094i `877684c2` beside `SeriousSam.exe`. TSE's bench lane (`serioussam2:opengl-speed+ours`) uses the
system ICD and stages no ICD of its own, so `V56K_CLEANROOM_ICD` had no effect. 0.1.100 ignores
`RETROGL_PROF_FRAME` and `RETROGL_PROF_STACK`. **What this step yields is a flat, whole-run profile
of 0.1.100 + 094i.** The stack profile on 0.1.104 is `../tsestk2/`.

| cell | fps |
|---|---|
| `tse_warm` | 50.8 |
| `tse_stk` (profiled) | 51.7 |
| `tse_t` (not profiled) | 52.4 |

## Two traps, both now guarded in `../tsestk2/run_tsestk2.sh`

- **The stack file this step downloaded was a stale one.** `prof_tse_stk.txt.stk` from this run is
  byte-identical (md5 `797a1cd2...`) to `../../perf_1220/stkprof/prof_tse_stk.txt.stk.xz`
  unpacked. 0.1.100 writes no stack file. The file of the same name that `perf_1220/stkprof` had
  left on the box was fetched as if it were this run's. That file put Glide's samples at
  `6e44xxxx`, which is 094g `d2c099dc`'s base, not 094i's `63040000`. It is deleted here; the 12-20
  folder keeps the original. tsestk2 uses a new file name, deletes both files on the box before the
  run and checks they are gone, and requires the profile to carry 0.1.101+'s `# mod` lines with
  Glide at `63040000`.
- **The first symbol resolution used the wrong ICD.** `run_tsestk.sh` resolved `retroicd.dll`
  against 0.1.104's DLL. 0.1.104 and 0.1.100 share an image base (`63380000`), so every ICD address
  resolved without an error, to the wrong function: it named `_fxCheckIsInHardware` at 3.4 %, which
  is really `emit_wgt0`. That report is deleted. **`prof_tse_stk.flat_d100.txt` is the profile
  resolved against 0.1.100** (`--dll retroicd.dll=<0.1.100>`), and is the only flat report here.

## The profile (`prof_tse_stk.flat_d100.txt`, 92,417 samples)

| module | share |
|---|---|
| `engine.dll` (the game) | 42.8 % |
| `retroicd.dll` (ICD 0.1.100) | 21.9 % |
| `glide3x.dll` (h5 Glide 094i) | 20.7 % |
| `msvcrt.dll` | 5.5 % |
| `ntdll.dll` | 4.8 % |
| `entitiesmp.dll` | 3.4 % |

- **Glide:** `__grSstStatus` 6.5 %, `__grDrawTriangleList` 6.2 %, `grDrawVertexList` 1.4 %,
  `__grCommandTransportMakeRoom` 1.3 %, `__grBufferNumPending` 0.8 %, `__grValidateTMUState` 0.4 %.
- **ICD:** `emit_wgt0` 3.4 %, `_mesa_x86_cliptest_points4` 1.2 %, `trans_4_GLubyte_4f_raw` 1.2 %
  (0.1.104's `RETROGL_UBCOLOR` removes this conversion), `_tnl_vb_bind_arrays` 0.7 %, the two SSE
  transforms 0.7 % + 0.6 %, `tnl_compact_drawelements` 0.6 %, `fx_render_triangles_elts_batched`
  0.5 %, `clip_tri_4` 0.5 %, `_mesa_update_texture` 0.4 %, `emit_wgt0t1` 0.4 %,
  `fx_check_IsInHardware` 0.4 %.

**Who calls `__grSstStatus`** is answered by the 12-20 stack profile
(`../../perf_1220/stkprof/README.md`), not by this run. It is mostly `grFinish` under `grLfbLock`
READ. TSE reads depth back for its lens flares several times a frame (`gap_iOptimizeDepthReads=1`,
the engine's default), and every read drains the board first.

- **The read-back is a real dependency.** A depth value read before the board has drawn that pixel
  would be wrong. So the drain itself can only move, not go away.
- **What can still shrink is the cost per read after the first.** The board is already idle by then.
  Whether that is worth a change depends on how many reads a frame does and on the
  lock/finish/unlock overhead of each. tsestk2's stacks (0.1.104, frame-gated) will measure the time
  under `glReadPixels` and divide it.

## Files

| file | what |
|---|---|
| `run_tsestk.sh`, `cells_tsestk.json`, `run_tsestk.log`, `round.log`, `round/` | the run |
| `box_state_before.txt`, `box_state_after.txt`, `local_glides_*.txt` | the box as found, before and after (it was left as found) |
| `prof_tse_stk.txt` | the raw flat profile (0.1.100's format: no `# mod` lines) |
| `prof_tse_stk.flat_d100.txt` | that profile resolved against 0.1.100 and 094i |
