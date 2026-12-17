# DOOM 3's cube-mapped sky on `.124`: the viewpoints, a crash in ICD 0.1.94, and its cause (2026-12-17, clean-room lane)

**Why this exists.** ICD 0.1.94's face mode (`RETROGL_CUBEMAP=face`) draws DOOM 3's cube maps on the
VSA-100 one face at a time. Its picture had been judged on glass only: `demo1` never goes outdoors
(`../../perf_1216/facesky/README.md`), so no sky had been seen. This directory finds viewpoints with
the sky in view, captures them with the defaults (`skip`, which drops cube draws) and with face mode,
and compares the two. The first capture stopped at a crash in the ICD in both arms; the crash is a
DOOM 3 bug that our software T&L turned into a fault, and ICD 0.1.95 is the fix.

## 1. The viewpoints - found from the map data, checked independently

- `tools/find/` (ray casts over the maps' `.proc` and `.map` data, material lookups in the `.mtr`
  files of `base/pak000-007.pk4`) picked viewpoints where a sky material - a `cameraCubeMap` stage
  with `texgen skybox` - is the first surface hit for a large share of the frame, on a walkable
  surface, with nothing scripted able to sweep into view. Results: `find_results/`.
- `tools/verify/` is an independent check of each one (eye inside no brush, the floor under it, the
  sky share recomputed by separate pipelines, the material quoted from its pk4, movers, fog and
  particles that a static cast cannot see): `verify_results/`, and both together in
  `find_verify.json`.
- `spots.json` is the list captured:

| id | map | sky share (first hit) | kind |
|---|---|---|---|
| `hell1_a` | `game/hell1` | 0.82 | sky (`hellsky4`) |
| `hell1_b` | `game/hell1` | 0.94 | sky |
| `commoutside_a` | `game/commoutside` | 0.27 | sky over Mars terrain |
| `mc_underground_a` | `game/mc_underground` | 0.29 | sky over Mars terrain |
| `delta1_a` | `game/delta1` | 0 (0.35 glass with sky behind) | glass + sky |

- `masks/` holds each viewpoint's predicted classes (sky / glass with sky behind / glass / rest),
  ray-cast at the capture's 1024x768 by `masks/mask.py` (`masks/masks.out`), which
  `compare_d3sky.py` uses to say whether the pixels face mode changes are where the sky is.

## 2. The capture - `d3shots_spots.py`

Every command goes in `base\d3spots.cfg` (`shots/*_d3spots.cfg`): per map `map`, `wait 300`, `god`,
`notarget`, `noclip`, then per viewpoint `setviewpos X Y Z YAW`, `wait 90`, `screenshot`; HUD and gun
hidden. The tool stages the given ICD as `system32\retroicd.dll` for the run and puts the box's own
back afterwards (`retroicd_box_original.dll` is that copy, kept beside the script and not committed).
1024x768x32, cfg 5, no AA, `image_useNormalCompression 1`, `r_skipParticles 1`.

## 3. First run (`run_d3sky.sh`, ICD 0.1.94 `679f8c11`, DOOM 3's defaults): DOOM 3 died in the ICD in both arms

| arm | screenshots | ended | Dr. Watson (`shots/drwtsn32_*.log`, dumps `shots/user_*.dmp`) |
|---|---|---|---|
| `skip` | 3 of 5 (`hell1_a`, `hell1_b`, `commoutside_a`) | 503 s, after `mc_underground` loaded | 01:16:14, access violation at `retroicd+0x94555` (`mov eax,[edi+esi]`): the compaction's gather (`TNLC_GATHER(4)`, `tnl/t_array_api.c`) |
| `face` | 2 of 5 (`hell1_a`, `hell1_b`) | 372 s, after `commoutside` loaded | 01:22:28, access violation at `retroicd+0x8b9fa` (`movzx ecx,byte ptr [edx]`): Mesa's colour import (`_trans_4_GLubyte_4f_raw`) |

(The image base is `0x63380000`; `drwtsn32_face.log` also holds the 01:16 record, because Dr. Watson
appends.) Both faults are reads of a **vertex-colour array of unsigned bytes**, past the memory it
lives in, at the first outdoor Mars viewpoint each arm reached - terrain whose sand/rock blend DOOM 3
draws by vertex colour.

**What face mode drew before the crash** (`compare_face.txt`, `sbs_face_*.png`, `agree_face_*.png`):
at `hell1_a` the sky region (82 % of the frame) is black in `skip` (luminance 0.0) and drawn in `face`
(5.5; `hellsky4` is a dark sky); 100 % of the changed pixels lie inside the predicted classes. At
`hell1_b` (sky 94 % of the frame) 99.8 % do. The picture is judged below once the whole run exists.

