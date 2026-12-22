/* SPDX-License-Identifier: MIT */
/*
 * window.c - the game window's procedure (WP3). Plan section 4.5, "The window". Part of
 * mglx (voodoo-cleanroom/minigl), MIT licence: see ../README.md.
 *
 * A Voodoo 2 shows its picture through the VGA pass-through: while Glide's window is open
 * the monitor sees the Voodoo, not the desktop. When the game loses the focus (alt-tab)
 * the pass-through must go back to the 2D card, and to the Voodoo again when the game gets
 * it back: grSstControl(GR_CONTROL_DEACTIVATE / GR_CONTROL_ACTIVATE). Quake II's own
 * window procedure knows nothing of this (its GL code is the same for every driver), so
 * mglx subclasses the window at wglCreateContext and acts on WM_ACTIVATEAPP; every message
 * then goes on to the game's procedure unchanged. Whether 3dfx's MiniGL does this from a
 * subclass, and in which order against the game's own handling, is not observed: mglx
 * switches first, then forwards.
 *
 * Taking the subclass off. At wglDeleteContext mglx puts the game's procedure back - if
 * mglx's is still the window's procedure. If something subclassed the window after mglx,
 * removing mglx's would cut that procedure's chain: mglx's stays, keeps forwarding, and
 * mglx pins itself in memory (one LoadLibraryA of its own path; nothing frees it) so the
 * game's FreeLibrary cannot leave the window calling unloaded code. Inside DllMain's
 * detach (a FreeLibrary with the context still live) pinning is impossible: wgl.c's
 * mgl_ctx_destroy marks that case with c->wg.pinned = -1 and this file only logs it.
 * When the window is destroyed first, WM_NCDESTROY takes the subclass off.
 *
 * MGLX_IGNORE_ACTIVATE=1 leaves the window alone: no subclass, no grSstControl.
 *
 * The hooks live in a table here, not in the context: a procedure that could not be taken
 * off outlives its context and must still know where to forward. A window keeps at most
 * one mglx procedure: a later context on the same window reuses the entry.
 *
 * On the host (tests/native/test_minigl_wgl.c) the Win32 types and constants come from
 * the small block below and the test supplies the four user32/kernel32 functions.
 */
#ifdef _WIN32
#  define MGL_WIN32_GLUE
#endif
#include "mgl.h"

#ifndef _WIN32
/* the Win32 names this file uses, for the host test (values as <winuser.h> has them) */
typedef void *HWND;
typedef void *HMODULE;
typedef unsigned int UINT;
typedef size_t WPARAM;
typedef long LPARAM;
typedef long LRESULT;
typedef long LONG;
typedef LRESULT (*WNDPROC)(HWND, UINT, WPARAM, LPARAM);
#  define CALLBACK
#  define GWL_WNDPROC    (-4)
#  define WM_ACTIVATEAPP 0x001C
#  define WM_NCDESTROY   0x0082
LONG GetWindowLongA(HWND hwnd, int index);
LONG SetWindowLongA(HWND hwnd, int index, LONG value);
LRESULT CallWindowProcA(WNDPROC proc, HWND hwnd, UINT msg, WPARAM wp, LPARAM lp);
HMODULE LoadLibraryA(const char *path);
#endif

typedef struct WinHook {
    HWND hwnd;      /* 0: a free entry */
    LONG old;       /* the procedure mglx's replaced, which mglx's forwards to */
} WinHook;

#define WIN_HOOKS 4
static WinHook win_hooks[WIN_HOOKS];
static int     win_pinned;          /* mglx has pinned itself: once per process */
static int     win_lines;           /* activation log lines so far */
static int     win_said_ignore;

static LRESULT CALLBACK win_proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp);

static LONG win_self(void)
{
    return (LONG)(size_t)win_proc;
}

static WinHook *win_find(HWND hwnd)
{
    int i;
    for (i = 0; i < WIN_HOOKS; i++)
        if (win_hooks[i].hwnd == hwnd)
            return &win_hooks[i];
    return 0;
}

static void win_clear(WinHook *e)
{
    e->hwnd = 0;
    e->old = 0;
}

/* WM_ACTIVATEAPP: the pass-through follows the focus, for the window Glide is open on */
static void win_activate(HWND hwnd, int active)
{
    MglCtx *c = mgl_live;
    FxBool ok;
    if (!c || !c->wg.open || (HWND)c->wg.hwnd != hwnd)
        return;
    if (c->fb.lfb_locked) {
        mgl_log("!!! WM_ACTIVATEAPP(%d) with the frame buffer locked: the pass-through "
                "is left as it is", active);
        return;
    }
    ok = grSstControl(active ? GR_CONTROL_ACTIVATE : GR_CONTROL_DEACTIVATE);
    if (win_lines < 16) {
        win_lines++;
        mgl_log("WM_ACTIVATEAPP(%d): grSstControl(%s) %s", active,
                active ? "GR_CONTROL_ACTIVATE" : "GR_CONTROL_DEACTIVATE",
                ok ? "TRUE" : "FALSE");
    }
}

