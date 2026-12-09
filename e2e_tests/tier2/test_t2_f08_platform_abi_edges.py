"""Tier 2 — F8: Multi-Platform ABI, Endianness, Y2038 & Path/EOL Edge Cases (6 tests)."""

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


def test_t2_f08_negative_char_precondition_vacuous_on_arm64_satisfiable_on_x86_64(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "neg_char.c",
        """
        // @axiom
        // @requires c < 0
        // @ensures result < 0
        int neg_char(char c) {
            return (int)c;
        }
        """,
    )
    res_x64 = run_cli(["verify", str(target), "--platform", "linux-x86_64", "--format", "json"])
    assert res_x64.exit_code == 0, res_x64.combined_output
    p_x64 = parse_json_output(res_x64)
    assert_v01_json_schema(p_x64, expect_ok=True, expected_count=1)
    assert_result_statuses(p_x64, {"neg_char": "proved"}, exact_ids=True)

    res_arm = run_cli(["verify", str(target), "--platform", "linux-arm64", "--format", "json"])
    assert res_arm.exit_code == 2, res_arm.combined_output
    p_arm = parse_json_output(res_arm)
    assert_v01_json_schema(p_arm, expect_ok=False, expected_count=1)
    assert_result_statuses(p_arm, {"neg_char": "vacuous"}, exact_ids=True)


