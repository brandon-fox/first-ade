"""Tier 3 — Cross-Feature Pairwise Tests: Native Check, DivMod Parity & Python Modes (8 tests)."""

from __future__ import annotations

from pathlib import Path

import pytest

from e2e_tests.conftest import (
    assert_not_extension_rejection,
    assert_platform_matrix,
    assert_result_statuses,
    assert_v01_json_schema,
    has_c_compiler,
    has_compiler,
    parse_json_output,
    run_cli,
    run_cli_subprocess,
    write_source,
)


def test_native_check_valid_files_across_languages_with_json(tmp_path: Path) -> None:
    py_file = write_source(
        tmp_path,
        "ok.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda x, result: result == x + 1)
        def ok_py(x: int) -> int:
            return x + 1
        """,
    )
    res_py = run_cli(["verify", str(py_file), "--native-check", "--format", "json"])
    assert res_py.exit_code == 0, res_py.combined_output
    p_py = parse_json_output(res_py, require_clean_stderr=True)
    assert_v01_json_schema(p_py, exact_v01_keys=True, expect_ok=True, expected_count=1)
    assert_result_statuses(p_py, {"ok_py": "proved"}, exact_ids=True)

    optional_cases: list[tuple[bool, Path, str, bool]] = [
        (
            has_c_compiler(),
            write_source(
                tmp_path,
                "ok.c",
                """
                #include <stdint.h>
                // @axiom
                // @requires x >= 0 && x <= 100
                // @ensures result == x + 1
                int32_t ok_c(int32_t x) { return x + 1; }
                """,
            ),
            "ok_c",
            True,
        ),
        (
            has_compiler("javac"),
            write_source(
                tmp_path,
                "OkJava.java",
                """
                public class OkJava {
                    // @axiom
                    // @requires x >= 0 && x <= 100
                    // @ensures result == x + 1
                    public static int okJava(int x) { return x + 1; }
                }
                """,
            ),
            "okJava",
            False,
        ),
        (
            has_compiler("go"),
            write_source(
                tmp_path,
                "okgo/ok.go",
                """
                package okgo
                // @axiom
                // @requires x >= 0 && x <= 100
                // @ensures result == x + 1
                func OkGo(x int32) int32 { return x + 1 }
                """,
            ),
            "OkGo",
            True,
        ),
        (
            has_compiler("rustc"),
            write_source(
                tmp_path,
                "ok.rs",
                """
                // @axiom
                // @requires x >= 0 && x <= 100
                // @ensures result == x + 1
                pub fn ok_rs(x: i32) -> i32 { x + 1 }
                """,
            ),
            "ok_rs",
            True,
        ),
        (
            has_compiler("node"),
            write_source(
                tmp_path,
                "ok.ts",
                """
                // @axiom
                // @mode safeint
                // @requires x >= 0 && x <= 100
                // @ensures result == x + 1
                export function okTs(x: number): number { return x + 1; }
                """,
            ),
            "okTs",
            True,
        ),
    ]
    for available, path, expected_id, exact_ids in optional_cases:
        if not available:
            continue
        res = run_cli(["verify", str(path), "--native-check", "--format", "json"])
        assert res.exit_code == 0, f"{path.name}: {res.combined_output}"
        payload = parse_json_output(res, require_clean_stderr=True)
        assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
        assert_result_statuses(payload, {expected_id: "proved"}, exact_ids=exact_ids)


def test_native_check_invalid_native_syntax_or_type_error_exits_1(tmp_path: Path) -> None:
    checked = 0
    if has_c_compiler():
        checked += 1
        bad_c = write_source(
            tmp_path,
            "bad.c",
            """
            #include <stdint.h>
            // @axiom
            // @requires x >= 0 && x <= 100
            // @ensures result >= 0
            int32_t bad_c(int32_t x) { return x + missing_c_ident; }
            """,
        )
        res = run_cli(["verify", str(bad_c), "--native-check", "--format", "json"])
        assert res.exit_code == 1, res.combined_output
        assert_not_extension_rejection(res, context=bad_c.name)

    if has_compiler("javac"):
        checked += 1
        bad_java = write_source(
            tmp_path,
            "MismatchFile.java",
            """
            public class WrongClassName {
                // @axiom
                // @requires x >= 0 && x <= 100
                // @ensures result == x + 1
                public static int inc(int x) { return x + 1; }
            }
            """,
        )
        res = run_cli(["verify", str(bad_java), "--native-check", "--format", "json"])
        assert res.exit_code == 1, res.combined_output
        assert_not_extension_rejection(res, context=bad_java.name)

    if has_compiler("go"):
        checked += 1
        bad_go = write_source(
            tmp_path,
            "badgo/bad.go",
            """
            package badgo
            // @axiom
            // @requires x >= 0 && x <= 100
            // @ensures result == x + 1
            func BadGo(x int32) int32 {
                unused := 99
                return x + 1
            }
            """,
        )
        res = run_cli(["verify", str(bad_go), "--native-check", "--format", "json"])
        assert res.exit_code == 1, res.combined_output
        assert_not_extension_rejection(res, context=bad_go.name)

    if has_compiler("rustc"):
        checked += 1
        bad_rs = write_source(
            tmp_path,
            "bad.rs",
            """
            // @axiom
            // @requires x >= 0 && x <= 100
            // @ensures result == x + 1
            pub fn bad_rs(x: i32) -> i32 {
                let y = x;
                y = y + 1;
                y
            }
            """,
        )
        res = run_cli(["verify", str(bad_rs), "--native-check", "--format", "json"])
        assert res.exit_code == 1, res.combined_output
        assert_not_extension_rejection(res, context=bad_rs.name)

    if has_compiler("node"):
        checked += 1
        bad_js = write_source(
            tmp_path,
            "bad.js",
            """
            // @axiom
            // @mode safeint
            // @param x: number
            // @requires x >= 0 && x <= 100
            // @ensures result >= 0
            function badJs(x) {
                let x = 1;
                return x;
            }
            """,
        )
        res = run_cli(["verify", str(bad_js), "--native-check", "--format", "json"])
        assert res.exit_code == 1, res.combined_output
        assert_not_extension_rejection(res, context=bad_js.name)

    if checked == 0:
        pytest.skip("No native C/Java/Go/Rust/Node compiler installed")


def test_native_check_missing_compiler_fails_closed_exits_1(tmp_path: Path) -> None:
    c_file = write_source(
        tmp_path,
        "valid.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        int32_t ok_c(int32_t x) { return x + 1; }
        """,
    )
    java_file = write_source(
        tmp_path,
        "Valid.java",
        """
        public class Valid {
            // @axiom
            // @requires x >= 0 && x <= 100
            // @ensures result == x + 1
            public static int okJ(int x) { return x + 1; }
        }
        """,
    )
    for target in (c_file, java_file):
        res = run_cli_subprocess(
            ["verify", str(target), "--native-check", "--format", "json"],
            env={"PATH": ""},
        )
        assert res.exit_code == 1, f"{target.name}: {res.combined_output}"
        assert res.stderr.strip() != ""


