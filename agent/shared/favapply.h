/*
 * favapply.h - "are this box's game-server favourites still in the game's
 * config?", decided at GAME LAUNCH by the agent (agent 1.104.0).
 *
 * WHY THE AGENT HAS TO DO THIS AT ALL
 * -----------------------------------
 * Discovery is the host's job and can only be the host's job: querying the
 * UT/Quake masters, probing several hundred internet servers and ranking them
 * is not work a Pentium III does, and the fleet boxes have no route to it. So
 * `scripts/gameindex/sync.py` renders each box's favourites file and UPLOADs
 * it every five minutes.
 *
 * What that push cannot do is survive the game and GAMESYNC:
 *
 *   * GAMESYNC copies the LIBRARY's `autoexec.cfg` / `UT2004.ini` back over
 *     ours whenever the staged file changes - measured on .171, where the
 *     favourites went back to the three the library ships at 00:54 - and the
 *     host only notices at its next pass, which may be minutes after the
 *     player has already launched the game and found an empty list.
 *   * The host REFUSES to write while the game is running (`busy_why`),
 *     because UE1/UE2 rewrite their ini from memory on exit. So a player who
 *     quits and relaunches inside one pass reads a file that was never
 *     updated.
 *   * A box that was switched off all day gets its first push up to five
 *     minutes after it boots. The fleet is powered on demand, so "the player
 *     launches a game in the first minute" is the normal case, not an edge.
 *
 * So the host also STAGES what it rendered (`C:\RETRO_AGENT\FAVS\`), and every
 * staged launcher's FLEETRES.BAT asks the agent to put it back before the game
 * reads its config. That ordering is the whole point: an engine reads its
 * config once at startup, so applying on "I saw the process appear" is a race
 * the agent loses.
 *
 * WHAT IT WILL AND WILL NOT OVERWRITE
 * -----------------------------------
 * The agent does NOT merge. Merging is per-engine (a BEGIN/END block in a
 * Quake cfg, a section rewrite in an Unreal ini, a vdf tree, a binary
 * servercache record) and a second copy of that logic in C would drift from
 * `favorites.py` and start clobbering people's tuning - this project has paid
 * for exactly that shape before. Instead the host stages the finished bytes
 * plus the FINGERPRINTS it is willing to replace: the file as the host last
 * left it, and the earlier states it has rendered from (the library's own copy
 * among them, which is what a GAMESYNC revert puts back).
 *
 *   target fingerprint == the payload's  -> settled, write nothing
 *   target fingerprint in the accept set -> write the payload
 *   anything else                        -> LEAVE IT ALONE
 *
 * The last line is the important one. An unrecognised file is somebody's
 * edit, or a state the host has never seen, and the host - which can read the
 * file, merge properly and re-render - fixes it on its next pass. A launcher
 * hook that guessed here would be a config-destroying bug that only shows up
 * on the boxes people actually play on.
 *
 * A fingerprint is `<length>:<crc32>`, not a cryptographic hash: it is only
 * ever compared against a handful of values we recorded ourselves, length and
 * CRC-32 together make an accidental match vanishingly unlikely, and the
 * agent already carries a CRC-32 (ipx9x.c) while it carries no SHA.
 *
 * Win32-free so tests/native/test_favapply.c compiles the code the agent runs.
 */
#ifndef RETRO_FAVAPPLY_H
#define RETRO_FAVAPPLY_H

#include <string.h>
#include <stdlib.h>

#ifdef __GNUC__
#define FA_UNUSED __attribute__((unused))
#else
#define FA_UNUSED
#endif

#define FA_MAX_ACCEPT 8
#define FA_PATH 260

/* One staged target: the file to fix, the bytes to put in it, and the states
 * we may replace. */
