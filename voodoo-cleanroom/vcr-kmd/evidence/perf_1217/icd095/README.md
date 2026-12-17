# ICD 0.1.95 - the vertex-buffer guard and `RETROGL_VBO` (clean-room lane, 2026-12-17)

`opengl32_retail_v0.1.95.dll` - md5 **`67f20412c8ed3349478358ddf233d6e5`**, 2,874,528 bytes, stamped
`[voodoo-cleanroom 0.1.95]`, built by `build-mesafx-retail.sh` from fork `voidsstr/retro3dfx-gl` branch
`retro3dfx-095-vboguard` **`d966fc8`** = fork master `867a435` (0.1.94) + `eac2117` (the guard and the
switch) + `d966fc8` (the review's fixes). What it fixes and why, with the crash dumps and the screenshots:
[`../d3sky/README.md`](../d3sky/README.md); the per-version log: `voodoo-cleanroom/CHANGELOG.md`.

The first build, from `eac2117` alone, never went to a box: the review found its two bugs (the
glDrawRangeElements range path and the edge-flag type) first, and `.buildnum` was put back so the
reviewed build carries the number.

**Against 0.1.94** (`../../perf_1216/icd094/opengl32_retail_v0.1.94_icd094.dll`, `679f8c11`), read with
`pefile` and `i686-w64-mingw32-objdump`: imports identical (190), exports identical (966 named), `.text`
4,416 bytes larger (the guard), and **no SSE2 instruction** - the scan that finds none counts 46,675 SSE1
instructions in the same disassembly, so it can see them (`.124`'s Athlon XP has SSE, not SSE2). The
build's only warnings are the ones 0.1.94 had (`fxapi.c:1078`, misleading indentation, since July).

**Defaults:** `RETROGL_VBO=doom3` - `GL_ARB_vertex_buffer_object` is not offered inside
`RETROGL_EMULATE`'s scope (DOOM 3), so DOOM 3 keeps its vertex cache in its own memory; every other
process is offered it as before, now behind the guard. `1`/`all` offers it everywhere (0.1.94's
behaviour, with the guard), `0`/`none` nowhere. Every other switch is 0.1.94's.

## On `.124`

`../d3sky/run_095.sh` (started 02:51 on 2026-12-17; cfg 5 = 4 chips, no AA, in the boot the 0.1.94
vertex-buffers-off captures used; results in `../d3sky/README.md` section 6):

- **The captures (02:51-03:29): no crash** at either of 0.1.94's crash viewpoints, with the defaults in
  both cube-map arms and with `RETROGL_VBO=1`. `face` took all five viewpoints, `delta1_a` the first
  time. `RETROGL_VBO=1`: the guard's first event is DOOM 3's slip itself (a colour array needing 10,020
  bytes of a 2,004-byte buffer), 10,850 draws read the current colour, none dropped - and the terrain
  blends stay wrong, so `doom3` stays the default. In the `skip` arm DOOM 3 ended by itself right after
  `delta1` loaded: no fault, no Dr. Watson entry, a normal teardown in our log; `../d3sky/run_delta1.sh`
  (queued) runs it again with memory logging.
- **The timedemo cells** (`../d3sky/round_095/`, `cells_095.json`, 03:28-03:56) and 0.1.94 in the same
  boot (`../d3sky/round_095_ref094/`, `cells_095_ref094.json`, 03:56-04:03). DOOM 3 demo1 with bump
  mapping (`image_useNormalCompression 1`, `RETROGL_DOT3PAL=fast`, `RETROGL_TNL_REUSE=0`), Quake III
  `demo four`:

  | cell | 0.1.95 | 0.1.94 |
  |---|---|---|
  | DOOM 3 640x480x32 | 12.1 (warm) / 12.1 / 12.2 | 11.7 (warm) |
  | DOOM 3 640x480x32, `RETROGL_VBO=1` | 11.7 | - |
  | DOOM 3 1024x768x32 | 9.6 | 9.5 on 12-16 (`../../perf_1216/icd094/`) |
  | Quake III 1024x768x32 | 121.5 (warm) / 121.9 / 122.0 | 121.3 (warm) / 121.9 / 121.9 |

  The default is faster in DOOM 3 (12.1 against 11.7, warm cell for warm cell), and offering the
  buffers again gives back 0.1.94's 11.7: the gain is DOOM 3 keeping its vertices in its own memory.
  Quake III is unchanged. The box's system ICD read back 0.1.94 (`679f8c11`) after both rounds
  (`../d3sky/run_095.out`).

**Released 2026-12-17:** fork master fast-forwarded `867a435` -> `d966fc8`, and the main tree's clone
moved to it. 0.1.95 becomes `.124`'s system ICD once the box's queue (the Quincunx batch, then
`../d3sky/run_delta1.sh`) has ended.
