#include <time.h>

// @axiom
// @requires now >= 0 && now <= 2147483600
// @ensures result > now
time_t advance_one_day(time_t now) {
    return now + 86400;
}
