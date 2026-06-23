#include "pros.h"

/* Quick graphics sanity check: fills the screen with a color gradient
   using the default VGA mode 0x13 palette. No math, just 64000 plots —
   renders almost instantly. If this shows a colorful pattern, the
   graphics path (mode set + pros_plot) works. */

int main(void) {
    int x, y;

    pros_set_vmode(0x13);

    for (y = 0; y < 200; y++) {
        for (x = 0; x < 320; x++) {
            pros_plot(x, y, (x + y) & 255);
        }
    }

    pros_getkey();
    pros_set_vmode(0x12);
    return 0;
}
