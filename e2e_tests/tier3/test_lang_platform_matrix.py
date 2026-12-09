"""Tier 3 — Cross-Feature Pairwise Tests: Languages × Platform Matrix × CLI Flags (8 tests)."""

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


def test_c_lp64_vs_llp64_and_ilp32_platform_all_matrix(tmp_path: Path) -> None:
    buggy = write_source(
        tmp_path,
        "long_buggy.c",
        """
        // @axiom
        // @requires a >= 0 && a <= 2000000000 && b >= 0 && b <= 2000000000
        // @ensures result == a + b && result >= a
        long add_long(long a, long b) {
            return a + b;
        }
        """,
    )
    repaired = write_source(
        tmp_path,
        "long_fixed.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires a >= 0 && a <= 2000000000 && b >= 0 && b <= 2000000000
        // @ensures result == a + b && result >= a
        int64_t add_i64(int64_t a, int64_t b) {
            return a + b;
        }
        """,
    )

    res_bug = run_cli(["verify", str(buggy), "--platform", "all", "--format", "json"])
    assert res_bug.exit_code == 2, res_bug.combined_output
    p_bug = parse_json_output(res_bug)
    rows_bug = assert_v01_json_schema(p_bug, expect_ok=False, expected_count=10)
    by_plat = {row["platform"]: row for row in rows_bug}
    assert set(by_plat.keys()) == set(CANONICAL_PLATFORMS)
    for plat, row in by_plat.items():
        assert row["axiom_id"] == f"add_long@{plat}"
        assert row.get("language") == "c"
        assert "source_file" in row
    for lp64 in ("linux-x86_64", "linux-arm64", "macos-arm64", "s390x"):
        assert by_plat[lp64]["status"] == "proved"
    for narrow in ("windows-x86_64", "wasm32", "embedded-arm32", "mips-be"):
        assert by_plat[narrow]["status"] == "refuted"
        assert isinstance(by_plat[narrow]["counterexample"], str) and by_plat[narrow]["counterexample"].strip()

    res_fix = run_cli(["verify", str(repaired), "--platform", "all", "--format", "json"])
    assert res_fix.exit_code == 0, res_fix.combined_output
    p_fix = parse_json_output(res_fix)
    assert_v01_json_schema(p_fix, expect_ok=True, expected_count=10)
    assert_platform_matrix(
        p_fix,
        "add_i64",
        {p: "proved" for p in CANONICAL_PLATFORMS},
        expected_language="c",
    )


def test_c_char_signedness_csv_platform_matrix(tmp_path: Path) -> None:
    buggy = write_source(
        tmp_path,
        "char_buggy.c",
        """
        // @axiom
        // @ensures result >= 0 && result <= 255
        int char_index(char c) {
            return (int)c;
        }
        """,
    )
    repaired = write_source(
        tmp_path,
        "char_fixed.c",
        """
        #include <stdint.h>

        // @axiom
        // @ensures result >= 0 && result <= 255
        int u8_index(uint8_t c) {
            return (int)c;
        }
        """,
    )
    plats = "linux-arm64,embedded-arm32,s390x,linux-x86_64,macos-arm64,windows-x86_64"

    res_bug = run_cli(["verify", str(buggy), "--platform", plats, "--format", "json"])
    assert res_bug.exit_code == 2, res_bug.combined_output
    p_bug = parse_json_output(res_bug)
    assert_v01_json_schema(p_bug, expect_ok=False, expected_count=6)
    matrix = assert_platform_matrix(
        p_bug,
        "char_index",
        {
            "linux-arm64": "proved",
            "embedded-arm32": "proved",
            "s390x": "proved",
            "linux-x86_64": "refuted",
            "macos-arm64": "refuted",
            "windows-x86_64": "refuted",
        },
        expected_language="c",
        check_order=True,
    )
    for signed_plat in ("linux-x86_64", "macos-arm64", "windows-x86_64"):
        assert "-" in matrix[signed_plat]["counterexample"]

    res_fix = run_cli(["verify", str(repaired), "--platform", plats, "--format", "json"])
    assert res_fix.exit_code == 0, res_fix.combined_output
    p_fix = parse_json_output(res_fix)
    assert_v01_json_schema(p_fix, expect_ok=True, expected_count=6)
    assert_platform_matrix(
        p_fix,
        "u8_index",
        {p: "proved" for p in plats.split(",")},
        expected_language="c",
        check_order=True,
    )


def test_go_int_width_repeatable_platform_flags(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "quota/quota.go",
        """
        package quota

        // @axiom
        // @requires a >= 0 && a <= 1500000000 && b >= 0 && b <= 1500000000
        // @ensures result >= a && result >= b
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
            "linux-x86_64",
            "--platform",
            "windows-x86_64",
            "--platform",
            "wasm32",
            "--platform",
            "embedded-arm32",
            "--format",
            "json",
        ]
    )
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=4)
    assert_platform_matrix(
        payload,
        "AddQuota",
        {
            "linux-x86_64": "proved",
            "windows-x86_64": "proved",
            "wasm32": "refuted",
            "embedded-arm32": "refuted",
        },
        expected_language="go",
        check_order=True,
    )


def test_rust_usize_matrix_csv_and_repeatable_combined(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "alloc.rs",
        """
        // @axiom
        // @requires a <= 3000000000 && b <= 3000000000
        // @ensures result >= a
        pub fn alloc_sum(a: usize, b: usize) -> usize {
            a + b
        }
        """,
    )
    res = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "linux-x86_64,macos-arm64",
            "--platform",
            "wasm32,embedded-arm32",
            "--format",
            "json",
        ]
    )
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=4)
    assert_platform_matrix(
        payload,
        "alloc_sum",
        {
            "linux-x86_64": "proved",
            "macos-arm64": "proved",
            "wasm32": "refuted",
            "embedded-arm32": "refuted",
        },
        expected_language="rust",
        check_order=True,
    )


