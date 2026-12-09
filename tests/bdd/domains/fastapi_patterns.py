"""Pure-Python decision cores representative of production FastAPI services."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RateLimitDecision:
    """Outcome of a token-bucket rate-limit check."""

    allowed: bool
    remaining: int


@dataclass(frozen=True)
class AuthDecision:
    """Outcome of a multi-tenant RBAC authorization check."""

    allowed: bool


@dataclass(frozen=True)
class CheckoutResult:
    """Outcome of a checkout discount and basis-points tax calculation."""

    ok: bool
    payable_cents: int
    tax_cents: int


@dataclass(frozen=True)
class PageSlice:
    """Bounded pagination slice parameters."""

    ok: bool
    start: int
    count: int
    has_more: bool


def consume_tokens(tokens: int, capacity: int, refill: int, cost: int) -> RateLimitDecision:
    """Refill a token bucket up to capacity, then consume cost if available."""
    if capacity <= 0 or tokens < 0 or tokens > capacity or refill < 0:
        return RateLimitDecision(allowed=False, remaining=0)
    available = min(capacity, tokens + refill)
    if cost <= 0 or available < cost:
        return RateLimitDecision(allowed=False, remaining=available)
    return RateLimitDecision(allowed=True, remaining=available - cost)


def authorize_request(
    user_tenant: int,
    resource_tenant: int,
    role_level: int,
    is_suspended: bool,
    action_level: int,
    is_superadmin: bool,
) -> AuthDecision:
    """Enforce suspension, tenant isolation, and minimum role level."""
    if is_suspended or user_tenant <= 0 or resource_tenant <= 0 or role_level < 0 or action_level < 0:
        return AuthDecision(allowed=False)
    if is_superadmin:
        return AuthDecision(allowed=True)
    if user_tenant != resource_tenant or role_level < action_level:
        return AuthDecision(allowed=False)
    return AuthDecision(allowed=True)


def compute_checkout(
    subtotal_cents: int,
    pct_discount: int,
    flat_discount_cents: int,
    tax_bps: int,
) -> CheckoutResult:
    """Apply percentage discount, clamped flat discount, and basis-points tax."""
    if (
        subtotal_cents < 0
        or pct_discount < 0
        or pct_discount > 100
        or flat_discount_cents < 0
        or tax_bps < 0
        or tax_bps > 5000
    ):
        return CheckoutResult(ok=False, payable_cents=0, tax_cents=0)
    after_pct = subtotal_cents - (subtotal_cents * pct_discount) // 100
    discounted = max(0, after_pct - flat_discount_cents)
    tax_cents = (discounted * tax_bps) // 10_000
    return CheckoutResult(ok=True, payable_cents=discounted + tax_cents, tax_cents=tax_cents)


def compute_page(total_items: int, offset: int, limit: int, max_limit: int) -> PageSlice:
    """Clamp pagination limits and compute exact slice boundaries."""
    if total_items < 0 or offset < 0 or limit <= 0 or max_limit <= 0:
        return PageSlice(ok=False, start=0, count=0, has_more=False)
    effective_limit = min(limit, max_limit)
    if offset >= total_items:
        return PageSlice(ok=True, start=offset, count=0, has_more=False)
    count = min(effective_limit, total_items - offset)
    has_more = (offset + count) < total_items
    return PageSlice(ok=True, start=offset, count=count, has_more=has_more)
