"""Tier 1 — F5: Native SMT-LIB2 Prover (6 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)


def test_t1_f05_smt2_single_int_axiom_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "positive_inc.smt2",
        """
        ; @axiom positive_inc
        (declare-const x Int)
        (assert (> x 0))
        ; @goal
        (assert (not (> (+ x 1) 0)))
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    row = results[0]
    assert row["axiom_id"] == "positive_inc"
    assert row["prover"] == "smtlib2-z3"
    assert row["status"] == "proved"
    assert row["counterexample"] is None


def test_t1_f05_smt2_violated_goal_refuted_with_model(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "bad_bound.smt2",
        """
        ; @axiom bad_lower_bound
        (declare-const x Int)
        (assert (>= x 0))
        ; @goal
        (assert (not (> x 10)))
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert results[0]["prover"] == "smtlib2-z3"
    matched = assert_result_statuses(payload, {"bad_lower_bound": "refuted"}, exact_ids=True)
    assert "x" in matched["bad_lower_bound"]["counterexample"]


def test_t1_f05_smt2_contradictory_assumptions_vacuous(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "vacuous.smt2",
        """
        ; @axiom impossible_range
        (declare-const x Int)
        (assert (> x 10))
        (assert (< x 5))
        ; @goal
        (assert (not (= x 0)))
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"impossible_range": "vacuous"}, exact_ids=True)


def test_t1_f05_smt2_multiple_sections_verified_in_order(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "multi.smt2",
        """
        ; @axiom sec_one
        (declare-const a Int)
        (assert (>= a 0))
        ; @goal
        (assert (not (>= (+ a 1) 1)))

        ; @axiom sec_two
        (declare-const b Int)
        (assert (>= b 5))
        ; @goal
        (assert (not (> b 0)))

        ; @axiom sec_three
        (declare-const c Int)
        (assert (and (>= c 0) (<= c 10)))
        ; @goal
        (assert (not (<= c 20)))
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, expect_ok=True, expected_count=3)
    assert [r["axiom_id"] for r in results] == ["sec_one", "sec_two", "sec_three"]
    assert all(r["status"] == "proved" for r in results)


def test_t1_f05_smt2_bitvec32_conservation_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "bv32_conservation.smt2",
        """
        ; @axiom bv32_transfer_conservation
        (declare-const buyer (_ BitVec 32))
        (declare-const seller (_ BitVec 32))
        (declare-const amt (_ BitVec 32))
        (assert (bvuge buyer amt))
        (assert (bvule (bvadd seller amt) #x7fffffff))
        (assert (bvule buyer #x7fffffff))
        (assert (bvule seller #x7fffffff))
        ; @goal
        (assert (not (= (bvadd (bvsub buyer amt) (bvadd seller amt)) (bvadd buyer seller))))
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"bv32_transfer_conservation": "proved"}, exact_ids=True)


def test_t1_f05_smt2_fp64_nan_reflexivity_property_proved(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "fp64_nan.smt2",
        """
        ; @axiom fp64_nan_not_eq
        (declare-const x Float64)
        (assert (fp.isNaN x))
        ; @goal
        (assert (fp.eq x x))
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"fp64_nan_not_eq": "proved"}, exact_ids=True)
