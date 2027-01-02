# Voodoo 5 6000 (Strange God AGP) — benchmark plan, instructions and status

**Purpose:** the single place to pick this campaign back up from. What has been
measured, what is queued, exactly how each thing is run, and where results go.
Keep the status table current as cells land. Linked from `CLAUDE.md`.

Companion documents:
- `docs/specpicks-voodoo5-6000.md` — the editorial dossier: findings, retractions,
  hardware facts, "Where testing stands", learnings.
- `docs/evidence/voodoo5-6000-fsaa/` — evidence frames, charts, `edge_stats.py`.
- `retro-3dfx/FINDINGS.md` — the running findings log (newest first).
- Published series: `https://specpicks.com/reviews/voodoo5-6000-strange-god-part-{1..6}-*-2026`.
- Site data: `specpicks/scripts/lab/` (loader, publisher, deploy).

## 0. Ground rules (each one cost real time — do not relearn them)

1. **One driver setting per clean boot.** `SSTH3_SLI_AA_CONFIGURATION` is written,
   the box is rebooted (`scripts/fleet/safe-reboot.py`, never bare `REBOOT`),
   read back, then a Glide probe (`glideprobe --noopen`) confirms the board.
   Resolutions and titles cycle freely inside that boot.
2. **A setting is applied only when the rendering changes.** Readback is not
   evidence. AA settings (cfg 1/3/4/6/7/8) do NOT engage with AmigaMerlin
   3.1-R11 through the registry/env route — do not spend boots on them until
   the 3dfx Tools route (§4) makes a frame's md5 change. *(2026-12-24: on our
   kernel driver `vcr-kmd`, AA engages since 2026-09-30 - see the note at the top
   of §4.)*
3. **Never compare hosts.** Host 1 (`.191`, EP-8RDA+, dead BIOS) and host 2
   (`.124`) get separate tables. Only within-host comparisons are valid.
4. **Results go in the repo tree** (`scripts/benchmarks/results/...`), never the
   session scratchpad; the sweep refuses a `/tmp` outdir. Detach long jobs with
   `setsid nohup … &`. Evidence images go under `docs/evidence/`.
5. **Record what ran, on the row** (game md5, driver files by md5, OS, agent,
   renderer string). `v56k_bench.py` does this; `v56k_versions.py` backfills
   older CSVs and marks them retroactive.
   **The 3dfx Control Panel's environment rows never reach a run** (since
   2026-12-15): the agent inherits `HKCU\Environment` at logon, so every launch
   batch STATES them (`BENCH_ENV` in `v56k_bench.py`, held to the panel's table
   by a test: `FX_GLIDE_SWAPINTERVAL=0`, the rest unset = the stack default).
   With the panel's Texture compression "Off" inherited, a compressed A/B arm
   (`--cvar r_ext_compressed_textures=1`) would store uncompressed textures and
   pass every check - the game logs what it asked for, not what the ICD stored. An A/B
   on one of them is `--env NAME=VAL` (tagged on the row); `versions.json`
   `launch_env` records what the batches set. `v56k_shots.py` and
   `v56k_repro_q3.py` launch with the same `bench_env()`.
6. **Quiesce before measuring**: AI engine, wallpaper rotator, Windows Update,
   `3dfxMan.exe`, error reporters — and any modal dialog. **A modal that
   appears after a game starts freezes it**: on 2026-09-16 two consecutive
   Quake III runs loaded the map and never rendered a frame because the XP
   "Found New Hardware Wizard" (for DAEMON Tools' driverless *SI Pseudo Device
   SCSI Processor Device*) re-launched behind the fullscreen window and took
   focus — it looked exactly like a driver wedge. It was walked to its last
   page with "Don't prompt me again" ticked and has not returned; `quiesce()`
   also kills it by window title. If a run stalls right after `cgame loaded`,
   check `WINLIST` for a dialog before blaming the card.
   Two more CPU-bound-cell variables, both measured 2026-09-16: the agent
   watchdog loop (the old unfiltered 30 s loop cost 10–17% at 640×480; the
   filtered 90 s batch loop that replaced it still made **every game stutter
   for 2–5 s every 90 s** - the "UT stutters once in a while" report,
   2026-12-05, `hitchprobe`: 47 gaps over 4 ms, max 22.8 ms in 200 s. **Since
   2026-12-05 the watchdog is a native program, `agentwd.exe` 2.1, that starts
   nothing to look: 0 gaps over 4 ms in 200 s** - evidence
   `voodoo-cleanroom/vcr-kmd/evidence/perf_1205/ut99/`), and **time since boot** — cfg 2 at
   640×480 read 105.9 as the first cell after its boot and 117.5 two minutes
   later in the same boot (agent startup threads, XP post-logon work). The
   sweep now settles 150 s after the board probe (`--settle`) and
   `v56k_full_sweep.sh` orders resolutions high→low so the CPU-bound cell
   runs last. The native watchdog needs no pausing (its looks take well
   under 1 ms); if a cell stutters, run `scripts/benchmarks/hitchprobe.py
   <ip>` first - the burst interval identifies the periodic culprit.
   **A UE1 Glide bench row is vsync-capped if the ini still holds the
   staged `RefreshRate=60Hz`.** The bench starts the exe directly, so the
   launchers' refresh line (FR_HZ, since 2026-10-02) never runs. UTbench
   1024x768x16 on 4 chips, vsync on, 2026-12-05: 60Hz gave 55.36 avg / 60.71 max;
   100Hz gave 62.71 / 89.69; vsync off gave 63.69. The Athlon is the limit past
   100 Hz. Triple buffering (`FX_GLIDE_ALLOC_COLOR=3`) and `CacheSizeMegs=32`
   changed nothing. Since agent 1.101.2, GAMERES writes the launchers' own
   number into the ini at every agent start (`%GLIDEHZ%`). Played from the
   desktop icon, UT was already at 100 Hz. The user's "not as fast as it should
   be" is therefore the CPU limit (about 62 fps in UTbench at 1024x768x16), not
   the refresh. Evidence: `voodoo-cleanroom/vcr-kmd/evidence/perf_1205/ut99/refresh_ab/`
   (`run_ab.sh` re-runs it; `v56k_bench.py --ini SECTION:KEY=VAL` is the knob).
7. **The engine takes the picture.** GDI capture of a Glide surface is noise.
   Quake III: `screenshotJPEG` on a fixed `demo four` frame. UT99: `Shot` via
   `UIKEY F11` (UE1 accepts synthetic keys fullscreen; id Tech 3 does not).
8. **UE1 leaves `System\Running.ini` when killed** → the next launch is a modal
   "Recovery Mode" dialog with a 0-byte log. `Unreal1.prepare()` deletes it.
9. **Agent liveness ≠ board liveness.** Probe the board after any failed cell.
   A hang that leaves the game on screen needs a power cycle — tell the user.
10. **`.124` has no SSE2** (fpu/mmx/cmov/3dnow/sse). SFFT 1.9 cannot run there.
11. **Textures: the box asks for compression, the bench rows pin theirs, and
    each game's config goes back byte for byte** (2026-12-15).
    - **The box.** The user made compressed textures `.124`'s default
      (`v56k_tune.py`: our ICD stores an S3TC request as FXT1; Quake III demo
      four 1024x768x32 went 108.2 -> 114.9). The 3dfx Control Panel's Texture
      compression row turns the ICD's storage back to full quality
      (`RETROGL_TEXCOMPRESS`, ICD 0.1.89+). Each engine has its own switch, read
      out of its binary: `r_ext_compressed_textures` for Quake III (retail and
      ioquake3), SoF II MP and RtCW; `r_ext_compress_textures` for Jedi Academy;
      SoF II SP's `r_tf_*_compressed` formats. The tune now also reaches the
      desktop's "Quake III Arena" and "Team Arena" shortcuts: they run ioquake3,
      whose config is `%APPDATA%\Quake3\<mod>\q3config.cfg` (.124's said "0",
      ioquake3's own default). SoF II SP's full quality is its formats: SoF2.exe
      has no `r_texturebits` or `r_vertexLight`, and its Voodoo5 profile leaves
      16-bit GL_RGB5 / GL_RGBA4, so the tune sets SoF II MP's own 32-bit formats.
    - **The rows.** `v56k_bench.py` pins its Quake III and RtCW rows in
      fleetres.cfg and on the command line: `r_ext_compressed_textures 0`, and
      `r_textureMode` per title - Quake III **bilinear** (id's default and every
      2026-12-15 row, including the compression A/B), RtCW **trilinear** (every
      RtCW row since 2026-12-05). Uncompressed is quake3.exe's default - what a
      review at default settings ran; for RtCW it is NOT the game's default (WolfMP.exe
      registers "1") and there is no published number - the basis is this box's
      own rows since `v56k_tune.py`'s first run (2026-10-02). The September RtCW
      rows in `voodoo-cleanroom/README.md` §13.3 very probably ran compressed
      and bilinear (.124's wolfconfig_mp.cfg held "1" and bilinear in the
      0.1.76-era snapshot, whose log says "compressed textures: enabled") and
      are not like-for-like with these. The filtering pin exists because
      the box's own value moved under the rows: the tune writes trilinear, and
      the engine's new-renderer reset writes bilinear whenever a run reaches
      another ICD (Quake III rows of 2026-12-05 logged trilinear, those of
      2026-12-15 bilinear, same renderer string). Every launch also pins our
      ICD's storage to "what the game asks" (`RETROGL_TEXCOMPRESS` removed from
      the game's environment - `ICD_ENV_PINS`, carried by `BENCH_ENV`, rule 5):
      a game inherits the AGENT's environment from its start, not the panel's
      current value. `--cvar NAME=V` and `--env` replace
      a pin and are tagged on the row; a knob equal to the pin is no knob.
      `v56k_shots.py` captures with the same pins, so a picture shows what the
      rows measured.
    - **The check.** A row whose log's last `compressed textures:` or
      `texturemode:` line disagrees is refused (`wrong-texture-compression`,
      `wrong-texture-mode`); both are recorded on the row (`texture_mode`,
      `texture_compression`). Of the 99 committed Quake III / RtCW bench logs,
      every 2026-12-15 row passes; the 14 trilinear Quake III rows (October's
      `gametune_1001/icd_tune_athlonxp`, 2026-12-05's `perf_1205/lodbias_ab`) and
      the one bilinear RtCW row (`gametune_1001/icd_0183_buildtag`) would now be
      refused - they are not like-for-like with the pinned rows.
    - **The configs.** Every cvar a run sets is ARCHIVE and the engine writes its
      config on its FIRST FRAME (id's `Com_Frame` -> `Com_WriteConfiguration`),
      not at quit - .124's q3config.cfg was found at r_colorbits 16, r_glDriver
      3dfxogl. So the bench (and `v56k_shots`, `v56k_repro_q3`) keeps every
      config its run writes - q3config.cfg, the fleetres.cfg the staged autoexec
      execs, wolfconfig_mp.cfg, wolfconfig.cfg (the capture: wolfconfig.cfg) -
      and puts it back BYTE FOR BYTE after every run, read back: from the
      title's cleanup and again from the campaign loop after every cell. Until
      it is back a keep file (`<config>.v56kkeep`) holds the original on the
      box, so an agent that dies mid-cell no longer leaves the run's settings
      as the box's own: the next run restores from it, and `v56k_tune.py`
      puts a file back from one before it tunes. A keep file that is not whole
      stops the cell. `benchmark_runner.py`'s Quake III (the retro-benchmark
      suite) keeps and puts back q3config.cfg the same way (`restore` in
      benchmarks.json), and its template now names quake3.exe's own cvar.
      **NOT covered:** `lan_check.py --cvar` - its value stays in the game's
      config. Until 2026-12-15 the fleetres.cfg line was misspelled
      `r_ext_compress_textures` and did nothing.
    - **Operator checks still open** (never looked at on `.124`): after
      `v56k_tune.py`, screenshot each newly compressed title's menu/HUD and one
      scene compressed and uncompressed - ioquake3 Quake III and Team Arena (an
      opaque texture is requested as DXT1, stored as FXT1), SoF II SP (DXT5),
      SoF II MP and RtCW SP/MP (their own default "1", set "0" by the tune from
      2026-10-02). SoF II MP's `r_force_compressed_textures` (default "1")
      sets the upload routine's compression argument to 1 for every image
      (sof2mp.exe 0x4b523a, read 2026-12-15), which appears to override the
      engine's per-image "do not compress" - so its UI and fonts may go to
      FXT1 too; `seta r_force_compressed_textures "0"` in sof2mp.cfg is the fix
      if they look wrong (not set by the tune: unseen).

12. **Nothing else may run on the box during a round - and if something did, the
    row says so.** On 2026-12-19 `retro-autodeploy` answered three new library
    titles with a GAMESYNC on `.124` at 20:45:19, right after a round's own
    `safe-reboot.py` had brought the box back, and two DOOM 3 cells ran inside the
    eleven-minute sync with nothing on their rows (their numbers happened to equal
    the arms outside it - luck, not proof). Since then `v56k_aa_round.py` **holds
    autodeploy off its box** (`scripts/fleet/deployhold.py`, a file under
    `~/.retro-fleet/autodeploy-holds/`) from before the reboot to its end, refreshed
    before every cell, released on every exit, and **waits for a GAMESYNC already
    running** before its first cell (`--gamesync-wait`, exit 11 if it never ends).
    A hold expires by itself (12 h at most), so a killed round cannot strand the
    box. Running `v56k_bench.py` by hand? Hold the box yourself:
    `python3 scripts/fleet/deployhold.py hold 192.168.1.124 60 "<why>"`, then
    `release`. Either way `v56k_bench.py` reads GAMESYNC STATUS around every cell
    and puts **"a GAMESYNC ran during the cell"** (or "could not be read") in the
    row's notes - such a row is not a measurement of the driver alone.

## 1. Tools and how to run them

| tool | what | run |
|---|---|---|
| `scripts/benchmarks/v56k_sweep.py` | one-config-per-boot orchestrator; retries a config only when the last pass measured a cell | `python3 scripts/benchmarks/v56k_sweep.py --host 192.168.1.124 --configs 5,0,2 --titles quake3 --resolutions 640x480,800x600,1024x768,1280x960,1600x1200 --depths 16,32 --attempts 3` |
| `scripts/benchmarks/v56k_bench.py` | the campaign runner (titles, resolutions, depths, configs); applies + reads back the AA value, records versions per row | called by the sweep; `--titles quake3,quake2,glquake,ut:glide,ut:opengl,ut:d3d,unrealgold:glide,deusex:glide,serioussam,serioussam2` |
| `scripts/benchmarks/v56k_shots.py` | matched-scene image-quality captures per config (engine screenshots) | `python3 scripts/benchmarks/v56k_shots.py --host 192.168.1.124 --configs 5,7 --games quake3 --res 1024x768 --outdir scripts/benchmarks/results/shots_192.168.1.124` |
| `scripts/benchmarks/v56k_versions.py` | retroactive version capture / backfill of an older CSV | `python3 scripts/benchmarks/v56k_versions.py --host 192.168.1.124 --outdir <results dir> --backfill` |
| `scripts/benchmarks/v56k_article.py` | generates the data tables (driver labels quoted, AA cells flagged "not applied") | `python3 scripts/benchmarks/v56k_article.py <results.csv>` |
| `scripts/benchmarks/v56k_diag.py` | **the AmigaMerlin flight recorder and crash capture** — `dump`/`ring` (per-chip scanout over the driver's own `HWCEXT_GET_SLAVE_REGS` escape), `watson` (decode the crash), `quiet` (suppress the crash dialog that makes a crash look like a wedge), `capture` (bundle) | `python3 scripts/benchmarks/v56k_diag.py --host 192.168.1.124 watson` |
| `scripts/benchmarks/v56k_audit.py` | read-only readiness audit per title (exe, game-local DLLs, demo, config depth) | `python3 scripts/benchmarks/v56k_audit.py --host 192.168.1.124` |
| `scripts/fleet/install-agent-watchdog.py` | the Run-key agent watchdog, a native program since 2026-12-05 (`agent/tools/agentwd.exe` 2.1; `--simulate` runs its decisions on the box disarmed, `--check`, `--remove`, `--build`) | installed on `.124` (2026-12-05, effd5b00; proven across a reboot) |
| `scripts/benchmarks/hitchprobe.py` | stutter measurement: a CPU-bound spinner at NORMAL priority, gaps grouped into bursts | `python3 scripts/benchmarks/hitchprobe.py 192.168.1.124 --secs 200 --label <name> --out <dir>` |
| `voodoo-cleanroom/tools/glideprobe.c` → `C:\RETRO_AGENT\glideprobe.exe` | step-by-step Glide init probe; `--noopen` = board health | used by the sweep |
| `specpicks/scripts/lab/load-voodoo5-6000-lab-results.py` | loads CSVs into `hardware_specs`/`gaming_benchmarks`/`retro_benchmark_runs` | `python3 scripts/lab/load-voodoo5-6000-lab-results.py [--dry-run]` |
| `specpicks/scripts/lab/publish-voodoo5-6000-series.py` | publishes/updates the article series from a parts JSON, with gates | `python3 scripts/lab/publish-voodoo5-6000-series.py content/lab/voodoo5-6000-strange-god/parts.json --dry-run` |
| `specpicks/scripts/lab/deploy-azure.sh` | build + push + container-app update with post-conditions | `bash scripts/lab/deploy-azure.sh <tag-word>` |
| `.claude/skills/driver-bench/run_bench.py` | the fleet's older harness — has the proven **UT99 UTbench.dem** (F9 bind) and **RtCW wolfbench** timedemo routes to port | reference only |

Results live in `scripts/benchmarks/results/<name>/results.csv` (+ `versions.json`).
The durable host-2 set is `v56k_sweep_192.168.1.124/`.

## 2. Status of the matrix (host 2, `.124`, AmigaMerlin 3.1-R11)

> **2026-12-24: `.124` runs the clean-room stack, not AmigaMerlin.** The table below is kept as
> history: most of its rows were measured on AmigaMerlin 3.1-R11 in September (the Unreal Gold /
> Deus Ex row was updated on 2026-12-20). What the box runs now (`voodoo-cleanroom/README.md` §1,
> `voodoo-cleanroom/docs/remaining-work.md`):
> - kernel driver: our `vcr-kmd` since 2026-09-26, today `vcrmp.sys` `acded001` + `vcrdd.dll` `52818d76`;
> - Glide 3: our h5 Glide, **094k C `1a9c053b` in system32 since 2027-01-02 01:04** (`voodoo-cleanroom/vcr-kmd/evidence/perf_1229/deploy0106pgo/`); the 094 C build `d2c099dc` from 2026-12-16 until then;
> - Glide 2: our g2on3 `2902ff25` in system32 since 2026-12-18, in place of AmigaMerlin's translator;
> - OpenGL: our ICD **0.1.107-pgo124h `db0685a6`** (trilinear by default), the system ICD and every game-local copy (Quake II, Quake III/TA, RtCW), since 2027-01-02 11:19 (`voodoo-cleanroom/vcr-kmd/evidence/perf_0102/deploy0107c/`); 0.1.106-pgo124h `5599d4d2` from 01:04 until then; 0.1.100 `aa5b20e2` from 2026-12-20 02:28 until then.
> - **Rows measured before 2027-01-02 were on 0.1.100 + 094g; rows before 11:19 that day on 0.1.106-pgo124h (nearest-mip default: Quake II reads ~8 % faster there);** re-measure before publishing them as the current stack.
>
> ICD 0.1.104 and Glide 094i passed their gates on 2026-12-21 and are not deployed: `deploy0104` waits
> for the user's READY (`remaining-work.md`, "Waiting on you" 1). Today's cells are in the resume points
> below, newest first, and in `remaining-work.md`'s "Speed against the published rows". The AA row's
> "blocked" is history too: in-game AA works since 2026-09-30 (§4).

| title (api) | 16-bit | 32-bit | notes |
|---|---|---|---|
| Quake III (OpenGL ICD) | cfg 0/2/5 x 5 res OK; cfg 1 partial | **cfg 5 done: 51.3 / 75.1 / 101.1 / 110.3 / 115.0** (1600x1200 -> 640x480) | published. ONE 10:01 cfg-0 stall was `glide3x`'s no-context int3 (likely the wizard's focus loss); 16 of ~20 launches that day were clean. The agent deaths are a separate, unexplained event (FINDINGS) |
| Quake III repeatability, box quiet | OK 640x480: cfg 0 117.5/116.3, cfg 2 117.5 (105.9 as first cell after boot), cfg 5 119.4/121.6 | — | resolved: background load + first-cell-after-boot cost 10-17% on the CPU-bound cell |
| Quake II (game-local `3dfxgl.dll` = a copy of the AmigaMerlin ICD) | **cfg 5 done: 147-173 fps, flat across resolution** | **cfg 5 done: 32-bit = 16-bit** (172.6 vs 172.5 @1600x1200) | entirely CPU-bound on this card; the runner labels the row by the DLL's real identity |
| GLQuake (MiniGL) | **out of the automated sweep** | same | Runs fine on AmigaMerlin (GL_RENDERER Mesa Glide v0.63) - **our `-condebug` flag crashes it**: the ICD's 1,434-byte extension string overruns `Con_DebugLog`'s static 1 KB buffer into the console-text pointer. Without `-condebug` there is no log; `MESA_EXTENSION_OVERRIDE` does not exist in this Mesa vintage. Capture route ready (`v56k_glq_shot.py` photographs the console line), untested |
| UT99 436 (GlideDrv, native Glide) | **cfg 5 done: 56.0 / 62.7 / 65.0 / 65.8 / 67.1** (1600x1200 -> 640x480); 66.4 @640x480 cfg 2 | **renders 16-bit regardless** — the ten "32-bit" rows matched their 16-bit twins to within noise; now `unsupported-by-engine` | parser takes the demo's summary, not the toggle blip |
| UT99 436 (OpenGLDrv -> AmigaMerlin ICD) | **BROKEN** | **BROKEN** | GPF at init in UT's stock v436 `OpenGLDrv.dll` (`UOpenGlRenderDevice::SetRes <- ::Init <- TryRenderDevice <- UGameEngine::Init`, read off the screen). Known-fragile renderer; blaming the driver is an inference |
| UT99 436 (D3DDrv -> AmigaMerlin D3D HAL) | **cfg 5: 1024x768 69.1, 800x600 69.5**; dies at 1280x960+ | **cfg 5: 800x600 68.1 — UT99's real 32-bit route**; dies at 1024x768/32 and above (`process-exited`, records kept) | the answer to "UT99 wouldn't go 32-bit": use D3DDrv at 800x600 |
| RtCW (`rtcw:openglv5`) | **116-127 fps @640x480 cfg 2** | sweeping | loads its bundled Wicked3D `gl/openglv5.dll` on the first launch after an `r_glDriver` change regardless of `+set`/config (mechanism not fully established). Removing the file to force the ICD WEDGED the box — the runner reads back which ICD loaded instead |
| Serious Sam TFE / TSE (OpenGL) | not yet measured | not yet measured | the first harness bypassed the staged **disc-mount launcher** and got the CD check it exists to prevent — a harness fault. The bench launcher is now generated from the fleet mount template; untested on the box |
| Unreal Gold / Deus Ex (Glide) | **H8 done 2026-12-20 (cfg 5, 4 chips, 16 bpp; ours = system32's g2on3, AmigaMerlin's translator staged as the game-local `glide2x.dll`): Unreal Gold 1024x768 ours (g2on3) 180.25 vs AmigaMerlin's translator 175.6 (+2.6 %), 640x480 207.25 vs 200.2 (+3.5 %), never overlapping; Deus Ex 1024x768 134.2 vs 134.4 (a tie inside its ±4 % run spread)**. The first run (05:05) had stopped at Unreal Gold's first-run wizard: the favourites agent had damaged a UTF-16 `Unreal.ini` (fixed the same day, `scripts/gameindex/cfgtext.py`) | refused: GlideDrv is Glide 2.x, no 32-bit framebuffer | UE1 `-benchmark` never exits. Both now use the engine's own TimeDemo (`v56k_bench` `UnrealGoldFlyby`, `DeusExIntro`; method in `voodoo-cleanroom/vcr-kmd/evidence/perf_1220/ue1_timedemo/README.md`) |
| AA settings cfg 1/3/4/6/7/8 | **blocked** — AA never engages via registry/env on AmigaMerlin's Glide; OUR Glide turns cfg 1 into a malformed 4-chip request and AmigaMerlin's kernel deep-wedges on it (2026-09-26 03:23); on vcr-kmd cfg 1/3/7 all wedged (2026-09-26 16:50) | — | supervised only. The safety net is built and its refusals proven on 86Box, not on silicon and not on master (resume point 2026-09-27 07:30: deploy dependency + steps 15-20); vendor golden via §4.1 |
| 128 MB vs 256 MB VBIOS switch | untouched under AmigaMerlin | — | physical switch; user action |
| Other drivers: official 3dfx 1.04.00 (Win2K), SFFT, in-house stacks | not run | — | each is a full re-run of the matrix |

### Resume point (2026-12-28 15:05) - the never-measured matrix cells are measured (Quake III, Quake II, TSE at 1280x1024 / 1600x1200, all four AA levels)

- **Five clean boots, unattended** (`v56k_aa_round.py --cells-file`, cfg 5 / 6 / 7 / 8 + a cfg 5 TSE
  follow-up), every round disarmed with cfg 5 and `SliAALive 0`; `.124` left at cfg 5, idle, no hold.
  Stack on every row: ICD 0.1.100 `aa5b20e2`, glide3x 094g C `d2c099dc`, g2on3 `2902ff25`, vcrdd
  `f0ab04f8` / vcrmp `acded001` (the G49 census pair; the 12-24 note above says `52818d76`).
  Evidence and the table against the published rows: `voodoo-cleanroom/vcr-kmd/evidence/perf_1228/matrix_gaps/README.md`.
- Anchors unchanged against dataset A: Quake III 1024x768x32 121.2 / 61.7 / 32.8 / 12.9, TSE
  42.5 / 32.0 / 16.7 / 6.6. Dataset A's COLD 1600x1200 cells read the same warm.
- **TSE at 1600x1200 could not set its mode** with the launcher's persisted 100 Hz
  (`gap_iRefreshRate`; DISP_CHANGE_BADMODE, 640x480 recovery mode, refused as `wrong-mode`): run it with
  `--cvar gap_iRefreshRate=0` (SeriousSam takes `--cvar` since 12-28). With vsync off the rate does
  not move the fps (42.4 vs 42.5).
- Not loaded into the specpicks DB, not published.

### Resume point (2026-12-22 16:15) - the UE1 094i gate passed; 0.1.106-quality, Glide 094k and the FIFOSTAT traces are queued behind the 0.1.105 gate

- **`.124` still runs the 12-20 state** (ICD 0.1.100 `aa5b20e2`, system32 Glide 094g C `d2c099dc`).
  Each step puts it back. **`deploy0104` still has no READY file:** that deploy is the user's decision.
- **`ue1gate` PASSED** (14:23-16:11, rc 0, `perf_1221/ue1gate/README.md` "Result"). Every timed cell
  proved its Glide from g2on3's own log.

  | title | 094g | 094i | change |
  |---|---|---|---|
  | UT 436 | 65.44 | 65.58 | +0.2 % |
  | Unreal Gold | 180.33 | 180.88 | +0.3 %, every B run above every A run |
  | Deus Ex | 139.99 | 142.08 | +1.5 %, noise: arm A spans 131.7-153.5 |

  UE1 costs 094i nothing, so `deploy0104`'s UT floor (63.2) stands. The pictures are correct through
  the CLUT.
- **`ue1prof3` done** (16:11-16:50): TLSFAST removed `TlsGetValue` from every UE1 frame, but glide3x +
  kernel32 moved only 18.0 -> 17.1 % (UT), 25.4 -> 25.7 % (UG), 16.5 -> 16.2 % (DX). The cost is the
  lookup's memory access, not the call.
- **Queue (`queue_main_1222.sh`, `perf_1221/QUEUE.txt`)**:
  1. `icd0105`: the ICD 0.1.105 release gate, running since 16:50, about 2.6 h;
  2. `../perf_1222/glide094k`: Glide 094k (H9, the 32-bit two-texel partial row), about 1 h 45 min;
  3. `../perf_1222/icd0106q`: ICD 0.1.106-quality (I4 LOD bias, I5, I8, I10, the FXT1 fetch row),
     about 2 h 15 min;
  4. `../perf_1222/glide094l_fifostat`: the shadow-FIFO step-0 traces (Glide 094l FIFOSTAT, five
     titles);
  5. `deploy0104`: no READY.
- **On `master` since 14:45:**
  - G47 phase 1a, the D3D HAL command FIFO (default off, host-tested; the 86Box bed is at XP's
    activation prompt);
  - the 0.1.106-quality and 094k candidates with their reviewed gates;
  - the shadow-FIFO design (planning range 0 to +12 % in RtCW) and its FIFOSTAT step.

  Fork branches pushed: `retro3dfx-0106-quality` `455aae9`, `retro3dfx-094k-h9` `83a06f2` and
  `retro3dfx-094l-fifostat` `a23e3d1`.
- **Still on the host (workflows):**
  - DOOM 3 NV10 stage 1 (`w16w8dmb2`): reference tools and the core combiner state, fork
    `retro3dfx-0107-nv10`;
  - mglx M1 (`w34l0pz5q`);
  - Half-Life on `.243` (`wuk0m6e1i`).

### Resume point (2026-12-22 14:45) - 094i runs under a UE1 title for the first time (ue1gate, running); ICD 0.1.105 is built and its gate is queued

- **`.124` still runs the 12-20 state** (ICD 0.1.100 `aa5b20e2`, system32 Glide 094g C `d2c099dc`).
  Each step puts it back. **`deploy0104` still has no READY file:** that deploy is the user's decision.
- **The bench now proves which Glide 3 a UE1 GlideDrv cell ran on** (landed 14:20, `perf_1221/benchfix_ue1`).
  - `+ours` points g2on3 at the staged file with `FX_G2ON3_GLIDE3`, and every GlideDrv cell writes a
    g2on3 log.
  - After the run, the log must name the expected Glide 3 and show a window opened (`grSstWinOpen`,
    ctx not 0). Otherwise the cell fails.
- **`ue1gate` is running** (started 14:23, about 95 min plus pictures). It is 094i against 0.94g under
  UT 436, Unreal Gold and Deus Ex, 1024x768x16 cfg 5.
  - First proof: `ut_b1` shows `g2on3 0.1 over C:\Games\UnrealTournament436\System\glide3x.dll`, md5
    `877684c2`, ctx `630b7574` inside 094i's image, `per_call` 0. So the log costs UT nothing, and
    `deploy0104`'s UT floor stays valid.
  - So far: UT A 65.7 / 65.3, B 65.9 / 65.2 fps.
- **Queue (`queue_main_1222.sh`, `perf_1221/QUEUE.txt`):** `ue1gate` (running), then:
  1. `ue1prof3`: the UE1 profile on 094i; does TLSFAST remove TlsGetValue?
  2. `icd0105`: the **ICD 0.1.105 release gate**, about 2.6 h;
  3. `deploy0104`: no READY.
- **ICD 0.1.105 is built:** 0.1.104 + `RETROGL_TEXROUND` + `RETROGL_D3PALSSE` + `RETROGL_COMPACT2`,
  each on unless 0.
  - Fork `retro3dfx-0105` `b42ed8d` (pushed to GitHub with `retro3dfx-0105-compact2`), DLL `a73eb2b5`.
  - Host tests: 241 passed.
  - The gate's adversarial review found 9 faults. It would have passed with no DOOM 3 frames run, or
    with one disturbed run hiding a regression. All fixed and pinned by `test_icd0105_gate.py` (72).
  - It starts from either baseline: this one, or `deploy0104`'s.
  - When it lands, move `tests/native/fxcaps_pin.h` and `PENDING_ICD_PIN_REF` to 0.1.105
    (`perf_1221/icd0105/README.md`).
- **Still being built on the host (workflows):**
  - 0.1.106-quality + Glide 094k (`wtkrteszr`);
  - G47 (`wayesy1tf`);
  - the shadow-FIFO design + step-0 trace (`whh2qdby8`);
  - mglx M1 (`w34l0pz5q`).
- **`.243`:** Half-Life tuning (`wuk0m6e1i`).
- **Stopping a queue step:** kill its whole process group, never its bash alone. Bash runs the EXIT
  trap, re-raises the signal and leaves the round running (`retro-3dfx/FINDINGS.md`, 14:40).
  `ue1gate`/`ue1prof3` handle a stop themselves (`ue1gate/steplib.sh`).

### Resume point (2026-12-22 12:10) - RtCW's two speeds are the game's first demo frame; the CPU runs 940 B ahead of the bus; 094i has never run under a UE1 title; a shadow-FIFO design is under way

- **`.124` still runs the 12-20 state** (ICD 0.1.100 `aa5b20e2`, system32 Glide 094g C `d2c099dc`).
  Every step put it back. **`deploy0104` still has no READY file:** that deploy is the user's decision.
- **094i has never run under a UE1 title** (`perf_1221/glide094i/README.md`, "Correction").
  - UT99, Unreal Gold and Deus Ex reach Glide 3 through g2on3. g2on3 loads it by full path from
    system32, never from the game's folder.
  - So the bench's `+ours` copy beside those games was never loaded. The 094i gate's UE1 rows and
    COPYPLAN's UT99 row compared 0.94g with 0.94g, and `ue1prof2` profiles 0.94g again.
  - Being written (workflow `wdo410y2a`): `ue1gate` (094i against 0.94g with `FX_G2ON3_GLIDE3` and a
    g2on3 log per cell), `ue1prof3`, and a bench fix that makes `+ours` set and check both.
  - `deploy0104` would be 094i's first UE1 run. Its smoke round has one UT cell with a 3 % floor.
- **`tsestk2`:** in TSE's demo frames, `grFinish` under the LFB lock is 5.2 % of the frame. No driver
  change is planned (`perf_1221/tsestk2`).
- **`rtmodes`:** RtCW's timedemo clock includes the demo's first frame (`perf_1221/rtmodes`).
  - The game's own work in that frame varies by up to about 135 ms. That alone moves a run between
    100.7 and 104.9 fps.
  - The other 419 frames run 105.2-106.3 fps in every run.
  - **RtCW A/Bs now compare the body fps** (`analyse_rtmodes.py`) or many interleaved runs.
  - The DNS lookup after the demo is outside the clock.
- **`overlap` + `overlap2`:** the CPU runs **940 B ahead of the PCI-66 bus**, 4.1 us of bus time, 2-4x
  the estimate (`perf_1221/overlap2`). That holds for every group from 1.8 KB to 168 KB and for 1 chip
  and 4.
  - So a software bus master needs slices of at most about 940 B, each followed by at least 4.1 us
    of other CPU work.
  - RtCW's 2.66 ms stall then takes at least 650 slices a frame, out of room for about 1,500.
- **`ue1prof2`:** caught by its own module check. It ran 0.94g, not 094i (above). As a repeat of
  `ue1prof` it agrees within 0.4 points per module, so the method can resolve half a point.
- **Queue now (`queue_main_1222.sh`):** only `deploy0104`, which waits for READY. `ue1gate` and
  `ue1prof3` join it, ahead of `deploy0104`, once they are reviewed.
- **Being built on the host (workflows):**
  - ICD 0.1.105 (`wkpoq8wow`);
  - 0.1.106-quality + Glide 094k (`wtkrteszr`);
  - G47 (`wayesy1tf`);
  - DOOM 3 NV10 design (`wibay1j55`);
  - **new: the shadow-FIFO "software bus master" design + its step-0 FIFO-session trace build and
    simulator (`whh2qdby8`).** RtCW's 2.66 ms bus stall of a 9.45 ms frame is the prize.
- **`.243` (Voodoo 2):** Half-Life tuning (`wuk0m6e1i`). mglx M1 is being built on the host
  (`w34l0pz5q`).

### Resume point (2026-12-22 10:50) - D3SSE passed; COPYPLAN, exact strips and the swap-pending count are not levers; three profiling steps queued; 0.1.105 and the quality fixes are being built

- **`.124` still runs the 12-20 state** (ICD 0.1.100 `aa5b20e2`, system32 Glide 094g C `d2c099dc`).
  Every step since put it back (`box_state.py`: as found). **`deploy0104` still has no READY file**:
  making 0.1.104 + 094i the system drivers is the user's decision.
- **Done overnight and this morning** (`voodoo-cleanroom/vcr-kmd/evidence/perf_1221/`):
  - `icd0105_d3sse`: **passes**. DOOM 3 640x480x32 12.0134 against 11.9311 (+0.69 %), every cell.
    It goes into 0.1.105.
  - `glide094j_copyplan`: neutral, not adopted. `__grDrawTriangleList` is bound by its stores.
  - `icd0105_xstrips`: slower, not adopted. Fans average 2.06 triangles.
  - `swappend` + `swappend2`: `FX_GLIDE_SWAPPENDINGCOUNT` 1, 2 and 4 read the same in RtCW 16 and
    32-bit, Quake III, Quake II and TSE. The default 2 stays. The first sweep's slow runs at 2
    were **RtCW's two speeds**: 3 of 20 runs read 98.6-100.0 and the rest 102.2-105.9, in one
    boot, whatever the setting.
  - `tsestk`: the stack file was the 12-20 one left on the box. ICD 0.1.100 writes none, and it
    was deleted. The true flat profile on 0.1.100 + 094i: engine 42.8 %, ICD 21.9 %, Glide 20.7 %.
  - `ue1prof` (vcrsamp, 094g): UT, Unreal Gold and Deus Ex spend 71-80 % in the game's
    modules, 14-23 % in our glide3x and under 1 % in g2on3.
- **Queue now (`queue_main_1222.sh`, each step its own clean boot):**
  1. `tsestk2`: TSE's stack profile on 0.1.104 + 094i, which writes `.stk` files. The box's old
     profile files are deleted first, and the `# mod` lines are checked.
  2. `rtmodes`: 14 RtCW 1024x768x16 runs, each profiled, to compare fast and slow runs.
  3. `overlap`: glidelab's new mode measures how far the CPU runs ahead of the bus, at cfg 0
     and cfg 5 and on 094i. It is the input to the FIFO interleave (`docs/research/v5-1221/host-fifo.md`).
  4. `deploy0104`, only with READY.
- **Being built on the host (workflows):**
  - ICD 0.1.105 = TEXROUND + D3SSE + COMPACT2, with its release gate (`wkpoq8wow`);
  - ICD 0.1.106-quality (I4, I5, I7, I8, I10, the FXT1 fetch row, the double cull) and Glide 094k
    (H9), each with an unarmed gate in `perf_1222/` (`wtkrteszr`);
  - the D3D HAL command FIFO, G47 (`wayesy1tf`).
- **Designed, not built:** the fused one-pass vertex path
  (`voodoo-cleanroom/docs/research/v5-1222/fused-vertex-path.md`). Its first step is a measurement.
- **`.243` (Voodoo 2):**
  - WP13's FIFO rate is 7.56 clocks a word back to back and 1.64 exposed when spread between
    FP work (`voodoo2/results/20261222-100457_fiforate`);
  - Half-Life tuning runs there now (workflow `wuk0m6e1i`).

### Resume point (2026-12-21 19:45) - ICD 0.1.104 and Glide 094i passed their gates; the deploy is held for the user

- **`.124` still runs the 12-20 state:** ICD 0.1.100 `aa5b20e2` (system32 and the Quake II / Team
  Arena trees) and system32 Glide 094g C `d2c099dc`. Every gate staged its candidate and put
  this back (`box_state.py`: as found).
- **ICD 0.1.104 `c8a1f86d`** (`retro3dfx-gl` `retro3dfx-0104` `372aa8a`; gate
  `voodoo-cleanroom/vcr-kmd/evidence/perf_1221/icd0104/`). `RETROGL_UBCOLOR` on by default
  against the same DLL with it off: Quake III 1024x768x16 **+2.8 %** (156.6 against 152.2), TSE
  **+1.8 %**, everything else equal. 32 bpp frames identical.
- **h5 Glide 094i C `877684c2`** (`retro3dfx-glide` `retro3dfx-094i` `2b5366c` = 094g + TLSFAST +
  ENV-ONCE + TRILIST; gate `perf_1221/glide094i/`). Without AA, against system32's 094g: TSE
  **+6.3 %**, RtCW 16 bpp +5.7 % (noisy), DOOM 3 +1.7 %, Quake III 16 bpp +1.1 %, the rest equal.
  With AA (`run_gate_aa.sh`, one clean boot per setting): equal at cfg 7 (4x; Quake III 32.9 /
  32.8, UT99 43.1 / 43.0, Quake II 51.5 / 51.5) and cfg 6 (2x; Quake II 89.5 / 89.4).
  cfg 8 (8x; Quake III 12.9 / 12.9, UT99 24.4 / 24.35, Quake II 20.3 / 20.3). Every A cell
  loaded system32's `d2c099dc` and every B cell `877684c2`; the box ended as found.
- **Both binary checks pass for 094i:** `test_h5_glide_fixes.py`'s TEB-read rule (2 CRT reads +
  375 gated TLSFAST reads, 0 others) and no SSE2-only instruction (SSE1 as in 094g: 2,792 against
  2,774 `%xmm` lines).
