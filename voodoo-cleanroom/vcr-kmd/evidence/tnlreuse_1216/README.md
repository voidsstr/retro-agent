# ICD 0.1.94 `RETROGL_TNL_REUSE`: the same vertex stream to the card, off and on (off-box, 2026-12-16)

Off-box evidence for transformed-vertex reuse across passes (clean-room lane; fork
`retro3dfx-094-reuse` `573ce02`; design: `voodoo-cleanroom/docs/research/doom3-v5/impl-tnlreuse.md`).
**No hardware was involved** - nothing here says anything about speed or the V5 6000. The
hardware A/B of the switch (build `79ebc029`, no measurable gain) is `../perf_1216/tnlreuse/`.

## The audit fixes WITHOUT the switch: `b7ee55df` (fork `retro3dfx-094-compactfix`, 2026-12-16)

The A/B found no gain, so the release may drop `RETROGL_TNL_REUSE`. The 0.1.93 audit's "reuse"
group fixes are on the default path of every OpenGL process (the MAJOR one: a failed scratch grow
left a freed block in use) and must land either way, so they were also put on their own branch:
`retro3dfx-094-compactfix` `56d102b` = 0.1.93 r10 (`26d6ee5`) + exactly the changed lines of
`6caafb4` (checked: the +/- lines of the two commits are byte-identical).

`opengl32_retail_v0.1.94_compactfix_b7ee55df.dll` - md5 `b7ee55df738dde2768a937d38112acd6`,
2,827,695 bytes, built with `build-mesafx-retail.sh`'s flags (stamped 0.1.94). Imports and exports
identical to r10's (`def82204`; no `memcmp`); no SSE2 instruction; the same compiler warnings as
the r10 and reuse builds.

**The check (`wine_compactfix_b7ee55df/results.txt`):** the same nine runs with r10 as the
reference. **All 122 STEP lines agree**: the stream with reuse unset equals r10's on the Voodoo3
(22 steps), on DOOM 3's paths (26) and with `RETROGL_DOT3=skip` (26, the passes drawn after the
dropped ones); DOOM 3's paths were taken (2 DOT3 palette draws, 1 per-vertex, 1 cube dropped, 2
two-sided stencil walks; skip: 2 DOT3 draws dropped). The runner's verdict reads FAILED only on
the checks a build without the switch cannot pass - no `tnl reuse` creation or totals line in
`C:\retrogl.log` - which is what this build must do.

`opengl32_retail_v0.1.94_tnlreuse_dfce8fe3.dll` - md5 `dfce8fe3e907ecc2bc974be75c342080`,
2,836,861 bytes, built from fork `retro3dfx-094-reuse` `6caafb4` (rebased onto fork master
`26d6ee5` = 0.1.93 r10) with `build-mesafx-retail.sh` (`.buildnum` 93 -> stamped 0.1.94).
Imports = 0.1.93 r10's (`def82204`) + `msvcrt!memcmp`; no libgcc import; exports identical (966);
no SSE2 instruction (the same scan sees 43,038 SSE1 scalar instructions). It adds the value
`RETROGL_TNL_REUSE=doom3`, per-context 64-bit counters and the audit fixes (impl note 10-11).
A rebuild from `6caafb4` after the rebase onto retro-agent master (md5 `d226c587...`, not kept)
differs from this file in 6 bytes only: the PE header's and the export directory's link time
stamps and the PE checksum - the code is the same.

**The check, nine runs (`wine_dfce8fe3/results.txt`, exit 0):** `tools/tnlreuse_wine.sh` now runs
the probe on the fake's Voodoo3 with reuse unset / `1` / `doom3` (out of `RETROGL_EMULATE`'s scope:
must stay off), on a fake Napalm board (`GLIDE3REC_BOARD=napalm`: 32-bit, hardware stencil, the
combine extension) with `RETROGL_EMULATE=all` and `--doom3` (DOT3 per-vertex and palette draws as
the REUSED pass, a cube draw dropped between two passes, a two-sided stencil volume drawn twice)
with reuse unset / `doom3`, and with `RETROGL_DOT3=skip`; and the 0.1.93 r10 RELEASE over the same
probe with reuse unset (the third argument, the reference DLL).

- **Same vertex stream** at all 22 Voodoo3 steps off / on / doom3, and all 26 DOOM 3 steps off /
  on - the two new Voodoo3 steps are two user clip planes and a vertex whose clip code Mesa's
  clipper changes (a -0.0 plane distance: the clip test calls it inside, the clipper outside).
- **The totals equal the probe's expectation**: Voodoo3 `=1` 48 keyed, 18 reused (4,152 vertices
  not transformed again), 30 transformed, 2 client memory, 0 other; DOOM 3 `doom3` 59 keyed, 24
  reused (5,132), 34 transformed, 1 dropped before the transform (the cube draw), 2 client
  memory. `doom3` out of scope logs `off (this process is not in RETROGL_EMULATE's scope)` and
  keys nothing.
