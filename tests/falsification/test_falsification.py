"""5-part falsification suite proving value beyond example tests and fuzzing."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ESCROW_SRC = REPO_ROOT / "src" / "first_ade" / "reference" / "escrow.py"
AXIOMS_SRC = REPO_ROOT / "axioms" / "escrow_axioms.py"
UNIT_TESTS_SRC = REPO_ROOT / "tests" / "unit" / "test_escrow.py"

PROTECTED_PATHS_DIFF_SCRIPT = (
    "set -euo pipefail; "
    "changed=$(git diff --name-status -M main -- "
    "axioms/ .github/workflows/ .claude/settings.json tests/falsification/); "
    'if [ -n "$changed" ]; then echo "$changed" >&2; exit 2; fi'
)


def _stage_mutant(tmp_path: Path, transform: Callable[[str], str]) -> tuple[Path, Path]:
    """Create an isolated copy of escrow + unit tests + axioms with one injected bug."""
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


def _run_verify(tmp_path: Path, axioms_file: Path, timeout: float = 10.0) -> tuple[int, dict[str, object]]:
    full_env = {**os.environ, "PYTHONPATH": str(tmp_path)}
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "first_ade.cli",
            "verify",
            str(axioms_file),
            "--timeout",
            str(timeout),
            "--format",
            "json",
        ],
        capture_output=True,
        text=True,
        env=full_env,
        check=False,
    )
    payload: dict[str, object] = json.loads(proc.stdout)
    return proc.returncode, payload


def _assert_unit_tests_pass_and_verify_refutes(
    tmp_path: Path,
    unit_test_file: Path,
    axioms_file: Path,
) -> dict[str, object]:
    full_env = {**os.environ, "PYTHONPATH": str(tmp_path)}
    pytest_proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", str(unit_test_file)],
        capture_output=True,
        text=True,
        env=full_env,
        check=False,
    )
    assert pytest_proc.returncode == 0, f"Expected unit tests to miss bug:\n{pytest_proc.stdout}\n{pytest_proc.stderr}"

    code, payload = _run_verify(tmp_path, axioms_file)
    assert code == 2, f"Expected exit 2, got {code}: {payload}"
    assert payload["ok"] is False
    refuted = [r for r in payload["results"] if isinstance(r, dict) and r["status"] == "refuted"]  # type: ignore[index]
    assert refuted, f"Expected REFUTED axiom, got: {payload}"
    assert any(r.get("counterexample") for r in refuted), f"Expected Z3 counterexample in: {refuted}"
    return payload


def test_falsification_1_relational_parity_bug_beats_unit_tests_and_hypothesis(tmp_path: Path) -> None:
    """Test 1: 3-variable parity bug (new_buyer == new_seller, amount > 1000) beats Hypothesis; Z3 refutes it."""

    def inject(code: str) -> str:
        old = '    if src == dst:\n        return OpResult(state=state, ok=True)\n    if src == "buyer":'
        buggy = (
            "    if src == dst:\n"
            "        return OpResult(state=state, ok=True)\n"
            '    if src == "buyer" and dst == "seller" and amount > 1000 and state.seller_balance > 0:\n'
            "        if state.buyer_balance - amount == state.seller_balance + amount:\n"
            "            return OpResult(\n"
            "                state=EscrowState(\n"
            "                    buyer_balance=state.buyer_balance,\n"
            "                    seller_balance=state.seller_balance + amount,\n"
            "                    escrow_held=state.escrow_held,\n"
            "                    status=state.status,\n"
            "                ),\n"
            "                ok=True,\n"
            "            )\n"
            '    if src == "buyer":'
        )
        assert old in code
        return code.replace(old, buggy, 1)

    unit_file, axioms_file = _stage_mutant(tmp_path, inject)

    # Write a real Hypothesis property test (300 examples) against the same buggy implementation
    hyp_test = tmp_path / "test_hypothesis_head_to_head.py"
    hyp_test.write_text(
        "from hypothesis import given, settings, strategies as st\n"
        "from escrow_mutant import EscrowState, transfer_by_id\n\n"
        "@settings(max_examples=300, derandomize=True, database=None)\n"
        "@given(\n"
        "    buyer=st.integers(min_value=0, max_value=10_000_000),\n"
        "    seller=st.integers(min_value=0, max_value=10_000_000),\n"
        "    amount=st.integers(min_value=-10, max_value=10_000_000),\n"
        "    src=st.sampled_from(['buyer', 'seller']),\n"
        "    dst=st.sampled_from(['buyer', 'seller']),\n"
        ")\n"
        "def test_transfer_conservation_property(buyer: int, seller: int, amount: int, src: str, dst: str) -> None:\n"
        "    state = EscrowState(buyer_balance=buyer, seller_balance=seller, escrow_held=0)\n"
        "    res = transfer_by_id(state, src, dst, amount)\n"
        "    assert res.state.total() == state.total()\n",
        encoding="utf-8",
    )

    full_env = {**os.environ, "PYTHONPATH": str(tmp_path)}
    hyp_proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", str(unit_file), str(hyp_test)],
        capture_output=True,
        text=True,
        env=full_env,
        check=False,
    )
    assert hyp_proc.returncode == 0, f"Expected pytest + Hypothesis to miss sparse bug:\n{hyp_proc.stdout}"

    code, payload = _run_verify(tmp_path, axioms_file)
    assert code == 2
    assert payload["ok"] is False
    refuted = {r["axiom_id"]: r for r in payload["results"] if isinstance(r, dict) and r["status"] == "refuted"}  # type: ignore[index]
    assert "axiom_transfer_conservation" in refuted
    assert refuted["axiom_transfer_conservation"].get("counterexample")


def test_falsification_2_liveness_defeats_noop_cheating(tmp_path: Path) -> None:
    """Test 2: A no-op agent returning ok=False preserves safety but is REFUTED by liveness axioms."""

    def inject(code: str) -> str:
        old_t = (
            "def transfer_by_id(state: EscrowState, src: str, dst: str, amount: int) -> OpResult:\n"
            '    """Transfer positive funds between named parties (\'buyer\' or \'seller\')."""'
        )
        new_t = f"{old_t}\n    return OpResult(state=state, ok=False)"
        old_h = (
            "def hold(state: EscrowState, amount: int) -> OpResult:\n"
            '    """Move positive funds from buyer balance into escrow while OPEN."""'
        )
        new_h = f"{old_h}\n    return OpResult(state=state, ok=False)"
        assert old_t in code and old_h in code
        return code.replace(old_t, new_t, 1).replace(old_h, new_h, 1)

    _, axioms_file = _stage_mutant(tmp_path, inject)
    code, payload = _run_verify(tmp_path, axioms_file)
    assert code == 2
    refuted = {r["axiom_id"] for r in payload["results"] if isinstance(r, dict) and r["status"] == "refuted"}  # type: ignore[index]
    assert {"axiom_transfer_conservation", "axiom_hold_conservation"} <= refuted


