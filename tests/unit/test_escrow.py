"""Example-based unit tests for the escrow reference domain."""

from __future__ import annotations

from first_ade.reference.escrow import (
    EscrowState,
    EscrowStatus,
    deposit,
    hold,
    refund,
    release,
    transfer,
    transfer_by_id,
)


def test_deposit_positive_updates_target_party() -> None:
    state = EscrowState(buyer_balance=10, seller_balance=5, escrow_held=0)
    res_buyer = deposit(state, to_buyer=True, amount=25)
    assert res_buyer.ok is True
    assert res_buyer.state.buyer_balance == 35
    assert res_buyer.state.seller_balance == 5

    res_seller = deposit(state, to_buyer=False, amount=15)
    assert res_seller.ok is True
    assert res_seller.state.seller_balance == 20


def test_deposit_zero_is_rejected() -> None:
    state = EscrowState(buyer_balance=10, seller_balance=5, escrow_held=0)
    res = deposit(state, to_buyer=True, amount=0)
    assert res.ok is False
    assert res.state == state


def test_transfer_between_buyer_and_seller() -> None:
    state = EscrowState(buyer_balance=100, seller_balance=20, escrow_held=0)
    res = transfer(state, buyer_to_seller=True, amount=40)
    assert res.ok is True
    assert res.state.buyer_balance == 60
    assert res.state.seller_balance == 60

    back = transfer_by_id(res.state, src="seller", dst="buyer", amount=10)
    assert back.ok is True
    assert back.state.buyer_balance == 70
    assert back.state.seller_balance == 50


def test_transfer_rejects_zero_unknown_party_and_insufficient_balance() -> None:
    state = EscrowState(buyer_balance=10, seller_balance=5, escrow_held=0)
    assert transfer_by_id(state, src="buyer", dst="seller", amount=0).ok is False
    assert transfer_by_id(state, src="buyer", dst="seller", amount=50).ok is False
    assert transfer_by_id(state, src="nobody", dst="seller", amount=5).ok is False


def test_hold_and_release_lifecycle() -> None:
    state = EscrowState(buyer_balance=100, seller_balance=0, escrow_held=0)
    held = hold(state, amount=40)
    assert held.ok is True
    assert held.state.buyer_balance == 60
    assert held.state.status is EscrowStatus.HELD

    released = release(held.state)
    assert released.ok is True
    assert released.state.seller_balance == 40
    assert released.state.status is EscrowStatus.RELEASED
    assert release(released.state).ok is False


def test_hold_and_refund_lifecycle() -> None:
    state = EscrowState(buyer_balance=100, seller_balance=0, escrow_held=0)
    held = hold(state, amount=30)
    assert held.ok is True

    refunded = refund(held.state)
    assert refunded.ok is True
    assert refunded.state.buyer_balance == 100
    assert refunded.state.escrow_held == 0
    assert refunded.state.status is EscrowStatus.REFUNDED
    assert refund(refunded.state).ok is False
