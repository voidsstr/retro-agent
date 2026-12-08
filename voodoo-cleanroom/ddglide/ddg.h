/*
 * ddg.h - ddglide: a DirectDraw / Direct3D (DirectX 6) -> Glide 3 translator,
 * scoped to System Shock 2's Dark Engine renderer (lgd3d d6*: IDirectDraw4,
 * IDirectDrawSurface4, IDirect3D3, IDirect3DDevice3, pre-transformed vertices,
 * two texture stages), for the Voodoo 5 6000 on .124.
 *
 * WHY: on this card OpenGL is fast because of the Glide under it - a command
 * FIFO in memory, tiled buffers scanned out directly, four chips in SLI. The
 * Dark Engine has no OpenGL or Glide renderer, and System Shock 2's Direct3D
 * frame spends ~16 ms of ~30 pushing single register writes through our D3D
 * HAL to one chip (vcr-kmd/evidence/perf_1207/prof). Pre-transformed D3D
 * vertices map almost one to one onto Glide's, so this DLL, named ddraw.dll
 * and placed beside the game, puts SS2 on the Glide path.
 *
 * SHAPE: COM objects in plain C (the mingw ddraw.h/d3d.h C interfaces), one
 * Glide session per process (ddg_glide.c), every Glide entry point resolved
 * at run time from glide3x.dll. Glide itself imports ddraw.dll - in this
 * process that name is US - so DirectDrawCreate calls made from inside
 * glide3x.dll are forwarded to the system's real ddraw (ddg_main.c).
 *
 * SAFETY: if Glide cannot be loaded or ddglide.ini says off, DirectDrawCreate
 * forwards to the real ddraw and the game runs on the D3D HAL exactly as
 * before. Every call the translator does not implement is logged.
 */
#ifndef DDG_H
#define DDG_H

#define CINTERFACE
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <ddraw.h>
#include <d3d.h>
#include <stddef.h>
#include "glide.h"
#include "g3ext.h"           /* GR_TEXTURE_UMA_EXT, GR_TEXFMT_ARGB_8888 */

#define DDG_VERSION "0.1"

/* ---- logging (ddg_main.c) ------------------------------------------------------------- */
void ddg_log(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
/* per call-site budget: the first `n` calls log, then one line per 4096 */
int  ddg_budget(int *count, int n);
#define DDG_LOGN(n, ...) do { static int c_; if (ddg_budget(&c_, (n))) ddg_log(__VA_ARGS__); } while (0)
#define DDG_UNIMPL(name) do { static int c_; if (ddg_budget(&c_, 8)) \
        ddg_log("UNIMPLEMENTED %s", (name)); } while (0)

/* ---- the system's real ddraw (ddg_main.c) ------------------------------------------------ */
HMODULE ddg_real_ddraw(void);
/* ddglide.ini [ddglide] swapinterval: -1 (absent) = the game's own choice (vsync
 * unless it flips with DDFLIP_NOVSYNC), 0 = never wait, 1 = always wait */
extern int ddg_swapinterval;
extern int ddg_lockdiag;           /* ddglide.ini lockdiag=N: diff the frame-buffer Locks of every Nth frame (0: off) */
extern int ddg_color32;            /* ddglide.ini color32=1 (default): the in-game session (render_from) in 32 bpp */
extern int ddg_shadowtest;         /* ddglide.ini shadowtest=1: paint a test patch through every shadowed back-buffer Lock */
extern int ddg_menumirror;         /* ddglide.ini menumirror=0 turns the 2D-menu mirror off (default on) */
extern int ddg_lockshadow;         /* ddglide.ini lockshadow=0: in-game screen Locks at 1:1 16 bpp get Glide's LFB again */
const WORD *ddg_menu_mirror(DWORD *w, DWORD *h); /* the primary's mirror while a menu session runs, else NULL */

