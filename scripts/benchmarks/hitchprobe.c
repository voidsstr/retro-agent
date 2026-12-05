/* hitchprobe.exe <seconds> <threshold_ms> <out.txt>  (2026-12-05)
 *
 * How much CPU does a box's BACKGROUND take away from a CPU-bound program?
 * That is the stutter a game feels, and a frame counter averages it away.
 *
 * It spins at NORMAL priority, as a game's main loop does, reading the
 * performance counter, and records every gap in its own execution longer than
 * <threshold_ms> - time the CPU spent on something else. It writes a summary
 * line and one line per gap (seconds since start, gap ms). On a single-core
 * box every background process that wakes shows up here.
 *
 * It found the .124 stutter: the agent watchdog's batch loop started six
 * processes every 90 s (47 gaps over 4 ms, max 22.8 ms, in 200 s; 1 gap of
 * 4.8 ms with the loop stopped). Driven by scripts/benchmarks/hitchprobe.py.
 *
 * Build: i686-w64-mingw32-gcc -O2 -s -march=i586 -Wl,--no-insert-timestamp
 *            -o hitchprobe.exe hitchprobe.c   (kernel32 + msvcrt only)
 */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>

#define MAX_GAPS 20000

int main(int argc, char **argv)
{
    LARGE_INTEGER f, t0, prev, now;
    double secs = argc > 1 ? atof(argv[1]) : 120.0, thr = argc > 2 ? atof(argv[2]) : 5.0;
    const char *out = argc > 3 ? argv[3] : "hitch.txt";
    static double gt[MAX_GAPS], gd[MAX_GAPS];
    int n = 0, c5 = 0, c10 = 0, c20 = 0, c50 = 0, c100 = 0, i;
    double maxg = 0, lost = 0;
    FILE *fp;

    if (!QueryPerformanceFrequency(&f) || f.QuadPart == 0)
        return 3;
    QueryPerformanceCounter(&t0);
    prev = t0;
    for (;;) {
        double dt, el;
        QueryPerformanceCounter(&now);
        dt = (double)(now.QuadPart - prev.QuadPart) * 1000.0 / (double)f.QuadPart;
        el = (double)(now.QuadPart - t0.QuadPart) / (double)f.QuadPart;
        if (dt > thr) {
            if (n < MAX_GAPS) { gt[n] = el; gd[n] = dt; n++; }
            lost += dt;
            if (dt > 5) c5++;
            if (dt > 10) c10++;
            if (dt > 20) c20++;
            if (dt > 50) c50++;
            if (dt > 100) c100++;
            if (dt > maxg) maxg = dt;
        }
        prev = now;
        if (el >= secs)
            break;
    }
    fp = fopen(out, "w");
    if (!fp)
        return 2;
    fprintf(fp, "# hitchprobe %.0f s, threshold %.1f ms\n", secs, thr);
    fprintf(fp, "# gaps %d  >5ms %d  >10ms %d  >20ms %d  >50ms %d  >100ms %d  max %.1f ms  lost %.1f ms\n",
            n, c5, c10, c20, c50, c100, maxg, lost);
    for (i = 0; i < n; i++)
        fprintf(fp, "%.3f\t%.2f\n", gt[i], gd[i]);
    fclose(fp);
    return 0;
}
