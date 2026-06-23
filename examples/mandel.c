#include "pros.h"

/* 4.12 fixed-point: 1.0 = 4096 */
#define MAX_ITER 150
#define ESCAPE   16384   /* 4.0 in 4.12 */

/* Build the same blue-white palette as the NASM original */
void setup_palette(void) {
    unsigned char i;
    int blue, rg;

    /* color 0 = black */
    pros_outb(0x3C8, 0);
    pros_outb(0x3C9, 0);
    pros_outb(0x3C9, 0);
    pros_outb(0x3C9, 0);

    /* colors 1..255 */
    for (i = 1; i != 0; i++) {
        blue = (i >> 2) + 15;
        if (blue > 63) blue = 63;

        pros_outb(0x3C8, i);

        if (i < 20) {
            pros_outb(0x3C9, 0);
            pros_outb(0x3C9, 0);
            pros_outb(0x3C9, blue);
        } else {
            rg = (i - 20) >> 1;
            if (i >= 110) rg = rg + 10;
            if (rg > 63) rg = 63;
            pros_outb(0x3C9, rg);
            pros_outb(0x3C9, rg);
            pros_outb(0x3C9, blue);
        }
    }
}

void draw_mandelbrot(void) {
    int px, py;
    int cx, cy;
    int zx, zy;
    int zx_sq, zy_sq;
    int iter;
    int color;

    for (py = 0; py < 200; py++) {
        for (px = 0; px < 320; px++) {

            /* Map pixel to complex plane (same scale as NASM version) */
            cx = (px - 220) << 5;
            cy = (py - 100) << 6;

            zx = 0;
            zy = 0;
            iter = 0;

            while (iter < MAX_ITER) {
                zx_sq = pros_fpmul(zx, zx);
                zy_sq = pros_fpmul(zy, zy);
                if (zx_sq + zy_sq > ESCAPE) break;
                zy = pros_fpmul2(zx, zy) + cy;
                zx = zx_sq - zy_sq + cx;
                iter = iter + 1;
            }

            if (iter == MAX_ITER) {
                color = 0;
            } else if (iter == 0) {
                color = 1;
            } else {
                color = iter;
            }

            pros_plot(px, py, color);
        }
    }
}

int main(void) {
    pros_set_vmode(0x13);
    setup_palette();
    draw_mandelbrot();
    pros_getkey();
    pros_set_vmode(0x12);
    return 0;
}
