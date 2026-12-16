# gpu-ab - one box, two video cards, the same benchmark

`scripts/benchmarks/gpu_ab.py` benchmarks a fleet box before and after its
video card is swapped, then compares the two runs. The folders here are its
results, one per run, kept in git because they are the evidence a comparison
rests on: every launch's numbers, the game's own log, a screenshot from the
warm-up launch, and the box's hardware/driver snapshot from the start and end
of the run.

```bash
# before the swap
python3 scripts/benchmarks/gpu_ab.py run --host <ip> --label <old card>
# swap the card; let the driver bind; check HWPROFILE names the new card and
# the SAME driver build (gpu.driver_version) before going on
python3 scripts/benchmarks/gpu_ab.py run --host <ip> --label <new card>
python3 scripts/benchmarks/gpu_ab.py compare gpu-ab/<host>/<run A> gpu-ab/<host>/<run B> \
    --out gpu-ab/<host>/compare_<A>_vs_<B>.md
```

`--titles doom3,farcry` and `--variants high` narrow a run;
`--calibrate` makes one launch per setting with screenshots and no statistics
(for bringing up a new recipe). `python3 gpu_ab.py list` lists the recipes.
A baseline taken in several passes is compared as one side by giving the
folders comma-separated: `compare <A pass 1>,<A pass 2> <B>`.

## What makes the two runs comparable

* **Every quality setting is pinned**, on the command line or in a bench-only
  config the run writes - never left to the game. Doom 3, Far Cry, Call of Duty
  and UT2003/2004 all choose their detail level from the hardware they find,
  and Call of Duty asks "use optimal settings?" when the card changes. Left
  alone, a new card would be handed a different workload, and the comparison
  would measure the auto-detect, not the card.
* **The player's own files are put back byte for byte.** Each title lists the
  files it touches (`keep`); they are read before the title and restored after
  it (a file the run created is removed). Bench-only files (`files`, `derive`)
  are deleted again. The box is a gaming machine, not a bench rig.
* **The same driver build, desktop mode and recipes.** Each run records the GPU,
  driver version, desktop mode, script commit and a hash of each title's recipe
  (`meta` in `runs.json`); `compare` warns when the box, the resolution or a
  title's recipe differs, and shows both drivers.
* **The settings the game actually used are read back, not assumed.** Each
  recipe names lines in the game's own log that record the mode, renderer path
  or detail settings it ran with (`info`); the ones that must not change
  between cards are `must_match`, and `compare` prints a WARNING for any that
  differ. Halo keeps its detail settings in the player's profile, so they are
  recorded from `timedemo.txt` rather than pinned.
* **The box is quiesced** (AI engine off, Windows Update stopped and its client
  killed by PID) and its idle CPU is measured before every title and recorded.
  A busy box names its busiest processes in the run's `quiesce` notes.
* **One warm-up launch per setting**, which also takes the screenshots that show
  the run was fullscreen at the right mode, then N timed launches (default 3).
  The median is the number; every launch is kept.
* **vsync off, the native desktop resolution** (default 1920x1080), no driver
  control-panel overrides - anti-aliasing only where the game sets it itself.

## Found while building it (2026-12-16, the HP ML350 G5)

* **Two orphaned `ftp -n -s:C:\ft.txt` processes had spun one core each for
  52 hours** - 50% of the quad's CPU, left by an earlier automation whose
  parent shells had died; nothing restarts them at boot. Killed by PID before
  the baseline. `quiesce` now measures idle CPU and names the top processes
  when it is above 5%, so a background CPU thief cannot hide in a result again.
* **XP's screensaver is 10 minutes.** The run sends one SHIFT before each launch
  to reset the idle timer - never during a launch, because a key during a
  timedemo can end the demo.
* **DOOM 3 1.3.1 reads at most 64 command-line tokens and silently drops the
  rest** (`MAX_COMMAND_ARGS` in id's GPL `idlib/CmdArgs.h`). The first recipe
  passed every setting as `+set`, ran past 64, lost `+timedemo` and sat at the
  main menu. The settings now go in a bench-only `base\autoexec.cfg` (exec'd
  before the renderer starts) and the run refuses a command line over 64
  tokens. The staged fleet launchers are 15 and 33 tokens, so they are safe.
* **DOOM 3 re-detects the hardware on a start with no `config.spec`** and the
  detection runs AFTER the command line, replacing the pinned settings with
  the preset for whatever card it finds (`Session.cpp`, `Common.cpp`). The run
  writes a `config.spec` and a neutral `DoomConfig.cfg` for the bench and puts
  the player's copies back afterwards.
* **UT2003 chose 1920x1080 at 50 Hz** although the bench asked for 60: the
  player's `UT2003.ini` says `OverrideDesktopRefreshRate=False` and the bench
  ini did not set it. It now does, and the mode the renderer picked (from
  `System\UT2003.log`) is recorded and compared. With vsync off it made no
  measurable difference (118.18 fps at 50 Hz, 118.26 at 60 Hz).
* **UT2003's `-benchmark` leaves four files per launch** (`Benchmark\Logs`,
  a 2.4 MB `Benchmark\CSVs` file, `Benchmark\Results`, `System\UT2003.log`).
  The run deletes the ones it created (`litter`) and never touches the
  player's older results.
* **Far Cry** runs `FarCryConfigurator.exe` before every start and auto-detects
  the hardware unless `System.cfg` holds a QUOTED `sys_firstlaunch = "0"`; an
  unquoted value is ignored (measured on .246 when it was staged). The bench
  writes a complete `System.cfg` (the game's own Very High preset) before every
  launch, starts `Bin32\FarCry.exe` directly (never `Play Far Cry.bat`, which
  resets `System.cfg` from the fleet template), and checks `log.txt` for the
  mode and the anti-aliasing the renderer really set up - an unsupported AA
  format falls back to a lower one without any error.

## After the card swap

1. Let Windows install the driver for the new card, and reboot through
   `scripts/fleet/safe-reboot.py` if it asks (check activation first).
2. `HWPROFILE` must name the new card and the SAME driver build as the
   baseline (`6.14.12.7061` = ForceWare 270.61 on the HP). A different build is
   a second variable; `compare` prints both drivers.
3. The desktop must be back at 1920x1080x32 at 60 Hz.
4. Run the same command with the new label, then `compare`.
