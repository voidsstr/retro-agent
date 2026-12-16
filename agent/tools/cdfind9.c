/*
 * cdfind9 - find the CD drive that holds a disc, by its volume label, for a
 * COMMAND.COM launcher on Windows 9x (staged as CDFIND9.EXE).
 *
 *   CDFIND9.EXE <label> <out.bat> [seconds]
 *
 * WHY (2026-12-16): the Voodoo 2 lane's disc titles mount their image with
 * DAEMON Tools 3.47, and four of them must then be told where it went:
 * Rollcage's registry Source and Forsaken's IP name the drive LETTER, and
 * Kingpin, Forsaken and Incoming play from the MCI cdaudio device, whose
 * "Default Drive" is a CD-drive INDEX. Those were the build VM's F: and unit 1
 * written into the launchers; DT takes whatever letter was free when it was
 * installed, so on .243 they were a guess. This asks Windows at launch time.
 * The decision (label compare, unit numbering, the .bat text) is
 * cdfindlogic.h, tested natively by tests/native/test_cdfind.c.
 *
 * It looks at every CD-ROM drive, A: to Z: (GetDriveTypeA), for up to
 * <seconds> (default 20, at most 120) - DT takes a few seconds to present a
 * fresh mount, so the launchers' fixed 5-second wait is no longer a guess
 * either - and on a match writes <out.bat>:
 *     set CDDRV=F
 *     set CDUNIT=01
 * CDDRV is the letter; CDUNIT the drive's position among the CD-ROM drives in
 * letter order, as two hex digits (00 = the first) - the MCI cdaudio unit,
 * ready for a REGEDIT4 hex: value. With no match it writes NOTHING (and deletes
 * a stale <out.bat>), so the launcher's own defaults stand and it says so.
 * Every run appends one line - what it found, every CD drive's label - to
 * C:\RETRO_AGENT\CDFIND.TXT. Exit code 0 found, 1 not found, 2 usage; COMMAND.COM
 * on 9x does not hand a Windows program's code to errorlevel, so the .bat is
 * the answer.
 *
 * SetErrorMode(SEM_FAILCRITICALERRORS) first: reading an EMPTY drive must
 * fail quietly, not raise "There is no disk in the drive". A launcher that
 * scanned with `if exist X:\file` would meet DOS's critical-error handler on
 * an empty drive instead - which is why this is a program, not a batch loop.
 *
 * Build (mingw, no CRT, GUI subsystem so no console window opens; the
 * launchers run it with start /w, which waits for a Windows program):
 *   i686-w64-mingw32-gcc -Wall -Wextra -Os -s -nostdlib -DWIN32_LEAN_AND_MEAN \
 *     -DWINVER=0x0400 -D_WIN32_WINNT=0x0400 -march=i586 -mtune=pentium3 \
 *     -fno-stack-protector -mwindows -o cdfind9.exe cdfind9.c \
 *     -Wl,-e,_cdfindStartup -Wl,--no-insert-timestamp -lkernel32 -luser32
 * (no timestamp: the build is byte-reproducible, and
 * tests/python/test_cdfind9.py rebuilds it and compares with the committed exe)
 * It imports only KERNEL32 and USER32 (wsprintfA), both on every Windows 9x.
 */
#include <windows.h>
#include "cdfindlogic.h"

#define CDF_LOG "C:\\RETRO_AGENT\\CDFIND.TXT"
#define CDF_DEFAULT_SECS 20
#define CDF_MAX_SECS 120

/* Static, not on the stack: a frame over 4 KB makes gcc call __chkstk_ms, and
 * there is no CRT to provide it. One run, no threads. */
static char g_want[64];
static char g_out[MAX_PATH];
static char g_secs[16];
static char g_labels[26][64];
static cdf_drive g_drives[26];
static char g_seen[26 * 72];
static char g_line[2400];
static char g_bat[64];

/* The next argument of a Windows command line, quotes stripped; 0 at the end. */
static const char *next_arg(const char *p, char *out, int cch)
{
    int n = 0;
    while (*p == ' ' || *p == '\t')
        p++;
    if (!*p)
        return 0;
    if (*p == '"') {
        p++;
        while (*p && *p != '"') {
            if (n < cch - 1)
                out[n++] = *p;
            p++;
        }
        if (*p == '"')
            p++;
    } else {
        while (*p && *p != ' ' && *p != '\t') {
            if (n < cch - 1)
                out[n++] = *p;
            p++;
        }
    }
    out[n] = 0;
    return p;
}

