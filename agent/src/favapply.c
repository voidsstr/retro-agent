/*
 * favapply.c - FAVAPPLY: put this box's staged game-server favourites back
 * into the game's own config, at GAME LAUNCH (agent 1.104.0).
 *
 * The decisions, and the whole argument for why the agent does this at all,
 * are in agent/shared/favapply.h. This file is the file I/O, the command and
 * the `-fav` CLI mode that a staged launcher's FLEETRES.BAT calls.
 *
 * WHAT IT TOUCHES: only the files named in C:\RETRO_AGENT\FAVS\FAVS.TXT, which
 * the host's favourites agent writes, and only when the file on disk still
 * carries a fingerprint the host recorded. Anything else is LEFT ALONE - see
 * the header. It creates nothing, deletes nothing and spawns no child.
 *
 * WIN9x SAFE: CreateFileA / ReadFile / WriteFile / FlushFileBuffers /
 * GetFileAttributesA only - all already imported, all proven on .243. No new
 * DLL, no thread of its own.
 *
 * THE CLI MODE EXISTS BECAUSE A .BAT CANNOT SPEAK THE PROTOCOL. FLEETRES.BAT
 * runs `retro_agent.exe -fav "<dir>"`, which must be handled in main() BEFORE
 * the single-instance mutex, or the second process exits without doing
 * anything while reporting success to the launcher.
 */
#include "handlers.h"
#include "protocol.h"
#include "util.h"
#include "log.h"
#include "hostpolicy.h"
#include "../shared/favapply.h"

#include <windows.h>
#include <string.h>
#include <stdio.h>

#define LOG_FAV "FAVAPPLY"

#define FAV_DIR   "C:\\RETRO_AGENT\\FAVS"
#define FAV_INDEX FAV_DIR "\\FAVS.TXT"
#define FAV_MAX_INDEX (64 * 1024)

/* ---- small file helpers -------------------------------------------------- */

/* Reads a whole file into a HeapAlloc'd buffer. Returns NULL when it is not
 * there OR cannot be read - the caller must tell those apart itself, because
 * "missing" and "unreadable" mean opposite things here (see favapply.h). */
static unsigned char *fav_read(const char *path, DWORD *len, int *present)
{
    HANDLE h;
    DWORD size, got = 0;
    unsigned char *buf;

    *len = 0;
    if (present) *present = 0;
    h = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE,
                    NULL, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE)
        return NULL;
    if (present) *present = 1;
    size = GetFileSize(h, NULL);
    if (size == INVALID_FILE_SIZE || size > FAV_MAX_INDEX * 8) {
        CloseHandle(h);
        return NULL;
    }
    buf = (unsigned char *)HeapAlloc(GetProcessHeap(), 0, size + 1);
    if (!buf) { CloseHandle(h); return NULL; }
    if (!ReadFile(h, buf, size, &got, NULL) || got != size) {
        HeapFree(GetProcessHeap(), 0, buf);
        CloseHandle(h);
        return NULL;
    }
    CloseHandle(h);
    buf[size] = 0;
    *len = size;
    return buf;
}

static int fav_write(const char *path, const unsigned char *buf, DWORD len)
{
    HANDLE h;
    DWORD put = 0;
    DWORD attr = GetFileAttributesA(path);

    if (attr != INVALID_FILE_ATTRIBUTES && (attr & FILE_ATTRIBUTE_READONLY))
        SetFileAttributesA(path, attr & ~FILE_ATTRIBUTE_READONLY);
    h = CreateFileA(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS,
                    FILE_ATTRIBUTE_NORMAL, NULL);
    if (h == INVALID_HANDLE_VALUE)
        return 0;
    if (!WriteFile(h, buf, len, &put, NULL) || put != len) {
        CloseHandle(h);
        return 0;
    }
    FlushFileBuffers(h);
    CloseHandle(h);
    return 1;
}

/* ---- one pass ------------------------------------------------------------ */

typedef struct {
    int entries;        /* index lines that parsed */
    int considered;     /* ...that matched the folder asked about */
    int settled;
    int restored;
    int foreign;
    int no_target;
    int failed;
    int index_present;
    char first_problem[200];
} fav_sum_t;

