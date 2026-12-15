/* fxtexcomp.h - [retro3dfx 0.1.89] RETROGL_TEXCOMPRESS: how a glTexImage2D -
 * and a glCopyTexImage2D, which swrast hands to Driver.TexImage2D, and a
 * glTexImage1D, which fxDDTexImage1D hands to fxDDTexImage2D - with a
 * COMPRESSED internal format is stored, and since 0.1.92 ("force") how a PLAIN
 * RGB/RGBA one is. One decision, fxtc_teximage(), made in fxDDTexImage2D
 * before the texel format is chosen; it replaces the two blocks that stood
 * there in 0.1.86 (FX_COMPRESS_S3TC_AS_FXT1_HACK and FX_TC_NAPALM).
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
 *   "force"             [0.1.92] game mode for every compressed request, and
 *                       on a Voodoo4/5 a PLAIN RGB or RGBA request of a 2D
 *                       texture is stored as FXT1 too (fxtc_plain_base: 3, 4,
 *                       GL_RGB, GL_RGBA and their sized forms - not alpha,
 *                       luminance, intensity, colour index or depth), exactly
 *                       as game mode stores an S3TC request: the level's
 *                       internal format becomes GL_COMPRESSED_RGB_FXT1_3DFX /
 *                       GL_COMPRESSED_RGBA_FXT1_3DFX and it is compressed, so
 *                       an application that asks the GL about it reads that,
 *                       as it reads FXT1 for an S3TC level. Why: Quake II,
 *                       Counter-Strike and most titles never ask for
 *                       compression, and on .124 Quake III's own FXT1 request
 *                       read +6 % without AA and +25-27 % at 2x/4x/8x AA, where
 *                       AA multiplies the texture traffic per pixel.
 *                       NOT a texture the game updates in place: on .124's
 *                       single 2 GHz core re-encoding a level per update is CPU
 *                       time (Quake II re-uploads its dynamic lightmap every
 *                       frame), and Mesa 6.2 cannot update an FXT1 level in
 *                       place correctly anyway - it refuses a glTexSubImage /
 *                       glCopyTexSubImage into a compressed level whose offsets
 *                       are not multiples of 4 or whose size is neither a
 *                       multiple of 4 nor the whole level (GL_INVALID_OPERATION
 *                       / GL_INVALID_VALUE: teximage.c subtexture_error_check,
 *                       copytexsubimage_error_check - the update is lost), and
 *                       the FXT1 store encodes whole 8x4 blocks from the
 *                       sub-image's own origin (texcompress_fxt1.c
 *                       texstore_rgb_fxt1; its ASSERT(dstXoffset % 8 == 0) is
 *                       compiled out), so an update at an x offset of 4 would
 *                       overwrite texels it does not cover. So:
 *                       - a glTexSubImage2D / glCopyTexSubImage2D into a forced
 *                         level re-stores EVERY forced level of that texture
 *                         uncompressed - before Mesa checks the call
 *                         (fxddtex.c's dispatch wrappers, installed only in
 *                         this mode) - from its FXT1 texels, decoded: the
 *                         picture the card showed, in the texel format and
 *                         under the internal format 0.1.91 would have given the
 *                         same glTexImage2D. The update then lands on plain
 *                         texels like any other;
 *                       - a glCopyTexImage2D (a texture drawn from the
 *                         framebuffer) and a re-specification of a forced level
 *                         at the same size at most FXTC_QUICK_SWAPS SwapBuffers
 *                         after its previous one (a texture re-uploaded whole
 *                         as it plays, e.g. a cinematic frame) are stored as
 *                         asked, and do the same to the texture's other forced
 *                         levels;
 *                       and that texture is then kept uncompressed
 *                       (tfxTexInfo.fxtcInplace) for as long as the game keeps
 *                       writing it: every write - a specification, a
 *                       sub-image, a framebuffer copy - renews that, and a
 *                       specification more than FXTC_QUICK_SWAPS SwapBuffers
 *                       after the texture's last write is a reload, not an
 *                       update in place: it is decided as a new texture's and
 *                       may be forced again. (The first 0.1.92 build never
 *                       forced such a texture again until it was deleted - and
 *                       Quake II specifies every lightmap page anew at each map
 *                       load and never deletes one, so from the second map on
 *                       no page was FXT1: see FXTC_QUICK_SWAPS.)
 *                       A texture is forced whole or not at all (fxtc_peers):
 *                       Mesa's completeness test compares each mipmap level's
 *                       texel format with the base level's (texobj.c
 *                       _mesa_test_texobj_completeness), so a level stored
 *                       otherwise - an alpha/luminance/compressed request, a
 *                       glCompressedTexImage2D, a 1D texture, RGB beside RGBA,
 *                       a 565 beside an 8888 choice - is stored as asked and
 *                       turns the texture's forced levels back first. A
 *                       texture is therefore complete exactly when 0.1.91
 *                       would make it complete.
 *
 * The words match in either case, with blanks around them ignored (a batch
 * file's `set RETROGL_TEXCOMPRESS=0 ` keeps its trailing space); an empty value
 * is unset; any other value means the default, and C:\retrogl.log says so at
 * context creation. Read ONCE, at the first board open, with the other
 * switches (fxsetup.c fxSetupShadowReset) - from the process environment only
 * (getenv), which the 3dfx Control Panel's OpenGL rows write through
 * HKCU\Environment.
 *
 * Unchanged in every mode:
 *   - glCompressedTexImage2D / glCompressedTexSubImage2D: data that arrives
 *     compressed is stored as it arrives (fxDDCompressedTexImage2D never asks
 *     this decision; under "force" it first turns the texture's forced
 *     levels back, so the texture is not left mixed);
 *   - the extension strings: GL_ARB_texture_compression,
 *     GL_3DFX_texture_compression_FXT1, GL_EXT_texture_compression_s3tc and
 *     GL_S3_s3tc stay advertised on a Voodoo4/5 (fxdd.c), so a game takes the
 *     same path either way - only the storage changes;
 *   - outside "force", every internal format that is not compressed, and a
 *     level's later glTexSubImage / glCopyTexSubImage, which follow the level
 *     as it is stored.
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
 * And in EVERY mode a proxy query (glTexImage2D(GL_PROXY_TEXTURE_2D, ...))
 * describes the request, not this decision: Mesa fills a proxy level from the
 * requested format alone (teximage.c: _mesa_init_teximage_fields and the
 * driver's ChooseTextureFormat; fxDDTexImage2D never runs for a proxy), so it
 * reads compressed for a specific format under "off" and uncompressed for a
 * generic one under "game" or a plain one under "force" - just as an S3TC
 * proxy always read DXTn while the real level was FXT1. A proxy answers
 * whether the size fits (Mesa checks the limits, not memory), and this
 * decision does not change that answer.
 *
 * Pure C - no GL headers, no Win32 - so the host test compiles this same file
 * (retro-agent tests/native/test_icd_texcompress.c; a byte-identical pinned copy
 * lives beside it as fxtexcomp_pin.h, and tests/python/
 * test_icd_texcompress_source.py keeps the two equal, checks every enum value
 * below against GL/gl.h + GL/glext.h, fxtc_specific() against Mesa's
 * is_compressed_format(), fxtc_generic() and fxtc_base() against
 * _mesa_base_tex_format(), fxtc_plain_base() against that function's plain
 * RGB / RGBA groups, the decoder addressing fxtc_fxt1_row_width() corrects
 * against texcompress_fxt1.c, and the call sites in fxddtex.c).
 */
