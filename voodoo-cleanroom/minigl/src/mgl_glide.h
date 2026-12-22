/* SPDX-License-Identifier: MIT */
/*
 * mgl_glide.h - mglx's own declaration of the part of the Glide 2 API it calls (WP0).
 * Part of mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * Written for mglx; no text comes from Glide's headers. The identifiers are the API's own
 * (a program has to use them to link, and to be read by anyone who knows Glide). Every
 * value, size and field offset below is an interface fact, and
 * tests/python/test_minigl_build.py compares each one with the Glide 2 fork's headers at
 * test time. Never include the fork's headers in mglx: they are not MIT.
 *
 * What is here: the basic types; the values the arguments of the functions in
 * ../glide2x.def take; the structures those functions read or fill; their prototypes; and
 * a few Voodoo 2 register facts (fbzMode) that state.c models. Nothing else.
 *
 * Pure modules include this header on the host (tests/native), where nothing is linked
 * against Glide: there MGL_GRAPI is empty and the prototypes are never called.
 */
#ifndef MGL_GLIDE_H
#define MGL_GLIDE_H

/* ---- basic types ----------------------------------------------------------------------
 * 32-bit ints on every target mglx and its host tests build for (the fork uses long on
 * Win32; the size and the calling convention are the same, and int keeps FxU32 32 bits on
 * a 64-bit host). */
typedef unsigned char  FxU8;
typedef signed char    FxI8;
typedef unsigned short FxU16;
typedef signed short   FxI16;
typedef int            FxI32;
typedef unsigned int   FxU32;
typedef int            FxBool;
#define FXTRUE  1
#define FXFALSE 0

/* Glide 2's exports are stdcall (decorated _name@N) and mglx imports them from glide2x.dll
 * through out/libglide2x.a, made from ../glide2x.def. dllimport makes each call one
 * indirect call instead of a jump through a thunk. */
#if defined(_WIN32)
#  define MGL_GRAPI    __attribute__((__stdcall__))
#  define MGL_GRIMPORT __attribute__((__dllimport__))
#else
#  define MGL_GRAPI
#  define MGL_GRIMPORT
#endif

/* ---- sizes ----------------------------------------------------------------------------- */
#define MGL_GR_TMUS        2    /* texture units in GrVertex and in the board tables */
#define MGL_GR_MAX_SST     4    /* boards in GrHwConfiguration */
#define MGL_GR_STATE_BYTES 312  /* GrState: grGlideGetState's opaque block (Glide 2) */
#define GR_FOG_TABLE_SIZE  64   /* entries grFogTable reads */

/* ---- chips and boards ------------------------------------------------------------------ */
#define GR_TMU0 0
#define GR_TMU1 1
#define GR_TMU2 2
#define GR_FBI  3

#define GR_SSTTYPE_VOODOO  0
#define GR_SSTTYPE_SST96   1
#define GR_SSTTYPE_AT3D    2
#define GR_SSTTYPE_Voodoo2 3

/* ---- grSstWinOpen ---------------------------------------------------------------------- */
#define GR_RESOLUTION_320x200   0x0
#define GR_RESOLUTION_320x240   0x1
#define GR_RESOLUTION_400x256   0x2
#define GR_RESOLUTION_512x384   0x3
#define GR_RESOLUTION_640x200   0x4
#define GR_RESOLUTION_640x350   0x5
#define GR_RESOLUTION_640x400   0x6
#define GR_RESOLUTION_640x480   0x7
#define GR_RESOLUTION_800x600   0x8
#define GR_RESOLUTION_960x720   0x9
#define GR_RESOLUTION_856x480   0xa
#define GR_RESOLUTION_512x256   0xb
#define GR_RESOLUTION_1024x768  0xc
#define GR_RESOLUTION_1280x1024 0xd
#define GR_RESOLUTION_1600x1200 0xe
#define GR_RESOLUTION_400x300   0xf
#define GR_RESOLUTION_NONE      0xff

#define GR_REFRESH_60Hz  0x0
#define GR_REFRESH_70Hz  0x1
#define GR_REFRESH_72Hz  0x2
#define GR_REFRESH_75Hz  0x3
#define GR_REFRESH_80Hz  0x4
#define GR_REFRESH_90Hz  0x5
#define GR_REFRESH_100Hz 0x6
#define GR_REFRESH_85Hz  0x7
#define GR_REFRESH_120Hz 0x8
#define GR_REFRESH_NONE  0xff