## 4. The cause - DOOM 3's own code

DOOM 3 1.3's ARB interaction path (GPL source, `neo/renderer/draw_arb.cpp`,
`RB_ARB_DrawInteraction`), per light and surface:

- `ac = (idDrawVert *) vertexCache.Position(tri->ambientCache)` - the surface's vertices (`idDrawVert`,
  60 bytes each, colour at offset 56);
- the bump pass: `qglTexCoordPointer(3, GL_FLOAT, 12, vertexCache.Position(tri->lightingCache))` - the
  light's per-vertex vectors, 12 bytes each, in **another** cache allocation;
- the diffuse pass: `qglColorPointer(4, GL_UNSIGNED_BYTE, sizeof(idDrawVert), &ac->color)` with no
  `Position()` call in between.

With vertex buffers (`GL_ARB_vertex_buffer_object`, which every ICD 0.1.x offered), `Position()` binds
the allocation's buffer and returns an **offset**. The colour pointer is therefore taken as offset 56
(plus the ambient allocation's offset) into the bound buffer - the lighting cache, a fifth of the size.
A hardware driver reads other bytes as colours there; our software T&L reads the buffer's store in
system memory, and past its end. Without vertex buffers `Position()` returns real pointers, `&ac->color`
is the ambient cache's own colour, and the same code is right.

## 5. Second run (`run_d3sky_novbo.sh`): the same viewpoints with `r_useVertexBuffers 0`

DOOM 3's own switch, same ICD 0.1.94, same box state:

- **`skip`: no crash, 4 of 5 screenshots** - including `commoutside_a` and `mc_underground_a`, where
  the first run died. `delta1_a` was never taken: after `delta1` loaded (159 s) DOOM 3 logged one
  `glGetError() = 0x501` (GL_INVALID_VALUE) and had not reached the screenshot when the tool's
  2,400 s limit closed it (it closed cleanly).
- **`face`:** 4 of 5 screenshots by 02:26, then stopped at `delta1` too - and there the reason was on the
  screen: **XP's Starfield screensaver** (`ssstars.scr`, 10-minute timeout) had come up over DOOM 3
  while `delta1` loaded (`shots/facenv_screen_0226_screensaver.png` and `.txt`: the screen, and
  `DOOM3.exe` and `ssstars.scr` both running, 18 minutes into the arm). With the screensaver in front,
  DOOM 3 never finishes its `wait`. The capture tool ended a screensaver that was up *before* a launch,
  but one that starts during a long capture - ten minutes after the last input, which is where `delta1`'s
  load falls - it did not see. The `skip` arm's stall is very likely the same (its `delta1` load also
  began about ten minutes in); nothing was sent to the box to prove it mid-run, because waking DOOM 3
  means a mode switch on an unattended box. `d3shots_spots.py` now keeps the box awake (a SHIFT every 4
  minutes, as `gpu_ab.py` `wake()` does; a screensaver found up is ended and reported), and `run_095.sh`
  has `delta1` back in its list. The arm ran to its 2,400 s limit with the same four screenshots and
  closed cleanly (02:48).
- **The sky, with vertex buffers off** (`compare_novbo.txt`, `sbs_novbo_skip_vs_face.png`: `skip`
  left, `face` right). `face` draws DOOM 3's red cloud sky where `skip` leaves black: at
  `commoutside_a` and `mc_underground_a` every sky pixel changes (luminance 0 -> 36.5 and 0 -> 37.6),
  at `hell1_a` 55 % and at `hell1_b` 39 % of them; 99.7-100 % of all changed pixels are inside the
  predicted sky class, and the rest of the frame changes by at most 1.7 % - the cube-map face path
  draws the sky and nothing else.
- **The terrain colours.** `cmp_commoutside_vbo_on_off.png` crops `commoutside_a` from both runs'
  `skip` arm: with vertex buffers the sand/rock blend edges are rainbow-tinted (green, magenta,
  yellow - the light vectors read as colours); without them they are a pale sand, DOOM 3's own vertex
  colour. 17,126 pixels differ by more than 8 levels (max 101), all on that terrain.
- `hell1_a` is identical in both runs (0 pixels differ by more than 8) and `hell1_b` nearly so (155,
  max 23): hell1 draws no vertex-coloured blends, so the bug does not touch it. `hell1_b`'s large red
  quad is in both runs, so it is not this bug either (section 7).

## 6. The fix - ICD 0.1.95

