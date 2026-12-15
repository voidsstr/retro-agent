/* dxprereq.h - a staged title's DirectX PREREQUISITE (agent 1.103.0).
 *
 * WHY THIS EXISTS. The user, 2026-12-15: "make sure that when half life is
 * installed it also installs the right direct x version - this computer needs
 * direct x 6 to run half life". GAMESYNC copied a title and merged its
 * install.reg, but nothing anywhere could say "this game needs DirectX N" or
 * install it - a Windows 95 / 98 FE box (DirectX 5 or none) would get
 * Half-Life's tree and a game that dies at its first DirectDraw call.
 *
 * THE CONTRACT. A title's requires.json may carry, at TITLE level:
 *
 *     "min_directx":    "4.06.02.0436",     the registry form, see below
 *     "directx_redist": "DirectX61"         a folder under <library>\_redist\
 *
 * and <library>\_redist\<name>\redist.txt describes that redistributable:
 *
 *     version<TAB>4.06.02.0436              what it installs
 *     run<TAB>DIRECTX\DXCORE.EXE            relative to the redist folder
 *                                           (never DXSETUP itself - see the
 *                                           DXCORE section at the end)
 *     max_os<TAB>win9x                      the OS family it is FOR
 *
 * The version is HKLM\SOFTWARE\Microsoft\DirectX "Version" exactly as Windows
 * writes it (DirectX 6.0 = 4.06.00.0318, 6.1 = 4.06.02.0436, Windows 98 SE's
 * 6.1a = 4.06.03.0518, 7.0 = 4.07.00.0700, 9.0c = 4.09.00.0904). The marketing
 * name does not map onto it mechanically (6.1 is 4.06.02), so the registry
 * form is the only unambiguous one; notes carry the name.
 *
 * WHAT IT NEVER DOES:
 *   - install over a NEWER runtime: DirectX never downgrades, and a 1999
 *     installer run on a DX9 box at best wastes a minute;
 *   - run a redist on an OS it is not for (a DX6 setup on XP);
 *   - block the title: the tree, install.reg and shortcuts deploy whatever
 *     happens here, and every outcome is logged by name (fail-open, like the
 *     gate - a box that silently lost a game would be worse);
 *   - reboot: DirectX takes effect at the next restart, which GAMESYNC
 *     reports (dx_reboot_pending) and leaves to the operator.
 *
 * Pure C, no Windows headers, so tests/native/test_dxprereq.c compiles it.
 */
#ifndef RETRO_DXPREREQ_H
#define RETRO_DXPREREQ_H

#include <string.h>
#include <stdlib.h>

#if defined(__GNUC__)
#  define DX_FN static __attribute__((unused))
#else
#  define DX_FN static
#endif

#define DX_VER_MAX     24     /* "4.06.02.0436" is 12 */
#define DX_NAME_MAX    48     /* a _redist folder name */
#define DX_RUN_MAX     200    /* the run line */

/* Parse "a.b.c.d" (fewer parts allowed: "4.09" = 4.09.0.0). Returns 1 when
 * at least two numeric parts were read and nothing else follows. */
DX_FN int dx_ver_parse(const char *s, unsigned v[4])
{
    int n = 0;
    v[0] = v[1] = v[2] = v[3] = 0;
    if (!s)
        return 0;
    while (*s == ' ')
        s++;
    while (n < 4) {
        char *e;
        unsigned long x;
        if (*s < '0' || *s > '9')
            return 0;
        x = strtoul(s, &e, 10);
        v[n++] = (unsigned)x;
        s = e;
        if (*s != '.')
            break;
        s++;
    }
    while (*s == ' ' || *s == '\r' || *s == '\n')
        s++;
    return (*s == 0 && n >= 2) ? 1 : 0;
}

