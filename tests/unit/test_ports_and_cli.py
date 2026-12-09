"""Unit tests for the Prover protocol, CrossHairProver, and single-command verify CLI."""

from __future__ import annotations

import json
from pathlib import Path

from click.testing import CliRunner

from first_ade.cli import main
from first_ade.ports import AxiomResult, VerdictStatus, VerificationSummary
from first_ade.provers.crosshair_prover import CrossHairProver


def test_verification_summary_fail_closed_semantics() -> None:
    assert VerificationSummary(results=()).ok is False

    proved = AxiomResult(
        axiom_id="a1",
        prover="crosshair-z3",
        status=VerdictStatus.PROVED,
        message="Confirmed over all paths.",
    )
    assert VerificationSummary(results=(proved,)).ok is True

    for bad_status in (VerdictStatus.REFUTED, VerdictStatus.UNKNOWN, VerdictStatus.VACUOUS):
        bad = AxiomResult(axiom_id="a2", prover="crosshair-z3", status=bad_status, message="bad")
        assert VerificationSummary(results=(proved, bad)).ok is False


def test_uncontracted_or_typo_public_function_is_unknown_and_exits_2(tmp_path: Path) -> None:
    mod = tmp_path / "typo_axioms.py"
    mod.write_text(
        "def axoim_typo(x: int) -> int:\n    return x + 1\n",
        encoding="utf-8",
    )

    prover = CrossHairProver(per_condition_timeout=2.0, per_path_timeout=1.0)
    results = prover.verify(mod)
    assert len(results) == 1
    assert results[0].axiom_id == "axoim_typo"
    assert results[0].status is VerdictStatus.UNKNOWN

    runner = CliRunner()
    res = runner.invoke(main, ["verify", str(mod), "--format", "json"])
    assert res.exit_code == 2
    payload = json.loads(res.output)
    assert payload["ok"] is False
    assert payload["results"][0]["status"] == "unknown"


def test_private_only_module_is_empty_and_exits_2(tmp_path: Path) -> None:
    private_only = tmp_path / "helpers_only.py"
    private_only.write_text("def _helper(x: int) -> int:\n    return x\n", encoding="utf-8")

    runner = CliRunner()
    res = runner.invoke(main, ["verify", str(private_only)])
    assert res.exit_code == 2
    assert "EMPTY" in res.output

    res_json = runner.invoke(main, ["verify", str(private_only), "--format", "json"])
    assert res_json.exit_code == 2
    payload = json.loads(res_json.output)
    assert payload["ok"] is False
    assert payload["results"] == []


def test_verify_invalid_or_broken_import_exits_1(tmp_path: Path) -> None:
    runner = CliRunner()
    missing = runner.invoke(main, ["verify", str(tmp_path / "does_not_exist.py")])
    assert missing.exit_code == 1

    broken = tmp_path / "broken_axioms.py"
    broken.write_text("import nonexistent_module_xyz\n", encoding="utf-8")
    err = runner.invoke(main, ["verify", str(broken)])
    assert err.exit_code == 1


def test_verify_escrow_axioms_terminal_and_json_exit_0() -> None:
    runner = CliRunner()
    term = runner.invoke(main, ["verify", "axioms/escrow_axioms.py"])
    assert term.exit_code == 0, term.output
    assert "PROVED" in term.output

    js = runner.invoke(main, ["verify", "axioms/escrow_axioms.py", "--format", "json"])
    assert js.exit_code == 0, js.output
    data = json.loads(js.output)
    assert data["ok"] is True
    assert len(data["results"]) == 5
    assert all(item["status"] == "proved" for item in data["results"])
