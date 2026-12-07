/*
 * ddg_fwd.c - the system ddraw.dll's other thirteen exports, forwarded to it.
 *
 * In a game's process the name "ddraw.dll" means THIS DLL, for every module
 * that imports it - including the Direct3D runtimes, which import ddraw.dll's
 * internal entry points (XP SP3, read from the binaries on .124):
 *   d3dim.dll     AcquireDDThreadLock ReleaseDDThreadLock D3DParseUnknownCommand
 *                 DDInternalLock DDInternalUnlock
 *   d3dim700.dll  the same five + CompleteCreateSysmemSurface
 * With only the nine public exports, neither runtime could load. In translator
 * mode nothing asks for them, but with the translator OFF (ddglide.ini
 * enable=0) the game got the real DirectDraw and no Direct3D under it: System
 * Shock 2 stopped at "Your video card is not compatible with System Shock 2"
 * (.124, 2026-12-07, evidence/run8_movie) - the documented off switch did not
 * work. So every export of the system's ddraw.dll is exported here too, under
 * the same name and ordinal.
 *
 * Each thunk jumps to the real export with the stack exactly as the caller
 * built it, so no calling convention or argument count has to be known. The
 * address is looked up at the first call (never in DllMain).
 */
#include "ddg.h"

#define DDG_FWD_LIST(X) \
    X(0, AcquireDDThreadLock) \
    X(1, CheckFullscreen) \
    X(2, CompleteCreateSysmemSurface) \
    X(3, D3DParseUnknownCommand) \
    X(4, DDGetAttachedSurfaceLcl) \
    X(5, DDInternalLock) \
    X(6, DDInternalUnlock) \
    X(7, DSoundHelp) \
    X(8, GetDDSurfaceLocal) \
    X(9, GetOLEThunkData) \
    X(10, GetSurfaceFromDC) \
    X(11, RegisterSpecialCase) \
    X(12, ReleaseDDThreadLock)

#define DDG_FWD_N 13

#define FWD_NAME(i, name) #name,
static const char *const fwd_name[DDG_FWD_N] = { DDG_FWD_LIST(FWD_NAME) };

FARPROC ddg_fwd_proc[DDG_FWD_N];

/* Only reachable if the system's own ddraw.dll cannot be loaded or lacks the
 * export - a process that cannot load the system ddraw has no DirectDraw at
 * all. Exact for the no-argument entry points (the thread locks). */
static HRESULT ddg_fwd_missing(void)
{
    return DDERR_GENERIC;
}

/* called by a thunk on its first use: the real export's address */
FARPROC __cdecl ddg_fwd_resolve(unsigned i)
{
    HMODULE m = ddg_real_ddraw();
    FARPROC p = NULL;
    if (i < DDG_FWD_N) {
        p = m ? GetProcAddress(m, fwd_name[i]) : NULL;
        ddg_log("forward %s -> real ddraw %p%s", fwd_name[i], (void *)p,
                p ? "" : "  MISSING: the call fails with DDERR_GENERIC");
    }
    if (!p)
        p = (FARPROC)ddg_fwd_missing;
    if (i < DDG_FWD_N)
        ddg_fwd_proc[i] = p;
    return p;
}

/* the thunks: jmp through the resolved address; ecx/edx are free in every
 * Win32 calling convention these use (cdecl/stdcall), eax carries the target */
#define FWD_THUNK(i, name)                                       \
    __asm__(".text\n"                                            \
            "\t.globl _ddg_fwd_" #name "\n"                      \
            "\t.def _ddg_fwd_" #name "; .scl 2; .type 32; .endef\n" \
            "_ddg_fwd_" #name ":\n"                              \
            "\tmovl _ddg_fwd_proc+" #i "*4, %eax\n"              \
            "\ttestl %eax, %eax\n"                               \
            "\tjnz 1f\n"                                         \
            "\tpushl $" #i "\n"                                  \
            "\tcall _ddg_fwd_resolve\n"                          \
            "\taddl $4, %esp\n"                                  \
            "1:\tjmp *%eax\n");
DDG_FWD_LIST(FWD_THUNK)
