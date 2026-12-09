"""Tier 1 — F4: Polyglot Typed IR & Isolated 3-Stage Z3 Engine (6 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)

CLAMP32_C = """
#include <stdint.h>

// @axiom
// @requires lo <= hi
// @ensures result >= lo && result <= hi
int32_t clamp32(int32_t x, int32_t lo, int32_t hi) {
    int32_t v = x;
    if (v < lo) {
        v = lo;
    }
    if (v > hi) {
        v = hi;
    }
    return v;
}
"""


def test_t1_f04_three_stage_clean_proof_with_branching_and_locals(tmp_path: Path) -> None:
    target = write_source(tmp_path, "clamp32.c", CLAMP32_C)
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"clamp32": "proved"}, exact_ids=True)


def test_t1_f04_stage1_vacuous_precondition_fails_closed(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "vacuous.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires x > 10 && x < 5
        // @ensures result == x
        int32_t vacuous_fn(int32_t x) {
            return x;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"vacuous_fn": "vacuous"}, exact_ids=True)
    assert len(results[0]["message"].strip()) > 0


def test_t1_f04_stage2_reachable_trap_refuted_before_postcondition(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "trap_div.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires a >= 0 && b >= 0
        // @ensures result == result
        int32_t div_unchecked(int32_t a, int32_t b) {
            return a / b;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    matched = assert_result_statuses(payload, {"div_unchecked": "refuted"}, exact_ids=True)
    assert "0" in matched["div_unchecked"]["counterexample"]


def test_t1_f04_stage3_violated_postcondition_returns_concrete_counterexample(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "post_fail.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result > 50
        int32_t identity_small(int32_t x) {
            return x;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"identity_small": "refuted"}, exact_ids=True)


def test_t1_f04_sufficient_rlimit_proves_deterministically(tmp_path: Path) -> None:
    target = write_source(tmp_path, "clamp_rlimit.c", CLAMP32_C)
    res1 = run_cli(["verify", str(target), "--rlimit", "1000000", "--format", "json"])
    res2 = run_cli(["verify", str(target), "--rlimit", "1000000", "--format", "json"])
    assert res1.exit_code == 0, res1.combined_output
    assert res2.exit_code == 0, res2.combined_output
    p1 = parse_json_output(res1)
    p2 = parse_json_output(res2)
    r1 = assert_v01_json_schema(p1, expect_ok=True, expected_count=1)
    r2 = assert_v01_json_schema(p2, expect_ok=True, expected_count=1)
    assert_result_statuses(p1, {"clamp32": "proved"}, exact_ids=True)
    assert_result_statuses(p2, {"clamp32": "proved"}, exact_ids=True)
    assert [(r["axiom_id"], r["status"]) for r in r1] == [(r["axiom_id"], r["status"]) for r in r2]


def test_t1_f04_context_isolation_after_python_crosshair_and_refutation(tmp_path: Path) -> None:
    py_clean = write_source(
        tmp_path,
        "clean.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda x, result: result == x + 1)
        def py_ok(x: int) -> int:
            return x + 1
        """,
    )
    c_clean = write_source(tmp_path, "clean.c", CLAMP32_C)
    c_bad = write_source(
        tmp_path,
        "bad.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result > 20
        int32_t bad_c(int32_t x) {
            return x;
        }
        """,
    )

    r_py = run_cli(["verify", str(py_clean), "--format", "json"])
    assert r_py.exit_code == 0, r_py.combined_output
    p_py = parse_json_output(r_py)
    assert_v01_json_schema(p_py, exact_v01_keys=True, expect_ok=True, expected_count=1)
    assert_result_statuses(p_py, {"py_ok": "proved"}, exact_ids=True)

    r_bad = run_cli(["verify", str(c_bad), "--format", "json"])
    assert r_bad.exit_code == 2, r_bad.combined_output
    p_bad = parse_json_output(r_bad)
    assert_v01_json_schema(p_bad, expect_ok=False, expected_count=1)
    assert_result_statuses(p_bad, {"bad_c": "refuted"}, exact_ids=True)

    r_clean = run_cli(["verify", str(c_clean), "--format", "json"])
    assert r_clean.exit_code == 0, r_clean.combined_output
    p_clean = parse_json_output(r_clean)
    assert_v01_json_schema(p_clean, expect_ok=True, expected_count=1)
    assert_result_statuses(p_clean, {"clamp32": "proved"}, exact_ids=True)
