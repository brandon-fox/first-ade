"""Tier 1 — F14: Prover/CLI Fail-Closed Regression & Contract Parity (5 tests)."""

from __future__ import annotations

import time
from pathlib import Path

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    run_cli_subprocess,
    write_source,
)


def test_t1_f14_multi_axiom_file_reports_all_four_verdicts_without_short_circuit(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "all4.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        int32_t ax_proved(int32_t x) {
            return x + 1;
        }

        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result > 200
        int32_t ax_refuted(int32_t x) {
            return x;
        }

        // @axiom
        // @requires x > 10 && x < 5
        // @ensures result == x
        int32_t ax_vacuous(int32_t x) {
            return x;
        }

        // @axiom
        // @requires n >= 0
        // @ensures result == 0
        int32_t ax_unknown(int32_t n) {
            while (n > 0) {
                n = n - 1;
            }
            return n;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, expect_ok=False, expected_count=4)
    assert {r["status"] for r in results} == {"proved", "refuted", "vacuous", "unknown"}
    assert_result_statuses(
        payload,
        {
            "ax_proved": "proved",
            "ax_refuted": "refuted",
            "ax_vacuous": "vacuous",
            "ax_unknown": "unknown",
        },
        exact_ids=True,
    )


def test_t1_f14_nested_subdirectory_discovery_is_sorted_and_deterministic(tmp_path: Path) -> None:
    tree = tmp_path / "tree"
    write_source(
        tree,
        "z_dir/b.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 1
        int32_t ax_b(int32_t x) { return x + 1; }
        """,
    )
    write_source(
        tree,
        "a_dir/a.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 1
        int32_t ax_a(int32_t x) { return x + 1; }
        """,
    )
    write_source(
        tree,
        "a_dir/sub/c.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 1
        int32_t ax_c(int32_t x) { return x + 1; }
        """,
    )

    r1 = run_cli(["verify", str(tree), "--format", "json"])
    r2 = run_cli(["verify", str(tree), "--format", "json"])
    assert r1.exit_code == 0, r1.combined_output
    assert r2.exit_code == 0, r2.combined_output
    rows1 = assert_v01_json_schema(parse_json_output(r1), expect_ok=True, expected_count=3)
    rows2 = assert_v01_json_schema(parse_json_output(r2), expect_ok=True, expected_count=3)
    ids1 = [r["axiom_id"] for r in rows1]
    ids2 = [r["axiom_id"] for r in rows2]
    assert ids1 == ["ax_a", "ax_c", "ax_b"]
    assert ids1 == ids2


def test_t1_f14_multi_postcondition_requires_all_ensures_to_hold(tmp_path: Path) -> None:
    both_ok = write_source(
        tmp_path,
        "BothOk.java",
        """
        public class BothOk {
            // @axiom
            // @requires a >= 0 && a <= 1000 && b >= 0 && b <= 1000
            // @ensures result >= a
            // @ensures result >= b
            public static int sumBoth(int a, int b) {
                return a + b;
            }
        }
        """,
    )
    one_bad = write_source(
        tmp_path,
        "OneBad.java",
        """
        public class OneBad {
            // @axiom
            // @requires a >= 0 && a <= 1000 && b >= 0 && b <= 1000
            // @ensures result >= a
            // @ensures result >= b
            public static int onlyFirst(int a, int b) {
                return a;
            }
        }
        """,
    )

    r_ok = run_cli(["verify", str(both_ok), "--format", "json"])
    assert r_ok.exit_code == 0, r_ok.combined_output
    p_ok = parse_json_output(r_ok)
    assert_v01_json_schema(p_ok, expect_ok=True, expected_count=1)
    assert_result_statuses(p_ok, {"sumBoth": "proved"})

    r_bad = run_cli(["verify", str(one_bad), "--format", "json"])
    assert r_bad.exit_code == 2, r_bad.combined_output
    p_bad = parse_json_output(r_bad)
    assert_v01_json_schema(p_bad, expect_ok=False, expected_count=1)
    assert_result_statuses(p_bad, {"onlyFirst": "refuted"})


def test_t1_f14_json_stdout_is_pure_and_parseable_for_all_outcomes(tmp_path: Path) -> None:
    proved_f = write_source(
        tmp_path,
        "proved.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 1
        int32_t ok_fn(int32_t x) { return x + 1; }
        """,
    )
    refuted_f = write_source(
        tmp_path,
        "refuted.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result > 20
        int32_t bad_fn(int32_t x) { return x; }
        """,
    )
    empty_f = write_source(
        tmp_path,
        "empty.c",
        """
        #include <stdint.h>
        int32_t helper_fn(int32_t x) { return x; }
        """,
    )

    for path, expected_exit, expected_ok, expected_count, expected_statuses in [
        (proved_f, 0, True, 1, {"ok_fn": "proved"}),
        (refuted_f, 2, False, 1, {"bad_fn": "refuted"}),
        (empty_f, 2, False, 0, {}),
    ]:
        res = run_cli_subprocess(["verify", str(path), "--format", "json"])
        assert res.exit_code == expected_exit, f"{path.name}: {res.combined_output}"
        payload = parse_json_output(res, require_clean_stderr=True)
        assert_v01_json_schema(payload, expect_ok=expected_ok, expected_count=expected_count)
        if expected_count == 0:
            assert payload == {"ok": False, "results": []}
        else:
            assert_result_statuses(payload, expected_statuses, exact_ids=True)


def test_t1_f14_polyglot_z3_batch_completes_within_fast_budget(tmp_path: Path) -> None:
    batch = tmp_path / "batch"
    write_source(
        batch,
        "a.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        int32_t f_c(int32_t x) { return x + 1; }
        """,
    )
    write_source(
        batch,
        "BatchJava.java",
        """
        public class BatchJava {
            // @axiom
            // @requires x >= 0 && x <= 100
            // @ensures result == x + 1
            public static int fJava(int x) { return x + 1; }
        }
        """,
    )
    write_source(
        batch,
        "b.go",
        """
        package batch
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        func FGo(x int32) int32 { return x + 1 }
        """,
    )
    write_source(
        batch,
        "c.rs",
        """
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        pub fn f_rs(x: i32) -> i32 { x + 1 }
        """,
    )
    write_source(
        batch,
        "d.smt2",
        """
        ; @axiom f_smt
        (declare-const x Int)
        (assert (>= x 0))
        ; @goal
        (assert (not (>= (+ x 1) 1)))
        """,
    )

    t0 = time.monotonic()
    res = run_cli(["verify", str(batch), "--format", "json"])
    elapsed = time.monotonic() - t0
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=5)
    assert_result_statuses(
        payload,
        {
            "f_c": "proved",
            "fJava": "proved",
            "FGo": "proved",
            "f_rs": "proved",
            "f_smt": "proved",
        },
    )
    assert elapsed < 5.0, f"Polyglot 5-file batch exceeded 5.0s budget: {elapsed:.2f}s"
