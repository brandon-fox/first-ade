"""Tier 4 — Real-World Scenario Module 4.4: Safety-Critical Aviation, Clinical & Embedded Systems (3 scenarios)."""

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


def test_e2e_aviation_and_bms_safety_critical_pipeline(tmp_path: Path) -> None:
    # Phase 1: C raw int32_t Q16.16 signed-overflow UB caught
    buggy_c = write_source(
        tmp_path,
        "phase1/q16_torque.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires base_q16 >= 0 && trim_q16 >= 0
        // @ensures result >= 0
        int32_t combine_torque_buggy(int32_t base_q16, int32_t trim_q16) {
            return base_q16 + trim_q16;
        }
        """,
    )
    res_bug = run_cli(["verify", str(buggy_c), "--format", "json"])
    assert res_bug.exit_code == 2, res_bug.combined_output
    p_bug = parse_json_output(res_bug)
    assert_v01_json_schema(p_bug, expect_ok=False, expected_count=1)
    assert_result_statuses(p_bug, {"combine_torque_buggy": "refuted"}, exact_ids=True)

    # Phase 2: Repaired safety-critical workspace across C + Rust + SMT-LIB2
    clean = tmp_path / "phase2_safety"
    write_source(
        clean,
        "c/q16_torque.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires base_q16 >= -6553600 && base_q16 <= 6553600 && trim_q16 >= -6553600 && trim_q16 <= 6553600
        // @ensures result >= -6553600 && result <= 6553600
        int32_t combine_torque_sat(int32_t base_q16, int32_t trim_q16) {
            int64_t wide = (int64_t)base_q16 + (int64_t)trim_q16;
            if (wide > 6553600) {
                return 6553600;
            }
            if (wide < -6553600) {
                return -6553600;
            }
            return (int32_t)wide;
        }
        """,
    )
    write_source(
        clean,
        "rust/bms_actuator.rs",
        """
        // @axiom
        // @requires soc_pct >= 0 && soc_pct <= 100 && temp_c >= -40 && temp_c <= 125
        // @ensures !result || (soc_pct >= 15 && soc_pct <= 95 && temp_c <= 60)
        pub fn allow_fast_charge(soc_pct: i32, temp_c: i32) -> bool {
            soc_pct >= 15 && soc_pct <= 95 && temp_c <= 60
        }
        """,
    )
    write_source(
        clean,
        "specs/bingo_interlock.smt2",
        """
        ; @axiom bingo_fuel_interlock
        (declare-const fuel_kg Int)
        (declare-const burn_to_alt_kg Int)
        (declare-const reserve_kg Int)
        (assert (> reserve_kg 0))
        (assert (>= burn_to_alt_kg 0))
        (assert (>= fuel_kg (+ burn_to_alt_kg reserve_kg)))
        ; @goal
        (assert (not (>= (- fuel_kg burn_to_alt_kg) reserve_kg)))
        """,
    )

    for profile in ("debug", "release"):
        res_ok = run_cli(["verify", str(clean), "--profile", profile, "--format", "json"])
        assert res_ok.exit_code == 0, f"{profile}: {res_ok.combined_output}"
        p_ok = parse_json_output(res_ok)
        assert_v01_json_schema(p_ok, expect_ok=True, expected_count=3)
        assert_result_statuses(
            p_ok,
            {
                "combine_torque_sat": "proved",
                "allow_fast_charge": "proved",
                "bingo_fuel_interlock": "proved",
            },
            exact_ids=True,
        )


