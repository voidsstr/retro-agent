/*
 * discprep.c - identify the installed titles that need a disc, and get their
 * images mounted at startup (agent 1.106.0). Decisions and the story:
 * agent/shared/discprep.h.
 *
 * Runs once per agent start, on its own thread, after GAMESYNC has gone idle
 * (an image GAMESYNC is still copying must never be mounted half-written),
 * and on demand as `DISCPREP apply`. `DISCPREP` alone reports and changes
 * nothing.
 *
 * Registry (HKLM\Software\RetroAgent):
 *   DiscPrep         REG_DWORD  0 = do nothing at startup
 *   DiscPrepInstall  REG_DWORD  0 = never install a mounter
 *   DiscPrepMount    REG_DWORD  0 = identify and report only
 *   DiscPrepBoot     REG_SZ     what the last pass did
 */
#include <windows.h>
#include <stdio.h>
#include <string.h>

#include "handlers.h"
#include "protocol.h"
#include "util.h"
#include "log.h"
#include "hostpolicy.h"
#include "../shared/discprep.h"

#define LOG_DP "DISCPREP"

#pragma GCC diagnostic ignored "-Wcast-function-type"

#define DP_SHARE_TOOLS "\\\\192.168.1.122\\files\\Files\\Utility\\System Tools"
#define DP_INSTALLER   "WinCDEmu-4.1.exe"
/* The certificate that signs WinCDEmu 4.1's DRIVER (Sysprogs OU, GlobalSign
 * CodeSigning CA - G2, SHA-1 8880A2309BE334678E3D912671F22049C5A49A78) - NOT
 * the one that signs the installer exe, which is a different Sysprogs
 * certificate. TrustedPublisher matches the exact certificate. */
#define DP_CERT        "WinCDEmu-Sysprogs-driver.cer"
#define DP_LOCAL_DIR   "C:\\RETRO_AGENT\\DISCPREP"
#define DP_MAX_TITLES  64

typedef struct {
    char title[64];
    char image[MAX_PATH];
    char label[33];         /* ISO 9660 PVD name */
    char joliet[33];        /* Joliet name - what Windows shows, when present */
    char state[96];
} dp_title_t;

typedef struct {
    int         enabled, mount_on, install_on;
    int         mounter;
    char        mounter_exe[MAX_PATH];
    int         n;                  /* titles needing a disc */
    dp_title_t  t[DP_MAX_TITLES];
    int         mounted, already, failed, no_image, skipped_room;
    int         free_letters;
    char        install[200];
    char        autoplay[96];
    char        msg[300];
    char        games[MAX_PATH];
} dp_result_t;

static volatile LONG g_dp_busy = 0;
static dp_result_t   g_dp_last;     /* the startup pass, for DISCPREP */
static volatile LONG g_dp_have_last = 0;

static DWORD dp_reg_dword(const char *name, DWORD def)
{
    HKEY h;
    DWORD v = def, sz = sizeof(v), type = 0;
    if (RegOpenKeyExA(HKEY_LOCAL_MACHINE, "Software\\RetroAgent", 0, KEY_READ, &h) == ERROR_SUCCESS) {
        if (RegQueryValueExA(h, name, NULL, &type, (LPBYTE)&v, &sz) != ERROR_SUCCESS || type != REG_DWORD)
            v = def;
        RegCloseKey(h);
    }
    return v;
}

static void dp_store(const char *line)
{
    HKEY h;
    if (RegCreateKeyExA(HKEY_LOCAL_MACHINE, "Software\\RetroAgent", 0, NULL, 0,
                        KEY_WRITE, NULL, &h, NULL) == ERROR_SUCCESS) {
        RegSetValueExA(h, DP_REG_RESULT, 0, REG_SZ, (const BYTE *)line, (DWORD)strlen(line) + 1);
        RegCloseKey(h);
    }
}

static int dp_exists(const char *path)
{
    DWORD a = GetFileAttributesA(path);
    return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}

