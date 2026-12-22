/*
** [retro3dfx voodoo2] v2dither.h - the dither bits grDitherMode writes into fbzMode on a Voodoo 2
** (cvg), for our glide2x and glide3x alike: one decision, compiled into both Glides, and tested
** on any host by retro-agent's tests/native/test_v2dither.c.
**
** MEASURED 2026-12-22 on .243 (Compaq Deskpro 2000, P54C 166, Windows 98 SE, Voodoo 2 12 MB),
** black-box: retro-agent's voodoo-cleanroom/voodoo2/tools/v2dither draws one fixed scene (Gouraud
** gradients, the 256 grey levels, and the blends games use: SRC_ALPHA/ONE_MINUS_SRC_ALPHA, ONE/ONE
** glows, DST_COLOR/ZERO, ...) through any glide2x.dll or glide3x.dll and reads the back buffer
** with grLfbReadRegion; evidence in voodoo-cleanroom/voodoo2/results/dither1222. 3dfx's own
** 3.02.02 Glide (glide2x 2.56.00.0459, and its glide3x) DOES WHAT THE APPLICATION ASKS:
**   GR_DITHER_4x4      4x4 dither WITH alpha-blend dither subtraction - every pixel of its frame
**                      equals ours with SSTH3_ALPHADITHERMODE=3 (V2DITHER_4X4SUB)
**   GR_DITHER_2x2      2x2 dither WITHOUT subtraction - every pixel equals ours forced to 2x2
**   GR_DITHER_DISABLE  neither
** and grSstWinOpen asks for 4x4, so a game that never calls grDitherMode gets 4x4 with
** subtraction. The fork's default before this header (koolsmoky's "force 2x2 dithering":
** SSTH3_ALPHADITHERMODE taken as 1, FX_GLIDE_NO_DITHER_SUB taken as set) answered EVERY request
** with 2x2 without subtraction: Quake II and Half-Life keep Glide's 4x4 and got banded glows
** (results/hl1222).
**
** Policies:
**   V2DITHER_ASKED   the default (the variable unset): as 3dfx, above
**   V2DITHER_2X2     every dither request is 2x2 without subtraction
**   V2DITHER_4X4SUB  every dither request is 4x4 with subtraction
** Glide 2 reads SSTH3_ALPHADITHERMODE: unset -> ASKED; 3 -> 4X4SUB; any other value (1, 2, or
** anything atol does not read as 3) -> 2X2 - the meanings it already had. Glide 3 reads
** FX_GLIDE_NO_DITHER_SUB: unset -> ASKED; non-zero -> 2X2; 0 -> 4X4SUB, as before. Both values
** come from GETENV, which also reads the Voodoo2 registry keys and voodoo2.ini.
** (3dfx's own FX_GLIDE_NO_DITHER_SUB, presence-tested, only stops grDitherMode CLEARING the
** subtraction bit - measured: its 2x2 and its DISABLE then keep the bit the open's 4x4 set.
** That is not copied: our variables keep the meanings above.)
**
** Header-only and pure (no Glide header, no Win32): gglide.c and gpci.c of both trees include
** it, and gglide.c checks at compile time that the bit values below are cvgdefs.h's.
*/
#ifndef V2DITHER_H
#define V2DITHER_H

#include <stdlib.h>     /* atol: GLIDE_GETENV reads its numbers the same way */

#define V2DITHER_ASKED   0
#define V2DITHER_2X2     1
#define V2DITHER_4X4SUB  2

/* fbzMode's dither bits: cvgdefs.h SST_ENDITHER, SST_DITHER2x2, SST_ENDITHERSUBTRACT */
#define V2DITHER_EN      0x00000100UL
#define V2DITHER_2x2     0x00000800UL
#define V2DITHER_SUB     0x00080000UL
#define V2DITHER_BITS    (V2DITHER_EN | V2DITHER_2x2 | V2DITHER_SUB)

/* grDitherMode's arguments: glide.h GR_DITHER_DISABLE, GR_DITHER_2x2, GR_DITHER_4x4 */
#define V2DITHER_MODE_DISABLE 0
#define V2DITHER_MODE_2x2     1
#define V2DITHER_MODE_4x4     2

/* Glide 2: SSTH3_ALPHADITHERMODE's value (NULL = unset) -> a policy */
static int __attribute__((unused))
v2dither_policy_g2(const char *alphaDitherMode)
{
    if (alphaDitherMode == NULL) return V2DITHER_ASKED;
    return atol(alphaDitherMode) == 3 ? V2DITHER_4X4SUB : V2DITHER_2X2;
}

/* Glide 3: FX_GLIDE_NO_DITHER_SUB's value (NULL = unset) -> a policy */
static int __attribute__((unused))
v2dither_policy_g3(const char *noDitherSub)
{
    if (noDitherSub == NULL) return V2DITHER_ASKED;
    return atol(noDitherSub) != 0 ? V2DITHER_2X2 : V2DITHER_4X4SUB;
}

/* fbzMode with its dither bits replaced by what grDitherMode(mode) writes under `policy`; every
** other bit kept. A mode that is neither 2x2 nor 4x4 (DISABLE, or a value glide.h does not
** define) clears all three bits, as the switch this replaces did. */
static unsigned long __attribute__((unused))
v2dither_fbz(unsigned long fbzMode, int policy, int mode)
{
    fbzMode &= ~V2DITHER_BITS;
    if (mode != V2DITHER_MODE_2x2 && mode != V2DITHER_MODE_4x4)
        return fbzMode;
    if (policy == V2DITHER_2X2 || (policy != V2DITHER_4X4SUB && mode == V2DITHER_MODE_2x2))
        return fbzMode | V2DITHER_EN | V2DITHER_2x2;
    return fbzMode | V2DITHER_EN | V2DITHER_SUB;
}

#endif /* V2DITHER_H */
