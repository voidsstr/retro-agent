/*
 * autoupdate.c - Self-update from network share at startup
 *
 * Runs in a background thread after the agent starts. Two responsibilities:
 *
 *   1. Update retro_chat.exe in-place: if the share copy differs from
 *      the local copy, kill any running retro_chat process, copy the
 *      new binary into the install dir, and relaunch it. This is safe
 *      to do without restarting the agent because retro_chat is a
 *      child process, not a dependency of the agent itself.
 *
 *   2. Update retro_agent.exe via restart: if the share copy differs,
 *      stage the new binary as retro_update.tmp, write a batch script
 *      that waits for the old agent to exit and then swaps the binary,
 *      then signal the agent to shut down so the batch can take over.
 *
 * The share paths are read from the registry under HKLM\Software\RetroAgent:
 *   UpdatePath     - retro_agent.exe (default: \\192.168.1.122\files\Files\Utility\Retro Automation\retro_agent.exe)
 *   ChatUpdatePath - retro_chat.exe  (default: \\192.168.1.122\files\Files\Utility\Retro Automation\retro_chat.exe)
 *
 * Both checks happen on every start; the chat check runs first so its
 * binary is current even when the agent itself doesn't need an update.
 */

#include "../shared/sharepath.h"
#include "handlers.h"
#include "protocol.h"
#include "util.h"
#include "log.h"
#include "hostpolicy.h"
#include "bgwork.h"
#include <string.h>
#include <stdio.h>
#include <tlhelp32.h>

#define LOG_UPDATE  "UPDATE"

#define UPDATE_KEY        "Software\\RetroAgent"
#define UPDATE_VALUE      "UpdatePath"
#define CHAT_UPDATE_VALUE "ChatUpdatePath"
#define DEFAULT_UPDATE_PATH \
    RA_SHARE_DIR "\\retro_agent.exe"
#define DEFAULT_CHAT_UPDATE_PATH \
    RA_SHARE_DIR "\\retro_chat.exe"

/* Delay before checking (seconds).  Gives network time to initialize. */
#define UPDATE_DELAY_SEC  15

/* Bounded attempts to swap the binary (~3s apart) before giving up and
 * relaunching whatever is already installed. */
#define UPDATE_SWAP_TRIES 10

static void get_local_exe_path(char *buf, int bufsize)
{
    GetModuleFileNameA(NULL, buf, bufsize);
    buf[bufsize - 1] = '\0';
}

static int read_reg_path(const char *value_name, const char *fallback,
                         char *buf, int bufsize)
{
    HKEY hKey;
    DWORD size, type;

    if (RegOpenKeyExA(HKEY_LOCAL_MACHINE, UPDATE_KEY, 0,
                      KEY_READ, &hKey) == ERROR_SUCCESS) {
        size = bufsize;
        if (RegQueryValueExA(hKey, value_name, NULL, &type,
                             (BYTE *)buf, &size) == ERROR_SUCCESS
            && type == REG_SZ && buf[0]) {
            RegCloseKey(hKey);
            return 1;
        }
        RegCloseKey(hKey);
    }
    safe_strncpy(buf, fallback, bufsize);
    return 1;
}

static DWORD get_file_size(const char *path)
{
    WIN32_FIND_DATAA fd;
    HANDLE h = FindFirstFileA(path, &fd);
    if (h == INVALID_HANDLE_VALUE)
        return 0;
    FindClose(h);
    return fd.nFileSizeLow;
}

#ifndef AGENT_VERSION
#define AGENT_VERSION "0.0.0"
#endif
#define LAST_UPDATE_VALUE "LastUpdateVer"  /* loop-guard: version we last tried */

/*
 * Read a published version string from a sidecar text file ("<update>.ver").
 * Plain stdio only (Win98-safe: no version-resource APIs). Takes the first
 * line, trims surrounding whitespace. Returns 1 + fills out[] if non-empty,
 * else 0 (caller falls back to size comparison).
 */
/*
 * Compare two dotted version strings. Returns <0, 0 or >0 like strcmp, but
 * numerically per component so 1.9.0 sorts BELOW 1.31.0 rather than above it.
 *
 * This exists because the update used to fire on any INEQUALITY, which meant a
 * share holding an older build would happily downgrade a newer agent. That is
 * not hypothetical: it silently reverted fleet box .243, a build VM, and a
 * freshly imaged machine - the last one because the share had been reorganised
 * under Files\ and the path compiled in here still pointed at the old location,
 * which still held 1.30.0. A downgrade also strips whatever new command the
 * fleet was relying on, so the box looks alive and answers "Unknown command".
 */