def test_platform_alias_s390x_be_deduplication_with_s390x(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "clean64.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires a >= 0 && a <= 1000 && b >= 0 && b <= 1000
        // @ensures result == a + b
        int64_t add_clean(int64_t a, int64_t b) {
            return a + b;
        }
        """,
    )

    res_dedup = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "s390x-be,linux-x86_64,s390x",
            "--platform",
            "s390x-be",
            "--format",
            "json",
        ]
    )
    assert res_dedup.exit_code == 0, res_dedup.combined_output
    p_dedup = parse_json_output(res_dedup)
    assert_v01_json_schema(p_dedup, expect_ok=True, expected_count=2)
    assert_platform_matrix(
        p_dedup,
        "add_clean",
        {"s390x": "proved", "linux-x86_64": "proved"},
        expected_language="c",
        check_order=True,
    )

    res_single = run_cli(["verify", str(target), "--platform", "s390x-be", "--format", "json"])
    assert res_single.exit_code == 0, res_single.combined_output
    p_single = parse_json_output(res_single)
    rows = assert_v01_json_schema(p_single, expect_ok=True, expected_count=1)
    assert rows[0].get("platform") == "s390x"


def test_c_y2038_time_t_across_platforms(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "y2038_matrix.c",
        """
        #include <time.h>

        // @axiom
        // @requires now >= 1700000000 && now <= 2147483647 && ttl >= 1 && ttl <= 86400
        // @ensures result > now
        time_t expire(time_t now, time_t ttl) {
            return now + ttl;
        }
        """,
    )
    res = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "linux-x86_64,windows-x86_64,wasm32,s390x,embedded-arm32,mips-be",
            "--format",
            "json",
        ]
    )
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=6)
    assert_platform_matrix(
        payload,
        "expire",
        {
            "linux-x86_64": "proved",
            "windows-x86_64": "proved",
            "wasm32": "proved",
            "s390x": "proved",
            "embedded-arm32": "refuted",
            "mips-be": "refuted",
        },
        expected_language="c",
        check_order=True,
    )


def test_platform_all_with_json_rlimit_and_timeout_combined(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "mul_bound.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires a >= 0 && a <= 1000 && b >= 0 && b <= 1000
        // @ensures result >= a && result >= b
        int64_t mul_bound(int64_t a, int64_t b) {
            return (a * b) + a + b;
        }
        """,
    )

    res_ok = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "all",
            "--format",
            "json",
            "--rlimit",
            "500000",
            "--timeout",
            "10.0",
        ]
    )
    assert res_ok.exit_code == 0, res_ok.combined_output
    p_ok = parse_json_output(res_ok, require_clean_stderr=True)
    assert_v01_json_schema(p_ok, expect_ok=True, expected_count=10)
    assert_platform_matrix(
        p_ok,
        "mul_bound",
        {p: "proved" for p in CANONICAL_PLATFORMS},
        expected_language="c",
        check_order=True,
    )

    res_low = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "all",
            "--format",
            "json",
            "--rlimit",
            "1",
            "--timeout",
            "10.0",
        ]
    )
    assert res_low.exit_code == 2, res_low.combined_output
    p_low = parse_json_output(res_low, require_clean_stderr=True)
    rows_low = assert_v01_json_schema(p_low, expect_ok=False, expected_count=10)
    assert all(row["status"] == "unknown" for row in rows_low)


def test_java_and_ts_explicit_multiplatform_matrix_metadata(tmp_path: Path) -> None:
    java_file = write_source(
        tmp_path,
        "SafeTransfer.java",
        """
        public class SafeTransfer {
            // @axiom
            // @requires bal >= 0 && bal <= 1000000 && amt >= 0 && amt <= bal
            // @ensures result >= 0 && result == bal - amt
            public static long debit(long bal, long amt) {
                return bal - amt;
            }
        }
        """,
    )
    ts_file = write_source(
        tmp_path,
        "fee_split.ts",
        """
        // @axiom
        // @mode safeint
        // @requires gross >= 0 && gross <= 1000000 && fee >= 0 && fee <= gross
        // @ensures result >= 0 && result + fee == gross
        export function netAmount(gross: number, fee: number): number {
            return gross - fee;
        }
        """,
    )

    res_j = run_cli(
        [
            "verify",
            str(java_file),
            "--platform",
            "jvm,linux-x86_64",
            "--format",
            "json",
        ]
    )
    assert res_j.exit_code == 0, res_j.combined_output
    p_j = parse_json_output(res_j)
    assert_v01_json_schema(p_j, expect_ok=True, expected_count=2)
    assert_platform_matrix(
        p_j,
        "debit",
        {"jvm": "proved", "linux-x86_64": "proved"},
        expected_language="java",
    )

    res_ts = run_cli(
        [
            "verify",
            str(ts_file),
            "--platform",
            "node-v8,linux-x86_64",
            "--format",
            "json",
        ]
    )
    assert res_ts.exit_code == 0, res_ts.combined_output
    p_ts = parse_json_output(res_ts)
    assert_v01_json_schema(p_ts, expect_ok=True, expected_count=2)
    assert_platform_matrix(
        p_ts,
        "netAmount",
        {"node-v8": "proved", "linux-x86_64": "proved"},
        expected_language="typescript",
    )
