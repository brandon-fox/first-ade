"""Executable pytest-bdd step suite for features/multilang_go_cloud_native_axioms.feature."""

from __future__ import annotations

from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from tests.bdd.conftest import PolyglotBddContext, verify_source_text

scenarios("../../features/multilang_go_cloud_native_axioms.feature")

_GO_CASES: dict[str, str] = {
    "lease_deadline_guarded_prv": """
        package lease
        // @axiom
        // @requires now >= 0 && now <= 4000000000000000000 && ttl >= 1 && ttl <= 3600000000000
        // @ensures result > now
        func Ax(now int64, ttl int64) int64 { return now + ttl }
    """,
    "lease_deadline_unguarded_ref": """
        package lease
        // @axiom
        // @requires now >= 0 && ttl >= 1
        // @ensures result > now
        func Ax(now int64, ttl int64) int64 { return now + ttl }
    """,
    "raft_quorum_odd_even_proved": """
        package raft
        // @axiom
        // @requires n >= 1 && n <= 1000000
        // @ensures result * 2 > n && result <= n
        func Ax(n int64) int64 { return (n / 2) + 1 }
    """,
    "raft_quorum_off_by_one_ref": """
        package raft
        // @axiom
        // @requires n >= 1 && n <= 1000000
        // @ensures result * 2 > n
        func Ax(n int64) int64 { return n / 2 }
    """,
    "raft_advance_term_proved": """
        package raft
        // @axiom
        // @requires cur >= 0 && inc >= 0
        // @ensures result >= cur && result >= inc
        func Ax(cur, inc int64) int64 {
            if inc > cur { return inc }
            return cur
        }
    """,
    "raft_advance_term_buggy_ref": """
        package raft
        // @axiom
        // @requires cur >= 0 && inc >= 0
        // @ensures result >= cur && result >= inc
        func Ax(cur, inc int64) int64 { return inc }
    """,
    "ring_next_slot_proved": """
        package ring
        // @axiom
        // @requires idx >= 0 && idx < cap && cap >= 1 && cap <= 1000000
        // @ensures result >= 0 && result < cap
        func Ax(idx, cap int64) int64 {
            nxt := idx + 1
            if nxt >= cap { return 0 }
            return nxt
        }
    """,
    "ring_next_slot_buggy_ref": """
        package ring
        // @axiom
        // @requires idx >= 0 && idx < cap && cap >= 1 && cap <= 1000000
        // @ensures result >= 0 && result < cap
        func Ax(idx, cap int64) int64 { return (idx + 1) % (cap * 2) }
    """,
    "neg_shift_left_panics": """
        package p
        // @axiom
        // @requires x == 1 && n >= -2 && n <= 2
        // @ensures result >= 0
        func Ax(x, n int32) int32 { return x << n }
    """,
    "neg_shift_right_panics": """
        package p
        // @axiom
        // @requires x == 16 && n >= -1 && n <= 2
        // @ensures result >= 0
        func Ax(x, n int32) int32 { return x >> n }
    """,
    "guarded_nonneg_shift_proved": """
        package p
        // @axiom
        // @requires n >= 0 && n <= 3
        // @ensures result >= 1 && result <= 8
        func Ax(n int32) int32 { return 1 << n }
    """,
    "oversize_shift_zeroes_clean": """
        package p
        // @axiom
        // @requires x >= 0 && s == 40
        // @ensures result == 0
        func Ax(x int32, s uint32) int32 { return x << s }
    """,
    "div_zero_panics": """
        package p
        // @axiom
        // @ensures result == result
        func Ax(a, b int32) int32 { return a / b }
    """,
    "min_int32_div_neg1_go_wraps": """
        package p
        // @axiom
        // @requires a == -2147483648 && b == -1
        // @ensures result == -2147483648
        func Ax(a, b int32) int32 { return a / b }
    """,
    "min_int32_rem_neg1_go_zero": """
        package p
        // @axiom
        // @requires a == -2147483648 && b == -1
        // @ensures result == 0
        func Ax(a, b int32) int32 { return a % b }
    """,
    "trunc_div_neg_pos_go": """
        package p
        // @axiom
        // @requires a == -7 && b == 2
        // @ensures result == -3
        func Ax(a, b int32) int32 { return a / b }
    """,
    "trunc_rem_neg_pos_go": """
        package p
        // @axiom
        // @requires a == -7 && b == 2
        // @ensures result == -1
        func Ax(a, b int32) int32 { return a % b }
    """,
    "grouped_params_int64_proved": """
        package p
        // @axiom
        // @requires a >= 0 && a <= 500 && b >= 0 && b <= 500
        // @ensures result == a + b
        func Ax(a, b int64) int64 { return a + b }
    """,
    "short_decl_assign_proved": """
        package p
        // @axiom
        // @requires a >= 0 && a <= 100
        // @ensures result == a + 5
        func Ax(a int64) int64 {
            x := a + 2
            y := x + 3
            return y
        }
    """,
    "go_int_64bit_linux_proved": """
        package p
        // @axiom
        // @requires u >= 0 && u <= 2147483640 && d >= 1 && d <= 100
        // @ensures result > u
        func Ax(u, d int) int { return u + d }
    """,
    "go_int_32bit_wasm32_refuted": """
        package p
        // @axiom
        // @requires u >= 0 && u <= 2147483640 && d >= 1 && d <= 100
        // @ensures result > u
        func Ax(u, d int) int { return u + d }
    """,
    "go_int64_portable_wasm32_prv": """
        package p
        // @axiom
        // @requires u >= 0 && u <= 2147483640 && d >= 1 && d <= 100
        // @ensures result > u
        func Ax(u, d int64) int64 { return u + d }
    """,
    "go_uint32_underflow_refuted": """
        package p
        // @axiom
        // @ensures result <= n
        func Ax(n uint32) uint32 { return n - 1 }
    """,
    "go_uint32_underflow_guarded": """
        package p
        // @axiom
        // @ensures result <= n
        func Ax(n uint32) uint32 {
            if n == 0 { return 0 }
            return n - 1
        }
    """,
    "go_byte_unsigned_8bit": """
        package p
        // @axiom
        // @ensures result >= 0 && result <= 255
        func Ax(b byte) byte { return b }
    """,
    "go_rune_signed_32bit": """
        package p
        // @axiom
        // @requires r >= 0 && r <= 1114111
        // @ensures result >= 0
        func Ax(r rune) rune { return r }
    """,
    "go_token_bucket_cap_proved": """
        package p
        // @axiom
        // @requires cur >= 0 && cur <= cap && add >= 0 && add <= 1000 && cap >= 1 && cap <= 10000
        // @ensures result <= cap && result >= cur
        func Ax(cur, add, cap int64) int64 {
            s := cur + add
            if s > cap { return cap }
            return s
        }
    """,
    "go_token_bucket_leak_ref": """
        package p
        // @axiom
        // @requires cur >= 0 && cur <= cap && add >= 0 && add <= 1000 && cap >= 1 && cap <= 10000
        // @ensures result <= cap
        func Ax(cur, add, cap int64) int64 { return cur + add }
    """,
    "go_backoff_shift_safe_prv": """
        package p
        // @axiom
        // @requires attempt >= 0
        // @ensures result >= 1 && result <= 1024
        func Ax(attempt int64) int64 {
            c := attempt
            if c > 10 { c = 10 }
            return 1 << uint64(c)
        }
    """,
    "go_backoff_shift_overflow": """
        package p
        // @axiom
        // @requires attempt >= 0 && attempt <= 35
        // @ensures result >= 1
        func Ax(attempt int32) int32 { return 1 << uint32(attempt) }
    """,
    "go_bounded_loop_8_proved": """
        package p
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 8
        func Ax(x int32) int32 {
            acc := x
            for i := 0; i < 8; i++ { acc = acc + 1 }
            return acc
        }
    """,
    "go_bounded_loop_65_unknown": """
        package p
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result >= 0
        func Ax(x int32) int32 {
            acc := x
            for i := 0; i < 65; i++ { acc = acc + 1 }
            return acc
        }
    """,
    "go_vacuous_contradiction": """
        package p
        // @axiom
        // @requires x > 10 && x < 2
        // @ensures result == x
        func Ax(x int32) int32 { return x }
    """,
    "go_bool_idempotence_proved": """
        package p
        // @axiom
        // @ensures result == a
        func Ax(a bool) bool { return a && a }
    """,
    "go_explicit_widening_cast": """
        package p
        // @axiom
        // @requires a >= 0 && b >= 0
        // @ensures result >= 0
        func Ax(a, b int32) int64 { return int64(a) * int64(b) }
    """,
    "go_mask_low_nibble": """
        package p
        // @axiom
        // @ensures result >= 0 && result <= 15
        func Ax(x uint32) uint32 { return x & 15 }
    """,
    "go_float64_finite_clamp": """
        package p
        // @axiom
        // @requires Number.isFinite(x)
        // @ensures result >= 0.0
        func Ax(x float64) float64 {
            if x < 0.0 { return 0.0 }
            return x
        }
    """,
    "go_float64_nan_unguarded": """
        package p
        // @axiom
        // @ensures result >= 0.0
        func Ax(x float64) float64 {
            if x < 0.0 { return 0.0 }
            return x
        }
    """,
    "go_div_rem_euclid_identity": """
        package p
        // @axiom
        // @requires a >= -100 && a <= 100 && b >= -10 && b <= 10 && b != 0
        // @ensures result == a
        func Ax(a, b int32) int32 { return (a/b)*b + (a%b) }
    """,
    "go_string_eq_proved": """
        package p
        // @axiom
        // @requires s == "ready"
        // @ensures result == true
        func Ax(s string) bool { return s == "ready" }
    """,
    "go_abs_min_int64_wraps": """
        package p
        // @axiom
        // @ensures result >= 0
        func Ax(x int64) int64 {
            if x < 0 { return -x }
            return x
        }
    """,
    "go_clamp_window_bounded": """
        package p
        // @axiom
        // @ensures result >= 10 && result <= 100
        func Ax(v int64) int64 {
            if v < 10 { return 10 }
            if v > 100 { return 100 }
            return v
        }
    """,
    "go_quota_transfer_conserved": """
        package p
        // @axiom
        // @requires a >= 0 && a <= 1000000 && b >= 0 && b <= 1000000 && amt > 0 && amt <= a
        // @ensures (a - amt) + result == a + b
        func Ax(a, b, amt int64) int64 { return b + amt }
    """,
    "go_quota_transfer_overdraft": """
        package p
        // @axiom
        // @requires a >= 0 && a <= 1000000 && amt >= 0 && amt <= 1000000
        // @ensures result >= 0
        func Ax(a, amt int64) int64 { return a - amt }
    """,
    "go_saturating_counter_uint64": """
        package p
        // @axiom
        // @requires c <= 1000000 && d <= 1000000
        // @ensures result >= c
        func Ax(c, d uint64) uint64 { return c + d }
    """,
    "go_monotonic_epoch_proved": """
        package p
        // @axiom
        // @requires a >= 0 && b >= 0
        // @ensures result >= a && result >= b
        func Ax(a, b int64) int64 {
            if a >= b { return a }
            return b
        }
    """,
    "go_unsigned_shr_logical": """
        package p
        // @axiom
        // @requires x == 4294967295 && s == 1
        // @ensures result == 2147483647
        func Ax(x uint32, s uint32) uint32 { return x >> s }
    """,
    "go_signed_shr_arithmetic": """
        package p
        // @axiom
        // @requires x == -2 && s == 1
        // @ensures result == -1
        func Ax(x int32, s uint32) int32 { return x >> s }
    """,
    "go_multi_clause_requires": """
        package p
        // @axiom
        // @requires x >= 0 && x <= 100
        // @requires y >= 0 && y <= 100
        // @ensures result >= 0 && result <= 200
        func Ax(x, y int32) int32 { return x + y }
    """,
    "go_else_if_tier_routing": """
        package p
        // @axiom
        // @requires score >= 0 && score <= 100
        // @ensures result >= 1 && result <= 3
        func Ax(score int32) int32 {
            if score >= 80 {
                return 3
            } else if score >= 50 {
                return 2
            } else {
                return 1
            }
        }
    """,
}


@given(parsers.parse('a Go cloud-native axiom case "{case_id}"'), target_fixture="go_ctx")
def given_go_case(case_id: str) -> PolyglotBddContext:
    assert case_id in _GO_CASES
    ctx = PolyglotBddContext()
    ctx.profile = case_id
    return ctx


@when(parsers.parse('ProverRegistry verifies that Go case on "{platform}"'))
def when_verify_go_case(tmp_path: Path, go_ctx: PolyglotBddContext, platform: str) -> None:
    case_id = go_ctx.profile or ""
    target, results = verify_source_text(
        tmp_path,
        f"{case_id}.go",
        _GO_CASES[case_id],
        platforms=(platform,),
    )
    go_ctx.target = target
    go_ctx.results = results


@then(parsers.parse('the Go verdict is "{expected_status}" with counterexample "{has_cex}"'))
def then_go_case_verdict(go_ctx: PolyglotBddContext, expected_status: str, has_cex: str) -> None:
    assert len(go_ctx.results) == 1
    row = go_ctx.results[0]
    assert row.status.value == expected_status, row.message
    assert (row.counterexample is not None) is (has_cex == "True"), row.counterexample
