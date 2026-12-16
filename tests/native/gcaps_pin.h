/*
** gcaps.h - [retro3dfx] what this h5 Glide build implements, for the 3dfx
** Control Panel (retro-agent scripts/3dfx/3dfxctl): the Glide counterpart of
** the ICD's capability table (retro3dfx-gl src/mesa/drivers/glide/fxcaps.h).
**
** The panel judges a row by whether the installed DLL can honour the VALUE it
** is about to write, not by the variable's name alone (a build that knows a
** name may still read a newer value as an unknown word and fall back to its
** default). Each value is declared as its own literal:
**
**   RETRO3DFX_CAPS 1                       this Glide declares capabilities (format 1)
**   RETRO3DFX_CAP:<VARIABLE>=<value>       this build implements <value>
**   RETRO3DFX_CAP:<VARIABLE>=*             any value of the documented type
**   RETRO3DFX_DEFAULT:<VARIABLE>=<value>   what this build does when it is absent
**
** Rules (the ICD's): a marker always ends in =value (or =*), never in a bare
** name; characters [A-Za-z0-9_.:=*+-] only; never in GR_EXTENSION. The
** prefixes appear in no other literal of the h5 sources, and every marker is
** a value its parser maps to a known setting - both enforced by the
** retro-agent tests (tests/python/test_h5_glide_osd.py,
** tests/native/test_h5_glide_osd.c). gosd.c logs the table, which references
** it (so it stays in the image) and puts it in the log for the dashboard.
**
** ONE BLOB, NOT AN ARRAY OF LITERALS. The panel takes a marker only as a WHOLE
** C string: a NUL before it and a NUL after it (scripts/3dfx/3dfxctl/
** ctl_logic.h ctl_caps_collect). Separate literals leave the byte before each
** one to the linker, and it put "RETRO3DFX_CAP:FX_GLIDE_OSD=0" straight after
** the six-pointer table of gosd_frame_name in both 7889f81 builds (the byte
** before it 0x62, the image base's high byte), so the panel would never have
** collected it. So the table is one array that starts with a NUL and puts one
** between every two markers - every marker has its own NUL before it, wherever
** the linker puts the array - and ends in two (the last "\0" and the literal's
** own), the panel's own list format. retro-agent's test runs the panel's
** scanner over this array and over the built DLL. Walk it from
** r3dfx_caps_blob + 1 to the empty string.
**
** A new Glide switch adds its markers here, next to the switch's reader, each
** as its own "\0<marker>" line.
*/
#ifndef GCAPS_H
#define GCAPS_H

static const char r3dfx_caps_blob[]
#ifdef __GNUC__
  __attribute__((used))
#endif
  =
  "\0RETRO3DFX_CAPS 1"
  /* gosd.h / gosd.c - the on-screen statistics overlay (retro3dfx-osd) */
  "\0RETRO3DFX_CAP:FX_GLIDE_OSD=0"
  "\0RETRO3DFX_CAP:FX_GLIDE_OSD=fps"
  "\0RETRO3DFX_CAP:FX_GLIDE_OSD=full"
  "\0RETRO3DFX_DEFAULT:FX_GLIDE_OSD=0"
  "\0RETRO3DFX_CAP:FX_GLIDE_OSD_KEY=*"
  "\0RETRO3DFX_DEFAULT:FX_GLIDE_OSD_KEY=0"
  "\0RETRO3DFX_CAP:FX_GLIDE_OSD_POS=tl"
  "\0RETRO3DFX_CAP:FX_GLIDE_OSD_POS=tr"
  "\0RETRO3DFX_CAP:FX_GLIDE_OSD_POS=bl"
  "\0RETRO3DFX_CAP:FX_GLIDE_OSD_POS=br"
  "\0RETRO3DFX_DEFAULT:FX_GLIDE_OSD_POS=tl"
  "\0";                         /* + the literal's own NUL: the blob ends in two */

#endif /* GCAPS_H */
