# Half-Life 1.1.0.8 on .243's Voodoo 2: OpenGL, Glide and Direct3D, measured (2026-12-22)

Voodoo 2 lane (clean-room stack: the arm with our Glide). The box is `.243` (N5R5L9): Compaq
Deskpro 2000, Pentium 166 (P54C), Windows held to the L2-cached 64 MB by `MaxPhysPage=4000`
(HWPROFILE reads 63 MB), Windows 98 SE, DirectX 7, Cirrus GD5436 at 800x600x16 for 2D, one
Voodoo 2, 3dfx kit 3.02.02 in SYSTEM, agent 1.106.2. The design is [`DESIGN.md`](DESIGN.md).
Runner: `voodoo-cleanroom/voodoo2/hlrun.py`, batches: `hlbatch.py`, tree check: `hlverify.py`,
tests: `tests/python/test_v2run_hl.py`.

An adversarial review re-derived the numbers and verdicts the same day. It accepted the
recommendation and **no library change**, and corrected six statements; this text carries
the corrections (see "The review", at the end).

## The answer

| arm | renderer only (ro), fps | as played (ap), fps | picture |
|---|---|---|---|
| a: MiniGL 1.45 over 3dfx Glide, **the staged launcher** | 25.602, 25.436 / 25.661, 25.459 / 24.944, 25.536 - mean **25.44** | 19.567\*, 20.347\* / 19.647, 20.545\* / 19.517, 19.540\* - mean **19.86** | the reference: smooth light glows, 4x4 dither |
| b: MiniGL 1.48 over 3dfx Glide | 25.328, 25.381 - mean 25.35 | 19.973, 20.559 - mean 20.27 | **worse**: light glows banded and warm |
| c: MiniGL 1.45 over our Glide (`glide2x_v2.dll` 79b8644c) | 25.147\*, 25.229\* - mean 25.19 | 19.922\*, 20.520\* - mean 20.22 | **worse** by default: 2x2 dither, glows banded and warm |
| d: `-d3d` | not timed: it draws on the **Cirrus**, not the Voodoo 2 | - | under 0.74 fps (a bound, not a timing) |
| e: software (`sw.dll`) | 10.030, 10.006 - mean 10.02 | 8.371\*, 8.582 - mean 8.48 | sharper texels, 8-bit banding, no filtering |
| a at **800x600x16** | 25.555, 25.466\* - mean **25.51** | 19.611\*, 19.499\* - mean **19.56** | as a, finer edges |

640x480x16 unless stated. Each figure is one `timedemo` of the same 1,102-frame demo, as the
engine's own `frames ... seconds ... fps` line reports it (every figure equals 1102 / seconds).
The three groups in row a come from three batches (`h1vp`, `h2` where a ran as arm x, `h4`
where it ran as arm v). **None of the runner's own polls** landed inside a timed demo
(`polls_during_demo` 0 on all 28), but two host services were not held off the box: see "What
the hold did not hold off". \* = Half-Life faulted at quit, after its fps line and its config
write: the number stands (see "The quit fault").

**Recommendation: keep the library's Voodoo launcher exactly as it is** -
`Play Half-Life - Voodoo.bat`, i.e. `hl.exe -gl -gldrv 3dfxgl.dll`, the tree's MiniGL 1.45 over
the system 3dfx Glide, 640x480x16 - and its Team Fortress Classic and Deathmatch Classic
siblings. **No library change.**

- **Speed: the three GL paths cannot be told apart.** By the design's rule (faster = every run
  above every run of the other arm, in both conditions) no Glide arm is faster than another.
  Within a batch no two GL arms' means differ by more than 1.55 %, against a 5.2 % spread
  inside one arm.
  - **a and b:** 1.45 beat 1.48 on both renderer-only runs of their batch (25.602/25.436
    against 25.381/25.328), by 0.2 % at the closest. Two runs against two land in a named order
    by chance one time in six. As played, 1.48 had the higher mean (20.266 against 19.957,
    +1.5 %), and the runs overlap.
  - **a and c:** a beat c on both renderer-only runs of their batch (25.661/25.459 against
    25.229/25.147), by 0.9 % at the closest. As played, ours had the higher mean (20.221
    against 20.096, +0.6 %), and the runs overlap.
- **Picture: the staged path is the best.** 1.48 and our Glide (as it ships today) both band
  the light glows. So the verdict is **no measurable speed difference, best picture.** The
  design's tie-break toward 1.48 (one MiniGL pin for Quake, Quake II, Hexen II and Half-Life)
  does not apply, because 1.48's picture is worse.
- **Software is 2.5x slower** (2.54x renderer only, 2.34x as played). **Direct3D does not reach
  the card.**

