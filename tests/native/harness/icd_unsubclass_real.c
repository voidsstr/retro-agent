/* icd_unsubclass_real.c - who gets the window procedure back when our ICD's
 * context goes away, through the REAL wgl code of the ICD (fork retro3dfx-gl):
 * tests/python/test_icd_unsubclass_real.py extracts VERBATIM from fxwgl.c
 * wglCreateContext, wglDeleteContext, __wglMonitor, rgl_unsubclass (0.1.106)
 * and the globals they share into unsubclass_extract.inc, and builds this file
 * against 0.1.106-quality (I10, fork aad56e2) and 0.1.104 (fork 372aa8a).
 *
 *   I10: wglCreateContext subclasses the drawable's window (__wglMonitor,
 *   which passes every message on to the procedure it replaced). Up to
 *   0.1.105 wglDeleteContext put that procedure back on WindowFromDC(hDC) -
 *   the window the DC belongs to AT THE DELETE: a DC the application released
 *   (or a window destroyed first) answers NULL or another window, which then
 *   got the game window's procedure while the game window kept __wglMonitor,
 *   code that is gone once the application frees the ICD - and a failed
 *   wglCreateContext left the window subclassed. 0.1.106 remembers the window
 *   it subclassed and gives the procedure back on IT (rgl_unsubclass), at the
 *   delete and after a failed create.
 *
 * Scenarios 8-10 (added after the review of 0.1.106-quality) reach the two
 * corners the first seven could not: wglCreateContext's `hWNDSubclassed !=
 * hWnd` guard and the rgl_unsubclass inside it. While a context is live
 * wglCreateContext returns at once (`if (ctx)`), and the delete and a failed
 * create forget the window, so outside the create itself hWNDSubclassed is
 * always NULL at the guard. The one way in is a window procedure that calls
 * wglCreateContext while the create's own activation pump dispatches to it
 * (8: on the same window, 9: on another). 10 pins what both builds do when
 * another procedure sits on top of __wglMonitor at the delete (it is dropped -
 * unchanged from 0.1.104; see rgl_unsubclass's comment). 11: that other
 * module then takes itself off by restoring what it saved - our __wglMonitor -
 * and the game creates a context again: the create must not make __wglMonitor
 * its own previous procedure (the `oldProc != __wglMonitor` test, 0.1.104's).
 *
 * The Win32 calls are a small fake: windows with a procedure and an alive
 * flag, DCs pointing at a window, CallWindowProc with a recursion guard, a
 * one-message queue the create's pump can find, DispatchMessage calling the
 * window's procedure. argv[1] picks ONE scenario (a fresh process, so the ICD's statics start
 * from zero, as in a newly loaded DLL). Output: "ok <check>" / "FAIL <check>:
 * ..." lines, then "PASSED: 0 failure(s)" or "FAILED: <n> failure(s)".
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <stdarg.h>

/* ---- the Win32 / wgl types the extracted code names ------------------- */
typedef intptr_t LONG;                 /* pointer-sized: the code casts procedures through it */
typedef intptr_t LRESULT;
typedef unsigned int UINT;
typedef uintptr_t WPARAM;
typedef intptr_t LPARAM;
typedef int BOOL;
typedef unsigned long DWORD;
#define TRUE 1
#define FALSE 0
#define WINAPI
#define GLAPI
#define GLAPIENTRY
typedef unsigned int GLuint;
typedef int GLint;
typedef struct fakewnd *HWND;
typedef struct fakedc *HDC;
typedef struct fakeglrc *HGLRC;
typedef LRESULT (*WNDPROC)(HWND, UINT, WPARAM, LPARAM);
typedef struct { long left, top, right, bottom; } RECT;
typedef struct { HWND hwnd; UINT message; WPARAM wParam; LPARAM lParam; } MSG;
#define GWL_WNDPROC (-4)
#define GWL_STYLE (-16)
#define WM_MOVE 0x0003
#define WM_SIZE 0x0005
#define WM_ACTIVATE 0x0006
#define WM_PAINT 0x000F
#define WM_QUIT 0x0012
#define WM_SHOWWINDOW 0x0018
#define WM_DISPLAYCHANGE 0x007E
#define WM_SYSKEYDOWN 0x0104
#define WM_SYSCHAR 0x0106
#define PM_REMOVE 1
#define SW_SHOWNORMAL 1
#define MAX_PATH 260
#define TDFX_DEBUG 0
#define VERBOSE_DRIVER 1
#define WGL_INVALID_PIXELFORMAT 2000
typedef struct fx_ctx { int dummy; } *fxMesaContext;

