"""Tier 1 — F8: Multi-Platform ABI, Endianness, Y2038, Path/EOL & Encoding (6 tests)."""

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


def test_t1_f08_c_lp64_64bit_long_proved_across_lp64_targets(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "lp64.c",
        """
        // @axiom
        // @requires a >= 0 && a <= 2000000000 && b >= 0 && b <= 2000000000
        // @ensures result >= a
        long sum_long(long a, long b) {
            return a + b;
        }
        """,
    )
    res = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "linux-x86_64,linux-arm64,macos-arm64,s390x",
            "--format",
            "json",
        ]
    )
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=4)
    assert_platform_matrix(
        payload,
        "sum_long",
        {
            "linux-x86_64": "proved",
            "linux-arm64": "proved",
            "macos-arm64": "proved",
            "s390x": "proved",
        },
        expected_language="c",
    )


def test_t1_f08_c_unsigned_char_proved_on_arm64_arm32_s390x(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "char_idx.c",
        """
        // @axiom
        // @ensures result >= 0
        int char_to_index(char c) {
            return (int)c;
        }
        """,
    )
    res = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "linux-arm64,embedded-arm32,s390x",
            "--format",
            "json",
        ]
    )
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=3)
    assert_platform_matrix(
        payload,
        "char_to_index",
        {
            "linux-arm64": "proved",
            "embedded-arm32": "proved",
            "s390x": "proved",
        },
        expected_language="c",
    )


def test_t1_f08_go_64bit_int_and_rust_64bit_usize_proved_on_64bit_targets(tmp_path: Path) -> None:
    go_file = write_source(
        tmp_path,
        "quota/quota.go",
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
    rs_file = write_source(
        tmp_path,
        "sz.rs",
        """
        // @axiom
        // @requires a <= 3000000000 && b <= 3000000000
        // @ensures result >= a
        pub fn add_sz(a: usize, b: usize) -> usize {
            a + b
        }
        """,
    )

    res_go = run_cli(
        [
            "verify",
            str(go_file),
            "--platform",
            "linux-x86_64,windows-x86_64",
            "--format",
            "json",
        ]
    )
    assert res_go.exit_code == 0, res_go.combined_output
    p_go = parse_json_output(res_go)
    assert_v01_json_schema(p_go, expect_ok=True, expected_count=2)
    assert_platform_matrix(p_go, "AddQuota", {"linux-x86_64": "proved", "windows-x86_64": "proved"})

    res_rs = run_cli(
        [
            "verify",
            str(rs_file),
            "--platform",
            "linux-x86_64,macos-arm64",
            "--format",
            "json",
        ]
    )
    assert res_rs.exit_code == 0, res_rs.combined_output
    p_rs = parse_json_output(res_rs)
    assert_v01_json_schema(p_rs, expect_ok=True, expected_count=2)
    assert_platform_matrix(p_rs, "add_sz", {"linux-x86_64": "proved", "macos-arm64": "proved"})


def test_t1_f08_c_64bit_time_t_y2038_safe_on_64bit_time_targets(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "y2038.c",
        """
        #include <time.h>

        // @axiom
        // @requires now >= 0 && now <= 2147483647 && ttl >= 1 && ttl <= 86400
        // @ensures result > now
        time_t add_ttl(time_t now, time_t ttl) {
            return now + ttl;
        }
        """,
    )
    res = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "linux-x86_64,windows-x86_64,wasm32,s390x",
            "--format",
            "json",
        ]
    )
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=4)
    assert_platform_matrix(
        payload,
        "add_ttl",
        {
            "linux-x86_64": "proved",
            "windows-x86_64": "proved",
            "wasm32": "proved",
            "s390x": "proved",
        },
        expected_language="c",
    )


def test_t1_f08_portable_endian_byte_decode_proved_on_le_and_be(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "endian.c",
        """
        #include <stdint.h>

        // @axiom
        // @ensures result >= 0 && result <= 65535
        uint32_t decode_le16(uint8_t b0, uint8_t b1) {
            return ((uint32_t)b0) | (((uint32_t)b1) << 8);
        }
        """,
    )
    res = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "linux-x86_64,s390x,mips-be",
            "--format",
            "json",
        ]
    )
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=3)
    assert_platform_matrix(
        payload,
        "decode_le16",
        {"linux-x86_64": "proved", "s390x": "proved", "mips-be": "proved"},
        expected_language="c",
    )


def test_t1_f08_c_wchar32_on_linux_and_java_utf16_char_on_jvm_proved(tmp_path: Path) -> None:
    c_file = write_source(
        tmp_path,
        "wch.c",
        """
        #include <stddef.h>

        // @axiom
        // @requires a >= 0 && a <= 40000 && b >= 0 && b <= 40000
        // @ensures result >= a
        wchar_t add_wchar(wchar_t a, wchar_t b) {
            return a + b;
        }
        """,
    )
    java_file = write_source(
        tmp_path,
        "Utf16.java",
        """
        public class Utf16 {
            // @axiom
            // @ensures result >= 0 && result <= 65535
            public static int charCode(char c) {
                return (int) c;
            }
        }
        """,
    )

    res_c = run_cli(["verify", str(c_file), "--platform", "linux-x86_64", "--format", "json"])
    assert res_c.exit_code == 0, res_c.combined_output
    p_c = parse_json_output(res_c)
    assert_v01_json_schema(p_c, expect_ok=True, expected_count=1)
    assert_result_statuses(p_c, {"add_wchar": "proved"}, exact_ids=True)

    res_j = run_cli(["verify", str(java_file), "--format", "json"])
    assert res_j.exit_code == 0, res_j.combined_output
    p_j = parse_json_output(res_j)
    assert_v01_json_schema(p_j, expect_ok=True, expected_count=1)
    assert_result_statuses(p_j, {"charCode": "proved"})
