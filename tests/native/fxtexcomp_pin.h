/* fxtexcomp.h - [retro3dfx 0.1.89] RETROGL_TEXCOMPRESS: how a glTexImage1D/2D
 * - and a glCopyTexImage, which swrast hands to Driver.TexImage2D - with a
 * COMPRESSED internal format is stored. One decision, fxtc_teximage(), made in
 * fxDDTexImage2D before the texel format is chosen; it replaces the two blocks
 * that stood there in 0.1.86 (FX_COMPRESS_S3TC_AS_FXT1_HACK and FX_TC_NAPALM).
 *
 *   unset, "1", "game"  the default, and 0.1.86's behaviour exactly: what the
 *                       game asks for is honoured. A specific compressed format
 *                       (Mesa's teximage.c is_compressed_format: S3TC/DXTn,
 *                       S3_s3tc's legacy formats, FXT1) is stored compressed -
 *                       S3TC/DXTn as FXT1 (FX_COMPRESS_S3TC_AS_FXT1_HACK: Mesa
 *                       carries an FXT1 encoder and no DXTn one), FXT1 as FXT1.
 *                       The generic ARB formats (GL_COMPRESSED_RGB, _RGBA,
 *                       _ALPHA, _LUMINANCE, ...) are stored uncompressed, as they
 *                       always were here: FX_TC_NAPALM, which would store
 *                       GL_COMPRESSED_RGB[A] as FXT1 on a Voodoo4/5, is defined
 *                       by no build (an undefined macro is 0 in #if).
 *   "0", "off"          never compress what the driver would compress itself:
 *                       each of those formats is stored as its base format,
 *                       GL_RGB or GL_RGBA, and that is the internal format the
 *                       rest of the driver sees from then on (texImage->IntFormat,
 *                       fxDDChooseTextureFormat, the allocation, the Glide texel
 *                       format, the generate-mipmap levels) - so the level is
 *                       exactly what a plain GL_RGB / GL_RGBA request makes, and
 *                       GL_TEXTURE_COMPRESSED reads false.
 *
 * The words match in either case, with blanks around them ignored (a batch
 * file's `set RETROGL_TEXCOMPRESS=0 ` keeps its trailing space); an empty value
 * is unset; any other value means the default, and C:\retrogl.log says so at
 * context creation. Read ONCE, at the first board open, with the other
 * switches (fxsetup.c fxSetupShadowReset) - from the process environment only
 * (getenv), which the 3dfx Control Panel's OpenGL rows write through
 * HKCU\Environment.
 *
 * Unchanged in both modes:
 *   - glCompressedTexImage2D / glCompressedTexSubImage2D: data that arrives
 *     compressed is stored as it arrives (fxDDCompressedTexImage2D never asks
 *     this header);
 *   - the extension strings: GL_ARB_texture_compression,
 *     GL_3DFX_texture_compression_FXT1, GL_EXT_texture_compression_s3tc and
 *     GL_S3_s3tc stay advertised on a Voodoo4/5 (fxdd.c), so a game takes the
 *     same path either way - only the storage changes;
 *   - every internal format that is not compressed, and a level's later
 *     glTexSubImage / glCopyTexSubImage, which follow the level as it is stored.
 * One consequence of "off", by design: a level that glTexImage2D allocated with
 * a compressed internal format is a GL_RGB / GL_RGBA level, so a
 * glCompressedTexSubImage2D into it fails with GL_INVALID_OPERATION (Mesa wants
 * the sub-image's format to equal the level's internal format) instead of
 * copying compressed blocks into uncompressed texels. In game mode that already
 * happens to every S3TC/DXTn level, which is stored - and named - as FXT1.
 *
 * Pure C - no GL headers, no Win32 - so the host test compiles this same file
 * (retro-agent tests/native/test_icd_texcompress.c; a byte-identical pinned copy
 * lives beside it as fxtexcomp_pin.h, and tests/python/
 * test_icd_texcompress_source.py keeps the two equal, checks every enum value
 * below against GL/gl.h + GL/glext.h, fxtc_specific() against Mesa's
 * is_compressed_format(), fxtc_base() against _mesa_base_tex_format(), and the
 * call site in fxddtex.c).
 */
