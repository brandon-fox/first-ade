#include <cstdint>

// @axiom
// @requires rate_mcg_hr >= 0 && rate_mcg_hr <= 500000 && hours >= 1 && hours <= 5000
// @ensures result >= 0
int32_t total_infusion_buggy(int32_t rate_mcg_hr, int32_t hours) {
    return rate_mcg_hr * hours;
}

// @axiom
// @requires rate_mcg_hr >= 0 && rate_mcg_hr <= 500000 && hours >= 1 && hours <= 5000
// @ensures result >= 0 && result <= 2500000000
int64_t total_infusion_safe(int64_t rate_mcg_hr, int64_t hours) {
    return rate_mcg_hr * hours;
}

// @axiom
// @requires raw >= -32768 && raw <= 32767
// @ensures result >= -32768 && result <= 32767
int64_t widen_sensor(int32_t raw) {
    return static_cast<int64_t>(raw);
}
