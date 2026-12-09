"""Tier 4 — Real-World Scenario Module 4.2: Cross-Platform Portability CI Gate (2 scenarios)."""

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


def test_e2e_cross_platform_ci_portability_matrix_gate_catch_and_repair(tmp_path: Path) -> None:
    proj = tmp_path / "portability_gate"
    plats = "linux-x86_64,linux-arm64,windows-x86_64,wasm32,embedded-arm32,s390x"

    # Phase 1: Unportable codebase across C, Go, Rust
    write_source(
        proj,
        "long_accum.c",
        """
        // @axiom
        // @requires a >= 0 && a <= 2000000000 && b >= 0 && b <= 2000000000
        // @ensures result >= a
        long long_accum(long a, long b) {
            return a + b;
        }
        """,
    )
    write_source(
        proj,
        "char_lut.c",
        """
        // @axiom
        // @ensures result >= 0 && result <= 255
        int char_lut(char c) {
            return (int)c;
        }
        """,
    )
    write_source(
        proj,
        "y2038_cert.c",
        """
        #include <time.h>

        // @axiom
        // @requires now >= 1700000000 && now <= 2147483647 && ttl >= 1 && ttl <= 86400
        // @ensures result > now
        time_t cert_expiry(time_t now, time_t ttl) {
            return now + ttl;
        }
        """,
    )
    write_source(
        proj,
        "go_quota/quota.go",
        """
        package goquota

        // @axiom
        // @requires a >= 0 && a <= 2000000000 && b >= 0 && b <= 2000000000
        // @ensures result >= a
        func GoQuota(a int, b int) int {
            return a + b
        }
        """,
    )
    write_source(
        proj,
        "rust_alloc.rs",
        """
        // @axiom
        // @requires a <= 3000000000 && b <= 3000000000
        // @ensures result >= a
        pub fn rust_alloc(a: usize, b: usize) -> usize {
            a + b
        }
        """,
    )

    res_bug = run_cli(["verify", str(proj), "--platform", plats, "--format", "json"])
    assert res_bug.exit_code == 2, res_bug.combined_output
    p_bug = parse_json_output(res_bug)
    assert_v01_json_schema(p_bug, expect_ok=False, expected_count=30)

    assert_platform_matrix(
        p_bug,
        "long_accum",
        {
            "linux-x86_64": "proved",
            "linux-arm64": "proved",
            "windows-x86_64": "refuted",
            "wasm32": "refuted",
            "embedded-arm32": "refuted",
            "s390x": "proved",
        },
        expected_language="c",
    )
    assert_platform_matrix(
        p_bug,
        "char_lut",
        {
            "linux-x86_64": "refuted",
            "linux-arm64": "proved",
            "windows-x86_64": "refuted",
            "wasm32": "refuted",
            "embedded-arm32": "proved",
            "s390x": "proved",
        },
        expected_language="c",
    )
    assert_platform_matrix(
        p_bug,
        "cert_expiry",
        {
            "linux-x86_64": "proved",
            "linux-arm64": "proved",
            "windows-x86_64": "proved",
            "wasm32": "proved",
            "embedded-arm32": "refuted",
            "s390x": "proved",
        },
        expected_language="c",
    )
    assert_platform_matrix(
        p_bug,
        "GoQuota",
        {
            "linux-x86_64": "proved",
            "linux-arm64": "proved",
            "windows-x86_64": "proved",
            "wasm32": "refuted",
            "embedded-arm32": "refuted",
            "s390x": "proved",
        },
        expected_language="go",
    )
    assert_platform_matrix(
        p_bug,
        "rust_alloc",
        {
            "linux-x86_64": "proved",
            "linux-arm64": "proved",
            "windows-x86_64": "proved",
            "wasm32": "refuted",
            "embedded-arm32": "refuted",
            "s390x": "proved",
        },
        expected_language="rust",
    )

    # Phase 2: Portable fixed-width repairs across all 5 files
    write_source(
        proj,
        "long_accum.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires a >= 0 && a <= 2000000000 && b >= 0 && b <= 2000000000
        // @ensures result >= a
        int64_t long_accum(int64_t a, int64_t b) {
            return a + b;
        }
        """,
    )
    write_source(
        proj,
        "char_lut.c",
        """
        #include <stdint.h>

        // @axiom
        // @ensures result >= 0 && result <= 255
        int char_lut(uint8_t c) {
            return (int)c;
        }
        """,
    )
    write_source(
        proj,
        "y2038_cert.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires now >= 1700000000 && now <= 2147483647 && ttl >= 1 && ttl <= 86400
        // @ensures result > now
        int64_t cert_expiry(int64_t now, int64_t ttl) {
            return now + ttl;
        }
        """,
    )
    write_source(
        proj,
        "go_quota/quota.go",
        """
        package goquota

        // @axiom
        // @requires a >= 0 && a <= 2000000000 && b >= 0 && b <= 2000000000
        // @ensures result >= a
        func GoQuota(a int64, b int64) int64 {
            return a + b
        }
        """,
    )
    write_source(
        proj,
        "rust_alloc.rs",
        """
        // @axiom
        // @requires a <= 3000000000 && b <= 3000000000
        // @ensures result >= a
        pub fn rust_alloc(a: u64, b: u64) -> u64 {
            a + b
        }
        """,
    )

    res_fix = run_cli(["verify", str(proj), "--platform", plats, "--format", "json"])
    assert res_fix.exit_code == 0, res_fix.combined_output
    p_fix = parse_json_output(res_fix)
    assert_v01_json_schema(p_fix, expect_ok=True, expected_count=30)
    all_proved = {p: "proved" for p in plats.split(",")}
    for name in ("long_accum", "char_lut", "cert_expiry", "GoQuota", "rust_alloc"):
        assert_platform_matrix(p_fix, name, all_proved)


