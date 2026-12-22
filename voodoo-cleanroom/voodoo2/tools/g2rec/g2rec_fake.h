/*
** g2rec_fake.h - Glide 2 texture sizes (both modes), and fake mode's answers.
**
** Fake mode (build.sh's out/fake/glide2x.dll, compiled with -DG2REC_FAKE) is a glide2x.dll with
** no Voodoo behind it: the recorder of the Wine harness (plan section 6.3). Every call is
** recorded exactly as in proxy mode; then, instead of Glide, either one of the functions below
** answers, or a generated `xor eax,eax; ret N` (stubs.s rt_ret_N) does. The answers are canned
** and say so: a fake never claims to be Glide, and nothing here is Glide's code.
**
** The canned board: one Voodoo 2 (GR_SSTTYPE_Voodoo2 = 3), 4 MB frame buffer, two TMUs of
** 4 MB - the 12 MB card .243 has. grSstWinOpen succeeds for every resolution and remembers its
** size; grLfbLock hands out a zeroed buffer of the remembered size; memory queries answer from
** the sizes below. The README lists every answer.
*/

/* the size of one level of a Glide 2 texture: the largest side is 256 >> lod (GR_LOD_256 = 0
   ... GR_LOD_1 = 8); the aspect (GR_ASPECT_8x1 = 0 ... 1x1 = 3 ... 1x8 = 6) shortens the
   other side. 8-bit formats are those below 8 (GR_TEXFMT_RGB_332 ... P_8), the rest 16-bit. */
static int g2_dims(rt_u32 lod, rt_u32 aspect, rt_u32 fmt, rt_u32 *w, rt_u32 *h, rt_u32 *bpp)
{
    rt_u32 s;
    if (lod > 8 || aspect > 6 || fmt > 15)
        return 0;
    s = 256u >> lod;
    *w = *h = s;
    switch (aspect) {
    case 0: *h = s >> 3; break;
    case 1: *h = s >> 2; break;
    case 2: *h = s >> 1; break;
    case 4: *w = s >> 1; break;
    case 5: *w = s >> 2; break;
    case 6: *w = s >> 3; break;
    default: break;
    }
    if (!*w)
        *w = 1;
    if (!*h)
        *h = 1;
    *bpp = fmt < 8 ? 1 : 2;
    return 1;
}

#ifdef G2REC_FAKE
#define FK_TMU_RAM 0x400000u             /* 4 MB per TMU */
static rt_u32 fk_w = 640, fk_h = 480;
static const rt_u16 fk_res_w[16] = { 320, 320, 400, 512, 640, 640, 640, 640, 800, 960, 856, 512,
                                     1024, 1280, 1600, 400 };
static const rt_u16 fk_res_h[16] = { 200, 240, 256, 384, 200, 350, 400, 480, 600, 720, 480, 256,
                                     768, 1024, 1200, 300 };
static rt_u8 *fk_lfb;                   /* the lock buffer, one per process */
static rt_u32 fk_lfb_size;
static rt_u32 fk_lock_type, fk_lock_stride, fk_lock_bpp, fk_locked;

void fk_guFogTableIndexToW(void);       /* fakestubs.s: returns a float in st(0) */