/* <0, 0, >0 like strcmp. Unparsable sorts lowest. */
DX_FN int dx_ver_cmp(const char *a, const char *b)
{
    unsigned va[4], vb[4];
    int pa = dx_ver_parse(a, va), pb = dx_ver_parse(b, vb), i;
    if (!pa || !pb)
        return pa - pb;
    for (i = 0; i < 4; i++)
        if (va[i] != vb[i])
            return va[i] < vb[i] ? -1 : 1;
    return 0;
}

/* A _redist folder name: one path component, letters/digits/-/_ only. It is
 * joined onto the library path, so "..\x" must never get through. */
DX_FN int dx_name_ok(const char *s)
{
    size_t n = 0;
    if (!s || !*s)
        return 0;
    for (; *s; s++, n++) {
        char c = *s;
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
              (c >= '0' && c <= '9') || c == '-' || c == '_'))
            return 0;
    }
    return n < DX_NAME_MAX;
}

typedef struct {
    char version[DX_VER_MAX];
    char run[DX_RUN_MAX];        /* "<relative exe> [args]" */
    char max_os[16];             /* "win9x", "" = any */
} dx_redist_t;

/* Parse redist.txt (TAB-separated key/value lines, # comments). Returns 1
 * when it names a parsable version and a run line whose program part is a
 * plain relative path (no drive, no leading \, no ..). */
DX_FN int dx_redist_parse(const char *text, dx_redist_t *r)
{
    const char *p = text;
    unsigned vtmp[4];
    memset(r, 0, sizeof(*r));
    if (!text)
        return 0;
    while (*p) {
        const char *eol = p, *tab;
        while (*eol && *eol != '\n')
            eol++;
        tab = p;
        while (tab < eol && *tab != '\t')
            tab++;
        if (*p != '#' && tab < eol) {
            size_t klen = (size_t)(tab - p), vlen;
            const char *v = tab + 1, *ve = eol;
            char *dst = 0;
            size_t cap = 0;
            while (ve > v && (ve[-1] == '\r' || ve[-1] == ' '))
                ve--;
            vlen = (size_t)(ve - v);
            if (klen == 7 && !memcmp(p, "version", 7)) { dst = r->version; cap = sizeof(r->version); }
            else if (klen == 3 && !memcmp(p, "run", 3)) { dst = r->run; cap = sizeof(r->run); }
            else if (klen == 6 && !memcmp(p, "max_os", 6)) { dst = r->max_os; cap = sizeof(r->max_os); }
            if (dst) {
                if (vlen >= cap)
                    return 0;            /* truncating a run line is never right */
                memcpy(dst, v, vlen);
                dst[vlen] = 0;
            }
        }
        p = *eol ? eol + 1 : eol;
    }
    if (!dx_ver_parse(r->version, vtmp) || !r->run[0])
        return 0;
    /* the program part: relative, inside the redist folder */
    {
        const char *q = r->run;
        size_t i;
        if (q[0] == '\\' || q[0] == '/' || (q[0] && q[1] == ':'))
            return 0;
        for (i = 0; q[i] && q[i] != ' '; i++)
            if (q[i] == '.' && q[i + 1] == '.')
                return 0;
    }
    return 1;
}

enum {
    DX_NONE = 0,        /* the title states no DirectX requirement */
    DX_MET,             /* the box already has it (or newer) */
    DX_INSTALL,         /* run the redist */
    DX_BAD_REQ,         /* min_directx unparsable / bad redist name */
    DX_NO_REDIST,       /* below the minimum and nothing to install it with */
    DX_REDIST_SHORT,    /* the redist installs less than the title needs */
    DX_WRONG_OS         /* below the minimum, redist is for another OS */
};

DX_FN const char *dx_decision_name(int d)
{
    switch (d) {
    case DX_NONE:         return "none";
    case DX_MET:          return "met";
    case DX_INSTALL:      return "install";
    case DX_BAD_REQ:      return "bad-requirement";
    case DX_NO_REDIST:    return "no-redist";
    case DX_REDIST_SHORT: return "redist-too-old";
    case DX_WRONG_OS:     return "wrong-os";
    }
    return "?";
}

