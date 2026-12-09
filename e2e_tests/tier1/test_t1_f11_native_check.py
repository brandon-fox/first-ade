"""Tier 1 — F11: Optional Native Compiler Cross-Check (5 tests)."""

from __future__ import annotations

from pathlib import Path

import pytest

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    has_c_compiler,
    has_compiler,
    parse_json_output,
    run_cli,
    write_source,
)


def test_t1_f11_native_check_valid_python_passes(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "valid_py.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda x, result: result == x + 1)
        def safe_inc_py(x: int) -> int:
            return x + 1
        """,
    )
    res = run_cli(["verify", str(target), "--native-check", "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"safe_inc_py": "proved"}, exact_ids=True)


@pytest.mark.skipif(not has_compiler("javac"), reason="javac not installed")
def test_t1_f11_native_check_valid_java_passes(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "ValidMath.java",
        """
        public class ValidMath {
            // @axiom
            // @requires x >= 0 && x <= 1000
            // @ensures result == x + 1
            public static int safeInc(int x) {
                return x + 1;
            }
        }
        """,
    )
    res = run_cli(["verify", str(target), "--native-check", "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"safeInc": "proved"})


@pytest.mark.skipif(not has_compiler("go"), reason="go not installed")
def test_t1_f11_native_check_valid_go_passes(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "valid/valid.go",
        """
        package valid

        // @axiom
        // @requires x >= 0 && x <= 1000
        // @ensures result == x + 1
        func SafeInc(x int32) int32 {
            return x + 1
        }
        """,
    )
    res = run_cli(["verify", str(target), "--native-check", "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"SafeInc": "proved"}, exact_ids=True)


@pytest.mark.skipif(not has_compiler("rustc"), reason="rustc not installed")
def test_t1_f11_native_check_valid_rust_passes(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "valid.rs",
        """
        // @axiom
        // @requires x >= 0 && x <= 1000
        // @ensures result == x + 1
        pub fn safe_inc(x: i32) -> i32 {
            x + 1
        }
        """,
    )
    res = run_cli(["verify", str(target), "--native-check", "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"safe_inc": "proved"}, exact_ids=True)


def test_t1_f11_native_check_valid_c_and_js_pass(tmp_path: Path) -> None:
    ran_any = False
    if has_c_compiler():
        ran_any = True
        c_file = write_source(
            tmp_path,
            "valid.c",
            """
            #include <stdint.h>

            // @axiom
            // @requires x >= 0 && x <= 1000
            // @ensures result == x + 1
            int32_t safe_inc_c(int32_t x) {
                return x + 1;
            }
            """,
        )
        res_c = run_cli(["verify", str(c_file), "--native-check", "--format", "json"])
        assert res_c.exit_code == 0, res_c.combined_output
        p_c = parse_json_output(res_c)
        assert_v01_json_schema(p_c, expect_ok=True, expected_count=1)
        assert_result_statuses(p_c, {"safe_inc_c": "proved"}, exact_ids=True)

    if has_compiler("node"):
        ran_any = True
        js_file = write_source(
            tmp_path,
            "valid.js",
            """
            // @axiom
            // @mode safeint
            // @param x: number
            // @requires x >= 0 && x <= 1000
            // @ensures result == x + 1
            function safeIncJs(x) {
                return x + 1;
            }
            """,
        )
        res_js = run_cli(["verify", str(js_file), "--native-check", "--format", "json"])
        assert res_js.exit_code == 0, res_js.combined_output
        p_js = parse_json_output(res_js)
        assert_v01_json_schema(p_js, expect_ok=True, expected_count=1)
        assert_result_statuses(p_js, {"safeIncJs": "proved"}, exact_ids=True)

    if not ran_any:
        pytest.skip("Neither C compiler (gcc/clang) nor node installed")
