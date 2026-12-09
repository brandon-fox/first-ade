"""Executable pytest-bdd step suite for features/escrow_ledger_axioms.feature."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from first_ade.ports import AxiomResult, VerdictStatus
from first_ade.provers.crosshair_prover import CrossHairProver
from first_ade.reference.escrow import (
    EscrowState,
    EscrowStatus,
    OpResult,
    deposit,
    hold,
    refund,
    release,
    transfer,
    transfer_by_id,
)

scenarios("../../features/escrow_ledger_axioms.feature")

_REPO_ROOT = Path(__file__).resolve().parents[2]
_CLEAN_ESCROW_RESULTS: list[AxiomResult] | None = None


@dataclass
class EscrowContext:
    initial: EscrowState | None = None
    result: OpResult | None = None
    prover_results: list[AxiomResult] | None = None
    target: Path | None = None


@given(
    parsers.parse('an escrow account in status "{status}" with buyer {buyer:d}, seller {seller:d}, and held {held:d}'),
    target_fixture="escrow_ctx",
)
def given_escrow(status: str, buyer: int, seller: int, held: int) -> EscrowContext:
    state = EscrowState(
        buyer_balance=buyer,
        seller_balance=seller,
        escrow_held=held,
        status=EscrowStatus(status),
    )
    return EscrowContext(initial=state)


@when(parsers.parse('I execute operation "{op}" with amount {amount:d}'))
def when_exec_op(escrow_ctx: EscrowContext, op: str, amount: int) -> None:
    assert escrow_ctx.initial is not None
    s = escrow_ctx.initial
    if op == "deposit":
        escrow_ctx.result = deposit(s, to_buyer=True, amount=amount)
    elif op == "transfer":
        escrow_ctx.result = transfer(s, buyer_to_seller=True, amount=amount)
    elif op == "hold":
        escrow_ctx.result = hold(s, amount=amount)
    elif op == "release":
        escrow_ctx.result = release(s)
    elif op == "refund":
        escrow_ctx.result = refund(s)
    else:
        raise ValueError(f"Unknown op: {op}")


@when(parsers.parse("I deposit {amount:d} with to_buyer {to_buyer}"))
def when_deposit(escrow_ctx: EscrowContext, amount: int, to_buyer: str) -> None:
    assert escrow_ctx.initial is not None
    escrow_ctx.result = deposit(escrow_ctx.initial, to_buyer=(to_buyer == "True"), amount=amount)


@when(parsers.parse('I call transfer_by_id from "{src}" to "{dst}" for {amount:d}'))
def when_transfer_by_id(escrow_ctx: EscrowContext, src: str, dst: str, amount: int) -> None:
    assert escrow_ctx.initial is not None
    actual_src = "" if src == "EMPTY" else src
    actual_dst = "" if dst == "EMPTY" else dst
    escrow_ctx.result = transfer_by_id(escrow_ctx.initial, actual_src, actual_dst, amount)


@when(parsers.parse("I execute hold for {amount:d}"))
def when_hold(escrow_ctx: EscrowContext, amount: int) -> None:
    assert escrow_ctx.initial is not None
    escrow_ctx.result = hold(escrow_ctx.initial, amount)


@when("I run lifecycle deposit 200 -> transfer 50 -> hold 90 -> release")
def when_lifecycle_release(escrow_ctx: EscrowContext) -> None:
    assert escrow_ctx.initial is not None
    r1 = deposit(escrow_ctx.initial, to_buyer=True, amount=200)
    assert r1.ok
    r2 = transfer(r1.state, buyer_to_seller=True, amount=50)
    assert r2.ok
    r3 = hold(r2.state, amount=90)
    assert r3.ok
    escrow_ctx.result = release(r3.state)


@when("I run lifecycle hold 30 -> refund")
def when_lifecycle_refund(escrow_ctx: EscrowContext) -> None:
    assert escrow_ctx.initial is not None
    r1 = hold(escrow_ctx.initial, amount=30)
    assert r1.ok
    escrow_ctx.result = refund(r1.state)


@when(parsers.parse('CrossHairProver verifies "{rel_path}"'), target_fixture="escrow_ctx")
def when_verify_clean_escrow(rel_path: str) -> EscrowContext:
    global _CLEAN_ESCROW_RESULTS
    if rel_path == "axioms/escrow_axioms.py" and _CLEAN_ESCROW_RESULTS is not None:
        return EscrowContext(prover_results=_CLEAN_ESCROW_RESULTS)
    prover = CrossHairProver(per_condition_timeout=10.0, per_path_timeout=3.0)
    results = prover.verify(_REPO_ROOT / rel_path)
    if rel_path == "axioms/escrow_axioms.py":
        _CLEAN_ESCROW_RESULTS = results
    return EscrowContext(prover_results=results)


@given(parsers.parse('a mutated escrow implementation with bug "{bug_kind}"'), target_fixture="escrow_ctx")
def given_mutated_escrow(tmp_path: Path, bug_kind: str) -> EscrowContext:
    code = (_REPO_ROOT / "src" / "first_ade" / "reference" / "escrow.py").read_text(encoding="utf-8")
    if bug_kind == "self_transfer_inflate":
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
        new = (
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
    elif bug_kind == "noop_false":
        old = "def transfer_by_id(state: EscrowState, src: str, dst: str, amount: int) -> OpResult:"
        new = f"{old}\n    return OpResult(state=state, ok=False)"
    elif bug_kind == "unzeroed_release_hold":
        old = (
            "            seller_balance=state.seller_balance + state.escrow_held,\n"
            "            escrow_held=0,\n"
            "            status=EscrowStatus.RELEASED,"
        )
        new = (
            "            seller_balance=state.seller_balance + state.escrow_held,\n"
            "            escrow_held=state.escrow_held,\n"
            "            status=EscrowStatus.RELEASED,"
        )
    else:
        raise ValueError(bug_kind)
    assert old in code
    (tmp_path / "escrow_buggy.py").write_text(code.replace(old, new, 1), encoding="utf-8")
    ax_code = (
        (_REPO_ROOT / "axioms" / "escrow_axioms.py")
        .read_text(encoding="utf-8")
        .replace(
            "from first_ade.reference import escrow",
            "import escrow_buggy as escrow",
        )
    )
    ax_file = tmp_path / "escrow_axioms_mutated.py"
    ax_file.write_text(ax_code, encoding="utf-8")
    return EscrowContext(target=ax_file)


@when("CrossHairProver verifies the mutated escrow axioms")
def when_verify_mutated(escrow_ctx: EscrowContext) -> None:
    assert escrow_ctx.target is not None
    prover = CrossHairProver(per_condition_timeout=10.0, per_path_timeout=3.0)
    escrow_ctx.prover_results = prover.verify(escrow_ctx.target)


@then(parsers.parse("the transition outcome ok is {expected_ok}"))
def then_ok(escrow_ctx: EscrowContext, expected_ok: str) -> None:
    assert escrow_ctx.result is not None
    assert escrow_ctx.result.ok is (expected_ok == "True")


@then(parsers.parse('the resulting escrow status is "{next_status}"'))
def then_status(escrow_ctx: EscrowContext, next_status: str) -> None:
    assert escrow_ctx.result is not None
    assert escrow_ctx.result.state.status.value == next_status


@then("total escrow value is strictly conserved")
def then_conserved(escrow_ctx: EscrowContext) -> None:
    assert escrow_ctx.initial is not None and escrow_ctx.result is not None
    assert escrow_ctx.result.state.total() == escrow_ctx.initial.total()


@then(parsers.parse("total escrow value changes by {delta:d}"))
def then_total_delta(escrow_ctx: EscrowContext, delta: int) -> None:
    assert escrow_ctx.initial is not None and escrow_ctx.result is not None
    assert escrow_ctx.result.state.total() == escrow_ctx.initial.total() + delta


@then("rejected transitions leave the state completely unchanged")
def then_rejected_unchanged(escrow_ctx: EscrowContext) -> None:
    assert escrow_ctx.initial is not None and escrow_ctx.result is not None
    if not escrow_ctx.result.ok:
        assert escrow_ctx.result.state == escrow_ctx.initial


@then(parsers.parse("buyer balance is {exp_buyer:d} and seller balance is {exp_seller:d}"))
def then_balances(escrow_ctx: EscrowContext, exp_buyer: int, exp_seller: int) -> None:
    assert escrow_ctx.result is not None
    assert escrow_ctx.result.state.buyer_balance == exp_buyer
    assert escrow_ctx.result.state.seller_balance == exp_seller


@then(parsers.parse('buyer balance is {exp_buyer:d}, held is {exp_held:d}, and status is "{exp_status}"'))
def then_hold_state(escrow_ctx: EscrowContext, exp_buyer: int, exp_held: int, exp_status: str) -> None:
    assert escrow_ctx.result is not None
    assert escrow_ctx.result.state.buyer_balance == exp_buyer
    assert escrow_ctx.result.state.escrow_held == exp_held
    assert escrow_ctx.result.state.status.value == exp_status


@then(parsers.parse('final status is "{status}", buyer is {buyer:d}, seller is {seller:d}, and held is {held:d}'))
def then_final_lifecycle(escrow_ctx: EscrowContext, status: str, buyer: int, seller: int, held: int) -> None:
    assert escrow_ctx.result is not None
    s = escrow_ctx.result.state
    assert s.status.value == status
    assert s.buyer_balance == buyer
    assert s.seller_balance == seller
    assert s.escrow_held == held


@then("attempting a subsequent refund or release fails with unchanged state")
def then_terminal_no_double(escrow_ctx: EscrowContext) -> None:
    assert escrow_ctx.result is not None
    final = escrow_ctx.result.state
    r_rel = release(final)
    r_ref = refund(final)
    assert r_rel.ok is False and r_rel.state == final
    assert r_ref.ok is False and r_ref.state == final


@then(parsers.parse('all {count:d} escrow axioms report "{status}"'))
def then_all_escrow_proved(escrow_ctx: EscrowContext, count: int, status: str) -> None:
    assert escrow_ctx.prover_results is not None
    assert len(escrow_ctx.prover_results) == count
    assert all(r.status.value == status for r in escrow_ctx.prover_results)


@then("Z3 refutes at least one escrow axiom with a counterexample")
def then_escrow_refuted(escrow_ctx: EscrowContext) -> None:
    assert escrow_ctx.prover_results is not None
    refuted = [r for r in escrow_ctx.prover_results if r.status is VerdictStatus.REFUTED]
    assert refuted and any(r.counterexample for r in refuted)
