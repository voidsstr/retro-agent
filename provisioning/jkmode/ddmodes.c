/* ddmodes.c - list the display modes DirectDraw enumerates, in its order,
 * one per line: index WxHxBPP@Hz. Read-only (no SetDisplayMode). Built to
 * find how Jedi Knight's displayMode INDEX maps to a mode on a given box. */
#include <windows.h>
#include <ddraw.h>
#include <stdio.h>
static int n;
static HRESULT WINAPI cb(LPDDSURFACEDESC d, LPVOID ctx)
{
    (void)ctx;
    printf("%d %lux%lux%lu@%lu\n", n++, d->dwWidth, d->dwHeight,
           d->ddpfPixelFormat.dwRGBBitCount, d->dwRefreshRate);
    return DDENUMRET_OK;
}
int main(int argc, char **argv)
{
    LPDIRECTDRAW dd;
    DWORD flags = (argc > 1 && argv[1][0] == 'r') ? DDEDM_REFRESHRATES : 0;
    if (DirectDrawCreate(NULL, &dd, NULL) != DD_OK) { printf("ERR DirectDrawCreate\n"); return 1; }
    IDirectDraw_EnumDisplayModes(dd, flags, NULL, NULL, cb);
    IDirectDraw_Release(dd);
    return 0;
}
