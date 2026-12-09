"""Executable pytest-bdd step suite for features/adversarial_edge_cases_and_boundaries.feature."""

from __future__ import annotations

from pathlib import Path

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from first_ade.ports import VerificationOptions, VerificationSummary
from first_ade.provers.registry import ProverRegistry
from tests.bdd.conftest import PolyglotBddContext, verify_source_text

scenarios("../../features/adversarial_edge_cases_and_boundaries.feature")

_ADV_CASES: dict[str, str] = {
    "vacuous_java": (
        "public class V {\n// @axiom\n// @requires x > 5 && x < 2\n"
        "// @ensures result == x\npublic static int ax(int x) { return x; }\n}\n"
    ),
    "vacuous_ts": (
        "// @axiom\n// @mode safeint\n// @requires x > 5 && x < 2\n"
        "// @ensures result === x\nexport function ax(x: number): number { return x; }\n"
    ),
    "vacuous_js": (
        "// @axiom\n// @param x: number\n// @mode safeint\n// @requires x > 5 && x < 2\n"
        "// @ensures result === x\nfunction ax(x) { return x; }\n"
    ),
    "vacuous_go": (
        "package p\n// @axiom\n// @requires x > 5 && x < 2\n"
        "// @ensures result == x\nfunc Ax(x int32) int32 { return x }\n"
    ),
    "vacuous_rust": "// @axiom\n// @requires x > 5 && x < 2\n// @ensures result == x\npub fn ax(x: i32) -> i32 { x }\n",
    "vacuous_c": "// @axiom\n// @requires x > 5 && x < 2\n// @ensures result == x\nint ax(int x) { return x; }\n",
    "vacuous_cpp": "// @axiom\n// @requires x > 5 && x < 2\n// @ensures result == x\nint ax(int x) { return x; }\n",
    "vacuous_py_polyglot": (
        "# @axiom\n# @requires x > 5 and x < 2\n# @ensures result == x\ndef ax(x: int) -> int:\n    return x\n"
    ),
    "vacuous_smt2": (
        "; @axiom ax\n(declare-const x Int)\n(assert (> x 5))\n(assert (< x 2))\n; @goal\n(assert (not (>= x 0)))\n"
    ),
    "loop_exact_64_c_proved": (
        "#include <stdint.h>\n// @axiom\n// @requires x >= 0 && x <= 100\n// @ensures result == x + 64\n"
        "int32_t ax(int32_t x) {\n    int32_t acc = x;\n"
        "    for (int32_t i = 0; i < 64; i = i + 1) { acc += 1; }\n    return acc;\n}\n"
    ),
    "loop_over_65_c_unknown": (
        "#include <stdint.h>\n// @axiom\n// @requires x >= 0 && x <= 100\n// @ensures result == x + 65\n"
        "int32_t ax(int32_t x) {\n    int32_t acc = x;\n"
        "    for (int32_t i = 0; i < 65; i = i + 1) { acc += 1; }\n    return acc;\n}\n"
    ),
    "loop_exact_64_rs_prv": (
        "// @axiom\n// @requires x >= 0 && x <= 100\n// @ensures result == x + 64\n"
        "pub fn ax(x: i32) -> i32 {\n    let mut acc: i32 = x;\n"
        "    for _i in 0..64 { acc += 1; }\n    acc\n}\n"
    ),
    "loop_over_65_rs_unk": (
        "// @axiom\n// @requires x >= 0 && x <= 100\n// @ensures result == x + 65\n"
        "pub fn ax(x: i32) -> i32 {\n    let mut acc: i32 = x;\n"
        "    for _i in 0..65 { acc += 1; }\n    acc\n}\n"
    ),
    "loop_exact_64_go_prv": (
        "package p\n// @axiom\n// @requires x >= 0 && x <= 100\n// @ensures result == x + 64\n"
        "func Ax(x int32) int32 {\n    acc := x\n"
        "    for i := 0; i < 64; i++ { acc = acc + 1 }\n    return acc\n}\n"
    ),
    "loop_over_65_go_unk": (
        "package p\n// @axiom\n// @requires x >= 0 && x <= 100\n// @ensures result == x + 65\n"
        "func Ax(x int32) int32 {\n    acc := x\n"
        "    for i := 0; i < 65; i++ { acc = acc + 1 }\n    return acc\n}\n"
    ),
    "loop_exact_64_ts_prv": (
        "// @axiom\n// @mode safeint\n// @requires x >= 0 && x <= 100\n// @ensures result === x + 64\n"
        "export function ax(x: number): number {\n    let acc: number = x;\n"
        "    for (let i: number = 0; i < 64; i = i + 1) { acc = acc + 1; }\n    return acc;\n}\n"
    ),
    "loop_over_65_ts_unk": (
        "// @axiom\n// @mode safeint\n// @requires x >= 0 && x <= 100\n// @ensures result === x + 65\n"
        "export function ax(x: number): number {\n    let acc: number = x;\n"
        "    for (let i: number = 0; i < 65; i = i + 1) { acc = acc + 1; }\n    return acc;\n}\n"
    ),
    "recursion_c_unknown": (
        "#include <stdint.h>\n// @axiom\n// @requires n >= 0\n// @ensures result >= 0\n"
        "int32_t ax(int32_t n) {\n    if (n <= 0) { return 0; }\n    return ax(n - 1);\n}\n"
    ),
    "recursion_rust_unknown": (
        "// @axiom\n// @requires n >= 0\n// @ensures result >= 0\n"
        "pub fn ax(n: i32) -> i32 {\n    if n <= 0 { return 0; }\n    ax(n - 1)\n}\n"
    ),
    "while_loop_java_unk": (
        "public class W {\n// @axiom\n// @requires n >= 0\n// @ensures result == 0\n"
        "public static int ax(int n) {\n    while (n > 0) { n = n - 1; }\n    return n;\n}\n}\n"
    ),
    "early_unreachable_vac": (
        "#include <stdint.h>\n// @axiom\n// @requires x > 10 && x < 10\n"
        "// @ensures result >= 0\nint32_t ax(int32_t x) { return x; }\n"
    ),
    "py_floor_div_7_neg2": (
        "# @axiom\n# @requires a == 7 and b == -2\n# @ensures result == -4\n"
        "def ax(a: int, b: int) -> int:\n    return a // b\n"
    ),
    "py_floor_mod_neg7_2": (
        "# @axiom\n# @requires a == -7 and b == 2\n# @ensures result == 1\n"
        "def ax(a: int, b: int) -> int:\n    return a % b\n"
    ),
    "c_trunc_div_7_neg2": (
        "#include <stdint.h>\n// @axiom\n// @requires a == 7 && b == -2\n"
        "// @ensures result == -3\nint32_t ax(int32_t a, int32_t b) { return a / b; }\n"
    ),
    "c_trunc_mod_neg7_2": (
        "#include <stdint.h>\n// @axiom\n// @requires a == -7 && b == 2\n"
        "// @ensures result == -1\nint32_t ax(int32_t a, int32_t b) { return a % b; }\n"
    ),
    "java_trunc_div_7_neg2": (
        "public class D {\n// @axiom\n// @requires a == 7 && b == -2\n"
        "// @ensures result == -3\npublic static int ax(int a, int b) { return a / b; }\n}\n"
    ),
    "java_trunc_mod_neg7_2": (
        "public class D {\n// @axiom\n// @requires a == -7 && b == 2\n"
        "// @ensures result == -1\npublic static int ax(int a, int b) { return a % b; }\n}\n"
    ),
    "go_trunc_div_7_neg2": (
        "package p\n// @axiom\n// @requires a == 7 && b == -2\n"
        "// @ensures result == -3\nfunc Ax(a, b int32) int32 { return a / b }\n"
    ),
    "go_trunc_mod_neg7_2": (
        "package p\n// @axiom\n// @requires a == -7 && b == 2\n"
        "// @ensures result == -1\nfunc Ax(a, b int32) int32 { return a % b }\n"
    ),
    "rust_trunc_div_7_neg2": (
        "// @axiom\n// @requires a == 7 && b == -2\n"
        "// @ensures result == -3\npub fn ax(a: i32, b: i32) -> i32 { a / b }\n"
    ),
    "rust_trunc_mod_neg7_2": (
        "// @axiom\n// @requires a == -7 && b == 2\n"
        "// @ensures result == -1\npub fn ax(a: i32, b: i32) -> i32 { a % b }\n"
    ),
    "ts_bigint_trunc_7_n2": (
        "// @axiom\n// @requires a === 7n && b === -2n\n"
        "// @ensures result === -3n\nexport function ax(a: bigint, b: bigint): bigint { return a / b; }\n"
    ),
    "ts_bigint_rem_n7_2": (
        "// @axiom\n// @requires a === -7n && b === 2n\n"
        "// @ensures result === -1n\nexport function ax(a: bigint, b: bigint): bigint { return a % b; }\n"
    ),
    "c_bucket_nonneg_fix": (
        "#include <stdint.h>\n// @axiom\n"
        "// @requires h >= -1000 && h <= 1000 && n >= 1 && n <= 1024\n"
        "// @ensures result >= 0 && result < n\n"
        "int32_t ax(int32_t h, int32_t n) { return ((h % n) + n) % n; }\n"
    ),
    "c_bucket_naive_bug": (
        "#include <stdint.h>\n// @axiom\n"
        "// @requires h >= -1000 && h <= 1000 && n >= 1 && n <= 1024\n"
        "// @ensures result >= 0 && result < n\n"
        "int32_t ax(int32_t h, int32_t n) { return h % n; }\n"
    ),
    "bom_crlf_unicode_c": (
        "#include <stdint.h>\r\n// Unicode café 🚀\r\n// @axiom\r\n"
        "// @requires x >= 0 && x <= 10\r\n// @ensures result == x + 1\r\n"
        "int32_t ax(int32_t x) { return x + 1; }\r\n"
    ),
    "bom_crlf_unicode_java": (
        "public class U {\r\n// Café ✓\r\n// @axiom\r\n"
        "// @requires x >= 0 && x <= 10\r\n// @ensures result == x + 1\r\n"
        "public static int ax(int x) { return x + 1; }\r\n}\r\n"
    ),
    "zero_axiom_c_empty": "#include <stdint.h>\nint32_t plain(int32_t x) { return x + 1; }\n",
    "zero_axiom_rust_empty": "pub fn plain(x: i32) -> i32 { x + 1 }\n",
    "zero_axiom_go_empty": "package p\nfunc Plain(x int32) int32 { return x + 1 }\n",
    "zero_axiom_ts_empty": "export function plain(x: number): number { return x + 1; }\n",
    "zero_axiom_smt2_empty": "(set-logic QF_LIA)\n(declare-const x Int)\n",
}


