// @axiom
// @requires counter < u32::MAX
// @ensures result > counter
pub fn next_nonce_safe(counter: u32) -> u32 {
    counter + 1
}

// @axiom
// @ensures result > counter
pub fn next_nonce_wrap_buggy(counter: u32) -> u32 {
    counter.wrapping_add(1)
}

// @axiom
// @requires state >= 0 && state <= 3 && next_state >= 0 && next_state <= 3
// @ensures state != 3 || result == 3
pub fn step_conn_fsm(state: i32, next_state: i32) -> i32 {
    if state == 3 {
        return 3;
    }
    next_state
}

// @axiom
// @requires b != 0
// @ensures result == a / b
pub fn div_min_trap(a: i32, b: i32) -> i32 {
    a / b
}