static int dp_nt_major(void)
{
    OSVERSIONINFOA v;
    memset(&v, 0, sizeof(v));
    v.dwOSVersionInfoSize = sizeof(v);
    if (!GetVersionExA(&v) || v.dwPlatformId != VER_PLATFORM_WIN32_NT)
        return 0;
    return (int)v.dwMajorVersion;
}

static int dp_wow64(void)
{
    typedef BOOL (WINAPI *pIsWow64)(HANDLE, PBOOL);
    pIsWow64 f = (pIsWow64)GetProcAddress(GetModuleHandleA("kernel32.dll"), "IsWow64Process");
    BOOL w = FALSE;
    return f && f(GetCurrentProcess(), &w) && w;
}

static int dp_service_exists(const char *name)
{
    char key[160];
    HKEY h;
    _snprintf(key, sizeof(key), "SYSTEM\\CurrentControlSet\\Services\\%s", name);
    key[sizeof(key) - 1] = '\0';
    if (RegOpenKeyExA(HKEY_LOCAL_MACHINE, key, 0, KEY_READ, &h) != ERROR_SUCCESS)
        return 0;
    RegCloseKey(h);
    return 1;
}

/* The mounter the launchers would use, and the exe that drives it. */
static int dp_find_mounter(char *exe, size_t cch)
{
    char loc[MAX_PATH], pf[MAX_PATH], cand[MAX_PATH];
    HKEY h;
    DWORD sz = sizeof(loc) - 1, type = 0;
    static const char *const dt[] = {
        "\\D-Tools\\daemon.exe", "\\DAEMON Tools\\daemon.exe",
        "\\DAEMON Tools Lite\\DTLite.exe", NULL };
    int i;

    exe[0] = '\0';
    loc[0] = '\0';
    /* DAEMON Tools FIRST, as the launchers do: a box with both (.124) is a DT
     * box, and the launchers would swap DT's unit whatever we mounted. */
    if (!GetEnvironmentVariableA("ProgramFiles", pf, sizeof(pf)))
        lstrcpynA(pf, "C:\\Program Files", sizeof(pf));
    for (i = 0; dt[i]; i++) {
        _snprintf(cand, sizeof(cand), "%s%s", pf, dt[i]);
        cand[sizeof(cand) - 1] = '\0';
        if (dp_exists(cand)) { lstrcpynA(exe, cand, (int)cch); return DP_MOUNTER_DT; }
    }
    if (RegOpenKeyExA(HKEY_LOCAL_MACHINE,
            "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\WinCDEmu",
            0, KEY_READ, &h) == ERROR_SUCCESS) {
        if (RegQueryValueExA(h, "InstallLocation", NULL, &type, (LPBYTE)loc, &sz) != ERROR_SUCCESS
                || type != REG_SZ)
            loc[0] = '\0';
        loc[sizeof(loc) - 1] = '\0';
        RegCloseKey(h);
    }
    if (loc[0]) {
        size_t n = strlen(loc);
        if (n && loc[n - 1] == '\\') loc[n - 1] = '\0';
        /* batchmnt64 on a 64-bit OS: the 32-bit one cannot reach the x64
         * driver, and batchmnt64 on a 32-bit OS exits 216 (the bug that once
         * started Brood War against the Shogo disc). */
        _snprintf(cand, sizeof(cand), "%s\\%s", loc, dp_wow64() ? "batchmnt64.exe" : "batchmnt.exe");
        cand[sizeof(cand) - 1] = '\0';
        if (dp_exists(cand)) { lstrcpynA(exe, cand, (int)cch); return DP_MOUNTER_WINCDEMU; }
    }
    if (dp_service_exists("BazisVirtualCDBus") || dp_service_exists("d347bus")
            || dp_service_exists("sptd"))
        return DP_MOUNTER_OTHER;
    return DP_MOUNTER_NONE;
}

static int dp_read_at(const char *path, DWORD off, unsigned char *buf, DWORD want)
{
    HANDLE f = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL,
                           OPEN_EXISTING, 0, NULL);
    DWORD got = 0;
    if (f == INVALID_HANDLE_VALUE) return 0;
    if (SetFilePointer(f, (LONG)off, NULL, FILE_BEGIN) == INVALID_SET_FILE_POINTER
            || !ReadFile(f, buf, want, &got, NULL))
        got = 0;
    CloseHandle(f);
    return (int)got;
}

