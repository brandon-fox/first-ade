"""Tier 2 — F2: CrossHair Timeout & Async Fail-Closed Edge Cases (6 test functions)."""

from __future__ import annotations

from pathlib import Path

import pytest

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    run_cli_subprocess,
    write_source,
)

CLEAN_PY = """
import icontract


@icontract.require(lambda x: x >= 0)
@icontract.ensure(lambda x, result: result == x + 1)
def inc(x: int) -> int:
    return x + 1
"""


def test_t2_f02_timeout_zero_rejected_with_exit_1(tmp_path: Path) -> None:
    target = write_source(tmp_path, "clean.py", CLEAN_PY)
    res = run_cli(["verify", str(target), "--timeout", "0", "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert res.stderr.strip() != ""


@pytest.mark.parametrize("timeout_flag", ["--timeout=-1", "--timeout=-0.001"])
def test_t2_f02_timeout_negative_values_rejected_with_exit_1(tmp_path: Path, timeout_flag: str) -> None:
    target = write_source(tmp_path, "clean.py", CLEAN_PY)
    res = run_cli(["verify", str(target), timeout_flag, "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert res.stderr.strip() != ""


def test_t2_f02_timeout_nan_rejected_with_exit_1(tmp_path: Path) -> None:
    target = write_source(tmp_path, "clean.py", CLEAN_PY)
    res = run_cli(["verify", str(target), "--timeout", "nan", "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert res.stderr.strip() != ""


@pytest.mark.parametrize("timeout_args", [["--timeout", "inf"], ["--timeout=-inf"]])
def test_t2_f02_timeout_pos_and_neg_inf_rejected_with_exit_1(tmp_path: Path, timeout_args: list[str]) -> None:
    target = write_source(tmp_path, "clean.py", CLEAN_PY)
    res = run_cli(["verify", str(target), *timeout_args, "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert res.stderr.strip() != ""


def test_t2_f02_async_def_axiom_fails_closed_with_zero_runtime_warning(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "async_ax.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda result: result >= 0)
        async def async_ax(x: int) -> int:
            return x + 1
        """,
    )
    res = run_cli_subprocess(
        ["verify", str(target), "--format", "json"],
        python_args=("-W", "error"),
    )
    assert res.exit_code == 2, res.combined_output
    assert "RuntimeWarning" not in res.stderr
    payload = parse_json_output(res, require_clean_stderr=True)
    assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"async_ax": "unknown"}, exact_ids=True)


def test_t2_f02_non_numeric_timeout_is_click_usage_error_exit_2(tmp_path: Path) -> None:
    target = write_source(tmp_path, "clean.py", CLEAN_PY)
    res = run_cli(["verify", str(target), "--timeout", "notanumber"])
    assert res.exit_code == 2, res.combined_output
    assert res.stderr.strip() != ""