- **The deploy is `perf_1221/deploy0104/run_deploy.sh`, the LAST line of `QUEUE.txt`** (every
  earlier step expects and restores 0.1.100 + 094g). It stages both, reads them back, then runs a
  smoke round on the deployed lanes (`smoke_check.py`: every cell must finish, and no title may
  fall below the replaced state's lowest A arm less 3 %). Otherwise it rolls both back.
  **It has no READY file: making them `.124`'s system drivers is the user's decision**
  (`voodoo-cleanroom/docs/remaining-work.md`, "Waiting on you" 1). To run it,
  `touch voodoo-cleanroom/vcr-kmd/evidence/perf_1221/deploy0104/READY` while the queue runs.
- **Queue (`queue_main_1221b.sh`, each step its own clean boot):** aafilt, sliband, d3stk, rtstk and
  icd0105tr are done. The three workflow candidates were reviewed and made READY at 21:4x and run
  next: 094j COPYPLAN (from 21:47), then 0.1.105 XSTRIPS, then 0.1.105 D3PALSSE. COPYPLAN's cells
  were set to an ABBA order first. After them: swappend (`FX_GLIDE_SWAPPENDINGCOUNT` 1-4 on four
  chips), ue1prof (UT99, Unreal Gold and Deus Ex through vcrsamp), and deploy0104.
- **icd0105tr (done 21:47, `perf_1221/icd0105tr/README.md`): TEXROUND passes.** 16-bit textures are
  rounded to the nearest code under MSB replication instead of truncated.
  - Quake III's frozen frame comes closer to the ARGB8888-texture reference: 43.23 against
    39.90 dB at 32 bpp, 37.27 against 35.21 dB at 16 bpp.
  - The truncation's dark bias is gone: blue's mean error goes from -2.0 to -0.6.
  - Same speed: 1024x768x16 155.07 / 155.10.
  - It goes into the 0.1.105 release with whichever other 0.1.105 candidates pass.
- **rtstk (done 21:30, `perf_1221/rtstk/README.md`):** inside RtCW 1024x768x16's demo, Glide is 31.4 %
  of the frame and the ICD 21.2 %. `__grDrawTriangleList` alone is 27.6 % (2.7 ms a frame), and that
  is COPYPLAN's target. The flat profile's waits on the chip (`_grBufferNumPending`,
  `_grSstStatus`, 23 %) fall after the demo, not in it.
- **d3stk (done 21:21, `perf_1221/d3stk/README.md`):** DOOM 3's "8 % in the kernel" (research P2) was
  the game's own 60 Hz `Sleep` after the timedemo. Inside the demo's 2,146 frames, all system modules
  are 1.1 %. The demo's time: ICD 51.2 %, Glide 24.2 %, game 23.4 %. Clipping and compaction (14.8 %)
  are the next target; no candidate touches them yet.
- **sliband (done 20:59, `perf_1221/sliband/README.md`):** the SLI band height is not a lever. 16 lines
  equals the default 32 (Quake III 1024x768x32 122.2 / 121.6); 8 lines is 1.1-1.8 % slower in Quake III
  32-bit and +0.7 % in RtCW 16-bit, inside noise. A band height moves no pixel (arm 4: 0 px). Default kept.
- **aafilt (done 20:37, `perf_1221/aafilt/README.md`):** under cfg 7 below 1024 px, point
  sampling the video output (`SSTH3_OVERLAYMODE=-1`) or the 4x1 tap (`2`) beats the default 2x2
  box filter. Quake III 640x480x32 76.6 -> 82.4, 800x600x32 46.8 -> 53.8, Quake II 800x600x16
  71.5 -> 82.7, UT99 54.4 -> 55.5. 1024x768 is the same (Optimal drops the box filter there).
  LOD dither off: -2.6 to -3.6 %. Multi-chip AA cannot be photographed, so any default change
  waits for the user's CRT verdict ("Waiting on you" 5).
- **`.243` (Voodoo 2):** the magenta stripes over MiniGL 1.45, 1.48 and SiN's were our Glide's
  `grLfbReadRegion`. It changed the buffer allocation before the chip had finished drawing. Fixed
  in fork `voodoo2-g3` `9b594e6` (`voodoo-cleanroom/voodoo2/README.md`, 2026-12-21 night).
  Win98's `timeGetTime` costs Quake II 0.30 % of the frame, not the profiles' 3.4 %.

### Resume point (2026-12-20 15:45) - our Glide read the registry on every SLI LFB lock: ENV-ONCE is +4.9 % in TSE; 094h built; both boxes stopped to cool

- **`.124` is SHUT DOWN** (15:40, at the user's request, to let it cool). The ENV-ONCE round left it
  as found first:
  - ICD 0.1.100 `aa5b20e2` in system32 and the Quake II / Team Arena trees;
  - system32 Glide `d2c099dc`;
  - no game-local `glide3x.dll` anywhere, TSE's `Bin\` included;
  - hold released.

  It is activated (LICSTATUS/WMI), so it boots normally when switched on. It boots from its own disk:
  the PXE server has logged no request from its MAC since November, across dozens of reboots.
- **The ICD's stack profiler (`perf_1220/stkprof/`)** is candidate 0.1.100-stkprof1 `c5d20c52`.
  - It records call paths and frame lengths. Proven in the XP build VM, then run on TSE.
  - **4.9 % of TSE's demo frame was the registry:** `hwcGetenv` in our h5 Glide. 3dfx's
    `hwcSLIReadEnable`/`Disable` read `FX_GLIDE_A0_READ_ABORT` (`getenv` plus HKCU and HKLM
    registry opens) on every call, four calls per SLI LFB read lock and unlock, and TSE reads depth
    back for its lens flares.
- **ENV-ONCE (`perf_1220/envonce/`, fork `retro3dfx-094g-envcache` `7283c45`)** reads the variable
  once. One clean boot, alternating with the deployed Glide, TSE 1024x768x32 Speed, cfg 5:
  - `d2c099dc`: 49.4 / 49.6 / 49.5;
  - ENV-ONCE `539da38f`: 52.0 / 51.9 / 51.9;
  - **+4.9 %**, and the arms do not overlap.

  In its profile `hwcGetenv` is 0.00 % (was 4.88 %) and ntdll 1.7 % (was 6.1 %).
- **Harness fix:** every TSE `+ours` row named `<root>\glide3x.dll` (md5 `-`) while the game loaded
  `Bin\glide3x.dll`. The fps were right, the provenance was not. `title_driver_paths` now takes a
  title's `local_glide_dir`.
- **094h (`perf_1220/glide094h/`, fork `retro3dfx-094h` `e184014`)** = the deployed 0.94g + TLSFAST
  + ENV-ONCE: built (C `f2214f62`, asm `b8c2f406`), **not run on the board**. Two things stand
  before it ships:
  - its gate: our Glide's titles at cfg 5, then AA once each;
  - `test_h5_glide_fixes.py`'s H1 guard, which rejects every TLSFAST build (282 TEB reads, all
    gated). It must learn the difference first.

  Making it system32's Glide is the user's call.
- **Correction to the 13:05 entry below:** the `perf_1220/tse_prof` profile was NOT frame-gated.
  The 0.1.100 ICD ignores `RETROGL_PROF_FRAME`; the gate came in 0.1.101. So it counted level
  loading too. The ntdll heap walk it showed is loading: 60 samples in the demo frames, 1,871
  outside. Over the demo, ntdll is 6.1 %, and 4.3 points of that is the registry on our Glide's
  behalf.
- **`.243` (Voodoo 2)** has been off the network since the 02:22 reboot. Its agent last started
  12-19 23:48, and nothing answers ARP. It needs its power button. When it is switched on after a
  long power-off, expect one F1 at POST (the dead CMOS battery: 301 / 163).
- **Next, when the boxes are back:**
  - on `.124`, 094h's gate (after the guard test learns TLSFAST);
  - TRILIST part 2 (System Shock 2 through ddglide, and the other titles that take its path);
  - on `.243`, the V2 rounds `plans/ab1220.json` / `plans/tc1220.json`.

### Resume point (2026-12-20 14:10) - the Quake II bench rows stand; `.124` re-synced; `.243` still off the network

- **The bench's Quake II rows stand, but "the renderer is built once" was false off 1024x768.** The
  staged autoexec set `gl_mode "6"` after the renderer loaded, `fleetres.cfg` then set the row's mode
  back, and Quake II loaded the whole renderer a second time. That second load ran at the row's own
  mode and driver, so every timedemo measured what its row says. The extra init only cost start-up
  time. Of `.124`'s committed bench logs, 121 at mode 6 show one load and 43 at other modes show two.
  Fixed in the library (`7cfc63d6`; the launchers set the renderer on the start line, the autoexecs
  set none of it); `v56k_bench.py`'s docstring says so; evidence in
  `docs/evidence/2026-12-20-q2-renderer-once/`.
- **`.124` was GAMESYNCed twice (13:38, 13:50) to take that fix** - `failed_files` 0 both times, all
  eight Quake II files equal to the library, and `BOX STATE: as found` afterwards (system32
  `glide3x` `d2c099dc`, ICD `aa5b20e2` in system32 and the Quake II / Team Arena trees, no
  game-local `glide3x`). Each sync wrote 7 files and changed 10 values: the favourites files,
  which the sync and the host's favourites agent keep rewriting (not a driver matter; reported
  separately). A sync rearranges the desktop icons, so **check the box state before a round, not
  only after one.**
- **`.243` (Voodoo 2)** was still off the network at 13:45 (no ARP reply), so the V2 rounds
  `plans/ab1220.json` / `plans/tc1220.json` still wait for someone at the box.

### Resume point (2026-12-20 13:05) - chain 6 done: the strips are DOOM 3's whole 3.4 %; TSE's frame profiled; `.124` as found

- **`.124` now:** unchanged and checked by chain 6 itself at 13:00: ICD 0.1.100 `aa5b20e2` (system32
  and the Quake II / Team Arena game-local copies), Glide 094 C `d2c099dc`, no game-local
  `glide3x.dll` - `BOX STATE: as found`, `perf_1220/after_chain6.log`. Released at 13:00:34.
- **DOOM 3 split (`perf_1220/d3split/`, 640x480x32, cfg 5, one clean boot, each arm twice):**
  off 11.9 / 11.9, `RETROGL_UBCOLOR` alone 11.9 / 11.9, `RETROGL_STRIPS=2` alone 11.5 / 11.5
  (warm-up 11.8). **The strips alone are the 3.4 %; UBCOLOR costs DOOM 3 nothing.** So UBCOLOR
  can become a default on its own evidence (Quake II and CS 1.6 equal, TSE +1.5 %, DOOM 3 equal);
  STRIPS stays opt-in - it gains nothing anywhere measured and costs DOOM 3.
- **TSE frame profile (`perf_1220/tse_prof/prof_tse.report.txt`, 1024x768x32, cfg 5, the deployed
  stack, UBCOLOR off):** 92,444 samples, 7.5 % idle. `engine.dll` (the game) 41.0 %, our ICD
  20.6 %, our Glide 18.2 %, `ntdll` 9.1 %, `msvcrt` 5.7 %, `entitiesmp` 3.3 %. Our Glide's
  biggest entry is WAITING for the board: `__grSstStatus` 5.0 % plus `CommandTransportMakeRoom`
  1.2 % and `BufferNumPending` 0.6 % (about 6.8 %); then triangle setup 3.9 % and the ICD's
  `emit_wgt0` 3.2 %. `trans_4_GLubyte_4f_raw` (1.0 %) is the byte-colour round trip UBCOLOR
  removes, which matches its +1.5 %. The profiler cost 1.6 % (47.9 vs 48.7 fps unprofiled, which
  read 48.7 before and after). Next step there: name `ntdll`'s 9.1 % (no symbols in the report;
  heap or lock calls from the engine or from us) before guessing at it.
  **Corrected 15:45: this profile was not frame-gated** - 0.1.100 ignores `RETROGL_PROF_FRAME`. So
  the 9.1 % mixes the level load with the demo. Over the demo alone, ntdll is 6.1 %, 4.3 points of
  it the registry read by our Glide's SLI toggles (`perf_1220/stkprof/`, fixed by ENV-ONCE).

### Resume point (2026-12-20 12:15) - the UBCOLOR gate is done: DOOM 3 is 3.4 % slower with both switches; chain 6 splits them; TRILIST +5 % in CS 1.6; `.243` still dark

- **`.124` now:** ICD 0.1.100 `aa5b20e2`, Glide 094 C `d2c099dc`, g2on3 `2902ff25`, vcr-kmd -
  `box_state.py` read "as found" at 12:06. Chain 6 (`perf_1220/after_chain6.sh`) holds it until
  14:36: DOOM 3 640x480x32 with `RETROGL_UBCOLOR` and `RETROGL_STRIPS=2` each alone (one clean
  boot, off / ub / s2 twice, `perf_1220/d3split/`), then a TSE frame profile on the deployed stack
  (`perf_1220/tse_prof/`), then the box check.
- **UBCOLOR gate (`perf_1220/ubcolor/README.md`, "The gate"):**
  - Quake II and CS 1.6 never reach either path (the ICD log: 0 draws deferred, 0 triangles
    listed). Quake II reads equal and so do its pictures. CS 1.6's numbers climb 37 % with run
    order, so they show an effect that cannot be there: judge it only by interleaved arms.
  - Serious Sam TSE: UBCOLOR about +1.5 % after correcting for run order. The strips add nothing,
    though 85 % of its triangles go as strips.
  - DOOM 3: 11.9 / 11.9 off, 11.5 / 11.5 with both on, -3.4 %. UBCOLOR touches only ~7 draws a
    frame there, so the strips are the likely cost; chain 6 says.
- **TRILIST in CS 1.6 (the same chain):** the candidate h5 Glide `63ef9874` beside `hl.exe`, list
  path 81.2 / 81.8 / 82.1 against the deployed path 76.5 / 80.3 / 77.7, interleaved: +5.3 % on
  medians, +2.2 % on best runs. SS2 through ddglide (part 2) has not run.
- **Voodoo 2 / staged library:** the Win9x Quake II launchers named their renderer only in
  `fleetres.cfg`, which runs after `VID_Init`: after a run of 3dfx's ICD, the Voodoo shortcut drew
  with `3dfxvgl`. Fixed and on master (`437962d0`), proven in the Win98 VM through GAMESYNC
  (`voodoo-cleanroom/voodoo2/README.md`). `.243` is still dark (no ARP reply at 12:00); it gets
  the fix at its next sync.

### Resume point (2026-12-20 11:20) - chains 2-4 done (TSE preset, asm RtCW, TLSFAST); the UBCOLOR gate is running; `.243` still dark

- **`.124` now:** ICD 0.1.100 `aa5b20e2`, Glide 094 C `d2c099dc`, g2on3 `2902ff25`, vcr-kmd, as
  before. Chain 5 (`after_chain5.sh` -> `ubcolor/gate/run_ubgate.sh`) has held it since 10:52
  (deployhold until 15:52). It runs the UBCOLOR gate (Quake II, DOOM 3, CS 1.6, TSE), then TRILIST
  part 2 in CS 1.6.
- **H10 (b) answered, TSE at the Speed preset (`perf_1220/tse_speed/README.md`):** the preset is
  worth +14.5 % without AA and +12.6 % at 4x AA, and it is not the gap. Like for like (DGv's demo
  and preset) we read 49.1 against DGv's 104 and 18.8 against 34. `.124`'s Athlon XP 2400+ is
  close to DGv's Barton 3000+, and 16 bpp is only +11 % over 32 bpp, so the no-AA deficit is on the
  CPU side. A TSE frame profile is the next TSE cell.
- **asm (3DNow!) triangle setup in RtCW (`perf_1220/asm_rtcw/README.md`):** +4.2 % at
  1024x768x16 (101.0 against 96.9), +1.7 % at 640x480, +2.6 % at 32 bpp; Quake III +1.1 %. The
  profile does not show the setup's share shrinking. Not the default; the DOOM 3 stage of the asm
  question is the user's decision.
- **TLSFAST (`perf_1220/tlsfast/README.md`): keep, folded into the next h5 Glide build.** The
  `TlsGetValue` calls left the profile (kernel32 83 -> 5 samples). Quake III is +0.8 % in one boot,
  each arm 0.1 % wide; RtCW is inside its noise. In RtCW the saved time went into the triangle
  setup, as with the asm setup: the likeliest reading is the setup waiting on the FIFO. No deploy.
- **UBCOLOR gate, Quake II (10:58-11:02):** off 172.9 / 173.1 / 173.0, `RETROGL_UBCOLOR` 173.0 /
  173.1 / 173.1, with strips 173.0 / 172.6 / 173.0. All equal, as they must be: the ICD's log counts
  0 draws with `GL_UNSIGNED_BYTE` colours in Quake II. DOOM 3, CS 1.6 and TSE follow.
- **Voodoo 2 (`.243`, clean-room lane):** the vertex continuation is built and opt-in (fork
  `voodoo2-g3` `7ab0eb3`; `voodoo-cleanroom/voodoo2/README.md`). In 86Box every continued
  triangle was the right one, with no speed gain there. `.243` has been dark since the 02:22
  reboot; plans `ab1220` and `tc1220` wait for it.

### Resume point (2026-12-20 08:00) - tris and strips measured; the TRILIST gate is running; four more rounds are queued (TLSFAST added 08:13); `.243` is dark

- **`.124` now:** ICD 0.1.100 `aa5b20e2`, Glide 094 C `d2c099dc`, g2on3 `2902ff25`, vcr-kmd. The
  TRILIST gate (`perf_1220/trilist/gate/run_gate.sh`, part of `after_h8.sh`) has held it since
  07:39 (deployhold until 12:39). Its round log is `trilist/gate/round_gate.log`.
- **glidelab tris (07:18-07:20, `perf_1220/tris/README.md`):** a 9-word vertex goes at ~230 MB/s
  whether sent one triangle a call or as a 256-triangle list (0.486 us a triangle). Strips of 2
  take 0.321 us. From strips of 4 up the rate is the chip's setup, 3.78 M triangles/s, the same
  on one chip and on four. The TRILIST list is 2.8 % faster than the deployed list.
- **ICD strips (0.1.102-strips1, 07:20-07:39, `perf_1220/strips/README.md`): no gain, stays
  opt-in and off.** Quake III 1024x768x16 -0.7 %, RtCW -0.1 % at chains of 4, with 30 % of RtCW's
  triangles sent as strips. Strips of 2 read +0.9 % and +3.3 % in one cell each, and strips of 8
  read -4.3 %. Pictures: 3 pixels of a 32 bpp frame are 2 LSB off (setup rounding), and the 16 bpp
  differences are a flip race in two torn top rows. 0.1.100 is back (read back OK).
- **Queued, in order (each its own clean boot, nothing to start by hand):**
  1. `after_chain2.sh` (pid 761089), after the gate:
     - `ubcolor/run_ubcolor.sh`: ICD 0.1.103-ubcolor1, `RETROGL_UBCOLOR`, `RETROGL_STRIPS=2` and
       both, three runs an arm, framecmp pictures;
     - `tse_speed/run_tse.sh 5`: Serious Sam TSE at its Speed preset against the box's own, the
       way the published rows were run (queue H10 b);
     - the asm Glide 094g quake stage into `perf_1220/asmquake` (H10 c);
     - `tse_speed/run_tse.sh 7`: the same at 4x AA.
  2. `after_chain3.sh`, after chain 2: `asm_rtcw/run_asm_rtcw.sh`, the 3DNow! triangle setup
     against the C build in RtCW (where the C setup is 16.9 % of the frame) and Quake III, with
     ICD profiles of both arms.
  3. `after_chain4.sh` (pid 809918, added 08:13), after chain 3: `tlsfast/run_tlsfast.sh`, the h5
     Glide TLSFAST candidate (fork `retro3dfx-094g-tlsfast` `a4b432b`, C build `926b4a46`):
     `GR_DCL_GC` reads the thread-local GC out of the TEB on NT instead of calling `TlsGetValue`,
     which was 3.4 % of an RtCW 1024x768x16 frame. `FX_GLIDE_TLSFAST=0` against on in RtCW and
     Quake III at 1024x768x16, with `d2c099dc` as the game-local reference and one profile an arm.
     Built and checked off the box (`perf_1220/tlsfast/README.md`): 377 `%fs:` loads where
     `d2c099dc` has 2, identical exports and imports, and a rebuild of `cc72588` the same way
     differs from `d2c099dc` only in timestamps.
- **TRILIST gate, part 1 PASSED (07:39-08:43, `perf_1220/trilist/README.md`):** DOOM 3
  640x480x32 12.1 / 12.1 off against 12.3 / 12.2 on; Quake II 1024x768x32 173.5 / 173.3 / 173.5 off
  against 172.2 / 173.5 / 173.9 on. Pictures, three runs an arm: Quake II `same`; DOOM 3 frames 3
  and 4 a fraction past the runs' own 10-14 % spread, which the contact sheets show is capture drift
  (the outlier is a reference run). Box as found. Part 2 (Counter-Strike 1.6, System Shock 2 through
  ddglide) is still to run before TRILIST can be system32's Glide.