/* ---- Glide (ddg_glide.c) ------------------------------------------------------------------ */
#define DDG_GLIDE_FUNCS(X) \
    X(void, grGlideInit, (void), 0) \
    X(void, grGlideShutdown, (void), 0) \
    X(void, grSstSelect, (int), 4) \
    X(GrContext_t, grSstWinOpen, (FxU32, GrScreenResolution_t, GrScreenRefresh_t, GrColorFormat_t, \
                                  GrOriginLocation_t, int, int), 28) \
    X(FxBool, grSstWinClose, (GrContext_t), 4) \
    X(FxBool, grSelectContext, (GrContext_t), 4) \
    X(void, grBufferClear, (GrColor_t, GrAlpha_t, FxU32), 12) \
    X(void, grBufferSwap, (FxU32), 4) \
    X(void, grRenderBuffer, (GrBuffer_t), 4) \
    X(void, grFinish, (void), 0) \
    X(FxU32, grGet, (FxU32, FxU32, FxI32 *), 12) \
    X(const char *, grGetString, (FxU32), 4) \
    X(void, grEnable, (GrEnableMode_t), 4) \
    X(void, grDisable, (GrEnableMode_t), 4) \
    X(void, grCoordinateSpace, (GrCoordinateSpaceMode_t), 4) \
    X(void, grVertexLayout, (FxU32, FxI32, FxU32), 12) \
    X(void, grDrawVertexArray, (FxU32, FxU32, void *), 12) \
    X(void, grDrawVertexArrayContiguous, (FxU32, FxU32, void *, FxU32), 16) \
    X(void, grClipWindow, (FxU32, FxU32, FxU32, FxU32), 16) \
    X(void, grCullMode, (GrCullMode_t), 4) \
    X(void, grDepthBufferMode, (GrDepthBufferMode_t), 4) \
    X(void, grDepthBufferFunction, (GrCmpFnc_t), 4) \
    X(void, grDepthMask, (FxBool), 4) \
    X(void, grDepthBiasLevel, (FxI32), 4) \
    X(void, grColorMask, (FxBool, FxBool), 8) \
    X(void, grAlphaBlendFunction, (GrAlphaBlendFnc_t, GrAlphaBlendFnc_t, GrAlphaBlendFnc_t, \
                                   GrAlphaBlendFnc_t), 16) \
    X(void, grAlphaTestFunction, (GrCmpFnc_t), 4) \
    X(void, grAlphaTestReferenceValue, (GrAlpha_t), 4) \
    X(void, grColorCombine, (GrCombineFunction_t, GrCombineFactor_t, GrCombineLocal_t, \
                             GrCombineOther_t, FxBool), 20) \
    X(void, grAlphaCombine, (GrCombineFunction_t, GrCombineFactor_t, GrCombineLocal_t, \
                             GrCombineOther_t, FxBool), 20) \
    X(void, grConstantColorValue, (GrColor_t), 4) \
    X(void, grFogMode, (GrFogMode_t), 4) \
    X(void, grFogColorValue, (GrColor_t), 4) \
    X(void, grFogTable, (const GrFog_t *), 4) \
    X(void, grDitherMode, (GrDitherMode_t), 4) \
    X(FxU32, grTexMinAddress, (GrChipID_t), 4) \
    X(FxU32, grTexMaxAddress, (GrChipID_t), 4) \
    X(FxU32, grTexTextureMemRequired, (FxU32, GrTexInfo *), 8) \
    X(void, grTexDownloadMipMap, (GrChipID_t, FxU32, FxU32, GrTexInfo *), 16) \
    X(void, grTexSource, (GrChipID_t, FxU32, FxU32, GrTexInfo *), 16) \
    X(void, grTexClampMode, (GrChipID_t, GrTextureClampMode_t, GrTextureClampMode_t), 12) \
    X(void, grTexFilterMode, (GrChipID_t, GrTextureFilterMode_t, GrTextureFilterMode_t), 12) \
    X(void, grTexMipMapMode, (GrChipID_t, GrMipMapMode_t, FxBool), 12) \
    X(void, grTexLodBiasValue, (GrChipID_t, float), 8) \
    X(void, grTexCombine, (GrChipID_t, GrCombineFunction_t, GrCombineFactor_t, \
                           GrCombineFunction_t, GrCombineFactor_t, FxBool, FxBool), 28) \
    X(FxBool, grLfbLock, (GrLock_t, GrBuffer_t, GrLfbWriteMode_t, GrOriginLocation_t, FxBool, \
                          GrLfbInfo_t *), 24) \
    X(FxBool, grLfbUnlock, (GrLock_t, GrBuffer_t), 8) \
    X(FxBool, grLfbReadRegion, (GrBuffer_t, FxU32, FxU32, FxU32, FxU32, FxU32, void *), 28) \
    X(void, grLoadGammaTable, (FxU32, FxU32 *, FxU32 *, FxU32 *), 16) \
    X(void, grErrorSetCallback, (GrErrorCallbackFnc_t), 4) \
    X(GrProc, grGetProcAddress, (char *), 4)

