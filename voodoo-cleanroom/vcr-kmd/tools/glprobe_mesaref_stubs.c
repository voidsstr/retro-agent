/*
 * glprobe_mesaref_stubs.c - compiled INTO the Mesa 6.2.2 software reference that
 * tools/glprobe_mesaref.sh builds from our ICD's fork (the GDI opengl32 of its
 * Makefile.mgw, no FX), and into nothing that is deployed. It changes nothing
 * the renderer does; it supplies what the fork's core expects from the Glide
 * driver this build leaves out:
 *
 *   - the profiling counters tnl/t_vtx_api.c counts into (their home is
 *     drivers/glide/fxprof.c): fxp_enabled stays 0, so they stay off;
 *   - tnl/t_array_api.c's RETROGL_TNL_COMPACT word. The fx driver sets
 *     tnl_compact_mode at its first board open (fxsetup.c, fxdm_onoff); here it
 *     is read when the DLL loads: "0" / "off" / "none" off, "1" / "on" on, unset
 *     or anything else leaves the core's own -1 (on) - so glprobe_mesaref.sh can
 *     draw the same scenes with the compaction off and on;
 *   - and, when the DLL unloads, what the compaction did - tnl_compact_n[] - into
 *     the file GLPROBE_MESAREF_STATS names (one line), so the script can tell that
 *     the two arms really took different paths before it holds their frames equal.
 */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

unsigned long fxp_fixup, fxp_choose, fxp_begins, fxp_vsize;
unsigned long long fxp_imm_cycles;
int fxp_enabled;

extern int tnl_compact_mode;
extern unsigned long tnl_compact_n[5], tnl_compact_idx, tnl_compact_uniq, tnl_compact_range;

/* the word, blanks around it ignored, any case */
static int word_is(const char *v, const char *w)
{
    size_t n = strlen(w);
    while (*v == ' ' || *v == '\t')
        v++;
    if (_strnicmp(v, w, n))
        return 0;
    v += n;
    while (*v == ' ' || *v == '\t')
        v++;
    return *v == 0;
}

__attribute__((constructor)) static void mesaref_load(void)
{
    const char *e = getenv("RETROGL_TNL_COMPACT");
    if (!e)
        return;
    if (word_is(e, "0") || word_is(e, "off") || word_is(e, "none"))
        tnl_compact_mode = 0;
    else if (word_is(e, "1") || word_is(e, "on"))
        tnl_compact_mode = 1;
}

__attribute__((destructor)) static void mesaref_unload(void)
{
    const char *path = getenv("GLPROBE_MESAREF_STATS");
    char line[256];
    HANDLE f;
    DWORD put;
    int n;
    if (!path || !*path)
        return;
    n = _snprintf(line, sizeof line - 1,
                  "tnl_compact mode=%d range=%lu rebase=%lu gather=%lu loopback=%lu chunks=%lu "
                  "indices=%lu unique=%lu\r\n", tnl_compact_mode, tnl_compact_n[0], tnl_compact_n[1],
                  tnl_compact_n[2], tnl_compact_n[3], tnl_compact_n[4], tnl_compact_idx,
                  tnl_compact_uniq);
    if (n < 0)
        return;
    f = CreateFileA(path, GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
    if (f == INVALID_HANDLE_VALUE)
        return;
    WriteFile(f, line, (DWORD)n, &put, NULL);
    CloseHandle(f);
}