#ifndef FXTEXCOMP_H
#define FXTEXCOMP_H

/* RETROGL_TEXCOMPRESS */
#define FXTC_OFF   0      /* "0" / "off": store uncompressed */
#define FXTC_GAME  1      /* unset / "1" / "game": the default */
#define FXTC_FORCE 2      /* "force" (0.1.92): game, and plain RGB/RGBA as FXT1 too */

/* the GL enums the decision reads: FXTC_<name> = <name> in GL/gl.h / GL/glext.h */
#define FXTC_GL_RGB                           0x1907u
#define FXTC_GL_RGBA                          0x1908u
#define FXTC_GL_R3_G3_B2                      0x2A10u   /* the sized plain formats (GL 1.1) */
#define FXTC_GL_RGB4                          0x804Fu
#define FXTC_GL_RGB5                          0x8050u
#define FXTC_GL_RGB8                          0x8051u
#define FXTC_GL_RGB10                         0x8052u
#define FXTC_GL_RGB12                         0x8053u
#define FXTC_GL_RGB16                         0x8054u
#define FXTC_GL_RGBA2                         0x8055u
#define FXTC_GL_RGBA4                         0x8056u
#define FXTC_GL_RGB5_A1                       0x8057u
#define FXTC_GL_RGBA8                         0x8058u
#define FXTC_GL_RGB10_A2                      0x8059u
#define FXTC_GL_RGBA12                        0x805Au
#define FXTC_GL_RGBA16                        0x805Bu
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

