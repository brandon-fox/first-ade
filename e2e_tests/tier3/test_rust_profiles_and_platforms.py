"""Tier 3 — Cross-Feature Pairwise Tests: Rust Profiles × Platforms × Overflow/Shift Traps (4 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)


def test_rust_debug_vs_release_overflow_and_saturating_fix(tmp_path: Path) -> None:
    raw_nonneg = write_source(
        tmp_path,
        "raw_nonneg.rs",
        """
        // @axiom
        // @ensures result >= 0
        pub fn add_u32_nonneg(a: u32, b: u32) -> u32 {
            a + b
        }
        """,
    )
    raw_mono = write_source(
        tmp_path,
        "raw_mono.rs",
        """
        // @axiom
        // @ensures result >= a
        pub fn add_u32_mono(a: u32, b: u32) -> u32 {
            a + b
        }
        """,
    )
    sat_mono = write_source(
        tmp_path,
        "sat_mono.rs",
        """
        // @axiom
        // @ensures result >= a
        pub fn add_u32_sat(a: u32, b: u32) -> u32 {
            a.saturating_add(b)
        }
        """,
    )

    r_dbg = run_cli(["verify", str(raw_nonneg), "--profile", "debug", "--format", "json"])
    assert r_dbg.exit_code == 2, r_dbg.combined_output
    p_dbg = parse_json_output(r_dbg)
    assert_v01_json_schema(p_dbg, expect_ok=False, expected_count=1)
    assert_result_statuses(p_dbg, {"add_u32_nonneg": "refuted"}, exact_ids=True)

    r_rel = run_cli(["verify", str(raw_nonneg), "--profile", "release", "--format", "json"])
    assert r_rel.exit_code == 0, r_rel.combined_output
    p_rel = parse_json_output(r_rel)
    assert_v01_json_schema(p_rel, expect_ok=True, expected_count=1)
    assert_result_statuses(p_rel, {"add_u32_nonneg": "proved"}, exact_ids=True)

    for profile in ("debug", "release"):
        r_m = run_cli(["verify", str(raw_mono), "--profile", profile, "--format", "json"])
        assert r_m.exit_code == 2, f"{profile}: {r_m.combined_output}"
        p_m = parse_json_output(r_m)
        assert_v01_json_schema(p_m, expect_ok=False, expected_count=1)
        assert_result_statuses(p_m, {"add_u32_mono": "refuted"}, exact_ids=True)

        r_s = run_cli(["verify", str(sat_mono), "--profile", profile, "--format", "json"])
        assert r_s.exit_code == 0, f"{profile}: {r_s.combined_output}"
        p_s = parse_json_output(r_s)
        assert_v01_json_schema(p_s, expect_ok=True, expected_count=1)
        assert_result_statuses(p_s, {"add_u32_sat": "proved"}, exact_ids=True)


def test_rust_i32_min_div_neg1_traps_in_both_debug_and_release_across_platforms(tmp_path: Path) -> None:
    unguarded = write_source(
        tmp_path,
        "div_unguarded.rs",
        """
        // @axiom
        // @requires b != 0
        // @ensures result == result
        pub fn div_i32(a: i32, b: i32) -> i32 {
            a / b
        }
        """,
    )
    guarded = write_source(
        tmp_path,
        "div_guarded.rs",
        """
        // @axiom
        // @requires b != 0 && !(a == -2147483648 && b == -1)
        // @ensures result == a / b
        pub fn div_i32_safe(a: i32, b: i32) -> i32 {
            a / b
        }
        """,
    )

    for profile in ("debug", "release"):
        for platform in ("linux-x86_64", "wasm32"):
            r_bad = run_cli(
                [
                    "verify",
                    str(unguarded),
                    "--profile",
                    profile,
                    "--platform",
                    platform,
                    "--format",
                    "json",
                ]
            )
            assert r_bad.exit_code == 2, f"({profile}, {platform}): {r_bad.combined_output}"
            p_bad = parse_json_output(r_bad)
            assert_v01_json_schema(p_bad, expect_ok=False, expected_count=1)
            assert_result_statuses(p_bad, {"div_i32": "refuted"}, exact_ids=True)

            r_ok = run_cli(
                [
                    "verify",
                    str(guarded),
                    "--profile",
                    profile,
                    "--platform",
                    platform,
                    "--format",
                    "json",
                ]
            )
            assert r_ok.exit_code == 0, f"({profile}, {platform}): {r_ok.combined_output}"
            p_ok = parse_json_output(r_ok)
            assert_v01_json_schema(p_ok, expect_ok=True, expected_count=1)
            assert_result_statuses(p_ok, {"div_i32_safe": "proved"}, exact_ids=True)


def test_rust_shift_ge_width_debug_panic_vs_release_masking(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "shift_u32.rs",
        """
        // @axiom
        // @requires x == 1 && s == 32
        // @ensures result == 1
        pub fn shl_u32(x: u32, s: u32) -> u32 {
            x << s
        }
        """,
    )

    r_dbg = run_cli(["verify", str(target), "--profile", "debug", "--format", "json"])
    assert r_dbg.exit_code == 2, r_dbg.combined_output
    p_dbg = parse_json_output(r_dbg)
    assert_v01_json_schema(p_dbg, expect_ok=False, expected_count=1)
    assert_result_statuses(p_dbg, {"shl_u32": "refuted"}, exact_ids=True)

    r_rel = run_cli(["verify", str(target), "--profile", "release", "--format", "json"])
    assert r_rel.exit_code == 0, r_rel.combined_output
    p_rel = parse_json_output(r_rel)
    assert_v01_json_schema(p_rel, expect_ok=True, expected_count=1)
    assert_result_statuses(p_rel, {"shl_u32": "proved"}, exact_ids=True)


def test_rust_usize_2x2_profile_x_platform_matrix(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "usize_2x2.rs",
        """
        // @axiom
        // @requires a <= 3000000000 && b <= 3000000000
        // @ensures result >= a
        pub fn alloc_len(a: usize, b: usize) -> usize {
            a + b
        }
        """,
    )
    expectations = [
        ("debug", "linux-x86_64", 0, "proved"),
        ("release", "linux-x86_64", 0, "proved"),
        ("debug", "wasm32", 2, "refuted"),
        ("release", "wasm32", 2, "refuted"),
    ]
    for profile, platform, expected_exit, expected_status in expectations:
        res = run_cli(
            [
                "verify",
                str(target),
                "--profile",
                profile,
                "--platform",
                platform,
                "--format",
                "json",
            ]
        )
        assert res.exit_code == expected_exit, f"({profile}, {platform}): {res.combined_output}"
        payload = parse_json_output(res)
        assert_v01_json_schema(payload, expect_ok=(expected_exit == 0), expected_count=1)
        assert_result_statuses(payload, {"alloc_len": expected_status}, exact_ids=True)