#define DDG_GLIDE_TYPEDEF(ret, name, args, n) typedef ret (__stdcall *PFN_##name) args;
DDG_GLIDE_FUNCS(DDG_GLIDE_TYPEDEF)

typedef struct ddg_glide_api {
#define DDG_GLIDE_FIELD(ret, name, args, n) PFN_##name name;
    DDG_GLIDE_FUNCS(DDG_GLIDE_FIELD)
} ddg_glide_api;

extern ddg_glide_api G;         /* the resolved entry points */

/* the translator's one Glide session */
typedef struct ddg_gl {
    int   loaded;               /* glide3x.dll loaded and every entry point resolved */
    int   inited;               /* grGlideInit done */
    int   open;                 /* grSstWinOpen succeeded */
    HMODULE dll;
    BYTE *dll_lo, *dll_hi;      /* glide3x.dll's image: its DirectDrawCreate calls are forwarded */
    GrContext_t ctx;
    HWND  hwnd;
    DWORD w, h, hz;             /* the open mode: what Glide draws (the render size) */
    DWORD gw, gh;               /* the mode the GAME set (= w, h unless scaled) */
    float sx, sy;               /* render / game: vertex x and y are multiplied by these */
    int   scaled;               /* Glide draws above the game's mode (ddglide.ini render=) */
    int   c32;                  /* the session's colour buffer is ARGB 8888 (ddglide.ini color32=1) */
    float zmax;                 /* the depth buffer's top: 65535 (16-bit Z) or 16777215 (24-bit, 32 bpp) */
    int   uma;                  /* one texture pool for both TMUs (TEXUMA) */
    int   ntmu;                 /* texture units per chip as Glide reports them */
    FxU32 tex_align;
    DWORD frame;                /* swaps since open: the texture LRU clock */
    DWORD swaps, draws, tris;   /* counters for the log */
    DWORD downloads, evictions;
    ULONGLONG download_bytes;
    DWORD locks_back, locks_front;  /* Locks of the frame buffer through the LFB (the fps line) */
    DWORD shadow_px;            /* scaled mode: game pixels uploaded from shadows (the fps line) */
} ddg_gl;
extern ddg_gl GL;

/* ddglide.ini render=WxH (and render_from=WxH, default 1024x768): when the game
 * sets render_from, Glide opens at render and every game-space coordinate is
 * mapped to it. 0 = off: Glide draws at the game's own mode. */
extern DWORD ddg_render_w, ddg_render_h, ddg_render_from_w, ddg_render_from_h;
extern int   ddg_render_auto;       /* render=auto (the default): the largest same-aspect Glide mode the
                                       driver lists at >= min(85 Hz, the game mode's own best rate) */

/* a game-space edge (0..gw / 0..gh) in Glide's render space; exact at 1:1.
 * Rounded UP: a vertex at game x lands at render x*s + 0.5 and the Voodoo
 * draws a pixel whose centre j+0.5 is at or right of the edge, so a D3D edge
 * starts at render ceil(x*s) - clips, Clears, fills and shadow blocks must start
 * there too, or half of all integer edges leave a 1-px seam (review 2026-12-08) */
static __inline LONG ddg_rx(LONG x)
{
    return GL.scaled ? (LONG)(((LONGLONG)x * (LONG)GL.w + (LONG)GL.gw - 1) / (LONG)GL.gw) : x;
}
static __inline LONG ddg_ry(LONG y)
{
    return GL.scaled ? (LONG)(((LONGLONG)y * (LONG)GL.h + (LONG)GL.gh - 1) / (LONG)GL.gh) : y;
}

