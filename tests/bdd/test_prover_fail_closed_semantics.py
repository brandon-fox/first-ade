"""Executable pytest-bdd step suite for features/prover_fail_closed_semantics.feature."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from crosshair.statespace import AnalysisMessage, MessageType
from pytest_bdd import given, parsers, scenarios, then, when

from first_ade.ports import AxiomResult, VerdictStatus, VerificationSummary
from first_ade.provers.crosshair_prover import CrossHairProver, _classify_messages

scenarios("../../features/prover_fail_closed_semantics.feature")


@dataclass
class ProverContext:
    messages: list[AnalysisMessage] = field(default_factory=list)
    skips: list[str] = field(default_factory=list)
    classified: tuple[VerdictStatus, str, str | None] | None = None
    target: Path | None = None
    results: list[AxiomResult] = field(default_factory=list)


@given(parsers.parse('CrossHair messages "{messages}" and skipped reasons "{skips}"'), target_fixture="prover_ctx")
def given_messages_and_skips(messages: str, skips: str) -> ProverContext:
    msg_list: list[AnalysisMessage] = []
    if messages != "NONE":
        for idx, token in enumerate(messages.split(","), start=1):
            mtype = MessageType[token.strip()]
            msg_list.append(
                AnalysisMessage(
                    state=mtype,
                    message=f"msg-{token.strip()}",
                    filename="sample.py",
                    line=idx,
                    column=0,
                    traceback="",
                )
            )
    skip_list = [] if skips == "NONE" else [s.strip() for s in skips.split(",")]
    return ProverContext(messages=msg_list, skips=skip_list)


@given(
    parsers.parse('a temporary axiom module defining public uncontracted function "{func_name}"'),
    target_fixture="prover_ctx",
)
def given_uncontracted_module(tmp_path: Path, func_name: str) -> ProverContext:
    mod = tmp_path / f"{func_name}_mod.py"
    mod.write_text(f"def {func_name}(x: int) -> int:\n    return x + 1\n", encoding="utf-8")
    return ProverContext(target=mod)


@given(
    'an axiom module with an imported helper, a private "_helper", and a contracted axiom',
    target_fixture="prover_ctx",
)
def given_mixed_helper_module(tmp_path: Path) -> ProverContext:
    helper = tmp_path / "shared_helper.py"
    helper.write_text("def imported_helper(x: int) -> int:\n    return x * 2\n", encoding="utf-8")
    mod = tmp_path / "clean_with_helpers.py"
    mod.write_text(
        "import icontract\n"
        "from shared_helper import imported_helper\n\n"
        "def _helper(x: int) -> int:\n"
        "    return imported_helper(x)\n\n"
        "@icontract.ensure(lambda x, result: result == x * 2)\n"
        "def axiom_double(x: int) -> int:\n"
        "    return _helper(x)\n",
        encoding="utf-8",
    )
    return ProverContext(target=mod)


@given(parsers.parse('a temporary module using contract style "{style}"'), target_fixture="prover_ctx")
def given_style_module(tmp_path: Path, style: str) -> ProverContext:
    mod = tmp_path / f"style_{style}.py"
    if style == "icontract":
        mod.write_text(
            "import icontract\n\n"
            "@icontract.require(lambda x: x >= 0)\n"
            "@icontract.ensure(lambda x, result: result >= x)\n"
            "def axiom_abs_id(x: int) -> int:\n"
            "    return x\n",
            encoding="utf-8",
        )
    elif style == "pep316":
        mod.write_text(
            "def axiom_pep316(x: int) -> int:\n"
            '    """\n'
            "    pre: x >= 0\n"
            "    post: __return__ >= x\n"
            '    """\n'
            "    return x\n",
            encoding="utf-8",
        )
    else:
        raise ValueError(f"Unsupported style: {style}")
    return ProverContext(target=mod)


