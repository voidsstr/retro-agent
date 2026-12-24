#include <stdio.h>
#include <math.h>
#include <string.h>
#include <stdlib.h>
#include "fxdoom3_pin.h"
#include "fxd3pal_pin.h"
#include "fxnv10_pin.h"
#include "fxnvmatch_pin.h"
#include "fxnvhw_pin.h"
#include "fxnvspec_pin.h"
#include "fxnvratio_pin.h"
int main(void)
{
    int c;
    static const double th[] = { 49.0, 52.0, 70.5, 73.5, 75.0, 78.0, 80.0, 82.0, 85.0, 89.0, 90.0 };
    for (c = 0; c < 4; c++) {
        float curve[FXNVR_CURVE_N];
        int i;
        fxnvr_class_curve(c, curve);
        printf("class %d half-width %.1f deg, k %.6f:", c, fxnvr_class_deg(c), (double) fxnvr_k_cls(c));
        for (i = 0; i < (int) (sizeof th / sizeof th[0]); i++)
            printf(" %.1f:%.2f", th[i], 255.0 * fxnvr_curve_at(curve, th[i]));
        printf("\n");
    }
    return 0;
}
