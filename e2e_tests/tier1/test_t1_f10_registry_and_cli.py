"""Tier 1 — F10: Prover Registry, Mixed-Directory Discovery & CLI Extensions (6 tests)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_platform_matrix,
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)

CLEAN_C = """
#include <stdint.h>

// @axiom
// @requires x >= 0 && x <= 100
// @ensures result == x + 1
int32_t inc_c(int32_t x) {
    return x + 1;
}
"""


def test_t1_f10_registry_dispatches_all_supported_extensions(tmp_path: Path) -> None:
    cases: list[tuple[Path, str, bool, bool]] = [
        (
            write_source(
                tmp_path,
                "s_py.py",
                """
                import icontract


                @icontract.require(lambda x: x >= 0)
                @icontract.ensure(lambda x, result: result == x + 1)
                def inc_py(x: int) -> int:
                    return x + 1
                """,
            ),
            "inc_py",
            True,
            True,
        ),
        (
            write_source(
                tmp_path,
                "SampleJava.java",
                """
                public class SampleJava {
                    // @axiom
                    // @requires x >= 0 && x <= 100
                    // @ensures result == x + 1
                    public static int incJava(int x) {
                        return x + 1;
                    }
                }
                """,
            ),
            "incJava",
            False,
            False,
        ),
        (
            write_source(
                tmp_path,
                "s_ts.ts",
                """
                // @axiom
                // @mode safeint
                // @requires x >= 0 && x <= 100
                // @ensures result == x + 1
                export function incTs(x: number): number {
                    return x + 1;
                }
                """,
            ),
            "incTs",
            True,
            False,
        ),
        (
            write_source(
                tmp_path,
                "s_js.js",
                """
                // @axiom
                // @mode safeint
                // @param x: number
                // @requires x >= 0 && x <= 100
                // @ensures result == x + 1
                function incJs(x) {
                    return x + 1;
                }
                """,
            ),
            "incJs",
            True,
            False,
        ),
        (
            write_source(
                tmp_path,
                "s_go.go",
                """
                package sample

                // @axiom
                // @requires x >= 0 && x <= 100
                // @ensures result == x + 1
                func IncGo(x int32) int32 {
                    return x + 1
                }
                """,
            ),
            "IncGo",
            True,
            False,
        ),
        (
            write_source(
                tmp_path,
                "s_rs.rs",
                """
                // @axiom
                // @requires x >= 0 && x <= 100
                // @ensures result == x + 1
                pub fn inc_rs(x: i32) -> i32 {
                    x + 1
                }
                """,
            ),
            "inc_rs",
            True,
            False,
        ),
        (write_source(tmp_path, "s_c.c", CLEAN_C), "inc_c", True, False),
        (write_source(tmp_path, "s_cpp.cpp", CLEAN_C.replace("inc_c", "inc_cpp")), "inc_cpp", True, False),
        (write_source(tmp_path, "s_cc.cc", CLEAN_C.replace("inc_c", "inc_cc")), "inc_cc", True, False),
        (write_source(tmp_path, "s_h.h", CLEAN_C.replace("inc_c", "inc_h")), "inc_h", True, False),
        (write_source(tmp_path, "s_hpp.hpp", CLEAN_C.replace("inc_c", "inc_hpp")), "inc_hpp", True, False),
        (
            write_source(
                tmp_path,
                "s_smt.smt2",
                """
                ; @axiom inc_smt
                (declare-const x Int)
                (assert (>= x 0))
                ; @goal
                (assert (not (= (+ x 1) (+ 1 x))))
                """,
            ),
            "inc_smt",
            True,
            False,
        ),
    ]
    assert len(cases) == 12
    for target, expected_id, exact_ids, exact_v01 in cases:
        res = run_cli(["verify", str(target), "--format", "json"])
        assert res.exit_code == 0, f"Extension {target.suffix} failed: {res.combined_output}"
        payload = parse_json_output(res)
        assert_v01_json_schema(payload, exact_v01_keys=exact_v01, expect_ok=True, expected_count=1)
        assert_result_statuses(payload, {expected_id: "proved"}, exact_ids=exact_ids)


def test_t1_f10_mixed_language_directory_discovers_all_deterministically(tmp_path: Path) -> None:
    mixed = tmp_path / "mixed"
    write_source(
        mixed,
        "a_py.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda x, result: result == x + 1)
        def m_py(x: int) -> int:
            return x + 1
        """,
    )
    write_source(
        mixed,
        "MixedJava.java",
        """
        public class MixedJava {
            // @axiom
            // @requires x >= 0 && x <= 100
            // @ensures result == x + 1
            public static int mJava(int x) {
                return x + 1;
            }
        }
        """,
    )
    write_source(
        mixed,
        "b_ts.ts",
        """
        // @axiom
        // @mode safeint
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        export function mTs(x: number): number {
            return x + 1;
        }
        """,
    )
    write_source(
        mixed,
        "c_go.go",
        """
        package mixed

        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        func MGo(x int32) int32 {
            return x + 1
        }
        """,
    )
    write_source(
        mixed,
        "d_rs.rs",
        """
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        pub fn m_rs(x: i32) -> i32 {
            x + 1
        }
        """,
    )
    write_source(mixed, "e_c.c", CLEAN_C.replace("inc_c", "m_c"))
    write_source(
        mixed,
        "f_smt.smt2",
        """
        ; @axiom m_smt
        (declare-const x Int)
        (assert (>= x 0))
        ; @goal
        (assert (not (>= (+ x 1) 1)))
        """,
    )

    res1 = run_cli(["verify", str(mixed), "--format", "json"])
    res2 = run_cli(["verify", str(mixed), "--format", "json"])
    assert res1.exit_code == 0, res1.combined_output
    assert res2.exit_code == 0, res2.combined_output
    p1 = parse_json_output(res1)
    p2 = parse_json_output(res2)
    r1 = assert_v01_json_schema(p1, expect_ok=True, expected_count=7)
    r2 = assert_v01_json_schema(p2, expect_ok=True, expected_count=7)
    assert_result_statuses(
        p1,
        {
            "m_py": "proved",
            "mJava": "proved",
            "mTs": "proved",
            "MGo": "proved",
            "m_rs": "proved",
            "m_c": "proved",
            "m_smt": "proved",
        },
    )
    assert [row["axiom_id"] for row in r1] == [row["axiom_id"] for row in r2]


