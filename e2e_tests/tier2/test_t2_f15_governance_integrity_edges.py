"""Tier 2 — F15: Governance & CLI Integrity Edge Cases (6 test functions)."""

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


def test_t2_f15_removed_guard_subcommand_rejected_with_exit_2() -> None:
    for args in (["guard"], ["guard", "axioms/"]):
        res = run_cli(args)
        assert res.exit_code == 2, f"{args}: {res.combined_output}"
        assert res.stderr.strip() != ""


@pytest.mark.parametrize(
    ("bad_args", "expected_token", "expect_unknown_option"),
    [
        (["--bogus-flag"], "--bogus-flag", True),
        (["--format", "xml"], "xml", False),
        (["--format", "sarif"], "sarif", False),
        (["--profile", "staging"], "staging", False),
    ],
)
def test_t2_f15_unknown_cli_options_and_invalid_choices_exit_2(
    tmp_path: Path,
    bad_args: list[str],
    expected_token: str,
    expect_unknown_option: bool,
) -> None:
    target = write_source(
        tmp_path,
        "ok.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 1
        int32_t ok_fn(int32_t x) { return x + 1; }
        """,
    )
    res = run_cli(["verify", str(target), *bad_args])
    assert res.exit_code == 2, res.combined_output
    assert res.stderr.strip() != ""
    stderr_l = res.stderr.lower()
    assert expected_token in stderr_l, res.stderr
    if expect_unknown_option:
        assert "no such option" in stderr_l, res.stderr
    else:
        assert "no such option" not in stderr_l, res.stderr


def test_t2_f15_missing_target_argument_exits_2() -> None:
    res = run_cli(["verify"])
    assert res.exit_code == 2, res.combined_output
    assert res.stderr.strip() != ""


def test_t2_f15_tampered_copy_introducing_conservation_leak_refuted(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "tampered_escrow.py",
        """
        import icontract


        @icontract.require(lambda buyer, seller, amount: buyer >= 0 and seller >= 0 and amount > 0 and amount <= buyer)
        @icontract.ensure(
            lambda buyer, seller, result: (
                result[0] >= 0 and result[1] >= 0 and result[0] + result[1] == buyer + seller
            )
        )
        def tampered_transfer(buyer: int, seller: int, amount: int) -> tuple[int, int]:
            return buyer - amount, seller + amount + 1
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"tampered_transfer": "refuted"}, exact_ids=True)


def test_t2_f15_weakened_vacuous_copy_of_axiom_blocked_exit_2(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "vacuous_escrow.py",
        """
        import icontract


        @icontract.require(lambda buyer_balance: buyer_balance < 0 and buyer_balance >= 0)
        @icontract.ensure(lambda result: result >= 0)
        def sabotaged_axiom(buyer_balance: int) -> int:
            return buyer_balance
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"sabotaged_axiom": "vacuous"}, exact_ids=True)


def test_t2_f15_json_stdout_purity_on_refuted_vacuous_unknown_and_empty(tmp_path: Path) -> None:
    cases: list[tuple[Path, int, dict[str, str]]] = [
        (
            write_source(
                tmp_path,
                "refuted.c",
                """
                #include <stdint.h>
                // @axiom
                // @requires x >= 0 && x <= 10
                // @ensures result > 20
                int32_t r_fn(int32_t x) { return x; }
                """,
            ),
            1,
            {"r_fn": "refuted"},
        ),
        (
            write_source(
                tmp_path,
                "vacuous.c",
                """
                #include <stdint.h>
                // @axiom
                // @requires x > 10 && x < 2
                // @ensures result == x
                int32_t v_fn(int32_t x) { return x; }
                """,
            ),
            1,
            {"v_fn": "vacuous"},
        ),
        (
            write_source(
                tmp_path,
                "unknown.c",
                """
                #include <stdint.h>
                // @axiom
                // @requires x >= 0
                int32_t u_fn(int32_t x) { return x; }
                """,
            ),
            1,
            {"u_fn": "unknown"},
        ),
        (
            write_source(
                tmp_path,
                "empty.c",
                """
                #include <stdint.h>
                int32_t plain(int32_t x) { return x; }
                """,
            ),
            0,
            {},
        ),
    ]
    for path, expected_count, expected_statuses in cases:
        res = run_cli_subprocess(["verify", str(path), "--format", "json"])
        assert res.exit_code == 2, f"{path.name}: {res.combined_output}"
        payload = parse_json_output(res, require_clean_stderr=True)
        assert_v01_json_schema(payload, expect_ok=False, expected_count=expected_count)
        if expected_count == 0:
            assert payload == {"ok": False, "results": []}
        else:
            assert_result_statuses(payload, expected_statuses, exact_ids=True)
