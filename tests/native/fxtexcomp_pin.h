/* fxtexcomp.h - [retro3dfx 0.1.89] RETROGL_TEXCOMPRESS: how a glTexImage2D -
 * and a glCopyTexImage2D, which swrast hands to Driver.TexImage2D, and a
 * glTexImage1D, which fxDDTexImage1D hands to fxDDTexImage2D - with a
 * COMPRESSED internal format is stored. One decision, fxtc_teximage(), made in
 * fxDDTexImage2D before the texel format is chosen; it replaces the two blocks
 * that stood there in 0.1.86 (FX_COMPRESS_S3TC_AS_FXT1_HACK and FX_TC_NAPALM).
 * Only a Voodoo4/5 advertises texture compression (fxdd.c); on any other board
 * Mesa refuses every compressed internal format before the driver sees it.
 *
 *   unset, "1", "game"  the default: what the game asks for is honoured. A
 *                       compressed RGB or RGBA internal format is stored as
 *                       FXT1, the VSA-100's own format:
 *                       - a specific one (Mesa's teximage.c
 *                         is_compressed_format: S3TC/DXTn, S3_s3tc's legacy
 *                         formats, FXT1), as 0.1.86 stored it: S3TC/DXTn as
 *                         FXT1 (FX_COMPRESS_S3TC_AS_FXT1_HACK: Mesa carries an
 *                         FXT1 encoder and no DXTn one), FXT1 as FXT1;
 *                       - the generic GL_COMPRESSED_RGB / GL_COMPRESSED_RGBA of
 *                         GL_ARB_texture_compression, for a 2D texture (the
 *                         caller's tc_napalm) - since the 0.1.89 review. That
 *                         is Mesa's own FX_TC_NAPALM block, which sat behind a
 *                         macro no build ever defined (an undefined macro is 0
 *                         in #if), so up to the first 0.1.89 build a game that
 *                         asked this way got uncompressed (32-bit) textures
 *                         whatever it chose: Serious Sam's "Compressed" texture
 *                         quality with its default "OpenGL wrapper"
 *                         compression (ogl_iTextureCompressionType 1) asks
 *                         GL_COMPRESSED_RGB_ARB / GL_COMPRESSED_RGBA_ARB.
 *                       The generic GL_COMPRESSED_ALPHA, _LUMINANCE,
 *                       _LUMINANCE_ALPHA and _INTENSITY - and a generic request
 *                       for a 1D texture - stay uncompressed in both modes:
 *                       FXT1 has no such format and is 2D only, and Mesa's
 *                       block never mapped them. They are counted (nofxt1).
 *   "0", "off"          nothing glTexImage stores is compressed. A specific
 *                       format is stored as its base format, GL_RGB or
 *                       GL_RGBA, and that is the internal format the rest of
 *                       the driver sees from then on (texImage->IntFormat,
 *                       fxDDChooseTextureFormat, the allocation, the Glide
 *                       texel format) - so the level is exactly what a plain
 *                       GL_RGB / GL_RGBA request makes. A generic one keeps its
 *                       name, which fxDDChooseTextureFormat already stores as
 *                       plain texels (GL_COMPRESSED_RGB as GL_RGB, ...).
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
 *
 * What "off" changes for an application that asks the GL about a level it
 * specified with a compressed internal format - the answers the ARB spec gives
 * for a texture the GL chose not to compress, by design:
 *   - GL_TEXTURE_COMPRESSED reads false and GL_TEXTURE_INTERNAL_FORMAT the
 *     stored format (GL_RGB / GL_RGBA for a specific request);
 *   - GL_TEXTURE_COMPRESSED_IMAGE_SIZE and glGetCompressedTexImageARB fail with
 *     GL_INVALID_OPERATION and leave *params / the buffer untouched (Mesa,
 *     texstate.c / teximage.c, answers them only for a level stored
 *     compressed) - as they always did for a generic request it did not store
 *     compressed;
 *   - a glCompressedTexSubImage2D into the level fails with
 *     GL_INVALID_OPERATION (Mesa wants the sub-image's format to equal the
 *     level's) instead of copying compressed blocks into uncompressed texels.
 *     In game mode that already happens to every S3TC/DXTn level, which is
 *     stored - and named - as FXT1.
 * And in EITHER mode a proxy query (glTexImage2D(GL_PROXY_TEXTURE_2D, ...))
 * describes the request, not this decision: Mesa fills a proxy level from the
 * requested format alone (teximage.c: _mesa_init_teximage_fields and the
 * driver's ChooseTextureFormat; fxDDTexImage2D never runs for a proxy), so it
 * reads compressed for a specific format under "off" and uncompressed for a
 * generic one under "game" - just as an S3TC proxy always read DXTn while the
 * real level was FXT1. A proxy answers whether the size fits (Mesa checks the
 * limits, not memory), and this decision does not change that answer.
 *
 * Pure C - no GL headers, no Win32 - so the host test compiles this same file
 * (retro-agent tests/native/test_icd_texcompress.c; a byte-identical pinned copy
 * lives beside it as fxtexcomp_pin.h, and tests/python/
 * test_icd_texcompress_source.py keeps the two equal, checks every enum value
 * below against GL/gl.h + GL/glext.h, fxtc_specific() against Mesa's
 * is_compressed_format(), fxtc_generic() and fxtc_base() against
 * _mesa_base_tex_format(), and the call site in fxddtex.c).
 */
