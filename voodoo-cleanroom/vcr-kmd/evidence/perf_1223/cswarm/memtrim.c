/*
 * memtrim.c - empty the working set of every process it may, ONCE (cswarm step, .124, clean-room lane,
 * 2026-12-23).
 *
 * Why. One candidate for Counter-Strike's slow runs on .124 (255 MB) is memory pressure: other
 * processes' working sets leaving the game too little. The step runs this once, between two blocks of
 * Counter-Strike runs, and reads the memory counters right before and after it. What it gives is the
 * runs after it set against the runs before it - and those runs may still be climbing by themselves
 * (the climb after a reboot or a swap is what is being measured), with no no-op control at the same
 * point. So a change after the trim is a number to set beside that trend, not a verdict on its own
 * (README.md, "The trim"). It also says nothing about the file cache: emptying working sets does not
 * shrink the system cache, and the cache's pages are not process working sets.
 *
 * What it does. EmptyWorkingSet (psapi.dll, resolved with GetProcAddress; when absent,
 * SetProcessWorkingSetSize(h, -1, -1), its documented equivalent) on every process it can open with
 * PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA. That takes the pages out of the working sets: CLEAN
 * pages go to the standby list and count as available at once; MODIFIED (dirty) pages go to the
 * modified list and count as available only after the modified page writer has written them to the
 * pagefile (the page-write counters across the trim show how much that was). A page touched again comes
 * back as a soft (transition) fault while it is still on either list. Nothing is freed by force and
 * nothing is allocated - the chosen alternative to allocating and touching a large block, which would
 * also push the box towards low memory with the agent on it and evict the file cache.
 *
 * What it never touches:
 *   - a game: if ANY process named in GAMES runs, it refuses before touching anything (exit 3), and
 *     the loop skips those names as well;
 *   - retro_agent.exe (the agent serving the step) and csrss.exe (the host of the agent's console):
 *     emptying either is harmless to Windows but could slow the agent's next answers - skipped;
 *   - the System and Idle processes (pid 4 and 0), and itself.
 * SeDebugPrivilege is enabled in its OWN token only (advapi32, resolved with GetProcAddress), so the
 * service processes can be opened too; whether that worked is printed (debugpriv=).
 *
 * Usage: memtrim.exe trim     empty the working sets, one line per process, then the summary line
 *        memtrim.exe list     the same walk, nothing emptied (opened read-only, for the working sets)
 * Last line: "memtrim v1 mode=... refused=0|1 ..." Exit 0 done, 3 refused (a game runs), 2 usage,
 * 4 no process snapshot. Pure Win32 + the CRT; imports from kernel32.dll and msvcrt.dll only.
 * Build (build.sh, README.md): i686-w64-mingw32-gcc -O2 -march=pentium3 -mtune=pentium4 -Wall -Wextra
 *   -o memtrim.exe memtrim.c -s -Wl,--no-insert-timestamp   (mingw's default PE subsystem 4.0 loads on XP;
 *   no SSE2 anywhere, XP SP3 imports only: exechk.py)
 */
#include <windows.h>
#include <tlhelp32.h>
#include <psapi.h>
#include <stdio.h>
#include <string.h>
#include <inttypes.h>   /* PRIu64 is "llu" here: mingw-w64 defaults __USE_MINGW_ANSI_STDIO to 1, so printf
                           is mingw's own, linked in - it formats %llu itself and writes through
                           msvcrt's fputc/vfprintf; XP msvcrt.dll's printf never sees a %ll */

#define MEMTRIM_VERSION 1

/* games_gone.py's GAMES (the images the bench starts that load the ICD), lower case */
static const char *const GAMES[] = {
    "doom3.exe", "quake3.exe", "quake2.exe", "ioquake3.x86.exe", "hl.exe", "unrealtournament.exe",
    "wolfmp.exe", "wolfsp.exe", "doom3_v5.exe", "serioussam.exe", NULL
};
/* never emptied (see the header) */
static const char *const SKIP[] = {
    "retro_agent.exe", "csrss.exe", "system", "[system process]", NULL
};