- **ICD UBCOLOR (0.1.103-ubcolor1, 08:44-09:10, `perf_1220/ubcolor/README.md`): a keep, still a
  switch.** `RETROGL_UBCOLOR` hands a `GL_UNSIGNED_BYTE` colour array to the vertex as its own
  bytes instead of float and back. It gained +2.8 % in Quake III and +2.9 % in RtCW at 1024x768x16
  (medians of 2 and 3 runs, each arm's spread 0.1-0.3 fps), +4.7 % in RtCW at 640x480, +2.5 % in
  RtCW at 32 bpp, and +0.3 % in Quake III at 32 bpp, which is fill-bound. 0 pixels changed at 16
  and 32 bpp. With `RETROGL_STRIPS=2` added: +4.0 % and +6.9 %, and strips move 7 pixels of a 32 bpp
  frame by 2 LSB (setup rounding, as `perf_1220/strips` found). Before either becomes the default:
  a gate over Quake II, DOOM 3, CS 1.6, Jedi Knight II/Academy, SoF2 and Serious Sam TSE. 0.1.100
  is back (read back OK).
- **H10 (a) is answered** by `perf_1219/rtcw`: RtCW's "67.2 against Wicked3D 91.9" was not like for
  like. At 32 bpp ours and Wicked3D tie (65-69); at 16 bpp Wicked3D reads 118 against our ~101.

### Resume point (2026-12-20 07:00) - H8 is timing on `.124`; glidelab tris and the ICD strip candidate are queued behind it; `.243` is dark

- **`.124` now:** as at 05:00 - ICD 0.1.100 `aa5b20e2`, Glide 094 C `d2c099dc`, g2on3 `2902ff25`,
  vcr-kmd. H8 (`perf_1220/ue1_timedemo/run_h8.sh`, pid 531011) holds it until 08:20 at the latest.
- **H8 so far** (TimeDemo, 4 chips, 16 bpp, game-local `glide2x.dll`; ours = g2on3 `2902ff25`,
  AmigaMerlin = its translator `a0d0841a`):

  | cell | ours_a | am_a | ours_b | am_b |
  |---|---|---|---|---|
  | Unreal Gold 1024x768 | 180.4 | 175.8 | 180.1 | 175.5 |
  | Unreal Gold 640x480 | 207.2 | 200.2 | 207.3 | 200.2 |
  | Deus Ex 1024x768 | 134.9 | 132.4 | 132.3 | 140.3 |

  **H8 ended 07:17 (update at 07:30):** Unreal Gold +2.6 % / +3.5 % for ours in every round,
  Deus Ex a tie (134.2 vs 134.4 over four runs each, spread 129.5-140.3). Tables, every cycle,
  the `Found Glide:` lines: `perf_1220/ue1_timedemo/README.md`.
- **Queued behind H8: `perf_1220/after_h8.sh`** (started 06:52, waits for pid 531011), in order:
  1. `tris/run_tris.sh` - glidelab tris (vcr-kmd `478a4856`): what a triangle costs to send as
     `grDrawTriangle`, as a list and as strips of 2-64, one chip and four, with and without cull,
     on the deployed Glide and on the TRILIST candidate. It answers whether the triangle path is
     bound by the bytes (then strips pay) or by the CPU work per call.
  2. `strips/run_strips.sh` - **ICD candidate 0.1.102-strips1** (fork `retro3dfx-0102-strips`
     `920ded0`, `98837d9c`): `RETROGL_STRIPS`, opt-in, sends an indexed GL_TRIANGLES list as Glide
     strips where it chains. A-B in Quake III and RtCW, then frozen-frame pictures off/on, then
     0.1.100 goes back. Host tests: `tests/native/test_icd_strips.c`,
     `tests/python/test_icd_strips_source.py`.
  3. `trilist/gate/run_gate.sh` - the TRILIST gate, in its own clean boot.
- **Profile finding (RtCW 1024x768x16, `perf_1219/cull/prof_c16_ref.report.txt`):** 74 of the 78
  `kernel32` samples are XP SP3's `TlsGetValue`, i.e. 3.4 % of the frame. Our h5 Glide's mingw
  `getThreadValueFast()` calls it at every API entry (`GR_DCL_GC`), and the C triangle path calls it
  twice per triangle. TRILIST's `_grDrawTriangleList` takes the GC once per list, so a GC cache on
  top of it would save little. **Shelved**; it would matter only for apps that draw with
  `grDrawTriangle` one triangle at a time.
- **Voodoo 2 (`.243`): DARK since the 02:22 v2batch safe-reboot.** It sends no ARP reply, and 9898
  and 9897 are unreachable. Its last inventory record is 12-19 23:48 and its last log mirror 00:57.
  **It needs someone at the box.** The A/B batch `voodoo-cleanroom/voodoo2/plans/ab1220.json` waits
  for it. The chat's Commander Keen 4 fix was done in the Win98 VM and the library, not on `.243`.

### Resume point (2026-12-20 05:00) - `.124` runs ICD 0.1.100; g2on3 holds under 2x/4x/8x AA (H7); UE1 titles are timed by their own TimeDemo; H8 next

- **`.124` now:** system ICD `retroicd.dll` = **0.1.100 `aa5b20e2`**, deployed with every game-local
  copy since 2026-12-20 02:28 (`d2b6d9f7`). `RETROGL_LIGHTSPLIT` ships opt-in: revision 4 gave no
  gain (`c630e584`). Glide is unchanged: system32 `glide3x.dll` = 094 C `d2c099dc`, `glide2x.dll` =
  g2on3 `2902ff25`, kernel vcr-kmd (`vcrmp.sys` `a47e964c`, `vcrdd.dll` `f8364ee6`). Box state: cfg 5,
  `SliAA` 0, `SliAALive` 0, no autodeploy hold.
- **Done since 12-19 21:00 (queue `voodoo-cleanroom/docs/research/v5-1219/04-queue.json`):**
  - **H5:** library fix B3 holds on `.124`. Our splash was photographed on the V5 6000, and Unreal
    Gold's WM_CLOSE is GlideDrv failing to go windowed (`perf_1219/library_b3`).
  - **H9:** AmigaMerlin removal step 2. `3dfxSpl2.dll` is retired, and four Glide 2 titles run
    unchanged without it (`perf_1219/am_cleanup`).
  - **H6:** not run, by decision: Glide 2 has no 32-bit framebuffer.
  - **H7:** g2on3 under plain AA, UT 436 1024x768x16, four chips: 2x 59.0-59.2, 4x 43.0 and 8x
    24.4-24.5 fps, with no wedge. UT's own `Shot` under live AA returned correct frames
    (`v56k_bench --engine-shot`, `perf_1219/g2on3_gates/aa/README.md`).
  - **Rejected:** `RETROGL_CULL`. **Stays opt-in:** `RETROGL_TRILINEAR=dither` (1.5-8.6 % in candidate
    cull3). Our h5 TRILIST pictures match within the frozen frame's own run-to-run spread.
- **New bench routes:**
  - `doom3:allours`: DOOM 3 on our ICD over a game-local h5 Glide.
  - `--engine-shot` for UT 436.
  - **Unreal Gold and Deus Ex timed by the engine's own TimeDemo.** Unreal Gold runs its castle flyby
    via `-EXEC=` and quits itself; Deus Ex runs its intro via `open 00_Intro` and quits on F10=Exit,
    with `User.ini` put back. Both were proven under Wine (`perf_1220/ue1_timedemo/README.md`).
  - Below 200 fps a flyby cycle is about 52 s and the Deus Ex intro about 134 s.
- **Next on `.124`, one clean boot each:**
  - H8: `perf_1220/ue1_timedemo/run_h8.sh`, ours against AmigaMerlin's translator, game-local, interleaved.
    Its first run stopped at Unreal Gold's first-run "Video Configuration" wizard. UE1 had saved
    `Unreal.ini` as UTF-16, and the favourites agent had rewritten it as latin-1 bytes. Both the agent
    and the bench now keep the game's codec, and a damaged ini stops a cell before it is measured.
    `.124`'s ini was restored from the library and re-set by `GAMERES APPLY` (verify 4/4 ok).
  - The TRILIST gate: `perf_1220/trilist/gate/run_gate.sh`.
  - H10.
- **Voodoo 2 (`.243`):** back up 2026-12-20, with another session's Keen testing on it. The A/B batch
  `voodoo-cleanroom/voodoo2/plans/ab1220.json` is still to run.

### Resume point (2026-12-19 21:00) - `.124` runs ICD 0.1.99; DOOM 3's light split at revision 4; the 32-bit gap is half texture depth; RtCW's "-27 %" was a 16-bit row

- **`.124` now** (read by tonight's rounds): system ICD `retroicd.dll` = **0.1.99 `b28e5e02`**
  (since 2026-12-18 11:05; every row's `icd_md5` says so), `system32\glide3x.dll` = Glide 094 C
  `d2c099dc`, `glide2x.dll` = our g2on3 `2902ff25`, kernel vcr-kmd (`vcrmp.sys` `a47e964c`,
  `vcrdd.dll` `f8364ee6`). AmigaMerlin's files still in system32 (`3dfxOGL.dll` `8912a138`,
  `3dfxvs.dll`, the miniport, `glide2x_am31`/`glide3x_am31`) should load in no lane we run;
  removing them one class per clean boot, with that checked each time, is step 4 of
  `voodoo-cleanroom/docs/amigamerlin-removal.md` (steps 1-3 and 3b done; the R11
  rollback package is on the share at `Files/Utility/Drivers/AmigaMerlin-3.1-R11-xp-x86/`).
- **Released since 12-17:** 0.1.98 (our FXT1 encoder, 12-17) and 0.1.99 (`RETROGL_CUBEMAP`
  defaults to `doom3`: face mode in DOOM 3, 12-18). **Library, 12-19 (`beb34017`):** no
  game-local 3dfx splash plugin (Carmageddon 2, Unreal Gold ship `*.game`; the launchers delete a
  live copy), and DOOM 3's launchers add `+set image_useNormalCompression 1` where vcrmp runs and
  retroicd is the system ICD. Resynced and checked on `.133` and `.143`; `.184` was off (two queued
  tasks); `.124`'s resync and launcher/splash checks (queue H4/H5) are still to run.
- **Rejected 12-19: `RETROGL_TEXREVAL`** (`perf_1219/icd100/`): 0.2 % of DOOM 3's hardware checks
  were skippable.
- **B1, `RETROGL_LIGHTSPLIT` (DOOM 3's per-vertex light term cut at edge midpoints,
  `perf_1219/lsplit/`):** revision 1 cut nothing (DOOM 3's bump pass reads the destination
  alpha); revision 2 (`725ed4b5`) gives a better picture at **-11.7 %** at 640x480 (12.0 -> 10.6)
  and -5.3 % at 1024x768; revision 3 (`4178176f`) the same picture and cost. Its profile puts the
  cost on memory: 1,235 of the light split's 7,014 samples are the edge set's probe load (a 64 KB
  table, cold on every ~22-triangle set). Revision 4 (`1cb0d68b`, fork `f2d7ec2`) sizes the set
  to the draw, cuts exactly what revision 3 cut (native test, 0 differences), and **its gate is
  running** (`run_lsplit4.sh`, started 20:20). The keep rule is still the cost: if revision 4 does
  not close most of the 1.4 fps, B1 ships opt-in at most.
- **R2, the 32-bit fill gap (`perf_1219/texbits/`):** Quake III 1024x768x32 with 16-bit textures
  is +7.3 % (130.0 against 121.2, A-B-A-B) and +12.4 % at 1280x1024 (89.7 / 79.8, 117.6 M frame
  pixels/s). Half the 32-bit cost is texel reads, so the lever is texture bandwidth, not the ICD.
  The bench keeps `r_texturebits` = colour depth.
- **R3, RtCW, measured 2026-12-19 (`voodoo-cleanroom/vcr-kmd/evidence/perf_1219/rtcw/README.md`):**
  like-for-like (bilinear + compressed) at 1024x768x16, ours 101.4 against Wicked3D 118.0 (-14 %).
  Wicked3D over OUR h5 Glide reads 117.6-118.2, so Glide and vcr-kmd are not the gap. Counted
  by one Glide build, the FIFO traffic is the same and ours never waits on it: the cost is our
  ICD's CPU path, about 1.4 ms a frame. Wicked3D culls backfaces on the CPU (7356 triangles sent,
  none culled) where we hand Glide 9693 and it discards 2302. At 32 bpp the two tie (65-69,
  card-bound). On our Glide, Wicked3D opens a real 32-bit buffer (counters `bpp 32`, game log
  `color(32-bits) Z(24-bit)`); the old "16-bit at every depth" was seen over AmigaMerlin's Glide
  only. Our ICD maps trilinear to bilinear on the V5 (`fxddtex.c`), which `.124`'s own RtCW
  config asks for. Wicked3D's corner picture on vcr-kmd (1152x864 @ 60) is its own request: its
  size table has no 1024x768. **Next:** CPU backface culling in the ICD, then real trilinear.
- **Voodoo 2 (`.243`, off since the afternoon):** the `voodoo2-g3` Glides (our splash in both,
  COMMAND_TRANSPORT) are level with 3dfx's in the Win98 86Box VM (35.4 against 35.7 fps) and have
  not run on `.243` yet.
- **Then, on `.124`, one clean boot each:** H4/H5 (resync, the DOOM 3 launcher at defaults, the
  splash proof), H9 (AmigaMerlin step 4's first class), H6-H8 (the g2on3 gates).
- **Still waiting on the user:** the DOOM 3 asm stage, the Quincunx CRT verdict, AAF rounds D7/D6,
  the panel's AA tab, publishing panel 2.4.5/2.4.6, the 85 Hz A/B, the RtCW lane question.

### Resume point (2026-12-17 10:05) - `.124` runs ICD 0.1.97; panel 2.4.5 on master; AmigaMerlin removal planned

- **`.124` now:** system ICD `retroicd.dll` = **0.1.97 `bfe7079f`** (switched 09:57, read back; 0.1.94
  `679f8c11` is in `voodoo-cleanroom/vcr-kmd/evidence/perf_1216/icd094/` for a rollback);
  `system32\glide3x.dll` unchanged (Glide 094 C `d2c099dc`).
- **0.1.97 against 0.1.94, one boot** (`perf_1217/icd097/`): DOOM 3 640x480 bump 12.2 vs 11.7 fps,
  1024x768 9.6 vs 9.5; face mode 12.1 / 9.6; Quake III 1024x768x32 122.0 vs 121.9.
- **Face mode stays opt-in.** Per pixel at frame 1700 (`perf_1217/d3ref/` section 5): s matches the
  reference, t is about 0.03 lower everywhere and 0.13-0.21 lower at x 448-454; the binner replay is
  exact, so the offset is after the binner (upload, t scale or the chip). Next: find it.
- **Panel 2.4.5** (on master, not published): the AA quality helps carry the Quincunx batch's
  numbers, the cube map help 0.1.97's result.
- **Next, user directive 2026-12-17: no AmigaMerlin dependency in the clean-room stack.** Today:
  the ICD links an AmigaMerlin-derived retail import lib, and Glide 2 games on the V5 load
  AmigaMerlin's glide2x over our glide3x. Work started on our own import lib and on a Glide 2 for
  h5; then inventory `.124` for every AmigaMerlin file still loaded, remove them one class per clean
  boot, with fbshot `--clut` picture checks and same-boot speed A/Bs as the gates.
- **Still waiting on the user:** the attended Glide 094 rounds 4-6, AAF rounds D7/D6, panel AA-tab
  check, the Quincunx CRT verdict, publishing panel 2.4.5.

### Resume point (2026-12-17 08:30) - ICD 0.1.96 + 0.1.97: face mode's glass matches a full-OpenGL reference; `.124`'s system ICD is still 0.1.94

- **Done.** A full-OpenGL reference of DOOM 3 demo1 (llvmpipe under Wine, with a shim for llvmpipe's
  cube-map q division) found that `RETROGL_CUBEMAP=face` lost half of the glass reflection at frames
  1400 and 1700. The cause was depth, twice. 0.1.96 (fork `58dc8dc`) relaxes split pieces under
  GL_LEQUAL too, after a depth-only pass of the whole triangle; 0.1.97 (fork master `972c3b9`, DLL
  `bfe7079f`) draws them 256 depth steps nearer instead of 16, because the chip's setup for a thin
  sliver misses more than float does. On `.124`: frame 1700 -X 2,592 px against the reference's
  2,506 (0.1.95: 676). Evidence: `voodoo-cleanroom/vcr-kmd/evidence/perf_1217/d3ref/README.md`
  sections 4-5; `icd097/`.
- **`.124`'s state.** The system ICD is still 0.1.94 (`679f8c11`); every run since staged its own ICD
  per run and restored the box's afterwards (`box ICD restored` in each log). The game-local Quake II/III
  copies read 0.1.94.
- **Pending, in order.** (1) Make 0.1.97 the system ICD and time it against 0.1.94 in one boot
  (DOOM 3 640x480 and 1024x768, Quake III 1024x768x32); face mode stays opt-in until then. (2) Decide
  face as DOOM 3's default: time it, and look at the remaining t offset at frame 1700 x 448-458
  (about 0.1-0.15 on the same face, not depth). (3) The attended list, for one batch with the user:
  the DOOM 3 asm stage (SUPERVISED=1), Glide 094 Quincunx rounds 4-6 at cfg 7, AAF rounds D7/D6, the
  panel AA-tab check, the Quincunx CRT verdict for B and C, publishing panel 2.4.4, an 85 Hz A/B.

### Resume point (2026-12-17 02:15) - Glide 094's overlay passes on `.124`; DOOM 3's sky capture crashed ICD 0.1.94 (DOOM 3's own colour pointer; 0.1.95 is the fix, under test); in demo1, face mode's only visible change is glass

- **`.124` now (read back 00:58, `voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/r2_post/state_0058.json`):**
  the system ICD `retroicd.dll` and the Quake II and Quake III game-local `retrogl.dll` copies are all
  0.1.94 `679f8c11` (round 2 re-staged the game-local ones from r10). system32 `glide3x.dll` is Glide
  094 C `d2c099dc`, and no `glide3x.dll` sits beside a game exe. No `FX_GLIDE_OSD*` or `FX_GLIDE_AA_*`
  value is stored, `SliAA` and `SliAALive` read 0, no game is running, and the box's map log is
  unchanged since round 2 ended at 00:28. **Since about 01:00 it has been busy, unattended:** the
  DOOM 3 sky capture (below), then the same capture with DOOM 3's vertex buffers off
  (`r_useVertexBuffers 0`), a vertex-buffers on/off timing A/B on 0.1.94, then a Quincunx batch
  (`voodoo-cleanroom/vcr-kmd/evidence/perf_1216/quincunx/run_qx_unattended.sh` on
  `worktree-quincunx`: rounds A, D, E, F, B2 and C2, each in its own clean boot, about 2.5 h). The
  batch puts the box's own Glide (094 C `d2c099dc`) back at the end.
- **Glide 094 round 2, the overlay** (one clean boot, 23:45 to 00:28, unattended): the plan asked
  for someone to watch the first overlay cell; nobody did, and it ran normally. Evidence:
  `voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/README.md` ("Round 2").
  - The frame counter (`fps`) cost nothing measurable in Quake III and 0.39 % in Quake II (three
    cells, 0.3 to 0.5 % each).
  - The full panel cost 1.4 % in Quake III and 2.1 % in Quake II (interleaved Quake II cells added
    in the same boot, `cells_094g_osd_q2ab.json`). In DOOM 3 at 12 fps one run cannot show a cost
    that small (0.1 fps is 0.8 % there).
  - Every overlay process drew every frame (drawn = swaps, no frame skipped for any reason).
  - The engines' own screenshots show the panel top left in Quake II, Quake III and DOOM 3, and
    bottom right in Quake II (`FX_GLIDE_OSD_POS=br`), every glyph row present. Quake II's panel reads
    `1024X768X32` in an "x16" cell, which is right: Quake II asks for 24-bit colour, and
    `RETROGL_COLOR16=1` is the 16-bit path.
- **Quincunx rounds B and C ran clean** (2026-12-16 15:19-15:52, attended, the Quincunx track's own
  DLL `13812fea`): the filter ACTIVE in every cell (`qx_sharp` chip 1, `qx_smooth` chips 1 and 3),
  every close restored and read back, no freeze. Their evidence was left uncommitted until
  2026-12-17 00:58 and is on branch `worktree-quincunx` (`fde2e6c7`, reaching master with Glide
  094): `voodoo-cleanroom/vcr-kmd/evidence/perf_1216/quincunx/README.md`. Not shown: the filter's
  cost (control round A has not run) and its picture (the user's verdict on the CRT). Per
  `impl-quincunx.md`, rounds A, D, E and F of that DLL may now run unattended; they are in the queue
  above, with B and C again untraced (B2, C2) so the four cfg-7 rounds compare like for like.
- **Face mode across demo1** (`voodoo-cleanroom/vcr-kmd/evidence/perf_1216/facesky/`): every 100th
  frame, skip against face.
  - demo1 never goes outdoors. Face mode's visible change is glass, at frames 1400, 1500 and
    1700. At 1700 the pane is a large interior window; a lighter vertical band at its left edge may
    be a cube-face boundary or simply that face's content, which one frame cannot settle.
  - In those 21-screenshot runs face mode took 202.7 s against the default's 201.5 (10.6 against
    10.7 fps); face drew 4,554 cube draws, and the default dropped 4,796.
  - Two capture-tool lessons: DOOM 3 dies at startup with more than 32 `+` commands on its command
    line (the waits now go in a cfg), and it outlives a 10 s wait after `WM_CLOSE`
    (`voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/wait_gone.py`).
- **Landed since 23:00:** panel 2.4.3's cube-map help (`09506b29`, `e913f0a0`; not published to the
  fleet), the `ab_check.py` tolerance `asm-rounding` for the asm arm's 1-LSB rounding (`75af4686`),
  and the explanation of the 4,752 against 4,512 cube-draw counts (`2683c02f`, `2d7e0d01`).
- **The DOOM 3 sky capture found a crash in ICD 0.1.94** (2026-12-17 01:00-01:25, evidence on
  `worktree-d3sky`: `voodoo-cleanroom/vcr-kmd/evidence/perf_1217/d3sky/`). A ray-cast search of the
  maps, checked by an independent verifier, picked five viewpoints with the cube-mapped sky in view
  (hell1 twice, commoutside, mc_underground, delta1). DOOM 3 died in the ICD in both arms: the
  defaults after 3 of the 5 screenshots, in the compaction's gather; face mode after 2, in Mesa's
  colour import. The cause is in DOOM 3's GPL source (`draw_arb.cpp` `RB_ARB_DrawInteraction`): it
  sets the vertex-colour pointer, which addresses the AMBIENT cache, while the light's LIGHTING
  cache is the bound vertex buffer, so the colour is read from the wrong buffer and, in our software
  T&L, past its end. ICD 0.1.95 (fork branch `retro3dfx-095-vboguard`, regression tests on
  `worktree-d3sky`, under review) stops any draw reading past a buffer object, and by default
  (`RETROGL_VBO=doom3`) does not offer DOOM 3 vertex buffers, so it keeps its vertex cache in its
  own memory, where the same code reads the right colours. Still to do: the vertex-buffers-off
  capture and the timing A/B (both queued), then 0.1.95 on `.124`.
- **In flight (offline):** workflow `post-094-offline` merging master into `worktree-glide094`.
- **Next, unattended:** the A/B's quake stage again, on ICD 0.1.94 with the new checker (its
  `ab_quake/STAGE_OK` is what the DOOM 3 stage needs), after the queue above.
- **Pending, attended (someone at the box):** the A/B's DOOM 3 stage (`SUPERVISED=1`); the
  Quincunx rounds on the 094 build at cfg 7 (`impl-glide094.md` rounds 4-6); the AA scan-out
  model's two capture rounds, D7 (cfg 7, every sample) and D6 (cfg 6, the read-back), defined in
  `impl-aafscan.md` on `worktree-aafscan`; panel 2.4.3's AA-tab check on the box; and the user's
  CRT verdict on Quincunx rounds B and C. Then the Glide 094 landing. The overlay's hotkey step is
  done by hand.
- **Later, offline:** panel 2.4.4 - its on-screen statistics help still ends "Not yet run on this
  board", and so do the AA filter helps, now that rounds 2, B and C ran; after the Quincunx
  evidence reaches master.

### Resume point (2026-12-16 23:00) - `.124` runs ICD 0.1.94 + Glide 094 C; Glide 094 rounds 1 and the Quake A/B done; the host restarted at ~22:45

- **`.124` now (read back 22:53):** system ICD `retroicd.dll` = **0.1.94 `679f8c11`** (switched 22:40; r10
  `def82204` is in `voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093/` for a rollback); system32
  `glide3x.dll` = **Glide 094 C `d2c099dc`** (fork branch `retro3dfx-094g` `cc72588`, worktree branch
  `worktree-glide094`, NOT on master; the released `0fa2da0a` is saved on the box as
  `C:\vcr\glide3x_0fa2da0a.dll`); `C:\vcr\vcrctl_aaf.exe` = `38d545ab`. No game running.
- **Glide 094 round 1, the new switches off against the released Glide** (cfg 5, unattended, 21:28-21:54):
  Quake III 1024x768x32 121.1 / 121.8 / 121.7 (094 C) against the release's 121.0 / 121.9 / 122.1;
  Quake II 1024x768x16 173.5 / 173.3 on both; DOOM 3 (`DOOM3_V5.exe`) 640x480 12.4 on both; every cell
  on ICD r10. Pre/postflight clean.
- **asm-vs-C A/B, Quake stage** (21:59-22:11): the asm setup is +1.2 % (Quake III 640), +0.6 % (Quake III
  1024), +1.4 % (Quake II 640), +0.5 % (Quake II 1024); with `FX_GLIDE_NO_CPU_EXTENSIONS=1` Quake II
  640 falls to 210.3 (the gain is the 3DNow! path's). Matched frames: Quake III identical; Quake II 18
  pixels differ by 1 LSB on a distant model - judged rounding (both arms are single precision; the
  routine is not traced), invisible; `ab_check.py` stopped on any differing pixel, so it ran nothing
  more (it now calls that frame ROUNDING - the pending list below). Evidence
  `voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094/README.md` ("On `.124`").
- **Face mode's picture, seen once** (by eye, at the capture's 640x480, against no reference picture;
  recorded in `perf_1216/icd094/README.md`): at demo frame 1500 the face capture shows a soft sheen over a
  window at the right edge that the defaults lack - DOOM 3's cube-mapped glass reflection drawn on the
  card, no visible seams or holes at that size. Still to do: frames with sky and large glass.
- **README figures moved to 0.1.94** (`ra-stack`, `ra-provenance`; `voodoo-cleanroom/README.md` section 1's
  two OpenGL ICD rows folded into one). `ra-doom3` stays an r10-measured figure on purpose: its counters
  and fps are round 6's on r10, which 0.1.94 matched; moving it means re-citing 0.1.94's capture counters.
  The figures name 0.1.94 for the system ICD only: the game-local `retrogl.dll` copies Quake II and
  Quake III load were last read back as r10 `def82204` (the A/B's post-check, 22:11; `DOOM3_V5` uses
  the system ICD).
- **Copied to master ahead of the Glide 094 landing**, byte-identical to `worktree-glide094`: the
  evidence `perf_1216/glide094/` and `perf_1216/asmglide/` and the design notes `impl-glide094.md`,
  `impl-asmglide.md`, `impl-glideosd.md`, `impl-quincunx.md`. The tests and tools they name
  (`tests/*/test_h5_glide_094g.*`; under `voodoo-cleanroom/`: `tools/glide_dll_check.py`,
  `vcr-kmd/include/vcr_aafilter.h`, `patches/h5-glide-aaf/`, `vcr-kmd/evidence/perf_1216/quincunx/`,
  ...) are on that branch only and arrive with the landing.
- **Host restart ~22:45** (`docs/host-issues-log.md`, 12-16): the README workflow then in flight lost its
  only agent before committing; redone by hand.
