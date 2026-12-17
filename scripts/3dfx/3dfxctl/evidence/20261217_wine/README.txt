3dfx Control Panel 2.4.3 under Wine, off the box (2026-12-17; clean-room lane)
============================================================================

2.4.3 changes one text: the Cube maps help (ctl_logic.h, the RETROGL_CUBEMAP row),
which the panel shows only as a tooltip. 2.4.2's ended "Face by face: ICD 0.1.94+,
not yet run on this board."; 2.4.3's says what face mode did on .124 under ICD
0.1.94 (voodoo-cleanroom/vcr-kmd/evidence/perf_1216/icd094 and perf_1216/facesky).

run_2.4.3.sh, in the retro-wine:bookworm container (Wine 8, a WINEARCH=win32
prefix, Xvfb), as `docker run --rm --network none -v <dir>:/w retro-wine:bookworm
sh /w/run_2.4.3.sh` with <dir>/bin/3dfxctl_242.exe = aa48849fbc39dd49ffe47ad676018d36
(the committed 2.4.2) and <dir>/bin/3dfxctl_243.exe =
b68ca3ac184ddf896cbbe80fd9b0a5e4 (the committed 2.4.3). No images, nothing stored.
The xwd capture is converted with ../20261216_wine/xwd2png.py.

- report_2.4.2.txt and report_2.4.3.txt: `/report` of both exes in one prefix,
  61 lines each (CRLF, as the panel writes them). `diff` is the first line only
  ("3dfx Control Panel 2.4.2 report" -> "2.4.3 report"). /report prints no
  help; the source diff from 2.4.2 is that help, its comment and the version.
  These two files come from a second run (2026-12-17, the review of 2.4.3; the
  first run's reports were not committed) of this script as it is here, which
  differs from the first run's only in the two report names and in
  `--network none` in the command above. That run's GUI capture was
  pixel-identical to gui_2.4.3_cube_help.png (PIL ImageChops.difference: no
  differing pixel), so the PNG is the first run's, unchanged.
- gui_2.4.3_cube_help.png: the 2.4.3 GUI's OpenGL tab with the pointer on the
  Cube maps list. The title reads v2.4.3 and the tooltip holds the whole help
  (982 characters, now the panel's longest), wrapped at the panel's 380-pixel
  tip width and ending "so it is not the default."

This is Wine's comctl32, not XP's: no XP tooltip has shown this text yet.
Nothing in this folder ran on a box.
