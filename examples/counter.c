#include "pros.h"

int main() {
    int i;
    char buf[8];

    pros_cls_theme();
    pros_print_cyan("Counting to 10:\n\n");

    for (i = 1; i <= 10; i++) {
        pros_print("  Number: ");
        pros_print_int(i);
        pros_println();
    }

    pros_println();
    pros_print_green("Done!\n");
    pros_getkey();
    return 0;
}
