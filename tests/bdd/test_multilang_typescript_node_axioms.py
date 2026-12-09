"""Executable pytest-bdd step suite for features/multilang_typescript_node_axioms.feature."""

from __future__ import annotations

from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from tests.bdd.conftest import PolyglotBddContext, verify_source_text

scenarios("../../features/multilang_typescript_node_axioms.feature")

_TS_CASES: dict[str, str] = {
    "fp64_clamp_unguarded_nan": """
        // @axiom
        // @mode fp64
        // @ensures result >= 0
        export function ax(x: number): number { if (x < 0) { return 0; } return x; }
    """,
    "fp64_clamp_isfinite_proved": """
        // @axiom
        // @mode fp64
        // @requires Number.isFinite(x)
        // @ensures result >= 0
        export function ax(x: number): number { if (x < 0) { return 0; } return x; }
    """,
    "fp64_neg_zero_eq_zero": """
        // @axiom
        // @mode fp64
        // @requires x === -0.0
        // @ensures result === true
        export function ax(x: number): boolean { return x === 0; }
    """,
    "fp64_neg_zero_object_is": """
        // @axiom
        // @mode fp64
        // @requires x === 0
        // @ensures result === true
        export function ax(x: number): boolean { return Object.is(x, 0); }
    """,
    "fp64_object_is_self_nan": """
        // @axiom
        // @mode fp64
        // @requires Number.isNaN(x)
        // @ensures result === true
        export function ax(x: number): boolean { return Object.is(x, Number.NaN); }
    """,
    "fp64_tenth_sum_refuted": """
        // @axiom
        // @mode fp64
        // @requires x === 0.1 && y === 0.2
        // @ensures result === 0.3
        export function ax(x: number, y: number): number { return x + y; }
    """,
    "fp64_inf_absorb_max": """
        // @axiom
        // @mode fp64
        // @requires x > 0
        // @ensures result > x
        export function ax(x: number): number { return x + 1; }
    """,
    "fp64_prec_absorption_exact": """
        // @axiom
        // @mode fp64
        // @requires x === 9007199254740992
        // @ensures result === 9007199254740992
        export function ax(x: number): number { return x + 1; }
    """,
    "fp64_div_zero_pos_inf": """
        // @axiom
        // @mode fp64
        // @requires x === 1.0 && Object.is(y, 0.0)
        // @ensures result === Number.POSITIVE_INFINITY
        export function ax(x: number, y: number): number { return x / y; }
    """,
    "fp64_zero_div_zero_nan": """
        // @axiom
        // @mode fp64
        // @requires x === 0.0
        // @ensures Number.isNaN(result)
        export function ax(x: number): number { return x / x; }
    """,
    "fp64_math_abs_nan_propagates": """
        // @axiom
        // @mode fp64
        // @ensures result >= 0
        export function ax(x: number): number { return Math.abs(x); }
    """,
    "fp64_math_trunc_fraction": """
        // @axiom
        // @mode fp64
        // @requires x === -3.75
        // @ensures result === -3.0
        export function ax(x: number): number { return Math.trunc(x); }
    """,
    "fp64_math_floor_negative": """
        // @axiom
        // @mode fp64
        // @requires x === -3.25
        // @ensures result === -4.0
        export function ax(x: number): number { return Math.floor(x); }
    """,
    "fp64_math_ceil_negative": """
        // @axiom
        // @mode fp64
        // @requires x === -3.75
        // @ensures result === -3.0
        export function ax(x: number): number { return Math.ceil(x); }
    """,
    "fp32_precision_absorb_proved": """
        // @axiom
        // @mode fp32
        // @param x: fp32
        // @requires x === 16777216
        // @ensures result === 16777216
        export function ax(x: number): number { return x + 1; }
    """,
    "fp32_integer_exact_proved": """
        // @axiom
        // @mode fp32
        // @requires x >= 0 && x <= 1000 && Number.isInteger(x)
        // @ensures result === x + 1
        export function ax(x: number): number { return x + 1; }
    """,
    "safeint_checkout_proved": """
        // @axiom
        // @mode safeint
        // @requires s >= 0 && s <= 10000000 && d >= 0 && d <= 5000 && f >= 0 && f <= 50000
        // @ensures result >= 0 && result <= s + f
        export function ax(s: number, d: number, f: number): number {
            return s - Math.trunc((s * d) / 10000) + f;
        }
    """,
    "safeint_inc_max_refuted": """
        // @axiom
        // @mode safeint
        // @requires c >= 0 && c <= Number.MAX_SAFE_INTEGER
        // @ensures result > c
        export function ax(c: number): number { return c + 1; }
    """,
    "safeint_inc_max_minus1_proved": """
        // @axiom
        // @mode safeint
        // @requires c >= 0 && c < Number.MAX_SAFE_INTEGER
        // @ensures result == c + 1
        export function ax(c: number): number { return c + 1; }
    """,
    "safeint_sub_min_refuted": """
        // @axiom
        // @mode safeint
        // @requires c >= Number.MIN_SAFE_INTEGER && c <= 0
        // @ensures result < c
        export function ax(c: number): number { return c - 1; }
    """,
    "safeint_mul_exceeds_safe": """
        // @axiom
        // @mode safeint
        // @requires a >= 0 && a <= 1000000000 && b >= 0 && b <= 1000000000
        // @ensures result >= 0
        export function ax(a: number, b: number): number { return a * b; }
    """,
    "safeint_webhook_window_proved": """
        // @axiom
        // @mode safeint
        // @requires now >= 0 && now <= 2000000000 && ts >= 0 && ts <= 2000000000 && win >= 0 && win <= 3600
        // @ensures !result || (ts <= now && now - ts <= win)
        export function ax(now: number, ts: number, win: number): boolean {
            return ts <= now && now - ts <= win;
        }
    """,
    "safeint_trailing_comma_proved": """
        // @axiom
        // @mode safeint
        // @requires a >= 0 && a <= 100 && b >= 0 && b <= 100
        // @ensures result == a + b
        export function ax(
            a: number,
            b: number,
        ): number { return a + b; }
    """,
    "safeint_is_integer_guard": """
        // @axiom
        // @mode fp64
        // @requires Number.isSafeInteger(x) && x >= 0 && x <= 1000
        // @ensures result == x + 1
        export function ax(x: number): number { return x + 1; }
    """,
    "safeint_trunc_quotient": """
        // @axiom
        // @mode safeint
        // @requires a === -7 && b === 2
        // @ensures result === -3
        export function ax(a: number, b: number): number { return Math.trunc(a / b); }
    """,
    "toint32_bitwise_or_zero": """
        // @axiom
        // @mode safeint
        // @requires x === 2147483648
        // @ensures result === -2147483648
        export function ax(x: number): number { return x | 0; }
    """,
    "toint32_uint32_ushr_zero": """
        // @axiom
        // @mode safeint
        // @requires x === -1
        // @ensures result === 4294967295
        export function ax(x: number): number { return x >>> 0; }
    """,
    "toint32_math_imul_wraps": """
        // @axiom
        // @mode safeint
        // @requires a === 65536 && b === 65536
        // @ensures result === 0
        export function ax(a: number, b: number): number { return Math.imul(a, b); }
    """,
    "bigint_add_unbounded_proved": """
        // @axiom
        // @requires a >= 0n && b >= 0n
        // @ensures result >= a && result >= b
        export function ax(a: bigint, b: bigint): bigint { return a + b; }
    """,
    "bigint_div_trunc_neg_pos": """
        // @axiom
        // @requires a === -7n && b === 2n
        // @ensures result === -3n
        export function ax(a: bigint, b: bigint): bigint { return a / b; }
    """,
    "bigint_rem_neg_pos": """
        // @axiom
        // @requires a === -7n && b === 2n
        // @ensures result === -1n
        export function ax(a: bigint, b: bigint): bigint { return a % b; }
    """,
    "bigint_neg_shift_left_floors": """
        // @axiom
        // @requires x === 8n
        // @ensures result === 2n
        export function ax(x: bigint): bigint { return x << (0n - 2n); }
    """,
    "bigint_neg_shift_right_muls": """
        // @axiom
        // @requires x === 3n
        // @ensures result === 12n
        export function ax(x: bigint): bigint { return x >> (0n - 2n); }
    """,
    "bigint_div_zero_refuted": """
        // @axiom
        // @ensures result === result
        export function ax(a: bigint, b: bigint): bigint { return a / b; }
    """,
    "js_untyped_discount_proved": """
        // @axiom
        // @param p: number
        // @param d: number
        // @mode safeint
        // @requires p >= 0 && p <= 1000000 && d >= 0 && d <= p
        // @ensures result >= 0 && result <= p
        function ax(p, d) { return p - d; }
    """,
    "js_untyped_discount_refuted": """
        // @axiom
        // @param p: number
        // @param d: number
        // @mode safeint
        // @requires p >= 0 && p <= 1000000 && d >= 0
        // @ensures result >= 0
        function ax(p, d) { return p - d; }
    """,
    "js_untyped_bool_return_inferred": """
        // @axiom
        // @param x: number
        // @mode safeint
        // @requires x >= 0 && x <= 100
        // @ensures result === true
        function ax(x) { return x >= 0; }
    """,
    "ts_str_length_utf16_ascii": """
        // @axiom
        // @requires s === "abc"
        // @ensures result === 3
        export function ax(s: string): number { return len(s); }
    """,
    "ts_str_strict_eq_proved": """
        // @axiom
        // @requires s === "ok"
        // @ensures result === true
        export function ax(s: string): boolean { return s === "ok"; }
    """,
    "ts_vacuous_safeint": """
        // @axiom
        // @mode safeint
        // @requires x > 5 && x < 2
        // @ensures result === x
        export function ax(x: number): number { return x; }
    """,
    "ts_vacuous_fp64": """
        // @axiom
        // @mode fp64
        // @requires x > 1.0 && x < 0.0
        // @ensures result === x
        export function ax(x: number): number { return x; }
    """,
    "ts_bounded_loop_12_proved": """
        // @axiom
        // @mode safeint
        // @requires x >= 0 && x <= 100
        // @ensures result === x + 12
        export function ax(x: number): number {
            let acc: number = x;
            for (let i: number = 0; i < 12; i = i + 1) { acc = acc + 1; }
            return acc;
        }
    """,
    "ts_bounded_loop_70_unknown": """
        // @axiom
        // @mode safeint
        // @requires x >= 0 && x <= 100
        // @ensures result >= 0
        export function ax(x: number): number {
            let acc: number = x;
            for (let i: number = 0; i < 70; i = i + 1) { acc = acc + 1; }
            return acc;
        }
    """,
    "safeint_is_safe_int_post": """
        // @axiom
        // @mode fp64
        // @requires x === 9007199254740991
        // @ensures result === true
        export function ax(x: number): boolean { return Number.isSafeInteger(x); }
    """,
    "safeint_percent_fee_nonneg": """
        // @axiom
        // @mode safeint
        // @requires amt >= 0 && amt <= 10000000 && pct >= 0 && pct <= 100
        // @ensures result >= 0 && result <= amt
        export function ax(amt: number, pct: number): number {
            return amt - Math.trunc((amt * pct) / 100);
        }
    """,
    "safeint_percent_fee_over100": """
        // @axiom
        // @mode safeint
        // @requires amt >= 0 && amt <= 10000000 && pct >= 0 && pct <= 150
        // @ensures result >= 0
        export function ax(amt: number, pct: number): number {
            return amt - Math.trunc((amt * pct) / 100);
        }
    """,
    "fp64_finite_clamp_range": """
        // @axiom
        // @mode fp64
        // @requires Number.isFinite(x)
        // @ensures result >= 0.0 && result <= 100.0
        export function ax(x: number): number {
            if (x < 0.0) { return 0.0; }
            if (x > 100.0) { return 100.0; }
            return x;
        }
    """,
    "fp64_sqrt_domain_not_needed": """
        // @axiom
        // @mode fp64
        // @requires x === 0.5 || x === 1.5
        // @ensures result > 0.0
        export function ax(x: number): number { return x; }
    """,
    "ts_default_param_unknown": """
        // @axiom
        // @mode safeint
        // @ensures result >= 0
        export function ax(x: number = 0): number { return x < 0 ? 0 : x; }
    """,
    "ts_arrow_or_ternary_clamping": """
        // @axiom
        // @mode safeint
        // @requires x >= -100 && x <= 100
        // @ensures result >= 0 && result <= 100
        export function ax(x: number): number { return x < 0 ? 0 : x; }
    """,
    "ts_strict_neq_neg_zero": """
        // @axiom
        // @mode fp64
        // @requires x === -0.0
        // @ensures result === false
        export function ax(x: number): boolean { return x !== 0.0; }
    """,
    "safeint_double_entry_transfer": """
        // @axiom
        // @mode safeint
        // @requires a >= 0 && a <= 100000000 && b >= 0 && b <= 100000000 && amt >= 0 && amt <= a
        // @ensures (a - amt) + result == a + b && result >= b
        export function ax(a: number, b: number, amt: number): number { return b + amt; }
    """,
}


