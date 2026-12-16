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
** A new Glide switch adds its markers here, next to the switch's reader.
*/
#ifndef GCAPS_H
#define GCAPS_H

static const char *const r3dfx_caps[] = {
  "RETRO3DFX_CAPS 1",
  /* gosd.h / gosd.c - the on-screen statistics overlay (retro3dfx-osd) */
  "RETRO3DFX_CAP:FX_GLIDE_OSD=0",
  "RETRO3DFX_CAP:FX_GLIDE_OSD=fps",
  "RETRO3DFX_CAP:FX_GLIDE_OSD=full",
  "RETRO3DFX_DEFAULT:FX_GLIDE_OSD=0",
  "RETRO3DFX_CAP:FX_GLIDE_OSD_KEY=*",
  "RETRO3DFX_DEFAULT:FX_GLIDE_OSD_KEY=0",
  "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=tl",
  "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=tr",
  "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=bl",
  "RETRO3DFX_CAP:FX_GLIDE_OSD_POS=br",
  "RETRO3DFX_DEFAULT:FX_GLIDE_OSD_POS=tl",
  0
};

#endif /* GCAPS_H */