int  ddg_glide_load(void);                       /* 1: Glide usable */
int  ddg_glide_open(HWND hwnd, DWORD w, DWORD h); /* (re)open at w x h, 16 bpp */
void ddg_glide_close(const char *why);
void ddg_glide_snapshot(GrBuffer_t which);       /* C:\\RETRO_AGENT\\ddglide.shot exists: that buffer to a BMP */
void ddg_glide_gamma(const DDGAMMARAMP *r);      /* the game's gamma ramp (NULL: re-apply the last one) */
int  ddg_glide_caller(const void *ret_addr);     /* the call came from inside glide3x.dll */
int  ddg_game_caller(const void *ret_addr);      /* ...from the process's main image: the only translator client */
void ddg_surf_drop_shadows(void);                /* Glide closes: every scaled-mode shadow goes */
void ddg_trace_install(void);                    /* ddglide.ini apitrace=1: log COM/DLL/file/registry calls */

/* ---- objects ------------------------------------------------------------------------------- */
typedef struct ddg_dd ddg_dd;
typedef struct ddg_surf ddg_surf;
typedef struct ddg_dev ddg_dev;
typedef struct ddg_vp ddg_vp;
typedef struct ddg_pal ddg_pal;
typedef struct ddg_clip ddg_clip;

#define DDG_KIND_PLAIN      0   /* system or "video" memory surface the 3D engine never sees */
#define DDG_KIND_PRIMARY    1   /* the front buffer (GR_BUFFER_FRONTBUFFER while Glide is open) */
#define DDG_KIND_BACK       2   /* the back buffer (GR_BUFFER_BACKBUFFER) */
#define DDG_KIND_ZBUF       3   /* the Z buffer (GR_BUFFER_AUXBUFFER) */
#define DDG_KIND_TEX        4   /* a texture (a system-memory image, downloaded on use) */

struct ddg_dd {
    IDirectDraw   dd1;          /* every interface is its own vtable pointer in this object */
    IDirectDraw2  dd2;
    IDirectDraw4  dd4;
    IDirect3D3    d3d3;
    LONG  ref;
    HWND  hwnd;
    DWORD coop;
    DWORD w, h, bpp, hz;        /* the display mode the game set (0: the desktop's) */
    ddg_surf *primary;          /* the flip chain's front, if any */
    DWORD lost;                 /* surfaces lost since (mode change) */
};

struct ddg_surf {
    IDirectDrawSurface  s1;
    IDirectDrawSurface2 s2;
    IDirectDrawSurface3 s3;
    IDirectDrawSurface4 s4;
    IDirect3DTexture2   t2;
    IDirectDrawGammaControl gam;
    LONG  ref;
    ddg_dd *dd;
    DDSURFACEDESC2 sd;          /* the description as created (size, caps, format, pitch) */
    int   kind;
    BYTE *mem;                  /* the system-memory image (textures, plain surfaces) */
    LONG  pitch;
    ddg_surf *back;             /* PRIMARY: its back buffer */
    ddg_surf *front;            /* BACK: its front */
    ddg_surf *zbuf;             /* an attached Z buffer */
    ddg_surf *mip;              /* TEX: the next smaller level */
    ddg_surf *mip_parent;       /* TEX: the level above (NULL at the top) */
    int   mip_level;
    /* texture residency */
    int   tex_dirty;            /* the image changed since the last download */
    int   tex_resident;
    FxU32 tex_addr, tex_bytes;
    DWORD tex_used;             /* GL.frame of the last use: the LRU clock */
    GrTexInfo ti;               /* what Glide was given */
    BYTE *tex_conv;             /* the converted/gathered image Glide downloads */
    float s_scale, t_scale;     /* D3D u,v -> Glide's 0..256 texture space */
    /* colour key */
    DWORD ck_flags;
    DDCOLORKEY ck_src, ck_dst;
    /* a lock in progress */
    int   locked;
    int   lock_lfb;             /* the lock went to Glide's frame buffer */
    GrLfbInfo_t lfb;
    GrLfbInfo_t lfb_rd;         /* the read lock's view of the same buffer */
    int   lock_diag;            /* lockdiag: this lock is being compared before/after */
    WORD *shadow;               /* scaled mode: the game-size 565 image a Lock hands out */
    DWORD shadow_px;            /* its size in pixels */
    int   lock_shadow;          /* the lock in progress is the shadow's (1 write, 2 read-back, 3 mirror) */
    int   shadow_mirror;        /* the shadow holds the screen's REAL pixels (menu mirror), not the key */
    RECT  lock_rect;
    int   lock_has_rect;
    ddg_pal *pal;
    ddg_clip *clip;
    HDC   dc;                   /* GetDC: a DIB section copied to the surface at ReleaseDC */
    HBITMAP dib, dib_old;
    void *dib_bits;
    DWORD uniq;
    DWORD vid_bytes;            /* what this surface counts against the reported video memory */
};

