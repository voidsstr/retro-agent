# What is left: Voodoo 5 6000 (clean-room) and Voodoo 2 (2026-12-22)

How this list was made:
- An inventory workflow read the V5 plan (`docs/v56k-benchmark-plan.md`), the clean-room
  README, CHANGELOG and FORKS, every evidence README from `perf_1216` to `perf_1220`, the
  research queue `docs/research/v5-1219/04-queue.json`, the Voodoo 2 README and plans, and
  git. Seven readers and a critic produced 315 raw items.
- They are merged here and corrected against the board runs of 2026-12-21.
- An item's state is the newest evidence for it. The plan's resume points remain the hand-off
  for each run.

## Closed on 2026-12-28

- **ICD 0.1.106 PGO out-of-sample step: RUN, VALID (2026-12-28 15:35-16:59)** - B (PGO+LTO `5599d4d2`) beat plain 0.1.106 (`8b5f1da7`) in all six cells the training never ran, three CONFIRMED (Quake II demo2 +1.59 %, Quake II 16-bit +0.94 %, TFE +5.02 %), three faster but not confirmed (Quake III 640 +4.33 %, RtCW 640 +3.31 %, TSE demo0002 +6.76 %); same frames; DOOM 3 dropped by the user before the run; `.124` put back on 0.1.100 `aa5b20e2` (`vcr-kmd/evidence/perf_1223/icd0106pgo_oos/`). The adoption question stays open as item 15.
- **G49 part B and the Direct3D CS:S lane: dropped by the user (2026-12-28)** - CS:S and DOOM 3 on the V5 6000 are too slow to be worth it; the part B A/B was abandoned in its first boot (0x11 only: d3dprobe 42/42 + 38/38, CS:S 4.39 / 4.45 fps), bit 3 never ran on silicon, `.124` put back on the census pair with `D3DFastSetup` absent (`vcr-kmd/evidence/perf_1228/g49b/`; build archived, `~/.retro-fleet/v5-builds/g49b_silicon_1228/`).

## Closed on 2026-12-28

