#include "pros.h"
/* Blue background (proves we ran), then 3 explicit pros_plot dots, NO loop.
   Dots visible -> pros_plot works, the bug is the loop.
   No dots      -> pros_plot itself fails when called per-pixel. */
int main(void) {
    pros_set_vmode(0x13);
    pros_cls_gfx(1);            /* blue */
    pros_plot(160, 100, 15);    /* white center */
    pros_plot(10, 10, 14);      /* yellow */
    pros_plot(300, 190, 12);    /* red */
    pros_getkey();
    pros_set_vmode(0x12);
    return 0;
}