@pytest.mark.skipif(
    not (has_compiler("javac") and has_compiler("go") and has_c_compiler()),
    reason="javac, go, and a C compiler are required for multi-file native-check matrix",
)
def test_native_check_multi_file_dir_and_platform_matrix(tmp_path: Path) -> None:
    proj = tmp_path / "native_matrix"
    write_source(
        proj,
        "Calc.java",
        """
        public class Calc {
            // @axiom
            // @requires x >= 0 && x <= 100
            // @ensures result == x + 1
            public static int calcJava(int x) { return x + 1; }
        }
        """,
    )
    write_source(
        proj,
        "quota/quota.go",
        """
        package quota
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        func CalcGo(x int32) int32 { return x + 1 }
        """,
    )
    c_file = write_source(
        proj,
        "safe.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        int32_t calc_c(int32_t x) { return x + 1; }
        """,
    )

    res_ok = run_cli(
        [
            "verify",
            str(proj),
            "--native-check",
            "--platform",
            "linux-x86_64,windows-x86_64",
            "--format",
            "json",
        ]
    )
    assert res_ok.exit_code == 0, res_ok.combined_output
    p_ok = parse_json_output(res_ok)
    assert_v01_json_schema(p_ok, expect_ok=True, expected_count=6)

    write_source(
        proj,
        "safe.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        int32_t calc_c(int32_t x) { return x + undefined_symbol_err; }
        """,
    )
    assert c_file.exists()
    res_bad = run_cli(
        [
            "verify",
            str(proj),
            "--native-check",
            "--platform",
            "linux-x86_64,windows-x86_64",
            "--format",
            "json",
        ]
    )
    assert res_bad.exit_code == 1, res_bad.combined_output
    assert res_bad.stderr.strip() != ""


