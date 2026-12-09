"""Tier 1 — F13: Multi-Platform Divergence & Portable-Repair Workflows (6 tests)."""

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


def test_t1_f13_lp64_vs_llp64_long_divergence_and_int64_repair(tmp_path: Path) -> None:
    buggy = write_source(
        tmp_path,
        "unrepaired_long.c",
        """
        // @axiom
        // @requires a >= 0 && a <= 2000000000 && b >= 0 && b <= 2000000000
        // @ensures result >= a
        long add_long(long a, long b) {
            return a + b;
        }
        """,
    )
    repaired = write_source(
        tmp_path,
        "repaired_i64.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires a >= 0 && a <= 2000000000 && b >= 0 && b <= 2000000000
        // @ensures result >= a
        int64_t add_i64(int64_t a, int64_t b) {
            return a + b;
        }
        """,
    )

    r_lin = run_cli(["verify", str(buggy), "--platform", "linux-x86_64", "--format", "json"])
    assert r_lin.exit_code == 0, r_lin.combined_output
    assert_v01_json_schema(parse_json_output(r_lin), expect_ok=True, expected_count=1)

    r_win = run_cli(["verify", str(buggy), "--platform", "windows-x86_64", "--format", "json"])
    assert r_win.exit_code == 2, r_win.combined_output
    p_win = parse_json_output(r_win)
    assert_v01_json_schema(p_win, expect_ok=False, expected_count=1)
    assert_result_statuses(p_win, {"add_long": "refuted"}, exact_ids=True)

    r_fix = run_cli(
        [
            "verify",
            str(repaired),
            "--platform",
            "linux-x86_64,windows-x86_64,wasm32,embedded-arm32",
            "--format",
            "json",
        ]
    )
    assert r_fix.exit_code == 0, r_fix.combined_output
    p_fix = parse_json_output(r_fix)
    assert_v01_json_schema(p_fix, expect_ok=True, expected_count=4)
    assert_platform_matrix(
        p_fix,
        "add_i64",
        {
            "linux-x86_64": "proved",
            "windows-x86_64": "proved",
            "wasm32": "proved",
            "embedded-arm32": "proved",
        },
    )


def test_t1_f13_char_signedness_divergence_and_uint8_repair(tmp_path: Path) -> None:
    buggy = write_source(
        tmp_path,
        "char_idx.c",
        """
        // @axiom
        // @ensures result >= 0
        int char_idx(char c) {
            return (int)c;
        }
        """,
    )
    repaired = write_source(
        tmp_path,
        "u8_idx.c",
        """
        #include <stdint.h>

        // @axiom
        // @ensures result >= 0
        int u8_idx(uint8_t c) {
            return (int)c;
        }
        """,
    )

    r_arm = run_cli(["verify", str(buggy), "--platform", "linux-arm64", "--format", "json"])
    assert r_arm.exit_code == 0, r_arm.combined_output
    assert_v01_json_schema(parse_json_output(r_arm), expect_ok=True, expected_count=1)

    r_x64 = run_cli(["verify", str(buggy), "--platform", "linux-x86_64", "--format", "json"])
    assert r_x64.exit_code == 2, r_x64.combined_output
    p_x64 = parse_json_output(r_x64)
    assert_v01_json_schema(p_x64, expect_ok=False, expected_count=1)
    assert_result_statuses(p_x64, {"char_idx": "refuted"}, exact_ids=True)

    r_fix = run_cli(
        [
            "verify",
            str(repaired),
            "--platform",
            "linux-x86_64,linux-arm64,macos-arm64,windows-x86_64,s390x",
            "--format",
            "json",
        ]
    )
    assert r_fix.exit_code == 0, r_fix.combined_output
    p_fix = parse_json_output(r_fix)
    assert_v01_json_schema(p_fix, expect_ok=True, expected_count=5)
    assert_platform_matrix(
        p_fix,
        "u8_idx",
        {
            "linux-x86_64": "proved",
            "linux-arm64": "proved",
            "macos-arm64": "proved",
            "windows-x86_64": "proved",
            "s390x": "proved",
        },
    )


def test_t1_f13_go_int_and_rust_usize_64_vs_32_divergence_and_repair(tmp_path: Path) -> None:
    buggy_go = write_source(
        tmp_path,
        "go_buggy/quota.go",
        """
        package quota

        // @axiom
        // @requires a >= 0 && a <= 2000000000 && b >= 0 && b <= 2000000000
        // @ensures result >= a
        func SumQuota(a int, b int) int {
            return a + b
        }
        """,
    )
    fixed_go = write_source(
        tmp_path,
        "go_fixed/quota.go",
        """
        package quota

        // @axiom
        // @requires a >= 0 && a <= 2000000000 && b >= 0 && b <= 2000000000
        // @ensures result >= a
        func SumQuota64(a int64, b int64) int64 {
            return a + b
        }
        """,
    )

    r64 = run_cli(["verify", str(buggy_go), "--platform", "linux-x86_64", "--format", "json"])
    assert r64.exit_code == 0, r64.combined_output
    p64 = parse_json_output(r64)
    assert_v01_json_schema(p64, expect_ok=True, expected_count=1)
    assert_result_statuses(p64, {"SumQuota": "proved"}, exact_ids=True)

    r32 = run_cli(["verify", str(buggy_go), "--platform", "wasm32", "--format", "json"])
    assert r32.exit_code == 2, r32.combined_output
    p32 = parse_json_output(r32)
    assert_v01_json_schema(p32, expect_ok=False, expected_count=1)
    assert_result_statuses(p32, {"SumQuota": "refuted"}, exact_ids=True)

    rfix = run_cli(
        [
            "verify",
            str(fixed_go),
            "--platform",
            "linux-x86_64,wasm32,embedded-arm32",
            "--format",
            "json",
        ]
    )
    assert rfix.exit_code == 0, rfix.combined_output
    pfix = parse_json_output(rfix)
    assert_v01_json_schema(pfix, expect_ok=True, expected_count=3)
    assert_platform_matrix(
        pfix,
        "SumQuota64",
        {"linux-x86_64": "proved", "wasm32": "proved", "embedded-arm32": "proved"},
        expected_language="go",
    )

    buggy_rs = write_source(
        tmp_path,
        "sum_len.rs",
        """
        // @axiom
        // @requires a <= 3000000000 && b <= 3000000000
        // @ensures result >= a
        pub fn sum_len(a: usize, b: usize) -> usize {
            a + b
        }
        """,
    )
    fixed_rs = write_source(
        tmp_path,
        "sum_len64.rs",
        """
        // @axiom
        // @requires a <= 3000000000 && b <= 3000000000
        // @ensures result >= a
        pub fn sum_len64(a: u64, b: u64) -> u64 {
            a + b
        }
        """,
    )

    rs64 = run_cli(["verify", str(buggy_rs), "--platform", "linux-x86_64", "--format", "json"])
    assert rs64.exit_code == 0, rs64.combined_output
    prs64 = parse_json_output(rs64)
    assert_v01_json_schema(prs64, expect_ok=True, expected_count=1)
    assert_result_statuses(prs64, {"sum_len": "proved"}, exact_ids=True)

    rs32 = run_cli(["verify", str(buggy_rs), "--platform", "wasm32", "--format", "json"])
    assert rs32.exit_code == 2, rs32.combined_output
    prs32 = parse_json_output(rs32)
    assert_v01_json_schema(prs32, expect_ok=False, expected_count=1)
    assert_result_statuses(prs32, {"sum_len": "refuted"}, exact_ids=True)

    rsfix = run_cli(
        [
            "verify",
            str(fixed_rs),
            "--platform",
            "linux-x86_64,wasm32,embedded-arm32",
            "--format",
            "json",
        ]
    )
    assert rsfix.exit_code == 0, rsfix.combined_output
    prsfix = parse_json_output(rsfix)
    assert_v01_json_schema(prsfix, expect_ok=True, expected_count=3)
    assert_platform_matrix(
        prsfix,
        "sum_len64",
        {"linux-x86_64": "proved", "wasm32": "proved", "embedded-arm32": "proved"},
        expected_language="rust",
    )


def test_t1_f13_y2038_time_t_divergence_and_int64_repair(tmp_path: Path) -> None:
    buggy = write_source(
        tmp_path,
        "expire.c",
        """
        #include <time.h>

        // @axiom
        // @requires now >= 0 && now <= 2147483647 && ttl >= 1 && ttl <= 3600
        // @ensures result > now
        time_t expire(time_t now, time_t ttl) {
            return now + ttl;
        }
        """,
    )
    repaired = write_source(
        tmp_path,
        "expire64.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires now >= 0 && now <= 2147483647 && ttl >= 1 && ttl <= 3600
        // @ensures result > now
        int64_t expire64(int64_t now, int64_t ttl) {
            return now + ttl;
        }
        """,
    )

    r64 = run_cli(["verify", str(buggy), "--platform", "linux-x86_64", "--format", "json"])
    assert r64.exit_code == 0, r64.combined_output
    assert_v01_json_schema(parse_json_output(r64), expect_ok=True, expected_count=1)

    r32 = run_cli(["verify", str(buggy), "--platform", "embedded-arm32", "--format", "json"])
    assert r32.exit_code == 2, r32.combined_output
    p32 = parse_json_output(r32)
    assert_v01_json_schema(p32, expect_ok=False, expected_count=1)
    assert_result_statuses(p32, {"expire": "refuted"}, exact_ids=True)

    rfix = run_cli(
        [
            "verify",
            str(repaired),
            "--platform",
            "linux-x86_64,embedded-arm32,mips-be",
            "--format",
            "json",
        ]
    )
    assert rfix.exit_code == 0, rfix.combined_output
    pfix = parse_json_output(rfix)
    assert_v01_json_schema(pfix, expect_ok=True, expected_count=3)
    assert_platform_matrix(
        pfix,
        "expire64",
        {"linux-x86_64": "proved", "embedded-arm32": "proved", "mips-be": "proved"},
    )