/*
 * The decision. `box_ver` is the registry Version ("" = absent: a Windows 95
 * box with no DirectX at all, which needs it most). `os_is_9x` is 1 on 95/98/
 * ME, 0 on NT, -1 unknown. `r` may be 0 when the title names no redist or its
 * redist.txt could not be read.
 */
DX_FN int dx_decide(const char *min_ver, const char *box_ver, int os_is_9x,
                    const dx_redist_t *r)
{
    unsigned tmp[4];
    if (!min_ver || !*min_ver)
        return DX_NONE;
    if (!dx_ver_parse(min_ver, tmp))
        return DX_BAD_REQ;
    if (box_ver && *box_ver && dx_ver_cmp(box_ver, min_ver) >= 0)
        return DX_MET;
    /* An NT box reports 4.08/4.09 from XP on; one below the bar is a box
     * whose registry is odd, and no 9x-era redist belongs on it. */
    if (!r)
        return DX_NO_REDIST;
    if (dx_ver_cmp(r->version, min_ver) < 0)
        return DX_REDIST_SHORT;
    if (!strcmp(r->max_os, "win9x") && os_is_9x != 1)
        return DX_WRONG_OS;
    return DX_INSTALL;
}

/*
 * DXCORE.EXE (agent/tools/dxcore.c) - the run line of _redist\DirectX61.
 *
 * WHY. Measured in the Win98 SE build VM, 2026-12-15: DirectX 6.1's DXSETUP.EXE
 * knows exactly four command words (lstrcmpiA against its whole command line):
 * "install" and "reinstall" (DirectSetup flags 0x10018 / 0x10098: the runtime
 * AND Microsoft's display + sound drivers, through its own message boxes),
 * "restore" (the restore-drivers dialog) and "unattendedcore". ANY other
 * argument - "/silent", which this redist.txt named - returns -1 at once and
 * installs nothing. "unattendedcore" is the silent one, DirectXSetupA(NULL,
 * NULL, 0x40010000): runtime only, no UI. It installed 6.1 in under 15 s - and
 * then, because DirectSetup answered 1 (restart needed), DXSETUP called
 * ExitWindowsEx(EWX_REBOOT): the VM began shutting down mid-sync and stopped
 * only at a console program's "You must quit this program" prompt.
 *
 * So GAMESYNC runs DXCORE.EXE, which makes DXSETUP's unattended call and
 * NEVER restarts: it exits with DirectXSetupA's own answer and the agent
 * reports dx_reboot_pending. The callback answers DirectSetup's questions
 * with no UI - this function - and every question is logged to
 * %TEMP%\DXCORE.LOG with the answer given.
 *
 *   status message (msgtype 0) ......... 0, as DXSETUP's own callback returns
 *   MB_OK .............................. IDOK
 *   MB_OKCANCEL ........................ IDOK only to BEGIN_INSTALL(_RUNTIME):
 *                                        the install the title asked for;
 *                                        IDCANCEL to anything else
 *   MB_YESNO / MB_YESNOCANCEL .......... IDNO: never replace a driver, never
 *                                        restart, never overwrite on a guess
 *   MB_ABORTRETRYIGNORE ................ IDABORT: a copy error fails loudly
 *                                        (the registry check then says so)
 *   MB_RETRYCANCEL / anything else ..... IDCANCEL
 */
#define DX_DSETUP_FLAGS_UNATTENDED_CORE 0x40010000UL  /* DXSETUP "unattendedcore" */
#define DX_CB_BEGIN_INSTALL          13   /* DSETUP_CB_MSG_BEGIN_INSTALL */
#define DX_CB_BEGIN_INSTALL_RUNTIME  14   /* DSETUP_CB_MSG_BEGIN_INSTALL_RUNTIME */
#define DX_IDOK     1
#define DX_IDCANCEL 2
#define DX_IDABORT  3
#define DX_IDNO     7

