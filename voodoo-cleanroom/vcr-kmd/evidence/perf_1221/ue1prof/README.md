# Where UE1's CPU goes on Glide: UT 436, Unreal Gold and Deus Ex (clean-room lane, `.124`, 2026-12-22 02:28-03:04)

UT 436, Unreal Gold and Deus Ex render through the game's `GlideDrv.dll`, then our g2on3 `glide2x.dll`
(`2902ff25`, system32), then the system32 h5 Glide. That Glide was **0.94g `d2c099dc`** in this run,
the box's gate state; 094i is not deployed. These games never load our ICD, so `RETROGL_PROF`
cannot see them. `voodoo-cleanroom/tools/vcrsamp` samples the game's busiest thread from outside
the process at 1 kHz (EIP, EBP chain, words at ESP) and writes fxprof's format, which
`scripts/benchmarks/icdprof.py` reads unchanged. Script `run_ue1prof.sh`, helper `ue1prof.py`. One
clean cfg 5 boot, then per title a warm-up, the profiled run and an unprofiled run. The box was left
as found (`box_state_after.txt`, `local_glides_after.txt`; `cleanup.txt`: vcrsamp's files
removed).

| title, 1024x768x16 | warm-up | profiled | not profiled | samples | sampled thread |
|---|---|---|---|---|---|
| UT 436 (UTbench) | 64.6 | 63.1 | 65.6 | 27,960 (28 s) | 100 % busy, no idle sample |
| Unreal Gold (castle flyby) | 179.0 | 172.7 | 180.7 | 88,859 (89 s) | 100 % busy |
| Deus Ex (intro cinematic) | 133.3 | 126.7 | 137.2 | 90,070 (90 s) | 100 % busy |

The sampler costs 3-5 % (profiled against unprofiled).

**The game and system modules are named by the nearest export** (`--exports`). Shares by MODULE
are exact. Function names inside `engine.dll`, `render.dll`, `core.dll` and `glidedrv.dll` are
not: `FSpanBuffer::AssertGoodEnough` stands for whatever code follows that export. Our own
`glide3x.dll` is named from its real symbols (`--dll`), and `modules_<t>.txt` gives the md5 of
every module that ran.

## By module

| module | UT 436 | Unreal Gold | Deus Ex |
|---|---|---|---|
| game: `render.dll` | 26.1 % | 41.3 % | 27.8 % |
| game: `engine.dll` | 30.7 % | 7.8 % | 27.5 % |
| game: `core.dll` | 17.4 % | 9.2 % | 18.9 % |
| game: `fire.dll` / `extension.dll` | - | 6.1 % | 1.7 % |
| game: `glidedrv.dll` (the game's Glide renderer) | 3.9 % | 6.4 % | 3.6 % |
| **our h5 Glide `glide3x.dll`** (0.94g) | **15.4 %** | **23.4 %** | **13.8 %** |
| **our g2on3 `glide2x.dll`** | 0.6 % | 0.9 % | 0.6 % |
| `kernel32.dll`, called from our Glide | 2.6 % | 2.0 % | 2.7 % |

## Our Glide's share, by function

| function | UT 436 | Unreal Gold | Deus Ex |
|---|---|---|---|
| `kernel32!TlsGetValue` (from glide3x) | 2.7 % | 2.2 % | 2.8 % |
| `__grValidateTMUState` | 2.2 % | 1.6 % | 2.7 % |
| `__grDrawVertexList` | 1.6 % | 1.4 % | 1.9 % |
| `__grTex2ppc` | 1.5 % | 1.0 % | 1.8 % |
| `__grTexDownloadPalette` | 1.3 % | - | 0.8 % |
| `__grValidateState` | 1.1 % | 1.1 % | 1.2 % |
| `__grTexDownload_Default_8_WideS` (+ `_16_WideS`) | 0.6 % | **5.4 % (+1.0 %)** | - |
| `__grSstStatus` + `__grBufferNumPending` | 0.7 % | **5.4 %** | 0.3 % |

## What it says

- **UE1 is the game's own CPU work.** Its modules (with `glidedrv.dll`) take 71-80 % of the busiest thread in all three
  games. Our Glide and g2on3 take 14-24 %, plus about 2.5 % in `TlsGetValue`.
  `docs/v56k-benchmark-plan.md` reached the same verdict from resolution: UT reads 56-67 fps
  from 1600x1200 to 640x480, so the Athlon is the limit.
- **`TlsGetValue` from our Glide is 2.2-2.8 % in every title**, the per-call context lookup
  (`GR_DCL_GC`). 094i's TLSFAST reads the slot straight from the TEB instead. **But 094i's gate
  (`../glide094i/README.md`) measured UT unchanged: 65.4 against 65.4, every B cell loading
  `877684c2`.** That is a contradiction to settle, not a result. Either TLSFAST did not take its
  fast path in UT (it falls back when Glide's TLS index is 64 or more), or UT's fps does not follow
  this thread's CPU time the way the profile suggests. **The next UE1 profile on 094i settles it:**
  `TlsGetValue` either disappears from glide3x's callees or it does not.
  - **Settled 2026-12-22: there was no contradiction.** The gate's B cells never loaded 094i. UE1
    reaches Glide 3 through g2on3, which loads it by full path from system32 and never from the
    game's folder (`g2on3.c` `g3_open`). So both arms ran 0.94g, and "loading `877684c2`" named the
    file the bench staged, not the one the game loaded (`../glide094i/README.md`, "Correction").
  - `../ue1prof2/` repeated this profile, meant for 094i, and its module check shows 0.94g again.
  - `../ue1prof3/` and `../ue1gate/` point g2on3 at the staged copy with `FX_G2ON3_GLIDE3`, and
    check g2on3's own log in every cell.
- **Unreal Gold's flyby downloads textures all the time.** 6.4 % of its samples are in
  `__grTexDownload_*`, and 5.4 % wait on the board (`__grSstStatus`, `__grBufferNumPending`). The
  registry sets `FX_GLIDE_SWAPPENDINGCOUNT=1` for these titles, so the CPU may run only one swap
  ahead. Two questions follow:
  - Does `GlideDrv`'s texture cache thrash because of how much TMU memory g2on3 reports? A Glide 2
    app sizes its cache from `grSstQueryHardware`.
  - Would a pending count of 2 or 3 turn Unreal Gold's waits into frames? The `../swappend2/`
    round measures the swap-pending count for the OpenGL titles.
- **`__grValidateTMUState` + `__grValidateState` (3.3-3.9 %) and `__grTex2ppc` (1.0-1.8 %)** are
  state validation and texture-address work on every state change. UE1 changes texture and
  blend state per surface, so these are the next Glide-side costs after the TLS lookup.

## Files

| file | what |
|---|---|
| `run_ue1prof.sh`, `ue1prof.py`, `cells_{ut,ug,dx}.json` | the run (`ue1prof.py` holds each title's sampled window) |
| `run_ue1prof.log`, `round_*.log`, `round_*/`, `launch_*.txt`, `collect_*.txt`, `cleanup.txt`, `reboot.txt` | its logs |
| `prof_<t>.txt`, `prof_<t>.txt.stk.xz` | the raw profiles (stacks xz-packed; `icdprof.py` reads them as they are) |
| `prof_<t>.flat.txt`, `prof_<t>.stacks.txt`, `prof_<t>.timeline.txt` | flat report, stack report, per-second module shares |
| `modules_<t>.txt` | every module in the samples, with base, size and md5 |
| `box_state_*.txt`, `local_glides_*.txt` | the box as found, before and after |
