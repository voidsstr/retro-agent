/*
** rec_core.h - the entry and exit of every recorded call, shared by g2rec and mglspy.
** Included by the generated <tool>.c after its tables (rt_fns[], rt_sigs_md5).
**
** Every export is a stub in stubs.s that pushes its index and calls rt_enter(args, cw, idx):
**   - cw is the x87 control word the caller had at entry (fnstcw in the stub, before any of our
**     code runs);
**   - rt_enter logs the call if the frame filter keeps it, and returns the target.
** A "tail" stub then jumps to the target with the caller's stack as it was. A "through" stub
** calls the target with a copy of the arguments and passes what came back to
** rt_leave(idx, eax, args, edx), whose return value the caller gets.
*/

volatile rt_u32 rt_popbad;      /* the through stub counts a target that popped a wrong size */
static rt_u32 rt_cw_last;       /* the control word at the current call's entry */
static rt_u32 rt_popbad_logged;
static rt_u32 rt_summary_calls = 0xffffffffu;

/* the argument at position k (dwords before it: a double takes two) */
static rt_u32 rt_argval(const rt_fn *f, const rt_u32 *a, int k)
{
    int i, off = 0;
    for (i = 0; i < k; i++)
        off += f->ty[3 * i] == T_D ? 2 : 1;
    return a[off];
}
/* a count held by another argument (128 + index), or a fixed count; never negative */
static rt_u32 rt_count_of(const rt_fn *f, const rt_u32 *a, rt_u8 spec)
{
    rt_u32 n;
    if (spec < 128)
        return spec;
    n = rt_argval(f, a, spec & 127);
    return (n & 0x80000000u) ? 0 : n;
}

static int rt_logs(int cls)
{
    if (!rt_on || rt_capped)
        return 0;
    if (cls == C_SETUP || cls == C_MISC)
        return 1;
    if (cls == C_SWAP)
        return 0;                     /* the @swap line is written after the call, always */
    if (rt_inwin || rt_outside == 2)
        return 1;
    return rt_outside == 1 && (cls == C_STATE || cls == C_TEX);
}

static void rt_texinfo(const rt_u32 *ti)
{
    if (!ti) {
        rt_s("ti:null");
        return;
    }
    rt_s("ti:");
    rt_u(ti[0]);
    rt_c(',');
    rt_u(ti[1]);
    rt_c(',');
    rt_u(ti[2]);
    rt_c(',');
    rt_u(ti[3]);
    rt_s(",p:");
    rt_xn(ti[4], 8);
}

/* PIXELFORMATDESCRIPTOR: the fields a MiniGL decides on (wingdi.h layout, 40 bytes) */
static void rt_pfd(const rt_u8 *p)
{
    if (!p) {
        rt_s("pfd:null");
        return;
    }
    rt_s("pfd:size=");
    rt_u((rt_u32)p[0] | (rt_u32)p[1] << 8);
    rt_s(",flags=");
    rt_x((rt_u32)p[4] | (rt_u32)p[5] << 8 | (rt_u32)p[6] << 16 | (rt_u32)p[7] << 24);
    rt_s(",type=");
    rt_u(p[8]);
    rt_s(",color=");
    rt_u(p[9]);
    rt_s(",alpha=");
    rt_u(p[16]);
    rt_s(",accum=");
    rt_u(p[18]);
    rt_s(",depth=");
    rt_u(p[23]);
    rt_s(",stencil=");
    rt_u(p[24]);
    rt_s(",aux=");
    rt_u(p[25]);
    rt_s(",layer=");
    rt_u(p[26]);
}