/* The names the image will show once mounted; "" when unreadable. Volume
 * descriptors start at sector 16 and end at a type-255 terminator. */
static void dp_image_label(const char *image, char out[33], char jol[33])
{
    char data[MAX_PATH], name[MAX_PATH];
    unsigned char buf[2352];
    const char *dot = strrchr(image, '.');
    int got;

    out[0] = '\0';
    jol[0] = '\0';
    lstrcpynA(data, image, sizeof(data));
    if (dot && _stricmp(dot, ".cue") == 0) {
        char cue[4096];
        int n = dp_read_at(image, 0, (unsigned char *)cue, sizeof(cue) - 1);
        char *slash;
        if (n <= 0) return;
        cue[n] = '\0';
        if (!dp_cue_file(cue, name, sizeof(name))) return;
        lstrcpynA(data, image, sizeof(data));
        slash = strrchr(data, '\\');
        if (!slash) return;
        slash[1] = '\0';
        if (strlen(data) + strlen(name) >= sizeof(data)) return;
        strcat(data, name);
    } else if (dot && (_stricmp(dot, ".ccd") == 0 || _stricmp(dot, ".mds") == 0)) {
        char *e = strrchr(data, '.');
        if (e) strcpy(e, _stricmp(dot, ".ccd") == 0 ? ".img" : ".mdf");
    }
    {
        DWORD ssz = 2048;
        int s;
        got = dp_read_at(data, 16 * 2048, buf, 2048);
        if (!(got >= 72 && dp_pvd_label(buf, (size_t)got, out))) {
            ssz = 2352;
            got = dp_read_at(data, 16 * 2352, buf, sizeof(buf));
            if (!(got > 0 && dp_pvd_label(buf, (size_t)got, out))) return;
        }
        for (s = 17; s < 24; s++) {
            got = dp_read_at(data, (DWORD)s * ssz, buf, ssz);
            if (got <= 0) break;
            if (dp_joliet_label(buf, (size_t)got, jol)) break;
            if (buf[0] == 255 || buf[16] == 255 || buf[24] == 255) break;
        }
    }
}

/* Labels of every CD drive that has media; and how many letters D..Z are free. */
static void dp_present(char labels[26][33], int *free_letters)
{
    DWORD mask = GetLogicalDrives();
    UINT old = SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOOPENFILEERRORBOX);
    int i, nfree = 0;
    for (i = 0; i < 26; i++) {
        char root[4] = { (char)('A' + i), ':', '\\', 0 };
        labels[i][0] = '\0';
        if (!(mask & (1u << i))) { if (i >= 3) nfree++; continue; }
        if (GetDriveTypeA(root) != DRIVE_CDROM) continue;
        if (!GetVolumeInformationA(root, labels[i], 33, NULL, NULL, NULL, NULL, 0))
            labels[i][0] = '\0';
        labels[i][32] = '\0';
    }
    SetErrorMode(old);
    *free_letters = nfree;
}

static int dp_label_present(char labels[26][33], const char *label)
{
    int i;
    for (i = 0; i < 26; i++)
        if (labels[i][0] && _stricmp(labels[i], label) == 0)
            return i + 1;
    return 0;
}

/* A drive showing either of the image's names. */
static int dp_title_present(char labels[26][33], const dp_title_t *t)
{
    int d = t->joliet[0] ? dp_label_present(labels, t->joliet) : 0;
    return d ? d : dp_label_present(labels, t->label);
}

