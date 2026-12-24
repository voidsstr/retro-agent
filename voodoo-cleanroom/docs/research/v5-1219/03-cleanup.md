# Scout 3 of 3: V5 6000 lane correctness, cleanup and AmigaMerlin leftovers (read-only, host only)

**Sources.** I read everything from these commits:
- retro-agent `origin/master` **53ab7f5f**, extracted with `git archive`. The main tree is at 503dc85f and lags by about 2,158 files, so treat it as stale.
- ICD fork **7018a68**, `src/mesa/drivers/glide`. That is "ICD 0.1.99 build tag"; the shared clone's local master is at 972c3b9.
- Glide fork **cc72588**, the 094g line. `.124` runs its build `d2c099dc`.

I read the share only through `/mnt/retro-share`. I opened no connection to any box. Each item below separates **VERIFIED** (I read it in code or bytes) from **INFERRED**.

---

## Ranked summary

| # | Item | Severity for this lane | Status |
|---|---|---|---|
| 1 | Game-local 3dfx splash plugins shadow ours, and on `.243` they will shadow the Voodoo 2 custom splash | **High**: it defeats the user's "custom splash" requirement on both lanes | Fix designed (§5) |
| 2 | H9, 32-bit 2-texel partial-row download sends one texel | **High** for picture: a stale texel | Still present in 094g; fix located (§2) |
| 3 | The harness records AmigaMerlin's `3dfxOGL.dll` md5 as the row's "icd" | **High** for the honesty of the benchmark DB; blocks any 3dfxOGL removal | Verified (§4) |
| 4 | g2on3 gates still missing: 1-chip, 32 bpp, AA, Unreal Gold/Deus Ex fps, Descent 3 Glide | Medium | Test plan in §3 |
| 5 | The H8 README row is stale: the TLS guard *is* in the deployed 094g | Medium (docs) | Verified (§2) |
| 6 | I10, the window-proc restore uses a stale DC and skips the error path | Medium (crash/hang on exit) | Present (§1) |
| 7 | I5, shadow invalidation only when the shadow is on | Low (default is fixed) | Present under `RETROGL_EXT_SHADOW=0` |
| 8 | I8, `getenv("FX_TRACE_TEX")` on every TexImage2D | Low (perf) | Present |
| 9 | I4, LOD bias applied on single-TMU setups only, and sticky | Low (dormant by default) | Present when `FX_LOD_BIAS` or the AA bias is set |
| 10 | I7, `C:\retrogl.log` grows without bound | Low | Present |
| 11 | `v56k_aa_round.py` refuses every Glide 2 lane for the AA filter | Low (stale since g2on3) | Inferred |
| 12 | T1, T2, T4 | Low; T1/T2 do not touch the v56k harness | §6 |

---

## 1. ICD known bugs (README §16.4) against fork 7018a68

### I4: LOD bias is applied on only one TMU path, and Glide keeps it
**VERIFIED.** The -0.5 default was removed in 0.1.86. `fxsetup.c` records the A/B/A on `.124` behind the removal:

| Title | -0.5 | 0 | -0.5 |
|---|---|---|---|
| RtCW | 52.5 | 63.6 | 52.2 |
| Q3 | 94.0 | 97.5 | 94.1 |

`tests/python/test_icd_lodbias_default.py` pins the zero default.

**VERIFIED.** `fxForcedLodBias()` (fxsetup.c ~868) returns `FX_LOD_BIAS` when it is non-zero. Otherwise it returns `fxaalb_cur` under FSAA, and `fxcaps.h` sets the default `RETROGL_AA_LOD_BIAS=0`.

**VERIFIED: where it is applied.**
- Only `fxSetupSingleTMU_NoLock` applies it: line ~1406 on the FX_TMU_BOTH/split path, and line ~1450 on the active TMU.
- `fxSetupDoubleTMU_NoLock` (line 1766) never calls it.
- `fxDDTexEnv` (fxddtex.c:281) applies the app's `GL_TEXTURE_LOD_BIAS_EXT` to both TMUs. A later single-TMU setup then overwrites it with the forced value.

In h5 Glide the `SST_LODBIAS` field lives in the tLOD shadow. Only `grTexLodBiasValue` writes it, so a value set once stays in force.

**Consequence.** With `FX_LOD_BIAS=x` or an AA bias set, a frame that mixes single- and dual-TMU passes gets the forced bias on both kinds of pass, by persistence. The app's own bias on the dual path is then whatever was last written.

**Fix.** Compute `bias = forced ? forced : app_bias` and write it explicitly in `fxSetupDoubleTMU_NoLock` (both TMUs) as well as in the single-TMU path. With the default env this changes nothing, which is good. Under AA it changes the picture by design. The bench blanks both variables (`v56k_bench.py:661` `RETROGL_AA_LOD_BIAS:""`, `:3784` `FX_LOD_BIAS:""`), so measured rows are unaffected.
- **Speed:** none.
- **Picture:** only in AA or LOD-bias runs.