static void rt_print_call(const rt_fn *f, const rt_u32 *a)
{
    int k, off = 0;
    rt_s(f->name);
    for (k = 0; k < f->nargs; k++) {
        const rt_u8 *t = f->ty + 3 * k;
        rt_u32 v = a[off];
        rt_c(' ');
        switch (t[0]) {
        case T_I: case T_C: rt_i(v); break;
        case T_U: case T_E: case T_B: rt_u(v); break;
        case T_X: rt_x(v); break;
        case T_GE: rt_s("0x"); rt_xn(v, v > 0xffffu ? 8 : 4); break;
        case T_U8: rt_u(v & 0xffu); break;
        case T_I8: rt_i((rt_u32)(int)(signed char)(v & 0xffu)); break;
        case T_U16: rt_u(v & 0xffffu); break;
        case T_I16: rt_i((rt_u32)(int)(short)(v & 0xffffu)); break;
        case T_F: rt_f(v); break;
        case T_D: rt_s("d:"); rt_xn(a[off + 1], 8); rt_xn(v, 8); break;
        case T_P: case T_IMG: rt_s("p:"); rt_xn(v, 8); break;
        case T_H: rt_s("h:"); rt_xn(v, 8); break;
        case T_A: rt_s("a:"); rt_xc(v); break;
        case T_FN: rt_s("fn:"); rt_xn(v, 8); break;
        case T_OUT: rt_s("o:"); rt_xn(v, 8); break;
        case T_S: rt_str((const char *)v); break;
        case T_V: rt_s(v ? "v" : "v:null"); break;
        case T_VN: rt_s(v ? "vn" : "vn:null"); break;
        case T_IN: rt_s(v ? "in" : "in:null"); break;
        case T_TI: rt_texinfo((const rt_u32 *)v); break;
        case T_ARR: rt_arr_inline((const void *)v, t[1], rt_count_of(f, a, t[2])); break;
        case T_PV:
            rt_arr_inline((const void *)v, t[1], tool_pv_count(rt_argval(f, a, t[2] & 127)));
            break;
        case T_PFD: rt_pfd((const rt_u8 *)v); break;
        default: rt_xn(v, 8); break;
        }
        off += t[0] == T_D ? 2 : 1;
    }
}

/* continuation lines every tool gets: vertices, and the md5 of an array too long for its line */
#define RT_VMAX 64
static void rt_cont(const rt_fn *f, const rt_u32 *a)
{
    int k, off = 0;
    for (k = 0; k < f->nargs; k++) {
        const rt_u8 *t = f->ty + 3 * k;
        rt_u32 v = a[off];
        off += t[0] == T_D ? 2 : 1;
        if (t[0] == T_V) {
            rt_vertex_line((const rt_u32 *)v);
        } else if (t[0] == T_VN && v) {
            rt_u32 n = rt_count_of(f, a, t[2]), j, m = n > RT_VMAX ? RT_VMAX : n;
            const rt_u32 *il = t[1] ? (const rt_u32 *)rt_argval(f, a, t[1] - 1) : 0;
            if (t[1] && !il)
                continue;
            if (il) {
                rt_s(".i");
                for (j = 0; j < m; j++) {
                    rt_c(' ');
                    rt_i(il[j]);
                }
                rt_commit();
            }
            for (j = 0; j < m; j++) {
                rt_u32 e = il ? il[j] : j;
                if (e > 65535u) {
                    rt_s(".v bad-index ");
                    rt_i(e);
                    rt_commit();
                    continue;
                }
                rt_vertex_line((const rt_u32 *)v + 15u * e);
            }
            if (n > m) {
                rt_s(".v +");
                rt_u(n - m);
                rt_s(" not logged");
                rt_commit();
            }
        } else if ((t[0] == T_ARR || t[0] == T_PV) && v) {
            rt_u32 n = t[0] == T_ARR ? rt_count_of(f, a, t[2])
                                     : tool_pv_count(rt_argval(f, a, t[2] & 127));
            if (n > RT_INLINE_MAX)
                rt_hash_line((const void *)v, n * rt_elem_size(t[1]), "arr");
        }
    }
}

/* the closing summary: per-name counts and the control words seen. At detach, and when the tool
   says the session ended (grGlideShutdown, wglDeleteContext): a game may be ended by
   TerminateProcess, which runs no DllMain */
