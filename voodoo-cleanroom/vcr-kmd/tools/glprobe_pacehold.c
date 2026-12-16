/*
 * glprobe_pacehold.c - a TEST helper for tools/glprobe_wine.sh, never deployed:
 * it holds vcr_pace.h's switch lock (the named mutex "vcr-pace") the way a hung
 * tool would, so the reference run can watch glprobe's paced teardown being
 * REFUSED and check what the RESULT then says.
 *
 *   glprobe_pacehold LOG MARKER SECONDS
 *
 * Waits (at most 120 s) until the file LOG contains MARKER - glprobe_wine.sh
 * gives glprobe's own log line "-> context;", written once wglCreateContext's
 * paced switch has given the lock back - then takes the lock and holds it
 * SECONDS seconds, while glprobe runs its tests. glprobe's wglDeleteContext then
 * waits VCR_PACE_LOCK_MS for it, refuses ("pace lock busy") and must still leave
 * its tests in the RESULT. (A later marker is too late: glprobe takes the lock
 * FIRST and then waits out the floor inside it, so a run of one short test is
 * already holding it again.) Exit 0 = held; 2 = the marker never came; 3 = the
 * lock was not had.
 */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

int main(int argc, char **argv)
{
    static char buf[262144];
    DWORD t0 = GetTickCount();
    HANDLE m;
    int secs;
    if (argc != 4) {
        printf("usage: glprobe_pacehold LOG MARKER SECONDS\n");
        return 1;
    }
    secs = atoi(argv[3]);
    for (;;) {
        FILE *f = fopen(argv[1], "rb");
        if (f) {
            size_t n = fread(buf, 1, sizeof buf - 1, f);
            buf[n] = 0;
            fclose(f);
            if (strstr(buf, argv[2]))
                break;
        }
        if (GetTickCount() - t0 > 120000) {
            printf("pacehold: \"%s\" never appeared in %s\n", argv[2], argv[1]);
            return 2;
        }
        Sleep(20);
    }
    m = CreateMutexA(NULL, FALSE, "vcr-pace");
    if (!m || WaitForSingleObject(m, 10000) != WAIT_OBJECT_0) {
        printf("pacehold: the pace lock was not had (error %lu)\n", GetLastError());
        return 3;
    }
    printf("pacehold: holding the pace lock for %d s\n", secs);
    fflush(stdout);
    Sleep((DWORD)secs * 1000u);
    ReleaseMutex(m);
    CloseHandle(m);
    return 0;
}
