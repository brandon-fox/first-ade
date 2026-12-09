"""Tier 2 — F1: Ports & Additive Metadata Edge Cases (6 tests)."""

from __future__ import annotations

import math
from pathlib import Path

from e2e_tests.conftest import (
    V01_REQUIRED_KEYS,
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)


def test_t2_f01_single_refuted_among_proved_fails_closed(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "one_refuted.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 1
        int32_t ok_one(int32_t x) { return x + 1; }

        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 2
        int32_t ok_two(int32_t x) { return x + 2; }

        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result > 20
        int32_t bad_one(int32_t x) { return x; }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=3)
    assert_result_statuses(
        payload,
        {"ok_one": "proved", "ok_two": "proved", "bad_one": "refuted"},
        exact_ids=True,
    )


def test_t2_f01_single_unknown_among_proved_fails_closed(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "one_unknown.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 1
        int32_t ok_one(int32_t x) { return x + 1; }

        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 2
        int32_t ok_two(int32_t x) { return x + 2; }

        // @axiom
        // @requires x >= 0
        int32_t missing_ensures(int32_t x) { return x; }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=3)
    assert_result_statuses(
        payload,
        {"ok_one": "proved", "ok_two": "proved", "missing_ensures": "unknown"},
        exact_ids=True,
    )


def test_t2_f01_single_vacuous_among_proved_fails_closed(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "one_vacuous.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 1
        int32_t ok_one(int32_t x) { return x + 1; }

        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 2
        int32_t ok_two(int32_t x) { return x + 2; }

        // @axiom
        // @requires x > 5 && x < 2
        // @ensures result == x
        int32_t vac_one(int32_t x) { return x; }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=3)
    assert_result_statuses(
        payload,
        {"ok_one": "proved", "ok_two": "proved", "vac_one": "vacuous"},
        exact_ids=True,
    )


def test_t2_f01_default_python_never_leaks_null_optional_keys_on_failure(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "refuted_py.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda result: result > 10)
        def bad_py(x: int) -> int:
            return x
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=False, expected_count=1)
    assert set(results[0].keys()) == V01_REQUIRED_KEYS
    assert_result_statuses(payload, {"bad_py": "refuted"}, exact_ids=True)


def test_t2_f01_empty_target_terminal_prints_empty_to_stderr_and_json_exact(tmp_path: Path) -> None:
    empty_dir = tmp_path / "empty_dir"
    empty_dir.mkdir()

    res_term = run_cli(["verify", str(empty_dir), "--format", "terminal"])
    assert res_term.exit_code == 2, res_term.combined_output
    assert "EMPTY" in res_term.stderr
    assert res_term.stdout == ""

    res_json = run_cli(["verify", str(empty_dir), "--format", "json"])
    assert res_json.exit_code == 2, res_json.combined_output
    payload = parse_json_output(res_json)
    assert payload == {"ok": False, "results": []}
    assert_v01_json_schema(payload, exact_v01_keys=True, expect_ok=False, expected_count=0)


def test_t2_f01_elapsed_ms_finite_nonnegative_across_all_verdicts(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "all_verdicts_timing.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 1
        int32_t v_proved(int32_t x) { return x + 1; }

        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result > 50
        int32_t v_refuted(int32_t x) { return x; }

        // @axiom
        // @requires x > 10 && x < 2
        // @ensures result == x
        int32_t v_vacuous(int32_t x) { return x; }

        // @axiom
        // @requires x >= 0
        int32_t v_unknown(int32_t x) { return x; }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    results = assert_v01_json_schema(payload, expect_ok=False, expected_count=4)
    assert_result_statuses(
        payload,
        {
            "v_proved": "proved",
            "v_refuted": "refuted",
            "v_vacuous": "vacuous",
            "v_unknown": "unknown",
        },
        exact_ids=True,
    )
    for row in results:
        elapsed = row["elapsed_ms"]
        assert isinstance(elapsed, (int, float)) and not isinstance(elapsed, bool)
        assert math.isfinite(elapsed) and elapsed >= 0.0