def test_t1_f10_build_and_vendor_directories_ignored(tmp_path: Path) -> None:
    proj = tmp_path / "proj"
    write_source(proj, "ok.c", CLEAN_C)
    write_source(proj, "__pycache__/bad.py", "def broken(:\n")
    write_source(proj, "node_modules/bad.ts", "export function broken( { }\n")
    write_source(proj, "target/bad.rs", "pub fn broken( -> i32 {\n")
    write_source(proj, ".venv/bad.py", "def broken(:\n")
    write_source(proj, ".git/bad.c", "int broken( { return ; }\n")

    res = run_cli(["verify", str(proj), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"inc_c": "proved"}, exact_ids=True)


def test_t1_f10_format_flag_case_insensitive(tmp_path: Path) -> None:
    target = write_source(tmp_path, "case_fmt.c", CLEAN_C)

    res_json = run_cli(["verify", str(target), "--format", "JSON"])
    assert res_json.exit_code == 0, res_json.combined_output
    payload = parse_json_output(res_json)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"inc_c": "proved"}, exact_ids=True)

    res_term = run_cli(["verify", str(target), "--format", "Terminal"])
    assert res_term.exit_code == 0, res_term.combined_output
    assert "PROVED" in res_term.stdout
    assert res_term.stderr == ""


def test_t1_f10_inline_platform_directive_verifies_declared_targets(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "inline_plat.c",
        """
        #include <stdint.h>

        // @axiom
        // @platform linux-x86_64,macos-arm64
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        int32_t inc_inline(int32_t x) {
            return x + 1;
        }
        """,
    )
    res = run_cli(["verify", str(target), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=2)
    assert_platform_matrix(
        payload,
        "inc_inline",
        {"linux-x86_64": "proved", "macos-arm64": "proved"},
        expected_language="c",
    )


def test_t1_f10_profile_flag_debug_and_release_accepted(tmp_path: Path) -> None:
    target = write_source(
        tmp_path,
        "sat.rs",
        """
        // @axiom
        // @requires a >= 0 && b >= 0
        // @ensures result >= a
        pub fn sat_add(a: i32, b: i32) -> i32 {
            a.saturating_add(b)
        }
        """,
    )
    for profile in ("debug", "release"):
        res = run_cli(["verify", str(target), "--profile", profile, "--format", "json"])
        assert res.exit_code == 0, f"Profile {profile} failed: {res.combined_output}"
        payload = parse_json_output(res)
        assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
        assert_result_statuses(payload, {"sat_add": "proved"}, exact_ids=True)