#ifndef FXTEXCOMP_H
#define FXTEXCOMP_H

/* RETROGL_TEXCOMPRESS */
#define FXTC_OFF   0      /* "0" / "off": store uncompressed */
#define FXTC_GAME  1      /* unset / "1" / "game": the default */

/* the GL enums the decision reads: FXTC_<name> = <name> in GL/gl.h / GL/glext.h */
#define FXTC_GL_RGB                           0x1907u
#define FXTC_GL_RGBA                          0x1908u
#define FXTC_GL_COMPRESSED_ALPHA              0x84E9u   /* ARB_texture_compression (generic) */
#define FXTC_GL_COMPRESSED_LUMINANCE          0x84EAu
#define FXTC_GL_COMPRESSED_LUMINANCE_ALPHA    0x84EBu
#define FXTC_GL_COMPRESSED_INTENSITY          0x84ECu
#define FXTC_GL_COMPRESSED_RGB                0x84EDu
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
 * word w in either case. w = "" matches an empty or all-blank value.
 * (fxstatetex.h's fxst_word is the same matcher; each header is compiled on
 * its own by its host test, and test_icd_statetex_source.py keeps the two
 * bodies identical.) */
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

/* the generic compressed formats of GL_ARB_texture_compression: exactly the
 * ones Mesa's _mesa_base_tex_format() accepts when that extension is on */
static __inline int
fxtc_generic(unsigned int f)
{
   switch (f) {
   case FXTC_GL_COMPRESSED_ALPHA:
   case FXTC_GL_COMPRESSED_LUMINANCE:
   case FXTC_GL_COMPRESSED_LUMINANCE_ALPHA:
   case FXTC_GL_COMPRESSED_INTENSITY:
   case FXTC_GL_COMPRESSED_RGB:
   case FXTC_GL_COMPRESSED_RGBA:
      return 1;
   default:
      return 0;
   }
}

/* GL_RGB or GL_RGBA: the base format (Mesa's _mesa_base_tex_format) of a
 * compressed format this driver can store compressed - a specific one, or the
 * generic GL_COMPRESSED_RGB[A] that tc_napalm maps; 0 for any other */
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
                          * texImage->IntFormat, the texel format choice and
                          * the size/stride math use */
   int compressed;       /* texImage->IsCompressed */
   int kept;             /* 1: "off" stored uncompressed a format the driver
                          * would have compressed (counted for the log) */
   int nofxt1;           /* 1: a compressed request NEITHER mode compresses -
                          * a generic one FXT1 has no form for (alpha,
                          * luminance, intensity) or one without tc_napalm (a
                          * 1D texture): stored uncompressed, as asked
                          * (counted for the log) */
} fxtc_store;

/* THE decision, for an uncompressed source (or none: glTexImage(NULL)) with
 * internal format f. mode: fxtc_mode()'s answer (anything but FXTC_OFF - the
 * -1 "not read yet" included - is the default); s3tc_as_fxt1 =
 * FX_COMPRESS_S3TC_AS_FXT1_HACK (1 in every build); tc_napalm = what Mesa's
 * FX_TC_NAPALM block tested, decided by the caller at run time since the 0.1.89
 * review: a Voodoo4/5 and a 2D texture. Exactly one of compressed / kept /
 * nofxt1 is set for a compressed request (specific or generic), none for any
 * other format, which is stored as asked. Idempotent: deciding again about the
 * format it returns gives the same answer. (fxDDTexImage2D's
 * GL_SGIS_generate_mipmap recursion re-enters with the decided format, but
 * never with a compressed one: that extension is advertised only below a
 * Voodoo4 and the compression extensions only on a Voodoo4/5 - fxdd.c - and
 * Mesa refuses a specific compressed format for a 1D texture - teximage.c - so
 * the property is a guard, not a path anything takes today.) */
static __inline fxtc_store
fxtc_teximage(int mode, unsigned int f, int s3tc_as_fxt1, int tc_napalm)
{
   fxtc_store s;
   const int rgb_generic = (f == FXTC_GL_COMPRESSED_RGB || f == FXTC_GL_COMPRESSED_RGBA);
   const unsigned int fxt1 = (fxtc_base(f) == FXTC_GL_RGB) ? FXTC_GL_COMPRESSED_RGB_FXT1_3DFX
                                                          : FXTC_GL_COMPRESSED_RGBA_FXT1_3DFX;

   s.format = f;
   s.compressed = 0;
   s.kept = 0;
   s.nofxt1 = 0;
   if (!fxtc_specific(f) && !(rgb_generic && tc_napalm)) {
      /* not a format this driver compresses: stored as asked - and, if it was
       * a generic compressed request, counted as one FXT1 cannot take */
      s.nofxt1 = fxtc_generic(f);
      return s;
   }
   if (mode == FXTC_OFF) {
      /* a specific format would make fxDDChooseTextureFormat pick a
       * compressed texel format: hand it the base format instead. A generic
       * one already falls through to GL_RGB / GL_RGBA there - kept as asked,
       * exactly what a build without FX_TC_NAPALM stored. */
      if (!rgb_generic)
         s.format = fxtc_base(f);
      s.kept = 1;
      return s;
   }
   s.compressed = 1;
   if (rgb_generic || s3tc_as_fxt1)
      s.format = fxt1;                /* FXT1 itself maps to itself */
   return s;
}

#endif /* FXTEXCOMP_H */
