/* pfprobe.c - drive an OpenGL ICD's OWN wglChoosePixelFormat and
 * wglDescribePixelFormat (LoadLibrary'd by path, so neither Windows' opengl32
 * nor its matcher is involved) with a game's pixel-format request, optionally
 * after ChangeDisplaySettings to a depth, and print the format it chose.
 *
 *   pfprobe.exe <icd.dll> <cds_bpp|0> <colorbits> <depthbits> <alphabits>
 *               <stencilbits> <dwFlags, hex>
 *
 * Prints one line, RESULT {json}: the display depth before/at the request
 * (EnumDisplaySettings ENUM_CURRENT_SETTINGS), the CDS answer, the format
 * number chosen and what it is described as. Nothing here creates a context:
 * the pixel format is chosen before any board is opened, so this runs off the
 * box (tools/pfprobe_wine.sh: Wine, a fake glide3x). Written for the ICD 0.1.90
 * RETROGL_COLOR16 check; public Win32/WGL names only. */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef int (WINAPI *CHOOSE)(HDC, const PIXELFORMATDESCRIPTOR *);
typedef int (WINAPI *DESCRIBE)(HDC, int, UINT, PIXELFORMATDESCRIPTOR *);

static int cur_bpp(void)
{
   DEVMODEA dm;

   memset(&dm, 0, sizeof(dm));
   dm.dmSize = sizeof(dm);
   if (!EnumDisplaySettingsA(NULL, ENUM_CURRENT_SETTINGS, &dm))
      return -1;
   return (int) dm.dmBitsPerPel;
}

int main(int argc, char **argv)
{
   HMODULE h;
   CHOOSE choose;
   DESCRIBE describe;
   HWND w;
   HDC dc;
   PIXELFORMATDESCRIPTOR req, got;
   int cds_bpp, n, before, after;
   long cds_rc = -999;
   const char *env;

   if (argc < 8) {
      fprintf(stderr, "usage: %s icd cds_bpp color depth alpha stencil flags\n", argv[0]);
      return 2;
   }
   cds_bpp = atoi(argv[2]);
   before = cur_bpp();
   if (cds_bpp > 0) {
      DEVMODEA dm;

      memset(&dm, 0, sizeof(dm));
      dm.dmSize = sizeof(dm);
      EnumDisplaySettingsA(NULL, ENUM_CURRENT_SETTINGS, &dm);
      dm.dmBitsPerPel = cds_bpp;
      dm.dmFields = DM_BITSPERPEL | DM_PELSWIDTH | DM_PELSHEIGHT;
      cds_rc = ChangeDisplaySettingsA(&dm, CDS_FULLSCREEN);
   }
   after = cur_bpp();

   h = LoadLibraryA(argv[1]);
   if (!h) {
      printf("RESULT {\"error\":\"LoadLibrary %lu\"}\n", GetLastError());
      return 1;
   }
   choose = (CHOOSE) GetProcAddress(h, "wglChoosePixelFormat");
   describe = (DESCRIBE) GetProcAddress(h, "wglDescribePixelFormat");
   if (!choose || !describe) {
      printf("RESULT {\"error\":\"GetProcAddress\"}\n");
      return 1;
   }
   w = CreateWindowA("STATIC", "pfprobe", WS_OVERLAPPEDWINDOW, 0, 0, 64, 64,
                     NULL, NULL, NULL, NULL);
   dc = GetDC(w);

   memset(&req, 0, sizeof(req));
   req.nSize = sizeof(req);
   req.nVersion = 1;
   req.dwFlags = strtoul(argv[7], NULL, 16);
   req.iPixelType = PFD_TYPE_RGBA;
   req.cColorBits = (BYTE) atoi(argv[3]);
   req.cDepthBits = (BYTE) atoi(argv[4]);
   req.cAlphaBits = (BYTE) atoi(argv[5]);
   req.cStencilBits = (BYTE) atoi(argv[6]);
   req.iLayerType = PFD_MAIN_PLANE;

   n = choose(dc, &req);
   memset(&got, 0, sizeof(got));
   if (n > 0)
      describe(dc, n, sizeof(got), &got);
   env = getenv("RETROGL_COLOR16");
   printf("RESULT {\"env\":%s%s%s,\"bpp_before\":%d,\"cds\":%d,\"cds_rc\":%ld,"
          "\"bpp_at_request\":%d,\"chosen\":%d,\"color\":%d,\"depth\":%d,\"stencil\":%d,"
          "\"alpha\":%d,\"double\":%d}\n",
          env ? "\"" : "", env ? env : "null", env ? "\"" : "",
          before, cds_bpp, cds_rc, after, n, got.cColorBits, got.cDepthBits,
          got.cStencilBits, got.cAlphaBits, (got.dwFlags & PFD_DOUBLEBUFFER) ? 1 : 0);
   ReleaseDC(w, dc);
   DestroyWindow(w);
   if (cds_bpp > 0)
      ChangeDisplaySettingsA(NULL, 0);
   return 0;
}
