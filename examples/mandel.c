#include "pros.h"

/* Mandelbrot set in VGA mode 0x13 (320x200, 256 colors).
   The heavy fixed-point inner loop lives in the runtime (pros_mandel),
   so this stays fast: one kernel call per pixel. */

void setup_palette(void) {
    int c, v;

    /* index 0 = black (the set interior) */
    pros_outb(0x3C8, 0);
    pros_outb(0x3C9, 0);
    pros_outb(0x3C9, 0);
    pros_outb(0x3C9, 0);

    /* index 1..255 = blue -> white ramp, blue floored bright so even
       fast-escaping points (iter 1) are clearly visible */
    for (c = 1; c < 256; c++) {
        v = c << 2;
        if (v > 63) v = 63;
        pros_outb(0x3C8, c);
        pros_outb(0x3C9, v);    /* R */
        pros_outb(0x3C9, v);    /* G */
        pros_outb(0x3C9, 63);   /* B always bright */
    }
}

int main(void) {
    int px, py, cx, cy, iter, color;

    pros_set_vmode(0x13);
    setup_palette();

    for (py = 0; py < 200; py++) {
        for (px = 0; px < 320; px++) {
            cx = (px - 220) << 5;
            cy = (py - 100) << 6;

            iter = pros_mandel(cx, cy);
            if (iter >= 150)
                color = 0;
            else
                color = iter;

            pros_plot(px, py, color);
        }
    }

    pros_getkey();
    pros_set_vmode(0x12);
    return 0;
}
