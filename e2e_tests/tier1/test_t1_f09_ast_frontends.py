"""Tier 1 — F9: Genuine Multi-Language AST Frontends (6 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)


def test_t1_f09_java_javadoc_block_comment_and_class_method_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "Pricing.java",
        """
        public class Pricing {
            /**
             * @axiom
             * @requires qty >= 0 && qty <= 1000
             * @ensures result >= 0 && result <= 3
             */
            public static int tierCode(int qty) {
                if (qty == 0) {
                    return 0;
                } else if (qty < 10) {
                    return 1;
                } else if (qty < 100) {
                    return 2;
                } else {
                    return 3;
                }
            }
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"tierCode": "proved"})


def test_t1_f09_typescript_exported_function_with_typed_locals_and_ternary_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "calc.ts",
        """
        // @axiom
        // @mode safeint
        // @requires base >= 0 && base <= 100000 && bonus >= 0 && bonus <= 10000
        // @ensures result >= base && result <= base + bonus
        export function totalScore(base: number, bonus: number): number {
            const capped: number = bonus > 5000 ? 5000 : bonus;
            let total: number = base;
            if (capped > 0) {
                total = total + capped;
            }
            return total;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"totalScore": "proved"}, exact_ids=True)


def test_t1_f09_go_package_and_short_var_decl_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "billing.go",
        """
        package billing

        // @axiom
        // @requires subtotal >= 0 && subtotal <= 100000 && credit >= 0 && credit <= 100000
        // @ensures result >= 0 && result <= subtotal
        func NetDue(subtotal int64, credit int64) int64 {
            due := subtotal - credit
            if due < 0 {
                return 0
            }
            return due
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"NetDue": "proved"}, exact_ids=True)


def test_t1_f09_rust_doc_comment_triple_slash_and_tail_expr_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "lib.rs",
        """
        /// @axiom
        /// @requires x >= 0 && x <= 1000 && delta >= 0 && delta <= 1000
        /// @ensures result == x + delta && result >= x
        pub fn apply_delta(x: i32, delta: i32) -> i32 {
            let next: i32 = x + delta;
            next
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"apply_delta": "proved"}, exact_ids=True)


def test_t1_f09_c_and_cpp_block_comment_and_bounded_for_loop_proved(tmp_path: Path) -> None:
    c_file = write_source(
        tmp_path,
        "loop.c",
        """
        #include <stdint.h>

        /* @axiom
         * @requires n >= 0 && n <= 100
         * @ensures result == n + 3
         */
        int32_t add_three_loop(int32_t n) {
            int32_t acc = n;
            for (int32_t i = 0; i < 3; i++) {
                acc = acc + 1;
            }
            return acc;
        }
        """,
    )
    cpp_file = write_source(
        tmp_path,
        "util.cpp",
        """
        #include <stdbool.h>
        #include <stdint.h>

        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == true
        bool is_nonneg(int32_t x) {
            return x >= 0;
        }
        """,
    )

    res_c = run_cli(["verify", str(c_file), "--format", "json"])
    assert res_c.exit_code == 0, res_c.combined_output
    p_c = parse_json_output(res_c)
    assert_v01_json_schema(p_c, expect_ok=True, expected_count=1)
    assert_result_statuses(p_c, {"add_three_loop": "proved"}, exact_ids=True)

    res_cpp = run_cli(["verify", str(cpp_file), "--format", "json"])
    assert res_cpp.exit_code == 0, res_cpp.combined_output
    p_cpp = parse_json_output(res_cpp)
    assert_v01_json_schema(p_cpp, expect_ok=True, expected_count=1)
    assert_result_statuses(p_cpp, {"is_nonneg": "proved"}, exact_ids=True)


def test_t1_f09_python_hash_comment_polyglot_ast_mode_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "poly.py",
        """
        # @axiom
        # @requires a >= 0 and b >= 0
        # @ensures result == a + b
        def add_py(a: int, b: int) -> int:
            return a + b
        """,
    )
    res = run_cli(["verify", str(target), "--platform", "linux-x86_64", "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"add_py": "proved"}, exact_ids=True)
