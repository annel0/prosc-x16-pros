#include "pros.h"
/* Discriminator: fill screen RED via pros_cls_gfx — a tight rep-stosb
   fill inside the runtime (same mechanism as the working gfxasm), but
   invoked from compiled C. Isolates "C->runtime graphics" from "per-pixel loop". */
int main(void) {
    pros_set_vmode(0x13);
    pros_cls_gfx(4);          /* 4 = red */
    pros_getkey();
    pros_set_vmode(0x12);
    return 0;
}