- **Our Voodoo 2 Glide 2 is in every applicable title on `.243`** (`voodoo2/results/deploy_all_1228/`, "Waiting on you" 11).
  - **Deployed:** `cff8df2d` is game-local, read back by md5, in Quake II, the Quake II mission
    packs, GLQuake, Hexen II, Half-Life/TFC/DMC, SiN, Unreal Gold, UT 436, Carmageddon 2, and
    Wing Commander Prophecy and Secret Ops. Each started from its staged launcher, wrote our
    `FX_V2_TRACE` and rendered frames.
  - **Launchers:** the Unreal Gold and Carmageddon 2 launchers used to delete any game-local
    `GLIDE2X.DLL`. They now keep one marked `GLIDE2X.KEP` (`scripts/fleet/stage-win9x.py`), which
    only the deploy tool writes.
  - **Excluded:**
    - Die by the Sword faults in `DINPUT.DLL` on 3dfx's kit too.
    - Rogue Squadron never reaches Glide on either Glide.
    - Kingpin, POD Gold, Motorhead, NFS II SE and Starsiege have no shortcut: no DAEMON Tools on
      `.243`.
    - Turok 2 and NFS III are Glide 3, which is not deployed: our Glide 3 measured -0.7 % in
      ab1220.
  - **Half-Life:** it carries the known residual from `iter1222/apply/APPLY.md`.
  - **Rollback:** `voodoo2/tools/deploy_glide243.py --title <T> --remove`.
  - **Open, title defects found on the way (not Glide's):** Die by the Sword's DirectInput fault,
    and Rogue Squadron's start-up hang on `.243`.

## Closed on 2026-12-25

- **G49's census measured on `.124`: CS:S is 94.7 % indexed lists, and parts A+B would send 45.9 % fewer vertices (an upper bound)** (`vcr-kmd/evidence/perf_1223/css_fs/census/`, README section "Then: G49's census", 19:41-19:58; build `~/.retro-fleet/v5-builds/census_g49_1225/`). The build is f1b3673f + 8f116c66 + 0b15329a, rebuilt; the base reproduces the deployed 52818d76/acded001 except PE time stamps, and the emitters' object is identical. Only `vcrdd.dll` changed (f0ab04f8); the miniport stayed acded001, latched word 0 = arm A. Timed plays 4.22 / 4.27 against A's 4.25, with the same triangles and setup words, so it stays installed. d3dprobe's default set passed 42/42. The timedemo has 4,032,756 INDEXEDTRIANGLELIST2 triangles, of which part B would continue 70.7 %, and 225,701 TRIANGLEFAN_IMM triangles (part A: -22.9 % vertices). Nothing was refused. That is 12,775,371 vertices -> 6,915,787 without the S/W guard or part B's later y-tie rule. Part B (bit 3) on silicon is the lever this points at.
- **NV10 program memo measured on `.124`: +3.24 %, speed passes; the picture check could not give a verdict (VALID, decision NOT PASSED)** (`vcr-kmd/evidence/perf_1225/nv10memo/`, 2026-12-25 20:40-22:06, box as found). DOOM 3 ratio mode: memo off 8.457 fps (4 runs, spread 0.16 %), memo on 8.731 (spread 0.08 %), every on run above the off median; the memo answered 99.9999 % of 4.33 M lookups, the counters match, `fxnvClassify` fell from 2.28 % to 1.0 % of the profile. Frames 1800 and 2100: identical in all three captures. Frames 300, 900 and 1500: **the two memo-OFF captures differ from each other** (41k-124k px), so the rule gives no verdict; the memo's own extra difference there (0 / 6,435 / 4,556 px) is far inside that noise. `sheet_f1500_o_m_o2.png` shows the cause: **the right half of frame 1500 is lit in one memo-off run and dark in the other** - the same dark half S6 showed in every arm against llvmpipe's reference, so it is intermittent on silicon, not fixed. That intermittent light (ours or the game's) is the next quality question, and it has to be settled before any DOOM 3 picture rule can judge a lever. The memo stays default off until then.
- **NV10 program memo built: ICD 0.1.111-nv10memo (`RETROGL_NV10MEMO=1`, default off), NOT run on silicon** (fork `retro3dfx-0111-nv10memo` `8d2970f` on 0.1.108-int, DLL `3dd4688d`, `~/.retro-fleet/v5-builds/icd0111nv10memo/`; host only). S6's ratio profile spends 2.97 % in the classifier because DOOM 3 sets the program every pass (4.33 M key builds for 4 misses); the memo answers from a (program, mask) match whose cache entry's generation is unchanged, exactly (`tests/python/test_icd_nvmemo_real.py`). Its `.124` step is written, dry-run (DRY RUN OK) and UNARMED: `vcr-kmd/evidence/perf_1225/nv10memo/` (O/M ABBA x2, pictures o/m/o2, about 1 h 35 min; PASS >= +1.5 % with every M run above O's median, same counters, 0 px; NO-GO under +1 %). Expected +2 to +3 % [model, untested]. The specular pass's real cost (~31 ms a frame) is the generic vertex/clip/emit path on +46 % vertices; guard-band clipping (~5.4 % of the profile, changes edge pixels) is the next candidate.
- **The shadow FIFO's P2 measured on `.124`: NO-GO, the line is closed** (`vcr-kmd/evidence/perf_1224/glide094n_p2/`, run 12:01-13:03, one boot, cfg 5). RtCW's pairs -0.44 % (95 % -1.27 to +0.39), Quake III -3.97 %, TSE -4.44 %, Unreal Gold -8.07 %; Quake II frames the same; 0 Glide errors; box put back. P3 is not built; the default stays off.
- **The Voodoo 2's GLQuake and Unreal Gold period targets are beaten on `.243`** (vsync off; GLQuake sound off). GLQuake demo1: ours 63.7, kit 64.1 against 60.5 - vsync on costs 9.8 fps. Unreal Gold's flyby: ours 17.40, kit 17.17 against 17.06 (sound off); with sound, ours 13.43 against the kit's 13.14.
- **Quake II on `.243` is CPU-bound at every mode** (sound off, demo1, MiniGL): about 30 fps at 512x384, 640x480 and 800x600, on our Glide 2 and 3dfx's kit alike (within 0.3 fps), and 8-bit paletted textures change nothing. So item 12's 800x600 launcher switch is free on speed; it still waits on your look at the monitor.
- **DOOM 3's NV10 back end ran on silicon: S6 on ICD 0.1.108-int is VALID and passes on the numbers** (`vcr-kmd/evidence/perf_1225/icd0108s6/cmp_s6.txt`, 640x480x32, cfg 5, 3 runs an arm, every arm within 0.5 %). A (ARB) 12.1 fps; B (switch on, ARB) = A exactly; C (NV10 flat) 8.6 (-28.6 %); D (NV10 ratio) 8.4 (-30.3 %); E (ratio, `r_skipSpecular 1`) 11.5 - so **the specular pass costs 36 %** and is the NV10 path's optimisation target. 4.34 million draws under combiners, 0 unknown, 0 soft. The design had estimated 9.2-10.2 fps for C. **Pictures need your eyes** (`sheets/s6_*.png`: A, C, D, the llvmpipe ARB2 reference and the differences): C and D add the specular highlights the ARB path lacks (frame 1500's ceiling lamp now matches the reference), C's specular on frame 900's left pillar looks brighter than the reference, and the right half of frame 1500 is dark in all our arms (A too, so not NV10's) but lit in the reference. Box put back as found.
- **Lever D (call deferral, ICD 0.1.108-defer `171734cf`) measured on `.124`: does NOT pass, closed** (`vcr-kmd/evidence/perf_1224/defer124/a/defsum.txt`, VALID, 99 cells, 13:05-15:17, kernel pair unchanged, box as found). RtCW x16 +1.13 % (rule: +1.5 % and every run above the off median; 5 of 6), Quake III x16 -0.54 %, x32 -0.10 %, TSE x32 -0.61 %, Quake II x32 -0.06 %, DOOM 3 -1.4 % (1+1, reported only); every frame the same. A0's stop rule held (RtCW 96 % of the FIFO bytes eligible, 0.64 ms a frame), but B waits on A1 (glidelab's memory walk), which is not built. **Code layout** (A7): the candidate is 2.1 % slower than 0.1.105 in Quake III x16 and 0.8 % in TSE at the same settings, so a build-to-build difference under ~2 % is not evidence of a lever.
- **The byte slope is real (A8, test knobs, pictures wrong by design):** cutting 12.6 % of the FIFO bytes (W depth) bought RtCW +5.16 % and Quake III +1.89 %; the white arm (constant colour, 12.6 %) RtCW +3.26 %, Quake III +2.08 %; both (25.2 %) RtCW +5.84 %, Quake III +3.75 %. By the contract (`perf_1223/rtlevers/README.md` 3.4): **C36 (constant colour on the two-unit world) is the next ICD build**, and **W-buffer depth is question 16 below**.
- **C36 measured on `.124`: NO-GO, `RETROGL_C36` stays off** (`vcr-kmd/evidence/perf_1225/c36/`, VALID, 54 pieces, 18:19-19:32, box as found, kernel pair unchanged). RtCW x16 -0.11 % (rule +1.5 %; 3 of 6 runs above the off median), Quake III x16 +0.08 %, x32 +0.25 %, TSE -0.15 % and Quake II -0.06 % (C36 never engages in either); every frame the same. C36 did what it was built to: 22,260 of RtCW's 60,065 pipeline runs and 38,889 of Quake III's 125,842 drew with the constant, 0 validations added. **So the PARGB bytes of the two-unit world are not what binds those frames**, and A8's white-knob gain (RtCW +3.26 %, Quake III +2.08 %) must come from the draws C36 cannot serve (one-unit, multi-colour, blended) or from the white texture's own fill effect - an open question for the byte model, not a lever.
- **C36 is built: ICD 0.1.110-c36 (`RETROGL_C36=1`, default off), NOT run on silicon** (fork `retro3dfx-0110-c36` `dd2420c`, DLL `94245806`, `~/.retro-fleet/v5-builds/icd0110c36/`; host only). A two-unit draw whose every vertex is one RGBA takes it from the per-TMU constant register, chosen only in a texture setup already pending, so Glide drops PARGB (4 of 36 bytes a vertex) with every draw reading the same values (`tests/python/test_icd_c36_real.py`). Its `.124` step is written, dry-run on the host (DRY RUN OK) and UNARMED: `vcr-kmd/evidence/perf_1225/c36/` (`RETROGL_C36` 0 against 1 on the one DLL; RtCW x16 6 + 6 ABBA deciding, Quake III x16/x32 4 + 4, TSE x32 and Quake II x32 3 + 3, an untimed FX_PROFILE round, 10 frames as c0/c1/c0r triples plus the FX_LOD_BIAS control; 54 pieces, about 1 h 20 min; PASS = RtCW >= +1.5 % with every c1 run above c0's median, the rest within spread, 0 px, no log growth; NO-GO under +1 %; DOOM 3 not in it). The expectation is the white arm's RtCW +3.26 % / Quake III +2.08 % at most [model, untested].
- **`.124` was put back by hand** (12:00): the S6a waiter had given up at 08:01 while the box was off (it also counts DAEMON Tools' `daemon.exe` as in use). System ICD and game-local copies `aa5b20e2`, DOOM 3's key intact, box state as before (`perf_1223/icdnv10s6a/*_1225.txt`).

## Closed on 2026-12-24

- **Direct3D G49 part B: indexed triangle lists autostripped onto the setup unit** (`077100ab` + `74720f36`, vcr-kmd, `Diag\D3DFastSetup` bit 3 = 0x08, DEFAULT OFF; host only, NOT run on the 86Box bed or on silicon; `vcr-kmd/evidence/g49b_1224/`, build in `~/.retro-fleet/v5-builds/g49b_1224/`). The lever for UT2003, UT2004 and CS:S, which draw indexed lists: shared edges go out as strips and fans (an indexed six-triangle strip: 8 vertex commands against 18). Bit 3 clear is part A register for register (20,249 traced runs). The review caught a y tie: the setup unit breaks a y tie by slot, so a continued triangle could get different interpolants than its START; it now continues only where the order matches. Whether the VSA-100 breaks ties like 86Box, and how much each title gains (no census yet), wait for `.124`.
- **ICD 0.1.108-int and lever D are built and reviewed** (lever D measured 2026-12-25 - does not pass, see "Closed on 2026-12-25") (host, Wine, Docker; `vcr-kmd/evidence/perf_1224/icd0108/`, steps `perf_1224/defer124/` unarmed). 0.1.108-int = 0.1.106 + NV10 S5, one conflict (the build tag); lever D holds a long GR_TRIANGLES list's tail so the next call can merge it, off unless `RETROGL_DEFER` is set; unset it is 0.1.108-int's Glide stream exactly. The review found the evidence's build logs gitignored and `glFlush` not flushing the held calls; both fixed (13 driver mutants caught). Expected RtCW +1.6 to +2.5 %, Quake III +0.7 to +1.2 % [model, untested].
- **GLQuake can now run under [S2]'s conditions** (Voodoo 2 lane, host only; `scripts/benchmarks/glquake_win9x_bench.py --env`, plan `voodoo2/plans/glq_nosound_1224.sh`): the game starts from a Win9x-safe RUN.BAT that SETs `FX_GLIDE_SWAPINTERVAL=0` with `-nosound -nocdaudio`, and both 3dfx's 3.02.02 kit and our cvg Glide 2 honour that variable in grBufferSwap [V, disassembly and fork source]. An arm without it measures what vsync-off is worth on the box. Not yet run on `.243`.
- **The shadow FIFO's re-calibration** (`vcr-kmd/evidence/perf_1224/shadowsim2/`, host only; reviewed, 19 of 19 planted faults caught): P1's "6-11 times the model" compared its arms with P0's P2 row, not with P1's own modes; replayed as built, mode 2's cap copies wait out the bus and mode 3 pays a fence at every packet end, and two fitted terms reproduce all four traced P1 cells within 1 point. GO by the rule at the central +11.4 % (RtCW P3 sparse, aliased mirror), NOT ROBUST (within +1.3 to +11.8 %); P2, packet-bounded, runs next as the measurement step, and its RtCW cell decides P3.
- **Direct3D G49 part A: strips and fans continue on the setup unit** (`a7fc9a64`, vcr-kmd, `Diag\D3DFastSetup` bit 2 = 0x04, DEFAULT OFF; host only, NOT run on the 86Box bed or on silicon; `vcr-kmd/evidence/g49a_1224/`). TRIANGLESTRIP, TRIANGLEFAN, their indexed forms and TRIANGLEFAN_IMM go out as one BEGIN and then one vertex a triangle (a six-triangle strip: 8 vertices and 88 words against 18 and 198). With bit 2 clear the register stream is the old driver's byte for byte (true-source proof against 25830b52); with it set an independent setup-unit model forms the same triangles and culling. A vertex past 256 in |S/W| or |T/W| sends the rest of its primitive as STARTs (3dfx's HAL stopped at 257.0). The review caught a recovered FIFO stall dropping the rest of a primitive; it now costs one triangle, as today. Boots A (absent), B (0x15) and D (0x115) wait for `.124`; build archived in `~/.retro-fleet/v5-builds/g49a_1224/`.
- **The Voodoo 2's Unreal Gold runner** (`8746fbde`, `voodoo2/ue1run.py`, `voodoo2/plans/ue1p1224.json`): times the castle flyby's cycle 2 on `.243` against [S2]'s P166 17.06 fps with Win9x-safe reads only (DOWNLOAD, never EXEC), puts every file back and says so, and calls a figure [S2]'s only on a P166 without MMX with 64 MB, under a hold, with no Glide registry setting. Host-tested against a fake box (119 tests, 109 mutations); not yet run on `.243`.
- **DOOM 3's NV10 stage S5 is built and reviewed** (P4 in the ratio mode; fork
  `retro3dfx-0108-nv10s5` `30e2152`, pushed; DLL `f4cc1a6b`; host, Wine and Docker only, NOT run
  on silicon; `vcr-kmd/evidence/perf_1223/icdnv10s5/`). The Wine run caught Mesa re-installing
  the ICD's driver hooks at every make-current, which dropped S5's wrappers (fixed). The review
  caught the effective lobe's 64x64 class tables reading 13 LSB low at a 10-degree highlight's
  peak, in the two classes that carry 92 % of demo1's effective-lobe draws (now 256x256, every
  peak within 0.53 LSB), and a cull test that could not see an unsafe margin (it now models the
  game's 32x32 normalisation cube).
- **The shadow FIFO's P2 built, reviewed twice and host-tested** (Glide 094n `6d23793` on `185e733`, fork branch `retro3dfx-094n-trickle`, C DLL `415b3dda`; `vcr-kmd/evidence/perf_1224/glide094n_p2/`). `FX_GLIDE_SHADOWFIFO=1` trickles whole packets at every room check under a model of the posted-write buffer. The engine harness holds it to a reference model and checks that the trickle copies what the policy allows (liveness), that every drain ends with a fence, and that the ring holds no copied entry. 30 + 32 + 14 planted P2 faults are caught. The glue ran under Wine 8 (64 of 64). Its `.124` step is written, dry-run and UNARMED: the hold comes first, and RtCW is judged on its ABBA pairs. Prediction for this build: RtCW +5.2 % centrally (+3.8 to +4.7 % at the as-built cost), -2.1 to +0.5 % under the NO-GO calibrations.
- **The bench's game-local Glide guard (T4, README §16.5).** `v56k_bench.py` renamed **any**
  1,310,720-byte `glide2x`/`glide3x.dll` beside a game to `.v56kbak` on the box and measured
  system32's Glide instead, and it missed nGlide's 1,331,200-byte `glide3x.dll`. The move now
  happens only for nGlide 2.61's md5s. A same-size file with another md5 is left alone and the
  title is refused. The refusal of the box-freezing 989,027-byte open Glide stays keyed on size, on
  purpose, and now names the md5. `--allow-open-glide`, accepted and ignored until now, works.
- **driver-bench and `benchmarks/ingest.py` name our ICD's build again (T1).** Since 0.1.83 the tag
  is in GL_VERSION, which neither read, so every current build was recorded as `unknown` /
  `unversioned`. Both read it now, and rows record `gl_version`
  (`tests/python/test_bench_version_parse.py`).
- **AmigaMerlin removal step 3 waits only on your decision** ("Waiting on you" 2). The bench's
  ICD stamping was already right, and retiring `3dfxOGL.dll` ends three comparison lanes, not one.
- **The `.243` night job's host side is on `master`** (`8d1425cb`). `.243` left the network at 00:33,
  before the job's first command, so nothing ran on the box (`voodoo2/results/v2night1223/`).

## Closed on 2026-12-23

- **The 12-22/23 `.124` queue ran to its end** (`vcr-kmd/evidence/perf_1221/queue_main_1222.sh`, log `queue_main_1223.log`; then the 0.1.106 and shadow-FIFO gates, 06:12-09:06):
  - ICD 0.1.105 (`perf_1221/icd0105`, DOOM 3 again in `perf_1222/icd0105_d3redo`): 15 of 16 criteria pass and no undisturbed cell is slower or wrong; DOOM 3 +2.42 % in every cell (COMPACT2 alone +1.66 %), Quake II +0.30 %, RtCW +0.25 % once the demo-body reader stopped reading the loading screen (`gatesum.py` checks the window against the game's clock), Quake III and TSE level. Counter-Strike gave no verdict.
  - Glide 094k (`perf_1222/glide094k`): **passed** - no title slower (RtCW +2.28 %), Quake II frames identical; it can replace 094i in `deploy0104`.
  - ICD 0.1.106-quality (`perf_1222/icd0106q`): **passed** (Quake II -0.45 %, reported only).
  - ICD 0.1.106 = 0.1.105 + the quality fixes (`perf_1223/icd0106`): **not passed** - Quake III 16-bit -0.25 % and TSE -0.27 % against 0.1.105, both beyond A's spread [I: code layout]; Quake II +0.10 %. The PGO+LTO test of that reading is "Waiting on you" item 15.
  - The shadow FIFO P1 (Glide 094m, `perf_1223/glide094m_shadow`): the mirror **loses on every title** - CS -10.7 / -6.4 %, Quake II x32 -11.8 / -5.0 %, Quake III x16 -12.2 / -7.4 %, Quake III x32 -5.6 / -2.6 %, RtCW x16 -13.9 / -6.6 % (mode 2 / mode 3 against off), 6-11 times the simulator's cost. The re-calibration is under Running. P0's traces and ring costs (`perf_1222/glide094l_fifostat`, `perf_1222/ringcost`) had said GO.
  - The Counter-Strike warm-up probe (`perf_1223/cswarm`): slow CS runs wait on the disk (pages read in during the cell, r = -0.95); warm cells still spread 86-131 fps, so CS cannot settle a small A/B - gates use Quake II, Quake III and RtCW. Open, on the host: our ICD's per-frame heap and VirtualAlloc traffic (71-84k demand-zero faults a CS run). The probe also found the Half-Life CD key in four committed Dr Watson dumps; they are redacted and the secrets test scans binaries now.
- **Unattended `.124` jobs now ask whether a person is using the box** (`bd702196`): `scripts/fleet/boxbusy.py`
  (one PROCLIST + one WINLIST: idle only with every process background and the focus on nothing, the shell, the
  agent's own minimized console or the screensaver; unsure = busy). The NV10 S6a step looks twice before it
  starts and once before every piece and picture run, and its put-back closes only its own game
  (`games_gone.py --mine`) and keeps the hold, writing nothing, when someone else's runs. `census_run.py` does the
  same around its deploy, plays and `d3dprobe`. Host-tested (58 tests, 15 whole-script runs on stubs); not yet
  run on the box. Found when the 20:13 S6a step's put-back would have closed a person's Quake 2.
- **The NV10 lane runs on DOOM 3 1.3.1** (`d58a821d`, `28bda6b4`): the library's `DOOM3.exe` moved to 1.3.1 at
  22:16 and no 1.3 copy is left. `nvxref.py` and the S0e Wine harness take 1.3 or 1.3.1 by md5 and refuse
  anything else; 1.3.1 issues the same combiner calls as 1.3 (renderer code at +0x200, design Appendix B.1). S4's
  ICD `26623b36` played demo1 twice on a 1.3.1 tree under Wine: all 12 checks pass, and the reduced trace holds
  S4's fixture's six windows. `doom3_v5patch.py` already knew 1.3.1 (`a748a8b3`).
- **Everything that existed only in the q2once worktree is archived** (2.8 GB, 3,213 files, md5-verified) in
  `~/.retro-fleet/v5-builds/q2once-1223-full/`, the ICD 0.1.106 PGO step's A and B DLLs included (`083fdb7f`
  corrects the README that named the wrong folder).
- **`.243` is back (19:42).** The 07:07 safe-reboot never came back, and a person powered the box on. Read at 22:05
  over one connection: agent 1.106.2, no game running, Retro Chat in front, no dialog, GAMESYNC idle; Quake II's
  `glide2x.dll` `cff8df2d` and `3dfxgl.dll` `4cfb7da7` as staged, no `mgl*.dll`. The V2 runs resume on this power-on
  boot with no reboot (three of `.243`'s last six reboots needed a person).
- **`D3DFastSetup` 0x11 is the default when the value is absent** (`0b63f390`; an explicit 0 keeps it off).
  Counter-Strike: Source's timedemo is 5.2 % faster with the same pixels (`vcr-kmd/evidence/perf_1223/css_fs/`),
  System Shock 2 1.8 %. Built (`vcrmp.sys` `bfc993ae`), **not deployed**: `.124` runs `acded001`, where absent
  still means 0. It goes out with the next display-driver deploy.
- **The DP2 walker reads nothing past a stream that ends inside an IMM alignment pad** (`b445368a`, host-only). A
  14-byte stream used to draw 100 triangles from the bytes after it. Every well-formed stream walks as before (40,000
  random streams against the frozen old walk). It rides with the next `vcrdd.dll`.
- **The ICD 0.1.106 PGO+LTO step's evidence is in the repo** (`68f9200b`): see "Waiting on you" item 15.
- **Counter-Strike: Source v34 runs on `.124`'s Direct3D HAL, and its maps draw** (`vcr-kmd/evidence/perf_1223/css_v5/`).
  - Asked for by the operator; staged by GAMESYNC under a TEST gate override (the rules refuse it on RAM and one GPU level).
  - dxlevel 60, the staged launcher, a clean quit. Valve's stress test: 28.8 fps at 640x480, 25.5 at 800x600, 14.6 at 1280x960.
  - de_dust2 with six bots first drew untextured: the HAL's 4,096-slot surface handle table filled (G42). The table now
    grows (`vcr-kmd/include/vcr_htab.h`), reviewed and deployed (`vcrdd.dll` 52818d76); the same match draws textured
    at 3.4-4.6 fps, 6,116 names at peak.
  - Open: four 16:1 DXT5 textures are refused (the TMU stops at 8:1), and the frame is HAL register traffic plus
    Source's software T&L. G47's command FIFO is the HAL lever; this match is its A/B scene. More RAM (the operator
    offered) would let the rules pass it without the override.

## Closed on 2026-12-22

- **DOOM 3 NV10 stage 1 is built and reviewed** (host and Wine only; `vcr-kmd/evidence/perf_1222/icdnv10/`).
  - S0: `tools/nvxref.py` reads the retail `DOOM3.exe` 1.3 in place and pins its combiner calls; `tests/native/nvref.h` is a float `NV_register_combiners` reference; `tools/nvspec_model.py` is the specular model. Seven of the design's figures did not reproduce, so the model's own are pinned.
  - S1 (ICD 0.1.107-nv10 candidate, fork `retro3dfx-0107-nv10` `cff1231`, DLL `3451e92b`): the 13 entry points, state, queries and display lists behind `RETROGL_NV10`; unset, the extension string is 0.1.105's. The review found `COLOR_SUM_CLAMP_NV` starting FALSE (the spec says TRUE) and `(int)(v + 0.5f)` taking 0.49999997 as 1; both fixed.
- **D3SSE passed its gate** and goes into ICD 0.1.105. It builds DOOM 3's DOT3 palette with
  SSE1: DOOM 3 640x480x32 +0.69 %, faster in every cell (`vcr-kmd/evidence/perf_1221/icd0105_d3sse`).
- **COPYPLAN (Glide 094j) is neutral and not adopted.** `__grDrawTriangleList` is bound by its
  stores, so fewer instructions around them change nothing (`perf_1221/glide094j_copyplan`).
- **Exact strips (XSTRIPS) are slower and not adopted.** Quake III's fans average 2.06
  triangles (`perf_1221/icd0105_xstrips`).
- **The swap-pending count is not a lever.** 1, 2 and 4 read the same in RtCW, Quake III,
  Quake II and TSE. The default 2 stays, and R5 below is answered (`perf_1221/swappend2`).
- **The 094i gate never tested the UE1 titles** (`perf_1221/glide094i/README.md`, "Correction").
  - UT99, Unreal Gold and Deus Ex reach Glide 3 through g2on3. g2on3 loads it by full path from
    system32, so the bench's `+ours` copy beside the game was never loaded.
  - Those rows, COPYPLAN's UT99 row and `ue1prof2` all ran 0.94g in both arms.
  - **Closed at 16:11: `ue1gate` passed.** The bench fix makes each UE1 `+ours` cell prove its Glide 3
    from g2on3's own log. 094i against 094g: UT 436 +0.2 %, Unreal Gold +0.3 %, Deus Ex +1.5 % (noise:
    one arm spans 131.7-153.5). The pictures are correct through the CLUT (`perf_1221/ue1gate`).
- **RtCW's two speeds are the game's first demo frame** (`perf_1221/rtmodes`).
  - The timedemo clock includes that frame, and the game's own work in it (`cgame`, `wolfmp`, with
    the thread partly blocked) varies by up to about 135 ms. That moves a run between 100.7 and
    104.9 fps.
  - The other 419 frames run 105.2-106.3 fps in every run.
  - Compare RtCW by the body fps (`rtmodes/analyse_rtmodes.py`) or many interleaved runs, never one
    run.
- **The CPU runs 940 B (4.1 us) ahead of the V5 6000's bus** (`perf_1221/overlap2`), 2-4x the
  estimate. That holds for every group size and for 1 chip and 4.
  - A shadow-FIFO "software bus master" therefore needs slices of at most about 940 B, each followed
    by at least 4.1 us of other CPU work.
  - RtCW's 2.66 ms stall takes at least 650 slices a frame, out of room for about 1,500.
  - The software bus master is being designed, with a step-0 trace and simulator (workflow
    `whh2qdby8`).
- **TSE's demo frames on 0.1.104 + 094i** (`perf_1221/tsestk2`): `grFinish` under the LFB lock is
  5.2 % of the frame. No driver change is planned; a game setting would avoid it.
- **TSE's CPU profile on 0.1.100 + 094i** (`perf_1221/tsestk`): engine 42.8 %, our ICD 21.9 %,
  our Glide 20.7 %. `__grSstStatus` (6.5 %) is the board draining under each lens-flare depth
  read. The 12-21 run's stack file turned out to be the 12-20 file left on the box; profile
  steps now clear the box first.
- **UE1 on Glide profiled** (`perf_1221/ue1prof`, UT, Unreal Gold and Deus Ex on 094g): the
  game's modules are 71-80 % of the CPU, our glide3x 14-23 %, g2on3 under 1 %, and
  `TlsGetValue` 2.7 %.
- **A fused one-pass vertex path for the ICD is designed**
  (`docs/research/v5-1222/fused-vertex-path.md`). It is exact by construction, estimated at
  +1-2 % per title, and is the vehicle for COMPACT2 without its gather copy. Its first step
  is a measurement.
- **mglx milestone 1 is built** (`minigl/`, our own Voodoo 2 MiniGL, MIT, host and Wine only). It has 3dfx's 368
  exports at 3dfx's ordinals, 58 GL entry points and no C runtime, and passes the P54C audit. Quake II demo1
  runs over it under Wine, and two runs send identical Glide streams. The adversarial review's 1 MEDIUM and
  5 LOW findings are fixed. The MEDIUM one was `wglGetProcAddress("3DFX_set_global_palette")` answering NULL,
  which stops Hexen II at video init.
- **mglx step C (WP8) is built, host and Wine only** (2026-12-23): our own CMDFIFO packet emitters, with x87 bodies
  for the packed 7- and 9-word layouts, and the fork's transport (`voodoo2-g3-xport` `26b5243`: `fxV2XGetTransport`,
  refused unless the init code left hole counting on, i.e. not under `SSTV2_CMDFIFO_NOHOLES` or `_DIRECT`). Its
  P5-table estimate is 1.9-2.4M clocks a frame against the 0.90M planned, so the loops get timed on `.243` first.
  **Done 2026-12-23 (workflow `v2-mglx-m1-243`, on `master`):**
  - The transport is merged onto the pixel-exact unpacked-colour Glide (`voodoo2-g3-xport2` `bd0cd78`; same packets, host only).
  - mglx has its unpacked layouts.
  - **pkttime ran on `.243`'s P54C and passed.** The emitter as built costs 2.83M clocks a frame, 51.4 % of
    Quake II's 30.2 fps frame, and 11-17 % above the plan's own model. x87 bodies for every unpacked layout
    would save 10.6 %, so **F7 (the unpacked 10-word x87 body) is the next mglx code.** [I] Even with it, the
    emitter leaves under 0.3M of the plan's 2.53M bar for the rest of mglx, so beating MiniGL 1.48 on the P166
    is not assured.
  - **Not run:** mglx's milestone-1 gate (step B) and the transport's inert check. The first safe-reboot left
    `.243` dark (see "Waiting on you"); rerun from `plans/xport2_inert.json` once the box is back.
    **Not run on 12-24 either:** the no-reboot night job (`voodoo2/results/v2night1223/`) was ready on the host,
    but `.243` left the network at 00:33:48 with four other boxes (most likely switched off) before it sent the
    box a command. Its host side stands: `v2run.py` closes no window but Quake II's and never kills the chat
    client, `tools/box243.py` proves a power-on boot Glide-free, and `tools/bootproof.py` lets that boot count as
    the clean boot for the first Glide batch.
  - **Step C does not run on silicon yet:** the plan wants a clean step C in the 86Box VM first, and that VM
    belongs to another session (below).
- **Voodoo 2: the FIFO write rate is measured** (WP13, `voodoo2/results/20261222-100457_fiforate`).
  A word costs 7.56 clocks back to back (the PCI bus sets the rate), and 1.64 exposed when
  spread between FP work. mglx's step C therefore costs about 0.08M clocks a frame on the bus,
  not the pessimistic 0.3M.

## Closed on 2026-12-21

- `.243` is back on the network. Its first batch since 12-05 ran:
  - `results/batch_20261221-143327_ab1220`: 15 cells, no kill, no wedge;
  - the `nextserver` quit fix is proven on the chip (every run ends `==== ShutdownGame ====`);
  - our Glide 3 (`voodoo2-g3`) ran on silicon for the first time;
  - the first `.243` profiles exist.
- The H1 guard test now tells TLSFAST's gated TEB reads from the H1 bug (`9ee8e7c0`).
- 094h is superseded by **094i** = 094h + TRILIST (fork `retro3dfx-094i` `2b5366c`). Its gate
  passed both its gates (below).
- The Win9x Quake II launcher fix reached `.243`: GAMESYNC on 12-21, `failed_files` 0, both
  launchers equal to the library.
- The "Quake II is 10 % slower than 12-05" question is answered: it is the sound
  configuration (below), not the drivers.
- **094i passed its no-AA gate** (`vcr-kmd/evidence/perf_1221/glide094i/README.md`):
  - Serious Sam TSE +6.3 %, all three pairs;
  - RtCW 16-bit +5.7 %;
  - Quake III 16-bit +1.1 %;
  - DOOM 3 +1.7 %;
  - nothing slower.

  Its AA gate passed too: equal in both arms at 2x, 4x and 8x (AA is fill-bound).
- **ICD 0.1.104 passed its gate** (`vcr-kmd/evidence/perf_1221/icd0104/README.md`):
  `RETROGL_UBCOLOR` on against off on the same DLL, Quake III 1024x768x16 +2.8 %, TSE +1.8 %,
  the rest equal; 32-bit frames identical.
- **`.243`'s missing 64 MB of cache, found and fixed.** The 430HX caches only the first 64 MB
  of the 128 (`CC[ECE]=0`), and Windows 98 hands out the uncached top first.
  `MaxPhysPage=4000` is kept on the box:
  - Quake II +6-8 %;
  - 29.2-29.5 fps with sound off, ahead of every period P166 + Voodoo 2 number;
  - `docs/machines/192.168.1.243-N5R5L9.md`, fleetbook #398.
- **The Voodoo 2 sound path stays DirectSound at 22 kHz 16-bit.** On the cached box the
  primary buffer and waveOut gain only 2 %. waveOut's earlier 8 % lead was the memory lottery.
- **Serious Sam TSE's "DGv 104" is not a target we can reach by the driver.** Its card ran at
  183 MHz under Wicked3D, and TSE's own engine time would cap this CPU near 108 fps even with
  a free driver. The fair rows are RG 50.8 (1.4 GHz) and 3DC ~63 (scaled to 2 GHz). 094i
  reads 52.1.

## Running

| what | where | evidence |
|---|---|---|
| DOOM 3's NV10 back end (`RETROGL_NV10`, opt-in; `impl-nv10-design.md`). **Stage 2 is done** (2026-12-23, on `master`): every draw under combiners is classified and traced (`RETROGL_NV10_TRACE`); P1, A and P3/P5 are drawn by Glide programs of our own and P2 as 0.1.105's DOT3 pass. DOOM 3 1.3's `timedemo demo1` under Wine on the final DLL: 4,330,746 draws under combiners, 81.5 % by those programs, 0 unknown; specular (P4) is still drawn by stage 1's zero rule, so no specular yet. Unset, the ICD equals 0.1.105. The design's "P2 within 4 LSB" was false: P2 is 0.1.105's DOT3 model (under 10 LSB, 2z where it clamps). Fork `retro3dfx-0107-nv10` `7e8a6e2` (pushed), DLL `65630394`. **Stage 3's S4 and S5 are done**, each reviewed: the specular pass (P4) in the flat mode (S4, fork `retro3dfx-0107-nv10` `6406e7a`, DLL `26623b36`; the INVALID S6a step left it as `.124`'s system ICD on 12-23, and it goes back to `aa5b20e2` when the box returns) and in the ratio mode (S5, `retro3dfx-0108-nv10s5` `30e2152`, pushed 2026-12-24, DLL `f4cc1a6b`: DOOM 3 1.3.1 demo1 under Wine passes S5's trace checker, 3.3 % of P4 calls culled). **Built 2026-12-24, host + Wine + Docker only, reviewed:** ICD 0.1.108-int, the one candidate of S5 and 0.1.106 (fork `retro3dfx-0108-int` `15a6742`, DLL `2a627af5`: unset, every Wine arm equals 0.1.106; NV10 arms equal S5), and lever D on it, call deferral behind `RETROGL_DEFER`, off unless set (fork `retro3dfx-0108-defer` `736d51c`, DLL `171734cf`; the review caught `glFlush` not making the held calls). Next on `.124`: S6 on 0.1.108-int (`vcr-kmd/evidence/perf_1225/icd0108s6/run_step.sh`, arms A-E, 18 cells: **RUN 2026-12-25 16:17-18:19, VALID, PASSED on the numbers** - see "Closed on 2026-12-25"); lever D was measured the same day and does not pass. The reduced S6 step of 12-23 is INVALID (`perf_1223/icdnv10s6a/`) | host + Wine | `vcr-kmd/evidence/perf_1222/icdnv10s2/`, `perf_1223/icdnv10s4/`, `perf_1223/icdnv10s5/`, `perf_1224/icd0108/` |

## Waiting on you

These are decisions, or verdicts that need someone looking at the CRT:

0. **`.243` (and `.124`) are off again since 2026-12-24 00:33.** `.243` was back from 19:42 to 00:33 (the 07:07
   safe-reboot had left it dark until a person powered it on). Before you power it on next time, have a
   deployhold on it: `python3 scripts/fleet/deployhold.py hold 192.168.1.243 720 "V2 runs"`. Without one,
   retro-gameindex rewrites `Quake2Win9x\baseq2\autoexec.cfg` after the boot, and `box243.py` then cannot
   prove the boot Glide-free, so the night job stops at its first check. The current hold lasts to 12-24
   12:40. Numbering kept: other notes cite these items by number.
1. ~~**Make ICD 0.1.104 and Glide 094i `.124`'s system drivers.**~~ **DONE 2027-01-02 01:04: deploy0106pgo PASSED (smoke 14/14 at 2004 MHz), 0.1.106-pgo124h + 094k are `.124`'s system drivers.** Decided 2026-12-29: you chose
   ICD 0.1.106-pgo124h (`5599d4d2`, item 15) + Glide 094k (`1a9c053b`) instead.** The 0.1.104 + 094i step
   (`perf_1221/deploy0104/`) never ran and is retired. The new step is `vcr-kmd/evidence/perf_1229/deploy0106pgo/`:
   it first finds every copy of our ICD on the box (the system ICD and any tagged copy in a games folder,
   each one's bytes backed up). Then it puts 094k in system32 and the PGO build at every site, runs one
   cfg 5 smoke round (DOOM 3 left out), and rolls both back by itself if a title reads below its
   0.1.100 + 094g floor or a row names another ICD or Glide. It is built, dry-run and pushed. **`.124`
   was powered off all of 2026-12-29**, so `wait_and_run.sh` was armed to start the step when the box
   answers. That waiter lived on the host until 2026-12-30 13:06. Its evidence lands in the step folder.
   If the box stays off past then, run `bash .../perf_1229/deploy0106pgo/run_deploy.sh` once it is on.
2. **AmigaMerlin removal, step 3**: retiring `3dfxOGL.dll` ends the three bench lanes that load
   AmigaMerlin's own ICD by name: Quake II's stock lane (`gl_driver 3dfxogl`), Quake III's stock lane
   (`r_glDriver 3dfxogl`) and RtCW's `amigamerlin` lane. Those are the rows that compare our ICD with
   AmigaMerlin's on `.124`. Do you want them ended? The bench side is ready: the "harness fix" the
   12-19 cleanup plan asked for first is in (`registered_icd`, 2026-10-02; `by_name_icd`, 2026-12-19),
   so every row records the ICD the title really loaded
   (`test_the_stock_lane_names_the_registered_icd_not_3dfxogl`,
   `test_a_driver_loaded_by_name_is_the_file_on_the_row_not_the_registered_icd`). What is left at
   removal time is the box-side `OpenGLDrivers` read and one bench cell per title (cleanup plan §4).
   **Decided by the user (2027-01-02): yes, retire it.** Not run yet.
3. **AmigaMerlin removal, step 5**: the display driver, the miniport and the `3dfxvs` service
   key. This needs you present. Our Glide, the AA disarm and the AA tools still read that key,
   so it has to move first.
4. **Trilinear on the V5 - DONE 2027-01-02 11:19 (0.1.107 deployed).** Until then players got bilinear. `RETROGL_TRILINEAR=dither` removes the
   mip line for 1.5-8.6 %. Do you want it, and should it be the default? **Decided by the user: yes, the default.**
   0.1.107 makes it so; its gate (2027-01-02, `vcr-kmd/evidence/perf_0102/icd0107trilin/`) was VALID,
   NOT-PASS on a wrong premise: Quake II on `.124` does request trilinear (its archived `config.cfg`), so
   its 7 % loss is the dither's known cost (`perf_0102/q2attrib/`). Deploy step 1 (`perf_0102/deploy0107/`, 05:39-06:11)
   read each title's archived mode (Quake II, III and RtCW all archive trilinear) and ROLLED BACK. Two
   bilinear cells missed floors of 1 % under the lower of two earlier runs, by 0.1 fps each (Quake III x16
   162.7 vs 162.8, RtCW x16 101.7 vs 101.8). `.124` is back on 0.1.106-pgo124h. Step 2 (`perf_0102/deploy0107b/`,
   06:57-09:07) paired A and B in one boot. Every floor was met (Quake II -8.0 % against the 10 % trilinear
   allowance; bilinear titles -0.6 % to +3.2 %), but the run was INVALID: one RtCW baseline run read 94.5
   against 106, putting A1 and A2 5.3 % apart (rule I6). It rolled back to 0.1.106-pgo124h. Step 3
   (`perf_0102/deploy0107c/`, 09:09-11:19) ran it again unchanged: **PASS, DEPLOYED** - 0.1.107-pgo124h
   `db0685a6` at every site since 11:19 (Quake II -8.6 %, the dither's cost; bilinear titles within 0.4 %). **DONE.**
5. **Picture verdicts at the CRT:**
   - the quincunx AA filters (AAF rounds 4-6);
   - **the video filter under 4x AA** (`vcr-kmd/evidence/perf_1221/aafilt/README.md`). Below 1024 px, point
     sampling (`SSTH3_OVERLAYMODE=-1`) or the 4x1 tap (`2`) is 7.5-15.7 % faster than the default 2x2 box
     filter: Quake III 800x600x32 46.8 -> 53.8, Quake II 800x600x16 71.5 -> 82.7. Is the picture as good?
     Turning the AA LOD dither off draws sharper textures for 2.6-3.6 %. Is that worth it?
     **Decided by the user (2027-01-02): judge it from `fbshot --clut` captures, no eyes needed.** Not run yet.
   - the Voodoo 2 output filter threshold `0x180c18`;
   - the Voodoo 2 splash on the screen (it has been captured only from the back buffer).
6. **The 85 Hz refresh A/B.** **Decided by the user (2027-01-02): it may run unattended.** Defined and run
   2027-01-02 (`vcr-kmd/evidence/perf_0102/refresh85/`). At 1024x768 the ICD opens Glide at 100 Hz (the driver's
   best). A is that; B is `FX_GLIDE_REFRESH_RATE=85`. Cells at cfg 5, vsync off, judged on Quake III x32 (PASS at
   +2 %). This answers R2(c) of `research/v5-1219/02-speed-aa.md`; the Quincunx half (cfg 7) is a later step.
   **Run 1 INVALID:** `.124` left the network at 11:50 during A1, after two UT99 cells. No ARP, no agent;
   the watchdog read 44.6 C; cause unproven. **Open:** the box needs a person. Re-run unchanged once it is back.
7. **Policy:** publish compressed-texture "as-played" rows beside the like-for-like ones? With
   FXT1, every Quake III AA cell beats the published X86 rows. Uncompressed, they trail by
   1-14 %. **Decided by the user (2027-01-02): yes, publish both, clearly labelled.** Not done yet.
8. **The 3dfx Control Panel's icon** (it is AmigaMerlin's art), and how FORKS.md labels code
   taken from the vintage tree.
9. **The fate of fxD3D and vcr-disp**, and three Direct3D plan decisions (Max Payne blocked).
10. **The 12-17 plan draft** (`plan-for-review.md`): start it or drop it. Its steps 2-3 have since
    landed through `amigamerlin-removal.md`.
11. ~~**The Voodoo 2 deploy route beyond Quake II.**~~ **Closed 2026-12-28** (the user: "make sure
    the latest drivers you tested on the voodoo 2 are installed on that computer for all applicable
    installed games"). Our Glide 2 `cff8df2d` is game-local in 11 titles on `.243`, each smoked from
    its staged launcher (see "Closed on 2026-12-28"). 7 are excluded, each with its reason.
12. **Quake II at 800x600 on `.243`'s Voodoo 2.** It costs nothing there: 25.0 fps at both
    800x600 and 640x480 (`voodoo2/README.md`, 12-21 evening). The Voodoo launchers draw 640x480.
    Switching them is a launcher-only change, and it waits until you have seen 800x600 on
    `.243`'s monitor.
13. **The 86Box Voodoo 3 bed's Windows XP is at its activation prompt** (found 2026-12-22 by G47's
    bed run). 86Box syncs the guest clock to the host, so its grace has run out; no session starts,
    so the agent never runs and nothing can be tested there. G47's A/B needs the bed. Activating it
    the way the build VM was (2026-11-23, the private `xp-activation` skill) is your call; a fresh XP
    install for the bed is the other route.
14. **mglx's first step C run (our own packets to the Voodoo 2).** The plan (`docs/v2-minigl-plan.md`
    section 6) wants a clean step C in the 86Box Win98 VM before any on silicon, and the first one on
    `.243` attended: a packet the chip misreads can freeze the box until someone power-cycles it.
    The 86Box VM with a Voodoo 2 is W98BUILD, which another session uses. Either let this lane use it
    for one session, or be at `.243` for the first step C run. Everything before step C (the
    Glide-call mode, the transport build's inert check, the CPU-only timing) runs without you.
15. ~~**ICD 0.1.106 PGO+LTO as the shipping build?**~~ **DONE: deployed 2027-01-02 (item 1).** A profile trained on `.124` made the same source
    faster: DOOM 3 +9.28 %, Quake III 16-bit +4.17 %, TSE +4.15 % (`vcr-kmd/evidence/perf_1223/icd0106pgo/`).
    That was IN-SAMPLE. **The out-of-sample step ran on 2026-12-28 (VALID, `perf_1223/icd0106pgo_oos/`)**:
    on six cells the training never ran, B was faster in all six, slower in none, with the same frames
    wherever compared. Under the rule written before the run, three are CONFIRMED: Quake II demo2.dm2
    1024x768x32 +1.59 % (14.00x A's spread, a new demo), Quake II 1024x768x16 +0.94 % (8.13x) and Serious
    Sam TFE +5.02 % (59.12x, a title never trained). Three are faster but not confirmed, because A's spread
    is wide there: Quake III 640x480x32 +4.33 % (3.60x), RtCW 640x480x16 +3.31 % (1.79x) and TSE demo0002
    +6.76 % (2.12x). DOOM 3 was dropped by you before the run. So the gain holds out of sample. **Adopting
    it as `.124`'s ICD is your call.** **Decided 2026-12-29: adopt it, with Glide 094k** - the deploy step is
    item 1's (`perf_1229/deploy0106pgo/`), waiting on `.124` being powered on.
16. **W-buffer depth for 16-bit opens?** Lever W cleared its +2 % bar on the card (A8: RtCW +5.16 %, Quake III +1.89 % with the depth bytes cut; `perf_1224/defer124/a/defsum.txt`). The real lever (`perf_1223/rtlevers/README.md` section 4, question 2) changes the picture: depth steps follow 1/w instead of Z (finer far away at 16 bpp, coarser close up), and glDepthRange, glPolygonOffset and depth reads must be emulated or the weapon pokes through walls and decals flicker. It would be 16-bit only and a large ICD job. **Build it, and will you judge its pictures before it ships?**


## Voodoo 5 6000 (`.124`, clean-room lane) - open

### Speed against the published rows

| title | ours | published | gap | known cause / next |
|---|---|---|---|---|
| Serious Sam TSE 1024x768x32 Speed | 52.0-53.3 (0.1.104 + 094i, `swappend2`) | DGv 104 (183 MHz card); fair rows RG 50.8 (1.4 GHz), 3DC ~63 (scaled to 2 GHz) | ahead of RG, ~17 % behind 3DC | CPU side on 0.1.104 + 094i (`perf_1221/tsestk2`): engine 44.3 %, our ICD 22.5 %, our Glide 22.5 %. `grFinish` before the lens-flare depth reads is 5.2 % of the frame. No driver change is planned (2026-12-22): the first read of a frame has to wait for the chips to draw it; the later reads are worth about 0.5 % of the frame (if TSE makes about ten a frame), inside the ~1 % run-to-run spread (`swappend2`), and cannot be sized without a read counter in the lock path |
| UT99 Glide 1024x768x16 | 63.3 (65.4 on g2on3 with 094g, 65.6 with 094i: `ue1gate`) | DGv 84 (Barton 3000+) | 22-25 % | CPU-bound: the game's modules 71-80 %, our glide3x 14-23 %, g2on3 under 1 % (`ue1prof`, 094g). `ue1gate` passed (094i +0.2 %, inside the spread). `ue1prof3`: TLSFAST removed `TlsGetValue` from the frame, but glide3x + kernel32 moved only 18.0 -> 17.1 % (the lookup's memory access, not the call). Left: a single-context fast path, worth 1-2 % at most |
| RtCW 1024x768x16 | 104.3-105.8 (0.1.104 + 094i). Runs at 98.6-102.7 are the game's first demo frame; the body runs 105.2-106.3 profiled | Wicked3D 118.0, same box | 11 % | `__grDrawTriangleList` is 2.66 ms of a 9.45 ms frame: the CPU stalled on the bus (`rtmodes`). COPYPLAN neutral, exact strips slower, CPU cull equal. The CPU runs 940 B ahead of the bus (`overlap2`), so the shadow-FIFO "software bus master" was built: its P1 mirror costs 6.6-13.9 % in RtCW (`perf_1223/glide094m_shadow`). Re-calibrated on those arms (`perf_1224/shadowsim2`, host only), the model predicts P3 (aliased mirror, sparse ICD sites) at +11.4 % for the central calibration: GO by §7.4, but NOT ROBUST. The 29 of 41 calibrations within 1 point of P1 span +1.3 to +11.8 %, because P1 cannot tell whether mode 3's ~600-cycle per-packet cost is the fence or the copy call. **The shadow-FIFO line is CLOSED (2026-12-25, NO-GO on `.124`)**: P2 (Glide 094n `415b3dda`, `perf_1224/glide094n_p2`) measured RtCW -0.44 % over 5 ABBA pairs (95 % -1.27 to +0.39), Quake III -3.97 %, TSE -4.44 %, Unreal Gold -8.07 %, every frame the same. The trickle's per-copy cost read between the A and B worlds (643 cycles in RtCW): the copy call is expensive, so P3 is not built. The fused vertex path (+1-2 %) |
| Quake III 32-bit, uncompressed | 1024x768x32: 121.8 / 61.7 / 32.9 / 12.9 (none / 2x / 4x / 8x) | X86 130.3 / 66.6 / 37 / 14.2 | 1-14 % | texture bandwidth (the 32-bit fill gap); attended band-height and SDRAM-timing work proposed |
| Quake II 4x at 32-bit | 51.5 | ML14 60.7 | 15 % | fill-bound; real 16-bit (`RETROGL_COLOR16`) reaches 76.9. Default it, or document the 32-bit cell |
| Direct3D (UT2003, UT2004, 3DMark; CS:S 3.4-4.6 fps de_dust2 + 6 bots at 800x600) | 9.4 fps flyby | far higher | - | the HAL draws on one chip of four. d3d-plan M4: G52, G48, G53, G49, G50, G47, G54/G56, then 4-chip SLI. G58's bits 0 + 4 (packed colour, TMU1's W from W0) are the default since 12-23 (0x11: CS:S +5.2 %); G48's FIFO credit (bit 1) stays off. Built, default OFF, waiting on the bed (item 13) or `.124`: G47 phase 1a (`b5314706`, `Diag\D3DCmdFifo`), G49 part A (`a7fc9a64`, bit 2) and part B (`077100ab`, bit 3) |
| DOOM 3 | 12.0 fps 640x480x32 (D3SSE +0.69 %), 9.5 at 1024x768 | none for a V5 6000 | - | COMPACT2 in 0.1.105 (compaction is 8.1 % of the demo); the fused vertex path; P3 guard band (+1.5-3.5 %). P2 was the game's own `Sleep` after the demo (`d3stk`) |
| Serious Sam TFE (ReinventFX demo) | 75-77 | their V5 5500 81.0 | 5-7 % | no named lever |

Matrix cells never measured: **none left** (2026-12-28, `vcr-kmd/evidence/perf_1228/matrix_gaps/README.md`,
0.1.100 + 094g C, vcrdd `f0ab04f8` / vcrmp `acded001`, none / 2x / 4x / 8x):
- Quake III 640x480x16 153.5 / 152.3 / 131.7 / 70.8 (8x +37 % over VE); 1280x1024x16 131.5 / 65.5 /
  37.1 / 17.0 (+25-56 % over VE's P3-800); 1600x1200x16 86.5 / 45.3 / 25.8 / 11.2 (SUD 87.0 none: -0.6 %);
  1600x1200x32 warm 54.2 / 25.0 / 12.0 / 3.4 (SUD 63.0 / VE 29.8 / ML21 14.0: -14 to -16 %), the same as
  dataset A's cold cells;
- Quake II 1600x1200x16 (real 16-bit) 119.5 / 58.2 / 34.9 / 15.4 (ML21 Phenom 128 / 73 / 38 / 17), x32
  88.6 / 38.1 / 19.1 / 5.6;
- TSE (box preset) 800x600x32 48.8 / 44.7 / 23.4 / 12.2 (RG 52.2: -6.5 %), 1280x1024x16 41.7 / 30.8 /
  16.7 / 7.7 (RG 45.2: -7.7 %), 1600x1200x16 33.3 / 21.3 / 11.7 / 5.1 (3DC 42.1: -21 %).
  TSE at 1600x1200 needs `--cvar gap_iRefreshRate=0` (the persisted 100 Hz is not offered there:
  DISP_CHANGE_BADMODE, refused as wrong-mode); `v56k_bench` takes it since 12-28.
- Left open: Quake III 640x480x16 2x kept 99 % of no-AA with no matched screenshot (CPU-bound at
  16-bit), so 2x applying there is not shown by the fps; the TSE rows are the box's preset, not the
  published hosts' (unstated). Not loaded into the specpicks DB (operator's decision).

Other speed items:
- ICD **0.1.104** (`RETROGL_UBCOLOR` on by default, `c8a1f86d`) and Glide **094i** passed their
  gates on 12-21; `.124` still runs 0.1.100 + 094g until you READY `deploy0104` (above).
- STRIPS stays opt-in (the docs disagree on whether it gains). TNL_REUSE gained nothing: drop
  it or keep it opt-in.
- The ICD's stack profiler (`RETROGL_PROF_STACK`) and frame gate (`RETROGL_PROF_FRAME`) ship,
  off, in 0.1.104. Glide frames are invisible to the profiler.
- The asm (3DNow!) Glide has never been system32's and has no supervised DOOM 3 stage.
- TRILIST gate part 2 is open: System Shock 2 through ddglide, and the other `GR_TRIANGLES`
  titles.
- Bench defaults for Quake II: COLOR16 (R4). Swap-pending (R5) is answered: 1, 2 and 4 read
  the same (`swappend2`).
- The 2D desktop is linear with a software cursor (the tiled lab never ran). 2D text
  acceleration is off. 16 bpp flips run at half rate, unexplained.
- Late in a long boot, Quake III reads 7-18 % low, cause not isolated. CS 1.6 drifts with run
  order on 255 MB, so only interleaved arms count.

### Picture and features

- DOOM 3:
  - At the 0.1.99 defaults, lit areas read 0.73-0.93 of the full-OpenGL reference.
    `RETROGL_LIGHTSPLIT` fixes that at -5 to -12 % and ships opt-in.
  - 18 % of DOT3 draws fall back to a flat palette (no bump detail on skinned or curved
    models).
  - Specular, heatHaze and bumpyEnvironment are absent: there is no `GL_VERTEX_PROGRAM_ARB`.
  - **Specular now has a design** (2026-12-22, `docs/research/doom3-v5/impl-nv10-design.md`,
    reviewed: 11 findings, all applied).
    - An opt-in `RETROGL_NV10` would make DOOM 3's own NV10 back end (`r_renderer nv10`) run on our
      ICD, through a subset of `NV_register_combiners`.
    - Every pass is exact to 8 bits except the specular exponent, which is approximate: coherent
      draws keep 91-100 % of the highlight energy.
    - Estimated cost: 12.1 to 9.2-10.7 fps at 640x480.
    - It is built after 0.1.105 and 0.1.106-quality merge, because it touches the same `fxdd.c`
      checks.
  - DOOM 3 gets no vertex buffers by default.
- H9 (h5 Glide): a 32-bit partial-row texture download two texels wide drops a texel at an
  odd s. **Fixed** in Glide 094k (`perf_1222/glide094k/`; its gate passed 2026-12-22 23:25).
- Found by NV10 stage 2: the ICD refused any bordered texture image (`fxddtex.c` `fxIsTexSupported`, `Border > 0`: such a texture got no format). **Fixed** in candidate 0.1.109-border (fork `retro3dfx-0109-border` `b27a0b4`, DLL `95002e67`, 2026-12-24): the border is stripped and the interior kept, as Mesa's later border-less drivers do (`CHANGELOG.md` 0.1.109; `tests/python/test_icd_border_real.py`). Host only, NOT RUN ON SILICON, not deployed. The other, our Glide 3 recorder's generated `grGet` filling only `params[0]`, is **fixed 2026-12-24** in both `tools/glide3rec_gen.py` and `glide3pal_gen.py`: the six multi-int queries (GR_BITS_RGBA, FIFO_FULLNESS, VIDEO_POSITION, VIEWPORT 0 0 640 480, W/ZDEPTH_MIN_MAX) are answered in full as diget.c does (`tests/python/test_glide3rec_grget.py`). The NV10 harnesses' own patch still applies and still wins.
- ICD bugs I4, I5, I7, I8 and I10. Independent triangles are culled twice. Mesa's
  `fxt1_decode_1` reads the wrong row for narrow levels. **Fixed** in candidate
  0.1.106-quality (`vcr-kmd/evidence/perf_1222/icd0106q/`; its gate passed 2026-12-23 01:09). They ship with
  the 0.1.106 merge (0.1.105 + 0.1.106-quality), whose gate did not pass on two quarter-percent speed
  criteria (`vcr-kmd/evidence/perf_1223/icd0106/`); the fixes themselves draw the same pictures.
- The ICD's default 1.3 gamma, for a game that sets no ramp, is unmeasured.
- Under multi-chip AA, or while a D3D game holds the display lock, no colour verdict is
  possible.
- g2on3:
  - grAADraw* under `GR_AA_ORDERED` and `ITRGB_DELTA0` are unmeasured, and the gu
    utilities are not ported;
  - the Deus Ex fullscreen fbshot is still owed;
  - there is no same-boot AA comparison with AmigaMerlin's translator.
- Windowed Glide is unfinished (I6). The 0.1.35 software cursor and `FX_DUMP_FRONT` are lost.

### AA

Working (cfg 6/7/8, four chips, unattended):
- Quake III, Quake II, UT 436 through g2on3, CS 1.6, TSE and RtCW;
- DOOM 3 at 4x.

Unproven:
- the 1600x1200 AA cells, DOOM 3 at 2x, and CS 1.6 at 2x;
- the 2-chip shapes cfg 3/4 and cfg 1, which froze the box on 09-26 and are refused by the
  round tool;
- true 4-way SLI + 2x (`FX_GLIDE_FORCE_OLD_AA` "doesn't work yet");
- the two AA-path fixes from 10-07, never run on silicon;
- the D7/D6 scan-out model rounds, which are not on master;
- SliOffAaCtrl;
- the kernel half of the AA safety net, proven only on the 86Box bed (the Glide half refused a cfg 1 open
  on `.124` on 2026-09-27: `vcr-kmd/evidence/glidelab/aa_supervised/README.md`, step A).

### AmigaMerlin removal (`docs/amigamerlin-removal.md`)

- Step 4 is open: `glide3x_am31.dll` and other vendor files are still in `.124`'s system32.
- `glide2x_am31.dll` is deleted only once g2on3's gate is formally closed.
- Steps 3 and 5 are decisions for you (above).
- Our tools still assume AmigaMerlin's files and keys. The per-title module lists were never
  taken.
- `vcr-disp-h5/dist` keeps prebuilt binaries that are not clean-room.

### Tooling, tests and docs

- Tooling defect T2 (README §16.5): `game_sweep.py`'s clean-room defaults name paths that no longer
  exist, so it stops with "no icd artifact found". Pointing it at `voodoo-cleanroom/out/` would copy
  that folder's September builds into every game. It needs a manifest of the deployed builds; until
  then pass `--icd`/`--glide2`/`--glide3`. (T1 and T4 were closed on 12-24.)
- `aaf_cell_problem()` refuses Glide 2 lanes. `apply_aa_config` writes a key our Glide never
  reads.
- GLQuake (MiniGL) has no fps cell.
- PIXSTATS has run on silicon (corrected 2026-12-24): `b187da7` (`deb3a584`) on 2026-12-15
  (`vcr-kmd/evidence/perf_1215/reinventfx/pixstats_cfg5/`), and its merge onto 094g,
  `retro3dfx-094g-stats` `0a391c6` (`6f7937a6`), in the RtCW rounds of 2026-12-19
  (`vcr-kmd/evidence/perf_1219/rtcw/`). It is in none of the 094i/094k/094l/094m branches.
- The g2on3 and vcrsplash branches are not on the integration branch or in `build-stack.sh`.
- Test debt:
  - §12 has fixes without regression tests;
  - two ICD 0.1.94 checks were never run;
  - SiN demo timing was never re-measured (I12);
  - our ICD on the V5 5500 (`.143`) has not been re-tested since September (I11).
- Docs drift. Fixed on 2026-12-24, each change backed by the evidence it cites:
  - plan §2-§5 (`docs/v56k-benchmark-plan.md`): each opens with a dated note on the clean-room stack `.124` runs
    now and on AA since 2026-09-30. The AmigaMerlin-era text below the notes is kept as history.
  - "not yet run" labels on builds that ran: README §1, §15.2, §15.3 and the switch table; `vcr-kmd/README.md`
    (`D3DBigTex`, `D3DSafe`, the tiled lab and its port, the G03 baseline, d3dprobe's tests); `d3d-plan.md`
    M1.2; the CHANGELOG's 0.1.88, 0.1.91, 0.1.99, 0.1.104 and 0.1.105; `tools/vcrsamp/README.md`; the PIXSTATS
    line above; README §17's 0.1.106 merge. The labels that are true stay, e.g. G5 (`efde34c`) and the NV10
    stages, HSR's review fix `4429ef6`, `D3DCmdFifo`, `SliOffAaCtrl`.
  - FORKS: the main table's heads and a "Branch heads (read 2026-12-24)" table from the clones' refs (last
    fetch 2026-12-23 23:02; `voodoo2-g3-lfbread` was pushed after it, on 2026-12-24 at 02:19). Each head
    is placed on a box only where a repo file records it.
  - HSR: README §1, §15.3 and FORKS agree. `be8c774` ran on 2026-12-15 and was a net loss; `4429ef6` never ran.
  - `docs/fxt1-encoder.md`: on `.124` since 2026-12-17, in every ICD since 0.1.98, with its on-box load times.
  - the specpicks record: a dated "Correction 2026-12-24" in `docs/specpicks-voodoo5-6000.md` and
    `docs/evidence/voodoo5-6000-fsaa/README.md`. AA works since 2026-09-30.
  - the 3dfx Control Panel's AA warnings, in the source only: the confirmation, the 6/7/8 mode evidence and the
    chip-mode help. They name the freezes before the fix and keep the warnings for the risks that remain.
    Its tests pin the new text (`scripts/3dfx/3dfxctl/DEPLOY.md`, "Source only").
  - the Serious Sam TSE row under "Speed against the published rows".
- Docs drift still open (2026-12-24):
  - correcting the published specpicks articles is outward-facing, so it is the operator's decision;
  - the panel's new AA text reaches a box only with the next panel build. The committed `3dfxctl.exe` is
    2.4.6, and that build takes a new number;
  - `docs/v2-minigl-plan.md`'s D1 texround row says "not yet run on silicon" beside host figures from the V5
    lane's 0.1.105. 0.1.105 ran on the V5 6000 in its gate, but the row may mean the Voodoo 2, so it is left as
    it is;
  - `vcr-kmd/evidence/perf_1221/ue1prof/README.md` says the sampler costs 3-5 %, while its own table gives 7.7 %
    in Deus Ex. The evidence record is left as it is; `tools/vcrsamp/README.md` gives the figure per title;
  - `scripts/3dfx/3dfxctl/DEPLOY.md` has no build entries for 2.4.5 and 2.4.6;
  - FORKS leaves out the gl clone's local-only `retro3dfx-0108-nv10s5` (head `30e2152` when read on 2026-12-24,
    committed 03:28; no origin ref), which no repo file records.
- Not a driver item, but it touches every round: the GAMESYNC/favourites fight still rewrites
  7 files and 10 values on every `.124` pass (`scripts/gameindex/README.md`).

## Voodoo 2 (`.243`, Win98 SE, P166) - open

### Speed

- The goal is to beat 3dfx's 3.02.02 kit in the 1998-99 review benchmarks, at equal or better
  quality. Quake II demo1 with sound off, 29.3-29.5 fps, already beats every period P166 +
  Voodoo 2 number we have (26.7 and 25.8, `voodoo2/README.md`).
- **The period targets are researched** (2026-12-23, `docs/research/v2-period-benchmarks.md`:
  578 published rows for 14 titles, each read back against its source). The fair targets are
  the ones run on a Pentium 166 without MMX, all from Phil's Computer Lab, 640x480:

  | title | fair target | `.243` today | next run |
  |---|---|---|---|
  | Quake II `demo1` | 26.7 (second check 25.8) | beaten with sound off at every mode (2026-12-25, `voodoo2/results/batch_20261225-130759_q2ns1225`, ABBA): 512x384 ours 30.1 / kit 30.0, 800x600 ours 30.2 / kit 30.4, 640x480 8-bit textures on 30.35 / off 30.15 - the P166 is the limit, so 800x600 and the palette cost nothing | - |
  | GLQuake `demo1`, `-nosound` | 60.5 | **beaten 2026-12-25** (`voodoo2/results/glq_nosound_1224/20261225-120205`, vsync off): ours 63.7 (+5.2 %), 3dfx's kit 64.1 (+6.0 %); vsync on 54.3 - every earlier run had it on | - |
  | Unreal Gold, `timedemo 1` cycle 2 | 17.06 | **beaten 2026-12-25** (`voodoo2/results/batch_20261225-122205_ue1p1224`, ABBA): sound off ours 17.40 (+2.0 %), 3dfx's kit 17.17 (+0.6 %); sound on ours 13.43, kit 13.14 | - |
  | Incoming game index, `-nosound` | 23.02 | never run; Direct3D, so it rates the box | needs DAEMON Tools on `.243` |

  SiN, Half-Life, Turok 2, Shogo and UT 436 have no fair row (every one is on a faster CPU or
  another demo), and 23 more Glide titles on `.243` have no published Voodoo 2 number: for
  those the yardstick stays 3dfx's kit on the same box (the ab1220 method). Everything waits
  for `.243` to come back (it was back 12-23 19:42 to 12-24 00:33, then off again; "Waiting on you" 0).
- **The FIFO write rate is measured** (12-22, WP13): 7.56 clocks a word back to back, 1.64
  exposed when spread between FP work. That is the cost model for mglx's step C
  (`docs/v2-minigl-plan.md` §3.3).
- **ab1220 (12-21):** ours against 3dfx's kit, interleaved.

  | Glide | under | stock fps | ours fps | ours vs stock |
  |---|---|---|---|---|
  | Glide 2 (`12edd324`) | MiniGL | 21.6 / 21.3 | 21.7 / 22.0 | +1.6 % |
  | Glide 3 (`39d495a5`) | 3dfxvgl | 14.9 / 14.9 | 14.8 / 14.8 | -0.7 % |
  | Glide 2, demo2 | MiniGL | 20.7 | 20.7 | equal |

- **Where the frame goes on the chip** (MiniGL, demo1, our Glide 2, gated profile):

  | part | share |
  |---|---|
  | 3dfx's MiniGL | 33.8 % |
  | Quake II's `ref_gl` | 32.2 % |
  | our Glide 2 | 17.1 % (triangle setup 10.7 %, texture download 2.1 %) |
  | `quake2.exe` | 10.3 % |
  | `winmm` + `kernel32` | 6.5 % |

  - The biggest lever we could own is MiniGL itself, which is closed 3dfx code. Under
    3dfxvgl, a third of the frame runs from code 3dfxvgl generates at run time (allocation
    bases `00b80000` and `02730000`); the vintage SGL source calls this `__GL_CODEGEN`.
  - MiniGL beats 3dfxvgl by 44 % in Quake II, so the ICD is not the path to tune for it.
- **Sound costs 14 % of the frame, and it is the game's own mixer** (cached box, `snd1221e`,
  our Glide 2, MiniGL, demo1): off 29.3, DirectSound 25.05 (staged), DirectSound primary
  buffer 25.6, waveOut 25.55. The "3 % unexplained" and waveOut's 8 % lead on the uncached box
  were the memory lottery that `MaxPhysPage=4000` ended. The launchers keep DirectSound at
  22 kHz 16-bit.
