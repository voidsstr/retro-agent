/* fxcaps.h - [retro3dfx 0.1.93] what this build implements, for the 3dfx
 * Control Panel (retro-agent scripts/3dfx/3dfxctl, panel 2.3.0+).
 *
 * The panel used to judge an ICD setting by its variable NAME only, so it
 * could not tell which VALUES a build understands: 0.1.89-0.1.91 carry the
 * name RETROGL_TEXCOMPRESS, read "force" as an unknown word and fall back to
 * the default. Searching a DLL for the value word does not work either - the
 * word "force" is in every mingw image, and Mesa's extension table names
 * extensions it never implements. So each value is declared here as its own
 * literal (research: voodoo-cleanroom/docs/research/doom3-v5/r10, section 4):
 *
 *   RETROGL_CAPS 1                     this ICD declares capabilities (format 1)
 *   RETROGL_CAP:<VARIABLE>=<value>     this build implements <value>
 *   RETROGL_CAP:<VARIABLE>=*           any value of the documented type
 *   RETROGL_DEFAULT:<VARIABLE>=<value> what this build does when it is absent
 *
 * Rules: a marker always ends in =value (or =*), never in a bare name (the
 * panel's name check would take it for a getenv); characters
 * [A-Za-z0-9_.:=*+-] only; never in GL_EXTENSIONS. The prefixes appear in no
 * other literal of the ICD (a source test enforces it), and every marker is a
 * value its parser maps to a known mode (tests/python/test_icd_caps_source.py).
 * fxapi.c logs the table at context creation, which keeps it in the image and
 * puts it in C:\retrogl.log for the dashboard.
 */
#ifndef FXCAPS_H
#define FXCAPS_H