typedef struct {
    char gamedir[FA_PATH];      /* the title's install folder */
    char target[FA_PATH];       /* the file the game reads */
    char payload[FA_PATH];      /* our staged copy of the finished file */
    unsigned long want_len;
    unsigned long want_crc;
    int naccept;
    unsigned long acc_len[FA_MAX_ACCEPT];
    unsigned long acc_crc[FA_MAX_ACCEPT];
} fa_entry_t;

/* What to do about one target. */
#define FA_SETTLED   0   /* already exactly our bytes */
#define FA_WRITE     1   /* a state we put there, or rendered from: replace it */
#define FA_FOREIGN   2   /* someone else's content - leave it, the host re-renders */
#define FA_NO_TARGET 3   /* not there: the host creates files, a launcher never does */

/* --- CRC-32 (the usual reflected polynomial, table-free) ------------------ */

FA_UNUSED static unsigned long fa_crc32(unsigned long crc,
                                        const unsigned char *buf, unsigned long n)
{
    unsigned long i;
    int k;
    crc = crc ^ 0xFFFFFFFFUL;
    for (i = 0; i < n; i++) {
        crc ^= (unsigned long)buf[i];
        for (k = 0; k < 8; k++)
            crc = (crc >> 1) ^ (0xEDB88320UL & (unsigned long)(-(long)(crc & 1)));
    }
    return (crc ^ 0xFFFFFFFFUL) & 0xFFFFFFFFUL;
}

/* --- paths ---------------------------------------------------------------- */

FA_UNUSED static char fa_norm_ch(char c)
{
    if (c == '/') return '\\';
    if (c >= 'A' && c <= 'Z') return (char)(c - 'A' + 'a');
    return c;
}

/* Is `a` the same folder as `b`, or one of them inside the other?
 *
 * Both directions on purpose. FLEETRES.BAT passes the directory the LAUNCHER
 * sits in, which for the Unreal family is `<title>\System`, a level below the
 * install folder the index records; and a Quake III launcher sits in the
 * install folder while its target is under `baseq3\`. Matching only one way
 * silently applies nothing for half the library. */
FA_UNUSED static int fa_dir_matches(const char *a, const char *b)
{
    unsigned i = 0, la, lb;
    if (!a || !b || !*a || !*b) return 0;
    while (a[i] && b[i] && fa_norm_ch(a[i]) == fa_norm_ch(b[i]))
        i++;
    la = (unsigned)strlen(a);
    lb = (unsigned)strlen(b);
    while (la > 1 && fa_norm_ch(a[la - 1]) == '\\') la--;
    while (lb > 1 && fa_norm_ch(b[lb - 1]) == '\\') lb--;
    if (i >= la && i >= lb) return 1;                  /* identical */
    if (i >= la && i < lb) return fa_norm_ch(b[i]) == '\\';
    if (i >= lb && i < la) return fa_norm_ch(a[i]) == '\\';
    return 0;
}

/* Clean up the folder a LAUNCHER passed us.
 *
 * `%~dp0` always ends with a backslash, so FLEETRES.BAT's `"%~dp0"` reaches
 * argv as `C:\Games\Quake3-TeamArena"` - the trailing backslash escapes the
 * closing quote, and every CRT's command-line parser hands the quote through
 * as part of the argument. Measured on .240 (2026-12-15): without this the
 * launch pass considered 0 of 8 staged targets and reported success, which is
 * this project's signature failure exactly.
 */
FA_UNUSED static void fa_trim_dir(char *s)
{
    unsigned n;
    char *p = s;
    if (!s) return;
    while (*p == ' ' || *p == '\t' || *p == '"')
        p++;
    if (p != s) memmove(s, p, strlen(p) + 1);
    n = (unsigned)strlen(s);
    while (n && (s[n - 1] == ' ' || s[n - 1] == '\t' || s[n - 1] == '"' ||
                 s[n - 1] == '\r' || s[n - 1] == '\n'))
        s[--n] = 0;
    /* keep `C:\` a path, not a bare drive letter */
    while (n > 3 && (s[n - 1] == '\\' || s[n - 1] == '/'))
        s[--n] = 0;
}

