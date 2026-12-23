/* wine_sleeper.c - TEST FIXTURE ONLY, never staged on a box: wine_test.sh builds it as hl.exe (a name on
 * memtrim's game list) so that memtrim's refusal can be seen while a "game" runs. It only waits. */
#include <windows.h>
int main(void) { Sleep(20000); return 0; }
