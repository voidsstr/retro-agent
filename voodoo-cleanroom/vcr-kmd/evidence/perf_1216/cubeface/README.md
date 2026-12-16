# ICD 0.1.94 (experimental) cube track: `RETROGL_CUBEMAP=face` + the cube path's audit fixes - NOT YET RUN

Clean-room lane. Fork `retro3dfx-094-cube` `21ecaae` = `78d7cc3` (`RETROGL_CUBEMAP=face`: DOOM 3's
skies and reflections drawn on the card, face by face) + `6639574` (the four open audit findings of the
cube path) + `21ecaae` (a paletted cube drawn face by face only under the shared palette), on 0.1.93
r10 (`26d6ee5`). Design, proofs, expected numbers and what to look at:
`voodoo-cleanroom/docs/research/doom3-v5/impl-cubeface.md` (section 7 is the hardware plan).

- `opengl32_retail_v0.1.94_cube.dll` - md5 `779a0d0ac7da1e17bc47e4a52be14abd`, 2,847,504 bytes,
  stamped `[voodoo-cleanroom 0.1.94]`. Against 0.1.93 r10 (`def82204`,
  `../../perf_1215/doom3_093/opengl32_retail_v0.1.93_r10.dll`): the same 189 imports, the same set of
  xmm mnemonics (all SSE1), no SSE2 instruction. Declares `RETROGL_CAP:RETROGL_CUBEMAP=face` beside
  `=0`, `=skip` and `RETROGL_DEFAULT:RETROGL_CUBEMAP=skip`. (Supersedes `641e2ec6`, the never-run
  first build from `2a5407b` on r8.)
- `cells_cube.json` (round A, this ICD, one clean boot): bump mapping on (`image_useNormalCompression
  1`), A-B-A-B at 640x480 (`RETROGL_CUBEMAP` unset = skip, against `face`), A-B at 1024x768.
- `cells_cube_r10ref.json` (round B, the r10 ICD, the same boot): the same settings at 640x480 and
  1024x768 - the skip arm of round A must match these within noise (the audit fixes change no draw).
- `run_cube.sh` - the captures (`cube_skip`, `cube_face`, into `../../perf_1215/doom3_093/shots/` with
  each run's `C:\retrogl.log`), round A, round B, then r10 back as the box's system ICD.

What to read in each run's `retrogl.log` (one per process; the totals are written as the context
closes):

- creation: `doom3: ... RETROGL_CUBEMAP=face` in the face arm, `=skip` in the other;
- `cubeface totals:` (face arm only) - cube draws drawn on the card about the number the skip arm's
  `doom3 totals ... cube draw(s) dropped` counts (4,752 per demo1 run in r10's round-6 captures),
  splits and pieces non-zero, face switches about 6 per draw or fewer, every `dropped` count 0 or
  explained (`whose faces were not all stored` = a face level not mirrored; `of a paletted cube` = 0
  in DOOM 3);
- `doom3 totals:` - in the face arm `cube draw(s) dropped` about 0; in both arms `cube object(s)
  freed` counts the cube textures DOOM 3 deleted while its context lived (expected non-zero if its
  renderer purges its images before the context closes, as the GPL source suggests - unverified here;
  0 means DOOM 3 did not delete them in that window or the free path did not run: the manual check
  below settles it); `DOT3-state change(s) raised the texture setup themselves` expected 0 or small
  in DOOM 3 (the audit: its transitions already carry the flag) - each one is a draw 0.1.93 would have
  drawn on a stale setup.

The picture (`shots/cube_face_*` against `shots/cube_skip_*`): in the face arm the cloudy sky
(`env/cloudy`) shows through the windows and the glass (`textures/glass/outdoor_glass1`, `env/gen2`)
carries its reflection, where the skip arm shows nothing. Fail: speckles or holes in the sky (GL_EQUAL
on split pieces - raise `FXCF_SPLIT_BIAS` in `fxcube.h`), bright pixels along triangle edges of the
additive glass (double hits), a sky mirrored, rotated by 90 degrees or upside down (the face table).

Optional, manual - the cube leak the audit found (0.1.93 never freed a deleted cube texture): stock
`DOOM3.exe`, the default switches (`com_purgeAll` is 1 on a 255 MB box), in the console alternate
`map game/mars_city1` and `map game/mc_underground` six times, then `vid_restart` five times, reading
`wmic process where name='DOOM3.exe' get PrivatePageCount` after each. 0.1.93 r10 grows by about the
level's stored cube faces at every map change (1.5 MB for a 256x256 cube); this build should not, and
its `cube object(s) freed` should rise by the number of cubes purged.

Written by an agent without hardware access: nothing here has run on the box yet.