@given(parsers.parse('an adversarial boundary case "{case_id}" in extension "{ext}"'), target_fixture="adv_ctx")
def given_adv_case(case_id: str, ext: str) -> PolyglotBddContext:
    assert case_id in _ADV_CASES
    ctx = PolyglotBddContext()
    ctx.profile = f"{case_id}|{ext}"
    return ctx


@when(parsers.parse('ProverRegistry verifies that adversarial case on "{platform}"'))
def when_verify_adv_case(tmp_path: Path, adv_ctx: PolyglotBddContext, platform: str) -> None:
    case_id, ext = (adv_ctx.profile or "|").split("|")
    real_ext = ".java" if ext == ".jv" else ext
    raw_code = _ADV_CASES[case_id]
    if case_id.startswith("bom_crlf_"):
        target = tmp_path / f"{case_id}{real_ext}"
        target.write_bytes(b"\xef\xbb\xbf" + raw_code.encode("utf-8"))
        adv_ctx.target = target
        adv_ctx.results = ProverRegistry(VerificationOptions(platforms=(platform,))).verify(target)
        return
    target, results = verify_source_text(
        tmp_path,
        f"{case_id}{real_ext}",
        raw_code,
        platforms=(platform,),
    )
    adv_ctx.target = target
    adv_ctx.results = results