Two parts (fork `voidsstr/retro3dfx-gl` branch `retro3dfx-095-vboguard`, `voodoo-cleanroom/CHANGELOG.md`):

- **The vertex-buffer guard, every process** (`tnl/t_array_api.c`, decisions in `tnl/t_vboguard.h`):
  before a draw reads its vertices, every enabled array in a buffer object is checked against the
  buffer's size; an array that would read past its end reads its current value for that draw, and a
  draw whose positions would is dropped. No program can make the T&L read past a buffer again.
- **`RETROGL_VBO`** (default `doom3`): `GL_ARB_vertex_buffer_object` is not offered inside
  `RETROGL_EMULATE`'s scope (DOOM 3), so DOOM 3 keeps its vertex cache in its own memory - section
  5's path, with the right colours. `1` offers it everywhere (0.1.94's behaviour, with the guard),
  `0` to no one.

**The review (2026-12-17, three reviewers and a 41-mutant run) found two bugs in the first build
(fork `eac2117`), fixed in `d966fc8`:**

- *glDrawRangeElements' range path.* Mesa imports the vertices `[0, end]` whatever the indices are, and
  the guard checked `max(end, largest index)`: a legal `glDrawRangeElements(0, 900)` over a
  900-vertex buffer whose indices all lie in `[0, 899]` was **dropped** (or, for a non-position array,
  given its current value). With an array in a buffer object the range path now reads `[0, the largest
  index]` - exact, and nothing past the store; a largest index too big for one vertex buffer takes
  Mesa's loopback.
- *Edge flags.* `glEdgeFlagPointer` stores Mesa's private type `GL_BOOLEAN` (`0x9999`), which the
  guard sized 0, so every edge-flag array in a buffer object read the current flag. And Mesa 6.2's own
  import of that type (`array_cache/ac_import.c`) calls a NULL translate function - in **every** build
  of this ICD up to 0.1.94 - for any edge-flag array drawn with unfilled polygons. Both fixed; DOOM 3
  draws no edge flags.
- Also: `RETROGL_VBO` takes `all`/`none`, and the creation log no longer calls `RETROGL_TNL_REUSE`
  "on" when vertex buffers are withheld (it keys only buffer-object vertices, so it can key nothing).