@given(
    parsers.parse('a multi-postcondition module with first "{first_ok}" and second "{second_ok}"'),
    target_fixture="prover_ctx",
)
def given_multi_post(tmp_path: Path, first_ok: str, second_ok: str) -> ProverContext:
    cond1 = "result >= x" if first_ok == "true" else "result > x + 100"
    cond2 = "result == x + 1" if second_ok == "true" else "result < 0"
    mod = tmp_path / f"multi_{first_ok}_{second_ok}.py"
    mod.write_text(
        "import icontract\n\n"
        f"@icontract.ensure(lambda x, result: {cond1})\n"
        f"@icontract.ensure(lambda x, result: {cond2})\n"
        "def axiom_multi(x: int) -> int:\n"
        "    return x + 1\n",
        encoding="utf-8",
    )
    return ProverContext(target=mod)


@given(parsers.parse('a module with vacuous precondition "{precondition}"'), target_fixture="prover_ctx")
def given_vacuous_mod(tmp_path: Path, precondition: str) -> ProverContext:
    mod = tmp_path / "vacuous_mod.py"
    mod.write_text(
        "import icontract\n\n"
        f"@icontract.require(lambda x: {precondition})\n"
        "@icontract.ensure(lambda result: result == 0)\n"
        "def axiom_vacuous_case(x: int) -> int:\n"
        "    return x\n",
        encoding="utf-8",
    )
    return ProverContext(target=mod)


@given(parsers.parse('a module that raises "{exc_kind}" for an uncovered edge input'), target_fixture="prover_ctx")
def given_exc_mod(tmp_path: Path, exc_kind: str) -> ProverContext:
    mod = tmp_path / f"exc_{exc_kind}.py"
    if exc_kind == "ZeroDivisionError":
        body = "    return 10 // x\n"
    elif exc_kind == "IndexError":
        body = "    items = [1, 2]\n    return items[x % 3]\n"
    elif exc_kind == "ValueError":
        body = '    if x == 0:\n        raise ValueError("bad zero")\n    return x\n'
    elif exc_kind == "AssertionError":
        body = '    assert x != 0, "nonzero"\n    return x\n'
    else:
        raise ValueError(exc_kind)
    mod.write_text(
        "import icontract\n\n"
        "@icontract.ensure(lambda result: result >= -1000000)\n"
        f"def axiom_exc(x: int) -> int:\n{body}",
        encoding="utf-8",
    )
    return ProverContext(target=mod)


@given(parsers.parse('a module using unprovable construct "{construct}"'), target_fixture="prover_ctx")
def given_unprovable_mod(tmp_path: Path, construct: str) -> ProverContext:
    mod = tmp_path / f"unprovable_{construct}.py"
    if construct == "sha256":
        mod.write_text(
            "import hashlib\nimport icontract\n\n"
            "@icontract.ensure(lambda result: len(result) == 64)\n"
            "def axiom_sha(s: str) -> str:\n"
            '    return hashlib.sha256(s.encode("utf-8")).hexdigest()\n',
            encoding="utf-8",
        )
    elif construct == "crc32":
        mod.write_text(
            "import zlib\nimport icontract\n\n"
            "@icontract.ensure(lambda result: result >= 0)\n"
            "def axiom_crc32(s: str) -> int:\n"
            '    return zlib.crc32(s.encode("utf-8"))\n',
            encoding="utf-8",
        )
    else:
        raise ValueError(construct)
    return ProverContext(target=mod)


@when("messages are classified by _classify_messages")
def when_classify(prover_ctx: ProverContext) -> None:
    prover_ctx.classified = _classify_messages(prover_ctx.messages, prover_ctx.skips)


@when("CrossHairProver verifies that module")
def when_verify_default(prover_ctx: ProverContext) -> None:
    assert prover_ctx.target is not None
    prover = CrossHairProver(per_condition_timeout=5.0, per_path_timeout=2.0)
    prover_ctx.results = prover.verify(prover_ctx.target)


@when(parsers.parse("CrossHairProver verifies that module with tight timeout {timeout:g}"))
def when_verify_timeout(prover_ctx: ProverContext, timeout: float) -> None:
    assert prover_ctx.target is not None
    prover = CrossHairProver(per_condition_timeout=timeout, per_path_timeout=timeout)
    prover_ctx.results = prover.verify(prover_ctx.target)


@then(parsers.parse('the resulting verdict status is "{expected_status}"'))
def then_classified_status(prover_ctx: ProverContext, expected_status: str) -> None:
    assert prover_ctx.classified is not None
    assert prover_ctx.classified[0].value == expected_status


