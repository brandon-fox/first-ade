// @axiom
// @requires idx >= 4294967290 && idx <= 4294967295
// @ensures result > idx
pub fn index_within_4gb(idx: usize) -> usize {
    idx + 1
}

// @axiom
// @requires idx >= 4294967290 && idx <= 4294967295
// @ensures result >= idx
pub fn saturating_step_usize(idx: usize) -> usize {
    idx.saturating_add(1)
}
