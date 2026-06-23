#include "pros.h"
/* Single loop: 100 white pixels horizontally on blue. Pins down whether
   loops-with-calls work at all, vs nesting/(x+y) being the trigger. */
int main(void) {
    int i;
    pros_set_vmode(0x13);
    pros_cls_gfx(1);
    for (i = 0; i < 100; i++) {
        pros_plot(i + 50, 100, 15);
    }
    pros_getkey();
    pros_set_vmode(0x12);
    return 0;
}