static const char *const rgl_caps[] = {
   "RETROGL_CAPS 1",
   /* fxtexcomp.h */
   "RETROGL_CAP:RETROGL_TEXCOMPRESS=0",
   "RETROGL_CAP:RETROGL_TEXCOMPRESS=game",
   "RETROGL_CAP:RETROGL_TEXCOMPRESS=force",
   "RETROGL_DEFAULT:RETROGL_TEXCOMPRESS=game",
   /* fxcolor16.h */
   "RETROGL_CAP:RETROGL_COLOR16=1",
   "RETROGL_DEFAULT:RETROGL_COLOR16=0",
   /* fxstatetex.h */
   "RETROGL_CAP:RETROGL_EXT_SHADOW=0",
   "RETROGL_DEFAULT:RETROGL_EXT_SHADOW=1",
   /* fxsetup.c (forced LOD bias; off since 0.1.86) */
   "RETROGL_CAP:FX_LOD_BIAS=*",
   "RETROGL_DEFAULT:FX_LOD_BIAS=0",
   /* fxdoom3.h (0.1.93) */
   "RETROGL_CAP:RETROGL_EMULATE=0",
   "RETROGL_CAP:RETROGL_EMULATE=doom3",
   "RETROGL_CAP:RETROGL_EMULATE=all",
   "RETROGL_DEFAULT:RETROGL_EMULATE=doom3",
   "RETROGL_CAP:RETROGL_DOT3=0",
   "RETROGL_CAP:RETROGL_DOT3=skip",
   "RETROGL_CAP:RETROGL_DOT3=draw",
   "RETROGL_CAP:RETROGL_DOT3=vertex",
   "RETROGL_DEFAULT:RETROGL_DOT3=vertex",
   "RETROGL_CAP:RETROGL_CUBEMAP=0",
   "RETROGL_CAP:RETROGL_CUBEMAP=skip",
   "RETROGL_CAP:RETROGL_CUBEMAP=face",     /* 0.1.94 fxcube.h */
   "RETROGL_CAP:RETROGL_CUBEMAP=doom3",    /* 0.1.99 fxcm_active */
   "RETROGL_DEFAULT:RETROGL_CUBEMAP=doom3",
   "RETROGL_CAP:RETROGL_STENCIL2S=0",
   "RETROGL_CAP:RETROGL_STENCIL2S=1",
   "RETROGL_DEFAULT:RETROGL_STENCIL2S=1",
   "RETROGL_CAP:RETROGL_ZBIAS=0",
   "RETROGL_CAP:RETROGL_ZBIAS=1",
   "RETROGL_DEFAULT:RETROGL_ZBIAS=1",
   "RETROGL_CAP:RETROGL_LIGHTSPLIT=0",     /* 0.1.100 fxlsplit.h, opt-in */
   "RETROGL_CAP:RETROGL_LIGHTSPLIT=1",
   "RETROGL_DEFAULT:RETROGL_LIGHTSPLIT=0",
   "RETROGL_CAP:RETROGL_AA_LOD_BIAS=auto",
   "RETROGL_CAP:RETROGL_AA_LOD_BIAS=-0.5",
   "RETROGL_CAP:RETROGL_AA_LOD_BIAS=-1.0",
   "RETROGL_CAP:RETROGL_AA_LOD_BIAS=-1.5",
   "RETROGL_CAP:RETROGL_AA_LOD_BIAS=*",
   "RETROGL_DEFAULT:RETROGL_AA_LOD_BIAS=0",
   /* tnl/t_array_api.c (0.1.93) */
   "RETROGL_CAP:RETROGL_TNL_COMPACT=0",
   "RETROGL_CAP:RETROGL_TNL_COMPACT=1",
   "RETROGL_DEFAULT:RETROGL_TNL_COMPACT=1",
   /* tnl/t_reuse.h (0.1.94) */
   "RETROGL_CAP:RETROGL_TNL_REUSE=0",
   "RETROGL_CAP:RETROGL_TNL_REUSE=doom3",
   "RETROGL_CAP:RETROGL_TNL_REUSE=1",
   "RETROGL_DEFAULT:RETROGL_TNL_REUSE=0",
   /* fxd3pal.h (0.1.94): nodl is a measurement value (a WRONG picture) */
   "RETROGL_CAP:RETROGL_DOT3PAL=0",
   "RETROGL_CAP:RETROGL_DOT3PAL=fast",
   "RETROGL_CAP:RETROGL_DOT3PAL=nodl",
   "RETROGL_DEFAULT:RETROGL_DOT3PAL=fast",
   /* tnl/t_vboguard.h (0.1.95) */
   "RETROGL_CAP:RETROGL_VBO=0",
   "RETROGL_CAP:RETROGL_VBO=doom3",
   "RETROGL_CAP:RETROGL_VBO=1",
   "RETROGL_DEFAULT:RETROGL_VBO=doom3",
   /* fxcull.h (0.1.101 candidate, in 0.1.104 opt-in) */
   "RETROGL_CAP:RETROGL_CULL=0",
   "RETROGL_CAP:RETROGL_CULL=1",
   "RETROGL_DEFAULT:RETROGL_CULL=0",
   /* fxtrilin.h (0.1.101 candidate, in 0.1.104 opt-in) */
   "RETROGL_CAP:RETROGL_TRILINEAR=0",
   "RETROGL_CAP:RETROGL_TRILINEAR=dither",
   "RETROGL_DEFAULT:RETROGL_TRILINEAR=0",
   /* fxstrip.h (0.1.102 candidate, in 0.1.104 opt-in): 2..64 is the shortest
    * chain sent as a strip, 1 is FXSTRIP_MIN_DEFAULT */
   "RETROGL_CAP:RETROGL_STRIPS=0",
   "RETROGL_CAP:RETROGL_STRIPS=1",
   "RETROGL_CAP:RETROGL_STRIPS=2",
   "RETROGL_DEFAULT:RETROGL_STRIPS=0",
   /* fxubcol.h (0.1.104): on by default */
   "RETROGL_CAP:RETROGL_UBCOLOR=0",
   "RETROGL_CAP:RETROGL_UBCOLOR=1",
   "RETROGL_DEFAULT:RETROGL_UBCOLOR=1",
   0
};

#endif /* FXCAPS_H */
