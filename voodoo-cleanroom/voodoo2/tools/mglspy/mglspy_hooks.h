/*
** mglspy_hooks.h - mglspy's part of the recorder: an OpenGL MiniGL shim that logs what the GAME
** asks of the MiniGL, and nothing the MiniGL answers.
**
** mglspy exports the 368 names of minigl/exports.txt at their ordinals, and answers the six
** extension names through wglGetProcAddress. Every call is logged (README: line formats) and
** forwarded to the next MiniGL: MGLSPY_NEXT, or MGLNEXT.DLL beside this DLL, loaded at the
** first call (never in DllMain). The MiniGL runs on the game's own stack frame (tail stubs).
** Only wglSwapBuffers (the frame counter) and wglGetProcAddress (handing out our own stubs)
** come back through the shim, and neither logs what came back: mglspy is the game's side of
** the boundary only (plan section 6.3).
**
** Data a call hands over is logged as an md5 sized from the call's own arguments and the
** unpack state the game set with glPixelStore (texel images, bitmaps, stipples, palettes,
** index lists); vertex arrays are followed (gl*Pointer, glEnable/DisableClientState,
** glInterleavedArrays, glPush/PopClientAttrib) so glArrayElement logs the element's values and
** glDrawArrays/glDrawElements the md5 of the elements they read.
*/

static HMODULE mg_next;
static int mg_self, mg_err;
static char mg_nextpath[MAX_PATH];
static void *mg_tgt[RT_N];
static rt_u8 mg_res[RT_N], mg_missing[RT_N], mg_warned[RT_N];
static int mg_inprim;                    /* between glBegin and glEnd */
static LARGE_INTEGER mg_swap_q;
static rt_u32 mg_swap_cw;

/* the client state the game sets: pixel unpacking and vertex arrays (GL 1.1, 2.8 and 3.6) */
typedef struct {
    int on, size, stride;
    rt_u32 type;
    const rt_u8 *ptr;
} mg_array;
enum { A_V, A_N, A_C, A_X, A_T, A_E, A_N_ARRAYS };
static const char mg_aname[A_N_ARRAYS] = { 'v', 'n', 'c', 'x', 't', 'e' };
typedef struct {
    int align, rowlen, skiprows, skippix;
    mg_array arr[A_N_ARRAYS];
} mg_client;
static mg_client mg_cs = { 4, 0, 0, 0, { { 0, 4, 0, 0x1406, 0 }, { 0, 3, 0, 0x1406, 0 },
                                         { 0, 4, 0, 0x1406, 0 }, { 0, 1, 0, 0x1406, 0 },
                                         { 0, 4, 0, 0x1406, 0 }, { 0, 1, 0, 0x1401, 0 } } };
static mg_client mg_cstack[16];
static rt_u32 mg_cmask[16];
static int mg_csp;

static void tool_start(void)
{
    char v[MAX_PATH];
    DWORD k, i;
    int bare = 1;
    k = GetModuleFileNameA(rt_hinst, mg_nextpath, sizeof mg_nextpath - 16);
    while (k && mg_nextpath[k - 1] != '\\' && mg_nextpath[k - 1] != '/' && mg_nextpath[k - 1] != ':')
        k--;
    if (!rt_getenv("NEXT", v, sizeof v) || !v[0]) {
        const char *d = "MGLNEXT.DLL";
        for (i = 0; d[i]; i++)
            v[i] = d[i];
        v[i] = 0;
    }
    for (i = 0; v[i]; i++)
        if (v[i] == '\\' || v[i] == '/' || v[i] == ':')
            bare = 0;
    if (!bare)
        k = 0;                           /* a path: as given */
    for (i = 0; v[i] && k < sizeof mg_nextpath - 1; i++)
        mg_nextpath[k++] = v[i];
    mg_nextpath[k] = 0;
    mg_next = LoadLibraryA(mg_nextpath);
    if (!mg_next) {
        mg_err = (int)GetLastError();
    } else if (mg_next == (HMODULE)rt_hinst) {
        FreeLibrary(mg_next);            /* the next DLL is this one: never call ourselves */
        mg_next = 0;
        mg_self = 1;
    }
}

