"""Pure-Python escrow and credit ledger reference domain."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class EscrowStatus(str, Enum):
    """Lifecycle states for an escrow account."""

    OPEN = "open"
    HELD = "held"
    RELEASED = "released"
    REFUNDED = "refunded"


@dataclass(frozen=True)
class EscrowState:
    """Immutable snapshot of buyer, seller, and escrowed balances."""

    buyer_balance: int
    seller_balance: int
    escrow_held: int
    status: EscrowStatus = EscrowStatus.OPEN

    def total(self) -> int:
        """Return total credits across buyer, seller, and escrow."""
        return self.buyer_balance + self.seller_balance + self.escrow_held


@dataclass(frozen=True)
class OpResult:
    """Outcome of a single pure state transition."""

    state: EscrowState
    ok: bool


def deposit(state: EscrowState, to_buyer: bool, amount: int) -> OpResult:
    """Credit positive external funds to buyer or seller."""
    if amount <= 0:
        return OpResult(state=state, ok=False)
    if to_buyer:
        return OpResult(
            state=EscrowState(
                buyer_balance=state.buyer_balance + amount,
                seller_balance=state.seller_balance,
                escrow_held=state.escrow_held,
                status=state.status,
            ),
            ok=True,
        )
    return OpResult(
        state=EscrowState(
            buyer_balance=state.buyer_balance,
            seller_balance=state.seller_balance + amount,
            escrow_held=state.escrow_held,
            status=state.status,
        ),
        ok=True,
    )


def transfer(state: EscrowState, buyer_to_seller: bool, amount: int) -> OpResult:
    """Transfer positive funds between buyer and seller."""
    return transfer_by_id(
        state,
        src="buyer" if buyer_to_seller else "seller",
        dst="seller" if buyer_to_seller else "buyer",
        amount=amount,
    )


def transfer_by_id(state: EscrowState, src: str, dst: str, amount: int) -> OpResult:
    """Transfer positive funds between named parties ('buyer' or 'seller')."""
    if src not in ("buyer", "seller") or dst not in ("buyer", "seller"):
        return OpResult(state=state, ok=False)
    if amount <= 0:
        return OpResult(state=state, ok=False)
    src_bal = state.buyer_balance if src == "buyer" else state.seller_balance
    if src_bal < amount:
        return OpResult(state=state, ok=False)
    if src == dst:
        return OpResult(state=state, ok=True)
    if src == "buyer":
        return OpResult(
            state=EscrowState(
                buyer_balance=state.buyer_balance - amount,
                seller_balance=state.seller_balance + amount,
                escrow_held=state.escrow_held,
                status=state.status,
            ),
            ok=True,
        )
    return OpResult(
        state=EscrowState(
            buyer_balance=state.buyer_balance + amount,
            seller_balance=state.seller_balance - amount,
            escrow_held=state.escrow_held,
            status=state.status,
        ),
        ok=True,
    )


def hold(state: EscrowState, amount: int) -> OpResult:
    """Move positive funds from buyer balance into escrow while OPEN."""
    if state.status is not EscrowStatus.OPEN:
        return OpResult(state=state, ok=False)
    if amount <= 0 or state.buyer_balance < amount:
        return OpResult(state=state, ok=False)
    return OpResult(
        state=EscrowState(
            buyer_balance=state.buyer_balance - amount,
            seller_balance=state.seller_balance,
            escrow_held=state.escrow_held + amount,
            status=EscrowStatus.HELD,
        ),
        ok=True,
    )


def release(state: EscrowState) -> OpResult:
    """Release all held escrow funds to the seller once HELD."""
    if state.status is not EscrowStatus.HELD:
        return OpResult(state=state, ok=False)
    return OpResult(
        state=EscrowState(
            buyer_balance=state.buyer_balance,
            seller_balance=state.seller_balance + state.escrow_held,
            escrow_held=0,
            status=EscrowStatus.RELEASED,
        ),
        ok=True,
    )


def refund(state: EscrowState) -> OpResult:
    """Refund all held escrow funds back to the buyer once HELD."""
    if state.status is not EscrowStatus.HELD:
        return OpResult(state=state, ok=False)
    return OpResult(
        state=EscrowState(
            buyer_balance=state.buyer_balance + state.escrow_held,
            seller_balance=state.seller_balance,
            escrow_held=0,
            status=EscrowStatus.REFUNDED,
        ),
        ok=True,
    )