### I5: `grTexCombine` shadow vs the Ext path
**VERIFIED.**
- `fx_sh_grTexCombineExtPair` (fxsetup.c:363) is the only caller of `grTexAlpha/ColorCombineExt`.
- It invalidates `sh_tcomb` (`memset 0xff`, line 386) only inside `if (fxst_on > 0)`.
- `fxst_on` defaults to on: `RETROGL_DEFAULT:RETROGL_EXT_SHADOW=1`, since 0.1.89.
- The function's own comment admits that with the shadow off, on Napalm, the TMU1 path can skip TMU0's passthrough `grTexCombine`.

**Status.** Fixed by default. Still live under `RETROGL_EXT_SHADOW=0`, and the panel exposes that switch.

**Fix.** Move the memset outside the `if`. It costs one redundant `grTexCombine` after an Ext call, and only with the shadow off.
- **Speed:** none by default.
- **Picture:** fixes wrong TMU0 combine with the shadow off.

### I7: `C:\retrogl.log`
**VERIFIED.**
- `fxrlog.h` hard-codes `RGL_LOGFILE "C:\\retrogl.log"`. Each line costs fopen "a", fflush and fclose, and there is no off switch.
- Call sites: 63 in fxapi.c, 32 in fxwgl.c, 5 in fxprof.c, 4 in fxicd.c, plus `rgl_log_x` in fxddtex.c and fxcube.c. The runtime ones are rate-limited (`<= 4`, `<= 16 || &255==0`).
- Per-swap lines appear only under `RETROGL_SYNCTRACE` (fxwgl.c:1425, every 300 swaps).
- The bench deletes the file per cell (`v56k_bench.py` 2785 and 3017). Outside the bench it grows for ever.

**Fix.** Cap the size: at context creation, if the file is over N MB, rename it to `.old`. Optionally honour `RETROGL_LOG=0`.
- **Speed:** negligible, except an open/close per line at context creation.
- **Picture:** none.

### I8: `getenv` per call
**VERIFIED.**
- The SGIS shim was fixed in 0.1.72 (static `noClientTex`, fxwgl.c ~874). Its comment measured per-call getenv at about 27% of a Q2 frame.
- **Still per call:** `fxddtex.c:1856` `getenv("FX_TRACE_TEX")` on every `fxDDTexImage2D`, and line 1876 on the unsupported path.
- Already cached as statics: `FX_FULL_TEXSUB` (2231) and `FX_NO_PARTIALROW` (fxtexman.c:728).

**Fix.** A static cached flag, the same pattern as the others.
- **Speed:** a small win, only on texture-upload-heavy loads such as DOOM 3's level load and Q3's lightmaps.
- **Picture:** none.

### I10: window procedure restore
**VERIFIED** in fxwgl.c:
- `wglCreateContext` subclasses at line 461: `SetWindowLong(hWnd, GWL_WNDPROC, __wglMonitor)`, saving `hWNDOldProc`.
- The error path at line ~590 returns **without restoring**.
- `wglDeleteContext` (line 622) restores through `WindowFromDC(hDC)`. That `hDC` is whatever `wglMakeCurrent` last stored (line 990), and it may already be released.

**Fix.**
- Restore on the error path.
- In delete, use the stored `hWND` (line 596) and restore only if `GetWindowLong(hWND, GWL_WNDPROC) == __wglMonitor`, so a later subclasser is never clobbered.
- Clear the stored handle afterwards.
- **Speed:** none.
- **Picture:** none. It is a crash risk on exit or `vid_restart`.
- **INFERRED:** this is a candidate for "hang on quit" reports, but none is attributed to it in evidence.

---

## 2. Glide h5 H8 and H9

### H8: README row is stale
**VERIFIED.**
- The TLS64 guard is in cc72588 (094g): `gthread.c initThreadStorage` sets `num_sst=0` on `TLS_OUT_OF_INDEXES`, or on index >= 64 under `GL_X86 && !USE_STANDARD_TLS_FUNC`.
- `diglide.c grGlideInit` returns on `!num_sst` (~369–375) before `grSstSelect` and `_grResetTriStats`.
- Lineage: d3281cd is an ancestor of cc72588; the same change is 1ac2d04 (`retro3dfx-tls64-guard`) and 383140a (`retro3dfx-asm-104fa84`).
- `tests/python/test_h5_glide_094g.py::test_the_tls64_guard_is_1ac2d04s_change_exactly` already pins it.

**What fixing it needs.**
1. Change README §16.1 H8 to "fixed in 094g d2c099dc (deployed on .124 system32); still OPEN on `glide-devel-sezero` 104fa84".
2. Optionally upstream 1ac2d04 to `glide-devel-sezero`.