@then(parsers.parse("counterexample presence is {has_counterexample}"))
def then_classified_counterexample(prover_ctx: ProverContext, has_counterexample: str) -> None:
    assert prover_ctx.classified is not None
    expected = has_counterexample == "True"
    assert (prover_ctx.classified[2] is not None) is expected


@then(parsers.parse('the verification result for "{func_name}" has status "{expected_status}"'))
def then_func_status(prover_ctx: ProverContext, func_name: str, expected_status: str) -> None:
    by_id = {r.axiom_id: r for r in prover_ctx.results}
    assert by_id[func_name].status.value == expected_status


@then("the verification summary is not ok")
def then_summary_not_ok(prover_ctx: ProverContext) -> None:
    assert VerificationSummary(results=tuple(prover_ctx.results)).ok is False


@then(parsers.parse("exactly {count:d} axiom result is returned"))
def then_exact_count(prover_ctx: ProverContext, count: int) -> None:
    assert len(prover_ctx.results) == count


@then(parsers.parse('that axiom result has status "{expected_status}"'))
def then_single_status(prover_ctx: ProverContext, expected_status: str) -> None:
    assert len(prover_ctx.results) == 1
    assert prover_ctx.results[0].status.value == expected_status


@then(parsers.parse('all returned axiom results have status "{expected_status}"'))
def then_all_status(prover_ctx: ProverContext, expected_status: str) -> None:
    assert prover_ctx.results
    assert all(r.status.value == expected_status for r in prover_ctx.results)


@then(parsers.parse('the single function verdict status is "{expected_status}"'))
def then_single_fn_status(prover_ctx: ProverContext, expected_status: str) -> None:
    assert len(prover_ctx.results) == 1
    assert prover_ctx.results[0].status.value == expected_status


@then(parsers.parse('the returned verdict status is "{expected_status}"'))
def then_returned_status(prover_ctx: ProverContext, expected_status: str) -> None:
    assert len(prover_ctx.results) == 1
    assert prover_ctx.results[0].status.value == expected_status


@then("a concrete counterexample is populated")
def then_counterexample_present(prover_ctx: ProverContext) -> None:
    assert prover_ctx.results[0].counterexample