@given(parsers.parse('a TypeScript/JS axiom case "{case_id}" in extension "{ext}"'), target_fixture="ts_ctx")
def given_ts_case(case_id: str, ext: str) -> PolyglotBddContext:
    assert case_id in _TS_CASES
    ctx = PolyglotBddContext()
    ctx.profile = f"{case_id}|{ext}"
    return ctx


@when(parsers.parse('ProverRegistry verifies that TS/JS case on "{platform}"'))
def when_verify_ts_case(tmp_path: Path, ts_ctx: PolyglotBddContext, platform: str) -> None:
    case_id, ext = (ts_ctx.profile or "|").split("|")
    target, results = verify_source_text(
        tmp_path,
        f"case_{case_id}{ext}",
        _TS_CASES[case_id],
        platforms=(platform,),
    )
    ts_ctx.target = target
    ts_ctx.results = results


@then(parsers.parse('the TS/JS verdict is "{expected_status}" with counterexample "{has_cex}"'))
def then_ts_case_verdict(ts_ctx: PolyglotBddContext, expected_status: str, has_cex: str) -> None:
    assert len(ts_ctx.results) == 1
    row = ts_ctx.results[0]
    assert row.status.value == expected_status, row.message
    assert (row.counterexample is not None) is (has_cex == "True"), row.counterexample
