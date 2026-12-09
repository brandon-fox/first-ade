"""Human-owned mathematical axioms for FastAPI service decision cores."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parents[3])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import icontract  # noqa: E402

from tests.bdd.domains.fastapi_patterns import (  # noqa: E402
    AuthDecision,
    CheckoutResult,
    PageSlice,
    RateLimitDecision,
    authorize_request,
    compute_checkout,
    compute_page,
    consume_tokens,
)


def _check_rate_limit(tokens: int, capacity: int, refill: int, cost: int, result: RateLimitDecision) -> bool:
    available = min(capacity, tokens + refill)
    expected_allowed = cost > 0 and available >= cost
    expected_remaining = available - cost if expected_allowed else available
    return (
        0 <= result.remaining <= capacity
        and result.allowed == expected_allowed
        and result.remaining == expected_remaining
    )


@icontract.require(lambda tokens, capacity, refill: capacity > 0 and 0 <= tokens <= capacity and refill >= 0)
@icontract.ensure(
    lambda tokens, capacity, refill, cost, result: _check_rate_limit(tokens, capacity, refill, cost, result)
)
def axiom_fastapi_rate_limiter(tokens: int, capacity: int, refill: int, cost: int) -> RateLimitDecision:
    """Rate limiter never exceeds capacity, rejects non-positive cost, and enforces liveness."""
    return consume_tokens(tokens, capacity, refill, cost)


def _check_rbac(
    user_tenant: int,
    resource_tenant: int,
    role_level: int,
    is_suspended: bool,
    action_level: int,
    is_superadmin: bool,
    result: AuthDecision,
) -> bool:
    expected = (not is_suspended) and (is_superadmin or (user_tenant == resource_tenant and role_level >= action_level))
    return result.allowed == expected and ((not is_suspended) or (not result.allowed))


@icontract.require(
    lambda user_tenant, resource_tenant, role_level, action_level: (
        user_tenant > 0 and resource_tenant > 0 and role_level >= 0 and action_level >= 0
    )
)
@icontract.ensure(
    lambda user_tenant, resource_tenant, role_level, is_suspended, action_level, is_superadmin, result: _check_rbac(
        user_tenant, resource_tenant, role_level, is_suspended, action_level, is_superadmin, result
    )
)
def axiom_fastapi_rbac_isolation(
    user_tenant: int,
    resource_tenant: int,
    role_level: int,
    is_suspended: bool,
    action_level: int,
    is_superadmin: bool,
) -> AuthDecision:
    """Suspended users are always denied and tenant/role boundaries hold across all inputs."""
    return authorize_request(user_tenant, resource_tenant, role_level, is_suspended, action_level, is_superadmin)


@icontract.require(
    lambda subtotal_cents, pct_discount, flat_discount_cents, tax_bps: (
        subtotal_cents >= 0 and 0 <= pct_discount <= 100 and flat_discount_cents >= 0 and 0 <= tax_bps <= 5000
    )
)
@icontract.ensure(
    lambda subtotal_cents, result: (
        result.ok
        and 0 <= result.tax_cents
        and 0 <= result.payable_cents <= subtotal_cents + result.tax_cents
        and (subtotal_cents != 0 or result.payable_cents == 0)
    )
)
def axiom_fastapi_checkout_bounds(
    subtotal_cents: int,
    pct_discount: int,
    flat_discount_cents: int,
    tax_bps: int,
) -> CheckoutResult:
    """Checkout discounts never produce negative payables and zero subtotals charge zero."""
    return compute_checkout(subtotal_cents, pct_discount, flat_discount_cents, tax_bps)


@icontract.require(
    lambda total_items, offset, limit, max_limit: total_items >= 0 and offset >= 0 and limit > 0 and max_limit > 0
)
@icontract.ensure(
    lambda total_items, offset, limit, max_limit, result: (
        result.ok
        and 0 <= result.count <= min(limit, max_limit)
        and (offset < total_items or (result.count == 0 and not result.has_more))
        and (offset >= total_items or (result.start + result.count <= total_items))
    )
)
def axiom_fastapi_pagination_bounds(total_items: int, offset: int, limit: int, max_limit: int) -> PageSlice:
    """Pagination slices obey effective limits and never read past total_items."""
    return compute_page(total_items, offset, limit, max_limit)
