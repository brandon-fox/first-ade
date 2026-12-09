"""Executable pytest-bdd step suite for features/cli_and_exit_codes.feature."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from click.testing import CliRunner, Result
from pytest_bdd import given, parsers, scenarios, then, when

from first_ade.cli import main
from first_ade.ports import AxiomResult, VerdictStatus, VerificationSummary

scenarios("../../features/cli_and_exit_codes.feature")


@dataclass
class CliContext:
    target: Path | None = None
    result: Result | None = None
    summary: VerificationSummary | None = None
    extra_paths: list[Path] = field(default_factory=list)


def _ctx() -> CliContext:
    return CliContext()


@given("a minimal proved axiom module", target_fixture="cli_ctx")
def given_minimal_proved_module(tmp_path: Path) -> CliContext:
    mod = tmp_path / "minimal_ok.py"
    mod.write_text(
        "import icontract\n\n"
        "@icontract.ensure(lambda x, result: result == x + 1)\n"
        "def inc(x: int) -> int:\n"
        "    return x + 1\n",
        encoding="utf-8",
    )
    return CliContext(target=mod)


@given(parsers.parse('a temporary file named "{filename}" containing "{content}"'), target_fixture="cli_ctx")
def given_temp_file(tmp_path: Path, filename: str, content: str) -> CliContext:
    target = tmp_path / filename
    target.write_text(content, encoding="utf-8")
    return CliContext(target=target)


@given(parsers.parse('a temporary Python file "{filename}" containing:'), target_fixture="cli_ctx")
def given_temp_py_docstring(tmp_path: Path, filename: str, docstring: str) -> CliContext:
    target = tmp_path / filename
    target.write_text(docstring + "\n", encoding="utf-8")
    return CliContext(target=target)


@given(parsers.parse('a target layout "{layout}" with no public axiom functions'), target_fixture="cli_ctx")
def given_empty_layout(tmp_path: Path, layout: str) -> CliContext:
    base = tmp_path / layout
    base.mkdir()
    if layout == "empty_dir":
        target = base
    elif layout == "init_only_dir":
        (base / "__init__.py").write_text("", encoding="utf-8")
        target = base
    elif layout == "underscore_file":
        (base / "_private.py").write_text("def should_be_ignored(x: int) -> int:\n    return x\n", encoding="utf-8")
        target = base
    elif layout == "private_funcs_only":
        target = base / "only_private.py"
        target.write_text("def _helper(x: int) -> int:\n    return x\n", encoding="utf-8")
    else:
        raise ValueError(f"Unknown layout: {layout}")
    return CliContext(target=target)


@given(
    "a nested axiom directory containing packages, private files, and multi-function modules", target_fixture="cli_ctx"
)
def given_nested_dir(tmp_path: Path) -> CliContext:
    root = tmp_path / "nested_axioms"
    sub = root / "subpkg"
    sub.mkdir(parents=True)
    (root / "__init__.py").write_text("", encoding="utf-8")
    (sub / "__init__.py").write_text("", encoding="utf-8")
    (root / "_internal.py").write_text("def ignored_private_file() -> int:\n    return 1\n", encoding="utf-8")
    (root / "a_first.py").write_text(
        "import icontract\n\n"
        "@icontract.ensure(lambda x, result: result >= x)\n"
        "def axiom_alpha_1(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(lambda x, result: result == x + 1)\n"
        "def axiom_alpha_2(x: int) -> int:\n"
        "    return x + 1\n",
        encoding="utf-8",
    )
    (sub / "b_second.py").write_text(
        "import icontract\n\n"
        "@icontract.ensure(lambda x, result: result == x * 2)\n"
        "def axiom_beta_sub(x: int) -> int:\n"
        "    return x + x\n",
        encoding="utf-8",
    )
    return CliContext(target=root)


@given(parsers.parse('a VerificationSummary with statuses "{statuses}"'), target_fixture="cli_ctx")
def given_summary_statuses(statuses: str) -> CliContext:
    if statuses == "EMPTY":
        return CliContext(summary=VerificationSummary(results=()))
    results = tuple(
        AxiomResult(
            axiom_id=f"ax_{idx}",
            prover="crosshair-z3",
            status=VerdictStatus(token.strip()),
            message="msg",
        )
        for idx, token in enumerate(statuses.split(","))
    )
    return CliContext(summary=VerificationSummary(results=results))


@when(parsers.parse('I invoke the CLI with "{args_str}"'), target_fixture="cli_ctx")
def when_invoke_cli(args_str: str) -> CliContext:
    runner = CliRunner()
    res = runner.invoke(main, args_str.split())
    return CliContext(result=res)


@when(parsers.parse('I invoke verify on missing path "{missing_path}"'), target_fixture="cli_ctx")
def when_invoke_missing(tmp_path: Path, missing_path: str) -> CliContext:
    runner = CliRunner()
    res = runner.invoke(main, ["verify", str(tmp_path / missing_path)])
    return CliContext(result=res)


@when("I invoke verify on that temporary path")
def when_invoke_temp_path(cli_ctx: CliContext) -> None:
    assert cli_ctx.target is not None
    runner = CliRunner()
    cli_ctx.result = runner.invoke(main, ["verify", str(cli_ctx.target)])


@when(parsers.parse('I invoke verify on that module with timeout "{timeout}"'))
def when_invoke_with_timeout(cli_ctx: CliContext, timeout: str) -> None:
    assert cli_ctx.target is not None
    runner = CliRunner()
    cli_ctx.result = runner.invoke(main, ["verify", str(cli_ctx.target), "--timeout", timeout])


@when(parsers.parse('I invoke verify in "{fmt}" format on that layout'))
def when_invoke_empty_layout(cli_ctx: CliContext, fmt: str) -> None:
    assert cli_ctx.target is not None
    runner = CliRunner()
    cli_ctx.result = runner.invoke(main, ["verify", str(cli_ctx.target), "--format", fmt])


@when(parsers.parse('I invoke verify in "{fmt}" format on that nested directory'))
def when_invoke_nested(cli_ctx: CliContext, fmt: str) -> None:
    assert cli_ctx.target is not None
    runner = CliRunner()
    cli_ctx.result = runner.invoke(main, ["verify", str(cli_ctx.target), "--format", fmt])


@when(parsers.parse('I invoke verify on "{rel_path}" in "{fmt}" format'), target_fixture="cli_ctx")
def when_invoke_repo_path(rel_path: str, fmt: str) -> CliContext:
    runner = CliRunner()
    res = runner.invoke(main, ["verify", rel_path, "--format", fmt])
    return CliContext(result=res)


@then(parsers.parse("the command exits with code {code:d}"))
def then_exit_code(cli_ctx: CliContext, code: int) -> None:
    assert cli_ctx.result is not None
    assert cli_ctx.result.exit_code == code, cli_ctx.result.output


@then(parsers.parse('the CLI output contains "{expected}"'))
def then_output_contains(cli_ctx: CliContext, expected: str) -> None:
    assert cli_ctx.result is not None
    assert expected in cli_ctx.result.output


@then(parsers.parse('the CLI output does not contain "{unexpected}"'))
def then_output_not_contains(cli_ctx: CliContext, unexpected: str) -> None:
    assert cli_ctx.result is not None
    assert unexpected not in cli_ctx.result.output


@then(parsers.parse('the empty-target output matches format "{fmt}"'))
def then_empty_output(cli_ctx: CliContext, fmt: str) -> None:
    assert cli_ctx.result is not None
    if fmt == "json":
        payload = json.loads(cli_ctx.result.output)
        assert payload == {"ok": False, "results": []}
    else:
        assert "FAIL [EMPTY]" in cli_ctx.result.output


@then("the JSON axiom IDs appear in exact deterministic order:")
def then_json_order(cli_ctx: CliContext, datatable: list[list[str]]) -> None:
    assert cli_ctx.result is not None
    payload: dict[str, Any] = json.loads(cli_ctx.result.output)
    expected_ids = [row[0] for row in datatable[1:]]
    actual_ids = [item["axiom_id"] for item in payload["results"]]
    assert actual_ids == expected_ids


@then(parsers.parse("the JSON payload satisfies the v0.1 verdict schema with {count:d} proved results"))
def then_json_schema(cli_ctx: CliContext, count: int) -> None:
    assert cli_ctx.result is not None
    payload = json.loads(cli_ctx.result.output)
    assert payload["ok"] is True
    assert len(payload["results"]) == count
    required_keys = {"axiom_id", "prover", "status", "message", "counterexample", "elapsed_ms"}
    for row in payload["results"]:
        assert set(row.keys()) == required_keys
        assert row["status"] == "proved"
        assert row["prover"] == "crosshair-z3"
        assert row["counterexample"] is None
        assert isinstance(row["elapsed_ms"], (int, float)) and row["elapsed_ms"] >= 0


@then(parsers.parse("VerificationSummary.ok evaluates to {expected_ok}"))
def then_summary_ok(cli_ctx: CliContext, expected_ok: str) -> None:
    assert cli_ctx.summary is not None
    assert cli_ctx.summary.ok is (expected_ok == "True")


@given(parsers.parse('a portable C increment file "{filename}"'), target_fixture="cli_ctx")
def given_portable_c_file(tmp_path: Path, filename: str) -> CliContext:
    target = tmp_path / filename
    target.write_text(
        "#include <stdint.h>\n// @axiom\n// @requires x >= 0 && x <= 50\n"
        "// @ensures result == x + 1\nint32_t inc_plat(int32_t x) { return x + 1; }\n",
        encoding="utf-8",
    )
    return CliContext(target=target)


@when(parsers.parse('I invoke verify on that C file with "--platform" value "{platform_arg}"'))
def when_verify_platform_arg(cli_ctx: CliContext, platform_arg: str) -> None:
    assert cli_ctx.target is not None
    cli_ctx.result = CliRunner().invoke(
        main,
        ["verify", str(cli_ctx.target), "--platform", platform_arg, "--format", "json"],
    )


@then(parsers.parse("platform count in JSON when ok is {expected_rows:d}"))
def then_platform_count_when_ok(cli_ctx: CliContext, expected_rows: int) -> None:
    assert cli_ctx.result is not None
    if expected_rows == 0:
        assert cli_ctx.result.exit_code != 0
        return
    payload = json.loads(cli_ctx.result.output)
    assert payload["ok"] is True
    assert len(payload["results"]) == expected_rows


@given(parsers.parse('a portable Rust increment file "{filename}"'), target_fixture="cli_ctx")
def given_portable_rs_file(tmp_path: Path, filename: str) -> CliContext:
    target = tmp_path / filename
    target.write_text(
        "// @axiom\n// @requires x >= 0 && x <= 50\n"
        "// @ensures result == x + 1\npub fn inc_rs(x: i32) -> i32 { x + 1 }\n",
        encoding="utf-8",
    )
    return CliContext(target=target)


@when(parsers.parse('I invoke verify on that Rust file with extra CLI args "{extra_args}"'))
def when_verify_rs_extra_args(cli_ctx: CliContext, extra_args: str) -> None:
    assert cli_ctx.target is not None
    args = ["verify", str(cli_ctx.target), *extra_args.split()]
    cli_ctx.result = CliRunner().invoke(main, args)


@given(
    parsers.parse('a native-check test file "{filename}" with valid flag "{is_valid}"'),
    target_fixture="cli_ctx",
)
def given_native_check_file(tmp_path: Path, filename: str, is_valid: str) -> CliContext:
    target = tmp_path / filename
    if filename == "ok_py.py":
        src = (
            "import icontract\n\n@icontract.ensure(lambda x, result: result == x)\n"
            "def id_py(x: int) -> int:\n    return x\n"
        )
    elif filename == "bad_py.py":
        src = "def broken(:\n    pass\n"
    elif filename == "bad_c.c":
        src = "// @axiom\nint broken( { return 0; }\n"
    elif filename == "bad_ts.ts":
        src = "// @axiom\nexport function broken(x: number: number { return x; }\n"
    elif filename == "ok.smt2":
        src = "; @axiom ok_smt\n(declare-const x Int)\n(assert (>= x 0))\n; @goal\n(assert (not (>= x 0)))\n"
    else:
        raise ValueError(f"{filename} ({is_valid})")
    target.write_text(src, encoding="utf-8")
    return CliContext(target=target)


@when("I invoke verify with native-check enabled on that file")
def when_verify_native_check(cli_ctx: CliContext) -> None:
    assert cli_ctx.target is not None
    cli_ctx.result = CliRunner().invoke(main, ["verify", str(cli_ctx.target), "--native-check"])


@given(
    "a mixed polyglot directory spanning Python, Java, TS, JS, Go, Rust, C, C++, and SMT2",
    target_fixture="cli_ctx",
)
def given_mixed_polyglot_dir(tmp_path: Path) -> CliContext:
    mix = tmp_path / "mix"
    mix.mkdir()
    (mix / "a_py.py").write_text(
        "import icontract\n\n@icontract.ensure(lambda x, result: result == x + 1)\n"
        "def m_py(x: int) -> int:\n    return x + 1\n",
        encoding="utf-8",
    )
    (mix / "b_c.c").write_text(
        "#include <stdint.h>\n// @axiom\n// @requires x >= 0 && x <= 10\n"
        "// @ensures result == x + 1\nint32_t m_c(int32_t x) { return x + 1; }\n",
        encoding="utf-8",
    )
    (mix / "c_cpp.cpp").write_text(
        "#include <cstdint>\n// @axiom\n// @requires x >= 0 && x <= 10\n"
        "// @ensures result == x + 1\nint32_t m_cpp(int32_t x) { return x + 1; }\n",
        encoding="utf-8",
    )
    (mix / "d_go.go").write_text(
        "package p\n// @axiom\n// @requires x >= 0 && x <= 10\n"
        "// @ensures result == x + 1\nfunc MGo(x int32) int32 { return x + 1 }\n",
        encoding="utf-8",
    )
    (mix / "e_java.java").write_text(
        "public class MJava {\n    // @axiom\n    // @requires x >= 0 && x <= 10\n"
        "    // @ensures result == x + 1\n    public static int mJava(int x) { return x + 1; }\n}\n",
        encoding="utf-8",
    )
    (mix / "f_js.js").write_text(
        "// @axiom\n// @param x: number\n// @mode safeint\n// @requires x >= 0 && x <= 10\n"
        "// @ensures result == x + 1\nfunction mJs(x) { return x + 1; }\n",
        encoding="utf-8",
    )
    (mix / "g_rs.rs").write_text(
        "// @axiom\n// @requires x >= 0 && x <= 10\n"
        "// @ensures result == x + 1\npub fn m_rs(x: i32) -> i32 { x + 1 }\n",
        encoding="utf-8",
    )
    (mix / "h_smt.smt2").write_text(
        "; @axiom m_smt\n(declare-const x Int)\n(assert (>= x 0))\n; @goal\n(assert (not (>= (+ x 1) 1)))\n",
        encoding="utf-8",
    )
    (mix / "i_ts.ts").write_text(
        "// @axiom\n// @mode safeint\n// @requires x >= 0 && x <= 10\n"
        "// @ensures result == x + 1\nexport function mTs(x: number): number { return x + 1; }\n",
        encoding="utf-8",
    )
    return CliContext(target=mix)


@then(parsers.parse("the JSON payload contains {count:d} proved axioms with language and source_file metadata"))
def then_mixed_polyglot_payload(cli_ctx: CliContext, count: int) -> None:
    assert cli_ctx.result is not None
    payload = json.loads(cli_ctx.result.output)
    assert payload["ok"] is True
    assert len(payload["results"]) == count
    assert [row["axiom_id"] for row in payload["results"]] == [
        "m_py",
        "m_c",
        "m_cpp",
        "MGo",
        "mJava",
        "mJs",
        "m_rs",
        "m_smt",
        "mTs",
    ]
    assert all(row["status"] == "proved" for row in payload["results"])
    assert all("language" in row and "source_file" in row for row in payload["results"][1:])


@then("every default Python JSON result has exact 6 v0.1 keys")
def then_default_python_exact_keys(cli_ctx: CliContext) -> None:
    assert cli_ctx.result is not None
    payload = json.loads(cli_ctx.result.output)
    for row in payload["results"]:
        assert set(row.keys()) == {"axiom_id", "prover", "status", "message", "counterexample", "elapsed_ms"}
