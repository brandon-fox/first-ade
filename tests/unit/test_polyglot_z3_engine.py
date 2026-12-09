"""Comprehensive unit tests for Polyglot Typed IR, Z3 semantics, and 3-stage Z3 engine."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from typing import Any

import pytest

from first_ade.platforms import get_platform
from first_ade.ports import VerdictStatus
from first_ade.provers.crosshair_prover import CrossHairProver
from first_ade.provers.polyglot import (
    MAX_LOOP_UNROLL,
    ArrayLit,
    AssertStmt,
    AssignStmt,
    AxiomFunction,
    BinaryOp,
    BoolLit,
    BoolType,
    BoundedForStmt,
    BVType,
    CallExpr,
    CastExpr,
    FloatLit,
    FPType,
    IfStmt,
    InfLit,
    IntLit,
    IntType,
    Language,
    LetStmt,
    NaNLit,
    NegZeroLit,
    OptionType,
    Param,
    PlatformConstExpr,
    PlatformConstKind,
    PlatformType,
    PlatformTypeKind,
    PolyglotZ3Engine,
    ReturnStmt,
    SafeIntType,
    SizeofExpr,
    StringType,
    StrLit,
    TernaryExpr,
    TrapKind,
    UnaryOp,
    UnsupportedExpr,
    UnsupportedStmt,
    Var,
    VerificationMode,
    resolve_ir_type,
    verify_axiom,
)

LINUX_X64 = get_platform("linux-x86_64")
LINUX_ARM64 = get_platform("linux-arm64")
WINDOWS_X64 = get_platform("windows-x86_64")
WASM32 = get_platform("wasm32")
ARM32 = get_platform("embedded-arm32")
S390X = get_platform("s390x")
MIPS_BE = get_platform("mips-be")
JVM = get_platform("jvm")
NODE_V8 = get_platform("node-v8")

I8 = BVType(8, signed=True)
U8 = BVType(8, signed=False)
I16 = BVType(16, signed=True)
U16 = BVType(16, signed=False)
I32 = BVType(32, signed=True)
U32 = BVType(32, signed=False)
I64 = BVType(64, signed=True)
U64 = BVType(64, signed=False)
I128 = BVType(128, signed=True)
U128 = BVType(128, signed=False)
FP32 = FPType(32)
FP64 = FPType(64)
SAFE53 = SafeIntType(53)
INT = IntType()
BOOL = BoolType()
STR = StringType()


# ===========================================================================
# 1. IR Construction, Validation & Engine Option Hardening
# ===========================================================================


class TestIRAndEngineValidation:
    def test_ir_dataclasses_are_frozen(self) -> None:
        ty = BVType(32, signed=True)
        with pytest.raises(dataclasses.FrozenInstanceError):
            ty.bits = 64  # type: ignore[misc]
        lit = IntLit(42)
        with pytest.raises(dataclasses.FrozenInstanceError):
            lit.value = 0  # type: ignore[misc]

    @pytest.mark.parametrize("bad_bits", [0, -8, 7, 31, 256, True, False])
    def test_bvtype_invalid_bits(self, bad_bits: Any) -> None:
        with pytest.raises(ValueError):
            BVType(bad_bits, signed=True)

    def test_bvtype_invalid_signed(self) -> None:
        with pytest.raises(ValueError):
            BVType(32, signed=1)  # type: ignore[arg-type]

    @pytest.mark.parametrize("bad_bits", [16, 128, 0, True, False])
    def test_fptype_invalid_bits(self, bad_bits: Any) -> None:
        with pytest.raises(ValueError):
            FPType(bad_bits)

    @pytest.mark.parametrize("bad_bits", [0, -1, True, False])
    def test_safeint_invalid_bits(self, bad_bits: Any) -> None:
        with pytest.raises(ValueError):
            SafeIntType(bad_bits)

    def test_literal_and_op_validation(self) -> None:
        with pytest.raises(ValueError):
            IntLit(True)
        with pytest.raises(ValueError):
            FloatLit(True)  # type: ignore[arg-type]
        assert FloatLit(5).value == 5.0
        assert isinstance(FloatLit(5).value, float)
        with pytest.raises(ValueError):
            BoolLit(1)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            UnaryOp("++", Var("x"))  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            BinaryOp("**", Var("x"), Var("y"))  # type: ignore[arg-type]

    def test_axiom_function_normalization_and_validation(self) -> None:
        fn = AxiomFunction(
            name="norm_test",
            language="RUST",
            params=(Param("x", I32),),
            return_type=I32,
            mode="RELEASE",
            ensures=(BinaryOp("==", Var("result"), Var("x")),),
            body=(ReturnStmt(Var("x")),),
        )
        assert fn.canonical_language is Language.RUST
        assert fn.canonical_mode is VerificationMode.RELEASE

        with pytest.raises(ValueError):
            AxiomFunction(name="bad_lang", language="cobol", params=(), return_type=I32)
        with pytest.raises(ValueError):
            AxiomFunction(name="bad_mode", language=Language.C, params=(), return_type=I32, mode="turbo")
        with pytest.raises(ValueError):
            AxiomFunction(
                name="dup_param",
                language=Language.C,
                params=(Param("x", I32), Param("x", I32)),
                return_type=I32,
            )

    @pytest.mark.parametrize("bad_timeout", [0, 0.0, -0.0, -1.5, float("nan"), float("inf"), float("-inf"), True, "1"])
    def test_engine_invalid_timeout(self, bad_timeout: Any) -> None:
        with pytest.raises(ValueError):
            PolyglotZ3Engine(timeout=bad_timeout)

    def test_engine_huge_int_overflow_timeout(self) -> None:
        with pytest.raises(ValueError):
            PolyglotZ3Engine(timeout=10**400)

    @pytest.mark.parametrize("bad_rlimit", [0, -1, True, False, 1.5, "10"])
    def test_engine_invalid_rlimit(self, bad_rlimit: Any) -> None:
        with pytest.raises(ValueError):
            PolyglotZ3Engine(rlimit=bad_rlimit)

    def test_verify_axiom_rejects_non_platform(self) -> None:
        fn = AxiomFunction(
            name="id",
            language=Language.JAVA,
            params=(Param("x", I32),),
            return_type=I32,
            ensures=(BinaryOp("==", Var("result"), Var("x")),),
            body=(ReturnStmt(Var("x")),),
        )
        with pytest.raises(TypeError):
            verify_axiom(fn, "linux-x86_64")  # type: ignore[arg-type]


# ===========================================================================
# 2. Three-Stage Fail-Closed Engine Outcomes
# ===========================================================================


class TestThreeStageOutcomes:
    def test_stage3_proved_and_metadata(self) -> None:
        fn = AxiomFunction(
            name="inc_bounded",
            language=Language.JAVA,
            params=(Param("x", I32),),
            return_type=I32,
            requires=(BinaryOp("<", Var("x"), IntLit(100)),),
            ensures=(BinaryOp(">", Var("result"), Var("x")),),
            body=(ReturnStmt(BinaryOp("+", Var("x"), IntLit(1))),),
            source_file="Sample.java",
        )
        res = verify_axiom(fn, JVM)
        assert res.status is VerdictStatus.PROVED
        assert res.counterexample is None
        assert res.elapsed_ms >= 0.0
        assert res.prover == "polyglot-z3"
        assert res.language == "java"
        assert res.platform == "jvm"
        assert res.source_file == "Sample.java"

    def test_stage1_vacuous_with_unsat_core(self) -> None:
        fn = AxiomFunction(
            name="contradictory_pre",
            language=Language.JAVA,
            params=(Param("x", I32),),
            return_type=I32,
            requires=(BinaryOp("&&", BinaryOp(">", Var("x"), IntLit(10)), BinaryOp("<", Var("x"), IntLit(5))),),
            ensures=(BinaryOp("==", Var("result"), IntLit(999)),),
            body=(ReturnStmt(Var("x")),),
        )
        res = verify_axiom(fn, JVM)
        assert res.status is VerdictStatus.VACUOUS
        assert res.counterexample is None
        assert "requires_0" in res.message
        assert "requires_1" in res.message

    def test_stage2_trap_refuted_with_signed_counterexample(self) -> None:
        fn = AxiomFunction(
            name="c_add_ub",
            language=Language.C,
            params=(Param("a", I32), Param("b", I32)),
            return_type=I32,
            ensures=(BinaryOp("==", Var("result"), Var("result")),),
            body=(ReturnStmt(BinaryOp("+", Var("a"), Var("b"))),),
        )
        res = verify_axiom(fn, LINUX_X64)
        assert res.status is VerdictStatus.REFUTED
        assert res.counterexample is not None
        assert res.counterexample.startswith("trap=signed_overflow_ub(")
        assert TrapKind.SIGNED_OVERFLOW_UB.value in res.message

    def test_stage3_postcondition_refuted_with_inputs_and_result(self) -> None:
        fn = AxiomFunction(
            name="java_wrap_bug",
            language=Language.JAVA,
            params=(Param("x", I32),),
            return_type=I32,
            requires=(BinaryOp(">=", Var("x"), IntLit(0)),),
            ensures=(BinaryOp(">", Var("result"), Var("x")),),
            body=(ReturnStmt(BinaryOp("+", Var("x"), IntLit(1))),),
        )
        res = verify_axiom(fn, JVM)
        assert res.status is VerdictStatus.REFUTED
        assert res.counterexample is not None
        assert "x=2147483647" in res.counterexample
        assert "result=-2147483648" in res.counterexample

    def test_unknown_missing_ensures(self) -> None:
        fn = AxiomFunction(
            name="no_post",
            language=Language.JAVA,
            params=(Param("x", I32),),
            return_type=I32,
            body=(ReturnStmt(Var("x")),),
        )
        res = verify_axiom(fn, JVM)
        assert res.status is VerdictStatus.UNKNOWN
        assert res.counterexample is None
        assert "@ensures" in res.message

    def test_unknown_unsupported_reason_expr_stmt_and_call(self) -> None:
        fn_reason = AxiomFunction(
            name="flagged",
            language=Language.RUST,
            params=(),
            return_type=I32,
            ensures=(BoolLit(True),),
            unsupported_reason="unsafe block not supported",
            line=17,
        )
        r1 = verify_axiom(fn_reason, LINUX_X64)
        assert r1.status is VerdictStatus.UNKNOWN
        assert r1.counterexample is None
        assert "unsafe block" in r1.message
        assert "17" in r1.message

        fn_expr = AxiomFunction(
            name="bad_expr",
            language=Language.JAVA,
            params=(),
            return_type=I32,
            ensures=(BinaryOp("==", Var("result"), IntLit(0)),),
            body=(ReturnStmt(UnsupportedExpr("lambda unsupported", line=9)),),
        )
        r2 = verify_axiom(fn_expr, JVM)
        assert r2.status is VerdictStatus.UNKNOWN
        assert "lambda unsupported" in r2.message

        fn_ens_expr = AxiomFunction(
            name="bad_ens_expr",
            language=Language.JAVA,
            params=(),
            return_type=I32,
            ensures=(UnsupportedExpr("quantifier unsupported", line=3),),
            body=(ReturnStmt(IntLit(0)),),
        )
        r3 = verify_axiom(fn_ens_expr, JVM)
        assert r3.status is VerdictStatus.UNKNOWN
        assert "quantifier unsupported" in r3.message

        fn_stmt = AxiomFunction(
            name="bad_stmt",
            language=Language.GO,
            params=(),
            return_type=I32,
            ensures=(BoolLit(True),),
            body=(UnsupportedStmt("unbounded while loop", line=12), ReturnStmt(IntLit(0))),
        )
        r4 = verify_axiom(fn_stmt, LINUX_X64)
        assert r4.status is VerdictStatus.UNKNOWN
        assert "unbounded while loop" in r4.message

        fn_call = AxiomFunction(
            name="bad_call",
            language=Language.C,
            params=(Param("x", I32),),
            return_type=I32,
            ensures=(BoolLit(True),),
            body=(ReturnStmt(CallExpr("unknown_ffi_call", (Var("x"),))),),
        )
        r5 = verify_axiom(fn_call, LINUX_X64)
        assert r5.status is VerdictStatus.UNKNOWN
        assert "unknown_ffi_call" in r5.message

    def test_unknown_fallthrough_without_return(self) -> None:
        fn_empty = AxiomFunction(
            name="no_return",
            language=Language.JAVA,
            params=(Param("x", I32),),
            return_type=I32,
            ensures=(BoolLit(True),),
            body=(),
        )
        r1 = verify_axiom(fn_empty, JVM)
        assert r1.status is VerdictStatus.UNKNOWN
        assert "returning" in r1.message

        fn_partial = AxiomFunction(
            name="partial_return",
            language=Language.JAVA,
            params=(Param("x", I32),),
            return_type=I32,
            ensures=(BinaryOp(">=", Var("result"), IntLit(0)),),
            body=(IfStmt(BinaryOp(">", Var("x"), IntLit(0)), (ReturnStmt(Var("x")),)),),
        )
        r2 = verify_axiom(fn_partial, JVM)
        assert r2.status is VerdictStatus.UNKNOWN
        assert r2.counterexample is None

    def test_unknown_via_rlimit(self) -> None:
        fn = AxiomFunction(
            name="rlimit_hit",
            language=Language.JAVA,
            params=(Param("a", I64), Param("b", I64)),
            return_type=I64,
            ensures=(BinaryOp("==", BinaryOp("*", Var("a"), Var("b")), BinaryOp("*", Var("b"), Var("a"))),),
            body=(ReturnStmt(BinaryOp("*", Var("a"), Var("b"))),),
        )
        res = verify_axiom(fn, JVM, rlimit=1)
        assert res.status is VerdictStatus.UNKNOWN
        assert res.counterexample is None
        assert "resource" in res.message.lower() or "rlimit" in res.message.lower() or "canceled" in res.message.lower()

    def test_unknown_via_tiny_timeout_on_hard_fp64(self) -> None:
        # Nonlinear FP64 multiplication/division identity check is slow for Z3 and times out at 1ms
        fn = AxiomFunction(
            name="fp_hard_timeout",
            language=Language.TYPESCRIPT,
            params=(Param("a", FP64), Param("b", FP64), Param("c", FP64)),
            return_type=FP64,
            requires=(
                CallExpr("isFinite", (Var("a"),)),
                CallExpr("isFinite", (Var("b"),)),
                CallExpr("isFinite", (Var("c"),)),
            ),
            ensures=(
                BinaryOp(
                    "===",
                    BinaryOp("/", BinaryOp("*", Var("a"), Var("b")), Var("c")),
                    BinaryOp("*", Var("a"), BinaryOp("/", Var("b"), Var("c"))),
                ),
            ),
            body=(ReturnStmt(BinaryOp("*", Var("a"), Var("b"))),),
        )
        res = verify_axiom(fn, NODE_V8, timeout=0.001)
        assert res.status in (VerdictStatus.UNKNOWN, VerdictStatus.REFUTED)
        if res.status is VerdictStatus.UNKNOWN:
            assert res.counterexample is None


# ===========================================================================
# 3. Signed Remainder (SRem vs SMod) & Python Floor // / %
# ===========================================================================


class TestRemainderAndDivisionSemantics:
    @pytest.mark.parametrize("lang", [Language.C, Language.JAVA, Language.GO, Language.RUST])
    @pytest.mark.parametrize(
        ("dividend", "divisor", "expected_rem"),
        [
            (7, 2, 1),
            (-7, 2, -1),
            (7, -2, 1),
            (-7, -2, -1),
            (6, -2, 0),
            (-6, 2, 0),
        ],
    )
    def test_srem_truncating_remainder_across_languages(
        self,
        lang: Language,
        dividend: int,
        divisor: int,
        expected_rem: int,
    ) -> None:
        fn = AxiomFunction(
            name="srem_check",
            language=lang,
            params=(),
            return_type=I32,
            ensures=(BinaryOp("==", Var("result"), IntLit(expected_rem)),),
            body=(ReturnStmt(BinaryOp("%", IntLit(dividend, I32), IntLit(divisor, I32))),),
        )
        res = verify_axiom(fn, LINUX_X64)
        assert res.status is VerdictStatus.PROVED

    @pytest.mark.parametrize("lang", [Language.C, Language.JAVA, Language.GO, Language.RUST])
    def test_srem_can_be_negative_refutes_nonnegative_claim(self, lang: Language) -> None:
        fn = AxiomFunction(
            name="rem_nonneg_bug",
            language=lang,
            params=(Param("a", I32),),
            return_type=I32,
            ensures=(BinaryOp(">=", Var("result"), IntLit(0)),),
            body=(ReturnStmt(BinaryOp("%", Var("a"), IntLit(2))),),
        )
        res = verify_axiom(fn, LINUX_X64)
        assert res.status is VerdictStatus.REFUTED
        assert res.counterexample is not None
        assert "result=-1" in res.counterexample

    @pytest.mark.parametrize(
        ("a", "b", "exp_q", "exp_r"),
        [
            (7, 2, 3, 1),
            (-7, 2, -4, 1),
            (7, -2, -4, -1),
            (-7, -2, 3, -1),
            (6, -2, -3, 0),
            (-6, -2, 3, 0),
            (-6, 2, -3, 0),
            (0, -2, 0, 0),
        ],
    )
    def test_python_floor_divmod_all_quadrants(self, a: int, b: int, exp_q: int, exp_r: int) -> None:
        fn_q = AxiomFunction(
            name="py_floordiv",
            language=Language.PYTHON,
            params=(),
            return_type=INT,
            ensures=(BinaryOp("==", Var("result"), IntLit(exp_q)),),
            body=(ReturnStmt(BinaryOp("//", IntLit(a), IntLit(b))),),
        )
        fn_r = AxiomFunction(
            name="py_floormod",
            language=Language.PYTHON,
            params=(),
            return_type=INT,
            ensures=(BinaryOp("==", Var("result"), IntLit(exp_r)),),
            body=(ReturnStmt(BinaryOp("%", IntLit(a), IntLit(b))),),
        )
        assert verify_axiom(fn_q, LINUX_X64).status is VerdictStatus.PROVED
        assert verify_axiom(fn_r, LINUX_X64).status is VerdictStatus.PROVED

    def test_python_floor_divmod_universal_identity_and_divzero(self) -> None:
        fn_id = AxiomFunction(
            name="py_divmod_id",
            language=Language.PYTHON,
            params=(Param("a", INT), Param("b", INT)),
            return_type=INT,
            requires=(BinaryOp("!=", Var("b"), IntLit(0)),),
            ensures=(
                BinaryOp("==", Var("result"), Var("a")),
                BinaryOp(
                    "==>",
                    BinaryOp(">", Var("b"), IntLit(0)),
                    BinaryOp(
                        "&&",
                        BinaryOp(">=", BinaryOp("%", Var("a"), Var("b")), IntLit(0)),
                        BinaryOp("<", BinaryOp("%", Var("a"), Var("b")), Var("b")),
                    ),
                ),
            ),
            body=(
                LetStmt("q", BinaryOp("//", Var("a"), Var("b"))),
                LetStmt("r", BinaryOp("%", Var("a"), Var("b"))),
                ReturnStmt(BinaryOp("+", BinaryOp("*", Var("b"), Var("q")), Var("r"))),
            ),
        )
        assert verify_axiom(fn_id, LINUX_X64).status is VerdictStatus.PROVED

        fn_dz = AxiomFunction(
            name="py_divzero",
            language=Language.PYTHON,
            params=(Param("a", INT), Param("b", INT)),
            return_type=INT,
            ensures=(BoolLit(True),),
            body=(ReturnStmt(BinaryOp("//", Var("a"), Var("b"))),),
        )
        res = verify_axiom(fn_dz, LINUX_X64)
        assert res.status is VerdictStatus.REFUTED
        assert res.counterexample is not None
        assert "div_by_zero" in res.counterexample


# ===========================================================================
# 4. Div-By-Zero, Short-Circuit Guards & MIN / -1
# ===========================================================================


class TestDivZeroShortCircuitAndMinDivNeg1:
    def test_short_circuit_and_or_ternary_if_prevent_false_traps(self) -> None:
        # b != 0 && a / b > 0
        fn_and = AxiomFunction(
            name="sc_and",
            language=Language.JAVA,
            params=(Param("a", I32), Param("b", I32)),
            return_type=BOOL,
            ensures=(BinaryOp("==>", BinaryOp("==", Var("b"), IntLit(0)), UnaryOp("!", Var("result"))),),
            body=(
                ReturnStmt(
                    BinaryOp(
                        "&&",
                        BinaryOp("!=", Var("b"), IntLit(0)),
                        BinaryOp(">", BinaryOp("/", Var("a"), Var("b")), IntLit(0)),
                    )
                ),
            ),
        )
        assert verify_axiom(fn_and, JVM).status is VerdictStatus.PROVED

        # b == 0 || a / b >= -2147483648
        fn_or = AxiomFunction(
            name="sc_or",
            language=Language.JAVA,
            params=(Param("a", I32), Param("b", I32)),
            return_type=BOOL,
            ensures=(Var("result"),),
            body=(
                ReturnStmt(
                    BinaryOp(
                        "||",
                        BinaryOp("==", Var("b"), IntLit(0)),
                        BinaryOp(">=", BinaryOp("/", Var("a"), Var("b")), IntLit(-2147483648)),
                    )
                ),
            ),
        )
        assert verify_axiom(fn_or, JVM).status is VerdictStatus.PROVED

        # Ternary b == 0 ? 0 : a / b
        fn_tern = AxiomFunction(
            name="sc_ternary",
            language=Language.JAVA,
            params=(Param("a", I32), Param("b", I32)),
            return_type=I32,
            ensures=(BinaryOp("==>", BinaryOp("==", Var("b"), IntLit(0)), BinaryOp("==", Var("result"), IntLit(0))),),
            body=(
                ReturnStmt(
                    TernaryExpr(BinaryOp("==", Var("b"), IntLit(0)), IntLit(0), BinaryOp("/", Var("a"), Var("b")))
                ),
            ),
        )
        assert verify_axiom(fn_tern, JVM).status is VerdictStatus.PROVED

        # Early return guard: if (b == 0) return 0; return a / b;
        fn_early = AxiomFunction(
            name="sc_early_return",
            language=Language.JAVA,
            params=(Param("a", I32), Param("b", I32)),
            return_type=I32,
            ensures=(BinaryOp("==>", BinaryOp("==", Var("b"), IntLit(0)), BinaryOp("==", Var("result"), IntLit(0))),),
            body=(
                IfStmt(BinaryOp("==", Var("b"), IntLit(0)), (ReturnStmt(IntLit(0)),)),
                ReturnStmt(BinaryOp("/", Var("a"), Var("b"))),
            ),
        )
        assert verify_axiom(fn_early, JVM).status is VerdictStatus.PROVED

    def test_rust_idiomatic_short_circuit_bounds_guard(self) -> None:
        # offset <= cap && len <= cap - offset (no false unsigned underflow panic in debug mode!)
        fn = AxiomFunction(
            name="rust_slice_bounds",
            language=Language.RUST,
            params=(Param("offset", U64), Param("len", U64), Param("cap", U64)),
            return_type=BOOL,
            ensures=(
                BinaryOp(
                    "==>",
                    Var("result"),
                    BinaryOp("<=", Var("offset"), Var("cap")),
                ),
            ),
            body=(
                ReturnStmt(
                    BinaryOp(
                        "&&",
                        BinaryOp("<=", Var("offset"), Var("cap")),
                        BinaryOp("<=", Var("len"), BinaryOp("-", Var("cap"), Var("offset"))),
                    )
                ),
            ),
        )
        assert verify_axiom(fn, LINUX_X64, profile="debug").status is VerdictStatus.PROVED

    def test_min_div_neg1_and_rem_across_java_go_c_rust(self) -> None:
        def _make(lang: Language, op: str, mode: VerificationMode | None = None) -> AxiomFunction:
            return AxiomFunction(
                name=f"{lang.value}_{op}",
                language=lang,
                params=(Param("a", I32), Param("b", I32)),
                return_type=I32,
                mode=mode,
                requires=(BinaryOp("!=", Var("b"), IntLit(0)),),
                ensures=(BinaryOp("==", Var("result"), Var("result")),),
                body=(ReturnStmt(BinaryOp(op, Var("a"), Var("b"))),),  # type: ignore[arg-type]
            )

        # Java & Go wrap MIN / -1 == MIN and MIN % -1 == 0 with NO trap
        assert verify_axiom(_make(Language.JAVA, "/"), JVM).status is VerdictStatus.PROVED
        assert verify_axiom(_make(Language.JAVA, "%"), JVM).status is VerdictStatus.PROVED
        assert verify_axiom(_make(Language.GO, "/"), LINUX_X64).status is VerdictStatus.PROVED
        assert verify_axiom(_make(Language.GO, "%"), LINUX_X64).status is VerdictStatus.PROVED

        # Verify Java concrete value MIN / -1 == MIN and MIN % -1 == 0
        fn_java_min = AxiomFunction(
            name="java_min_div",
            language=Language.JAVA,
            params=(),
            return_type=I32,
            ensures=(BinaryOp("==", Var("result"), IntLit(-2147483648)),),
            body=(ReturnStmt(BinaryOp("/", IntLit(-2147483648, I32), IntLit(-1, I32))),),
        )
        assert verify_axiom(fn_java_min, JVM).status is VerdictStatus.PROVED

        # C traps INT_MIN_DIV_NEG1 in BOTH strict_ub AND wrapv!
        for mode in (VerificationMode.STRICT_UB, VerificationMode.WRAPV):
            for op in ("/", "%"):
                res = verify_axiom(_make(Language.C, op, mode), LINUX_X64)
                assert res.status is VerdictStatus.REFUTED
                assert res.counterexample is not None
                assert TrapKind.INT_MIN_DIV_NEG1.value in res.counterexample
                assert "a=-2147483648" in res.counterexample
                assert "b=-1" in res.counterexample

        # Rust traps INT_MIN_DIV_NEG1 in BOTH debug AND release!
        for prof in ("debug", "release"):
            for op in ("/", "%"):
                res = verify_axiom(_make(Language.RUST, op), LINUX_X64, profile=prof)
                assert res.status is VerdictStatus.REFUTED
                assert res.counterexample is not None
                assert TrapKind.INT_MIN_DIV_NEG1.value in res.counterexample

    def test_signed_negation_and_abs_min_across_languages(self) -> None:
        def _neg_fn(lang: Language, mode: VerificationMode | None = None) -> AxiomFunction:
            return AxiomFunction(
                name="neg",
                language=lang,
                params=(Param("x", I32),),
                return_type=I32,
                mode=mode,
                ensures=(BinaryOp("==", Var("result"), Var("result")),),
                body=(ReturnStmt(UnaryOp("-", Var("x"))),),
            )

        assert verify_axiom(_neg_fn(Language.JAVA), JVM).status is VerdictStatus.PROVED
        assert verify_axiom(_neg_fn(Language.GO), LINUX_X64).status is VerdictStatus.PROVED

        res_c_ub = verify_axiom(_neg_fn(Language.C, VerificationMode.STRICT_UB), LINUX_X64)
        assert res_c_ub.status is VerdictStatus.REFUTED
        assert res_c_ub.counterexample is not None
        assert TrapKind.SIGNED_OVERFLOW_UB.value in res_c_ub.counterexample
        assert "x=-2147483648" in res_c_ub.counterexample

        assert verify_axiom(_neg_fn(Language.C, VerificationMode.WRAPV), LINUX_X64).status is VerdictStatus.PROVED

        res_rust_dbg = verify_axiom(_neg_fn(Language.RUST), LINUX_X64, profile="debug")
        assert res_rust_dbg.status is VerdictStatus.REFUTED
        assert res_rust_dbg.counterexample is not None
        assert TrapKind.RUST_OVERFLOW_PANIC.value in res_rust_dbg.counterexample

        assert verify_axiom(_neg_fn(Language.RUST), LINUX_X64, profile="release").status is VerdictStatus.PROVED


# ===========================================================================
# 5. Shift Semantics Across All Languages
# ===========================================================================


class TestShiftSemantics:
    def test_java_masked_shifts_and_ushr(self) -> None:
        fn_mask = AxiomFunction(
            name="java_shl_mask",
            language=Language.JAVA,
            params=(),
            return_type=I32,
            ensures=(BinaryOp("==", Var("result"), IntLit(1)),),
            body=(ReturnStmt(BinaryOp("<<", IntLit(1, I32), IntLit(32, I32))),),
        )
        assert verify_axiom(fn_mask, JVM).status is VerdictStatus.PROVED

        fn_ushr = AxiomFunction(
            name="java_ushr",
            language=Language.JAVA,
            params=(),
            return_type=I32,
            ensures=(BinaryOp("==", Var("result"), IntLit(2147483644)),),
            body=(ReturnStmt(BinaryOp(">>>", IntLit(-8, I32), IntLit(1, I32))),),
        )
        assert verify_axiom(fn_ushr, JVM).status is VerdictStatus.PROVED

    def test_go_shift_negative_panic_and_unmasked_wide_rhs(self) -> None:
        fn_neg = AxiomFunction(
            name="go_neg_shift",
            language=Language.GO,
            params=(Param("x", I32), Param("s", I32)),
            return_type=I32,
            ensures=(BoolLit(True),),
            body=(ReturnStmt(BinaryOp("<<", Var("x"), Var("s"))),),
        )
        res = verify_axiom(fn_neg, LINUX_X64)
        assert res.status is VerdictStatus.REFUTED
        assert res.counterexample is not None
        assert TrapKind.SHIFT_NEGATIVE_PANIC.value in res.counterexample

        # Unmasked shift >= width yields 0 for << and -1 for negative >>
        fn_unmasked = AxiomFunction(
            name="go_unmasked",
            language=Language.GO,
            params=(Param("x", I32),),
            return_type=I32,
            ensures=(BinaryOp("==", Var("result"), IntLit(0)),),
            body=(ReturnStmt(BinaryOp("<<", Var("x"), IntLit(32, U32))),),
        )
        assert verify_axiom(fn_unmasked, LINUX_X64).status is VerdictStatus.PROVED

        fn_sar_neg = AxiomFunction(
            name="go_sar_neg",
            language=Language.GO,
            params=(),
            return_type=I32,
            ensures=(BinaryOp("==", Var("result"), IntLit(-1)),),
            body=(ReturnStmt(BinaryOp(">>", IntLit(-8, I32), IntLit(32, U32))),),
        )
        assert verify_axiom(fn_sar_neg, LINUX_X64).status is VerdictStatus.PROVED

        # Wide RHS u32(256) shifting i8 MUST NOT silently narrow 256 -> 0!
        fn_wide_rhs = AxiomFunction(
            name="go_wide_rhs",
            language=Language.GO,
            params=(),
            return_type=I8,
            ensures=(BinaryOp("==", Var("result"), IntLit(0)),),
            body=(ReturnStmt(BinaryOp("<<", IntLit(1, I8), IntLit(256, U32))),),
        )
        assert verify_axiom(fn_wide_rhs, LINUX_X64).status is VerdictStatus.PROVED

    def test_rust_shift_debug_vs_release_and_wide_rhs(self) -> None:
        fn_wide = AxiomFunction(
            name="rust_wide_shift",
            language=Language.RUST,
            params=(Param("x", U8), Param("s", U32)),
            return_type=U8,
            requires=(BinaryOp("==", Var("s"), IntLit(256)),),
            ensures=(BinaryOp("==", Var("result"), Var("x")),),
            body=(ReturnStmt(BinaryOp("<<", Var("x"), Var("s"))),),
        )
        res_dbg = verify_axiom(fn_wide, LINUX_X64, profile="debug")
        assert res_dbg.status is VerdictStatus.REFUTED
        assert res_dbg.counterexample is not None
        assert TrapKind.SHIFT_OVERFLOW_PANIC.value in res_dbg.counterexample

        # In release mode, 256 & 7 == 0 -> x << 0 == x!
        res_rel = verify_axiom(fn_wide, LINUX_X64, profile="release")
        assert res_rel.status is VerdictStatus.PROVED

    def test_c_shift_ub_rules(self) -> None:
        # 1 << 31 overflows sign bit on 32-bit signed int -> SHIFT_UB
        fn_sign_ub = AxiomFunction(
            name="c_shl_sign_ub",
            language=Language.C,
            params=(),
            return_type=I32,
            ensures=(BoolLit(True),),
            body=(ReturnStmt(BinaryOp("<<", IntLit(1, I32), IntLit(31, I32))),),
        )
        res = verify_axiom(fn_sign_ub, LINUX_X64)
        assert res.status is VerdictStatus.REFUTED
        assert res.counterexample is not None
        assert TrapKind.SHIFT_UB.value in res.counterexample

        # (-1) << 1 on signed int -> SHIFT_UB
        fn_neg_lhs = AxiomFunction(
            name="c_shl_neg_lhs",
            language=Language.C,
            params=(),
            return_type=I32,
            ensures=(BoolLit(True),),
            body=(ReturnStmt(BinaryOp("<<", IntLit(-1, I32), IntLit(1, I32))),),
        )
        assert verify_axiom(fn_neg_lhs, LINUX_X64).status is VerdictStatus.REFUTED

        # 1 << 30 on signed int -> safe (0x40000000)
        fn_ok = AxiomFunction(
            name="c_shl_ok",
            language=Language.C,
            params=(),
            return_type=I32,
            ensures=(BinaryOp("==", Var("result"), IntLit(1 << 30)),),
            body=(ReturnStmt(BinaryOp("<<", IntLit(1, I32), IntLit(30, I32))),),
        )
        assert verify_axiom(fn_ok, LINUX_X64).status is VerdictStatus.PROVED

    def test_python_int_shift_const_negative_and_symbolic(self) -> None:
        fn_ok = AxiomFunction(
            name="py_shl_3",
            language=Language.PYTHON,
            params=(Param("x", INT),),
            return_type=INT,
            ensures=(BinaryOp("==", Var("result"), BinaryOp("*", Var("x"), IntLit(8))),),
            body=(ReturnStmt(BinaryOp("<<", Var("x"), IntLit(3))),),
        )
        assert verify_axiom(fn_ok, LINUX_X64).status is VerdictStatus.PROVED

        fn_neg = AxiomFunction(
            name="py_shl_neg",
            language=Language.PYTHON,
            params=(Param("x", INT),),
            return_type=INT,
            ensures=(BoolLit(True),),
            body=(ReturnStmt(BinaryOp("<<", Var("x"), UnaryOp("-", IntLit(1)))),),
        )
        res_neg = verify_axiom(fn_neg, LINUX_X64)
        assert res_neg.status is VerdictStatus.REFUTED
        assert res_neg.counterexample is not None
        assert TrapKind.SHIFT_NEGATIVE_PANIC.value in res_neg.counterexample

        fn_sym = AxiomFunction(
            name="py_shl_sym",
            language=Language.PYTHON,
            params=(Param("x", INT), Param("n", INT)),
            return_type=INT,
            ensures=(BoolLit(True),),
            body=(ReturnStmt(BinaryOp("<<", Var("x"), Var("n"))),),
        )
        assert verify_axiom(fn_sym, LINUX_X64).status is VerdictStatus.UNKNOWN


# ===========================================================================
# 6. BitVec Widths (8/16/32/64/128), Java Math.*Exact, Rust Builtins & Casts
# ===========================================================================


class TestBitVecWidthsAndLanguageBuiltins:
    @pytest.mark.parametrize("bits", [8, 16, 32, 64, 128])
    @pytest.mark.parametrize("signed", [True, False])
    def test_all_bv_widths_overflow_detection_in_rust_debug_vs_release(self, bits: int, signed: bool) -> None:
        ty = BVType(bits, signed=signed)
        fn = AxiomFunction(
            name=f"add_{bits}_{signed}",
            language=Language.RUST,
            params=(Param("a", ty),),
            return_type=ty,
            ensures=(BinaryOp("==", Var("result"), Var("result")),),
            body=(ReturnStmt(BinaryOp("+", Var("a"), IntLit(1))),),
        )
        res_dbg = verify_axiom(fn, LINUX_X64, profile="debug")
        assert res_dbg.status is VerdictStatus.REFUTED
        assert res_dbg.counterexample is not None
        assert f"a={ty.max_value}" in res_dbg.counterexample

        res_rel = verify_axiom(fn, LINUX_X64, profile="release")
        assert res_rel.status is VerdictStatus.PROVED

    def test_java_math_exact_and_floor_divmod(self) -> None:
        fn_exact = AxiomFunction(
            name="java_add_exact",
            language=Language.JAVA,
            params=(Param("a", I32), Param("b", I32)),
            return_type=I32,
            ensures=(BinaryOp("==", Var("result"), Var("result")),),
            body=(ReturnStmt(CallExpr("Math.addExact", (Var("a"), Var("b")))),),
        )
        res = verify_axiom(fn_exact, JVM)
        assert res.status is VerdictStatus.REFUTED
        assert res.counterexample is not None
        assert TrapKind.EXACT_MATH_OVERFLOW.value in res.counterexample

        fn_to_int = AxiomFunction(
            name="java_to_int_exact",
            language=Language.JAVA,
            params=(Param("x", I64),),
            return_type=I32,
            ensures=(BinaryOp("==", Var("result"), Var("result")),),
            body=(ReturnStmt(CallExpr("Math.toIntExact", (Var("x"),))),),
        )
        res_narrow = verify_axiom(fn_to_int, JVM)
        assert res_narrow.status is VerdictStatus.REFUTED
        assert res_narrow.counterexample is not None
        assert TrapKind.EXACT_MATH_OVERFLOW.value in res_narrow.counterexample

        fn_fl = AxiomFunction(
            name="java_floor_mod",
            language=Language.JAVA,
            params=(),
            return_type=I32,
            ensures=(BinaryOp("==", Var("result"), IntLit(1)),),
            body=(ReturnStmt(CallExpr("Math.floorMod", (IntLit(-7, I32), IntLit(2, I32)))),),
        )
        assert verify_axiom(fn_fl, JVM).status is VerdictStatus.PROVED

    def test_rust_wrapping_saturating_checked_and_option(self) -> None:
        # saturating_add clamps to u8::MAX (255)
        fn_sat = AxiomFunction(
            name="rust_sat_add",
            language=Language.RUST,
            params=(Param("a", U8), Param("b", U8)),
            return_type=U8,
            ensures=(BinaryOp(">=", Var("result"), Var("a")),),
            body=(ReturnStmt(CallExpr("saturating_add", (Var("b"),), receiver=Var("a"))),),
        )
        assert verify_axiom(fn_sat, LINUX_X64, profile="debug").status is VerdictStatus.PROVED

        # checked_add + unwrap_or never traps and returns sentinel 0 on overflow
        fn_chk = AxiomFunction(
            name="rust_chk_add",
            language=Language.RUST,
            params=(Param("a", U8), Param("b", U8)),
            return_type=U8,
            ensures=(
                BinaryOp(
                    "==>",
                    BinaryOp("&&", BinaryOp("==", Var("a"), IntLit(255)), BinaryOp("==", Var("b"), IntLit(1))),
                    BinaryOp("==", Var("result"), IntLit(0)),
                ),
            ),
            body=(
                LetStmt("opt", CallExpr("checked_add", (Var("b"),), receiver=Var("a"))),
                ReturnStmt(CallExpr("unwrap_or", (IntLit(0),), receiver=Var("opt"))),
            ),
        )
        assert verify_axiom(fn_chk, LINUX_X64, profile="debug").status is VerdictStatus.PROVED

        # unwrap() on checked_div(a, b) traps UNWRAP_NONE when b == 0 or MIN / -1
        fn_unwrap = AxiomFunction(
            name="rust_unwrap_none",
            language=Language.RUST,
            params=(Param("a", I8), Param("b", I8)),
            return_type=I8,
            requires=(BinaryOp("!=", Var("b"), IntLit(0)),),
            ensures=(BoolLit(True),),
            body=(
                LetStmt("opt", CallExpr("checked_div", (Var("b"),), receiver=Var("a"))),
                ReturnStmt(CallExpr("unwrap", (), receiver=Var("opt"))),
            ),
        )
        res_unw = verify_axiom(fn_unwrap, LINUX_X64, profile="debug")
        assert res_unw.status is VerdictStatus.REFUTED
        assert res_unw.counterexample is not None
        assert TrapKind.UNWRAP_NONE.value in res_unw.counterexample
        assert "a=-128" in res_unw.counterexample
        assert "b=-1" in res_unw.counterexample

        # Option return value + is_some / is_none + formatting
        fn_opt = AxiomFunction(
            name="rust_opt_ret",
            language=Language.RUST,
            params=(Param("a", U8),),
            return_type=OptionType(U8),
            ensures=(CallExpr("is_some", (Var("result"),)),),
            body=(ReturnStmt(CallExpr("checked_add", (IntLit(1),), receiver=Var("a"))),),
        )
        res_opt = verify_axiom(fn_opt, LINUX_X64, profile="debug")
        assert res_opt.status is VerdictStatus.REFUTED
        assert res_opt.counterexample is not None
        assert "a=255" in res_opt.counterexample
        assert "result=None" in res_opt.counterexample

        # wrapping_div STILL traps DIV_BY_ZERO, but wraps MIN / -1
        fn_wdiv_min = AxiomFunction(
            name="rust_wdiv_min",
            language=Language.RUST,
            params=(),
            return_type=I8,
            ensures=(BinaryOp("==", Var("result"), IntLit(-128)),),
            body=(ReturnStmt(CallExpr("wrapping_div", (IntLit(-1, I8),), receiver=IntLit(-128, I8))),),
        )
        assert verify_axiom(fn_wdiv_min, LINUX_X64, profile="debug").status is VerdictStatus.PROVED

        fn_wdiv_zero = AxiomFunction(
            name="rust_wdiv_zero",
            language=Language.RUST,
            params=(Param("a", I8), Param("b", I8)),
            return_type=I8,
            ensures=(BoolLit(True),),
            body=(ReturnStmt(CallExpr("wrapping_div", (Var("b"),), receiver=Var("a"))),),
        )
        res_wdz = verify_axiom(fn_wdiv_zero, LINUX_X64, profile="debug")
        assert res_wdz.status is VerdictStatus.REFUTED
        assert res_wdz.counterexample is not None
        assert TrapKind.DIV_BY_ZERO.value in res_wdz.counterexample

    def test_narrowing_cast_truncation_and_assert_stmt(self) -> None:
        fn_cast = AxiomFunction(
            name="narrow_cast",
            language=Language.RUST,
            params=(Param("x", I32),),
            return_type=U8,
            ensures=(BoolLit(True),),
            body=(ReturnStmt(CastExpr(Var("x"), U8, check_truncation=True)),),
        )
        res = verify_axiom(fn_cast, LINUX_X64)
        assert res.status is VerdictStatus.REFUTED
        assert res.counterexample is not None
        assert TrapKind.NARROWING_TRUNCATION.value in res.counterexample

        fn_assert = AxiomFunction(
            name="assert_fail",
            language=Language.JAVA,
            params=(Param("x", I32),),
            return_type=I32,
            ensures=(BoolLit(True),),
            body=(AssertStmt(BinaryOp(">", Var("x"), IntLit(0)), "x must be positive"), ReturnStmt(Var("x"))),
        )
        res_a = verify_axiom(fn_assert, JVM)
        assert res_a.status is VerdictStatus.REFUTED
        assert res_a.counterexample is not None
        assert TrapKind.ASSERTION_FAILURE.value in res_a.counterexample


# ===========================================================================
# 7. IEEE-754 FP32/FP64, JS SafeInt, JS BigInt & ToInt32
# ===========================================================================


class TestIEEE754SafeIntAndBigInt:
    def test_fp64_0_1_plus_0_2_neq_0_3(self) -> None:
        fn_bug = AxiomFunction(
            name="fp_01_02_bug",
            language=Language.TYPESCRIPT,
            params=(),
            return_type=FP64,
            ensures=(BinaryOp("===", Var("result"), FloatLit(0.3, 64)),),
            body=(ReturnStmt(BinaryOp("+", FloatLit(0.1, 64), FloatLit(0.2, 64))),),
        )
        res = verify_axiom(fn_bug, NODE_V8)
        assert res.status is VerdictStatus.REFUTED
        assert res.counterexample == "result=0.30000000000000004"

        fn_ok = AxiomFunction(
            name="fp_01_02_neq",
            language=Language.TYPESCRIPT,
            params=(),
            return_type=BOOL,
            ensures=(Var("result"),),
            body=(ReturnStmt(BinaryOp("!==", BinaryOp("+", FloatLit(0.1, 64), FloatLit(0.2, 64)), FloatLit(0.3, 64))),),
        )
        assert verify_axiom(fn_ok, NODE_V8).status is VerdictStatus.PROVED

    def test_fp64_nan_negzero_object_is_and_div_by_zero_inf(self) -> None:
        # Unconstrained x === x refuted with NaN!
        fn_reflexive = AxiomFunction(
            name="fp_reflexive_bug",
            language=Language.TYPESCRIPT,
            params=(Param("x", FP64),),
            return_type=BOOL,
            ensures=(Var("result"),),
            body=(ReturnStmt(BinaryOp("===", Var("x"), Var("x"))),),
        )
        res_nan = verify_axiom(fn_reflexive, NODE_V8)
        assert res_nan.status is VerdictStatus.REFUTED
        assert res_nan.counterexample is not None
        assert "x=NaN" in res_nan.counterexample

        # -0.0 === +0.0 is True, Object.is(-0.0, +0.0) is False, Object.is(NaN, NaN) is True
        fn_specials = AxiomFunction(
            name="fp_specials",
            language=Language.TYPESCRIPT,
            params=(),
            return_type=BOOL,
            ensures=(Var("result"),),
            body=(
                ReturnStmt(
                    BinaryOp(
                        "&&",
                        BinaryOp("===", NegZeroLit(64), FloatLit(0.0, 64)),
                        BinaryOp(
                            "&&",
                            UnaryOp("!", CallExpr("Object.is", (NegZeroLit(64), FloatLit(0.0, 64)))),
                            CallExpr("Object.is", (NaNLit(64), NaNLit(64))),
                        ),
                    )
                ),
            ),
        )
        assert verify_axiom(fn_specials, NODE_V8).status is VerdictStatus.PROVED

        # IEEE-754 1.0 / 0.0 == +Infinity with NO div-by-zero trap!
        fn_inf = AxiomFunction(
            name="fp_div_zero_inf",
            language=Language.TYPESCRIPT,
            params=(),
            return_type=FP64,
            ensures=(BinaryOp("===", Var("result"), InfLit(True, 64)),),
            body=(ReturnStmt(BinaryOp("/", FloatLit(1.0, 64), FloatLit(0.0, 64))),),
        )
        assert verify_axiom(fn_inf, NODE_V8).status is VerdictStatus.PROVED

    def test_fp64_bit_exact_counterexample_formatting_all_specials(self) -> None:
        # Refute against each special value so format_fp_num runs on isolated ctx with ZERO segfault!
        cases = [
            ("nan", NaNLit(64), "NaN"),
            ("pinf", InfLit(True, 64), "+Infinity"),
            ("ninf", InfLit(False, 64), "-Infinity"),
            ("nzero", NegZeroLit(64), "-0.0"),
            ("pzero", FloatLit(0.0, 64), "0.0"),
            ("normal", FloatLit(-42.25, 64), "-42.25"),
        ]
        for label, lit, expected in cases:
            fn = AxiomFunction(
                name=f"fmt_{label}",
                language=Language.TYPESCRIPT,
                params=(),
                return_type=FP64,
                ensures=(BoolLit(False),),
                body=(ReturnStmt(lit),),
            )
            res = verify_axiom(fn, NODE_V8)
            assert res.status is VerdictStatus.REFUTED
            assert res.counterexample == f"result={expected}"

        # Also Float32 normal value formatting
        fn32 = AxiomFunction(
            name="fmt_f32",
            language=Language.C,
            params=(),
            return_type=FP32,
            ensures=(BoolLit(False),),
            body=(ReturnStmt(FloatLit(3.5, 32)),),
        )
        res32 = verify_axiom(fn32, LINUX_X64)
        assert res32.status is VerdictStatus.REFUTED
        assert res32.counterexample == "result=3.5"

    def test_fp64_is_safe_integer_and_2_53_precision_loss(self) -> None:
        fn_safe = AxiomFunction(
            name="fp_is_safe",
            language=Language.TYPESCRIPT,
            params=(),
            return_type=BOOL,
            ensures=(Var("result"),),
            body=(
                ReturnStmt(
                    BinaryOp(
                        "&&",
                        CallExpr("Number.isSafeInteger", (FloatLit(float((1 << 53) - 1), 64),)),
                        UnaryOp("!", CallExpr("Number.isSafeInteger", (FloatLit(float(1 << 53), 64),))),
                    )
                ),
            ),
        )
        assert verify_axiom(fn_safe, NODE_V8).status is VerdictStatus.PROVED

        # 2^53 + 1 === 2^53 in IEEE-754 FP64 -> x + 1 > x is REFUTED!
        fn_prec = AxiomFunction(
            name="fp_2_53_loss",
            language=Language.TYPESCRIPT,
            params=(Param("x", FP64),),
            return_type=FP64,
            requires=(
                CallExpr("Number.isFinite", (Var("x"),)),
                BinaryOp(">=", Var("x"), FloatLit(0.0, 64)),
            ),
            ensures=(BinaryOp(">", Var("result"), Var("x")),),
            body=(ReturnStmt(BinaryOp("+", Var("x"), FloatLit(1.0, 64))),),
        )
        res = verify_axiom(fn_prec, NODE_V8)
        assert res.status is VerdictStatus.REFUTED
        assert res.counterexample is not None

    def test_js_safeint_mode_proves_and_catches_precision_loss(self) -> None:
        js_num = PlatformType(PlatformTypeKind.JS_NUMBER)
        assert resolve_ir_type(js_num, NODE_V8, VerificationMode.SAFEINT) == SafeIntType(53)
        assert resolve_ir_type(js_num, NODE_V8, VerificationMode.FP64) == FPType(64)
        assert resolve_ir_type(js_num, NODE_V8, VerificationMode.FP32) == FPType(32)

        fn_ok = AxiomFunction(
            name="safeint_add_ok",
            language=Language.TYPESCRIPT,
            params=(Param("a", js_num), Param("b", js_num)),
            return_type=js_num,
            mode=VerificationMode.SAFEINT,
            requires=(
                BinaryOp(">=", Var("a"), IntLit(0)),
                BinaryOp("<=", Var("a"), IntLit(1_000_000)),
                BinaryOp(">=", Var("b"), IntLit(0)),
                BinaryOp("<=", Var("b"), IntLit(1_000_000)),
            ),
            ensures=(BinaryOp(">=", Var("result"), Var("a")),),
            body=(ReturnStmt(BinaryOp("+", Var("a"), Var("b"))),),
        )
        assert verify_axiom(fn_ok, NODE_V8).status is VerdictStatus.PROVED

        fn_ov = AxiomFunction(
            name="safeint_loss",
            language=Language.TYPESCRIPT,
            params=(Param("x", js_num),),
            return_type=js_num,
            mode=VerificationMode.SAFEINT,
            ensures=(BinaryOp(">", Var("result"), Var("x")),),
            body=(ReturnStmt(BinaryOp("+", Var("x"), IntLit(1))),),
        )
        res = verify_axiom(fn_ov, NODE_V8)
        assert res.status is VerdictStatus.REFUTED
        assert res.counterexample is not None
        assert TrapKind.JS_PRECISION_LOSS.value in res.counterexample
        assert "x=9007199254740991" in res.counterexample

    @pytest.mark.parametrize(
        ("a", "b", "exp_q", "exp_r"),
        [
            (7, 2, 3, 1),
            (-7, 2, -3, -1),
            (7, -2, -3, 1),
            (-7, -2, 3, -1),
        ],
    )
    def test_js_bigint_truncating_divmod(self, a: int, b: int, exp_q: int, exp_r: int) -> None:
        fn_q = AxiomFunction(
            name="bigint_div",
            language=Language.JAVASCRIPT,
            params=(),
            return_type=INT,
            ensures=(BinaryOp("==", Var("result"), IntLit(exp_q)),),
            body=(ReturnStmt(BinaryOp("/", IntLit(a), IntLit(b))),),
        )
        fn_r = AxiomFunction(
            name="bigint_rem",
            language=Language.JAVASCRIPT,
            params=(),
            return_type=INT,
            ensures=(BinaryOp("==", Var("result"), IntLit(exp_r)),),
            body=(ReturnStmt(BinaryOp("%", IntLit(a), IntLit(b))),),
        )
        assert verify_axiom(fn_q, NODE_V8).status is VerdictStatus.PROVED
        assert verify_axiom(fn_r, NODE_V8).status is VerdictStatus.PROVED

    @pytest.mark.parametrize(
        ("fp_expr", "expected_i32"),
        [
            (NaNLit(64), 0),
            (InfLit(True, 64), 0),
            (InfLit(False, 64), 0),
            (NegZeroLit(64), 0),
            (FloatLit(-3.9, 64), -3),
            (FloatLit(float(1 << 31), 64), -(1 << 31)),
            (FloatLit(float((1 << 32) + 5), 64), 5),
            (FloatLit(float(1 << 84), 64), 0),
        ],
    )
    def test_to_int32_from_fp64_edge_cases(self, fp_expr: Any, expected_i32: int) -> None:
        fn = AxiomFunction(
            name="to_int32_edge",
            language=Language.JAVASCRIPT,
            params=(),
            return_type=I32,
            ensures=(BinaryOp("==", Var("result"), IntLit(expected_i32)),),
            body=(ReturnStmt(CallExpr("ToInt32", (fp_expr,))),),
        )
        assert verify_axiom(fn, NODE_V8).status is VerdictStatus.PROVED


# ===========================================================================
# 8. Multi-Platform ABI, Endianness, Y2038, Path/EOL, Reserved Names & Matrix
# ===========================================================================


class TestMultiPlatformSemanticsAndMatrix:
    def test_lp64_vs_llp64_c_long_and_verify_matrix(self) -> None:
        c_long = PlatformType(PlatformTypeKind.C_LONG)
        fn = AxiomFunction(
            name="c_long_add",
            language=Language.C,
            params=(Param("x", c_long),),
            return_type=c_long,
            requires=(
                BinaryOp(">=", Var("x"), IntLit(2_147_483_647)),
                BinaryOp("<=", Var("x"), IntLit(2_147_483_647)),
            ),
            ensures=(BinaryOp(">", Var("result"), Var("x")),),
            body=(ReturnStmt(BinaryOp("+", Var("x"), IntLit(1))),),
        )
        engine = PolyglotZ3Engine()
        results = engine.verify_matrix(fn, [LINUX_X64, WINDOWS_X64])
        assert len(results) == 2
        assert results[0].axiom_id == "c_long_add@linux-x86_64"
        assert results[0].platform == "linux-x86_64"
        assert results[0].status is VerdictStatus.PROVED

        assert results[1].axiom_id == "c_long_add@windows-x86_64"
        assert results[1].platform == "windows-x86_64"
        assert results[1].status is VerdictStatus.REFUTED
        assert results[1].counterexample is not None
        assert TrapKind.SIGNED_OVERFLOW_UB.value in results[1].counterexample

        # Single-platform verify_matrix uses plain fn.name (no @platform suffix)
        single = engine.verify_matrix(fn, [LINUX_X64])
        assert len(single) == 1
        assert single[0].axiom_id == "c_long_add"

    def test_c_char_signedness_x86_64_vs_arm64(self) -> None:
        c_char = PlatformType(PlatformTypeKind.C_CHAR)
        # Claim: every char is >= 0 -> PROVED on linux-arm64 (unsigned char), REFUTED on linux-x86_64 (signed char)
        fn = AxiomFunction(
            name="char_nonneg",
            language=Language.C,
            params=(Param("c", c_char),),
            return_type=BOOL,
            ensures=(Var("result"),),
            body=(ReturnStmt(BinaryOp(">=", Var("c"), IntLit(0))),),
        )
        assert verify_axiom(fn, LINUX_ARM64).status is VerdictStatus.PROVED
        res_x64 = verify_axiom(fn, LINUX_X64)
        assert res_x64.status is VerdictStatus.REFUTED
        assert res_x64.counterexample is not None
        assert "c=-" in res_x64.counterexample

        # Classic EOF bug: `c != -1` is ALWAYS true on linux-arm64 (unsigned char can never equal -1!)
        fn_eof = AxiomFunction(
            name="char_never_eof",
            language=Language.C,
            params=(Param("c", c_char),),
            return_type=BOOL,
            ensures=(Var("result"),),
            body=(ReturnStmt(BinaryOp("!=", Var("c"), IntLit(-1))),),
        )
        assert verify_axiom(fn_eof, LINUX_ARM64).status is VerdictStatus.PROVED
        assert verify_axiom(fn_eof, LINUX_X64).status is VerdictStatus.REFUTED

    def test_wasm32_usize_and_go_int_vs_linux_x64(self) -> None:
        rust_usize = PlatformType(PlatformTypeKind.RUST_USIZE)
        fn_size = AxiomFunction(
            name="usize_is_64bit",
            language=Language.RUST,
            params=(),
            return_type=BOOL,
            ensures=(Var("result"),),
            body=(ReturnStmt(BinaryOp("==", SizeofExpr(rust_usize), IntLit(8))),),
        )
        assert verify_axiom(fn_size, LINUX_X64).status is VerdictStatus.PROVED
        assert verify_axiom(fn_size, WASM32).status is VerdictStatus.REFUTED

        go_int = PlatformType(PlatformTypeKind.GO_INT)
        fn_go = AxiomFunction(
            name="go_int_fits_3e9",
            language=Language.GO,
            params=(Param("n", go_int),),
            return_type=go_int,
            requires=(BinaryOp("==", Var("n"), IntLit(2_000_000_000)),),
            ensures=(BinaryOp(">", Var("result"), Var("n")),),
            body=(ReturnStmt(BinaryOp("+", Var("n"), IntLit(1_000_000_000))),),
        )
        assert verify_axiom(fn_go, LINUX_X64).status is VerdictStatus.PROVED
        assert verify_axiom(fn_go, WASM32).status is VerdictStatus.REFUTED

    def test_y2038_time_t_linux_x64_vs_embedded_arm32(self) -> None:
        c_time_t = PlatformType(PlatformTypeKind.C_TIME_T)
        fn_y2038 = AxiomFunction(
            name="y2038_add_day",
            language=Language.C,
            params=(Param("ts", c_time_t),),
            return_type=c_time_t,
            requires=(BinaryOp("==", Var("ts"), IntLit(2_147_483_647)),),
            ensures=(BinaryOp(">", Var("result"), Var("ts")),),
            body=(ReturnStmt(BinaryOp("+", Var("ts"), IntLit(86400))),),
        )
        assert verify_axiom(fn_y2038, LINUX_X64).status is VerdictStatus.PROVED
        res_arm = verify_axiom(fn_y2038, ARM32)
        assert res_arm.status is VerdictStatus.REFUTED
        assert res_arm.counterexample is not None
        assert TrapKind.SIGNED_OVERFLOW_UB.value in res_arm.counterexample

    def test_endianness_host_vs_le_vs_be_and_htons(self) -> None:
        # host_u16(0x01, 0x02) == 0x0201 on LE (linux-x86_64) and 0x0102 on BE (s390x, mips-be)
        fn_ne = AxiomFunction(
            name="host_bytes_u16",
            language=Language.RUST,
            params=(),
            return_type=U16,
            ensures=(BinaryOp("==", Var("result"), IntLit(0x0201)),),
            body=(ReturnStmt(CallExpr("u16::from_ne_bytes", (ArrayLit((IntLit(0x01, U8), IntLit(0x02, U8))),))),),
        )
        assert verify_axiom(fn_ne, LINUX_X64).status is VerdictStatus.PROVED
        assert verify_axiom(fn_ne, S390X).status is VerdictStatus.REFUTED
        assert verify_axiom(fn_ne, MIPS_BE).status is VerdictStatus.REFUTED

        # Explicit le_u16 / be_u16 are portable across ALL endiannesses
        fn_be = AxiomFunction(
            name="be_bytes_u16",
            language=Language.C,
            params=(),
            return_type=U16,
            ensures=(BinaryOp("==", Var("result"), IntLit(0x0102)),),
            body=(ReturnStmt(CallExpr("be_u16", (IntLit(0x01, U8), IntLit(0x02, U8)))),),
        )
        assert verify_axiom(fn_be, LINUX_X64).status is VerdictStatus.PROVED
        assert verify_axiom(fn_be, S390X).status is VerdictStatus.PROVED

        # htons swaps on LE, identity on BE
        fn_htons = AxiomFunction(
            name="htons_check",
            language=Language.C,
            params=(),
            return_type=U16,
            ensures=(BinaryOp("==", Var("result"), IntLit(0x3412)),),
            body=(ReturnStmt(CallExpr("htons", (IntLit(0x1234, U16),))),),
        )
        assert verify_axiom(fn_htons, LINUX_X64).status is VerdictStatus.PROVED
        assert verify_axiom(fn_htons, S390X).status is VerdictStatus.REFUTED

    def test_posix_vs_windows_paths_eol_reserved_names_and_str_units(self) -> None:
        # Path separator
        fn_sep = AxiomFunction(
            name="is_bslash_sep",
            language=Language.PYTHON,
            params=(),
            return_type=BOOL,
            ensures=(Var("result"),),
            body=(ReturnStmt(CallExpr("platform_is_path_sep", (StrLit("\\"),))),),
        )
        assert verify_axiom(fn_sep, WINDOWS_X64).status is VerdictStatus.PROVED
        assert verify_axiom(fn_sep, LINUX_X64).status is VerdictStatus.REFUTED

        # Windows reserved device names: CON, nul, COM1.txt
        for name in ("CON", "nul", "COM1.txt"):
            fn_resv = AxiomFunction(
                name=f"resv_{name}",
                language=Language.PYTHON,
                params=(),
                return_type=BOOL,
                ensures=(UnaryOp("!", Var("result")),),
                body=(ReturnStmt(CallExpr("platform_is_reserved_name", (StrLit(name),))),),
            )
            assert verify_axiom(fn_resv, LINUX_X64).status is VerdictStatus.PROVED
            assert verify_axiom(fn_resv, WINDOWS_X64).status is VerdictStatus.REFUTED

        # EOL mismatch: "\r\n" mismatches LF (Linux), bare "\n" mismatches CRLF (Windows)
        fn_eol_crlf = AxiomFunction(
            name="eol_crlf",
            language=Language.PYTHON,
            params=(),
            return_type=BOOL,
            ensures=(UnaryOp("!", Var("result")),),
            body=(ReturnStmt(CallExpr("platform_has_eol_mismatch", (StrLit("a\r\nb"),))),),
        )
        assert verify_axiom(fn_eol_crlf, WINDOWS_X64).status is VerdictStatus.PROVED
        assert verify_axiom(fn_eol_crlf, LINUX_X64).status is VerdictStatus.REFUTED

        fn_eol_lf = AxiomFunction(
            name="eol_lf",
            language=Language.PYTHON,
            params=(),
            return_type=BOOL,
            ensures=(UnaryOp("!", Var("result")),),
            body=(ReturnStmt(CallExpr("platform_has_eol_mismatch", (StrLit("a\nb"),))),),
        )
        assert verify_axiom(fn_eol_lf, LINUX_X64).status is VerdictStatus.PROVED
        assert verify_axiom(fn_eol_lf, WINDOWS_X64).status is VerdictStatus.REFUTED

        # UTF-8 vs UTF-16 code units: "😀" is 4 UTF-8 bytes vs 2 UTF-16 code units
        fn_emoji = AxiomFunction(
            name="emoji_units",
            language=Language.PYTHON,
            params=(Param("prefix", STR),),
            return_type=INT,
            ensures=(
                BinaryOp(
                    "==", Var("result"), BinaryOp("+", CallExpr("platform_str_units", (Var("prefix"),)), IntLit(4))
                ),
            ),
            body=(
                LetStmt("s", BinaryOp("+", Var("prefix"), StrLit("😀"))),
                ReturnStmt(CallExpr("platform_str_units", (Var("s"),))),
            ),
        )
        assert verify_axiom(fn_emoji, LINUX_X64).status is VerdictStatus.PROVED
        assert verify_axiom(fn_emoji, WINDOWS_X64).status is VerdictStatus.REFUTED
        assert verify_axiom(fn_emoji, JVM).status is VerdictStatus.REFUTED
        assert verify_axiom(fn_emoji, NODE_V8).status is VerdictStatus.REFUTED

        # Concrete "hi😀" is 6 UTF-8 bytes vs 4 UTF-16 code units
        fn_concrete_utf8 = AxiomFunction(
            name="concrete_utf8",
            language=Language.PYTHON,
            params=(),
            return_type=INT,
            ensures=(BinaryOp("==", Var("result"), IntLit(6)),),
            body=(ReturnStmt(CallExpr("platform_str_units", (StrLit("hi😀"),))),),
        )
        assert verify_axiom(fn_concrete_utf8, LINUX_X64).status is VerdictStatus.PROVED
        assert verify_axiom(fn_concrete_utf8, WINDOWS_X64).status is VerdictStatus.REFUTED

        # PlatformConstExpr checks
        fn_const = AxiomFunction(
            name="plat_const",
            language=Language.PYTHON,
            params=(),
            return_type=BOOL,
            ensures=(Var("result"),),
            body=(
                ReturnStmt(
                    BinaryOp(
                        "&&",
                        PlatformConstExpr(PlatformConstKind.IS_LITTLE_ENDIAN),
                        BinaryOp("==", PlatformConstExpr(PlatformConstKind.OS_SEP), StrLit("/")),
                    )
                ),
            ),
        )
        assert verify_axiom(fn_const, LINUX_X64).status is VerdictStatus.PROVED
        assert verify_axiom(fn_const, WINDOWS_X64).status is VerdictStatus.REFUTED
        assert verify_axiom(fn_const, S390X).status is VerdictStatus.REFUTED


# ===========================================================================
# 9. Bounded Loops & Complex SSA Phi-Merging
# ===========================================================================


class TestBoundedLoopsAndSSA:
    def test_bounded_for_loop_exclusive_inclusive_and_negative_step(self) -> None:
        # Sum 0..5 exclusive = 10
        fn_excl = AxiomFunction(
            name="sum_excl",
            language=Language.PYTHON,
            params=(),
            return_type=INT,
            ensures=(BinaryOp("==", Var("result"), IntLit(10)),),
            body=(
                LetStmt("acc", IntLit(0), INT),
                BoundedForStmt(
                    var="i",
                    start=0,
                    stop=5,
                    step=1,
                    body=(AssignStmt("acc", BinaryOp("+", Var("acc"), Var("i"))),),
                ),
                ReturnStmt(Var("acc")),
            ),
        )
        assert verify_axiom(fn_excl, LINUX_X64).status is VerdictStatus.PROVED

        # Sum 0..=5 inclusive = 15
        fn_incl = AxiomFunction(
            name="sum_incl",
            language=Language.RUST,
            params=(),
            return_type=I32,
            ensures=(BinaryOp("==", Var("result"), IntLit(15)),),
            body=(
                LetStmt("acc", IntLit(0, I32), I32),
                BoundedForStmt(
                    var="i",
                    start=0,
                    stop=5,
                    step=1,
                    var_type=I32,
                    inclusive=True,
                    body=(AssignStmt("acc", BinaryOp("+", Var("acc"), Var("i"))),),
                ),
                ReturnStmt(Var("acc")),
            ),
        )
        assert verify_axiom(fn_incl, LINUX_X64, profile="debug").status is VerdictStatus.PROVED

        # Exact boundary MAX_LOOP_UNROLL (64) proves cleanly
        fn_max = AxiomFunction(
            name="loop_64",
            language=Language.PYTHON,
            params=(),
            return_type=INT,
            ensures=(BinaryOp("==", Var("result"), IntLit(MAX_LOOP_UNROLL)),),
            body=(
                LetStmt("c", IntLit(0), INT),
                BoundedForStmt(
                    var="i",
                    start=0,
                    stop=MAX_LOOP_UNROLL,
                    body=(AssignStmt("c", BinaryOp("+", Var("c"), IntLit(1))),),
                ),
                ReturnStmt(Var("c")),
            ),
        )
        assert verify_axiom(fn_max, LINUX_X64).status is VerdictStatus.PROVED

    def test_bounded_for_loop_over_limit_or_zero_step_fails_closed(self) -> None:
        fn_over = AxiomFunction(
            name="loop_65",
            language=Language.PYTHON,
            params=(),
            return_type=INT,
            ensures=(BoolLit(True),),
            body=(
                LetStmt("c", IntLit(0), INT),
                BoundedForStmt(
                    var="i",
                    start=0,
                    stop=MAX_LOOP_UNROLL + 1,
                    body=(AssignStmt("c", BinaryOp("+", Var("c"), IntLit(1))),),
                ),
                ReturnStmt(Var("c")),
            ),
        )
        res_over = verify_axiom(fn_over, LINUX_X64)
        assert res_over.status is VerdictStatus.UNKNOWN
        assert res_over.counterexample is None

        fn_zero_step = AxiomFunction(
            name="loop_step_0",
            language=Language.PYTHON,
            params=(),
            return_type=INT,
            ensures=(BoolLit(True),),
            body=(
                BoundedForStmt(var="i", start=0, stop=5, step=0, body=()),
                ReturnStmt(IntLit(0)),
            ),
        )
        assert verify_axiom(fn_zero_step, LINUX_X64).status is VerdictStatus.UNKNOWN

    def test_ssa_phi_merge_with_mutation_and_early_return(self) -> None:
        fn = AxiomFunction(
            name="ssa_branch",
            language=Language.PYTHON,
            params=(Param("x", INT),),
            return_type=INT,
            ensures=(BinaryOp(">=", Var("result"), IntLit(0)),),
            body=(
                LetStmt("y", Var("x"), INT),
                IfStmt(
                    BinaryOp("<", Var("y"), IntLit(0)),
                    (AssignStmt("y", UnaryOp("-", Var("y"))),),
                    (
                        IfStmt(
                            BinaryOp("==", Var("y"), IntLit(0)),
                            (ReturnStmt(IntLit(1)),),
                        ),
                    ),
                ),
                ReturnStmt(Var("y")),
            ),
        )
        assert verify_axiom(fn, LINUX_X64).status is VerdictStatus.PROVED


class TestAdversarialSemanticEdgeCases:
    def test_safeint_domain_vacuity_tracks_domain_and_requires_labels(self) -> None:
        fn = AxiomFunction(
            name="safeint_vacuous",
            language=Language.TYPESCRIPT,
            params=(Param("x", SAFE53),),
            return_type=SAFE53,
            mode=VerificationMode.SAFEINT,
            requires=(BinaryOp(">", Var("x"), IntLit((1 << 53) - 1)),),
            ensures=(BoolLit(True),),
            body=(ReturnStmt(Var("x")),),
        )
        res = verify_axiom(fn, NODE_V8)
        assert res.status is VerdictStatus.VACUOUS
        assert "domain_x" in res.message
        assert "requires_0" in res.message

    def test_rust_profile_precedence_cli_vs_fn_mode_vs_platform(self) -> None:
        fn_default = AxiomFunction(
            name="rust_add_default",
            language=Language.RUST,
            params=(Param("a", U8),),
            return_type=U8,
            ensures=(BinaryOp("==", Var("result"), Var("result")),),
            body=(ReturnStmt(BinaryOp("+", Var("a"), IntLit(1))),),
        )
        # linux-x86_64 default is debug -> REFUTED; wasm32 default is release -> PROVED
        assert verify_axiom(fn_default, LINUX_X64).status is VerdictStatus.REFUTED
        assert verify_axiom(fn_default, WASM32).status is VerdictStatus.PROVED
        # Explicit profile overrides platform default
        assert verify_axiom(fn_default, WASM32, profile="debug").status is VerdictStatus.REFUTED
        assert verify_axiom(fn_default, LINUX_X64, profile="release").status is VerdictStatus.PROVED

        # Explicit profile also overrides fn.mode
        fn_dbg_mode = AxiomFunction(
            name="rust_add_dbg_mode",
            language=Language.RUST,
            params=(Param("a", U8),),
            return_type=U8,
            mode=VerificationMode.DEBUG,
            ensures=(BinaryOp("==", Var("result"), Var("result")),),
            body=(ReturnStmt(BinaryOp("+", Var("a"), IntLit(1))),),
        )
        assert verify_axiom(fn_dbg_mode, WASM32).status is VerdictStatus.REFUTED
        assert verify_axiom(fn_dbg_mode, WASM32, profile="release").status is VerdictStatus.PROVED

    def test_js_fp64_bitwise_ushr_bitnot_and_imul(self) -> None:
        # (-1.0) >>> 0 === 4294967295.0, ~(-1.0) === 0.0, Math.imul(0xFFFFFFFF, 5) === -5.0
        fn = AxiomFunction(
            name="js_bitwise_suite",
            language=Language.JAVASCRIPT,
            params=(),
            return_type=BOOL,
            ensures=(Var("result"),),
            body=(
                ReturnStmt(
                    BinaryOp(
                        "&&",
                        BinaryOp(
                            "===", BinaryOp(">>>", FloatLit(-1.0, 64), FloatLit(0.0, 64)), FloatLit(4294967295.0, 64)
                        ),
                        BinaryOp(
                            "&&",
                            BinaryOp("===", UnaryOp("~", FloatLit(-1.0, 64)), FloatLit(0.0, 64)),
                            BinaryOp(
                                "===",
                                CallExpr("Math.imul", (FloatLit(float(0xFFFFFFFF), 64), FloatLit(5.0, 64))),
                                FloatLit(-5.0, 64),
                            ),
                        ),
                    )
                ),
            ),
        )
        assert verify_axiom(fn, NODE_V8).status is VerdictStatus.PROVED

    def test_fp64_to_i64_checked_cast_catches_2_pow_63_boundary(self) -> None:
        # float(2^63) overflows signed i64 (max is 2^63 - 1) -> MUST trap NARROWING_TRUNCATION!
        fn = AxiomFunction(
            name="fp64_to_i64_2p63",
            language=Language.RUST,
            params=(),
            return_type=I64,
            ensures=(BoolLit(True),),
            body=(ReturnStmt(CastExpr(FloatLit(float(1 << 63), 64), I64, check_truncation=True)),),
        )
        res = verify_axiom(fn, LINUX_X64)
        assert res.status is VerdictStatus.REFUTED
        assert res.counterexample is not None
        assert TrapKind.NARROWING_TRUNCATION.value in res.counterexample


# ===========================================================================
# 10. Context Isolation with CrossHairProver in the Same Process
# ===========================================================================


def test_z3_context_isolation_with_crosshair_prover() -> None:
    escrow_axioms = Path("axioms/escrow_axioms.py")
    ch = CrossHairProver(per_condition_timeout=10.0)

    before = ch.verify(escrow_axioms)
    assert len(before) == 5
    assert all(r.status is VerdictStatus.PROVED for r in before)

    # Exercise BitVec, FP64, vacuous unsat_core, rlimit, and traps in isolated contexts
    fn_fp = AxiomFunction(
        name="iso_fp",
        language=Language.TYPESCRIPT,
        params=(Param("x", FP64),),
        return_type=BOOL,
        ensures=(Var("result"),),
        body=(ReturnStmt(BinaryOp("===", Var("x"), Var("x"))),),
    )
    assert verify_axiom(fn_fp, NODE_V8).status is VerdictStatus.REFUTED

    fn_vac = AxiomFunction(
        name="iso_vac",
        language=Language.RUST,
        params=(Param("x", I32),),
        return_type=I32,
        requires=(BinaryOp(">", Var("x"), IntLit(5)), BinaryOp("<", Var("x"), IntLit(1))),
        ensures=(BoolLit(True),),
        body=(ReturnStmt(Var("x")),),
    )
    assert verify_axiom(fn_vac, LINUX_X64).status is VerdictStatus.VACUOUS

    after = ch.verify(escrow_axioms)
    assert len(after) == 5
    assert all(r.status is VerdictStatus.PROVED for r in after)