/* the video memory the game's textures hold, as GetAvailableVidMem reports it:
 * the Dark Engine refuses a driver whose free memory does not drop as it
 * creates textures ("does not accurately report texture memory usage") */
extern DWORD ddg_vidmem_used;
DWORD ddg_vidmem_total(void);

#define DDG_MAX_VP  8
struct ddg_dev {
    IDirect3DDevice3 dev3;
    LONG  ref;
    ddg_dd *dd;
    ddg_surf *target;
    ddg_vp *vp_cur;
    ddg_vp *vps[DDG_MAX_VP];
    int   nvp;
    DWORD rs[256];              /* D3DRENDERSTATETYPE -> value */
    DWORD tss[2][32];           /* stage -> D3DTEXTURESTAGESTATETYPE -> value */
    ddg_surf *tex[2];
    int   dirty;                /* the Glide state must be sent again */
    int   in_scene;
    /* derived at the last state send (ddg_dev.c apply_state) */
    int   ntex;                 /* 0, 1 or 2 TMUs in use */
    int   tmu_stage[2];         /* TMU0/TMU1 sample this D3D stage (-1: off) */
    int   fog_vertex;           /* vertex fog through the synthetic fog W */
    int   flat;                 /* D3DSHADE_FLAT */
    float zscale;
    DWORD layout;               /* the vertex layout Glide was given (bits) */
    void *scratch;              /* converted vertices */
    DWORD scratch_n;
    void **ptrs;                /* indexed primitives: pointers into scratch */
    DWORD ptrs_n;
};

struct ddg_vp {
    IDirect3DViewport3 vp3;
    LONG  ref;
    ddg_dd *dd;
    ddg_dev *dev;
    D3DVIEWPORT2 v2;
    int   has_v2;
    D3DMATERIALHANDLE bg;       /* SetBackground: the old Clear's colour */
};

struct ddg_pal {
    IDirectDrawPalette pal;
    LONG  ref;
    DWORD caps;
    PALETTEENTRY e[256];
};

struct ddg_clip {
    IDirectDrawClipper clip;
    LONG  ref;
    HWND  hwnd;
};

#define DDG_OBJ(ptr, type, member) ((type *)((char *)(ptr) - offsetof(type, member)))

/* ddg_dd.c */
HRESULT ddg_dd_create(void **out, REFIID want);

/* ddg_glide.c: texture memory */
FxU32 ddg_tm_alloc(ddg_surf *s, FxU32 bytes);
void  ddg_tm_free(ddg_surf *s);

/* ddg_surf.c */
HRESULT ddg_surf_create(ddg_dd *dd, const DDSURFACEDESC2 *in, ddg_surf **out);
IDirectDrawSurface4 *ddg_s4(ddg_surf *s);
ddg_surf *ddg_surf_of4(IDirectDrawSurface4 *p);
ddg_surf *ddg_surf_of_any(IUnknown *p);          /* any surface or texture interface of ours */
ddg_surf *ddg_surf_of_tex2(IDirect3DTexture2 *p);
int   ddg_tex_bind(ddg_surf *s, GrChipID_t tmu);  /* download if needed, then grTexSource */
void  ddg_tex_forget_all(void);                   /* the Glide session closed: nothing is resident */
HRESULT ddg_pal_create(DWORD caps, const PALETTEENTRY *e, IDirectDrawPalette **out);
HRESULT ddg_clip_create(IDirectDrawClipper **out);

/* ddg_dev.c */
void  ddg_dev_state_lost(void);                  /* a fill changed Glide state under the device */
HRESULT ddg_dev_create(ddg_dd *dd, ddg_surf *target, IDirect3DDevice3 **out);
HRESULT ddg_vp_create(ddg_dd *dd, IDirect3DViewport3 **out);
HRESULT ddg_mat_create(IDirect3DMaterial3 **out);
HRESULT ddg_enum_devices(LPD3DENUMDEVICESCALLBACK cb, void *ctx);
HRESULT ddg_enum_zformats(LPD3DENUMPIXELFORMATSCALLBACK cb, void *ctx);
void  ddg_fill_devdesc(D3DDEVICEDESC *d, int hal);

#endif /* DDG_H */
