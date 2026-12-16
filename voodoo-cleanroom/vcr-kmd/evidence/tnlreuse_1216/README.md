# ICD 0.1.94 `RETROGL_TNL_REUSE`: the same vertex stream to the card, off and on (off-box, 2026-12-16)

Off-box evidence for transformed-vertex reuse across passes (clean-room lane; fork
`retro3dfx-094-reuse` `573ce02`; design: `voodoo-cleanroom/docs/research/doom3-v5/impl-tnlreuse.md`).
**No hardware was involved** - nothing here says anything about speed or the V5 6000.

## The build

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
