/* fxcolor16.h - [retro3dfx 0.1.90] RETROGL_COLOR16: a game that runs a 16-bit
 * display gets a 16-bit colour buffer on a Voodoo4/5 too, as the period 3dfx
 * ICDs gave it. Opt-in; unset, the ICD is 0.1.89 call for call.
 *
 * THE PROBLEM. wglChoosePixelFormat (fxwgl.c) remaps a 24- or 32-bit colour
 * request to the card before it matches one of the six formats in pix[]:
 * 32-bit on a Voodoo4/5 (format #5/#6: ARGB8888, 24-bit Z, 8-bit stencil),
 * 16-bit on anything older (upstream MesaFX's "QUAKE2: 24+32" rule). It never
 * looks at the display. Quake II's ref_gl (3.20, and every engine built on it)
 * asks for one fixed format - 24-bit colour, 32-bit Z, dwFlags 0x25 - whatever
 * gl_bitdepth says; gl_bitdepth only sets the DISPLAY depth
 * (ChangeDisplaySettings, dmBitsPerPel), and it does that BEFORE it chooses
 * the pixel format. A period ICD offered pixel formats that followed the
 * display, so `gl_bitdepth 16` meant a 16-bit format (RGB565, 16-bit Z): that
 * is how the published 16-bit Quake II rows were made. Here it meant 32-bit:
 * every Quake II "x16" row measured on this ICD rendered ARGB8888 with a 24-bit
 * Z (Quake II's own log: `using gl_bitdepth of 16` then
 * `GL PFD: color(32-bits) Z(24-bit)`; C:\retrogl.log: pixFmt=5), which is why
 * Quake II's 16- and 32-bit rows read the same (174.0 / 173.8 fps at
 * 1024x768, .124). AmigaMerlin's Mesa ICD carries the same upstream remap.
 *
 * RETROGL_COLOR16=1: on a Voodoo4/5, a 24/32-bit request is matched as a
 * 16-bit one when the display mode the game is in has 16 bits per pixel or
 * fewer (1..16; read with EnumDisplaySettings(ENUM_CURRENT_SETTINGS) at the
 * request - a fullscreen game has already set its mode). The depth rule that
 * follows the remap in wglChoosePixelFormat (unchanged: 24-bit Z with 32-bit
 * colour, 16-bit Z with 16-bit colour) then asks for a 16-bit Z, the match
 * lands on #2 (RGB565, 16-bit Z, double-buffered; #1 single-buffered), and
 * fxMesaCreateContext opens the board with GR_PIXFMT_RGB_565 - or
 * GR_PIXFMT_AA_2/4/8_RGB_565 under an SSTH3_SLI_AA_CONFIGURATION AA config.
 * The format the game is DESCRIBED is the one it gets, so Quake II's log then
 * reads `GL PFD: color(16-bits) Z(16-bit)`. Unchanged with the switch on:
 *   - a display of more than 16 bpp, or one Windows cannot report (0): 32-bit,
 *     as 0.1.89 - so Quake II's gl_bitdepth 32 rows stay 32-bit;
 *   - a request that is not 24/32-bit (a 16-bit one - Quake III's
 *     r_colorbits 16 - was always matched as asked, a 0 "don't care" too);
 *   - a pre-Napalm board (always 16-bit);
 *   - a game that picks its format itself from wglDescribePixelFormat (Quake
 *     III) or reaches this ICD as the SYSTEM ICD (Microsoft's opengl32 runs
 *     its own match over the six formats and never calls this remap) - the
 *     table offered (pfd_tablen) is not changed.
 * A request that also asks for destination alpha lands on #4 (ARGB1555, the
 * 16-bit table's only alpha format), and a request for stencil gets none (#2
 * has no stencil - the hardware has stencil only beside a 24-bit Z): the
 * format the game is described says both, as with a period 16-bit context.
 *
 * The value: "1", the blanks (space, tab) around it ignored - a batch file's
 * `set RETROGL_COLOR16=1 ` keeps its trailing space. Unset, empty and "0" are
 * off; any other value is off too, and C:\retrogl.log says the value was not
 * understood. Read ONCE, at its first use: the first 24/32-bit request that
 * reaches wglChoosePixelFormat, else the first board open's log line - the
 * pixel format is chosen before wglCreateContext opens the board, so the first
 * board open, where the other RETROGL_* switches are read
 * (fxSetupShadowReset), would be too late. From the process environment only
 * (getenv).
 *
 * Pure C - no GL headers, no Win32 - so the host test compiles this same file
 * (retro-agent tests/native/test_icd_color16.c; a byte-identical pinned copy
 * lives beside it as fxcolor16_pin.h, and tests/python/
 * test_icd_color16_source.py keeps the two equal and checks the call site,
 * the pixel-format table the native test models, and 0.1.89's remap that the
 * off path must reproduce).
 */
