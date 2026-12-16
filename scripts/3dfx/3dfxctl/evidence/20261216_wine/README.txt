3dfx Control Panel 2.4.0 under Wine, off the box (2026-12-16; clean-room lane)
==========================================================================

What: `3dfxctl.exe /vcr /report C:\report.txt` - the 2.4.0 build committed
beside this folder (the /report run: md5 db836a70a4eb09c19f5e96afc7c1d32c; the GUI
shots: the final 2.4.0, md5 4fd5d80ae7c0b9e00dfc72ef8b8ed2ed) - in the
retro-wine:bookworm container (Wine 8, a WINEARCH=win32 prefix, Xvfb), with
REAL images where a box keeps them:

  C:\windows\system32\retroicd.dll    ICD 0.1.93 r10 (def82204, .124's system ICD),
                                      registered as OpenGLDrivers\3dfx
  C:\Games\Quake3\retrogl.dll         ICD 0.1.94 reuse build (79ebc029, fork
                                      retro3dfx-094-reuse 573ce02 - before the "doom3" value)
  C:\windows\system32\glide3x.dll     our h5 Glide, OSD build (cad72fe6, fork retro3dfx-osd 7889f81)
  C:\Games\UT\glide3x.dll             our h5 Glide, AA-filter build (3b713ebe, fork
                                      retro3dfx-quincunx 52d6aed)

and stored values: HKCU\Environment RETROGL_TEXCOMPRESS=force,
RETROGL_TNL_REUSE=doom3; the Glide key FX_GLIDE_OSD=fps (setup.reg; run.sh is
the container script, run as `docker run --rm -v <dir>:/w retro-wine:bookworm
sh /w/run.sh` with the four DLLs and the exe in <dir>/bin).

What report_2.4.0.txt shows (each line is the code under test, not a mock):
- a `caps:` line under every image: 12 markers in the OSD Glide (the one right
  after its pointer table included - 2.3.0's rule collected 11), 18 in the AA
  Glide, 38 in 0.1.93 r10, 41 in the reuse build; none overflows 8,192 bytes;
- FX_GLIDE_OSD=fps: offered `fps(some)` - the system Glide declares it, the
  game-local AA build lists its values and lacks it, and the row names that copy
  ("does not implement it: a game that loads it gets the default instead");
- the AA rows `qx_sharp(some)`, `auto(some)` ..., `1(some)`: the game-local AA
  build declares them, the system OSD Glide lists its values and lacks them (a
  game on system32's Glide gets the stock AA) - offered, nothing stored, no note;
- the OSD hotkeys and corners `(some)` the other way round;
- RETROGL_TEXCOMPRESS=force: `force(all)` - both ICDs declare it, no note;
- RETROGL_TNL_REUSE=doom3: `1(some)`, `doom3(none)` - r10 lacks the name, the
  reuse build predates "doom3" - and the row says both;
- RETROGL_CUBEMAP: `face(none)`, listed under "Not listed" (no image is 0.1.94-cube).

A WoW64 prefix (the image's default) puts a 32-bit program's system folder in
C:\windows\syswow64 and its HKLM\SOFTWARE in the 32-bit view: there the panel
correctly reports `system glide3x.dll: (absent)` and `system ICD: (none)` for
files copied to system32 - use WINEARCH=win32, as run.sh does.

The GUI (run_gui.sh: the same prefix, the panel started with /vcr, tabs clicked
and scrolled with xdotool per clicks.txt - the last token scrolls with the wheel
over the scroll bar - and the screen dumped with xwd; xwd2png.py converts):
- gui_overview.png - the title reads v2.4.0;
- gui_3d_glide_osd.png - the On-screen statistics group closing the 3D & Glide
  tab: the stored "Frame rate" selected, the orange note naming the game-local
  copy that does not implement it;
- gui_aa_quality.png - the AA tab: the chip mode, ITS experimental switch, mode
  list and Disarm, then the Anti-aliasing quality group (the first 2.4.0 build
  put that group between the chip mode and its mode list - fixed, and pinned by
  test_the_aa_quality_rows_sit_below_the_chip_modes_own_controls);
- gui_opengl_reuse.png - the OpenGL tab's last rows: labels too wide for their
  column now take two lines (2.3.0 cut "Constant polygon offset in hardware",
  "Texture sharpness under anti-aliasing" and "Indexed geometry without the
  per-index path" after one - test_a_label_wider_than_its_column_gets_a_second_line);
  the stored "doom3" shows as "Current: ... not implemented by the installed
  OpenGL driver" with the note naming both ICDs.

Not covered here: Apply and its [WARN] lines, the presets - Wine has no vcr-kmd -
and Windows XP's own Tahoma (the label widths are measured at run time with the
panel's font, so a narrower font only takes fewer two-line labels). Nothing in
this folder ran on a box.
