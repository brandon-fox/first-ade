"""Tier 3 — Cross-Feature Pairwise Tests: JS/TS Numeric Modes & IEEE-754 Boundaries (4 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)


def test_ts_safeint_vs_fp64_max_safe_integer_boundaries(tmp_path: Path) -> None:
    for mode in ("safeint", "fp64"):
        fail_file = write_source(
            tmp_path,
            f"boundary_fail_{mode}.ts",
            f"""
            // @axiom
            // @mode {mode}
            // @requires x >= 0 && x <= 9007199254740992
            // @ensures result > x
            export function incFail(x: number): number {{
                return x + 1;
            }}
            """,
        )
        ok_file = write_source(
            tmp_path,
            f"boundary_ok_{mode}.ts",
            f"""
            // @axiom
            // @mode {mode}
            // @requires x >= 0 && x <= 9007199254740990
            // @ensures result > x
            export function incOk(x: number): number {{
                return x + 1;
            }}
            """,
        )

        r_fail = run_cli(["verify", str(fail_file), "--format", "json"])
        assert r_fail.exit_code == 2, f"{mode} fail: {r_fail.combined_output}"
        p_fail = parse_json_output(r_fail)
        assert_v01_json_schema(p_fail, expect_ok=False, expected_count=1)
        assert_result_statuses(p_fail, {"incFail": "refuted"}, exact_ids=True)

        r_ok = run_cli(["verify", str(ok_file), "--format", "json"])
        assert r_ok.exit_code == 0, f"{mode} ok: {r_ok.combined_output}"
        p_ok = parse_json_output(r_ok)
        assert_v01_json_schema(p_ok, expect_ok=True, expected_count=1)
        assert_result_statuses(p_ok, {"incOk": "proved"}, exact_ids=True)


def test_ts_fp64_nan_and_infinity_guards_vs_repaired(tmp_path: Path) -> None:
    nan_bug = write_source(
        tmp_path,
        "nan_bug.ts",
        """
        // @axiom
        // @mode fp64
        // @ensures result >= 0.0
        export function clampNaive(amount: number): number {
            if (amount < 0.0) {
                return 0.0;
            }
            return amount;
        }
        """,
    )
    repaired = write_source(
        tmp_path,
        "repaired.ts",
        """
        // @axiom
        // @mode fp64
        // @ensures result >= 0.0 && result <= 1000000.0
        export function clampSafe(amount: number): number {
            if (amount >= 0.0 && amount <= 1000000.0) {
                return amount;
            }
            return 0.0;
        }
        """,
    )
    inf_bug = write_source(
        tmp_path,
        "inf_bug.ts",
        """
        // @axiom
        // @mode fp64
        // @requires amount >= 0.0
        // @ensures result - amount == 0.0
        export function identityInf(amount: number): number {
            return amount;
        }
        """,
    )

    r_nan = run_cli(["verify", str(nan_bug), "--format", "json"])
    assert r_nan.exit_code == 2, r_nan.combined_output
    p_nan = parse_json_output(r_nan)
    assert_v01_json_schema(p_nan, expect_ok=False, expected_count=1)
    assert_result_statuses(p_nan, {"clampNaive": "refuted"}, exact_ids=True)

    r_ok = run_cli(["verify", str(repaired), "--format", "json"])
    assert r_ok.exit_code == 0, r_ok.combined_output
    p_ok = parse_json_output(r_ok)
    assert_v01_json_schema(p_ok, expect_ok=True, expected_count=1)
    assert_result_statuses(p_ok, {"clampSafe": "proved"}, exact_ids=True)

    r_inf = run_cli(["verify", str(inf_bug), "--format", "json"])
    assert r_inf.exit_code == 2, r_inf.combined_output
    p_inf = parse_json_output(r_inf)
    assert_v01_json_schema(p_inf, expect_ok=False, expected_count=1)
    assert_result_statuses(p_inf, {"identityInf": "refuted"}, exact_ids=True)


def test_ts_fp64_signed_zero_equality_and_reciprocal(tmp_path: Path) -> None:
    eq_zero = write_source(
        tmp_path,
        "signed_zero_eq.ts",
        """
        // @axiom
        // @mode fp64
        // @requires x == 0.0
        // @ensures result == true
        export function zeroEqNegZero(x: number): boolean {
            return x == -0.0;
        }
        """,
    )
    recip_zero = write_source(
        tmp_path,
        "signed_zero_recip.ts",
        """
        // @axiom
        // @mode fp64
        // @requires x == 0.0
        // @ensures result > 0.0
        export function recipZero(x: number): number {
            return 1.0 / x;
        }
        """,
    )

    r_eq = run_cli(["verify", str(eq_zero), "--format", "json"])
    assert r_eq.exit_code == 0, r_eq.combined_output
    p_eq = parse_json_output(r_eq)
    assert_v01_json_schema(p_eq, expect_ok=True, expected_count=1)
    assert_result_statuses(p_eq, {"zeroEqNegZero": "proved"}, exact_ids=True)

    r_rec = run_cli(["verify", str(recip_zero), "--format", "json"])
    assert r_rec.exit_code == 2, r_rec.combined_output
    p_rec = parse_json_output(r_rec)
    assert_v01_json_schema(p_rec, expect_ok=False, expected_count=1)
    assert_result_statuses(p_rec, {"recipZero": "refuted"}, exact_ids=True)


def test_js_untyped_param_annotations_modes_and_bigint(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "js_modes.js",
        """
        // @axiom
        // @mode safeint
        // @param a: number
        // @param b: number
        // @requires a >= 0 && a <= 1000000 && b >= 0 && b <= 1000000
        // @ensures result == a + b
        function addSafe(a, b) {
            return a + b;
        }

        // @axiom
        // @mode fp64
        // @param a: number
        // @param b: number
        // @requires a >= 0.0 && a <= 1000.0 && b >= 0.0 && b <= 1000.0
        // @ensures result >= 0.0
        function addFp(a, b) {
            return a + b;
        }

        // @axiom
        // @param x: bigint
        // @requires x >= 9007199254740992n
        // @ensures result > x
        function incBeyondSafeInt(x) {
            return x + 1n;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=3)
    assert_result_statuses(
        payload,
        {"addSafe": "proved", "addFp": "proved", "incBeyondSafeInt": "proved"},
        exact_ids=True,
    )