def test_t2_f08_wchar16_overflow_on_windows_vs_wchar32_on_linux(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "wchar_add.c",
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
    res_lin = run_cli(["verify", str(target), "--platform", "linux-x86_64", "--format", "json"])
    assert res_lin.exit_code == 0, res_lin.combined_output
    assert_v01_json_schema(parse_json_output(res_lin), expect_ok=True, expected_count=1)

    res_win = run_cli(["verify", str(target), "--platform", "windows-x86_64", "--format", "json"])
    assert res_win.exit_code == 2, res_win.combined_output
    p_win = parse_json_output(res_win)
    assert_v01_json_schema(p_win, expect_ok=False, expected_count=1)
    assert_result_statuses(p_win, {"add_wchar": "refuted"}, exact_ids=True)


def test_t2_f08_y2038_exact_cliff_2147483647_vs_2147483646_on_embedded_arm32(tmp_path: Path) -> None:
    cliff_fail = write_source(
        tmp_path,
        "cliff_fail.c",
        """
        #include <time.h>

        // @axiom
        // @requires now == 2147483647 && ttl == 1
        // @ensures result > now
        time_t cliff_fail(time_t now, time_t ttl) {
            return now + ttl;
        }
        """,
    )
    cliff_ok = write_source(
        tmp_path,
        "cliff_ok.c",
        """
        #include <time.h>

        // @axiom
        // @requires now == 2147483646 && ttl == 1
        // @ensures result > now
        time_t cliff_ok(time_t now, time_t ttl) {
            return now + ttl;
        }
        """,
    )

    r_fail = run_cli(["verify", str(cliff_fail), "--platform", "embedded-arm32", "--format", "json"])
    assert r_fail.exit_code == 2, r_fail.combined_output
    p_fail = parse_json_output(r_fail)
    assert_v01_json_schema(p_fail, expect_ok=False, expected_count=1)
    assert_result_statuses(p_fail, {"cliff_fail": "refuted"}, exact_ids=True)

    r_ok = run_cli(["verify", str(cliff_ok), "--platform", "embedded-arm32", "--format", "json"])
    assert r_ok.exit_code == 0, r_ok.combined_output
    p_ok = parse_json_output(r_ok)
    assert_v01_json_schema(p_ok, expect_ok=True, expected_count=1)
    assert_result_statuses(p_ok, {"cliff_ok": "proved"}, exact_ids=True)


def test_t2_f08_c_unsigned_underflow_header_subtraction_refuted(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "underflow.c",
        """
        #include <stdint.h>

        // @axiom
        // @ensures result <= frame_len
        uint32_t buggy_payload_len(uint32_t frame_len) {
            return frame_len - 8u;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"buggy_payload_len": "refuted"}, exact_ids=True)


def test_t2_f08_host_endian_from_ne_bytes_diverges_on_s390x_and_mips_be(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "endian_ne.rs",
        """
        // @axiom
        // @ensures result == (((b1 as u16) << 8) | (b0 as u16))
        pub fn host_read_le16(b0: u8, b1: u8) -> u16 {
            u16::from_ne_bytes([b0, b1])
        }
        """,
    )
    res_le = run_cli(["verify", str(target), "--platform", "linux-x86_64", "--format", "json"])
    assert res_le.exit_code == 0, res_le.combined_output
    assert_v01_json_schema(parse_json_output(res_le), expect_ok=True, expected_count=1)

    res_be = run_cli(["verify", str(target), "--platform", "s390x,mips-be", "--format", "json"])
    assert res_be.exit_code == 2, res_be.combined_output
    p_be = parse_json_output(res_be)
    assert_v01_json_schema(p_be, expect_ok=False, expected_count=2)
    assert_platform_matrix(
        p_be,
        "host_read_le16",
        {"s390x": "refuted", "mips-be": "refuted"},
        expected_language="rust",
    )


def test_t2_f08_windows_path_backslash_and_crlf_divergence(tmp_path: Path) -> None:
    posix_only = write_source(
        tmp_path,
        "posix_path.py",
        """
        import os


        # @axiom
        # @requires sep == os.sep
        # @ensures result == False
        def posix_only_guard(sep: str) -> bool:
            if sep == "/":
                return False
            return True
        """,
    )
    portable = write_source(
        tmp_path,
        "portable_path.py",
        """
        import os


        # @axiom
        # @requires sep == os.sep
        # @ensures result == False
        def portable_guard(sep: str) -> bool:
            if sep == "/" or sep == "\\\\":
                return False
            return True
        """,
    )

    r_lin = run_cli(["verify", str(posix_only), "--platform", "linux-x86_64", "--format", "json"])
    assert r_lin.exit_code == 0, r_lin.combined_output
    p_lin = parse_json_output(r_lin)
    assert_v01_json_schema(p_lin, expect_ok=True, expected_count=1)
    assert_result_statuses(p_lin, {"posix_only_guard": "proved"}, exact_ids=True)

    r_win = run_cli(["verify", str(posix_only), "--platform", "windows-x86_64", "--format", "json"])
    assert r_win.exit_code == 2, r_win.combined_output
    p_win = parse_json_output(r_win)
    assert_v01_json_schema(p_win, expect_ok=False, expected_count=1)
    assert_result_statuses(p_win, {"posix_only_guard": "refuted"}, exact_ids=True)

    r_fix = run_cli(
        [
            "verify",
            str(portable),
            "--platform",
            "linux-x86_64,windows-x86_64",
            "--format",
            "json",
        ]
    )
    assert r_fix.exit_code == 0, r_fix.combined_output
    p_fix = parse_json_output(r_fix)
    assert_v01_json_schema(p_fix, expect_ok=True, expected_count=2)
    assert_platform_matrix(p_fix, "portable_guard", {"linux-x86_64": "proved", "windows-x86_64": "proved"})

    lf_only = write_source(
        tmp_path,
        "lf_eol.py",
        """
        import os


        # @axiom
        # @requires eol == os.linesep
        # @ensures result == True
        def lf_only_eol(eol: str) -> bool:
            if eol == "\\n":
                return True
            return False
        """,
    )
    portable_eol = write_source(
        tmp_path,
        "portable_eol.py",
        """
        import os


        # @axiom
        # @requires eol == os.linesep
        # @ensures result == True
        def portable_eol_guard(eol: str) -> bool:
            if eol == "\\n" or eol == "\\r\\n":
                return True
            return False
        """,
    )

    r_eol_lin = run_cli(["verify", str(lf_only), "--platform", "linux-x86_64", "--format", "json"])
    assert r_eol_lin.exit_code == 0, r_eol_lin.combined_output
    p_eol_lin = parse_json_output(r_eol_lin)
    assert_v01_json_schema(p_eol_lin, expect_ok=True, expected_count=1)
    assert_result_statuses(p_eol_lin, {"lf_only_eol": "proved"}, exact_ids=True)

    r_eol_win = run_cli(["verify", str(lf_only), "--platform", "windows-x86_64", "--format", "json"])
    assert r_eol_win.exit_code == 2, r_eol_win.combined_output
    p_eol_win = parse_json_output(r_eol_win)
    assert_v01_json_schema(p_eol_win, expect_ok=False, expected_count=1)
    assert_result_statuses(p_eol_win, {"lf_only_eol": "refuted"}, exact_ids=True)

    r_eol_fix = run_cli(
        [
            "verify",
            str(portable_eol),
            "--platform",
            "linux-x86_64,windows-x86_64",
            "--format",
            "json",
        ]
    )
    assert r_eol_fix.exit_code == 0, r_eol_fix.combined_output
    p_eol_fix = parse_json_output(r_eol_fix)
    assert_v01_json_schema(p_eol_fix, expect_ok=True, expected_count=2)
    assert_platform_matrix(p_eol_fix, "portable_eol_guard", {"linux-x86_64": "proved", "windows-x86_64": "proved"})