static int version_cmp(const char *a, const char *b)
{
    while (*a || *b) {
        int na = 0, nb = 0;
        int have_a = 0, have_b = 0;

        while (*a >= '0' && *a <= '9') { na = na * 10 + (*a++ - '0'); have_a = 1; }
        while (*b >= '0' && *b <= '9') { nb = nb * 10 + (*b++ - '0'); have_b = 1; }
        if (na != nb) return na < nb ? -1 : 1;
        /* A missing component counts as zero: 1.31 == 1.31.0. */
        if (!have_a && !have_b) break;
        if (*a == '.') a++;
        if (*b == '.') b++;
        if (!*a && !*b) break;
    }
    return 0;
}


static int read_version_file(const char *ver_path, char *out, int outsize)
{
    FILE *f;
    char raw[64];
    size_t n;
    char *start, *end;

    if (outsize <= 0) return 0;
    out[0] = '\0';

    f = fopen(ver_path, "rb");
    if (!f) return 0;
    n = fread(raw, 1, sizeof(raw) - 1, f);
    fclose(f);
    if (n == 0) return 0;
    raw[n] = '\0';

    start = raw;
    while (*start == ' ' || *start == '\t' || *start == '\r' || *start == '\n')
        start++;
    end = start;
    while (*end && *end != '\r' && *end != '\n')
        end++;
    *end = '\0';
    while (end > start && (end[-1] == ' ' || end[-1] == '\t')) {
        end--; *end = '\0';
    }
    if (start[0] == '\0') return 0;
    safe_strncpy(out, start, outsize);
    return 1;
}

/* Read a REG_SZ under HKLM\Software\RetroAgent. Returns 1 on success. */
static int read_reg_str(const char *value_name, char *buf, int bufsize)
{
    HKEY hKey;
    DWORD size = bufsize, type;
    int ok = 0;
    buf[0] = '\0';
    if (RegOpenKeyExA(HKEY_LOCAL_MACHINE, UPDATE_KEY, 0, KEY_READ, &hKey)
        == ERROR_SUCCESS) {
        if (RegQueryValueExA(hKey, value_name, NULL, &type,
                             (BYTE *)buf, &size) == ERROR_SUCCESS
            && type == REG_SZ)
            ok = 1;
        RegCloseKey(hKey);
    }
    return ok;
}

/* Write a REG_SZ under HKLM\Software\RetroAgent (creates the key if needed). */
static void write_reg_str(const char *value_name, const char *val)
{
    HKEY hKey;
    if (RegCreateKeyExA(HKEY_LOCAL_MACHINE, UPDATE_KEY, 0, NULL, 0,
                        KEY_SET_VALUE, NULL, &hKey, NULL) == ERROR_SUCCESS) {
        RegSetValueExA(hKey, value_name, 0, REG_SZ,
                       (const BYTE *)val, (DWORD)(strlen(val) + 1));
        RegCloseKey(hKey);
    }
}

/*
 * Point stored share paths at the folder's new place (agent 1.107.0). Called
 * from main() BEFORE any helper thread starts, so every reader of these values
 * sees the new path on the first start of the new build. Idempotent.
 */
void sharepath_migrate(void)
{
    static const char *const names[] = RA_SHARE_VALUES;
    char cur[512], moved[512];
    int i;

    for (i = 0; names[i]; i++) {
        if (!read_reg_str(names[i], cur, sizeof(cur) - 1)) continue;
        cur[sizeof(cur) - 1] = '\0';
        if (!ra_share_path_moved(cur, moved, sizeof(moved))) continue;
        write_reg_str(names[i], moved);
        log_msg(LOG_UPDATE, "%s moved: %s -> %s", names[i], cur, moved);
    }
}

/*
 * Kill any running retro_chat.exe process so we can overwrite its
 * binary. Safe to call even if no chat process is running.
 */
