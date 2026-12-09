"""Executable pytest-bdd step suite for features/real_world_applications_net_gain.feature."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from first_ade.ports import AxiomResult, VerdictStatus
from first_ade.provers.crosshair_prover import CrossHairProver
from tests.bdd.domains.net_gain_apps import (
    FeeSettlementResult,
    HitProbability,
    IdempotentCreditResult,
    apply_idempotent_credit,
    authorize_agent_action,
    compute_safe_dose_mg,
    d6_hit_probability,
    settle_credit_transfer,
)

scenarios("../../features/real_world_applications_net_gain.feature")

_REPO_ROOT = Path(__file__).resolve().parents[2]
_CLEAN_NG_RESULTS: list[AxiomResult] | None = None


@dataclass
class NetGainContext:
    initial_total: int = 0
    fee_res: FeeSettlementResult | None = None
    prob_res: HitProbability | None = None
    agent_allowed: bool | None = None
    dose_mg: int | None = None
    dose_smax: int = 0
    dose_dmax: int = 0
    dose_given: int = 0
    idem_res: IdempotentCreditResult | None = None
    target: Path | None = None
    prover_results: list[AxiomResult] | None = None


@when(
    parsers.parse(
        "credit transfer settles sender {sender:d}, receiver {recv:d}, treasury {treas:d}, "
        "amount {amt:d}, fee_bps {bps:d}"
    ),
    target_fixture="ng_ctx",
)
def when_fee_split(sender: int, recv: int, treas: int, amt: int, bps: int) -> NetGainContext:
    res = settle_credit_transfer(sender, recv, treas, amt, bps)
    return NetGainContext(initial_total=sender + recv + treas, fee_res=res)


@when(
    parsers.parse("d6 combat calculates hit probability for target {target:d} and modifier {mod:d}"),
    target_fixture="ng_ctx",
)
def when_d6_prob(target: int, mod: int) -> NetGainContext:
    return NetGainContext(prob_res=d6_hit_probability(target, mod))


@when(
    parsers.parse("agent sandbox evaluates protected {prot}, write {write}, read_only {ro}, override {ovr}"),
    target_fixture="ng_ctx",
)
def when_sandbox(prot: str, write: str, ro: str, ovr: str) -> NetGainContext:
    allowed = authorize_agent_action(prot == "True", write == "True", ro == "True", ovr == "True")
    return NetGainContext(agent_allowed=allowed)


@when(
    parsers.parse(
        "clinical dosing computes weight {w:d}, mg_per_kg {rate:d}, single_max {smax:d}, "
        "daily_max {dmax:d}, already_given {given:d}"
    ),
    target_fixture="ng_ctx",
)
def when_dosage(w: int, rate: int, smax: int, dmax: int, given: int) -> NetGainContext:
    dose = compute_safe_dose_mg(w, rate, smax, dmax, given)
    return NetGainContext(dose_mg=dose, dose_smax=smax, dose_dmax=dmax, dose_given=given)


@when(
    parsers.parse("idempotent credit runs with balance {bal:d}, amount {amt:d}, already_applied {applied}"),
    target_fixture="ng_ctx",
)
def when_idempotent(bal: int, amt: int, applied: str) -> NetGainContext:
    return NetGainContext(idem_res=apply_idempotent_credit(bal, amt, applied == "True"))


@when(parsers.parse('CrossHairProver verifies "{rel_path}"'), target_fixture="ng_ctx")
def when_verify_ng_clean(rel_path: str) -> NetGainContext:
    global _CLEAN_NG_RESULTS
    if rel_path == "tests/bdd/axiom_suites/net_gain_axioms.py" and _CLEAN_NG_RESULTS is not None:
        return NetGainContext(prover_results=_CLEAN_NG_RESULTS)
    prover = CrossHairProver(per_condition_timeout=10.0, per_path_timeout=3.0)
    results = prover.verify(_REPO_ROOT / rel_path)
    if rel_path == "tests/bdd/axiom_suites/net_gain_axioms.py":
        _CLEAN_NG_RESULTS = results
    return NetGainContext(prover_results=results)


@given(parsers.parse('a net-gain application module with injected bug "{bug_kind}"'), target_fixture="ng_ctx")
def given_buggy_ng(tmp_path: Path, bug_kind: str) -> NetGainContext:
    mod = tmp_path / f"ng_bug_{bug_kind}.py"
    if bug_kind == "dust_loss_fee_split":
        mod.write_text(
            "import icontract\n\n"
            "@icontract.require(lambda amount, fee_bps: amount > 0 and 0 <= fee_bps <= 10000)\n"
            "@icontract.ensure(lambda amount, result: result[0] + result[1] == amount)\n"
            "def axiom_dust_bug(amount: int, fee_bps: int) -> tuple[int, int]:\n"
            "    recv = (amount * (10000 - fee_bps)) // 10000\n"
            "    treas = (amount * fee_bps) // 10000\n"
            "    return recv, treas\n",
            encoding="utf-8",
        )
    elif bug_kind == "inverted_modifier_sign":
        mod.write_text(
            "import icontract\n\n"
            "@icontract.require(lambda target, mod_a, mod_b: 2 <= target <= 6 and mod_b >= mod_a)\n"
            "@icontract.ensure(lambda result: result[1] >= result[0])\n"
            "def axiom_monotone_bug(target: int, mod_a: int, mod_b: int) -> tuple[int, int]:\n"
            "    eff_a = min(6, max(2, target + mod_a))\n"
            "    eff_b = min(6, max(2, target + mod_b))\n"
            "    return 7 - eff_a, 7 - eff_b\n",
            encoding="utf-8",
        )
    elif bug_kind == "readonly_override_leak":
        mod.write_text(
            "import icontract\n\n"
            "@icontract.ensure(lambda ro, write, result: not (ro and write) or not result)\n"
            "def axiom_sandbox_bug(prot: bool, write: bool, ro: bool, ovr: bool) -> bool:\n"
            "    if ovr:\n"
            "        return True\n"
            "    if ro and write:\n"
            "        return False\n"
            "    return not (prot and write)\n",
            encoding="utf-8",
        )
    elif bug_kind == "cumulative_overdose":
        mod.write_text(
            "import icontract\n\n"
            "@icontract.require(\n"
            "    lambda w, rate, smax, dmax, given:\n"
            "    w > 0 and rate > 0 and smax > 0 and dmax >= smax and 0 <= given <= dmax\n"
            ")\n"
            "@icontract.ensure(lambda dmax, given, result: given + result <= dmax)\n"
            "def axiom_dosage_bug(w: int, rate: int, smax: int, dmax: int, given: int) -> int:\n"
            "    return min(w * rate, smax)\n",
            encoding="utf-8",
        )
    else:
        raise ValueError(bug_kind)
    return NetGainContext(target=mod)


@when("CrossHairProver verifies that buggy net-gain module")
def when_verify_buggy_ng(ng_ctx: NetGainContext) -> None:
    assert ng_ctx.target is not None
    prover = CrossHairProver(per_condition_timeout=5.0, per_path_timeout=2.0)
    ng_ctx.prover_results = prover.verify(ng_ctx.target)


@then(parsers.parse("settlement ok is {ok} with sender {exp_s:d}, receiver {exp_r:d}, treasury {exp_t:d}"))
def then_fee_res(ng_ctx: NetGainContext, ok: str, exp_s: int, exp_r: int, exp_t: int) -> None:
    assert ng_ctx.fee_res is not None
    assert ng_ctx.fee_res.ok is (ok == "True")
    assert ng_ctx.fee_res.sender_bal == exp_s
    assert ng_ctx.fee_res.receiver_bal == exp_r
    assert ng_ctx.fee_res.treasury_bal == exp_t


@then("settlement strictly conserves total credits across all three accounts")
def then_fee_conserved(ng_ctx: NetGainContext) -> None:
    assert ng_ctx.fee_res is not None
    total_after = ng_ctx.fee_res.sender_bal + ng_ctx.fee_res.receiver_bal + ng_ctx.fee_res.treasury_bal
    assert total_after == ng_ctx.initial_total


@then(parsers.parse("exact probability is {hit_num:d} of 6 with miss {miss_num:d} of 6"))
def then_prob(ng_ctx: NetGainContext, hit_num: int, miss_num: int) -> None:
    assert ng_ctx.prob_res is not None
    assert ng_ctx.prob_res.hit_num == hit_num
    assert ng_ctx.prob_res.miss_num == miss_num
    assert ng_ctx.prob_res.hit_num + ng_ctx.prob_res.miss_num == ng_ctx.prob_res.denom


@then(parsers.parse("agent action allowed is {allowed}"))
def then_sandbox(ng_ctx: NetGainContext, allowed: str) -> None:
    assert ng_ctx.agent_allowed is (allowed == "True")


@then(parsers.parse("safe dose equals {expected:d} and respects single and daily bounds"))
def then_dose(ng_ctx: NetGainContext, expected: int) -> None:
    assert ng_ctx.dose_mg == expected
    assert 0 <= ng_ctx.dose_mg <= ng_ctx.dose_smax
    if ng_ctx.dose_given <= ng_ctx.dose_dmax:
        assert ng_ctx.dose_given + ng_ctx.dose_mg <= ng_ctx.dose_dmax


@then(parsers.parse("idempotent applied_now is {applied_now} and balance is {exp_bal:d}"))
def then_idem(ng_ctx: NetGainContext, applied_now: str, exp_bal: int) -> None:
    assert ng_ctx.idem_res is not None
    assert ng_ctx.idem_res.applied_now is (applied_now == "True")
    assert ng_ctx.idem_res.balance == exp_bal


@then(parsers.parse('all {count:d} net-gain axioms report "{status}"'))
def then_all_ng_proved(ng_ctx: NetGainContext, count: int, status: str) -> None:
    assert ng_ctx.prover_results is not None
    assert len(ng_ctx.prover_results) == count
    assert all(r.status.value == status for r in ng_ctx.prover_results)


@then("Z3 refutes the net-gain axiom with a counterexample")
def then_ng_refuted(ng_ctx: NetGainContext) -> None:
    assert ng_ctx.prover_results is not None
    refuted = [r for r in ng_ctx.prover_results if r.status is VerdictStatus.REFUTED]
    assert refuted and any(r.counterexample for r in refuted)


@when(
    parsers.parse('ProverRegistry verifies real-world example "{rel_path}" for axiom "{axiom_id}" on "{platform}"'),
    target_fixture="ng_ctx",
)
def when_registry_real_world_example(rel_path: str, axiom_id: str, platform: str) -> NetGainContext:
    from first_ade.ports import VerificationOptions
    from first_ade.provers.registry import ProverRegistry

    results = ProverRegistry(VerificationOptions(platforms=(platform,))).verify(_REPO_ROOT / rel_path)
    matched = [r for r in results if r.axiom_id in (axiom_id, f"{axiom_id}@{platform}")]
    assert len(matched) == 1, f"Expected 1 match for {axiom_id} in {rel_path}, got {[r.axiom_id for r in results]}"
    return NetGainContext(prover_results=matched)


@then(parsers.parse('that real-world axiom reports "{expected_status}"'))
def then_real_world_axiom_status(ng_ctx: NetGainContext, expected_status: str) -> None:
    assert ng_ctx.prover_results is not None and len(ng_ctx.prover_results) == 1
    assert ng_ctx.prover_results[0].status.value == expected_status
