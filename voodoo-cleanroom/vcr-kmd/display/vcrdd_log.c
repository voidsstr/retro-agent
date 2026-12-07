/*
 * vcrdd_log.c - the display driver's side of the flight recorder: one IOCTL
 * per entry into the miniport's ring, so the DLL's steps interleave with the
 * miniport's in a single timeline. Never on a drawing path - and an event the
 * ring would discard (above vcr_info.log_send) never reaches the IOCTL.
 */
#include "vcrdd.h"

HANDLE g_hDriver;
/* the log gate (vcr_info.log_send, d3d-plan G52 part A): an event above it is
 * one the miniport's ring would discard, so it is dropped here before it is
 * formatted or IOCTL'd. Until the miniport has answered (the PDEV's first
 * IOCTL_VCR_INFO, vcrdd_2d.c), everything is sent, as before. */
ULONG  g_vcr_log_send = VCR_LV_TRACE;
/* counted for the profile report (Diag\\D3DFeat bit 1, vcrdd_ddraw.c):
 * events sent, events dropped by the gate, and - while any PDEV has the
 * profile armed - the cycles the sent ones took */
ULONG  g_vcr_log_sent, g_vcr_log_dropped, g_vcr_prof_any;
vcr_cyc g_vcr_log_cyc;

DWORD VcrIoctl(HANDLE h, DWORD code, PVOID in, DWORD cin, PVOID out, DWORD cout,
               DWORD *got)
{
    DWORD n = 0, rc;
    rc = EngDeviceIoControl(h, code, in, cin, out, cout, &n);
    if (got)
        *got = n;
    return rc;
}

void VcrDd(ULONG level, ULONG code, ULONG a, ULONG b, ULONG c, ULONG d,
           const char *fmt, ...)
{
    vcr_log_write_req r;
    va_list ap;
    vcr_cyc t0 = 0;
    if (!g_hDriver)
        return;
    if (level > g_vcr_log_send) {       /* the ring would discard it: not formatted, no IOCTL */
        g_vcr_log_dropped++;
        return;
    }
    if (g_vcr_prof_any)
        t0 = vcr_rdtsc();
    r.code = code;
    r.level = level;
    r.src = VCR_SRC_DISPLAY;
    r.pid = (ULONG)(ULONG_PTR)EngGetCurrentProcessId();
    r.a = a;
    r.b = b;
    r.c = c;
    r.d = d;
    va_start(ap, fmt);
    vcr_vsnprintf(r.msg, sizeof r.msg, fmt, ap);
    va_end(ap);
    VcrIoctl(g_hDriver, IOCTL_VCR_LOG_WRITE, &r, sizeof r, NULL, 0, NULL);
    g_vcr_log_sent++;
    if (g_vcr_prof_any)
        g_vcr_log_cyc += vcr_rdtsc() - t0;
}
