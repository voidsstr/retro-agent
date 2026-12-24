# NV10 stage S5 (P4 in the `ratio` mode): NOT DONE - the partial work of a dead implementer

Clean-room lane, 2026-12-23. The design is `voodoo-cleanroom/docs/research/doom3-v5/impl-nv10-design.md`
(§3.5, §4.4-4.6, §5.6, §6.4 and the S5 row of §7). S4 (`flat`) is done (`../icdnv10s4/README.md`, fork
`retro3dfx-0107-nv10` at `6406e7a`).

**What happened:** the `nv10-stage3` workflow ran S4 and then S5. Its S5 implementer died at 13:28 ET on
the account's spend limit, mid-edit. The workflow logged "S5 build returned nothing - integrating S4
alone" and finished with S4. The implementer's work stayed uncommitted in the `q2once` worktree's fork
checkout (`voodoo-cleanroom/build/cand-nv10/build/retro3dfx-gl`, at `6406e7a`), and was found there at
20:50.

**`partial/`** is a copy of that work, so it outlives the checkout:
- `BASE`: the fork commit it sits on (`6406e7a...`).
- `fxnvratio.h`: new, 29,303 bytes, the pure-C ratio-mode header (H0 over sampled indices, the spread
  test, the lobe pick, the ratio palette builder, the cull and the map facts, by its own comments).
- `s5_partial_tracked.diff`: the tracked edits. `fxddtex.c` bumps `ti->nvrGen` where texels change and
  frees `ti->nvrTex`. `fxvb.c` passes `ctx` to `fxnvEmitUnits`.

**It does not build as it is:** no file declares `nvrGen` or `nvrTex` (`fxdrv.h`'s texture info), and
`fxnvEmitUnits` itself still has S4's signature. The setup (`fxnvsetup.h`), the draw path and the partner
skip (`fxnvdraw.c`), the counters, the host pins and tests, the Wine arms and the build were never
written. Nothing of it was reviewed.
