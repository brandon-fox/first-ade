"""Tier 2 — F3: Platform Matrix Edge Cases (6 test functions)."""

from __future__ import annotations

from pathlib import Path

import pytest

from e2e_tests.conftest import (
    assert_platform_matrix,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)

PORTABLE_C = """
#include <stdint.h>

// @axiom
// @requires x >= 0 && x <= 100
// @ensures result == x + 1
int32_t inc_p(int32_t x) {
    return x + 1;
}
"""


def test_t2_f03_unknown_single_platform_exits_1(tmp_path: Path) -> None:
    target = write_source(tmp_path, "ok.c", PORTABLE_C)
    res = run_cli(["verify", str(target), "--platform", "plan9-riscv", "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert res.stderr.strip() != ""
    assert "plan9-riscv" in res.stderr or "platform" in res.stderr.lower()


def test_t2_f03_unknown_platform_inside_csv_exits_1(tmp_path: Path) -> None:
    target = write_source(tmp_path, "ok.c", PORTABLE_C)
    res = run_cli(["verify", str(target), "--platform", "linux-x86_64,bogus-os", "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert res.stderr.strip() != ""


@pytest.mark.parametrize("bad_spec", ["", "linux-x86_64,"])
def test_t2_f03_empty_and_malformed_csv_platform_exits_1(tmp_path: Path, bad_spec: str) -> None:
    target = write_source(tmp_path, "ok.c", PORTABLE_C)
    res = run_cli(["verify", str(target), "--platform", bad_spec, "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert res.stderr.strip() != ""


def test_t2_f03_duplicate_platforms_deduplicated_preserving_order(tmp_path: Path) -> None:
    target = write_source(tmp_path, "dedup.c", PORTABLE_C)
    res = run_cli(
        [
            "verify",
            str(target),
            "--platform",
            "wasm32,linux-x86_64,wasm32",
            "--platform",
            "linux-x86_64",
            "--format",
            "json",
        ]
    )
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=2)
    assert_platform_matrix(
        payload,
        "inc_p",
        {"wasm32": "proved", "linux-x86_64": "proved"},
        expected_language="c",
        check_order=True,
    )


def test_t2_f03_canonical_and_alias_deduplicated_to_single_s390x(tmp_path: Path) -> None:
    target = write_source(tmp_path, "alias_dedup.c", PORTABLE_C)
    res = run_cli(["verify", str(target), "--platform", "s390x,s390x-be", "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert results[0].get("platform") == "s390x"
    assert results[0]["status"] == "proved"


def test_t2_f03_platform_all_fails_closed_if_single_platform_refutes(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "y2038.c",
        """
        #include <time.h>

        // @axiom
        // @requires now >= 0 && now <= 2147483647 && ttl == 1
        // @ensures result > now
        time_t tick(time_t now, time_t ttl) {
            return now + ttl;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--platform", "all", "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, expect_ok=False, expected_count=10)
    by_plat = {row["platform"]: row for row in results}
    assert by_plat["embedded-arm32"]["status"] == "refuted"
    assert by_plat["mips-be"]["status"] == "refuted"
    assert by_plat["linux-x86_64"]["status"] == "proved"