static LRESULT CALLBACK win_proc(HWND hwnd, UINT msg, WPARAM wp, LPARAM lp)
{
    WinHook *e = hwnd ? win_find(hwnd) : 0;
    LONG old = e ? e->old : 0;

    if (msg == WM_ACTIVATEAPP) {
        win_activate(hwnd, wp != 0);
    } else if (msg == WM_NCDESTROY && e) {
        /* the window's last message: put its procedure back while mglx's is the one in
           place (under another subclass the window simply goes), and forget it */
        if (GetWindowLongA(hwnd, GWL_WNDPROC) == win_self())
            SetWindowLongA(hwnd, GWL_WNDPROC, old);
        win_clear(e);
        if (mgl_live && (HWND)mgl_live->wg.hwnd == hwnd)
            mgl_live->wg.old_proc = 0;
        mgl_log("window %p destroyed: its procedure is no longer subclassed", (void *)hwnd);
    }
    if (!old)
        return 0;   /* not a window mglx knows: nothing to forward to */
    return CallWindowProcA((WNDPROC)(size_t)old, hwnd, msg, wp, lp);
}

int mgl_window_hook(MglCtx *c)
{
    HWND hwnd = (HWND)c->wg.hwnd;
    WinHook *e;
    LONG cur, old;

    c->wg.old_proc = 0;
    if (mgl_sw.ignore_activate) {
        if (!win_said_ignore) {
            win_said_ignore = 1;
            mgl_log("MGLX_IGNORE_ACTIVATE=1: the window is not subclassed; the pass-through "
                    "does not follow alt-tab");
        }
        return 0;
    }
    if (!hwnd)
        return 0;
    e = win_find(hwnd);
    if (e) {
        /* mglx's procedure is still in this window's chain (an earlier context could not
           take it off): it serves this context too; subclassing again would make the
           chain call itself */
        c->wg.old_proc = (void *)(size_t)e->old;
        mgl_log("window %p: mglx's procedure is still installed from an earlier context; "
                "reusing it", (void *)hwnd);
        return 1;
    }
    e = win_find(0);
    if (!e) {
        mgl_log("!!! window %p: no free window-hook entry (%d in use); the pass-through "
                "does not follow alt-tab", (void *)hwnd, WIN_HOOKS);
        return 0;
    }
    cur = GetWindowLongA(hwnd, GWL_WNDPROC);
    if (!cur) {
        mgl_log("!!! window %p: GetWindowLongA(GWL_WNDPROC) failed; not subclassed",
                (void *)hwnd);
        return 0;
    }
    /* the entry first, so that a message arriving under SetWindowLongA finds where to go */
    e->hwnd = hwnd;
    e->old = cur;
    old = SetWindowLongA(hwnd, GWL_WNDPROC, win_self());
    if (!old) {
        win_clear(e);
        mgl_log("!!! window %p: SetWindowLongA(GWL_WNDPROC) failed; not subclassed",
                (void *)hwnd);
        return 0;
    }
    e->old = old;
    c->wg.old_proc = (void *)(size_t)old;
    mgl_log("window %p subclassed (the game's procedure %p): WM_ACTIVATEAPP drives "
            "grSstControl", (void *)hwnd, (void *)(size_t)old);
    return 1;
}

void mgl_window_unhook(MglCtx *c)
{
    HWND hwnd = (HWND)c->wg.hwnd;
    const int at_detach = c->wg.pinned == -1;   /* wgl.c: inside DllMain's detach */
    WinHook *e;
    LONG cur;

    if (at_detach)
        c->wg.pinned = 0;
    if (!c->wg.old_proc)
        return;   /* not hooked, or WM_NCDESTROY already took it off */
    c->wg.old_proc = 0;
    e = win_find(hwnd);
    if (!hwnd || !e)
        return;
    cur = GetWindowLongA(hwnd, GWL_WNDPROC);
    if (cur == win_self()) {
        SetWindowLongA(hwnd, GWL_WNDPROC, e->old);
        mgl_log("window %p: the game's procedure %p is back", (void *)hwnd,
                (void *)(size_t)e->old);
        win_clear(e);
        return;
    }
    if (!cur) {
        /* GetWindowLongA fails on a window that no longer exists */
        mgl_log("window %p is gone; nothing to restore", (void *)hwnd);
        win_clear(e);
        return;
    }
    /* another procedure sits over mglx's: taking mglx's out would break its chain. mglx's
       stays and forwards (the entry stays), and mglx must stay in memory */
    mgl_log("!!! window %p: procedure %p was installed over mglx's; mglx's stays in the "
            "chain", (void *)hwnd, (void *)(size_t)cur);
    if (at_detach) {
        mgl_log("!!! mglx is being unloaded (FreeLibrary with the context still live) and "
                "cannot pin itself inside DllMain: that window will call unloaded code");
        return;
    }
    if (win_pinned) {
        c->wg.pinned = 1;
        return;
    }
    if (mgl_proc.dll[0] && LoadLibraryA(mgl_proc.dll)) {
        win_pinned = 1;
        c->wg.pinned = 1;
        mgl_log("mglx pinned itself (LoadLibraryA \"%s\"): it stays loaded for the window",
                mgl_proc.dll);
    } else {
        mgl_log("!!! mglx could not pin itself (LoadLibraryA \"%s\" failed): the game's "
                "FreeLibrary would leave the window calling unloaded code", mgl_proc.dll);
    }
}