#define GR_COLORFORMAT_ARGB 0x0
#define GR_COLORFORMAT_ABGR 0x1
#define GR_COLORFORMAT_RGBA 0x2
#define GR_COLORFORMAT_BGRA 0x3

#define GR_ORIGIN_UPPER_LEFT 0x0
#define GR_ORIGIN_LOWER_LEFT 0x1
#define GR_ORIGIN_ANY        0xff

/* grSstControl */
#define GR_CONTROL_ACTIVATE   0x1
#define GR_CONTROL_DEACTIVATE 0x2
#define GR_CONTROL_RESIZE     0x3
#define GR_CONTROL_MOVE       0x4

/* grHints: the hint type, then for GR_HINT_STWHINT the bits saying which s, t and w
 * differ between the FBI and the TMUs */
#define GR_HINT_STWHINT             0
#define GR_HINT_FIFOCHECKHINT       1
#define GR_HINT_FPUPRECISION        2
#define GR_HINT_ALLOW_MIPMAP_DITHER 3
#define GR_HINT_LFB_WRITE           4
#define GR_HINT_LFB_PROTECT         5
#define GR_HINT_LFB_RESET           6
#define GR_STWHINT_W_DIFF_FBI   (1u << 0)
#define GR_STWHINT_W_DIFF_TMU0  (1u << 1)
#define GR_STWHINT_ST_DIFF_TMU0 (1u << 2)
#define GR_STWHINT_W_DIFF_TMU1  (1u << 3)
#define GR_STWHINT_ST_DIFF_TMU1 (1u << 4)
#define GR_STWHINT_W_DIFF_TMU2  (1u << 5)
#define GR_STWHINT_ST_DIFF_TMU2 (1u << 6)

/* ---- buffers --------------------------------------------------------------------------- */
#define GR_BUFFER_FRONTBUFFER  0x0
#define GR_BUFFER_BACKBUFFER   0x1
#define GR_BUFFER_AUXBUFFER    0x2
#define GR_BUFFER_DEPTHBUFFER  0x3
#define GR_BUFFER_ALPHABUFFER  0x4
#define GR_BUFFER_TRIPLEBUFFER 0x5

/* ---- comparisons (grDepthBufferFunction, grAlphaTestFunction) ---------------------------- */
#define GR_CMP_NEVER    0x0
#define GR_CMP_LESS     0x1
#define GR_CMP_EQUAL    0x2
#define GR_CMP_LEQUAL   0x3
#define GR_CMP_GREATER  0x4
#define GR_CMP_NOTEQUAL 0x5
#define GR_CMP_GEQUAL   0x6
#define GR_CMP_ALWAYS   0x7

/* ---- depth ----------------------------------------------------------------------------- */
#define GR_DEPTHBUFFER_DISABLE                 0x0
#define GR_DEPTHBUFFER_ZBUFFER                 0x1
#define GR_DEPTHBUFFER_WBUFFER                 0x2
#define GR_DEPTHBUFFER_ZBUFFER_COMPARE_TO_BIAS 0x3
#define GR_DEPTHBUFFER_WBUFFER_COMPARE_TO_BIAS 0x4

/* the depth values grBufferClear takes for "nearest" and "farthest" in each mode */
#define GR_ZDEPTHVALUE_NEAREST  0xffff
#define GR_ZDEPTHVALUE_FARTHEST 0x0000
#define GR_WDEPTHVALUE_NEAREST  0x0000
#define GR_WDEPTHVALUE_FARTHEST 0xffff

/* ---- culling --------------------------------------------------------------------------- */
#define GR_CULL_DISABLE  0x0
#define GR_CULL_NEGATIVE 0x1
#define GR_CULL_POSITIVE 0x2

/* ---- alpha blending (grAlphaBlendFunction) ----------------------------------------------
 * Codes 2, 6 and 0xf mean different things on the two sides: 2 is the OTHER operand's colour
 * (DST_COLOR as a source factor, SRC_COLOR as a destination factor), 6 is one minus it, and
 * 0xf is ALPHA_SATURATE as a source factor and PREFOG_COLOR as a destination factor. */
