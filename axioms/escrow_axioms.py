"""Human-owned mathematical axioms for the escrow reference domain.

Verified across all inputs via `first-ade verify axioms/`. Protected from
unauthorized edits via `first-ade guard` and `.claude/settings.json`.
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
    )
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
    """Transfer conserves total value and non-negative balances across all inputs."""
    state = _make_state(buyer_balance, seller_balance, escrow_held, status_code)
    src = "buyer" if src_is_buyer else "seller"
    dst = "buyer" if dst_is_buyer else "seller"
    return state, escrow.transfer_by_id(state, src, dst, amount)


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
            (not result[1].ok)
            or (result[0].status == EscrowStatus.OPEN and result[1].state.status == EscrowStatus.HELD)
        )
    )
)
def axiom_hold_conservation(
    buyer_balance: int,
    seller_balance: int,
    escrow_held: int,
    status_code: int,
    amount: int,
) -> tuple[EscrowState, OpResult]:
    """Hold conserves total value, enforces non-negativity, and only transitions OPEN -> HELD."""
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
    """Release conserves total value, zeros held funds, and prevents double-release."""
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
    """Refund conserves total value, zeros held funds, and prevents double-refund."""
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
