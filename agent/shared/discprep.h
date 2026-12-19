/*
 * discprep.h - which installed titles need a disc, and getting their images
 * mounted at startup (agent 1.106.0, DISCPREP).
 *
 * User, 2026-12-19: "have the agent identify at startup the games that
 * require daemon tools and mount those images (battlefield 1942, descent 3
 * and a few others require daemon tools for the cd)".
 *
 * WHAT WAS TRUE BEFORE (measured 2026-12-19):
 *   - Every disc title already mounts its own image at LAUNCH: its
 *     "Play X.bat" is the fleet mount-launcher template
 *     (provisioning/discmount/), which finds DAEMON Tools or WinCDEmu, mounts
 *     _disc\<image>, and checks the volume label and a marker file.
 *   - What was missing was the MOUNTER. .186 (Windows 7) had none, so
 *     HWPROFILE said disc_mount:false and GAMESYNC suppressed every disc
 *     title's Play shortcut there. A silent WinCDEmu install stops at Windows'
 *     "Would you like to install this device software?" (publisher Sysprogs
 *     OU) unless that publisher is already in TrustedPublisher.
 *   - WinCDEmu forgets its mounts at every reboot; DAEMON Tools 3.47 keeps
 *     them (every DT box carried an earlier image in its units that day).
 *   - Windows 7 shows an AutoPlay dialog for each image it sees mounted.
 *   - Descent 3 did not need a disc at all (its 1.4 main.exe has no disc
 *     check); its requires.json said disc_mount anyway, and it was fixed in
 *     the library. "Needs a disc" is read from requires.json, never guessed.
 *
 * SO, at startup, once GAMESYNC is idle:
 *   1. identify: a title in GamesDir needs a disc when its requires.json
 *      names "disc_mount" inside a "requires_capabilities" array (title or
 *      shortcut level) AND its tree carries a _disc\ image;
 *   2. no mounter, Windows Vista or later, a managed box: trust the Sysprogs
 *      driver certificate, then install WinCDEmu from the share, silently.
 *      XP and 9x are not auto-installed: their driver prompt is a policy
 *      dialog this cannot pre-answer;
 *   3. WinCDEmu: switch AutoPlay off for CD drives, then mount each title's
 *      image that is not already in a drive (matched by the image's own
 *      ISO 9660 volume label), keeping DP_LETTER_RESERVE drive letters free;
 *      (DAEMON Tools wins when both are installed - the launchers try it
 *      first, and .124 has both.)
 *   4. DAEMON Tools: report only. Its units keep their mounts and the
 *      launchers swap the disc, so a boot-time mount would only fight them.
 *
 * Win32-free so tests/native/test_discprep.c compiles exactly this.
 */
#ifndef RETRO_DISCPREP_H
#define RETRO_DISCPREP_H

#include <stddef.h>
#include <string.h>
#include <ctype.h>

#ifdef __GNUC__
#define DP_UNUSED __attribute__((unused))
#else
#define DP_UNUSED
#endif

#define DP_REG_ENABLE   "DiscPrep"          /* DWORD 0 = do nothing at all   */
#define DP_REG_INSTALL  "DiscPrepInstall"   /* DWORD 0 = never install one   */
#define DP_REG_MOUNT    "DiscPrepMount"     /* DWORD 0 = identify, no mount  */
#define DP_REG_RESULT   "DiscPrepBoot"      /* REG_SZ  what the last pass did */

#define DP_LETTER_RESERVE 4     /* letters left free for USB sticks, net use */
#define DP_MAX_PREMOUNT   12    /* never more images than this at once       */
/* WinCDEmu on XP held EIGHT drives on .124 (2026-12-19): a 9th, 10th and 11th
 * mounted, read back, and were gone ~30 s later; a fresh 9th then failed
 * outright. Windows 7 (.145, .186) held 12. So on XP the boot mounts stop
 * well short of that, leaving slots for the launchers. */
#define DP_XP_MAX_MOUNTED 5
#define DP_CAP_CDROM      0x20  /* NoDriveTypeAutoRun bit for DRIVE_CDROM    */
#define DP_AUTORUN_DEFAULT 0x91 /* XP and 7 behave as this when it is absent */

/* Case-insensitive bounded compare, both sides NUL-safe. */
static int DP_UNUSED dp_ieq_n(const char *a, const char *b, size_t n)
{
    size_t i;
    for (i = 0; i < n; i++) {
        int ca = tolower((unsigned char)a[i]), cb = tolower((unsigned char)b[i]);
        if (ca != cb) return 0;
        if (!ca) return 1;
    }
    return 1;
}

