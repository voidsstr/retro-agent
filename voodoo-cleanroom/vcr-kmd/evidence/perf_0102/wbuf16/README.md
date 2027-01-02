# ICD 0.1.106-wbuf16: the chip's W-buffer for 16-bit play (clean-room lane, 2027-01-02)

**Status: built, NOT yet on hardware.** The step in this folder is PREPARED and has not run. Only its
`DRY=1` mode has run (`dryrun.txt`). The rules below were written before any run, and a run does not
change them. `gatesum.py` applies them.

## The question

At 16 bpp our ICD gives a 16-bit Z-buffer. Its steps are spent almost entirely near the eye, so at Quake
III / RtCW / Quake II view distances, surfaces a few units apart land on the same depth value. They
z-fight, and far geometry can show through. The Voodoo's FBI can instead store W: a 16-bit float
(4-bit exponent, 12-bit mantissa) of 1/W, taken from the vertex `oow`. Its precision is spread over the
view range much more evenly. **Does RETROGL_WBUFFER=1 fix visible depth faults in those games at 16 bpp,
break nothing, and cost nothing?**

The host model (`tests/native/test_icd_wbuf16.c`, the far-plane scene: near 4, far 8192, two planes 2
units apart, at 500 to 8000 units) says yes. Z16 gives both planes the same value at more than 3/4 of
the distances. W never does: it is at least 1 step apart everywhere, 2 or more at 4000 and 16 or more at
500. Near the eye, Z is the finer of the two. This step asks the real chip.

## Arms