DX_FN int dx_setup_answer(unsigned long reason, unsigned long msgtype)
{
    if (msgtype == 0)
        return 0;
    switch (msgtype & 0x0FUL) {               /* MB_TYPEMASK */
    case 0x0UL:                               /* MB_OK */
        return DX_IDOK;
    case 0x1UL:                               /* MB_OKCANCEL */
        return (reason == DX_CB_BEGIN_INSTALL || reason == DX_CB_BEGIN_INSTALL_RUNTIME)
               ? DX_IDOK : DX_IDCANCEL;
    case 0x2UL:                               /* MB_ABORTRETRYIGNORE */
        return DX_IDABORT;
    case 0x3UL:                               /* MB_YESNOCANCEL */
    case 0x4UL:                               /* MB_YESNO */
        return DX_IDNO;
    default:                                  /* MB_RETRYCANCEL, unknown */
        return DX_IDCANCEL;
    }
}

/*
 * DXCORE NEVER RUNS DIRECTSETUP FROM A NETWORK PATH (DXCORE 2, 2026-12-15).
 *
 * GAMESYNC runs the redist where it lies - <library>\_redist\<name>\, which on
 * every fleet box is \\192.168.1.122\files\... - and DirectX 7's DirectSetup
 * cannot install from there. Measured in the Win98 SE build VM, same files:
 *   from \\192.168.1.122\...\DirectX7\DIRECTX  DXCORE crashed inside the
 *       redist's SETUPAPI.DLL ("illegal operation") and DX7's own
 *       DXSETUP /silent returned at once - nothing installed either way;
 *   from C:\DX7L (a local copy)                DXCORE installed 7.0 in ~50 s,
 *       DirectXSetupA = 1, no question asked - and the same on .243.
 * The DirectX 6.1 proof never saw this: it ran from a library on a local disk
 * (D:\MINILIB). So DXCORE, started from anywhere that is not a FIXED disk,
 * copies its own folder to %TEMP%\DXCORE.TMP, runs that copy as
 * "DXCORE.EXE /local" - the exact configuration proven twice - waits, deletes
 * the copy and exits with the child's code. These two decide it; GetDriveType
 * gives the drive type (DRIVE_FIXED 3, DRIVE_RAMDISK 6 count as local).
 */
#define DX_DRIVE_FIXED   3
#define DX_DRIVE_RAMDISK 6

DX_FN int dx_needs_local_copy(const char *dir, unsigned drive_type)
{
    if (!dir || !dir[0])
        return 0;
    if ((dir[0] == '\\' || dir[0] == '/') && (dir[1] == '\\' || dir[1] == '/'))
        return 1;                             /* UNC: \\server\share\... */
    return drive_type != DX_DRIVE_FIXED && drive_type != DX_DRIVE_RAMDISK;
}

/* Is "/local" (any case) a separate word of this command line? The program
 * name may be quoted and may contain spaces; a word "/localx" does not count. */
DX_FN int dx_cmdline_has_local(const char *cl)
{
    const char *p = cl;
    if (!p)
        return 0;
    while (*p) {
        if (*p == '"') {                      /* skip a quoted run */
            p++;
            while (*p && *p != '"')
                p++;
            if (*p)
                p++;
            continue;
        }
        if ((p == cl || p[-1] == ' ' || p[-1] == '\t' || p[-1] == '"') && p[0] == '/' &&
            (p[1] | 0x20) == 'l' && (p[2] | 0x20) == 'o' && (p[3] | 0x20) == 'c' &&
            (p[4] | 0x20) == 'a' && (p[5] | 0x20) == 'l' &&
            (p[6] == 0 || p[6] == ' ' || p[6] == '\t' || p[6] == '\r' || p[6] == '\n'))
            return 1;
        p++;
    }
    return 0;
}