/* `only_dir` NULL = every staged target on the box. */
static int favapply_run(const char *only_dir, fav_sum_t *sum)
{
    unsigned char *index;
    DWORD ilen;
    char *line, *next;
    int present = 0;

    memset(sum, 0, sizeof(*sum));
    index = fav_read(FAV_INDEX, &ilen, &present);
    sum->index_present = present;
    if (!index) {
        if (!present)
            /* Nothing staged for this box yet. Not a fault: the host stages
             * on its first successful pass, and a box that has never been
             * claimed has nothing to put back. */
            return 1;
        safe_strncpy(sum->first_problem, "FAVS.TXT is there but could not be read",
                     sizeof(sum->first_problem));
        return 0;
    }

    for (line = (char *)index; line && *line; line = next) {
        fa_entry_t e;
        unsigned char *cur;
        DWORD clen;
        int tpresent = 0, verdict;
        unsigned long ccrc = 0;
        unsigned char *payload;
        DWORD plen;

        next = strchr(line, '\n');
        if (next) { *next = 0; next++; }

        if (!fa_parse_line(line, &e))
            continue;
        sum->entries++;
        if (only_dir && *only_dir && !fa_dir_matches(e.gamedir, only_dir))
            continue;
        sum->considered++;

        cur = fav_read(e.target, &clen, &tpresent);
        if (tpresent && !cur) {
            /* Readable-file rule, same as the host's: never write where we
             * could not read, or "unreadable" silently becomes "replace it". */
            sum->failed++;
            if (!sum->first_problem[0])
                _snprintf(sum->first_problem, sizeof(sum->first_problem) - 1,
                          "%s could not be read - left alone", e.target);
            continue;
        }
        if (cur)
            ccrc = fa_crc32(0, cur, clen);
        verdict = fa_decide(&e, tpresent, clen, ccrc);
        if (cur) HeapFree(GetProcessHeap(), 0, cur);

        if (verdict == FA_SETTLED) { sum->settled++; continue; }
        if (verdict == FA_NO_TARGET) { sum->no_target++; continue; }
        if (verdict == FA_FOREIGN) {
            sum->foreign++;
            log_msg(LOG_FAV, "%s is not a state we wrote (%lu B, crc %08lX) - "
                    "left alone; the host re-renders it on its next pass",
                    e.target, (unsigned long)clen, ccrc);
            continue;
        }

        payload = fav_read(e.payload, &plen, NULL);
        if (!payload || plen != e.want_len ||
            fa_crc32(0, payload, plen) != e.want_crc) {
            /* A staged payload that is not the bytes the index describes is a
             * torn or half-written stage. Refuse it rather than put unknown
             * bytes in a game's config. */
            if (payload) HeapFree(GetProcessHeap(), 0, payload);
            sum->failed++;
            if (!sum->first_problem[0])
                _snprintf(sum->first_problem, sizeof(sum->first_problem) - 1,
                          "%s does not match its index fingerprint - not applied",
                          e.payload);
            continue;
        }
        if (fav_write(e.target, payload, plen)) {
            sum->restored++;
            log_msg(LOG_FAV, "restored %lu B of favourites -> %s",
                    (unsigned long)plen, e.target);
        } else {
            sum->failed++;
            if (!sum->first_problem[0])
                _snprintf(sum->first_problem, sizeof(sum->first_problem) - 1,
                          "could not write %s (error %lu)", e.target,
                          (unsigned long)GetLastError());
        }
        HeapFree(GetProcessHeap(), 0, payload);
    }

    HeapFree(GetProcessHeap(), 0, index);
    return sum->failed == 0;
}

/* ---- the launcher's entry point ------------------------------------------ */

/* `retro_agent.exe -fav [dir]`. Deliberately quiet and always exit 0: a
 * launcher must start the game whatever happened here. The detail goes to the
 * agent's own log and to FAVAPPLY's reply. */
int favapply_cli(const char *dir)
{
    fav_sum_t s;
    char clean[FA_PATH];

    safe_strncpy(clean, dir ? dir : "", sizeof(clean));
    fa_trim_dir(clean);
    dir = clean;
    favapply_run(*clean ? clean : NULL, &s);
    log_msg(LOG_FAV, "launch pass%s%s: %d considered of %d staged, %d restored, "
            "%d settled, %d foreign, %d no-target, %d failed%s%s",
            dir && *dir ? " for " : "", dir && *dir ? dir : "",
            s.considered, s.entries, s.restored, s.settled, s.foreign,
            s.no_target, s.failed,
            s.first_problem[0] ? " - " : "", s.first_problem);
    log_flush();
    return 0;
}

/* ---- FAVAPPLY [dir] ------------------------------------------------------ */

void handle_favapply(SOCKET sock, const char *args)
{
    fav_sum_t s;
    char dirbuf[FA_PATH];
    const char *dir = dirbuf;
    json_t j;
    char *out;

    safe_strncpy(dirbuf, args ? args : "", sizeof(dirbuf));
    fa_trim_dir(dirbuf);
    if (!host_manages_this_box()) {
        send_error_response(sock, "FAVAPPLY: this is a modern Windows host - the "
                                  "agent does not manage it");
        return;
    }

    favapply_run(*dir ? dir : NULL, &s);

    json_init(&j);
    json_object_start(&j);
    json_kv_str(&j, "index", FAV_INDEX);
    json_kv_bool(&j, "index_present", s.index_present);
    json_kv_str(&j, "scope", *dir ? dir : "(every staged target)");
    json_kv_int(&j, "staged", s.entries);
    json_kv_int(&j, "considered", s.considered);
    json_kv_int(&j, "restored", s.restored);
    json_kv_int(&j, "settled", s.settled);
    json_kv_int(&j, "foreign", s.foreign);
    json_kv_int(&j, "no_target", s.no_target);
    json_kv_int(&j, "failed", s.failed);
    if (s.first_problem[0])
        json_kv_str(&j, "problem", s.first_problem);
    json_object_end(&j);
    out = json_finish(&j);
    if (out) {
        send_text_response(sock, out);
        HeapFree(GetProcessHeap(), 0, out);
    } else {
        send_error_response(sock, "FAVAPPLY: out of memory");
    }
}
