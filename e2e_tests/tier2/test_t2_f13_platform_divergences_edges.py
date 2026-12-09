"""Tier 2 — F13: Multi-Platform Divergence Matrix Edge Cases (6 tests)."""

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


def test_t2_f13_matrix_lp64_vs_llp64_mixed_pass_fail_exits_2(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "long_add.c",
        """
        // @axiom
        // @requires a >= 0 && a <= 2000000000 && b >= 0 && b <= 2000000000
        // @ensures result >= a
        long add_long(long a, long b) {
            return a + b;
        }
        """,
    )
    res = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "linux-x86_64,windows-x86_64",
            "--format",
            "json",
        ]
    )
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=2)
    assert_platform_matrix(
        payload,
        "add_long",
        {"linux-x86_64": "proved", "windows-x86_64": "refuted"},
        expected_language="c",
    )


def test_t2_f13_matrix_char_signedness_mixed_pass_fail_exits_2(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "char_sign.c",
        """
        // @axiom
        // @ensures result >= 0
        int char_idx(char c) {
            return (int)c;
        }
        """,
    )
    res = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "linux-arm64,linux-x86_64",
            "--format",
            "json",
        ]
    )
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=2)
    assert_platform_matrix(
        payload,
        "char_idx",
        {"linux-arm64": "proved", "linux-x86_64": "refuted"},
        expected_language="c",
    )


def test_t2_f13_matrix_go_int_64_vs_32_mixed_pass_fail_exits_2(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "quota.go",
        """
        package quota

        // @axiom
        // @requires a >= 0 && a <= 2000000000 && b >= 0 && b <= 2000000000
        // @ensures result >= a
        func AddQuota(a int, b int) int {
            return a + b
        }
        """,
    )
    res = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "linux-x86_64,wasm32,embedded-arm32",
            "--format",
            "json",
        ]
    )
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=3)
    assert_platform_matrix(
        payload,
        "AddQuota",
        {
            "linux-x86_64": "proved",
            "wasm32": "refuted",
            "embedded-arm32": "refuted",
        },
        expected_language="go",
    )


def test_t2_f13_matrix_y2038_time_t_mixed_pass_fail_exits_2(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "y2038.c",
        """
        #include <time.h>

        // @axiom
        // @requires now >= 0 && now <= 2147483647 && ttl == 1
        // @ensures result > now
        time_t next_sec(time_t now, time_t ttl) {
            return now + ttl;
        }
        """,
    )
    res = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "linux-x86_64,embedded-arm32,mips-be",
            "--format",
            "json",
        ]
    )
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=3)
    assert_platform_matrix(
        payload,
        "next_sec",
        {
            "linux-x86_64": "proved",
            "embedded-arm32": "refuted",
            "mips-be": "refuted",
        },
        expected_language="c",
    )


def test_t2_f13_platform_all_on_unrepaired_c_long_splits_lp64_vs_ilp32_llp64(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "long_all.c",
        """
        // @axiom
        // @requires a >= 0 && a <= 2000000000 && b >= 0 && b <= 2000000000
        // @ensures result >= a
        long add_long_all(long a, long b) {
            return a + b;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--platform", "all", "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, expect_ok=False, expected_count=10)
    by_plat = {row["platform"]: row["status"] for row in results}
    for lp64 in ("linux-x86_64", "linux-arm64", "macos-arm64", "s390x"):
        assert by_plat[lp64] == "proved", f"Expected LP64 {lp64} proved, got {by_plat[lp64]}"
    for narrow in ("windows-x86_64", "wasm32", "embedded-arm32", "mips-be"):
        assert by_plat[narrow] == "refuted", f"Expected narrow {narrow} refuted, got {by_plat[narrow]}"


def test_t2_f13_rust_raw_add_fails_differently_under_debug_vs_release(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "wrap_check.rs",
        """
        // @axiom
        // @requires a == 2147483647 && b == 1
        // @ensures result == -2147483648
        pub fn wrap_check(a: i32, b: i32) -> i32 {
            a + b
        }
        """,
    )
    res_dbg = run_cli(["verify", str(target), "--profile", "debug", "--format", "json"])
    assert res_dbg.exit_code == 2, res_dbg.combined_output
    p_dbg = parse_json_output(res_dbg)
    assert_v01_json_schema(p_dbg, expect_ok=False, expected_count=1)
    assert_result_statuses(p_dbg, {"wrap_check": "refuted"}, exact_ids=True)

    res_rel = run_cli(["verify", str(target), "--profile", "release", "--format", "json"])
    assert res_rel.exit_code == 0, res_rel.combined_output
    p_rel = parse_json_output(res_rel)
    assert_v01_json_schema(p_rel, expect_ok=True, expected_count=1)
    assert_result_statuses(p_rel, {"wrap_check": "proved"}, exact_ids=True)