def test_cross_language_floor_vs_truncating_divmod_divergence_and_parity(tmp_path: Path) -> None:
    py_raw = write_source(
        tmp_path,
        "raw_mod.py",
        """
        # @axiom
        # @requires h >= -1000 and h <= 1000 and n >= 1 and n <= 1024
        # @ensures result >= 0 and result < n
        def raw_bucket(h: int, n: int) -> int:
            return h % n
        """,
    )
    raw_targets: list[tuple[Path, str]] = [
        (
            write_source(
                tmp_path,
                "raw_mod.c",
                """
                #include <stdint.h>
                // @axiom
                // @requires h >= -1000 && h <= 1000 && n >= 1 && n <= 1024
                // @ensures result >= 0 && result < n
                int32_t raw_bucket_c(int32_t h, int32_t n) { return h % n; }
                """,
            ),
            "raw_bucket_c",
        ),
        (
            write_source(
                tmp_path,
                "RawMod.java",
                """
                public class RawMod {
                    // @axiom
                    // @requires h >= -1000 && h <= 1000 && n >= 1 && n <= 1024
                    // @ensures result >= 0 && result < n
                    public static int rawBucketJava(int h, int n) { return h % n; }
                }
                """,
            ),
            "rawBucketJava",
        ),
        (
            write_source(
                tmp_path,
                "raw_go/mod.go",
                """
                package rawmod
                // @axiom
                // @requires h >= -1000 && h <= 1000 && n >= 1 && n <= 1024
                // @ensures result >= 0 && result < n
                func RawBucketGo(h int32, n int32) int32 { return h % n }
                """,
            ),
            "RawBucketGo",
        ),
        (
            write_source(
                tmp_path,
                "raw_mod.rs",
                """
                // @axiom
                // @requires h >= -1000 && h <= 1000 && n >= 1 && n <= 1024
                // @ensures result >= 0 && result < n
                pub fn raw_bucket_rs(h: i32, n: i32) -> i32 { h % n }
                """,
            ),
            "raw_bucket_rs",
        ),
    ]

    r_py = run_cli(["verify", str(py_raw), "--platform", "linux-x86_64", "--format", "json"])
    assert r_py.exit_code == 0, r_py.combined_output
    p_py = parse_json_output(r_py)
    assert_v01_json_schema(p_py, expect_ok=True, expected_count=1)
    assert_result_statuses(p_py, {"raw_bucket": "proved"}, exact_ids=True)

    for path, name in raw_targets:
        res = run_cli(["verify", str(path), "--format", "json"])
        assert res.exit_code == 2, f"{path.name}: {res.combined_output}"
        payload = parse_json_output(res)
        assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
        matched = assert_result_statuses(payload, {name: "refuted"})
        assert "-" in matched[name]["counterexample"]

    fixed_targets: list[tuple[Path, list[str], str, bool]] = [
        (
            write_source(
                tmp_path,
                "fixed_mod.py",
                """
                # @axiom
                # @requires h >= -1000 and h <= 1000 and n >= 1 and n <= 1024
                # @ensures result >= 0 and result < n
                def fixed_bucket_py(h: int, n: int) -> int:
                    return ((h % n) + n) % n
                """,
            ),
            ["--platform", "linux-x86_64"],
            "fixed_bucket_py",
            True,
        ),
        (
            write_source(
                tmp_path,
                "fixed_mod.c",
                """
                #include <stdint.h>
                // @axiom
                // @requires h >= -1000 && h <= 1000 && n >= 1 && n <= 1024
                // @ensures result >= 0 && result < n
                int32_t fixed_bucket_c(int32_t h, int32_t n) { return ((h % n) + n) % n; }
                """,
            ),
            [],
            "fixed_bucket_c",
            True,
        ),
        (
            write_source(
                tmp_path,
                "FixedMod.java",
                """
                public class FixedMod {
                    // @axiom
                    // @requires h >= -1000 && h <= 1000 && n >= 1 && n <= 1024
                    // @ensures result >= 0 && result < n
                    public static int fixedBucketJava(int h, int n) { return ((h % n) + n) % n; }
                }
                """,
            ),
            [],
            "fixedBucketJava",
            False,
        ),
        (
            write_source(
                tmp_path,
                "fixed_go/mod.go",
                """
                package fixedmod
                // @axiom
                // @requires h >= -1000 && h <= 1000 && n >= 1 && n <= 1024
                // @ensures result >= 0 && result < n
                func FixedBucketGo(h int32, n int32) int32 { return ((h % n) + n) % n }
                """,
            ),
            [],
            "FixedBucketGo",
            True,
        ),
        (
            write_source(
                tmp_path,
                "fixed_mod.rs",
                """
                // @axiom
                // @requires h >= -1000 && h <= 1000 && n >= 1 && n <= 1024
                // @ensures result >= 0 && result < n
                pub fn fixed_bucket_rs(h: i32, n: i32) -> i32 { ((h % n) + n) % n }
                """,
            ),
            [],
            "fixed_bucket_rs",
            True,
        ),
    ]
    for path, extra, expected_id, exact_ids in fixed_targets:
        res = run_cli(["verify", str(path), *extra, "--format", "json"])
        assert res.exit_code == 0, f"{path.name}: {res.combined_output}"
        payload = parse_json_output(res)
        assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
        assert_result_statuses(payload, {expected_id: "proved"}, exact_ids=exact_ids)