static int kill_retro_chat(void)
{
    HANDLE snap;
    PROCESSENTRY32 pe;
    int killed = 0;

    snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snap == INVALID_HANDLE_VALUE) return 0;

    pe.dwSize = sizeof(pe);
    if (Process32First(snap, &pe)) {
        do {
            /* Win9x Toolhelp gives the FULL PATH in szExeFile
             * ("C:\RETRO_AGENT\RETRO_CHAT.EXE"); NT gives the bare name.
             * Comparing the whole field never matched on 9x, so nothing was
             * killed and every 9x chat update failed with CopyFile error 32
             * (sharing violation) - .243, 2026-09-25. Compare the basename. */
            const char *base = strrchr(pe.szExeFile, '\\');
            base = base ? base + 1 : pe.szExeFile;
            if (_stricmp(base, "retro_chat.exe") == 0) {
                HANDLE h = OpenProcess(PROCESS_TERMINATE, FALSE,
                                       pe.th32ProcessID);
                if (h) {
                    TerminateProcess(h, 0);
                    CloseHandle(h);
                    killed++;
                }
            }
        } while (Process32Next(snap, &pe));
    }
    CloseHandle(snap);
    return killed;
}

/*
 * Update retro_chat.exe in place. Returns 1 on success/no-op, 0 on
 * failure. Does NOT trigger an agent restart — chat is independent.
 *
 * Steps:
 *   1. Read share path from registry (or use default).
 *   2. Compare local and remote sizes; skip if equal.
 *   3. Kill running retro_chat.exe (so we can overwrite the binary).
 *   4. Wait briefly, then CopyFile from share to install dir.
 *   5. Relaunch the new retro_chat.exe via CreateProcess.
 */
static void update_retro_chat(const char *install_dir)
{
    char chat_path[MAX_PATH];
    char share_path[512];
    DWORD local_size, remote_size;
    int kill_count;

    /* The chat client is a fleet box's front end. On a modern Windows host it
     * is not ours to install, replace or pop up in a console window at every
     * agent start - the agent's OWN self-update (below this call) still runs.
     * Found ungated by the 2026-09-24 host-policy audit. */
    if (host_policy_skip("retro_chat install/update/launch"))
        return;

    _snprintf(chat_path, sizeof(chat_path), "%s\\retro_chat.exe", install_dir);
    chat_path[sizeof(chat_path) - 1] = '\0';

    read_reg_path(CHAT_UPDATE_VALUE, DEFAULT_CHAT_UPDATE_PATH,
                  share_path, sizeof(share_path));

    log_msg(LOG_UPDATE, "Checking chat update: %s", share_path);

    remote_size = get_file_size(share_path);
    if (remote_size == 0) {
        log_msg(LOG_UPDATE, "Chat: cannot access share binary");
        return;
    }

    local_size = get_file_size(chat_path);

    if (local_size == remote_size) {
        log_msg(LOG_UPDATE, "Chat: current (%lu bytes), no update",
                (unsigned long)local_size);
        return;
    }

    log_msg(LOG_UPDATE, "Chat: update available local=%lu remote=%lu",
            (unsigned long)local_size, (unsigned long)remote_size);

    /* Kill any running retro_chat so we can overwrite the file. */
    kill_count = kill_retro_chat();
    if (kill_count > 0) {
        log_msg(LOG_UPDATE, "Chat: terminated %d running instance(s)",
                kill_count);
        Sleep(500);  /* let file handle release */
    }

    /* Replace the binary. A killed process can hold its image a moment
     * longer (Win9x especially), so a sharing violation is retried briefly
     * rather than abandoning the update until the next agent start. */
    {
        int tries;
        DWORD err = 0;
        for (tries = 0; tries < 6; tries++) {
            if (CopyFileA(share_path, chat_path, FALSE)) { err = 0; break; }
            err = GetLastError();
            if (err != ERROR_SHARING_VIOLATION && err != ERROR_ACCESS_DENIED) break;
            Sleep(1000);
        }
        if (err) {
            log_msg(LOG_UPDATE, "Chat: CopyFile failed: %lu%s", (unsigned long)err,
                    kill_count ? "" : " (no running instance was found to stop)");
            return;
        }
    }

    log_msg(LOG_UPDATE, "Chat: updated to %lu bytes",
            (unsigned long)remote_size);

    /* Relaunch the new binary. CreateProcess (not start) so it inherits
     * a clean environment without a console window. */
    {
        STARTUPINFOA si;
        PROCESS_INFORMATION pi;
        char cmd[MAX_PATH + 4];

        _snprintf(cmd, sizeof(cmd), "\"%s\"", chat_path);
        cmd[sizeof(cmd) - 1] = '\0';

        memset(&si, 0, sizeof(si));
        si.cb = sizeof(si);
        memset(&pi, 0, sizeof(pi));

        if (CreateProcessA(NULL, cmd, NULL, NULL, FALSE,
                           CREATE_NEW_CONSOLE, NULL, install_dir, &si, &pi)) {
            CloseHandle(pi.hProcess);
            CloseHandle(pi.hThread);
            log_msg(LOG_UPDATE, "Chat: relaunched");
        } else {
            log_msg(LOG_UPDATE, "Chat: relaunch failed: %lu",
                    (unsigned long)GetLastError());
        }
    }
}