- **DOOM 3's paths were taken**, the same with reuse off and on: 2 DOT3 palette draws, 1
  per-vertex-only, 1 cube draw dropped, 2 two-sided stencil walks, 0 to software; with
  `RETROGL_DOT3=skip` the 2 DOT3 draws are dropped instead.
- **This build with reuse unset sends the identical stream as the r10 release** - on the
  Voodoo3 (22 steps), on DOOM 3's paths (26) and with `RETROGL_DOT3=skip` (26). The skip run is
  the check for 0.1.94's other change: a dropped DOT3/cube draw now returns before its texture
  units are set up, leaving the state to the next drawn pass, and the passes drawn right after
  the dropped ones (steps 23-25) are the same bits as r10's.

Files: `wine_dfce8fe3/` - `results.txt`, and per arm the probe's output (`*.out`) and the ICD's
`C:\retrogl.log` (`*.icdlog`); arms `v3off v3on v3d3 d3off d3on d3skip` (this build) and `rv3off
rd3off rd3skip` (r10).

Rerun: `bash voodoo-cleanroom/tools/tnlreuse_wine.sh <icd.dll> [outdir] [reference.dll]`.

## The first build: `79ebc029` (2026-12-16, superseded)

`opengl32_retail_v0.1.94_tnlreuse_79ebc029.dll` - md5 `79ebc029fb337ca5862b67a51ee23e02`,
2,832,112 bytes, built from `573ce02` with `build-mesafx-retail.sh` (`.buildnum` 93 -> stamped
`[voodoo-cleanroom 0.1.94]`, experimental). Imports = 0.1.93 r8's (`d72360b1`) +
`msvcrt!memcmp`; exports identical (1933); no SSE2 instruction.

## The check (`voodoo-cleanroom/tools/tnlreuse_wine.sh`)

Under Wine 8 (`retro-wine:bookworm`), `tools/tnlreuse_probe.c` drives the ICD (loaded by path)
over a RECORDING fake glide3x (`tools/glide3rec_gen.py`: a Voodoo3 with no hardware that hashes
every vertex the ICD sends - the bytes its vertex layout enables - with each draw call's kind,
mode and count). 20 steps, each from its own modelview: a depth fill; three passes over a
gathered index list, three over a rebased one, two over Mesa's range path (only the colour and
blend change); then a matrix, a `glBufferSubData`, a `glBufferData` and a mapped write between
passes; client memory; `glDrawArrays`; `glDrawRangeElements`; a user clip plane on / moved / off;
the depth range; locked arrays; an immediate-mode draw between passes; everything behind the
eye; `w = 0` shadow-volume extrusions through the clipper; 16-bit indices; lighting with a
positional light (eye coordinates); one entry (a b a). It runs once with `RETROGL_TNL_REUSE`
unset and once with `=1`.

**Result (`results_79ebc029.txt`): all 20 STEP lines identical** - the running hash of the
vertex stream, the vertex count (27,800) and the draw-call count (1,821) - and the switch-on
run's own `tnl reuse totals` line in `C:\retrogl.log` (`retrogl_on_79ebc029.txt`) reports exactly
what the probe expects: **44 draws keyed, 16 reused (3,896 vertices not transformed again), 28
transformed, 2 not keyed (client memory), 0 other**. The switch-off run logs
`RETROGL_TNL_REUSE=0 - every draw transforms its vertices` and no totals line.

**The check can fail (`results_mutant_nogen_abafe233.txt`):** the same ICD with the buffer's
data generation left out of the key (md5 `abafe2339305122b8de5df7dd1be280c`, not kept) reused 18
draws instead of 16 and its vertex stream left the switch-off one at step 06 (`subdata between`:
stale positions reused after `glBufferSubData` - even the clipped-vertex count changed, 11,879
against 11,887), and every later step differs.

**And it is 0.1.93's stream (`probe_r8_d72360b1.txt`):** the shipped 0.1.93 r8 build (`d72360b1`,
`../perf_1215/doom3_093/`) driven by the same probe sends the identical stream at all 20 steps -
the same hash, vertex and call counts as this build with the switch off, and with it on.

## Files

- `opengl32_retail_v0.1.94_tnlreuse_79ebc029.dll` - the build that was checked.
- `results_79ebc029.txt` - the runner's verdict; `probe_off_79ebc029.txt` / `probe_on_79ebc029.txt`
  - the probe's output per arm; `retrogl_off_79ebc029.txt` / `retrogl_on_79ebc029.txt` - the ICD's
  `tnl reuse` log lines.
- `results_mutant_nogen_abafe233.txt` - the deliberately broken build's verdict.
- `probe_r8_d72360b1.txt` - the probe's output on the 0.1.93 r8 release (no switch).

Rerun: `bash voodoo-cleanroom/tools/tnlreuse_wine.sh <icd.dll> [outdir]` (exit 0 = same stream
and the expected counts).
