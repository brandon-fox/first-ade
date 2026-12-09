"""Tier 1 — F15: Governance & CLI Integrity Verification (5 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    REPO_ROOT,
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    run_cli_subprocess,
    write_source,
)

EXPECTED_ESCROW_AXIOMS = {
    "axiom_hold_conservation": "proved",
    "axiom_refund_conservation_and_finality": "proved",
    "axiom_rejected_op_preserves_state": "proved",
    "axiom_release_conservation_and_finality": "proved",
    "axiom_transfer_conservation": "proved",
}


def test_t1_f15_protected_axioms_directory_verifies_5_of_5_proved() -> None:
    axioms_dir = REPO_ROOT / "axioms"
    res = run_cli(["verify", str(axioms_dir), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=True, expected_count=5)
    assert all(row["prover"] == "crosshair-z3" for row in results)
    assert_result_statuses(payload, EXPECTED_ESCROW_AXIOMS, exact_ids=True)


def test_t1_f15_root_help_exposes_strictly_verify_and_omits_guard() -> None:
    for flag in ("--help", "-h"):
        res = run_cli([flag])
        assert res.exit_code == 0, res.combined_output
        assert "verify" in res.stdout
        assert "guard" not in res.stdout.lower()


def test_t1_f15_verify_help_documents_all_contracted_flags() -> None:
    res = run_cli(["verify", "--help"])
    assert res.exit_code == 0, res.combined_output
    for flag in ("--timeout", "--format", "--platform", "--profile", "--rlimit", "--native-check"):
        assert flag in res.stdout, f"Missing documented CLI option {flag!r} in `verify --help`"


def test_t1_f15_clean_copy_of_escrow_axiom_proves_via_subprocess(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "escrow_copy.py",
        """
        import icontract


        @icontract.require(lambda buyer, seller, amount: buyer >= 0 and seller >= 0 and amount >= 0)
        @icontract.ensure(
            lambda buyer, seller, result: (
                result[0] >= 0 and result[1] >= 0 and result[0] + result[1] == buyer + seller
            )
        )
        def axiom_transfer_copy(buyer: int, seller: int, amount: int) -> tuple[int, int]:
            if amount == 0 or amount > buyer:
                return buyer, seller
            return buyer - amount, seller + amount
        """,
    )
    res = run_cli_subprocess(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res, require_clean_stderr=True)
    assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"axiom_transfer_copy": "proved"}, exact_ids=True)


def test_t1_f15_clean_execution_produces_zero_python_warnings_across_backends(tmp_path: Path) -> None:
    write_source(
        tmp_path,
        "a_py.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda x, result: result == x + 1)
        def warn_py(x: int) -> int:
            return x + 1
        """,
    )
    write_source(
        tmp_path,
        "b_c.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        int32_t warn_c(int32_t x) { return x + 1; }
        """,
    )
    write_source(
        tmp_path,
        "c_smt.smt2",
        """
        ; @axiom warn_smt
        (declare-const x Int)
        (assert (>= x 0))
        ; @goal
        (assert (not (>= (+ x 1) 1)))
        """,
    )

    res = run_cli_subprocess(
        ["verify", str(tmp_path), "--format", "json"],
        python_args=("-W", "error"),
    )
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res, require_clean_stderr=True)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=3)
    assert_result_statuses(
        payload,
        {"warn_py": "proved", "warn_c": "proved", "warn_smt": "proved"},
        exact_ids=True,
    )