static void log_line(const char *s)
{
    DWORD n;
    HANDLE h = CreateFileA(CDF_LOG, GENERIC_WRITE, FILE_SHARE_READ, NULL, OPEN_ALWAYS,
                           FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE)
        return;                    /* no C:\RETRO_AGENT: the .bat is still the answer */
    SetFilePointer(h, 0, NULL, FILE_END);
    WriteFile(h, s, (DWORD)lstrlenA(s), &n, NULL);
    WriteFile(h, "\r\n", 2, &n, NULL);
    CloseHandle(h);
}

/* One pass over A: to Z:. Fills g_drives with the CD-ROM drives only (in
 * letter order) and g_seen with "E: no disc, F: FORSAKEN"; returns the count. */
static int scan(void)
{
    DWORD mask = GetLogicalDrives();
    char root[4];
    int i, n = 0, used = 0;
    g_seen[0] = 0;
    root[1] = ':';
    root[2] = '\\';
    root[3] = 0;
    for (i = 0; i < 26; i++) {
        if (!(mask & (1UL << i)))
            continue;
        root[0] = (char)('A' + i);
        if (GetDriveTypeA(root) != DRIVE_CDROM)
            continue;
        g_drives[n].letter = root[0];
        g_drives[n].is_cdrom = 1;
        g_labels[n][0] = 0;
        if (GetVolumeInformationA(root, g_labels[n], sizeof(g_labels[n]), NULL, NULL,
                                  NULL, NULL, 0))
            g_drives[n].label = g_labels[n];
        else
            g_drives[n].label = 0;
        if (used < (int)sizeof(g_seen) - 72)
            used += wsprintfA(g_seen + used, "%s%c: %s", used ? ", " : "", root[0],
                              g_drives[n].label ? (g_labels[n][0] ? g_labels[n]
                                                                   : "(no label)")
                                                : "no disc");
        n++;
    }
    if (!n)
        lstrcpyA(g_seen, "no CD drive at all");
    return n;
}

void __cdecl cdfindStartup(void)
{
    const char *p = GetCommandLineA();
    int secs = CDF_DEFAULT_SECS, i, n, hit = -1, unit = -1, len;
    DWORD t0, waited = 0, w;
    HANDLE h;

    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOOPENFILEERRORBOX | SEM_NOGPFAULTERRORBOX);
    p = next_arg(p, g_line, sizeof(g_line));         /* this program's own name */
    if (p)
        p = next_arg(p, g_want, sizeof(g_want));
    if (p)
        p = next_arg(p, g_out, sizeof(g_out));
    if (!p || !g_want[0] || !g_out[0]) {
        log_line("CDFIND9: usage: CDFIND9.EXE <label> <out.bat> [seconds]");
        ExitProcess(2);
    }
    if (next_arg(p, g_secs, sizeof(g_secs)) && g_secs[0]) {
        secs = 0;
        for (i = 0; g_secs[i] >= '0' && g_secs[i] <= '9' && i < 6; i++)
            secs = secs * 10 + (g_secs[i] - '0');
        if (secs < 1)
            secs = 1;
        if (secs > CDF_MAX_SECS)
            secs = CDF_MAX_SECS;
    }
    DeleteFileA(g_out);                     /* a stale answer must never be CALLed */

    t0 = GetTickCount();
    for (;;) {
        n = scan();
        hit = cdf_pick(g_drives, n, g_want, &unit);
        waited = GetTickCount() - t0;
        if (hit >= 0 || waited >= (DWORD)secs * 1000UL)
            break;
        Sleep(500);
    }

    if (hit < 0) {
        wsprintfA(g_line, "CDFIND9 %s: NOT FOUND after %lu s - %s", g_want,
                  (unsigned long)(waited / 1000UL), g_seen);
        log_line(g_line);
        ExitProcess(1);
    }
    len = cdf_bat(g_bat, sizeof(g_bat), g_drives[hit].letter, unit);
    h = CreateFileA(g_out, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (len < 0 || h == INVALID_HANDLE_VALUE
        || !WriteFile(h, g_bat, (DWORD)len, &w, NULL) || w != (DWORD)len) {
        if (h != INVALID_HANDLE_VALUE)
            CloseHandle(h);
        DeleteFileA(g_out);
        wsprintfA(g_line, "CDFIND9 %s: found on %c: (unit %d) but could NOT write %s",
                  g_want, g_drives[hit].letter, unit, g_out);
        log_line(g_line);
        ExitProcess(1);
    }
    CloseHandle(h);
    wsprintfA(g_line, "CDFIND9 %s: %c: CD unit %02X after %lu s - %s", g_want,
              g_drives[hit].letter, unit, (unsigned long)(waited / 1000UL), g_seen);
    log_line(g_line);
    ExitProcess(0);
}