#ifndef FXCOLOR16_H
#define FXCOLOR16_H

/* RETROGL_COLOR16 */
#define FXC16_OFF  0      /* unset, "", "0", or a value not understood */
#define FXC16_ON   1      /* "1" */

/* RETROGL_COLOR16's value (NULL = unset) -> FXC16_ON or FXC16_OFF.
 * ON only for "1" with the blanks around it ignored. *known (may be NULL) =
 * 0 for a value that is none of unset, empty/blank, "0", "1" - such a value
 * is OFF (an opt-in switch never turns on by accident). */
static __inline int
fxc16_switch(const char *e, int *known)
{
   const char *end;
   int mode = FXC16_OFF, k = 1;

   if (e) {
      while (*e == ' ' || *e == '\t')
         e++;
      for (end = e; *end; end++)
         ;
      while (end > e && (end[-1] == ' ' || end[-1] == '\t'))
         end--;
      if (end - e == 1 && e[0] == '1')
         mode = FXC16_ON;
      else if (!(end == e || (end - e == 1 && e[0] == '0')))
         k = 0;
   }
   if (known)
      *known = k;
   return mode;
}

/* 1 when a display of bpp bits per pixel counts as "16-bit or fewer";
 * 0 = Windows could not report the mode, which never counts */
static __inline int
fxc16_display_16(int bpp)
{
   return bpp >= 1 && bpp <= 16;
}

/* 1 when the remap needs the display's depth at all: the switch on, a
 * Voodoo4/5 (napalm), a 24/32-bit request. With the switch off this is
 * never 1, so the off path asks Windows nothing 0.1.89 did not ask.
 * on: fxColor16Switch()'s answer (-1, "not read yet", is off). */
static __inline int
fxc16_needs_display(int req_bits, int napalm, int on)
{
   return on > 0 && napalm && (req_bits == 24 || req_bits == 32);
}

/* THE decision: the cColorBits wglChoosePixelFormat matches for a request of
 * req_bits colour bits. napalm = the board is a Voodoo4/5 (>=
 * GR_SSTTYPE_Voodoo4); display_bpp = the display's bits per pixel, read only
 * when fxc16_needs_display() said so (0 otherwise, or when Windows cannot
 * say). With on <= 0 this is 0.1.89's remap exactly: 24/32 -> 32 on a
 * Voodoo4/5, 16 on anything older; every other request as asked. */
static __inline int
fxc16_color_bits(int req_bits, int napalm, int on, int display_bpp)
{
   if (req_bits != 24 && req_bits != 32)
      return req_bits;                /* matched as asked (0.1.89) */
   if (!napalm)
      return 16;                      /* no 32-bit framebuffer (0.1.89) */
   if (on > 0 && fxc16_display_16(display_bpp))
      return 16;                      /* RETROGL_COLOR16: follow the display */
   return 32;                         /* 0.1.89 */
}

#endif /* FXCOLOR16_H */
