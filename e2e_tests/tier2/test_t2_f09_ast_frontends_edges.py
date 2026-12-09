"""Tier 2 — F9: AST Frontend Edge Cases (6 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_not_extension_rejection,
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)


def test_t2_f09_syntax_error_exits_1_cleanly_for_every_language(tmp_path: Path) -> None:
    broken_files = [
        write_source(tmp_path, "bad.py", "def broken(:\n    return 1\n"),
        write_source(tmp_path, "Bad.java", "public class Bad { // @axiom\n public static int f( { }\n"),
        write_source(tmp_path, "bad.ts", "// @axiom\nexport function f(x: number: number { return x; }\n"),
        write_source(tmp_path, "bad.go", "package bad\n// @axiom\nfunc Broken(x int32 { return x }\n"),
        write_source(tmp_path, "bad.rs", "// @axiom\npub fn broken(x: i32 -> i32 { x }\n"),
        write_source(tmp_path, "bad.c", "// @axiom\nint broken(int x { return x; }\n"),
    ]
    for path in broken_files:
        res = run_cli(["verify", str(path), "--format", "json"])
        assert res.exit_code == 1, f"{path.name}: expected exit 1, got {res.exit_code} ({res.combined_output})"
        assert_not_extension_rejection(res, context=path.name)


def test_t2_f09_malformed_contract_directive_exits_1(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "bad_contract.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires (a +
        // @ensures result == a
        int32_t f(int32_t a) {
            return a;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert_not_extension_rejection(res, context=target.name)


def test_t2_f09_axiom_without_ensures_returns_unknown_exit_2(tmp_path: Path) -> None:
    java_file = write_source(
        tmp_path,
        "NoEnsures.java",
        """
        public class NoEnsures {
            // @axiom
            // @requires x > 0
            public static int missingPost(int x) {
                return x;
            }
        }
        """,
    )
    c_file = write_source(
        tmp_path,
        "no_ensures.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires x > 0
        int32_t missing_post_c(int32_t x) {
            return x;
        }
        """,
    )
    for path, name in ((java_file, "missingPost"), (c_file, "missing_post_c")):
        res = run_cli(["verify", str(path), "--format", "json"])
        assert res.exit_code == 2, f"{path.name}: {res.combined_output}"
        payload = parse_json_output(res)
        assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
        assert_result_statuses(payload, {name: "unknown"})


def test_t2_f09_zero_axiom_valid_source_files_exit_2_empty(tmp_path: Path) -> None:
    files = [
        write_source(tmp_path, "Plain.java", "public class Plain { public static int f(int x) { return x; } }\n"),
        write_source(tmp_path, "plain.ts", "export function f(x: number): number { return x; }\n"),
        write_source(tmp_path, "plain.js", "function f(x) { return x; }\n"),
        write_source(tmp_path, "plain.go", "package plain\nfunc F(x int32) int32 { return x }\n"),
        write_source(tmp_path, "plain.rs", "pub fn f(x: i32) -> i32 { x }\n"),
        write_source(tmp_path, "plain.c", "#include <stdint.h>\nint32_t f(int32_t x) { return x; }\n"),
        write_source(tmp_path, "plain.cpp", "#include <stdint.h>\nint32_t f(int32_t x) { return x; }\n"),
    ]
    for path in files:
        res = run_cli(["verify", str(path), "--format", "json"])
        assert res.exit_code == 2, f"{path.name}: {res.combined_output}"
        payload = parse_json_output(res)
        assert payload == {"ok": False, "results": []}
        assert_v01_json_schema(payload, expect_ok=False, expected_count=0)


def test_t2_f09_unsupported_construct_inside_axiom_returns_unknown_exit_2(tmp_path: Path) -> None:
    rs_file = write_source(
        tmp_path,
        "unsafe_rs.rs",
        """
        // @axiom
        // @requires x >= 0
        // @ensures result >= 0
        pub fn with_unsafe(x: i32) -> i32 {
            unsafe { x }
        }
        """,
    )
    c_file = write_source(
        tmp_path,
        "ffi_c.c",
        """
        #include <stdint.h>

        int32_t unknown_ffi_call(int32_t x);

        // @axiom
        // @requires x >= 0
        // @ensures result >= 0
        int32_t calls_ffi(int32_t x) {
            return unknown_ffi_call(x);
        }
        """,
    )
    for path, name in ((rs_file, "with_unsafe"), (c_file, "calls_ffi")):
        res = run_cli(["verify", str(path), "--format", "json"])
        assert res.exit_code == 2, f"{path.name}: {res.combined_output}"
        payload = parse_json_output(res)
        assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
        assert_result_statuses(payload, {name: "unknown"}, exact_ids=True)


def test_t2_f09_invalid_inline_mode_or_platform_directive_exits_1(tmp_path: Path) -> None:
    bad_mode = write_source(
        tmp_path,
        "bad_mode.ts",
        """
        // @axiom
        // @mode quantum_float
        // @requires x >= 0
        // @ensures result == x
        export function f(x: number): number {
            return x;
        }
        """,
    )
    bad_plat = write_source(
        tmp_path,
        "bad_plat.c",
        """
        #include <stdint.h>

        // @axiom
        // @platform nonexistent-cpu
        // @requires x >= 0
        // @ensures result == x
        int32_t f(int32_t x) {
            return x;
        }
        """,
    )
    for path, expected_keywords in (
        (bad_mode, ("quantum_float", "mode")),
        (bad_plat, ("nonexistent-cpu", "platform")),
    ):
        res = run_cli(["verify", str(path), "--format", "json"])
        assert res.exit_code == 1, f"{path.name}: {res.combined_output}"
        assert_not_extension_rejection(res, context=path.name)
        stderr_l = res.stderr.lower()
        assert any(kw in stderr_l for kw in expected_keywords), (
            f"{path.name}: expected diagnostic mentioning {expected_keywords!r}, got {res.stderr!r}"
        )