#define GR_BLEND_ZERO                0x0
#define GR_BLEND_SRC_ALPHA           0x1
#define GR_BLEND_SRC_COLOR           0x2
#define GR_BLEND_DST_COLOR           0x2
#define GR_BLEND_DST_ALPHA           0x3
#define GR_BLEND_ONE                 0x4
#define GR_BLEND_ONE_MINUS_SRC_ALPHA 0x5
#define GR_BLEND_ONE_MINUS_SRC_COLOR 0x6
#define GR_BLEND_ONE_MINUS_DST_COLOR 0x6
#define GR_BLEND_ONE_MINUS_DST_ALPHA 0x7
#define GR_BLEND_ALPHA_SATURATE      0xf
#define GR_BLEND_PREFOG_COLOR        0xf

/* ---- colour and alpha combine (grColorCombine, grAlphaCombine) ---------------------------- */
#define GR_COMBINE_FUNCTION_ZERO                                    0x0
#define GR_COMBINE_FUNCTION_NONE                                    0x0
#define GR_COMBINE_FUNCTION_LOCAL                                   0x1
#define GR_COMBINE_FUNCTION_LOCAL_ALPHA                             0x2
#define GR_COMBINE_FUNCTION_SCALE_OTHER                             0x3
#define GR_COMBINE_FUNCTION_BLEND_OTHER                             0x3
#define GR_COMBINE_FUNCTION_SCALE_OTHER_ADD_LOCAL                   0x4
#define GR_COMBINE_FUNCTION_SCALE_OTHER_ADD_LOCAL_ALPHA             0x5
#define GR_COMBINE_FUNCTION_SCALE_OTHER_MINUS_LOCAL                 0x6
#define GR_COMBINE_FUNCTION_SCALE_OTHER_MINUS_LOCAL_ADD_LOCAL       0x7
#define GR_COMBINE_FUNCTION_BLEND                                   0x7
#define GR_COMBINE_FUNCTION_SCALE_OTHER_MINUS_LOCAL_ADD_LOCAL_ALPHA 0x8
#define GR_COMBINE_FUNCTION_SCALE_MINUS_LOCAL_ADD_LOCAL             0x9
#define GR_COMBINE_FUNCTION_BLEND_LOCAL                             0x9
#define GR_COMBINE_FUNCTION_SCALE_MINUS_LOCAL_ADD_LOCAL_ALPHA       0x10

#define GR_COMBINE_FACTOR_ZERO                    0x0
#define GR_COMBINE_FACTOR_NONE                    0x0
#define GR_COMBINE_FACTOR_LOCAL                   0x1
#define GR_COMBINE_FACTOR_OTHER_ALPHA             0x2
#define GR_COMBINE_FACTOR_LOCAL_ALPHA             0x3
#define GR_COMBINE_FACTOR_TEXTURE_ALPHA           0x4
#define GR_COMBINE_FACTOR_DETAIL_FACTOR           0x4
#define GR_COMBINE_FACTOR_TEXTURE_RGB             0x5
#define GR_COMBINE_FACTOR_LOD_FRACTION            0x5
#define GR_COMBINE_FACTOR_ONE                     0x8
#define GR_COMBINE_FACTOR_ONE_MINUS_LOCAL         0x9
#define GR_COMBINE_FACTOR_ONE_MINUS_OTHER_ALPHA   0xa
#define GR_COMBINE_FACTOR_ONE_MINUS_LOCAL_ALPHA   0xb
#define GR_COMBINE_FACTOR_ONE_MINUS_TEXTURE_ALPHA 0xc
#define GR_COMBINE_FACTOR_ONE_MINUS_DETAIL_FACTOR 0xc
#define GR_COMBINE_FACTOR_ONE_MINUS_LOD_FRACTION  0xd

#define GR_COMBINE_LOCAL_ITERATED 0x0
#define GR_COMBINE_LOCAL_CONSTANT 0x1
#define GR_COMBINE_LOCAL_NONE     0x1
#define GR_COMBINE_LOCAL_DEPTH    0x2

#define GR_COMBINE_OTHER_ITERATED 0x0
#define GR_COMBINE_OTHER_TEXTURE  0x1
#define GR_COMBINE_OTHER_CONSTANT 0x2
#define GR_COMBINE_OTHER_NONE     0x2

