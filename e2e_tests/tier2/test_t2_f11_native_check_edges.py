"""Tier 2 — F11: Native Compiler Cross-Check Edge Cases (6 tests)."""

from __future__ import annotations

from pathlib import Path

import pytest

from e2e_tests.conftest import (
    has_c_compiler,
    has_compiler,
    run_cli,
    run_cli_subprocess,
    write_source,
)


def test_t2_f11_native_check_fails_closed_when_compiler_missing_from_path(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "valid_c.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        int32_t inc(int32_t x) {
            return x + 1;
        }
        """,
    )
    res = run_cli_subprocess(
        ["verify", str(target), "--native-check", "--format", "json"],
        env={"PATH": ""},
    )
    assert res.exit_code == 1, res.combined_output
    assert res.stderr.strip() != ""


def test_t2_f11_native_check_python_syntax_error_exits_1(tmp_path: Path) -> None:
    target = write_source(tmp_path, "broken.py", "def broken(:\n    pass\n")
    res = run_cli(["verify", str(target), "--native-check", "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert res.stderr.strip() != ""


@pytest.mark.skipif(not has_compiler("javac"), reason="javac not installed")
def test_t2_f11_native_check_java_compile_error_exits_1(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "BadType.java",
        """
        public class BadType {
            // @axiom
            // @requires x >= 0 && x <= 100
            // @ensures result >= x
            public static int badInc(int x) {
                UnknownType y = x;
                return y;
            }
        }
        """,
    )
    res = run_cli(["verify", str(target), "--native-check", "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert res.stderr.strip() != ""


@pytest.mark.skipif(not has_compiler("go"), reason="go not installed")
def test_t2_f11_native_check_go_compile_error_exits_1(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "badgo/bad.go",
        """
        package badgo

        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        func BadUnused(x int32) int32 {
            unused := 42
            return x + 1
        }
        """,
    )
    res = run_cli(["verify", str(target), "--native-check", "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert res.stderr.strip() != ""


@pytest.mark.skipif(not has_compiler("rustc"), reason="rustc not installed")
def test_t2_f11_native_check_rust_compile_error_exits_1(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "bad.rs",
        """
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        pub fn bad_mut(x: i32) -> i32 {
            let y = x;
            y = y + 1;
            y
        }
        """,
    )
    res = run_cli(["verify", str(target), "--native-check", "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert res.stderr.strip() != ""


@pytest.mark.skipif(not has_c_compiler(), reason="neither gcc nor clang installed")
def test_t2_f11_native_check_c_compile_error_exits_1(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "bad.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result >= x
        int32_t bad_c(int32_t x) {
            return x + undeclared_c_var;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--native-check", "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert res.stderr.strip() != ""
