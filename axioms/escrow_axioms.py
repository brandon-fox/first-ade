"""Human-owned mathematical axioms (safety + liveness) for the escrow reference domain.

Verified across all inputs via `first-ade verify axioms/`. Every public function in
this module is checked; helpers must be prefixed with `_`.
"""

from __future__ import annotations

import icontract

from first_ade.reference import escrow
from first_ade.reference.escrow import EscrowState, EscrowStatus, OpResult


def _valid_state(buyer_balance: int, seller_balance: int, escrow_held: int, status_code: int) -> bool:
    return (
        buyer_balance >= 0
        and seller_balance >= 0
        and escrow_held >= 0
        and 0 <= status_code <= 3
        and (status_code == 1 or escrow_held == 0)
    )


def _make_state(buyer_balance: int, seller_balance: int, escrow_held: int, status_code: int) -> EscrowState:
    statuses = (EscrowStatus.OPEN, EscrowStatus.HELD, EscrowStatus.RELEASED, EscrowStatus.REFUNDED)
    return EscrowState(
        buyer_balance=buyer_balance,
        seller_balance=seller_balance,
        escrow_held=escrow_held,
        status=statuses[status_code],
    )


def _check_transfer_post(
    src_is_buyer: bool,
    dst_is_buyer: bool,
    amount: int,
    result: tuple[EscrowState, OpResult],
) -> bool:
    old, res = result
    conserved = (
        res.state.total() == old.total()
        and res.state.buyer_balance >= 0
        and res.state.seller_balance >= 0
        and res.state.escrow_held >= 0
    )
    src_bal = old.buyer_balance if src_is_buyer else old.seller_balance
    expected_ok = amount > 0 and amount <= src_bal
    if not conserved or res.ok != expected_ok:
        return False
    if not expected_ok:
        return True
    if src_is_buyer == dst_is_buyer:
        return res.state == old
    if src_is_buyer and not dst_is_buyer:
        return (
            res.state.buyer_balance == old.buyer_balance - amount
            and res.state.seller_balance == old.seller_balance + amount
            and res.state.escrow_held == old.escrow_held
            and res.state.status == old.status
        )
    return (
        res.state.buyer_balance == old.buyer_balance + amount
        and res.state.seller_balance == old.seller_balance - amount
        and res.state.escrow_held == old.escrow_held
        and res.state.status == old.status
    )


def _check_hold_post(amount: int, result: tuple[EscrowState, OpResult]) -> bool:
    old, res = result
    conserved = (
        res.state.total() == old.total()
        and res.state.buyer_balance >= 0
        and res.state.seller_balance >= 0
        and res.state.escrow_held >= 0
    )
    expected_ok = old.status == EscrowStatus.OPEN and amount > 0 and amount <= old.buyer_balance
    if not conserved or res.ok != expected_ok:
        return False
    if not expected_ok:
        return True
    return (
        res.state.status == EscrowStatus.HELD
        and res.state.escrow_held == amount
        and res.state.buyer_balance == old.buyer_balance - amount
        and res.state.seller_balance == old.seller_balance
    )


@icontract.require(
    lambda buyer_balance, seller_balance, escrow_held, status_code: _valid_state(
        buyer_balance, seller_balance, escrow_held, status_code
    )
)
@icontract.ensure(
    lambda src_is_buyer, dst_is_buyer, amount, result: _check_transfer_post(src_is_buyer, dst_is_buyer, amount, result)
)
def axiom_transfer_conservation(
    buyer_balance: int,
    seller_balance: int,
    escrow_held: int,
    status_code: int,
    src_is_buyer: bool,
    dst_is_buyer: bool,
    amount: int,
) -> tuple[EscrowState, OpResult]:
    """Transfer conserves value, enforces non-negativity, and executes valid transfers."""
    state = _make_state(buyer_balance, seller_balance, escrow_held, status_code)
    src = "buyer" if src_is_buyer else "seller"
    dst = "buyer" if dst_is_buyer else "seller"
    return state, escrow.transfer_by_id(state, src, dst, amount)