/* ---- texture combine (grTexCombine) ------------------------------------------------------ */
#define GR_TEXTURECOMBINE_ZERO           0x0
#define GR_TEXTURECOMBINE_DECAL          0x1
#define GR_TEXTURECOMBINE_OTHER          0x2
#define GR_TEXTURECOMBINE_ADD            0x3
#define GR_TEXTURECOMBINE_MULTIPLY       0x4
#define GR_TEXTURECOMBINE_SUBTRACT       0x5
#define GR_TEXTURECOMBINE_DETAIL         0x6
#define GR_TEXTURECOMBINE_DETAIL_OTHER   0x7
#define GR_TEXTURECOMBINE_TRILINEAR_ODD  0x8
#define GR_TEXTURECOMBINE_TRILINEAR_EVEN 0x9
#define GR_TEXTURECOMBINE_ONE            0xa

/* ---- fog --------------------------------------------------------------------------------- */
#define GR_FOG_DISABLE             0x0
#define GR_FOG_WITH_ITERATED_ALPHA 0x1
#define GR_FOG_WITH_TABLE          0x2
#define GR_FOG_WITH_ITERATED_Z     0x3
#define GR_FOG_MULT2               0x100
#define GR_FOG_ADD2                0x200

/* ---- textures ---------------------------------------------------------------------------- */
/* level of detail: the side of the largest level, 256 down to 1 */
#define GR_LOD_256 0x0
#define GR_LOD_128 0x1
#define GR_LOD_64  0x2
#define GR_LOD_32  0x3
#define GR_LOD_16  0x4
#define GR_LOD_8   0x5
#define GR_LOD_4   0x6
#define GR_LOD_2   0x7
#define GR_LOD_1   0x8

/* width x height */
#define GR_ASPECT_8x1 0x0
#define GR_ASPECT_4x1 0x1
#define GR_ASPECT_2x1 0x2
#define GR_ASPECT_1x1 0x3
#define GR_ASPECT_1x2 0x4
#define GR_ASPECT_1x4 0x5
#define GR_ASPECT_1x8 0x6

#define GR_TEXFMT_8BIT               0x0
#define GR_TEXFMT_RGB_332            0x0
#define GR_TEXFMT_YIQ_422            0x1
#define GR_TEXFMT_ALPHA_8            0x2
#define GR_TEXFMT_INTENSITY_8        0x3
#define GR_TEXFMT_ALPHA_INTENSITY_44 0x4
#define GR_TEXFMT_P_8                0x5
#define GR_TEXFMT_16BIT              0x8
#define GR_TEXFMT_ARGB_8332          0x8
#define GR_TEXFMT_AYIQ_8422          0x9
#define GR_TEXFMT_RGB_565            0xa
#define GR_TEXFMT_ARGB_1555          0xb
#define GR_TEXFMT_ARGB_4444          0xc
#define GR_TEXFMT_ALPHA_INTENSITY_88 0xd
#define GR_TEXFMT_AP_88              0xe

/* which levels of a mipmap a download or a source covers */
#define GR_MIPMAPLEVELMASK_EVEN 0x1
#define GR_MIPMAPLEVELMASK_ODD  0x2
#define GR_MIPMAPLEVELMASK_BOTH 0x3

#define GR_MIPMAP_DISABLE        0x0
#define GR_MIPMAP_NEAREST        0x1
#define GR_MIPMAP_NEAREST_DITHER 0x2

#define GR_TEXTURECLAMP_WRAP  0x0
#define GR_TEXTURECLAMP_CLAMP 0x1

#define GR_TEXTUREFILTER_POINT_SAMPLED 0x0
#define GR_TEXTUREFILTER_BILINEAR      0x1

/* grTexDownloadTable: mglx loads only the palette, never an NCC table (plan section 4.9) */
#define GR_TEXTABLE_NCC0    0x0
#define GR_TEXTABLE_NCC1    0x1
#define GR_TEXTABLE_PALETTE 0x2

/* ---- the linear frame buffer (grLfbLock, grLfbReadRegion) --------------------------------- */
#define GR_LFB_READ_ONLY  0x00
#define GR_LFB_WRITE_ONLY 0x01
#define GR_LFB_IDLE       0x00
#define GR_LFB_NOIDLE     0x10

#define GR_LFBWRITEMODE_565        0x0
#define GR_LFBWRITEMODE_555        0x1
#define GR_LFBWRITEMODE_1555       0x2
#define GR_LFBWRITEMODE_888        0x4
#define GR_LFBWRITEMODE_8888       0x5
#define GR_LFBWRITEMODE_565_DEPTH  0xc
#define GR_LFBWRITEMODE_555_DEPTH  0xd
#define GR_LFBWRITEMODE_1555_DEPTH 0xe
#define GR_LFBWRITEMODE_ZA16       0xf
#define GR_LFBWRITEMODE_ANY        0xff