/* RETROGL_TEXCOMPRESS's value (NULL = unset) -> FXTC_GAME, FXTC_OFF or
 * FXTC_FORCE. *known (may be NULL) = 0 for a value that is none of the words;
 * that value means the default, FXTC_GAME. */
static __inline int
fxtc_mode(const char *e, int *known)
{
   int mode = FXTC_GAME, k = 1;

   if (fxtc_word(e, "0") || fxtc_word(e, "off"))
      mode = FXTC_OFF;
   else if (fxtc_word(e, "force"))
      mode = FXTC_FORCE;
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

/* [0.1.92] GL_RGB or GL_RGBA: the base format of a PLAIN (uncompressed) RGB
 * or RGBA internal format - exactly the GL_RGB and GL_RGBA groups of the
 * unconditional switch in Mesa's _mesa_base_tex_format(), 3 and 4 included -
 * the requests "force" may store as FXT1; 0 for any other (alpha, luminance,
 * luminance-alpha, intensity, colour index, depth, YCbCr, every compressed
 * one) */
static __inline unsigned int
fxtc_plain_base(unsigned int f)
{
   switch (f) {
   case 3u:
   case FXTC_GL_RGB:
   case FXTC_GL_R3_G3_B2:
   case FXTC_GL_RGB4:
   case FXTC_GL_RGB5:
   case FXTC_GL_RGB8:
   case FXTC_GL_RGB10:
   case FXTC_GL_RGB12:
   case FXTC_GL_RGB16:
      return FXTC_GL_RGB;
   case 4u:
   case FXTC_GL_RGBA:
   case FXTC_GL_RGBA2:
   case FXTC_GL_RGBA4:
   case FXTC_GL_RGB5_A1:
   case FXTC_GL_RGBA8:
   case FXTC_GL_RGB10_A2:
   case FXTC_GL_RGBA12:
   case FXTC_GL_RGBA16:
      return FXTC_GL_RGBA;
   default:
      return 0;
   }
}

/* [0.1.92] 1: Mesa's FXT1 encoder (texcompress_fxt1.c fxt1_encode) takes a
 * w x h level. It pads a level narrower than one 8x4 block (w < 8 or h < 4)
 * to a whole block and otherwise walks whole 8x4 blocks, so a width of 8 or
 * more that is not a multiple of 8 (a height of 4 or more not a multiple of
 * 4) would be read past its rows. Every level this driver stores is a power
 * of two - no non-power-of-two extension is advertised, and fxTexGetInfo's
 * 8:1 aspect fix-up doubles - so this refuses none today: a guard. */
static __inline int
fxtc_fxt1_size_ok(unsigned int w, unsigned int h)
{
   return w > 0 && h > 0 && (w < 8u || w % 8u == 0) && (h < 4u || h % 4u == 0);
}

/* [0.1.92] the width to hand Mesa's fxt1_decode_1(texture, width, i, j, rgba)
 * for a level w texels wide. It finds texel (i, j)'s block as
 * (j / 4) * (width / 8) + i / 8, while the encoder writes ceil(w / 8) blocks
 * per block row - so for a level narrower than 8 texels and taller than 4
 * (4x8, 2x8, 1x16: the small mipmaps of a tall texture) the true width would
 * decode row 4 and below from the first block row. The width rounded up to a
 * whole block finds every texel's own block; for w >= 8 (a multiple of 8,
 * fxtc_fxt1_size_ok) it is w itself. */
static __inline unsigned int
fxtc_fxt1_row_width(unsigned int w)
{
   return (w + 7u) & ~7u;
}

/* [0.1.92 review] "force": how near each other two writes of a texture are,
 * in SwapBuffers (fxwgl.c rgl_swaps - the wglSwapBuffers calls since the DLL
 * loaded), for the later one to be the game updating the texture in place
 * rather than specifying it anew. A texture written as it plays is written
 * again within a few frames: a cinematic re-uploaded whole every frame (Quake
 * II's Draw_StretchRaw), a video's sub-image at each new video frame (Quake
 * III's RE_UploadCinematic), a dynamic lightmap. A texture specified anew at a
 * level load was last written a whole map earlier: Quake II's lightmap pages
 * (TEXNUM_LIGHTMAPS + n, glTexImage2D'd by LM_UploadBlock at every map load
 * and never deleted), GLQuake's lightmap_textures alike. 64 swaps keeps a
 * 15 Hz video a stream at up to 960 frames a second, and is 0.37 s of Quake
 * II at the 171 fps it read on .124 - no map is reloaded that soon in play (a
 * reload that soon is kept uncompressed for that map, and decided afresh at
 * the next). Within the window a same-size re-specification of a forced level
 * marks the texture, and the mark lives while the writes keep coming; beyond
 * it the specification is decided afresh. So a level re-specified at one size
 * is FXT1-encoded once however often it is written, if its writes come within
 * the window, and at most once per FXTC_QUICK_SWAPS + 1 swaps if they do not -
 * the CPU bound the in-place rule exists for. A swap counter that never moves
 * (a game that presents through no wglSwapBuffers of this DLL) makes every age
 * 0: the first 0.1.92 build's rule, exactly. */
#define FXTC_QUICK_SWAPS 64ul

/* [0.1.92 review] 1: a write `age` SwapBuffers after the texture's (or the
 * level's) previous one comes soon enough to be part of an in-place update.
 * The age is unsigned arithmetic on rgl_swaps (now - then), so it is right
 * across the counter's wrap too. */
static __inline int
fxtc_quick(unsigned long age)
{
   return age <= FXTC_QUICK_SWAPS;
}

/* [0.1.92] "force": why a plain RGB/RGBA request was left uncompressed
 * (fxtc_store.why; [0] unused - the log's breakdown is indexed by it) */
#define FXTC_WHY_TARGET  1   /* not a 2D texture (a 1D one): FXT1 is 2D only */
#define FXTC_WHY_INPLACE 2   /* the texture is updated in place: marked, and
                              * written at most FXTC_QUICK_SWAPS swaps ago */
#define FXTC_WHY_COPY    3   /* glCopyTexImage2D: texels from the framebuffer */
#define FXTC_WHY_RESPEC  4   /* the level held a forced image of the same size,
                              * specified at most FXTC_QUICK_SWAPS swaps ago */
#define FXTC_WHY_SIZE    5   /* a size the FXT1 encoder cannot take (none today) */
#define FXTC_WHY_MIXED   6   /* another level of the texture is stored otherwise */
#define FXTC_WHY_N       7

/* [0.1.92] "force": the texture's OTHER levels (fxtc_peers), as flags */
#define FXTC_P_FORCED 1      /* holds an image force stored as FXT1 - like this one would be */
#define FXTC_P_UNLIKE 2      /* ... force stored as FXT1, from another texel format or as the other FXT1 */
#define FXTC_P_PLAIN  4      /* holds an image force did NOT store as FXT1 */

/* one level of a texture, as fxtc_peers() reads it */
typedef struct {
   int holds;            /* the level holds an image */
   int forced;           /* ... a plain RGB/RGBA one force stored as FXT1 */
   unsigned int plain;   /* its uncompressed texel format, had it not been forced
                          * (fxDDChooseTextureFormat's answer for the request: the
                          * caller's id for it) */
   unsigned int fxt1;    /* the FXT1 format it is stored as */
} fxtc_peer;

/* FXTC_P_* over levels p[0..n) but self, against a level that would be
 * stored from texel format `plain` as `fxt1` (0, 0 for a request force does
 * not store as FXT1: then every forced level is FXTC_P_UNLIKE) */
static __inline int
fxtc_peers(const fxtc_peer *p, int n, int self, unsigned int plain, unsigned int fxt1)
{
   int i, r = 0;

   for (i = 0; i < n; i++) {
      if (i == self || !p[i].holds)
         continue;
      if (!p[i].forced)
         r |= FXTC_P_PLAIN;
      else if (fxt1 && p[i].plain == plain && p[i].fxt1 == fxt1)
         r |= FXTC_P_FORCED;
      else
         r |= FXTC_P_UNLIKE;
   }
   return r;
}

/* [0.1.92] what "force" knows about a level besides its format (fxDDTexImage2D
 * fills it on a Voodoo4/5 in force mode and passes NULL otherwise) */
typedef struct {
   unsigned int w, h;    /* the level as this driver stores it (mml->width/height) */
   int inplace;          /* the texture carries the in-place mark (tfxTexInfo.fxtcInplace) */
   int copy;             /* glCopyTexImage2D: the texels come from the framebuffer */
   int respec;           /* the level held a forced image of this same w x h */
   int peers;            /* fxtc_peers() over the texture's other levels */
   /* [0.1.92 review] when, in SwapBuffers before this one (fxtc_quick) */
   unsigned long inplace_age;  /* ... the texture was last written - its newest
                                * level's tfxMipMapLevel.fxtcWriteSwap, this
                                * level's previous write included (read when
                                * inplace) */
   unsigned long respec_age;   /* ... that forced image was specified (read when
                                * respec) */
} fxtc_lvl;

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
   /* [0.1.92] "force" only - all 0 in every other mode and without a level */
   int forced;           /* 1: a plain RGB/RGBA request stored as FXT1
                          * (compressed = 1, format = the FXT1 format) */
   int fkept;            /* 1: a plain RGB/RGBA request left uncompressed */
   int why;              /* FXTC_WHY_* when fkept, else 0 */
   int unforce;          /* 1: re-store the texture's other forced levels
                          * uncompressed before this one is stored */
   int mark;             /* 1: the texture is updated in place from now on */
   int expire;           /* [0.1.92 review] 1: the texture carries the in-place
                          * mark but was last written more than FXTC_QUICK_SWAPS
                          * swaps ago - a reload: the caller clears the mark,
                          * and this level is decided as a new texture's */
   int again;            /* [0.1.92 review] 1: forced where the first 0.1.92
                          * build kept the level uncompressed - an expired mark,
                          * or a same-size re-specification of a forced level
                          * more than FXTC_QUICK_SWAPS swaps after its previous
                          * one (counted and logged) */
} fxtc_store;