- **3dfx Control Panel 2.4.3** (`3dfxctl.exe` `b68ca3ac`, built off the box; NOT published to the
  share, not run on a box): 2.4.2 with one text changed. The Cube maps help now says face mode ran on
  this board (`perf_1216/icd094`: 4,512 cube draws on the card, none dropped, as fast as the default)
  and what the frames showed (`perf_1216/facesky`: glass reflections the default leaves out, one band
  at a pane's edge that may be a cube-face seam, no sky in demo1, so face mode is not the default).
  **The panel's on-box checks are 2.4.3's** (2.4.2's never ran): `push_3dfxctl.py 192.168.1.124
  --deploy --hold`, the checks with the user at the box (`scripts/3dfx/3dfxctl/DEPLOY.md`, "Deploy to
  `.124` and verify"), then `--release`, and `--share` only once verified.
- **Pending, attended (someone at the box):** Glide 094's overlay first cell (or its self-check by a
  front-buffer capture without AA), the A/B's DOOM 3 stage (`SUPERVISED=1`), the Quincunx rounds on the
  094 build at cfg 7, the image-model rounds D7 / D6, panel 2.4.3's on-box checks (its AA-tab dialog
  among them). **Unattended:** a face-mode sky capture on another map (demo1 has none; its glass is
  captured, `perf_1216/facesky`, where one band at frame 1700 still wants a reference render) - the
  panel's Cube maps help then says what they show, in a new build; ~~`ab_check.py` tolerance for the
  asm arm's 1-LSB rounding~~ done (host only, no box): `report --shots` judges each matched frame
  identical, ROUNDING (the tolerance `asm-rounding`: every differing pixel within 1 LSB in every
  channel and at most 0.05 % of the frame, listed with count, largest delta and bbox, not a finding)
  or a PROBLEM; `--exact-shots` / `AB_EXACT_SHOTS=1` demands identical frames. Re-run on
  `perf_1216/glide094/ab_quake`: Quake II ROUNDING, Quake III identical, RESULT OK
  (`ab_quake_recheck.out`; test `tests/python/test_h5_glide_asm_ab_shots.py`). That round wrote no
  `STAGE_OK`, so the A/B's DOOM 3 stage still needs a passing quake stage first. Then a read-back of
  the game-local `retrogl.dll` copies (then the README figures may name their build); then the Glide
  094 landing once its attended rounds pass.

### Resume point (2026-12-16 21:30) - ICD 0.1.94 run on `.124`: at parity with r10; it lands on master with panel 2.4.2

- **ICD 0.1.94 is the release** (fork master `867a435`, a fast-forward of r10's `26d6ee5`; DLL
  `679f8c11`; `voodoo-cleanroom/CHANGELOG.md` 0.1.94, design note
  `voodoo-cleanroom/docs/research/doom3-v5/impl-icd094.md`, evidence
  `voodoo-cleanroom/vcr-kmd/evidence/perf_1216/icd094/README.md`): the 0.1.93 audit's leftovers, a cheaper
  DOT3 palette by default (`RETROGL_DOT3PAL=fast`), opt-in `RETROGL_CUBEMAP=face` (skies and reflections
  on the card) and `RETROGL_TNL_REUSE` (no gain), and the final review's three fixes. It lands on master
  together with the 3dfx Control Panel 2.4.2 (`3dfxctl.exe` `aa48849f`; NOT published to the share).
- **`.124`, one boot (19:02-21:27; cfg 5, 32-bit, all ours, the ICD as the system ICD)** - round A on
  0.1.94, round B on r10 in the same boot, fps: DOOM 3 640x480 bump ON `RETROGL_DOT3PAL` `fast` / `0`
  A-B-A-B 11.6 / 11.5 / 11.6 / 11.5 (r10 11.6); bump pass skipped 13.5 (r10 13.3); default normal maps
  12.4 (12.4); `nodl` 11.8 (a measurement, wrong picture); 1024x768 `fast` / `0` 9.5 / 9.4 (r10 9.4);
  Quake III 1024x768x32 121.6 (r10 122.1). Round C, 0.1.94 again: `face` / defaults A-B-A-B 11.6 x 4 at
  640x480, 9.4 / 9.5 at 1024x768. **At parity with r10**; the palette speed-up is +0.1 fps with 5.6 %
  fewer palette downloads; face mode costs nothing at 640x480. Every cell ok, every context destroyed
  cleanly.
- **Captures** (six arms x frames 300 / 900 / 1500, each with `C:\retrogl.log`): every counter impl-icd094
  section 6 asks for reads as expected (`caps:` one line of 47 markers, 0 DOT3 states dropped by the
  vertex-mode gate, 0 point/line runs, 0 offsets left to the per-triangle path); face mode drew 4,512
  cube draws (320,114 triangles, 99,172 split into 209,754 pieces) with every drop 0, no early bin and
  282 face levels stored. **Face mode's picture is NOT proven**: those frames hold no sky; at frame 1500
  it adds a sheen over one window at the right edge that the defaults do not draw (most likely a glass
  reflection) - not yet judged by eye.
- **`.124` now**: system ICD r10 `def82204` (read back at the end of the run); the share's panel is
  2.3.0. **Next there (the lead):** switch the system ICD to 0.1.94 (`679f8c11`, read back); before the
  panel is opened on it, `push_3dfxctl.py 192.168.1.124 --deploy --hold` panel 2.4.2 (2.3.0 overflows on
  0.1.94's 47 markers and then offers no gated choice) and run its checks with the user at the box
  (`scripts/3dfx/3dfxctl/DEPLOY.md`, "Deploy to `.124` and verify"), then `--release`, and `--share`
  only once verified.
- **Pending:**
  - **Glide 094 rounds** - running now from `.claude/worktrees/glide094` (fork `retro3dfx-094g`,
    `impl-glide094.md`: off = old, the overlay, the asm-vs-C A/B). Nothing else on `.124` while they run.
  - **Attended, someone at the box:** the overlay's first cell (impl-glide094.md round 2), the Quincunx
    Q4 sharper / smoother rounds (5 and 6, `--attended`), and their pictures judged against r08's image
    model (`r08-quincunx-aa.md`) - on the video capture, which sees the overlay scaler's filtering that a
    screenshot cannot.
  - **Panel 2.4.2's on-box checks** (above), then its publish. Its Cube maps help still says face mode
    is "not yet run on this board" (`scripts/3dfx/3dfxctl/ctl_logic.h`); the next panel build says it
    ran on `.124` 2026-12-16, picture not yet judged (`scripts/3dfx/3dfxctl/DEPLOY.md`, Build).
  - **`RETROGL_DOT3PAL` is not in the bench's `ICD_ENV_PINS`** (the pins are the panel's rows; it has
    none): a value left in the agent's environment would ride into a DOOM 3 arm that does not state
    it. The 0.1.94 run's rounds A and C stated it in every DOOM 3 arm; pin it if it ever gets a panel
    row.
  - **Face mode's picture**: a capture that looks at the sky and at large glass (other frames than
    300 / 900 / 1500), judged against impl-icd094 section 6's picture criteria. `RETROGL_CUBEMAP` stays
    `skip` by default until then.
  - **After `.124` runs 0.1.94:** the README figures (`ra-stack`, `ra-provenance`, `ra-doom3`) still
    name 0.1.93 r10 - true until the switch; move them with their data (`docs/readme/src/data/*.json`,
    `diagrams/*.py`, then `build.py`) and fold `voodoo-cleanroom/README.md` section 1's two OpenGL ICD
    rows into one.
  - Not run: the optional supervised `auditfix_probe.exe`, the AA LOD-bias log check (cfg 7, its own
    boot).

### Resume point (2026-12-16 13:40) - PAUSED by the user: everything except the README rewrite

The user paused all work except updating the READMEs. State to resume from:
- **`.124`** runs the release ICD 0.1.93 r10 (`def82204`, read back), no game running.
- **Vertex reuse measured: no gain** (`vcr-kmd/evidence/perf_1216/tnlreuse/`: DOOM 3 11.1 vs 11.0-11.1,
  9.4 vs 9.4; Quake III neutral). Keep it opt-in or drop it.
- **Stopped workflows** (each agent pushed its branch as it went; continue from the worktrees, never
  restart from scratch): `v56k-094-finish-integrate` (run `wf_f093e408-3cf`) and `v56k-094-recover3`
  (`wf_5aeca7d1-517`). Tracks and where they live (`.claude/worktrees/<name>`, fork branch):
  palette speed (`d3palspeed`, `retro3dfx-094-palette`), cube faces (`cubeface`, `retro3dfx-094-cube`),
  vertex reuse fixes (`tnlreuse`, `retro3dfx-094-reuse`), the 0.1.93 audit leftovers (`auditfix`,
  `retro3dfx-093-fixes2`; handoff `voodoo-cleanroom/docs/research/doom3-v5/wf2/audit_*.json` in the
  v5-hw1214 worktree), Glide OSD (`glideosd`, glide `retro3dfx-osd`), Quincunx (`quincunx`, glide
  `retro3dfx-quincunx`), asm Glide (`asmglide`, glide `retro3dfx-asm-104fa84`; build it with the TLS64
  guard `1ac2d04`), glprobe (`glprobe`), panel 2.4.0 (`panel24`). Then: integrate ICD 0.1.94 and Glide
  094, adversarial review, hardware rounds, panel deploy.
- **README rewrite (running):** workflow `readme-showcase-both-repos` (`wf_b1596c04-97c`), worktrees
  `.claude/worktrees/readme2` and `retro-3dfx/.worktrees/readme2`, branch `worktree-readme2` in both
  repos; built on the other session's plan (`~/.cache/readme-1216/plan.md`) and figure kit
  (`docs/readme/src/`).

### Resume point (2026-12-16 12:30) - ICD 0.1.93 r10: the audit's two DOT3 defects fixed; 4x AA and SSE measured; six feature tracks built, not yet on silicon

- **ICD 0.1.93 r10 is the build** (fork master `26d6ee5`, `def82204`, `.124`'s system ICD, verified by
  read-back). An adversarial audit of 0.1.93 (40 findings confirmed, 5 refuted; the list:
  `voodoo-cleanroom/docs/research/doom3-v5/audit-0.1.93.md`) found that r1-r8's bump pass sampled the
  normal map at the LIGHT vector and stored DOOM 3's normalisation cube garbled. r10: bump mapping ON
  11.6 fps at 640x480 (r8 11.3 in the same boot), default maps 12.4 (12.1); the captures show the relief
  on the surfaces (`vcr-kmd/evidence/perf_1215/doom3_093/` round 6, `CHANGELOG.md` 0.1.93 r10).
- **4x AA (cfg 7) measured unattended** (`vcr-kmd/evidence/perf_1216/aa_lodbias/`): Quake III
  1024x768x32 32.9 fps; the AA texture-LOD bias costs 3.9 % (auto, -0.5) / 6.4 % (-1.0) - the
  picture needs eyes. DOOM 3 under 4x AA: 7.1 / 8.0 (bump / skip) at 640x480, 3.0 at 1024x768 - every
  chip draws every sample; try 2x (cfg 6) for DOOM 3 with AA.
- **Mesa's SSE vs 3DNow! paths: no difference** (`perf_1216/nosse/`): DOOM 3 13.2 / 13.4 / 13.3,
  Quake III 122.1 / 122.1 / 122.0 (A-B-A, `MESA_NO_SSE=1`).
- **Built on branches, NOT yet on silicon** (each with tests and a design note
  `voodoo-cleanroom/docs/research/doom3-v5/impl-*.md`; worktrees `.claude/worktrees/<name>`):
  `RETROGL_CUBEMAP=face` (skies/reflections on the card; fork `retro3dfx-094-cube`),
  `RETROGL_TNL_REUSE` (vertex reuse across DOOM 3's passes; `retro3dfx-094-reuse`, reviewed: 1 major),
  Glide `FX_GLIDE_OSD` (on-screen fps; glide `retro3dfx-osd`), the asm Glide from `104fa84`
  (`worktree-asmglide`; review: build it with the TLS64 guard `retro3dfx-tls64-guard`, make
  `run_ab.sh` stop on a failed round), Quincunx Q4 for the 4-chip board (`FX_GLIDE_AA_FILTER`; glide
  `retro3dfx-quincunx`, needs eyes). The palette-speed track died at the spend limit before building.
- **Next:** integrate 0.1.94 (093-fixes + reuse + cube; palette speed), the audit's remaining
  minors + the 7 panel items, panel 2.4.0 rows; hardware: the asm A/B (guarded), the OSD, Quincunx at
  cfg 7 (stability + read-back unattended, the picture with the user), reuse and cube A/B with captures.
- **Panel 2.4.1/2.4.2 (`panel24`, the reviews of 2.4.0 and 2.4.1) change how the OSD and Quincunx
  rounds run:** v56k_bench, v56k_shots and v56k_repro_q3 blank the panel's gated Glide-key names
  (`FX_GLIDE_OSD*`, `FX_GLIDE_AA_*`) in every launch, so a value set only in the Glide key - as
  `impl-quincunx.md` / `impl-glideosd.md` say - never reaches a run or a shot (each now logs
  `!!! NOT APPLIED`; `v56k_aa_round.py` copies those lines into `round.json`). Arm each cell with
  `--env` (in `v56k_aa_round.py`: extra args `["--env", "FX_GLIDE_AA_FILTER=qx_sharp"]` on EVERY
  cell, the `*_warm` ones too) - since 2.4.2 the round carries that value on to its screenshots
  (`shots_env_plan`; until then the shots were stock AA beside filtered cells), refuses before its
  reboot when the cells disagree on one of those names, and `--shots-env NAME=<value>` decides for
  the shots (`NAME= ` = the stock path). Accept a round only after its log shows `open: ACTIVE`
  (`C:\glideaa.log`) / a `glide3x h5 OSD session:` line. **OSD "off" check:** with the blanks the
  OSD build logs one `glide3x h5 OSD (init): FX_GLIDE_OSD=" " -> 0` line per Glide process
  (`gosd.c` `osdCopy` takes a set name as set) - "off" is the ABSENCE of an `OSD session` line, not
  of every OSD line. Deploy the panel with `push_3dfxctl.py <ip> --deploy --hold` (`--release`
  after; `--share` only once verified) - the agent otherwise puts the share's 2.3.0 back at the
  next agent start.
- **Backup:** the 102 `v56k_stability_1204` PNGs (only ever in the v56k-bench worktree's gitignored
  results) are on the share: `Files\Utility\host-backup\voidsstr-OMEN-by-HP-45L-Gaming-Desktop-GT22-3xxx\cold\v56k-stability-1204-pngs-2026-12-16.tgz`
  (md5 `23b02c693193985a68bd17d5e61393f7`, 102 entries).

### Resume point (2026-12-16 01:05) - the STOCK DOOM 3 runs on ICD 0.1.93: bump mapping (light per vertex), two-sided stencil; panel 2.3.0

- **ICD 0.1.93 is the build** (fork master `975be02`, DLL `d72360b1`; `voodoo-cleanroom/CHANGELOG.md`,
  evidence `voodoo-cleanroom/vcr-kmd/evidence/perf_1215/doom3_093/`, research
  `voodoo-cleanroom/docs/research/doom3-v5/`). For an image named `doom3*.exe` (`RETROGL_EMULATE`):
  cube maps (faces kept in system memory for the bump lookup; skies/reflections dropped before T&L),
  DOT3 in ONE pass (`RETROGL_DOT3=vertex`: the light's cosine per vertex in the iterated alpha, the bump
  detail per draw in the palette - the TMU's palette lookup is the dot product), two-sided stencil
  (one transform, two walks; +3 %). For every game: constant `glPolygonOffset` as the chip's depth
  bias, `glDrawElements` compaction (both neutral: Quake II 172.3 / 172.3, Quake III 121.3 / 121.6,
  DOOM 3 13.3 / 13.3). Opt-in: `RETROGL_AA_LOD_BIAS`.
- **DOOM 3, stock exe, 4 chips no AA, 32-bit (r8):** 13.2 fps at 640x480 with the bump pass skipped,
  11.3 / 9.5 (640x480 / 1024x768) with full bump mapping, 12.1 with DOOM 3's default normal maps
  (per-vertex lighting alone). 0.1.92 needed `DOOM3_V5.exe` for 12.7 / 10.7 with no bump pass.
- **For play on `.124`:** the desktop DOOM 3 uses the system ICD (0.1.93 installed). Bump mapping
  with full bump detail wants `image_useNormalCompression 1` (set it once in DOOM 3's console - it is
  archived in `DoomConfig.cfg`); without it every bump draw gets the per-vertex lighting alone. Putting
  it in the staged launcher for boxes on our ICD is a LIBRARY change - after the campaign (no GAMESYNC
  of `.124` now).
- **Panel 2.3.0** (capability markers, Force texture compression, real 16-bit colour, the DOOM 3-class
  rows, constant offset, AA texture sharpness, compaction): on `.124` and the share.
- **Open (the article's remaining items, in value order):** Quincunx for the 6000 = r08's Q4
  sharper/smoother at cfg 7 (jitter + the overlay scaler's half-phase bilinear on feeder chips 1/3, a
  port of Quincunx 1.1's GPL `hwcQuincunxApply`; verify on the video capture - screenshots cannot see
  it); an asm Glide built from the DEPLOYED commit (the article's "faster Glide3"; the Sep-25
  `glide3x_h5_x86.dll` is stale); skies/reflections by face-select cube sampling (r03); ICD vertex
  reuse across DOOM 3's passes (r07 T4); a Glide on-screen dashboard (r10 R14).

### Resume point (2026-12-15 19:00) - the ReinventFX ideas measured: forced FXT1 pays (+9 to +35 %), CPU culling does not; ICD 0.1.92 is the build

- **ICD 0.1.92 is the build** (fork master `a82c7e1`, DLL e51a87e9): `.124`'s system `retroicd.dll` and
  the Quake II/III `retrogl.dll` run it; unset = 0.1.91 exactly. `RETROGL_TEXCOMPRESS=force` (opt-in):
  Quake II +9.4 % / Quake III +10.9 % at 1024x768x32 without AA, +18 % / +31 % at 1600x1200, +19-32 %
  at 2x AA and +20-35 % at 4x; Quake II at 4x with real 16-bit + force 51.5 -> 92.5 fps. Image: 32-35 dB,
  slightly blotchier lightmaps (`perf_1215/forcefxt1/README.md`). The panel cannot offer `force` yet
  (needs a per-choice ICD marker - panel 2.3.0); the box default stays "compressed when the game asks".
- **The CPU hidden-geometry culler loses** on this CPU (`FX_GLIDE_HSR`, fork `retro3dfx-hsr` 4429ef6,
  NOT deployed): TFE -14.5 %, Quake III -3.7 %, Quake II -4.5 %, break-even at Quake III 1600x1200; frames
  bit-identical. Only 1.4-4 % of triangles are wholly hidden (the VSA-100's counters: ~20 % of PIXELS
  fail Z) and the test costs 0.8-2.7 ms a frame (`perf_1215/reinventfx/README.md`, verdict table).
- **ReinventFX's own Serious Sam demo** (TFE `auto-demoMP0001`, Quality): 75-77 fps at 1024x768x16 on
  our stack (their 5500: 81.0 / 103.2 with HSR) - title `serioussam_mp1`.
- **DOOM 3** (`perf_1215/doom3/README.md`): stock refuses; `doom3v5` 12.7 / 12.4 / 10.7 fps; the ICD's
  software T&L is 43 % of the CPU - the lever is there (reuse transformed vertices across passes).
- **Landed today:** the pixel-counter and culler tests (research branches, opt-in), 0.1.92, panel
  2.2.1 (on the share; `.124` runs it), the v56k_tune for compressed-by-default (ioquake3 included),
  part 7 queued for specpicks (editorial_topics #3308616).
- **Next candidates:** a panel 2.3.0 "Force" choice (the user's call - it trades lightmap quality for
  speed); an ICD vertex reuse across DOOM 3's passes; a culler that stays on under AA.

### Resume point (2026-12-15 16:30) - AA rounds done unattended, part 7 queued, a DOOM 3 baseline, the ReinventFX ideas in prototype

- **AA (unattended since the user's go-ahead):** 2x/4x/8x rounds on 4 chips, one setting per clean
  `safe-reboot.py` boot (`scripts/benchmarks/v56k_aa_round.py`; rounds in
  `vcr-kmd/evidence/perf_1215/aa_rounds/`). Quake III 1024x768x32 uncompressed 121.8 (no AA) / 61.7 /
  32.9 / 12.9; FXT1 adds +25-27% under AA; Quake II at a REAL 16-bit buffer (ICD 0.1.90
  `RETROGL_COLOR16=1`) adds +32-53% under AA. 2x frames can be read back by the engines
  (`RETRO_GLIDE_AA_LFB_READ=1`); 4x/8x read back ONE chip's sample (the card blends in its output).
- **Measurement traps found today:** a long-running boot reads Quake III 7-18% low (use clean boots
  for every reference); every Quake II "16-bit" run was 32-bit (ref_gl asks for 24); Counter-Strike
  1.6 is not measurable on 255 MB (runs climb 50 -> 78, 104 -> 134). retro-3dfx FINDINGS, 12-15 entries.
- **Part 7 of the specpicks series is QUEUED:** datasets A-D + method-and-corrections
  (`perf_1215/article/`, `build_dataset.sh`), 82 rows in gaming_benchmarks (source "SpecPicks Retro
  Lab (open drivers, host 2, Athlon XP 2400+)"), editorial_topics #3308616, handoff to
  specpicks-article-proposal-agent. 15 mislabelled AmigaMerlin Quake II rows retired (backup in
  `article/db_retired_q2_rows_20261215.json`).
- **ICD 0.1.91 is the build:** fork master = 841ae17; same performance as 0.1.89 in one boot.
- **DOOM 3 baseline (`perf_1215/doom3/README.md`):** stock 1.3 refuses (no cube maps / DOT3 on
  VSA-100); `DOOM3_V5.exe` (2-byte start-check bypass, `scripts/benchmarks/doom3_v5patch.py`) runs the
  ARB path without bump mapping, `timedemo demo1 usecache`, Low: **12.7 / 12.4 / 10.7 fps** at
  640/800/1024 - CPU-bound. Profile + screenshots in `doom3/v5_cfg5_gfxinfo`, `prof_doom3v5_640*`,
  `doom3/shots/`.
- **ReinventFX (HotHardware 2026-11-25) taken as hints** (`perf_1215/reinventfx/README.md`): three
  opt-in prototypes built offline and reviewed, NOT yet on silicon - Glide pixel counters in
  FX_GLIDE_STATS (fork `retro3dfx-pixstats` b187da7: overdraw ceiling), a conservative CPU
  hidden-geometry culler in our Glide (`FX_GLIDE_HSR`, worktree rfx-hsr), forced FXT1 (ICD 0.1.92
  `RETROGL_TEXCOMPRESS=force`, fork `retro3dfx-092` 3200a5f).
- **Next:** pixel counters on Quake III / Serious Sam / DOOM 3 (how much fill a culler could save);
  0.1.92 force vs unset on Quake II no-AA and 2x/4x (clean boots); the culler A/B with matched frames;
  DOOM 3's profile (where the CPU goes: Mesa T&L of every pass is the suspect).

### Resume point (2026-12-15) - the inverted colours FIXED on `.124` and seen fixed: PalGuard + the samemode Glide; the harness now sees the video output

- **Proven on the card.** The colour table the DAC uses was read DURING Quake III
  (`vcrctl clut`, `Diag\ClutRead` = 1), and `vcrctl fbshot --clut` photographed the frame
  through it. The user's "mainly bright yellow and garbled" picture reproduced in the capture.
  - The overlay's bank 0 held a palette: GDI's 8 bpp palette with Quake III's 2x ramp applied.
  - The ring said `DrvSetPalette 0+256 under Glide owner N: WRITTEN`.
  - Glide's same-mode hack had put the desktop at `mode 52` 1024x768x8 under the game.
- **Fixed, three runs (`vcr-kmd/evidence/colours_1214/README.md`, "Hardware results"):**
  - T2: `PalGuard` = 1. The write is held, the bank holds Glide's ramp: right colours, darker.
  - T3: plus the Glide `retro3dfx-samemode` (now fast-forwarded into `glide-devel-sezero`,
    `104fa84`). `mode 120` 1024x768x16 under the game, Quake III's ramp through our gamma hook:
    right colours at full brightness.
  - Quake II is right on it too.
- **`.124` now runs:**
  - vcr-kmd master f1b3673f (vcrmp a47e964c / vcrdd f8364ee6 / vcrctl 53d4512e);
  - `PalGuard` 1, `ClutRead` 1 (kept: the harness's eyes), LogLevel 2 from the next boot,
    D3DSafe 19 / D3DFeat 3 unchanged;
  - `system32\glide3x.dll` = samemode build 0fa2da0a (the old 07c96fd9 kept as
    `C:\vcr\glide3x_07c96fd9.dll`).
- **Method, now REQUIRED for any picture-quality verdict:** CLAUDE.md "SEE WHAT THE MONITOR GETS"
  and the `voodoo3-driver-dev` skill. Template: `colours_1214/hw/q3_clut_run.py` (any title via
  `--dir/--bat/--image`).
- **Next (user, 2026-12-15):**
  - use the card's 256 MB (64 MB a chip) wherever it helps;
  - then quality + performance of every popular OpenGL/Glide game against the online V5 6000
    numbers, non-AA and AA (AA still with the user present), optimizing the driver set with
    this faster CPU.

### Resume point (2026-12-14) - the inverted colours: most likely cause found offline, fixes built, NOT on silicon (`.124` is off)

- **The 12-05 "Quake III colours fixed" was wrong.** It rested on an engine screenshot and
  `vcrctl fbshot --probe`, and neither can see a colour-table fault: `fbshot` decoded 15-32 bpp
  raw, and `--probe` reads no CLUT. The user saw it again on 12-11 (retro chat on `.124`: "the
  splash screen's colors are all mixed up").
- **Most likely cause (R1).** Code links confirmed; one XP step (a DrvSetPalette during the
  session) is inferred. `vcr-kmd/evidence/colours_1214/README.md` has the ring citations and the
  adversarial verdicts.
  - The saved desktop became 1024x768, so FLEETRES hands Quake III 1024x768.
  - Our h5 Glide's "DDraw communication hack" then runs every session over a 1024x768x8 PDEV.
  - An 8 bpp palette write lands in colour-table bank 0, which the Glide overlay reads per
    channel: false colours on the whole screen. The palette write comes from GDI applying
    ioquake3's ramp, or a realization.
  - 3dfx's own driver blocks that write (`GLIDE_EXCLUSION`); vcr-kmd did not.
  - Refuted: an SLI scan-out fault at 1024x768@100, the splash plugin, slave CLUTs, a reversed
    table.
- **Built (host-tested, NOT on silicon):**
  - vcr-kmd `Diag\PalGuard` (default OFF, read at every mode change, `include/vcr_palguard.h`).
  - Glide fork branch `retro3dfx-samemode` `104fa84`: a truecolour depth instead of 8 bpp;
    `FX_GLIDE_SAMEMODE_BPP=8` gives the old behaviour back.
  - `vcrctl fbshot` applies the layer's CLUT at 15-32 bpp (`--clut` over a Glide overlay; needs
    `ClutRead` = 1) or says `UNVERIFIED`.
- **Stop-gap, no code:** a 1280x1024x32@85 saved desktop (the LAN state). Quake III then gets
  1280x960 and the hack never fires.
- **Next, with the user at the CRT:** the hardware plan in `colours_1214/README.md`:
  - A1/A1b/A2/A3 with no reboot;
  - B: one boot with `LogLevel` 4 + `ClutRead` 1, then `vcrctl clut` during play;
  - then deploy the guard + Glide and arm `PalGuard`.
- **Ask the user:** what it looked like (negative, false colours, stripes, dark); which "splash
  screen" (the 3dfx logo predicts a SECOND fault, since R1 leaves it correct); whether 1024x768
  was chosen on purpose.

### Resume point (2026-12-08 evening) - the vertex diet on silicon: 0x11 pixel-exact and +1.8% in SS2's HAL frame, the credit off; a tiled-render-target bug found and fixed

- **Landed on master (cb42bb12, a2c979ed and after):** the vertex diet (`Diag\D3DFastSetup`, default off) and a
  fix for a TILED RENDER TARGET bug the diet's boot A exposed: a fullscreen D3D session at the desktop's own mode
  (1024x768x32) left its shadow entries (only `DrvDisableDirectDraw` cleared the table), and the next windowed
  device's back buffer on the same block got the old frame pasted over it at every Lock - d3dprobe windowed went
  42/42 -> 2/42 until a 640x480 session's mode change. Every use now checks ownership (`vcr_trt_owns`); verified
  on `.124` (boot A2: 42/42 after the same sequence). Open: the chain's `DestroySurface` never names its blocks
  (no 513/39 line) - why is unknown; harmless now, a 3 MB leak per leftover until its block is reused.
- **The boots** (`vcr-kmd/evidence/fastsetup_boots/README.md`; SS2 on the HAL via `tools/ss2_hal_run.py`, ddglide
  off by ini): A2 34.7 fps / 10,093 status reads / 39.4 words a triangle; B 0x22 (credit + verify) **1177 credit
  misses** in SS2 (always one entry short) and 33.4 fps - STOPPED, C never booted; D1' 0x01 35.2 fps, 30.4 words;
  **D2' 0x11 35.3 fps (+1.8%), 29.3 words (-26%), 3,662 reads (-64%), 0 misses, pixel-exact.** The HAL frame is
  the chip's: a quarter fewer words bought 1.8%.
- **`.124` state:** the A2 build (vcrdd e8901ec5, vcrmp 93e74a88); `D3DFastSetup` DELETED from Diag again (the
  running driver keeps 0x11 until its next boot); D3DSafe 19, D3DFeat 3, LogLevel 2 unchanged.
- **Next:** a multi-game D3D check before 0x11 goes default; the credit's uncharged write (one entry, SS2 only);
  why the chain's DestroySurface skips the shadow blocks (a DestroySurface log line); Thief 2 on vcr-kmd; alt-tab
  in ddglide.
- **2026-12-23 - the multi-game check, done:** Counter-Strike: Source v34's timedemo ran 5.2 % faster with 0x11
  (4.47 fps against 4.25; three clean boots A/B/A2, every B run above every A run; d3dprobe's exactness set alike;
  `vcr-kmd/evidence/perf_1223/css_fs/`). So 0x11 is the DEFAULT: vcrmp.sys reads an absent `D3DFastSetup` as
  `VCR_FS_DEFAULT` (`include/vcr_ioctl.h`), and an explicit 0 turns it off. A D3D row measured on a vcrmp.sys from
  then on with the value absent ran 0x11; the dataset tells those builds apart only by the md5 it records. Built
  and host-tested 2026-12-23, NOT yet on `.124`. A boot plan that says "absent" for its baseline (G48 §7, G49 §8,
  the 12-08 boots) means 0 only on an older vcrmp.sys: on a newer one write the baseline as REG_DWORD 0. The
  designs' Status notes give the words; `css_fs_ab.py` writes 0 explicitly now, and `census_run.py` compares with
  the chain arm that latched the same word.

### Resume point (2026-12-08) - System Shock 2 at 1280x960x32 through ddglide (85 fps, the CRT's cap at that mode), and its cutscenes play

- **ddglide defaults now render above the game's mode:** `render=auto` draws the game's 1024x768 at the largest
  same-aspect mode the driver lists at >= 85 Hz (1280x960@85 on `.124`'s CPD-G200), `color32=1` in ARGB 8888
  with a 24-bit Z. 85 fps at the cap, 110.7 uncapped (`ddglide/evidence/run16_defaults`, `run15`). It works
  because SS2's three in-game back-buffer Locks a frame write nothing (`lockdiag`, run11): a Lock gets a keyed,
  write-watched game-size shadow, and only written pixels are drawn back, scaled. Adversarially reviewed
  (workflow wf_fda886f2-fcd); the review's real defects are fixed and pinned in `tests/python/test_ddglide.py`.
- **SS2's cutscenes now play:** the engine looks for a movie only in the current folder, a CD path it mangles
  from `movie_path`, and the exe folder - never `cutscenes\`. The library ships the AVIs beside `shock2.exe`;
  purged and redeployed by GAMESYNC on `.110` (intro plays) and `.186`; copied by hand on `.124` (no GAMESYNC
  in this campaign). ddglide hands DirectShow's renderers the real DirectDraw (run19).
- **The SS2 arm sequence changes:** New Game (488,51), Start Game (375,297) - and the intro cutscene now plays
  there. Press ESC to skip it; the game goes straight into the tram ride. Quit: ESC, Quit to Main Menu
  (489,427), Quit (489,431). Every menu grab is exact now (the menu mirror), so check each step with
  `tools/ddg_run.py shot` rather than the GDI view (`run23_final_build`).
- **The off switch and the old fps baseline:** `ddglide.ini` `render=off color32=0` reproduces the 2026-12-07
  1024x768x16 numbers (99.9 / 131.6); `enable=0` runs SS2 on the D3D HAL (fixed 2026-12-07: the full export table).
- **Menus and the 1:1 HUD:** a 2D menu session gets a system-memory mirror of the primary (exact game reads
  and grabs; a front-buffer read in 4-chip SLI is squashed bands), and at 1:1 every in-game frame-buffer Lock
  gets the shadow too (`lockshadow=1`): the Dark Engine writes its HUD at pitch width x 2, Glide's stride is
  8,192 bytes.
- **Thief Gold 1.37 runs through ddglide** (`ddglide/evidence/run22_thiefgold`, DLL placed by hand beside
  `THIEF.EXE` on `.124`; not in its library launcher yet): menus, briefing movie (its `.\MOVIES` path works
  as written), Lord Bafford's Manor at 640x480x16, 120 fps (the 120 Hz cap), HUD where the HAL draws it.
- **Final build** 205bc105 (second review round) verified on `.124` in SS2 (`run23_final_build`).
- **Done later the same day:** the final DLL (205bc105) is in the library; Thief Gold at 1024x768 draws at
  1280x960x32 with its Lock-drawn HUD whole (run25 - the same Dark Engine path as SS2's gameplay HUD, which the
  Earth prologue never shows, run24); **Thief Gold is staged with ddglide** (library hook + DLL, character_detail
  1; purge + GAMESYNC proven on .186/.110, .124 by hand, run26); **agent 1.101.3** makes GAMERES write SS2's and
  Thief Gold's `game_screen_size` (1024x768 where the 4:3 target reaches it) - both had started at 640x480 on
  every box because GAMERES had them registered "640x480, no resolution cvar". Published, verified on
  .186/.110/.124, dashboard rebuilt.
- **Next:** the vertex diet's boot plan on `.124` (branch worktree-vertex-diet, df782887 - rebase first); a
  Thief 2 trial on vcr-kmd (`C:\Games\Thief2`, NewDark D3D9 - not ddglide's DX6); alt-tab (Glide's
  lost-context flag).

### Resume point (2026-12-08 09:40) - the vertex diet (`Diag\D3DFastSetup`) built and reviewed, NOT on silicon: its boot plan

- **Built (clean-room lane, default OFF, branch `worktree-vertex-diet` until it lands; `vcr-kmd/README.md` Diag row
  `D3DFastSetup`):** G48's PCI FIFO credit (bit 1; verify bit 5; no reserve bit 6) and G58's packed sARGB colour
  (bit 0) and TMU1's W from W0 (bit 4). With the word 0 the register traffic is the proven driver's, write for
  write and status read for status read (`tests/python/test_vcr_kmd_fastsetup.py` runs it against the build before
  it).
- **Three adversarial reviews, fixed before any boot:** a verify read below the reserve claimed the whole reserve
  (one foreign write counted twice); the reserve was read once per PDEV, but h5 Glide's `hwcInitVideo` rewrites
  `pciInit0`'s low-water mark from `SST_PCI_LOWTHRESH` at every open (capped at 15) and nothing restores it - every
  HWCEXT escape, a `vcrctl reg` poke, `DrvAssertMode` and an engine reset now mark it stale and the next refill
  re-reads it (513 what 37 when it moved); the credit is now REFUSED where `full < reserve + 12` instead of cutting
  the reserve below the mark; 513/35 counts the words really written; `vcrctl info` shows `d3d_fastsetup`; and
  `d3dprobe iterexact` checks the packed colour and alpha exactly.
- **Before the credit boots (B, C, D1, D2):**
  - `vcrctl reg 4` with no title running: `pciInit0` bits 6:2 (`(value >> 2) & 0x1f`) read **10**.
  - No `SST_PCI_LOWTHRESH` value under HKLM or HKCU `SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide` or
    `SYSTEM\CurrentControlSet\Services\banshee\Device0\glide`, and none in the environment: Glide would move the
    mark at every open.
  - The Diag value is a **REG_DWORD**. `VcrDiagGet` takes the first 4 bytes of any type, so a REG_SZ "19" reads as
    0x00390031.
  - After the boot, `vcrctl info` shows the `d3d_fastsetup` that was set, and the ring's 513/33 line says what was
    armed. `credit REFUSED` (it names `full` and the reserve) means stop and find out why.
- **The boots (`.124`, supervised, one value per clean boot, `scripts/fleet/safe-reboot.py`):**
  - **A** - absent: the baseline on the NEW build. **Compare every later boot against A, never against the 12-07
    profile's 3,912 status reads**: that was another build.
  - **B** - `0x22` (credit + verify): 0 misses (513/36) in every d3dprobe and game context line. Any miss means stop.
  - **C** - `0x02` (credit): judge it by **frame time, DP2 time (D3DFeat bit 1's report) and status reads** - not by
    waits or FIFO-room time. The credit counts a wait whenever a read finds `free < r + n`, so it can show MORE waits
    while being faster.
  - **D1** - `0x03` (+ packed colour): `d3dprobe render --tests iterexact` passes, and its two CRC32s (`rgb`, `alpha`)
    equal boot A's at the same mode and depth.
  - **D2** - `0x13` (+ TMU1 W from W0): `--tests texpersp,tex2persp,tex2persp_fogv` pass (run with the bit clear in
    boot A first, which validates the probe), and System Shock 2's world by eye.
  - Every boot: d3dprobe `render` 40/40 fullscreen (640x480x16, 1024x768x32) and 42/42 windowed, unchanged.
- **Afterwards:** `EXEC reg delete "<Diag key>" /v D3DFastSetup /f` - never `REGDELETE`, which erases the whole Diag
  key with its kill switches.

### Resume point (2026-12-07 11:30) - System Shock 2 on Glide through ddglide: 99.9 fps (vsync cap), 131.6 uncapped

- **Shipped (master cb3edbfd):** `voodoo-cleanroom/ddglide`, a `ddraw.dll` translating SS2's DirectX 6 calls
  to our h5 Glide on all four chips. It is staged as `Games-Library\SystemShock2\ddglide\ddraw.dll`, and the
  staged launcher's prelaunch hook copies it beside the game only where `vcrmp` runs (`.124`). Copied to `.124`
  by hand (no GAMESYNC in this campaign); verified through the launcher itself.
- **Measured (SS2 1024x768x16, the opening tram ride):** 99.9 fps with vsync (the 100 Hz cap), 131.6 uncapped,
  against 32.3-33.5 on the vcr-kmd D3D HAL. 1,056 triangles and ~510 draws a frame; the frame matches the
  HAL's to 0.52/255. Evidence: `voodoo-cleanroom/ddglide/evidence/README.md`.
- **Off switch:** `ddglide.ini` `[ddglide] enable=0` beside the game, or `DDGLIDE=0`.
- **Not yet covered:** alt-tab, cutscene movies (GDI), colour-keyed textures, modes above 1024x768,
  Thief Gold (same renderer).
- **The D3D HAL work goes on for every other Direct3D title:** the vertex diet (G48/G58), fans (G49), the
  command FIFO (G47), copy-free flips and SLI.

### Resume point (2026-12-07 11:00) - System Shock 2's frame measured: the D3D transport, not fill; the OpenGL question answered

- **Shipped (master fb566af3):** `Diag\D3DFeat` bit 1, rdtsc frame profile counters (log-only, 513 what 28-32
  every 256 flips; `vcr-kmd/evidence/perf_1207/prof/tools/prof.py` reads them), and the log gate (G52 part A,
  `Diag\LogGate`, on by default). `.124` runs `D3DFeat=3`, `D3DSafe=0x13`, `LogLevel=2`.
- **Measured (SS2 1024x768x16, one chip, tiled targets):** 29.8 ms a frame in steady state (33.5 fps). D3D calls
  21.5 ms, of which 3.4 ms spinning for FIFO room (3,900 status reads) and one 1.85 ms shadow copy; Locks 1.9 ms
  (the other copy); outside the driver 6.4 ms. **~16 ms is the programmed I/O itself** (~43,000 uncached writes a
  frame). The log gate saved 0.4 ms. Evidence: `vcr-kmd/evidence/perf_1207/prof/README.md`.
- **OpenGL for SS2:** no Dark Engine version has an OpenGL or Glide renderer, and no D3D-to-GL layer fits our GL 1.2
  ICD. OpenGL's speed on this card is Glide's (command FIFO, tiled scan-out, 4 chips). Two routes, both in work:
  - **D3D driver:** the vertex diet (G48 credit + G58 packed colour: 45 -> 33 writes per two-stage triangle), then
    fans (G49), the command FIFO (G47), copy-free flips (tiled scan-out + aperture Locks) and 4-chip SLI (G51).
  - **SS2 itself:** an SS2-only `ddraw.dll` -> Glide3 translator (4 chips through Glide's proven cfg 5). Gate G-1
    first: a logging pass-through `ddraw.dll` (`voodoo-cleanroom/ddproxy/`, branch `worktree-ddproxy`) run once on
    `.124` to record exactly what SS2 calls, then delete it.
- **CPU tuning for the Athlon XP:** compiler flags are used up (+0.6 % measured); the one unshipped CPU win is the
  asm + 3DNow! h5 Glide (+1.6 % Q2, +0.5 % Q3), being rebuilt with a TLS-index guard (branch `worktree-asm-glide`).
- **The staged SystemShock2 is unpatched 1.0 retail** (the CD's `SHOCK\` folder byte for byte).

### Resume point (2026-12-06 12:30) - tiled render targets on master and armed on `.124`: System Shock 2 +50 %

- **Shipped:** `Diag\D3DFeat` bit 0, tiled render targets through private shadows (master 5236353c,
  vcrdd a7b6c907). `.124` runs `D3DFeat=1`, `D3DSafe=0x13`.
- **Measured:** System Shock 2 1024x768x16 went from ~21.2 fps (same driver unarmed) to **31.9-35**. Every
  in-game capture is a whole frame. d3dprobe is 42/42 windowed and 40/40 fullscreen at 640x480x16
  and 1024x768x32. Evidence: `vcr-kmd/evidence/perf_1205/tiledrt/README.md`.
- **Learned on silicon:** the VSA-100 does not draw a tiled Z beside a linear colour buffer, so the Z
  is tiled only with its colour.
- **Next (D3D):**
  - the other D3D titles with the feature on (Jedi Knight, UT2003/2004, Halo, Max Payne);
  - alt-tab and mode changes in a game;
  - the transport items for the transport-bound titles (G47 CMDFIFO, G48/G49);
  - 4-chip SLI (G51 S2), whose packed per-chip layout builds on these shadows.

### Resume point (2026-12-06 11:00) - System Shock 2's flicker fixed on `.124` (vcr-kmd, `Diag\D3DSafe` bit 4); its slowness is still fill on one chip

- **Flicker = the D3D HAL drew into the buffer still on screen.** `Dd_Flip` returns before the retrace
  latches the flip, and DP2/Clear2 never waited (Lock and Blt did). In the user's 11.6 h session
  945,331 of 948,844 flips completed only by the deadline. With the new wait,
  **1151 of 1154 frames had their first draw aimed at the visible buffer** and waited.
  Evidence and tables: `vcr-kmd/evidence/perf_1205/ss2_flicker/README.md`.
- **Fix:** `Diag\D3DSafe` bit 4 (`VCR_D3DSAFE_FLIPWAIT`, vcr-kmd 5ec3c20c), off unless armed.
  **`.124` runs vcrdd 566b0a02 with `D3DSafe=0x13` and `LogLevel=2`.**
- **Cost:** SS2 1024x768x16 at 100 Hz went from 21.72 to 19.16 fps (-11.8 %), the price of correct
  double buffering with vsync (an average 6.0 ms per frame idle until the retrace). Overlap
  comes back with the command FIFO (G47) and `swapbufferCMD` flips. The speed itself is fill
  on one chip: tiled targets (the tiled lab, `worktree-tiledlab-port`, not yet reviewed or
  run on silicon), then four-chip SLI.
- **The tiled buffer lab ran on silicon (2026-12-06, landed on master c61ae05c): tiled colour + Z
  buffers DOUBLE the HAL's fill on one chip.** At 1024x768x16, texture + Z went from 0.252 to
  0.563 px/clk (2.23x), Z only 0.488 to 0.928, blend 0.576 to 0.954; flat fill is unchanged.
  Colour tiling is most of it (Z alone gives 0.301). Lab rows only:
  `vcr-kmd/evidence/perf_1205/tiledlab/README.md`. **Next: tiled render targets as a product
  path** (tiled allocation, tiled scan-out, an untiling Lock, the 2D engine's tiled flag). The
  4-chip SLI layout needs it too. `.124` now runs the master build with the lab (vcrdd
  27ffa4bc, unarmed = no-op).
- **`deploy_box.py install` resets `Diag\LogLevel` to 3.** SS2 at DEBUG wraps the 16384-entry
  ring in one run, so put `LogLevel=2` back (and reboot) before any measured arm.
- **Screenshots cannot show this flicker:** `SCREENSHOT` reads GDI's buffer, which is the back
  buffer on every other frame. Both arms capture half-drawn frames.

### Resume point (2026-12-04 22:00) - System Shock 2 on the vcr-kmd D3D HAL: artifacts, slowness and 32-bit colour diagnosed; four fixes in flight; the stability campaign paused

The user asked for SS2 to be fixed on `.124`: it runs with many artifacts, it runs slowly, and they want
higher resolutions in 32-bit colour. Evidence and tables: `vcr-kmd/evidence/ss2_1204/INDEX.md`.

- **Artifacts = G03, proven A/B/A in SS2 itself.** One clean Quake II session (Glide) before SS2 turns every
  textured surface black; `vcrctl reset-engine` with nothing running cures it. The fix is G03's D3D-owned
  register baseline (`Diag\D3DSafe` bit 1).
- **Slowness = fill, one chip.** A clock A/B gives fps x0.891 for clock x0.898. Our HAL's linear targets pay
  about one memory access per clock: texture + Z runs at 0.236 px/clk. Our h5 Glide on the same chip runs the
  same cases at 1PPC at 0.85-0.94 (`glidefill_1204.jsonl`). 2PPC is not the gap; the tiled buffer layout is
  the candidate.
- **32-bit colour needs NewDark.** Retail SS2 is 16 bpp only. 32 bpp fill on today's HAL is 0.53x the
  16 bpp rate. Thief II NewDark's D3D9 display already runs at 1280x960x32 on this HAL.
- **In flight:**
  - G01 FIFO guard: `worktree-g01-fifoguard`.
  - G03 baseline: `worktree-g03-baseline`, built on G01.
  - Tiled-target lab: `.claude/worktrees/tiledlab`.
  - NewDark 2.48 prep: makes no library or fleet writes; captures to `~/.retro-fleet/ss2-newdark/`.
  - All four are on old master; rebase each one before integrating.
- **`.124` as left:**
  - Driver: vcrmp fda1b8c9 / vcrdd 95678704. Our h5 `glide3x.dll` (07c96fd9) is in system32;
    `Quake2Complete\glide3x.dll` was moved aside as `glide3x_38a891e8.bak`.
  - Diag: `D3D32=1 D3DBigTex=7 SliAA=0`, plus `LogLevel=2 LogEntries=16384` for the campaign. When it
    ends, restore `LogLevel=3` and delete `LogEntries`.
  - `FX_GLIDE_SWAPINTERVAL=1` in the machine and user environment (the campaign's vsync). It caps any Glide
    benchmark at refresh/k unless the tool pins it, as glidelab now does.
  - Activated (LICSTATUS `wpa` = activated, 21:48).
- **Hold until the campaign ends:** no `GAMESYNC` on `.124` and no `_deploy_generation.txt` bump. A sync
  writes the library's 400-byte SS2 `cam.cfg` over the user's 606-byte one. Never stage or run the share's
  `CRACK\SHOCK2.EXE`.
- **Next:**
  1. Integrate G01 + G03 (+ tiled lab).
  2. Deploy with `voodoo-cleanroom/vcr-kmd/tools/deploy_box.py` and `scripts/fleet/safe-reboot.py`.
  3. Boot 1, everything off: d3dprobe 40/40, 40/40, 42/42. Then the tiled A/B against the Glide numbers,
     then SS2 fps, then Quake II followed by SS2 to prove G03.
  4. Boot 2: `D3DSafe=2`.
  5. NewDark staging. Save `.124`'s `cam.cfg` first.
  6. Resume the stability campaign (`scripts/benchmarks/v56k_stability.py`, outdir
     `results/v56k_stability_1204`). It STOPPED at `165_sw_descent` with DOSBox still running. Move that
     step folder aside, then pass `--redo-stopped`. Commit `evidence/stability_1204/{REPORT.md,steps.json}`
     only when the campaign ends; they are a 7-row partial today.

### Resume point (2026-11-13) - Direct3D: limitations investigated, fix plan written; no driver change yet

**The plan is [`voodoo-cleanroom/vcr-kmd/docs/d3d-plan.md`](../voodoo-cleanroom/vcr-kmd/docs/d3d-plan.md)**;
its evidence is `vcr-kmd/evidence/d3dplan_1112/`. On 11-12, `.124` ran the first in-game D3D frames on vcr-kmd
(UT2004 botmatch, UT2003 flyby at 9.41 fps, Halo timedemo). It also showed that a Glide command FIFO left
enabled by a killed client silently drops every D3D triangle (9/40 passing), and that a 32 bpp target with
a D16 Z is refused although the runtime reports the pair as matching. The plan has 97 gaps: 6 are P0, and
they cover stability (stale FIFO, Glide residue) plus confetti mip chains, the Halo X8R8G8B8 squares and
the UE2 white sky. The verify stage was cut short by the usage limit: designs after G30 have no skeptic
review yet. **Next:** milestone M0 (allocation table, counters, boot 0, d3dprobe caps additions), then
G01. `.124` was left at 1280x1024x32@85, idle, Diag unchanged.

### Resume point (2026-11-08 07:45) - D3D on `.124`: three HAL bugs fixed (half-pixel centre, texture alignment, 16 bpp over a 32-bit Z) - UT2003 and Rainbow Six fixed

**Sweep 2026-11-08 00:48** (`vcr-kmd/evidence/d3dtune_1014/sweep_1108/`, AvP
left out, Max Payne kept for an attended run). The box stayed healthy
throughout, and every game exited back to 1280x1024x32@85.

| title | result (60 s frame) |
|---|---|
| Halo, Hidden and Dangerous, Jedi Knight, MotS, Shogo, System Shock 2, Thief Gold, Thief II, UT2004 | render their menus or intros correctly |
| **Red Faction** | **now renders its menu** (a black frame on 09-29) |
| BF1942 host LAN server | runs (dedicated) |
| BF1942 SP | "Cannot locate the CD-ROM" - SafeDisc 2.80, not ours |
| BF1942 join | needs a partner (started nothing alone) |
| Rainbow Six | "RAINBOW SIX ERROR" again (D3D32/BigTex armed) - open |
| **UT2003** | menu text is coloured noise; it had also dropped itself to 640x480 |

Several titles ignore WM_CLOSE and were force-closed (H&D, Red Faction,
SS2, both Thiefs), with the desktop always restored. These are menu-state
games with no quit path from WM_CLOSE, not a driver fault.

**UT2003's noise, chased down with `d3dprobe`.** Its fonts are DXT5 512xN
(`UT2003Fonts.utx`). UT2004's, which draw right, are DXT5 256xN. New probe
tests, all run windowed on `.124`:
- `dxt5_512`/`_512x256`/`_512x128`/`dxt1_512`, `tex8888_256/512/512x128` and
  the `*_upd`/`*_copy` variants (UpdateTexture / CopyRects into a DEFAULT
  texture) all pass. Big DXT, 32-bit, and both upload routes are fine.
- `dxt1/3/5_decode` (32x32 varied blocks, both endpoint orders, both DXT5
  alpha modes, 4x magnified): every RGB texel matches a reference decoder.
  The alpha pass fails only because the HAL ignores `D3DTA_ALPHAREPLICATE`
  (color_path masks the modifier off - a gap, rare in games).
- `rgb565_decode1` (plain 565 drawn ONE TEXEL A PIXEL): **1024/1024 wrong.**
  Every pixel shows texel (x+1, y+1).

**Cause: no half-pixel offset.** D3D's pixel centre is the integer
coordinate; the Voodoo samples at +0.5. `vcrdd_3d.c` set `xy_bias = 0` since
the first HAL (56e0bc1). 3dfx's H5 HAL adds 0.5 by default (`D3RSTATE.C`
`pixelOffset`, `PIXELCENTER=1`). Every D3D triangle on `.124` therefore sat
half a pixel up-left, and 1:1 textures (UI text, fonts) sampled texel edges.
Fixed (`xy_bias = 0.5f`), with the test
`test_vertices_get_the_half_pixel_centre_offset`. The new `vcrdd.dll` is
`ef30672a` (`vcrmp.sys` stays `fda1b8c9`; the rollback copy is
`C:\vcr\vcrdd_b63ea6a5.dll`).

**UT2003's noise, the real cause: textures off the 16-byte boundary.** The
half-pixel fix did not change the menu. A one-off build logging each distinct
texture/combine set-up (`log_combo`, event 513 what 21-23, INFO, the first 64
per context; kept) showed every set-up that drew right used the same registers
as the broken one. The broken textures were the only ones DirectDraw had
placed itself: single-level DXT5 512x256 at **0x91d6b4**, 512x128 at
**0x93d6b4**, an A8R8G8B8 1024x512 at 0x71d6b4 - each ending in 4
(`sweep_1108/UT2003_combos_unaligned.txt`). DirectDraw's linear heap places
surfaces on 4-byte boundaries (`dwTextureAlign` is not applied there), and
`texBaseAddr` keeps bits 25:4, so the chip read every DXT block 4 bytes early.
Every mip chain our allocator placed was aligned. d3dprobe never saw it
because its textures happened to land aligned.

**Fix:** `mipchain_ext` places EVERY texture, a single level being a chain of
one (HeapVidMemAllocAligned, 16). Render-target textures keep DirectDraw's
placement. Test: `test_every_texture_is_placed_16_byte_aligned_by_the_driver`.
`vcrdd.dll` **13256e46** on `.124` (`vcrmp.sys` fda1b8c9 unchanged): render
42/42 and the big-texture/DXT matrix 100/0, and **UT2003's menu reads
cleanly** (`sweep_1108/UT2003_menu_{before,after}_align_fix.png`).
`Diag\LogLevel` is back to 3 and `LogEntries` is deleted (default 1024).

**Rainbow Six, fixed: a 16 bpp target on a 32-bit Z.** Its `Sherman.log`
said `CreateDevice ... Generic failure` at 640x480x16, and the ring said
`ContextCreate refused: 16 bpp target with a 32-bit Z`. This DX6 title
enumerates Z formats at the 32 bpp desktop, where `Diag\D3D32` lists
D24X8/D24S8. It takes the deepest, then switches to 16 bpp. The VSA-100 has
no 16/32 mode, but a 32-bit Z surface's rows hold a 16-bit aux buffer (its
pitch is the stride), so `vcr_rt_format` now draws that pair as 16/16 (rt32
only). `vcrdd.dll` **95678704**: Rainbow Six plays its intro and reaches its
main menu (`sweep_1108_fixed/RainbowSix_intro_then_menu_z16in32.png`); render
42/42 windowed and 40/40 fullscreen 640x480x16. A D3D8 application cannot
reach this pair: the D3D8 runtime refuses it in CreateDevice (`8876086a`,
d3dprobe `--zfmt d24x8 --bpp 16`), before the driver is asked.

**Re-sweep on the fixed driver** (`sweep_1108_fixed/`, 02:08): every title
matches or beats the first run. Halo's all-white 60 s frame is its animated
menu (checked at 45/60/75/95 s). The open D3D list is now: BF1942 SP (SafeDisc
2.80, not ours), Max Payne (attended run), AvP (game data).

**AvP:** a game-data assertion before its D3D device (next entry), not ours.

### Resume point (2026-10-15 09:00) - Direct3D titles on `.124`: the sweep started, AvP diagnosed, the box powered off

**The user's next request (2026-10-14): every OpenGL, Direct3D and Glide game
on `.124` stable and performant.** The OpenGL/Glide half is done (item 3b). The
Direct3D titles were kept out of unattended sweeps after the Max Payne freeze,
so they are next.

The D3D shortcuts on `.124`:
- Aliens vs Predator, BF1942 (3 shortcuts), Halo, Hidden and Dangerous Deluxe;
- Jedi Knight DF2 and Mysteries of the Sith, Red Faction, Shogo;
- System Shock 2, Thief Gold, Thief II, Rainbow Six, UT2003, UT2004, Max Payne.

The sweep runs
`lan_sweep.py --only "^(Aliens vs Predator|Battlefield 1942|Halo Combat Evolved|Hidden and Dangerous Deluxe|Jedi Knight - |Red Faction|System Shock 2|Thief Gold|Thief II|Tom Clancy|Unreal Tournament 200[34]|Shogo - Mobile)"`
into `voodoo-cleanroom/vcr-kmd/evidence/d3dtune_1014/`. Run Max Payne on its
own, with a person watching.

**Aliens vs Predator (2026-10-14 12:52, the first title):**
- The user, at the box, reported "the half life game is all garbled".
- No box was running `hl.exe`.
- The screen was AvP's 640x480x16 mode showing the old 1280x1024x32 desktop
  still in video memory, read at the wrong depth. The Half-Life lambda in it
  is the desktop icon (`sweep_baseline/20261014_125245/*.png`).
- The flight recorder: exclusive DirectDraw, mode 76 (640x480x16@85),
  CreateSurface for the primary flip chain (back buffer at 0x96000), and one
  SYSTEM-memory 3DDEVICE offscreen surface (caps 0x2840).
- Then nothing for 113 s: no D3D context, no DP2, `DestroyDDLocal: flips of 0`.
- AvP ignored WM_CLOSE. `start /high taskkill /f` ended it, the desktop came
  back at 1280x1024x32@85, and `glideprobe --noopen` is ok.

So AvP stalls before it makes a hardware D3D device. Next on the box: read
`C:\Games\AliensVsPredator\LOGFILE.TXT`. The engine logs its device choice
(`AwSetD3DDevice ...`), and the 08-29 README-FLEET records an asset-load
assertion (`alt_tab.cpp` line 198, `pSurface`) as one known way it dies.

The sweep was stopped after AvP. **`.124` was off on 10-15 09:00** (ARP
FAILED; the fleet has no Wake-on-LAN). `Diag\D3D32`=1 and `D3DBigTex`=7 are
still armed.

**AvP, read 2026-11-08 from `LOGFILE.TXT` (written 10-14 16:42): not a
driver fault.** DirectDraw 6 object, sound up, then `CL_LoadImageOnce()` fails
on every `Menus\*.rim` ("relative to Graphics"), then
`AwCreateGraphic(): ERROR: No data medium is specified` and `ASSERTION FAILED!
pSurface, ..\3dc\win95\alt_tab.cpp line 198`. The assert box sits behind the
exclusive mode, which is the "stall" and why WM_CLOSE did nothing. The log
has no `Loaded FastFile:` line and every sound comes `by ExtractWavFile`, so
the fastfile loader never served anything. The box's `fastfile\` is the
library's, 114 files, no missing file and no size difference, and the sweep
starts it from its own directory. AvP has never been verified on any box
(compat: `untested`). It stays out of the D3D sweeps until the tree problem is
solved (README-FLEET in the title has the history).

**Open D3D items:**
- AvP: game-data assertion before any D3D device (above), a library item.
- Red Faction: black frame through our HAL (09-29).
- Rainbow Six: "RAINBOW SIX ERROR" with D3D32/BigTex armed; the clean-desktop
  A/B was never run.
- Max Payne: froze once (10-04).
- BF1942 SP: SafeDisc 2.80, not a driver fault.

HAL gaps read in `display/vcrdd_d3d.c`:
- lines and points are parsed and skipped, though the caps advertise lines;
- MODULATE2X/4X are drawn as MODULATE;
- separate alpha blend factors are ignored (alpha is always ONE/ZERO).

### Resume point (2026-10-07 07:00) - agent 1.97.2 released; both AA-path fixes PREPARED, waiting for a supervised session; `.124` unchanged

**Agent 1.97.2 is published.** It carries only the GAMERES `ssam-tse` body,
the one agent change since 1.97.1.
- Tag `v1.97.2` is pushed.
- The binary (md5 `f1e950cd`) is published as the archive, then the latest
  pointer, then `.ver` last. Each was read back through `/mnt`.
- The nsc-assistant dashboard is rebuilt with it.

XP boxes pull it at their next agent start, and Win98 boxes at their next
logon.

**The user chose "prepare now, test later" for the two AA items.** Nothing on
`.124` changed. It still runs vcr-kmd `fda1b8c9`/`b63ea6a5`, h5 Glide
`07c96fd9` and ICD 0.1.84. Everything below is staged in
`~/.retro-fleet/staging/aa-prep-20261007/` (`MANIFEST.md5`):

| item | where | state |
|---|---|---|
| Glide T-buffer routing: "not SLI" is `sliCount <= 1` (3dfx tested `!gc->sliCount`, never true after an open, so on four chips 4x and 8x took the SLI mapping in `grTBufferWriteMaskExt`) | fork branch `tbuffer-slicount` `cabede4`, **not merged**; `glide3x_h5_tbuffer-slicount.dll` `cd648864` (C triangle setup, dual-ABI) | compiled; no game or our ICD calls it |
| kernel: the SLI/AA disable zeroes every chip's 3D `aaCtrl` (`Diag\SliOffAaCtrl`, **default 0**) | master; `vcrmp.sys` `08e9fba9` + `vcrdd.dll` `0face410` (the DLL is the deployed code - only its link timestamp differs) | native-tested: off writes exactly the old sequence, on adds 4 writes between sliCtrl and snoop-off |
| `glidelab tbuffer` (the test for the Glide fix) | master; `glidelab.exe` `47a31b96` | built |

**Why the kernel change - corrected from the first reading.** A clean Glide
close already writes `aaCtrl` = 0, because the no-AA jitter row is all zeros.
The gap is a killed or crashed AA client:
- it never closes;
- a non-AA open never writes `aaCtrl`;
- the kernel's off path zeroed `sliCtrl` only, and `Reset3D` clears chip 0
  only.

So AA_ENABLE and the jitter offsets outlive the session on every chip.

**The supervised session.**

Setup: the person is at the box. Check activation and use `safe-reboot.py` for
any reboot. Arm `Diag\SliAA` = 1 as in `evidence/glidelab/aa_supervised/` and
disarm it afterwards.
1. **T-buffer, deployed Glide first.** Run `glidelab tbuffer --cfg 3`, then
   `--cfg 7`, then `--cfg 8`. For each, the person says whether the right half
   matches the left grey. Expected:
   - cfg 3 (2x SLI, the control) matches;
   - cfg 7 (4x) is BLACK on the right;
   - cfg 8 (8x) is a darker grey on the right.
2. **T-buffer, fixed Glide.** The same three runs with
   `glide3x_h5_tbuffer-slicount.dll` beside `glidelab.exe`. Expected: all three
   match.

   If they do, merge `tbuffer-slicount` and rebuild with `build-stack.sh`. Then
   add a source assertion test, the way `test_icd_child_window_source.py`
   does it.

   If step 1 already matches on cfg 7/8, the routing does not matter on this
   board. Say so, and drop the branch.
3. **aaCtrl, deploy.** Deploy the staged `vcrmp.sys`/`vcrdd.dll`
   (`deploy_box.py`, safe reboot). The switch is still 0. Run one normal
   4-chip Glide game and confirm nothing changed.
4. **aaCtrl, reproduce the gap.** With the switch at 0:
   - run `glidelab abandon --cfg 7` (AA 4x, exits without closing);
   - then run `glidelab edges --cfg 5` (no AA) and have the person look at
     the edges;
   - then reboot to clear the leftover state.
5. **aaCtrl, with the fix.** `REGWRITE` `Diag\SliOffAaCtrl` = 1. No reboot is
   needed: it is read at every SLI request. Repeat step 4.
   - `vcrctl log` must show step 508 on all four chips at the off that follows
     the abandon.
   - The edges must look like a clean non-AA run.

   If step 4 showed damage and step 5 does not, move the default to 1 (a
   `MOVED_DIAG` entry, with the evidence).

### Resume point (2026-10-04 16:45) - the Serious Sam fixes are on every box that is on; the rest take them at power-on; panel 2.1.2 proven on `.124`

**The deploy generation was bumped at 16:36.** postskip-35 released its hold
at that time; its LAN boxes were idle in the Descent lobby. The new line reads
`2026-10-04 16:35 Serious Sam TFE+TSE ...`, md5 verified through `/mnt`.
Autodeploy synced every box that answered. Each run was recorded with
`state=done`, `failed_files 0`, `gameres_verify_wrong 0`, and done + gated = 116
= the library:

| box | finished | done + gated | files written |
|---|---|---|---|
| `.110` | 16:37 | 52 + 64 | 30 |
| `.123` | 16:37 | 52 + 64 | 30 |
| `.124` | 16:38 | 47 + 69 | 13 (had the Serious Sam files since 10-03) |
| `.145` | 16:39 | 52 + 64 | 30 |
| `.197` | 16:39 | 52 + 64 | 30 |

On `.123` and `.110`, every one of these matches the library in size:
- TFE's `Scripts\GLSettings\GLSettings.lst` (6,577 B) and `3Dfx-V5-Mesa.ini`;
- both Play launchers;
- `auto-demo0001.dem`.

The demos also carry the library's re-dated write time.

**Still owed, all powered off:** `.133`, `.143`, `.171`, `.184`, `.186` and
`.240`. Autodeploy keeps a generation per box, so each one syncs within one
full sweep (about 6 min) of its next power-on. Nobody has to switch them on for
this. `.243` syncs when it is back in Windows; Serious Sam is gated there anyway.

**3dfx Control Panel 2.1.2 is on `.124` now.** The 10-03 note below claimed
2.1.2 was there, but the exe on the box was still 2.1.1 (md5 `809675c5`). It
has the same 427,434 bytes as 2.1.2 and an older write time. After an agent
`RESTART` at 16:40, `fxpanel_ensure` copied the new build:
- `FxPanelBoot` = `ok: 2 copied, 0 current`;
- the box md5 is `fe3d2ccc`, the same as the share's.

The size-or-write-time copy rule therefore works on hardware.

**Also done:** the 10-01 baseline sweep's 98 frames are committed as five
contact sheets (`gametune_1001/sweep_baseline/contact_*.jpg`). The full-size
PNGs are kept on the dev host.

**Next:**
- The AA items need a supervised session.
- ~~`vcrctl fbshot` under D3D exclusive mode~~ done the same evening: `fbshot --probe` (item 4 below).
- GAMERES `ssam-tse` reaches the boxes with the next agent release, whoever
  cuts it.

### Resume point (2026-10-03 10:40) - ICD 0.1.84 on `.124`; Serious Sam both Encounters right; library fixes waiting on one generation bump

**`.124` state:**
- System ICD **0.1.84**: `retroicd.dll` `be518e43`, with `retroicd_0183.bak`,
  `_0182.bak` and `_0180.bak` beside it.
- Glide `07c96fd9`, vcr-kmd `fda1b8c9`/`b63ea6a5`, stock clock.
- Vsync on, through the system `FX_GLIDE_SWAPINTERVAL=1`.
- 3dfx Control Panel 2.1.2 in the Start Menu and on the desktop.
- `v56k_tune.py --dry-run` reads 0.

**Library:** these are published and verified, but reach other boxes only at
the next deploy-generation bump. postskip-35 asked to hold the bump during its
5-box Descent LAN test. Bump when it says done.
- The six Serious Sam launchers (TSE `gap_iRefreshRate`, `ogl_bExclusive=1` on
  3dfx boxes).
- TFE's `GLSettings.lst` plus four `3Dfx-V*-Mesa.ini` scripts.
- Both `NOTES.txt` files.
- TFE's re-dated demos.

The Descent II Win95 launcher already went out with the 08:58 bump.

**Done today:** the ICD build tag moved to GL_VERSION (0.1.83). `lan_sweep`
focus. The Descent II registration card. The Serious Sam presets, measured. TFE
running again (exclusive canvas, library + ICD 0.1.84). The bench's Serious Sam
class. The panel note (2.1.2). `_staging194`.

**Next:**
- The generation bump once postskip-35 is done.
- ~~An `-mtune=athlon-xp` A/B of the ICD~~ done 10:50: +0.6% at most and only
  CPU-bound, so not adopted (`gametune_1001/icd_tune_athlonxp/`). The ICD 0.1.84
  regression sweep of eight OpenGL titles found no FAIL
  (`gametune_1001/icd_0184_regression/`).
- Remove the worktree at campaign end.

### Resume point (2026-10-01 11:00) - the garbled AA start-up screens were `SliPersistAll`; to-do item 2 done

**Cause:** the diagnostic `Diag\SliPersistAll` = 1 (set by hand for the
supervised AA runs) makes every SLI/AA step a flushed registry phase, so each
AA enable took ~9.6 s instead of ~0.2 s. Glide programs the master's video unit
for its tiled buffers *before* the request. For those seconds the monitor
showed the Windows desktop (the game's splash and log windows) through a
half-programmed four-chip video path, folded into a grid of copies. Quake II
paid it twice (two contexts). Snapshots of every chip's registers at the menu
and in the demo were identical and right. An every-0.4 s sweep from launch
showed the escape blocked for the whole enable, and with `SliPersistAll` = 0
the enable fits inside one 0.2 s gap.
**User, fast enable: "it started without the garbled and directly into the
game"** (a brief flash on exit is fine). **Then at 8x: UT99 (menu, timedemo),
Quake II (splash, cinematic, attract demo, main menu) and Quake III (main
menu, demo four): menus and in-game right, all three exited cleanly.**
Evidence and the theories it ruled out:
`voodoo-cleanroom/vcr-kmd/evidence/glidelab/aa_garble_0930/README.md`.
**Keep `SliPersistAll` = 0** (the deployed default) unless hunting a wedge, and
expect garbage on screen during every enable while it is 1.

**`.124` state left:** AA disarmed (cfg 5 in both Glide keys, `SliAA` 0,
`SliAALive` 0), **`SliPersistAll` 0**, `SliAAVendorRecipe` 1, NIC `FlowControl`
2, boot #59 (up since 2026-09-30 22:32); the agent is **1.97.1** (published by
another session at 10:52 - it restarted the agent mid-test). Kernel, Glide and
ICD as at 19:30 below.

### Resume point (2026-09-30 23:00) - AA works in FOUR games; to-do item 1 done

The READ_EN kernel holds in every game tried, with the user watching each one
(`voodoo-cleanroom/vcr-kmd/evidence/glidelab/aa_multigame_0930/README.md`,
`v56k_bench.py`, 1024x768, one AA config per clean boot):

| title | stack | 4x (cfg 7) | 8x (cfg 8) |
|---|---|---|---|
| Quake III 1.32c | `3dfxOGL.dll` "Mesa Glide v0.63" over our h5 Glide | 33.8 fps, looked right | 15.5 fps, looked good |
| Quake III 1.32c | our `retrogl` 0.1.76 over a game-local h5 Glide (`allours`) | 29.9 fps, looked right | - |
| Counter-Strike 1.6 | `3dfxOGL.dll` over our h5 Glide | 31.0 / 35.6 fps, looked right | - |
| Unreal Tournament 436 | GlideDrv (Glide 2), 16 bpp | 43.0 / 43.0 fps, looked right | 25.0 fps, looked good |

Every run finished its timedemo and exited by itself. Quake II already had
2x/4x/8x (below). `v56k_bench.py`'s UT99 runner now waits for the demo's own
summary before F10 (a fixed 105 s cut the 25 fps 8x demo short, twice).

**`.124` state left:** as at 19:30 below, except **AA is disarmed**: Glide cfg 5
in both keys, `Diag\SliAA` 0, `SliAALive` 0 (boot #59). Agent 1.96.1.

**To do now:** items 2-5 of the list below (item 1 is done).

### Resume point (2026-09-30 19:30) - in-game AA WORKS at 2x, 4x AND 8x; the to-do list

**The fix:** `cfgAALfbCtrl` READ_EN on the master chip pair, as both 3dfx
miniports write it. The kernel's old dos_mode.c recipe left AA LFB reads off on
every chip and every in-game AA session froze hard at a random moment. The
vendor recipe (the kernel default since `c5faa87`) set it for the
1-sample-per-chip shapes (2x, 4x) but not for 8x's 2-samples-per-chip shape -
8x froze until READ_EN reached its chips 0/1 too (0xDE3DC000 / 0xCE3DC000;
nothing else changed). The first theory, "AA LFB writes landing in Glide's
command FIFO", is **withdrawn**: the traced runs show no LFB writes in game.
Evidence and every run: `voodoo-cleanroom/vcr-kmd/evidence/glidelab/aa_vendor_0930/README.md`.

| config | result (Quake II 1280x960x32, our ICD + Glide + vcr-kmd) |
|---|---|
| 6 = 2x | **works**: 5 launches, splash + console + quit clean; user: smooth AA, looked right |
| 7 = 4x | **works**: 2 launches, clean; user: smooth AA, looked right |
| 8 = 8x | **works** (kernel with READ_EN, 16:43): 3 launches, clean; user: smooth AA, looked right |

**`.124` state left:** the READ_EN kernel is deployed (boot #57+; `deploy_box`
evidence `vcr-kmd/evidence/192.168.1.124_20260930-164243_install`); Glide is
our h5 with the level-2 AA write-lock trace (`glide3x_38a891e8.bak` = the
previous build, in both `system32` and `Quake2Complete`); ICD 0.1.80 as
`retroicd.dll` and Quake II's `retrogl.dll` (0.1.78 kept as `*_0178.bak`);
Glide cfg 8 and `SliAA` 1 are still set from the last run - **set cfg 5 /
`SliAA` 0 before leaving the box unattended**; `SliPersistAll` = 1 (diagnostic,
~9 s AA enable - delete before timing runs); NIC `FlowControl` = 2.

**To do, in the user's order:**
1. ~~**AA in more games**~~ - **done 2026-09-30 22:55** (resume point above):
   4x in Quake III (two stacks), CS 1.6 and UT99 Glide, 8x in Quake III and UT99.
2. ~~**Garbled screens BEFORE the first rendered frame**~~ - **done 2026-10-01**
   (resume point above): the ~9.6 s `SliPersistAll` = 1 enable; off, the start
   is clean.
3. ~~In-game overclock tests at 175/183 MHz~~ - **done 2026-10-01**
   (`voodoo-cleanroom/vcr-kmd/evidence/clock_oc_1001/README.md`): fill scales
   exactly with the clock (1110.7 -> 1165.2 -> 1218.2 Mpix/s); Quake III +3.8% /
   +6.4% over the steady-state stock run, Quake II 177.2 fps at 183 MHz (+1.5%,
   CPU-bound); user: CS + Quake II at 183 MHz clean, no artifacts. Clock left
   at stock (nothing is persisted).
3b. **NEW (user, 2026-10-01): every OpenGL/Glide game on `.124`, on our
   drivers, stable and tuned for the card + the 2 GHz CPU.** In progress
   (`voodoo-cleanroom/vcr-kmd/evidence/gametune_1001/`). Routing as found: the
   system ICD is ours (`OpenGLDrivers\3dfx\DLL` = `retroicd.dll` 0.1.80), and
   `system32\glide2x.dll` (AmigaMerlin, 94 KB) is a Glide2->Glide3 wrapper
   ("GlideXP", loads `glide3x.dll`), so Glide 2 titles run on our h5 Glide.
   Off our path: Carmageddon 2's staged nGlide, 3dfx MiniGL beside GLQuake /
   Quake II, RtCW's `gl\openglv5.dll`, stale game-local `glide3x.dll` copies
   left by the bench's allours lane (Quake II, Quake III), Unreal Gold and
   Deus Ex on D3DDrv. Steps: baseline sweep (`lan_sweep.py`, 49 shortcuts),
   route + tune per title (library-first, per-box launcher logic), re-sweep.
   **Done so far:** baseline 38 PASS / 11 CHECK / 0 FAIL; vsync on everywhere
   (system `FX_GLIDE_SWAPINTERVAL=1`, user's choice); **ICD 0.1.83** (2026-10-03:
   the build tag moved from `GL_RENDERER` to `GL_VERSION`, so id Tech 3 and
   Torque no longer drop to their low preset after a driver update); 14 per-box
   configs at full quality (`v56k_tune.py`, re-pinned once to the stable
   renderer string - a later ICD update no longer resets them);
   Tribes 2 1280x960x32; **Descent 3 (2026-10-02)**: OpenGL at 1280x960, the
   user's controls staged fleet-wide (pilot `sdf.plt` with the lcd1080 lane's
   4096x4096 game window, `Default_pilot`, `-pilot SDF` in Play and Join),
   `PredefDetailSetting` out of the library (a sync reset each box's own
   detail), `-framecap %FR_HZ%` per box (game timedemo: 60.2 -> 63.9 fps with
   vsync at 85 Hz; 79.0 is the ceiling with vsync off). **UE1 (2026-10-02):**
   UT 436 and Deus Ex join Unreal Gold on GlideDrv per box (UTbench: Glide 63.4
   vs OpenGL 57.0, CPU-bound), Glide refresh 85 Hz instead of the staged 60,
   board read 1024x768x16@85 SLI for all three; quit from the game's menu (an
   outside WM_CLOSE trips UE1's RenDev assertion). **Hexen II** 1280x960 on
   .124 (the 1024x768 cap was .240's ATI driver). Explorer now carries the
   vsync variable (envbcast). Deploy generation bumped 2026-10-02 23:29 (all
   boxes synced, 0 errors). **Re-sweep of the 20 tuned shortcuts: 0 FAIL,
   every game alive, the board healthy after each** (`gametune_1001/
   sweep_tuned/`); the CHECKs are close-path only. Carmageddon 2 (640x480) and
   Turok 2 (1024x768) are engine limits. Quake II's WM_CLOSE dialog is NOT the
   ICD's (an ICD build answering TRUE to a context-less swap changed nothing;
   withdrawn) - quit it from its console/menu. **lan_sweep's focus (2026-10-03):**
   the games DO get the keyboard; the sweep's own WM_CLOSE took it. A proven
   console quit now goes first (Quake II, Unreal Gold, UT 436: PASS, no dialog,
   no force - `gametune_1001/sweep_clean_quit/`). **Descent II's Win95
   registration card (2026-10-03):** the generated mount launcher sets the
   card's own `Times Bypassed` counter to 3, and `REGCARD.EXE` exits without its
   form (`gametune_1001/descent2_regcard/`; PASS on `.124` after a purge +
   GAMESYNC). **Serious Sam (2026-10-03, `gametune_1001/serioussam_preset/`):**
   Quality costs 5-6% (TSE 36.2 -> 33.9, TFE 78.7 -> 74.8 fps at 1280x960x32,
   vsync off), so both stay on Normal. The First Encounter had stopped running
   at all - its own auto-adjust chose a WS_CHILD canvas (`ogl_bExclusive=0`) and
   Glide's DirectDraw exclusive mode refuses a child window. The launchers now
   write `ogl_bExclusive=1` on a 3dfx box, and TFE's `GLSettings.lst` knows our
   ICD. TFE's demos were refused because of staged file dates (re-dated), and
   TSE's refresh line used TFE's variable name (`gap_iRefreshRate` added).
   **ICD 0.1.84** then fixed the class in the driver: Glide opens on the
   drawable's top-level window, so a child canvas works too (TFE forced to
   `ogl_bExclusive=0`: 79.1 fps). `.124` runs 0.1.84 (`be518e43`).
4. Tooling: `vcrctl fbshot` hangs under D3D exclusive. The GDI escape waits on
   the display lock; a user-mode timeout cannot help, because the thread stuck
   in win32k keeps the process alive and the agent's EXEC waits on it.
   ~~A real fix needs kernel work~~ **Done 2026-10-04 without kernel work:**
   `fbshot --probe` reads through the existing `vcrprobe.sys` and asks the
   display driver nothing. On `.124`:
   - the desktop is pixel-identical to the default path;
   - the Quake II 4-chip overlay gives the same plan;
   - under Max Payne's menu the default path printed nothing in 25 s, while
     `--probe` finished: ~120 s at normal priority, 38 s at high priority, the
     game holding the CPU.

   **Max Payne stopped responding during that session** (the user saw it
   frozen, Num Lock alive). A forced close restored the desktop. The cause is
   not established, so no D3D title goes in an unattended sweep
   (`gametune_1001/fbshot_probe/`).
   Quake II's WM_CLOSE SwapBuffers dialog: `lan_sweep` now quits it through
   its console (2026-10-03).
5. Housekeeping: ~~`push_3dfxctl.py 192.168.1.124 --deploy`~~ done 2026-10-03
   (Start Menu + desktop shortcuts; panel 2.1.2 on the share);
   ~~`_staging194`~~ deleted 2026-10-03; remove the `v56k-bench` worktree when
   the campaign ends. AA-path items (the T-buffer `!gc->sliCount` latent fix,
   the aaCtrl zero in the kernel disable): **prepared 2026-10-07** and staged,
   with the supervised procedure in that day's resume point.

### Resume point (2026-09-29 05:40) - the graphics clock set LIVE; the full-desktop sweep done (74 shortcuts); the stale 75 Hz Glide override removed

**State of `.124` (the party configuration):** vcr-kmd with the live core clock
(`bfdf2cd`, `IOCTL_VCR_CLOCK`), 3dfx Control Panel **2.1.0** (Clock tab), agent
**1.93.0**, `Diag\D3D32`=1 + `Diag\D3DBigTex`=7 still ARMED by operator decision,
the card at its **stock 166.8 MHz** with nothing re-applying a clock at logon,
desktop 1280x1024x32@85. **`FX_GLIDE_REFRESH=75` (an AmigaMerlin-panel leftover in
`Services\3dfxvs\Device0\glide`) is DELETED** - Glide opens at what the game/ICD
asks (85 at 1280x960 from our ICD; retro-agent-69 measured every Glide open at 75
before). The agent watchdog's console now starts minimized.

**The clock (details: `voodoo-cleanroom/vcr-kmd/README.md` "The graphics clock,
live"):** set live on the master chip, carried to chips 1-3 at every SLI enable
(they sit at their reset word 0x0C01 until a game asks for SLI). Glide fill,
640x480, 4-chip SLI: **1110.7 Mpix/s stock, 997.1 at 149.7 MHz, 1110.7 again** -
0.8977 = the clock ratio - and after that run all four chips read the new word.
The panel's Clock tab: 133-200 MHz, overclocks put back unless kept (15 s),
opt-in re-apply at logon only after a clean shutdown (Windows' `ShutdownTime`
stamp must move) - verified across a real safe-reboot.

**Sweep** (`lan_sweep.py`, every desktop shortcut the way a person starts it;
part 1 00:00-00:19 stopped when a person used the box, part 2 04:19-05:32:
`voodoo-cleanroom/vcr-kmd/evidence/lan_20260929_sweep/`). Part 2: **53 titles, 39
PASS, 14 CHECK, 0 FAIL, board and agent healthy throughout.** Every priority title
renders: Quake (GLQuake + software), Quake II + GZ/Reckoning/CTF, Quake III (ioq3,
retail 1.32c, Team Arena), RTCW SP + MP, SoF, SoF2 SP + MP, UT99 (436 client - it
joins the 469e server), Red Alert 2 + Yuri's Revenge (menus render), Turok 2 (the
launcher; MP verified 09-28). The CHECKs, by kind:

| kind | titles | what it is |
|---|---|---|
| rendered, then force-closed (not focused / ignores WM_CLOSE) | Yuri's Revenge, SiN software, SoF2 MP, Thief Gold, Thief II, Unreal Gold | the sweep's close path, not the game |
| the title's own launcher dialog | Max Payne v1.05, Shogo "via launcher" | waits for a click (the direct Shogo shortcut PASSES) |
| disc / copy protection | System Shock 2 (SafeDisc v1), Serious Sam TFE + TSE (CD check) | **DAEMON Tools 3.47 installed on `.124` 2026-09-29** (click-through, safe-reboot; d347prt RUNNING, virtual drive D:, a System Shock 2 test mount read back `SYSTEMSHOCK2`). Jedi Academy through its launcher after that: disc `JEDIACAD_1` mounted, menu fullscreen 1280x960 4-chip SLI (`vcr-kmd/evidence/lan_20260929_sweep/jediacademy_daemontools_fbshot.png`). **All re-run 2026-09-29 13:35-13:55 after the breaker trip, each through its own staged launcher, fullscreen:** System Shock 2 (SafeDisc v1, disc SYSTEMSHOCK2, menu 640x480, quit via its menu), Max Payne (SafeDisc 2.51, 1280x960 on our D3D HAL; menu takes no synthetic input - WM_CLOSE exits it; `vcrctl fbshot` never finishes under its D3D exclusive mode, SCREENSHOT works), Serious Sam TFE + TSE (4-chip SLI 1280x960; TSE's logo says 'The First Encounter' because the RETAIL disc's SE1_00.gro carries TFE's menu logo - staged file byte-identical to the disc). Evidence `vcr-kmd/evidence/lan_20260929_sweep/*_dt_*`; compat DB updated |
| SoF2 "No AGP memory detected" | SoF2 SP | **FIXED in the library and verified on `.124`**: SoF2.exe asks DirectDraw for AGP memory BEFORE it reads any config, so a `seta` in `base/autoexec.cfg` changed nothing (tried, removed); `+set sys_agpmemchecked 1` in the launcher spec's GAMEARGS skips it. Through the launcher after GAMESYNC: no AGP box, the disc mounted, one first-run "New Video card detected" notice (shown until the game's config is saved by a normal exit), the menu at 1152x864@85 (`evidence/lan_20260929_sweep/sof2_menu_fbshot.png`). SoF2 does not exit on WM_CLOSE - quit from its menu |
| Rainbow Six "RAINBOW SIX ERROR" | Rainbow Six | the known cost of the armed D3D switches |
| black frame at 640x480 | Red Faction | **the SCANNED-OUT frame is black too** (`vcrctl fbshot`, desktop layer at 640x480x16@85, extrema 0/0 after 40 s; `evidence/lan_20260929_sweep/redfaction_fbshot.png`) - not a capture artifact: the game draws nothing visible through our D3D HAL. No dialog, no crash; it ignores WM_CLOSE (force-closed, desktop restored). A D3D-HAL investigation, not a party title |

Also open from part 1: Descent II Win95 engine "started no process" - run directly,
`DESCENTW.EXE` exits within 3 s with no window, no dialog and no Dr. Watson entry
(the default "Descent II" shortcut, d2x-rebirth, renders at 1280x960), Blue
Shift (SecuROM), BF1942 SP (SafeDisc 2.80), AvP (pre-existing). Quake II closed by
WM_CLOSE shows "GLimp_EndFrame() - SwapBuffers() failed!" - not the ICD's failure
(2026-10-03: an ICD that answers TRUE to a context-less swap changed nothing and
never saw the call; the swap fails before the driver, likely on the window the
WM_CLOSE destroyed) - quit from the console/menu is clean.

**Open:** (the SafeDisc/CD-check titles are done - all four pass under DAEMON Tools, 2026-09-29); Red Faction's
black frame; Descent II Win95; Halo keys for `.145`/`.240`/`.123`/`.195` when on;
GAMESYNC/GAMERES churn; the `.124` <-> NAS link speed; Halo's slow Bink path.

### Resume point (2026-09-29 00:00) - Halo + Thief II D3D9 on the armed configuration; agent 1.91.0; full-desktop sweep running

**State (the party configuration):** vcr-kmd `integ-vcrkmd` build with **`Diag\D3D32`=1
and `Diag\D3DBigTex`=7 ARMED BY OPERATOR DECISION** ("keep armed for Halo"; Rainbow Six
fails with them), ICD 0.1.78, our h5 Glide 38a891e8, **agent 1.91.0**, desktop
1280x1024x32@85. Evidence: `scripts/benchmarks/results/v56k_lan_192.168.1.124/`
(`day/fbshots/halo_*`, `thief2_*`; `sweep_armed/`; `crash_avp/`).

| title | result |
|---|---|
| Halo 1.10 | **PASS to the textured main menu from the LIBRARY tree** (purged + GAMESYNC, 119 files / 1,496,651,991 B), fullscreen 1280x960, no dialog; desktop shortcut created by agent 1.90.2 from the published override; the box's own key (`fleet-gamekey-halo-pc-8`) re-applied by the launcher after every sync; `-novideo` where vcr-kmd runs (the Bink intros took 13+ min); exits clean on WM_CLOSE. **Gameplay needs a person** (the menu ignores synthetic input) |
| Thief II | **PASS in mission at 1280x960x32 through NewDark's Direct3D 9 display** (was DX6 at 640x480); the library launcher keeps `cam_ext.cfg` where the switches are armed; quit through its menu (ignores WM_CLOSE in mission) |
| Aliens vs Predator | **CHECK, pre-existing** (same before arming, 02:26 sweep): the mode goes to 640x480 but the game's window never shows - the desktop, garbled - and it has to be force-closed. Its unfocused window is what let the 23:21 sweep's ALT+F4 reach the desktop |
| Battlefield 1942 SP | "Cannot locate the CD-ROM" - the known SafeDisc 2.80 wall; the LAN launchers are the path |

**Landed tonight:** agent 1.90.2 (shortcut gate honours the published verdict), 1.91.0
(UIKEY refuses ALT+F4 to the shell / keys into the shut-down dialog; WINLIST
`foreground` + per-window `pid`; the 4294967-second console log flood); gamegate
operator overrides; Halo per-box keys that survive GAMESYNC; Halo `-novideo` and Thief
II D3D9 launchers; `lan_sweep.py` types only into the game's own focused window.

**Why .124 restarted at 23:24:** the sweep's ALT+F4 reached the desktop ("Shut Down
Windows") and its console-quit RETURN confirmed it - EventLog 6006, no bugcheck. The
only minidump on the box has `3dfxvs.dll` on its stack: an OLD vintage-driver crash,
dated 2003 because the RTC resets. Check the module list before blaming a dump.

**Open:** full-desktop sweep of the armed configuration (running - results below when
done); agent 1.91.1 (refuse close/break keys into the agent's own console - ready,
released after the sweep); Halo keys for `.145`, `.240`, `.123`, `.195` when they are
powered on (`assign_keys.py --map`); GAMESYNC <-> GAMERES rewrite 22 files / 36 values on
every `.124` sync; `.124` <-> NAS 0.55-0.83 MB/s with zero NIC errors (physical path);
AvP on vcr-kmd; Halo's slow Bink path; SoF2 on `.110` unverified (box off).

### Resume point (2026-09-28 13:10) - the requested titles on the all-ours stack; four fixes landed; Halo in progress

**State (2026-09-29 12:35, verified by `3dfxctl /report`):** 4-chip SLI (`SSTH3_SLI_AA_CONFIGURATION`=5),
ICD 0.1.78, our h5 Glide 38a891e8, vcr-kmd = the live-clock build (clock stock 0xE721 on all four chips),
`D3D32`=1/`D3DBigTex`=7 still armed for Halo (user's call), agent 1.93.3. **3dfx Control Panel 2.1.0** at
`C:\RETRO_AGENT\3dfxctl.exe` with Start Menu + desktop shortcuts; agent 1.93.3 re-places and claims the
desktop one at every GAMESYNC (two consecutive syncs: present, 0 shortcut changes).

**State:** vcr-kmd = the `integ-vcrkmd` build (master + D3DBigTex/DdHeapFloor/fbshot
integration, all new switches default OFF, EXIT fix, vcrdd.dll version 6.14.1.1),
**`Diag\D3D32`=1 and `Diag\D3DBigTex`=7 ARMED for the Halo test - disarm and reboot
before the party**, GoodBoots 35. ICD **0.1.78** (system + Q2/Q3/RtCW game-local;
0.1.76 kept as `*.0176`), our h5 Glide 38a891e8. Evidence:
`scripts/benchmarks/results/v56k_lan_192.168.1.124/day/` (runs + `fbshots/`).

| title | result |
|---|---|
| Soldier of Fortune II MP | PASS soak + 6-map cycle on the fleet server; "very dark" = the engine's `r_overBrightBits 0` default - staged `base\mp\autoexec.cfg` now overbright 1 + picmip 0, redeployed to .124 and .110; luma 47 -> 65. Its startup "0 overbright bits" line is printed before the value is computed |
| Jedi Academy MP | PASS: server-side ClientBegin -> clean disconnect (4.5 min) + 6-map cycle; disc mounts through WinCDEmu (the "needs DAEMON Tools" was a harness quoting bug); GDI gamma now reaches the card |
| Carmageddon 2 | PASS in a race (Glide via the translator, fbshot of the 4-chip overlay) |
| Deathmatch Classic | crashed on 0.1.76 (glapi stub for glPNTrianglesiATI) - **ICD 0.1.78 fixes it**; renders dmc_dm2 1280x960 |
| Team Fortress Classic | renders 2fort 1280x960 |
| Unreal Gold | PASS at 1024x768 (library launcher now picks an exact 4:3 Glide 2 mode); **multiplayer** PASS after the fleet server was replaced by a 226 server (the library client is 226; the 227k server refused it) |
| Jedi Knight DF2 | Direct3D crashed in D3DIM - **vcr-kmd DP2 D3DOP_EXIT fix**; now plays 1280x960x16 D3D, clean quit |
| Mysteries of the Sith | PASS in D3D 1280x960 (7,014 DP2, 342k tris, 0 unparsed), clean quit |
| Halo | tree hand-deployed (gate refuses the GPU); big textures/DXT/A8R8G8B8 verified on silicon by d3dprobe; Halo stops at its own FATAL "video driver known to have serious issues" - trigger under analysis |

**Found and fixed:** vcr-kmd GDI gamma (DrvIcmSetDeviceGammaRamp); ICD 0.1.77 (3DFX
gamma Get never zeros) and 0.1.78 (no synthesized GL stubs); vcr-kmd DP2 EXIT;
Unreal Gold launcher 4:3 Glide mode; 226 Unreal Gold server; lan_check (JA/DMC/TFC,
server-side join proof, Dr. Watson settle). **Open:** Halo's InvalidDriver check;
`.124` <-> NAS SMB runs at 0.5-0.8 MB/s while .124 <-> host (11 MB/s) and .110 <-> NAS
(9.6 MB/s) are fine - physical path to check; SoF2 ignores WM_CLOSE (quit via menu);
disarm D3D32/D3DBigTex.

### Resume point (2026-09-28 07:30) - the night's LAN-party checks on `.124`; box left on the known-good state

**State:** vcr-kmd from master, `Diag\D3D32` ABSENT (armed for one boot, verified,
disarmed), BootAttempts 0 / GoodBoots 31, desktop 1280x1024x32@85, our h5 Glide,
ICD 0.1.76, `HKLM\Software\RetroAgent\GlideRender` = 1 (new: the V5 drives the
screen). Evidence: `voodoo-cleanroom/vcr-kmd/evidence/lan_20260928/night/`,
`.../silicon/d3d32_step16/`, `scripts/3dfx/3dfxctl/evidence/20260928/`.

| check | result |
|---|---|
| Quake III MP soak (fleet server) | PASS 20 min, 8 engine shots; server never rotated |
| Quake III map cycle | PASS 12 loads; a revisited map photographs identical |
| CS 1.6 MP soak v2 (fleet server) | PASS 30 min, **4 maps** (the v1 soak's "PASS" was a harness fault - fixed) |
| UT99 436 MP soak (fleet UT server) | PASS 30 min, **4 map changes**, clean exit |
| Quake II MP soak | PASS 30 min (q2dm1, no rotation) |
| RtCW MP soak / map cycle | PASS 20 min / 12 loads, in game on mp_village |
| Quake (GLQuake) soak | renders; the harness could not quit it (Quake's quit menu - fixed) |
| SoF | menus render at 1280x960; **no level loads on any fleet box** (WON CD check, single player too - library, not driver) |
| Quake / Hexen II "- 3dfx Voodoo" | FIXED in the library: a VSA-100 runs the main launcher (Enum\PCI prefix match) |
| Unreal Gold | GlideRender=1 -> GlideDrv opens Glide 2.70 (translator) then HANGS in its second open; open |
| Desktop sweep, 36 launches one boot | board healthy after every one; agent never died |
| 32 bpp Direct3D (step 16) | verified on silicon (d3dprobe 40/40, 42/42); default stays off (see vcr-kmd README) |
| 3dfx Control Panel | 2D rows showed OFF while ON - fixed, deployed, Apply-without-reboot verified |
| `vcrctl fbshot` (new) | desktop layer verified (matches GDI); Warcraft II menu seen where GDI is black; overlay (Glide) decode **fixed offline, not yet on the card** (branch of 2026-09-28 09:00): memBase1 above lfbMemoryConfig's begin page is a linear tile aperture that merges the SLI bands - inverting the old read on the saved PNG gives the Quake III main menu; 8 bpp CLUT via a read-only miniport kind (the greyscale was reg_op's AllowPoke gate, not exclusive mode) |

**Open, in order:** Unreal Gold's Glide re-open hang (translator + our glide3x);
Rainbow Six with D3D32 on a clean desktop; Thief II NewDark (D3D9);
UT2004 (HAL texture limit 256 -> 2048, FOURCC); Descent DOSBox ddraw at 640x400
scans out black; fbshot's overlay/SLI decode (fixed offline - verify on the card); the host address (.196 vs .132);
AA and the P1120 branch with the user.

### Resume point (2026-09-28 03:00) - LAN-party pass: the priority titles run on the all-ours stack; AA untouched (user away)

**State of `.124` (V5 6000, 256 MB mode, HP P1120):** vcr-kmd from master
(2D patterns/lines on by default, standard modes listed first), our guarded h5
Glide in `system32\glide3x.dll` (md5 38a891e8; AmigaMerlin's kept as
`glide3x_am31.dll`), MesaFX ICD **0.1.76** as the system ICD and as the
game-local `retrogl.dll` in Q2/Q3/RtCW, the 3dfx Control Panel 2.0
(`C:\RETRO_AGENT\3dfxctl.exe`, Start Menu). Glide's settings key on this box is
`Services\3dfxvs\Device0\glide` (cfg 5, FX_GLIDE_REFRESH 75).

**LAN check** (`scripts/benchmarks/lan_check.py`, each title as its desktop
shortcut runs it; evidence `voodoo-cleanroom/vcr-kmd/evidence/lan_20260928`):
| title | path | result |
|---|---|---|
| Quake III | ioquake3 -> system ICD, 1280x960x32 | timedemo 84.7, MP soak on the fleet server |
| Quake II | quake2 gl_driver opengl32, 1280x960 | timedemo 138.5, MP soak |
| CS 1.6 | hl.exe -gl -> system ICD | timedemo 93.1, MP soak (server: entered the game) |
| RtCW MP | WolfMP retrogl 0.1.76, 1152x864@75 | MP soak (spectator in game) |
| UT99 436 | OpenGLDrv -> ICD, 1280x960x16 | startup 220 s -> 5.9 s with 0.1.76; MP soak (DM-Deck16][) |
| Quake (GLQuake) | system ICD, 1280x960x32 | after the mode-order fix: renders, MP soak on NetQuake |
| Quake - 3dfx Voodoo | 3dfx MiniGL (Q2 3.20 build) | the MiniGL cannot drive a VSA-100 (wglCreateContext fails before grSstWinOpen; the Glide 2 path under it works: glide2probe). **Library fix 03:10**: on an NT box with PCI 121A:0009 the launcher runs `Play Quake.bat` (same for Hexen II's Voodoo shortcut); on-box test queued in the night batch |
| SoF | ref_gl, 1280x960x32 | menu renders; F11 crash fixed in the library (`user\scrnshot`) |
| Red Alert 2 | aqrit ddraw wrapper | main menu renders; skirmish not driven |
| Turok 2 MP | T2-Glide3, 640x480x16, 4 chips | hosted LAN game runs; SP needs a CD image the fleet lacks |
| Carmageddon 2 | Glide (translator) | fixed: the whole nGlide set moves aside; Glide opens on 4 chips |

**Against AmigaMerlin, same demos, 1280x960x32:** Quake III 84.7 vs 75.1-78.5,
Quake II 138.5 vs 84.7, CS 1.6 93.1 vs 52.7-54.5 (`v56k_titles` rows).

The rest of the desktop is in `lan_sweep.py`'s run (scripts/benchmarks/results,
gitignored). Next: finish the sweep's follow-ups, the Voodoo-Quake MiniGL, the
host address (the fleet's "Join" launchers point at .132; the host is .196),
then AA with the user at the box (arms in master: SliAAFifoGate first).

### Resume point (2026-09-27 17:00) - follow-ups and engine text landed; the account's weekly limit is spent

Since 07:30, all on master, none on silicon:
- **Follow-ups** (`f146917`..`231d8ee`): flip counters of a same-mode DirectDraw
  session are logged once at DestroyDDLocal (verified on 86Box: 60 / 601, each in
  its own process); `VcrDdRoom` returns at once after a 2D give-up (it spun a
  SPIN_CAP per triangle); `d3dprobe_run --noz`; glidelab `--aa-lfb-read
  --i-am-at-the-box` and `--maplog`; the 86Box `fast_frames` are a guest-clock
  artefact, not early completion; CLAUDE.md: `REGDELETE` deletes a KEY.
- **Engine text** (`e7ff9ee`): DrvTextOut by monochrome expansion, 0 bad on the
  bed, but slower there than the software path, so OPT-IN: `Diag\Accel2DText = 1`
  (read at the next mode change). Evidence `vcr-kmd/evidence/86box_v3/2d_*`.
- **Not done:** 2D patterns and lines (the track never started); why XP's own
  driver draws text 2.4x faster on the bed (suspect: a command FIFO instead of
  PCI FIFO writes).

Add to the supervised checklist below, after the step-16 regression:
- **Text on silicon:** gdilab `--tests base,text,bench` at the desktop mode with
  `Accel2DText` absent, then `REGWRITE ... Diag Accel2DText REG_DWORD 1`, one
  paced mode change, the same run; compare glyphs/s. Keep it only if it beats the
  software path; remove the value with `EXEC reg delete "<Diag key>" /v
  Accel2DText /f` (never REGDELETE - it would erase the whole Diag key).

### Resume point (2026-09-27 07:30) — the AA safety net, the 32 bpp D3D hardening and the flip work are built, reviewed and 86Box-verified; nothing has touched silicon; the supervised checklist

**Where the code is - NOT on master, NOT pushed:**
- retro-agent branch `worktree-vk-int` (`.claude/worktrees/vk-int`): the four
  tracks merged (SLI/AA safety net, D3D32 hardening, flip, glidelab tracing),
  `5e4ca36` integration fix, `a3b71de` 86Box verification, `a381451` docs.
- Glide fork `voodoo-cleanroom/build/retro3dfx-glide`, branch
  `glide-devel-sezero`, **ahead 4 of origin**: `0b21976` (AA-TRACE),
  `631221b` + `7736039` (SLIAA-GUARD), `e767d89` (review fixes).
- `retro-3dfx` branch `worktree-vk-findings` (`.worktrees/vk-findings`,
  `e6b6ad6`): four FINDINGS entries for 2026-09-27.
- What each switch does and how to arm it: `voodoo-cleanroom/vcr-kmd/README.md`
  ("Diag switches", and Status: AA safety net, 32 bpp, flip completion, the
  86Box integration build). 86Box evidence:
  `vcr-kmd/evidence/86box_v3/int_20260927/`.

**Critic plan, steps 1-14** (the 2026-09-27 critic plan; the numbers are the
ones the supervised steps below continue):

| step | what | status |
|---|---|---|
| 1 | commit the AA evidence that lived only in the transcript; correct the AA table | **done offline**, on master (`93fed90`, `2442117`, `2587bd3`) |
| 2 | unbreak the shared Glide clone and the suite; harden the trace | **done offline** (fork `0b21976` + `e767d89`); the fork push is **pending** |
| 3 | recover the four orphaned `.143` compat screenshots | **done** (`~/lan-proof/box143/`; `test_compat_evidence_survives.py` passes) |
| 4 | guard `5be6a59` (32 bpp D3D) before any deploy | **done offline** (`4a9793b` + `46eef4c` + `967b4aa`; `Diag\D3D32` and `Diag\Reset3D` default off) |
| 5 | 86Box: the 32 bpp refusals, D24S8 at 16 bpp, 16 bpp no-regression | **done on 86Box**: every 32 bpp and 16 bpp + D24S8 device is refused by the D3D8 runtime from the caps, before the driver; the HAL's CanCreateSurface guard (511/11) is reachable only the DirectDraw 7 way (`ddlab zsurf`: 24- and 32-bit Z refused), so step 5's "refused by CanCreateSurface" holds for DirectDraw 7 / D3D7 applications only. 16 bpp: gdilab 0 bad, blt -1.7 % (in the spread), d3dprobe 42/0 and 40/0 |
| 6 | flip offline: `vcr_flip.h`, counters, GetScanLine, ddlab per-frame stats; NOT the scanline proposal | **done offline** (`e961bae` + `c664ce8` + `3526483`) |
| 7 | flip on 86Box, 16 and 32 bpp, both orders | **done on 86Box**: no half rate (58.7-64.0 flips/s at 60.35 Hz, 89-96 % by retrace). The `FlipDeadline` 0.889x/0.95x A/B cannot be shown there (~3 ms of emulator overhead per frame) - it moves to step 16 |
| 8 | housekeeping: the PXE pipeline fix + the host outage entry | host-issues-log entry **done** (`097b1f7`); the PXE DevicePath fix **not done** (`run_all.sh` still fails on it) |
| 9 | kernel safety net | **done offline** (`412b03c` + `5fa2741`) |
| 10 | Glide guards | **done offline** (fork `631221b` + `7736039` + `e767d89`, not pushed) |
| 11 | trace coverage + `glidelab --trace` | **done offline** (fork `0b21976` + `e767d89`; retro-agent `b811d37` + `c2bde54`) |
| 12 | flag-gated vendor recipe + read-back | **done offline** (`cebdf4f`, `eafe810`, `5fa2741`; the read-back has its own switch, `Diag\SliAAReadback`) |
| 13 | `vcrctl sliaa` + the refusals on 86Box | **done on 86Box**: the tool's gates, then EDENIED -4 (`SliAA` absent) and EINVAL -1 (`SliAA` = 1: one chip); zero SLI register writes in every run; `sliaa off` from a separate process clears a stale owner (`5e4ca36`) |
| 14 | research the 3dfx Tools route | **done offline** (§4.1) |

**Deploy dependency - read before ANY deploy to `.124`:**
1. **The kernel's AA refusal protects `.124` only together with the
   SLIAA-GUARD `glide3x.dll`.** A Glide built from origin (`d161bd4`) ignores
   the kernel's FAIL and opens its multi-chip AA layout anyway; the SLI
   request comes after HWCSETEXCLUSIVE and the escapes after it are
   unchecked, so nothing in the kernel can stop that open.
2. **Push the fork first** (`glide-devel-sezero`, the four commits above),
   then rebuild with an **explicit workdir**: `bash
   voodoo-cleanroom/build-stack.sh
   /home/voidsstr/development/retro-agent/voodoo-cleanroom/build`. Without it
   the script clones origin and builds a Glide with none of the guards.
3. Land `worktree-vk-int` on master before its `vcr-kmd` build goes to the
   box, and identify the build by file md5 and the recorder's DRIVER_ENTRY
   struct size (0x1388): `vcrctl info` says `build 1` for every build.
4. On the box: the md5 of `C:\Games\Quake2Complete\glide3x.dll` (what glidelab
   loads) must be the new build's, and `glidelab_run`'s plan line must say
   `SLIAA-GUARD yes`. glidelab refuses an AA open on an unguarded Glide
   (rc 13), but a game does not. Until then, confirm the Glide AA
   configuration is 0/2/5 before any Glide app runs.

**Supervised checklist - steps 15-20, with the user at the box.** LICSTATUS
first; `safe-reboot.py` only; one config per CLEAN boot; every mode switch
paced by `vcr_pace`. The `Diag` switches live in
`HKLM\SYSTEM\CurrentControlSet\Services\vcrmp\Diag`: arm with
`REGWRITE HKLM SYSTEM\CurrentControlSet\Services\vcrmp\Diag <name> REG_DWORD 1`
and REGREAD it back; disarm with 0 or `EXEC reg delete
"HKLM\SYSTEM\CurrentControlSet\Services\vcrmp\Diag" /v <name> /f` (the agent's
REGDELETE deletes keys - never point it at `Diag`). `Sli*` act on the next
request; `D3D32`, `Reset3D`, `AllowPoke` at the next boot; `FlipDeadline` at
the next mode set.

15. **First contact, read-only - no Glide, no mode switch.** The boot #18
    read-back itself was done at 00:15 (`93fed90`). Repeat the read-only part,
    because the box may have been used since:
    - `glidelab_run.py 192.168.1.124 fill --collect`: it reads every place
      `SSTH3_SLI_AA_CONFIGURATION` can be (the display class key AND
      `Services\3dfxvs|banshee\Device0\glide`, which is the one our Glide
      reads). If it banners **AA CONFIGURATION ARMED**, run `--collect
      --restore-cfg 5` before any Glide app.
    - `REGREAD` `Services\vcrmp\Diag`: `SliAA`, `SliPersistAll`,
      `SliAAVendorRecipe`, `SliAAReadback`, `D3D32`, `Reset3D` and
      `FlipDeadline` absent or 0.
    - `vcrphases.py 192.168.1.124 --prev`, and `xpminidump` over
      `C:\WINDOWS\Minidump`. Commit what comes back.
16. **Non-AA silicon: deploy, regression, 32 bpp D3D, flip.** No SLI/AA
    config other than 0/2/5. Stop at the first event 512 a=9.
    - Deploy (the dependency above), rollback copy kept. Every `Diag` switch
      absent for the regression boot. Set `RETRO_GLIDE_MAPLOG` for the Glide
      runs and look for `master reset skipped` and `SLI/AA disable escape NOT
      sent`.
    - Regression: glidelab cfg 0/2/5 fill + bands (1124.6 Mpix/s ±1 %, 0 bad
      band lines), Quake II cfg 5 (~173 fps), ddlab and d3dprobe at 16 bpp (D3D
      40/40). Read every 513 what 1 (ContextCreate) line and record whether a
      target or a Z lands at video-memory offset 0 (the heap starts there);
      the 16 bpp runs must pass either way.
    - Flip: `ddlab_run.py 192.168.1.124 flip --res 800x600 --bpp 16|32
      --frames 60|600`, 16 then 32 and the reverse, reading 511/12-13 after
      each (a session in the desktop's own mode logs them only at the next mode
      change - force one paced switch). Healthy, and the half-rate question
      answered: done-by-retrace ≈ frames and `flips_s_first_last` ≈ the
      refresh; `fast_frames` near 0 (86Box ran 2-3 % over the refresh with
      22-29 fast frames per 600). Then the deadline A/B: first check ddlab's `vblank_hz` against
      `refresh_mhz`/1000 (well under 1 %); `--work-us` ≈ 1.05 frames (12353 us
      at 85 Hz); `FlipDeadline` absent vs 1 (picked up at the next mode set,
      which ddlab's own switch provides). Expect ~0.889x vs ~0.95x of the
      refresh. Disarm and read it back absent.
    - 32 bpp D3D, its own boot: `D3D32` = 1, plus `Reset3D` = 1 if Glide runs
      earlier in that boot; confirm 513 what 16 in the recorder. `d3dprobe
      caps` (expect `hal_fullscreen.X8R8G8B8` = 1, `zmatch` X8R8G8B8 with
      D24X8/D24S8 = match, R5G6B5 with D16 = format available and match);
      fullscreen 640x480x32 clear without Z (`d3dprobe_run.py ... --tests
      "clear --noz"` - the runner has no `--noz` flag yet), then with Z, flat +
      ztest, the full list, perf, windowed last; and a 16 bpp fullscreen run
      from the 32 bpp desktop with `D3D32` = 1. On any failure pull the
      recorder: 513/12, 513/15, 513/17, 511/11.
    - `Reset3D` = 1: after a clean Glide cfg 0 session the recorder must show
      604 a=3 c=1; c=2 (chip not idle) or c=3 (Glide's command FIFO still on)
      at release - stop and pull the recorder. A KILLED Glide client needs a
      cold boot before any 32 bpp D3D step (`Reset3D` does not run for it).
    - The unproven 16 bpp stencil premise: a 32 bpp OpenGL session with stencil
      on (`Reset3D` = 0), exit it cleanly, then `d3dprobe render --full --bpp
      16`. A failure where it passed from a cold boot means the chip honours a
      stale stencil enable at 16 bpp; the remedy is `Reset3D` or a D3D-only
      stencil clear behind its own switch, not a change to the default.
    - Disarm `D3D32` and `Reset3D` afterwards.
17. **Step A - the refusals on silicon.** `SliAA` absent, the SLIAA-GUARD Glide
    deployed. ONE `glidelab_run.py 192.168.1.124 fill --res 1024x768 --refresh
    60 --cfg 1 --trace 1`. Expect glidelab's RESULT error "grSstWinOpen not
    made": our Glide refuses cfg 1 on 4 chips before any buffer or mode set, so
    no escape and no HWC_SLIAA phase. The agent PINGs afterwards. Optional, on
    its own clean boot: a shape Glide does send (cfg 7) with `SliAA` absent
    proves the kernel's refusal and the give-back - PhaseLog `SLI_STEP REFUSED
    AA_OFF` and no `SET_BEGIN`; the trace `open REFUSED after the mode set -
    giving the display back`, a ~3 s hold, `release: HWCRLSEXCLUSIVE`; then
    `vcrctl info` shows no exclusive owner, and 2D and the pointer are back.
18. **Step B - kernel state alone** (moderate risk), cfg 3 then cfg 7, each on
    its own clean boot: arm `SliAA` = 1, `SliPersistAll` = 1 (the last phase
    names the write if it wedges - and the screen shows a garbled grid for the
    ~10 s of every enable while it is set, 2026-10-01) and `SliAAReadback` = 1 for that boot only.
    `vcrctl sliaa 4 1 1 0 1 8 16 <tileMark> 0 <depthlo> <depthhi>
    --i-am-at-the-box` (cfg 3) / `vcrctl sliaa 4 0 1 1 1 ...` (cfg 7). The tool
    refuses AA on a desktop not in 2x mode unless `--force-desktop-pll`. Read
    config space only: `vcrphases.py 192.168.1.124` decodes `Diag\SliAAState`
    (each chip's 0x40, 0x48, 0x80-0x94, 0xAC), `vcrctl pci` for the bridge
    (0x04, 0x1c, 0x3c, 0xC4). Hold 5 s, `vcrctl sliaa off`, read again,
    disarm. Accept: the values match `k_aa_tables` in
    `tests/native/test_vcr_kmd_sli.c` (the dos_mode.c arm; the old kernel's
    cfg 1 state is `k_cfg1_sent_old`), and the box survives, or PhaseLog names
    the last write. The vendor arm (`SliAAVendorRecipe` = 1, the REAL tileMark
    or MEMINFO refuses it) is a further clean boot.
19. **Step C - de-confound cfg 7** (high risk; expect a power cycle). A CLEAN
    boot where cfg 7 is the first Glide app. `SliAA` = 1, `SliPersistAll` = 1
    (garbled screen during each ~10 s enable - expected);
    `SliAAReadback` and `SliAAVendorRecipe` ABSENT, so cfg 7's register writes
    are the ones that ran on 2026-09-26 (only SET_DONE's persisted value
    changes). Check the plan line says `SLIAA-GUARD yes, AA-TRACE yes`, then
    `glidelab_run.py 192.168.1.124 fill --res 1024x768 --refresh 60 --cfg 7
    --trace 2`. The trace must show `splash: plugin load SKIPPED
    (FX_GLIDE_NO_PLUGIN=1)` and `cfg dumps OFF` (no `--trace-cfg`). Pass: the
    16:25 wedge was an artefact of the cfg 3 session; update this plan. Wedge:
    power cycle, then `glidelab_run.py 192.168.1.124 fill --collect` (step log +
    trace; the last line of `<mode>.log.trace` is the step), `--collect
    --restore-cfg 5` if it banners an armed value, and `vcrphases.py --prev`.
    Disarm `SliAA`.
20. **Step D - the cfg 3 read-back**, one variable per clean boot. (a) Guard
    on: `glidelab_run.py ... bands --cfg 3` must end "grLfbReadRegion refused",
    not a wedge. (b) The opt-in read, `RETRO_GLIDE_AA_LFB_READ=1` in glidelab's
    process environment (glidelab and glidelab_run have no flag for it yet),
    with SLI READ_EN cleared on chips 1-3 (not built). (c) The vendor recipe,
    `SliAAVendorRecipe` = 1 with the opt-in read. Traced `bands` flushes every
    scanline (768 at 1024x768): raise `--timeout` above 180 s. Optional
    afterwards: a vendor AA golden through the 3dfx Tools route (§4.1), and our
    Glide's cfg 3 fill over AmigaMerlin's kernel.

### Resume point (2026-09-27 00:30) — AA post-mortem read back; the AA safety net is being built; AA stays supervised-only

Path key for this section: kernel = `voodoo-cleanroom/vcr-kmd/`; Glide = the
h5 fork (`retro3dfx-glide/glide3x/h5`), line numbers at fork HEAD `d161bd4`;
vendor = `retro-3dfx/3dfx Driver Code/H5/W2K/Src/Video/Miniport/H5/` (read
for guidance only, nothing copied).

**What the read-back settled** (read-only, 2026-09-27 00:15:
`vcr-kmd/evidence/glidelab/postmortem_20260927/README.md`). `.124` had booted
once since the cfg 1 wedge, so the miniport's `Prev*` history still held
boot #18 - the cfg 1 run:
- `HWC_SLIAA a=4 b=0x102` - **4 chips**, SLI off, AA on, analog
  (b = sliEn | aaEn<<1 | sampleHigh<<4 | analog<<8, `miniport/vcrmp_multi.c:239-241`).
  Not a 1-chip request.
- `SET_BEGIN` 115.750 s -> `CLOCK_6K` -> slave `INIT_BEGIN` x3 -> mode-index
  writes -> `PCIINIT0` x4 -> **`SET_DONE` at 116.328 s, then nothing**. No
  `SLICTRL` steps.
- glidelab's flushed step log ends `step: grSstWinOpen 1024x768 60Hz origin
  upper` with no `-> context` line: the box froze **inside Glide's open, after
  the kernel reported SET_DONE**.
- Armed state at read-back: `Services\3dfxvs\Device0\glide`
  `SSTH3_SLI_AA_CONFIGURATION = 5`, so an unattended Glide app opens at cfg 5
  (SLI, no AA). No minidump from any wedge: hard freezes, not bugchecks.
- NOT settled: the kernel's warn mask (W_NOMUX). The persisted `SET_DONE`
  phase drops the value (`k_log`, `vcrmp_multi.c:86-95`) and the NOMUX step is
  not in the persisted set (`:79-84`). Safety-net item 3 below fixes that.

**cfg 1 is a malformed request - code-proven (hypothesis 1).** Glide lays out
samples for 4 chips (`glide3/src/gsst.c:1535`, the sample switch at
`1737-1767`, `enableSecondaryBuffer=FALSE` at `1839`), applies
`forceSingleChip` only afterwards (`2125-2128`), then sends
`dwChips = pciInfo.numChips = 4` with sliEn 0, aaEn 1, sampleHigh 0, analog 1
(`minihwc/minihwc.c:4927-4962`, analog forced at `4711-4713`). The kernel has
no video-mux branch for that tuple (`miniport/vcrmp_sli.c:836-839` returns
W_NOMUX), but by then it has written snoop, swap, pciInit0 and AA LFB control
to all four chips, and the escape reports a warning as success
(`display/vcrdd_escape.c:154`). The vendor miniport only logs the case
(`SLIAA.C:3371-3373`), and the vendor display driver never sends it: on a
4-chip board it rewrites cfg 1-4 to 0 (§4.1). AmigaMerlin's kernel wedged on
the same request (resume point 2026-09-26 03:40). The freeze mechanism is
unknown, but refusing the tuple before any write fixes it without knowing it.

**cfg 7 is confounded.** It ran at 16:25:05, 20 s after the cfg 3 fill
(16:24:35), in the SAME boot (#17), with no reboot between - ground rule 1
broken. cfg 3's close-time disable (`vcrmp_sli.c:1077-1128`) does not restore
pciInit0, the slave init or the 6000 clock, and whether it reached `OFF_DONE`
cannot now be checked (boot #17 has rotated out of `Prev*`, which keeps one
boot). cfg 3 bands wedged 2.6 h into busy boot #16. **Only cfg 1 was a
clean-boot observation.**

**AA hypotheses, ranked** (critic synthesis of the 2026-09-26 offline reviews):
1. cfg 1 = the malformed 4-chip / no-SLI / 2-sample tuple above. Strongest:
   code-proven trigger, reproduced on two kernels.
2. cfg 3 LFB read-back hang = an ambiguous read owner. Chips 0/1 and 2/3 share
   SLI compare masks with SLI READ_EN on (`vcrmp_sli.c:896-913`); AA LFB
   READ_EN (the inter-chip read handshake) is never set (`935-937`), the
   secondary base is 0, no DIV4, and chip 3 has RD_SLV_WAIT (`962-967`). The
   vendor sets READ_EN, base=tileMark and DIV4 for exactly this tuple
   (`SLIAA.C:2396-2449`). pciInit0 in both goldens has retry 0 / timeout off,
   so a read that never completes may become a permanent bus hold. Register
   state proven, mechanism HYPOTHESIS. For it: fill (no reads) completes; SLI
   reads with unique masks work (cfg 2/5 bands, 0 bad lines).
3. cfg 7 hang in `grSstWinOpen`: UNRESOLVED and confounded. Candidates, in
   rough order: (a) state left by the cfg 3 session or its disable; (b) a
   video-clock-domain stall at the first DAC access (`hwcGammaRGB`,
   `minihwc.c:8594-8620`) after the kernel re-muxes to DIV4; (c) the SLI-off
   4-chip state meeting Glide's open-time idle wait or slave `lfbMemoryConfig`
   reads (`minihwc.c:5201-5310, 2720-2737`); (d) our deviations from the
   vendor for this tuple (depth aperture, base 0, no READ_EN) - weaker, open
   does no LFB access. A clean-boot, traced cfg 7 run is the discriminator.
4. Our bounded idle wait (fork `215a9e7`) resets the master through
   miscInit0/1 after ~2 s (`minihwc.c:2749-2764`); with slaves snooping init
   registers the reset may reach them and turn a busy board into a hard
   freeze. HYPOTHESIS from one review; nothing shows the branch ever ran.
5. Secondary base 0 with CPU_WRITE_EN / DISPATCH_WRITE_EN set aliases
   AA-duplicated LFB writes onto VGA and the command FIFO. Weak for these
   wedges (glidelab writes no LFB); matters for LFB-writing games.
6. Latent: the secondary base is shifted left 4 (`vcrmp_sli.c:932-937`,
   marked UNVERIFIED) where the vendor and Glide use an unshifted byte address.
   Harmless at base 0; fix together with any change that sends tileMark.
7. Low: pciInit0 bit 11 (DISABLE_IO) is set by the vendor and clear on ours;
   meaning unestablished.

**The safety net, being built offline now (NOT on master yet; none of it has
touched silicon)** - *built and 86Box-verified since: see the 07:30 resume
point above for the status and the checklist:*
1. Kernel refuses unsupported tuples: a pure predicate in `vcr_sli_set` that
   accepts only combinations with a video-mux branch; anything else is refused
   (`VCR_SLI_R_COMBO`) **before the first write**, and the escape maps it to
   `VCR_HWC_FAIL`. cfg 0/2/5 write sequences must stay byte-identical.
2. `Diag\SliAA` kill switch, **default 0** = every aaEn request refused before
   writing. Set to 1 for one supervised boot at a time.
3. Persist the warn mask and the NOMUX step, so a post-mortem can read them.
   `HWCEXT PCI_OP` also refuses writes to 0x40, 0x48 and 0x80-0xAC unless
   `allow_poke`.
4. Glide guards (fork branch): cfg 1 on >2 chips sends the chips Glide drives,
   or refuses; tuple check before the escape; honour `retVal`/`resStatus`;
   refuse a READ_ONLY LFB lock at `grPixelSample>1 && chipCount>1` unless
   `RETRO_GLIDE_AA_LFB_READ=1`; no miscInit0/1 reset in the idle wait on
   multi-chip SLI/AA.
5. Flushed Glide trace (plain `getenv`, default off; `glidelab --trace N`
   also sets `FX_GLIDE_NO_SPLASH=1` and pulls the trace next to the mode log):
   brackets on every hardware call between the escape and the first swap,
   including `hwcGammaRGB`, the idle-reset branch and the close-time disable;
   level 2 adds a bounded `grFinish` so the last line names the executed step.
6. Vendor-recipe variant behind `Diag\SliAAVendorRecipe` (**default 1 since 2026-09-30**, `c5faa87` - the old default 0 froze in-game AA):
   unshifted masked secondary base; base=tileMark + AA READ_EN + DIV4 for
   1-sample-per-chip tuples; the whole tiled depth aperture for cfg 7;
   `sliCtrl=0` on AA-only requests; a flushed post-`SET_DONE` config readback
   into `Diag\SliAAState`. The expected register tables for cfg 3/7/1 go into
   `tests/native/test_vcr_kmd_sli.c` (both the dos_mode.c and vendor values).
7. `vcrctl sliaa <tuple>` / `sliaa off`: a program-only probe that sends
   `HWCEXT_SLI_AA_REQUEST` through ExtEscape with no Glide, no LFB and no MMIO
   snapshot. Refusal paths are proven off silicon first.

**Supervised sequence** (user at the box; one config per CLEAN boot;
LICSTATUS first, `safe-reboot.py`, every mode switch paced by `vcr_pace`):
0. First contact, read-only: confirm `SSTH3_SLI_AA_CONFIGURATION` is 0/2/5
   before any Glide app runs (it was 5 at 00:15). Then deploy the safety-net
   builds (rollback copy kept, `predeploy`, md5 of `vcrdd.dll`/`vcrmp.sys` and
   of `C:\Games\Quake2Complete\glide3x.dll` - the DLL glidelab loads - checked
   on the box) and prove no regression without AA: glidelab cfg 0/2/5 fill +
   bands, Quake II cfg 5, ddlab/d3dprobe at 16 bpp. Parity: 1124.6 Mpix/s
   ±1 %, 0 bad band lines, Quake II ~173 fps, D3D 40/40.
1. **Step A - the refusals on silicon.** `Diag\SliAA=0`, Glide guards in, ONE
   glidelab cfg 1 open. Accept: `grSstWinOpen` returns an error, PhaseLog
   shows the refusal and no `SET_BEGIN`, the agent PINGs afterwards. Risk low:
   nothing may be written.
2. **Step B - kernel state alone.** cfg 3 then cfg 7, each on its own clean
   boot, `Diag\SliAA=1` for that boot only: `vcrctl sliaa <exact tuple>`, read
   config space only (each chip 0x04, 0x40, 0x48, 0x4c, 0x80-0x94, 0xac; the
   bridge 0x04, 0x1c, 0x3c, 0xc4), hold 5 s, `sliaa off`, read again. Accept:
   values match the item-6 tables, and the box survives (kernel state alone is
   not the trigger) or PhaseLog names the last write. Risk moderate.
3. **Step C - de-confound cfg 7.** A clean boot where cfg 7 is the FIRST Glide
   app: glidelab fill at trace level 2, current (dos_mode) recipe. Pass -> the
   16:25 wedge was an artefact of the cfg 3 session; update this plan. Wedge ->
   the committed trace names the step and settles hypothesis 3. Risk high:
   expect a power cycle.
4. **Step D - the cfg 3 read-back, one variable per clean boot.** (a) guard on:
   expect a clean refusal; (b) opt-in read with SLI READ_EN cleared on chips
   1-3 (master only); (c) the vendor-recipe variant. Accept: bands completes,
   or the trace names the scanline and band pair. Risk high for (b) and (c).
5. Optional, after D: a vendor AA register golden through the 3dfx Tools route
   under AmigaMerlin (§4.1: driver swap, 2 reboots, rollback required), and our
   Glide cfg 3 fill over AmigaMerlin's kernel - the run that separates kernel
   from Glide for the configs in dispute. Commit a
   `golden/sli_amigamerlin_aa_cfgN.json` only with all three AA proofs (§4).

### Resume point (2026-09-26 16:50) — full open stack verified; AA wedges the box; AA work is OFFLINE until the user is present

**Proven on `.124` today, all on our kernel driver (vcr-kmd, on master):**
Glide 4-chip fill 1124.6 Mpix/s = AmigaMerlin (cfg 2/5, 0 bad band lines);
Quake II all-open 173.4 fps 1024x768x16 cfg 5; D3D 40/40 (PARMADJUST fix);
D3D present-immediately 85 -> 151 fps (DDCAPS2_FLIPNOVSYNC); glidelab now
hands Glide its cfg/refresh via _putenv (Glide's getenv never saw
SetEnvironmentVariableA - every earlier `--no-reboot` glidelab run used the
registry's cfg 5).

**AA (FSAA) - three deep wedges (CPU frozen, Num Lock dead, power cycle):**
(table corrected 2026-09-27 after the post-mortem read-back - see the
2026-09-27 resume point above; the first version of this table was written
before cfg 1 was read back and without the run order)
| cfg | what reached the kernel | kernel SLI/AA setup | result |
|---|---|---|---|
| 3 (4 chip, 2-sample) | 4 chips, SLI on (2 units), AA on | SET_DONE (boot #16) | fill completed ONCE (625 Mpix/s - that number alone cannot tell 2-sample AA from 2-unit SLI; no frame checked); bands: `grLfbReadRegion` back buffer hangs, 2.6 h into a busy boot |
| 7 (4 chip, 4-sample) | 4 chips, SLI off, AA on | SET_DONE (boot #17) | hangs inside `grSstWinOpen` - **CONFOUNDED: ran 20 s after the cfg 3 fill in the SAME boot** (ground rule 1 broken); unconfirmed on a clean boot |
| 1 (meant as 1 chip, 2-sample) | **4 chips**, SLI off, AA on, 2-sample: `HWC_SLIAA a=4 b=0x102` - a malformed request | `SET_DONE` at 116.328 s (boot #18; **read back 2026-09-27**) | froze **inside `grSstWinOpen`** after the kernel reported SET_DONE (AmigaMerlin's kernel wedged on the same request) |

Evidence: `vcr-kmd/evidence/glidelab/postmortem_20260927/` (boot #18's
phase history, both on-box step logs); `aa_cfg*.log` beside it are host-side
EXECW timeouts only. **Rule (memory `aa-tests-need-user-present`): no AA
config on `.124` unless the user is at the box.** Retracted: "Quake II at
cfg 3 (no LFB reads) is the one AA test likely to pass" - it rested on the one
cfg 3 fill run, whose boot wedged 20 s later on cfg 7. Next steps: the
2026-09-27 resume point.

**Still open (safe):** 16 bpp DirectDraw flip at half the refresh; 32 bpp D3D
render targets (windowed D3D on a 32 bpp desktop fails CreateDevice).

### Resume point (2026-09-26 12:40) — vcr-kmd on master; the monitor is protected; D3D 40/40 on silicon

**The monitor rule first** (user, 08:04: "how many times are you engaging the
monitor ... make sure that is safe"): the first battery switched all 123
vendor modes with a desktop bounce after each, ~250 re-syncs of the Sony at
2/s. Every live switch now goes through `vcr-kmd/tools/vcr_pace.h` (>= 3 s
apart across processes, modes held >= 3 s, a lock, paced kills), sweeps are
one `vcrctl modeseq` process, capped, EDID-gated on the host (`mon_src` 1/2);
the all-mode register check is `golden_compare.py`, off the box (123/123).
Memory: `pace-monitor-mode-switches`. Plan any new switching run in
switches and print it.

**vcr-kmd landed on master (`0d361cc`)** with 2D engine, DirectDraw, the DX7
D3D HAL, the monitor-safety work and the driver-side EDID fallback. On `.124`
(battery `vcr-kmd/evidence/silicon/vcrkmd-v5-2` and `-4`):
- modes 7/7 in one paced process (38 s), registers identical to AmigaMerlin;
- gdilab 0 bad (32 bpp); DirectDraw flip 0 mismatch / blt 0 bad at 16 and
  32 bpp (blt 467 / 224 Mpix/s);
- D3D 40/40 fullscreen at 640x480 and 1024x768 - after PARMADJUST (without
  it falling gouraud channels stayed constant; retro-3dfx FINDINGS 1c23caa).

**Open, in order:**
1. Glide on vcr-kmd, paced: `glidelab_sweep.py 192.168.1.124 --label vcrkmd
   --cfgs 0,2,5 --res 1024x768 --no-reboot` (9 sessions = 18 switches, under
   the 24 cap), then Quake II all-ours; then land.
2. d3dperf holds 85 fps = refresh with --novsync: the immediate present is
   not honoured (Flip DDFLIP_NOVSYNC?). DirectDraw flip at 16 bpp runs at half
   the refresh (42/s at 87.6 Hz) where 32 bpp runs one per retrace (86/s).
3. The cursor compare differs from AmigaMerlin (hardware-cursor bit clear,
   stale hwCurLoc) - both captures may be of a hidden pointer; check it by eye.
4. AA configs one at a time (step 5 below), with the pace gate.

### Resume point (2026-09-26 08:05) — power-cycled; vendor baselines captured; vcr-kmd (2D + DirectDraw + D3D HAL) installed, battery running

The user power-cycled `.124` after the 03:23 cfg-1 wedge. Steps 1-4 of the
list below are done:

- cfg 5 written and read back; activation clear.
- Vendor hardware-cursor golden: `vcr-kmd/golden/cursor_amigamerlin-3.1-r11_192.168.1.124.json`.
- Vendor glidelab baselines (AmigaMerlin 3.1-R11, one boot each, 60 Hz,
  `vcr-kmd/evidence/glidelab/amigamerlin-3.1-r11.jsonl`): **cfg 0 and cfg 5
  identical** - fill 1124.5 / 1121.7 Mpix/s (blend off/on) at 1024x768,
  1117.2 / 1114.4 at 1600x1200, 4 chips, **0 bad band lines** at both.
- `deploy_box.py install` of vcr-kmd (branch `worktree-vcr-kmd` 687b1c0 +
  evidence, now carrying the 2D engine, DirectDraw blt/flip, and the DX7 D3D
  HAL proven 38/38 on the 86Box Voodoo3) came back on the first boot:
  4 chips, 1280x1024x32@85, `BootAttempts 1`, `LastDecline 0`.
- **Running:** `vcr-kmd/tools/silicon_battery.py 192.168.1.124 --label
  vcrkmd-v5-1 --golden golden/amigamerlin-3.1-r11_192.168.1.124.json` ->
  `vcr-kmd/evidence/silicon/vcrkmd-v5-1.jsonl` (+ `.log`). It stops at the
  step that silences the agent; after a wedge, `vcrphases.py --prev`.

**Next:** Quake II all-ours on vcr-kmd, `glidelab_sweep.py --label vcrkmd
--cfgs 0,2,5 --no-reboot`, `glidelab_run.py ... abandon --then fill`; land the
branch if all hold; then AA one config at a time (step 5 below).

### Resume point (2026-09-26 03:40) — `.124` DEEP-WEDGED on the vendor kernel at cfg 1; needs a power cycle

**State:** AmigaMerlin 3.1-R11 is installed (rolled back from vcr-kmd to capture
vendor goldens), registry `SSTH3_SLI_AA_CONFIGURATION` = 1. `sli_golden_sweep.py`
ran Quake II (our ICD + our Glide) at **cfg 1 - single-chip 2-sample AA - and
the box deep-wedged at 03:23**: 9898 refused, 9897 accepting-and-mute, SMB 445
closed, 139 negotiates nothing - the 2026-09-24 signature. `box-guardian`
correctly did nothing; no RPC path answers. **Needs a person at the power
switch.**

**Why it matters:** AA had never engaged on this box (ground rule 2: the
registry/env route does nothing on AmigaMerlin's own Glide). OUR Glide does
pass cfg 1 through (`gpci.c`: aaSample 2, forceSingleChip) - and AmigaMerlin's
kernel wedges on the request. (2026-09-27: what reaches the kernel is not a
single-chip request but 4 chips / no SLI / AA / 2-sample, a tuple the vendor
never sends - resume point 2026-09-27.) So there is no vendor AA state to capture this
way; AA on the V5 6000 is new ground for our kernel (vcr-kmd's `vcrmp_sli.c`
has the dos_mode.c AA paths, untested on silicon).

Also found: every `sli_golden.py` capture before 03:20 ran Glide's DEFAULT
(all-chip SLI) whatever `--cfg` said - it wrote the registry only; fixed
(`88b06c6`), the cfg 5 goldens stay valid (2 == 5 inside Glide).

**After the power cycle, in this order:**
1. Write cfg 5 (not 1) before anything touches Glide; the vendor stays installed.
2. `vcr-kmd/tools/cursor_golden.py 192.168.1.124 --label amigamerlin-3.1-r11`
   (the vendor's hardware-cursor pattern: the reference for vcr-kmd's cursor).
3. Vendor glidelab baselines, one boot each: `glidelab_sweep.py --label
   amigamerlin-3.1-r11 --cfgs 0,5` (fill + bands, 1024 and 1600, 60 Hz).
4. `deploy_box.py install` (vcr-kmd from branch `worktree-vcr-kmd`: hardware
   cursor + DirectDraw HAL + the primary as a hooked device surface, all
   proven in the VM test bed), then: `mode_sweep.py --golden ...` (the GDI punt
   layer on silicon), `cursor_golden.py --label vcrkmd --compare
   amigamerlin-3.1-r11`, `ddlab_run.py 192.168.1.124 caps|flip|blt` (flip =
   vidDesktopStartAddr on the chip), Quake II all-ours (Glide with a HAL
   present), `glidelab_sweep.py --label vcrkmd --cfgs 0,2,5 --no-reboot`,
   `glidelab_run.py ... abandon --then fill`. If all hold, land the branch.
5. AA (cfg 1, 3, 6, 7, 8) on vcr-kmd ONE config at a time, ideally with someone
   near the box: `glidelab_run.py ... bands --cfg N` first (a register-level
   failure is logged by the flight recorder before the write that hangs).

### Resume point (2026-09-25 01:00) — all-ours stack runs; 4-chip open on our Glide is next

**State of `.124`:** cfg 0 (1 chip) boot, CPU 2004 MHz, system ICD still
`retroicd.dll` 0.1.66 (rollback in the 2026-09-24 night point), guardian unit
`box-guardian-124` active. Game-local lanes stage their own DLLs per run.

**Done since the night point** (details: `voodoo-cleanroom/README.md` §13.3,
`CHANGELOG.md` 0.1.67/0.1.68):
- All-ours (our ICD over OUR h5 Glide) cfg 0 matrix, Quake II + Quake III, 5 res ×
  16/32: level with our-ICD-over-AmigaMerlin within 3 % except Q2 1280×960 and Q3
  640×480×32 (−9 % each). Raw: `results/…/allours/`.
- `glide3x_h5_x86.dll` (3dfx asm triangle setup + 3DNow!/SSE, target-derived
  offsets, fork `c41b50d`): +1.7 % Quake II / +0.5 % Quake III at 320×240 (CPU-bound
  one chip), interleaved A/B ×2 (`results/…/allours-ab/`). Built by `build-stack.sh`.
- ICD 0.1.67 profiler: `--env "RETROGL_PROF=C:\RETRO_AGENT\cr\prof_<t>.txt"`, then
  `icdprof.py --fetch 192.168.1.124 <path> --dll retrogl.dll=<icd> --dll glide3x.dll=<glide>`.
  Quake III 320×240: game 47 %, ICD 20 %, Glide 17 %; no single hot spot.
- The "hang in grGlideInit" was a hidden Glide fatal-error dialog (stale mapping
  from force-killed Quake II PIDs). Runner: Quake II now QUITS by itself
  (`nextserver` after `demomap`); ICD logs Glide errors (0.1.67); Glide unmaps
  under the right PID (fork `5439bb8`). Every all-ours launch writes
  `C:\RETRO_AGENT\cr\maplog.txt`, and a failed cell saves its tail to `diag/`.
- A wedged cell's thread stacks are taken with `ntsd -pv` before the kill
  (`diag/*-hangstacks-sym.txt`).
- Another process on the dev host ran `GAMESYNC RESET+START` on `.124` at 00:43
  (not `retro-agent-f3`/`-90`, both asked to keep off `.124`); the one cell it
  overlapped (a profiled run) was discarded. **Check `GAMESYNC STATUS` before
  trusting a number taken tonight.**

**Update 01:45 — four chips WORK on our Glide.** `.124` is now booted at **cfg 5**.
`glideprobe` open at cfg 5: `SLI_AA_REQUEST(open) retVal=1 resStatus=1 chips=4
sliEn=1 nlines=8 analog=1`, 3 frames, clean close. All-ours cfg 5 matrix complete,
Q2 + Q3 × 5 res × 16/32, both Glide builds, 0 failed cells
(`results/…/allours-cfg5/{c,x86}`): level with our-ICD-over-AmigaMerlin; the
asm build is within ±3 % of the C build at four chips (noise). A real Quake II
frame reads back through the LFB under SLI (`frame_compare_0169/`).

**Update 03:50** — ICD now 0.1.74. Quake II single-pass (`FX_SGIS_MULTITEXTURE=1`)
50.8 → 197.5 fps at 640×480 and 49.3 → 176.3 at 1024×768 (4 chips) after four
profiler-found fixes (CHANGELOG 0.1.71-0.1.74); 0.1.69 batching reverted (no
gain). **RtCW:** set `r_glIgnoreWicked3D 1` or it runs Wicked3D whatever
`r_glDriver` says; with it, it reaches the SYSTEM ICD — so the RtCW clean-room
lanes stage `C:\WINDOWS\system32\retroicd.dll` (registration must read
`retroicd.dll`; rollback `reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\OpenGLDrivers\3dfx" /v DLL /t REG_SZ /d 3dfxOGL.dll /f`).
All-ours RtCW cfg 5 done (`allours-rtcw/cfg5b`). `.124` agent is 1.85.0 (auto-updated 02:16).

**Update 05:05** — ICD **0.1.75**: Quake II single-pass is the DEFAULT now
(+63..71 % on one chip at every resolution; `FX_SGIS_MULTITEXTURE=0` = two-pass;
rows say which path ran in `notes`). cfg 0 all-ours done on 0.1.74
(`allours-0174-cfg0/`: Q2 both paths, Q3, RtCW). RtCW is GPU-bound on four
chips (~19 % of CPU waiting in grBufferSwap); our LOD bias −0.5 costs up to 9 %
there (left as default - decision for the user). **Wicked3D renders 16-bit at
every requested depth** → its RtCW "32-bit" rows are retracted (dossier #5);
specpicks loader fixed (`f2610e0`) but **not run against the live DB**.
System ICD on `.124` is now `retroicd.dll` **0.1.75**. CS 1.6 unchanged by the
SGIS default.

**Update 06:00 — all-ours matrix COMPLETE** for Quake II (both paths), Quake III
and RtCW at cfg 5 / 2 / 0 on 0.1.75 (cfg 0 on 0.1.74): the table is in
`voodoo-cleanroom/README.md` §13.3. `.124` is booted at **cfg 5**, system ICD
`retroicd.dll` 0.1.75, agent 1.85.0. cfg 2 ≡ cfg 5 inside Glide (same-boot
probe: 77.6 = 77.6); the difference is the boot (dossier 0b update).

**Decisions waiting for the user:** (1) run the fixed specpicks loader
(`f2610e0`) against the live DB to retire the nine RtCW Wicked3D "32-bit" rows;
(2) keep or drop our default LOD bias −0.5 (costs up to 9 % in GPU-bound RtCW,
sharper textures); (3) whether clean-room rows go into the article at all.
**Next technical:** RtCW trails Wicked3D ~15 % at 16-bit (GPU-bound); the
AmigaMerlin-miniport boot state behind cfg 2 vs cfg 5.

### Resume point (2026-09-24 08:39) — `.124` WEDGED during the clean-room smoke test; needs a power cycle

`cleanroom_smoke.py` launched Hexen II (after SoF2, which ran fine on our ICD) and the
box went into the deep form of the wedge: 9898 refused, 9897 accepting, then **445
down too**, 135/139 accepting TCP but the endpoint mapper timing out on bind. No
remote path answers (RPC reboot over 445, over 139 and over `ncacn_ip_tcp` all
fail), so `box-guardian.py` correctly did nothing. PXE hold re-armed at 08:5x.

**After the power cycle:**
1. Read `C:\retrogl.log` (DOWNLOAD) — its tail names the last process that touched
   our ICD, and whether Hexen II got that far.
2. `.124` still has **our ICD 0.1.64 registered as the system ICD**
   (`system32\retroicd.dll`, 0.1.63 kept as `retroicd_0.1.63.dll`). Rollback to
   AmigaMerlin: `reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\OpenGLDrivers\3dfx" /v DLL /t REG_SZ /d 3dfxOGL.dll /f`.
3. Our h5 Glide (fork `839143c`, H1–H7) is staged at `C:\RETRO_AGENT\cr\glide3x.dll`
   and passed `glideprobe --noopen`; roadmap step 4 (board open) has NOT been run.

Smoke-test results so far (`results/v56k_cleanroom_192.168.1.124/smoke*.json`), our
ICD as system ICD: GLQuake, WON Half-Life, Quake II (staged bat), SoF, SoF2 MP, CS 1.6
and UT99 OpenGL create a context and keep running; ioquake3 loads our ICD but
creates no context (SDL path, not diagnosed); Jedi Academy and Serious Sam FE
started no process from the harness (launcher not diagnosed); Hexen II → wedge.

### Resume point (2026-09-24 morning) — clean-room lane is running on the V5 6000

**The AmigaMerlin matrix is complete** (cfg 5 / 2 / 0, every title): Quake II was
re-measured after the discovery that every earlier Quake II row had run at
640×480×16 (staged `autoexec.cfg` reset `gl_mode`; now a per-run `fleetres.cfg`
plus a `verify_mode` gate that refuses a row at the wrong mode). RtCW's last cell
(cfg 0 1024×768×32) is 17.9 fps, no wedge. SpecPicks is reloaded: the 20
mislabelled Quake II rows retired, the 30 mode-verified ones and CS 1.6 best-of-3
loaded (specpicks `a9b3ab0`).

**Our voodoo-cleanroom ICD on this card** — rows in
`results/v56k_cleanroom_192.168.1.124/` (never mixed with AmigaMerlin rows):

| lane | how it loads | result |
|---|---|---|
| Quake II / Quake III, `quake2:retrogl` / `quake3:retrogl` | game-local `retrogl.dll` by name (0.1.61/0.1.62) | cfg 0/2/5 complete. Quake II faster than AmigaMerlin in every cell (up to +26 % at 640×480 4-chip); Quake III level on 1 chip, ahead on 4 at ≤1280×960 |
| CS 1.6, UT99 OpenGLDrv | **system ICD** — `system32\retroicd.dll`, `OpenGLDrivers\3dfx\DLL=retroicd.dll` (0.1.63 added the `Drv*` front end) | cfg 0 done: CS best-of-3 26.8 / 41.0 / 63.3 / 93.1 / 126.3 (parity; AmigaMerlin hangs at 1600×1200); UT99 OpenGL 45.2 @1280, 58.3 @800/640 — **runs, where AmigaMerlin's ICD GPFs at init**; 1600×1200 and 1024×768 raised UT's "Critical Error" (not yet diagnosed). cfg 5/2 sweeping (`sysicd/`) |
| RtCW | — | cannot be pointed at another ICD: `WolfMP.exe` loads `system32\gl\openglv5.dll` on a Voodoo regardless of `r_glDriver` |

**`.124` is currently running OUR ICD as the system ICD.** Rollback:
`reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\OpenGLDrivers\3dfx" /v DLL /t REG_SZ /d 3dfxOGL.dll /f`
(the AmigaMerlin value). Do this before any further AmigaMerlin measurement.

**Next:** diagnose UT99's Critical Error on our ICD (screenshot the dialog + keep
`UnrealTournament.log`), hardware-verify ICD 0.1.64 (refresh fix, I1), then
restore the AmigaMerlin ICD registration.

### Resume point (2026-09-24 night) — AmigaMerlin matrix done; CS 1.6 in; clean-room lane next

**cfg 5 / 2 / 0 are measured on every title** (best `ok` row per cell, 16 / 32-bit,
1600×1200 → 640×480):

| title | cfg 5 (4-chip) | cfg 2 (2-chip) | cfg 0 (1-chip) |
|---|---|---|---|
| Quake II (ICD game-local) | 171 / 173 … 169 / 172 — flat, CPU-bound | 171 / 172 … 166 / 171 | **81.5 at every cell — suspected vsync cap, verify** |
| Quake III | 79.0/51.3 · 116.3/75.1 · 120.4/101.1 · 119.9/110.3 · 122.3/115.0 | 79.0/51.2 · 115.9/78.5 · 117.3/97.9 · 121.9/110.5 · 122.9/116.5 | gl-init-hung/7.3 · 38.8/16.0 · 54.9/32.8 · 88.1/52.9 · 117.9/78.8 |
| RtCW (Wicked3D `openglv5`) | crash · no mode · 117.9/91.9 · 113.3/111.5 · 128.4/110.3 | crash · no mode · 102.6/94.5 · 125.8/115.1 · 127.1/106.3 | crash · no mode · 37.9/**pending** · 57.8/47.1 · 81.4/65.8 |
| UT99 GlideDrv (16-bit only) | 56.0 · 62.7 · 65.0 · 65.8 · 67.1 | 57.7 · 62.8 · 64.7 · 64.3 · 66.5 | exited · 31.9 · 44.7 · 56.2 · 65.4 |
| UT99 D3DDrv | exits ≥1280 · 69.1/exit · 69.5/68.1 · 70.3/69.1 | same shape | same shape |
| CS 1.6 | see below | | |

- **RtCW 1600×1200 is a deterministic crash in Wicked3D's `openglv5!glReadPixels`**
  (c0000005, every config) — a limit of that wrapper, not the card. 1280×960 is not
  in its mode table. The one open cell, cfg 0 1024×768×32, timed out once; it has the
  shape of the 640×480×32 wedge, so it is retried last, with the box guardian armed.
- **CS 1.6 needed a fix before it could run at all**: the AmigaMerlin ICD is
  Mesa-based and its SSE-exception probe (a deliberate `divps` by zero) is caught by
  GoldSrc's own handler, which shuts the engine down → `MESA_FORCE_SSE=1`
  (retro-agent `c71127f`, FINDINGS 2026-09-23 night).
- **CS 1.6 numbers are RAM-bound on this box, so they are best-of-3.** `.124` has
  **255 MB** of RAM (156 MB available at idle) and `hl.exe` commits ~169 MB, so a run
  pages or not depending on what the OS has trimmed: the same cell read 47–58 fps
  on one boot and 119 on another, the game logs identical but for the fps line, the
  box 97–100 % idle meanwhile (sampled). Single runs are therefore not comparable;
  `results/…/cs16_best3/` runs every cell three times and the article takes the
  best (the unpaged run) with the spread. **Say "256 MB RAM" next to every CS number.**
- **CS 1.6 1600×1200 on ONE chip hangs in the driver** and ignores `taskkill` for
  30 s+ — the runner now records that as `hung-unkillable` (it used to be an
  anonymous `error: TimeoutError`).

**Recovery without a person (new, 2026-09-24):** the V5 display wedge leaves SMB up,
so `.124` now has ForceGuest=0 and `scripts/fleet/safe-reboot.py <ip> --rpc` reboots
it over Windows RPC after arming the PXE hold (proven: down 10 s after the call, agent
back in ~2 min). `scripts/fleet/box-guardian.py 192.168.1.124` runs that automatically
after 6 min of agent silence with 445 up.

**Next: the clean-room lane (roadmap 17.1 Step 1)** — `quake2:retrogl` /
`quake3:retrogl` load our voodoo-cleanroom 0.1.61 ICD game-local over AmigaMerlin's
Glide; rows carry `api = opengl-cleanroom-<ver>` and go to their own outdir
(`results/v56k_cleanroom_192.168.1.124/`), never mixed with the AmigaMerlin rows.

### Resume point (2026-09-23 evening) — cfg 2 nearly complete

Sweep `sweep_cfg2_cfg0_20260923b.log` (titles ordered Quake III **last**) measured
cfg 2 on every title but Quake III, and all 88 rows are loaded into SpecPicks:

| cfg 2 (2-chip, no AA) | 1600×1200 | 1280×960 | 1024×768 | 800×600 | 640×480 |
|---|---|---|---|---|---|
| Quake II 16 / 32-bit | 171.2 / 172.3 | 167.8 / 172.3 | 163.5 / 161.5 | 166.5 / 167.9 | 165.9 / 171.4 |
| UT99 GlideDrv 16-bit | 57.74 | 62.79 | 64.72 | 64.3 | 66.49 |
| UT99 D3DDrv 16 / 32-bit | process-exited | process-exited | 68.97 / exited | 69.9 / 68.12 | 70.6 / 69.11 |
| RtCW (Wicked3D openglv5) 16 / 32 | process-exited | no such mode | 102.6 / 94.5 | 125.8 / 115.1 | 127.1 / **timeout → wedge** |
| Quake III | not reached | | 1280×960: 115.9 / 78.5 (morning) | | |

Same shape as cfg 5: Quake II flat (CPU-bound), UT99 D3D dies above 1024×768.

**Two agent deaths, two outcomes.** At 19:12 (UT99 D3D) the agent died and the
listener-aware watchdog restarted it in 25 s; the sweep rebooted and carried on —
the first unattended recovery. At 19:54 (RtCW 640×480/32) the box went to the
display-driver wedge (9898 refused, 9897 mute) and nothing recovered it: that
needs a power cycle, as the Quake III wedge did this morning.

**Next, after the power cycle:** resume with `--configs 2,0 --titles
quake2,ut99:glide,ut99:d3d,rtcw:openglv5,quake3` (the runner skips measured
cells, so cfg 2 costs one boot for Quake III + RtCW 640/32, then cfg 0 runs).

### Resume point (2026-09-23)

- **Listener-aware watchdog deployed on `.124` and proven**: the agent killed on
  purpose came back by itself in 83 s.
- **cfg 2 resumed**: Quake III 1280x960 = **115.9 (16-bit) / 78.5 (32-bit)**.
  The next cell (1024x768/16) stalled after `cgame loaded` with no modal
  showing, and the box went to 9898 refused / 9897 accepting-but-mute / SMB up.
  **The watchdog did not recover that in 12+ min**: it handles a dead agent,
  not a display-driver wedge. That costs a power cycle (FINDINGS 2026-09-23).
- **Next, after the power cycle:** run the other titles FIRST and Quake III
  LAST, so a Quake III stall cannot cost the rest of the config:

      setsid nohup python3 scripts/benchmarks/v56k_sweep.py --host 192.168.1.124 \
        --configs 2,0 --titles quake2,ut99:glide,ut99:d3d,rtcw:openglv5,quake3 \
        --resolutions 1600x1200,1280x960,1024x768,800x600,640x480 --depths 16,32 \
        --attempts 3 --max-run 420 --outdir scripts/benchmarks/results/v56k_titles_192.168.1.124 \
        > scripts/benchmarks/results/v56k_titles_192.168.1.124/sweep_cfg2_cfg0.log 2>&1 < /dev/null &

### Row statuses a CSV can carry (2026-09-16)

`ok` is the only status the specpicks loader publishes. The others each name a
different next action, which is the point of not collapsing them:

| status | meaning | next action |
|---|---|---|
| `unsupported-by-engine` | the engine declares it cannot do this mode (GLQuake >1280x960, RtCW 1280x960) | none - reportable as an engine limit |
| `blocked-by-modal` | a dialog that never clears (UE1 "Critical Error", Serious Sam "CD check") | fix the title/library; the dialog is named in `notes` |
| `process-exited` | the game process died before any fps line | read the Dr Watson bundle in `diag/` - it names the fault |
| `mount-failed` | the disc-mount launcher wrote `mount-error.txt` (no mounter, or no drive appeared) | fix the box's mounter; the text is in `notes` |
| `driver-mismatch` | the ICD that loaded is not the one the cell asked for (RtCW) | the number is real but for the OTHER driver; do not publish under this one |
| `wrong-texture-compression` | the log's last `compressed textures:` line is not what the row asked for (Quake III, RtCW; 2026-12-15) | the number is real but for the other texture setting; find what beat the pin (ground rule 11) |
| `wrong-texture-mode` | the log's last `texturemode:` line is not the row's `r_textureMode` (Quake III bilinear, RtCW trilinear; 2026-12-15) | the number is real but for other filtering; find what beat the pin (ground rule 11) |
| `gl-init-hung` / `mode-rejected-by-card` | renderer never came up / the card refused the mode | the flight recorder (`v56k_diag ring`) is the instrument |
| `no-fps-line(see raw log)` | none of the above matched | the runner could not classify it - look at the log |

Evidence is never overwritten: every Dr Watson fetch lands under its cell label
(`drwtsn32-<label>.log`), and the unlabelled name is only the "latest" copy.

### Diagnosing an AmigaMerlin failure (2026-09-16)

**AmigaMerlin is a RETAIL driver and has no `RLog*` registry ring** — the
flight recorder we rely on in the vintage H5 build does not exist here
(measured: absent from the display class, `3dfxvs`, and `Device0`). The
recorder has to come from outside the driver, and there are exactly two
surfaces, both wrapped by `v56k_diag.py`:

- **`fxscan2 ring`** (built from `retro-3dfx/tools/v56k`, single-sourced there)
  — per-chip scanout registers over the `HWCEXT_GET_SLAVE_REGS` escape the
  SHIPPING driver answers. Verified against AmigaMerlin on `.124`: escape
  `0x3df3`, `121A:0009`, 4 chips. **The only recorder that can see a Glide
  fullscreen session**, since the driver releases the card on
  `DrvAssertMode(DISABLE)`. Start it BEFORE the game.
- **Dr Watson** — which is what identified the Quake III crash.

Two failure classes need different handling, and confusing them wasted a day:

| class | mechanism | handling |
|---|---|---|
| a **crash** (Windows) | int3/GPF raises a dialog that sits BEHIND the exclusive fullscreen surface, so the box reads as wedged | `v56k_diag quiet` suppresses the dialog, keeps the dump |
| a **modal the ENGINE owns** (UE1 "Critical Error", Serious Sam "CD check") | sits forever; `quiet` cannot touch it | `blocking_modal()` detects it; the cell fails in seconds as `blocked-by-modal` |

Host 1 (`.191`): four verified Quake III cells at 640×480 only; board written off.

## 3. Execution plan (this session and next)

> **2026-12-24:** this list is the AmigaMerlin-era plan, kept as history; items 4 and 7 name AmigaMerlin's
> ICD and its 3dfx Tools route. The plan in force is `voodoo-cleanroom/docs/remaining-work.md` ("Waiting
> on you" and the `.124` queue), and step 3 of the AmigaMerlin removal there retires the bench lanes that
> still load AmigaMerlin's `3dfxOGL.dll`. Item 6 planned Part 7 as "the other games and 32-bit"; the Part 7
> queued on 2026-12-15 is instead datasets A-D and the method and corrections, from the open-driver rows
> (`voodoo-cleanroom/vcr-kmd/evidence/perf_1215/article/`, editorial_topics #3308616; resume point
> 2026-12-15 16:30). This plan does not record it published.

1. ✅ Watchdog-paused re-measurement of cfg 5 / cfg 0 at 640×480 → resolve the
   repeatability caveat in the dossier and Part 3/5/6 (update the articles via
   the publisher if the finding changes).
2. Readiness audit of every title on `.124` (script: `scripts/benchmarks/v56k_audit.py`
   once written): exe present, game-local `opengl32/3dfxgl/3dfxogl/glide2x/glide3x/ddraw`
   inventory (wrappers retired?), demos present (`demo1.dm2`, GLQuake `demo1`,
   `UTbench.dem`, `wolfbench.dm_60`, Serious Sam demos), config depth settings,
   UE1 ini render devices. Fix in the STAGED library where a fix is generic
   (CLAUDE.md staged-game rules), on the box where it is bench-only.
3. UT99 32-bit: measure what each render device actually does at
   `FullscreenColorBits=32` (GlideDrv, OpenGLDrv, D3DDrv) — read the log's mode
   line and the frame's bit depth; record the answer in the dossier.
4. Port the UTbench and wolfbench routes into `v56k_bench.py` (`UT99Bench`,
   `RtCW` classes) using the AmigaMerlin ICD (`3dfxogl`/system `opengl32`), not
   the in-house ICD the old harness staged.
5. Sweep: `--configs 5,2,0 --depths 16,32` across all titles, one config per
   boot, detached. Expect ~1.5 h per config. Watch `sweep.log`.
6. Load into the site DB (extend the loader per title), regenerate tables,
   add the results to the published series (Part 3 update + a new Part 7
   "the other games and 32-bit") through the publisher.
7. Then: the 3dfx Tools FSAA route (§4), chip-label experiment (SLI band
   height), the 256 MB switch (user flips it), other drivers.

## 4. Unblocking FSAA (the first experiment after the sweep)

> **2026-12-24: FSAA is unblocked, on our kernel driver.** In-game AA works on the V5 6000 since
> 2026-09-30: vcr-kmd sets `cfgAALfbCtrl` READ_EN on the master chip pair, as both of 3dfx's miniports
> write it (`voodoo-cleanroom/vcr-kmd/evidence/glidelab/aa_vendor_0930/README.md`, "What fixed it").
> With the fix, Quake II ran 2x five times, 4x twice and 8x three times, every quit clean, and the user
> saw the picture right at every rate. The same evening Quake III, Counter-Strike 1.6 and UT 436 ran
> 4x, and Quake III and UT 436 8x (`vcr-kmd/evidence/glidelab/aa_multigame_0930/`).
>
> Since 2026-12-15 AA runs unattended, only through `scripts/benchmarks/v56k_aa_round.py`: one setting
> per clean `safe-reboot.py` boot, `Diag\SliAA` armed and read back for that round only, and disarmed
> with cfg 5 in a `finally` (CLAUDE.md). The first unattended rounds read Quake III 1024x768x32 61.7 fps
> at 2x, 32.9 at 4x and 12.9 at 8x, against 121.8 with no AA on a clean boot
> (`vcr-kmd/evidence/perf_1215/aa_rounds/`, rounds `cfg6_2x`, `cfg7_4x`, `cfg8_8x` and `passB_cfg5`;
> resume point 2026-12-15 16:30). The 3dfx Tools route below is the AmigaMerlin-era plan, kept as
> history.

The value alone never engages AA. `3dfxvs.dll` owns enables
(`SSTH3_ANTIALIAS`, `SSTH3_DIGITAL_SLI_AA`, `SSTH3_AA_ENABLE_OUTOFMEMORY`,
`SSTH3_AAJITTER_FORCEFLAG`, dither-matrix selectors) the lab has never written;
x86-secret (2005) got 2×/4×/8× on a real 3700A under XP + AmigaMerlin 3.1 R6
through the **3dfx Tools control panel**. Steps: let `3dfxMan.exe` live; open
Display Properties → Settings → Advanced → 3dfx tab; select 4× then 8×; dump the
whole display-class instance key before/after and diff; write whatever the
panel wrote; then re-run `v56k_shots.py` on Quake III (md5 must change) and the
UT99 edge count (must drop) and a timedemo (fps must fall). Accept an AA cell
only when all three move.

(2026-09-27, from the source - §4.1: of the keys above only
`SSTH3_SLI_AA_CONFIGURATION` selects FSAA, and it is the only AA value the
panel writes. `SSTH3_ANTIALIAS` is D3D edge AA, `SSTH3_DIGITAL_SLI_AA` is
moot on a 4-chip board, `SSTH3_AAJITTER_FORCEFLAG` picks jitter tables.)

### 4.1 What the 3dfx Tools route writes and programs (read 2026-09-27, offline)

Read-only (critic plan step 14): the vintage W2K tree
(`retro-3dfx/3dfx Driver Code/H5/W2K/Src/Video/`, guidance only) and the
AmigaMerlin 3.1 R1 and R11 `driver2k\3dfxvs.inf` on the share
(`Files\Drivers\3DFX\WinXP\`). R6, x86-secret's release, is not on the share;
R1 and R11 carry identical AA entries. Bare file names below are in
`Displays/H5/`, except `H3.C`, `H3.H`, `SLIAA.C` and `h3registry.c`
(`Miniport/H5/`).

- **The panel writes ONE AA value.** The 3dfx tab is built from the INF's
  `[3dfxTools]` section; the Direct3D and OpenGL/Glide categories each have a
  `QuadChipAASLI` combo writing `SSTH3_SLI_AA_CONFIGURATION` (REG_SZ) into the
  `D3D` or `Glide` subkey of the adapter's software key, `Tweak Map
  "0,5,6,7,8"` = Single Chip Only / Fastest / 2 / 4 / 8 Sample. **It never
  offers cfg 1-4 on a 4-chip board.** 6000 install defaults
  (`[3dfxTools_Voodoo6]`): `D3D\SSTH3_DIGITAL_SLI_AA="0"`,
  `Glide\FX_GLIDE_ANALOG_SLI="1"`, `SSTH3_SLI_AA_CONFIGURATION="5"` in both.
  Inside Glide 3 == 6 and 4 == 7 (Glide fork `glide3/src/gpci.c:1768-1785`), so the lab's
  cfg 3 / 7 are the panel's "2 Sample" / "4 Sample"; cfg 1 has no panel
  equivalent here.
- **The display driver's D3D path** (`Compute_SLIAA_Config`,
  `DDFXNT.C:3572`, run at 3D-surface creation, `DDSURF.C:452`), on
  4 chips: rewrites cfg 1-4 to 0 (`3632-3639`) - **the vendor never sends cfg
  1's tuple** (hypothesis 1); `DDSCAPS2_HINTANTIALIASING` promotes to cfg 8;
  < 2 buffers -> 0 (`3816`); cfg 8 -> 7 with no secondary heap unless
  `SSTH3_AA_ENABLE_OUTOFMEMORY=1` (`3823-3836`); every `QUAD_*` config forces
  analog (`3868-3890`), so `SSTH3_DIGITAL_SLI_AA` is moot. `Promote_DeviceToSLIAA`
  (`2952`) then sends a **real secondary colour buffer**
  (`ddAAPrimaryStart`, `3053`) and `dwTileMark = ddTiledHeapStart` (`3038`):
  cfg 6 -> {4 chips, SLI 1, AA 1, high 0, analog 1} (the tuple our Glide sends
  for cfg 3), cfg 7 -> {4, 0, 1, 1, 1}, cfg 8 -> {4, 0, 1, 2, 1}. A failed later
  allocation runs `BailOutOfAA` (`~3350-3495`): AA dropped, SLI kept, silently -
  ground rule 2's three proofs stay mandatory.
- **Both routes end in the same miniport call; the panel programs nothing.**
  Glide: `HWCEXT_SLI_AA_REQUEST` -> `hwcSliAARequest` (`HWCEXT.C:2526`, needs
  HWC exclusive mode) -> `IOCTL_3DFX_SLI_AA_ENABLE` (`2592`). D3D: the same
  IOCTL (`DDFXNT.C:3072`). Miniport: `H3.C:4128` -> `EnableSLIAA`
  (`SLIAA.C:3481`). The routes differ only in who fills the request (real
  secondary buffer + tileMark vs our Glide's base 0, hypothesis 5), so a vendor
  D3D capture at cfg 6 / 7 is the register reference for our Glide's cfg 3 / 7.
  (That AmigaMerlin's binaries keep this structure is expected, not proven.)
- **Not FSAA enables:** `SSTH3_ANTIALIAS` (`D3INIT.C:924-930`) only lets the
  D3D render state `D3DRENDERSTATE_ANTIALIAS` through (`D3RSTATE.C:823`) - edge
  AA; AmigaMerlin labels it "Edge-Aliasing (Reboot Required)". The miniport's
  `DIGITAL_SLI_AA` (`h3registry.c:1204-1215` -> `H3.H:1876`) is
  stored and never read there (other hit: `#if 0` default, `H3.C:606`).
  `SSTH3_AAJITTER_FORCEFLAG` picks jitter tables (`D3INIT.C:1355`).
- **Where the readers look:** Glide - environment, then
  `HKCU\SYSTEM\CurrentControlSet\Services\3dfxvs\Device0\glide`, then the same
  path in HKLM, REG_SZ only (Glide fork `minihwc/minihwc.c` `getRegPath`
  ~1371-1410, `hwcGetenv` ~8961-9005) - **an HKCU copy shadows HKLM**. Display driver - miniport
  query of `<DriverRegistryPath>\D3D`, then `<DriverRegistryPath>`, HKLM only
  (`h3registry.c:1400-1404`, "the search order that the 3dfx tools property
  sheet expects"), REG_SZ only (`ddgetenv`, `DDFXNT.C:1705`).
  `DriverRegistryPath` comes from `ConfigInfo` (`H3.C:839`); on XP normally
  `Control\Video\{GUID}\0000` - read it on the box.

**Capture procedure** (supervised step 5; AmigaMerlin installed, vcr-kmd
rollback kept, user at the box - the one AA request AmigaMerlin's kernel has
seen on `.124` was our malformed cfg 1, and it wedged):
1. Clean boot at cfg 5. `reg export` (via `EXEC`, then `DOWNLOAD`) the
   adapter's `Control\Video\{GUID}\0000` subtree, `HKLM` and `HKCU`
   `...\Services\3dfxvs\Device0` with subkeys, and any `HKCU\Software` key
   the 3dfx Tools applet owns (search `3dfx` case-insensitively).
2. 3dfx tab -> Direct3D -> Anti-Aliasing -> "2 Sample", Apply, export, diff.
   Expected: `D3D\SSTH3_SLI_AA_CONFIGURATION` "5" -> "6" plus the combo's own
   `Value`. Anything else is a finding.
3. Reboot, read back, run a double-buffered fullscreen D3D app, and take
   `sli_golden.py`'s capture while it runs (it drives Quake II through our Glide
   today - it needs a D3D workload option first) plus the three proofs of §4.
4. "4 Sample" (7) on its own clean boot; then the OpenGL/Glide tab.
5. Diff against the expected cfg 3/7 tables and our kernel's
   `Diag\SliAAState` for the same tuple. Roll back; commit the diffs + golden.

## 5. What "done" looks like for the second instalment

> **2026-12-24:** AA engages on our kernel driver since 2026-09-30: the user saw it right on the CRT at
> 2x, 4x and 8x, and the frame rate falls with the sample count (§4). Of §4's three proofs, a frame the
> engine reads back cannot show 4x or 8x: it holds one chip's sample (resume point 2026-12-15 16:30).
> The dossier's AA retraction now carries a dated correction (`docs/specpicks-voodoo5-6000.md`,
> "Correction 2026-12-24"). The published articles are not changed: that is the operator's decision.
> The criteria below are kept as written.

- every row in the matrix above has a number or an explicit "engine cannot"
- AA either engages (with the three proofs) or the route that fails is named
- the loader has the rows, the series has the tables, the dossier has the
  retractions (if any), FINDINGS.md has the pointer