typedef BOOL (WINAPI *EmptyWorkingSet_t)(HANDLE);
typedef BOOL (WINAPI *GetProcessMemoryInfo_t)(HANDLE, PPROCESS_MEMORY_COUNTERS, DWORD);
typedef BOOL (WINAPI *OpenProcessToken_t)(HANDLE, DWORD, PHANDLE);
typedef BOOL (WINAPI *LookupPrivilegeValueA_t)(LPCSTR, LPCSTR, PLUID);
typedef BOOL (WINAPI *AdjustTokenPrivileges_t)(HANDLE, BOOL, PTOKEN_PRIVILEGES, DWORD, PTOKEN_PRIVILEGES, PDWORD);

static int in_list(const char *name, const char *const *list)
{
    int i;
    for (i = 0; list[i]; i++)
        if (lstrcmpiA(name, list[i]) == 0)
            return 1;
    return 0;
}

/* SeDebugPrivilege in this process's own token; 1 when it is now enabled */
static int enable_debug_privilege(void)
{
    HMODULE adv = LoadLibraryA("advapi32.dll");
    OpenProcessToken_t opt;
    LookupPrivilegeValueA_t lpv;
    AdjustTokenPrivileges_t atp;
    HANDLE tok = NULL;
    TOKEN_PRIVILEGES tp;
    int ok = 0;

    if (!adv)
        return 0;
    opt = (OpenProcessToken_t)(void *)GetProcAddress(adv, "OpenProcessToken");
    lpv = (LookupPrivilegeValueA_t)(void *)GetProcAddress(adv, "LookupPrivilegeValueA");
    atp = (AdjustTokenPrivileges_t)(void *)GetProcAddress(adv, "AdjustTokenPrivileges");
    if (opt && lpv && atp && opt(GetCurrentProcess(), TOKEN_ADJUST_PRIVILEGES | TOKEN_QUERY, &tok)) {
        memset(&tp, 0, sizeof(tp));
        tp.PrivilegeCount = 1;
        tp.Privileges[0].Attributes = SE_PRIVILEGE_ENABLED;
        if (lpv(NULL, "SeDebugPrivilege", &tp.Privileges[0].Luid)
            && atp(tok, FALSE, &tp, sizeof(tp), NULL, NULL)
            && GetLastError() == ERROR_SUCCESS)
            ok = 1;
        CloseHandle(tok);
    }
    return ok;
}

static unsigned long ws_kb(HANDLE h, GetProcessMemoryInfo_t gpmi, int *known)
{
    PROCESS_MEMORY_COUNTERS pmc;
    *known = 0;
    if (!gpmi || !h)
        return 0;
    memset(&pmc, 0, sizeof(pmc));
    pmc.cb = sizeof(pmc);
    if (!gpmi(h, &pmc, sizeof(pmc)))
        return 0;
    *known = 1;
    return (unsigned long)(pmc.WorkingSetSize / 1024);
}