/* Run a command hidden; 1 = it exited within `ms` (exit code in *code). */
static int dp_run(const char *cmdline, DWORD ms, DWORD *code)
{
    STARTUPINFOA si;
    PROCESS_INFORMATION pi;
    char cmd[1024];
    DWORD w;

    lstrcpynA(cmd, cmdline, sizeof(cmd));
    memset(&si, 0, sizeof(si));
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESHOWWINDOW;
    si.wShowWindow = SW_HIDE;
    if (!CreateProcessA(NULL, cmd, NULL, NULL, FALSE, CREATE_NO_WINDOW, NULL, NULL, &si, &pi))
        return -1;
    w = WaitForSingleObject(pi.hProcess, ms);
    if (w != WAIT_OBJECT_0) {
        TerminateProcess(pi.hProcess, 1);
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
        return 0;
    }
    if (code) GetExitCodeProcess(pi.hProcess, code);
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    return 1;
}

/* CD-ROM AutoPlay off: the HKLM policy, read back, plus the per-user switch
 * Windows 7 also honours. Without it Windows 7 opens one AutoPlay window per
 * mounted image (seen on .186, 2026-12-19). */
static void dp_autoplay_off(dp_result_t *r)
{
    HKEY h;
    DWORD cur = 0, sz = sizeof(cur), type = 0, want, back = 0;
    int present;
    if (RegCreateKeyExA(HKEY_LOCAL_MACHINE,
            "Software\\Microsoft\\Windows\\CurrentVersion\\Policies\\Explorer",
            0, NULL, 0, KEY_READ | KEY_WRITE, NULL, &h, NULL) != ERROR_SUCCESS) {
        lstrcpynA(r->autoplay, "FAILED: cannot open the Explorer policy key", sizeof(r->autoplay));
        return;
    }
    present = RegQueryValueExA(h, "NoDriveTypeAutoRun", NULL, &type, (LPBYTE)&cur, &sz) == ERROR_SUCCESS
              && type == REG_DWORD;
    want = (DWORD)dp_autorun_value(present, cur);
    if (present && cur == want) {
        lstrcpynA(r->autoplay, "already off for CD drives", sizeof(r->autoplay));
    } else {
        RegSetValueExA(h, "NoDriveTypeAutoRun", 0, REG_DWORD, (const BYTE *)&want, sizeof(want));
        sz = sizeof(back);
        if (RegQueryValueExA(h, "NoDriveTypeAutoRun", NULL, &type, (LPBYTE)&back, &sz) == ERROR_SUCCESS
                && back == want)
            _snprintf(r->autoplay, sizeof(r->autoplay), "switched off for CD drives (0x%02lX -> 0x%02lX)",
                      present ? cur : (DWORD)DP_AUTORUN_DEFAULT, want);
        else
            lstrcpynA(r->autoplay, "FAILED: NoDriveTypeAutoRun did not read back", sizeof(r->autoplay));
        r->autoplay[sizeof(r->autoplay) - 1] = '\0';
    }
    RegCloseKey(h);
    if (RegCreateKeyExA(HKEY_CURRENT_USER,
            "Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\AutoplayHandlers",
            0, NULL, 0, KEY_WRITE, NULL, &h, NULL) == ERROR_SUCCESS) {
        DWORD one = 1;
        RegSetValueExA(h, "DisableAutoplay", 0, REG_DWORD, (const BYTE *)&one, sizeof(one));
        RegCloseKey(h);
    }
}

