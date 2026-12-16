# RETROGL_TNL_REUSE on .124: no measurable gain (2026-12-16)

Clean-room lane. Experimental ICD build `79ebc029` (fork `retro3dfx-094-reuse` `573ce02` over 0.1.93
r8's `975be02`, stamped 0.1.94): transformed positions kept across DOOM 3's passes over the same VBO
range and transform (`RETROGL_TNL_REUSE=1`, off by default; design note
`voodoo-cleanroom/docs/research/doom3-v5/impl-tnlreuse.md`). `.124`, 4 chips no AA, 32-bit, one clean
boot (`cfg5/`, `cfg5.log`, `cells.json`, `run.sh`):

| cell | reuse off | reuse on |
|---|---|---|
| DOOM 3 1.3 stock exe, bump ON (`image_useNormalCompression 1`), 640x480, A-B-A-B | 11.1 / 11.1 | 11.0 / 11.1 |
| DOOM 3, 1024x768 | 9.4 | 9.4 |
| Quake III timedemo 1024x768x32, uncompressed (locked arrays: never keyed) | 121.4 | 121.8 |

**No gain in DOOM 3 at either resolution**: the vertex transform DOOM 3 repeats per pass is not where
this Athlon XP's frame time goes (r07's estimate was +1.5 to +3 %; the A-B-A-B spread is 0.1 fps).
Quake III neutral, as designed. The matched-frame captures were skipped (the work was paused before
they ran); `.124`'s system ICD was put back to the release, 0.1.93 r10 (`def82204`, read back).