def test_e2e_big_endian_wire_protocol_portability(tmp_path: Path) -> None:
    plats = "linux-x86_64,linux-arm64,windows-x86_64,wasm32,s390x,mips-be"

    # Phase 1: Host-endian frame decoder fails on big-endian s390x & mips-be
    buggy_rs = write_source(
        tmp_path,
        "wire_buggy/header.rs",
        """
        // @axiom
        // @ensures result == (((b1 as u16) << 8) | (b0 as u16))
        pub fn decode_header_len(b0: u8, b1: u8) -> u16 {
            u16::from_ne_bytes([b0, b1])
        }
        """,
    )
    res_bug = run_cli(["verify", str(buggy_rs), "--platform", plats, "--format", "json"])
    assert res_bug.exit_code == 2, res_bug.combined_output
    p_bug = parse_json_output(res_bug)
    assert_v01_json_schema(p_bug, expect_ok=False, expected_count=6)
    assert_platform_matrix(
        p_bug,
        "decode_header_len",
        {
            "linux-x86_64": "proved",
            "linux-arm64": "proved",
            "windows-x86_64": "proved",
            "wasm32": "proved",
            "s390x": "refuted",
            "mips-be": "refuted",
        },
        expected_language="rust",
    )

    # Phase 2: Explicit shift/mask wire decoder + SMT-LIB2 byte-order equivalence obligation
    fixed_dir = tmp_path / "wire_fixed"
    write_source(
        fixed_dir,
        "header.rs",
        """
        // @axiom
        // @ensures result == (((b1 as u16) << 8) | (b0 as u16))
        pub fn decode_header_len(b0: u8, b1: u8) -> u16 {
            ((b1 as u16) << 8) | (b0 as u16)
        }
        """,
    )
    write_source(
        fixed_dir,
        "header.c",
        """
        #include <stdint.h>

        // @axiom
        // @ensures result >= 0 && result <= 65535
        uint32_t decode_header_c(uint8_t b0, uint8_t b1) {
            return ((uint32_t)b0) | (((uint32_t)b1) << 8);
        }
        """,
    )
    smt_file = write_source(
        tmp_path,
        "wire_equiv.smt2",
        """
        ; @axiom le16_wire_decode_equivalence
        (declare-const b0 (_ BitVec 8))
        (declare-const b1 (_ BitVec 8))
        (define-fun shift_mask () (_ BitVec 16)
            (bvor (bvshl (concat #x00 b1) #x0008) (concat #x00 b0)))
        ; @goal
        (assert (not (= shift_mask (concat b1 b0))))
        """,
    )

    res_fix = run_cli(["verify", str(fixed_dir), "--platform", plats, "--format", "json"])
    assert res_fix.exit_code == 0, res_fix.combined_output
    p_fix = parse_json_output(res_fix)
    assert_v01_json_schema(p_fix, expect_ok=True, expected_count=12)
    all_proved = {p: "proved" for p in plats.split(",")}
    assert_platform_matrix(p_fix, "decode_header_len", all_proved, expected_language="rust")
    assert_platform_matrix(p_fix, "decode_header_c", all_proved, expected_language="c")

    res_smt = run_cli(["verify", str(smt_file), "--format", "json"])
    assert res_smt.exit_code == 0, res_smt.combined_output
    p_smt = parse_json_output(res_smt)
    assert_v01_json_schema(p_smt, expect_ok=True, expected_count=1)
    assert_result_statuses(p_smt, {"le16_wire_decode_equivalence": "proved"}, exact_ids=True)