/* Trust the driver's publisher, then install WinCDEmu silently. */
static void dp_install(dp_result_t *r)
{
    char src[MAX_PATH], exe[MAX_PATH], cer[MAX_PATH], cmd[700];
    DWORD code = 0;
    int ok;
    const char *why;

    _snprintf(src, sizeof(src), "%s\\%s", DP_SHARE_TOOLS, DP_INSTALLER); src[sizeof(src) - 1] = '\0';
    _snprintf(cer, sizeof(cer), "%s\\%s", DP_SHARE_TOOLS, DP_CERT);       cer[sizeof(cer) - 1] = '\0';
    why = dp_install_refusal(dp_nt_major(), host_manages_this_box(), r->mounter, r->n,
                             !r->install_on, dp_exists(src), dp_exists(cer));
    if (why) {
        _snprintf(r->install, sizeof(r->install), "not installed: %s", why);
        r->install[sizeof(r->install) - 1] = '\0';
        return;
    }
    CreateDirectoryA("C:\\RETRO_AGENT", NULL);
    CreateDirectoryA(DP_LOCAL_DIR, NULL);
    _snprintf(exe, sizeof(exe), "%s\\%s", DP_LOCAL_DIR, DP_INSTALLER); exe[sizeof(exe) - 1] = '\0';
    if (!CopyFileA(src, exe, FALSE)) {
        _snprintf(r->install, sizeof(r->install), "INSTALL FAILED: copy from the share, error %lu", GetLastError());
        r->install[sizeof(r->install) - 1] = '\0';
        return;
    }
    _snprintf(cmd, sizeof(cmd), "certutil.exe -f -addstore TrustedPublisher \"%s\"", cer);
    cmd[sizeof(cmd) - 1] = '\0';
    ok = dp_run(cmd, 60000, &code);
    if (ok != 1 || code != 0) {
        _snprintf(r->install, sizeof(r->install),
                  "INSTALL NOT STARTED: certutil -addstore TrustedPublisher %s (exit %lu) - "
                  "the installer would stop at the driver-trust prompt", ok == 1 ? "failed" : "did not run", code);
        r->install[sizeof(r->install) - 1] = '\0';
        return;
    }
    log_msg(LOG_DP, "no mounter and %d disc title(s): installing WinCDEmu 4.1", r->n);
    _snprintf(cmd, sizeof(cmd), "\"%s\" /UNATTENDED", exe);
    cmd[sizeof(cmd) - 1] = '\0';
    ok = dp_run(cmd, 240000, &code);
    r->mounter = dp_find_mounter(r->mounter_exe, sizeof(r->mounter_exe));
    if (r->mounter == DP_MOUNTER_WINCDEMU && dp_service_exists("BazisVirtualCDBus"))
        _snprintf(r->install, sizeof(r->install), "installed WinCDEmu 4.1 (%s)", r->mounter_exe);
    else if (ok == 0)
        lstrcpynA(r->install, "INSTALL BLOCKED: the installer was still running after 240 s and was "
                  "killed - look at the screen for a prompt", sizeof(r->install));
    else
        _snprintf(r->install, sizeof(r->install),
                  "INSTALL FAILED: the installer exited %lu and no WinCDEmu driver is present", code);
    r->install[sizeof(r->install) - 1] = '\0';
}

static void dp_scan(dp_result_t *r)
{
    char pat[MAX_PATH], path[MAX_PATH], img[MAX_PATH], why[200];
    WIN32_FIND_DATAA fd, fi;
    HANDLE h, hi;

    if (!gs_games_dir_why(r->games, sizeof(r->games), why, sizeof(why))) {
        _snprintf(r->msg, sizeof(r->msg), "no games folder: %s", why);
        r->msg[sizeof(r->msg) - 1] = '\0';
        return;
    }
    _snprintf(pat, sizeof(pat), "%s\\*", r->games); pat[sizeof(pat) - 1] = '\0';
    h = FindFirstFileA(pat, &fd);
    if (h == INVALID_HANDLE_VALUE) return;
    do {
        static char json[65536];
        int n, best = 0;
        dp_title_t *t;
        if (!(fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) || fd.cFileName[0] == '.'
                || fd.cFileName[0] == '_')
            continue;
        _snprintf(path, sizeof(path), "%s\\%s\\requires.json", r->games, fd.cFileName);
        path[sizeof(path) - 1] = '\0';
        n = dp_read_at(path, 0, (unsigned char *)json, sizeof(json) - 1);
        if (n <= 0) continue;
        json[n] = '\0';
        if (!dp_needs_disc(json)) continue;
        if (r->n >= DP_MAX_TITLES) break;
        t = &r->t[r->n++];
        memset(t, 0, sizeof(*t));
        lstrcpynA(t->title, fd.cFileName, sizeof(t->title));
        _snprintf(pat, sizeof(pat), "%s\\%s\\_disc\\*", r->games, fd.cFileName);
        pat[sizeof(pat) - 1] = '\0';
        img[0] = '\0';
        hi = FindFirstFileA(pat, &fi);
        if (hi != INVALID_HANDLE_VALUE) {
            do {
                int rank = dp_image_rank(fi.cFileName);
                if (rank && !(fi.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) && (!best || rank < best)) {
                    best = rank;
                    _snprintf(img, sizeof(img), "%s\\%s\\_disc\\%s", r->games, fd.cFileName, fi.cFileName);
                    img[sizeof(img) - 1] = '\0';
                }
            } while (FindNextFileA(hi, &fi));
            FindClose(hi);
        }
        if (!img[0]) {
            /* A shortcut-level requirement can belong to one launcher that is
             * not this title's main one (Descent 2's Win95 build); say so. */
            lstrcpynA(t->state, "no image in _disc - its launcher must find a disc elsewhere", sizeof(t->state));
            r->no_image++;
            continue;
        }
        lstrcpynA(t->image, img, sizeof(t->image));
        dp_image_label(img, t->label, t->joliet);
        lstrcpynA(t->state, "identified", sizeof(t->state));
    } while (FindNextFileA(h, &fd));
    FindClose(h);
}

