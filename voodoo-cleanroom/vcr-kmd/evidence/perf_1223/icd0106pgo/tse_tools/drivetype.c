/* GetDriveTypeA for D:\ and for D:\Install\ (the form TSE's check passes, from its "C:\Install\" template),
   and whether D:\Install\Bin\SeriousSam.exe opens - TSE's own CD-check predicate */
#include <windows.h>
#include <stdio.h>
int main(void)
{
   UINT t = GetDriveTypeA("D:\\"), u = GetDriveTypeA("D:\\Install\\");
   FILE *f = fopen("D:\\Install\\Bin\\SeriousSam.exe", "rb");
   printf("GetDriveTypeA(D:\\)=%u GetDriveTypeA(D:\\Install\\)=%u (5 = DRIVE_CDROM), fopen D:\\Install\\Bin\\SeriousSam.exe %s\n",
          t, u, f ? "ok" : "FAILED");
   if (f) fclose(f);
   return t == DRIVE_CDROM && u == DRIVE_CDROM && f ? 0 : 1;
}
