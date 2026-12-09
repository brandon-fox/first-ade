"""Tier 2 — F5: SMT-LIB2 Prover Edge Cases (6 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_not_extension_rejection,
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_bytes,
    write_source,
)


def test_t2_f05_smt2_empty_and_comment_only_files_exit_2_empty(tmp_path: Path) -> None:
    empty_file = write_bytes(tmp_path, "empty.smt2", b"")
    comment_file = write_source(tmp_path, "comments.smt2", "; just a comment\n; nothing declared\n")

    for target in (empty_file, comment_file):
        res = run_cli(["verify", str(target), "--format", "json"])
        assert res.exit_code == 2, f"{target.name}: {res.combined_output}"
        payload = parse_json_output(res)
        assert payload == {"ok": False, "results": []}
        assert_v01_json_schema(payload, expect_ok=False, expected_count=0)


def test_t2_f05_smt2_missing_goal_section_fails_closed_exit_2(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "no_goal.smt2",
        """
        ; @axiom no_goal
        (declare-const x Int)
        (assert (> x 0))
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, expect_ok=False)
    assert len(results) <= 1
    if results:
        assert results[0]["axiom_id"] == "no_goal"
        assert results[0]["status"] == "unknown"


def test_t2_f05_smt2_syntax_error_exits_1(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "bad_syntax.smt2",
        """
        ; @axiom bad
        (declare-const x Int
        ; @goal
        (assert (not (> x 0)))
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert_not_extension_rejection(res, context=target.name)


def test_t2_f05_smt2_undeclared_symbol_exits_1(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "undeclared.smt2",
        """
        ; @axiom undeclared_sym
        (assert (> y 0))
        ; @goal
        (assert (not (> y 0)))
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert_not_extension_rejection(res, context=target.name)


def test_t2_f05_smt2_rlimit_1_returns_unknown_exit_2(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "hard.smt2",
        """
        ; @axiom fp64_assoc_rlimit
        (declare-const a Float64)
        (declare-const b Float64)
        (declare-const c Float64)
        (assert (not (fp.isNaN a)))
        (assert (not (fp.isNaN b)))
        (assert (not (fp.isNaN c)))
        (assert (not (fp.isInfinite a)))
        (assert (not (fp.isInfinite b)))
        (assert (not (fp.isInfinite c)))
        ; @goal
        (assert (not (fp.eq (fp.add RNE (fp.add RNE a b) c) (fp.add RNE a (fp.add RNE b c)))))
        """,
    )
    res = run_cli(["verify", str(target), "--rlimit", "1", "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"fp64_assoc_rlimit": "unknown"}, exact_ids=True)


def test_t2_f05_smt2_mixed_proved_refuted_vacuous_reports_all(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "mixed.smt2",
        """
        ; @axiom ok_ax
        (declare-const x Int)
        (assert (> x 0))
        ; @goal
        (assert (not (> (+ x 1) 0)))

        ; @axiom bad_ax
        (declare-const y Int)
        (assert (>= y 0))
        ; @goal
        (assert (not (> y 100)))

        ; @axiom vac_ax
        (declare-const z Int)
        (assert (> z 10))
        (assert (< z 2))
        ; @goal
        (assert (not (= z 0)))
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, expect_ok=False, expected_count=3)
    assert [r["status"] for r in results] == ["proved", "refuted", "vacuous"]
    assert_result_statuses(
        payload,
        {"ok_ax": "proved", "bad_ax": "refuted", "vac_ax": "vacuous"},
        exact_ids=True,
    )