static void dp_mount_all(dp_result_t *r)
{
    char labels[26][33], cmd[MAX_PATH * 2 + 16];
    int i, budget, tries;

    int stopped = 0;

    dp_present(labels, &r->free_letters);
    {
        int pre = 0;
        for (i = 0; i < r->n; i++)
            if (r->t[i].image[0] && r->t[i].label[0] && dp_title_present(labels, &r->t[i]))
                pre++;
        budget = dp_premount_count(r->n - r->no_image - pre, r->free_letters, dp_nt_major(), pre);
    }
    for (i = 0; i < r->n; i++) {
        dp_title_t *t = &r->t[i];
        int d;
        DWORD code = 0;
        if (!t->image[0]) continue;
        if (t->label[0] && (d = dp_title_present(labels, t)) != 0) {
            _snprintf(t->state, sizeof(t->state), "already in %c:", 'A' + d - 1);
            t->state[sizeof(t->state) - 1] = '\0';
            r->already++;
            continue;
        }
        if (!t->label[0]) {
            lstrcpynA(t->state, "not mounted: the image's volume label is unreadable, "
                      "so a mount could not be confirmed", sizeof(t->state));
            r->failed++;
            continue;
        }
        if (budget <= 0 || stopped) {
            lstrcpynA(t->state, stopped ? "not mounted now: the mounter stopped producing drives - its launcher mounts it"
                                        : "not mounted now: drive slots kept free - its launcher mounts it",
                      sizeof(t->state));
            r->skipped_room++;
            continue;
        }
        budget--;
        _snprintf(cmd, sizeof(cmd), "\"%s\" \"%s\"", r->mounter_exe, t->image);
        cmd[sizeof(cmd) - 1] = '\0';
        if (dp_run(cmd, 90000, &code) != 1) {
            lstrcpynA(t->state, "MOUNT FAILED: batchmnt did not finish in 90 s", sizeof(t->state));
            r->failed++;
            continue;
        }
        /* The exit code of batchmnt is real (216 = wrong architecture), but
         * the post-condition is the drive: wait for the label to appear. */
        for (tries = 0, d = 0; tries < 30 && !d; tries++) {
            Sleep(1000);
            dp_present(labels, &r->free_letters);
            d = dp_title_present(labels, t);
        }
        if (d) {
            _snprintf(t->state, sizeof(t->state), "mounted in %c:", 'A' + d - 1);
            r->mounted++;
            log_msg(LOG_DP, "%s: %s mounted in %c:", t->title, t->label, 'A' + d - 1);
        } else {
            _snprintf(t->state, sizeof(t->state), "MOUNT FAILED: batchmnt exited %lu and no drive reads %s",
                      code, t->label);
            r->failed++;
            stopped = 1;            /* a full mounter fails every later mount too */
            log_msg(LOG_DP, "*** %s: MOUNT FAILED *** batchmnt exit %lu, no drive reads %s",
                    t->title, code, t->label);
        }
        t->state[sizeof(t->state) - 1] = '\0';
    }
    /* A mount that reads back can still vanish: WinCDEmu on XP kept 8 drives
     * and dropped the 9th-11th about 30 s after each had read back. Look
     * again once things settle, and call a lost drive a failure. */
    if (r->mounted) {
        Sleep(45000);
        dp_present(labels, &r->free_letters);
        for (i = 0; i < r->n; i++) {
            dp_title_t *t = &r->t[i];
            if (strncmp(t->state, "mounted in", 10) != 0 || dp_title_present(labels, t))
                continue;
            _snprintf(t->state, sizeof(t->state), "MOUNT LOST: %s read back, then its drive went away", t->label);
            t->state[sizeof(t->state) - 1] = '\0';
            r->mounted--;
            r->failed++;
            log_msg(LOG_DP, "*** %s: MOUNT LOST *** %s read back and then disappeared", t->title, t->label);
        }
    }
}