def test_e2e_clinical_dosage_polyglot_safety_suite(tmp_path: Path) -> None:
    # Phase 1: Buggy C microgram overflow + Java missing cumulative daily ceiling
    buggy = tmp_path / "clinical_buggy"
    write_source(
        buggy,
        "c/pump_dosage.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires rate_mcg_hr >= 0 && rate_mcg_hr <= 500000 && hours >= 1 && hours <= 5000
        // @ensures result >= 0
        int32_t total_infusion_buggy(int32_t rate_mcg_hr, int32_t hours) {
            return rate_mcg_hr * hours;
        }
        """,
    )
    write_source(
        buggy,
        "java/DosageValidator.java",
        """
        public class DosageValidator {
            // @axiom
            // @requires doseMg >= 0 && doseMg <= 500 && priorDailyMg >= 0 && priorDailyMg <= 4000 && dailyMaxMg == 4000
            // @ensures !result || (doseMg <= 500 && priorDailyMg + doseMg <= dailyMaxMg)
            public static boolean approveDoseBuggy(int doseMg, int priorDailyMg, int dailyMaxMg) {
                return doseMg <= 500;
            }
        }
        """,
    )
    res_bug = run_cli(["verify", str(buggy), "--format", "json"])
    assert res_bug.exit_code == 2, res_bug.combined_output
    p_bug = parse_json_output(res_bug)
    assert_v01_json_schema(p_bug, expect_ok=False, expected_count=2)
    assert_result_statuses(
        p_bug,
        {"total_infusion_buggy": "refuted", "approveDoseBuggy": "refuted"},
    )

    # Phase 2: Repaired polyglot clinical dosage suite (C + Java + Python)
    fixed = tmp_path / "clinical_clean"
    write_source(
        fixed,
        "c/pump_dosage.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires rate_mcg_hr >= 0 && rate_mcg_hr <= 500000 && hours >= 1 && hours <= 5000
        // @ensures result >= 0 && result <= 2500000000
        int64_t total_infusion_safe(int64_t rate_mcg_hr, int64_t hours) {
            return rate_mcg_hr * hours;
        }
        """,
    )
    write_source(
        fixed,
        "java/DosageValidator.java",
        """
        public class DosageValidator {
            // @axiom
            // @requires doseMg >= 0 && doseMg <= 500 && priorDailyMg >= 0 && priorDailyMg <= 4000 && dailyMaxMg == 4000
            // @ensures !result || (doseMg <= 500 && priorDailyMg + doseMg <= dailyMaxMg)
            public static boolean approveDoseSafe(int doseMg, int priorDailyMg, int dailyMaxMg) {
                return doseMg <= 500 && priorDailyMg + doseMg <= dailyMaxMg;
            }
        }
        """,
    )
    write_source(
        fixed,
        "py/dosage_audit.py",
        """
        import icontract


        @icontract.require(lambda prior_mg, dose_mg, limit_mg: prior_mg >= 0 and dose_mg >= 0 and limit_mg > 0)
        @icontract.ensure(lambda prior_mg, dose_mg, limit_mg, result: (not result) or (prior_mg + dose_mg <= limit_mg))
        def audit_daily_limit(prior_mg: int, dose_mg: int, limit_mg: int) -> bool:
            return prior_mg + dose_mg <= limit_mg
        """,
    )
    res_fix = run_cli(["verify", str(fixed), "--format", "json"])
    assert res_fix.exit_code == 0, res_fix.combined_output
    p_fix = parse_json_output(res_fix)
    assert_v01_json_schema(p_fix, expect_ok=True, expected_count=3)
    assert_result_statuses(
        p_fix,
        {
            "total_infusion_safe": "proved",
            "approveDoseSafe": "proved",
            "audit_daily_limit": "proved",
        },
    )


def test_e2e_embedded_arm32_watchdog_and_y2038_firmware(tmp_path: Path) -> None:
    plats = "embedded-arm32,linux-x86_64"

    # Phase 1: Buggy MCU firmware (Y2038 time_t, signed char UART LUT, INT32_MIN / -1)
    buggy = tmp_path / "fw_buggy"
    write_source(
        buggy,
        "watchdog.c",
        """
        #include <stdint.h>
        #include <time.h>

        // @axiom
        // @requires now >= 1700000000 && now <= 2147483647 && timeout_s >= 1 && timeout_s <= 600
        // @ensures result > now
        time_t watchdog_deadline(time_t now, time_t timeout_s) {
            return now + timeout_s;
        }

        // @axiom
        // @ensures result >= 0 && result <= 255
        int uart_lut_idx(char rx_byte) {
            return (int)rx_byte;
        }

        // @axiom
        // @requires scale != 0
        // @ensures result == result
        int32_t scale_adc(int32_t reading, int32_t scale) {
            return reading / scale;
        }
        """,
    )

    res_bug = run_cli(["verify", str(buggy), "--platform", plats, "--format", "json"])
    assert res_bug.exit_code == 2, res_bug.combined_output
    p_bug = parse_json_output(res_bug)
    assert_v01_json_schema(p_bug, expect_ok=False, expected_count=6)
    assert_platform_matrix(
        p_bug,
        "watchdog_deadline",
        {"embedded-arm32": "refuted", "linux-x86_64": "proved"},
        expected_language="c",
    )
    assert_platform_matrix(
        p_bug,
        "uart_lut_idx",
        {"embedded-arm32": "proved", "linux-x86_64": "refuted"},
        expected_language="c",
    )
    assert_platform_matrix(
        p_bug,
        "scale_adc",
        {"embedded-arm32": "refuted", "linux-x86_64": "refuted"},
        expected_language="c",
    )

    # Phase 2: Repaired portable MCU + host simulator firmware
    fixed = tmp_path / "fw_clean"
    write_source(
        fixed,
        "watchdog.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires now >= 1700000000 && now <= 2147483647 && timeout_s >= 1 && timeout_s <= 600
        // @ensures result > now
        int64_t watchdog_deadline(int64_t now, int64_t timeout_s) {
            return now + timeout_s;
        }

        // @axiom
        // @ensures result >= 0 && result <= 255
        int uart_lut_idx(uint8_t rx_byte) {
            return (int)rx_byte;
        }

        // @axiom
        // @requires scale != 0 && !(reading == -2147483648 && scale == -1)
        // @ensures result == reading / scale
        int32_t scale_adc(int32_t reading, int32_t scale) {
            return reading / scale;
        }
        """,
    )
    res_fix = run_cli(["verify", str(fixed), "--platform", plats, "--format", "json"])
    assert res_fix.exit_code == 0, res_fix.combined_output
    p_fix = parse_json_output(res_fix)
    assert_v01_json_schema(p_fix, expect_ok=True, expected_count=6)
    for fn in ("watchdog_deadline", "uart_lut_idx", "scale_adc"):
        assert_platform_matrix(p_fix, fn, {"embedded-arm32": "proved", "linux-x86_64": "proved"})
