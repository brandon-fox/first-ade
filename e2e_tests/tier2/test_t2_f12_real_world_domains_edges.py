"""Tier 2 — F12: Real-World Domain Buggy/Mutation Refutations (6 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)


def test_t2_f12_buggy_java_fee_int_mul_overflow_refuted(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "BuggyFee.java",
        """
        public class BuggyFee {
            // @axiom
            // @requires amount >= 0 && amount <= 1000000 && bps >= 0 && bps <= 10000
            // @ensures result >= 0 && result <= amount
            public static int buggyFee(int amount, int bps) {
                return (amount * bps) / 10000;
            }
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"buggyFee": "refuted"})


def test_t2_f12_buggy_ts_webhook_missing_future_bound_refuted(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "buggy_webhook.ts",
        """
        // @axiom
        // @mode safeint
        // @requires now >= 1000000 && now <= 2000000000 && ts >= 0 && ts <= 2000000000
        // @requires tolerance >= 0 && tolerance <= 600
        // @ensures !result || (ts >= now - tolerance && ts <= now + tolerance)
        export function buggyAcceptWebhook(now: number, ts: number, tolerance: number): boolean {
            return now - ts <= tolerance;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"buggyAcceptWebhook": "refuted"}, exact_ids=True)


def test_t2_f12_buggy_go_duration_ns_overflow_refuted(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "buggy_dur.go",
        """
        package dur

        // @axiom
        // @requires seconds >= 0 && seconds <= 10000000000
        // @ensures result >= 0
        func ToNanos(seconds int64) int64 {
            return seconds * 1000000000
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"ToNanos": "refuted"}, exact_ids=True)


def test_t2_f12_buggy_rust_dma_offset_plus_len_wraparound_refuted(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "buggy_dma.rs",
        """
        // @axiom
        // @ensures !result || (offset <= cap && len <= cap - offset)
        pub fn buggy_dma_bounds(offset: usize, len: usize, cap: usize) -> bool {
            offset.wrapping_add(len) <= cap
        }
        """,
    )
    res = run_cli(["verify", str(target), "--profile", "release", "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"buggy_dma_bounds": "refuted"}, exact_ids=True)


def test_t2_f12_buggy_c_q16_torque_wrap_inversion_refuted(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "buggy_torque.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires a >= 0 && b >= 0
        // @ensures result >= 0
        int32_t buggy_q16_add(int32_t a, int32_t b) {
            return a + b;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"buggy_q16_add": "refuted"}, exact_ids=True)


def test_t2_f12_buggy_smt2_aviation_fuel_reserve_breach_refuted(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "buggy_fuel.smt2",
        """
        ; @axiom buggy_aviation_fuel_reserve
        (declare-const fuel Int)
        (declare-const mission_burn Int)
        (declare-const reserve_min Int)
        (assert (> reserve_min 0))
        (assert (>= mission_burn 0))
        (assert (>= fuel mission_burn))
        ; @goal
        (assert (not (>= (- fuel mission_burn) reserve_min)))
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"buggy_aviation_fuel_reserve": "refuted"}, exact_ids=True)