Means by batch (each arm's runs in the same batch, interleaved ABBA):

| batch | arms | ro means | ap means |
|---|---|---|---|
| `h1vp` | a / b | 25.519 / 25.355 | 19.957 / 20.266 |
| `h2` | x (= a) / c | 25.560 / 25.188 | 20.096 / 20.221 |
| `h4` | v (= a) at 640x480 / at 800x600 | 25.240 / 25.511 | 19.529 / 19.555 |

**800x600 measured no different, and is not adopted on this evidence (decision 12, the
user's call).** On this CPU-bound P166 it measured **no difference** from 640x480 in either
condition (ro 25.555/25.466 against 24.944/25.536; ap 19.611/19.499 against 19.517/19.540,
all in batch `h4`). The frames show the same scene with finer polygon edges. Five of its six
runs faulted at quit, after the fps line, so the numbers stand.
Why it waits:
- **Nobody has looked at the monitor at 800x600.** The frames are the Voodoo 2's framebuffer,
  not its video output. The user sees it on .243's monitor first.
- **The launcher reaches more than .243's Voodoo 2.** It is generated by
  `scripts/fleet/stage-win9x.py` (`HL_REG` and `hl_bat()`'s `-w/-h`) and serves Half-Life, Team
  Fortress Classic and Deathmatch Classic. Its gate, the `glide` capability, means any 3dfx card
  that is present with a driver (`agent/src/hwextra.c` `hx_find_present_3dfx`, any PCI
  device of vendor 121A). That admits a Voodoo 1 with a 2 MB framebuffer (800x600x16 with two
  colour buffers and Z needs 2.88 MB), any VSA-100 card, and the Win98 side of .124.
- **If the user approves it after the monitor check,** the only shape the review accepts is
  Quake's (`Q1V800.BAT`): an additional "Half-Life - 3dfx Voodoo 800x600" shortcut with its own
  `.reg`, generated in `stage-win9x.py`, with the 640x480 launchers and `HLV9X.REG` left as they
  are.

**Our Glide (decision 11, the user's) is not faster here and, as built, looks worse. It is not
deployed for Half-Life.** One environment setting brings its picture close (see "Our Glide's
dither"). Whatever decision 11 becomes, **a live `glide2x.dll` - ours or anyone's - never goes
into `HalfLife1`:**
- the game folder is searched before SYSTEM, so both copies of `3dfxgl.dll` (root and
  `gldrv\`) would bind to it on every box with the title;
- on a Win9x 3dfx box that is not a Voodoo 2, our Voodoo 2-only Glide finds no board and all
  three Voodoo shortcuts fail;
- NT boxes reach it through the "3Dfx Mini Driver" video option, and through `hl.exe`'s own
  `glide2x` probe (0x423b94) when `EngineGLDriver` is empty or reset;
- GAMESYNC never deletes it once shipped;
- it breaks the INERT NAMES rule in `scripts/fleet/stage-fleetres.py`.

## How firm the speed numbers are

- **Inside one arm the as-played runs spread 5.2 %** of their mean (the six runs of a:
  19.517-20.545, sd 0.46). That is more than three times the largest difference between two
  GL arms' means in one batch (1.55 %, a and b as played).
- **Drift.** As played, the runs rose through `h1vp` (a 19.57 -> 20.35, b 19.97 -> 20.56) and
  `h2` (19.65 -> 19.92 -> 20.52 -> 20.55) and were flat in `h4`. The ABBA order cancels a
  linear drift, not this much noise.
- **One warm-up artefact.** `h4`'s only warm-up ran at 800x600, and its first timed 640x480
  run (24.944) is the lowest run of a by about 0.5 fps. It pulls a's pooled renderer-only mean
  down by about 0.1 fps.
- **The resolution of the timed 3dfx-Glide runs is not proven run by run.** No
  `qconsole.log` prints a mode line. Per-run proof exists for c (our Glide's trace shows the
  open at 640x480 with 3 colour buffers) and for the shot runs (the size of every PNG). The
  timed 3dfx-Glide runs rely on the same command line and registry mechanism that the
  800x600 shot run proved.
- **The settings print before the demo runs before `config.cfg` is executed.** The print after
  the demo (`v2post.cfg`) is the record: `brightness` 1.0 (0.0 before), `volume` 0.8 (0.7),
  `gl_wateramp` 0 (0.3). It is the same in every arm, so it biases nothing.
- **What did hold:** the arms differed only in the intended file. a, x and v ran the same
  command line, MiniGL d3d7c67f, system `GLIDE2X` 33688d39, and (at 640x480) demo copy
  c8198a95 with a 640x480 viewport. b differs only by `-gldrv mgl148.dll` (4cfb7da7), and c only by the
  game-local `glide2x_v2.dll` (79b8644c). The sound condition is visible per run: ro logs carry
  `-nosound` and `FX_GLIDE_SWAPINTERVAL=0`, and only ap logs print `hisound` and `volume`.

### What the hold did not hold off

`deployhold.py` keeps only `retro-autodeploy` off a box. Two other host services kept talking
to `.243` through every batch, and neither reads the hold:
- **`retro-gameindex`** (the favourites agent): a probe at about :x1:14 and :x6:14 of every
  hour, and the per-title favourites reads, logged about 75 s later (:x2:28, :x7:28);
- **`retro-chat-daemon`**: its discovery pass, which probes the subnet, listed `.243` among its
  claimed agents every 10 min 12 s (12:15:02 ... 15:28:51).

[`host_contacts.json`](host_contacts.json) lists every contact from the two journals and, per
timed run, the contacts that fall inside the demo. Each run's launch time comes from the
runner's own records on the host clock (the journals' clock). The load time is bounded by the
warm-ups' polls to 4.0-20.2 s.
- **Counts:** 10 of the 28 timed demos certainly had a contact inside them, and up to 20
  possibly. Allowing a load time of up to 36 s (the slowest any run loaded, a shot run), 7
  were certain. The review counted 11 and 20; the difference is how the load time is bounded.
- **No arm bias is visible.** Every arm has runs with a contact certainly or possibly inside
  the demo, and the contacts do not line up with the slow runs. a's lowest renderer-only run
  (24.944) had none, and its highest (25.602) had one for certain. a's three lowest as-played
  runs (19.517-19.567) had one only possibly.
- **It is uncontrolled noise all the same.** For the next timed run on a fleet box, hold these
  two services off as well.

## Method

- **Demo:** `v2hl1.dem`, the c0a0 tram ride.
  - Recorded in the XP build VM. md5 `70d6dba4cc23b838dd9a6311016fb45e`, 678,355 bytes,
    1,098 network frames over 43.972 s.
  - Durable copies: `/home/voidsstr/.retro-fleet/v2-evidence/hl1222/v2hl1.dem`, and on the share
    under `Files/Games/Benchmarks & Tech Demos/Half-Life 1.1.0.8 - v2hl/`.
  - `timedemo v2hl1` renders 1,102 frames.
  - It is our own demo, so its numbers do not compare with the 1998-99 review figures, which
    used the reviewers' own demos (`DESIGN.md`, "Period reviews").
- **Command line (`RUN.BAT` in every run folder):**
  `hl.exe -nosierra -full -gl -gldrv 3dfxgl.dll -w 640 -h 480 -toconsole -nocdaudio -condebug [-nosound] +exec v2hl.cfg`.
  - `-gldrv mgl148.dll` for arm b. `-d3d` / `-soft` for d / e.
  - The runner also sets the HKCU `Software\Valve\Half-Life\Settings` mode and `EngineType`
    for the run, and puts them back after.
  - `v2hl.cfg` prints the settings, then runs the timedemo. `v2post.cfg` prints them again
    afterwards, and that second print is the record (see above).
  - Cvars on record in every log: `gl_ztrick 1`, `gl_overbright 1`, `gl_dither 1`,
    `gl_palette_tex 1`, `gamma 2.5`, `texgamma 2.0`, `lightgamma 2.5`, `fps_max 72`.
- **Conditions:**
  - **ro** = `-nosound`, plus `FX_GLIDE_SWAPINTERVAL=0` on GL.
  - **ap** = sound and vsync as the staged launcher leaves them.
  - The 5-6 fps between them is sound and vsync together. They were not separated.
- **Quiet window:** a warm-up per arm (`W` cells, untimed) measured when the fps line appeared.
  - The runner then stayed off the box for 1.15x that time: 74 s for 1.45 and our Glide, 65 s
    for 1.48. The ap cells waited 1.4x as long.
  - Every timed cell reports `polls_during_demo` 0. That counts the runner's own polls only.
- **Shots (`S` cells):** a separate run with `host_framerate 0.04` and engine snapshots at
  frames 119-121, 179-181, 359-361, 419-421, 539-541, 599-601, 719-721 and 899-901.
  - Every frame is named by frame number (`shots_by_frame`), so like frames are compared exactly.
  - `q1shots` `best_match` found offset 0 for every pair of GL runs.
  - The bar for "the same picture" is median 0 and at most 11 of 307,200 pixels differing by
    more than 8 in a channel. It is borrowed from Quake II's MiniGL comparison
    (`voodoo2/README.md`): 1.45 was not run against itself in GL here.
- **One hold** (`deployhold.py`) was refreshed before every cell. `GAMESYNC` was checked idle
  before every cell. A `WINLIST` was taken before and after every run, and Windows' own
  dialogs were closed with their own buttons. After a Glide run that ended badly, the
  `glreset9x` recovery ran.

## Played as recorded, the demo drew a 400x300 view - every batch before 13:44 is superseded for GL

The demo was recorded by the **software** renderer at 400x300 (`viewsize 120`). Every network
frame's `demo_info` carries `ref_params.viewport = 0,0,400,300`.

- **`hw.dll` (GL and Direct3D) draws the 3D view into that viewport.** Played as recorded, every
  GL frame was a 400x300 corner of the 640x480 screen, with stale console text around it
  (`gl_ztrick 1` never clears). See
  [`compare/f420_viewport_as_recorded_vs_rewritten_145.png`](compare/f420_viewport_as_recorded_vs_rewritten_145.png).
- **`sw.dll` ignores it.** Its frames are identical with and without the rewrite: 0 px on all
  24 frames ([`compare/soft_recorded_vs_rewritten_viewport.json`](compare/soft_recorded_vs_rewritten_viewport.json)).
  Those are two runs from different batches, so the same comparison also shows that playback
  under `host_framerate` is deterministic.
- **The fix.** `hlrun.py --demo-viewport mode` (the default) plays a per-run copy with every
  viewport rewritten to the run's mode.
  - 1,098 frames, 3,294 bytes changed, same length.
  - The copy's md5 is 640x480 `c8198a9508bba85ca0d782ce7eeeb0f3` and 800x600
    `e77d39a63bd6a64fc6f73a55a09bcacb`. The source stays `70d6dba4`.
  - Each `results.json` records both md5s and the viewports.
- **Speed did not change** with the view's size: a_ro was 25.218/25.476 at 400x300 and
  25.602/25.436 at 640x480. The P166 is the limit.
- **Superseded:** `batch_*_h1w`, `_h1` (x3), `_h1wb2` and `_s1`. They are kept, because they
  hold the Direct3D proof, the first fault captures and the as-recorded frames. Valid: `s2vp`,
  `h1vp`, `h2`, `h4`, `s3dith`.

## Direct3D (`-d3d`) does not use the Voodoo 2

`batch_20261222-123152_h1/20261222-130350_dproof`:
- `gl_dump` reports vendor `cirrusmm.dll`, renderer `Cirrus Logic 5436 PCI`, version 6.0. That
  is the 2D card's own Direct3D driver. `hw.dll` creates its DirectDraw object with
  `DirectDrawCreate(NULL, ...)` (at 0x10056eaa), which is the primary display, and on `.243` the
  primary display is the Cirrus.
- The agent's GDI screenshots (`screen_090s.png`, `screen_180s.png`, `screen_300s.png`) can only
  see the 2D card, and they show the tram ride being drawn. In 180 s the demo had covered the
  first stretch of the tunnel: slow progress, not a hang.
- The demo had not finished after 1,500 s (1,102 frames, so under 0.74 fps). That is a bound,
  not a timing: the runner polled the box 150 times during it. hl.exe was killed: it was
  spinning, with no dialog.
- Valve's readme says the same ("Half-Life does not support Direct3D on Voodoo cards"). Arm d
  was not timed.

## What each renderer's picture shows (like frames compared)

These are framebuffer facts. The captures read the frame before the Voodoo 2's gamma table and
video filter, and nobody has looked at the monitor.

- **1.45 over 3dfx Glide (a):**
  - Bilinear filtered throughout: distant wall textures are soft, close-ups are smooth.
  - A fine **4x4 ordered dither** over every dark area (16-bit). Recovered from the frames:
    the residual pattern repeats every 4 pixels, not every 2.
  - Ceiling-light glows are smooth and white, like software's.
  - No mip seam stood out in the 24 frames, and nothing present in software is missing.
  - Sheets:
    [`compare/f420_145_vs_soft.png`](compare/f420_145_vs_soft.png),
    [`compare/f420_145_vs_soft_x3.png`](compare/f420_145_vs_soft_x3.png),
    [`compare/f420_f180_f540_regions_a_b_c_soft_x3.png`](compare/f420_f180_f540_regions_a_b_c_soft_x3.png).
- **1.48 over 3dfx Glide (b):**
  - Identical to 1.45 almost everywhere, with the same 4x4 dither.
  - The **light glows band into contour stripes and turn orange-brown**. At frame 420, pixel
    values down the glow read neutral greys (`686868`, `707068`) under 1.45 and warm ones
    (`685c50`, `605848`) under 1.48.
  - Against 1.45: median 2, worst 732 px (frame 421), which fails the bar
    ([`compare/vp640_a145_vs_b148.json`](compare/vp640_a145_vs_b148.json)).
  - Crops: [`compare/lightglow_f360_f420_145_148_soft_x4.png`](compare/lightglow_f360_f420_145_148_soft_x4.png).
  - Cause not proven; the dither is not it. Gamma is not it either: neither MiniGL imports a
    Glide gamma call, so a and b share 3dfx's Glide and its ramp.
  - **1.48 special-cases the exe name.** At `0x1000b940` it searches `GetModuleFileNameA`'s
    answer for `hl.exe` and `heretic2.exe` and, on a match, clears a flag (`0x10021c78`).
    - The flag changes its window-focus handling. When `hl.exe` loses the focus, 1.48 closes
      Glide (`grSstWinClose`), and on regaining it reopens it (`grSstWinOpen`) and reloads its
      state. Other programs get `grSstControl` instead.
    - Its two tests of the flag in `glBegin` / `glEnd` are dead code. They also need a state
      word (`0x100263d0`) that this build writes once, with 0, and never sets.
    - So the flag does not change what it draws. Its only Glide import beyond 1.45's is
      `grTexMaxAddress` (from the two import tables).
    - Arm b is therefore 1.48 as `hl.exe` really gets it. It ran without trouble.
- **1.45 over our Glide (c):** see "Our Glide's dither".
  - Against 1.45 over 3dfx Glide: median 22, worst 601 px, failing the bar
    ([`compare/vp640_a145_vs_c145_ourglide.json`](compare/vp640_a145_vs_c145_ourglide.json)).
  - The same glow banding and warm cast as 1.48:
    [`compare/lightglow_f360_f420_145_3dfxglide_vs_ourglide_x4.png`](compare/lightglow_f360_f420_145_3dfxglide_vs_ourglide_x4.png).
- **Software (e):**
  - Point-sampled. Texels are big blocks up close (the tram window frame) and sharp, noisier
    detail at a distance.
  - Dark gradients band in 8-bit steps of the colormap, with no dither.
  - The lighting differs slightly: the strip-light fixture at frame 420 is brighter.
  - Same geometry and the same moment as GL (the "Yahn Bernier" credit sits on frame 420 in
    every renderer).
- **800x600 (a):**
  - The same scene at the same moment, filling the screen.
  - Polygon edges step finer (the pillar at frame 180, the window frame at 540).
  - Texture detail is unchanged, because HL's textures are the limit (`gl_max_size 256`).
  - The glow is the same smooth white.
  - Sheets: [`compare/f420_145_640_vs_800.png`](compare/f420_145_640_vs_800.png),
    [`compare/f420_f540_f180_145_640_vs_800_zoom.png`](compare/f420_f540_f180_145_640_vs_800_zoom.png).
- **Gamma is not in any frame.** What can be said:
  - `hw.dll`'s `QGL_Init` (0x10061e90) sets `SSTV2_GAMMA`, `SST_GAMMA` and `SSTH3_GAMMA` to 1.0
    only when its **second** argument contains `3dfxgamma` (a strstr, 0x1001e3d0). Its first
    argument is the GL driver's file name. Nothing in the tree or on the launch line supplies
    `3dfxgamma`: a case-insensitive search of the whole staged `HalfLife1` tree finds the string
    only in `hw.dll`'s own test. So that override did not run, and each Glide applies its own
    gamma. This corrects the design, which read the condition the other way round.
  - .243 keeps `SSTV2_RGAMMA/GGAMMA/BGAMMA = 1.30` under
    `HKLM\Software\3Dfx Interactive\Voodoo2\Glide`. That is the key our Glide's
    `sst1InitGetenv` reads (`init/parse.c`, `REGSTR_PATH_GLIDE`).
  - So both Glides should be at 1.30. Nobody has confirmed that at the monitor, and our Glide's
    ramp (arm c) was never compared with 3dfx's.

## Our Glide's dither: 2x2 with no blend dither-subtraction by default

Our Voodoo 2 Glide is built from 3dfx's GPL source. In `glide2x/cvg/glide/src/gpci.c`,
`GLIDE_GETENV("SSTH3_ALPHADITHERMODE", 1)` sets `disableDitherSub` for every value but 3, and
unset reads as 1. `grDitherMode` (`gglide.c`) then gives **2x2 dither (`SST_DITHER2x2`) and no
alpha-blend dither subtraction (`SST_ENDITHERSUBTRACT` cleared)**. Mode 3 restores 4x4 with
subtraction. 3dfx's retail kit renders a 4x4 pattern. This was read in the tested DLL's own
source: fork `voodoo2-g3` `9b594e6`, which `79b8644c` was built from (`voodoo2/out/BUILD.txt`).

- **The pattern, from the frames:** flat 8x8 blocks of 8 frames per arm, residual averaged by
  pixel position mod 4.
  - Mismatch against the same table shifted by 2: 0.44 (3dfx Glide), 0.43 (1.48), **0.13 (our
    Glide)**.
  - So ours repeats every 2 pixels.
- **One shot run with `SSTH3_ALPHADITHERMODE=3`** (`batch_20261222-152214_s3dith`):
  - The pattern becomes 4x4 (0.441).
  - The glows come out smooth and white:
    [`compare/lightglow_f360_f420_3dfxglide_vs_ourglide_default_vs_dithermode3_x4.png`](compare/lightglow_f360_f420_3dfxglide_vs_ourglide_default_vs_dithermode3_x4.png).
  - Against 3dfx Glide: median 3 px, worst 319 (frame 421, at most 32 levels in one channel)
    ([`compare/vp640_a145_vs_c145_ourglide_dithermode3.json`](compare/vp640_a145_vs_c145_ourglide_dithermode3.json)).
  - Close, but not under the bar.
  - The speed with that setting was not measured.
- **How this explains the glows** (a likely mechanism, not proven): HL's blended passes
  (`gl_overbright 1`, the additive glow sprites) re-read the 16-bit framebuffer. Without
  dither subtraction the dither error accumulates per channel (5-6-5), giving bands and a
  colour cast.
- **If our Glide ever ships to a Voodoo 2 (decision 11),** its default should be 4x4 with
  subtraction, or the launcher should set the variable. Not changed here.
  - **Later the same day it was** (fork `eb967c4`, 12-22 16:53): our Glide now answers `grDitherMode`
    as 3dfx's does - 4x4 with subtraction when asked, as Half-Life's MiniGL asks - and the Quake II
    `glide2x.dll` carries it (`f469ceea`, then `cff8df2d`). Half-Life was not re-measured on it
    (`../dither1222/README.md`).

## Two runs our Glide stopped on: hl.exe's own "Loading..." window, not an error

The first two warm-ups over our Glide (`batch_20261222-142749_h2`,
`batch_20261222-143054_h2wc`) were stopped when the runner saw a `#32770` titled "Half-Life"
mid-demo.

- **What the window was:** its text dump
  (`batch_20261222-143054_h2wc/20261222-143054_Wc_ro/dialog_during_wintext.txt`) shows
  hl.exe's own WON-launcher window: 640x480 at 0,0, picture buttons, no text.
- **The photograph** (`dialog_during.png`, via GDI on the 2D card) shows its "Loading..." screen.
- **The demo was not harmed:** in the second run it finished all the same (`1102 frames
  47.328 seconds 23.284 fps` in its `qconsole.log`; a warm-up, untimed).
- **Runner change:** `hlrun.py` now photographs and reads any dialog that appears during a run
  (`dialog_during_N.png` / `_wintext.txt`). It records this launcher window as a note
  (`launcher_menu_seen_s`) rather than stopping. Tests:
  `test_hl_exe_menu_is_not_an_error`, `test_dialog_texts_keep_the_message`.
- **Afterwards:** the window was not seen in any of the 7 later runs over our Glide (no
  `launcher_menu_seen_s` in their `results.json`).

## The quit fault (every renderer, after the numbers)

The dialog reads "HL caused an invalid page fault in module KERNEL32.DLL at 0167:bff9dfff". It
came up at quit:
- in 26 of 60 runs (24 closed by the runner, plus two early 1.48 warm-ups that stopped at the
  same dialog);
- in every renderer (1.45, 1.48, our Glide, software) and both conditions;
- always after the fps line and the config write.

Counted from every `results.json`:

| demo viewport | runs | faulted at quit | clean | killed |
|---|---|---|---|---|
| as recorded | 20 | 11 | 8 | 1 |
| rewritten | 40 | 15 | 23 | 2 |

The three kills are the Direct3D proof and the two runs stopped by the launcher window above.

- **What the address is.** In .243's `KERNEL32.DLL` 4.10.2222 (md5
  `375b0813980ae17dcc689e913ab9dd7b`), bff9dfff is the `int3` right after **kernel32's own call
  that raises a non-continuable access violation**, i.e. that call's return address:
  `push 0; push 0; push 1; push C0000005h; call bff767d3`, at bff9dfef-bff9dffa.
  - It sits 0x4CB bytes past the `UnhandledExceptionFilter` export (bff9db34), before the next
    export.
  - So the dialog names where Windows re-raised the fault, not the code that faulted.
  - The original fault site is not in the dialog. The cause is not found.
- **How the runner handles it.**
  - The runner photographs the dialog (`fault_1.png`, `fault_2.png` with Details), keeps its
    text (`fault_wintext_*.txt`) and closes it with **its own Close button**. It never uses
    PROCKILL.
  - After a GL fault it runs `glreset9x` (every one answered "OK: Glide opened and closed on
    board 0 - the passthrough is back on the 2D card").
  - The batch then goes on.
- **Effect on players:** a player of the staged launcher can meet the same dialog when quitting
  (4 of 14 quits of 1.45 over 3dfx Glide at 640x480 - arms a, x and v, shots included - with
  the rewritten demo; 5 of 6 at 800x600). It does not change the recommendation, because every
  arm has it, but it is an **open defect of the staged path on `.243`**.

## The box afterwards

- **The tree matches the library** ([`verify_after.json`](verify_after.json), `ok: true`, read
  with `DOWNLOAD`, compared with `/mnt`):
  - `hl.exe` 77cce992, `hw.dll` 374a87fd, `sw.dll` 8dca902e;
  - `3dfxgl.dll` and `gldrv\3dfxgl.dll` d3d7c67f;
  - `valve\config.cfg` 39574ac6, `valve\autoexec.cfg`, `HLV9X.REG`, the Voodoo launcher,
    `DESKFIX9.EXE` and `install.reg` all equal to the library.
  - **No `opengl32.dll`, no `glide2x.dll`** (neither is in the library), no `mgl148.dll`, no
    run file.
  - SYSTEM's `GLIDE2X.DLL` is the kit's (33688d39) and was never touched.
  - Same result before the runs: [`verify_before.json`](verify_before.json).
- **Files that were there before the runs and stay:**
  - `valve\qconsole.log` (md5 `9e29359a`, not ours). It was saved before every run, put back
    after, and is copied here as [`preexisting_valve_qconsole.log`](preexisting_valve_qconsole.log).
  - `valve\voice_ban.dt`, which the game itself rewrites at every quit. It is not in the
    library and not the runner's.
- **Registry:** HKCU `Software\Valve\Half-Life\Settings` reads as before the first run -
  1024x768x32, `EngineType 1`, `EngineGLDriver Default`, no `EngineDLL`. The CD key value is
  never printed or written by the runner: its records hold a keyed fingerprint.
- **Desktop:** no `#32770` up, no hl.exe running. `RETRO_CHAT.EXE` was not running before the
  batches and was not started. The deploy hold is released.
- **XP build VM** (used to record the demo):
  - Its HKCU and HKLM Valve settings were put back value for value from the copy saved before
    `install.reg` was merged: 15 and 1 values identical.
  - The 9 values the game had added were removed. This was done with a `.reg` uploaded,
    merged and deleted, never `REGWRITE`.
  - The scratch tree `C:\HL1222` was removed.

## Open

- **Decision 12 (the user's):** look at 800x600 on `.243`'s monitor; if approved, an additional
  800x600 shortcut as above, never a change to the shared 640x480 launcher.
- **Decision 11 (the user's):** how our Glide could reach a title beyond Quake II. For Half-Life
  it is not wanted on this evidence. Its dither default was fixed after this run (fork `eb967c4`,
  above), so the default now matches 3dfx's 4x4; a Half-Life run on it has not been made.
- **The quit fault's real site** is unknown (an open defect of the staged path).
- **Gamma at the monitor**, and whether our Glide's ramp equals 3dfx's.
- **Hold `retro-gameindex` and `retro-chat-daemon` off the box** in the next timed campaign.
- **Period numbers** need the reviews' own demos; ask before sourcing them.

## Evidence index

Every run folder holds `results.json`, `qconsole.log`, `RUN.BAT`, `v2hl.cfg`, `v2post.cfg`, and
`config.cfg.before` / `.after_run`. Shot runs also hold `shot_NNNN.png`. Runs over our Glide also
hold Glide's `trace.log`. Fault runs also hold `fault_*.png/.txt`. Each batch folder has
`batch.json`, `batch.csv` and the per-cell runner output `NN_<cell>.out`.

| batch | what | status |
|---|---|---|
| `batch_20261222-121549_h1w` | warm-up 1.45 (23.237) | demo as recorded |
| `batch_20261222-121820_h1`, `-122356_h1wb2`, `-122731_h1` | 1.48 / software warm-ups, first fault captures | demo as recorded; stopped on the fault (runner fixed since) |
| `batch_20261222-123152_h1` | 12 timed cells + the Direct3D proof | demo as recorded: GL superseded; d3d proof valid |
| `batch_20261222-133056_s1` | shots 1.45, 1.48, software | demo as recorded (400x300 GL view) |
| `batch_20261222-134449_s2vp` | shots 1.45, viewport rewritten | valid |
| `batch_20261222-134747_h1vp` | **H1**: 1.45, 1.48, software x 2 conditions x 2, shots 1.48 + software | valid |
| `batch_20261222-142749_h2`, `-143054_h2wc` | our Glide warm-up, stopped on hl.exe's Loading window | see above |
| `batch_20261222-143354_h2` | **H2**: 1.45 (x) against 1.45 over our Glide (c) x 2 x 2, shots c | valid |
| `batch_20261222-145742_h4` | **H4**: winner at 640x480 and 800x600 x 2 x 2, shots at 800x600 | valid |
| `batch_20261222-152214_s3dith` | shots c with `SSTH3_ALPHADITHERMODE=3` | valid |
| `compare/` | pixel comparisons (`*.json`) and the sheets named above | |
| [`host_contacts.json`](host_contacts.json) | the host services' contacts with `.243` and which timed demos they fall in (the review's check, recounted) | |
| `vm/` | the XP build VM runs that proved the runner and recorded the demo | committed earlier |

The share copy's `README.txt` beside the demo now says that the demo carries a 400x300
viewport, and how the runner rewrites it (md5 `e180152024fc68f6e61036d0302b0c01`, verified
through `/mnt`; the demo itself is unchanged, `70d6dba4`).

## The review

An adversarial review re-derived the work from the committed evidence, the share, the host's
journals and disassembly, without contacting `.243`.

- **Accepted:** the recommendation, and **no library change**: no 800x600 in `HLV9X.REG` or
  `hl_bat()`, never a live `glide2x.dll` in `HalfLife1` (both above).
- **Corrected:**
  - "the staged path is the fastest as-played arm" became "no measurable speed difference,
    best picture": the staged arm had the lower as-played mean in both of its batches;
  - "no poll of the box landed inside any timed demo" holds only for the runner's own polls
    ("What the hold did not hold off");
  - 800x600's as-played mean is 19.56, not 19.55;
  - kernel32's raising sequence starts at bff9dfef, not bff9dff1 (re-read from the DLL for
    this text);
  - the `3dfxgamma` test is on `QGL_Init`'s second argument, not a "driver string";
  - Direct3D's "under 0.74 fps" is a bound with 150 runner polls inside it.
- **Confirmed:**
  - all 28 fps values equal 1102 / seconds, and the means;
  - the arms differed only in the intended file;
  - the picture verdicts (the reviewer looked at the crops and sheets);
  - our Glide's dither default, from source;
  - the gamma condition's correction, the kernel32 re-raise, the Direct3D device;
  - the restored box (`verify_after.json`).
  - Its test run gave 263 passed and 4 skipped across the `test_v2run_*` / `test_voodoo2*`
    set. From a clean `git archive` of `b021f110` it gave 96 passed, so the commit does not
    depend on another agent's uncommitted files. `test_no_committed_secrets.py` passed.
  - `b021f110` holds no DLL, EXE, BMP, demo or sound file. The CD key appears only as a keyed
    fingerprint.
- **Added:**
  - 1.48's `hl.exe` case is window-focus handling, not rendering;
  - the spread, drift and warm-up notes;
  - the resolution and settings-print caveats;
  - the borrowed noise floor and the gamma-ramp caveats;
  - the reach of the `glide` gate, which rules out a shared 800x600 launcher.
- **Re-checked for this text** against the binaries the runs used:
  - `hw.dll` 374a87fd: the `DirectDrawCreate(NULL, ...)` call and the `QGL_Init` gamma block;
  - `hl.exe` 77cce992: the `glide2x` probe;
  - MiniGL 1.45 d3d7c67f and 1.48 4cfb7da7: the import tables, and the code the `hl.exe` flag
    gates;
  - `KERNEL32.DLL` 375b0813: the raising sequence;
  - the dither default, in the source of `79b8644c` (`9b594e6`);
  - the quit outcomes and the runs over our Glide, from every `results.json`;
  - the `glide` gate, in `agent/src/hwextra.c`.
  - The contact count was recounted from the journals into
    [`host_contacts.json`](host_contacts.json).
- **Corrected while re-checking** (statements of `b021f110` the review did not flag):
  - the staged path's quit-fault rate: "9 of 20" counted the six 800x600 runs; at 640x480 it
    is 4 of 14;
  - the runs over our Glide after the two stopped ones are 7, not 9.