/* --- the index file ------------------------------------------------------- */

/* `<gamedir>\t<target>\t<payload>\t<len>:<crc>\t<len>:<crc>,...`
 * Returns 1 when the line is a usable entry, 0 for a blank/comment/malformed
 * one. A malformed line is skipped, never guessed at. */
FA_UNUSED static int fa_parse_line(const char *line, fa_entry_t *e)
{
    const char *f[5];
    int nf = 0;
    const char *p = line, *q;
    unsigned len;
    char buf[64];
    const char *a;

    if (!line || !e) return 0;
    while (*p == ' ' || *p == '\t') p++;
    if (!*p || *p == '#' || *p == ';') return 0;

    memset(e, 0, sizeof(*e));
    q = p;
    while (nf < 5) {
        const char *t = strchr(q, '\t');
        f[nf++] = q;
        if (!t) break;
        q = t + 1;
    }
    if (nf < 4) return 0;

#define FA_COPY(dst, src)                                                   \
    do {                                                                    \
        const char *s_ = (src), *e_ = strchr(s_, '\t');                     \
        unsigned n_ = e_ ? (unsigned)(e_ - s_) : (unsigned)strlen(s_);      \
        while (n_ && (s_[n_ - 1] == '\r' || s_[n_ - 1] == '\n' ||           \
                      s_[n_ - 1] == ' ')) n_--;                             \
        if (n_ >= sizeof(dst)) return 0;                                    \
        memcpy((dst), s_, n_); (dst)[n_] = 0;                               \
    } while (0)

    FA_COPY(e->gamedir, f[0]);
    FA_COPY(e->target, f[1]);
    FA_COPY(e->payload, f[2]);
    if (!e->gamedir[0] || !e->target[0] || !e->payload[0]) return 0;

    FA_COPY(buf, f[3]);
    a = strchr(buf, ':');
    if (!a) return 0;
    e->want_len = strtoul(buf, NULL, 10);
    e->want_crc = strtoul(a + 1, NULL, 16);

    if (nf >= 5) {
        char list[64 * FA_MAX_ACCEPT];
        const char *s = f[4];
        const char *end = strchr(s, '\t');
        len = end ? (unsigned)(end - s) : (unsigned)strlen(s);
        if (len >= sizeof(list)) len = sizeof(list) - 1;
        memcpy(list, s, len);
        list[len] = 0;
        s = list;
        while (*s && e->naccept < FA_MAX_ACCEPT) {
            const char *comma = strchr(s, ',');
            const char *colon = strchr(s, ':');
            if (!colon || (comma && colon > comma)) break;
            e->acc_len[e->naccept] = strtoul(s, NULL, 10);
            e->acc_crc[e->naccept] = strtoul(colon + 1, NULL, 16);
            e->naccept++;
            if (!comma) break;
            s = comma + 1;
        }
    }
#undef FA_COPY
    return 1;
}

/* --- the decision --------------------------------------------------------- */

FA_UNUSED static int fa_decide(const fa_entry_t *e, int target_present,
                               unsigned long cur_len, unsigned long cur_crc)
{
    int i;
    if (!target_present) return FA_NO_TARGET;
    if (cur_len == e->want_len && cur_crc == e->want_crc) return FA_SETTLED;
    for (i = 0; i < e->naccept; i++)
        if (cur_len == e->acc_len[i] && cur_crc == e->acc_crc[i])
            return FA_WRITE;
    return FA_FOREIGN;
}

FA_UNUSED static const char *fa_verdict_name(int v)
{
    switch (v) {
    case FA_SETTLED:   return "settled";
    case FA_WRITE:     return "restored";
    case FA_FOREIGN:   return "foreign";
    case FA_NO_TARGET: return "no-target";
    default:           return "?";
    }
}

#endif /* RETRO_FAVAPPLY_H */