No code work is needed for `.124`.

### H9: 32-bit two-texel row patch sends one texel
**VERIFIED (root cause).** In `gtexdl.c grTexDownloadMipMapLevelPartialRowExt` (~1674+), for 32 bpp:
- `min_s &= ~1` and the width is rounded up to even.
- `widthSel = width>>1 = 1`, then `h5PartialRowWidthSel()` (h5partialrow.h).
- The 32-bit proc row (gpci.c ~673) is `{Default_32_1, Default_32_1, Default_32_WideS×3}`.
- Column 1 is `_grTexDownload_Default_32_1` (xtexdl_def.c:590), which writes **one dword per row**.

So both of these send one texel:
- a 2-texel patch at an even s;
- a 1-texel patch at an **odd s** (aligned down to s-1, width 2). Here the texel that changed is the one dropped.

`tests/native/test_h5_partialrow_4bit.c::known_bug_h9_32bit_two_texel_row_sends_one_texel` asserts the bug as it stands now.

**Fix (Glide side).** In `h5PartialRowWidthSel`, return column 2 (`Default_32_WideS`, which loops `s < maxS` in steps of 2) when `formatSel==3 && widthSel==1 && max_s>=2`. Then flip the known-bug test and add a fixed-value assertion.

**Constraint.** The README notes that fixing it in one A/B arm only would change that arm's frames. It must land in the C and asm builds together, as a new 094h pair, and be deployed with the same predeploy and safe-reboot discipline.

**Alternative (ICD side, no Glide rebuild).** In `fxTMReloadSubRect` (fxtexman.c ~739), widen 32-bit patches of 2 texels or fewer to 4 texels, clamped to the level width, or send the whole row.

- **INFERRED: who hits it.** Any 32-bit texture updated by `glTexSubImage2D` with narrow patches: Q2/Q3 dynamic lightmaps stored ARGB8888 in a 32-bit context, and the Unreal/DX texture-update paths. The symptom is one stale texel per row at patch edges. It is not yet seen in an fbshot.
- **Speed:** none measurable.
- **Picture:** yes.

---

## 3. g2on3: remaining gates

