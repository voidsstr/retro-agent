# Removing AmigaMerlin from the clean-room stack

**Lane: clean-room.** User directive, 2026-12-17: *"no dependencies on amegamerlin in the clean room
driver stack"*. Every piece must be built from our source and tested, and must be at least as fast
and draw the same picture as today.

**Sources we may use:**
- open source first: 3dfx's GPL Glide release and MIT Mesa;
- the vintage `retro-3dfx` tree where it is better, labelled as such in `FORKS.md`.

**Status, 2026-12-19:**

| step | state |
|---|---|
| 1. Inventory | **done on `.124`**, table below |
| 2. Our own Glide import library for the ICD | **landed** (`glide-implib/`, `tests/python/test_icd_glide_implib.py`). The ICD's import list is identical to 0.1.97's. The old `libglide3x_retail.dll.a` came from 3dfx's GPL h3 `.def`, not from AmigaMerlin |
| 3. Our own Glide 2 for the V5 (`g2on3`) | **`.124`'s system32 `glide2x.dll` since 2026-12-18** ([`glide2-h5-plan.md`](glide2-h5-plan.md)). On `.124`, UT99 436 runs 2.5-3.1 % faster than AmigaMerlin's translator, with the same colour table and the same scene in the pictures (`vcr-kmd/evidence/perf_1217/g2on3/`). UT 436, Unreal Gold, Deus Ex and Carmageddon 2 run from their own launchers (`vcr-kmd/evidence/perf_1218/g2on3_sys32/`). Still to run: the 32 bpp and AA gates, and Unreal Gold and Deus Ex frame rates |
| 3b. Our own Glide splash (`3dfxspl3.dll`) | **`.124`'s system32 `3dfxspl3.dll` since 2026-12-18** (section 3b; ours `ea54675a`, AmigaMerlin's kept as `3dfxSpl3_am31.dll`). The library's game-local copies of AmigaMerlin's splash (Carmageddon 2, Unreal Gold) ship inert since 2026-12-19 (`<name>.game`), and each launcher deletes a live copy an older sync left. `.133` and `.143` have resynced; `.124` takes it at its next GAMESYNC |
| 4. Remove AmigaMerlin's files from `.124` | **prerequisite done 2026-12-19**: the rollback package is on the share with `MD5SUMS` (section 4). Next: read the three md5s still missing on `.124`, then one class of file per clean `safe-reboot.py` boot, after an activation check |
| 5. Picture and speed gates | applied per step (below) |
| 6. Docs | the clean-room README section 1 now lists what remains; the main README, `FORKS.md` and the stack figure come at the end |

## 1. Inventory: what AmigaMerlin still provides on `.124` (read 2026-12-17)

Source: the agent's `DIRLIST` of `system32`, `system32\drivers` and `C:\vcr`, plus the registry. The
AmigaMerlin 3.1 files all carry the date 2003-04-02 05:25.

