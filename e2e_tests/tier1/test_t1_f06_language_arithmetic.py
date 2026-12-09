"""Tier 1 — F6: Exact Language Arithmetic & Trap Semantics (6 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)


def test_t1_f06_java_truncating_srem_and_math_add_exact_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "Arith.java",
        """
        public class Arith {
            // @axiom
            // @requires a == -7 && b == 2
            // @ensures result == -1
            public static int javaNegMod(int a, int b) {
                return a % b;
            }

            // @axiom
            // @requires a >= 0 && a <= 100000 && b >= 0 && b <= 100000
            // @ensures result == a + b
            public static int javaAddExactGuarded(int a, int b) {
                return Math.addExact(a, b);
            }
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=2)
    assert_result_statuses(
        payload,
        {"javaNegMod": "proved", "javaAddExactGuarded": "proved"},
    )


def test_t1_f06_java_masked_shift_and_logical_ushr_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "Shifts.java",
        """
        public class Shifts {
            // @axiom
            // @requires x == 1
            // @ensures result == 1
            public static int javaShiftMask(int x) {
                return x << 32;
            }

            // @axiom
            // @requires x == -8
            // @ensures result > 0
            public static int javaUnsignedShift(int x) {
                return x >>> 1;
            }
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=2)
    assert_result_statuses(
        payload,
        {"javaShiftMask": "proved", "javaUnsignedShift": "proved"},
    )


def test_t1_f06_go_truncating_div_and_unmasked_large_shift_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "arith.go",
        """
        package arith

        // @axiom
        // @requires a == -7 && b == 2
        // @ensures result == -1
        func GoNegRem(a int32, b int32) int32 {
            return a % b
        }

        // @axiom
        // @requires x == 1
        // @ensures result == 0
        func GoUnmaskedShift(x int32) int32 {
            var s uint32 = 32
            return x << s
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=2)
    assert_result_statuses(
        payload,
        {"GoNegRem": "proved", "GoUnmaskedShift": "proved"},
        exact_ids=True,
    )


def test_t1_f06_rust_debug_guarded_and_explicit_wrapping_saturating_checked_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "arith.rs",
        """
        // @axiom
        // @requires a >= 0 && b >= 0
        // @ensures result >= a && result >= b
        pub fn rs_saturating_add(a: i32, b: i32) -> i32 {
            a.saturating_add(b)
        }

        // @axiom
        // @requires a == 4294967295
        // @ensures result == 0
        pub fn rs_wrapping_max(a: u32) -> u32 {
            a.wrapping_add(1)
        }

        // @axiom
        // @requires a >= 0 && b >= 0
        // @ensures result >= a
        pub fn rs_checked_add(a: i32, b: i32) -> i32 {
            a.checked_add(b).unwrap_or(2147483647)
        }
        """,
    )
    res = run_cli(["verify", str(target), "--profile", "debug", "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=3)
    assert_result_statuses(
        payload,
        {
            "rs_saturating_add": "proved",
            "rs_wrapping_max": "proved",
            "rs_checked_add": "proved",
        },
        exact_ids=True,
    )


def test_t1_f06_c_unsigned_wrap_and_guarded_signed_div_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "arith.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires a == 4294967295
        // @ensures result == 0
        uint32_t c_u32_wrap(uint32_t a) {
            return a + 1u;
        }

        // @axiom
        // @requires b != 0 && !(a == -2147483648 && b == -1)
        // @ensures result == a / b
        int32_t c_safe_sdiv(int32_t a, int32_t b) {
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
        {"c_u32_wrap": "proved", "c_safe_sdiv": "proved"},
        exact_ids=True,
    )


def test_t1_f06_python_polyglot_floor_divmod_negative_divisor_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "divmod.py",
        """
        # @axiom
        # @requires a == 7 and b == -2
        # @ensures result == -4
        def py_floor_div_neg(a: int, b: int) -> int:
            return a // b


        # @axiom
        # @requires a == -7 and b == 2
        # @ensures result == 1
        def py_floor_mod_neg(a: int, b: int) -> int:
            return a % b
        """,
    )
    res = run_cli(["verify", str(target), "--platform", "linux-x86_64", "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=2)
    assert_result_statuses(
        payload,
        {"py_floor_div_neg": "proved", "py_floor_mod_neg": "proved"},
        exact_ids=True,
    )
