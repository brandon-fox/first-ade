"""Tier 2 — F4: Polyglot IR & 3-Stage Z3 Engine Edge Cases (6 test functions)."""

from __future__ import annotations

from pathlib import Path

import pytest

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)

CLEAN_C = """
#include <stdint.h>

// @axiom
// @requires x >= 0 && x <= 10
// @ensures result == x + 1
int32_t inc_ok(int32_t x) {
    return x + 1;
}
"""


def test_t2_f04_transitive_cycle_vacuous_preconditions(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "cycle.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires a < b
        // @requires b < c
        // @requires c < a
        // @ensures result == a
        int32_t cycle_pre(int32_t a, int32_t b, int32_t c) {
            return a;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"cycle_pre": "vacuous"}, exact_ids=True)


def test_t2_f04_tiny_rlimit_triggers_unknown_fail_closed(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "hard_fp64.c",
        """
        // @axiom
        // @mode fp64
        // @requires a >= 0.0 && a <= 100.0 && b >= 0.0 && b <= 100.0 && c >= 0.0 && c <= 100.0
        // @ensures result >= 0.0
        double fp_hard(double a, double b, double c) {
            return (a * b) + c;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--rlimit", "1", "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"fp_hard": "unknown"}, exact_ids=True)


@pytest.mark.parametrize("rlimit_args", [["--rlimit", "0"], ["--rlimit=-5"]])
def test_t2_f04_nonpositive_rlimit_rejected_with_exit_1(tmp_path: Path, rlimit_args: list[str]) -> None:
    target = write_source(tmp_path, "clean.c", CLEAN_C)
    res = run_cli(["verify", str(target), *rlimit_args, "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert res.stderr.strip() != ""


def test_t2_f04_non_integer_rlimit_click_usage_error_exit_2(tmp_path: Path) -> None:
    target = write_source(tmp_path, "clean.c", CLEAN_C)
    res = run_cli(["verify", str(target), "--rlimit", "abc"])
    assert res.exit_code == 2, res.combined_output
    assert res.stderr.strip() != ""
    stderr_l = res.stderr.lower()
    assert "no such option" not in stderr_l, res.stderr
    assert "abc" in stderr_l, res.stderr


def test_t2_f04_unbounded_symbolic_while_loop_returns_unknown(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "loop_unbounded.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires n >= 0
        // @ensures result == 0
        int32_t count_down(int32_t n) {
            while (n > 0) {
                n = n - 1;
            }
            return n;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"count_down": "unknown"}, exact_ids=True)


def test_t2_f04_recursive_function_fails_closed_unknown(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "rec.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires n >= 0 && n <= 10
        // @ensures result >= 0
        int32_t rec_sum(int32_t n) {
            if (n <= 0) {
                return 0;
            }
            return n + rec_sum(n - 1);
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"rec_sum": "unknown"}, exact_ids=True)
