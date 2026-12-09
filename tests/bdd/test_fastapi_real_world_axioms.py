"""Executable pytest-bdd step suite for features/fastapi_real_world_axioms.feature."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from first_ade.ports import AxiomResult, VerdictStatus
from first_ade.provers.crosshair_prover import CrossHairProver
from tests.bdd.domains.fastapi_patterns import (
    AuthDecision,
    CheckoutResult,
    PageSlice,
    RateLimitDecision,
    authorize_request,
    compute_checkout,
    compute_page,
    consume_tokens,
)

scenarios("../../features/fastapi_real_world_axioms.feature")

_REPO_ROOT = Path(__file__).resolve().parents[2]
_CLEAN_FASTAPI_RESULTS: list[AxiomResult] | None = None


@dataclass
class FastApiContext:
    rate_decision: RateLimitDecision | None = None
    rate_capacity: int = 0
    auth_decision: AuthDecision | None = None
    checkout: CheckoutResult | None = None
    page: PageSlice | None = None
    target: Path | None = None
    prover_results: list[AxiomResult] | None = None


@when(
    parsers.parse("FastAPI rate limiter checks tokens {tokens:d}, capacity {cap:d}, refill {refill:d}, cost {cost:d}"),
    target_fixture="fa_ctx",
)
def when_rate_limit(tokens: int, cap: int, refill: int, cost: int) -> FastApiContext:
    return FastApiContext(rate_decision=consume_tokens(tokens, cap, refill, cost), rate_capacity=cap)


@when(
    parsers.parse(
        "FastAPI RBAC evaluates user_tenant {ut:d}, resource_tenant {rt:d}, "
        "role {role:d}, action {act:d}, suspended {susp}, superadmin {admin}"
    ),
    target_fixture="fa_ctx",
)
def when_rbac(ut: int, rt: int, role: int, act: int, susp: str, admin: str) -> FastApiContext:
    decision = authorize_request(ut, rt, role, susp == "True", act, admin == "True")
    return FastApiContext(auth_decision=decision)


@when(
    parsers.parse("FastAPI checkout computes subtotal {sub_c:d}, pct {pct:d}, flat {flat:d}, tax_bps {bps:d}"),
    target_fixture="fa_ctx",
)
def when_checkout(sub_c: int, pct: int, flat: int, bps: int) -> FastApiContext:
    return FastApiContext(checkout=compute_checkout(sub_c, pct, flat, bps))


@when(
    parsers.parse(
        "FastAPI pagination computes total {total:d}, offset {offset:d}, limit {limit:d}, max_limit {max_lim:d}"
    ),
    target_fixture="fa_ctx",
)
def when_pagination(total: int, offset: int, limit: int, max_lim: int) -> FastApiContext:
    return FastApiContext(page=compute_page(total, offset, limit, max_lim))


@when(parsers.parse('CrossHairProver verifies "{rel_path}"'), target_fixture="fa_ctx")
def when_verify_fastapi_clean(rel_path: str) -> FastApiContext:
    global _CLEAN_FASTAPI_RESULTS
    if rel_path == "tests/bdd/axiom_suites/fastapi_axioms.py" and _CLEAN_FASTAPI_RESULTS is not None:
        return FastApiContext(prover_results=_CLEAN_FASTAPI_RESULTS)
    prover = CrossHairProver(per_condition_timeout=10.0, per_path_timeout=3.0)
    results = prover.verify(_REPO_ROOT / rel_path)
    if rel_path == "tests/bdd/axiom_suites/fastapi_axioms.py":
        _CLEAN_FASTAPI_RESULTS = results
    return FastApiContext(prover_results=results)


@given(parsers.parse('a FastAPI module with injected bug "{bug_kind}"'), target_fixture="fa_ctx")
def given_buggy_fastapi(tmp_path: Path, bug_kind: str) -> FastApiContext:
    mod = tmp_path / f"fastapi_bug_{bug_kind}.py"
    if bug_kind == "superadmin_bypasses_ban":
        mod.write_text(
            "import icontract\n\n"
            "@icontract.require(lambda ut, rt, role, act: ut > 0 and rt > 0 and role >= 0 and act >= 0)\n"
            "@icontract.ensure(lambda is_suspended, result: (not is_suspended) or (not result))\n"
            "def axiom_rbac_bug(\n"
            "    ut: int, rt: int, role: int, act: int, is_suspended: bool, is_superadmin: bool\n"
            ") -> bool:\n"
            "    if is_superadmin:\n"
            "        return True\n"
            "    if is_suspended or ut != rt or role < act:\n"
            "        return False\n"
            "    return True\n",
            encoding="utf-8",
        )
    elif bug_kind == "unclamped_flat_discount":
        mod.write_text(
            "import icontract\n\n"
            "@icontract.require(lambda sub, flat: sub >= 0 and flat >= 0)\n"
            "@icontract.ensure(lambda result: result >= 0)\n"
            "def axiom_checkout_bug(sub: int, flat: int) -> int:\n"
            "    return sub - flat\n",
            encoding="utf-8",
        )
    elif bug_kind == "burst_refill_overflow":
        mod.write_text(
            "import icontract\n\n"
            "@icontract.require(\n"
            "    lambda tokens, cap, refill, cost: cap > 0 and 0 <= tokens <= cap and refill >= 0 and cost > 0\n"
            ")\n"
            "@icontract.ensure(lambda cap, result: 0 <= result <= cap)\n"
            "def axiom_rate_bug(tokens: int, cap: int, refill: int, cost: int) -> int:\n"
            "    avail = tokens + refill\n"
            "    return avail - cost if avail >= cost else avail\n",
            encoding="utf-8",
        )
    else:
        raise ValueError(bug_kind)
    return FastApiContext(target=mod)


@given("a FastAPI endpoint handler axiom that reads directly from disk without a pure core", target_fixture="fa_ctx")
def given_io_coupled_fastapi(tmp_path: Path) -> FastApiContext:
    mod = tmp_path / "fastapi_io_antipattern.py"
    mod.write_text(
        "import hashlib\nimport icontract\n\n"
        "@icontract.ensure(lambda result: len(result) == 64)\n"
        "def axiom_endpoint_with_hash(user_id: str) -> str:\n"
        '    return hashlib.sha256(user_id.encode("utf-8")).hexdigest()\n',
        encoding="utf-8",
    )
    return FastApiContext(target=mod)


@when("CrossHairProver verifies that buggy FastAPI module")
def when_verify_buggy_fa(fa_ctx: FastApiContext) -> None:
    assert fa_ctx.target is not None
    prover = CrossHairProver(per_condition_timeout=5.0, per_path_timeout=2.0)
    fa_ctx.prover_results = prover.verify(fa_ctx.target)


@when("CrossHairProver verifies that I/O-coupled handler")
def when_verify_io_fa(fa_ctx: FastApiContext) -> None:
    assert fa_ctx.target is not None
    prover = CrossHairProver(per_condition_timeout=0.2, per_path_timeout=0.2)
    fa_ctx.prover_results = prover.verify(fa_ctx.target)


@then(parsers.parse("rate-limit decision allowed is {allowed} with remaining {remaining:d}"))
def then_rate_decision(fa_ctx: FastApiContext, allowed: str, remaining: int) -> None:
    assert fa_ctx.rate_decision is not None
    assert fa_ctx.rate_decision.allowed is (allowed == "True")
    assert fa_ctx.rate_decision.remaining == remaining


@then("rate-limit invariants 0 <= remaining <= capacity hold")
def then_rate_invariants(fa_ctx: FastApiContext) -> None:
    assert fa_ctx.rate_decision is not None
    assert 0 <= fa_ctx.rate_decision.remaining <= max(0, fa_ctx.rate_capacity)


@then(parsers.parse("RBAC access allowed is {expected}"))
def then_rbac_allowed(fa_ctx: FastApiContext, expected: str) -> None:
    assert fa_ctx.auth_decision is not None
    assert fa_ctx.auth_decision.allowed is (expected == "True")


@then(parsers.parse("checkout ok is {ok} with payable {payable:d} and tax {tax:d}"))
def then_checkout(fa_ctx: FastApiContext, ok: str, payable: int, tax: int) -> None:
    assert fa_ctx.checkout is not None
    assert fa_ctx.checkout.ok is (ok == "True")
    assert fa_ctx.checkout.payable_cents == payable
    assert fa_ctx.checkout.tax_cents == tax


@then(parsers.parse("pagination ok is {ok}, start {start:d}, count {count:d}, and has_more {more}"))
def then_pagination(fa_ctx: FastApiContext, ok: str, start: int, count: int, more: str) -> None:
    assert fa_ctx.page is not None
    assert fa_ctx.page.ok is (ok == "True")
    assert fa_ctx.page.start == start
    assert fa_ctx.page.count == count
    assert fa_ctx.page.has_more is (more == "True")


@then(parsers.parse('all {count:d} FastAPI axioms report "{status}"'))
def then_all_fa_proved(fa_ctx: FastApiContext, count: int, status: str) -> None:
    assert fa_ctx.prover_results is not None
    assert len(fa_ctx.prover_results) == count
    assert all(r.status.value == status for r in fa_ctx.prover_results)


@then("Z3 refutes the FastAPI axiom with a counterexample")
def then_fa_refuted(fa_ctx: FastApiContext) -> None:
    assert fa_ctx.prover_results is not None
    refuted = [r for r in fa_ctx.prover_results if r.status is VerdictStatus.REFUTED]
    assert refuted and any(r.counterexample for r in refuted)


@then('the verdict is fail-closed "unknown" rather than false green')
def then_fa_unknown(fa_ctx: FastApiContext) -> None:
    assert fa_ctx.prover_results is not None
    assert len(fa_ctx.prover_results) == 1
    assert fa_ctx.prover_results[0].status is VerdictStatus.UNKNOWN