| arm | DLL | switch |
|---|---|---|
| **Z** | 0.1.106-wbuf16 `584e701bb8005cf5d671eda99e1ad0a5` (fork `retro3dfx-0107-wbuf16` `20d4630`, `build_wbuf16.sh plain`) | `RETROGL_WBUFFER` unset: the Z-buffer, as 0.1.106 |
| **W** | the same DLL | `RETROGL_WBUFFER=1` |
| **A** | 0.1.106-pgo124h `5599d4d24d7e7fbc561f6a105bb03372` (the box's system ICD since perf_1229/deploy0106pgo) | the reference frame and the put-back |

Z and W are one DLL and one environment variable, so W against Z is the whole question. A is a PGO build
and Z a plain one. perf_0102/icd0107trilin showed that a build layout alone can move Quake II by 8 %, so
A's fps is not measured here. A takes a single frame, to show whether Z draws today's picture.

## What runs (about 1 h 30, one clean cfg 5 boot)

- **fps**: Quake III, RtCW and Quake II at 1024x768x16, each with the bench's pins (`checks/mkcells.py`).
  Rounds run Z1 W1 Z2 W2, each a warm run plus one timed run per title. The first piece safe-reboots.
- **frames** (`wbshot.py`, `vcrctl fbshot --clut`, so these are the colours the monitor gets, 1024x768x16
  with the 2D layer off). Quake III `demo four` frozen after 300 and 900 timedemo frames (views `q3a`,
  `q3b`). RtCW `wolfbench` after 300 and 600 (`rta`, `rtb`). Quake II `demo1.dm2` after 200 (`q2a`).
  Each view is taken as Z, W and Z again (`Zr`, the control). `q3a` is also taken as A.
  The views were picked without seeing the box, which is why there are four of them for Quake III and
  RtCW. The Quake II freeze (`paused 1` after N `wait` lines) is new and has not been seen to hold, so
  Quake II's frames are judged softly (below).
- Every piece and every shot keeps its own ICD log. The `wbuffer:` line says which depth mode drew.

## Decision rules

### Problems: any one makes the result INVALID

- **P1**: a piece has no log, or a timed cell printed no fps line.
- **P2**: a row names an ICD other than 584e701b, or a Glide other than the box's system32 one. Also
  INVALID: a piece with no row that names 584e701b.
- **P3**: an ICD log of a piece or a Z/W shot has no `wbuffer:` line, or has one that is not its arm's.
  - Z must log `wbuffer: RETROGL_WBUFFER=0 (fxwbuf.h) - the Z-buffer (0.1.106)`.
  - W must log `wbuffer: RETROGL_WBUFFER=1 (fxwbuf.h) - the W-buffer: ...`. A W line that gives any
    other reason means the switch did not apply, so W was not tested. The other reasons are: depth not
    16 bits, colour not 15/16, AA, and Glide not at 16 bpp.
  - An `[unknown value` note always counts as wrong.
  - An A shot whose log has a `wbuffer:` line was not drawn by 5599d4d2.
- **P5**: HWPROFILE `cpu.mhz`, or a row's `cpu_mhz`, is below 1950.
- **P6**: a title's Z2 differs from its Z1 by more than 3 %. The box drifted.
- **P7**: a Quake III or RtCW view has one of these faults:
  - a shot without `run.json`;
  - a shot that is not still: two captures that differ in more than isolated flip-race rows;
  - a missing `framecmp` line;
  - a control (Z vs Zr) that differs by more than 1,000 px, which means "same" cannot be told there.

  For Quake II the same findings are **notes**, and its view is left out of F1.

### The answer, judged only when there are no problems

- **F1. The W-buffer reaches the chip.** At least one Quake III or RtCW view differs Z vs W by at least
  2,000 px. If W changes nothing visible, this step has no evidence that it does anything.
- **S1. W costs little.** On each title, W's mean (two runs) is at least 0.97 x Z's mean. The chip reads
  and writes the depth buffer the same way in both modes. The only new work is a `grDepthBufferMode` call
  when the fog-coordinate source changes, so a larger cost is a finding.
- **F2. The look.** This rule is not automated, and it is the one that matters. Someone LOOKS at
  `shots/<view>_Z/fb1.png` against `shots/<view>_W/fb1.png` for every usable view (zoom in with NEAREST
  crops). They write `look.txt`, one line per view: `<view> better|same|worse <what was seen>`.
  - `better`: the W frame has visibly fewer depth faults: z-fighting on distant coplanar surfaces,
    far geometry poking through, decals or marks flickering into their walls.
  - `worse`: any new fault in the W frame. That includes the first-person weapon cutting into a wall,
    because Quake III and RtCW draw it with `glDepthRange(0, 0.3)` and the W-buffer ignores
    glDepthRange. It also includes a sky or far plane drawn in front of the world, and a broken
    polygon-offset decal.
  - `same`: no difference a player would notice.
  - PASS needs no view marked `worse` and at least one marked `better`.
- **Reported, not judged**: A vs Z on `q3a`. A PGO and a plain build of the same source can round a few
  pixels differently.

**PASS**: F1, S1 and F2 all hold. The W-buffer may then be offered as an opt-in for 16-bit play. Making it
a default is a separate step and the user's decision, and so is the planned comparison against llvmpipe's
picture. **NOT-PASS** names every failed rule. **LOOK PENDING** means F1 and S1 hold but `look.txt` has
not been written yet. `gatesum.py` exits 0 PASS, 1 NOT-PASS, 2 INVALID, 3 LOOK PENDING.

## How the W-buffer differs from GL (read this before the look)

These are the semantic differences, as documented in the fork's `fxwbuf.h`:

- **glDepthRange is ignored.** The chip stores 1/W, which does not pass through the viewport depth
  transform. id Tech 3's weapon depth hack (`glDepthRange(0, 0.3)`) therefore has no effect, and the gun
  can poke into walls it is pressed against.
- **Polygon offset is approximate.** Mesa's software offset moves `ooz`, which the W-buffer never reads,
  so under W the ICD gives the chip's `grDepthBiasLevel` round(factor + units) instead (clamped to
  16 bits, fill mode only). One unit there is one W-float step, not one Z step.
- **glClearDepth(d)** with d strictly between 0 and 1 is stored as a W-float. 0 and 1 stay nearest and
  farthest.
