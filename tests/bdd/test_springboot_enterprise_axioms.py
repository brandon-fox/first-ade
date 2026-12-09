"""Executable pytest-bdd step suite for features/springboot_enterprise_axioms.feature."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from click.testing import CliRunner, Result
from pytest_bdd import given, parsers, scenarios, then, when

from first_ade.cli import main
from first_ade.ports import AxiomResult, VerdictStatus
from first_ade.provers.crosshair_prover import CrossHairProver
from tests.bdd.domains.springboot_patterns import (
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

scenarios("../../features/springboot_enterprise_axioms.feature")

_REPO_ROOT = Path(__file__).resolve().parents[2]
_CLEAN_SB_RESULTS: list[AxiomResult] | None = None


@dataclass
class SpringBootContext:
    initial_order_status: OrderStatus | None = None
    saga_result: OrderTransition | None = None
    backoff_delay: int | None = None
    circuit_decision: CircuitDecision | None = None
    stock_state: StockState | None = None
    stock_result: StockResult | None = None
    target: Path | None = None
    prover_results: list[AxiomResult] | None = None
    cli_result: Result | None = None


@when(
    parsers.parse('Spring OrderSaga receives event "{event}" in status "{status}"'),
    target_fixture="sb_ctx",
)
def when_order_saga(event: str, status: str) -> SpringBootContext:
    st = OrderStatus(status)
    return SpringBootContext(initial_order_status=st, saga_result=transition_order(st, OrderEvent(event)))


@when(
    parsers.parse("Spring backoff computes delay for attempt {attempt:d}, base_ms {base:d}, max_ms {max_ms:d}"),
    target_fixture="sb_ctx",
)
def when_backoff(attempt: int, base: int, max_ms: int) -> SpringBootContext:
    return SpringBootContext(backoff_delay=compute_backoff_ms(attempt, base, max_ms))


@when(
    parsers.parse(
        'circuit breaker in state "{state}" with failures {fail:d}, threshold {thresh:d}, '
        "cooldown {cool}, call_ok {call_ok} steps"
    ),
    target_fixture="sb_ctx",
)
def when_circuit(state: str, fail: int, thresh: int, cool: str, call_ok: str) -> SpringBootContext:
    dec = step_circuit_breaker(CircuitState(state), fail, thresh, cool == "True", call_ok == "True")
    return SpringBootContext(circuit_decision=dec)


@given(parsers.parse("Spring stock state with available {avail:d} and reserved {res:d}"), target_fixture="sb_ctx")
def given_stock(avail: int, res: int) -> SpringBootContext:
    return SpringBootContext(stock_state=StockState(available=avail, reserved=res))


@when(parsers.parse('stock operation "{op}" runs with qty {qty:d}'))
def when_stock_op(sb_ctx: SpringBootContext, op: str, qty: int) -> None:
    assert sb_ctx.stock_state is not None
    if op == "reserve":
        sb_ctx.stock_result = reserve_stock(sb_ctx.stock_state, qty)
    elif op == "commit":
        sb_ctx.stock_result = commit_stock(sb_ctx.stock_state, qty)
    elif op == "release":
        sb_ctx.stock_result = release_stock(sb_ctx.stock_state, qty)
    else:
        raise ValueError(f"Unknown stock op: {op}")


@when(parsers.parse('CrossHairProver verifies "{rel_path}"'), target_fixture="sb_ctx")
def when_verify_sb_clean(rel_path: str) -> SpringBootContext:
    global _CLEAN_SB_RESULTS
    if rel_path == "tests/bdd/axiom_suites/springboot_axioms.py" and _CLEAN_SB_RESULTS is not None:
        return SpringBootContext(prover_results=_CLEAN_SB_RESULTS)
    prover = CrossHairProver(per_condition_timeout=10.0, per_path_timeout=3.0)
    results = prover.verify(_REPO_ROOT / rel_path)
    if rel_path == "tests/bdd/axiom_suites/springboot_axioms.py":
        _CLEAN_SB_RESULTS = results
    return SpringBootContext(prover_results=results)


@given(parsers.parse('a Spring Boot module with injected bug "{bug_kind}"'), target_fixture="sb_ctx")
def given_buggy_sb(tmp_path: Path, bug_kind: str) -> SpringBootContext:
    mod = tmp_path / f"sb_bug_{bug_kind}.py"
    if bug_kind == "double_refund_terminal":
        mod.write_text(
            "import icontract\n\n"
            "@icontract.require(lambda status: status in ('created', 'paid', 'refunded'))\n"
            "@icontract.ensure(lambda status, result: status != 'refunded' or not result)\n"
            "def axiom_saga_bug(status: str, event: str) -> bool:\n"
            "    if event == 'refund' and status in ('paid', 'refunded'):\n"
            "        return True\n"
            "    return False\n",
            encoding="utf-8",
        )
    elif bug_kind == "uncapped_backoff_delay":
        mod.write_text(
            "import icontract\n\n"
            "@icontract.require(lambda attempt, base_ms, max_ms: attempt >= 0 and base_ms > 0 and max_ms >= base_ms)\n"
            "@icontract.ensure(lambda base_ms, max_ms, result: base_ms <= result <= max_ms)\n"
            "def axiom_backoff_bug(attempt: int, base_ms: int, max_ms: int) -> int:\n"
            "    capped = 16 if attempt > 16 else attempt\n"
            "    return base_ms * (1 << capped)\n",
            encoding="utf-8",
        )
    elif bug_kind == "inventory_over_release":
        mod.write_text(
            "import icontract\n\n"
            "@icontract.require(lambda avail, res, qty: avail >= 0 and res >= 0 and qty > 0)\n"
            "@icontract.ensure(lambda result: result[0] >= 0 and result[1] >= 0)\n"
            "def axiom_release_bug(avail: int, res: int, qty: int) -> tuple[int, int]:\n"
            "    return avail + qty, res - qty\n",
            encoding="utf-8",
        )
    else:
        raise ValueError(bug_kind)
    return SpringBootContext(target=mod)


@when("CrossHairProver verifies that buggy Spring Boot module")
def when_verify_buggy_sb(sb_ctx: SpringBootContext) -> None:
    assert sb_ctx.target is not None
    prover = CrossHairProver(per_condition_timeout=5.0, per_path_timeout=2.0)
    sb_ctx.prover_results = prover.verify(sb_ctx.target)


@given(parsers.parse('a temporary Java file "{filename}"'), target_fixture="sb_ctx")
def given_java_file(tmp_path: Path, filename: str) -> SpringBootContext:
    java_path = tmp_path / filename
    java_path.write_text("public class OrderController {}\n", encoding="utf-8")
    return SpringBootContext(target=java_path)


@given(parsers.parse('an annotated Spring Boot Java file "{filename}"'), target_fixture="sb_ctx")
def given_annotated_java_file(tmp_path: Path, filename: str) -> SpringBootContext:
    java_path = tmp_path / filename
    java_path.write_text(
        "public class OrderSaga {\n"
        "    // States: 0=CREATED, 1=RESERVED, 2=PAID, 3=SHIPPED, 4=COMPLETED, 5=CANCELLED\n"
        "    // @axiom\n"
        "    // @requires state >= 0 && state <= 5 && target >= 0 && target <= 5\n"
        "    // @ensures (state != 4 && state != 5) || result == state\n"
        "    public static int transition(int state, int target) {\n"
        "        if (state == 4 || state == 5) {\n"
        "            return state;\n"
        "        }\n"
        "        return target;\n"
        "    }\n"
        "}\n",
        encoding="utf-8",
    )
    return SpringBootContext(target=java_path)


@when("I invoke first-ade verify on that Java file")
def when_verify_java(sb_ctx: SpringBootContext) -> None:
    assert sb_ctx.target is not None
    runner = CliRunner()
    sb_ctx.cli_result = runner.invoke(main, ["verify", str(sb_ctx.target)])


@then(parsers.parse('saga transition ok is {ok} and next status is "{next_status}"'))
def then_saga_result(sb_ctx: SpringBootContext, ok: str, next_status: str) -> None:
    assert sb_ctx.saga_result is not None
    assert sb_ctx.saga_result.ok is (ok == "True")
    assert sb_ctx.saga_result.next_status.value == next_status


@then("rejected saga transitions never mutate order status")
def then_saga_rejected_immutable(sb_ctx: SpringBootContext) -> None:
    assert sb_ctx.initial_order_status is not None and sb_ctx.saga_result is not None
    if not sb_ctx.saga_result.ok:
        assert sb_ctx.saga_result.next_status == sb_ctx.initial_order_status


@then(parsers.parse("backoff delay equals {expected:d}"))
def then_backoff(sb_ctx: SpringBootContext, expected: int) -> None:
    assert sb_ctx.backoff_delay == expected


@then(parsers.parse('breaker allow_call is {allow}, next_state is "{next_state}", and next_failures is {next_fail:d}'))
def then_circuit(sb_ctx: SpringBootContext, allow: str, next_state: str, next_fail: int) -> None:
    assert sb_ctx.circuit_decision is not None
    assert sb_ctx.circuit_decision.allow_call is (allow == "True")
    assert sb_ctx.circuit_decision.next_state.value == next_state
    assert sb_ctx.circuit_decision.next_failures == next_fail


@then(parsers.parse("stock result ok is {ok} with available {exp_avail:d} and reserved {exp_res:d}"))
def then_stock(sb_ctx: SpringBootContext, ok: str, exp_avail: int, exp_res: int) -> None:
    assert sb_ctx.stock_result is not None
    assert sb_ctx.stock_result.ok is (ok == "True")
    assert sb_ctx.stock_result.state.available == exp_avail
    assert sb_ctx.stock_result.state.reserved == exp_res


@then(parsers.parse('all {count:d} Spring Boot axioms report "{status}"'))
def then_all_sb_proved(sb_ctx: SpringBootContext, count: int, status: str) -> None:
    assert sb_ctx.prover_results is not None
    assert len(sb_ctx.prover_results) == count
    assert all(r.status.value == status for r in sb_ctx.prover_results)


@then("Z3 refutes the Spring Boot axiom with a counterexample")
def then_sb_refuted(sb_ctx: SpringBootContext) -> None:
    assert sb_ctx.prover_results is not None
    refuted = [r for r in sb_ctx.prover_results if r.status is VerdictStatus.REFUTED]
    assert refuted and any(r.counterexample for r in refuted)


@then(parsers.parse('the CLI exits with code {code:d} and mentions "{expected}"'))
def then_java_cli_exit(sb_ctx: SpringBootContext, code: int, expected: str) -> None:
    assert sb_ctx.cli_result is not None
    assert sb_ctx.cli_result.exit_code == code
    assert expected in sb_ctx.cli_result.output


@when(
    parsers.parse('ProverRegistry verifies Java example "{java_file}" for method "{method}"'), target_fixture="sb_ctx"
)
def when_registry_java_example(java_file: str, method: str) -> SpringBootContext:
    from first_ade.provers.registry import ProverRegistry

    results = ProverRegistry().verify(_REPO_ROOT / "examples" / "java" / java_file)
    matched = [r for r in results if r.axiom_id == method]
    assert len(matched) == 1
    return SpringBootContext(prover_results=matched)


@then(parsers.parse('the JVM axiom verdict is "{expected_status}"'))
def then_jvm_verdict(sb_ctx: SpringBootContext, expected_status: str) -> None:
    assert sb_ctx.prover_results is not None and len(sb_ctx.prover_results) == 1
    assert sb_ctx.prover_results[0].status.value == expected_status


@given(parsers.parse('a Spring Boot Java contract scenario "{case_id}"'), target_fixture="sb_ctx")
def given_sb_java_scenario(tmp_path: Path, case_id: str) -> SpringBootContext:
    snippets: dict[str, str] = {
        "math_add_exact_guarded": (
            "public class S {\n    // @axiom\n    // @requires x >= 0 && x < Integer.MAX_VALUE\n"
            "    // @ensures result == x + 1\n    public static int f(int x) { return Math.addExact(x, 1); }\n}\n"
        ),
        "math_add_exact_unguarded": (
            "public class S {\n    // @axiom\n    // @requires x >= 0\n"
            "    // @ensures result == result\n    public static int f(int x) { return Math.addExact(x, 1); }\n}\n"
        ),
        "math_mul_exact_unguarded": (
            "public class S {\n    // @axiom\n    // @requires x >= 0 && y >= 0\n"
            "    // @ensures result >= 0\n"
            "    public static int f(int x, int y) { return Math.multiplyExact(x, y); }\n}\n"
        ),
        "idempotent_cancel_replay": (
            "public class S {\n    // @axiom\n    // @requires st >= 0 && st <= 5\n"
            "    // @ensures st != 5 || result == 5\n"
            "    public static int f(int st) { return st == 5 ? 5 : (st == 0 ? 5 : st); }\n}\n"
        ),
        "shift_mask_31_trap": (
            "public class S {\n    // @axiom\n    // @requires a >= 0 && a <= 31\n"
            "    // @ensures result >= 1\n    public static int f(int a) { return 1 << a; }\n}\n"
        ),
        "widening_abs_long": (
            "public class S {\n    // @axiom\n    // @ensures result >= 0\n"
            "    public static long f(int d) { long w = (long) d; return w < 0 ? -w : w; }\n}\n"
        ),
        "fee_tax_clearing_exceeds": (
            "public class S {\n    // @axiom\n    // @requires gross >= 0 && feeBps >= 0 && feeBps <= 10000\n"
            "    // @requires taxBps >= 0 && taxBps <= 5000\n"
            "    // @ensures result >= 0\n"
            "    public static long f(long gross, long feeBps, long taxBps) {\n"
            "        return gross - ((gross * feeBps) / 10000) - ((gross * taxBps) / 10000);\n    }\n}\n"
        ),
        "circuit_open_blocks_all": (
            "public class S {\n    // @axiom\n    // @requires isOpen == true\n"
            "    // @ensures result == false\n"
            "    public static boolean f(boolean isOpen, boolean cooldownElapsed) {\n"
            "        if (isOpen && !cooldownElapsed) { return false; }\n"
            "        return false;\n    }\n}\n"
        ),
    }
    target = tmp_path / f"{case_id}.java"
    target.write_text(snippets[case_id], encoding="utf-8")
    return SpringBootContext(target=target)


@when(parsers.parse('ProverRegistry verifies that Java file on "{platform}"'))
def when_registry_java_platform(sb_ctx: SpringBootContext, platform: str) -> None:
    from first_ade.ports import VerificationOptions
    from first_ade.provers.registry import ProverRegistry

    assert sb_ctx.target is not None
    sb_ctx.prover_results = ProverRegistry(VerificationOptions(platforms=(platform,))).verify(sb_ctx.target)


@then(parsers.parse('the Java contract status is "{expected_status}"'))
def then_java_contract_status(sb_ctx: SpringBootContext, expected_status: str) -> None:
    assert sb_ctx.prover_results is not None and len(sb_ctx.prover_results) == 1
    assert sb_ctx.prover_results[0].status.value == expected_status