- **The MiniGL builds** (`mgl1221`, sound off): Kingpin's 1.48 runs Quake II 4.3 % faster than
  Quake II's own (30.4 against 29.1). 3dfx's Glide led ours under all four builds, by 0.3 %
  (Quake II's) to 2.7 % (SiN's). Our triangle setup and download are 3dfx's own assembly, so
  the gap is not in one place: `prof1221` puts our Glide at 19.5-21.1 % of the frame, half of it
  3dfx's own triangle-setup assembly, and no C path above 1 % (`grTexSource` 0.8 %). The
  `winmm` 3.0-3.6 % in every profile is sampling bias, not the timer: counted, `timeGetTime` is
  0.30 % (`FX_V2_TGT`, fork `aaedcaf`), and a TSC clock in its place changes nothing.
- **The magenta stripes were ours, and are fixed** (fork `voodoo2-g3` `9b594e6`). MiniGL 1.45,
  1.48 and SiN's open 3 colour buffers; reading the third one changed the buffer allocation
  under a chip still drawing. 0 of 32 frames striped after the fix (8 of 32 before), and the
  frames match 3dfx's Glide within dither. So 1.48 may be staged on the picture.
- **1.48 is staged** (2026-12-21 night): both Quake II trees in the library carry it as
  `3dfxgl.dll` (`stage-win9x.py` `Q2_MINIGL`), `.243` has it through GAMESYNC, and as the
  launcher runs it (DirectSound 22 kHz) it is +1.2 % (25.6 against 25.3, every run ahead;
  `ship148_1221`). With sound off it was +4.3 %; why the saving shrinks with sound is open.
