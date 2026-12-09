"""Tier 1 — F1: Prover Ports & Additive Metadata Schema (6 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    V01_REQUIRED_KEYS,
    assert_platform_matrix,
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    run_cli_subprocess,
    write_source,
)


def test_t1_f01_default_python_json_preserves_exact_v01_six_keys(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "inc_nonneg.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda x, result: result == x + 1)
        def inc_nonneg(x: int) -> int:
            return x + 1
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=True, expected_count=1)
    row = results[0]
    assert set(row.keys()) == V01_REQUIRED_KEYS
    assert row["axiom_id"] == "inc_nonneg"
    assert row["prover"] == "crosshair-z3"
    assert row["status"] == "proved"
    assert row["counterexample"] is None
    assert row["elapsed_ms"] >= 0


def test_t1_f01_empty_python_json_exact_v01_payload(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "private_only.py",
        """
        def _private(x: int) -> int:
            return x
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert payload == {"ok": False, "results": []}
    assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=False, expected_count=0)


def test_t1_f01_polyglot_json_emits_additive_metadata_fields(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "Adder.java",
        """
        public class Adder {
            // @axiom
            // @requires a >= 0 && a <= 1000 && b >= 0 && b <= 1000
            // @ensures result == a + b
            public static int addSmall(int a, int b) {
                return a + b;
            }
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    row = results[0]
    assert_result_statuses(payload, {"addSmall": "proved"})
    assert row.get("language") == "java"
    assert row.get("platform") == "jvm"
    assert "source_file" in row and "Adder.java" in row["source_file"]


def test_t1_f01_multiplatform_matrix_emits_qualified_axiom_id_and_platform(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "inc32.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        int32_t inc32(int32_t x) {
            return x + 1;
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
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=2)
    assert_platform_matrix(
        payload,
        "inc32",
        {"linux-x86_64": "proved", "windows-x86_64": "proved"},
        expected_language="c",
        check_order=True,
    )


def test_t1_f01_terminal_format_reports_proved_summary(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "inc32_term.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        int32_t inc32(int32_t x) {
            return x + 1;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "terminal"])
    assert res.exit_code == 0, res.combined_output
    assert "PROVED" in res.stdout
    assert "inc32" in res.stdout
    assert res.stderr == ""


def test_t1_f01_module_cli_entrypoint_matches_console_contract(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "inc_subproc.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda x, result: result == x + 1)
        def inc_nonneg(x: int) -> int:
            return x + 1
        """,
    )
    res = run_cli_subprocess(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res, require_clean_stderr=True)
    results = assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=True, expected_count=1)
    assert results[0]["axiom_id"] == "inc_nonneg"
    assert results[0]["status"] == "proved"
