/*
 * texround16.h - [retro3dfx 0.1.105 candidate] RETROGL_TEXROUND: a 16-bit
 * texel (RGB565, ARGB4444, ARGB1555) is stored as the code whose expansion is
 * nearest the 8-bit source value, instead of the source's top bits.
 *
 * THE PROBLEM. Mesa's packers (main/colormac.h PACK_COLOR_565 / _4444 /
 * _1555) keep the top n bits of each 8-bit channel. The texture unit does not
 * read those n bits back as their top-bits value: the VSA-100 expands a texel
 * channel to 8 bits by MSB replication (Napalm spec, textureMode tformat:
 * 565 -> {r[4:0], r[4:2]} and {g[5:0], g[5:4]}; 4444 -> {x[3:0], x[3:0]};
 * 1555 colour -> {r[4:0], r[4:2]}), and so does Mesa's own software fetch
 * (main/texformat_tmp.h fetch_texel_2d_rgb565 and kin). Truncation therefore
 * stores a code whose expansion is up to one whole step away from the source,
 * and the error is a contrast stretch: a dark texel comes back darker (down
 * to -1/-2/-4 levels on average for a 6/5/4-bit channel), a bright one
 * brighter. Every 16-bit texture of a game that asks for them pays it -
 * Quake III's r_texturebits 16, which the benchmark pins to the colour depth,
 * and every texture of a 16-bit Quake II.
 *
 * THE FIX. For each channel width a 256-entry table gives, for every 8-bit
 * value, the code whose MSB-replicated expansion is nearest (the lower code on
 * a tie). Measured over all 256 inputs (retro-agent tests/native/
 * test_icd_texround.c): 4-bit 31.85 -> 34.35 dB, 5-bit 37.92 -> 40.52 dB,
 * 6-bit 44.15 -> 46.30 dB, and the worst error falls to half a step. The
 * table costs the same per texel as the shift it replaces (one load per
 * channel), at upload only. 0 and 255 map to the all-zeros and all-ones codes
 * either way, so black, white and a binary alpha are unchanged.
 *
 * Not changed: ARGB1555's alpha bit keeps Mesa's rule (any alpha above 0 is
 * opaque) - an alpha-tested 1555 texture's coverage is a game decision, not a
 * rounding one; the byte-swapped (_REV) formats, which this driver never
 * chooses; textures that arrive already 16-bit (the memcpy paths).
 *
 * Header-only and free of Mesa types, so the native test compiles exactly
 * this file.
 */
#ifndef TEXROUND16_H
#define TEXROUND16_H

/* The 8-bit value an n-bit code (4 <= n <= 8) expands to by MSB replication. */
static __inline int
texround16_expand(int code, int bits)
{
   return (code << (8 - bits)) | (code >> (2 * bits - 8));
}

/* The n-bit code whose expansion is nearest x (0..255); the lower one on a tie. */
static __inline int
texround16_code(int x, int bits)
{
   int c, best = 0, bestd = 1 << 30, maxc = (1 << bits) - 1;
   for (c = 0; c <= maxc; c++) {
      int d = texround16_expand(c, bits) - x;
      if (d < 0)
         d = -d;
      if (d < bestd) {
         bestd = d;
         best = c;
      }
   }
   return best;
}

/* The truncated code Mesa's PACK_COLOR_* macros keep (for the test's A/B). */
static __inline int
texround16_trunc(int x, int bits)
{
   return x >> (8 - bits);
}

/* Fill a 256-entry table for one channel width. */
static __inline void
texround16_fill(unsigned char *lut, int bits)
{
   int x;
   for (x = 0; x < 256; x++)
      lut[x] = (unsigned char) texround16_code(x, bits);
}

#endif /* TEXROUND16_H */