/* Report mode: where each identified disc already is, changing nothing. */
static void dp_mark_present(dp_result_t *r)
{
    char labels[26][33];
    int i, d;
    dp_present(labels, &r->free_letters);
    for (i = 0; i < r->n; i++) {
        dp_title_t *t = &r->t[i];
        if (!t->image[0] || !t->label[0]) continue;
        if ((d = dp_title_present(labels, t)) != 0) {
            _snprintf(t->state, sizeof(t->state), "already in %c:", 'A' + d - 1);
            t->state[sizeof(t->state) - 1] = '\0';
            r->already++;
        }
    }
}

static const char *dp_mounter_name(int k)
{
    switch (k) {
    case DP_MOUNTER_WINCDEMU: return "WinCDEmu";
    case DP_MOUNTER_DT:       return "DAEMON Tools";
    case DP_MOUNTER_OTHER:    return "a mounter this agent does not drive";
    default:                  return "none";
    }
}

/* One pass. apply=0 only looks. */
static void dp_run_pass(int apply, dp_result_t *r)
{
    memset(r, 0, sizeof(*r));
    r->enabled    = dp_reg_dword(DP_REG_ENABLE, 1) != 0;
    r->mount_on   = dp_reg_dword(DP_REG_MOUNT, 1) != 0;
    r->install_on = dp_reg_dword(DP_REG_INSTALL, 1) != 0;
    r->mounter    = dp_find_mounter(r->mounter_exe, sizeof(r->mounter_exe));
    dp_scan(r);
    if (r->msg[0]) return;

    if (apply && r->enabled && r->mounter == DP_MOUNTER_NONE)
        dp_install(r);
    if (apply && r->enabled && r->mount_on && host_manages_this_box()
            && r->mounter == DP_MOUNTER_WINCDEMU && r->n > r->no_image) {
        dp_autoplay_off(r);
        dp_mount_all(r);
    } else {
        int i;
        dp_mark_present(r);
        if (r->mounter == DP_MOUNTER_DT)
        /* DAEMON Tools keeps its units' mounts across reboots and the
         * launchers swap the disc; a boot-time mount would only fight them. */
        for (i = 0; i < r->n; i++)
            if (r->t[i].image[0] && strncmp(r->t[i].state, "already", 7) != 0)
                lstrcpynA(r->t[i].state, "DAEMON Tools - its launcher mounts it", sizeof(r->t[i].state));
    }
    if (r->n == 0)
        _snprintf(r->msg, sizeof(r->msg), "no installed title needs a disc (mounter: %s)",
                  dp_mounter_name(r->mounter));
    else if (!r->enabled)
        _snprintf(r->msg, sizeof(r->msg), "DiscPrep=0 - %d disc title(s) identified, nothing changed", r->n);
    else if (r->mounter == DP_MOUNTER_NONE)
        _snprintf(r->msg, sizeof(r->msg), "*** %d DISC TITLE(S) AND NO MOUNTER *** %s", r->n,
                  r->install[0] ? r->install : "(report only)");
    else
        _snprintf(r->msg, sizeof(r->msg),
                  "%d disc title(s), mounter %s: %d mounted, %d already in a drive, %d failed, "
                  "%d left to their launcher, %d with no image%s%s",
                  r->n, dp_mounter_name(r->mounter), r->mounted, r->already, r->failed,
                  r->skipped_room, r->no_image, r->install[0] ? "; " : "", r->install);
    r->msg[sizeof(r->msg) - 1] = '\0';
}