def test_t1_f13_rust_debug_vs_release_divergence_and_saturating_repair(tmp_path: Path) -> None:
    divergent = write_source(
        tmp_path,
        "wrap_inc.rs",
        """
        // @axiom
        // @requires x == 2147483647
        // @ensures result == -2147483648
        pub fn wrap_inc(x: i32) -> i32 {
            x + 1
        }
        """,
    )
    repaired = write_source(
        tmp_path,
        "inc_sat.rs",
        """
        // @axiom
        // @requires x >= 0
        // @ensures result >= x
        pub fn inc_sat(x: i32) -> i32 {
            x.saturating_add(1)
        }
        """,
    )

    # Debug profile panics on signed overflow -> REFUTED; release wraps -> PROVED
    r_dbg = run_cli(["verify", str(divergent), "--profile", "debug", "--format", "json"])
    assert r_dbg.exit_code == 2, r_dbg.combined_output
    p_dbg = parse_json_output(r_dbg)
    assert_v01_json_schema(p_dbg, expect_ok=False, expected_count=1)
    assert_result_statuses(p_dbg, {"wrap_inc": "refuted"}, exact_ids=True)

    r_rel = run_cli(["verify", str(divergent), "--profile", "release", "--format", "json"])
    assert r_rel.exit_code == 0, r_rel.combined_output
    p_rel = parse_json_output(r_rel)
    assert_v01_json_schema(p_rel, expect_ok=True, expected_count=1)
    assert_result_statuses(p_rel, {"wrap_inc": "proved"}, exact_ids=True)

    # Portable saturating repair proves identically in both debug and release
    for profile in ("debug", "release"):
        r_ok = run_cli(["verify", str(repaired), "--profile", profile, "--format", "json"])
        assert r_ok.exit_code == 0, f"{profile}: {r_ok.combined_output}"
        p_ok = parse_json_output(r_ok)
        assert_v01_json_schema(p_ok, expect_ok=True, expected_count=1)
        assert_result_statuses(p_ok, {"inc_sat": "proved"}, exact_ids=True)


