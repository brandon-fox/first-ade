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
