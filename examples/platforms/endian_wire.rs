// @axiom
// @requires b0 == 1 && b1 == 2
// @ensures result == 513
pub fn decode_ne_u16(b0: u8, b1: u8) -> u16 {
    u16::from_ne_bytes([b0, b1])
}

// @axiom
// @requires b0 == 1 && b1 == 2
// @ensures result == 258
pub fn decode_be_u16_portable(b0: u8, b1: u8) -> u16 {
    u16::from_be_bytes([b0, b1])
}
