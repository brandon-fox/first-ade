"""Tier 1 — F7: IEEE-754 Float32/Float64 + JS SafeInt + BigInt Semantics (6 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)


def test_t1_f07_ts_safeint_bounded_arithmetic_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "safeint.ts",
        """
        // @axiom
        // @mode safeint
        // @requires a >= 0 && a <= 1000000000 && b >= 0 && b <= 1000000000
        // @ensures result == a + b && result >= a
        export function sumCents(a: number, b: number): number {
            return a + b;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"sumCents": "proved"}, exact_ids=True)


def test_t1_f07_ts_fp64_finite_clamp_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "fp64.ts",
        """
        // @axiom
        // @mode fp64
        // @requires Number.isFinite(amount)
        // @ensures result >= 0
        export function clampFinite(amount: number): number {
            if (amount < 0) {
                return 0;
            }
            return amount;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"clampFinite": "proved"}, exact_ids=True)


def test_t1_f07_ts_bigint_conservation_and_truncating_div_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "bigint.ts",
        """
        // @axiom
        // @requires a >= 0n && b >= 0n
        // @ensures result == a + b && result >= a
        export function addSnowflake(a: bigint, b: bigint): bigint {
            return a + b;
        }

        // @axiom
        // @requires a == -7n && b == 2n
        // @ensures result == -3n
        export function truncDivBig(a: bigint, b: bigint): bigint {
            return a / b;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=2)
    assert_result_statuses(
        payload,
        {"addSnowflake": "proved", "truncDivBig": "proved"},
        exact_ids=True,
    )


def test_t1_f07_ts_toint32_bitwise_or_zero_and_shift_mask_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "bitwise.ts",
        """
        // @axiom
        // @requires x == 1
        // @ensures result == 1
        export function shiftMask32(x: number): number {
            return (x << 32) | 0;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"shiftMask32": "proved"}, exact_ids=True)


def test_t1_f07_js_untyped_with_param_annotations_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "discount.js",
        """
        // @axiom
        // @param price: number
        // @param discount: number
        // @mode safeint
        // @requires price >= 0 && price <= 1000000 && discount >= 0 && discount <= price
        // @ensures result >= 0 && result <= price
        function applyDiscount(price, discount) {
            return price - discount;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"applyDiscount": "proved"}, exact_ids=True)


def test_t1_f07_c_fp32_guarded_nonneg_clamp_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "fp32.c",
        """
        // @axiom
        // @mode fp32
        // @requires x >= 0.0 && x <= 1000.0
        // @ensures result >= 0.0
        float keep_nonneg(float x) {
            return x;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"keep_nonneg": "proved"}, exact_ids=True)
