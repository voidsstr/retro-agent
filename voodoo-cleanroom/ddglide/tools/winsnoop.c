/* winsnoop.exe [pid] - the visible top-level windows (of one process) and every child's class
 * and text, read with WM_GETTEXT: what an error dialog SAYS when no screenshot can show it
 * (a fullscreen Glide session owns the screen). Read-only. */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
static void text_of(HWND h, char *t, int n)
{
    DWORD_PTR r = 0;
    t[0] = 0;
    SendMessageTimeoutA(h, WM_GETTEXT, (WPARAM)n, (LPARAM)t, SMTO_ABORTIFHUNG, 500, &r);
}
static BOOL CALLBACK child(HWND h, LPARAM l)
{
    char cls[64], txt[1024];
    GetClassNameA(h, cls, sizeof cls);
    text_of(h, txt, sizeof txt);
    printf("  child %p %s '%s'\n", (void *)h, cls, txt);
    return TRUE;
}
static BOOL CALLBACK top(HWND h, LPARAM l)
{
    DWORD pid;
    char cls[64], txt[512];
    GetWindowThreadProcessId(h, &pid);
    if ((l && pid != (DWORD)l) || !IsWindowVisible(h))
        return TRUE;
    GetClassNameA(h, cls, sizeof cls);
    text_of(h, txt, sizeof txt);
    printf("top %p pid %lu %s '%s'\n", (void *)h, (unsigned long)pid, cls, txt);
    EnumChildWindows(h, child, 0);
    return TRUE;
}
int main(int argc, char **argv)
{
    EnumWindows(top, argc > 1 ? (LPARAM)strtoul(argv[1], 0, 10) : 0);
    return 0;
}