/* The 0.1.89/0.1.91 decision, unchanged, for every mode (only FXTC_OFF is not
 * the default here - FXTC_FORCE stores a compressed request as game mode
 * does): for an uncompressed source (or none: glTexImage(NULL)) with internal
 * format f. s3tc_as_fxt1 = FX_COMPRESS_S3TC_AS_FXT1_HACK (1 in every build);
 * tc_napalm = what Mesa's FX_TC_NAPALM block tested, decided by the caller at
 * run time since the 0.1.89 review: a Voodoo4/5 and a 2D texture. Exactly one
 * of compressed / kept / nofxt1 is set for a compressed request (specific or
 * generic), none for any other format, which is stored as asked. */
static __inline fxtc_store
fxtc_compressed(int mode, unsigned int f, int s3tc_as_fxt1, int tc_napalm)
{
   fxtc_store s;
   const int rgb_generic = (f == FXTC_GL_COMPRESSED_RGB || f == FXTC_GL_COMPRESSED_RGBA);
   const unsigned int fxt1 = (fxtc_base(f) == FXTC_GL_RGB) ? FXTC_GL_COMPRESSED_RGB_FXT1_3DFX
                                                          : FXTC_GL_COMPRESSED_RGBA_FXT1_3DFX;

   s.format = f;
   s.compressed = 0;
   s.kept = 0;
   s.nofxt1 = 0;
   s.forced = 0;
   s.fkept = 0;
   s.why = 0;
   s.unforce = 0;
   s.mark = 0;
   s.expire = 0;
   s.again = 0;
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

/* THE decision. mode: fxtc_mode()'s answer (anything but FXTC_OFF - the -1
 * "not read yet" included - is the default); s3tc_as_fxt1 and tc_napalm as
 * fxtc_compressed() reads them; lv: the level as "force" sees it - NULL in
 * every other mode and below a Voodoo4, and with mode != FXTC_FORCE or lv ==
 * NULL the answer is fxtc_compressed()'s, the 0.1.91 decision, field for
 * field (the force fields 0).
 * In force mode, for a plain RGB/RGBA request (fxtc_plain_base): forced -
 * stored as the FXT1 format of its base, compressed - unless, in this order,
 * the texture is not 2D (tc_napalm 0: a 1D one), it is being updated in place
 * (it carries the in-place mark and was last written at most FXTC_QUICK_SWAPS
 * swaps ago), this is a glCopyTexImage2D, it re-specifies a forced level at
 * the same size at most FXTC_QUICK_SWAPS swaps after that level's previous
 * specification, the encoder cannot take the size, or another level of the
 * texture is not forced alike (fxtc_peers: FXTC_P_UNLIKE / FXTC_P_PLAIN); then
 * fkept with that reason. Exactly one of forced / fkept is set for a plain
 * RGB/RGBA request, neither for any other format (whose answer stays
 * fxtc_compressed()'s). For EVERY request in force mode: expire when the
 * texture carries the in-place mark but was last written more than
 * FXTC_QUICK_SWAPS swaps ago (a reload: the caller clears the mark first, and
 * the request is decided as for a texture never updated in place); unforce
 * when the level ends up not forced while another level of the texture is
 * (FXTC_P_FORCED / FXTC_P_UNLIKE) - the texture would mix two storages - and
 * mark for a glCopyTexImage2D or a quick same-size re-specification of a
 * forced level (the texture is updated in place). again (with forced) where
 * the first 0.1.92 build kept the level: an expired mark, or a same-size
 * re-specification of a forced level that was not quick. With every age 0 the
 * answer is the first 0.1.92 build's, field for field (expire and again 0).
 * So after the caller acts on it, a texture's levels are all forced alike or
 * none is, and no level of a texture carrying the mark is forced.
 * Idempotent: deciding again about the format it returns gives the same
 * format and compressed (a forced level's FXT1 format is a specific
 * compressed one, which game mode keeps).
 * (fxDDTexImage2D's GL_SGIS_generate_mipmap recursion re-enters with
 * the decided format, but never with a compressed one: that extension is
 * advertised only below a Voodoo4 and the compression extensions only on a
 * Voodoo4/5 - fxdd.c - and Mesa refuses a specific compressed format for a 1D
 * texture - teximage.c - so the property is a guard, not a path anything
 * takes today.) */
static __inline fxtc_store
fxtc_teximage(int mode, unsigned int f, int s3tc_as_fxt1, int tc_napalm, const fxtc_lvl *lv)
{
   fxtc_store s = fxtc_compressed(mode, f, s3tc_as_fxt1, tc_napalm);
   const unsigned int base = fxtc_plain_base(f);
   const int others_forced = lv ? (lv->peers & (FXTC_P_FORCED | FXTC_P_UNLIKE)) != 0 : 0;
   int inplace, respec, why = 0;

   if (mode != FXTC_FORCE || !lv)
      return s;
   /* [0.1.92 review] an update in place is writes that keep coming: a mark
    * whose last write is older than the window has expired, and a same-size
    * re-specification that comes later than the window is a reload */
   inplace = lv->inplace && fxtc_quick(lv->inplace_age);
   respec = lv->respec && fxtc_quick(lv->respec_age);
   s.expire = lv->inplace && !inplace;
   s.mark = lv->copy || respec;
   if (!base) {
      /* not a plain RGB/RGBA request: stored as game mode stores it */
      s.unforce = others_forced;
      return s;
   }
   if (!tc_napalm)
      why = FXTC_WHY_TARGET;
   else if (inplace)
      why = FXTC_WHY_INPLACE;
   else if (lv->copy)
      why = FXTC_WHY_COPY;
   else if (respec)
      why = FXTC_WHY_RESPEC;
   else if (!fxtc_fxt1_size_ok(lv->w, lv->h))
      why = FXTC_WHY_SIZE;
   else if (lv->peers & (FXTC_P_UNLIKE | FXTC_P_PLAIN))
      why = FXTC_WHY_MIXED;
   if (why) {
      s.fkept = 1;
      s.why = why;
      s.unforce = others_forced;
      return s;
   }
   s.format = (base == FXTC_GL_RGB) ? FXTC_GL_COMPRESSED_RGB_FXT1_3DFX
                                    : FXTC_GL_COMPRESSED_RGBA_FXT1_3DFX;
   s.compressed = 1;
   s.forced = 1;
   s.again = s.expire || (lv->respec && !respec);
   return s;
}

#endif /* FXTEXCOMP_H */