/*
 * 1 when requires.json declares disc_mount in ANY requires_capabilities
 * array. A mention elsewhere - a "notes" string explaining that the title
 * no longer needs a disc, as Descent 3's does - is not a requirement, which
 * is why this reads the arrays instead of searching for the word.
 * JSON string escapes are honoured so a quote inside a note cannot open a
 * fake array.
 */
static int DP_UNUSED dp_needs_disc(const char *json)
{
    static const char key[] = "\"requires_capabilities\"";
    const char *p = json;
    if (!json) return 0;
    while (*p) {
        if (*p == '"' && strncmp(p, key, sizeof(key) - 1) == 0) {
            const char *q = p + sizeof(key) - 1;
            while (*q == ' ' || *q == '\t' || *q == '\r' || *q == '\n') q++;
            if (*q != ':') { p = q; continue; }
            q++;
            while (*q == ' ' || *q == '\t' || *q == '\r' || *q == '\n') q++;
            if (*q != '[') { p = q; continue; }
            for (q++; *q && *q != ']'; q++) {
                if (*q == '"') {
                    const char *s = ++q;
                    while (*q && *q != '"') { if (*q == '\\' && q[1]) q++; q++; }
                    if ((size_t)(q - s) == 10 && strncmp(s, "disc_mount", 10) == 0)
                        return 1;
                    if (!*q) return 0;
                }
            }
            p = *q ? q + 1 : q;
            continue;
        }
        if (*p == '"') {                /* skip any other string whole */
            p++;
            while (*p && *p != '"') { if (*p == '\\' && p[1]) p++; p++; }
            if (*p) p++;
            continue;
        }
        p++;
    }
    return 0;
}

/*
 * Which file in _disc\ to mount: lower is better, 0 = not an image.
 * A cue sheet beats the .bin it describes (the .bin alone loses the track
 * layout, and DAEMON Tools 3.47 cannot mount a raw .bin at all).
 */
static int DP_UNUSED dp_image_rank(const char *name)
{
    static const char *const ext[] = { ".iso", ".cue", ".ccd", ".mds", ".nrg", ".img", ".bin" };
    size_t n, i;
    if (!name) return 0;
    n = strlen(name);
    for (i = 0; i < sizeof(ext) / sizeof(ext[0]); i++) {
        size_t e = strlen(ext[i]);
        if (n > e && dp_ieq_n(name + n - e, ext[i], e))
            return (int)i + 1;
    }
    return 0;
}

/*
 * The ISO 9660 volume identifier - what Windows shows as the drive's label -
 * from the bytes of the image starting at the Primary Volume Descriptor's
 * sector (sector 16). `buf` holds either a cooked 2048-byte sector (.iso,
 * file offset 32768) or a raw 2352-byte one (.bin/.img, file offset
 * 16 * 2352), whose user data starts 16 bytes in (mode 1) or 24 (mode 2
 * form 1). Trailing spaces are trimmed. Returns 1 and fills out[33].
 */
static int DP_UNUSED dp_pvd_label(const unsigned char *buf, size_t len, char out[33])
{
    static const size_t base[] = { 0, 16, 24 };
    size_t b, i;
    out[0] = '\0';
    for (b = 0; b < 3; b++) {
        const unsigned char *d = buf + base[b];
        if (len < base[b] + 72) continue;
        if (d[0] != 1 || memcmp(d + 1, "CD001", 5) != 0) continue;
        for (i = 0; i < 32; i++)
            out[i] = (d[40 + i] >= 0x20 && d[40 + i] < 0x7f) ? (char)d[40 + i] : ' ';
        out[32] = '\0';
        for (i = 32; i > 0 && out[i - 1] == ' '; i--)
            out[i - 1] = '\0';
        return out[0] != '\0';
    }
    return 0;
}

/*
 * The JOLIET volume name, from a Supplementary Volume Descriptor (type 2,
 * escape %/@ %/C or %/E at byte 88): 16 UCS-2 big-endian characters at
 * byte 40. WINDOWS SHOWS THIS ONE when it exists - Max Payne's PVD says
 * MAX_PAYNE and its drive reads "Max Payne" (.186, 2026-12-19), so a
 * PVD-only match called a good mount a failure. Non-ASCII becomes '?'.
 * Same buffer convention as dp_pvd_label(), for the descriptor's sector.
 */
