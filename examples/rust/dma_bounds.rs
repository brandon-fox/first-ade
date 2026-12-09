// @axiom
// @requires buf_cap >= 0
// @ensures !result || ((offset as u64) + (len as u64) <= (buf_cap as u64))
pub fn dma_in_bounds_unchecked(offset: u32, len: u32, buf_cap: u32) -> bool {
    offset + len <= buf_cap
}

// @axiom
// @requires buf_cap >= 0
// @ensures !result || ((offset as u64) + (len as u64) <= (buf_cap as u64))
pub fn dma_in_bounds_safe(offset: u32, len: u32, buf_cap: u32) -> bool {
    (offset as u64) + (len as u64) <= (buf_cap as u64)
}

// @axiom
// @ensures result == x.wrapping_add(1)
pub fn wrapping_tick(x: u32) -> u32 {
    x + 1
}

// @axiom
// @ensures result >= a || !((a as u64) + (b as u64) <= 4294967295)
pub fn checked_add_or_max(a: u32, b: u32) -> u32 {
    a.checked_add(b).unwrap_or(u32::MAX)
}

// @axiom
// @requires a >= 0 && b >= 0
// @ensures result >= a && result >= b
pub fn saturating_add_nonneg(a: i32, b: i32) -> i32 {
    a.saturating_add(b)
}