static void tool_header(void)
{
    rt_s("# sigs md5=");
    rt_s(rt_sigs_md5);
    rt_s(" n=");
    rt_u(RT_N);
    rt_s(" exports=");
    rt_u(RT_NEXPORT);
    rt_commit();
    rt_s("# next ");
    rt_s(mg_nextpath);
    if (mg_next) {
        rt_s(" loaded");
    } else {
        rt_s(mg_self ? " NOT LOADED (it is this DLL)" : " NOT LOADED error=");
        if (!mg_self)
            rt_u((rt_u32)mg_err);
    }
    rt_commit();
    if (!mg_next)
        rt_alarm("NEXT", mg_self ? "names this DLL itself - every call returns 0"
                                 : "could not be loaded - every call returns 0");
    rt_env_dump("first call");
}

static void *tool_target(rt_u32 idx)
{
    if (!mg_res[idx]) {
        void *p = 0;
        mg_res[idx] = 1;
        if (mg_next)
            p = (void *)GetProcAddress(mg_next, rt_fns[idx].name);
        if (!p) {
            p = rt_missing[idx];
            mg_missing[idx] = 1;
        }
        mg_tgt[idx] = p;
    }
    return mg_tgt[idx];
}

static int tool_class(rt_u32 idx, const rt_u32 *a)
{
    (void)a;
    if (rt_fns[idx].cls == C_ATTR)       /* a vertex's colour inside glBegin, state outside */
        return mg_inprim ? C_DRAW : C_STATE;
    return rt_fns[idx].cls;
}

/* values a pname takes in gl*fv / gl*iv (GL 1.1 state tables); 1 for every other pname */
static rt_u32 tool_pv_count(rt_u32 pname)
{
    switch (pname) {
    case 0x0B66:                        /* GL_FOG_COLOR */
    case 0x0B53:                        /* GL_LIGHT_MODEL_AMBIENT */
    case 0x2201:                        /* GL_TEXTURE_ENV_COLOR */
    case 0x1004:                        /* GL_TEXTURE_BORDER_COLOR */
    case 0x2501: case 0x2502:           /* GL_OBJECT_PLANE, GL_EYE_PLANE */
    case 0x1200: case 0x1201: case 0x1202: case 0x1203: /* AMBIENT DIFFUSE SPECULAR POSITION */
    case 0x1600: case 0x1602:           /* GL_EMISSION, GL_AMBIENT_AND_DIFFUSE */
        return 4;
    case 0x1204:                        /* GL_SPOT_DIRECTION */
    case 0x1603:                        /* GL_COLOR_INDEXES */
        return 3;
    default:
        return 1;
    }
}

/* a float's value rounded to the nearest integer, from its bits (no x87 in a recorder) */
static int mg_f2i(rt_u32 b)
{
    int e = (int)((b >> 23) & 255) - 127;
    rt_u32 m = (b & 0x7fffffu) | 0x800000u, v;
    if (e < -1)
        return 0;
    if (e > 30)
        return (b & 0x80000000u) ? -0x7fffffff : 0x7fffffff;
    v = e >= 23 ? m << (e - 23) : (m + (1u << (22 - e))) >> (23 - e);
    return (b & 0x80000000u) ? -(int)v : (int)v;
}

static void mg_pixelstore(rt_u32 pname, int v)
{
    switch (pname) {
    case 0x0CF5: if (v == 1 || v == 2 || v == 4 || v == 8) mg_cs.align = v; break;
    case 0x0CF2: if (v >= 0) mg_cs.rowlen = v; break;
    case 0x0CF3: if (v >= 0) mg_cs.skiprows = v; break;
    case 0x0CF4: if (v >= 0) mg_cs.skippix = v; break;
    default: break;
    }
}

static int mg_array_of(rt_u32 cap)
{
    switch (cap) {
    case 0x8074: return A_V;            /* GL_VERTEX_ARRAY */
    case 0x8075: return A_N;
    case 0x8076: return A_C;
    case 0x8077: return A_X;            /* GL_INDEX_ARRAY */
    case 0x8078: return A_T;
    case 0x8079: return A_E;            /* GL_EDGE_FLAG_ARRAY */
    default: return -1;
    }
}
static void mg_set_array(int k, int size, rt_u32 type, int stride, const void *p)
{
    mg_cs.arr[k].size = size;
    mg_cs.arr[k].type = type;
    mg_cs.arr[k].stride = stride;
    mg_cs.arr[k].ptr = (const rt_u8 *)p;
}