def test_python_polyglot_negative_divisor_floor_divmod(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "neg_divmod.py",
        """
        # @axiom
        # @requires a == 7 and b == -2
        # @ensures result == -4
        def div_pos_neg(a: int, b: int) -> int:
            return a // b


        # @axiom
        # @requires a == 7 and b == -2
        # @ensures result == -1
        def mod_pos_neg(a: int, b: int) -> int:
            return a % b


        # @axiom
        # @requires a == -7 and b == -2
        # @ensures result == 3
        def div_neg_neg(a: int, b: int) -> int:
            return a // b


        # @axiom
        # @requires a == -7 and b == -2
        # @ensures result == -1
        def mod_neg_neg(a: int, b: int) -> int:
            return a % b
        """,
    )
    res = run_cli(["verify", str(target), "--platform", "linux-x86_64", "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=4)
    assert_result_statuses(
        payload,
        {
            "div_pos_neg": "proved",
            "mod_pos_neg": "proved",
            "div_neg_neg": "proved",
            "mod_neg_neg": "proved",
        },
        exact_ids=True,
    )


def test_python_default_crosshair_v01_6key_vs_platform_polyglot_switch(tmp_path: Path) -> None:
    ch_file = write_source(
        tmp_path,
        "ch_py.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda x, result: result == x + 1)
        def ch_inc(x: int) -> int:
            return x + 1
        """,
    )
    poly_file = write_source(
        tmp_path,
        "poly_py.py",
        """
        # @axiom
        # @requires x >= 0
        # @ensures result == x + 1
        def poly_inc(x: int) -> int:
            return x + 1
        """,
    )

    r_ch = run_cli(["verify", str(ch_file), "--format", "json"])
    assert r_ch.exit_code == 0, r_ch.combined_output
    p_ch = parse_json_output(r_ch)
    rows_ch = assert_v01_json_schema(p_ch, exact_v01_keys=True, expect_ok=True, expected_count=1)
    assert rows_ch[0]["prover"] == "crosshair-z3"

    r_poly1 = run_cli(["verify", str(poly_file), "--platform", "linux-x86_64", "--format", "json"])
    assert r_poly1.exit_code == 0, r_poly1.combined_output
    p_poly1 = parse_json_output(r_poly1)
    rows_p1 = assert_v01_json_schema(p_poly1, expect_ok=True, expected_count=1)
    assert rows_p1[0]["prover"] != "crosshair-z3"
    assert rows_p1[0].get("platform") == "linux-x86_64"
    assert rows_p1[0].get("language") == "python"
    assert "source_file" in rows_p1[0]

    r_poly2 = run_cli(
        [
            "verify",
            str(poly_file),
            "--platform",
            "linux-x86_64,windows-x86_64",
            "--format",
            "json",
        ]
    )
    assert r_poly2.exit_code == 0, r_poly2.combined_output
    p_poly2 = parse_json_output(r_poly2)
    assert_v01_json_schema(p_poly2, expect_ok=True, expected_count=2)
    assert_platform_matrix(
        p_poly2,
        "poly_inc",
        {"linux-x86_64": "proved", "windows-x86_64": "proved"},
        expected_language="python",
    )


def test_timeout_nonfinite_rejection_clamping_and_async_zero_warning(tmp_path: Path) -> None:
    py_f = write_source(
        tmp_path,
        "t.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda result: result >= 0)
        def ok_py(x: int) -> int:
            return x
        """,
    )
    c_f = write_source(
        tmp_path,
        "t.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 1
        int32_t ok_c(int32_t x) { return x + 1; }
        """,
    )
    ts_f = write_source(
        tmp_path,
        "t.ts",
        """
        // @axiom
        // @mode safeint
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 1
        export function okTs(x: number): number { return x + 1; }
        """,
    )
    smt_f = write_source(
        tmp_path,
        "t.smt2",
        """
        ; @axiom ok_smt
        (declare-const x Int)
        (assert (>= x 0))
        ; @goal
        (assert (not (>= (+ x 1) 1)))
        """,
    )
    async_f = write_source(
        tmp_path,
        "async_t.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda result: result >= 0)
        async def async_t(x: int) -> int:
            return x + 1
        """,
    )

    invalid_timeouts = [
        ["--timeout", "nan"],
        ["--timeout", "inf"],
        ["--timeout=-inf"],
        ["--timeout", "0"],
        ["--timeout=-1"],
    ]
    for target in (py_f, c_f, ts_f, smt_f):
        for flag in invalid_timeouts:
            res = run_cli(["verify", str(target), *flag, "--format", "json"])
            assert res.exit_code == 1, f"{target.name} {flag}: {res.combined_output}"

    for target, expected_id in ((py_f, "ok_py"), (c_f, "ok_c"), (ts_f, "okTs"), (smt_f, "ok_smt")):
        res_small = run_cli(["verify", str(target), "--timeout", "0.5", "--format", "json"])
        assert res_small.exit_code == 0, f"{target.name} --timeout 0.5: {res_small.combined_output}"
        p_small = parse_json_output(res_small)
        assert_v01_json_schema(p_small, expect_ok=True, expected_count=1)
        assert_result_statuses(p_small, {expected_id: "proved"}, exact_ids=True)

    res_async = run_cli_subprocess(
        ["verify", str(async_f), "--format", "json"],
        python_args=("-W", "error"),
    )
    assert res_async.exit_code == 2, res_async.combined_output
    assert "RuntimeWarning" not in res_async.stderr
    p_async = parse_json_output(res_async, require_clean_stderr=True)
    assert_v01_json_schema(p_async, exact_v01_keys=True, expect_ok=False, expected_count=1)
    assert_result_statuses(p_async, {"async_t": "unknown"}, exact_ids=True)
