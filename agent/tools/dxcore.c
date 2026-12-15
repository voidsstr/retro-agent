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
 * NEVER FROM A NETWORK PATH (DXCORE 2). GAMESYNC starts this from the share
 * (\\192.168.1.122\files\...\_redist\<name>\DIRECTX), and DirectX 7's
 * DirectSetup cannot install from a UNC path: DXCORE crashed in the redist's
 * SETUPAPI.DLL and DX7's own DXSETUP /silent returned at once (Win98 SE build
 * VM, 2026-12-15), while the same files from C:\DX7L installed in ~50 s, there
 * and on .243. So when its folder is not on a fixed disk this program copies
 * the folder to %TEMP%\DXCORE.TMP\<the folder's own name, DIRECTX> (DirectX
 * 6.1 finds its files only under a folder of that name), runs the copy as
 * "DXCORE.EXE /local" from inside it, waits, deletes the copy and exits with
 * the child's code - the proven configuration, every time. The decision is dx_needs_local_copy() and
 * dx_cmdline_has_local() in agent/shared/dxprereq.h (tested natively).
 * WHAT it copies is DIRECTX\DXCORE.LST, the folder's list written on the host
 * (scripts/fleet/dxmanifest.py), never a listing of the share: Win98's client
 * drops long SMB reads from this NAS (error 55), and a listing open at that
 * moment just ends - the second rehearsal copied 771 of 1,469 files and called
 * it whole. Reads are resumed; the list's end line proves the copy complete.
 *
 * EXIT CODE = DirectXSetupA's own answer: 0 installed, 1 installed and a
 * restart is needed (the agent reports dx_reboot_pending), negative = a
 * DSETUPERR_* (-1 bad Windows version, -12 cancelled by the callback ...).
 * Its own failures: 0xDC01 no DSETUP.DLL beside it, 0xDC02 that DLL has no
 * DirectXSetupA, 0xDC03 the local copy failed (no or a bad DXCORE.LST, a file
 * that would not copy or came out a different size - three attempts), 0xDC04
 * the local copy could not be started. The
 * agent judges by the registry Version afterwards, not by this code - the
 * code only goes in its log.
 *
 * Build (mingw, no CRT, GUI subsystem so no console window opens on the box):
 *   i686-w64-mingw32-gcc -Wall -Wextra -Os -s -nostdlib -DWIN32_LEAN_AND_MEAN \
 *     -DWINVER=0x0400 -D_WIN32_WINNT=0x0400 -march=i586 -mtune=pentium3 \
 *     -fno-stack-protector -mwindows -o dxcore.exe dxcore.c \
 *     -Wl,-e,_dxcoreStartup -Wl,--no-insert-timestamp -lkernel32 -luser32
 * (no timestamp: the build is byte-reproducible, and
 * tests/python/test_dxprereq.py rebuilds it and compares with the committed exe)
 * It imports only KERNEL32 and USER32 (wsprintfA), both on every Windows 9x
 * (tests/python/test_dxprereq.py checks every import against Windows 95's).
 */
#include <windows.h>
#include "../shared/dxprereq.h"

typedef INT  (WINAPI *DXSETUPA)(HWND, LPSTR, DWORD);
typedef DWORD (WINAPI *DXCB)(DWORD, DWORD, LPSTR, LPSTR, LPVOID);
typedef INT  (WINAPI *DXSETCB)(DXCB);

static HANDLE g_log = INVALID_HANDLE_VALUE;
static char   g_logpath[MAX_PATH + 16];

/* The log is closed while the local copy runs: the child appends to it too. */
static void log_open(void)
{
    if (g_log != INVALID_HANDLE_VALUE || !g_logpath[0])
        return;
    g_log = CreateFileA(g_logpath, GENERIC_WRITE, FILE_SHARE_READ, NULL,
                        OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (g_log != INVALID_HANDLE_VALUE)
        SetFilePointer(g_log, 0, NULL, FILE_END);
}

static void log_close(void)
{
    if (g_log != INVALID_HANDLE_VALUE)
        CloseHandle(g_log);
    g_log = INVALID_HANDLE_VALUE;
}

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

/* volatile, so the compiler cannot turn it into a memset call: no CRT here. */
static void zmem(void *p, unsigned n)
{
    volatile char *c = (volatile char *)p;
    while (n--)
        *c++ = 0;
}

/* Each helper below keeps its own frame under 4 KB (noinline): a bigger frame
 * makes gcc call __chkstk_ms, and there is no CRT to provide it. */
#define DXC_NOINLINE __attribute__((noinline))

/* DirectX 6.1's DIRECTX folder holds DRIVERS\<language>\ (1,354 files, two
 * levels below it); DirectX 7's is flat. The copy keeps the layout exactly -
 * the configuration the 6.1 proof ran in. wipe_tree goes this deep. */

static char g_msg[1100];   /* one message at a time (no threads); wsprintfA writes <= 1025 */

static int is_dots(const char *n)
{
    return n[0] == '.' && (n[1] == 0 || (n[1] == '.' && n[2] == 0));
}

/* a + "\\" + b into out (MAX_PATH + 16 bytes); 0 when it would not fit */
static int join(char *out, const char *a, const char *b)
{
    if (lstrlenA(a) + 1 + lstrlenA(b) >= MAX_PATH)
        return 0;
    lstrcpyA(out, a);
    lstrcatA(out, "\\");
    lstrcatA(out, b);
    return 1;
}

/* Delete everything under dir, then dir. Returns how many entries could not go.
 * Only ever called on %TEMP%\DXCORE.TMP, the folder this program made. */
static DXC_NOINLINE int wipe_tree(const char *dir, int depth)
{
    WIN32_FIND_DATAA fd;
    HANDLE f;
    char pat[MAX_PATH + 16], p[MAX_PATH + 16];
    int left = 0;

    if (!join(pat, dir, "*"))
        return 1;
    f = FindFirstFileA(pat, &fd);
    if (f != INVALID_HANDLE_VALUE) {
        do {
            if (is_dots(fd.cFileName))
                continue;
            if (!join(p, dir, fd.cFileName)) {
                left++;
                continue;
            }
            if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) {
                if (depth > 0)
                    left += wipe_tree(p, depth - 1);
                else
                    left++;
                continue;
            }
            SetFileAttributesA(p, FILE_ATTRIBUTE_NORMAL);
            if (!DeleteFileA(p))
                left++;
        } while (FindNextFileA(f, &fd));
        FindClose(f);
    }
    if (!RemoveDirectoryA(dir))
        left++;
    return left;
}

/* A failed network read is not the end of a file. Win98's network client drops
 * long SMB reads from this NAS with error 55 ("the specified network resource
 * is no longer available"): on .243 in every GAMESYNC run (2026-09-24, which
 * is why gs_copy_file resumes), and here in the build VM in the middle of
 * DirectX 6.1's tree (2026-12-15, ES1688.VXD - the first DXCORE 2 rehearsal
 * failed on it). So each file is copied in chunks; a failed open, seek or read
 * reopens the source after 3 s and resumes at the byte reached, up to
 * DXC_RETRIES times per file. A failed WRITE (the local disk) is not retried. */
#define DXC_CHUNK    (32 * 1024)
#define DXC_RETRIES  6
static char g_buf[DXC_CHUNK];

static DXC_NOINLINE int copy_file_resume(const char *s, const char *d,
                                         const WIN32_FIND_DATAA *src)
{
    HANDLE hs = INVALID_HANDLE_VALUE, hd;
    DWORD done = 0, rd, wr, err;
    int tries = 0;

    hd = CreateFileA(d, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (hd == INVALID_HANDLE_VALUE)
        return 0;
    for (;;) {
        if (hs == INVALID_HANDLE_VALUE) {
            hs = CreateFileA(s, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING,
                             FILE_ATTRIBUTE_NORMAL, NULL);
            if (hs == INVALID_HANDLE_VALUE)
                goto failed_read;
            if (done && SetFilePointer(hs, (LONG)done, NULL, FILE_BEGIN) != done)
                goto failed_read;
        }
        if (!ReadFile(hs, g_buf, sizeof(g_buf), &rd, NULL))
            goto failed_read;
        if (rd == 0) {
            if (done >= src->nFileSizeLow)
                break;                              /* the end of the file */
            SetLastError(ERROR_HANDLE_EOF);         /* short: the link lied */
            goto failed_read;
        }
        if (!WriteFile(hd, g_buf, rd, &wr, NULL) || wr != rd) {
            err = GetLastError();
            CloseHandle(hs);
            CloseHandle(hd);
            SetLastError(err ? err : ERROR_WRITE_FAULT);
            return 0;
        }
        done += rd;
        continue;
failed_read:
        err = GetLastError();
        if (hs != INVALID_HANDLE_VALUE)
            CloseHandle(hs);
        hs = INVALID_HANDLE_VALUE;
        if (++tries > DXC_RETRIES) {
            CloseHandle(hd);
            SetLastError(err);
            return 0;
        }
        wsprintfA(g_msg, "DXCORE: read of %s failed (error %lu) at %lu of %lu bytes - "
                  "reopening and resuming (retry %d/%d)", s, (unsigned long)err,
                  (unsigned long)done, (unsigned long)src->nFileSizeLow, tries, DXC_RETRIES);
        logline(g_msg);
        Sleep(3000);
    }
    CloseHandle(hs);
    /* as CopyFile does: the source's write time (DirectSetup compares versions,
     * but nothing here should look newer or older than what was shipped) */
    SetFileTime(hd, NULL, NULL, &src->ftLastWriteTime);
    CloseHandle(hd);
    return 1;
}

/* FindFirstFile on the share, retried like a read: the listing is the first
 * thing a dropped session breaks. A folder or file that is not there is not
 * retried. */
static DXC_NOINLINE HANDLE find_first_retry(const char *pat, WIN32_FIND_DATAA *fd)
{
    HANDLE f;
    DWORD err;
    int tries = 0;

    for (;;) {
        f = FindFirstFileA(pat, fd);
        if (f != INVALID_HANDLE_VALUE)
            return f;
        err = GetLastError();
        if (err == ERROR_FILE_NOT_FOUND || err == ERROR_PATH_NOT_FOUND ||
            ++tries > DXC_RETRIES) {
            SetLastError(err);
            return f;
        }
        Sleep(3000);
    }
}

/* DXCORE.LST into g_lst (NUL-terminated), retried like a read. Returns its
 * length, -1 when there is none, -2 when it cannot be read (logged). Whether
 * it is WHOLE is decided by its end line (dx_lst_line), not by this read. */
#define DXC_LIST_MAX (256 * 1024)
static char g_lst[DXC_LIST_MAX + 1];

static DXC_NOINLINE int read_list(const char *path)
{
    HANDLE h;
    DWORD rd, len, err;
    int tries = 0;

    for (;;) {
        h = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING,
                        FILE_ATTRIBUTE_NORMAL, NULL);
        if (h == INVALID_HANDLE_VALUE) {
            err = GetLastError();
            if (err == ERROR_FILE_NOT_FOUND || err == ERROR_PATH_NOT_FOUND)
                return -1;
        } else {
            len = 0;
            for (;;) {
                if (!ReadFile(h, g_lst + len, DXC_LIST_MAX - len, &rd, NULL)) {
                    err = GetLastError();
                    break;
                }
                if (rd == 0) {
                    CloseHandle(h);
                    g_lst[len] = 0;
                    return (int)len;
                }
                len += rd;
                if (len >= DXC_LIST_MAX) {
                    CloseHandle(h);
                    wsprintfA(g_msg, "DXCORE: FAILED - %s is over %d bytes", path, DXC_LIST_MAX);
                    logline(g_msg);
                    return -2;
                }
            }
            CloseHandle(h);
        }
        if (++tries > DXC_RETRIES) {
            wsprintfA(g_msg, "DXCORE: FAILED - cannot read %s (error %lu)", path,
                      (unsigned long)err);
            logline(g_msg);
            return -2;
        }
        Sleep(3000);
    }
}

/* every folder on the way to d, below its first `keep` characters */
static void make_parents(char *d, int keep)
{
    int i;

    for (i = keep + 1; d[i]; i++) {
        if (d[i] != '\\')
            continue;
        d[i] = 0;
        CreateDirectoryA(d, NULL);              /* exists already: fine */
        d[i] = '\\';
    }
}

/* Copy exactly what g_lst lists from src to dst (which exists). Each file is
 * looked up on the share first - the manifest's size must be the share's (a
 * stale manifest says so) - copied with resume, and read back locally; the
 * end line's count and total must match what was copied. Returns the number
 * of files, or -1 (logged). The parse writes into g_lst. */
static DXC_NOINLINE int copy_listed(const char *src, const char *dst, DWORD *bytes)
{
    WIN32_FIND_DATAA fd, fd2;
    HANDLE g;
    char s[MAX_PATH + 16], d[MAX_PATH + 16], *p = g_lst, *line, *path = NULL;
    unsigned long a = 0, b = 0;
    int n = 0, kind, keep = lstrlenA(dst);

    while (*p) {
        line = p;
        while (*p && *p != '\n')
            p++;
        if (*p)
            *p++ = 0;
        kind = dx_lst_line(line, &a, &b, &path);
        if (kind == 0)
            continue;
        if (kind < 0) {
            wsprintfA(g_msg, "DXCORE: FAILED - DXCORE.LST line not understood: %.200s", line);
            logline(g_msg);
            return -1;
        }
        if (kind == 2) {
            if (a != (unsigned long)n || b != (unsigned long)*bytes) {
                wsprintfA(g_msg, "DXCORE: FAILED - DXCORE.LST ends with %lu file(s), %lu "
                          "bytes, but %d file(s), %lu bytes were copied", a, b, n,
                          (unsigned long)*bytes);
                logline(g_msg);
                return -1;
            }
            return n;
        }
        if (!join(s, src, path) || !join(d, dst, path)) {
            wsprintfA(g_msg, "DXCORE: FAILED - path too long: %s\\%s", src, path);
            logline(g_msg);
            return -1;
        }
        g = find_first_retry(s, &fd);
        if (g == INVALID_HANDLE_VALUE) {
            wsprintfA(g_msg, "DXCORE: FAILED - %s is listed but cannot be found (error %lu)",
                      s, (unsigned long)GetLastError());
            logline(g_msg);
            return -1;
        }
        FindClose(g);
        if (fd.nFileSizeLow != a || fd.nFileSizeHigh) {
            wsprintfA(g_msg, "DXCORE: FAILED - DXCORE.LST says %lu bytes, the share has %lu: "
                      "%s - the list is stale (scripts/fleet/dxmanifest.py)", a,
                      (unsigned long)fd.nFileSizeLow, s);
            logline(g_msg);
            return -1;
        }
        make_parents(d, keep);
        if (!copy_file_resume(s, d, &fd)) {
            wsprintfA(g_msg, "DXCORE: FAILED - cannot copy %s to %s (error %lu)", s, d,
                      (unsigned long)GetLastError());
            logline(g_msg);
            return -1;
        }
        g = FindFirstFileA(d, &fd2);
        if (g == INVALID_HANDLE_VALUE || fd2.nFileSizeLow != a || fd2.nFileSizeHigh) {
            wsprintfA(g_msg, "DXCORE: FAILED - %s copied as %lu bytes, the list says %lu", d,
                      g == INVALID_HANDLE_VALUE ? 0UL : (unsigned long)fd2.nFileSizeLow, a);
            logline(g_msg);
            if (g != INVALID_HANDLE_VALUE)
                FindClose(g);
            return -1;
        }
        FindClose(g);
        *bytes += a;
        n++;
    }
    logline("DXCORE: FAILED - DXCORE.LST has no end line: it was cut short");
    return -1;
}

/* DirectSetup cannot install from a network path (see the header): copy this
 * folder to %TEMP%\DXCORE.TMP\<its own name>, run the copy with /local from
 * inside that folder, return its code.
 *
 * THE FOLDER KEEPS ITS NAME. DirectX 6.1's DSETUP32 insists on a folder called
 * DirectX at its source root: it tries <root>\DirectX, then strips a trailing
 * "\DirectX\" off the root and tries again, and otherwise returns -8
 * (DSETUPERR_CANTFINDDIR) - measured in the build VM 2026-12-15, when the copy
 * sat in %TEMP%\DXCORE.TMP itself (dsetup32.dll 0x10002401-0x10002559, the
 * strings "DirectX", "\DirectX\", "DIRECTX\", "DRIVERS\"). The redist's folder
 * IS called DIRECTX, so %TEMP%\DXCORE.TMP\DIRECTX is the redist's own layout,
 * and it installed 6.1 from there (same day). DirectX 7's redist is flat and
 * has no such test (it installed from C:\DX7L), but its DSETUP.DLL reads the
 * current directory; running the child INSIDE the copy gives both versions the
 * folder they look for, whether they take the root from the current directory
 * or from where DSETUP32.DLL was loaded. */
static DXC_NOINLINE DWORD run_from_local_copy(const char *dir, const char *self)
{
    char tmp[MAX_PATH], top[MAX_PATH + 16], local[MAX_PATH + 16], cmd[MAX_PATH + 48];
    char line[1040], lst[MAX_PATH + 16];
    const char *base = self, *leaf = dir;
    STARTUPINFOA si;
    PROCESS_INFORMATION pi;
    DWORD bytes = 0, code = 0xDC04;
    int i, n, left, attempt;

    for (i = 0; self[i]; i++)
        if (self[i] == '\\')
            base = self + i + 1;
    for (i = 0; dir[i]; i++)
        if (dir[i] == '\\')
            leaf = dir + i + 1;
    for (i = 0; leaf[i] && leaf[i] != ':'; i++)
        ;
    if (!leaf[0] || leaf[i])            /* a drive root ("D:") has no folder name */
        leaf = "DIRECTX";
    if (!GetTempPathA(sizeof(tmp), tmp) || !tmp[0]) {
        logline("DXCORE: FAILED - no temporary folder for the local copy");
        return 0xDC03;
    }
    i = lstrlenA(tmp);
    if (tmp[i - 1] == '\\')
        tmp[i - 1] = 0;
    if (!join(top, tmp, "DXCORE.TMP") || !join(local, top, leaf) ||
        !join(lst, dir, "DXCORE.LST")) {
        logline("DXCORE: FAILED - path too long for the local copy");
        return 0xDC03;
    }
    for (attempt = 1; ; attempt++) {
        /* a stale copy from a killed run. DXCORE.TMP holds the one copied
         * folder, and every path DXCORE.LST may list has at most
         * DX_LST_SEGS_MAX parts below it; a wipe to depth N removes paths of
         * up to N parts there, so the depths are the same number on purpose */
        wipe_tree(top, DX_LST_SEGS_MAX);
        CreateDirectoryA(top, NULL);
        CreateDirectoryA(local, NULL);
        bytes = 0;
        n = read_list(lst);
        if (n == -1) {
            /* never by listing the share - see DXCORE.LST in dxprereq.h */
            wsprintfA(line, "DXCORE: FAILED - no %s: a folder listing over this link "
                      "cannot prove the copy whole, so DXCORE will not run without it "
                      "(scripts/fleet/dxmanifest.py write)", lst);
            logline(line);
            wipe_tree(top, DX_LST_SEGS_MAX);
            return 0xDC03;
        }
        if (n >= 0)
            n = copy_listed(dir, local, &bytes);
        if (n > 0)
            break;
        if (n == 0) {
            logline("DXCORE: FAILED - DXCORE.LST lists no files");
            wipe_tree(top, DX_LST_SEGS_MAX);
            return 0xDC03;
        }
        if (attempt >= 3) {
            logline("DXCORE: FAILED - the local copy did not complete in 3 attempts");
            wipe_tree(top, DX_LST_SEGS_MAX);
            return 0xDC03;
        }
        logline("DXCORE: the local copy failed - starting it again");
    }
    wsprintfA(line, "DXCORE: %s is not a fixed disk - DirectSetup cannot install from "
              "there; copied all %d file(s) DXCORE.LST lists, %lu bytes, to %s", dir, n,
              (unsigned long)bytes, local);
    logline(line);

    wsprintfA(cmd, "\"%s\\%s\" /local", local, base);
    zmem(&si, sizeof(si));
    si.cb = sizeof(si);
    zmem(&pi, sizeof(pi));
    log_close();
    if (CreateProcessA(NULL, cmd, NULL, NULL, FALSE, 0, NULL, local, &si, &pi)) {
        WaitForSingleObject(pi.hProcess, INFINITE);
        if (!GetExitCodeProcess(pi.hProcess, &code))
            code = 0xDC04;
        CloseHandle(pi.hThread);
        CloseHandle(pi.hProcess);
        log_open();
        wsprintfA(line, "DXCORE: the local copy exited %ld", (long)code);
        logline(line);
    } else {
        DWORD gle = GetLastError();
        log_open();
        wsprintfA(line, "DXCORE: FAILED - cannot start %s (error %lu)", cmd,
                  (unsigned long)gle);
        logline(line);
    }
    left = wipe_tree(top, DX_LST_SEGS_MAX);
    if (left) {
        wsprintfA(line, "DXCORE: %d entr(ies) of the local copy could not be deleted from %s",
                  left, top);
        logline(line);
    }
    return code;
}

void __cdecl dxcoreStartup(void)
{
    char self[MAX_PATH], dir[MAX_PATH], path[MAX_PATH + 16], line[1040];
    HMODULE h;
    DXSETUPA setup;
    DXSETCB setcb;
    int i, r;

    if (GetTempPathA(sizeof(g_logpath) - 16, g_logpath))
        lstrcatA(g_logpath, "DXCORE.LOG");
    else
        g_logpath[0] = 0;
    log_open();

    /* DXSETUP's own order: its folder, then SetErrorMode, then DSETUP.DLL
     * beside the exe (DirectSetup finds the payload from where that DLL is). */
    GetModuleFileNameA(NULL, self, sizeof(self));
    lstrcpyA(dir, self);
    for (i = lstrlenA(dir); i > 0 && dir[i - 1] != '\\'; i--)
        ;
    dir[i > 0 ? i - 1 : 0] = 0;
    if (!dx_cmdline_has_local(GetCommandLineA())) {
        char root[4] = { 0, ':', '\\', 0 };
        UINT type = 0;
        if (dir[0] && dir[1] == ':') {
            root[0] = dir[0];
            type = GetDriveTypeA(root);
        }
        if (dx_needs_local_copy(dir, type)) {
            DWORD code = run_from_local_copy(dir, self);
            log_close();
            ExitProcess((UINT)code);
        }
    }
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
    log_close();
    ExitProcess((UINT)r);
}