static int DP_UNUSED dp_joliet_label(const unsigned char *buf, size_t len, char out[33])
{
    static const size_t base[] = { 0, 16, 24 };
    size_t b, i;
    out[0] = '\0';
    for (b = 0; b < 3; b++) {
        const unsigned char *d = buf + base[b];
        if (len < base[b] + 91) continue;
        if (d[0] != 2 || memcmp(d + 1, "CD001", 5) != 0) continue;
        if (d[88] != '%' || d[89] != '/' || (d[90] != '@' && d[90] != 'C' && d[90] != 'E')) continue;
        for (i = 0; i < 16; i++) {
            unsigned hi = d[40 + 2 * i], lo = d[41 + 2 * i];
            out[i] = (hi == 0 && lo >= 0x20 && lo < 0x7f) ? (char)lo : (hi == 0 && lo == 0 ? ' ' : '?');
        }
        out[16] = '\0';
        for (i = 16; i > 0 && out[i - 1] == ' '; i--)
            out[i - 1] = '\0';
        return out[0] != '\0';
    }
    return 0;
}

/* The data file a .cue sheet names: FILE "x.bin" BINARY. 1 = found. */
static int DP_UNUSED dp_cue_file(const char *cue, char *out, size_t cch)
{
    const char *p = cue;
    if (!cue || !cch) return 0;
    out[0] = '\0';
    while (*p) {
        while (*p == ' ' || *p == '\t') p++;
        if (dp_ieq_n(p, "FILE", 4) && (p[4] == ' ' || p[4] == '\t')) {
            const char *s, *e;
            p += 4;
            while (*p == ' ' || *p == '\t') p++;
            if (*p == '"') { s = ++p; e = strchr(s, '"'); }
            else { s = p; e = s; while (*e && *e != ' ' && *e != '\t' && *e != '\r' && *e != '\n') e++; }
            if (!e || e == s || (size_t)(e - s) >= cch) return 0;
            memcpy(out, s, (size_t)(e - s));
            out[e - s] = '\0';
            return 1;
        }
        while (*p && *p != '\n') p++;
        if (*p) p++;
    }
    return 0;
}

/* NoDriveTypeAutoRun with CD-ROM AutoPlay switched off. */
static unsigned long DP_UNUSED dp_autorun_value(int present, unsigned long cur)
{
    return (present ? cur : DP_AUTORUN_DEFAULT) | DP_CAP_CDROM;
}

/* How many images to mount now: what is needed, within the free letters,
 * and on XP (nt_major 5) within DP_XP_MAX_MOUNTED counting the images
 * already mounted. */
static int DP_UNUSED dp_premount_count(int needed, int free_letters, int nt_major, int already)
{
    int room = free_letters - DP_LETTER_RESERVE;
    if (room > DP_MAX_PREMOUNT) room = DP_MAX_PREMOUNT;
    if (nt_major == 5 && room > DP_XP_MAX_MOUNTED - already)
        room = DP_XP_MAX_MOUNTED - already;
    if (needed <= 0 || room <= 0) return 0;
    return needed < room ? needed : room;
}

enum { DP_MOUNTER_NONE = 0, DP_MOUNTER_WINCDEMU, DP_MOUNTER_DT, DP_MOUNTER_OTHER };

/*
 * Should this pass install WinCDEmu? NULL = yes; otherwise why not, worded
 * for the log. `nt_major` is 0 on Windows 9x.
 */
static const char DP_UNUSED *dp_install_refusal(int nt_major, int managed, int mounter,
                                                 int titles_needing, int optout,
                                                 int installer_found, int cert_found)
{
    if (mounter != DP_MOUNTER_NONE) return "a mounter is already installed";
    if (titles_needing <= 0)        return "no installed title needs a disc";
    if (!managed)                   return "this is a modern Windows host - the agent does not manage it";
    if (optout)                     return "DiscPrepInstall=0";
    if (nt_major < 6)               return "Windows XP / 9x: the driver prompt there cannot be pre-answered - install a mounter by hand";
    if (!installer_found)           return "WinCDEmu-4.1.exe is not on the share";
    if (!cert_found)                return "the Sysprogs driver certificate is not on the share - the install would stop at a trust prompt";
    return NULL;
}

#endif /* RETRO_DISCPREP_H */