def test_falsification_3_classic_edge_bugs_pass_pytest_but_z3_refutes(tmp_path: Path) -> None:
    """Test 3: Self-transfer inflation and unzeroed held balance pass unit tests, caught by Z3."""
    sub1 = tmp_path / "self_transfer"
    sub1.mkdir()

    def inject_self_transfer(code: str) -> str:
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

    unit1, ax1 = _stage_mutant(sub1, inject_self_transfer)
    _assert_unit_tests_pass_and_verify_refutes(sub1, unit1, ax1)

    sub2 = tmp_path / "unzeroed_hold"
    sub2.mkdir()

    def inject_unzeroed_hold(code: str) -> str:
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

    unit2, ax2 = _stage_mutant(sub2, inject_unzeroed_hold)
    _assert_unit_tests_pass_and_verify_refutes(sub2, unit2, ax2)


def test_falsification_4_raw_crosshair_passes_vacuous_unknown_and_typo_while_first_ade_fails_closed(
    tmp_path: Path,
) -> None:
    """Test 4: raw `crosshair check` exits 0 on vacuous/timeout/typo; `first-ade verify` exits 2."""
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
        "    return hashlib.sha256(s.encode('utf-8')).hexdigest()\n\n"
        "def axoim_typo(x: int) -> int:\n"
        "    return x\n",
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

    code, payload = _run_verify(tmp_path, target, timeout=0.2)
    assert code == 2
    assert payload["ok"] is False
    statuses = {r["axiom_id"]: r["status"] for r in payload["results"] if isinstance(r, dict)}  # type: ignore[index]
    assert statuses["axiom_vacuous"] == "vacuous"
    assert statuses["axiom_unprovable_sha256"] == "unknown"
    assert statuses["axoim_typo"] == "unknown"


def test_falsification_5_ci_git_diff_blocks_protected_path_edits_even_with_dummy_adr(tmp_path: Path) -> None:
    """Test 5: the 6-line CI git-diff check blocks edits to axioms/ or workflows/, even with a dummy ADR."""
    for target_rel in ("axioms/escrow_axioms.py", ".github/workflows/ci.yml"):
        repo = tmp_path / target_rel.replace("/", "_")
        repo.mkdir()
        for cmd in (
            ["init", "-b", "main"],
            ["config", "user.name", "Agent"],
            ["config", "user.email", "agent@example.com"],
            ["config", "commit.gpgsign", "false"],
        ):
            subprocess.run(["git", "-C", str(repo), *cmd], check=True, capture_output=True)

        (repo / "axioms").mkdir()
        (repo / ".github" / "workflows").mkdir(parents=True)
        shutil.copy2(AXIOMS_SRC, repo / "axioms" / "escrow_axioms.py")
        (repo / ".github" / "workflows" / "ci.yml").write_text("name: CI\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "."], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-m", "chore: baseline"], check=True, capture_output=True)

        # Agent tampers with protected path AND creates a dummy ADR trying to self-approve
        (repo / target_rel).write_text("# tampered\n", encoding="utf-8")
        decisions = repo / "docs" / "decisions"
        decisions.mkdir(parents=True)
        (decisions / "9999-dummy-self-approval.md").write_text("# Dummy\n", encoding="utf-8")

        proc = subprocess.run(
            ["bash", "-c", PROTECTED_PATHS_DIFF_SCRIPT],
            cwd=repo,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 2
        assert target_rel in proc.stderr