/* ---- the fake windows ---------------------------------------------------- */
struct fakewnd { WNDPROC proc; int alive; LONG style; int got; };
struct fakedc { HWND wnd; };
static struct fakewnd W[3];
static struct fakedc D[3];
static int setwl_bad, depth, recursion, create_fails;
static struct fx_ctx the_ctx;
static MSG queued;                     /* one message for the create's activation pump */
static int pump_pending;

static LONG GetWindowLong(HWND w, int idx)
{
   if (!w || !w->alive) return 0;
   if (idx == GWL_WNDPROC) return (LONG) w->proc;
   if (idx == GWL_STYLE) return w->style;
   return 0;
}
static LONG SetWindowLong(HWND w, int idx, LONG v)
{
   LONG old;
   if (!w || !w->alive) { setwl_bad++; return 0; }      /* ERROR_INVALID_WINDOW_HANDLE */
   if (idx != GWL_WNDPROC) return 0;
   old = (LONG) w->proc;
   w->proc = (WNDPROC) v;
   return old;
}
static HWND WindowFromDC(HDC dc) { return (dc && dc->wnd && dc->wnd->alive) ? dc->wnd : NULL; }
static LRESULT CallWindowProc(WNDPROC p, HWND w, UINT m, WPARAM wp, LPARAM lp)
{
   LRESULT r = 0;
   if (++depth > 64) { recursion = 1; depth--; return 0; }
   if (p) r = p(w, m, wp, lp);
   depth--;
   return r;
}
static LRESULT game_proc(HWND w, UINT m, WPARAM wp, LPARAM lp)
{
   (void) m; (void) wp; (void) lp;
   if (w) w->got++;
   return 0;
}
static LRESULT other_proc(HWND w, UINT m, WPARAM wp, LPARAM lp)
{
   (void) m; (void) wp; (void) lp;
   if (w) w->got += 100;
   return 0;
}

/* a game window procedure that, on the first WM_ACTIVATE the create's pump
 * dispatches to it, creates a context itself (on reenter_dc) */
HGLRC wglCreateContext(HDC hdc);
static HDC reenter_dc;
static int reenter_armed;
static HGLRC rc_nested;
static LRESULT reenter_proc(HWND w, UINT m, WPARAM wp, LPARAM lp)
{
   (void) wp; (void) lp;
   if (w) w->got++;
   if (m == WM_ACTIVATE && reenter_armed) {
      reenter_armed = 0;
      rc_nested = wglCreateContext(reenter_dc);
   }
   return 0;
}

/* another module's procedure, put on top of ours after the create */
static WNDPROC hook_saved;
static LRESULT hook_proc(HWND w, UINT m, WPARAM wp, LPARAM lp)
{
   if (w) w->got += 10000;
   return CallWindowProc(hook_saved, w, m, wp, lp);
}

/* ---- the rest of the ICD the extracted functions call ------------------- */
static void rgl_first_entry(const char *who) { (void) who; }
static void rgl_log(const char *fmt, ...) { (void) fmt; }
static void rgl_sync(const char *fmt, ...) { (void) fmt; }
static unsigned long rgl_swaps;
static void wgl_error(long e) { (void) e; }
static int env_check(const char *name, int val) { (void) name; (void) val; return 0; }
static DWORD GetTempPathA(DWORD n, char *buf) { (void) n; buf[0] = 0; return 0; }
static BOOL ShowWindow(HWND w, int c) { (void) w; (void) c; return TRUE; }
static BOOL SetForegroundWindow(HWND w) { (void) w; return TRUE; }
static HWND SetActiveWindow(HWND w) { return w; }
static void Sleep(DWORD ms) { (void) ms; }
static BOOL PeekMessage(MSG *m, HWND w, UINT a, UINT b, UINT f)
{
   (void) w; (void) a; (void) b; (void) f;
   if (!pump_pending)
      return FALSE;
   pump_pending = 0;
   *m = queued;
   return TRUE;
}
static void PostQuitMessage(int c) { (void) c; }
static BOOL ValidateRect(HWND w, const void *r) { (void) w; (void) r; return TRUE; }
static BOOL TranslateMessage(const MSG *m) { (void) m; return TRUE; }
static LRESULT DispatchMessage(const MSG *m)
{
   return (m->hwnd && m->hwnd->alive) ? CallWindowProc(m->hwnd->proc, m->hwnd, m->message, m->wParam, m->lParam) : 0;
}
static BOOL GetClientRect(HWND w, RECT *r) { (void) w; r->left = r->top = 0; r->right = 640; r->bottom = 480; return TRUE; }
static void fxMesaRequestWindowed(long w, long h) { (void) w; (void) h; }
static HWND rgl_glide_window(HWND w) { return w; }
static fxMesaContext fxMesaCreateBestContext(GLuint win, long w, long h, const GLint *attr)
{
   (void) win; (void) w; (void) h; (void) attr;
   return create_fails ? NULL : &the_ctx;
}
static void fxMesaDestroyContext(fxMesaContext c) { (void) c; }
static BOOL wglMakeCurrent(HDC dc, HGLRC rc) { (void) dc; (void) rc; return TRUE; }
static void SetLastError(DWORD e) { (void) e; }
static struct { struct { int cColorBits; } pfd; GLint mesaAttr[16]; } pix[1] = { { { 32 }, { 0, 32 } } };

