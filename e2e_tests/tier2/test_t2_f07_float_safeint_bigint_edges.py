"""Tier 2 — F7: IEEE-754 Float, SafeInt & BigInt Edge Cases (6 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)


def test_t2_f07_ts_nan_comparison_bypass_refuted_in_fp64(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "nan_bypass.ts",
        """
        // @axiom
        // @mode fp64
        // @ensures result >= 0
        export function buggyClamp(amount: number): number {
            if (amount < 0) {
                return 0;
            }
            return amount;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    matched = assert_result_statuses(payload, {"buggyClamp": "refuted"}, exact_ids=True)
    assert "nan" in matched["buggyClamp"]["counterexample"].lower()


def test_t2_f07_ts_2_pow_53_precision_loss_refuted_in_fp64_and_safeint(tmp_path: Path) -> None:
    fp64_file = write_source(
        tmp_path,
        "fp64_loss.ts",
        """
        // @axiom
        // @mode fp64
        // @requires x >= 0 && x <= 9007199254740992
        // @ensures result > x
        export function incFp64(x: number): number {
            return x + 1;
        }
        """,
    )
    safeint_file = write_source(
        tmp_path,
        "safeint_loss.ts",
        """
        // @axiom
        // @mode safeint
        // @requires x >= 0 && x <= 9007199254740991
        // @ensures result > x
        export function incSafeInt(x: number): number {
            return x + 1;
        }
        """,
    )

    for path, name in ((fp64_file, "incFp64"), (safeint_file, "incSafeInt")):
        res = run_cli(["verify", str(path), "--format", "json"])
        assert res.exit_code == 2, f"{path.name}: {res.combined_output}"
        payload = parse_json_output(res)
        assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
        assert_result_statuses(payload, {name: "refuted"}, exact_ids=True)


def test_t2_f07_ts_signed_zero_object_is_vs_triple_eq_and_infinity_nan(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "specials.ts",
        """
        // @axiom
        // @mode fp64
        // @requires x == 0
        // @ensures result
        export function negZeroObjectIs(x: number): boolean {
            return Object.is(x, 0);
        }

        // @axiom
        // @mode fp64
        // @requires x > 0
        // @ensures result == 0
        export function infSubInf(x: number): number {
            return x - x;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=2)
    assert_result_statuses(
        payload,
        {"negZeroObjectIs": "refuted", "infSubInf": "refuted"},
        exact_ids=True,
    )


def test_t2_f07_ts_bigint_div_by_zero_refuted_and_neg_rem_boundary(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "bigint_edges.ts",
        """
        // @axiom
        // @ensures result == result
        export function divBig(a: bigint, b: bigint): bigint {
            return a / b;
        }

        // @axiom
        // @requires a == -7n && b == 2n
        // @ensures result == 1n
        export function bigintNegRemWrong(a: bigint, b: bigint): bigint {
            return a % b;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=2)
    assert_result_statuses(
        payload,
        {"divBig": "refuted", "bigintNegRemWrong": "refuted"},
        exact_ids=True,
    )


def test_t2_f07_ts_toint32_wraparound_refuted(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "toint32.ts",
        """
        // @axiom
        // @mode safeint
        // @requires x >= 0 && x <= 2147483647
        // @ensures result >= x
        export function incInt32(x: number): number {
            return (x + 1) | 0;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    matched = assert_result_statuses(payload, {"incInt32": "refuted"}, exact_ids=True)
    assert "2147483647" in matched["incInt32"]["counterexample"]


def test_t2_f07_fp64_decimal_rounding_0_1_plus_0_2_neq_0_3_refuted(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "tenth.ts",
        """
        // @axiom
        // @mode fp64
        // @requires x == 0.1 && y == 0.2
        // @ensures result == 0.3
        export function addTenth(x: number, y: number): number {
            return x + y;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"addTenth": "refuted"}, exact_ids=True)
