"""Tier 2 — F6: Language Arithmetic & Trap Edge Cases (6 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)


def test_t2_f06_java_math_abs_int_min_and_shift_mask_traps_refuted(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "JavaTraps.java",
        """
        public class JavaTraps {
            // @axiom
            // @ensures result >= 0
            public static int absNonNeg(int x) {
                return Math.abs(x);
            }

            // @axiom
            // @requires x == 1
            // @ensures result == 0
            public static int shift32(int x) {
                return x << 32;
            }
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=2)
    matched = assert_result_statuses(payload, {"absNonNeg": "refuted", "shift32": "refuted"})
    assert "2147483648" in matched["absNonNeg"]["counterexample"]


def test_t2_f06_go_negative_shift_panic_refuted(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "go_shift.go",
        """
        package traps

        // @axiom
        // @requires x == 1 && n >= -2 && n <= 2
        // @ensures result >= 0
        func BadShift(x int32, n int32) int32 {
            return x << n
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"BadShift": "refuted"}, exact_ids=True)


def test_t2_f06_rust_i32_min_div_neg1_panics_in_both_debug_and_release(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "div_min.rs",
        """
        // @axiom
        // @requires b != 0
        // @ensures result == a / b
        pub fn div_min(a: i32, b: i32) -> i32 {
            a / b
        }
        """,
    )
    for profile in ("debug", "release"):
        res = run_cli(["verify", str(target), "--profile", profile, "--format", "json"])
        assert res.exit_code == 2, f"{profile}: {res.combined_output}"
        payload = parse_json_output(res)
        assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
        matched = assert_result_statuses(payload, {"div_min": "refuted"}, exact_ids=True)
        ce = matched["div_min"]["counterexample"]
        assert "2147483648" in ce and "-1" in ce


def test_t2_f06_c_signed_overflow_neg_int_min_div_min_and_shift_ub_refuted(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "c_ub.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires a >= 0
        // @ensures result >= 0
        int32_t ub_add(int32_t a) {
            return a + 1;
        }

        // @axiom
        // @requires x <= 0
        // @ensures result >= 0
        int32_t ub_neg(int32_t x) {
            return -x;
        }

        // @axiom
        // @requires b != 0
        // @ensures result == result
        int32_t ub_div(int32_t a, int32_t b) {
            return a / b;
        }

        // @axiom
        // @requires x == 1 && n >= 0 && n <= 32
        // @ensures result >= 0
        int32_t ub_shift(int32_t x, int32_t n) {
            return x << n;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=4)
    assert_result_statuses(
        payload,
        {
            "ub_add": "refuted",
            "ub_neg": "refuted",
            "ub_div": "refuted",
            "ub_shift": "refuted",
        },
        exact_ids=True,
    )


def test_t2_f06_8_16_32_64_bit_boundary_wraparound_refuted(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "widths.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires x >= 0
        // @ensures result > x
        int8_t i8_add(int8_t x) {
            return x + 1;
        }

        // @axiom
        // @ensures result <= x
        uint8_t u8_sub(uint8_t x) {
            return x - 1u;
        }

        // @axiom
        // @requires a < 0 && b < 0
        // @ensures result >= 0
        int16_t i16_div(int16_t a, int16_t b) {
            return a / b;
        }

        // @axiom
        // @ensures result > x
        uint64_t u64_add(uint64_t x) {
            return x + 1u;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=4)
    assert_result_statuses(
        payload,
        {
            "i8_add": "refuted",
            "u8_sub": "refuted",
            "i16_div": "refuted",
            "u64_add": "refuted",
        },
        exact_ids=True,
    )


def test_t2_f06_div_and_mod_by_zero_refuted_across_languages(tmp_path: Path) -> None:
    cases: list[tuple[Path, list[str], str]] = [
        (
            write_source(
                tmp_path,
                "DivZero.java",
                """
                public class DivZero {
                    // @axiom
                    // @requires a >= 0 && a <= 100
                    // @ensures result == result
                    public static int divJ(int a, int b) {
                        return a / b;
                    }
                }
                """,
            ),
            [],
            "divJ",
        ),
        (
            write_source(
                tmp_path,
                "div_zero.go",
                """
                package divz

                // @axiom
                // @requires a >= 0 && a <= 100
                // @ensures result == result
                func DivG(a int32, b int32) int32 {
                    return a / b
                }
                """,
            ),
            [],
            "DivG",
        ),
        (
            write_source(
                tmp_path,
                "div_zero.rs",
                """
                // @axiom
                // @requires a >= 0 && a <= 100
                // @ensures result == result
                pub fn div_r(a: i32, b: i32) -> i32 {
                    a / b
                }
                """,
            ),
            [],
            "div_r",
        ),
        (
            write_source(
                tmp_path,
                "div_zero.c",
                """
                #include <stdint.h>

                // @axiom
                // @requires a >= 0 && a <= 100
                // @ensures result == result
                int32_t div_c(int32_t a, int32_t b) {
                    return a / b;
                }
                """,
            ),
            [],
            "div_c",
        ),
        (
            write_source(
                tmp_path,
                "div_zero.py",
                """
                # @axiom
                # @requires a >= 0 and a <= 100
                # @ensures result == result
                def div_p(a: int, b: int) -> int:
                    return a // b
                """,
            ),
            ["--platform", "linux-x86_64"],
            "div_p",
        ),
    ]
    for path, extra_args, axiom_name in cases:
        res = run_cli(["verify", str(path), *extra_args, "--format", "json"])
        assert res.exit_code == 2, f"{path.name}: {res.combined_output}"
        payload = parse_json_output(res)
        assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
        matched = assert_result_statuses(payload, {axiom_name: "refuted"})
        assert "0" in matched[axiom_name]["counterexample"]
