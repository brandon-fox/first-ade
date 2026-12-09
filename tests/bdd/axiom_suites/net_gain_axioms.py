"""Human-owned mathematical axioms for high-stakes net-gain application cores."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parents[3])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import icontract  # noqa: E402

from tests.bdd.domains.net_gain_apps import (  # noqa: E402
    FeeSettlementResult,
    HitProbability,
    IdempotentCreditResult,
    apply_idempotent_credit,
    authorize_agent_action,
    compute_safe_dose_mg,
    d6_hit_probability,
    settle_credit_transfer,
)


def _check_fee_split(
    sender_bal: int,
    receiver_bal: int,
    treasury_bal: int,
    amount: int,
    fee_bps: int,
    result: FeeSettlementResult,
) -> bool:
    total_before = sender_bal + receiver_bal + treasury_bal
    total_after = result.sender_bal + result.receiver_bal + result.treasury_bal
    expected_ok = amount > 0 and amount <= sender_bal and 0 <= fee_bps <= 10_000
    if result.ok != expected_ok or total_after != total_before:
        return False
    if result.sender_bal < 0 or result.receiver_bal < 0 or result.treasury_bal < 0:
        return False
    if not expected_ok:
        return (
            result.sender_bal == sender_bal
            and result.receiver_bal == receiver_bal
            and result.treasury_bal == treasury_bal
        )
    return (result.receiver_bal - receiver_bal) + (result.treasury_bal - treasury_bal) == amount


@icontract.require(
    lambda sender_bal, receiver_bal, treasury_bal: sender_bal >= 0 and receiver_bal >= 0 and treasury_bal >= 0
)
@icontract.ensure(
    lambda sender_bal, receiver_bal, treasury_bal, amount, fee_bps, result: _check_fee_split(
        sender_bal, receiver_bal, treasury_bal, amount, fee_bps, result
    )
)
def axiom_fee_split_zero_dust_conservation(
    sender_bal: int,
    receiver_bal: int,
    treasury_bal: int,
    amount: int,
    fee_bps: int,
) -> FeeSettlementResult:
    """Peer credit fee settlement preserves exact integer totals with zero rounding dust lost."""
    return settle_credit_transfer(sender_bal, receiver_bal, treasury_bal, amount, fee_bps)


@icontract.require(lambda target_roll, mod_a, mod_b: 2 <= target_roll <= 6 and mod_b >= mod_a)
@icontract.ensure(
    lambda result: (
        1 <= result[0].hit_num <= 5
        and result[0].hit_num + result[0].miss_num == 6
        and 1 <= result[1].hit_num <= 5
        and result[1].hit_num + result[1].miss_num == 6
        and result[1].hit_num >= result[0].hit_num
    )
)
def axiom_d6_probability_conservation_and_monotonicity(
    target_roll: int,
    mod_a: int,
    mod_b: int,
) -> tuple[HitProbability, HitProbability]:
    """d6 probabilities conserve 6/6, obey natural-1/6 bounds, and increase monotonically with modifier."""
    return d6_hit_probability(target_roll, mod_a), d6_hit_probability(target_roll, mod_b)


@icontract.ensure(
    lambda is_protected_path, is_write_action, is_read_only_mode, has_human_override, result: (
        ((not (is_read_only_mode and is_write_action)) or (not result))
        and ((not (is_protected_path and is_write_action and not has_human_override)) or (not result))
        and ((not (not is_write_action)) or result)
        and ((not (not is_protected_path and not is_read_only_mode)) or result)
    )
)
def axiom_agent_capability_sandbox(
    is_protected_path: bool,
    is_write_action: bool,
    is_read_only_mode: bool,
    has_human_override: bool,
) -> bool:
    """Autonomous agent sandbox blocks read-only writes and unprotected-override protected writes."""
    return authorize_agent_action(is_protected_path, is_write_action, is_read_only_mode, has_human_override)


@icontract.require(
    lambda weight_kg, mg_per_kg, max_single_mg, max_daily_mg, already_given_mg: (
        weight_kg > 0
        and mg_per_kg > 0
        and max_single_mg > 0
        and max_daily_mg >= max_single_mg
        and 0 <= already_given_mg <= max_daily_mg
    )
)
@icontract.ensure(
    lambda max_single_mg, max_daily_mg, already_given_mg, result: (
        0 <= result <= max_single_mg and already_given_mg + result <= max_daily_mg
    )
)
def axiom_clinical_dosage_safety_ceiling(
    weight_kg: int,
    mg_per_kg: int,
    max_single_mg: int,
    max_daily_mg: int,
    already_given_mg: int,
) -> int:
    """Weight-based dosage clamping never exceeds single-dose or cumulative daily maximums."""
    return compute_safe_dose_mg(weight_kg, mg_per_kg, max_single_mg, max_daily_mg, already_given_mg)


@icontract.require(lambda balance: balance >= 0)
@icontract.ensure(
    lambda balance, amount, already_applied, result: (
        (not already_applied or (not result.applied_now and result.balance == balance))
        and ((already_applied or amount <= 0) or (result.applied_now and result.balance == balance + amount))
        and (amount > 0 or (not result.applied_now and result.balance == balance))
    )
)
def axiom_idempotent_credit_once_only(
    balance: int,
    amount: int,
    already_applied: bool,
) -> IdempotentCreditResult:
    """Idempotent credit replay leaves balance strictly unchanged and applies fresh positive credits once."""
    return apply_idempotent_credit(balance, amount, already_applied)
