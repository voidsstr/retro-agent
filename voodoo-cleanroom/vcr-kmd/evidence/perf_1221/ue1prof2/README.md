# UE1 profiles repeated on 0.94g: meant for 094i, caught by their own module check (clean-room lane, `.124`, 2026-12-22 11:18-11:57)

**What it was for:** `../ue1prof/` profiled UT 436, Unreal Gold and Deus Ex on system32's Glide
0.94g. This step repeated those profiles with 094i (`877684c2`) beside each game's exe. The
question was whether 094i's TLSFAST removes `TlsGetValue`, which is 2.2-2.8 % of the game's thread.

**What happened:** all three profiles ran 0.94g again. The step's module check caught it, and so the
profiles say nothing about 094i:

    !!! ut: modules_ut.txt names no 094i glide3x.dll in System\ - this profile is NOT 094i's
    6e440000 001e3000 d2c099dc... C:\WINDOWS\system32\glide3x.dll

- **Why:** these games reach Glide 3 through system32's `glide2x.dll`, our g2on3. g2on3 loads its
  Glide 3 by full path: `FX_G2ON3_GLIDE3` if set, else the copy beside itself in system32
  (`g2on3.c` `g3_open`). It never looks in the game's folder, by design, so a game-local nGlide
  cannot capture it.
- **The bench did not notice.** It printed "glide3x `<game>\System\glide3x.dll` md5 `877684c2`",
  which is the file it staged, not the file the game loaded.
- **The same fault voids** the 094i gate's UE1 rows and COPYPLAN's UT99 row
  (`../glide094i/README.md` and `../glide094j_copyplan/README.md`, "Correction").
- **Next:** `../ue1prof3/` and `../ue1gate/` set `FX_G2ON3_GLIDE3` to the staged copy and check
  g2on3's own log in every cell. A bench fix makes `+ours` do both itself.

## What it is still good for: the profile repeats closely

The same DLL, the same cells, one day apart, give the same profile. **So a 094i profile can resolve
differences of about half a point.**
- Every module share is within 0.4 points of `../ue1prof/`.
- Every Glide function share is within 0.2 points.
- The fps are within 1-6 %. Deus Ex is the loosest.

| title, 1024x768x16 | warm-up | profiled | not profiled | sampler cost |
|---|---|---|---|---|
| UT 436 (UTbench) | 64.4 (64.6) | 63.2 (63.1) | 65.1 (65.6) | -2.9 % |
| Unreal Gold (castle flyby) | 179.3 (179.0) | 172.9 (172.7) | 180.4 (180.7) | -4.2 % |
| Deus Ex (intro cinematic) | 131.3 (133.3) | 127.4 (126.7) | 129.9 (137.2) | -1.9 % |

Brackets: `../ue1prof/`, the 02:28 run.

| module (share of the game's thread) | UT 436 | Unreal Gold | Deus Ex |
|---|---|---|---|
| game: `engine.dll` | 31.0 (30.7) | 7.7 (7.8) | 27.6 (27.5) |
| game: `render.dll` | 25.9 (26.1) | 41.2 (41.3) | 27.9 (27.8) |
| game: `core.dll` | 17.6 (17.4) | 9.1 (9.2) | 18.9 (18.9) |
| game: `glidedrv.dll` | 4.0 (3.9) | 6.4 (6.4) | 3.6 (3.6) |
| **our h5 Glide `glide3x.dll`** (0.94g) | **15.0 (15.4)** | **23.7 (23.4)** | **13.8 (13.8)** |
| our g2on3 `glide2x.dll` | 0.6 (0.6) | 0.9 (0.9) | 0.6 (0.6) |
| `kernel32.dll` | 2.8 (2.7) | 2.3 (2.2) | 2.8 (2.8) |

| function | UT 436 | Unreal Gold | Deus Ex |
|---|---|---|---|
| `kernel32!TlsGetValue` | 2.8 (2.7) | 2.2 (2.2) | 2.8 (2.8) |
| `__grValidateTMUState` | 2.0 (2.2) | 1.7 (1.6) | 2.8 (2.7) |
| `__grTexDownload_Default_8_WideS` | 0.6 (0.6) | 5.3 (5.4) | 0.1 (0.1) |
| `__grSstStatus` + `__grBufferNumPending` | 0.7 (0.7) | 5.5 (5.4) | 0.3 (0.4) |

## The run

- **Setup:** one clean `safe-reboot.py` boot, cfg 5 (4 chips, no AA). ICD 0.1.100 (`aa5b20e2`)
  throughout. These games never load the ICD.
- **Per title:** a warm-up, the profiled run (vcrsamp at 1 kHz on the game's busiest thread), then
  an unprofiled run. Script `run_ue1prof2.sh`, helper `ue1prof.py`.
- **Box after:** as found (`box_state_after.txt`, `local_glides_after.txt`: system32 Glide
  `d2c099dc`, ICD `aa5b20e2`, no game-local Glide). `cleanup.txt` records vcrsamp's files removed.

## Files

| file | what |
|---|---|
| `run_ue1prof2.sh`, `ue1prof.py`, `cells_{ut,ug,dx}.json` | the run |
| `run_ue1prof2.log`, `round_*.log`, `round_*/`, `launch_*.txt`, `collect_*.txt`, `cleanup.txt`, `reboot.txt` | its logs |
| `prof_<t>.txt`, `prof_<t>.txt.stk.xz` | the raw profiles (stacks xz-packed; `icdprof.py` reads them as they are) |
| `prof_<t>.flat.txt`, `prof_<t>.stacks.txt`, `prof_<t>.timeline.txt` | flat report, stack report, per-second module shares |
| `modules_<t>.txt` | every module in the samples, with base, size and md5: the check that caught this |
| `box_state_*.txt`, `local_glides_*.txt` | the box as found, before and after |
