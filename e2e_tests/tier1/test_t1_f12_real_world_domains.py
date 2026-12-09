"""Tier 1 — F12: Self-Contained Real-World Domain Axioms (6 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_platform_matrix,
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)


def test_t1_f12_java_springboot_zero_dust_fee_settlement_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "FeeSettlement.java",
        """
        public class FeeSettlement {
            // @axiom
            // @requires amount >= 0 && amount <= 1000000000 && bps >= 0 && bps <= 3000
            // @ensures result >= 0 && result <= amount && result + ((amount * bps) / 10000) == amount
            public static long merchantNet(long amount, long bps) {
                long fee = (amount * bps) / 10000;
                return amount - fee;
            }
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"merchantNet": "proved"})


def test_t1_f12_ts_express_jwt_window_and_webhook_replay_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "webhook.ts",
        """
        // @axiom
        // @mode safeint
        // @requires now >= 1000000 && now <= 2000000000 && ts >= 0 && ts <= 2000000000
        // @requires tolerance >= 0 && tolerance <= 600
        // @ensures result == 0 || (ts >= now - tolerance && ts <= now + tolerance)
        export function acceptWebhook(now: number, ts: number, tolerance: number): number {
            if (ts < now - tolerance) {
                return 0;
            }
            if (ts > now + tolerance) {
                return 0;
            }
            return 1;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"acceptWebhook": "proved"}, exact_ids=True)


def test_t1_f12_go_raft_quorum_intersection_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "raft.go",
        """
        package raft

        // @axiom
        // @requires n >= 1 && n <= 1000000
        // @ensures result * 2 > n && result <= n
        func Quorum(n int64) int64 {
            return (n / 2) + 1
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"Quorum": "proved"}, exact_ids=True)


def test_t1_f12_rust_dma_overflow_free_bounds_check_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "dma.rs",
        """
        // @axiom
        // @ensures !result || (offset <= cap && len <= cap - offset)
        pub fn dma_in_bounds(offset: usize, len: usize, cap: usize) -> bool {
            offset <= cap && len <= cap - offset
        }
        """,
    )
    res = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "linux-x86_64,wasm32",
            "--format",
            "json",
        ]
    )
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=2)
    assert_platform_matrix(
        payload,
        "dma_in_bounds",
        {"linux-x86_64": "proved", "wasm32": "proved"},
        expected_language="rust",
    )


def test_t1_f12_c_embedded_q16_saturating_torque_and_tlv_guard_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "embedded.c",
        """
        #include <stdint.h>

        // @axiom
        // @ensures result <= frame_len
        uint32_t tlv_payload_len(uint32_t frame_len) {
            if (frame_len < 4u) {
                return 0u;
            }
            return frame_len - 4u;
        }

        // @axiom
        // @ensures result >= -10000 && result <= 10000
        int32_t clamp_torque(int32_t cmd) {
            if (cmd < -10000) {
                return -10000;
            }
            if (cmd > 10000) {
                return 10000;
            }
            return cmd;
        }
        """,
    )
    res = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "linux-x86_64,embedded-arm32",
            "--format",
            "json",
        ]
    )
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=4)
    assert_platform_matrix(
        payload,
        "tlv_payload_len",
        {"linux-x86_64": "proved", "embedded-arm32": "proved"},
        expected_language="c",
    )
    assert_platform_matrix(
        payload,
        "clamp_torque",
        {"linux-x86_64": "proved", "embedded-arm32": "proved"},
        expected_language="c",
    )


def test_t1_f12_python_bms_soc_clamp_and_smt2_aviation_fuel_reserve_proved(tmp_path: Path) -> None:
    py_file = write_source(
        tmp_path,
        "bms.py",
        """
        import icontract


        @icontract.require(lambda min_soc, max_soc: 0 <= min_soc <= max_soc <= 100)
        @icontract.ensure(lambda min_soc, max_soc, result: min_soc <= result <= max_soc)
        def clamp_soc(soc: int, min_soc: int, max_soc: int) -> int:
            if soc < min_soc:
                return min_soc
            if soc > max_soc:
                return max_soc
            return soc
        """,
    )
    smt_file = write_source(
        tmp_path,
        "fuel.smt2",
        """
        ; @axiom aviation_bingo_fuel_reserve
        (declare-const fuel Int)
        (declare-const mission_burn Int)
        (declare-const reserve_min Int)
        (assert (> reserve_min 0))
        (assert (>= mission_burn 0))
        (assert (>= fuel (+ mission_burn reserve_min)))
        ; @goal
        (assert (not (>= (- fuel mission_burn) reserve_min)))
        """,
    )

    res_py = run_cli(["verify", str(py_file), "--format", "json"])
    assert res_py.exit_code == 0, res_py.combined_output
    p_py = parse_json_output(res_py)
    assert_v01_json_schema(p_py, exact_v01_keys=True, expect_ok=True, expected_count=1)
    assert_result_statuses(p_py, {"clamp_soc": "proved"}, exact_ids=True)

    res_smt = run_cli(["verify", str(smt_file), "--format", "json"])
    assert res_smt.exit_code == 0, res_smt.combined_output
    p_smt = parse_json_output(res_smt)
    assert_v01_json_schema(p_smt, expect_ok=True, expected_count=1)
    assert_result_statuses(p_smt, {"aviation_bingo_fuel_reserve": "proved"}, exact_ids=True)