static int build_restart_bat(const char *bat_path, const char *install_dir,
                             const char *temp_exe)
{
    FILE *f = fopen(bat_path, "wb");
    int i;
    if (!f) return 0;

    /* Win98 COMMAND.COM: no 2>&1, don't redirect copy output
     * (suppresses errorlevel).  Paths have no spaces so no quotes needed.
     *
     * The retry loop is BOUNDED and always ends by starting an agent. It used
     * to be `:wait ... if errorlevel 1 goto wait` — an unbounded spin, because
     * a running exe cannot be overwritten. When the old agent failed to exit
     * (pre-1.20.0 shutdown could leave the process lingering with its ports
     * bound), the batch looped forever and the box was left with NO agent,
     * which needs physical access to fix. Hardware-confirmed on the Deskpro,
     * 2026-07-29. Now: after UPDATE_SWAP_TRIES attempts, relaunch the existing
     * binary — an agent on the old version beats no agent at all.
     *
     * COMMAND.COM has no SET /A, so the counter is unrolled. */
    fprintf(f, "@echo off\r\n");
    fprintf(f, "echo Auto-update: waiting for old agent to exit...\r\n");
    if (GetVersion() & 0x80000000) {
        /* WIN9x: COMMAND.COM's COPY does not set ERRORLEVEL, so the loop
         * below reads a copy that failed on the still-locked exe as success,
         * deletes the download and restarts the OLD build - hardware-observed
         * on .243 (2026-09-25): 1.84.2 downloaded 1.84.3, "shut down for the
         * swap" and was back on 1.84.2 four seconds later. Decide by the
         * POST-CONDITION instead: 9x cannot rename a running exe, so the
         * rename below fails until the old agent has really exited, and
         * `if exist` tells us whether it happened. Same method as
         * scripts/dosgames/AGENTRUN.BAT. (Not used on NT, which CAN rename a
         * running exe - the new build would start while the old one still
         * holds its ports.) */
        fprintf(f, "if exist %s\\retro_agent_old.exe del %s\\retro_agent_old.exe\r\n",
                install_dir, install_dir);
        for (i = 1; i <= UPDATE_SWAP_TRIES; i++) {
            fprintf(f, "ping -n 3 127.0.0.1 > nul\r\n");
            fprintf(f, "ren %s\\retro_agent.exe retro_agent_old.exe\r\n", install_dir);
            fprintf(f, "if not exist %s\\retro_agent.exe goto renamed\r\n", install_dir);
        }
        fprintf(f, "echo Auto-update: old agent never released its exe; "
                   "restarting it\r\n");
        fprintf(f, "goto startit\r\n");
        fprintf(f, ":renamed\r\n");
        fprintf(f, "ren %s %s\r\n", temp_exe, "retro_agent.exe");
        /* the new build did not land: put the old one back */
        fprintf(f, "if not exist %s\\retro_agent.exe ren %s\\retro_agent_old.exe retro_agent.exe\r\n",
                install_dir, install_dir);
        fprintf(f, ":startit\r\n");
        fprintf(f, "if exist %s del %s\r\n", temp_exe, temp_exe);
        fprintf(f, "start %s\\retro_agent.exe\r\n", install_dir);
        fprintf(f, "del %s\\autoupdate.bat\r\n", install_dir);
        fclose(f);
        return 1;
    }
    for (i = 1; i <= UPDATE_SWAP_TRIES; i++) {
        fprintf(f, "ping -n 3 127.0.0.1 > nul\r\n");
        fprintf(f, "copy /Y %s %s\\retro_agent.exe\r\n", temp_exe, install_dir);
        fprintf(f, "if not errorlevel 1 goto swapped\r\n");
    }
    fprintf(f, "echo Auto-update: could not replace binary; "
               "restarting the existing agent\r\n");
    fprintf(f, "start %s\\retro_agent.exe\r\n", install_dir);
    fprintf(f, "goto done\r\n");
    fprintf(f, ":swapped\r\n");
    fprintf(f, "del %s\r\n", temp_exe);
    fprintf(f, "echo Auto-update: starting new agent...\r\n");
    fprintf(f, "start %s\\retro_agent.exe\r\n", install_dir);
    fprintf(f, ":done\r\n");
    fprintf(f, "del %s\\autoupdate.bat\r\n", install_dir);

    fclose(f);
    return 1;
}

