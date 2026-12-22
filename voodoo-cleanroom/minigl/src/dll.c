/* SPDX-License-Identifier: MIT */
/*
 * dll.c - DllMain and DllInitialize (WP0). Part of mglx (voodoo-cleanroom/minigl), MIT
 * licence: see ../README.md.
 *
 * Plan section 4.5:
 *  - attach: DisableThreadLibraryCalls and nothing else. No Glide, no file I/O, no
 *    environment: Glide opens in wglCreateContext, the log opens at its first line, and
 *    the switches are read when first needed.
 *  - detach by FreeLibrary (lpReserved NULL), as Quake II's vid_restart does: a context
 *    the game did not delete is destroyed (Glide closed), then the summary is logged.
 *  - detach at process exit (lpReserved not NULL): the summary is logged and nothing
 *    else. Other DLLs, Glide among them, may already be gone, so Glide is never called.
 *
 * This file is the DLL's entry point (-e _DllMain@12); there is no C runtime start-up.
 */
#define MGL_WIN32_GLUE
#include "mgl.h"

MglCtx *mgl_live;
MglCtx *mgl_cur;
void   *mgl_hinst;

BOOL WINAPI DllMain(HINSTANCE hinst, DWORD reason, LPVOID reserved);

BOOL WINAPI DllMain(HINSTANCE hinst, DWORD reason, LPVOID reserved)
{
    switch (reason) {
    case DLL_PROCESS_ATTACH:
        mgl_hinst = hinst;
        DisableThreadLibraryCalls(hinst);
        break;
    case DLL_PROCESS_DETACH:
        if (reserved == NULL) {
            if (mgl_live) {
                mgl_log("detach (FreeLibrary) with a live context: destroying it");
                mgl_ctx_destroy(mgl_live, "FreeLibrary");
            }
            mgl_summary("detach");
        } else {
            if (mgl_live)
                mgl_log("process exit with a live context: Glide left to its own detach");
            mgl_summary("process exit");
        }
        mgl_log_close();
        break;
    default:
        break;
    }
    return TRUE;
}

/* Exported at ordinal 1 by every 3dfx build. Nothing in Windows 9x calls it; mglx does all
 * of its work lazily, so it only says that it was called. */
int MGLAPI DllInitialize(void *hinst, FxU32 reason, void *reserved)
{
    static int said;
    if (!said) {
        said = 1;
        mgl_log("DllInitialize(%p, %u, %p) called: nothing to do", hinst, reason, reserved);
    }
    return TRUE;
}