@then("the raw crosshair CLI falsely exits 0 on that same module")
def then_raw_crosshair_passes(prover_ctx: ProverContext) -> None:
    assert prover_ctx.target is not None
    crosshair_bin = Path(sys.executable).parent / "crosshair"
    proc = subprocess.run(
        [
            str(crosshair_bin),
            "check",
            "--analysis_kind=icontract",
            "--per_condition_timeout=0.2",
            str(prover_ctx.target),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"Expected raw crosshair exit 0, got {proc.returncode}: {proc.stdout}"


@given(parsers.parse('a polyglot fail-closed case "{case_id}" in language "{ext}"'), target_fixture="prover_ctx")
def given_polyglot_fail_closed_case(tmp_path: Path, case_id: str, ext: str) -> ProverContext:
    snippets: dict[str, str] = {
        "clean_c_inc": (
            "#include <stdint.h>\n// @axiom\n// @requires x >= 0 && x <= 10\n"
            "// @ensures result == x + 1\nint32_t f(int32_t x) { return x + 1; }\n"
        ),
        "trap_c_signed_ovf": (
            "#include <stdint.h>\n// @axiom\n// @requires x >= 0\n"
            "// @ensures result == result\nint32_t f(int32_t x) { return x + 1; }\n"
        ),
        "trap_c_div_zero": (
            "#include <stdint.h>\n// @axiom\n// @ensures result == result\n"
            "int32_t f(int32_t a, int32_t b) { return a / b; }\n"
        ),
        "vacuous_c": (
            "#include <stdint.h>\n// @axiom\n// @requires x > 10 && x < 5\n"
            "// @ensures result == x\nint32_t f(int32_t x) { return x; }\n"
        ),
        "loop_over_64_c": (
            "#include <stdint.h>\n// @axiom\n// @ensures result >= 0\n"
            "int32_t f(int32_t x) {\n    int32_t acc = 0;\n"
            "    for (int i = 0; i < 65; i = i + 1) { acc = acc + 1; }\n    return acc;\n}\n"
        ),
        "unsafe_rust_fn": "// @axiom\n// @ensures result == x\npub unsafe fn f(x: i32) -> i32 { x }\n",
        "vacuous_rust": (
            "// @axiom\n// @requires x > 5 && x < 2\n// @ensures result == x\npub fn f(x: i32) -> i32 { x }\n"
        ),
        "trap_go_neg_shift": (
            "package p\n// @axiom\n// @ensures result == result\nfunc F(x int32, n int32) int32 { return x << n }\n"
        ),
        "vacuous_java": (
            "public class V {\n    // @axiom\n    // @requires x > 10 && x < 1\n"
            "    // @ensures result == x\n    public static int f(int x) { return x; }\n}\n"
        ),
        "nan_js_fp64": (
            "// @axiom\n// @mode fp64\n// @ensures result >= 0\n"
            "export function f(x: number): number { return x < 0 ? 0 : x; }\n"
        ),
        "smt_proved": (
            "; @axiom s\n(declare-const x Int)\n(assert (>= x 0))\n; @goal\n(assert (not (>= (+ x 1) 1)))\n"
        ),
        "smt_refuted": "; @axiom s\n(declare-const x Int)\n(assert (>= x 0))\n; @goal\n(assert (not (> x 0)))\n",
        "smt_vacuous": (
            "; @axiom s\n(declare-const x Int)\n(assert (> x 5))\n(assert (< x 2))\n; @goal\n(assert (not (>= x 0)))\n"
        ),
    }
    target = tmp_path / f"{case_id}{ext}"
    target.write_text(snippets[case_id], encoding="utf-8")
    return ProverContext(target=target)


@when("ProverRegistry verifies that polyglot fail-closed target")
def when_registry_verifies_fail_closed(prover_ctx: ProverContext) -> None:
    from first_ade.provers.registry import ProverRegistry

    assert prover_ctx.target is not None
    prover_ctx.results = ProverRegistry().verify(prover_ctx.target)


@then(parsers.parse('the primary verdict status is "{expected_status}"'))
def then_primary_verdict(prover_ctx: ProverContext, expected_status: str) -> None:
    assert len(prover_ctx.results) == 1
    assert prover_ctx.results[0].status.value == expected_status


@then(parsers.parse('summary ok flag matches expected "{expected_ok}"'))
def then_summary_ok_flag(prover_ctx: ProverContext, expected_ok: str) -> None:
    assert VerificationSummary(results=tuple(prover_ctx.results)).ok is (expected_ok == "True")


@given(parsers.parse('a hostile input payload "{hostile_id}" with extension "{ext}"'), target_fixture="prover_ctx")
def given_hostile_payload(tmp_path: Path, hostile_id: str, ext: str) -> ProverContext:
    payloads: dict[str, bytes] = {
        "smt_forbidden_reset": b"(reset)\n; @axiom a\n(declare-const x Int)\n; @goal\n(assert false)\n",
        "smt_premature_exit": b"; @axiom a\n(declare-const x Int)\n(exit)\n; @goal\n(assert false)\n",
        "smt_unbalanced_pop": b"; @axiom a\n(pop 1)\n; @goal\n(assert false)\n",
        "smt_empty_parens": b"()\n; @axiom a\n; @goal\n(assert false)\n",
        "c_nul_byte": b"int f(int x) {\x00 return x; }\n",
        "java_unclosed_comment": b"/* unclosed comment\npublic class A {}\n",
        "py_nul_byte": b"def f(x: int) -> int:\x00\n    return x\n",
    }
    target = tmp_path / f"{hostile_id}{ext}"
    target.write_bytes(payloads[hostile_id])
    return ProverContext(target=target)


@then(parsers.parse('ProverRegistry raises a fail-closed exception matching "{err_substr}"'))
def then_registry_raises_fail_closed(prover_ctx: ProverContext, err_substr: str) -> None:
    import pytest

    from first_ade.provers.registry import ProverRegistry

    assert prover_ctx.target is not None
    with pytest.raises(Exception) as exc_info:
        ProverRegistry().verify(prover_ctx.target)
    assert err_substr.lower() in str(exc_info.value).lower()