@then(parsers.parse('the adversarial verdict is "{expected_status}"'))
def then_adv_verdict(adv_ctx: PolyglotBddContext, expected_status: str) -> None:
    if expected_status == "EMPTY":
        assert adv_ctx.results == []
        assert VerificationSummary(results=()).ok is False
        return
    assert len(adv_ctx.results) == 1
    assert adv_ctx.results[0].status.value == expected_status, adv_ctx.results[0].message


@given(parsers.parse('a hostile adversarial payload "{hostile_id}"'), target_fixture="adv_ctx")
def given_hostile_adv(hostile_id: str) -> PolyglotBddContext:
    ctx = PolyglotBddContext()
    ctx.profile = hostile_id
    return ctx


@when("ProverRegistry runs against that hostile adversarial payload")
def when_run_hostile_adv(tmp_path: Path, adv_ctx: PolyglotBddContext, monkeypatch: pytest.MonkeyPatch) -> None:
    hostile_id = adv_ctx.profile or ""
    if hostile_id == "bogus_rlimit_zero":
        try:
            ProverRegistry(VerificationOptions(rlimit=0))
        except Exception as exc:
            adv_ctx.error = exc
        return
    if hostile_id == "missing_path":
        try:
            ProverRegistry().verify(tmp_path / "does_not_exist.c")
        except Exception as exc:
            adv_ctx.error = exc
        return
    if hostile_id == "broken_symlink":
        link = tmp_path / "broken.c"
        link.symlink_to(tmp_path / "missing_target.c")
        try:
            ProverRegistry().verify(link)
        except Exception as exc:
            adv_ctx.error = exc
        return
    if hostile_id == "native_check_empty_path":
        c_file = tmp_path / "valid.c"
        c_file.write_text("// @axiom\n// @ensures result == 1\nint f(void) { return 1; }\n", encoding="utf-8")
        monkeypatch.setenv("PATH", "")
        try:
            ProverRegistry(VerificationOptions(native_check=True)).verify(c_file)
        except Exception as exc:
            adv_ctx.error = exc
        return

    byte_cases: dict[str, tuple[str, bytes]] = {
        "nul_byte_c": ("nul.c", b"int f(int x) {\x00 return x; }\n"),
        "invalid_utf8_rust": ("bad.rs", b"// @axiom\npub fn f() -> i32 { 0 }\xff\xfe\n"),
        "invalid_utf8_smt2": ("bad.smt2", b"; @axiom a\n(assert false)\xff\xfe\n"),
        "unterminated_block_go": ("bad.go", b"package p\n/* unterminated comment\n"),
        "smt_cmd_reset": ("bad_reset.smt2", b"(reset)\n; @axiom a\n; @goal\n(assert false)\n"),
        "smt_cmd_reset_assertions": ("bad_ra.smt2", b"; @axiom a\n(reset-assertions)\n; @goal\n(assert false)\n"),
        "smt_cmd_after_exit": (
            "after_exit.smt2",
            b"; @axiom a\n(declare-const x Int)\n; @goal\n(assert false)\n(exit)\n(assert true)\n",
        ),
        "smt_premature_exit": (
            "pre_exit.smt2",
            b"; @axiom a\n(declare-const x Int)\n(exit)\n; @goal\n(assert false)\n",
        ),
        "smt_unknown_logic": ("bad_logic.smt2", b"(set-logic BOGUS_99)\n; @axiom a\n; @goal\n(assert false)\n"),
        "smt_unbalanced_paren": ("bad_paren.smt2", b"; @axiom a\n(declare-const x Int\n; @goal\n(assert false)\n"),
        "smt_duplicate_axiom_name": (
            "dup.smt2",
            b"; @axiom x\n; @goal\n(assert false)\n; @axiom x\n; @goal\n(assert false)\n",
        ),
    }
    fname, payload = byte_cases[hostile_id]
    target = tmp_path / fname
    target.write_bytes(payload)
    try:
        ProverRegistry().verify(target)
    except Exception as exc:
        adv_ctx.error = exc


