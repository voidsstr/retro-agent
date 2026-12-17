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
  has `delta1` back in its list.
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

Regression tests (`tests/README.md`): `tests/native/test_icd_vboguard.c`,
`tests/python/test_icd_vboguard_source.py`, and `tests/python/test_icd_vboguard_real_mesa.py`, which
compiles the whole `t_array_api.c` natively and replays DOOM 3's colour pointer on eleven array paths
over buffers whose stores end at an unmapped page: 0.1.95's file draws every one with the current
colour; 0.1.94's faults on every one.

*On `.124`:* pending (`run_095.sh`).

## 7. Open

- `delta1_a`: the stall should be the screensaver (section 5) - `run_095.sh` keeps the box awake and has
  `delta1` in its list. The `glGetError() = 0x501` (GL_INVALID_VALUE) logged once after `delta1` loads
  is still unexplained.
- `hell1_b`'s red quad (a uniform (199, 0, 10) quadrilateral over most of the sky region, in both
  runs and both vertex-buffer settings).
- The vertex-buffers on/off timing A/B (`run_d3vbo_ab.sh`, `cells_vbo_ab.json`): *queued.*

## Files

- `d3shots_spots.py`, `spots.json`, `run_d3sky.sh`, `run_d3sky_novbo.sh`, `run.out`, `run_novbo.out`;
- `tools/find/`, `tools/verify/`, `find_results/`, `verify_results/`, `find_verify.json`, `masks/`;
- `compare_d3sky.py` and its outputs (`compare_face.txt`, `sbs_face_*.png`, `agree_face_*.png`);
- `shots/`: every screenshot, each arm's `qconsole.log`, `retrogl.log` (C:\retrogl.log, which holds
  earlier processes too) and cfg; the Dr. Watson logs and user dumps of the two crashes;
- `cmp_commoutside_vbo_on_off.png`;
- `run_d3vbo_ab.sh`, `cells_vbo_ab.json` (the timing A/B).
