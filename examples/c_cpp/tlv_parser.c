#include <stdint.h>

// @axiom
// @ensures result <= frame_len
uint32_t tlv_payload_buggy(uint32_t frame_len) {
    return frame_len - 8u;
}

// @axiom
// @ensures result <= frame_len
uint32_t tlv_payload_safe(uint32_t frame_len) {
    if (frame_len < 8u) {
        return 0u;
    }
    return frame_len - 8u;
}