- **glReadPixels(GL_DEPTH_COMPONENT)** and swrast fallbacks see the raw W-float, not window Z.
- **Orthographic drawing** (w = 1) puts every primitive at one depth, and w < 1 saturates to nearest.
  2D layers drawn with depth test on may change order.
- **DOOM 3's split bias** (`FXCF_SPLIT_BIAS`) is now in W steps. This does not matter here, because DOOM 3
  runs at 32 bpp, where the switch never applies.
- The switch applies only to a context with 16-bit depth, 15/16-bit colour, no AA and Glide at 16 bpp.
  Every other context keeps the Z-buffer and says why in its `wbuffer:` log line.

## Run

```bash
DRY=1 bash voodoo-cleanroom/vcr-kmd/evidence/perf_0102/wbuf16/run_step.sh   # host only (dryrun.txt)
bash voodoo-cleanroom/vcr-kmd/evidence/perf_0102/wbuf16/run_step.sh         # the step, touches .124
```

Run either one from the repo root or from any directory inside the repo. The real run:

- waits for nobody to be at `.124` (boxbusy, up to 2 h);
- holds the box off autodeploy, by name;
- refuses a CPU below 1950 MHz;
- refuses unless the box is in one of its two known states;
- never writes system32's `glide3x.dll`;
- puts the ICD it found back from its EXIT trap (three tries), and then checks the box is as found.

`W_DIR` and `PGO_ARCHIVE` override where the DLLs are read from. After a LOOK PENDING result, write
`look.txt` and run `python3 gatesum.py <this folder>` again.

## Files

- `build_wbuf16.sh`: the builds (`ref106` reproduces 0.1.106 8b5f1da7 byte for byte; `plain` is
  584e701b). It uses `../icd0107trilin/icdcheck.py`.
- `run_step.sh`: the step. `gatesum.py`: the verdict, with `--selftest` (19 cases).
- `wbshot.py`: the frozen frames. It is trishot.py plus Quake II.
- `checks/mkcells.py`: the plan, written as `pieces.txt`, `shots.txt` and `cells_*.json` (`--check`).
  `checks/hwmhz.py`: the CPU clock check.
- `builds/`: the build records (toolchain, warnings, every check). `dryrun.txt`: the DRY run. `MD5SUMS`: the DLL (outside git) first, then this folder's files.

## Run of 2027-01-02 (about 1 h 30): INVALID

`gatesum.txt` has the whole list. `.124` was put back as found on `5599d4d2` (`box_state_after.txt`). The
result is INVALID for three reasons, each a fault in the step's design, not in the build:

- **P3: Quake II never gets a 16-bit depth buffer.** Every Quake II context, the "x16" fps cell and the q2a
  shots alike, logged `depth 24 bits, colour 32, Glide 32 bpp`. So `RETROGL_WBUFFER=1` correctly stayed
  on Z there. Each fps piece's ICD log keeps only its last context's line (Quake II). Whether W engaged
  for the Quake III and RtCW fps cells is therefore unproven, and the fps table (q3 +4.1 %, rt -4.1 % with
  one 80.4 run, q2 +1.6 %) shows noise, not W's cost.
- **P6/P7: drift and moving frames.** RtCW Z1 vs Z2 differed by 6.2 %. Most shots were not still.
- **The views cannot show the effect.** Both RtCW views froze on the multiplayer scoreboard ("Connection
  Interrupted", `sheet_rtb_zw.png`). Their 3,300 px difference is flip-race rows. Quake III's usable view
  (q3b) is a close corner (`sheet_q3b_zw.png`). W engaged there (`the W-buffer ... depth 16 bits`), and
  Z vs W differs by 103 px along edges, with no visible change. The W-buffer's case is distance
  z-fighting, and no view had any distance.

Look, recorded though no verdict is possible: q3b **same**. W draws correctly and nothing there is worse.

**A re-run needs:** single-player RtCW and open Quake III maps with long sightlines, frozen at a far
view; a per-context `wbuffer:` check in every fps piece; Quake II dropped, since its GL context is 32-bit on
this box; and three or more Z rounds, or ABAB, against drift.
