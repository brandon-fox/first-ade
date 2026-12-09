"""Tier 2 — F14: Prover/CLI Fail-Closed Regression Edge Cases (6 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_bytes,
    write_source,
)


def test_t2_f14_python_uncontracted_public_function_returns_unknown_exit_2(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "uncontracted.py",
        """
        def uncontracted(x: int) -> int:
            return x + 1
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"uncontracted": "unknown"}, exact_ids=True)


def test_t2_f14_python_postcondition_runtime_error_refuted_exit_2(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "post_err.py",
        """
        import icontract


        @icontract.ensure(lambda x, result: result // x == 1)
        def post_div_zero(x: int) -> int:
            return x
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"post_div_zero": "refuted"}, exact_ids=True)


def test_t2_f14_python_nondeterministic_io_and_sha256_unknown_exit_2(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "nondet.py",
        """
        import hashlib
        import time

        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda result: result >= 0)
        def clock_dependent(x: int) -> int:
            return x + int(time.time())


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda result: result != "")
        def sha256_digest(x: int) -> str:
            return hashlib.sha256(str(x).encode("utf-8")).hexdigest()
        """,
    )
    res = run_cli(["verify", str(target), "--timeout", "1.0", "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=False, expected_count=2)
    assert_result_statuses(
        payload,
        {"clock_dependent": "unknown", "sha256_digest": "unknown"},
        exact_ids=True,
    )


def test_t2_f14_python_chained_contradictory_requires_vacuous_exit_2(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "vac.py",
        """
        import icontract


        @icontract.require(lambda x: x > 5)
        @icontract.require(lambda x: x < 3)
        @icontract.ensure(lambda result: result >= 0)
        def chained_vacuous(x: int) -> int:
            return x
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=False, expected_count=1)
    assert_result_statuses(payload, {"chained_vacuous": "vacuous"}, exact_ids=True)


def test_t2_f14_python_zero_byte_and_comment_only_exit_2_empty(tmp_path: Path) -> None:
    zero_file = write_bytes(tmp_path, "zero.py", b"")
    comment_file = write_source(tmp_path, "comment.py", "# only a comment\n")

    for target in (zero_file, comment_file):
        res = run_cli(["verify", str(target), "--format", "json"])
        assert res.exit_code == 2, f"{target.name}: {res.combined_output}"
        payload = parse_json_output(res)
        assert payload == {"ok": False, "results": []}
        assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=False, expected_count=0)


def test_t2_f14_mixed_language_directory_one_bad_among_five_good_fails_closed(tmp_path: Path) -> None:
    poly_mix = tmp_path / "poly_mix"
    write_source(
        poly_mix,
        "a_py.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda x, result: result == x + 1)
        def g_py(x: int) -> int:
            return x + 1
        """,
    )
    write_source(
        poly_mix,
        "GoodJava.java",
        """
        public class GoodJava {
            // @axiom
            // @requires x >= 0 && x <= 100
            // @ensures result == x + 1
            public static int gJava(int x) { return x + 1; }
        }
        """,
    )
    write_source(
        poly_mix,
        "b_go.go",
        """
        package mix
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        func GGo(x int32) int32 { return x + 1 }
        """,
    )
    write_source(
        poly_mix,
        "c_rs.rs",
        """
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        pub fn g_rs(x: i32) -> i32 { x + 1 }
        """,
    )
    write_source(
        poly_mix,
        "d_smt.smt2",
        """
        ; @axiom g_smt
        (declare-const x Int)
        (assert (>= x 0))
        ; @goal
        (assert (not (>= (+ x 1) 1)))
        """,
    )
    write_source(
        poly_mix,
        "e_bad.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result > 500
        int32_t bad_c(int32_t x) { return x; }
        """,
    )

    res = run_cli(["verify", str(poly_mix), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, expect_ok=False, expected_count=6)
    statuses = [r["status"] for r in results]
    assert statuses.count("proved") == 5
    assert statuses.count("refuted") == 1
    assert_result_statuses(payload, {"bad_c": "refuted"})