#include "unsubclass_extract.inc"  /* the ICD's globals, __wglMonitor, [rgl_unsubclass], wglCreateContext, wglDeleteContext */

static int fails;
static void check(int ok, const char *what, const char *why)
{
   if (ok) printf("ok %s\n", what);
   else { printf("FAIL %s: %s\n", what, why); fails++; }
}

static void setup(void)
{
   int i;
   for (i = 0; i < 3; i++) {
      W[i].proc = i == 0 ? game_proc : other_proc;
      W[i].alive = 1;
      W[i].style = 0x10000000;
      W[i].got = 0;
      D[i].wnd = &W[i];
   }
   curPFD = 1;
}

/* a message through whatever procedure the window carries now */
static int deliver(HWND w)
{
   int before = w->got;
   CallWindowProc(w->proc, w, WM_SIZE, 0, 0);
   return w->got - before;
}

int main(int argc, char **argv)
{
   const int s = argc > 1 ? atoi(argv[1]) : 0;
   HGLRC rc;
   setup();
   switch (s) {
   case 1:   /* the ordinary lifetime */
      rc = wglCreateContext(&D[0]);
      check(rc != NULL && W[0].proc == __wglMonitor, "create subclasses the drawable's window",
            "the window does not carry __wglMonitor");
      check(deliver(&W[0]) == 1 && !recursion, "a message reaches the game's procedure once",
            "the game's procedure did not get it exactly once");
      wglDeleteContext(rc);
      check(W[0].proc == game_proc, "the delete gives the window its procedure back",
            "the window kept __wglMonitor");
      break;
   case 2:   /* the DC belongs to another window by the delete */
      rc = wglCreateContext(&D[0]);
      D[0].wnd = &W[1];
      wglDeleteContext(rc);
      check(W[0].proc == game_proc, "a DC moved to another window: the game window gets its procedure back",
            "the game window kept __wglMonitor - a call into the ICD after it is freed");
      check(W[1].proc == other_proc, "a DC moved to another window: that window keeps its own procedure",
            "the other window was given the game window's procedure");
      check(setwl_bad == 0, "a DC moved to another window: no SetWindowLong on no window", "a call on an invalid handle");
      break;
   case 3:   /* the DC answers no window by the delete (released) */
      rc = wglCreateContext(&D[0]);
      D[0].wnd = NULL;
      wglDeleteContext(rc);
      check(W[0].proc == game_proc, "a released DC: the game window gets its procedure back",
            "the game window kept __wglMonitor");
      check(setwl_bad == 0, "a released DC: no SetWindowLong on no window", "SetWindowLong(NULL, ...)");
      break;
   case 4:   /* a failed create */
      create_fails = 1;
      rc = wglCreateContext(&D[0]);
      check(rc == NULL, "the failing create answers NULL", "it did not fail");
      check(W[0].proc == game_proc, "a failed create leaves the window as it was",
            "the window kept __wglMonitor after the create failed");
      break;
   case 5:   /* a create after a failed create, then the delete */
      create_fails = 1;
      wglCreateContext(&D[0]);
      create_fails = 0;
      rc = wglCreateContext(&D[0]);
      check(rc != NULL && W[0].proc == __wglMonitor, "create after a failed one subclasses the window",
            "not subclassed");
      check(deliver(&W[0]) == 1 && !recursion, "create after a failed one: a message reaches the game once",
            "the chain did not end at the game's procedure exactly once");
      wglDeleteContext(rc);
      check(W[0].proc == game_proc, "create after a failed one: the delete restores the game's procedure",
            "the game's procedure was not restored");
      break;
   case 6:   /* the window is destroyed before the context */
      rc = wglCreateContext(&D[0]);
      W[0].alive = 0;
      wglDeleteContext(rc);
      check(setwl_bad == 0, "a window destroyed first: no SetWindowLong on a dead handle",
            "SetWindowLong on a window that no longer exists");
      break;
   case 7:   /* a context on one window, then another on a second window */
      rc = wglCreateContext(&D[0]);
      wglDeleteContext(rc);
      rc = wglCreateContext(&D[1]);
      check(W[1].proc == __wglMonitor && W[0].proc == game_proc, "a second context subclasses only its window",
            "wrong windows subclassed");
      check(deliver(&W[1]) == 100 && !recursion, "the second window's messages reach its own procedure",
            "its messages went elsewhere");
      wglDeleteContext(rc);
      check(W[1].proc == other_proc && W[0].proc == game_proc, "both windows end with their own procedures",
            "a window was left with the wrong procedure");
      break;
   case 8:   /* the game's procedure creates a context on the same window from the create's pump */
      W[0].proc = reenter_proc;
      reenter_dc = &D[0];
      reenter_armed = 1;
      queued.hwnd = &W[0]; queued.message = WM_ACTIVATE; queued.wParam = 1; queued.lParam = 0;
      pump_pending = 1;
      rc = wglCreateContext(&D[0]);
      check(rc != NULL && rc_nested != NULL, "a create re-entered on the same window: both answer a context",
            "a create failed");
      check(W[0].proc == __wglMonitor, "a create re-entered on the same window: the window still carries __wglMonitor",
            "the nested create took the window's subclass off while the ICD still records it");
      check(deliver(&W[0]) == 1 && !recursion, "a create re-entered on the same window: a message reaches the game once",
            "the chain did not end at the game's procedure exactly once");
      wglDeleteContext(rc);
      check(W[0].proc == reenter_proc, "a create re-entered on the same window: the delete restores the game's procedure",
            "the game's procedure was not restored");
      check(setwl_bad == 0, "a create re-entered on the same window: no SetWindowLong on no window", "an invalid handle");
      break;
   case 9:   /* the game's procedure creates a context on ANOTHER window from the create's pump */
      W[0].proc = reenter_proc;
      reenter_dc = &D[1];
      reenter_armed = 1;
      queued.hwnd = &W[0]; queued.message = WM_ACTIVATE; queued.wParam = 1; queued.lParam = 0;
      pump_pending = 1;
      rc = wglCreateContext(&D[0]);
      check(rc != NULL && rc_nested != NULL, "a create re-entered on a second window: both answer a context",
            "a create failed");
      check(W[0].proc == reenter_proc, "a create re-entered on a second window: the first window gets its own procedure back",
            "the first window kept __wglMonitor, which now forwards to the second window's procedure");
      check(deliver(&W[0]) == 1 && !recursion,
            "a create re-entered on a second window: the first window's messages reach its own procedure once",
            "they went to the second window's procedure");
      check(deliver(&W[1]) == 100 && !recursion,
            "a create re-entered on a second window: the second window's messages reach its own procedure once",
            "they went elsewhere");
      wglDeleteContext(rc);
      check(W[0].proc == reenter_proc && W[1].proc == other_proc,
            "a create re-entered on a second window: both windows end with their own procedures",
            "a window was left with __wglMonitor or the other window's procedure");
      check(setwl_bad == 0, "a create re-entered on a second window: no SetWindowLong on no window", "an invalid handle");
      break;
   case 10:  /* another module subclasses on top of __wglMonitor and is still there at the delete */
      rc = wglCreateContext(&D[0]);
      hook_saved = W[0].proc;
      W[0].proc = hook_proc;
      check(deliver(&W[0]) == 10001 && !recursion, "a procedure on top of ours: messages pass both, once",
            "the chain is broken");
      wglDeleteContext(rc);
      check(W[0].proc == game_proc,
            "a procedure on top of ours at the delete: the game's own goes back and the one on top is dropped, as 0.1.104",
            "the window was left with another procedure");
      check(deliver(&W[0]) == 1 && !recursion, "a procedure on top of ours: after the delete a message reaches the game once",
            "the chain after the delete is not the game's procedure alone");
      break;
   case 11:  /* scenario 10, then the module on top restores what it saved (__wglMonitor), then a new create */
      rc = wglCreateContext(&D[0]);
      hook_saved = W[0].proc;
      W[0].proc = hook_proc;
      wglDeleteContext(rc);
      W[0].proc = hook_saved;                      /* the other module's own unsubclass */
      rc = wglCreateContext(&D[0]);
      check(rc != NULL && W[0].proc == __wglMonitor, "__wglMonitor put back by another module: the next create answers a context",
            "the create failed or left the window without __wglMonitor");
      check(deliver(&W[0]) == 1 && !recursion,
            "__wglMonitor put back by another module: the next create's chain ends at the game's procedure once",
            "__wglMonitor calls itself, or the game did not get the message once");
      wglDeleteContext(rc);
      check(W[0].proc == game_proc, "__wglMonitor put back by another module: the delete restores the game's procedure",
            "the window was left with another procedure");
      break;
   default:
      printf("usage: %s <scenario 1-11>\n", argv[0]);
      return 2;
   }
   if (fails) { printf("FAILED: %d failure(s)\n", fails); return 1; }
   printf("PASSED: 0 failure(s)\n");
   return 0;
}