static void dp_report_log(const dp_result_t *r)
{
    SYSTEMTIME st;
    char line[400];
    if (r->failed || r->mounter == DP_MOUNTER_NONE)
        log_msg(LOG_DP, "*** %s", r->msg);
    else
        log_msg(LOG_DP, "%s", r->msg);
    GetLocalTime(&st);
    _snprintf(line, sizeof(line), "%04u-%02u-%02u %02u:%02u %s", st.wYear, st.wMonth, st.wDay,
              st.wHour, st.wMinute, r->msg);
    line[sizeof(line) - 1] = '\0';
    dp_store(line);
}

DWORD WINAPI discprep_thread(LPVOID param)
{
    int waited = 0;
    (void)param;
    Sleep(120000);                      /* let the shell, the share and GAMESYNC start */
    if (!dp_reg_dword(DP_REG_ENABLE, 1)) {
        log_msg(LOG_DP, "DiscPrep=0 - startup pass skipped");
        return 0;
    }
    /* Never mount an image GAMESYNC may still be writing. */
    while (gamesync_busy() && waited < 3 * 3600) {
        Sleep(30000);
        waited += 30;
    }
    if (InterlockedExchange(&g_dp_busy, 1))
        return 0;
    dp_run_pass(1, &g_dp_last);
    InterlockedExchange(&g_dp_have_last, 1);
    InterlockedExchange(&g_dp_busy, 0);
    dp_report_log(&g_dp_last);
    return 0;
}

/* DISCPREP [apply] - what needs a disc and where it is; `apply` acts now. */
void handle_discprep(SOCKET sock, const char *args)
{
    static dp_result_t r;
    json_t j;
    char *out;
    int i, apply = args && _stricmp(args, "apply") == 0;

    if (InterlockedExchange(&g_dp_busy, 1)) {
        send_error_response(sock, "DISCPREP already running");
        return;
    }
    dp_run_pass(apply, &r);
    InterlockedExchange(&g_dp_busy, 0);
    if (apply) dp_report_log(&r);

    json_init(&j);
    json_object_start(&j);
    json_kv_bool(&j, "enabled", r.enabled);
    json_kv_str(&j, "games", r.games);
    json_kv_str(&j, "mounter", dp_mounter_name(r.mounter));
    json_kv_str(&j, "mounter_exe", r.mounter_exe);
    json_kv_int(&j, "disc_titles", r.n);
    json_kv_int(&j, "mounted", r.mounted);
    json_kv_int(&j, "already", r.already);
    json_kv_int(&j, "failed", r.failed);
    json_kv_int(&j, "free_letters", r.free_letters);
    json_kv_str(&j, "install", r.install);
    json_kv_str(&j, "autoplay", r.autoplay);
    json_kv_str(&j, "state", r.msg);
    json_key(&j, "titles");
    json_array_start(&j);
    for (i = 0; i < r.n; i++) {
        json_object_start(&j);
        json_kv_str(&j, "title", r.t[i].title);
        json_kv_str(&j, "image", r.t[i].image);
        json_kv_str(&j, "label", r.t[i].label);
        json_kv_str(&j, "joliet", r.t[i].joliet);
        json_kv_str(&j, "state", r.t[i].state);
        json_object_end(&j);
    }
    json_array_end(&j);
    if (g_dp_have_last)
        json_kv_str(&j, "startup_pass", g_dp_last.msg);
    json_object_end(&j);
    out = json_finish(&j);
    if (!out) { send_error_response(sock, "DISCPREP: out of memory"); return; }
    send_text_response(sock, out);
    HeapFree(GetProcessHeap(), 0, out);
}