/*
 * DXCORE.LST - EXACTLY WHAT DXCORE COPIES (DXCORE 2, 2026-12-15).
 * DXCORE 2's first rehearsals from the share copied 771 of DirectX 6.1's 1,469
 * files and called the copy complete: Win98's network client dropped the SMB
 * session (error 55) mid-copy, the read was resumed - and the folder listing
 * that was open at the time just ENDED, with ERROR_NO_MORE_FILES. Over this
 * link a listing cannot tell a short folder from a whole one. So the publisher
 * lists the folder once, on the host (scripts/fleet/dxmanifest.py), into
 * DIRECTX\DXCORE.LST, and DXCORE copies exactly that, checking every file
 * against the share and the totals against the end line:
 *     # comments
 *     <bytes><TAB><path relative to the folder, '\' or '/'>
 *     end<TAB><file count><TAB><total bytes>
 * A file with no end line was cut short and is read again.
 * A listed path has at most DX_LST_SEGS_MAX parts (4 folders and the file):
 * DXCORE deletes its copy with a bounded walk of exactly that depth, so a
 * deeper path would leave files in %TEMP% on every box it ran on.
 */
#define DX_LST_PATH_MAX 200
#define DX_LST_SEGS_MAX 5

DX_FN int dx_lst_dots(const char *seg_end, int seg)
{
    return (seg == 1 && seg_end[-1] == '.') ||
           (seg == 2 && seg_end[-1] == '.' && seg_end[-2] == '.');
}

/* a path inside the folder: relative, no drive, no "." or ".." segment, no
 * empty segment, no wildcard or control character, under DX_LST_PATH_MAX,
 * at most DX_LST_SEGS_MAX parts */
DX_FN int dx_lst_path_ok(const char *p)
{
    int i, seg = 0, parts = 1;

    if (!p || !p[0] || p[0] == '\\' || p[0] == '/')
        return 0;
    for (i = 0; p[i]; i++) {
        char c = p[i];
        if (i >= DX_LST_PATH_MAX)
            return 0;
        if ((unsigned char)c < 32 || c == ':' || c == '*' || c == '?' || c == '"' ||
            c == '<' || c == '>' || c == '|')
            return 0;
        if (c == '\\' || c == '/') {
            if (seg == 0 || dx_lst_dots(p + i, seg) || ++parts > DX_LST_SEGS_MAX)
                return 0;
            seg = 0;
            continue;
        }
        seg++;
    }
    return seg != 0 && !dx_lst_dots(p + i, seg);
}

/* a decimal number that fits 32 bits; advances *s past it */
DX_FN int dx_lst_num(const char **s, unsigned long *out)
{
    unsigned long v = 0;
    int n = 0;

    while (**s >= '0' && **s <= '9') {
        unsigned long d = (unsigned long)(**s - '0');
        if (v > (0xFFFFFFFFUL - d) / 10UL)
            return 0;
        v = v * 10UL + d;
        (*s)++;
        n++;
    }
    if (!n)
        return 0;
    *out = v;
    return 1;
}

/* One line of DXCORE.LST, NUL-terminated (a trailing CR is dropped in place):
 *   0  blank or a comment
 *   1  a file: *a = its bytes, *path points INTO line, '/' turned into '\'
 *   2  the end line: *a = the file count, *b = the total bytes
 *  -1  anything else - the whole list is refused */
DX_FN int dx_lst_line(char *line, unsigned long *a, unsigned long *b, char **path)
{
    const char *s;
    char *e;

    if (!line)
        return -1;
    for (e = line; *e; e++)
        ;
    if (e > line && e[-1] == '\r')
        *--e = 0;
    if (!line[0] || line[0] == '#')
        return 0;
    if (line[0] == 'e' && line[1] == 'n' && line[2] == 'd' && line[3] == '\t') {
        s = line + 4;
        if (!dx_lst_num(&s, a) || *s++ != '\t' || !dx_lst_num(&s, b) || *s)
            return -1;
        return 2;
    }
    s = line;
    if (!dx_lst_num(&s, a) || *s != '\t')
        return -1;
    *path = line + (s - line) + 1;
    for (e = *path; *e; e++)
        if (*e == '/')
            *e = '\\';
    return dx_lst_path_ok(*path) ? 1 : -1;
}

#endif /* RETRO_DXPREREQ_H */
