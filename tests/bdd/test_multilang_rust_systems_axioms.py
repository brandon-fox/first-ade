"""Executable pytest-bdd step suite for features/multilang_rust_systems_axioms.feature."""

from __future__ import annotations

from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from tests.bdd.conftest import PolyglotBddContext, verify_source_text

scenarios("../../features/multilang_rust_systems_axioms.feature")

_RUST_CASES: dict[str, str] = {
    "wrapping_tick_unchecked": """
        // @axiom
        // @ensures result == x.wrapping_add(1)
        pub fn ax(x: u32) -> u32 { x + 1 }
    """,
    "dma_unchecked_u64_spec": """
        // @axiom
        // @requires cap >= 0
        // @ensures !result || ((off as u64) + (ln as u64) <= (cap as u64))
        pub fn ax(off: u32, ln: u32, cap: u32) -> bool { off + ln <= cap }
    """,
    "dma_safe_widened_u64": """
        // @axiom
        // @requires cap >= 0
        // @ensures !result || ((off as u64) + (ln as u64) <= (cap as u64))
        pub fn ax(off: u32, ln: u32, cap: u32) -> bool { (off as u64) + (ln as u64) <= (cap as u64) }
    """,
    "nonce_safe_guarded": """
        // @axiom
        // @requires c < u32::MAX
        // @ensures result > c
        pub fn ax(c: u32) -> u32 { c + 1 }
    """,
    "nonce_wrap_buggy": """
        // @axiom
        // @ensures result > c
        pub fn ax(c: u32) -> u32 { c.wrapping_add(1) }
    """,
    "div_min_neg1_panics": """
        // @axiom
        // @requires b != 0
        // @ensures result == a / b
        pub fn ax(a: i32, b: i32) -> i32 { a / b }
    """,
    "rem_min_neg1_panics": """
        // @axiom
        // @requires b != 0
        // @ensures result == a % b
        pub fn ax(a: i32, b: i32) -> i32 { a % b }
    """,
    "div_zero_panics": """
        // @axiom
        // @ensures result == result
        pub fn ax(a: u32, b: u32) -> u32 { a / b }
    """,
    "sub_underflow_u32": """
        // @axiom
        // @ensures result <= x
        pub fn ax(x: u32) -> u32 { x - 1 }
    """,
    "mul_overflow_i32": """
        // @axiom
        // @requires a >= 0 && b >= 0
        // @ensures result >= 0
        pub fn ax(a: i32, b: i32) -> i32 { a * b }
    """,
    "checked_add_unwrap_or_max": """
        // @axiom
        // @ensures result >= a || !((a as u64) + (b as u64) <= 4294967295)
        pub fn ax(a: u32, b: u32) -> u32 { a.checked_add(b).unwrap_or(u32::MAX) }
    """,
    "checked_sub_unwrap_or_0": """
        // @axiom
        // @ensures result <= a
        pub fn ax(a: u32, b: u32) -> u32 { a.checked_sub(b).unwrap_or(0) }
    """,
    "saturating_add_nonneg": """
        // @axiom
        // @requires a >= 0 && b >= 0
        // @ensures result >= a && result >= b
        pub fn ax(a: i32, b: i32) -> i32 { a.saturating_add(b) }
    """,
    "saturating_sub_floor_0": """
        // @axiom
        // @ensures result <= a
        pub fn ax(a: u32, b: u32) -> u32 { a.saturating_sub(b) }
    """,
    "wrapping_add_identity": """
        // @axiom
        // @requires x == 4294967295
        // @ensures result == 0
        pub fn ax(x: u32) -> u32 { x.wrapping_add(1) }
    """,
    "wrapping_sub_underflow_id": """
        // @axiom
        // @requires x == 0
        // @ensures result == 4294967295
        pub fn ax(x: u32) -> u32 { x.wrapping_sub(1) }
    """,
    "option_unwrap_or_default": """
        // @axiom
        // @ensures result >= 10
        pub fn ax(opt: Option<u32>) -> u32 {
            let v: u32 = opt.unwrap_or(10);
            if v < 10 { return 10; }
            v
        }
    """,
    "option_is_some_post": """
        // @axiom
        // @requires x >= 0 && x < 100
        // @ensures result.is_some()
        pub fn ax(x: i32) -> Option<i32> { Some(x + 1) }
    """,
    "option_is_none_post": """
        // @axiom
        // @ensures result.is_none()
        pub fn ax(_x: i32) -> Option<i32> { None }
    """,
    "option_unguarded_unwrap_unk": """
        // @axiom
        // @ensures result >= 0
        pub fn ax(opt: Option<u32>) -> u32 { opt.unwrap() }
    """,
    "unsafe_fn_fail_closed": """
        // @axiom
        // @ensures result == x
        pub unsafe fn ax(x: i32) -> i32 { x }
    """,
    "unsafe_block_fail_closed": """
        // @axiom
        // @ensures result == x
        pub fn ax(x: i32) -> i32 { unsafe { x } }
    """,
    "rust_inline_if_else_expr": """
        // @axiom
        // @ensures result >= 0
        pub fn ax(x: i64) -> i64 { if x < 0 { 0 } else { x } }
    """,
    "rust_fsm_terminal_locked": """
        // @axiom
        // @requires st >= 0 && st <= 3 && nxt >= 0 && nxt <= 3
        // @ensures st != 3 || result == 3
        pub fn ax(st: i32, nxt: i32) -> i32 {
            if st == 3 { return 3; }
            nxt
        }
    """,
    "rust_usize_index_64bit_prv": """
        // @axiom
        // @requires idx >= 4294967290 && idx <= 4294967295
        // @ensures result > idx
        pub fn ax(idx: usize) -> usize { idx + 1 }
    """,
    "rust_usize_index_wasm32_ref": """
        // @axiom
        // @requires idx >= 4294967290 && idx <= 4294967295
        // @ensures result > idx
        pub fn ax(idx: usize) -> usize { idx + 1 }
    """,
    "rust_usize_index_wasm32_dbg": """
        // @axiom
        // @requires idx >= 4294967290 && idx <= 4294967295
        // @ensures result > idx
        pub fn ax(idx: usize) -> usize { idx + 1 }
    """,
    "rust_ne_bytes_le_proved": """
        // @axiom
        // @requires b0 == 1 && b1 == 2
        // @ensures result == 513
        pub fn ax(b0: u8, b1: u8) -> u16 { u16::from_ne_bytes([b0, b1]) }
    """,
    "rust_ne_bytes_s390x_refuted": """
        // @axiom
        // @requires b0 == 1 && b1 == 2
        // @ensures result == 513
        pub fn ax(b0: u8, b1: u8) -> u16 { u16::from_ne_bytes([b0, b1]) }
    """,
    "rust_be_bytes_portable_le": """
        // @axiom
        // @requires b0 == 1 && b1 == 2
        // @ensures result == 258
        pub fn ax(b0: u8, b1: u8) -> u16 { u16::from_be_bytes([b0, b1]) }
    """,
    "rust_be_bytes_portable_be": """
        // @axiom
        // @requires b0 == 1 && b1 == 2
        // @ensures result == 258
        pub fn ax(b0: u8, b1: u8) -> u16 { u16::from_be_bytes([b0, b1]) }
    """,
    "rust_le_bytes_portable_be": """
        // @axiom
        // @requires b0 == 1 && b1 == 2
        // @ensures result == 513
        pub fn ax(b0: u8, b1: u8) -> u16 { u16::from_le_bytes([b0, b1]) }
    """,
    "rust_shift_overflow_panics": """
        // @axiom
        // @requires s == 32
        // @ensures result == result
        pub fn ax(s: u32) -> u32 { 1u32 << s }
    """,
    "rust_shift_guarded_proved": """
        // @axiom
        // @requires s <= 10
        // @ensures result >= 1 && result <= 1024
        pub fn ax(s: u32) -> u32 { 1u32 << s }
    """,
    "rust_doc_comment_axiom": """
        /// @axiom
        /// @requires x >= 0 && x <= 100
        /// @ensures result == x * 2
        #[inline]
        pub fn ax(x: i32) -> i32 { x * 2 }
    """,
    "rust_mut_rebind_and_loop": """
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 5
        pub fn ax(x: i32) -> i32 {
            let mut acc: i32 = x;
            for _i in 0..5 { acc += 1; }
            acc
        }
    """,
    "rust_loop_65_unknown": """
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result >= 0
        pub fn ax(x: i32) -> i32 {
            let mut acc: i32 = x;
            for _i in 0..65 { acc += 1; }
            acc
        }
    """,
    "rust_vacuous_contradiction": """
        // @axiom
        // @requires x > 10 && x < 2
        // @ensures result == x
        pub fn ax(x: i32) -> i32 { x }
    """,
    "rust_trailing_comma_params": """
        // @axiom
        // @requires a >= 0 && a <= 50 && b >= 0 && b <= 50
        // @ensures result == a + b
        pub fn ax(
            a: i32,
            b: i32,
        ) -> i32 { a + b }
    """,
    "rust_i128_wide_arith_proved": """
        // @axiom
        // @requires a >= -1000 && a <= 1000 && b >= -1000 && b <= 1000
        // @ensures result == (a as i128) + (b as i128)
        pub fn ax(a: i64, b: i64) -> i128 { (a as i128) + (b as i128) }
    """,
    "rust_bool_implication_proved": """
        // @axiom
        // @ensures !(a && !b) || !result
        pub fn ax(a: bool, b: bool) -> bool { if a { b } else { true } }
    """,
    "rust_float64_isfinite_clamp": """
        // @axiom
        // @requires Number.isFinite(x)
        // @ensures result >= 0.0
        pub fn ax(x: f64) -> f64 { if x < 0.0 { 0.0 } else { x } }
    """,
    "rust_float64_nan_refuted": """
        // @axiom
        // @ensures result >= 0.0
        pub fn ax(x: f64) -> f64 { if x < 0.0 { 0.0 } else { x } }
    """,
    "rust_trunc_div_neg_pos": """
        // @axiom
        // @requires a == -7 && b == 2
        // @ensures result == -3
        pub fn ax(a: i32, b: i32) -> i32 { a / b }
    """,
}


@given(parsers.parse('a Rust systems axiom case "{case_id}"'), target_fixture="rust_ctx")
def given_rust_case(case_id: str) -> PolyglotBddContext:
    assert case_id in _RUST_CASES
    ctx = PolyglotBddContext()
    ctx.profile = case_id
    return ctx


@when(parsers.parse('ProverRegistry verifies that Rust case on "{platform}" with profile "{profile}"'))
def when_verify_rust_case(tmp_path: Path, rust_ctx: PolyglotBddContext, platform: str, profile: str) -> None:
    case_id = rust_ctx.profile or ""
    target, results = verify_source_text(
        tmp_path,
        f"{case_id}.rs",
        _RUST_CASES[case_id],
        platforms=(platform,),
        profile=profile,
    )
    rust_ctx.target = target
    rust_ctx.results = results


@then(parsers.parse('the Rust verdict is "{expected_status}" with counterexample "{has_cex}"'))
def then_rust_case_verdict(rust_ctx: PolyglotBddContext, expected_status: str, has_cex: str) -> None:
    assert len(rust_ctx.results) == 1
    row = rust_ctx.results[0]
    assert row.status.value == expected_status, row.message
    assert (row.counterexample is not None) is (has_cex == "True"), row.counterexample
