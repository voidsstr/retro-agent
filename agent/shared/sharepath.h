#ifndef RA_SHAREPATH_H
#define RA_SHAREPATH_H
/*
 * sharepath.h - where the fleet's own files live on the NAS. ONE definition.
 *
 * Until agent 1.107.0 this was \\...\files\Utility\Retro Automation (the share
 * ROOT), spelled out separately in eight source files, while a second, stale
 * copy sat under Files\Utility. Everything now lives under Files\Utility.
 *
 * Agents older than 1.107.0 still read the old path, so a small stub (the two
 * exes, their .ver files) stays there until every box has updated:
 * scripts/fleet/share-move-status.py says which ones have not.
 */
#define RA_SHARE_DIR     "\\\\192.168.1.122\\files\\Files\\Utility\\Retro Automation"
#define RA_SHARE_DIR_OLD "\\\\192.168.1.122\\files\\Utility\\Retro Automation"

#if defined(__GNUC__)
#define RA_UNUSED __attribute__((unused))
#else
#define RA_UNUSED
#endif

/* The HKLM\Software\RetroAgent values that may hold a path into that folder.
 * install_agent.bat writes the first three with an explicit path, so a changed
 * default alone would leave those boxes reading the old place for good. */
#define RA_SHARE_VALUES { "UpdatePath", "ChatUpdatePath", "EnginePath", \
                          "ShareLogDir", "HwPublishDir", "DosStagePath", \
                          "FxPanelPath", 0 }

/* Case-insensitive "does s start with prefix", ASCII only, no CRT locale. */
RA_UNUSED static int ra_has_prefix(const char *s, const char *prefix)
{
    for (; *prefix; s++, prefix++) {
        char a = *s, b = *prefix;
        if (a >= 'A' && a <= 'Z') a = (char)(a + 32);
        if (b >= 'A' && b <= 'Z') b = (char)(b + 32);
        if (a != b) return 0;
    }
    return 1;
}

/*
 * If `in` points into the OLD folder - by UNC, or by a mapped drive
 * ("Z:\Utility\Retro Automation\...") - write the same path in the new folder
 * to out and return 1. Anything else (already moved, another server, a sibling
 * such as "Retro Automation 2", no room in out) returns 0 and must be left as
 * it is: an operator's own override is not ours to change.
 */
RA_UNUSED static int ra_share_path_moved(const char *in, char *out, int outsz)
{
    static const char sub[] = "Utility\\Retro Automation";
    static const char srv[] = "\\\\192.168.1.122\\files\\";
    static const char ins[] = "Files\\";
    int root, i, n = 0, len = 0;

    if (ra_has_prefix(in, srv))
        root = (int)sizeof(srv) - 1;
    else if (((in[0] >= 'A' && in[0] <= 'Z') || (in[0] >= 'a' && in[0] <= 'z'))
             && in[1] == ':' && in[2] == '\\')
        root = 3;
    else
        return 0;
    if (!ra_has_prefix(in + root, sub)) return 0;
    i = root + (int)sizeof(sub) - 1;
    if (in[i] != 0 && in[i] != '\\') return 0;

    while (in[len]) len++;
    if (len + (int)sizeof(ins) > outsz) return 0;
    for (i = 0; i < root; i++) out[n++] = in[i];
    for (i = 0; ins[i]; i++)   out[n++] = ins[i];
    for (i = root; in[i]; i++) out[n++] = in[i];
    out[n] = 0;
    return 1;
}

#endif