int main(int argc, char **argv)
{
    int trim;
    HANDLE snap;
    PROCESSENTRY32 pe;
    HMODULE psapi;
    EmptyWorkingSet_t ews = NULL;
    GetProcessMemoryInfo_t gpmi = NULL;
    DWORD self = GetCurrentProcessId();
    int debugpriv;
    unsigned procs = 0, trimmed = 0, failed = 0, unopened = 0, skipped = 0, listed = 0;
    unsigned long long before_kb = 0, after_kb = 0;
    char game[MAX_PATH] = "";
    DWORD game_pid = 0;

    if (argc != 2 || (strcmp(argv[1], "trim") != 0 && strcmp(argv[1], "list") != 0)) {
        printf("memtrim v%d usage: memtrim.exe trim|list\n", MEMTRIM_VERSION);
        return 2;
    }
    trim = strcmp(argv[1], "trim") == 0;

    /* 1. a game running? then nothing is touched at all */
    snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snap == INVALID_HANDLE_VALUE) {
        printf("memtrim v%d mode=%s refused=1 why=no-process-snapshot err=%lu\n", MEMTRIM_VERSION, argv[1],
               GetLastError());
        return 4;
    }
    pe.dwSize = sizeof(pe);
    if (Process32First(snap, &pe)) {
        do {
            if (in_list(pe.szExeFile, GAMES) && !game[0]) {
                lstrcpynA(game, pe.szExeFile, sizeof(game));
                game_pid = pe.th32ProcessID;
            }
        } while (Process32Next(snap, &pe));
    }
    CloseHandle(snap);
    if (game[0]) {
        printf("memtrim v%d mode=%s refused=1 why=game-running game=%s pid=%lu\n", MEMTRIM_VERSION, argv[1],
               game, (unsigned long)game_pid);
        return 3;
    }

    /* 2. the tools */
    psapi = LoadLibraryA("psapi.dll");
    if (psapi) {
        ews = (EmptyWorkingSet_t)(void *)GetProcAddress(psapi, "EmptyWorkingSet");
        gpmi = (GetProcessMemoryInfo_t)(void *)GetProcAddress(psapi, "GetProcessMemoryInfo");
    }
    debugpriv = trim ? enable_debug_privilege() : 0;

    /* 3. the walk, on a fresh snapshot */
    snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snap == INVALID_HANDLE_VALUE) {
        printf("memtrim v%d mode=%s refused=1 why=no-process-snapshot err=%lu\n", MEMTRIM_VERSION, argv[1],
               GetLastError());
        return 4;
    }
    pe.dwSize = sizeof(pe);
    if (Process32First(snap, &pe)) {
        do {
            DWORD pid = pe.th32ProcessID;
            HANDLE h;
            int k0 = 0, k1 = 0;
            unsigned long w0, w1;
            procs++;
            if (pid == 0 || pid == 4 || pid == self || in_list(pe.szExeFile, SKIP) || in_list(pe.szExeFile, GAMES)) {
                skipped++;
                printf("  pid=%lu name=%s result=skipped\n", (unsigned long)pid, pe.szExeFile);
                continue;
            }
            if (trim) {
                h = OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA | PROCESS_VM_READ, FALSE, pid);
                if (!h)
                    h = OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_SET_QUOTA, FALSE, pid);
            } else {
                h = OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, FALSE, pid);
            }
            if (!h) {
                unopened++;
                printf("  pid=%lu name=%s result=unopened:%lu\n", (unsigned long)pid, pe.szExeFile, GetLastError());
                continue;
            }
            w0 = ws_kb(h, gpmi, &k0);
            if (!trim) {
                listed++;
                if (k0)
                    before_kb += w0;
                printf("  pid=%lu name=%s ws_kb=%s%lu result=listed\n", (unsigned long)pid, pe.szExeFile,
                       k0 ? "" : "?", w0);
                CloseHandle(h);
                continue;
            }
            if (ews ? ews(h) : SetProcessWorkingSetSize(h, (SIZE_T)-1, (SIZE_T)-1)) {
                trimmed++;
                w1 = ws_kb(h, gpmi, &k1);
                if (k0 && k1) {
                    before_kb += w0;
                    after_kb += w1;
                }
                printf("  pid=%lu name=%s ws_kb=%s%lu->%s%lu result=trimmed\n", (unsigned long)pid, pe.szExeFile,
                       k0 ? "" : "?", w0, k1 ? "" : "?", w1);
            } else {
                failed++;
                printf("  pid=%lu name=%s ws_kb=%s%lu result=failed:%lu\n", (unsigned long)pid, pe.szExeFile,
                       k0 ? "" : "?", w0, GetLastError());
            }
            CloseHandle(h);
        } while (Process32Next(snap, &pe));
    }
    CloseHandle(snap);

    printf("memtrim v%d mode=%s refused=0 how=%s debugpriv=%d procs=%u trimmed=%u failed=%u unopened=%u "
           "skipped=%u listed=%u ws_before_kb=%" PRIu64 " ws_after_kb=%" PRIu64 "\n",
           MEMTRIM_VERSION, argv[1], ews ? "EmptyWorkingSet" : "SetProcessWorkingSetSize", debugpriv, procs,
           trimmed, failed, unopened, skipped, listed, (uint64_t)before_kb, (uint64_t)after_kb);
    fflush(stdout);
    return 0;
}
