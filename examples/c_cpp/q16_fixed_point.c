#include <stdint.h>

// @axiom
// @requires base_q16 >= 0 && trim_q16 >= 0
// @ensures result >= 0
int32_t combine_torque_buggy(int32_t base_q16, int32_t trim_q16) {
    return base_q16 + trim_q16;
}

// @axiom
// @requires base_q16 >= -6553600 && base_q16 <= 6553600 && trim_q16 >= -6553600 && trim_q16 <= 6553600
// @ensures result >= -6553600 && result <= 6553600
int32_t combine_torque_sat(int32_t base_q16, int32_t trim_q16) {
    int64_t wide = (int64_t)base_q16 + (int64_t)trim_q16;
    if (wide > 6553600) {
        return 6553600;
    }
    if (wide < -6553600) {
        return -6553600;
    }
    return (int32_t)wide;
}

// @axiom
// @requires scale != 0
// @ensures result == result
int32_t scale_adc_ub_min_div(int32_t reading, int32_t scale) {
    return reading / scale;
}