@icontract.require(
    lambda buyer_balance, seller_balance, escrow_held, status_code: _valid_state(
        buyer_balance, seller_balance, escrow_held, status_code
    )
)
@icontract.ensure(lambda amount, result: _check_hold_post(amount, result))
def axiom_hold_conservation(
    buyer_balance: int,
    seller_balance: int,
    escrow_held: int,
    status_code: int,
    amount: int,
) -> tuple[EscrowState, OpResult]:
    """Hold conserves value, enforces non-negativity, and transitions OPEN -> HELD when valid."""
    state = _make_state(buyer_balance, seller_balance, escrow_held, status_code)
    return state, escrow.hold(state, amount)


@icontract.require(
    lambda buyer_balance, seller_balance, escrow_held, status_code: _valid_state(
        buyer_balance, seller_balance, escrow_held, status_code
    )
)
@icontract.ensure(
    lambda result: (
        result[1].state.total() == result[0].total()
        and result[1].state.buyer_balance >= 0
        and result[1].state.seller_balance >= 0
        and result[1].state.escrow_held >= 0
        and (
            (not result[1].ok and result[0].status != EscrowStatus.HELD)
            or (
                result[1].ok
                and result[0].status == EscrowStatus.HELD
                and result[1].state.status == EscrowStatus.RELEASED
                and result[1].state.escrow_held == 0
                and result[1].state.seller_balance == result[0].seller_balance + result[0].escrow_held
                and result[1].state.buyer_balance == result[0].buyer_balance
            )
        )
    )
)
def axiom_release_conservation_and_finality(
    buyer_balance: int,
    seller_balance: int,
    escrow_held: int,
    status_code: int,
) -> tuple[EscrowState, OpResult]:
    """Release conserves value, credits seller, zeros held funds, and prevents double-release."""
    state = _make_state(buyer_balance, seller_balance, escrow_held, status_code)
    return state, escrow.release(state)


@icontract.require(
    lambda buyer_balance, seller_balance, escrow_held, status_code: _valid_state(
        buyer_balance, seller_balance, escrow_held, status_code
    )
)
@icontract.ensure(
    lambda result: (
        result[1].state.total() == result[0].total()
        and result[1].state.buyer_balance >= 0
        and result[1].state.seller_balance >= 0
        and result[1].state.escrow_held >= 0
        and (
            (not result[1].ok and result[0].status != EscrowStatus.HELD)
            or (
                result[1].ok
                and result[0].status == EscrowStatus.HELD
                and result[1].state.status == EscrowStatus.REFUNDED
                and result[1].state.escrow_held == 0
                and result[1].state.buyer_balance == result[0].buyer_balance + result[0].escrow_held
                and result[1].state.seller_balance == result[0].seller_balance
            )
        )
    )
)
def axiom_refund_conservation_and_finality(
    buyer_balance: int,
    seller_balance: int,
    escrow_held: int,
    status_code: int,
) -> tuple[EscrowState, OpResult]:
    """Refund conserves value, restores buyer, zeros held funds, and prevents double-refund."""
    state = _make_state(buyer_balance, seller_balance, escrow_held, status_code)
    return state, escrow.refund(state)


@icontract.require(
    lambda buyer_balance, seller_balance, escrow_held, status_code, op_code: (
        _valid_state(buyer_balance, seller_balance, escrow_held, status_code) and 0 <= op_code <= 4
    )
)
@icontract.ensure(lambda result: result[1].ok or result[1].state == result[0])
def axiom_rejected_op_preserves_state(
    buyer_balance: int,
    seller_balance: int,
    escrow_held: int,
    status_code: int,
    op_code: int,
    flag: bool,
    amount: int,
) -> tuple[EscrowState, OpResult]:
    """Any rejected transition leaves EscrowState completely unchanged."""
    state = _make_state(buyer_balance, seller_balance, escrow_held, status_code)
    if op_code == 0:
        res = escrow.deposit(state, flag, amount)
    elif op_code == 1:
        res = escrow.transfer(state, flag, amount)
    elif op_code == 2:
        res = escrow.hold(state, amount)
    elif op_code == 3:
        res = escrow.release(state)
    else:
        res = escrow.refund(state)
    return state, res