/* glInterleavedArrays: GL 1.1 table 2.5. t, c, n, v follow each other in that order */
static void mg_interleaved(rt_u32 fmt, int stride, const rt_u8 *p)
{
    static const rt_u8 tab[14][4] = {   /* tex, colour (5 = 4 ubyte), normal, vertex */
        { 0, 0, 0, 2 }, { 0, 0, 0, 3 }, { 0, 5, 0, 2 }, { 0, 5, 0, 3 }, { 0, 3, 0, 3 },
        { 0, 0, 3, 3 }, { 0, 4, 3, 3 }, { 2, 0, 0, 3 }, { 4, 0, 0, 4 }, { 2, 5, 0, 3 },
        { 2, 3, 0, 3 }, { 2, 0, 3, 3 }, { 2, 4, 3, 3 }, { 4, 4, 3, 4 } };
    const rt_u8 *e;
    int off = 0, total;
    if (fmt < 0x2A20 || fmt > 0x2A2D)
        return;                          /* an error in GL: state unchanged */
    e = tab[fmt - 0x2A20];
    total = 4 * (e[0] + (e[1] == 5 ? 1 : e[1]) + e[2] + e[3]);
    if (!stride)
        stride = total;
    mg_cs.arr[A_E].on = mg_cs.arr[A_X].on = 0;
    mg_cs.arr[A_T].on = e[0] != 0;
    if (e[0]) {
        mg_set_array(A_T, e[0], 0x1406, stride, p);
        off += 4 * e[0];
    }
    mg_cs.arr[A_C].on = e[1] != 0;
    if (e[1]) {
        mg_set_array(A_C, e[1] == 5 ? 4 : e[1], e[1] == 5 ? 0x1401 : 0x1406, stride, p + off);
        off += e[1] == 5 ? 4 : 4 * e[1];
    }
    mg_cs.arr[A_N].on = e[2] != 0;
    if (e[2]) {
        mg_set_array(A_N, 3, 0x1406, stride, p + off);
        off += 12;
    }
    mg_cs.arr[A_V].on = 1;
    mg_set_array(A_V, e[3], 0x1406, stride, p + off);
}

static void tool_track(rt_u32 idx, const rt_u32 *a, rt_u32 cw)
{
    int k;
    switch (idx) {
    case I_glBegin: mg_inprim = 1; break;
    case I_glEnd: mg_inprim = 0; break;
    case I_glPixelStorei: mg_pixelstore(a[0], (int)a[1]); break;
    case I_glPixelStoref: mg_pixelstore(a[0], mg_f2i(a[1])); break;
    case I_glEnableClientState:
    case I_glDisableClientState:
        k = mg_array_of(a[0]);
        if (k >= 0)
            mg_cs.arr[k].on = idx == I_glEnableClientState;
        break;
    case I_glVertexPointer: mg_set_array(A_V, (int)a[0], a[1], (int)a[2], (const void *)a[3]); break;
    case I_glColorPointer: mg_set_array(A_C, (int)a[0], a[1], (int)a[2], (const void *)a[3]); break;
    case I_glTexCoordPointer: mg_set_array(A_T, (int)a[0], a[1], (int)a[2], (const void *)a[3]); break;
    case I_glNormalPointer: mg_set_array(A_N, 3, a[0], (int)a[1], (const void *)a[2]); break;
    case I_glIndexPointer: mg_set_array(A_X, 1, a[0], (int)a[1], (const void *)a[2]); break;
    case I_glEdgeFlagPointer: mg_set_array(A_E, 1, 0x1401, (int)a[0], (const void *)a[1]); break;
    case I_glInterleavedArrays: mg_interleaved(a[0], (int)a[1], (const rt_u8 *)a[2]); break;
    case I_glPushClientAttrib:
        if (mg_csp < 16) {
            mg_cstack[mg_csp] = mg_cs;
            mg_cmask[mg_csp] = a[0];
        }
        mg_csp++;
        break;
    case I_glPopClientAttrib:
        if (mg_csp > 0) {
            mg_csp--;
            if (mg_csp < 16) {
                if (mg_cmask[mg_csp] & 1) {  /* GL_CLIENT_PIXEL_STORE_BIT */
                    mg_cs.align = mg_cstack[mg_csp].align;
                    mg_cs.rowlen = mg_cstack[mg_csp].rowlen;
                    mg_cs.skiprows = mg_cstack[mg_csp].skiprows;
                    mg_cs.skippix = mg_cstack[mg_csp].skippix;
                }
                if (mg_cmask[mg_csp] & 2)    /* GL_CLIENT_VERTEX_ARRAY_BIT */
                    for (k = 0; k < A_N_ARRAYS; k++)
                        mg_cs.arr[k] = mg_cstack[mg_csp].arr[k];
            }
        }
        break;
    case I_wglSwapBuffers:
        QueryPerformanceCounter(&mg_swap_q);
        mg_swap_cw = cw;
        break;
    default:
        break;
    }
    if (mg_missing[idx] && !mg_warned[idx] && rt_on) {
        mg_warned[idx] = 1;
        rt_s("!!! MISSING ");
        rt_s(rt_fns[idx].name);
        rt_s(mg_next ? " - the next DLL does not export it; the call returns 0"
                     : " - no next DLL; the call returns 0");
        rt_commit();
    }
}

