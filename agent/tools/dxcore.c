/*
 * dxcore - install the DirectX RUNTIME with no UI, and NEVER restart the box.
 *
 * GAMESYNC's DirectX prerequisite (agent 1.103.0, agent/shared/dxprereq.h)
 * runs this as the "run" line of Games-Library\_redist\DirectX61\redist.txt.
 * It lives in that redist's DIRECTX folder, beside DirectX 6.1's own
 * DXSETUP.EXE and DSETUP.DLL.
 *
 * WHY NOT DXSETUP.EXE ITSELF (measured in the Win98 SE build VM, 2026-12-15):
 * DXSETUP knows four command words. "/silent" is not one of them - it returned
 * -1 at once and installed nothing. Its only silent word, "unattendedcore",
 * calls DirectXSetupA(NULL, NULL, 0x40010000) - runtime only, no UI - and it
 * installed 6.1 in under 15 s; but when DirectSetup answers 1 (restart needed)
 * DXSETUP then calls ExitWindowsEx(EWX_REBOOT), and the VM began shutting
 * down in the middle of the sync. A GAMESYNC prerequisite must never restart a
 * box (fleet boxes PXE-boot first; a restart belongs to safe-reboot.py and the
 * operator). This program makes exactly DXSETUP's unattended call, with the
 * same DSETUP.DLL found the same way, and stops there.
 *
 * The callback answers DirectSetup's questions with no UI, by
 * dx_setup_answer() in agent/shared/dxprereq.h (tested by
 * tests/native/test_dxprereq.c), and logs every one with the answer given to
 * %TEMP%\DXCORE.LOG.
 *
 * EXIT CODE = DirectXSetupA's own answer: 0 installed, 1 installed and a
 * restart is needed (the agent reports dx_reboot_pending), negative = a
 * DSETUPERR_* (-1 bad Windows version, -12 cancelled by the callback ...).
 * Its own failures: 0xDC01 no DSETUP.DLL beside it, 0xDC02 that DLL has no
 * DirectXSetupA. The agent judges by the registry Version afterwards, not by
 * this code - the code only goes in its log.
 *
 * Build (mingw, no CRT, GUI subsystem so no console window opens on the box):
 *   i686-w64-mingw32-gcc -Wall -Wextra -Os -s -nostdlib -DWIN32_LEAN_AND_MEAN \
 *     -DWINVER=0x0400 -D_WIN32_WINNT=0x0400 -march=i586 -mtune=pentium3 \
 *     -fno-stack-protector -mwindows -o dxcore.exe dxcore.c \
 *     -Wl,-e,_dxcoreStartup -Wl,--no-insert-timestamp -lkernel32 -luser32
 * (no timestamp: the build is byte-reproducible, and
 * tests/python/test_dxprereq.py rebuilds it and compares with the committed exe)
 * It imports only KERNEL32 and USER32 (wsprintfA), both on every Windows 9x.
 */
#include <windows.h>
#include "../shared/dxprereq.h"

typedef INT  (WINAPI *DXSETUPA)(HWND, LPSTR, DWORD);
typedef DWORD (WINAPI *DXCB)(DWORD, DWORD, LPSTR, LPSTR, LPVOID);
typedef INT  (WINAPI *DXSETCB)(DXCB);

static HANDLE g_log = INVALID_HANDLE_VALUE;

static void logline(const char *s)
{
    DWORD w;
    if (g_log != INVALID_HANDLE_VALUE) {
        WriteFile(g_log, s, (DWORD)lstrlenA(s), &w, NULL);
        WriteFile(g_log, "\r\n", 2, &w, NULL);
    }
}

/* A message for one log line: no CR/LF, at most n-1 characters. */
static void flat(char *dst, const char *src, int n)
{
    int i = 0;
    if (src)
        for (; src[i] && i < n - 1; i++)
            dst[i] = (src[i] == '\r' || src[i] == '\n' || src[i] == '\t') ? ' ' : src[i];
    dst[i] = 0;
}

static DWORD WINAPI answer(DWORD reason, DWORD msgtype, LPSTR msg, LPSTR name, LPVOID info)
{
    char line[900], m[400], nm[200];
    int a = dx_setup_answer(reason, msgtype);
    (void)info;
    if (msgtype != 0) {          /* status lines are many and say nothing */
        flat(m, msg, sizeof(m));
        flat(nm, name, sizeof(nm));
        wsprintfA(line, "DXCORE: question reason=%lu type=0x%08lX -> answer %d: %s [%s]",
                  (unsigned long)reason, (unsigned long)msgtype, a, m, nm);
        logline(line);
    }
    return (DWORD)a;
}

void __cdecl dxcoreStartup(void)
{
    char dir[MAX_PATH], path[MAX_PATH + 16], line[600];
    HMODULE h;
    DXSETUPA setup;
    DXSETCB setcb;
    int i, r;

    if (GetTempPathA(sizeof(path) - 16, path)) {
        lstrcatA(path, "DXCORE.LOG");
        g_log = CreateFileA(path, GENERIC_WRITE, FILE_SHARE_READ, NULL,
                            OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
        if (g_log != INVALID_HANDLE_VALUE)
            SetFilePointer(g_log, 0, NULL, FILE_END);
    }

    /* DXSETUP's own order: its folder, then SetErrorMode, then DSETUP.DLL
     * beside the exe (DirectSetup finds the payload from where that DLL is). */
    GetModuleFileNameA(NULL, dir, sizeof(dir));
    for (i = lstrlenA(dir); i > 0 && dir[i - 1] != '\\'; i--)
        ;
    dir[i > 0 ? i - 1 : 0] = 0;
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOOPENFILEERRORBOX);
    lstrcpyA(path, dir);
    lstrcatA(path, "\\DSETUP.DLL");
    h = LoadLibraryA(path);
    if (!h) {
        wsprintfA(line, "DXCORE: FAILED - cannot load %s (error %lu)", path,
                  (unsigned long)GetLastError());
        logline(line);
        ExitProcess(0xDC01);
    }
    setup = (DXSETUPA)GetProcAddress(h, "DirectXSetupA");
    setcb = (DXSETCB)GetProcAddress(h, "DirectXSetupSetCallback");
    if (!setup) {
        wsprintfA(line, "DXCORE: FAILED - %s has no DirectXSetupA", path);
        logline(line);
        ExitProcess(0xDC02);
    }
    if (setcb)
        setcb(answer);
    wsprintfA(line, "DXCORE: DirectXSetupA(NULL, NULL, 0x%08lX) from %s%s",
              (unsigned long)DX_DSETUP_FLAGS_UNATTENDED_CORE, path,
              setcb ? "" : " - NO CALLBACK EXPORT, DirectSetup may show its own UI");
    logline(line);

    r = setup(NULL, NULL, DX_DSETUP_FLAGS_UNATTENDED_CORE);

    wsprintfA(line, "DXCORE: DirectXSetupA returned %d%s", r,
              r == 1 ? " - installed, takes effect at the next restart (NOT restarting)"
                     : r == 0 ? " - installed" : " - NOT installed (DSETUPERR)");
    logline(line);
    if (g_log != INVALID_HANDLE_VALUE)
        CloseHandle(g_log);
    ExitProcess((UINT)r);
}