**VERIFIED state.**
- g2on3 `2902ff25` has been in `.124` system32 since 2026-12-18. Rollback is `FILECOPY C:\WINDOWS\system32\glide2x_am31.dll|C:\WINDOWS\system32\glide2x.dll` (a0d0841a, byte-identical to R11's glide2x).
- Measured so far: UT436 UTbench only, at cfg 5 (4 chips, no AA), 16 bpp (perf_1217/g2on3):

  | Cell | AmigaMerlin | ours | change |
  |---|---|---|---|
  | 800x600 | 65.3 | 67.2 | +2.9% |
  | 1024 | 63.8 | 65.4 | +2.5% |
  | 1024 repeat | 64.0 | 66.0 | +3.1% |

- Unreal Gold and Deus Ex rendered but gave no fps: UE1 `-benchmark` never exits, and both cells timed out at 420 s.
- UG's 320x200 re-open passed on both translators (perf_1218/g2on3_sys32).

**VERIFIED: the Glide 2 consumers actually live on `.124`.**
- UT436, both launchers; `FR_UE1DEV` is GlideDrv.
- Unreal Gold `Play Unreal Gold.bat`, through its `FR_GLIDE`/`FR_UE1DEV` block.
- Deus Ex, through `FR_UE1DEV`.
- Carmageddon 2 `Play Carmageddon 2.bat`. On `FR_GLIDE=1` it moves nGlide aside and then loads system32 glide2x.
- Not on `.124`, or not Glide 2 there:
  - `Q1V640.BAT` and the Hexen II Voodoo bat detect `VEN_121A&DEV_0009` and divert to system OpenGL.
  - The other static importers (Kingpin, PODGold, Starsiege, Motorhead, NFS2SE/3, DieByTheSword, WCProphecy, RogueSquadron) are title-level `max_os: win9x`.
  - SS2 and Thief use ddglide, which is Glide 3.
- **Descent 3:** `Play Descent 3.bat` writes `PreferredRenderer=2` (OpenGL) when `FR_UE1DEV==GlideDrv` (stage-fleetres `d3_renderer()`), so it is **not** a Glide 2 consumer on `.124`.
  - **INFERRED risk:** `main.exe` resolves `guTexMemReset`, `guTexAllocateMemory`, `guTexDownloadMipMap`, `guTexSource`, `guDrawTriangleWithClip`, `guAADrawTriangleWithClip` and `guDrawPolygonVertexListWithClip`. g2on3 79983c9 routes the `gu*` texture manager and clip utilities to `g2_unsupported`, which raises the error callback (not fatal) and logs. Whether D3 *calls* them on its Glide path is unverified.

**Exact test steps.** Every step runs through `v56k_aa_round.py`, one config per clean `safe-reboot.py` boot, after the activation check. Pattern: `--host 192.168.1.124 --cfg N --cells-file <json> --outdir vcr-kmd/evidence/perf_12xx/g2on3_gates/<arm>`. Cells use `["<name>","ut99:glide","WxH",depth,[]]`.

1. **The 32 bpp arm, cfg 5.**
   - Cells: UT436 at 800x600 and 1024x768, depth 32. One boot with g2on3, then swap in `glide2x_am31` with FILECOPY and do a second clean boot.
   - Gate: ours ≥ AmigaMerlin.
   - Pictures: `vcrctl fbshot --clut` per arm. JSON `tc_clut_kind` must be `identity` or `ramp`, never `palette`. Compare the two arms in the same boot configuration.
2. **The 1-chip arm.**
   - INFERRED: this is `SSTH3_SLI_AA_CONFIGURATION=0`. `LABEL` in v56k_aa_round.py:132 covers only 5–8, and `REFUSED_CFGS={1,3,4}`, so confirm the tool accepts `--cfg 0` and what it means before relying on it.
   - If it does not accept it, the 1-chip cell needs the bench's `--env` per cell, or a one-line `LABEL[0]` addition. That addition is a tooling change outside this read-only stage.
   - Cells: the same UT436 16/32 bpp pair, both translators.
3. **The AA arm, cfg 6/7/8.** One per boot; SliAA is armed and disarmed by the round itself.
   - UT436 1024 at 16 bpp, both translators. Gate: no wedge, fps recorded, and fbshot taken (the round already refuses fbshot under live AA; use the engine's capture or `--probe`).
   - **Blocker (INFERRED):** `aaf_cell_problem()` (~line 565) refuses `api == "glide"` lanes with "the AA filter lives in our glide3x and never reaches it". That is stale now that g2on3 sits over our glide3x. It blocks only the AA **filter** (AAF) cells, not plain AA. Fixing it means changing the check to "Glide 2 over g2on3: allowed when system32 glide2x is the g2on3 md5". The AAF rounds D7/D6 themselves wait on the user.
4. **Unreal Gold and Deus Ex fps.** `-benchmark` never exits, so use a timed demo:
   - `Unreal.exe <map>?... -timedemo`, or the UTbench-style approach UT436 already uses;
   - or the existing `title_run.py` / `ug_ab.py` (perf_1218/g2on3_sys32) with WM_CLOSE after a fixed window and a `stat fps` capture;
   - or fall back to the timedemo console command written into the ini.

   Rule from perf_1218: never start the next UE1 title until the previous process is gone.
5. **Carmageddon 2 on `.124`.** Launch `Play Carmageddon 2.bat` through the agent, then:
   - `EXEC tasklist /m glide2x.dll` and `EXEC tasklist /m glide3x.dll` should both show `CARMA2_HW.EXE`;
   - `vcrctl fbshot --clut` in the race;
   - WM_CLOSE.

   Set `FX_G2ON3_LOG=C:\vcr\g2on3_carma2.log` in the launching environment and download it. Gate: no `g2_unsupported` lines.
6. **Descent 3 Glide (only if wanted).** Its launcher forces OpenGL on `.124`, so a Glide test is a one-off.
   - Write `PreferredRenderer=4` with `-glide` and `FX_G2ON3_LOG` set.
   - Run to the first level and read the log for `gu*` refusals.
   - Pass: zero refusals and a correct fbshot.
   - Fail: implement the refused `gu*` calls in g2on3 (texture manager over `grTexMinAddress`/`grTexDownloadMipMap`, clip helpers over `grDrawTriangle`).
   - Either way `.124`'s shipped launcher stays OpenGL, so this does not gate the stack.
7. **`compat.py` record.** Last recorded 2026-10-01: Descent3, Carmageddon2, UnrealGold and UT436 verified; DeusEx runs. Re-record each title after its fullscreen pass on g2on3.

---

## 4. AmigaMerlin leftovers on `.124`

**VERIFIED, share:**
- No `Utility/Drivers/AmigaMerlin-3.1-R11-xp-x86/` exists, so the plan's rollback folder is **missing**.
- `Files/Drivers/3DFX/WinXP/amigamerlin_3.1_r11.exe` is a 7z archive. I md5'd its members by streaming them, without extracting:

  | Member | Size (B) | md5 |
  |---|---|---|
  | 3dfxOGL.dll | 2,646,009 | 8912a1388a15a8f6b3a75b6a1a344ee9 |
  | 3dfxvs.dll | 610,240 | 95634e870d73a33e64ddd138074f523b |
  | 3dfxvsm.sys | 174,720 | 83ee5503255fd9f9c2291253221cb466 |
  | glide2x.dll | — | a0d0841a178acda0dfc200ef9e31f5db |
  | glide3x.dll | 344,064 | 8c376063b95fa9a4d05a03626a2a1e5c |
  | 3DfxSpl2.dll | — | b453996bc7985e7d1a8b48831daa7a7d |
  | 3DfxSpl3.dll | — | 28cb18687ca97f0bc9ccd19770e49065 |
  | dxtn.dll | 0 | — |

- `.124`'s latest `versions.json` (perf_1218/icd099/round_099_shots/d3_099s_warm) shows:
  - 3dfxOGL `8912a138` (2,646,009 B), 3dfxvs `95634e87`, 3dfxvsm `83ee5503`: **byte-identical to R11**;
  - glide3x_am31 `8c376063` and glide2x_am31 `a0d0841a`: also R11.
- The md5 of `.124`'s **3dfxSpl2.dll has not been read**. R11's is b453996b.

**VERIFIED: the AmigaMerlin glide2x does not load 3dfxSpl2.** The R1/R11 `glide2x.dll` is a Glide 2-to-3 translator. Its strings show `glide3x.dll`, `GlideXP.dll` and `_grSplash@20`, but no `3dfxspl2`. Only a native Glide 2 loads `3dfxspl2.dll`: the Voodoo2 1.02.00 Win2K kit, the Win9x 3.02.02 kit and the V3 kit all name it. g2on3 forwards `grSplash` to glide3x, and our h5 glide3x loads `3dfxspl3.dll` (gsst.c:1192). **INFERRED:** on `.124`, `3dfxSpl2.dll` is therefore loaded by nothing, which is what the live check below confirms.

### Live module check (box steps for the owning stage; no tool install needed)
XP Pro `tasklist` exists on `.124`: `splash_ab.py` already used `EXEC tasklist /m 3dfxspl3.dll` there.

For each live Glide 2 title (UT436 Voodoo, Unreal Gold, Deus Ex, Carmageddon 2), launch from the shortcut. Then, while it renders:

```
EXEC tasklist /m 3dfxSpl2.dll      -> expect "INFO: No tasks are running..."
EXEC tasklist /m 3dfxSpl3.dll      -> expect the game exe
EXEC tasklist /m glide2x.dll       -> expect the game exe
EXEC tasklist /m 3dfxOGL.dll       -> expect none (also run during every OpenGL title: Q2, Q3, RTCW, DOOM 3, CS 1.6, UT OpenGLDrv)
```

Close with WM_CLOSE. `tasklist /m` gives names, not paths. Carmageddon 2 loads its **game-local** `3DfxSpl3.dll` (AmigaMerlin's 28cb1868; see §5), so "3dfxSpl3 loaded" there is not proof ours ran. Prove which file it was with `REGREAD`-free means: rename the game-local copy aside and repeat.

Also read before any removal:
- `REGREAD HKLM SOFTWARE\Microsoft\Windows NT\CurrentVersion\OpenGLDrivers` to confirm no entry names 3dfxOGL;
- the `3dfxvsm` and `3dfxvs` keys under `Services` (`REGREAD HKLM SYSTEM\CurrentControlSet\Services\3dfxvsm`), for Start and the bound display instance.

### Prerequisites (host-side, before touching the box)
1. **Rollback package on the share first.**
   - Extract R11 on the host into the scratchpad. Then put each file at `Utility/Drivers/AmigaMerlin-3.1-R11-xp-x86/<name>` with `scripts/fleet/sharewrite.py put`, which reads each file back through `/mnt` with an md5 check.
   - Write a `MANIFEST.txt` with the md5s above, and note that 3dfxOGL/3dfxvs/3dfxvsm are R11, **not** R1 (R1's driver2k differs: 3dfxOGL 1,102,096 B 33b951db, 3dfxvs 9bbcd2a9, 3dfxvsm b9fc1673).
   - Add a box-side `reg export` of `Services\3dfxvsm`, `Services\3dfxvs` (if present) and the OpenGLDrivers key, taken on `.124` at removal time and uploaded beside the package.
   - **Not** under `Files/Utility/Drivers/`, which is a different folder.
2. **Fix the harness before removing 3dfxOGL (VERIFIED defect).**
   - **Update 2026-12-24: done.** `collect_effective_drivers` stamps the stock lane with the ICD
     `OpenGLDrivers` registers (`registered_icd`, since 2026-10-02), and a title that loads its ICD by name
     with that file (`by_name_icd`, since 2026-12-19). `VERSION_FILES["icd"]` is only the package
     record and the offline default. Pinned by `test_the_stock_lane_names_the_registered_icd_not_3dfxogl`
     and `test_a_driver_loaded_by_name_is_the_file_on_the_row_not_the_registered_icd`. The lines below are
     the plan as written on 12-19. Retiring the file also ends Quake II's and Quake III's stock lanes, which
     load `3dfxogl` by name, not only the RtCW lane.
   - `v56k_bench.py VERSION_FILES` (line 163) maps `icd` to `system32\3dfxOGL.dll`.
   - `title_driver_paths()` (~470) defaults every title's ICD md5 to it, except RTCWCleanroom (~2982) and Doom3Cleanroom (~3048), which set `icd_path=SYSTEM_ICD_DLL` (`retroicd.dll`, 2964).
   - So today's rows record **AmigaMerlin's ICD md5 while our retroicd renders**. After removal they would read "-" (`file_identity` does not fail).
   - Fix: default `icd` to whatever `OpenGLDrivers\<name>\DLL` names (REGREAD) or to `SYSTEM_ICD_DLL`, and give each class its own path. Add a test in `tests/python/test_v56k_bench.py`.
   - Also decide what happens to the RTCW `api="amigamerlin"` comparison lane (~2315): removing 3dfxOGL ends it. **That is a user decision.**

### Order, gates and rollback

**Policy.** CLAUDE.md: "3dfx DRIVERS ARE NEVER CHANGED AUTOMATICALLY". Each removal is an explicit, user- or chat-confirmed act:
- one removal per `safe-reboot.py` boot, after its activation check;
- `retro-3dfx`-style predeploy is not applicable (we are deleting, not deploying), but `run_target_tests`-equivalent gates apply;
- never `REGDELETE` near `Services\vcrmp\Diag`.

| Step | Action | Gate after the clean boot | Rollback |
|---|---|---|---|
| 1 | ✅ already done: system32 glide2x is g2on3 (`glide2x_am31` kept) | g2on3 gates (§3) | FILECOPY am31 back |
| 2 | ✅ done 2026-12-20 (H9, `vcr-kmd/evidence/perf_1219/am_cleanup/`): `3dfxSpl2.dll` → rename to `3dfxSpl2_am31.dll` (keep it) | live module check shows it never loaded; UT436/UG/DX/Carma2 start, render, quit | FILECOPY back; no reboot needed |
| 3 | `3dfxOGL.dll` → `3dfxOGL_am31.dll`, **after** the harness fix and the OpenGLDrivers read | every OpenGL title starts on retroicd (`GL_VERSION` has `[voodoo-cleanroom 0.1.99]`); Q3/Q2/RTCW/DOOM 3 one bench cell each, fps within noise of the last rows | FILECOPY back |
| 4 | `glide3x_am31.dll`: the rollback copy only, nothing loads it. Leave it, or move it to `C:\vcr\rollback\` | no consumer (`tasklist /m glide3x_am31.dll` empty) | copy back |
| 5 | `3dfxvs.dll` / `drivers\3dfxvsm.sys` + service key: first confirm the vcrmp/vcrdd display instance is the only one bound (REGREAD of the Display class instance), then set `3dfxvsm` Start=4 (disabled) **before** deleting any file | the box boots to the vcr-kmd desktop at its mode; `vcrctl info` sane; `fbshot --clut` of the desktop | Start back to its read value; files from the share package. Needs a person if the box will not boot, so take this last, with the user around |

The bench's `VERSION_FILES` display/miniport entries must then become optional, or drop the vendor ones, or rows read "-".

---

## 5. Library fix: game-local 3dfx splash plugins

**VERIFIED**, by a case-insensitive search of the whole library at `maxdepth 4`. Only two titles carry splash plugins. All four files are 1,105,408 B with different md5s, so a size-only check (the T4 shape) would conflate them.

| File | md5 | Identity |
|---|---|---|
| `Carmageddon2/3DfxSpl.dll` | eff462cab8dab3a45e88b2622bfa7496 | unknown, game-shipped |
| `Carmageddon2/3DfxSpl2.dll` | 08a1b06fe2fee5a1e3b33f1d71b84705 | game-shipped (≠ R11's b453996b) |
| `Carmageddon2/3DfxSpl3.dll` | 28cb18687ca97f0bc9ccd19770e49065 | **= AmigaMerlin's / the V2 kit's 3dfxSpl3** |
| `UnrealGold/System/3DfxSpl2.dll` | 08a1b06fe2fee5a1e3b33f1d71b84705 | same as Carma2's Spl2 |

**Who is shadowed.** The loader looks in the application directory first.
- **`.124`, VERIFIED path:** Carma2 → g2on3 → our h5 glide3x → `LoadLibrary("3dfxspl3.dll")`. That finds `Carmageddon2\3DfxSpl3.dll` (AmigaMerlin's) instead of our vcrsplash `ea54675a`, so the wrong splash shows. It is cosmetic, but it defeats the custom-splash requirement.
- **`.243` (Voodoo 2, Win98), the parallel Voodoo 2 lane, INFERRED:** native Glide 2 (3.02.02 kit) loads `3dfxspl2.dll`. Both `UnrealGold\System\3DfxSpl2.dll` (UE1 runs from System) and `Carmageddon2\3DfxSpl2.dll` would shadow any custom Voodoo 2 `3dfxspl2.dll` that the other agent deploys to `SYSTEM`. **The Voodoo 2 splash work must not be declared done until these are inert.**
- `3DfxSpl.dll` (no digit): INFERRED to be an older Glide 2.4x plugin name. It is harmless to make inert, because a missing plugin means no splash (`FX_GLIDE_NO_PLUGIN` semantics).

**How the launchers are produced (VERIFIED).**

| Launcher | Generator | Spec location | Current behaviour |
|---|---|---|---|
| `Carmageddon2/Play Carmageddon 2.bat` (NT) | `scripts/fleet/stage-fleetres.py` | `"Carmageddon2"` spec (~2381): `glide_swap("glide2x.dll","glide3x.dll","glide.dll")` + `ipxwrapper_live()`, `"renames"` for the nGlide/IPXW sets | none for splash files |
| `UnrealGold/Play Unreal Gold.bat` (NT) | `stage-fleetres.py` | `"UnrealGold"` (~2340): `glide_swap("System\\glide2x.dll")` + FR_UE1DEV + viewport/RefreshRate, `"renames"` for `System/glide2x.dll` | none for splash files |
| `Carmageddon2/Play Carmageddon 2 - Voodoo.bat` (Win9x) | `scripts/fleet/stage-win9x.py` | `CARMA2_BAT` (970) via `voodoo_bat()` | deletes stray `GLIDE*.DLL` / `WSOCK32` etc. |
| `UnrealGold/Play Unreal Gold - Voodoo.bat` (Win9x) | `stage-win9x.py` | `UNREALGOLD` (~905) | deletes stray `System\GLIDE2X.DLL` |
| `UnrealGold/Host Unreal Gold LAN.bat` | not touched; it runs UCC only, with no Glide | — | — |

Neither title has a `provisioning/discmount/specs` entry, so `make-mount-launcher.py` is not involved.

**The change.** Use the existing "game-local wrappers ship under inert names" pattern; invent no new mechanism.

1. **Library rename (stage-fleetres.py `"renames"`)** so GAMESYNC stops shipping live names. Without this, a launcher removal would be recopied at every sync, giving non-zero `files_written` for ever and an icon rebuild every boot.
   ```python
   SPLASH_MD5 = {"3DfxSpl.dll":  "eff462cab8dab3a45e88b2622bfa7496",
                 "3DfxSpl2.dll": "08a1b06fe2fee5a1e3b33f1d71b84705",
                 "3DfxSpl3.dll": "28cb18687ca97f0bc9ccd19770e49065"}
   # Carmageddon2 "renames": add
   #   (n, (n + ".game", SPLASH_MD5[n])) for n in SPLASH_MD5
   # UnrealGold "renames": add
   #   "System/3DfxSpl2.dll": ("System/3DfxSpl2.dll.game", SPLASH_MD5["3DfxSpl2.dll"])
   ```
   `rename_file()` (~3613) writes the new name verified, then removes the old one through `self.writer` (libwrite: one sharewrite put per file, read back through `/mnt`, PUBLISH FAILED on the first miss). It refuses an md5 mismatch. Renames run after the launcher blocks (~3804), which is the required order.
2. **NT launchers (stage-fleetres.py).** Add a post block with a new marker, e.g. `"splash_inert"`, anchored before `start "" CARMA2_HW.EXE` and before `cd /d "%~dp0System"` respectively. It removes a **stray live copy** left by an older sync, **unconditionally**: no box needs a game's splash plugin, and on boxes without 3dfx silicon nGlide never loads one.
   ```bat
   rem ---- game-local 3dfx splash plugins ship inert (see stage-fleetres.py) ----
   if exist "%~dp03DfxSpl.dll"  del /f /q "%~dp03DfxSpl.dll"  >nul
   if exist "%~dp03DfxSpl2.dll" del /f /q "%~dp03DfxSpl2.dll" >nul
   if exist "%~dp03DfxSpl3.dll" del /f /q "%~dp03DfxSpl3.dll" >nul
   ```
   For Unreal Gold, one line on `"%~dp0System\3DfxSpl2.dll"`.
   - Delete, not move: the `.game` copy is the library file, so a move would just overwrite it with the same bytes. Follow `glide_swap`'s rule that no launcher rewrites a library-shipped file.
   - Single-line `if`s only, no `( )` blocks.
   - No parentheses in any value.
3. **Win9x launchers (stage-win9x.py).** In `CARMA2_BAT`'s body add `if exist 3DFXSPL.DLL del 3DFXSPL.DLL`, `... 3DFXSPL2.DLL ...` and `... 3DFXSPL3.DLL ...` next to the GLIDE deletes. In `UNREALGOLD` add `if exist System\3DFXSPL2.DLL del System\3DFXSPL2.DLL`. COMMAND.COM dialect, no blocks.
4. **Validator and tests.**
   - Add a `validate-staged-library.py` FAIL for any live `3dfxspl*.dll` in a title tree.
   - Extend `tests/python/test_fleetres_staging.py` and the stage-win9x test for the new lines.
5. **Order to run.**
   - `stage-fleetres.py --only Carmageddon2 --only UnrealGold` (launchers, then renames).
   - Then `stage-win9x.py --update --only ...`.
   - Then the validator.
   - Then the staged-game loop: purge and GAMESYNC on `.124`, confirm with `tasklist /m 3dfxspl3.dll` and fbshot that **ours** loads in Carma2, then push to every box.
   - Do not bump `_deploy_generation.txt`; neither generator creates a title.

---

## 6. Tooling T1, T2, T4

**T1 (VERIFIED, still present).**
- **Update 2026-12-24: fixed**, and wider than the regex. The tag is in GL_VERSION since 0.1.83, which
  neither file read, so `run_bench.py`'s six runners now take the GL_VERSION line too and rows
  record `gl_version` (`tests/python/test_bench_version_parse.py`).
- `.claude/skills/driver-bench/run_bench.py:875` uses `re.search(r"\[retro3dfx ([0-9.]+)\]", gl)`.
- `benchmarks/ingest.py:30` uses the same regex; it also writes the `retro3dfx-{ver}.json` filename (line 115) and the icd label "retro3dfx-gl" (76).
- Since 0.1.83, `GL_VERSION` carries `[voodoo-cleanroom 0.1.N]`, so both report "unknown" for every current build.
- **Not in the v56k lane:** `v56k_bench.py` parses `voodoo-cleanroom` correctly (451, 2450, 2702).
- Fix: `r"\[(?:retro3dfx|voodoo-cleanroom) ([0-9.]+)\]"` in both files.

**T2 (VERIFIED, still present).** `.claude/skills/driver-install/game_sweep.py` `CLEANROOM` uses these paths:

| Path | Status on host |
|---|---|
| `voodoo-cleanroom/build/opengl32.dll` | absent |
| `build-mesafx/opengl32.dll` | absent |
| `scripts/3dfx/out/*` | absent |

The real artifacts are `voodoo-cleanroom/out/opengl32_retail.dll`, `out/glide3x_h5.dll` and so on, all present.
- Not in the v56k lane: the deploys there use their own scripts.
- Fix: point the lists at `voodoo-cleanroom/out/`.
- **Update 2026-12-24: not applied, because it would do harm.** `out/` holds September builds and
  is not kept current, so this fix would copy stale drivers into every game. Today the sweep stops
  with "no icd artifact found", which is the safe failure. It needs a manifest of the deployed builds.

**T4 (VERIFIED; the line number has moved to ~3157).** `v56k_bench.py`:
- `DANGEROUS_GLIDE = {989027: ...}`
- `WRAPPER_GLIDE = {1310720: ...}`

`preflight_title_dlls()` (~3188) matches **by size only** and *moves files aside* on a size match. **It hits this lane:**
- A future glide3x of exactly 989,027 B would be refused.
- Any 1,310,720-byte DLL beside a game exe would be moved to `.v56kbak`.
- The 1,105,408-byte splash files show that the library has same-size-different-content families.

Fix: key the table on md5:
- the nGlide set (`NGLIDE_MD5` in stage-fleetres.py: glide2x e4867e04…, glide3x 8b6ba245…, glide.dll f0ee3724…);
- the 989,027-byte build's md5, read from FINDINGS.

Add a test.

**Update 2026-12-24: T4 fixed, with one change to the plan.** The refusal of the 989,027-byte
build stays keyed on SIZE: a second build of that size is on record with another md5 (b97ea5f9,
archived 2026-12-02), so an md5 key would let a rebuild of the broken source through. It names
the md5 now. The nGlide move-aside is keyed on md5 as planned and also covers nGlide's
1,331,200-byte glide3x.dll. `--allow-open-glide` was dead (`preflight_title_dlls` never read it)
and now works. Tests in `tests/python/test_v56k_bench.py`.

---

## What this stage did NOT do (by rule)

- No box connections.
- No edits, commits, pushes or share writes.
- Nothing from the user-only list was done: Glide 094 DOOM 3 asm, the Quincunx verdict, AAF D7/D6, the panel AA tab and publishing, the 85 Hz A/B, FORKS.md labelling, the panel icon.

Every removal in §4 and every library write in §5 is for an owning stage to run under the gates above. §4 steps 3–5 also need explicit user or chat confirmation under the 3dfx-driver rule.
