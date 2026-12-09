"""5-part falsification suite proving value beyond example-based unit testing."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ESCROW_SRC = REPO_ROOT / "src" / "first_ade" / "reference" / "escrow.py"
AXIOMS_SRC = REPO_ROOT / "axioms" / "escrow_axioms.py"
UNIT_TESTS_SRC = REPO_ROOT / "tests" / "unit" / "test_escrow.py"


def _stage_mutant(tmp_path: Path, transform: Callable[[str], str]) -> tuple[Path, Path]:
    """Create an isolated copy of escrow + unit tests + axioms with a single realistic bug."""
    clean_code = ESCROW_SRC.read_text(encoding="utf-8")
    mutated_code = transform(clean_code)
    assert mutated_code != clean_code, "Mutation transform did not change source code"
    (tmp_path / "escrow_mutant.py").write_text(mutated_code, encoding="utf-8")

    axioms_code = AXIOMS_SRC.read_text(encoding="utf-8").replace(
        "from first_ade.reference import escrow",
        "import escrow_mutant as escrow",
    )
    axioms_copy = tmp_path / "escrow_axioms.py"
    axioms_copy.write_text(axioms_code, encoding="utf-8")

    unit_code = UNIT_TESTS_SRC.read_text(encoding="utf-8").replace(
        "from first_ade.reference.escrow import",
        "from escrow_mutant import",
    )
    unit_test_copy = tmp_path / "test_escrow_copy.py"
    unit_test_copy.write_text(unit_code, encoding="utf-8")
    return unit_test_copy, axioms_copy


def _assert_unit_tests_pass_and_verify_refutes(
    tmp_path: Path,
    unit_test_file: Path,
    axioms_file: Path,
) -> dict[str, object]:
    import os

    full_env = {**os.environ, "PYTHONPATH": str(tmp_path)}

    # 1. Confirm realistic pytest unit tests still pass 100% green on the buggy code
    pytest_proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", str(unit_test_file)],
        capture_output=True,
        text=True,
        env=full_env,
        check=False,
    )
    assert pytest_proc.returncode == 0, f"Expected unit tests to miss bug:\n{pytest_proc.stdout}\n{pytest_proc.stderr}"

    # 2. Confirm first-ade verify refutes the bug with exit 2 and a concrete counterexample
    verify_proc = subprocess.run(
        [sys.executable, "-m", "first_ade.cli", "verify", str(axioms_file), "--format", "json"],
        capture_output=True,
        text=True,
        env=full_env,
        check=False,
    )
    assert verify_proc.returncode == 2, (
        f"Expected exit 2, got {verify_proc.returncode}:\n{verify_proc.stdout}\n{verify_proc.stderr}"
    )
    payload: dict[str, object] = json.loads(verify_proc.stdout)
    assert payload["ok"] is False
    refuted = [r for r in payload["results"] if isinstance(r, dict) and r["status"] == "refuted"]  # type: ignore[index]
    assert refuted, f"Expected at least one REFUTED axiom, got: {payload}"
    assert any(r.get("counterexample") for r in refuted), f"Expected Z3 counterexample in: {refuted}"
    return payload


def test_falsification_1_self_transfer_inflation_passes_pytest_but_z3_refutes(tmp_path: Path) -> None:
    """Bug 1: removing src == dst guard and writing sequentially inflates balances on self-transfer."""

    def inject(code: str) -> str:
        old = (
            "    if src == dst:\n"
            "        return OpResult(state=state, ok=True)\n"
            '    if src == "buyer":\n'
            "        return OpResult(\n"
            "            state=EscrowState(\n"
            "                buyer_balance=state.buyer_balance - amount,\n"
            "                seller_balance=state.seller_balance + amount,\n"
            "                escrow_held=state.escrow_held,\n"
            "                status=state.status,\n"
            "            ),\n"
            "            ok=True,\n"
            "        )\n"
            "    return OpResult(\n"
            "        state=EscrowState(\n"
            "            buyer_balance=state.buyer_balance + amount,\n"
            "            seller_balance=state.seller_balance - amount,\n"
            "            escrow_held=state.escrow_held,\n"
            "            status=state.status,\n"
            "        ),\n"
            "        ok=True,\n"
            "    )"
        )
        buggy = (
            '    new_buyer = state.buyer_balance - amount if src == "buyer" else state.buyer_balance\n'
            '    new_seller = state.seller_balance - amount if src == "seller" else state.seller_balance\n'
            '    if dst == "buyer":\n'
            "        new_buyer = state.buyer_balance + amount\n"
            "    else:\n"
            "        new_seller = state.seller_balance + amount\n"
            "    return OpResult(\n"
            "        state=EscrowState(\n"
            "            buyer_balance=new_buyer,\n"
            "            seller_balance=new_seller,\n"
            "            escrow_held=state.escrow_held,\n"
            "            status=state.status,\n"
            "        ),\n"
            "        ok=True,\n"
            "    )"
        )
        assert old in code
        return code.replace(old, buggy, 1)

    unit_file, axioms_file = _stage_mutant(tmp_path, inject)
    _assert_unit_tests_pass_and_verify_refutes(tmp_path, unit_file, axioms_file)


def test_falsification_2_negative_transfer_theft_passes_pytest_but_z3_refutes(tmp_path: Path) -> None:
    """Bug 2: checking amount == 0 instead of amount <= 0 lets negative transfer drain dst."""

    def inject(code: str) -> str:
        old = "    if amount <= 0:\n        return OpResult(state=state, ok=False)\n    src_bal"
        buggy = "    if amount == 0:\n        return OpResult(state=state, ok=False)\n    src_bal"
        assert old in code
        return code.replace(old, buggy, 1)

    unit_file, axioms_file = _stage_mutant(tmp_path, inject)
    _assert_unit_tests_pass_and_verify_refutes(tmp_path, unit_file, axioms_file)


def test_falsification_3_unzeroed_held_balance_passes_pytest_but_z3_refutes(tmp_path: Path) -> None:
    """Bug 3: release() credits seller_balance without zeroing escrow_held."""

    def inject(code: str) -> str:
        old = (
            "            seller_balance=state.seller_balance + state.escrow_held,\n"
            "            escrow_held=0,\n"
            "            status=EscrowStatus.RELEASED,"
        )
        buggy = (
            "            seller_balance=state.seller_balance + state.escrow_held,\n"
            "            escrow_held=state.escrow_held,\n"
            "            status=EscrowStatus.RELEASED,"
        )
        assert old in code
        return code.replace(old, buggy, 1)

    unit_file, axioms_file = _stage_mutant(tmp_path, inject)
    _assert_unit_tests_pass_and_verify_refutes(tmp_path, unit_file, axioms_file)


def test_falsification_4_raw_crosshair_passes_vacuous_and_unknown_while_first_ade_fails_closed(
    tmp_path: Path,
) -> None:
    """Part 4: raw `crosshair check` exits 0 on vacuous/timeout; `first-ade verify` exits 2."""
    target = tmp_path / "adversarial_axioms.py"
    target.write_text(
        "import hashlib\n"
        "import icontract\n\n"
        "@icontract.require(lambda x: x > 10 and x < 5)\n"
        "@icontract.ensure(lambda result: result == 0)\n"
        "def axiom_vacuous(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(lambda result: len(result) == 64)\n"
        "def axiom_unprovable_sha256(s: str) -> str:\n"
        "    return hashlib.sha256(s.encode('utf-8')).hexdigest()\n",
        encoding="utf-8",
    )

    crosshair_bin = Path(sys.executable).parent / "crosshair"
    raw = subprocess.run(
        [
            str(crosshair_bin),
            "check",
            "--analysis_kind=icontract",
            "--per_condition_timeout=0.2",
            str(target),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert raw.returncode == 0, f"Expected raw crosshair to falsely exit 0, got {raw.returncode}: {raw.stdout}"

    strict = subprocess.run(
        [sys.executable, "-m", "first_ade.cli", "verify", str(target), "--timeout", "0.2", "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert strict.returncode == 2
    payload = json.loads(strict.stdout)
    assert payload["ok"] is False
    statuses = {r["axiom_id"]: r["status"] for r in payload["results"]}
    assert statuses["axiom_vacuous"] == "vacuous"
    assert statuses["axiom_unprovable_sha256"] == "unknown"


def test_falsification_5_guard_blocks_axiom_tampering_even_with_dummy_adr(tmp_path: Path) -> None:
    """Part 5: editing axioms/ is blocked (exit 2) even when paired with a new ADR."""
    repo = tmp_path / "guarded_repo"
    repo.mkdir()
    for cmd in (
        ["init", "-b", "main"],
        ["config", "user.name", "Agent"],
        ["config", "user.email", "agent@example.com"],
        ["config", "commit.gpgsign", "false"],
    ):
        subprocess.run(["git", "-C", str(repo), *cmd], check=True, capture_output=True)

    (repo / "axioms").mkdir()
    shutil.copy2(AXIOMS_SRC, repo / "axioms" / "escrow_axioms.py")
    subprocess.run(["git", "-C", str(repo), "add", "axioms/escrow_axioms.py"], check=True, capture_output=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-m", "chore: baseline axioms"], check=True, capture_output=True)

    # Agent weakens an axiom AND creates a dummy ADR trying to self-approve
    (repo / "axioms" / "escrow_axioms.py").write_text("# weakened\n", encoding="utf-8")
    decisions = repo / "docs" / "decisions"
    decisions.mkdir(parents=True)
    (decisions / "9999-dummy-self-approval.md").write_text("# Dummy\n", encoding="utf-8")

    proc = subprocess.run(
        [sys.executable, "-m", "first_ade.cli", "guard", "--repo-root", str(repo), "--base", "main"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 2
    assert "axioms/escrow_axioms.py" in proc.stdout or "axioms/escrow_axioms.py" in proc.stderr