/* ---- structures ---------------------------------------------------------------------------
 * Field names follow the API so that the value test can compare offsets field by field. */

/* one TMU's part of a vertex: s/w, t/w and 1/w */
typedef struct {
    float sow, tow, oow;
} GrTmuVertex;

/* a vertex as Glide 2 draws it: 60 bytes, x at 0 through oow at 8 (in floats), then one
 * GrTmuVertex per TMU. Positions are window coordinates; colours and alpha run 0..255;
 * ooz is the Z-buffer depth (0..65535); oow is 1/w, used for the W buffer, fog and
 * perspective. z is carried, not used as the depth. */
typedef struct {
    float x, y, z;
    float r, g, b;
    float ooz;
    float a;
    float oow;
    GrTmuVertex tmuvtx[MGL_GR_TMUS];
} GrVertex;

_Static_assert(sizeof(GrVertex) == 60, "Glide 2's GrVertex with two TMUs is 60 bytes");

/* a texture as grTexSource and the download and size functions take it */
typedef struct {
    FxI32 smallLod;     /* GR_LOD_* of the smallest level held (the larger number) */
    FxI32 largeLod;     /* GR_LOD_* of the largest level */
    FxI32 aspectRatio;  /* GR_ASPECT_* */
    FxI32 format;       /* GR_TEXFMT_* */
    void *data;         /* the levels, largest first, packed */
} GrTexInfo;

/* what grLfbLock fills in; size must be set to sizeof(GrLfbInfo_t) before the call */
typedef struct {
    int   size;
    void *lfbPtr;
    FxU32 strideInBytes;
    FxI32 writeMode;    /* GR_LFBWRITEMODE_* */
    FxI32 origin;       /* GR_ORIGIN_* */
} GrLfbInfo_t;

/* grSstQueryHardware's answer. RAM sizes are in MB. A Voodoo 2 answers type
 * GR_SSTTYPE_Voodoo2 and fills sstBoard.Voodoo2Config, which has VoodooConfig's layout. */
typedef struct {
    int tmuRev;
    int tmuRam;
} GrTMUConfig_t;

typedef struct {
    int    fbRam;
    int    fbiRev;
    int    nTexelfx;            /* TMUs on the board */
    FxBool sliDetect;
    GrTMUConfig_t tmuConfig[MGL_GR_TMUS];
} GrVoodooConfig_t;

typedef struct {
    int fbRam;
    int nTexelfx;
    GrTMUConfig_t tmuConfig;
} GrSst96Config_t;

typedef struct {
    int rev;
} GrAT3DConfig_t;

typedef struct {
    int num_sst;
    struct {
        int type;               /* GR_SSTTYPE_* */
        union {
            GrVoodooConfig_t VoodooConfig;
            GrSst96Config_t  SST96Config;
            GrAT3DConfig_t   AT3DConfig;
            GrVoodooConfig_t Voodoo2Config;
        } sstBoard;
    } SSTs[MGL_GR_MAX_SST];
} GrHwConfiguration;

/* grSstPerfStats: pixel counters since the last grSstResetPerfStats */
typedef struct {
    FxU32 pixelsIn;
    FxU32 chromaFail;
    FxU32 zFuncFail;
    FxU32 aFuncFail;
    FxU32 pixelsOut;
} GrSstPerfStats_t;

/* grGlideGetState / grGlideSetState: opaque */
typedef struct {
    char pad[MGL_GR_STATE_BYTES];
} GrState;

/* ---- the functions mglx imports: exactly the names in ../glide2x.def -----------------------
 * The comment after each is its stack pop; the value test compiles these declarations for
 * Win32 and checks every decoration against glide2x.def. */
#define MGL_GR(ret) extern MGL_GRIMPORT ret MGL_GRAPI

