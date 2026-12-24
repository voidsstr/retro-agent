/* a tiny workload: branchy loop */
int work(int n)
{
   int i, s = 0;
   for (i = 0; i < n; i++) {
      if (i & 1) s += i;
      else s -= i / 3;
   }
   return s;
}
