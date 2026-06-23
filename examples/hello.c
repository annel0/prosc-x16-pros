#include "pros.h"

int main() {
    pros_cls_theme();
    pros_print_green("=== Hello from C! ===\n");
    pros_println();
    pros_print("  This program was compiled by prosc,\n");
    pros_print("  a C cross-compiler for x16-PRos.\n");
    pros_println();
    pros_print_cyan("Press any key to exit...\n");
    pros_getkey();
    return 0;
}
