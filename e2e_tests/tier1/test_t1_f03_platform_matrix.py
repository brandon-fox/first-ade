"""Tier 1 — F3: 10-Profile Compiler-Verified Platform Matrix (6 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    CANONICAL_PLATFORMS,
    assert_platform_matrix,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)

PORTABLE_C = """
#include <stdint.h>

// @axiom
// @requires x >= 0 && x <= 1000
// @ensures result == x + 1
int32_t inc_portable(int32_t x) {
    return x + 1;
}
"""


def test_t1_f03_all_ten_canonical_platforms_individually_accepted(tmp_path: Path) -> None:
    target = write_source(tmp_path, "inc_portable.c", PORTABLE_C)
    for platform in CANONICAL_PLATFORMS:
        res = run_cli(["verify", str(target), "--platform", platform, "--format", "json"])
        assert res.exit_code == 0, f"Platform {platform!r} failed: {res.combined_output}"
        payload = parse_json_output(res)
        results = assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
        assert results[0]["status"] == "proved"
        assert results[0].get("platform") == platform


def test_t1_f03_s390x_be_alias_resolves_to_canonical_s390x(tmp_path: Path) -> None:
    target = write_source(tmp_path, "inc_alias.c", PORTABLE_C)
    res = run_cli(["verify", str(target), "--platform", "s390x-be", "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert results[0]["status"] == "proved"
    assert results[0].get("platform") == "s390x"


def test_t1_f03_comma_separated_platform_matrix_preserves_order(tmp_path: Path) -> None:
    target = write_source(tmp_path, "inc_csv.c", PORTABLE_C)
    res = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "windows-x86_64,linux-arm64,wasm32",
            "--format",
            "json",
        ]
    )
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=3)
    assert_platform_matrix(
        payload,
        "inc_portable",
        {
            "windows-x86_64": "proved",
            "linux-arm64": "proved",
            "wasm32": "proved",
        },
        expected_language="c",
        check_order=True,
    )


def test_t1_f03_repeatable_platform_flag_matrix(tmp_path: Path) -> None:
    target = write_source(tmp_path, "inc_repeat.c", PORTABLE_C)
    res = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "linux-x86_64",
            "--platform",
            "macos-arm64",
            "--platform",
            "embedded-arm32",
            "--format",
            "json",
        ]
    )
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=3)
    assert_platform_matrix(
        payload,
        "inc_portable",
        {
            "linux-x86_64": "proved",
            "macos-arm64": "proved",
            "embedded-arm32": "proved",
        },
        expected_language="c",
        check_order=True,
    )


def test_t1_f03_platform_all_runs_all_ten_canonical_profiles(tmp_path: Path) -> None:
    target = write_source(tmp_path, "inc_all.c", PORTABLE_C)
    res = run_cli(["verify", str(target), "--platform", "all", "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=10)
    assert_platform_matrix(
        payload,
        "inc_portable",
        {p: "proved" for p in CANONICAL_PLATFORMS},
        expected_language="c",
        check_order=True,
    )


def test_t1_f03_default_platform_inferred_per_language(tmp_path: Path) -> None:
    cases = [
        (
            write_source(
                tmp_path,
                "A.java",
                """
                public class A {
                    // @axiom
                    // @requires x >= 0 && x <= 100
                    // @ensures result == x + 1
                    public static int inc(int x) {
                        return x + 1;
                    }
                }
                """,
            ),
            "jvm",
        ),
        (
            write_source(
                tmp_path,
                "b.ts",
                """
                // @axiom
                // @mode safeint
                // @requires x >= 0 && x <= 100
                // @ensures result == x + 1
                export function inc(x: number): number {
                    return x + 1;
                }
                """,
            ),
            "node-v8",
        ),
        (
            write_source(
                tmp_path,
                "c.go",
                """
                package defplat

                // @axiom
                // @requires x >= 0 && x <= 100
                // @ensures result == x + 1
                func Inc(x int32) int32 {
                    return x + 1
                }
                """,
            ),
            "linux-x86_64",
        ),
        (
            write_source(
                tmp_path,
                "d.rs",
                """
                // @axiom
                // @requires x >= 0 && x <= 100
                // @ensures result == x + 1
                pub fn inc(x: i32) -> i32 {
                    x + 1
                }
                """,
            ),
            "linux-x86_64",
        ),
        (
            write_source(tmp_path, "e.c", PORTABLE_C),
            "linux-x86_64",
        ),
    ]
    for path, expected_platform in cases:
        res = run_cli(["verify", str(path), "--format", "json"])
        assert res.exit_code == 0, f"{path.name} failed: {res.combined_output}"
        payload = parse_json_output(res)
        results = assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
        assert results[0]["status"] == "proved"
        assert results[0].get("platform") == expected_platform