#ifndef FXTEXCOMP_H
#define FXTEXCOMP_H

/* RETROGL_TEXCOMPRESS */
#define FXTC_OFF   0      /* "0" / "off": store uncompressed */
#define FXTC_GAME  1      /* unset / "1" / "game": the default */

/* the GL enums the decision reads: FXTC_<name> = <name> in GL/gl.h / GL/glext.h */
#define FXTC_GL_RGB                           0x1907u
#define FXTC_GL_RGBA                          0x1908u
#define FXTC_GL_COMPRESSED_RGB                0x84EDu   /* ARB_texture_compression (generic) */
#define FXTC_GL_COMPRESSED_RGBA               0x84EEu
#define FXTC_GL_RGB_S3TC                      0x83A0u   /* S3_s3tc */
#define FXTC_GL_RGB4_S3TC                     0x83A1u
#define FXTC_GL_RGBA_S3TC                     0x83A2u
#define FXTC_GL_RGBA4_S3TC                    0x83A3u
#define FXTC_GL_COMPRESSED_RGB_S3TC_DXT1_EXT  0x83F0u   /* EXT_texture_compression_s3tc */
#define FXTC_GL_COMPRESSED_RGBA_S3TC_DXT1_EXT 0x83F1u
#define FXTC_GL_COMPRESSED_RGBA_S3TC_DXT3_EXT 0x83F2u
#define FXTC_GL_COMPRESSED_RGBA_S3TC_DXT5_EXT 0x83F3u
#define FXTC_GL_COMPRESSED_RGB_FXT1_3DFX      0x86B0u   /* 3DFX_texture_compression_FXT1 */
#define FXTC_GL_COMPRESSED_RGBA_FXT1_3DFX     0x86B1u

/* 1 when e, with the blanks (space, tab) around it ignored, is the lower-case
 * word w in either case. w = "" matches an empty or all-blank value. */
static __inline int
fxtc_word(const char *e, const char *w)
{
   const char *end;

   if (!e)
      return 0;
   while (*e == ' ' || *e == '\t')
      e++;
   for (end = e; *end; end++)
      ;
   while (end > e && (end[-1] == ' ' || end[-1] == '\t'))
      end--;
   for (; *w; w++, e++) {
      char c;
      if (e == end)
         return 0;
      c = *e;
      if (c >= 'A' && c <= 'Z')
         c = (char) (c - 'A' + 'a');
      if (c != *w)
         return 0;
   }
   return e == end;
}

/* RETROGL_TEXCOMPRESS's value (NULL = unset) -> FXTC_GAME or FXTC_OFF.
 * *known (may be NULL) = 0 for a value that is none of the words; that value
 * means the default, FXTC_GAME. */
static __inline int
fxtc_mode(const char *e, int *known)
{
   int mode = FXTC_GAME, k = 1;

   if (fxtc_word(e, "0") || fxtc_word(e, "off"))
      mode = FXTC_OFF;
   else if (e && !fxtc_word(e, "") && !fxtc_word(e, "1") && !fxtc_word(e, "game"))
      k = 0;
   if (known)
      *known = k;
   return mode;
}

/* the specific compressed formats: exactly the list of Mesa's teximage.c
 * is_compressed_format(), i.e. the images Mesa itself marks IsCompressed */
static __inline int
fxtc_specific(unsigned int f)
{
   switch (f) {
   case FXTC_GL_COMPRESSED_RGB_FXT1_3DFX:
   case FXTC_GL_COMPRESSED_RGBA_FXT1_3DFX:
   case FXTC_GL_COMPRESSED_RGB_S3TC_DXT1_EXT:
   case FXTC_GL_COMPRESSED_RGBA_S3TC_DXT1_EXT:
   case FXTC_GL_COMPRESSED_RGBA_S3TC_DXT3_EXT:
   case FXTC_GL_COMPRESSED_RGBA_S3TC_DXT5_EXT:
   case FXTC_GL_RGB_S3TC:
   case FXTC_GL_RGB4_S3TC:
   case FXTC_GL_RGBA_S3TC:
   case FXTC_GL_RGBA4_S3TC:
      return 1;
   default:
      return 0;
   }
}