/* state */
MGL_GR(void) grAlphaBlendFunction(FxI32 rgb_src, FxI32 rgb_dst, FxI32 alpha_src, FxI32 alpha_dst);  /* 16 */
MGL_GR(void) grAlphaCombine(FxI32 function, FxI32 factor, FxI32 local, FxI32 other, FxBool invert); /* 20 */
MGL_GR(void) grAlphaTestFunction(FxI32 function);                                     /* 4 */
MGL_GR(void) grAlphaTestReferenceValue(FxU8 value);                                   /* 4 */
MGL_GR(void) grColorCombine(FxI32 function, FxI32 factor, FxI32 local, FxI32 other, FxBool invert); /* 20 */
MGL_GR(void) grColorMask(FxBool rgb, FxBool alpha);                                   /* 8 */
MGL_GR(void) grConstantColorValue(FxU32 color);                                       /* 4 */
MGL_GR(void) grCullMode(FxI32 mode);                                                  /* 4 */
MGL_GR(void) grDepthBiasLevel(FxI16 level);                                           /* 4 */
MGL_GR(void) grDepthBufferFunction(FxI32 function);                                   /* 4 */
MGL_GR(void) grDepthBufferMode(FxI32 mode);                                           /* 4 */
MGL_GR(void) grDepthMask(FxBool enable);                                              /* 4 */
MGL_GR(void) grClipWindow(FxU32 minx, FxU32 miny, FxU32 maxx, FxU32 maxy);            /* 16 */
MGL_GR(void) grFogColorValue(FxU32 color);                                            /* 4 */
MGL_GR(void) grFogMode(FxI32 mode);                                                   /* 4 */
MGL_GR(void) grFogTable(const FxU8 table[]);                                          /* 4 */
MGL_GR(void) grHints(FxU32 type, FxU32 hints);                                        /* 8 */
MGL_GR(void) grRenderBuffer(FxI32 buffer);                                            /* 4 */
MGL_GR(void) grGlideGetState(GrState *state);                                         /* 4 */
MGL_GR(void) grGlideSetState(const GrState *state);                                   /* 4 */

/* frame buffer and swap */
MGL_GR(void) grBufferClear(FxU32 color, FxU8 alpha, FxU16 depth);                     /* 12 */
MGL_GR(int)  grBufferNumPending(void);                                                /* 0 */
MGL_GR(void) grBufferSwap(int swap_interval);                                         /* 4 */

/* drawing */
MGL_GR(void) grDrawLine(const GrVertex *a, const GrVertex *b);                        /* 8 */
MGL_GR(void) grDrawPoint(const GrVertex *p);                                          /* 4 */
MGL_GR(void) grDrawTriangle(const GrVertex *a, const GrVertex *b, const GrVertex *c); /* 12 */
MGL_GR(void) grDrawPolygonVertexList(int count, const GrVertex list[]);               /* 8 */

/* the library and the board */
MGL_GR(void)   grGlideInit(void);                                                     /* 0 */
MGL_GR(void)   grGlideShutdown(void);                                                 /* 0 */
MGL_GR(FxBool) grSstQueryHardware(GrHwConfiguration *config);                         /* 4 */
MGL_GR(void)   grSstSelect(int board);                                                /* 4 */
MGL_GR(FxBool) grSstWinOpen(FxU32 hwnd, FxI32 resolution, FxI32 refresh, FxI32 color_format,
                            FxI32 origin, int color_buffers, int aux_buffers);        /* 28 */
MGL_GR(void)   grSstWinClose(void);                                                   /* 0 */
MGL_GR(FxBool) grSstControl(FxU32 code);                                              /* 4 */
MGL_GR(void)   grSstIdle(void);                                                       /* 0 */
MGL_GR(void)   grSstOrigin(FxI32 origin);                                             /* 4 */
MGL_GR(void)   grSstPerfStats(GrSstPerfStats_t *stats);                               /* 4 */
MGL_GR(void)   grSstResetPerfStats(void);                                             /* 0 */

/* textures */
MGL_GR(FxU32) grTexCalcMemRequired(FxI32 small_lod, FxI32 large_lod, FxI32 aspect, FxI32 format); /* 16 */
MGL_GR(void)  grTexClampMode(FxI32 tmu, FxI32 s_mode, FxI32 t_mode);                  /* 12 */
MGL_GR(void)  grTexCombine(FxI32 tmu, FxI32 rgb_function, FxI32 rgb_factor, FxI32 alpha_function,
                           FxI32 alpha_factor, FxBool rgb_invert, FxBool alpha_invert); /* 28 */
MGL_GR(void)  grTexDownloadMipMap(FxI32 tmu, FxU32 start, FxU32 even_odd, GrTexInfo *info); /* 16 */
MGL_GR(void)  grTexDownloadMipMapLevelPartial(FxI32 tmu, FxU32 start, FxI32 this_lod, FxI32 large_lod,
                                              FxI32 aspect, FxI32 format, FxU32 even_odd,
                                              void *data, int first_row, int last_row); /* 40 */