static void fk_fill_hw(rt_u32 *hw)
{
    rt_u32 i;
    for (i = 0; i < 1 + 4 * 9; i++)
        hw[i] = 0;
    hw[0] = 1;                          /* num_sst */
    hw[1] = 3;                          /* SSTs[0].type: GR_SSTTYPE_Voodoo2 */
    hw[2] = 4;                          /* fbRam, MB */
    hw[3] = 2;                          /* fbiRev */
    hw[4] = 2;                          /* nTexelfx */
    hw[5] = 0;                          /* sliDetect */
    hw[6] = 1;                          /* tmuConfig[0].tmuRev */
    hw[7] = 4;                          /* tmuConfig[0].tmuRam, MB */
    hw[8] = 1;
    hw[9] = 4;
}
static rt_u32 __stdcall fk_grSstQueryHardware(rt_u32 *hw)
{
    if (!hw)
        return 0;
    fk_fill_hw(hw);
    return 1;
}
static rt_u32 __stdcall fk_grSstQueryBoards(rt_u32 *hw)
{
    if (!hw)
        return 0;
    fk_fill_hw(hw);
    return 1;
}
static rt_u32 __stdcall fk_grSstWinOpen(rt_u32 hwnd, rt_u32 res, rt_u32 refresh, rt_u32 cformat,
                                        rt_u32 origin, rt_u32 ncol, rt_u32 naux)
{
    (void)hwnd; (void)refresh; (void)cformat; (void)origin; (void)ncol; (void)naux;
    if (res < 16) {
        fk_w = fk_res_w[res];
        fk_h = fk_res_h[res];
    }
    return 1;
}
static rt_u32 __stdcall fk_grSstScreenWidth(void) { return fk_w; }
static rt_u32 __stdcall fk_grSstScreenHeight(void) { return fk_h; }
static rt_u32 __stdcall fk_grSstVRetraceOn(void) { return 1; }
static rt_u32 __stdcall fk_grSstControl(rt_u32 code) { (void)code; return 1; }
static rt_u32 __stdcall fk_grTexMaxAddress(rt_u32 tmu) { (void)tmu; return FK_TMU_RAM - 8u; }
static rt_u32 __stdcall fk_guTexMemQueryAvail(rt_u32 tmu) { (void)tmu; return FK_TMU_RAM; }

/* bytes a texture takes in TMU memory: each level rounded up to 8 bytes. An estimate, labelled
   as one in the README; mglx must work with any answer the real Glide gives. */
static rt_u32 fk_mem_levels(rt_u32 small, rt_u32 large, rt_u32 aspect, rt_u32 fmt, rt_u32 evenOdd)
{
    rt_u32 lod, total = 0, w, h, bpp;
    if (small > 8 || large > small)
        return 0;
    for (lod = large; lod <= small; lod++) {
        if (!((lod & 1) ? (evenOdd & 2) : (evenOdd & 1)))
            continue;
        if (!g2_dims(lod, aspect, fmt, &w, &h, &bpp))
            return 0;
        total += (w * h * bpp + 7u) & ~7u;
    }
    return total;
}
static rt_u32 __stdcall fk_grTexCalcMemRequired(rt_u32 lodmin, rt_u32 lodmax, rt_u32 aspect, rt_u32 fmt)
{
    return fk_mem_levels(lodmin, lodmax, aspect, fmt, 3);
}
static rt_u32 __stdcall fk_grTexTextureMemRequired(rt_u32 evenOdd, const rt_u32 *info)
{
    return info ? fk_mem_levels(info[0], info[1], info[2], info[3], evenOdd) : 0;
}

