#include "pros.h"
/* Call-FREE loop: sum 0..99 = 4950, then ONE print. If it prints 4950,
   call-free loops work and the bug is specifically call-inside-loop. */
int main(void) {
    int i, s;
    s = 0;
    for (i = 0; i < 100; i++) {
        s = s + i;
    }
    pros_cls_theme();
    pros_print_green("sum 0..99 = ");
    pros_print_int(s);
    pros_println();
    pros_getkey();
    return 0;
}