/* ---- data the game hands over ------------------------------------------------------------ */
static rt_u32 mg_ncomp(rt_u32 fmt)
{
    switch (fmt) {
    case 0x1900: case 0x1901: case 0x1902: case 0x1903: case 0x1904: case 0x1905: case 0x1906:
    case 0x1909:
        return 1;                        /* index, stencil, depth, R, G, B, A, luminance */
    case 0x190A: return 2;               /* luminance alpha */
    case 0x1907: case 0x80E0: return 3;  /* RGB, BGR_EXT */
    case 0x1908: case 0x80E1: case 0x8000: return 4;   /* RGBA, BGRA_EXT, ABGR_EXT */
    default: return 0;
    }
}
static rt_u32 mg_tsize(rt_u32 type, int *packed)
{
    *packed = 0;
    switch (type) {
    case 0x1400: case 0x1401: return 1;
    case 0x1402: case 0x1403: return 2;
    case 0x1404: case 0x1405: case 0x1406: return 4;
    case 0x8032: case 0x8362: *packed = 1; return 1;
    case 0x8033: case 0x8034: case 0x8363: case 0x8364: case 0x8365: case 0x8366: *packed = 1; return 2;
    case 0x8035: case 0x8036: case 0x8367: case 0x8368: *packed = 1; return 4;
    default: return 0;
    }
}
static void mg_skip(const char *why)
{
    rt_s(".md5 skipped ");
    rt_s(why);
    rt_commit();
}

/* an image the GL reads with the unpack state (GL 1.1 section 3.6.3): the md5 of the bytes it
   reads, row by row - never the padding, never the skipped rows or pixels */
static void mg_img(const void *p, int w, int h, rt_u32 fmt, rt_u32 type, const char *what)
{
    char note[96];
    rt_u32 a = (rt_u32)mg_cs.align, l, g, stride, rowbytes, s, n;
    const rt_u8 *q = (const rt_u8 *)p;
    int packed;
    if (!p) {
        rt_s(".md5 null");
        rt_commit();
        return;
    }
    if (w <= 0 || h <= 0) {
        mg_skip("empty image");
        return;
    }
    if (w > (64 << 20) || h > (64 << 20) || mg_cs.rowlen > (64 << 20) ||
        mg_cs.skiprows > (64 << 20) || mg_cs.skippix > (64 << 20)) {
        mg_skip("image over 64 MB");     /* before any product can wrap */
        return;
    }
    l = mg_cs.rowlen > 0 ? (rt_u32)mg_cs.rowlen : (rt_u32)w;
    if (type == 0x1A00) {                /* GL_BITMAP: one bit per pixel */
        stride = a * ((l + 8 * a - 1) / (8 * a));
        q += (rt_u32)mg_cs.skiprows * stride + (rt_u32)mg_cs.skippix / 8;
        rowbytes = ((rt_u32)mg_cs.skippix % 8 + (rt_u32)w + 7) / 8;
    } else {
        n = mg_ncomp(fmt);
        s = mg_tsize(type, &packed);
        if (!n || !s) {
            mg_skip("unknown format or type");
            return;
        }
        g = packed ? s : s * n;          /* bytes per pixel */
        stride = s >= a ? g * l : a * ((g * l + a - 1) / a);
        q += (rt_u32)mg_cs.skiprows * stride + (rt_u32)mg_cs.skippix * g;
        rowbytes = (rt_u32)w * g;
    }
    if ((rt_u32)h > (64u << 20) / (rowbytes ? rowbytes : 1)) {
        mg_skip("image over 64 MB");
        return;
    }
    if (stride && (rt_u32)mg_cs.skiprows + (rt_u32)h > (256u << 20) / stride) {
        mg_skip("image spans over 256 MB");   /* the skipped rows count: they are addressed */
        return;
    }
    wsprintfA(note, "%s %dx%d fmt=0x%04x type=0x%04x align=%d row=%d skip=%d,%d", what, w, h,
              fmt, type, mg_cs.align, mg_cs.rowlen, mg_cs.skippix, mg_cs.skiprows);
    rt_hash_rows(q, rowbytes, (rt_u32)h, (int)stride, note);
}

