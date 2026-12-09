#include <stdint.h>

// @axiom
// @requires x >= 0 && x <= 2147483647
// @ensures result == x + 1
long add_counter(long x) {
    return x + 1;
}

// @axiom
// @ensures result == 8
int32_t long_byte_width(void) {
    return (int32_t)sizeof(long);
}