- **GLQuake's MiniGL is 1.48 too** (2026-12-21 night): `Quake1\VOODOO\OPENGL32.DLL`, +2.7 % in demo1 and
  +1.7 % in demo2 on `.243`, frames the same once the game clock is fixed (`voodoo2/README.md`).
- **Hexen II's MiniGL is 1.48 too** (2026-12-21 night): `HexenII\VOODOO\OPENGL32.DLL`, demo1 28.9 against
  24.7 fps (+17 %) and demo2 23.1 against 20.1 (+15 %) on `.243`, frames the same (`results/glh148_1221`).
  `stage-win9x.py` owns its Voodoo launcher now.
- **Dynamic lights cost about 10 %** (`q2q1221`: `gl_dynamic 0` 27.2 / 27.8 against 25.0).
  This is a ceiling covering the game, the MiniGL and our download (2.1 % of the frame).
- **Vertex continuation is closed.** It lost on the uncached box (tc1220: -4.5 % / -3.7 %) and on
  the cached one (tc1221: -5.0 % / -5.6 %; plain asm +0.2 % against 3dfx's). It stays off.
- Free-quality candidates, not yet adopted by the launchers:
  - 800x600 cost nothing on 12-05 and again on 12-21 (25.0 against 24.75; decision 12 above);
  - `FX_GLIDE_LOD_DITHER`: free in speed (25.15 against 24.75), picture not yet judged.
- **Half-Life (your 12-15 request) is measured: the staged launcher stays** (`voodoo2/results/hl1222/`).
  It is MiniGL 1.45 over 3dfx's Glide at 640x480: 25.44 fps renderer-only and 19.86 as played
  (timedemo of our own `c0a0` demo, 1,102 frames).
  - The three GL paths cannot be told apart by speed: every difference is 1.5 % or less, against a
    5 % spread inside one arm. The staged one has the best picture.
  - MiniGL 1.48 and our Glide as it ships both band the ceiling-light glows. Ours dithers 2x2 with
    no blend dither subtraction by default, where 3dfx's Glide draws 4x4; `SSTH3_ALPHADITHERMODE=3`
    brings it close.
  - **That default is fixed and deployed for Quake II** (2026-12-22 20:07, `voodoo2/results/dither1222`).
    Measured black-box on `.243`, 3dfx's Glide does what the game asks: 4x4 with blend dither
    subtraction, 2x2 without. Fork `eb967c4` (now `voodoo2-g3`) does the same: its frames of the six
    test scenes equal 3dfx's in every pixel, in Glide 2 and Glide 3.
    - In Quake II it is no slower (25.525 against 25.625 fps with sound), and the pixels more than
      8 off 3dfx's frame fell from median 15,313 to 127 (max 605). Quake II's `glide2x.dll` became
      `f469ceea` (replaced on 12-23, below); a smoke run after the swap played demo1 at 25.5 fps on
      our Glide.
    - What the dither fix left (one 565 step on vertex-coloured models and particles) was our Glide 2
      packing each vertex colour into one word, so R, G and A lost their fraction and B was rounded,
      where 3dfx's Glide hands the chip the float (`voodoo2/results/iter1222`). The x87 control word
      is not it: no call v2iter made left the control word changed, in any Glide, and 3dfx's frames
      do not change under any of six. `grHints(GR_HINT_FPUPRECISION)` was not tested.
    - **Fixed and deployed for Quake II** (2026-12-23 01:07): glide2x `cff8df2d`, fork
      `voodoo2-g3-iter` `e2706dd` (pushed), replacing `f469ceea`. It sends the colour unpacked
      through setup procs of its own (`iter1222/apply/APPLY.md`).
      - Quake II's fixed-clock frames equal 3dfx's in all 28. Every black-box scene equals 3dfx's:
        v2iter 3, 21 frames with points and lines; v2dither, 6.
      - It is faster than the build it replaced: 26.025 against 25.700 fps with sound, 30.200 against
        29.900 renderer only. 3dfx's own Glide: 26.350 / 30.400.
      - Unpacking without its own procs (`3184842`, `593e9493`) was 3-5 % slower (`iter1222/MEASURE.md`).
      - Rollback: `voodoo2/tools/deploy_glide243.py ~/.retro-fleet/v2-evidence/2026-12-23/deploy_20261223-010734/glide2x_replaced_f469ceea.dll.original --expect-now cff8df2d`.
    - **Left open by that iteration:**
      - **Half-Life's shots f419-421 still depart from 3dfx in game runs**: 258-271 px > 8 over the
        frame, 187-212 of them at the right edge (3dfx against itself: 43-53 over the frame).
        Replaying a 3dfx-recorded call stream, `cff8df2d` draws 3dfx's picture exactly. The game's
        calls vary from run to run: two 3dfx recordings of the same demo got different lightmaps.
        Why its runs beside our DLL differ more is not known. Finding out needs a
        recorder that loads in front of our Glide (g2rec imports 31 `pci*`/`pio*` names our DLL does
        not export). Half-Life keeps 3dfx's Glide (decision 11).
      - ~~Our `grLfbReadRegion` drops the last column~~ **Fixed on the host 2026-12-24**: fork
        `voodoo2-g3-lfbread` `efde34c`, one term removed in both cvg trees. All 1,049,600 host
        reads are right, where the deployed source gets 48,640 wrong. The candidate is `cff8df2d`
        plus one byte (`dc305adb`). Not yet replayed on `.243` (`voodoo2/results/lfbread1224/`).
      - The unpacked colour also changed the AA and polygon paths: untested, and neither game calls
        them.
      - The fork's `Makefile.DJ`, `Makefile.win32` and `Makefile.linux` still build Glide 2 cvg
        packed.
    - **Still to adopt:**
      - **`voodoo2-g3-lfbread` (`efde34c`, G5)**: when `.243` is back, replay the iter1222 C3
        script through `dc305adb`. Column 639 must equal 3dfx's after all 71 band reads. Then run
        the Quake II smoke, and only then deploy it, under the hold. The branch descends from
        `e2706dd` and touches only `glfb.c`, which xport2 does not, so it merges into
        `voodoo2-g3-xport2` with no conflict.
      - `V2_PIN` moved to `e2706dd` (`voodoo2-g3-iter`) on 2026-12-23, and `voodoo2/out/` was
        rebuilt from it at 02:40 (`out/BUILD.txt`): its `glide2x_v2.dll` is `cff8df2d`, the deployed
        DLL byte for byte.
      - ~~Merge `e2706dd` into `voodoo2-g3-xport` and `voodoo2-g3-fiforate`~~ **Done** (2026-12-23):
        xport as branch `voodoo2-g3-xport2` (`2c02e4c`, then `bd0cd78`, pushed; workflow
        `v2-mglx-m1-243`); fiforate as merge `89b4e25` on `voodoo2-g3-fiforate` (pushed; no conflict;
        a build from it, into scratch, passes `test_voodoo2_fiforate.py` 12 of 12 with its built-DLL
        checks; that test stays pinned at `deaaaa4`). Without the merges either branch would bring the
        packed colour and the 2x2 dither default back.
      - ~~Fast-forward `voodoo2-g3` to `e2706dd`~~ **Done** (2026-12-23): `voodoo2-g3` now names the deployed
        Glide 2's source (a fast-forward of 2 commits from `eb967c4`, no force).
  - `-d3d` draws on the Cirrus 2D card, not the Voodoo 2. Software runs at 10.0 fps.
  - 800x600 costs nothing here either (25.51 / 19.56). If you approve it after seeing it on the
    monitor, it ships as an extra shortcut like Quake's `Q1V800.BAT`, never as a change to the
    shared 640x480 launcher (TFC and DMC use it too).
  - Open defect: "invalid page fault in KERNEL32.DLL at bff9dfff" at quit, in 4 of 14 runs of the
    staged path. It is kernel32 re-raising an access violation; the real fault site is unknown.

### Picture

- The output filter threshold `0x180c18` has never been judged by eye.
- ~~There is no like-for-like frame comparison against 3dfx's Glide.~~ There is one
  (`voodoo2/tools/g2shot`, a proxy that photographs 3dfx's 3.02.02 at the swap): under Quake
  II's MiniGL our frames match 3dfx's with a median of 0 pixels more than 8 apart. (That is the
  comparison it names; with the staged MiniGL 1.48 on 12-22, `79b8644c` was at median 15,313 px
  and `f469ceea` at 127: `voodoo2/results/dither1222/MEASURE.md`. The build deployed since 12-23,
  `cff8df2d`, is at 0 in all 28 frames: `voodoo2/results/iter1222/apply/APPLY.md`.)
- LOD bias and trilinear are unverified on our cvg Glide.
- The splash has been captured only from the back buffer.

### Deploy, library and dependencies

- **Our Glides are game-local only in Quake II.** The Voodoo 2 stack still runs 3dfx's
  MiniGL, its ICD and its system32 kit.
- **The voodoo2-lane worktree holds three unpushed commits** (CDFIND9; Kingpin, Rollcage and
  Forsaken as a WIP) and uncommitted spec, test and README edits.
- Titles:
  - Tier 1 titles not staged: MechWarrior 2, Interstate '76, Wipeout 2097, Ignition, Screamer
    Rally, Requiem, Drakan, MDK, Carmageddon 1 3dfx, Descent 3, AvP;
  - Deeper Dungeons needs a disc launcher;
  - the Win9x Direct3D titles and disc launchers are proven only in W98BUILD, not on `.243`;
  - DAEMON Tools is not on `.243`, so its disc launchers stay suppressed.
- Agent on Win9x: PROCKILL of a SafeDisc loader hangs it, and DIRLIST reports an unreachable
  folder as empty.
- The h3/cvg `glide2x` lacks the lost `79ee51e` XP bring-up guards.

## Vintage H5 lane (`retro-3dfx`)

No activity since 2026-09-04, and no box runs its driver. Its open list, in its own order:
1. the 4-way scan-out skew (`vidProcCfg` bits 28/29);
2. single-chip 21 % slower than AmigaMerlin (92.5 against 116.5 at 640x480x16);
3. the 16/32-bit ratio experiment;
4. the FIFO-wedge root cause;
5. a DX=8 build.

The V5 6000 "other drivers" rows have never been run.
