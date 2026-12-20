# glidelab tris on the V5 6000 (clean-room lane, 2026-12-20)

**Result (2026-12-20 07:18-07:20, `.124`): for RtCW's vertex the triangle path is bound by the BYTES it
sends, not by the work per call.** One triangle a call and a 256-triangle list both run at about
230 MB/s (0.486 us a triangle, 112 bytes). Strips of 2 send 74 bytes a triangle at the same
230 MB/s, i.e. 1.5x the triangles. From strips of 4 up the rate stops at 3.78 M triangles/s
whatever the bytes (55 down to 37 a triangle), on one chip and on four: the chip's triangle
setup for that vertex. The ICD's strips (`../strips/`) can therefore pay only where a game's
lists chain, and strips of 2 already take most of it.

What one triangle costs to SEND through our h5 Glide on `.124`: the same half-pixel triangles as
`grDrawTriangle` calls, `GR_TRIANGLES` lists (the ICD's way) and strips of 2, 4, 8, 16 and 64,
timed to `grFinish`, the kinds interleaved round by round (`vcr-kmd/tools/glidelab.c` `do_tris`,
built `glidelab.exe` md5 in `glidelab.md5`). The triangles are too small to cost fill, so the time
is the CPU's setup and the bus.

`run_tris.sh`, one paced 640x480 open a session:

| tag | Glide | cfg | vertex |
|---|---|---|---|
| `c0_tex2` | system32 (094 C) | 0 (one chip) | RtCW's: two texture coordinates, Z |
| `c0_tex0` | system32 | 0 | the small one: no texture, no Z |
| `c5_tex2` | system32 | 5 (4-chip SLI) | RtCW's |
| `c5_cull` | system32 | 5 | RtCW's, `GR_CULL_POSITIVE` (the games' state; it drops none) |
| `c5_trilist` | TRILIST candidate `63ef9874`, staged beside glidelab | 5 | RtCW's |
| `c5_trilist_cull` | TRILIST candidate | 5 | RtCW's, culled |

The question it answers: is the triangle path bound by the bytes (then strips, one vertex a
triangle, are the ICD's next lever - `../strips/`) or by the CPU work per call (then not)?

## Results (2026-12-20, `.124`, one paced 640x480 open a session, 5 rounds, median of 100 batches of 1536)

Microseconds a triangle (and MB/s of FIFO writes), Glide 094 C `d2c099dc` unless marked:

| kind | tris a call | bytes a tri | `c0_tex2` 1 chip | `c5_tex2` 4 chips | `c5_cull` | `c5_trilist` (`63ef9874`) | `c0_tex0` small vertex |
|---|---|---|---|---|---|---|---|
| `grDrawTriangle` | 1 | 112 | 0.4857 (231) | 0.4909 (228) | 0.4869 (230) | 0.4871 (230) | 0.2102 (190), 40 B |
| `GR_TRIANGLES` list | 256 | 112 | 0.4851 (231) | 0.4869 (230) | 0.4863 (230) | **0.4729 (237)** | 0.2102 (190) |
| strip of 2 | 2 | 74 | 0.3208 (231) | 0.3234 (229) | 0.3215 (230) | 0.3221 (230) | 0.1980 (131), 26 B |
| strip of 4 | 4 | 55 | 0.2646 (208) | 0.2664 (207) | 0.2646 (208) | 0.2655 (207) | 0.1980 (96) |
| strip of 8 | 8 | 45.5 | 0.2646 (172) | 0.2646 (172) | 0.2645 (172) | 0.2645 (172) | 0.1980 (78) |
| strip of 16 | 16 | 41 | 0.2642 (155) | 0.2644 (155) | 0.2644 (155) | 0.2644 (155) | 0.1979 (71) |
| strip of 64 | 64 | 37.4 | 0.2641 (142) | 0.2643 (142) | 0.2643 (142) | 0.2644 (142) | 0.1979 (64) |

What it says:

- **Bytes-bound up to strips of 2.** `grDrawTriangle`, the list and strips of 2 all write about
  230 MB/s into the FIFO. The per-call work (the TLS lookup, the triangle setup's copy, the cull
  test) hides under the bus: one triangle a call costs what 256 a call cost.
- **Then the chip's setup.** From strips of 4 up the time stops at 0.2645 us (3.78 M triangles a
  second) however few bytes a triangle takes, so the limit is no longer the bus. With the small
  vertex (no texture, no Z) the same stop is at 0.198 us (5.05 M): the setup's cost grows with the
  parameters a triangle carries.
- **Four chips change nothing.** In SLI every chip sets up every triangle.
- **The TRILIST candidate's list is 2.8 % faster** (0.4729 against 0.4869 us), the same order as its
  +2.3 % in RtCW (`../../perf_1219/trilist/`). Its other kinds are the deployed Glide's.
- **`GR_CULL_POSITIVE` costs nothing measurable** here. None of these triangles is culled (by
  design: every one is clockwise by `_grTriCull`'s own arithmetic), so this times the cull TEST
  only.

For the ICD: a game whose indexed lists chain gains up to 1.5x on the triangles it sends as strips
of 2, and 1.84x as strips of 4 or more, but only where sending triangles is what it waits for.
`../strips/` measures what Quake III and RtCW actually get. Raw: `tris.jsonl`, `c*.log`.
