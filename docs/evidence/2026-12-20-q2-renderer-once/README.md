# Quake II loads its renderer ONCE, with the driver the launcher names (2026-12-20)

Staged library, `Quake2Complete` (XP launchers) and `Quake2Win9x`, plus the LAN-party
launchers that start Quake II. Measured on `.240` (XP, Athlon 64 3300+, Radeon X1950 Pro,
1080p panel, agent 1.106.2) through the staged launchers, with `tools/q2xpcheck.py`.
The model these runs are checked against is `tests/python/test_q2_renderer_once.py`.

## What was wrong

Quake II 3.20 loads `ref_<vid_ref>.dll` in `VID_Init`, BEFORE it runs `autoexec.cfg`
(`FS_ExecAutoexec` comes after `CL_Init`). The library set the renderer in `autoexec.cfg`:

    set vid_ref "gl"
    set gl_driver "opengl32"
    set gl_mode "6"
    set vid_fullscreen "1"

and `fleetres.cfg`, exec'd at its end, then set the box's own mode. So:

- **A second load at every mode but 6.** `gl_mode` 9 → 6 → 9 leaves the cvar marked
  modified (Quake II marks a change of the STRING, not of the final value), and the
  first `R_BeginFrame` sets `vid_ref->modified`, which loads the whole renderer again.
  On `.124` every bench start at a mode other than 1024x768 paid it: 121 committed logs
  at mode 6 show one load and 43 at other modes show two (`test_every_committed_v5_log_splits_by_mode_6`).
- **The first load used whatever the LAST run saved.** `gl_driver` set in the autoexec
  arrived only for that reload. After a run that saved `gl_driver 3dfxgl`, the start on
  `.240` failed to load it, fell to `ref_soft` at 320x240 windowed, and reached OpenGL only
  through the reload (`before_wrongdriver`: three loads).

## The fix

Each launcher puts the renderer on its command line, which Quake II applies after
`config.cfg` and before `VID_Init` (`Cbuf_AddEarlyCommands`), and the autoexec sets none
of it (`scripts/fleet/stage-fleetres.py` `Q2_GL_START`, `q2_renderer_autoexec`):

    start "" quake2.exe +set vid_ref gl +set gl_driver opengl32 +set gl_mode %FR_Q2WIDE% +set vid_fullscreen 1

The Win9x launchers do the same with `gl_driver 3dfxgl` (437962d0), and so do the
LAN-party round launchers and the join line (`scripts/fleet/lanparty.py`,
`lanparty_titles.json`).

## The runs

Every run starts from the staged launcher (`Quake II.bat`, i.e. FLEETRES.BAT and its
FAVAPPLY hook) unless marked "direct". `config.cfg` is planted per `--saved` and put back
byte for byte afterwards (`config_<label>_before.cfg` is what the box had).

| label | launcher | autoexec.cfg the engine read | saved config | loads | renderer |
|---|---|---|---|---|---|
| `before_typical` | old | old (library) | typical | **2** | Radeon, mode 9 both times |
| `before_wrongdriver` | old | old (library) | `gl_driver 3dfxgl` | **3** | could not load 3dfxgl → soft 320x240 W → Radeon |
| `after_typical` | new | **old + favourites, put back by FAVAPPLY** | typical | 2 | Radeon twice |
| `after_wrongdriver` | new | same | `gl_driver 3dfxgl` | 2 | Radeon twice - the driver choice already holds |
| `after_soft` | new | same | `vid_ref soft` | 2 | Radeon twice |
| `after_nocin` | new | same, `d1` without the cinematic | typical | 2 | (its JSON says 1: see below) |
| `after_khz22` | new | same, `s_khz 22` | typical | 2 | rules out the cinematic's sound restart |
| `bisect_mode3`..`9` | **direct** | same | typical, `fleetres.cfg` = mode N | 2, **1 at mode 6** | the autoexec's `gl_mode "6"` is the reload |
| `fixed_typical` | new | **new (library)** | typical | **1** | Radeon, mode 9, 1920x1080 FS |
| `fixed_wrongdriver` | new | new (library) | `gl_driver 3dfxgl` | **1** | Radeon, mode 9 |
| `fixed_soft` | new | new (library) | `vid_ref soft` | **1** | Radeon, mode 9 |
| `fixed_settled` | new | **new + favourites, merged by the host at 13:33** (4935 B); launched 13:43 | `gl_driver 3dfxgl` | **1** | Radeon, mode 9 - the merge keeps the fix (`carries_the_library` true) |

Each `<label>_15s.png` is the screen 15 s after the start, Quake II's demo. Every launcher
run is fullscreen at 1920x1080 (the JSON's `shot.size`); each bisect run is at its own mode,
except mode 5 (960x720), which the Radeon refused fullscreen (`calling CDS: failed`), so Quake II
ran it windowed - its load count is still two. The frames are kept as 480-wide thumbnails,
except `fixed_wrongdriver_15s.png` at full size - the case that used to start in software.

## The detour: the favourites agent put the old autoexec back

The first redeploy (12:41-12:44; `redeploy_md5.json`, read at 12:44:10) left all eight
files equal to the library, and the first launch afterwards (12:44:15) still loaded twice. The bisect by mode found
why. The box's `baseq2\autoexec.cfg` was no longer the library's: it was the favourites
agent's staged payload, the OLD autoexec plus the favourites block, and FAVAPPLY had put
it back at that launch because the host had listed the library's NEW copy among the
states it may replace. Details, and the files as the box held them, in
`favs_revert/README.md`. Fixed in the host agent (`45be1a16`); after its first pass
struck the stale entry (13:27) and a GAMESYNC delivered the library file again (13:30),
the three `fixed_*` runs load once.

## Tool notes

- `tools/q2xpcheck.py`: see its docstring. `--line` starts `quake2.exe` directly from a
  throwaway batch in `C:\RETRO_AGENT` (no launcher, no FAVAPPLY); `--fleetres` plants a
  `fleetres.cfg` for the run and restores it.
- **Count loads anywhere on a line.** The load banner can follow the CR-overwritten loading
  plaque on ONE line (`...maps/base2.bsp------- Loading ref_gl.dll -------`). The JSON
  verdicts written before 13:00 used a `^`-anchored count, so `after_nocin.json` says 1 for
  a log that holds 2. The tests count from the logs, unanchored.
- Stock 3.20 `qconsole.log` prints no LoadLibrary line, so the driver shows as
  `GL_RENDERER` and a failed one as `ref_gl::R_Init() - could not load "<driver>"`.