static int mg_etype(rt_u32 type)
{
    switch (type) {
    case 0x1400: return E_B;
    case 0x1401: return E_UB;
    case 0x1402: return E_S;
    case 0x1403: return E_US;
    case 0x1404: return E_I;
    case 0x1405: return E_U;
    case 0x1406: return E_F;
    case 0x140A: return E_D;
    default: return 0;
    }
}
/* bytes one element of an enabled array takes, and its stride; 0 = not followed */
static rt_u32 mg_elem_bytes(const mg_array *r, rt_u32 *stride)
{
    int e = mg_etype(r->type);
    rt_u32 b;
    if (!e || r->size < 1 || r->size > 4 || !r->ptr || r->stride < 0)
        return 0;
    b = (rt_u32)r->size * rt_elem_size(e);
    *stride = r->stride ? (rt_u32)r->stride : b;
    return b;
}

static void mg_array_element(int i)
{
    int k;
    rt_s(".ae ");
    rt_i((rt_u32)i);
    for (k = 0; k < A_N_ARRAYS; k++) {
        const mg_array *r = &mg_cs.arr[k];
        rt_u32 st, b;
        if (!r->on)
            continue;
        rt_c(' ');
        rt_c(mg_aname[k]);
        rt_c(':');
        b = mg_elem_bytes(r, &st);
        if (!b || i < 0)
            rt_s("?");
        else
            rt_arr_inline(r->ptr + (rt_u32)i * st, mg_etype(r->type), (rt_u32)r->size);
    }
    rt_commit();
}

/* the md5 of the elements a draw reads from each enabled array, in the order it reads them */
static void mg_arrays_md5(const void *idx, rt_u32 itype, int first, rt_u32 count)
{
    int k;
    rt_u32 isz = itype == 0x1401 ? 1 : itype == 0x1403 ? 2 : 4;
    for (k = 0; k < A_N_ARRAYS; k++) {
        const mg_array *r = &mg_cs.arr[k];
        rt_hash h;
        rt_u32 st, b, j;
        char note[64];
        if (!r->on)
            continue;
        b = mg_elem_bytes(r, &st);
        if (!b || count > 1000000u || first < 0 || (idx && !itype)) {
            rt_s(".arr ");
            rt_c(mg_aname[k]);
            rt_s(" skipped (array or count not followed)");
            rt_commit();
            continue;
        }
        rt_s(".arr ");
        rt_c(mg_aname[k]);
        rt_c(' ');
        rt_hash_begin(&h);
        for (j = 0; j < count; j++) {
            rt_u32 e;
            if (idx) {
                const rt_u8 *q = (const rt_u8 *)idx + j * isz;
                e = isz == 1 ? q[0] : isz == 2 ? (rt_u32)q[0] | (rt_u32)q[1] << 8
                                               : (rt_u32)q[0] | (rt_u32)q[1] << 8 |
                                                 (rt_u32)q[2] << 16 | (rt_u32)q[3] << 24;
            } else {
                e = (rt_u32)first + j;
            }
            rt_hash_upd(&h, r->ptr + e * st, b);
        }
        wsprintfA(note, "size=%d type=0x%04x stride=%d", r->size, r->type, r->stride);
        rt_hash_end(&h, note);
    }
}

static rt_u32 mg_list_size(rt_u32 type)
{
    switch (type) {
    case 0x1400: case 0x1401: return 1;
    case 0x1402: case 0x1403: case 0x1407: return 2;   /* GL_2_BYTES */
    case 0x1408: return 3;                             /* GL_3_BYTES */
    case 0x1404: case 0x1405: case 0x1406: case 0x1409: return 4;
    default: return 0;
    }
}

