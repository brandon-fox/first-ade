"""Pure-Python decision cores for high-stakes domains where axiom proofs add clear net value."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class FeeSettlementResult:
    """Outcome of a fee-split peer credit transfer."""

    ok: bool
    sender_bal: int
    receiver_bal: int
    treasury_bal: int


@dataclass(frozen=True)
class HitProbability:
    """Exact rational probability (hit_num / denom) on a 6-sided die."""

    hit_num: int
    miss_num: int
    denom: int = 6


@dataclass(frozen=True)
class IdempotentCreditResult:
    """Outcome of an idempotent credit application."""

    applied_now: bool
    balance: int


def settle_credit_transfer(
    sender_bal: int,
    receiver_bal: int,
    treasury_bal: int,
    amount: int,
    fee_bps: int,
) -> FeeSettlementResult:
    """Settle a peer transfer with remainder-preserving treasury fee split (zero dust loss)."""
    if sender_bal < 0 or receiver_bal < 0 or treasury_bal < 0 or amount <= 0 or sender_bal < amount:
        return FeeSettlementResult(
            ok=False,
            sender_bal=sender_bal,
            receiver_bal=receiver_bal,
            treasury_bal=treasury_bal,
        )
    if fee_bps < 0 or fee_bps > 10_000:
        return FeeSettlementResult(
            ok=False,
            sender_bal=sender_bal,
            receiver_bal=receiver_bal,
            treasury_bal=treasury_bal,
        )
    fee = (amount * fee_bps) // 10_000
    receiver_gain = amount - fee
    return FeeSettlementResult(
        ok=True,
        sender_bal=sender_bal - amount,
        receiver_bal=receiver_bal + receiver_gain,
        treasury_bal=treasury_bal + fee,
    )


def d6_hit_probability(target_roll: int, modifier: int) -> HitProbability:
    """Compute exact d6 hit probability; natural 1 always misses and natural 6 always hits."""
    effective_target = min(6, max(2, target_roll - modifier))
    hit_num = 7 - effective_target
    return HitProbability(hit_num=hit_num, miss_num=6 - hit_num, denom=6)


def authorize_agent_action(
    is_protected_path: bool,
    is_write_action: bool,
    is_read_only_mode: bool,
    has_human_override: bool,
) -> bool:
    """Enforce capability sandbox lattice for autonomous agent file actions."""
    if is_read_only_mode and is_write_action:
        return False
    if is_protected_path and is_write_action and not has_human_override:
        return False
    return True


def compute_safe_dose_mg(
    weight_kg: int,
    mg_per_kg: int,
    max_single_mg: int,
    max_daily_mg: int,
    already_given_mg: int,
) -> int:
    """Clamp weight-based dose against single-administration and daily safety ceilings."""
    if (
        weight_kg <= 0
        or mg_per_kg <= 0
        or max_single_mg <= 0
        or max_daily_mg < max_single_mg
        or already_given_mg < 0
        or already_given_mg >= max_daily_mg
    ):
        return 0
    raw_dose = weight_kg * mg_per_kg
    remaining_daily = max_daily_mg - already_given_mg
    return min(raw_dose, max_single_mg, remaining_daily)


def apply_idempotent_credit(balance: int, amount: int, already_applied: bool) -> IdempotentCreditResult:
    """Credit positive funds at most once for an idempotency key."""
    if balance < 0 or amount <= 0 or already_applied:
        return IdempotentCreditResult(applied_now=False, balance=balance)
    return IdempotentCreditResult(applied_now=True, balance=balance + amount)
