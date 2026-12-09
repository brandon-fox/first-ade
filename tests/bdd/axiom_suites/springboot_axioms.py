"""Human-owned mathematical axioms for Spring Boot enterprise decision cores."""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parents[3])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import icontract  # noqa: E402

from tests.bdd.domains.springboot_patterns import (  # noqa: E402
    CircuitDecision,
    CircuitState,
    OrderEvent,
    OrderStatus,
    OrderTransition,
    StockResult,
    StockState,
    commit_stock,
    compute_backoff_ms,
    release_stock,
    reserve_stock,
    step_circuit_breaker,
    transition_order,
)

_STATUSES = (
    OrderStatus.CREATED,
    OrderStatus.PAID,
    OrderStatus.SHIPPED,
    OrderStatus.DELIVERED,
    OrderStatus.CANCELLED,
    OrderStatus.REFUNDED,
)
_EVENTS = (
    OrderEvent.PAY,
    OrderEvent.SHIP,
    OrderEvent.DELIVER,
    OrderEvent.CANCEL,
    OrderEvent.REFUND,
)
_CIRCUIT_STATES = (CircuitState.CLOSED, CircuitState.OPEN, CircuitState.HALF_OPEN)


def _check_order_saga(status: OrderStatus, event: OrderEvent, result: OrderTransition) -> bool:
    terminal = status in (OrderStatus.CANCELLED, OrderStatus.REFUNDED)
    if terminal and (result.ok or result.next_status != status):
        return False
    if status == OrderStatus.SHIPPED and event == OrderEvent.CANCEL and result.ok:
        return False
    legal = (
        (status == OrderStatus.CREATED and event in (OrderEvent.PAY, OrderEvent.CANCEL))
        or (status == OrderStatus.PAID and event in (OrderEvent.SHIP, OrderEvent.CANCEL, OrderEvent.REFUND))
        or (status == OrderStatus.SHIPPED and event == OrderEvent.DELIVER)
        or (status == OrderStatus.DELIVERED and event == OrderEvent.REFUND)
    )
    if result.ok != legal:
        return False
    return result.ok or result.next_status == status


@icontract.require(lambda status_code, event_code: 0 <= status_code <= 5 and 0 <= event_code <= 4)
@icontract.ensure(
    lambda status_code, event_code, result: _check_order_saga(_STATUSES[status_code], _EVENTS[event_code], result)
)
def axiom_springboot_order_saga_finality(status_code: int, event_code: int) -> OrderTransition:
    """Terminal order states stay immutable, illegal events fail unchanged, and legal events progress."""
    return transition_order(_STATUSES[status_code], _EVENTS[event_code])


@icontract.require(lambda attempt, base_ms, max_ms: attempt >= 0 and base_ms > 0 and max_ms >= base_ms)
@icontract.ensure(lambda base_ms, max_ms, result: base_ms <= result[0] <= result[1] <= max_ms)
def axiom_springboot_backoff_bounded_monotonic(attempt: int, base_ms: int, max_ms: int) -> tuple[int, int]:
    """Retry backoff stays within [base_ms, max_ms] and is non-decreasing with attempt."""
    return compute_backoff_ms(attempt, base_ms, max_ms), compute_backoff_ms(attempt + 1, base_ms, max_ms)


def _check_circuit(
    state: CircuitState,
    failures: int,
    threshold: int,
    cooldown_elapsed: bool,
    call_succeeded: bool,
    result: CircuitDecision,
) -> bool:
    if state == CircuitState.OPEN and not cooldown_elapsed:
        return (not result.allow_call) and result.next_state == CircuitState.OPEN and result.next_failures == failures
    if call_succeeded:
        return result.allow_call and result.next_state == CircuitState.CLOSED and result.next_failures == 0
    if state in (CircuitState.OPEN, CircuitState.HALF_OPEN):
        return result.allow_call and result.next_state == CircuitState.OPEN and result.next_failures == failures + 1
    expected_state = CircuitState.OPEN if failures + 1 >= threshold else CircuitState.CLOSED
    return result.allow_call and result.next_state == expected_state and result.next_failures == failures + 1


@icontract.require(lambda state_code, failures, threshold: 0 <= state_code <= 2 and failures >= 0 and threshold > 0)
@icontract.ensure(
    lambda state_code, failures, threshold, cooldown_elapsed, call_succeeded, result: _check_circuit(
        _CIRCUIT_STATES[state_code], failures, threshold, cooldown_elapsed, call_succeeded, result
    )
)
def axiom_springboot_circuit_breaker(
    state_code: int,
    failures: int,
    threshold: int,
    cooldown_elapsed: bool,
    call_succeeded: bool,
) -> CircuitDecision:
    """Circuit breaker enforces OPEN rejection before cooldown and threshold-driven tripping."""
    return step_circuit_breaker(_CIRCUIT_STATES[state_code], failures, threshold, cooldown_elapsed, call_succeeded)


def _check_stock_ops(
    available: int,
    reserved: int,
    op_code: int,
    qty: int,
    result: tuple[StockState, StockResult],
) -> bool:
    old, res = result
    if res.state.available < 0 or res.state.reserved < 0:
        return False
    if op_code == 0:
        expected_ok = qty > 0 and qty <= available
        return (
            res.ok == expected_ok
            and res.state.total() == old.total()
            and (res.ok or res.state == old)
            and ((not res.ok) or res.state.reserved == old.reserved + qty)
        )
    expected_ok = qty > 0 and qty <= reserved
    if op_code == 1:
        return (
            res.ok == expected_ok
            and (res.ok or res.state == old)
            and ((not res.ok) or res.state.total() == old.total() - qty)
        )
    return (
        res.ok == expected_ok
        and res.state.total() == old.total()
        and (res.ok or res.state == old)
        and ((not res.ok) or res.state.available == old.available + qty)
    )


@icontract.require(lambda available, reserved, op_code: available >= 0 and reserved >= 0 and 0 <= op_code <= 2)
@icontract.ensure(
    lambda available, reserved, op_code, qty, result: _check_stock_ops(available, reserved, op_code, qty, result)
)
def axiom_springboot_inventory_conservation(
    available: int,
    reserved: int,
    op_code: int,
    qty: int,
) -> tuple[StockState, StockResult]:
    """Inventory reserve/commit/release operations conserve stock, enforce bounds, and reject oversells."""
    state = StockState(available=available, reserved=reserved)
    if op_code == 0:
        res = reserve_stock(state, qty)
    elif op_code == 1:
        res = commit_stock(state, qty)
    else:
        res = release_stock(state, qty)
    return state, res
