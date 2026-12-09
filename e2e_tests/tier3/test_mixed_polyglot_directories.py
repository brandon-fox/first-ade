"""Tier 3 — Cross-Feature Pairwise Tests: Mixed Polyglot Directories & Discovery (6 tests)."""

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


def test_mixed_nine_extension_clean_directory_deterministic_order(tmp_path: Path) -> None:
    root = tmp_path / "all_langs"
    write_source(
        root,
        "01_c/mod.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        int32_t ext_c(int32_t x) { return x + 1; }
        """,
    )
    write_source(
        root,
        "02_cpp/mod.cpp",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        int32_t ext_cpp(int32_t x) { return x + 1; }
        """,
    )
    write_source(
        root,
        "03_go/mod.go",
        """
        package modgo
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        func ExtGo(x int32) int32 { return x + 1 }
        """,
    )
    write_source(
        root,
        "04_java/ExtJava.java",
        """
        public class ExtJava {
            // @axiom
            // @requires x >= 0 && x <= 100
            // @ensures result == x + 1
            public static int extJava(int x) { return x + 1; }
        }
        """,
    )
    write_source(
        root,
        "05_js/mod.js",
        """
        // @axiom
        // @mode safeint
        // @param x: number
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        function extJs(x) { return x + 1; }
        """,
    )
    write_source(
        root,
        "06_py/mod.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda x, result: result == x + 1)
        def ext_py(x: int) -> int:
            return x + 1
        """,
    )
    write_source(
        root,
        "07_rs/mod.rs",
        """
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        pub fn ext_rs(x: i32) -> i32 { x + 1 }
        """,
    )
    write_source(
        root,
        "08_smt/mod.smt2",
        """
        ; @axiom ext_smt
        (declare-const x Int)
        (assert (>= x 0))
        ; @goal
        (assert (not (>= (+ x 1) 1)))
        """,
    )
    write_source(
        root,
        "09_ts/mod.ts",
        """
        // @axiom
        // @mode safeint
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        export function extTs(x: number): number { return x + 1; }
        """,
    )

    r1 = run_cli(["verify", str(root), "--format", "json"])
    r2 = run_cli(["verify", str(root), "--format", "json"])
    assert r1.exit_code == 0, r1.combined_output
    assert r2.exit_code == 0, r2.combined_output
    rows1 = assert_v01_json_schema(parse_json_output(r1), expect_ok=True, expected_count=9)
    rows2 = assert_v01_json_schema(parse_json_output(r2), expect_ok=True, expected_count=9)
    assert [r["axiom_id"] for r in rows1] == [r["axiom_id"] for r in rows2]


def test_mixed_language_directory_all_four_verdicts_no_short_circuit(tmp_path: Path) -> None:
    root = tmp_path / "all_verdicts"
    write_source(
        root,
        "a_ok.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        int32_t ok_c(int32_t x) { return x + 1; }
        """,
    )
    write_source(
        root,
        "BadJava.java",
        """
        public class BadJava {
            // @axiom
            // @requires x >= 0 && x <= 100
            // @ensures result > 500
            public static int badJava(int x) { return x; }
        }
        """,
    )
    write_source(
        root,
        "c_vac/vac.go",
        """
        package vac
        // @axiom
        // @requires x > 10 && x < 2
        // @ensures result == x
        func VacGo(x int32) int32 { return x }
        """,
    )
    write_source(
        root,
        "d_unk.rs",
        """
        // @axiom
        // @requires x >= 0
        pub fn unk_rs(x: i32) -> i32 { x }
        """,
    )
    write_source(
        root,
        "e_ok.ts",
        """
        // @axiom
        // @mode safeint
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        export function okTs(x: number): number { return x + 1; }
        """,
    )
    write_source(
        root,
        "f_bad.smt2",
        """
        ; @axiom bad_smt
        (declare-const x Int)
        (assert (>= x 0))
        ; @goal
        (assert (not (> x 50)))
        """,
    )
    write_source(
        root,
        "g_ok.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda x, result: result == x + 1)
        def ok_py(x: int) -> int:
            return x + 1
        """,
    )

    res = run_cli(["verify", str(root), "--format", "json"])
    assert res.exit_code == 2, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=False, expected_count=7)
    assert_result_statuses(
        payload,
        {
            "ok_c": "proved",
            "badJava": "refuted",
            "VacGo": "vacuous",
            "unk_rs": "unknown",
            "okTs": "proved",
            "bad_smt": "refuted",
            "ok_py": "proved",
        },
    )


def test_mixed_directory_ignores_all_five_build_and_vcs_dirs(tmp_path: Path) -> None:
    proj = tmp_path / "proj"
    write_source(
        proj,
        "src/clean.rs",
        """
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        pub fn clean_rs(x: i32) -> i32 { x + 1 }
        """,
    )
    write_source(proj, "__pycache__/broken.py", "def bad(:\n")
    write_source(proj, "node_modules/pkg/broken.ts", "export function bad( { }\n")
    write_source(proj, "target/debug/broken.rs", "pub fn bad( -> i32 {\n")
    write_source(proj, ".venv/lib/broken.py", "def bad(:\n")
    write_source(proj, ".git/hooks/broken.c", "int bad( { return ; }\n")

    res = run_cli(["verify", str(proj), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=1)
    assert_result_statuses(payload, {"clean_rs": "proved"}, exact_ids=True)


def test_mixed_directory_ignores_non_code_project_files_while_direct_file_exits_1(tmp_path: Path) -> None:
    proj = tmp_path / "repo"
    write_source(
        proj,
        "a/a.go",
        """
        package a
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        func IncA(x int32) int32 { return x + 1 }
        """,
    )
    write_source(
        proj,
        "b.ts",
        """
        // @axiom
        // @mode safeint
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        export function incB(x: number): number { return x + 1; }
        """,
    )
    readme = write_source(proj, "README.md", "# Service Repo\n")
    write_source(proj, "config.yaml", "env: prod\n")
    pkg_json = write_source(proj, "package.json", '{"name": "demo"}\n')
    write_source(proj, "Cargo.toml", '[package]\nname = "demo"\n')
    write_source(proj, "notes.txt", "release checklist\n")

    res_dir = run_cli(["verify", str(proj), "--format", "json"])
    assert res_dir.exit_code == 0, res_dir.combined_output
    p_dir = parse_json_output(res_dir)
    assert_v01_json_schema(p_dir, expect_ok=True, expected_count=2)
    assert_result_statuses(p_dir, {"IncA": "proved", "incB": "proved"}, exact_ids=True)

    for direct in (readme, pkg_json):
        res_direct = run_cli(["verify", str(direct), "--format", "json"])
        assert res_direct.exit_code == 1, f"{direct.name}: {res_direct.combined_output}"
        assert res_direct.stderr.strip() != ""


def test_mixed_directory_with_multiplatform_matrix_json_and_terminal(tmp_path: Path) -> None:
    proj = tmp_path / "portable"
    write_source(
        proj,
        "p_c.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        int32_t port_c(int32_t x) { return x + 1; }
        """,
    )
    write_source(
        proj,
        "p_go/p.go",
        """
        package pgo
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        func PortGo(x int32) int32 { return x + 1 }
        """,
    )
    write_source(
        proj,
        "p_rs.rs",
        """
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        pub fn port_rs(x: i32) -> i32 { x + 1 }
        """,
    )
    plats = "linux-x86_64,windows-x86_64,wasm32"

    res_json = run_cli(["verify", str(proj), "--platform", plats, "--format", "json"])
    assert res_json.exit_code == 0, res_json.combined_output
    p_json = parse_json_output(res_json)
    assert_v01_json_schema(p_json, expect_ok=True, expected_count=9)
    expected_map = {"linux-x86_64": "proved", "windows-x86_64": "proved", "wasm32": "proved"}
    assert_platform_matrix(p_json, "port_c", expected_map, expected_language="c")
    assert_platform_matrix(p_json, "PortGo", expected_map, expected_language="go")
    assert_platform_matrix(p_json, "port_rs", expected_map, expected_language="rust")

    res_term = run_cli(["verify", str(proj), "--platform", plats, "--format", "terminal"])
    assert res_term.exit_code == 0, res_term.combined_output
    assert res_term.stderr == ""
    assert "PROVED" in res_term.stdout


def test_mixed_directory_single_syntax_error_aborts_with_exit_1(tmp_path: Path) -> None:
    proj = tmp_path / "syntax_abort"
    write_source(
        proj,
        "a_ok/ok.go",
        """
        package ok
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        func OkGo(x int32) int32 { return x + 1 }
        """,
    )
    write_source(
        proj,
        "b_broken.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0
        // @ensures result >= 0
        int32_t broken(int32_t x {
            return x;
        }
        """,
    )

    res = run_cli(["verify", str(proj), "--format", "json"])
    assert res.exit_code == 1, res.combined_output
    assert res.stderr.strip() != ""
    assert "Traceback (most recent call last)" not in res.stderr