static void rt_summary(const char *at)
{
    rt_u32 i;
    if (!rt_on || rt_summary_calls == rt_calls_total)
        return;
    rt_summary_calls = rt_calls_total;
    rt_s("@end at=");
    rt_s(at);
    rt_s(" frame=");
    rt_u(rt_frame);
    rt_s(" calls=");
    rt_u(rt_calls_total);
    rt_s(" lines=");
    rt_u(rt_lines);
    rt_s(" capped=");
    rt_u(rt_capped ? 1u : 0u);
    rt_s(" popbad=");
    rt_u(rt_popbad);
    rt_commit_(1);
    for (i = 0; i < 8; i++)
        if (rt_cw_cnt[i]) {
            rt_s("@cwseen ");
            rt_xn(rt_cw_val[i], 4);
            rt_c(' ');
            rt_u(rt_cw_cnt[i]);
            rt_commit_(1);
        }
    for (i = 0; i < RT_N; i++)
        if (rt_count[i]) {
            rt_s("@count ");
            rt_s(rt_fns[i].name);
            rt_c(' ');
            rt_u(rt_count[i]);
            rt_commit_(1);
        }
    rt_flush();
}

__attribute__((unused)) static void rt_ret_line(int ret, rt_u32 eax)
{
    rt_s(".ret ");
    switch (ret) {
    case R_I: rt_i(eax); break;
    case R_U: case R_B: rt_u(eax); break;
    case R_U16: rt_u(eax & 0xffffu); break;
    case R_P: rt_s("p:"); rt_xn(eax, 8); break;
    case R_H: rt_s("h:"); rt_xn(eax, 8); break;
    case R_A: rt_s("a:"); rt_xc(eax); break;
    case R_GE: rt_s("0x"); rt_xn(eax, 4); break;
    default: rt_x(eax); break;
    }
    rt_commit();
}

__attribute__((used)) void *__cdecl rt_enter(const rt_u32 *a, rt_u32 cw, rt_u32 idx)
{
    const rt_fn *f;
    void *target;
    int logged = 0;
    if (idx >= RT_N)            /* cannot happen: the stubs push their own index */
        idx = 0;
    f = &rt_fns[idx];
    cw &= 0xffffu;
    if (!rt_started)
        rt_start();
    target = tool_target(idx);
    rt_count[idx]++;
    rt_calls_total++;
    rt_calls_frame++;
    rt_cw_note(cw);
    rt_cw_last = cw;
    tool_track(idx, a, cw);
    if (rt_on) {
        rt_u32 tid = (rt_u32)GetCurrentThreadId();
        if (tid != rt_tid_logged) {
            if (rt_tid_logged) {
                rt_s("@thread ");
                rt_u(tid);
                rt_s(" frame=");
                rt_u(rt_frame);
                rt_s(" at=");
                rt_s(f->name);
                rt_commit();
            }
            rt_tid_logged = tid;
        }
        if (cw != rt_cw_logged) {
            rt_s("@cw ");
            rt_xn(cw, 4);
            rt_s(" frame=");
            rt_u(rt_frame);
            rt_s(" at=");
            rt_s(f->name);
            rt_commit();
            rt_cw_logged = cw;
        }
        if (rt_popbad != rt_popbad_logged) {
            rt_popbad_logged = rt_popbad;
            rt_alarm("POP", "a target popped a different number of bytes than its export declares");
        }
        if (rt_logs(tool_class(idx, a))) {
            rt_print_call(f, a);
            rt_commit();
            rt_cont(f, a);
            tool_pre(idx, a);
            logged = 1;
        }
    }
    if (f->mode == M_THROUGH) {
        if (rt_depth < RT_DEPTH)
            rt_pend[rt_depth] = (rt_u8)logged;
        rt_depth++;
    }
    return target;
}

__attribute__((used)) rt_u32 __cdecl rt_leave(rt_u32 idx, rt_u32 eax, const rt_u32 *a, rt_u32 edx)
{
    int logged = 0;
    if (rt_depth) {
        rt_depth--;
        if (rt_depth < RT_DEPTH)
            logged = rt_pend[rt_depth];
    }
    if (idx >= RT_N)
        return eax;
    return tool_post(idx, eax, a, edx, logged && rt_on);
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD reason, LPVOID reserved)
{
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) {
        rt_hinst = h;
        DisableThreadLibraryCalls(h);
    } else if (reason == DLL_PROCESS_DETACH) {
        rt_summary("detach");
        rt_flush();
        if (rt_file != INVALID_HANDLE_VALUE)
            CloseHandle(rt_file);
        if (rt_dumpf != INVALID_HANDLE_VALUE)
            CloseHandle(rt_dumpf);
        rt_file = rt_dumpf = INVALID_HANDLE_VALUE;
        rt_on = 0;
    }
    return TRUE;
}