@then(parsers.parse('the hostile payload fails closed with "{expected_kind}" and message "{err_hint}"'))
def then_hostile_fails_closed(adv_ctx: PolyglotBddContext, expected_kind: str, err_hint: str) -> None:
    assert adv_ctx.error is not None, "Expected fail-closed exception, got none"
    exc_name = type(adv_ctx.error).__name__
    if expected_kind == "FileNotFound":
        assert isinstance(adv_ctx.error, FileNotFoundError)
    elif expected_kind == "NativeError":
        assert "NativeCheckError" in exc_name
    elif expected_kind == "ValueError":
        assert isinstance(adv_ctx.error, ValueError), f"Expected ValueError, got {exc_name}: {adv_ctx.error}"
    else:
        raise ValueError(f"Unknown expected_kind: {expected_kind}")
    assert err_hint.lower() in str(adv_ctx.error).lower(), str(adv_ctx.error)


@when(
    "ProverRegistry verifies a multi-verdict mixed file containing proved, refuted, vacuous, and unknown axioms",
    target_fixture="adv_ctx",
)
def when_verify_multi_verdict_file(tmp_path: Path) -> PolyglotBddContext:
    code = """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 1
        int32_t first_proved(int32_t x) { return x + 1; }

        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result > 50
        int32_t second_refuted(int32_t x) { return x; }

        // @axiom
        // @requires x > 5 && x < 2
        // @ensures result == x
        int32_t third_vacuous(int32_t x) { return x; }

        // @axiom
        // @requires n >= 0
        // @ensures result == 0
        int32_t fourth_unknown(int32_t n) {
            while (n > 0) { n = n - 1; }
            return n;
        }
    """
    target, results = verify_source_text(tmp_path, "mixed_outcomes.c", code)
    return PolyglotBddContext(target=target, results=results)


@then("all 4 verdicts are returned in exact source declaration order with summary ok equal to False")
def then_multi_verdict_ordered(adv_ctx: PolyglotBddContext) -> None:
    assert [r.axiom_id for r in adv_ctx.results] == [
        "first_proved",
        "second_refuted",
        "third_vacuous",
        "fourth_unknown",
    ]
    assert [r.status.value for r in adv_ctx.results] == ["proved", "refuted", "vacuous", "unknown"]
    assert VerificationSummary(results=tuple(adv_ctx.results)).ok is False
