#include <stdint.h>

// @axiom
// @ensures result == 1
int32_t is_nonneg_char(char c) {
    if (c >= 0) {
        return 1;
    }
    return 0;
}

// @axiom
// @ensures result >= 0 && result <= 255
int32_t portable_byte_value(unsigned char c) {
    return (int32_t)c;
}
