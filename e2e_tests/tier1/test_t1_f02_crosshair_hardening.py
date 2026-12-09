"""Tier 1 — F2: CrossHair Timeout & Async Fail-Closed Hardening (5 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    run_cli_subprocess,
    write_source,
)


def test_t1_f02_finite_positive_timeout_proves_python_axiom(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "add_nonneg.py",
        """
        import icontract


        @icontract.require(lambda a, b: a >= 0 and b >= 0)
        @icontract.ensure(lambda a, result: result >= a)
        def add_nonneg(a: int, b: int) -> int:
            return a + b
        """,
    )
    res = run_cli(["verify", str(target), "--timeout", "5.0", "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"add_nonneg": "proved"}, exact_ids=True)


def test_t1_f02_small_timeout_clamps_per_path_timeout_cleanly(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "id_nonneg.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda result: result >= 0)
        def id_nonneg(x: int) -> int:
            return x
        """,
    )
    res = run_cli(["verify", str(target), "--timeout", "0.5", "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"id_nonneg": "proved"}, exact_ids=True)


def test_t1_f02_pep316_docstring_contract_proves_cleanly(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "pep316_double.py",
        '''
        def double_nonneg(x: int) -> int:
            """
            pre: x >= 0
            post: __return__ >= x
            """
            return x + x
        ''',
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=True, expected_count=1)
    assert results[0]["prover"] == "crosshair-z3"
    assert_result_statuses(payload, {"double_nonneg": "proved"}, exact_ids=True)


def test_t1_f02_private_helper_ignored_while_public_axiom_proves(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "with_helper.py",
        """
        import icontract


        def _helper(x: int) -> int:
            return x * 2


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda x, result: result >= x)
        def pub_ax(x: int) -> int:
            return _helper(x)
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"pub_ax": "proved"}, exact_ids=True)


def test_t1_f02_subprocess_under_warning_error_proves_with_zero_warnings(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "clean_warn.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda x, result: result == x + 1)
        def clean_inc(x: int) -> int:
            return x + 1
        """,
    )
    res = run_cli_subprocess(
        ["verify", str(target), "--format", "json"],
        python_args=("-W", "error"),
    )
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res, require_clean_stderr=True)
    assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"clean_inc": "proved"}, exact_ids=True)