MGL_GR(void)  grTexDownloadTable(FxI32 tmu, FxU32 table_type, void *data);            /* 12 */
MGL_GR(void)  grTexFilterMode(FxI32 tmu, FxI32 min_filter, FxI32 mag_filter);         /* 12 */
MGL_GR(FxU32) grTexMinAddress(FxI32 tmu);                                             /* 4 */
MGL_GR(FxU32) grTexMaxAddress(FxI32 tmu);                                             /* 4 */
MGL_GR(void)  grTexMipMapMode(FxI32 tmu, FxI32 mode, FxBool lod_blend);               /* 12 */
MGL_GR(void)  grTexSource(FxI32 tmu, FxU32 start, FxU32 even_odd, GrTexInfo *info);   /* 16 */
MGL_GR(FxU32) grTexTextureMemRequired(FxU32 even_odd, GrTexInfo *info);               /* 8 */

/* fog tables */
MGL_GR(void) guFogGenerateExp(FxU8 table[], float density);                           /* 8 */
MGL_GR(void) guFogGenerateExp2(FxU8 table[], float density);                          /* 8 */
MGL_GR(void) guFogGenerateLinear(FxU8 table[], float near_w, float far_w);            /* 12 */

/* the linear frame buffer (332ee07b uses the lock pair, later builds the region read) */
MGL_GR(FxBool) grLfbLock(FxU32 lock_type, FxI32 buffer, FxI32 write_mode, FxI32 origin,
                         FxBool pixel_pipeline, GrLfbInfo_t *info);                   /* 24 */
MGL_GR(FxBool) grLfbUnlock(FxU32 lock_type, FxI32 buffer);                            /* 8 */
MGL_GR(FxBool) grLfbReadRegion(FxI32 buffer, FxU32 x, FxU32 y, FxU32 width, FxU32 height,
                               FxU32 dst_stride, void *dst);                          /* 28 */

/* ---- Voodoo 2 register facts that state.c models (spec r1.16: fbzMode, fbzColorPath) ------
 * The Glide state cache (plan section 4.6, WP4) keeps the fbzMode bits each Glide call sets,
 * because grBufferClear clears the depth buffer only with the depth enable and the aux write
 * mask both set, and colour only with the RGB write mask. Checked against the fork's
 * incsrc/cvgdefs.h by the value test. */
#define MGL_FBZ_RECTCLIP      (1u << 0)   /* the clip rectangle is on */
#define MGL_FBZ_WBUFFER       (1u << 3)   /* depth from 1/w instead of z */
#define MGL_FBZ_DEPTH_EN      (1u << 4)   /* the depth test (and the buffer) is on */
#define MGL_FBZ_ZFUNC_SHIFT   5           /* 3-bit depth function: LT, EQ, GT bits */
#define MGL_FBZ_ZFUNC_MASK    (7u << 5)
#define MGL_FBZ_DITHER        (1u << 8)
#define MGL_FBZ_RGB_WMASK     (1u << 9)   /* colour writes */
#define MGL_FBZ_AUX_WMASK     (1u << 10)  /* depth/alpha (aux buffer) writes */
#define MGL_FBZ_DITHER2X2     (1u << 11)
#define MGL_FBZ_DRAWBUF_SHIFT 14
#define MGL_FBZ_DRAWBUF_MASK  (3u << 14)
#define MGL_FBZ_DRAWBUF_FRONT (0u << 14)
#define MGL_FBZ_DRAWBUF_BACK  (1u << 14)
#define MGL_FBZ_ZBIAS         (1u << 16)
#define MGL_FBZ_YORIGIN       (1u << 17)  /* y = 0 at the bottom */
#define MGL_FBZ_ALPHA_PLANES  (1u << 18)  /* the aux buffer holds alpha, not depth */
#define MGL_FBZ_DITHER_SUB    (1u << 19)
#define MGL_FBZ_ZCMP_ZACOLOR  (1u << 20)
#define MGL_FBZ_DEPTH_FLOAT   (1u << 21)
/* fbzColorPath bit 28 clamps the RGBA and Z iterators. Glide never sets it, so a Z outside
 * 0..65535 wraps (plan section 4.8): every ooz mglx sends stays inside, with a margin. */
#define MGL_FCP_RGBAZ_CLAMP   (1u << 28)

#endif /* MGL_GLIDE_H */
