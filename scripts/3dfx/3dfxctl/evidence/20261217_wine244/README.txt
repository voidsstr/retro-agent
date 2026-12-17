3dfx Control Panel 2.4.4 under Wine, off the box (2026-12-17; clean-room lane)
==============================================================================

2.4.4 adds one row and changes three texts, all for ICD 0.1.95 (fork master d966fc8,
voodoo-cleanroom/vcr-kmd/evidence/perf_1217/d3sky and icd095):

- Vertex buffers (RETROGL_VBO), the OpenGL tab's last row, in a new group "OpenGL
  compatibility": absent = the ICD's default "doom3" (GL_ARB_vertex_buffer_object
  withheld where RETROGL_EMULATE applies), "1" every OpenGL game, "0" no game - the two
  values gated on the ICD's capability markers.
- The Reuse transformed vertices help says that under 0.1.95's default DOOM 3 has no
  vertex buffers, so nothing to key - which makes it the panel's longest help (1,008
  characters; the Cube maps help, 998, was the longest up to 2.4.3).
- The Cube maps help says what face mode drew at the sky viewpoints (perf_1217/d3sky).
- The On-screen statistics help says what it cost on .124 (Glide 094 round 2,
  voodoo-cleanroom/vcr-kmd/evidence/perf_1216/glide094) in place of "Not yet run on this
  board."

run_2.4.4.sh, in the retro-wine:bookworm container (Wine 8, a WINEARCH=win32 prefix,
Xvfb), as `docker run --rm --network none -e HOVER="545,413:reuse_help
540,501:vbo_help" -v <dir>:/w retro-wine:bookworm sh /w/run_2.4.4.sh` with
<dir>/bin/3dfxctl_243.exe = b68ca3ac184ddf896cbbe80fd9b0a5e4 (the committed 2.4.3) and
<dir>/bin/3dfxctl_244.exe = 797f969f05a872662504c5d28db636dd (the committed 2.4.4). No
images, nothing stored. The xwd captures are converted with ../20261216_wine/xwd2png.py.
The script ran twice: once with no HOVER, to find the lists' places in the tab's end
(that run's report_2.4.3.txt and report_2.4.4.txt are byte-identical to these, and its
gui_2.4.4_gl_end.png pixel-identical: PIL ImageChops.difference, no differing pixel),
then with the HOVER above.

- report_2.4.3.txt and report_2.4.4.txt: `/report` of both exes in one prefix, 61 and 63
  lines (CRLF, as the panel writes them). `diff` is the first line ("2.4.3 report" ->
  "2.4.4 report") and the two lines of the new row:
    Vertex buffers  HKCU\Environment  RETROGL_VBO = (absent: the stack default)
      NOTE: Not listed (no OpenGL driver could be read): "Every OpenGL game, DOOM 3
      too - its blends come out wrong", "No game".
    offered: -; not offered: 1(unknown) 0(unknown)
  Wine has no ICD to read, so the gated values are not offered (fail-closed), exactly as
  every other gated OpenGL row reads here. /report prints no help.
- gui_2.4.4_gl_end.png: the OpenGL tab scrolled to its end - Reuse transformed vertices
  under "OpenGL performance", then the "OpenGL compatibility" header and Vertex buffers,
  its list showing the default ("All but DOOM 3 - where the emulation applies"; the
  "(default)" is past the list's width, as on the rows above it).
- gui_2.4.4_reuse_help.png: the pointer on the Reuse list. The tooltip holds the whole
  1,008-character help, wrapped at the panel's 380-pixel tip width and ending "(Vertex
  buffers, below): nothing to key." - the words DEPLOY.md's on-box step 2 looks for on XP.
- gui_2.4.4_vbo_help.png: the pointer on the Vertex buffers list. The whole 955-character
  help, ending "ICD 0.1.95+."

This is Wine's comctl32, not XP's: no XP tooltip has shown these texts yet. Nothing in
this folder ran on a box.