def test_t1_f13_cross_language_modulo_sign_divergence_and_euclidean_repair(tmp_path: Path) -> None:
    py_file = write_source(
        tmp_path,
        "py_mod.py",
        """
        # @axiom
        # @requires n > 0
        # @ensures result >= 0
        def py_bucket(h: int, n: int) -> int:
            return h % n
        """,
    )
    java_buggy = write_source(
        tmp_path,
        "BuggyMod.java",
        """
        public class BuggyMod {
            // @axiom
            // @requires n > 0 && n <= 1000
            // @ensures result >= 0
            public static int javaBucket(int h, int n) {
                return h % n;
            }
        }
        """,
    )
    java_fixed = write_source(
        tmp_path,
        "FixedMod.java",
        """
        public class FixedMod {
            // @axiom
            // @requires n > 0 && n <= 1000
            // @ensures result >= 0 && result < n
            public static int javaBucketFixed(int h, int n) {
                return ((h % n) + n) % n;
            }
        }
        """,
    )

    r_py = run_cli(["verify", str(py_file), "--platform", "linux-x86_64", "--format", "json"])
    assert r_py.exit_code == 0, r_py.combined_output
    assert_v01_json_schema(parse_json_output(r_py), expect_ok=True, expected_count=1)

    r_bad = run_cli(["verify", str(java_buggy), "--format", "json"])
    assert r_bad.exit_code == 2, r_bad.combined_output
    p_bad = parse_json_output(r_bad)
    assert_v01_json_schema(p_bad, expect_ok=False, expected_count=1)
    assert_result_statuses(p_bad, {"javaBucket": "refuted"})

    r_ok = run_cli(["verify", str(java_fixed), "--format", "json"])
    assert r_ok.exit_code == 0, r_ok.combined_output
    p_ok = parse_json_output(r_ok)
    assert_v01_json_schema(p_ok, expect_ok=True, expected_count=1)
    assert_result_statuses(p_ok, {"javaBucketFixed": "proved"})