/* GL_RGB or GL_RGBA: the base format (Mesa's _mesa_base_tex_format) of a
 * compressed format this driver can store compressed - a specific one, or the
 * generic GL_COMPRESSED_RGB[A] FX_TC_NAPALM would map; 0 for any other */
static __inline unsigned int
fxtc_base(unsigned int f)
{
   switch (f) {
   case FXTC_GL_COMPRESSED_RGB:
   case FXTC_GL_COMPRESSED_RGB_FXT1_3DFX:
   case FXTC_GL_COMPRESSED_RGB_S3TC_DXT1_EXT:
   case FXTC_GL_RGB_S3TC:
   case FXTC_GL_RGB4_S3TC:
      return FXTC_GL_RGB;
   case FXTC_GL_COMPRESSED_RGBA:
   case FXTC_GL_COMPRESSED_RGBA_FXT1_3DFX:
   case FXTC_GL_COMPRESSED_RGBA_S3TC_DXT1_EXT:
   case FXTC_GL_COMPRESSED_RGBA_S3TC_DXT3_EXT:
   case FXTC_GL_COMPRESSED_RGBA_S3TC_DXT5_EXT:
   case FXTC_GL_RGBA_S3TC:
   case FXTC_GL_RGBA4_S3TC:
      return FXTC_GL_RGBA;
   default:
      return 0;
   }
}

typedef struct {
   unsigned int format;  /* the internal format the level is stored as: what
                          * texImage->IntFormat, the texel format choice, the
                          * size/stride math and the generate-mipmap levels use */
   int compressed;       /* texImage->IsCompressed */
   int kept;             /* 1: "off" stored uncompressed a format the driver
                          * would have compressed (counted for the log) */
} fxtc_store;

/* THE decision, for an uncompressed source (or none: glTexImage(NULL)) with
 * internal format f. mode: fxtc_mode()'s answer (anything but FXTC_OFF - the
 * -1 "not read yet" included - is the default); s3tc_as_fxt1 =
 * FX_COMPRESS_S3TC_AS_FXT1_HACK (1 in every build); tc_napalm = FX_TC_NAPALM
 * compiled in AND a Voodoo4/5 (0 in every build). Idempotent: deciding again
 * about the format it returns gives the same answer, which the generate-mipmap
 * recursion in fxDDTexImage2D relies on. */
static __inline fxtc_store
fxtc_teximage(int mode, unsigned int f, int s3tc_as_fxt1, int tc_napalm)
{
   fxtc_store s;
   const int generic = (f == FXTC_GL_COMPRESSED_RGB || f == FXTC_GL_COMPRESSED_RGBA);
   const unsigned int fxt1 = (fxtc_base(f) == FXTC_GL_RGB) ? FXTC_GL_COMPRESSED_RGB_FXT1_3DFX
                                                          : FXTC_GL_COMPRESSED_RGBA_FXT1_3DFX;

   s.format = f;
   s.compressed = 0;
   s.kept = 0;
   if (!fxtc_specific(f) && !(generic && tc_napalm))
      return s;                       /* not compressed: stored as asked */
   if (mode == FXTC_OFF) {
      /* a specific format would make fxDDChooseTextureFormat pick a
       * compressed texel format: hand it the base format instead. A generic
       * one already falls through to GL_RGB / GL_RGBA there - kept as asked,
       * exactly what a build without FX_TC_NAPALM stores. */
      if (!generic)
         s.format = fxtc_base(f);
      s.kept = 1;
      return s;
   }
   s.compressed = 1;
   if (generic || s3tc_as_fxt1)
      s.format = fxt1;                /* FXT1 itself maps to itself */
   return s;
}

#endif /* FXTEXCOMP_H */