static void tool_pre(rt_u32 idx, const rt_u32 *a)
{
    switch (idx) {
    case I_glTexImage1D:
        mg_img((const void *)a[7], (int)a[3], 1, a[5], a[6], "teximage1d");
        break;
    case I_glTexImage2D:
        mg_img((const void *)a[8], (int)a[3], (int)a[4], a[6], a[7], "teximage2d");
        break;
    case I_glTexSubImage1D:
        mg_img((const void *)a[6], (int)a[3], 1, a[4], a[5], "texsubimage1d");
        break;
    case I_glTexSubImage2D:
        mg_img((const void *)a[8], (int)a[4], (int)a[5], a[6], a[7], "texsubimage2d");
        break;
    case I_glDrawPixels:
        mg_img((const void *)a[4], (int)a[0], (int)a[1], a[2], a[3], "drawpixels");
        break;
    case I_glBitmap:
        mg_img((const void *)a[6], (int)a[0], (int)a[1], 0x1900, 0x1A00, "bitmap");
        break;
    case I_glPolygonStipple:
        mg_img((const void *)a[0], 32, 32, 0x1900, 0x1A00, "stipple");
        break;
    case I_glColorTableEXT:
        mg_img((const void *)a[5], (int)a[2], 1, a[3], a[4], "colortable");
        break;
    case I_gl3DfxSetPaletteEXT:
        rt_hash_line((const void *)a[0], 1024, "palette 256x4");
        break;
    case I_glCallLists: {
        rt_u32 sz = mg_list_size(a[1]);
        if (!sz || (int)a[0] < 0 || a[0] > 1000000u)
            mg_skip("list type or count not sized");
        else
            rt_hash_line((const void *)a[2], a[0] * sz, "lists");
        break;
    }
    case I_glArrayElement:
        mg_array_element((int)a[0]);
        break;
    case I_glDrawArrays:
        mg_arrays_md5(0, 0, (int)a[1], (int)a[2] < 0 ? 0 : a[2]);
        break;
    case I_glDrawElements: {
        rt_u32 isz = a[2] == 0x1401 ? 1 : a[2] == 0x1403 ? 2 : a[2] == 0x1405 ? 4 : 0;
        if (!isz || (int)a[1] < 0 || a[1] > 1000000u) {
            mg_skip("index type or count not sized");
            break;
        }
        rt_hash_line((const void *)a[3], a[1] * isz, "indices");
        if (a[3])
            mg_arrays_md5((const void *)a[3], a[2], 0, a[1]);
        break;
    }
    case I_wglCreateContext:
        rt_env_dump("wglCreateContext");
        break;
    case I_wglDeleteContext:
        rt_summary("wglDeleteContext");
        break;
    default:
        break;
    }
}

static rt_u32 mg_find(const char *nm)
{
    rt_u32 i, k;
    if (!nm)
        return RT_N;
    for (i = 0; i < RT_N; i++) {
        const char *s = rt_fns[i].name;
        for (k = 0; s[k] && s[k] == nm[k]; k++)
            ;
        if (!s[k] && !nm[k])
            return i;
    }
    return RT_N;
}

static rt_u32 tool_post(rt_u32 idx, rt_u32 eax, const rt_u32 *a, rt_u32 edx, int logged)
{
    (void)edx;
    (void)logged;
    if (idx == I_wglSwapBuffers) {
        if (rt_on) {
            rt_s("@swap ");
            rt_u(rt_frame);
            rt_s(" qpc=");
            rt_xn((rt_u32)mg_swap_q.HighPart, 8);
            rt_xn(mg_swap_q.LowPart, 8);
            rt_s(" cw=");
            rt_xn(mg_swap_cw, 4);
            rt_s(" calls=");
            rt_u(rt_calls_frame);
            rt_commit();
        }
        rt_frame_advance();
        rt_flush();
        return eax;
    }
    if (idx == I_wglGetProcAddress) {
        /* hand out our own stub for a name we record, so the calls the game makes through the
           pointer are logged; the MiniGL's pointer becomes that stub's target. A name we do not
           record goes back untouched, and the log says calls through it are not logged. Nothing
           about the MiniGL's answer is logged. */
        const char *nm = (const char *)a[0];
        rt_u32 k = mg_find(nm);
        if (k == RT_N) {
            if (rt_on && nm) {
                rt_s("!!! UNRECORDED wglGetProcAddress ");
                rt_str(nm);
                rt_s(" - not one of the names mglspy records; calls through it are NOT logged");
                rt_commit();
            }
            return eax;
        }
        if (!eax)
            return 0;
        if (k >= RT_NEXPORT) {           /* an extension: the MiniGL's function is its target */
            mg_tgt[k] = (void *)eax;
            mg_res[k] = 1;
            mg_missing[k] = 0;
        } else {
            /* an exported name: its stub keeps the next DLL's export of that name as target (a
               MiniGL's wglGetProcAddress and its export are taken to be one function - README);
               only a name the next DLL does not export takes the pointer it handed out */
            tool_target(k);
            if (mg_missing[k]) {
                mg_tgt[k] = (void *)eax;
                mg_missing[k] = 0;
            }
        }
        return (rt_u32)rt_stub[k];
    }
    return eax;
}