| file | what it is | still used? |
|---|---|---|
| `system32\glide2x.dll` (94,208 B, `a0d0841a`, `2.70 1.00.01.0106GXP`) | AmigaMerlin's Glide 2 → Glide 3 translator | **replaced 2026-12-18**: system32 `glide2x.dll` is now g2on3 `2902ff25`, and AmigaMerlin's is kept as `glide2x_am31.dll` for rollback. UT 436, Unreal Gold (including its re-open), Deus Ex and Carmageddon 2 were run from their own launchers (`vcr-kmd/evidence/perf_1218/g2on3_sys32/`). Delete the rollback copy once the remaining Glide 2 titles have run |
| `system32\3dfxSpl3.dll` (1,105,408 B) | the 3dfx splash/shameless plug plugin | **yes**: our h5 Glide calls `LoadLibrary("3dfxspl3.dll")` in `gsst.c` unless `FX_GLIDE_NO_PLUGIN=1`. **Replaced on `.124` 2026-12-18** (ours `ea54675a` in system32, AmigaMerlin's kept as `3dfxSpl3_am31.dll`; loads into UT 436 and the game is unaffected - `vcr-kmd/evidence/perf_1218/splash/onbox/`). **Built 2026-12-18 (user: "write our own splash"):** our own `3dfxspl3.dll`, original art, no Glide change - section 3b |
| `system32\3dfxSpl2.dll` (1,105,408 B) | the same plugin for Glide 2 | **retired 2026-12-20** (queue H9): renamed `3dfxSpl2_am31.dll` (md5 `b453996b` = R11's), nothing had it loaded. After one clean boot, UT 436, Unreal Gold, Deus Ex and Carmageddon 2 ran from their own launchers. Each loaded g2on3, our h5 Glide and our splash (`tasklist /m` while it ran) and no AmigaMerlin DLL, and each rendered (`fbshot --clut`, colour table `ramp`). Rollback: `h9_spl2.py rollback`, a FILECOPY (`vcr-kmd/evidence/perf_1219/am_cleanup/`) |
| `system32\3dfxOGL.dll` (2,646,009 B) | AmigaMerlin's OpenGL ICD | **no**: `OpenGLDrivers\3dfx\DLL` = `retroicd.dll` (ours). Only the vendor-ICD benchmark rows load it |
| `system32\glide3x_am31.dll` (344,064 B) | AmigaMerlin's Glide 3, kept for A/B rows | no, except deliberate vendor-stack rows |
| `system32\3dfxvs.dll` + `drivers\3dfxvsm.sys` | AmigaMerlin's display driver and miniport | **no**: `vcrmp`/`vcrdd` drive the card. The `3dfxvs` service key still exists (Start=3), but there is no `3dfxvsm` service key |
| the 3dfx Control Panel icon | AmigaMerlin's `Driver Setup.exe` art | yes (panel); **operator's call** |

**Game-local 3dfx files in `C:\Games` (2026-12-17, `dir /s`).** None of them is AmigaMerlin's.
They are 3dfx's own files that the games shipped, staged with each title, and the clean-room stack
does not load them:
- the 3dfx MiniGLs `3dfxgl.dll` / `OPENGL32.DLL` (Half-Life, Counter-Strike, Quake 1, Hexen II,
  Quake II, SiN, MOHAA). FINDINGS records that these fail on VSA-100 before `grSstWinOpen`;
- splash plugins in `Carmageddon2` (`3DfxSpl.dll`, `3DfxSpl2.dll`, `3DfxSpl3.dll`) and in
  `UnrealGold\System\3DfxSpl2.dll`;
- Turok 2's `Video_3DFx.dll`, and the Unreal-engine `GlideDrv.dll` renderers. Those are the
  games' own code.

The `retrogl.dll` copies in Quake II, Quake III and RtCW are our ICD, staged by the bench.

**Still to check:**
- per-title module lists (which DLLs each benchmarked game really loads). The trap: the bench's
  `versions.json` names only the system32 files;
- the AmigaMerlin 3.1-R11 package hashes, against the files listed here.

## 2-3. Code (landed or in test)

See the status table. Each piece has native tests, a Wine smoke test where it applies, and an
on-box A/B.

## 3b. Our own Glide splash: `3dfxspl3.dll` "vcrsplash" (2026-12-18)

**Decision (user, 2026-12-18):** write our own splash rather than default to none.

**Design: a plugin, not a change to Glide.** `gsst.c` `doSplash()` already loads `3dfxspl3.dll` and
calls four stdcall entry points, so our DLL implements exactly that interface and simply takes the
place of AmigaMerlin's file. The Glide build running on `.124` needs no rebuild, the vendor A/B rows
are unchanged, and `FX_GLIDE_NO_PLUGIN=1` still means "no plugin at all".

| entry point (gsst.c asks for) | ours |
|---|---|
| `_fxSplashInit@24` (every `grSstWinOpen`) | finds Glide in the module that called it (any file name; fallback `glide3x.dll`), **draws nothing**, returns FALSE if an entry point is missing (Glide then unloads it) |
| `_fxSplash@20` (via `grSplash`, first open only) | frame 0 / ~0: the ~1.6 s animation, then every colour buffer cleared black and depth to far, one swap each. Frame N: one frame, no swap |
| `_fxSplashPlug@16` (only under `FX_GLIDE_SHAMELESS_PLUG`) | returns NULL: no corner logo |
| `_fxSplashShutdown@0` (`grSstWinClose`) | forgets Glide |

- **Off switches:** `FX_GLIDE_NO_SPLASH` (Glide never calls `_fxSplash`; since our init draws
  nothing, this now really means no splash, unlike AmigaMerlin's plugin), `FX_GLIDE_NO_PLUGIN=1`
  (never loaded). Glide would skip the splash in OpenGL mode (`GR_OPENGL_MODE_EXT` sets
  `sliBandHeightForce`), but our ICD does NOT enable that mode (`fxapi.c`: the
  `grEnable(GR_OPENGL_MODE_EXT)` line is commented out), so OpenGL games through our ICD get the
  splash at their first open too, exactly as they get AmigaMerlin's today. A benchmark that must not
  pay the 1.6 s sets `FX_GLIDE_NO_SPLASH=1` (or `FX_GLIDE_NO_PLUGIN=1`).
- **State:** Glide wraps both calls in `grGlideGetState`/`grGlideSetState` (`gsst.c`, `gsplash.c`),
  which restores everything the splash sets, including the vertex layout. The buffers end as
  `clearBuffers()` left them before the splash.
- **Cost:** about 1.6 s at the first open of a process; nothing afterwards.
- **Art:** original. Four flat tiles (the V5 6000's four VSA-100s) slide in from the corners, then
  "VOODOO CLEANROOM" appears letter by letter in a 5x7 block font drawn for it, then a magenta to
  amber bar grows, then everything fades to black. Flat Gouraud triangles only, at most 356 a frame.
  Pictures: `vcr-kmd/evidence/perf_1218/splash/splash_*.png`, from a host rasterizer of the same
  vertices (not the card).
- **Safety:**
  - a full play stops at 1.6 s, 400 frames or a 2.6 s wall clock;
  - a frame shorter than 8 ms sleeps the rest, so a swap that does not wait for the retrace cannot
    turn it into a spin;
  - single-buffered opens are skipped;
  - no C runtime: our own entry point, nothing at `DLL_PROCESS_DETACH`;
  - five kernel32 imports, all present on Windows 98 and XP SP3 (`GetModuleHandleExA` is looked up);
  - x87 only (`-march=pentium3 -mno-sse -mno-mmx`), 8,192 bytes, reproducible build.
- **Source:** fork `voidsstr/retro3dfx-glide` branch `retro3dfx-splash` (`425ebe4` + `b75f3e7`, from
  `retro3dfx-094g` `cc72588`), `glide3x/h5/glide3/splash/`; vendored as
  `voodoo-cleanroom/patches/glide3-splash/glide3-splash.patch`. The integration branch is not moved.
- **Built:** `vcr-kmd/evidence/perf_1218/splash/3dfxspl3_vcrsplash_b75f3e7.dll`, md5
  `ea54675ac092a7eee5f1091f837cc0c3` (`MD5SUMS`, `BUILT_FROM`).
- **Tests:**
  - `tests/native/test_vcrsplash.c` (11);
  - `tests/python/test_vcrsplash.py` (8);
  - `voodoo-cleanroom/tools/vcrsplash_wine/vcrsplash_wine.sh`: 18 checks, run twice (the recording
    glide3x named `glide3x.dll` and `g3alt.dll`), drives the DLL with gsst.c's own calling sequence.
    Result in `wine_smoke.txt`.
- **Not yet done:** a run on `.124`.

**Staging on `.124` (by hand, one step; it is not a driver):**
1. Keep AmigaMerlin's copy: `ren C:\WINDOWS\system32\3dfxSpl3.dll 3dfxSpl3_am31.dll`.
2. Copy ours: `C:\WINDOWS\system32\3dfxspl3.dll`. Check its md5.
3. No reboot: a process loads the plugin at its first `grSstWinOpen`.
4. Check it with a Glide game that opens without `FX_GLIDE_NO_SPLASH`, for example UT99 436 GlideDrv
   on g2on3:
   - the ~1.6 s splash is visible;
   - the game's first frames are unaffected;
   - `fbshot --clut` during the game is unchanged.
5. **Rollback:** delete ours and rename `3dfxSpl3_am31.dll` back. Or set `FX_GLIDE_NO_PLUGIN=1`.
6. Game-local copies win the loader search. `Carmageddon2\3DfxSpl3.dll` shadows system32 for that
   game.

## 4. Removing the files

- **Before anything is removed,** keep a rollback copy on the share:
  `Files\Utility\Drivers\AmigaMerlin-3.1-R11-xp-x86\`, unless the package is already there.
  **It is (checked 2026-12-19):** `Files\Drivers\3DFX\WinXP\amigamerlin_3.1_r11.exe` (5,992,548 B,
  md5 `03fdb4d248bd5985bc2c81a3579552b0`) is a 7-Zip self-extractor, and its `driver2k\` holds the
  files `.124` runs, byte for byte where `.124`'s md5 is recorded (the bench's `versions.json`,
  and the inventory above):

  | file in `driver2k\` | size | md5 | on `.124` |
  |---|---|---|---|
  | `3dfxOGL.dll` | 2,646,009 | `8912a1388a15a8f6b3a75b6a1a344ee9` | same (system32) |
  | `3dfxvs.dll` | 610,240 | `95634e870d73a33e64ddd138074f523b` | same (system32) |
  | `3dfxvsm.sys` | 174,720 | `83ee5503255fd9f9c2291253221cb466` | same (system32\drivers) |
  | `glide2x.dll` | 94,208 | `a0d0841a178acda0dfc200ef9e31f5db` | same (now `glide2x_am31.dll`) |
  | `glide3x.dll` | 344,064 | `8c376063b95fa9a4d05a03626a2a1e5c` | `glide3x_am31.dll`: same (read 2026-12-20) |
  | `3DfxSpl3.dll` | 1,105,408 | `28cb18687ca97f0bc9ccd19770e49065` | `3dfxSpl3_am31.dll`: same (read 2026-12-20) |
  | `3DfxSpl2.dll` | 1,105,408 | `b453996bc7985e7d1a8b48831daa7a7d` | same (read 2026-12-20; now `3dfxSpl2_am31.dll`) |
  | `dxtn.dll` | 0 | (empty) | AmigaMerlin ships the S3TC library as an empty file |

  **Published 2026-12-19** at `Files\Utility\Drivers\AmigaMerlin-3.1-R11-xp-x86\`: the installer under
  its own name, its `driver2k\` folder extracted on the host with `7z x` (never run on a box; the
  empty `dxtn.dll` left out), and `MD5SUMS`. Every file was read back through `/mnt` as it was
  written, and `md5sum -c` over `MD5SUMS` passes. A rollback is one `FILECOPY` from there. The
  three md5s that were still to read were read from `.124` on 2026-12-20, before the H9 removal:
  all match the package, so no copy of `.124`'s needed publishing beside it.
- **Order of removal:**
  1. `glide2x.dll`, once g2on3 passes every Glide 2 title;
  2. `3dfxSpl3.dll` / `3dfxSpl2.dll`, once our Glide no longer loads them. **Done:** `3dfxSpl3.dll` is
     our own splash since 2026-12-18, and `3dfxSpl2.dll` was retired on 2026-12-20;
  3. `3dfxOGL.dll`, `glide3x_am31.dll`, `3dfxvs.dll`, `3dfxvsm.sys` and the `3dfxvs` service key.
     The rows that compare against the vendor stack need these, so they move to the share with
     the benchmark tooling pointed there.
- **Each removal:**
  - gets its own `safe-reboot.py` boot, after an activation check;
  - is followed by checking that no game loads an AmigaMerlin DLL.
- **Rule:** 3dfx drivers are never changed automatically. These are hand-driven, explicit steps
  (CLAUDE.md, "3dfx DRIVERS ARE NEVER CHANGED AUTOMATICALLY").

## 5. Gates (both must pass before a step lands)

- **Picture:** `vcrctl fbshot --clut` captures of each title against today's stack, with the frames
  themselves read, not only a diff. On a moving scene, compare the colour table and the colour
  statistics, then a still frame.
- **Speed:** a same-boot A/B against today's stack with the `v56k` harness, at 16 and 32 bit, with
  AA off and at 2x/4x/8x. The new stack must be at parity or better. Each row is labelled with the
  stack and build that produced it.
- **Every fix needs** a regression test, a `tests/README` row and a FINDINGS entry.

## Open questions for the operator

- If vintage H5 code is ever taken, should `FORKS.md` label it "derived from leaked 3dfx source"?
  None has been taken so far: g2on3 and the import library are our own code over the GPL tree.
- The panel's logo is AmigaMerlin's art: replace it with our own?
- ~~The Glide splash: keep a splash (ours), or default to none?~~ Ours (2026-12-18), section 3b.
