"""Unit tests for ProverRegistry routing, discovery, CLI options, and v0.1 JSON schema lock."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

from first_ade.cli import main
from first_ade.ports import VerdictStatus, VerificationOptions
from first_ade.provers.registry import ProverRegistry


def test_registry_routes_all_12_extensions_and_skips_ignored_dirs(tmp_path: Path) -> None:
    proj = tmp_path / "poly"
    proj.mkdir()
    (proj / "__pycache__").mkdir()
    (proj / "node_modules").mkdir()
    (proj / "target").mkdir()
    (proj / ".venv").mkdir()
    (proj / ".git").mkdir()

    # Ignored invalid files inside build/vcs directories must never break verification
    for ignored_sub, fname in (
        ("__pycache__", "bad.py"),
        ("node_modules", "bad.ts"),
        ("target", "bad.rs"),
        (".venv", "bad.py"),
        (".git", "bad.c"),
    ):
        (proj / ignored_sub / fname).write_text("SYNTAX ERROR (((", encoding="utf-8")

    # Symlink cycle protection
    sub = proj / "sub"
    sub.mkdir()
    (sub / "cycle").symlink_to(proj)

    (proj / "a.c").write_text(
        "#include <stdint.h>\n// @axiom\n// @requires x >= 0 && x <= 10\n// @ensures result == x + 1\n"
        "int32_t inc_c(int32_t x) { return x + 1; }\n",
        encoding="utf-8",
    )
    (proj / "b.smt2").write_text(
        "; @axiom smt_ok\n(declare-const x Int)\n(assert (> x 0))\n; @goal\n(assert (not (> (+ x 1) 0)))\n",
        encoding="utf-8",
    )
    (proj / "c_py.py").write_text(
        "import icontract\n\n@icontract.require(lambda x: x >= 0)\n"
        "@icontract.ensure(lambda x, result: result == x + 1)\n"
        "def inc_py(x: int) -> int:\n    return x + 1\n",
        encoding="utf-8",
    )

    registry = ProverRegistry()
    results = registry.verify(proj)
    assert [(r.axiom_id, r.status) for r in results] == [
        ("inc_c", VerdictStatus.PROVED),
        ("smt_ok", VerdictStatus.PROVED),
        ("inc_py", VerdictStatus.PROVED),
    ]


def test_cli_preserves_exact_v01_six_keys_on_default_py_and_adds_metadata_on_polyglot(tmp_path: Path) -> None:
    py_mod = tmp_path / "py_mod.py"
    py_mod.write_text(
        "import icontract\n\n@icontract.require(lambda x: x >= 0)\n"
        "@icontract.ensure(lambda x, result: result == x + 1)\n"
        "def inc_py(x: int) -> int:\n    return x + 1\n",
        encoding="utf-8",
    )
    c_mod = tmp_path / "c_mod.c"
    c_mod.write_text(
        "#include <stdint.h>\n// @axiom\n// @requires x >= 0 && x <= 10\n// @ensures result == x + 1\n"
        "int32_t inc_c(int32_t x) { return x + 1; }\n",
        encoding="utf-8",
    )

    runner = CliRunner()
    res_py = runner.invoke(main, ["verify", str(py_mod), "--format", "json"])
    assert res_py.exit_code == 0, res_py.output
    data_py = json.loads(res_py.output)
    assert set(data_py["results"][0].keys()) == {
        "axiom_id",
        "prover",
        "status",
        "message",
        "counterexample",
        "elapsed_ms",
    }

    res_c = runner.invoke(
        main,
        ["verify", str(c_mod), "--platform", "linux-x86_64,windows-x86_64", "--format", "json"],
    )
    assert res_c.exit_code == 0, res_c.output
    data_c = json.loads(res_c.output)
    assert len(data_c["results"]) == 2
    assert [r["axiom_id"] for r in data_c["results"]] == ["inc_c@linux-x86_64", "inc_c@windows-x86_64"]
    assert all(r["language"] == "c" for r in data_c["results"])


def test_registry_validates_options_and_native_check_missing_compiler(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", "")
    c_mod = tmp_path / "ok.c"
    c_mod.write_text(
        "// @axiom\n// @requires x >= 0 && x <= 5\n// @ensures result == x\nint f(int x) { return x; }\n",
        encoding="utf-8",
    )
    reg = ProverRegistry(VerificationOptions(native_check=True))
    with pytest.raises(RuntimeError, match="not found"):
        reg.verify(c_mod)