DWORD WINAPI autoupdate_thread(LPVOID param)
{
    char local_path[MAX_PATH];
    char update_path[512];
    char install_dir[MAX_PATH];
    char temp_exe[MAX_PATH];
    char bat_path[MAX_PATH];
    char ver_path[520];        /* update_path[512] + ".ver" */
    int have_ver = 0;          /* the share published a .ver sidecar */
    char remote_ver[64];
    char last_ver[64];
    DWORD local_size, remote_size;
    char *last_slash;

    (void)param;
    thread_background();

    /* Wait for network to stabilize */
    Sleep(UPDATE_DELAY_SEC * 1000);

    if (!g_running) return 0;

    get_local_exe_path(local_path, sizeof(local_path));

    /* Derive install directory from local exe path (need it for chat check) */
    safe_strncpy(install_dir, local_path, sizeof(install_dir));
    last_slash = strrchr(install_dir, '\\');
    if (last_slash) *last_slash = '\0';

    /* Update retro_chat first — it doesn't restart the agent. */
    update_retro_chat(install_dir);

    if (!g_running) return 0;

    /* Now check for an agent self-update. */
    read_reg_path(UPDATE_VALUE, DEFAULT_UPDATE_PATH,
                  update_path, sizeof(update_path));

    log_msg(LOG_UPDATE, "Checking for update: %s", update_path);

    /* Get local and remote file sizes */
    local_size = get_file_size(local_path);
    remote_size = get_file_size(update_path);

    if (remote_size == 0) {
        log_msg(LOG_UPDATE, "Cannot access share binary (network not ready or path invalid)");
        return 0;
    }

    /*
     * Version-file check (primary): read "<update_path>.ver" from the share.
     * If present and it differs from our compiled AGENT_VERSION, update
     * regardless of byte size — so same-length version bumps (1.5.1 -> 1.6.0)
     * propagate even though the binary is the same size. If the .ver is
     * absent/unreadable, fall back to size comparison (older shares still work).
     *
     * Loop guard: a distinct remote version is attempted AT MOST ONCE. Before
     * updating we stamp HKLM\...\LastUpdateVer = remote_ver; if we boot and find
     * we already stamped this exact version (e.g. a mispublished .ver whose
     * version never matches the shipped binary), we skip instead of looping the
     * whole fleet. A genuinely newer published version has a different string
     * and is still honored.
     */
    _snprintf(ver_path, sizeof(ver_path), "%s.ver", update_path);
    ver_path[sizeof(ver_path) - 1] = '\0';

    if (read_version_file(ver_path, remote_ver, sizeof(remote_ver))) {
        have_ver = 1;
        int cmp = version_cmp(remote_ver, AGENT_VERSION);
        if (cmp == 0) {
            log_msg(LOG_UPDATE, "Binary is current (version %s), no update needed",
                    AGENT_VERSION);
            return 0;
        }
        if (cmp < 0) {
            /* Refuse to go backwards. A share that has fallen behind - or a
             * publish that landed in a path nothing reads - must never strip
             * features off a running fleet. Rolling back is a deliberate act:
             * point UpdatePath at the archived build you actually want. */
            log_msg(LOG_UPDATE,
                    "Share has OLDER version %s than running %s - refusing to "
                    "downgrade (check what is published at the update path)",
                    remote_ver, AGENT_VERSION);
            return 0;
        }
        if (read_reg_str(LAST_UPDATE_VALUE, last_ver, sizeof(last_ver))
            && _stricmp(last_ver, remote_ver) == 0) {
            log_msg(LOG_UPDATE,
                    "Already attempted version %s (running %s); not retrying "
                    "(check that share .exe/.ver match)", remote_ver, AGENT_VERSION);
            return 0;
        }
        log_msg(LOG_UPDATE, "Update available: version local=%s remote=%s",
                AGENT_VERSION, remote_ver);
        write_reg_str(LAST_UPDATE_VALUE, remote_ver);
    } else {
        /* No .ver on share — legacy behavior: compare sizes. */
        if (local_size == remote_size) {
            log_msg(LOG_UPDATE, "Binary is current (%lu bytes), no update needed",
                    (unsigned long)local_size);
            return 0;
        }
        log_msg(LOG_UPDATE, "Update available: local=%lu remote=%lu bytes",
                (unsigned long)local_size, (unsigned long)remote_size);
    }

    /* Copy new binary from share to temp location */
    _snprintf(temp_exe, sizeof(temp_exe), "%s\\retro_update.tmp", install_dir);
    temp_exe[sizeof(temp_exe) - 1] = '\0';

    log_msg(LOG_UPDATE, "Copying update to %s", temp_exe);
    if (!CopyFileA(update_path, temp_exe, FALSE)) {
        log_msg(LOG_UPDATE, "CopyFile failed: %lu", (unsigned long)GetLastError());
        return 0;
    }

    /* Verify copy succeeded */
    if (get_file_size(temp_exe) != remote_size) {
        log_msg(LOG_UPDATE, "Copy size mismatch, aborting");
        DeleteFileA(temp_exe);
        return 0;
    }

    /* WIN9x: STAGE, do not swap. An in-session swap needs the old process
     * gone, and a 9x process can outlive TerminateProcess for a long time
     * while one of its threads sits in a blocking ring-0 call (SMB, winsock):
     * the exe stays locked, every rename in the restart batch fails, and the
     * batch restarts the OLD build. Hardware-observed on .243 three times
     * (1.85.0 -> 1.85.1 on 2026-09-25, -> 1.85.2 on 2026-09-26 14:42: "shutdown
     * complete", then the same 1.85.0 back 22 s later), each one costing the
     * box a restart and the update. AGENTRUN.BAT, which runs at logon before
     * any agent holds the exe, installs a staged retro_agent_new.exe, and has
     * done so on this box. So on 9x: leave the new build there, record its
     * version where AGENTRUN compares it, keep running, and say so. */
    if (GetVersion() & 0x80000000) {
        char staged[MAX_PATH];
        char agent_ver[MAX_PATH];
        _snprintf(staged, sizeof(staged), "%s\\retro_agent_new.exe", install_dir);
        staged[sizeof(staged) - 1] = '\0';
        _snprintf(agent_ver, sizeof(agent_ver), "%s\\agent.ver", install_dir);
        agent_ver[sizeof(agent_ver) - 1] = '\0';
        DeleteFileA(staged);
        if (!MoveFileA(temp_exe, staged)) {
            log_msg(LOG_UPDATE, "Win9x: could not stage %s (error %lu) - no update",
                    staged, (unsigned long)GetLastError());
            DeleteFileA(temp_exe);
            return 0;
        }
        if (have_ver && !CopyFileA(ver_path, agent_ver, FALSE))
            log_msg(LOG_UPDATE, "Win9x: staged, but could not write %s (error %lu)",
                    agent_ver, (unsigned long)GetLastError());
        log_msg(LOG_UPDATE, "Win9x: staged version %s as %s - AGENTRUN.BAT installs "
                "it at the next logon; this agent keeps running %s",
                have_ver ? remote_ver : "(no .ver)", staged, AGENT_VERSION);
        return 0;
    }

    /* Write restart batch script */
    _snprintf(bat_path, sizeof(bat_path), "%s\\autoupdate.bat", install_dir);
    bat_path[sizeof(bat_path) - 1] = '\0';

    if (!build_restart_bat(bat_path, install_dir, temp_exe)) {
        log_msg(LOG_UPDATE, "Cannot write restart batch, aborting");
        DeleteFileA(temp_exe);
        return 0;
    }

    /* Launch the batch and shut down */
    log_msg(LOG_UPDATE, "Launching restart batch and shutting down");
    {
        STARTUPINFOA si;
        PROCESS_INFORMATION pi;
        memset(&si, 0, sizeof(si));
        si.cb = sizeof(si);
        si.dwFlags = STARTF_USESHOWWINDOW;
        si.wShowWindow = SW_HIDE;
        memset(&pi, 0, sizeof(pi));

        if (CreateProcessA(NULL, bat_path, NULL, NULL, FALSE,
                           CREATE_NO_WINDOW, NULL, NULL, &si, &pi)) {
            CloseHandle(pi.hProcess);
            CloseHandle(pi.hThread);
        }
    }

    g_running = 0;
    return 0;
}