Regression tests (`tests/README.md`): `tests/native/test_icd_vboguard.c`,
`tests/python/test_icd_vboguard_source.py`, `tests/python/test_icd_vboguard_real_mesa.py` - the whole
`t_array_api.c` compiled natively, DOOM 3's colour pointer replayed on eleven array paths over buffers
whose stores end at an unmapped page, plus the review's scenes X1-X10 and Y1-Y3; 0.1.95's file draws
every one right, 0.1.94's faults on all the DOOM 3 draws and X1-X10, and `eac2117` fails exactly X6,
X9, Y1, Y2 and Y3 - and `tests/python/test_icd_edgeflag_real_mesa.py` (the true `ac_import.c`: each
vertex its own flag; 0.1.94's file faults on the NULL call).

The DLL on the box: `../icd095/opengl32_retail_v0.1.95.dll`, md5 `67f20412c8ed3349478358ddf233d6e5`.

*On `.124`* (`run_095.sh`, `run_095.out`, 02:51-03:29; the defaults unless said):

- **`skip95`: 4 of 5 screenshots, and no crash at the two viewpoints where 0.1.94 died**
  (`commoutside_a`, `mc_underground_a`). Its frames are 0.1.94's with vertex buffers off (section 5)
  to the pixel at `hell1_a` and `mc_underground_a`; `commoutside_a` differs only where a floating
  monster had moved in a doorway, `hell1_b` in 469 pixels at the frame's left and right edges. Then
  **DOOM 3 ended by itself right after `delta1` loaded** - section 7.
- **`face95`: 5 of 5, and the first `delta1_a` frame** (`shots/face95_delta1_a.png`): the desert sky
  drawn through the glass where the class mask (`masks/delta1_a_mask.png`) predicts it, then a clean
  quit.
- **`skip95vbo` (`RETROGL_VBO=1`, vertex buffers offered as in 0.1.94; `spots_nodelta.json`): 4 of
  4, no crash.** The guard caught DOOM 3's slip on its first draw - `vbo guard: FIRST array past its
  buffer - the colour array of a draw reading vertices 0..166 needed 10020 bytes of buffer object 827,
  which holds 2004` (167 vertices at the ambient cache's 60-byte stride, read from the lighting cache's
  12 bytes a vertex) - and gave 10,850 draws their current colour; none were dropped. That keeps
  DOOM 3 alive, but its blends are still wrong (`sbs_vbo_guard_blend_slip.png`: `skip95`, `skip95vbo`,
  the changed pixels in magenta; `cmp_commoutside_vbo_094_vbo1_095_default.png`: 0.1.94 with vertex
  buffers, 0.1.95 with them, 0.1.95's default). 0.1.94's rainbow rims are gone and the borders are
  blotchy instead: against the default, 25,599 pixels of `commoutside_a` differ by more than 8 levels
  (0.1.94's frame: 13,927) and 20,000 of `mc_underground_a`, all on the vertex-coloured terrain.
  Where 0.1.94 read on past the buffer, the guard gives one constant colour. So `doom3` stays the
  default: withholding the buffers is what gives DOOM 3 its right colours.
- No arm logged a GL error (section 7: the `0x501`).
- **Timedemo cells** (`round_095/`, `round_095.log`, 03:28-03:56; 0.1.94 in the same boot:
  `round_095_ref094/`, `round_095_ref094.log`, 03:56-04:03; cfg 5; DOOM 3 demo1 with bump mapping,
  `image_useNormalCompression 1`, `RETROGL_DOT3PAL=fast`, `RETROGL_TNL_REUSE=0`; Quake III `demo
  four`):

  | cell | 0.1.95 | 0.1.94 |
  |---|---|---|
  | DOOM 3 640x480x32 | 12.1 (warm) / 12.1 / 12.2 | 11.7 (warm) |
  | DOOM 3 640x480x32, `RETROGL_VBO=1` | 11.7 | - |
  | DOOM 3 1024x768x32 | 9.6 | 9.5 on 12-16 (`../../perf_1216/icd094/`) |
  | Quake III 1024x768x32 | 121.5 (warm) / 121.9 / 122.0 | 121.3 (warm) / 121.9 / 121.9 |

  Withholding the buffers is the right picture and the faster one: 12.1 against 11.7 warm cell for
  warm cell, 12.1 and 12.2 measured, while offering them (`=1`) reads 0.1.94's 11.7 - so the gain is
  DOOM 3 keeping its vertices in its own memory, not the guard. The same boot had one 0.1.94 DOOM 3
  cell; on 12-16 0.1.94 read 11.6 in all four of its 640x480 bump cells. Quake III, which draws from
  client memory, is unchanged. The system ICD read back 0.1.94 (`679f8c11`) after both rounds
  (`run_095.out`).

## 7. Open

- **`delta1` in `skip95`: DOOM 3 left by itself.** After `152404 msec to load game/delta1` and `1
  warnings`, `qconsole.log` (flushed every line, `logFile 2`) has nothing more: no `god`, no
  screenshot, none of the shutdown lines a quit prints. Our ICD saw DOOM 3 delete its context and
  the process exit normally (`wglDeleteContext` with the totals, the board closed, `DllMain
  PROCESS_DETACH: process exit` - the order of a clean quit). Ruled out: a crash (no Dr. Watson
  entry; the newest is 01:22, from 0.1.94's crashes - DIRLIST reports UTC, not the box's local
  time), the agent's watchdog (it only ever kills `quake3.exe`, `quake2.exe`, `hl.exe`,
  `glquake.exe`, `quake.exe` and 3DMark, and logs it; the agent log has nothing), and the
  screensaver (kept off; the tool ended one only before the launch). So it happened in the 300
  frames before the cfg's next command, between 03:02:44 and 03:03:32 by the tool's `tasklist` polls
  (the agent log). `face95` ran the same five maps and went on. Not yet known: whether `delta1` does
  this every time in `skip` mode, whether the five-map sequence does, or whether memory does it -
  `.124` has 255 MB of RAM and a 619 MB commit limit; in the `skip95vbo` arm DOOM 3 was at 255 MB
  private on `hell1` and the box at 205 MB of commit headroom on `mc_underground`. (A screen watcher
  is no help here: GDI reads DOOM 3's full-screen surface on this board as noise.) `run_delta1.sh`,
  queued after the Quincunx batch in a clean no-AA boot of its own, runs `delta1` alone and then the
  five again, with `memwatch.py` logging commit and DOOM 3's memory every 5 s through XP's
  `typeperf`, and then reads the box's event logs (`evlog.py`).

  **It did not happen again** (`run_delta1.out`, 05:00-05:27, ICD 0.1.95 `skip`, after
  `scripts/fleet/safe-reboot.py` and `d1check.py`'s state checks before and after: AA disarmed, Glide
  `d2c099dc`, the box's ICD put back):
  - `skip95d1`, `delta1` alone in a fresh DOOM 3: `delta1_a` taken, a clean quit. Memory
    (`mem_skip95d1.*`): commit peaked at 404 of 620 MB (216 MB of headroom), DOOM 3 at 308 MB private.
  - `skip95r`, all five again: 5 of 5, a clean quit. Commit peaked at 436 MB (184 MB of headroom),
    DOOM 3 at 333 MB private (`mem_skip95r.*`). Its frames are `skip95`'s - identical at `hell1_a`,
    `hell1_b` and `mc_underground_a`, a mean difference of 0.30 at `commoutside_a` (a monster) - and its
    `delta1_a` is `skip95d1`'s (0.05).
  - The event logs (`evlog_delta1_*.csv`, 250 records each, back to 12-15 23:36 and 12-14 23:57, so
    across `skip95`'s exit) hold no application popup, Application Error, Dr. Watson, hang or memory
    record.

  So neither `delta1` in `skip` mode nor the five-map sequence ends DOOM 3, and memory was not near
  its limit; `skip95`'s exit stays unexplained and has not recurred in two retests. Nothing in it
  points at the ICD (its log shows a normal context teardown), and nothing more is planned for it.
- The `glGetError() = 0x501` (GL_INVALID_VALUE) of section 5 is 0.1.94's with vertex buffers off,
  logged once in both arms after `Regenerated world`, as the stalled game was being closed
  (`qconsole.log` line 1070 in both). None of 0.1.95's three arms logged it, `face95`'s `delta1`
  included.
- `hell1_b`'s red quad (a uniform (199, 0, 10) quadrilateral over most of the sky region, in both
  runs and both vertex-buffer settings). `sbs_novbo_hell1_b.png` (`skip` left, `face` right): it is
  one flat planar surface in perspective - 341,843 pixels of exactly (199, 0, 10) - with a short dark
  bar in it, and in `face` the drawn sky surrounds it, so it is a world surface in front of the sky
  whose material comes out as one solid colour, not a sky fault. **It is DOOM 3's own:** the
  full-OpenGL reference (`../d3ref/`, Mesa llvmpipe under Wine) draws the same quad at the same place -
  341,827 pixels of exactly (199, 0, 10), 341,817 of them where the V5 has its 341,843
  (`../d3ref/out/compare_hell1_b.txt`, `cmp_hell1_b.png`). The material is not named:
  `r_showSurfaceInfo 1` put no readable label into the reference's capture.
- The vertex-buffers on/off timing A/B on 0.1.94 (`run_d3vbo_ab.sh`, `cells_vbo_ab.json`) **did not
  run**: the box queue started it from another worktree, and the script changed to *that* repository's
  top, where there is no 0.1.94 DLL (`run_vbo_ab.out`; the script now changes to its own repository).
  `run_095.sh`'s timedemo cells measured the same question on the release ICD instead: 12.1 and
  12.2 fps withheld (`bump_640`/`bump_640_b`, the default) against 11.7 offered (`bump_640_vbo1`) -
  section 6.

## Files

- `d3shots_spots.py`, `spots.json`, `run_d3sky.sh`, `run_d3sky_novbo.sh`, `run.out`, `run_novbo.out`;
- `tools/find/`, `tools/verify/`, `find_results/`, `verify_results/`, `find_verify.json`, `masks/`;
- `compare_d3sky.py` and its outputs (`compare_face.txt`, `sbs_face_*.png`, `agree_face_*.png`);
- `shots/`: every screenshot, each arm's `qconsole.log`, `retrogl.log` (C:\retrogl.log, which holds
  earlier processes too) and cfg; the Dr. Watson logs and user dumps of the two crashes;
- `cmp_commoutside_vbo_on_off.png`; `compare_novbo.txt`, `sbs_novbo_skip_vs_face.png`, `sbs_novbo_hell1_b.png`;
- `run_d3vbo_ab.sh`, `cells_vbo_ab.json` (the timing A/B that did not run);
- `run_095.sh`, `run_095.out`, `cells_095.json`, `cells_095_ref094.json`, `round_095/`,
  `round_095_ref094/` and their logs (0.1.95's captures and timedemo cells);
- `run_delta1.sh`, `d1check.py`, `memwatch.py`, `evlog.py`, `spots_delta1.json` (the `delta1` retest),
  and what it wrote: `run_delta1.out`, `mem_skip95d1.*`, `mem_skip95r.*`, `evlog_delta1_*.csv`,
  `shots/skip95d1_*` and `shots/skip95r_*`.