static rt_u32 __stdcall fk_grLfbLock(rt_u32 type, rt_u32 buffer, rt_u32 mode, rt_u32 origin,
                                     rt_u32 pipeline, rt_u32 *info)
{
    rt_u32 need;
    (void)buffer; (void)pipeline;
    if (!info)
        return 0;
    fk_lock_bpp = (mode == 4 || mode == 5) ? 4 : 2;      /* 888 / 8888 are 32-bit */
    fk_lock_stride = fk_lock_bpp == 4 ? 4096 : 2048;     /* the Voodoo 2's LFB strides */
    need = fk_lock_stride * (fk_h ? fk_h : 1);
    if (need > fk_lfb_size) {
        if (fk_lfb)
            VirtualFree(fk_lfb, 0, MEM_RELEASE);
        fk_lfb = (rt_u8 *)VirtualAlloc(NULL, need, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
        fk_lfb_size = fk_lfb ? need : 0;
        if (!fk_lfb)
            return 0;
    } else if (!(type & 1)) {
        rt_bytes_zero(fk_lfb, need);                     /* a read lock reads zeros */
    }
    info[1] = (rt_u32)fk_lfb;
    info[2] = fk_lock_stride;
    info[3] = (mode == 0xffu) ? 0 : mode;                /* GR_LFBWRITEMODE_ANY -> 565 */
    info[4] = (origin == 0xffu) ? 0 : origin;            /* GR_ORIGIN_ANY -> upper left */
    fk_lock_type = type;
    fk_locked = 1;
    return 1;
}
static rt_u32 __stdcall fk_grLfbUnlock(rt_u32 type, rt_u32 buffer)
{
    (void)type; (void)buffer;
    fk_locked = 0;
    return 1;
}
static rt_u32 __stdcall fk_grLfbReadRegion(rt_u32 src, rt_u32 x, rt_u32 y, rt_u32 w, rt_u32 h,
                                           rt_u32 stride, rt_u8 *dst)
{
    rt_u32 r;
    (void)src; (void)x; (void)y;
    if (!dst || w > 2048 || h > 2048)
        return 0;
    for (r = 0; r < h; r++)
        rt_bytes_zero(dst + r * stride, w * 2);
    return 1;
}
static rt_u32 __stdcall fk_grLfbWriteRegion(rt_u32 dst, rt_u32 x, rt_u32 y, rt_u32 fmt, rt_u32 w,
                                            rt_u32 h, rt_u32 stride, const void *data)
{
    (void)dst; (void)x; (void)y; (void)fmt; (void)w; (void)h; (void)stride; (void)data;
    return 1;
}
static void __stdcall fk_grGlideGetVersion(char *v)
{
    static const char s[] = "g2rec fake glide2x (no Voodoo)";
    rt_u32 i;
    if (v)
        for (i = 0; i < sizeof s; i++)
            v[i] = s[i];
}
static void __stdcall fk_grGlideGetState(rt_u8 *st)
{
    if (st)
        rt_bytes_zero(st, 312);                          /* GrState: 312 bytes in Glide 2 */
}
static void __stdcall fk_guFogGenerateExp(rt_u8 *t, rt_u32 density)
{
    (void)density;
    if (t)
        rt_bytes_zero(t, 64);
}
static void __stdcall fk_guFogGenerateExp2(rt_u8 *t, rt_u32 density)
{
    (void)density;
    if (t)
        rt_bytes_zero(t, 64);
}
static void __stdcall fk_guFogGenerateLinear(rt_u8 *t, rt_u32 nearz, rt_u32 farz)
{
    (void)nearz; (void)farz;
    if (t)
        rt_bytes_zero(t, 64);
}
static void __stdcall fk_grTriStats(rt_u32 *processed, rt_u32 *drawn)
{
    if (processed)
        *processed = 0;
    if (drawn)
        *drawn = 0;
}
static void __stdcall fk_grSstPerfStats(rt_u32 *s)
{
    if (s)
        rt_bytes_zero(s, 20);
}
static rt_u32 __stdcall fk_guTexAllocateMemory(rt_u32 tmu, rt_u32 mask, rt_u32 w, rt_u32 h, rt_u32 fmt,
                                               rt_u32 mm, rt_u32 small, rt_u32 large, rt_u32 aspect,
                                               rt_u32 sc, rt_u32 tc, rt_u32 mn, rt_u32 mg, rt_u32 bias,
                                               rt_u32 tri)
{
    (void)tmu; (void)mask; (void)w; (void)h; (void)fmt; (void)mm; (void)small; (void)large;
    (void)aspect; (void)sc; (void)tc; (void)mn; (void)mg; (void)bias; (void)tri;
    return 0xffffffffu;                                  /* GR_NULL_MIPMAP_HANDLE: no gu memory */
}
static rt_u32 __stdcall fk_guTexGetCurrentMipMap(rt_u32 tmu) { (void)tmu; return 0xffffffffu; }
static rt_u32 __stdcall fk_guEndianSwapWords(rt_u32 v) { return (v << 16) | (v >> 16); }
static rt_u32 __stdcall fk_guEndianSwapBytes(rt_u32 v) { return ((v & 0xffu) << 8) | ((v >> 8) & 0xffu); }
#endif
