"""Pure-Python decision cores modeling canonical Spring Boot enterprise patterns."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class OrderStatus(str, Enum):
    """Order fulfillment saga lifecycle states."""

    CREATED = "created"
    PAID = "paid"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


class OrderEvent(str, Enum):
    """Events processed by the order fulfillment state machine."""

    PAY = "pay"
    SHIP = "ship"
    DELIVER = "deliver"
    CANCEL = "cancel"
    REFUND = "refund"


@dataclass(frozen=True)
class OrderTransition:
    """Outcome of processing a single order saga event."""

    ok: bool
    next_status: OrderStatus


class CircuitState(str, Enum):
    """Resilience4j-style circuit breaker states."""

    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass(frozen=True)
class CircuitDecision:
    """Outcome of stepping a circuit breaker."""

    allow_call: bool
    next_state: CircuitState
    next_failures: int


@dataclass(frozen=True)
class StockState:
    """Optimistic inventory reservation balances."""

    available: int
    reserved: int

    def total(self) -> int:
        """Return total physical inventory across available and reserved stock."""
        return self.available + self.reserved


@dataclass(frozen=True)
class StockResult:
    """Outcome of a stock transition."""

    ok: bool
    state: StockState


_ORDER_TRANSITIONS: dict[tuple[OrderStatus, OrderEvent], OrderStatus] = {
    (OrderStatus.CREATED, OrderEvent.PAY): OrderStatus.PAID,
    (OrderStatus.CREATED, OrderEvent.CANCEL): OrderStatus.CANCELLED,
    (OrderStatus.PAID, OrderEvent.SHIP): OrderStatus.SHIPPED,
    (OrderStatus.PAID, OrderEvent.CANCEL): OrderStatus.REFUNDED,
    (OrderStatus.PAID, OrderEvent.REFUND): OrderStatus.REFUNDED,
    (OrderStatus.SHIPPED, OrderEvent.DELIVER): OrderStatus.DELIVERED,
    (OrderStatus.DELIVERED, OrderEvent.REFUND): OrderStatus.REFUNDED,
}


def transition_order(status: OrderStatus, event: OrderEvent) -> OrderTransition:
    """Execute a legal order saga transition or reject without changing status."""
    target = _ORDER_TRANSITIONS.get((status, event))
    if target is None:
        return OrderTransition(ok=False, next_status=status)
    return OrderTransition(ok=True, next_status=target)


def compute_backoff_ms(attempt: int, base_ms: int, max_ms: int) -> int:
    """Compute bounded exponential retry backoff delay in milliseconds."""
    if base_ms <= 0 or max_ms < base_ms:
        return 0
    capped_attempt = 0 if attempt < 0 else (16 if attempt > 16 else attempt)
    return min(max_ms, base_ms * (1 << capped_attempt))


def step_circuit_breaker(
    state: CircuitState,
    failures: int,
    threshold: int,
    cooldown_elapsed: bool,
    call_succeeded: bool,
) -> CircuitDecision:
    """Step a Resilience4j-style circuit breaker through CLOSED/OPEN/HALF_OPEN."""
    if threshold <= 0 or failures < 0:
        return CircuitDecision(allow_call=False, next_state=CircuitState.OPEN, next_failures=max(0, failures))
    if state is CircuitState.OPEN:
        if not cooldown_elapsed:
            return CircuitDecision(allow_call=False, next_state=CircuitState.OPEN, next_failures=failures)
        if call_succeeded:
            return CircuitDecision(allow_call=True, next_state=CircuitState.CLOSED, next_failures=0)
        return CircuitDecision(allow_call=True, next_state=CircuitState.OPEN, next_failures=failures + 1)
    if state is CircuitState.HALF_OPEN:
        if call_succeeded:
            return CircuitDecision(allow_call=True, next_state=CircuitState.CLOSED, next_failures=0)
        return CircuitDecision(allow_call=True, next_state=CircuitState.OPEN, next_failures=failures + 1)
    if call_succeeded:
        return CircuitDecision(allow_call=True, next_state=CircuitState.CLOSED, next_failures=0)
    next_failures = failures + 1
    next_state = CircuitState.OPEN if next_failures >= threshold else CircuitState.CLOSED
    return CircuitDecision(allow_call=True, next_state=next_state, next_failures=next_failures)


def reserve_stock(state: StockState, qty: int) -> StockResult:
    """Move positive available units into reserved inventory."""
    if qty <= 0 or state.available < qty or state.reserved < 0:
        return StockResult(ok=False, state=state)
    return StockResult(
        ok=True,
        state=StockState(available=state.available - qty, reserved=state.reserved + qty),
    )


def commit_stock(state: StockState, qty: int) -> StockResult:
    """Finalize shipment by consuming positive reserved units."""
    if qty <= 0 or state.reserved < qty or state.available < 0:
        return StockResult(ok=False, state=state)
    return StockResult(
        ok=True,
        state=StockState(available=state.available, reserved=state.reserved - qty),
    )


def release_stock(state: StockState, qty: int) -> StockResult:
    """Cancel reservation by returning positive reserved units back to available."""
    if qty <= 0 or state.reserved < qty or state.available < 0:
        return StockResult(ok=False, state=state)
    return StockResult(
        ok=True,
        state=StockState(available=state.available + qty, reserved=state.reserved - qty),
    )
