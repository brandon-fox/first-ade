"""Exact (Language, PlatformProfile) -> Z3 lowering engine in isolated z3.Context."""

from __future__ import annotations

import math
import struct
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Final, Literal

import z3

from first_ade.platforms import PlatformProfile
from first_ade.provers.polyglot.ir import (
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
    ConcreteIRType,
    Expr,
    FloatLit,
    FPType,
    IfStmt,
    InfLit,
    IntLit,
    IntType,
    IRType,
    Language,
    LetStmt,
    NaNLit,
    NegZeroLit,
    OptionType,
    PlatformConstExpr,
    PlatformConstKind,
    PlatformType,
    PlatformTypeKind,
    ReturnStmt,
    SafeIntType,
    SizeofExpr,
    Stmt,
    StringType,
    StrLit,
    TernaryExpr,
    TrapKind,
    UnaryOp,
    UnsupportedConstructError,
    UnsupportedExpr,
    UnsupportedStmt,
    Var,
    VerificationMode,
)

__all__ = [
    "LoweredAxiom",
    "OptionZ3Value",
    "TrapRecord",
    "TypedValue",
    "format_fp_num",
    "int_floor_divmod",
    "int_trunc_divmod",
    "lower_axiom",
    "resolve_effective_mode",
    "resolve_ir_type",
    "z3_and",
    "z3_or",
]


# ---------------------------------------------------------------------------
# Isolated-context Z3 helpers & exact formatters
# ---------------------------------------------------------------------------


def z3_and(exprs: Sequence[Any], ctx: Any) -> Any:
    """Conjunction strictly bound to an isolated z3.Context (never global ctx)."""
    if not exprs:
        return z3.BoolVal(True, ctx=ctx)
    if len(exprs) == 1:
        return exprs[0]
    return z3.And(list(exprs), ctx)


def z3_or(exprs: Sequence[Any], ctx: Any) -> Any:
    """Disjunction strictly bound to an isolated z3.Context (never global ctx)."""
    if not exprs:
        return z3.BoolVal(False, ctx=ctx)
    if len(exprs) == 1:
        return exprs[0]
    return z3.Or(list(exprs), ctx)


def format_fp_num(ev: Any) -> str:
    """Bit-exact Float32/Float64 formatter avoiding Z3 py_value() SIGSEGV & as_string() bugs."""
    if bool(ev.isNaN()):
        return "NaN"
    if bool(ev.isInf()):
        return "-Infinity" if bool(ev.isNegative()) else "+Infinity"
    if bool(ev.isZero()):
        return "-0.0" if bool(ev.isNegative()) else "0.0"
    ebits = int(ev.ebits())
    sbits = int(ev.sbits())
    sign = 1 if bool(ev.isNegative()) else 0
    exp_biased = int(ev.exponent_as_long(biased=True))
    sig = int(ev.significand_as_long())
    frac_mask = (1 << (sbits - 1)) - 1
    if (ebits, sbits) == (11, 53):
        bits = (sign << 63) | ((exp_biased & 0x7FF) << 52) | (sig & frac_mask)
        val: float = struct.unpack(">d", struct.pack(">Q", bits))[0]
        return repr(val)
    if (ebits, sbits) == (8, 24):
        bits = (sign << 31) | ((exp_biased & 0xFF) << 23) | (sig & frac_mask)
        val32: float = struct.unpack(">f", struct.pack(">I", bits))[0]
        return repr(val32)
    return str(ev)


def int_floor_divmod(a: Any, b: Any, ctx: Any) -> tuple[Any, Any]:
    """Exact Python floor division (`//`) and modulo (`%`) on Z3 Int (requires b != 0)."""
    zero = z3.IntVal(0, ctx=ctx)
    one = z3.IntVal(1, ctx=ctx)
    q_euc = a / b
    r_euc = a % b
    need_adj = z3_and([b < zero, r_euc != zero], ctx)
    return (
        z3.If(need_adj, q_euc - one, q_euc, ctx=ctx),
        z3.If(need_adj, r_euc + b, r_euc, ctx=ctx),
    )


def int_trunc_divmod(a: Any, b: Any, ctx: Any) -> tuple[Any, Any]:
    """Exact JS BigInt / C truncating division (`/`) and remainder (`%`) on Z3 Int (b != 0)."""
    zero = z3.IntVal(0, ctx=ctx)
    one = z3.IntVal(1, ctx=ctx)
    q_euc = a / b
    r_euc = a % b
    adj_pos_b = z3_and([a < zero, b > zero, r_euc != zero], ctx)
    adj_neg_b = z3_and([a < zero, b < zero, r_euc != zero], ctx)
    q_tr = z3.If(adj_pos_b, q_euc + one, z3.If(adj_neg_b, q_euc - one, q_euc, ctx=ctx), ctx=ctx)
    r_tr = z3.If(adj_pos_b, r_euc - b, z3.If(adj_neg_b, r_euc + b, r_euc, ctx=ctx), ctx=ctx)
    return q_tr, r_tr


# ---------------------------------------------------------------------------
# Lowering containers
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class OptionZ3Value:
    """Z3 representation of OptionType(inner): (is_some: BoolRef, value: inner_expr)."""

    is_some: Any
    value: Any
    inner_type: ConcreteIRType
    inner_value: TypedValue | None = None

    def as_typed_value(self) -> TypedValue:
        """Return inner payload as a TypedValue (preserving metadata such as nested Option/string info)."""
        if self.inner_value is not None:
            return self.inner_value
        return TypedValue(self.value, self.inner_type)


@dataclass(frozen=True)
class TypedValue:
    """Z3 value paired with its resolved ConcreteIRType and optional literal/unit metadata."""

    expr: Any
    ty: ConcreteIRType
    literal_int: int | None = None
    literal_str: str | None = None
    str_units_expr: Any | None = None


@dataclass(frozen=True)
class TrapRecord:
    """Path-guarded runtime trap / UB / precision-loss condition collected during lowering."""

    kind: TrapKind
    guard: Any
    message: str
    line: int = 0


@dataclass(frozen=True)
class LoweredAxiom:
    """Complete Z3 encoding of an AxiomFunction in an isolated z3.Context."""

    ctx: Any
    fn: AxiomFunction
    language: Language
    platform: PlatformProfile
    effective_mode: VerificationMode
    params: tuple[tuple[str, TypedValue], ...]
    param_domains: tuple[tuple[str, Any], ...]
    requires: tuple[tuple[str, Any], ...]
    ensures: tuple[Any, ...]
    traps: tuple[TrapRecord, ...]
    returned: Any
    return_value: TypedValue | None
    theory_axioms: tuple[Any, ...] = ()


# ---------------------------------------------------------------------------
# Mode & Platform Type Resolution
# ---------------------------------------------------------------------------


def resolve_effective_mode(
    language: Language,
    platform: PlatformProfile,
    declared_mode: VerificationMode | str | None = None,
    explicit_profile: str | None = None,
) -> VerificationMode:
    """Determine the effective VerificationMode given language, platform, @mode, and CLI --profile."""
    norm_declared: VerificationMode | None
    if declared_mode is None:
        norm_declared = None
    elif isinstance(declared_mode, VerificationMode):
        norm_declared = declared_mode
    else:
        norm_declared = VerificationMode(declared_mode.strip().lower())

    if language is Language.RUST:
        if explicit_profile is not None:
            prof = explicit_profile.strip().lower()
            if prof == "debug":
                return VerificationMode.DEBUG
            if prof == "release":
                return VerificationMode.RELEASE
            raise ValueError(f"Unknown Rust build profile {explicit_profile!r}.")
        if norm_declared in (VerificationMode.DEBUG, VerificationMode.RELEASE):
            return norm_declared
        return VerificationMode.DEBUG if platform.rust_overflow_mode == "debug" else VerificationMode.RELEASE

    if language in (Language.C, Language.CPP):
        if norm_declared is VerificationMode.WRAPV:
            return VerificationMode.WRAPV
        return VerificationMode.STRICT_UB

    if language in (Language.TYPESCRIPT, Language.JAVASCRIPT):
        if norm_declared in (VerificationMode.FP64, VerificationMode.FP32, VerificationMode.SAFEINT):
            return norm_declared
        return VerificationMode.SAFEINT if platform.js_numeric_mode == "safeint" else VerificationMode.FP64

    if norm_declared is not None:
        return norm_declared
    return VerificationMode.FP64


def resolve_ir_type(
    ty: IRType,
    platform: PlatformProfile,
    mode: VerificationMode | str | None = None,
) -> ConcreteIRType:
    """Resolve a potentially platform-dependent IRType against (PlatformProfile, mode)."""
    if isinstance(ty, OptionType):
        return OptionType(resolve_ir_type(ty.inner, platform, mode))
    if not isinstance(ty, PlatformType):
        return ty

    kind = ty.kind
    if kind is PlatformTypeKind.C_CHAR:
        return BVType(8, signed=platform.char_signed)
    if kind is PlatformTypeKind.C_INT:
        return BVType(platform.c_int_bits, signed=True)
    if kind is PlatformTypeKind.C_UINT:
        return BVType(platform.c_int_bits, signed=False)
    if kind is PlatformTypeKind.C_LONG:
        return BVType(platform.c_long_bits, signed=True)
    if kind is PlatformTypeKind.C_ULONG:
        return BVType(platform.c_long_bits, signed=False)
    if kind is PlatformTypeKind.C_SIZE_T:
        return BVType(platform.size_bits, signed=False)
    if kind is PlatformTypeKind.C_SSIZE_T:
        return BVType(platform.size_bits, signed=True)
    if kind is PlatformTypeKind.C_TIME_T:
        return BVType(platform.time_t_bits, signed=True)
    if kind is PlatformTypeKind.C_WCHAR:
        return BVType(platform.wchar_bits, signed=(platform.wchar_bits >= 32 and platform.char_signed))
    if kind in (PlatformTypeKind.C_PTRDIFF_T, PlatformTypeKind.C_INTPTR_T):
        return BVType(platform.pointer_bits, signed=True)
    if kind in (PlatformTypeKind.C_UINTPTR_T, PlatformTypeKind.POINTER):
        return BVType(platform.pointer_bits, signed=False)
    if kind is PlatformTypeKind.GO_INT:
        return BVType(platform.go_int_bits, signed=True)
    if kind is PlatformTypeKind.GO_UINT:
        return BVType(platform.go_int_bits, signed=False)
    if kind is PlatformTypeKind.GO_UINTPTR:
        return BVType(platform.pointer_bits, signed=False)
    if kind is PlatformTypeKind.RUST_ISIZE:
        return BVType(platform.size_bits, signed=True)
    if kind is PlatformTypeKind.RUST_USIZE:
        return BVType(platform.size_bits, signed=False)
    if kind is PlatformTypeKind.JS_NUMBER:
        mode_str: str | None
        if mode is None:
            mode_str = None
        elif isinstance(mode, VerificationMode):
            mode_str = mode.value
        else:
            mode_str = mode.strip().lower()
        if mode_str == "safeint":
            return SafeIntType(53)
        if mode_str == "fp32":
            return FPType(32)
        if mode_str == "fp64":
            return FPType(64)
        return SafeIntType(53) if platform.js_numeric_mode == "safeint" else FPType(64)

    raise UnsupportedConstructError(f"Unsupported platform type kind: {kind!r}")


# ---------------------------------------------------------------------------
# Internal Z3 primitives (strictly isolated ctx)
# ---------------------------------------------------------------------------


def _fp_sort(bits: Literal[32, 64], ctx: Any) -> Any:
    return z3.Float32(ctx=ctx) if bits == 32 else z3.Float64(ctx=ctx)


def _fp_const(value: float, bits: Literal[32, 64], ctx: Any) -> Any:
    fps = _fp_sort(bits, ctx)
    if math.isnan(value):
        return z3.fpNaN(fps)
    if math.isinf(value):
        return z3.fpPlusInfinity(fps) if value > 0 else z3.fpMinusInfinity(fps)
    if value == 0.0:
        return z3.fpMinusZero(fps) if math.copysign(1.0, value) < 0 else z3.fpPlusZero(fps)
    return z3.FPVal(value, fps=fps, ctx=ctx)


_FP32_OVERFLOW_THRESHOLD: Final[int] = (1 << 128) - (1 << 103)


def _int_to_fp_const(k: int, bits: Literal[32, 64], ctx: Any) -> Any:
    """Convert an arbitrary Python int to an IEEE-754 Float32/Float64 Z3 constant without OverflowError."""
    fps = _fp_sort(bits, ctx)
    if bits == 32 and abs(k) >= _FP32_OVERFLOW_THRESHOLD:
        return z3.fpPlusInfinity(fps) if k > 0 else z3.fpMinusInfinity(fps)
    try:
        fk = float(k)
    except OverflowError:
        return z3.fpPlusInfinity(fps) if k > 0 else z3.fpMinusInfinity(fps)
    return _fp_const(fk, bits, ctx)


def _bv_resize(expr: Any, src_bits: int, dst_bits: int, src_signed: bool) -> Any:
    if dst_bits == src_bits:
        return expr
    if dst_bits > src_bits:
        return z3.SignExt(dst_bits - src_bits, expr) if src_signed else z3.ZeroExt(dst_bits - src_bits, expr)
    return z3.Extract(dst_bits - 1, 0, expr)


def _fresh_var(name: str, ty: ConcreteIRType, ctx: Any) -> TypedValue:
    if isinstance(ty, BVType):
        return TypedValue(z3.BitVec(name, ty.bits, ctx=ctx), ty)
    if isinstance(ty, (IntType, SafeIntType)):
        return TypedValue(z3.Int(name, ctx=ctx), ty)
    if isinstance(ty, FPType):
        return TypedValue(z3.FP(name, _fp_sort(ty.bits, ctx), ctx=ctx), ty)
    if isinstance(ty, BoolType):
        return TypedValue(z3.Bool(name, ctx=ctx), ty)
    if isinstance(ty, StringType):
        return TypedValue(z3.String(name, ctx=ctx), ty)
    if isinstance(ty, OptionType):
        inner_ty = ty.inner
        if isinstance(inner_ty, PlatformType):
            raise UnsupportedConstructError("Unresolved PlatformType inside OptionType.")
        is_some = z3.Bool(f"{name}__is_some", ctx=ctx)
        inner_val = _fresh_var(f"{name}__val", inner_ty, ctx)
        return TypedValue(
            OptionZ3Value(is_some=is_some, value=inner_val.expr, inner_type=inner_ty, inner_value=inner_val),
            ty,
        )
    raise UnsupportedConstructError(f"Unsupported variable type: {ty!r}")


def _default_dummy_typed_value(ty: ConcreteIRType, ctx: Any) -> TypedValue:
    if isinstance(ty, BVType):
        return TypedValue(z3.BitVecVal(0, ty.bits, ctx=ctx), ty)
    if isinstance(ty, (IntType, SafeIntType)):
        return TypedValue(z3.IntVal(0, ctx=ctx), ty)
    if isinstance(ty, FPType):
        return TypedValue(z3.fpPlusZero(_fp_sort(ty.bits, ctx)), ty)
    if isinstance(ty, BoolType):
        return TypedValue(z3.BoolVal(False, ctx=ctx), ty)
    if isinstance(ty, StringType):
        return TypedValue(z3.StringVal("", ctx=ctx), ty, literal_str="")
    if isinstance(ty, OptionType):
        inner_ty = ty.inner
        if isinstance(inner_ty, PlatformType):
            raise UnsupportedConstructError("Unresolved PlatformType inside OptionType.")
        inner_dummy = _default_dummy_typed_value(inner_ty, ctx)
        return TypedValue(
            OptionZ3Value(
                is_some=z3.BoolVal(False, ctx=ctx),
                value=inner_dummy.expr,
                inner_type=inner_ty,
                inner_value=inner_dummy,
            ),
            ty,
        )
    raise UnsupportedConstructError(f"Unsupported type for default value: {ty!r}")


def _str_units_for_literal(text: str, platform: PlatformProfile) -> int:
    if platform.string_unit == "utf8":
        return len(text.encode("utf-8"))
    return len(text.encode("utf-16-le")) // 2


def _is_none_expr(expr: Expr, env: dict[str, TypedValue]) -> bool:
    if isinstance(expr, Var) and expr.name == "None" and "None" not in env:
        return True
    if isinstance(expr, CallExpr) and expr.receiver is None and len(expr.args) == 0:
        short = expr.name.strip().split("::")[-1].split(".")[-1]
        return short == "None"
    return False


def _needs_option_expected_type(expr: Expr, env: dict[str, TypedValue]) -> bool:
    if _is_none_expr(expr, env):
        return True
    if isinstance(expr, CallExpr) and expr.receiver is None and len(expr.args) == 1:
        short = expr.name.strip().split("::")[-1].split(".")[-1]
        if short == "Some":
            return _needs_option_expected_type(expr.args[0], env)
    return False


def _fp64_to_int32(x: Any, ctx: Any) -> Any:
    """Exact ECMA-262 ToInt32 from Float64 using 96-bit fpToSBV + |x| >= 2^84 -> 0."""
    f64 = z3.Float64(ctx=ctx)
    rtz = z3.RTZ(ctx=ctx)
    zero32 = z3.BitVecVal(0, 32, ctx=ctx)
    limit = z3.FPVal(float(1 << 84), fps=f64, ctx=ctx)
    is_zero_out = z3_or(
        [
            z3.fpIsNaN(x, ctx=ctx),
            z3.fpIsInf(x, ctx=ctx),
            z3.fpIsZero(x, ctx=ctx),
            z3.fpGEQ(z3.fpAbs(x, ctx=ctx), limit, ctx=ctx),
        ],
        ctx,
    )
    bv96 = z3.fpToSBV(rtz, x, z3.BitVecSort(96, ctx=ctx), ctx=ctx)
    return z3.If(is_zero_out, zero32, z3.Extract(31, 0, bv96), ctx=ctx)


def _fp32_to_int32(x: Any, ctx: Any) -> Any:
    """Exact ECMA-262 ToInt32 from Float32 using 64-bit fpToSBV + |x| >= 2^55 -> 0."""
    f32 = z3.Float32(ctx=ctx)
    rtz = z3.RTZ(ctx=ctx)
    zero32 = z3.BitVecVal(0, 32, ctx=ctx)
    limit = z3.FPVal(float(1 << 55), fps=f32, ctx=ctx)
    is_zero_out = z3_or(
        [
            z3.fpIsNaN(x, ctx=ctx),
            z3.fpIsInf(x, ctx=ctx),
            z3.fpIsZero(x, ctx=ctx),
            z3.fpGEQ(z3.fpAbs(x, ctx=ctx), limit, ctx=ctx),
        ],
        ctx,
    )
    bv64 = z3.fpToSBV(rtz, x, z3.BitVecSort(64, ctx=ctx), ctx=ctx)
    return z3.If(is_zero_out, zero32, z3.Extract(31, 0, bv64), ctx=ctx)


def _fp64_is_safe_integer(x: Any, ctx: Any) -> Any:
    f64 = z3.Float64(ctx=ctx)
    rtz = z3.RTZ(ctx=ctx)
    max_safe = z3.FPVal(9007199254740991.0, fps=f64, ctx=ctx)
    return z3_and(
        [
            z3.Not(z3.fpIsNaN(x, ctx=ctx), ctx=ctx),
            z3.Not(z3.fpIsInf(x, ctx=ctx), ctx=ctx),
            z3.fpEQ(z3.fpRoundToIntegral(rtz, x, ctx=ctx), x, ctx=ctx),
            z3.fpLEQ(z3.fpAbs(x, ctx=ctx), max_safe, ctx=ctx),
        ],
        ctx,
    )


def _build_windows_reserved_name_regex(ctx: Any) -> Any:
    """Case-insensitive Z3 regex for Windows reserved device names (with optional .ext)."""

    def _ci_word(word: str) -> Any:
        parts: list[Any] = []
        for ch in word:
            if ch.isalpha():
                parts.append(
                    z3.Union(
                        z3.Re(z3.StringVal(ch.lower(), ctx=ctx)),
                        z3.Re(z3.StringVal(ch.upper(), ctx=ctx)),
                    )
                )
            else:
                parts.append(z3.Re(z3.StringVal(ch, ctx=ctx)))
        return z3.Concat(*parts) if len(parts) > 1 else parts[0]

    names = ["CON", "PRN", "AUX", "NUL"] + [f"COM{i}" for i in range(1, 10)] + [f"LPT{i}" for i in range(1, 10)]
    all_char = z3.AllChar(z3.ReSort(z3.StringSort(ctx=ctx)))
    non_sep = z3.Diff(
        all_char,
        z3.Union(
            z3.Re(z3.StringVal("/", ctx=ctx)),
            z3.Re(z3.StringVal("\\", ctx=ctx)),
        ),
    )
    dot_ext = z3.Option(z3.Concat(z3.Re(z3.StringVal(".", ctx=ctx)), z3.Star(non_sep)))
    return z3.Concat(z3.Union(*[_ci_word(name) for name in names]), dot_ext)


def _build_bare_lf_regex(ctx: Any) -> Any:
    """Z3 regex matching strings containing a bare '\\n' not preceded by '\\r'."""
    str_sort = z3.StringSort(ctx=ctx)
    all_char = z3.AllChar(z3.ReSort(str_sort))
    any_str = z3.Star(all_char)
    re_lf = z3.Re(z3.StringVal("\n", ctx=ctx))
    re_cr = z3.Re(z3.StringVal("\r", ctx=ctx))
    not_cr = z3.Diff(all_char, re_cr)
    return z3.Union(
        z3.Concat(re_lf, any_str),
        z3.Concat(any_str, not_cr, re_lf, any_str),
    )


def _byte_swap_bv(expr: Any, bits: int) -> Any:
    num_bytes = bits // 8
    slices = [z3.Extract(i * 8 + 7, i * 8, expr) for i in range(num_bytes)]
    return z3.Concat(*slices) if len(slices) > 1 else slices[0]


# ---------------------------------------------------------------------------
# Lowering Engine
# ---------------------------------------------------------------------------


@dataclass
class _BlockState:
    env: dict[str, TypedValue]
    returned: Any
    return_value: TypedValue | None
    local_decls: set[str] = field(default_factory=set)
    shadowed_outer: dict[str, TypedValue] = field(default_factory=dict)


class _Lowerer:
    """Stateful SSA lowerer bound to a single isolated z3.Context."""

    def __init__(
        self,
        fn: AxiomFunction,
        platform: PlatformProfile,
        ctx: Any,
        explicit_profile: str | None = None,
    ) -> None:
        self.fn = fn
        self.language = fn.canonical_language
        self.platform = platform
        self.ctx = ctx
        self.effective_mode = resolve_effective_mode(
            self.language,
            platform,
            fn.canonical_mode,
            explicit_profile=explicit_profile,
        )
        self.return_type = resolve_ir_type(fn.return_type, platform, self.effective_mode)
        self.traps: list[TrapRecord] = []
        self._reserved_re: Any | None = None
        self._bare_lf_re: Any | None = None
        self._str_units_fn: Any | None = None
        self._str_units_used: bool = False
        self._str_literals_seen: dict[str, int] = {}
        self._str_terms_seen: list[Any] = []
        self._str_concat_relations: list[tuple[Any, Any, Any]] = []

    # -- Sound platform_str_units & C/Java sub-int promotion helpers --------

    def _record_str_literal(self, text: str) -> int:
        if text not in self._str_literals_seen:
            self._str_literals_seen[text] = _str_units_for_literal(text, self.platform)
        return self._str_literals_seen[text]

    def _make_str_value(self, text: str) -> TypedValue:
        units = self._record_str_literal(text)
        return TypedValue(
            expr=z3.StringVal(text, ctx=self.ctx),
            ty=StringType(),
            literal_str=text,
            str_units_expr=z3.IntVal(units, ctx=self.ctx),
        )

    def _get_str_units_fn(self) -> Any:
        if self._str_units_fn is None:
            ctx = self.ctx
            self._str_units_fn = z3.Function(
                f"__platform_str_units_{self.platform.string_unit}",
                z3.StringSort(ctx=ctx),
                z3.IntSort(ctx=ctx),
            )
        return self._str_units_fn

    def _str_units_of(self, val: TypedValue) -> Any:
        self._str_units_used = True
        u_fn = self._get_str_units_fn()
        if not z3.is_string_value(val.expr):
            self._str_terms_seen.append(val.expr)
        elif val.literal_str is not None:
            self._record_str_literal(val.literal_str)
        return u_fn(val.expr)

    def _register_symbolic_str_terms(self, val: TypedValue) -> None:
        if isinstance(val.ty, StringType):
            if not z3.is_string_value(val.expr):
                self._str_terms_seen.append(val.expr)
        elif isinstance(val.ty, OptionType):
            opt: OptionZ3Value = val.expr
            self._register_symbolic_str_terms(opt.as_typed_value())

    def _build_str_units_theory_axioms(self) -> tuple[Any, ...]:
        if not self._str_units_used:
            return ()
        ctx = self.ctx
        u_fn = self._get_str_units_fn()
        mult = 4 if self.platform.string_unit == "utf8" else 2
        mult_z3 = z3.IntVal(mult, ctx=ctx)
        base_re = (
            z3.Star(z3.Range("\x00", "\x7f", ctx=ctx))
            if self.platform.string_unit == "utf8"
            else z3.Star(z3.Range("\u0000", "\uffff", ctx=ctx))
        )
        axioms: list[Any] = []
        # Exact unit counts for every concrete string literal seen anywhere in @requires/body/@ensures
        for text, units in self._str_literals_seen.items():
            axioms.append(u_fn(z3.StringVal(text, ctx=ctx)) == z3.IntVal(units, ctx=ctx))

        # Concatenation additivity: U(a + b) == U(a) + U(b)
        all_terms: list[Any] = list(self._str_terms_seen)
        for concat_expr, left_expr, right_expr in self._str_concat_relations:
            axioms.append(u_fn(concat_expr) == u_fn(left_expr) + u_fn(right_expr))
            all_terms.extend([concat_expr, left_expr, right_expr])

        # Sound universal bounds and exact base-range equivalence for each symbolic string term
        seen_ids: set[int] = set()
        for term in all_terms:
            if z3.is_string_value(term):
                continue
            tid = int(term.get_id())
            if tid in seen_ids:
                continue
            seen_ids.add(tid)
            t_len = z3.Length(term)
            u_t = u_fn(term)
            axioms.append(t_len <= u_t)
            axioms.append(u_t <= mult_z3 * t_len)
            axioms.append(z3.InRe(term, base_re) == (u_t == t_len))
        return tuple(axioms)

    def _promote_sub_int(self, val: TypedValue) -> TypedValue:
        """Apply C11 6.3.1.1p2 / JLS 5.6 integer promotion (sub-int BV -> signed int)."""
        if self.language not in (Language.C, Language.CPP, Language.JAVA):
            return val
        if val.literal_int is not None:
            return val
        if isinstance(val.ty, BVType) and val.ty.bits < self.platform.c_int_bits:
            int_ty = BVType(self.platform.c_int_bits, signed=True)
            return TypedValue(_bv_resize(val.expr, val.ty.bits, int_ty.bits, val.ty.signed), int_ty)
        return val

    # -- Helper predicates & coercions --------------------------------------

    def _emit_trap(self, kind: TrapKind, cond: Any, path_cond: Any, message: str, line: int = 0) -> None:
        guard = z3_and([path_cond, cond], self.ctx)
        self.traps.append(TrapRecord(kind=kind, guard=guard, message=message, line=line))

    def _default_fp_bits(self) -> Literal[32, 64]:
        return 32 if self.effective_mode is VerificationMode.FP32 else 64

    def _coerce_value(
        self,
        val: TypedValue,
        target: ConcreteIRType,
        *,
        path_cond: Any,
        trapping: bool,
        check_truncation: bool = False,
    ) -> TypedValue:
        ctx = self.ctx
        if val.ty == target:
            return TypedValue(
                expr=val.expr,
                ty=target,
                literal_int=None,
                literal_str=val.literal_str,
                str_units_expr=val.str_units_expr,
            )

        # Untyped integer literal direct coercion
        if val.literal_int is not None:
            k = val.literal_int
            if isinstance(target, BVType):
                if check_truncation and trapping and (k < target.min_value or k > target.max_value):
                    self._emit_trap(
                        TrapKind.NARROWING_TRUNCATION,
                        z3.BoolVal(True, ctx=ctx),
                        path_cond,
                        f"Integer literal {k} out of range for {target}.",
                    )
                return TypedValue(z3.BitVecVal(k, target.bits, ctx=ctx), target)
            if isinstance(target, FPType):
                return TypedValue(_int_to_fp_const(k, target.bits, ctx), target)
            if isinstance(target, SafeIntType):
                if trapping and (k < target.min_value or k > target.max_value):
                    self._emit_trap(
                        TrapKind.JS_PRECISION_LOSS,
                        z3.BoolVal(True, ctx=ctx),
                        path_cond,
                        f"Integer literal {k} exceeds SafeInt range.",
                    )
                return TypedValue(z3.IntVal(k, ctx=ctx), target)
            if isinstance(target, IntType):
                return TypedValue(z3.IntVal(k, ctx=ctx), target)

        src_ty = val.ty

        # BV -> BV
        if isinstance(src_ty, BVType) and isinstance(target, BVType):
            if check_truncation and trapping:
                cw = max(src_ty.bits, target.bits) + 1
                wide = _bv_resize(val.expr, src_ty.bits, cw, src_ty.signed)
                out_of_range = z3_or(
                    [
                        wide < z3.BitVecVal(target.min_value, cw, ctx=ctx),
                        wide > z3.BitVecVal(target.max_value, cw, ctx=ctx),
                    ],
                    ctx,
                )
                self._emit_trap(
                    TrapKind.NARROWING_TRUNCATION,
                    out_of_range,
                    path_cond,
                    f"Cast from BV({src_ty.bits}, signed={src_ty.signed}) to "
                    f"BV({target.bits}, signed={target.signed}) truncates value.",
                )
            resized = _bv_resize(val.expr, src_ty.bits, target.bits, src_ty.signed)
            return TypedValue(resized, target)

        # BV -> FP
        if isinstance(src_ty, BVType) and isinstance(target, FPType):
            fps = _fp_sort(target.bits, ctx)
            rne = z3.RNE(ctx=ctx)
            fp_expr = (
                z3.fpSignedToFP(rne, val.expr, fps, ctx=ctx)
                if src_ty.signed
                else z3.fpUnsignedToFP(rne, val.expr, fps, ctx=ctx)
            )
            return TypedValue(fp_expr, target)

        # FP -> FP
        if isinstance(src_ty, FPType) and isinstance(target, FPType):
            fps = _fp_sort(target.bits, ctx)
            return TypedValue(z3.fpFPToFP(z3.RNE(ctx=ctx), val.expr, fps, ctx=ctx), target)

        # FP -> BV
        if isinstance(src_ty, FPType) and isinstance(target, BVType):
            rtz = z3.RTZ(ctx=ctx)
            bvs = z3.BitVecSort(target.bits, ctx=ctx)
            if check_truncation and trapping:
                lo_fp = _fp_const(float(target.min_value), src_ty.bits, ctx)
                hi_excl_val = float(target.max_value + 1)
                hi_excl_fp = _fp_const(hi_excl_val, src_ty.bits, ctx)
                tx = z3.fpRoundToIntegral(rtz, val.expr, ctx=ctx)
                out_of_range = z3_or(
                    [
                        z3.fpIsNaN(val.expr, ctx=ctx),
                        z3.fpIsInf(val.expr, ctx=ctx),
                        z3.fpLT(tx, lo_fp, ctx=ctx),
                        z3.fpGEQ(tx, hi_excl_fp, ctx=ctx),
                    ],
                    ctx,
                )
                self._emit_trap(
                    TrapKind.NARROWING_TRUNCATION,
                    out_of_range,
                    path_cond,
                    f"Float-to-integer cast out of range for BV({target.bits}, signed={target.signed}).",
                )
            bv_expr = (
                z3.fpToSBV(rtz, val.expr, bvs, ctx=ctx) if target.signed else z3.fpToUBV(rtz, val.expr, bvs, ctx=ctx)
            )
            return TypedValue(bv_expr, target)

        # BV -> Int / SafeInt
        if isinstance(src_ty, BVType) and isinstance(target, (IntType, SafeIntType)):
            int_expr = z3.BV2Int(val.expr, is_signed=src_ty.signed)
            if isinstance(target, SafeIntType) and trapping:
                self._check_safeint_bounds(int_expr, target, path_cond, "Conversion to SafeInt lost precision.")
            return TypedValue(int_expr, target)

        # Int / SafeInt -> BV
        if isinstance(src_ty, (IntType, SafeIntType)) and isinstance(target, BVType):
            if check_truncation and trapping:
                out_of_range = z3_or(
                    [
                        val.expr < z3.IntVal(target.min_value, ctx=ctx),
                        val.expr > z3.IntVal(target.max_value, ctx=ctx),
                    ],
                    ctx,
                )
                self._emit_trap(
                    TrapKind.NARROWING_TRUNCATION,
                    out_of_range,
                    path_cond,
                    f"Integer cast out of range for BV({target.bits}, signed={target.signed}).",
                )
            return TypedValue(z3.Int2BV(val.expr, target.bits), target)

        # Int / SafeInt -> FP
        if isinstance(src_ty, (IntType, SafeIntType)) and isinstance(target, FPType):
            fps = _fp_sort(target.bits, ctx)
            return TypedValue(z3.fpRealToFP(z3.RNE(ctx=ctx), z3.ToReal(val.expr), fps, ctx=ctx), target)

        # Int <-> SafeInt
        if isinstance(src_ty, (IntType, SafeIntType)) and isinstance(target, (IntType, SafeIntType)):
            if isinstance(target, SafeIntType) and trapping:
                self._check_safeint_bounds(val.expr, target, path_cond, "Value exceeds SafeInt precision bounds.")
            return TypedValue(val.expr, target)

        # FP -> SafeInt (widen FP32 -> FP64 so 2^target.bits is exact!)
        if isinstance(src_ty, FPType) and isinstance(target, SafeIntType):
            if target.bits > 53:
                raise UnsupportedConstructError(
                    f"Float conversion to SafeIntType({target.bits}) exceeds IEEE-754 Float64 exact range."
                )
            rne = z3.RNE(ctx=ctx)
            rtz = z3.RTZ(ctx=ctx)
            f64 = z3.Float64(ctx=ctx)
            x64 = val.expr if src_ty.bits == 64 else z3.fpFPToFP(rne, val.expr, f64, ctx=ctx)
            if trapping:
                limit = _fp_const(float(1 << target.bits), 64, ctx)
                out_of_range = z3_or(
                    [
                        z3.fpIsNaN(x64, ctx=ctx),
                        z3.fpIsInf(x64, ctx=ctx),
                        z3.fpGEQ(z3.fpAbs(x64, ctx=ctx), limit, ctx=ctx),
                    ],
                    ctx,
                )
                self._emit_trap(
                    TrapKind.JS_PRECISION_LOSS,
                    out_of_range,
                    path_cond,
                    "Float value cannot be represented as SafeInt.",
                )
            bv64 = z3.fpToSBV(rtz, x64, z3.BitVecSort(64, ctx=ctx), ctx=ctx)
            int_expr = z3.BV2Int(bv64, is_signed=True)
            return TypedValue(int_expr, target)

        # FP -> Int (exact across all finite IEEE-754 values via fpRoundToIntegral + fpToReal + ToInt)
        if isinstance(src_ty, FPType) and isinstance(target, IntType):
            rtz = z3.RTZ(ctx=ctx)
            if trapping:
                non_finite = z3_or([z3.fpIsNaN(val.expr, ctx=ctx), z3.fpIsInf(val.expr, ctx=ctx)], ctx)
                self._emit_trap(
                    TrapKind.NARROWING_TRUNCATION,
                    non_finite,
                    path_cond,
                    "Non-finite float (NaN or Infinity) cannot be converted to integer.",
                )
            truncated = z3.fpRoundToIntegral(rtz, val.expr, ctx=ctx)
            int_expr = z3.ToInt(z3.fpToReal(truncated, ctx=ctx))
            return TypedValue(int_expr, target)

        # Option -> Option (same inner or coercible)
        if isinstance(src_ty, OptionType) and isinstance(target, OptionType):
            if isinstance(target.inner, PlatformType):
                raise UnsupportedConstructError("Unresolved PlatformType inside OptionType.")
            opt: OptionZ3Value = val.expr
            coerced_inner = self._coerce_value(
                opt.as_typed_value(),
                target.inner,
                path_cond=z3_and([path_cond, opt.is_some], ctx),
                trapping=trapping,
                check_truncation=check_truncation,
            )
            return TypedValue(
                OptionZ3Value(
                    is_some=opt.is_some,
                    value=coerced_inner.expr,
                    inner_type=target.inner,
                    inner_value=coerced_inner,
                ),
                target,
            )

        raise UnsupportedConstructError(f"Unsupported type conversion from {src_ty} to {target}.")

    def _check_safeint_bounds(self, expr: Any, ty: SafeIntType, path_cond: Any, message: str) -> None:
        ctx = self.ctx
        cond = z3_or(
            [
                expr < z3.IntVal(ty.min_value, ctx=ctx),
                expr > z3.IntVal(ty.max_value, ctx=ctx),
            ],
            ctx,
        )
        self._emit_trap(TrapKind.JS_PRECISION_LOSS, cond, path_cond, message)

    def _ite_typed_value(self, cond: Any, then_val: TypedValue, else_val: TypedValue, path_cond: Any) -> TypedValue:
        ctx = self.ctx
        if then_val.ty != else_val.ty:
            then_val, else_val = self._harmonize_pair(then_val, else_val, path_cond=path_cond, trapping=False)
        ty = then_val.ty
        if isinstance(ty, OptionType):
            t_opt: OptionZ3Value = then_val.expr
            e_opt: OptionZ3Value = else_val.expr
            merged_inner = self._ite_typed_value(
                cond,
                t_opt.as_typed_value(),
                e_opt.as_typed_value(),
                path_cond,
            )
            return TypedValue(
                OptionZ3Value(
                    is_some=z3.If(cond, t_opt.is_some, e_opt.is_some, ctx=ctx),
                    value=merged_inner.expr,
                    inner_type=merged_inner.ty,
                    inner_value=merged_inner,
                ),
                OptionType(merged_inner.ty),
            )
        return TypedValue(
            expr=z3.If(cond, then_val.expr, else_val.expr, ctx=ctx),
            ty=ty,
        )

    def _harmonize_pair(
        self,
        left: TypedValue,
        right: TypedValue,
        *,
        path_cond: Any,
        trapping: bool,
        for_comparison: bool = False,
    ) -> tuple[TypedValue, TypedValue]:
        """Harmonize operand types without silent literal wrap bugs."""
        ctx = self.ctx

        # Both untyped integer literals -> keep in IntType
        if left.literal_int is not None and right.literal_int is not None:
            return (
                TypedValue(z3.IntVal(left.literal_int, ctx=ctx), IntType(), literal_int=left.literal_int),
                TypedValue(z3.IntVal(right.literal_int, ctx=ctx), IntType(), literal_int=right.literal_int),
            )

        # Single untyped integer literal paired with concrete numeric type
        if left.literal_int is not None and right.literal_int is None:
            return self._harmonize_literal_with_peer(left, right, literal_is_left=True, for_comparison=for_comparison)
        if right.literal_int is not None and left.literal_int is None:
            return self._harmonize_literal_with_peer(right, left, literal_is_left=False, for_comparison=for_comparison)

        if left.ty == right.ty:
            return left, right

        lt, rt = left.ty, right.ty

        # BV x BV mixed width or mixed signedness
        if isinstance(lt, BVType) and isinstance(rt, BVType):
            if lt.bits == rt.bits:
                if for_comparison and not trapping:
                    # Mathematical comparison across signed/unsigned via BV2Int
                    return (
                        TypedValue(z3.BV2Int(left.expr, is_signed=lt.signed), IntType()),
                        TypedValue(z3.BV2Int(right.expr, is_signed=rt.signed), IntType()),
                    )
                target_bv = BVType(lt.bits, signed=False)
                return (
                    self._coerce_value(left, target_bv, path_cond=path_cond, trapping=False),
                    self._coerce_value(right, target_bv, path_cond=path_cond, trapping=False),
                )
            # Different widths
            wider = lt if lt.bits > rt.bits else rt
            narrower = rt if lt.bits > rt.bits else lt
            if wider.signed and not narrower.signed:
                # Wider signed strictly contains all values of narrower unsigned (e.g., u8 -> i32)
                target_bv = BVType(wider.bits, signed=True)
            elif wider.signed == narrower.signed:
                target_bv = BVType(wider.bits, signed=wider.signed)
            elif for_comparison and not trapping:
                return (
                    TypedValue(z3.BV2Int(left.expr, is_signed=lt.signed), IntType()),
                    TypedValue(z3.BV2Int(right.expr, is_signed=rt.signed), IntType()),
                )
            else:
                target_bv = BVType(wider.bits, signed=False)
            return (
                self._coerce_value(left, target_bv, path_cond=path_cond, trapping=False),
                self._coerce_value(right, target_bv, path_cond=path_cond, trapping=False),
            )

        # FP32 x FP64 -> FP64
        if isinstance(lt, FPType) and isinstance(rt, FPType):
            target_fp = FPType(64)
            return (
                self._coerce_value(left, target_fp, path_cond=path_cond, trapping=False),
                self._coerce_value(right, target_fp, path_cond=path_cond, trapping=False),
            )

        # FP x Int/SafeInt/BV -> FP
        if isinstance(lt, FPType) and isinstance(rt, (IntType, SafeIntType, BVType)):
            return left, self._coerce_value(right, lt, path_cond=path_cond, trapping=False)
        if isinstance(rt, FPType) and isinstance(lt, (IntType, SafeIntType, BVType)):
            return self._coerce_value(left, rt, path_cond=path_cond, trapping=False), right

        # BV x Int/SafeInt -> IntType (exact mathematical promotion)
        if isinstance(lt, BVType) and isinstance(rt, (IntType, SafeIntType)):
            return (
                TypedValue(z3.BV2Int(left.expr, is_signed=lt.signed), IntType()),
                TypedValue(right.expr, IntType()),
            )
        if isinstance(rt, BVType) and isinstance(lt, (IntType, SafeIntType)):
            return (
                TypedValue(left.expr, IntType()),
                TypedValue(z3.BV2Int(right.expr, is_signed=rt.signed), IntType()),
            )

        # SafeInt x Int -> SafeInt if trapping in JS/TS, else IntType
        if isinstance(lt, SafeIntType) and isinstance(rt, IntType):
            if trapping:
                return left, TypedValue(right.expr, lt)
            return TypedValue(left.expr, IntType()), right
        if isinstance(rt, SafeIntType) and isinstance(lt, IntType):
            if trapping:
                return TypedValue(left.expr, rt), right
            return left, TypedValue(right.expr, IntType())

        raise UnsupportedConstructError(f"Incompatible operand types {lt} and {rt}.")

    def _harmonize_literal_with_peer(
        self,
        lit: TypedValue,
        peer: TypedValue,
        *,
        literal_is_left: bool,
        for_comparison: bool,
    ) -> tuple[TypedValue, TypedValue]:
        ctx = self.ctx
        assert lit.literal_int is not None
        k = lit.literal_int
        pt = peer.ty

        if isinstance(pt, BVType):
            if pt.min_value <= k <= pt.max_value:
                lit_bv = TypedValue(z3.BitVecVal(k, pt.bits, ctx=ctx), pt)
                return (lit_bv, peer) if literal_is_left else (peer, lit_bv)
            if for_comparison:
                # Never silently truncate an out-of-range integer literal in comparisons!
                peer_int = TypedValue(z3.BV2Int(peer.expr, is_signed=pt.signed), IntType())
                lit_int = TypedValue(z3.IntVal(k, ctx=ctx), IntType())
                return (lit_int, peer_int) if literal_is_left else (peer_int, lit_int)
            # Arithmetic with out-of-range untyped literal: widen to smallest BV containing BOTH peer and k, or Int
            for w in (32, 64, 128):
                cand = BVType(w, signed=(pt.signed or k < 0))
                if (
                    cand.min_value <= k <= cand.max_value
                    and cand.min_value <= pt.min_value
                    and pt.max_value <= cand.max_value
                ):
                    peer_w = TypedValue(_bv_resize(peer.expr, pt.bits, w, pt.signed), cand)
                    lit_w = TypedValue(z3.BitVecVal(k, w, ctx=ctx), cand)
                    return (lit_w, peer_w) if literal_is_left else (peer_w, lit_w)
            peer_int = TypedValue(z3.BV2Int(peer.expr, is_signed=pt.signed), IntType())
            lit_int = TypedValue(z3.IntVal(k, ctx=ctx), IntType())
            return (lit_int, peer_int) if literal_is_left else (peer_int, lit_int)

        if isinstance(pt, FPType):
            lit_fp = TypedValue(_int_to_fp_const(k, pt.bits, ctx), pt)
            return (lit_fp, peer) if literal_is_left else (peer, lit_fp)

        if isinstance(pt, SafeIntType):
            lit_si = TypedValue(z3.IntVal(k, ctx=ctx), pt)
            return (lit_si, peer) if literal_is_left else (peer, lit_si)

        if isinstance(pt, IntType):
            lit_i = TypedValue(z3.IntVal(k, ctx=ctx), IntType())
            return (lit_i, peer) if literal_is_left else (peer, lit_i)

        raise UnsupportedConstructError(f"Cannot combine integer literal {k} with type {pt}.")

    # -- BV overflow & shift rules ------------------------------------------

    def _bv_arith_overflow_cond(self, op: str, a: Any, b: Any, ty: BVType) -> Any:
        ctx = self.ctx
        if ty.signed:
            if op == "+":
                return z3.Not(z3_and([z3.BVAddNoOverflow(a, b, True), z3.BVAddNoUnderflow(a, b)], ctx), ctx=ctx)
            if op == "-":
                return z3.Not(z3_and([z3.BVSubNoOverflow(a, b), z3.BVSubNoUnderflow(a, b, True)], ctx), ctx=ctx)
            if op == "*":
                return z3.Not(z3_and([z3.BVMulNoOverflow(a, b, True), z3.BVMulNoUnderflow(a, b)], ctx), ctx=ctx)
        else:
            if op == "+":
                return z3.Not(z3.BVAddNoOverflow(a, b, False), ctx=ctx)
            if op == "-":
                return z3.Not(z3.BVSubNoUnderflow(a, b, False), ctx=ctx)
            if op == "*":
                return z3.Not(z3.BVMulNoOverflow(a, b, False), ctx=ctx)
        raise UnsupportedConstructError(f"Unknown BV arithmetic op for overflow check: {op!r}")

    def _bv_neg_overflow_cond(self, a: Any, ty: BVType) -> Any:
        ctx = self.ctx
        if ty.signed:
            return a == z3.BitVecVal(-(1 << (ty.bits - 1)), ty.bits, ctx=ctx)
        return a != z3.BitVecVal(0, ty.bits, ctx=ctx)

    def _language_overflow_trap_kind(self, ty: BVType) -> TrapKind | None:
        if self.language in (Language.C, Language.CPP):
            if ty.signed and self.effective_mode is not VerificationMode.WRAPV:
                return TrapKind.SIGNED_OVERFLOW_UB
            return None
        if self.language is Language.RUST:
            if self.effective_mode is VerificationMode.DEBUG:
                return TrapKind.RUST_OVERFLOW_PANIC
            return None
        # Java and Go wrap by specification on raw +, -, *, -x
        return None

    def _lower_bv_shift(
        self,
        op: str,
        lhs: TypedValue,
        rhs: TypedValue,
        *,
        path_cond: Any,
        trapping: bool,
        force_wrapping: bool = False,
    ) -> TypedValue:
        ctx = self.ctx
        assert isinstance(lhs.ty, BVType)
        w = lhs.ty.bits
        lhs_signed = lhs.ty.signed

        # Compute exact neg_cond and ge_w BEFORE narrowing rhs!
        if rhs.literal_int is not None:
            k = rhs.literal_int
            neg_cond = z3.BoolVal(k < 0, ctx=ctx)
            ge_w = z3.BoolVal(k >= w, ctx=ctx)
            rhs_signed = k < 0
            s_w = z3.BitVecVal(k, w, ctx=ctx)
        elif isinstance(rhs.ty, BVType):
            rw = rhs.ty.bits
            rhs_signed = rhs.ty.signed
            neg_cond = rhs.expr < z3.BitVecVal(0, rw, ctx=ctx) if rhs_signed else z3.BoolVal(False, ctx=ctx)
            cw = max(rw, w, 16)
            rhs_wide = _bv_resize(rhs.expr, rw, cw, rhs_signed)
            w_wide = z3.BitVecVal(w, cw, ctx=ctx)
            ge_w = (rhs_wide >= w_wide) if rhs_signed else z3.UGE(rhs_wide, w_wide)
            s_w = _bv_resize(rhs.expr, rw, w, rhs_signed)
        elif isinstance(rhs.ty, (IntType, SafeIntType)):
            rhs_signed = True
            neg_cond = rhs.expr < z3.IntVal(0, ctx=ctx)
            ge_w = rhs.expr >= z3.IntVal(w, ctx=ctx)
            s_w = z3.Int2BV(rhs.expr, w)
        else:
            raise UnsupportedConstructError(f"Unsupported shift count type: {rhs.ty}")

        def _do_shift(amount: Any) -> Any:
            if op == "<<":
                return lhs.expr << amount
            if op == ">>>":
                return z3.LShR(lhs.expr, amount)
            # op == ">>"
            return (lhs.expr >> amount) if lhs_signed else z3.LShR(lhs.expr, amount)

        mask = z3.BitVecVal(w - 1, w, ctx=ctx)

        if force_wrapping or self.language is Language.JAVA:
            return TypedValue(_do_shift(s_w & mask), lhs.ty)

        if self.language is Language.GO:
            if trapping and rhs_signed:
                self._emit_trap(
                    TrapKind.SHIFT_NEGATIVE_PANIC,
                    neg_cond,
                    path_cond,
                    "Go runtime panic: negative shift count.",
                )
            zero_bv = z3.BitVecVal(0, w, ctx=ctx)
            neg_one_bv = z3.BitVecVal(-1, w, ctx=ctx)
            normal_res = _do_shift(s_w)
            if op == ">>" and lhs_signed:
                ov_res = z3.If(lhs.expr < zero_bv, neg_one_bv, zero_bv, ctx=ctx)
            else:
                ov_res = zero_bv
            return TypedValue(z3.If(ge_w, ov_res, normal_res, ctx=ctx), lhs.ty)

        if self.language is Language.RUST:
            if self.effective_mode is VerificationMode.RELEASE:
                return TypedValue(_do_shift(s_w & mask), lhs.ty)
            if trapping:
                conds = [ge_w]
                if rhs_signed:
                    conds.insert(0, neg_cond)
                self._emit_trap(
                    TrapKind.SHIFT_OVERFLOW_PANIC,
                    z3_or(conds, ctx),
                    path_cond,
                    f"Rust debug shift overflow panic (count < 0 or >= {w}).",
                )
            return TypedValue(_do_shift(s_w), lhs.ty)

        if self.language in (Language.C, Language.CPP):
            if trapping:
                conds = [ge_w]
                if rhs_signed:
                    conds.insert(0, neg_cond)
                if op == "<<" and lhs_signed and self.effective_mode is not VerificationMode.WRAPV:
                    zero_bv = z3.BitVecVal(0, w, ctx=ctx)
                    shifted = lhs.expr << s_w
                    # C11 6.5.7p4: signed left shift UB if lhs < 0 or result overflows sign bit
                    conds.extend(
                        [
                            lhs.expr < zero_bv,
                            shifted < zero_bv,
                            (shifted >> s_w) != lhs.expr,
                        ]
                    )
                self._emit_trap(
                    TrapKind.SHIFT_UB,
                    z3_or(conds, ctx),
                    path_cond,
                    f"C/C++ undefined behavior in bit shift (width={w}).",
                )
            return TypedValue(_do_shift(s_w), lhs.ty)

        # Fallback for any other language with BVType: mask
        return TypedValue(_do_shift(s_w & mask), lhs.ty)

    def _to_int32_bv(self, val: TypedValue, *, signed: bool = True) -> TypedValue:
        ctx = self.ctx
        target = BVType(32, signed=signed)
        ty = val.ty
        if isinstance(ty, FPType):
            bv32 = _fp64_to_int32(val.expr, ctx) if ty.bits == 64 else _fp32_to_int32(val.expr, ctx)
            return TypedValue(bv32, target)
        if isinstance(ty, (IntType, SafeIntType)):
            return TypedValue(z3.Int2BV(val.expr, 32), target)
        if isinstance(ty, BVType):
            return TypedValue(_bv_resize(val.expr, ty.bits, 32, ty.signed), target)
        raise UnsupportedConstructError(f"Cannot convert {ty} via ToInt32/ToUint32.")

    def _js_bitwise_op(self, op: str, left: TypedValue, right: TypedValue) -> TypedValue:
        ctx = self.ctx
        is_ushr = op == ">>>"
        lhs32 = self._to_int32_bv(left, signed=not is_ushr)
        rhs32 = self._to_int32_bv(right, signed=False)
        mask31 = z3.BitVecVal(31, 32, ctx=ctx)
        if op == "&":
            res_bv = lhs32.expr & rhs32.expr
        elif op == "|":
            res_bv = lhs32.expr | rhs32.expr
        elif op == "^":
            res_bv = lhs32.expr ^ rhs32.expr
        elif op == "<<":
            res_bv = lhs32.expr << (rhs32.expr & mask31)
        elif op == ">>":
            res_bv = lhs32.expr >> (rhs32.expr & mask31)
        elif op == ">>>":
            res_bv = z3.LShR(lhs32.expr, rhs32.expr & mask31)
        else:
            raise UnsupportedConstructError(f"Unsupported JS bitwise op: {op!r}")

        res_signed = not is_ushr
        if isinstance(left.ty, FPType) or isinstance(right.ty, FPType):
            fbits: Literal[32, 64] = (
                left.ty.bits if isinstance(left.ty, FPType) else (right.ty.bits if isinstance(right.ty, FPType) else 64)
            )
            fps = _fp_sort(fbits, ctx)
            rne = z3.RNE(ctx=ctx)
            fp_res = (
                z3.fpSignedToFP(rne, res_bv, fps, ctx=ctx)
                if res_signed
                else z3.fpUnsignedToFP(rne, res_bv, fps, ctx=ctx)
            )
            return TypedValue(fp_res, FPType(fbits))
        if isinstance(left.ty, SafeIntType) or isinstance(right.ty, SafeIntType):
            si_ty = left.ty if isinstance(left.ty, SafeIntType) else right.ty
            assert isinstance(si_ty, SafeIntType)
            return TypedValue(z3.BV2Int(res_bv, is_signed=res_signed), si_ty)
        return TypedValue(res_bv, BVType(32, signed=res_signed))

    # -- Expression lowering ------------------------------------------------

    def lower_expr(
        self,
        expr: Expr,
        env: dict[str, TypedValue],
        *,
        path_cond: Any,
        trapping: bool,
        expected_type: ConcreteIRType | None = None,
    ) -> TypedValue:
        ctx = self.ctx

        if isinstance(expr, UnsupportedExpr):
            raise UnsupportedConstructError(expr.reason, line=expr.line)

        if isinstance(expr, IntLit):
            if expr.ty is not None:
                resolved = resolve_ir_type(expr.ty, self.platform, self.effective_mode)
                coerced = self._coerce_value(
                    TypedValue(z3.IntVal(expr.value, ctx=ctx), IntType(), literal_int=expr.value),
                    resolved,
                    path_cond=path_cond,
                    trapping=trapping,
                )
                return TypedValue(
                    expr=coerced.expr,
                    ty=coerced.ty,
                    literal_int=expr.value if isinstance(coerced.ty, IntType) else None,
                )
            return TypedValue(z3.IntVal(expr.value, ctx=ctx), IntType(), literal_int=expr.value)

        if isinstance(expr, FloatLit):
            bits = expr.bits if expr.bits is not None else self._default_fp_bits()
            return TypedValue(_fp_const(expr.value, bits, ctx), FPType(bits))

        if isinstance(expr, NaNLit):
            return TypedValue(z3.fpNaN(_fp_sort(expr.bits, ctx)), FPType(expr.bits))

        if isinstance(expr, InfLit):
            fps = _fp_sort(expr.bits, ctx)
            val = z3.fpPlusInfinity(fps) if expr.positive else z3.fpMinusInfinity(fps)
            return TypedValue(val, FPType(expr.bits))

        if isinstance(expr, NegZeroLit):
            return TypedValue(z3.fpMinusZero(_fp_sort(expr.bits, ctx)), FPType(expr.bits))

        if isinstance(expr, BoolLit):
            return TypedValue(z3.BoolVal(expr.value, ctx=ctx), BoolType())

        if isinstance(expr, StrLit):
            return self._make_str_value(expr.value)

        if isinstance(expr, Var):
            if expr.name == "None" and "None" not in env and isinstance(expected_type, OptionType):
                inner_ty = expected_type.inner
                if isinstance(inner_ty, PlatformType):
                    raise UnsupportedConstructError("Unresolved PlatformType inside OptionType.")
                inner_dummy = _default_dummy_typed_value(inner_ty, ctx)
                if isinstance(inner_ty, StringType):
                    self._record_str_literal("")
                return TypedValue(
                    OptionZ3Value(
                        is_some=z3.BoolVal(False, ctx=ctx),
                        value=inner_dummy.expr,
                        inner_type=inner_ty,
                        inner_value=inner_dummy,
                    ),
                    expected_type,
                )
            if expr.name not in env:
                raise UnsupportedConstructError(f"Reference to unknown variable {expr.name!r}.")
            return env[expr.name]

        if isinstance(expr, PlatformConstExpr):
            return self._lower_platform_const(expr.kind)

        if isinstance(expr, SizeofExpr):
            return self._lower_sizeof(expr.target_type)

        if isinstance(expr, ArrayLit):
            raise UnsupportedConstructError(
                "Standalone ArrayLit is only supported as an argument to byte/endian helpers."
            )

        if isinstance(expr, UnaryOp):
            return self._lower_unary(expr, env, path_cond=path_cond, trapping=trapping)

        if isinstance(expr, BinaryOp):
            return self._lower_binary(expr, env, path_cond=path_cond, trapping=trapping, expected_type=expected_type)

        if isinstance(expr, TernaryExpr):
            cond = self.lower_expr(expr.condition, env, path_cond=path_cond, trapping=trapping)
            if not isinstance(cond.ty, BoolType):
                raise UnsupportedConstructError(f"Ternary condition must be BoolType, got {cond.ty}.")
            then_path = z3_and([path_cond, cond.expr], ctx)
            else_path = z3_and([path_cond, z3.Not(cond.expr, ctx=ctx)], ctx)
            then_needs_opt = expected_type is None and _needs_option_expected_type(expr.then_expr, env)
            else_needs_opt = expected_type is None and _needs_option_expected_type(expr.else_expr, env)
            if then_needs_opt and not else_needs_opt:
                else_v = self.lower_expr(expr.else_expr, env, path_cond=else_path, trapping=trapping)
                inferred = else_v.ty if isinstance(else_v.ty, OptionType) else None
                then_v = self.lower_expr(
                    expr.then_expr, env, path_cond=then_path, trapping=trapping, expected_type=inferred
                )
            elif else_needs_opt and not then_needs_opt:
                then_v = self.lower_expr(expr.then_expr, env, path_cond=then_path, trapping=trapping)
                inferred = then_v.ty if isinstance(then_v.ty, OptionType) else None
                else_v = self.lower_expr(
                    expr.else_expr, env, path_cond=else_path, trapping=trapping, expected_type=inferred
                )
            else:
                then_v = self.lower_expr(
                    expr.then_expr, env, path_cond=then_path, trapping=trapping, expected_type=expected_type
                )
                else_v = self.lower_expr(
                    expr.else_expr, env, path_cond=else_path, trapping=trapping, expected_type=expected_type
                )
            return self._ite_typed_value(cond.expr, then_v, else_v, path_cond)

        if isinstance(expr, CastExpr):
            target = resolve_ir_type(expr.target_type, self.platform, self.effective_mode)
            inner = self.lower_expr(expr.expr, env, path_cond=path_cond, trapping=trapping, expected_type=target)
            return self._coerce_value(
                inner,
                target,
                path_cond=path_cond,
                trapping=trapping,
                check_truncation=expr.check_truncation,
            )

        if isinstance(expr, CallExpr):
            return self._lower_call(
                expr,
                env,
                path_cond=path_cond,
                trapping=trapping,
                expected_type=expected_type,
            )

        raise UnsupportedConstructError(f"Unsupported expression node: {type(expr).__name__}")

    def _lower_platform_const(self, kind: PlatformConstKind) -> TypedValue:
        ctx = self.ctx
        p = self.platform
        if kind is PlatformConstKind.OS_SEP:
            return self._make_str_value("/" if p.path_style == "posix" else "\\")
        if kind is PlatformConstKind.OS_LINESEP:
            return self._make_str_value("\n" if p.newline == "lf" else "\r\n")
        if kind is PlatformConstKind.ENDIANNESS:
            return self._make_str_value(p.endianness)
        if kind is PlatformConstKind.IS_LITTLE_ENDIAN:
            return TypedValue(z3.BoolVal(p.endianness == "little", ctx=ctx), BoolType())
        if kind is PlatformConstKind.IS_BIG_ENDIAN:
            return TypedValue(z3.BoolVal(p.endianness == "big", ctx=ctx), BoolType())
        if kind is PlatformConstKind.PATH_STYLE:
            return self._make_str_value(p.path_style)
        if kind is PlatformConstKind.NEWLINE:
            return self._make_str_value(p.newline)
        if kind is PlatformConstKind.STRING_UNIT:
            return self._make_str_value(p.string_unit)
        if kind is PlatformConstKind.CASE_SENSITIVE_FS:
            return TypedValue(z3.BoolVal(p.case_sensitive_fs, ctx=ctx), BoolType())
        if kind is PlatformConstKind.RESERVED_DEVICE_NAMES:
            return TypedValue(z3.BoolVal(p.reserved_device_names, ctx=ctx), BoolType())
        raise UnsupportedConstructError(f"Unsupported PlatformConstKind: {kind!r}")

    def _lower_sizeof(self, target_type: IRType) -> TypedValue:
        concrete = resolve_ir_type(target_type, self.platform, self.effective_mode)
        if isinstance(concrete, BVType):
            byte_size = concrete.bits // 8
        elif isinstance(concrete, FPType):
            byte_size = concrete.bits // 8
        elif isinstance(concrete, BoolType):
            byte_size = 1
        else:
            raise UnsupportedConstructError(f"sizeof is not defined for type {concrete}.")
        size_ty = BVType(self.platform.size_bits, signed=False)
        return TypedValue(
            expr=z3.BitVecVal(byte_size, size_ty.bits, ctx=self.ctx),
            ty=size_ty,
        )

    def _lower_unary(
        self,
        expr: UnaryOp,
        env: dict[str, TypedValue],
        *,
        path_cond: Any,
        trapping: bool,
    ) -> TypedValue:
        ctx = self.ctx
        val = self.lower_expr(expr.operand, env, path_cond=path_cond, trapping=trapping)
        op = expr.op

        if op == "!":
            if not isinstance(val.ty, BoolType):
                raise UnsupportedConstructError(f"Logical '!' requires BoolType, got {val.ty}.")
            return TypedValue(z3.Not(val.expr, ctx=ctx), BoolType())

        if op == "+":
            if isinstance(val.ty, (BVType, IntType, SafeIntType, FPType)):
                return self._promote_sub_int(val)
            raise UnsupportedConstructError(f"Unary '+' unsupported on {val.ty}.")

        if op == "-":
            if val.literal_int is not None:
                neg_k = -val.literal_int
                return TypedValue(z3.IntVal(neg_k, ctx=ctx), IntType(), literal_int=neg_k)
            val = self._promote_sub_int(val)
            if isinstance(val.ty, BVType):
                if trapping:
                    trap_kind = self._language_overflow_trap_kind(val.ty)
                    if trap_kind is not None:
                        self._emit_trap(
                            trap_kind,
                            self._bv_neg_overflow_cond(val.expr, val.ty),
                            path_cond,
                            f"Unary negation overflow on BV({val.ty.bits}, signed={val.ty.signed}).",
                        )
                return TypedValue(-val.expr, val.ty)
            if isinstance(val.ty, FPType):
                return TypedValue(z3.fpNeg(val.expr, ctx=ctx), val.ty)
            if isinstance(val.ty, SafeIntType):
                res = -val.expr
                if trapping:
                    self._check_safeint_bounds(res, val.ty, path_cond, "SafeInt precision loss in unary negation.")
                return TypedValue(res, val.ty)
            if isinstance(val.ty, IntType):
                return TypedValue(-val.expr, IntType())
            raise UnsupportedConstructError(f"Unary '-' unsupported on {val.ty}.")

        if op == "~":
            val = self._promote_sub_int(val)
            if isinstance(val.ty, BVType):
                return TypedValue(~val.expr, val.ty)
            if self.language in (Language.JAVASCRIPT, Language.TYPESCRIPT) and isinstance(
                val.ty, (FPType, SafeIntType)
            ):
                bv32 = self._to_int32_bv(val, signed=True)
                inv = ~bv32.expr
                if isinstance(val.ty, FPType):
                    fps = _fp_sort(val.ty.bits, ctx)
                    return TypedValue(z3.fpSignedToFP(z3.RNE(ctx=ctx), inv, fps, ctx=ctx), val.ty)
                return TypedValue(z3.BV2Int(inv, is_signed=True), val.ty)
            if isinstance(val.ty, IntType):
                # Two's complement infinite-width bitwise NOT: ~x == -x - 1
                return TypedValue(-val.expr - z3.IntVal(1, ctx=ctx), IntType())
            raise UnsupportedConstructError(f"Bitwise '~' unsupported on {val.ty}.")

        raise UnsupportedConstructError(f"Unsupported unary operator: {op!r}")

    def _lower_binary(
        self,
        expr: BinaryOp,
        env: dict[str, TypedValue],
        *,
        path_cond: Any,
        trapping: bool,
        expected_type: ConcreteIRType | None = None,
    ) -> TypedValue:
        ctx = self.ctx
        op = expr.op

        # Short-circuit boolean operators MUST guard traps in RHS!
        if op == "&&":
            left = self.lower_expr(expr.left, env, path_cond=path_cond, trapping=trapping)
            if not isinstance(left.ty, BoolType):
                raise UnsupportedConstructError(f"Logical '&&' requires BoolType LHS, got {left.ty}.")
            rhs_path = z3_and([path_cond, left.expr], ctx)
            right = self.lower_expr(expr.right, env, path_cond=rhs_path, trapping=trapping)
            if not isinstance(right.ty, BoolType):
                raise UnsupportedConstructError(f"Logical '&&' requires BoolType RHS, got {right.ty}.")
            return TypedValue(z3_and([left.expr, right.expr], ctx), BoolType())

        if op == "||":
            left = self.lower_expr(expr.left, env, path_cond=path_cond, trapping=trapping)
            if not isinstance(left.ty, BoolType):
                raise UnsupportedConstructError(f"Logical '||' requires BoolType LHS, got {left.ty}.")
            rhs_path = z3_and([path_cond, z3.Not(left.expr, ctx=ctx)], ctx)
            right = self.lower_expr(expr.right, env, path_cond=rhs_path, trapping=trapping)
            if not isinstance(right.ty, BoolType):
                raise UnsupportedConstructError(f"Logical '||' requires BoolType RHS, got {right.ty}.")
            return TypedValue(z3_or([left.expr, right.expr], ctx), BoolType())

        if op == "==>":
            left = self.lower_expr(expr.left, env, path_cond=path_cond, trapping=trapping)
            if not isinstance(left.ty, BoolType):
                raise UnsupportedConstructError(f"Implication '==>' requires BoolType LHS, got {left.ty}.")
            rhs_path = z3_and([path_cond, left.expr], ctx)
            right = self.lower_expr(expr.right, env, path_cond=rhs_path, trapping=trapping)
            if not isinstance(right.ty, BoolType):
                raise UnsupportedConstructError(f"Implication '==>' requires BoolType RHS, got {right.ty}.")
            return TypedValue(z3.Implies(left.expr, right.expr, ctx=ctx), BoolType())

        # Equality with untyped Option None / Some(None): infer OptionType from sibling operand
        if op in ("==", "!=", "===", "!=="):
            left_needs_opt = _needs_option_expected_type(expr.left, env)
            right_needs_opt = _needs_option_expected_type(expr.right, env)
            if left_needs_opt and not right_needs_opt:
                right = self.lower_expr(expr.right, env, path_cond=path_cond, trapping=trapping)
                inferred = right.ty if isinstance(right.ty, OptionType) else None
                left = self.lower_expr(expr.left, env, path_cond=path_cond, trapping=trapping, expected_type=inferred)
                return self._lower_comparison(op, left, right, path_cond=path_cond, trapping=trapping)
            if right_needs_opt and not left_needs_opt:
                left = self.lower_expr(expr.left, env, path_cond=path_cond, trapping=trapping)
                inferred = left.ty if isinstance(left.ty, OptionType) else None
                right = self.lower_expr(expr.right, env, path_cond=path_cond, trapping=trapping, expected_type=inferred)
                return self._lower_comparison(op, left, right, path_cond=path_cond, trapping=trapping)

        left = self.lower_expr(expr.left, env, path_cond=path_cond, trapping=trapping)
        right = self.lower_expr(expr.right, env, path_cond=path_cond, trapping=trapping)

        # String concatenation
        if op == "+" and isinstance(left.ty, StringType) and isinstance(right.ty, StringType):
            concat_expr = z3.Concat(left.expr, right.expr)
            lit_str = (
                left.literal_str + right.literal_str
                if left.literal_str is not None and right.literal_str is not None
                else None
            )
            self._str_concat_relations.append((concat_expr, left.expr, right.expr))
            units_expr: Any | None = None
            if lit_str is not None:
                units_expr = z3.IntVal(self._record_str_literal(lit_str), ctx=ctx)
            return TypedValue(concat_expr, StringType(), literal_str=lit_str, str_units_expr=units_expr)

        # Comparisons
        if op in ("==", "!=", "===", "!==", "<", "<=", ">", ">="):
            return self._lower_comparison(op, left, right, path_cond=path_cond, trapping=trapping)

        # Shifts (handle before general harmonization so RHS width/sign is preserved!)
        if op in ("<<", ">>", ">>>"):
            if left.literal_int is not None:
                lit_k = left.literal_int
                if isinstance(expected_type, BVType) and expected_type.min_value <= lit_k <= expected_type.max_value:
                    left = self._coerce_value(left, expected_type, path_cond=path_cond, trapping=False)
                elif self.language in (
                    Language.JAVA,
                    Language.C,
                    Language.CPP,
                    Language.GO,
                    Language.RUST,
                ) and isinstance(right.ty, BVType):
                    i32 = BVType(32, signed=True)
                    i64 = BVType(64, signed=True)
                    target_bv: BVType | None = None
                    if i32.min_value <= lit_k <= i32.max_value:
                        target_bv = i32
                    elif i64.min_value <= lit_k <= i64.max_value:
                        target_bv = i64
                    elif right.ty.min_value <= lit_k <= right.ty.max_value:
                        target_bv = right.ty
                    if target_bv is not None:
                        left = self._coerce_value(left, target_bv, path_cond=path_cond, trapping=False)
            if isinstance(left.ty, BVType):
                lhs_p = self._promote_sub_int(left)
                rhs_p = self._promote_sub_int(right) if isinstance(right.ty, BVType) else right
                return self._lower_bv_shift(op, lhs_p, rhs_p, path_cond=path_cond, trapping=trapping)
            if self.language in (Language.JAVASCRIPT, Language.TYPESCRIPT) and (
                isinstance(left.ty, (FPType, SafeIntType)) or isinstance(right.ty, (FPType, SafeIntType))
            ):
                return self._js_bitwise_op(op, left, right)
            if isinstance(left.ty, IntType):
                return self._lower_int_shift(op, left, right, path_cond=path_cond, trapping=trapping)
            raise UnsupportedConstructError(f"Unsupported shift {op!r} on {left.ty} and {right.ty}.")

        # JS/TS bitwise &, |, ^ on FPType/SafeIntType
        if op in ("&", "|", "^") and self.language in (Language.JAVASCRIPT, Language.TYPESCRIPT):
            if isinstance(left.ty, (FPType, SafeIntType)) or isinstance(right.ty, (FPType, SafeIntType)):
                return self._js_bitwise_op(op, left, right)

        # C/C++/Java integer promotion before arithmetic & BV bitwise
        left = self._promote_sub_int(left)
        right = self._promote_sub_int(right)

        # Harmonize operand types for arithmetic & BV bitwise
        left, right = self._harmonize_pair(left, right, path_cond=path_cond, trapping=trapping)
        ty = left.ty

        # Bitwise on BVType
        if op in ("&", "|", "^"):
            if not isinstance(ty, BVType):
                raise UnsupportedConstructError(f"Bitwise {op!r} unsupported on {ty}.")
            if op == "&":
                return TypedValue(left.expr & right.expr, ty)
            if op == "|":
                return TypedValue(left.expr | right.expr, ty)
            return TypedValue(left.expr ^ right.expr, ty)

        # Arithmetic on BVType
        if isinstance(ty, BVType):
            return self._lower_bv_arith(op, left, right, path_cond=path_cond, trapping=trapping)

        # Arithmetic on FPType
        if isinstance(ty, FPType):
            return self._lower_fp_arith(op, left, right)

        # Arithmetic on SafeIntType
        if isinstance(ty, SafeIntType):
            return self._lower_safeint_arith(op, left, right, path_cond=path_cond, trapping=trapping)

        # Arithmetic on IntType
        if isinstance(ty, IntType):
            return self._lower_int_arith(op, left, right, path_cond=path_cond, trapping=trapping)

        raise UnsupportedConstructError(f"Unsupported binary op {op!r} on type {ty}.")

    def _lower_comparison(
        self,
        op: str,
        left: TypedValue,
        right: TypedValue,
        *,
        path_cond: Any,
        trapping: bool,
    ) -> TypedValue:
        ctx = self.ctx

        # Option equality
        if isinstance(left.ty, OptionType) and isinstance(right.ty, OptionType):
            if op not in ("==", "!=", "===", "!=="):
                raise UnsupportedConstructError(f"Ordered comparison {op!r} unsupported on OptionType.")
            l_opt: OptionZ3Value = left.expr
            r_opt: OptionZ3Value = right.expr
            inner_eq = self._lower_comparison(
                "==",
                l_opt.as_typed_value(),
                r_opt.as_typed_value(),
                path_cond=path_cond,
                trapping=False,
            ).expr
            both_none = z3_and([z3.Not(l_opt.is_some, ctx=ctx), z3.Not(r_opt.is_some, ctx=ctx)], ctx)
            both_some = z3_and([l_opt.is_some, r_opt.is_some, inner_eq], ctx)
            eq = z3_or([both_none, both_some], ctx)
            return TypedValue(eq if op in ("==", "===") else z3.Not(eq, ctx=ctx), BoolType())

        # Bool / String equality
        if isinstance(left.ty, BoolType) and isinstance(right.ty, BoolType):
            if op in ("==", "==="):
                return TypedValue(left.expr == right.expr, BoolType())
            if op in ("!=", "!=="):
                return TypedValue(left.expr != right.expr, BoolType())
            raise UnsupportedConstructError(f"Ordered comparison {op!r} unsupported on BoolType.")

        if isinstance(left.ty, StringType) and isinstance(right.ty, StringType):
            if op in ("==", "==="):
                return TypedValue(left.expr == right.expr, BoolType())
            if op in ("!=", "!=="):
                return TypedValue(left.expr != right.expr, BoolType())
            raise UnsupportedConstructError(f"Ordered comparison {op!r} unsupported on StringType.")

        left = self._promote_sub_int(left)
        right = self._promote_sub_int(right)
        left, right = self._harmonize_pair(left, right, path_cond=path_cond, trapping=trapping, for_comparison=True)
        ty = left.ty

        if isinstance(ty, FPType):
            if op in ("==", "==="):
                return TypedValue(z3.fpEQ(left.expr, right.expr, ctx=ctx), BoolType())
            if op in ("!=", "!=="):
                return TypedValue(z3.Not(z3.fpEQ(left.expr, right.expr, ctx=ctx), ctx=ctx), BoolType())
            if op == "<":
                return TypedValue(z3.fpLT(left.expr, right.expr, ctx=ctx), BoolType())
            if op == "<=":
                return TypedValue(z3.fpLEQ(left.expr, right.expr, ctx=ctx), BoolType())
            if op == ">":
                return TypedValue(z3.fpGT(left.expr, right.expr, ctx=ctx), BoolType())
            if op == ">=":
                return TypedValue(z3.fpGEQ(left.expr, right.expr, ctx=ctx), BoolType())

        if isinstance(ty, BVType):
            if op in ("==", "==="):
                return TypedValue(left.expr == right.expr, BoolType())
            if op in ("!=", "!=="):
                return TypedValue(left.expr != right.expr, BoolType())
            if ty.signed:
                if op == "<":
                    return TypedValue(left.expr < right.expr, BoolType())
                if op == "<=":
                    return TypedValue(left.expr <= right.expr, BoolType())
                if op == ">":
                    return TypedValue(left.expr > right.expr, BoolType())
                if op == ">=":
                    return TypedValue(left.expr >= right.expr, BoolType())
            else:
                if op == "<":
                    return TypedValue(z3.ULT(left.expr, right.expr), BoolType())
                if op == "<=":
                    return TypedValue(z3.ULE(left.expr, right.expr), BoolType())
                if op == ">":
                    return TypedValue(z3.UGT(left.expr, right.expr), BoolType())
                if op == ">=":
                    return TypedValue(z3.UGE(left.expr, right.expr), BoolType())

        if isinstance(ty, (IntType, SafeIntType)):
            if op in ("==", "==="):
                return TypedValue(left.expr == right.expr, BoolType())
            if op in ("!=", "!=="):
                return TypedValue(left.expr != right.expr, BoolType())
            if op == "<":
                return TypedValue(left.expr < right.expr, BoolType())
            if op == "<=":
                return TypedValue(left.expr <= right.expr, BoolType())
            if op == ">":
                return TypedValue(left.expr > right.expr, BoolType())
            if op == ">=":
                return TypedValue(left.expr >= right.expr, BoolType())

        raise UnsupportedConstructError(f"Unsupported comparison {op!r} on {ty}.")

    def _lower_bv_arith(
        self,
        op: str,
        left: TypedValue,
        right: TypedValue,
        *,
        path_cond: Any,
        trapping: bool,
    ) -> TypedValue:
        ctx = self.ctx
        assert isinstance(left.ty, BVType)
        ty = left.ty
        a, b = left.expr, right.expr

        if op in ("+", "-", "*"):
            if trapping:
                trap_kind = self._language_overflow_trap_kind(ty)
                if trap_kind is not None:
                    ov_cond = self._bv_arith_overflow_cond(op, a, b, ty)
                    self._emit_trap(
                        trap_kind,
                        ov_cond,
                        path_cond,
                        f"Integer overflow in '{op}' on BV({ty.bits}, signed={ty.signed}).",
                    )
            if op == "+":
                return TypedValue(a + b, ty)
            if op == "-":
                return TypedValue(a - b, ty)
            return TypedValue(a * b, ty)

        if op in ("/", "//", "%"):
            zero = z3.BitVecVal(0, ty.bits, ctx=ctx)
            if trapping:
                self._emit_trap(
                    TrapKind.DIV_BY_ZERO,
                    b == zero,
                    path_cond,
                    f"Division/remainder by zero in '{op}'.",
                )
                # MIN / -1 and MIN % -1 trap in C/C++ (strict_ub AND wrapv) AND Rust (debug AND release)!
                if ty.signed and self.language in (Language.C, Language.CPP, Language.RUST):
                    self._emit_trap(
                        TrapKind.INT_MIN_DIV_NEG1,
                        z3.Not(z3.BVSDivNoOverflow(a, b), ctx=ctx),
                        path_cond,
                        f"Signed INT_MIN {op} -1 overflow trap.",
                    )
            if op in ("/", "//"):
                return TypedValue((a / b) if ty.signed else z3.UDiv(a, b), ty)
            # CRITICAL: Z3 signed remainder is SRem (truncating), NOT `a % b` (SMod)!
            return TypedValue(z3.SRem(a, b) if ty.signed else z3.URem(a, b), ty)

        raise UnsupportedConstructError(f"Unsupported BV operator: {op!r}")

    def _lower_fp_arith(self, op: str, left: TypedValue, right: TypedValue) -> TypedValue:
        ctx = self.ctx
        assert isinstance(left.ty, FPType)
        rne = z3.RNE(ctx=ctx)
        if op == "+":
            return TypedValue(z3.fpAdd(rne, left.expr, right.expr, ctx=ctx), left.ty)
        if op == "-":
            return TypedValue(z3.fpSub(rne, left.expr, right.expr, ctx=ctx), left.ty)
        if op == "*":
            return TypedValue(z3.fpMul(rne, left.expr, right.expr, ctx=ctx), left.ty)
        if op == "/":
            # IEEE-754 division by zero produces +/-Inf or NaN (no trap!)
            return TypedValue(z3.fpDiv(rne, left.expr, right.expr, ctx=ctx), left.ty)
        if op == "%":
            fps = _fp_sort(left.ty.bits, ctx)
            r = z3.fpRem(left.expr, right.expr, ctx=ctx)
            ay = z3.fpAbs(right.expr, ctx=ctx)
            zero_pos = z3.fpPlusZero(fps)
            ref_neg = (
                z3.fpIsNegative(right.expr, ctx=ctx)
                if self.language is Language.PYTHON
                else z3.fpIsNegative(left.expr, ctx=ctx)
            )
            zero_signed = z3.If(ref_neg, z3.fpMinusZero(fps), zero_pos, ctx=ctx)
            adj_add = z3_and([z3.Not(ref_neg, ctx=ctx), z3.fpLT(r, zero_pos, ctx=ctx)], ctx)
            adj_sub = z3_and([ref_neg, z3.fpGT(r, zero_pos, ctx=ctx)], ctx)
            res = z3.If(
                z3.fpIsZero(r, ctx=ctx),
                zero_signed,
                z3.If(
                    adj_add,
                    z3.fpAdd(rne, r, ay, ctx=ctx),
                    z3.If(adj_sub, z3.fpSub(rne, r, ay, ctx=ctx), r, ctx=ctx),
                    ctx=ctx,
                ),
                ctx=ctx,
            )
            return TypedValue(res, left.ty)
        raise UnsupportedConstructError(f"Unsupported FP operator: {op!r}")

    def _lower_safeint_arith(
        self,
        op: str,
        left: TypedValue,
        right: TypedValue,
        *,
        path_cond: Any,
        trapping: bool,
    ) -> TypedValue:
        ctx = self.ctx
        assert isinstance(left.ty, SafeIntType)
        ty = left.ty
        a, b = left.expr, right.expr

        if op == "+":
            res = a + b
        elif op == "-":
            res = a - b
        elif op == "*":
            res = a * b
        elif op in ("/", "//", "%"):
            if trapping:
                self._emit_trap(
                    TrapKind.DIV_BY_ZERO,
                    b == z3.IntVal(0, ctx=ctx),
                    path_cond,
                    f"Division/remainder by zero in SafeInt '{op}'.",
                )
            if op == "//" or self.language is Language.PYTHON:
                q, r = int_floor_divmod(a, b, ctx)
            else:
                q, r = int_trunc_divmod(a, b, ctx)
            res = q if op in ("/", "//") else r
        else:
            raise UnsupportedConstructError(f"Unsupported SafeInt operator: {op!r}")

        if trapping:
            self._check_safeint_bounds(res, ty, path_cond, f"JS SafeInt precision loss in '{op}'.")
        return TypedValue(res, ty)

    def _lower_int_arith(
        self,
        op: str,
        left: TypedValue,
        right: TypedValue,
        *,
        path_cond: Any,
        trapping: bool,
    ) -> TypedValue:
        ctx = self.ctx
        a, b = left.expr, right.expr

        # Constant folding preserves literal_int for clean contract expressions
        if left.literal_int is not None and right.literal_int is not None and op in ("+", "-", "*"):
            la, lb = left.literal_int, right.literal_int
            val = la + lb if op == "+" else (la - lb if op == "-" else la * lb)
            return TypedValue(z3.IntVal(val, ctx=ctx), IntType(), literal_int=val)

        if op == "+":
            return TypedValue(a + b, IntType())
        if op == "-":
            return TypedValue(a - b, IntType())
        if op == "*":
            return TypedValue(a * b, IntType())
        if op in ("/", "//", "%"):
            if trapping:
                self._emit_trap(
                    TrapKind.DIV_BY_ZERO,
                    b == z3.IntVal(0, ctx=ctx),
                    path_cond,
                    f"Division/remainder by zero in Int '{op}'.",
                )
            if op == "//" or self.language is Language.PYTHON:
                q, r = int_floor_divmod(a, b, ctx)
            else:
                q, r = int_trunc_divmod(a, b, ctx)
            return TypedValue(q if op in ("/", "//") else r, IntType())
        raise UnsupportedConstructError(f"Unsupported Int operator: {op!r}")

    def _lower_int_shift(
        self,
        op: str,
        left: TypedValue,
        right: TypedValue,
        *,
        path_cond: Any,
        trapping: bool,
    ) -> TypedValue:
        ctx = self.ctx
        if op == ">>>":
            raise UnsupportedConstructError("Unsigned right shift '>>>' unsupported on unbounded IntType.")
        if right.literal_int is None:
            raise UnsupportedConstructError("Symbolic bit shift on unbounded IntType is unsupported.")
        k = right.literal_int
        if k < 0:
            if self.language in (Language.JAVASCRIPT, Language.TYPESCRIPT):
                pos_k = -k
                if pos_k > 256:
                    raise UnsupportedConstructError(f"Bit shift amount {k} exceeds bound (256) on unbounded IntType.")
                factor = z3.IntVal(1 << pos_k, ctx=ctx)
                if op == "<<":
                    # ECMA-262 BigInt: x << (-k) === floor(x / 2^k)
                    q, _ = int_floor_divmod(left.expr, factor, ctx)
                    return TypedValue(q, IntType())
                # ECMA-262 BigInt: x >> (-k) === x * 2^k
                return TypedValue(left.expr * factor, IntType())
            if trapping:
                self._emit_trap(
                    TrapKind.SHIFT_NEGATIVE_PANIC,
                    z3.BoolVal(True, ctx=ctx),
                    path_cond,
                    f"Negative shift count ({k}) on integer.",
                )
            return TypedValue(z3.IntVal(0, ctx=ctx), IntType())
        if k > 256:
            raise UnsupportedConstructError(f"Bit shift amount {k} exceeds bound (256) on unbounded IntType.")
        factor = z3.IntVal(1 << k, ctx=ctx)
        if op == "<<":
            return TypedValue(left.expr * factor, IntType())
        q, _ = int_floor_divmod(left.expr, factor, ctx)
        return TypedValue(q, IntType())

    # -- Builtin & method calls ---------------------------------------------

    def _extract_byte_args(
        self,
        raw_args: tuple[Expr, ...],
        expected_len: int | None,
        env: dict[str, TypedValue],
        *,
        path_cond: Any,
        trapping: bool,
    ) -> list[Any]:
        ctx = self.ctx
        if len(raw_args) == 1 and isinstance(raw_args[0], ArrayLit):
            exprs = raw_args[0].elements
        else:
            exprs = raw_args
        if expected_len is not None and len(exprs) != expected_len:
            raise UnsupportedConstructError(f"Expected {expected_len} byte arguments, got {len(exprs)}.")
        if len(exprs) not in (2, 4, 8):
            raise UnsupportedConstructError(f"Unsupported byte count {len(exprs)} for endian helper.")
        bytes_bv: list[Any] = []
        for elem in exprs:
            val = self.lower_expr(elem, env, path_cond=path_cond, trapping=trapping)
            if val.literal_int is not None:
                bytes_bv.append(z3.BitVecVal(val.literal_int & 0xFF, 8, ctx=ctx))
            elif isinstance(val.ty, BVType):
                bytes_bv.append(val.expr if val.ty.bits == 8 else z3.Extract(7, 0, val.expr))
            elif isinstance(val.ty, (IntType, SafeIntType)):
                bytes_bv.append(z3.Int2BV(val.expr, 8))
            else:
                raise UnsupportedConstructError(f"Byte helper argument must be integral, got {val.ty}.")
        return bytes_bv

    def _lower_call(
        self,
        expr: CallExpr,
        env: dict[str, TypedValue],
        *,
        path_cond: Any,
        trapping: bool,
        expected_type: ConcreteIRType | None = None,
    ) -> TypedValue:
        ctx = self.ctx
        raw_name = expr.name.strip()

        # Combine receiver with args for uniform dispatch when receiver is present
        all_arg_exprs: tuple[Expr, ...] = (expr.receiver, *expr.args) if expr.receiver is not None else expr.args

        # Endianness byte-pack helpers (must inspect raw ArrayLit before lowering args!)
        endian_res = self._try_lower_endian_pack(raw_name, all_arg_exprs, env, path_cond=path_cond, trapping=trapping)
        if endian_res is not None:
            return endian_res

        # Option constructors: Some(v) / None()
        short = raw_name.split("::")[-1].split(".")[-1]
        if short == "Some" and len(all_arg_exprs) == 1:
            inner_expected = expected_type.inner if isinstance(expected_type, OptionType) else None
            if isinstance(inner_expected, PlatformType):
                inner_expected = resolve_ir_type(inner_expected, self.platform, self.effective_mode)
            inner_v = self.lower_expr(
                all_arg_exprs[0],
                env,
                path_cond=path_cond,
                trapping=trapping,
                expected_type=inner_expected,
            )
            if inner_expected is not None and inner_v.ty != inner_expected:
                inner_v = self._coerce_value(inner_v, inner_expected, path_cond=path_cond, trapping=trapping)
            return TypedValue(
                OptionZ3Value(
                    is_some=z3.BoolVal(True, ctx=ctx),
                    value=inner_v.expr,
                    inner_type=inner_v.ty,
                    inner_value=inner_v,
                ),
                OptionType(inner_v.ty),
            )
        if short == "None" and len(all_arg_exprs) == 0:
            if not isinstance(expected_type, OptionType):
                raise UnsupportedConstructError("Option None requires an explicit OptionType context.")
            inner_ty = resolve_ir_type(expected_type.inner, self.platform, self.effective_mode)
            inner_dummy = _default_dummy_typed_value(inner_ty, ctx)
            if isinstance(inner_ty, StringType):
                self._record_str_literal("")
            return TypedValue(
                OptionZ3Value(
                    is_some=z3.BoolVal(False, ctx=ctx),
                    value=inner_dummy.expr,
                    inner_type=inner_ty,
                    inner_value=inner_dummy,
                ),
                OptionType(inner_ty),
            )

        # Lower all arguments (propagating OptionType context for unwrap_or / Object.is)
        if short == "unwrap_or" and len(all_arg_exprs) == 2:
            opt_arg = self.lower_expr(all_arg_exprs[0], env, path_cond=path_cond, trapping=trapping)
            default_expected: ConcreteIRType | None = None
            if isinstance(opt_arg.ty, OptionType):
                default_expected = resolve_ir_type(opt_arg.ty.inner, self.platform, self.effective_mode)
            default_arg = self.lower_expr(
                all_arg_exprs[1],
                env,
                path_cond=path_cond,
                trapping=trapping,
                expected_type=default_expected,
            )
            args = [opt_arg, default_arg]
        elif short in ("is", "object_is", "Object_is") and len(all_arg_exprs) == 2:
            a0_needs = _needs_option_expected_type(all_arg_exprs[0], env)
            a1_needs = _needs_option_expected_type(all_arg_exprs[1], env)
            if a0_needs and not a1_needs:
                v1 = self.lower_expr(all_arg_exprs[1], env, path_cond=path_cond, trapping=trapping)
                v0 = self.lower_expr(
                    all_arg_exprs[0],
                    env,
                    path_cond=path_cond,
                    trapping=trapping,
                    expected_type=v1.ty if isinstance(v1.ty, OptionType) else None,
                )
                args = [v0, v1]
            elif a1_needs and not a0_needs:
                v0 = self.lower_expr(all_arg_exprs[0], env, path_cond=path_cond, trapping=trapping)
                v1 = self.lower_expr(
                    all_arg_exprs[1],
                    env,
                    path_cond=path_cond,
                    trapping=trapping,
                    expected_type=v0.ty if isinstance(v0.ty, OptionType) else None,
                )
                args = [v0, v1]
            else:
                args = [self.lower_expr(a, env, path_cond=path_cond, trapping=trapping) for a in all_arg_exprs]
        else:
            args = [self.lower_expr(a, env, path_cond=path_cond, trapping=trapping) for a in all_arg_exprs]

        # Platform helpers
        plat_res = self._try_lower_platform_call(short, args)
        if plat_res is not None:
            return plat_res

        # Byte-swap / network byte-order helpers
        bswap_res = self._try_lower_byteswap_call(short, args, path_cond=path_cond)
        if bswap_res is not None:
            return bswap_res

        # Option methods: unwrap_or, unwrap, is_some, is_none
        opt_res = self._try_lower_option_call(short, args, path_cond=path_cond, trapping=trapping)
        if opt_res is not None:
            return opt_res

        # Rust wrapping_*, saturating_*, checked_*
        rust_res = self._try_lower_rust_arith_call(short, args, path_cond=path_cond, trapping=trapping)
        if rust_res is not None:
            return rust_res

        # Java Math.*Exact & floorDiv/floorMod
        java_res = self._try_lower_java_math_call(short, args, path_cond=path_cond, trapping=trapping)
        if java_res is not None:
            return java_res

        # FP / JS / general math & string helpers
        math_res = self._try_lower_math_fp_str_call(short, args, path_cond=path_cond, trapping=trapping)
        if math_res is not None:
            return math_res

        raise UnsupportedConstructError(f"Unsupported call: {raw_name!r}")

    def _try_lower_endian_pack(
        self,
        raw_name: str,
        raw_args: tuple[Expr, ...],
        env: dict[str, TypedValue],
        *,
        path_cond: Any,
        trapping: bool,
    ) -> TypedValue | None:
        # Normalized map: (endian_mode, expected_bytes, signed)
        # endian_mode in {"little", "big", "host"}
        explicit_map: dict[str, tuple[str, int, bool]] = {
            "le_u16": ("little", 2, False),
            "le_i16": ("little", 2, True),
            "le_u32": ("little", 4, False),
            "le_i32": ("little", 4, True),
            "le_u64": ("little", 8, False),
            "le_i64": ("little", 8, True),
            "be_u16": ("big", 2, False),
            "be_i16": ("big", 2, True),
            "be_u32": ("big", 4, False),
            "be_i32": ("big", 4, True),
            "be_u64": ("big", 8, False),
            "be_i64": ("big", 8, True),
            "host_u16": ("host", 2, False),
            "host_i16": ("host", 2, True),
            "host_u32": ("host", 4, False),
            "host_i32": ("host", 4, True),
            "host_u64": ("host", 8, False),
            "host_i64": ("host", 8, True),
            "binary.LittleEndian.Uint16": ("little", 2, False),
            "binary.LittleEndian.Uint32": ("little", 4, False),
            "binary.LittleEndian.Uint64": ("little", 8, False),
            "binary.BigEndian.Uint16": ("big", 2, False),
            "binary.BigEndian.Uint32": ("big", 4, False),
            "binary.BigEndian.Uint64": ("big", 8, False),
            "LittleEndian.Uint16": ("little", 2, False),
            "LittleEndian.Uint32": ("little", 4, False),
            "LittleEndian.Uint64": ("little", 8, False),
            "BigEndian.Uint16": ("big", 2, False),
            "BigEndian.Uint32": ("big", 4, False),
            "BigEndian.Uint64": ("big", 8, False),
        }
        spec = explicit_map.get(raw_name)
        if spec is None:
            # Check from_le_bytes / from_be_bytes / from_ne_bytes (optionally prefixed e.g. u32::from_ne_bytes)
            prefix = ""
            short = raw_name
            if "::" in raw_name:
                prefix, short = raw_name.rsplit("::", 1)
            elif "." in raw_name:
                prefix, short = raw_name.rsplit(".", 1)
            if short not in ("from_le_bytes", "from_be_bytes", "from_ne_bytes"):
                return None
            endian_mode = "little" if short == "from_le_bytes" else ("big" if short == "from_be_bytes" else "host")
            prefix_map: dict[str, tuple[int, bool]] = {
                "u16": (2, False),
                "i16": (2, True),
                "u32": (4, False),
                "i32": (4, True),
                "u64": (8, False),
                "i64": (8, True),
            }
            if prefix in prefix_map:
                exp_bytes, signed = prefix_map[prefix]
                spec = (endian_mode, exp_bytes, signed)
            else:
                bytes_bv = self._extract_byte_args(raw_args, None, env, path_cond=path_cond, trapping=trapping)
                use_le = (endian_mode == "little") or (endian_mode == "host" and self.platform.endianness == "little")
                ordered = list(reversed(bytes_bv)) if use_le else bytes_bv
                return TypedValue(z3.Concat(*ordered), BVType(len(bytes_bv) * 8, signed=False))

        endian_mode, exp_bytes, signed = spec
        bytes_bv = self._extract_byte_args(raw_args, exp_bytes, env, path_cond=path_cond, trapping=trapping)
        use_le = (endian_mode == "little") or (endian_mode == "host" and self.platform.endianness == "little")
        ordered = list(reversed(bytes_bv)) if use_le else bytes_bv
        return TypedValue(z3.Concat(*ordered), BVType(exp_bytes * 8, signed=signed))

    def _try_lower_byteswap_call(self, short: str, args: list[TypedValue], *, path_cond: Any) -> TypedValue | None:
        if len(args) != 1:
            return None
        val = args[0]

        fixed_swap: dict[str, int] = {
            "byte_swap16": 16,
            "__builtin_bswap16": 16,
            "byte_swap32": 32,
            "__builtin_bswap32": 32,
            "byte_swap64": 64,
            "__builtin_bswap64": 64,
        }
        if short in fixed_swap:
            w = fixed_swap[short]
            bv = self._coerce_value(val, BVType(w, signed=False), path_cond=path_cond, trapping=False)
            return TypedValue(_byte_swap_bv(bv.expr, w), bv.ty)

        if short == "swap_bytes":
            if not isinstance(val.ty, BVType) or val.ty.bits not in (16, 32, 64, 128):
                raise UnsupportedConstructError(f"swap_bytes requires 16/32/64/128-bit BV, got {val.ty}.")
            return TypedValue(_byte_swap_bv(val.expr, val.ty.bits), val.ty)

        net_swap: dict[str, int] = {"htons": 16, "ntohs": 16, "htonl": 32, "ntohl": 32}
        if short in net_swap:
            w = net_swap[short]
            bv = self._coerce_value(val, BVType(w, signed=False), path_cond=path_cond, trapping=False)
            if self.platform.endianness == "big":
                return bv
            return TypedValue(_byte_swap_bv(bv.expr, w), bv.ty)

        if short in ("to_be", "from_be"):
            if not isinstance(val.ty, BVType) or val.ty.bits not in (16, 32, 64, 128):
                raise UnsupportedConstructError(f"{short} requires 16/32/64/128-bit BV, got {val.ty}.")
            if self.platform.endianness == "big":
                return val
            return TypedValue(_byte_swap_bv(val.expr, val.ty.bits), val.ty)

        if short in ("to_le", "from_le"):
            if not isinstance(val.ty, BVType) or val.ty.bits not in (16, 32, 64, 128):
                raise UnsupportedConstructError(f"{short} requires 16/32/64/128-bit BV, got {val.ty}.")
            if self.platform.endianness == "little":
                return val
            return TypedValue(_byte_swap_bv(val.expr, val.ty.bits), val.ty)

        return None

    def _try_lower_platform_call(self, short: str, args: list[TypedValue]) -> TypedValue | None:
        ctx = self.ctx
        p = self.platform

        if short == "platform_path_sep" and len(args) == 0:
            return self._make_str_value("/" if p.path_style == "posix" else "\\")

        if short == "platform_newline" and len(args) == 0:
            return self._make_str_value("\n" if p.newline == "lf" else "\r\n")

        if short == "platform_is_path_sep" and len(args) == 1:
            if not isinstance(args[0].ty, StringType):
                raise UnsupportedConstructError("platform_is_path_sep requires StringType.")
            slash = z3.StringVal("/", ctx=ctx)
            if p.path_style == "posix":
                return TypedValue(args[0].expr == slash, BoolType())
            bslash = z3.StringVal("\\", ctx=ctx)
            return TypedValue(z3_or([args[0].expr == slash, args[0].expr == bslash], ctx), BoolType())

        if short == "platform_contains_path_sep" and len(args) == 1:
            if not isinstance(args[0].ty, StringType):
                raise UnsupportedConstructError("platform_contains_path_sep requires StringType.")
            slash = z3.StringVal("/", ctx=ctx)
            if p.path_style == "posix":
                return TypedValue(z3.Contains(args[0].expr, slash), BoolType())
            bslash = z3.StringVal("\\", ctx=ctx)
            return TypedValue(
                z3_or([z3.Contains(args[0].expr, slash), z3.Contains(args[0].expr, bslash)], ctx),
                BoolType(),
            )

        if short == "platform_is_reserved_name" and len(args) == 1:
            if not isinstance(args[0].ty, StringType):
                raise UnsupportedConstructError("platform_is_reserved_name requires StringType.")
            if not p.reserved_device_names:
                return TypedValue(z3.BoolVal(False, ctx=ctx), BoolType())
            if self._reserved_re is None:
                self._reserved_re = _build_windows_reserved_name_regex(ctx)
            return TypedValue(z3.InRe(args[0].expr, self._reserved_re), BoolType())

        if short == "platform_has_eol_mismatch" and len(args) == 1:
            if not isinstance(args[0].ty, StringType):
                raise UnsupportedConstructError("platform_has_eol_mismatch requires StringType.")
            if p.newline == "lf":
                return TypedValue(z3.Contains(args[0].expr, z3.StringVal("\r\n", ctx=ctx)), BoolType())
            if self._bare_lf_re is None:
                self._bare_lf_re = _build_bare_lf_regex(ctx)
            return TypedValue(z3.InRe(args[0].expr, self._bare_lf_re), BoolType())

        if short == "platform_str_units" and len(args) == 1:
            if not isinstance(args[0].ty, StringType):
                raise UnsupportedConstructError("platform_str_units requires StringType.")
            return TypedValue(self._str_units_of(args[0]), IntType())

        return None

    def _try_lower_option_call(
        self,
        short: str,
        args: list[TypedValue],
        *,
        path_cond: Any,
        trapping: bool,
    ) -> TypedValue | None:
        ctx = self.ctx
        if short == "is_some" and len(args) == 1 and isinstance(args[0].ty, OptionType):
            opt: OptionZ3Value = args[0].expr
            return TypedValue(opt.is_some, BoolType())
        if short == "is_none" and len(args) == 1 and isinstance(args[0].ty, OptionType):
            opt = args[0].expr
            return TypedValue(z3.Not(opt.is_some, ctx=ctx), BoolType())
        if short == "unwrap" and len(args) == 1 and isinstance(args[0].ty, OptionType):
            opt = args[0].expr
            if trapping:
                self._emit_trap(
                    TrapKind.UNWRAP_NONE,
                    z3.Not(opt.is_some, ctx=ctx),
                    path_cond,
                    "Called unwrap() on None value.",
                )
            return opt.as_typed_value()
        if short == "unwrap_or" and len(args) == 2 and isinstance(args[0].ty, OptionType):
            opt = args[0].expr
            default = self._coerce_value(args[1], opt.inner_type, path_cond=path_cond, trapping=trapping)
            return self._ite_typed_value(opt.is_some, opt.as_typed_value(), default, path_cond)
        return None

    def _try_lower_rust_arith_call(
        self,
        short: str,
        args: list[TypedValue],
        *,
        path_cond: Any,
        trapping: bool,
    ) -> TypedValue | None:
        ctx = self.ctx

        # Unary wrapping / saturating / checked ops
        if short in ("wrapping_neg", "saturating_neg", "checked_neg", "wrapping_abs", "saturating_abs", "checked_abs"):
            if len(args) != 1 or not isinstance(args[0].ty, BVType):
                raise UnsupportedConstructError(f"{short} requires 1 BitVec argument.")
            ty = args[0].ty
            x = args[0].expr
            min_bv = z3.BitVecVal(ty.min_value, ty.bits, ctx=ctx)
            max_bv = z3.BitVecVal(ty.max_value, ty.bits, ctx=ctx)
            zero_bv = z3.BitVecVal(0, ty.bits, ctx=ctx)
            is_abs = short.endswith("_abs")
            raw_res = (z3.If(x < zero_bv, -x, x, ctx=ctx) if ty.signed else x) if is_abs else (-x)
            ov = (x == min_bv) if ty.signed else (z3.BoolVal(False, ctx=ctx) if is_abs else (x != zero_bv))
            if short.startswith("wrapping_"):
                return TypedValue(raw_res, ty)
            if short.startswith("saturating_"):
                sat_res = z3.If(ov, max_bv if ty.signed else zero_bv, raw_res, ctx=ctx)
                return TypedValue(sat_res, ty)
            raw_tv = TypedValue(raw_res, ty)
            return TypedValue(
                OptionZ3Value(is_some=z3.Not(ov, ctx=ctx), value=raw_res, inner_type=ty, inner_value=raw_tv),
                OptionType(ty),
            )

        # Binary wrapping_shl/shr & checked_shl/shr
        if short in ("wrapping_shl", "wrapping_shr", "checked_shl", "checked_shr"):
            if len(args) != 2:
                raise UnsupportedConstructError(f"{short} requires (BitVec, shift) arguments.")
            lhs, rhs = args[0], args[1]
            if not isinstance(lhs.ty, BVType):
                raise UnsupportedConstructError(f"{short} requires (BitVec, shift) arguments.")
            lhs_ty = lhs.ty
            op = "<<" if short.endswith("_shl") else ">>"
            if short.startswith("wrapping_"):
                return self._lower_bv_shift(op, lhs, rhs, path_cond=path_cond, trapping=False, force_wrapping=True)
            # checked_shl / checked_shr -> OptionType(lhs_ty)
            w = lhs_ty.bits
            if rhs.literal_int is not None:
                k = rhs.literal_int
                ok = z3.BoolVal(0 <= k < w, ctx=ctx)
                s_w = z3.BitVecVal(k & (w - 1), w, ctx=ctx)
            elif isinstance(rhs.ty, BVType):
                rw = rhs.ty.bits
                cw = max(rw, w, 16)
                rhs_wide = _bv_resize(rhs.expr, rw, cw, rhs.ty.signed)
                w_wide = z3.BitVecVal(w, cw, ctx=ctx)
                if rhs.ty.signed:
                    ok = z3_and([rhs_wide >= z3.BitVecVal(0, cw, ctx=ctx), rhs_wide < w_wide], ctx)
                else:
                    ok = z3.ULT(rhs_wide, w_wide)
                s_w = _bv_resize(rhs.expr, rw, w, rhs.ty.signed) & z3.BitVecVal(w - 1, w, ctx=ctx)
            else:
                raise UnsupportedConstructError(f"Unsupported shift count type for {short}: {rhs.ty}")
            shifted = (
                (lhs.expr << s_w) if op == "<<" else ((lhs.expr >> s_w) if lhs_ty.signed else z3.LShR(lhs.expr, s_w))
            )
            shifted_tv = TypedValue(shifted, lhs_ty)
            return TypedValue(
                OptionZ3Value(is_some=ok, value=shifted, inner_type=lhs_ty, inner_value=shifted_tv),
                OptionType(lhs_ty),
            )

        # Binary wrapping/saturating/checked add, sub, mul, div, rem
        binary_ops = {
            "wrapping_add": ("wrapping", "+"),
            "wrapping_sub": ("wrapping", "-"),
            "wrapping_mul": ("wrapping", "*"),
            "wrapping_div": ("wrapping", "/"),
            "wrapping_rem": ("wrapping", "%"),
            "saturating_add": ("saturating", "+"),
            "saturating_sub": ("saturating", "-"),
            "saturating_mul": ("saturating", "*"),
            "checked_add": ("checked", "+"),
            "checked_sub": ("checked", "-"),
            "checked_mul": ("checked", "*"),
            "checked_div": ("checked", "/"),
            "checked_rem": ("checked", "%"),
        }
        if short in binary_ops:
            if len(args) != 2:
                raise UnsupportedConstructError(f"{short} requires 2 arguments.")
            kind_str, op = binary_ops[short]
            lhs, rhs = self._harmonize_pair(args[0], args[1], path_cond=path_cond, trapping=False)
            if not isinstance(lhs.ty, BVType):
                raise UnsupportedConstructError(f"{short} requires BitVec operands, got {lhs.ty}.")
            ty = lhs.ty
            a, b = lhs.expr, rhs.expr
            zero = z3.BitVecVal(0, ty.bits, ctx=ctx)
            min_bv = z3.BitVecVal(ty.min_value, ty.bits, ctx=ctx)
            max_bv = z3.BitVecVal(ty.max_value, ty.bits, ctx=ctx)

            if op in ("/", "%"):
                val_expr = (
                    ((a / b) if ty.signed else z3.UDiv(a, b))
                    if op == "/"
                    else (z3.SRem(a, b) if ty.signed else z3.URem(a, b))
                )
                if kind_str == "wrapping":
                    # Rust wrapping_div / wrapping_rem STILL panic on division by zero, but wrap MIN / -1!
                    if trapping:
                        self._emit_trap(
                            TrapKind.DIV_BY_ZERO,
                            b == zero,
                            path_cond,
                            f"Division/remainder by zero in {short}.",
                        )
                    return TypedValue(val_expr, ty)
                # checked_div / checked_rem -> None on b == 0 or signed MIN / -1 (no trap!)
                ok = z3_and([b != zero, z3.BVSDivNoOverflow(a, b)], ctx) if ty.signed else (b != zero)
                val_tv = TypedValue(val_expr, ty)
                return TypedValue(
                    OptionZ3Value(is_some=ok, value=val_expr, inner_type=ty, inner_value=val_tv),
                    OptionType(ty),
                )

            raw = (a + b) if op == "+" else ((a - b) if op == "-" else (a * b))
            if kind_str == "wrapping":
                return TypedValue(raw, ty)

            if kind_str == "checked":
                ov = self._bv_arith_overflow_cond(op, a, b, ty)
                raw_tv = TypedValue(raw, ty)
                return TypedValue(
                    OptionZ3Value(is_some=z3.Not(ov, ctx=ctx), value=raw, inner_type=ty, inner_value=raw_tv),
                    OptionType(ty),
                )

            # saturating_{add, sub, mul}
            if ty.signed:
                if op == "+":
                    ov_hi = z3.Not(z3.BVAddNoOverflow(a, b, True), ctx=ctx)
                    ov_lo = z3.Not(z3.BVAddNoUnderflow(a, b), ctx=ctx)
                elif op == "-":
                    ov_hi = z3.Not(z3.BVSubNoOverflow(a, b), ctx=ctx)
                    ov_lo = z3.Not(z3.BVSubNoUnderflow(a, b, True), ctx=ctx)
                else:
                    ov_hi = z3.Not(z3.BVMulNoOverflow(a, b, True), ctx=ctx)
                    ov_lo = z3.Not(z3.BVMulNoUnderflow(a, b), ctx=ctx)
                clamped = z3.If(ov_hi, max_bv, z3.If(ov_lo, min_bv, raw, ctx=ctx), ctx=ctx)
            else:
                if op == "+":
                    clamped = z3.If(z3.Not(z3.BVAddNoOverflow(a, b, False), ctx=ctx), max_bv, raw, ctx=ctx)
                elif op == "-":
                    clamped = z3.If(z3.Not(z3.BVSubNoUnderflow(a, b, False), ctx=ctx), zero, raw, ctx=ctx)
                else:
                    clamped = z3.If(z3.Not(z3.BVMulNoOverflow(a, b, False), ctx=ctx), max_bv, raw, ctx=ctx)
            return TypedValue(clamped, ty)

        # Rust div_euclid / rem_euclid
        if short in ("div_euclid", "rem_euclid"):
            if len(args) != 2:
                raise UnsupportedConstructError(f"{short} requires 2 arguments.")
            lhs, rhs = self._harmonize_pair(args[0], args[1], path_cond=path_cond, trapping=False)
            if not isinstance(lhs.ty, BVType):
                raise UnsupportedConstructError(f"{short} requires BitVec operands.")
            ty = lhs.ty
            a, b = lhs.expr, rhs.expr
            zero = z3.BitVecVal(0, ty.bits, ctx=ctx)
            one = z3.BitVecVal(1, ty.bits, ctx=ctx)
            if trapping:
                self._emit_trap(TrapKind.DIV_BY_ZERO, b == zero, path_cond, f"Division by zero in {short}.")
                if ty.signed:
                    self._emit_trap(
                        TrapKind.INT_MIN_DIV_NEG1,
                        z3.Not(z3.BVSDivNoOverflow(a, b), ctx=ctx),
                        path_cond,
                        f"Signed MIN / -1 overflow in {short}.",
                    )
            if not ty.signed:
                return TypedValue(z3.UDiv(a, b) if short == "div_euclid" else z3.URem(a, b), ty)
            q = a / b
            r = z3.SRem(a, b)
            q_adj = z3.If(r < zero, z3.If(b > zero, q - one, q + one, ctx=ctx), q, ctx=ctx)
            r_adj = z3.If(r < zero, z3.If(b > zero, r + b, r - b, ctx=ctx), r, ctx=ctx)
            return TypedValue(q_adj if short == "div_euclid" else r_adj, ty)

        return None

    def _try_lower_java_math_call(
        self,
        short: str,
        args: list[TypedValue],
        *,
        path_cond: Any,
        trapping: bool,
    ) -> TypedValue | None:
        ctx = self.ctx

        exact_bin = {
            "addExact": "+",
            "add_exact": "+",
            "subtractExact": "-",
            "sub_exact": "-",
            "subtract_exact": "-",
            "multiplyExact": "*",
            "mul_exact": "*",
            "multiply_exact": "*",
        }
        if short in exact_bin:
            if len(args) != 2:
                raise UnsupportedConstructError(f"{short} requires 2 arguments.")
            lhs, rhs = self._harmonize_pair(args[0], args[1], path_cond=path_cond, trapping=False)
            if not isinstance(lhs.ty, BVType):
                raise UnsupportedConstructError(f"{short} requires BitVec operands, got {lhs.ty}.")
            op = exact_bin[short]
            if trapping:
                ov = self._bv_arith_overflow_cond(op, lhs.expr, rhs.expr, lhs.ty)
                self._emit_trap(TrapKind.EXACT_MATH_OVERFLOW, ov, path_cond, f"Exact arithmetic overflow in {short}.")
            res = (
                (lhs.expr + rhs.expr) if op == "+" else ((lhs.expr - rhs.expr) if op == "-" else (lhs.expr * rhs.expr))
            )
            return TypedValue(res, lhs.ty)

        if short in ("absExact", "abs_exact"):
            if len(args) != 1 or not isinstance(args[0].ty, BVType):
                raise UnsupportedConstructError(f"{short} requires 1 BitVec argument.")
            ty = args[0].ty
            if not ty.signed:
                return args[0]
            x = args[0].expr
            if trapping:
                self._emit_trap(
                    TrapKind.EXACT_MATH_OVERFLOW,
                    self._bv_neg_overflow_cond(x, ty),
                    path_cond,
                    f"Exact arithmetic overflow in {short}.",
                )
            return TypedValue(z3.If(x < z3.BitVecVal(0, ty.bits, ctx=ctx), -x, x, ctx=ctx), ty)

        if short in ("negateExact", "negate_exact"):
            if len(args) != 1 or not isinstance(args[0].ty, BVType):
                raise UnsupportedConstructError(f"{short} requires 1 BitVec argument.")
            ty = args[0].ty
            x = args[0].expr
            if trapping:
                self._emit_trap(
                    TrapKind.EXACT_MATH_OVERFLOW,
                    self._bv_neg_overflow_cond(x, ty),
                    path_cond,
                    f"Exact arithmetic overflow in {short}.",
                )
            return TypedValue(-x, ty)

        if short in ("incrementExact", "increment_exact", "decrementExact", "decrement_exact"):
            if len(args) != 1 or not isinstance(args[0].ty, BVType):
                raise UnsupportedConstructError(f"{short} requires 1 BitVec argument.")
            ty = args[0].ty
            one = z3.BitVecVal(1, ty.bits, ctx=ctx)
            op = "+" if short.startswith("inc") else "-"
            if trapping:
                ov = self._bv_arith_overflow_cond(op, args[0].expr, one, ty)
                self._emit_trap(TrapKind.EXACT_MATH_OVERFLOW, ov, path_cond, f"Exact arithmetic overflow in {short}.")
            return TypedValue((args[0].expr + one) if op == "+" else (args[0].expr - one), ty)

        if short in ("toIntExact", "to_int_exact"):
            if len(args) != 1:
                raise UnsupportedConstructError(f"{short} requires 1 BitVec argument.")
            src = args[0]
            if not isinstance(src.ty, BVType):
                raise UnsupportedConstructError(f"{short} requires 1 BitVec argument.")
            src_ty = src.ty
            target = BVType(32, signed=True)
            if trapping:
                cw = max(src_ty.bits, 32) + 1
                wide = _bv_resize(src.expr, src_ty.bits, cw, src_ty.signed)
                ov = z3_or(
                    [
                        wide < z3.BitVecVal(target.min_value, cw, ctx=ctx),
                        wide > z3.BitVecVal(target.max_value, cw, ctx=ctx),
                    ],
                    ctx,
                )
                self._emit_trap(TrapKind.EXACT_MATH_OVERFLOW, ov, path_cond, "Math.toIntExact overflow.")
            return TypedValue(_bv_resize(src.expr, src_ty.bits, 32, src_ty.signed), target)

        if short in ("floorDiv", "floor_div", "floorMod", "floor_mod"):
            if len(args) != 2:
                raise UnsupportedConstructError(f"{short} requires 2 arguments.")
            lhs, rhs = self._harmonize_pair(args[0], args[1], path_cond=path_cond, trapping=False)
            if isinstance(lhs.ty, BVType):
                ty = lhs.ty
                a, b = lhs.expr, rhs.expr
                zero = z3.BitVecVal(0, ty.bits, ctx=ctx)
                one = z3.BitVecVal(1, ty.bits, ctx=ctx)
                if trapping:
                    self._emit_trap(TrapKind.DIV_BY_ZERO, b == zero, path_cond, f"Division by zero in {short}.")
                if not ty.signed:
                    return TypedValue(z3.UDiv(a, b) if "Div" in short or "div" in short else z3.URem(a, b), ty)
                q = a / b
                r = z3.SRem(a, b)
                need_adj = z3_and([r != zero, (a ^ b) < zero], ctx)
                q_fl = z3.If(need_adj, q - one, q, ctx=ctx)
                r_fl = z3.If(need_adj, r + b, r, ctx=ctx)
                return TypedValue(q_fl if short in ("floorDiv", "floor_div") else r_fl, ty)
            if isinstance(lhs.ty, (IntType, SafeIntType)):
                if trapping:
                    self._emit_trap(
                        TrapKind.DIV_BY_ZERO,
                        rhs.expr == z3.IntVal(0, ctx=ctx),
                        path_cond,
                        f"Division by zero in {short}.",
                    )
                q, r = int_floor_divmod(lhs.expr, rhs.expr, ctx)
                return TypedValue(q if short in ("floorDiv", "floor_div") else r, lhs.ty)
            raise UnsupportedConstructError(f"{short} unsupported on {lhs.ty}.")

        return None

    def _try_lower_math_fp_str_call(
        self,
        short: str,
        args: list[TypedValue],
        *,
        path_cond: Any,
        trapping: bool,
    ) -> TypedValue | None:
        ctx = self.ctx

        # Object.is / object_is
        if short in ("is", "object_is", "Object_is"):
            if len(args) != 2:
                raise UnsupportedConstructError("Object.is requires 2 arguments.")
            if isinstance(args[0].ty, OptionType) and isinstance(args[1].ty, OptionType):
                return self._lower_comparison("==", args[0], args[1], path_cond=path_cond, trapping=False)
            lhs, rhs = self._harmonize_pair(args[0], args[1], path_cond=path_cond, trapping=False, for_comparison=True)
            if isinstance(lhs.ty, FPType):
                both_nan = z3_and([z3.fpIsNaN(lhs.expr, ctx=ctx), z3.fpIsNaN(rhs.expr, ctx=ctx)], ctx)
                same_val_and_sign = z3_and(
                    [
                        z3.Not(z3.fpIsNaN(lhs.expr, ctx=ctx), ctx=ctx),
                        z3.Not(z3.fpIsNaN(rhs.expr, ctx=ctx), ctx=ctx),
                        z3.fpEQ(lhs.expr, rhs.expr, ctx=ctx),
                        z3.fpIsNegative(lhs.expr, ctx=ctx) == z3.fpIsNegative(rhs.expr, ctx=ctx),
                    ],
                    ctx,
                )
                return TypedValue(z3_or([both_nan, same_val_and_sign], ctx), BoolType())
            return TypedValue(lhs.expr == rhs.expr, BoolType())

        # isNaN / isFinite / isInfinite / isSafeInteger / isInteger
        if short in ("isNaN", "is_nan", "isnan", "IsNaN") and len(args) == 1:
            if isinstance(args[0].ty, FPType):
                return TypedValue(z3.fpIsNaN(args[0].expr, ctx=ctx), BoolType())
            if isinstance(args[0].ty, (BVType, IntType, SafeIntType)):
                return TypedValue(z3.BoolVal(False, ctx=ctx), BoolType())
            raise UnsupportedConstructError(f"{short} unsupported on {args[0].ty}.")

        if short in ("isFinite", "is_finite", "isfinite") and len(args) == 1:
            if isinstance(args[0].ty, FPType):
                return TypedValue(
                    z3_and(
                        [
                            z3.Not(z3.fpIsNaN(args[0].expr, ctx=ctx), ctx=ctx),
                            z3.Not(z3.fpIsInf(args[0].expr, ctx=ctx), ctx=ctx),
                        ],
                        ctx,
                    ),
                    BoolType(),
                )
            if isinstance(args[0].ty, (BVType, IntType, SafeIntType)):
                return TypedValue(z3.BoolVal(True, ctx=ctx), BoolType())
            raise UnsupportedConstructError(f"{short} unsupported on {args[0].ty}.")

        if short in ("isInfinite", "is_infinite", "isinf", "IsInf") and len(args) in (1, 2):
            v = args[0]
            if isinstance(v.ty, FPType):
                is_inf = z3.fpIsInf(v.expr, ctx=ctx)
                if len(args) == 1:
                    return TypedValue(is_inf, BoolType())
                sign_arg = args[1]
                if not isinstance(sign_arg.ty, (BVType, IntType, SafeIntType)):
                    raise UnsupportedConstructError(f"{short} sign argument must be integral, got {sign_arg.ty}.")
                if sign_arg.literal_int is not None:
                    sign_int = z3.IntVal(sign_arg.literal_int, ctx=ctx)
                elif isinstance(sign_arg.ty, BVType):
                    sign_int = z3.BV2Int(sign_arg.expr, is_signed=sign_arg.ty.signed)
                else:
                    sign_int = sign_arg.expr
                zero_i = z3.IntVal(0, ctx=ctx)
                is_pos_inf = z3_and([is_inf, z3.Not(z3.fpIsNegative(v.expr, ctx=ctx), ctx=ctx)], ctx)
                is_neg_inf = z3_and([is_inf, z3.fpIsNegative(v.expr, ctx=ctx)], ctx)
                res = z3.If(
                    sign_int > zero_i,
                    is_pos_inf,
                    z3.If(sign_int < zero_i, is_neg_inf, is_inf, ctx=ctx),
                    ctx=ctx,
                )
                return TypedValue(res, BoolType())
            if isinstance(v.ty, (BVType, IntType, SafeIntType)):
                if len(args) == 2 and not isinstance(args[1].ty, (BVType, IntType, SafeIntType)):
                    raise UnsupportedConstructError(f"{short} sign argument must be integral, got {args[1].ty}.")
                return TypedValue(z3.BoolVal(False, ctx=ctx), BoolType())
            raise UnsupportedConstructError(f"{short} unsupported on {v.ty}.")

        if short in ("isSafeInteger", "is_safe_integer") and len(args) == 1:
            v = args[0]
            if isinstance(v.ty, FPType):
                x64 = v.expr if v.ty.bits == 64 else z3.fpFPToFP(z3.RNE(ctx=ctx), v.expr, z3.Float64(ctx=ctx), ctx=ctx)
                return TypedValue(_fp64_is_safe_integer(x64, ctx), BoolType())
            if isinstance(v.ty, SafeIntType):
                return TypedValue(
                    z3_and(
                        [
                            v.expr >= z3.IntVal(v.ty.min_value, ctx=ctx),
                            v.expr <= z3.IntVal(v.ty.max_value, ctx=ctx),
                        ],
                        ctx,
                    ),
                    BoolType(),
                )
            if isinstance(v.ty, IntType):
                max_safe = (1 << 53) - 1
                return TypedValue(
                    z3_and([v.expr >= z3.IntVal(-max_safe, ctx=ctx), v.expr <= z3.IntVal(max_safe, ctx=ctx)], ctx),
                    BoolType(),
                )
            raise UnsupportedConstructError(f"{short} unsupported on {v.ty}.")

        if short in ("isInteger", "is_integer") and len(args) == 1:
            v = args[0]
            if isinstance(v.ty, FPType):
                return TypedValue(
                    z3_and(
                        [
                            z3.Not(z3.fpIsNaN(v.expr, ctx=ctx), ctx=ctx),
                            z3.Not(z3.fpIsInf(v.expr, ctx=ctx), ctx=ctx),
                            z3.fpEQ(z3.fpRoundToIntegral(z3.RTZ(ctx=ctx), v.expr, ctx=ctx), v.expr, ctx=ctx),
                        ],
                        ctx,
                    ),
                    BoolType(),
                )
            if isinstance(v.ty, (BVType, IntType, SafeIntType)):
                return TypedValue(z3.BoolVal(True, ctx=ctx), BoolType())
            raise UnsupportedConstructError(f"{short} unsupported on {v.ty}.")

        # trunc / floor / ceil
        if short in ("trunc", "floor", "ceil") and len(args) == 1:
            v = args[0]
            if isinstance(v.ty, FPType):
                rm = z3.RTZ(ctx=ctx) if short == "trunc" else (z3.RTN(ctx=ctx) if short == "floor" else z3.RTP(ctx=ctx))
                return TypedValue(z3.fpRoundToIntegral(rm, v.expr, ctx=ctx), v.ty)
            if isinstance(v.ty, (BVType, IntType, SafeIntType)):
                return v
            raise UnsupportedConstructError(f"{short} unsupported on {v.ty}.")

        # ToInt32 / ToUint32 / imul / BigInt
        if short in ("ToInt32", "to_int32") and len(args) == 1:
            return self._to_int32_bv(args[0], signed=True)

        if short in ("ToUint32", "to_uint32") and len(args) == 1:
            return self._to_int32_bv(args[0], signed=False)

        if short == "imul" and len(args) == 2:
            a32 = self._to_int32_bv(args[0], signed=True)
            b32 = self._to_int32_bv(args[1], signed=True)
            prod = a32.expr * b32.expr
            if isinstance(args[0].ty, FPType) or isinstance(args[1].ty, FPType):
                fbits: Literal[32, 64] = (
                    args[0].ty.bits
                    if isinstance(args[0].ty, FPType)
                    else (args[1].ty.bits if isinstance(args[1].ty, FPType) else 64)
                )
                return TypedValue(z3.fpSignedToFP(z3.RNE(ctx=ctx), prod, _fp_sort(fbits, ctx), ctx=ctx), FPType(fbits))
            if isinstance(args[0].ty, SafeIntType) or isinstance(args[1].ty, SafeIntType):
                si_ty = args[0].ty if isinstance(args[0].ty, SafeIntType) else args[1].ty
                assert isinstance(si_ty, SafeIntType)
                return TypedValue(z3.BV2Int(prod, is_signed=True), si_ty)
            return TypedValue(prod, BVType(32, signed=True))

        if short == "BigInt" and len(args) == 1:
            v = args[0]
            if isinstance(v.ty, FPType):
                rtz = z3.RTZ(ctx=ctx)
                truncated = z3.fpRoundToIntegral(rtz, v.expr, ctx=ctx)
                if trapping:
                    bad_bigint = z3_or(
                        [
                            z3.fpIsNaN(v.expr, ctx=ctx),
                            z3.fpIsInf(v.expr, ctx=ctx),
                            z3.Not(z3.fpEQ(truncated, v.expr, ctx=ctx), ctx=ctx),
                        ],
                        ctx,
                    )
                    self._emit_trap(
                        TrapKind.JS_PRECISION_LOSS,
                        bad_bigint,
                        path_cond,
                        "BigInt() requires a finite integral floating-point number (RangeError otherwise).",
                    )
                int_expr = z3.ToInt(z3.fpToReal(truncated, ctx=ctx))
                return TypedValue(int_expr, IntType())
            return self._coerce_value(v, IntType(), path_cond=path_cond, trapping=trapping)

        # abs / labs / llabs / fabs / fabsf / Abs
        if short in ("abs", "labs", "llabs", "fabs", "fabsf", "Abs") and len(args) == 1:
            v = args[0]
            if isinstance(v.ty, FPType):
                return TypedValue(z3.fpAbs(v.expr, ctx=ctx), v.ty)
            if isinstance(v.ty, BVType):
                if not v.ty.signed:
                    return v
                if trapping:
                    trap_kind = self._language_overflow_trap_kind(v.ty)
                    if trap_kind is not None:
                        self._emit_trap(
                            trap_kind,
                            self._bv_neg_overflow_cond(v.expr, v.ty),
                            path_cond,
                            f"Signed abs(INT_MIN) overflow on BV({v.ty.bits}).",
                        )
                zero = z3.BitVecVal(0, v.ty.bits, ctx=ctx)
                return TypedValue(z3.If(v.expr < zero, -v.expr, v.expr, ctx=ctx), v.ty)
            if isinstance(v.ty, (IntType, SafeIntType)):
                zero_i = z3.IntVal(0, ctx=ctx)
                res = z3.If(v.expr < zero_i, -v.expr, v.expr, ctx=ctx)
                if isinstance(v.ty, SafeIntType) and trapping:
                    self._check_safeint_bounds(res, v.ty, path_cond, "SafeInt precision loss in abs().")
                return TypedValue(res, v.ty)
            raise UnsupportedConstructError(f"{short} unsupported on {v.ty}.")

        # min / max / clamp
        if short in ("min", "max") and len(args) == 2:
            lhs, rhs = self._harmonize_pair(args[0], args[1], path_cond=path_cond, trapping=False)
            ty = lhs.ty
            if isinstance(ty, FPType):
                fps = _fp_sort(ty.bits, ctx)
                a, b = lhs.expr, rhs.expr
                both_zero = z3_and([z3.fpIsZero(a, ctx=ctx), z3.fpIsZero(b, ctx=ctx)], ctx)
                if short == "min":
                    zero_res = z3.If(
                        z3_or([z3.fpIsNegative(a, ctx=ctx), z3.fpIsNegative(b, ctx=ctx)], ctx),
                        z3.fpMinusZero(fps),
                        z3.fpPlusZero(fps),
                        ctx=ctx,
                    )
                    cmp = z3.fpLT(a, b, ctx=ctx)
                else:
                    zero_res = z3.If(
                        z3_and([z3.fpIsNegative(a, ctx=ctx), z3.fpIsNegative(b, ctx=ctx)], ctx),
                        z3.fpMinusZero(fps),
                        z3.fpPlusZero(fps),
                        ctx=ctx,
                    )
                    cmp = z3.fpGT(a, b, ctx=ctx)
                ordered_res = z3.If(both_zero, zero_res, z3.If(cmp, a, b, ctx=ctx), ctx=ctx)
                if self.language in (
                    Language.JAVASCRIPT,
                    Language.TYPESCRIPT,
                    Language.JAVA,
                    Language.GO,
                    Language.PYTHON,
                ):
                    any_nan = z3_or([z3.fpIsNaN(a, ctx=ctx), z3.fpIsNaN(b, ctx=ctx)], ctx)
                    fp_res = z3.If(any_nan, z3.fpNaN(fps), ordered_res, ctx=ctx)
                else:
                    # Rust / C / C++ IEEE minNum / maxNum semantics (with deterministic +/-0.0)
                    fp_res = z3.If(
                        z3.fpIsNaN(a, ctx=ctx),
                        b,
                        z3.If(z3.fpIsNaN(b, ctx=ctx), a, ordered_res, ctx=ctx),
                        ctx=ctx,
                    )
                return TypedValue(fp_res, ty)
            if isinstance(ty, BVType):
                cond = (
                    (lhs.expr <= rhs.expr if short == "min" else lhs.expr >= rhs.expr)
                    if ty.signed
                    else (z3.ULE(lhs.expr, rhs.expr) if short == "min" else z3.UGE(lhs.expr, rhs.expr))
                )
                return TypedValue(z3.If(cond, lhs.expr, rhs.expr, ctx=ctx), ty)
            if isinstance(ty, (IntType, SafeIntType)):
                cond = lhs.expr <= rhs.expr if short == "min" else lhs.expr >= rhs.expr
                return TypedValue(z3.If(cond, lhs.expr, rhs.expr, ctx=ctx), ty)
            raise UnsupportedConstructError(f"{short} unsupported on {ty}.")

        if short == "clamp" and len(args) == 3:
            x, lo = self._harmonize_pair(args[0], args[1], path_cond=path_cond, trapping=False)
            x, hi = self._harmonize_pair(x, args[2], path_cond=path_cond, trapping=False)
            lo, hi = self._harmonize_pair(lo, hi, path_cond=path_cond, trapping=False)
            ty = x.ty
            if trapping:
                if isinstance(ty, FPType):
                    bad_bounds = z3.Not(z3.fpLEQ(lo.expr, hi.expr, ctx=ctx), ctx=ctx)
                else:
                    bad_bounds = self._lower_comparison(">", lo, hi, path_cond=path_cond, trapping=False).expr
                self._emit_trap(
                    TrapKind.ASSERTION_FAILURE,
                    bad_bounds,
                    path_cond,
                    "clamp() requires min <= max (and non-NaN bounds).",
                )
            lt_lo = self._lower_comparison("<", x, lo, path_cond=path_cond, trapping=False).expr
            gt_hi = self._lower_comparison(">", x, hi, path_cond=path_cond, trapping=False).expr
            return TypedValue(z3.If(lt_lo, lo.expr, z3.If(gt_hi, hi.expr, x.expr, ctx=ctx), ctx=ctx), ty)

        # String helpers
        if short in ("str_len", "len") and len(args) == 1:
            if not isinstance(args[0].ty, StringType):
                raise UnsupportedConstructError(f"{short} requires StringType, got {args[0].ty}.")
            return TypedValue(z3.Length(args[0].expr), IntType())

        if short in ("str_contains", "contains") and len(args) == 2:
            if not (isinstance(args[0].ty, StringType) and isinstance(args[1].ty, StringType)):
                raise UnsupportedConstructError(f"{short} requires two StringType arguments.")
            return TypedValue(z3.Contains(args[0].expr, args[1].expr), BoolType())

        if short in ("str_starts_with", "starts_with", "startswith") and len(args) == 2:
            if not (isinstance(args[0].ty, StringType) and isinstance(args[1].ty, StringType)):
                raise UnsupportedConstructError(f"{short} requires two StringType arguments.")
            return TypedValue(z3.PrefixOf(args[1].expr, args[0].expr), BoolType())

        if short in ("str_ends_with", "ends_with", "endswith") and len(args) == 2:
            if not (isinstance(args[0].ty, StringType) and isinstance(args[1].ty, StringType)):
                raise UnsupportedConstructError(f"{short} requires two StringType arguments.")
            return TypedValue(z3.SuffixOf(args[1].expr, args[0].expr), BoolType())

        return None

    # -- Statement & Block SSA Lowering -------------------------------------

    def lower_block(self, stmts: tuple[Stmt, ...], state: _BlockState, outer_path: Any) -> _BlockState:
        ctx = self.ctx
        env = dict(state.env)
        returned = state.returned
        return_value = state.return_value
        local_decls = set(state.local_decls)
        shadowed_outer = dict(state.shadowed_outer)
        block_scoped = self.language is not Language.PYTHON

        for stmt in stmts:
            # Skip dead statements if block already unconditionally returned
            if z3.is_true(returned):
                break
            active = z3_and([outer_path, z3.Not(returned, ctx=ctx)], ctx)

            if isinstance(stmt, UnsupportedStmt):
                raise UnsupportedConstructError(stmt.reason, line=stmt.line)

            if isinstance(stmt, LetStmt):
                expected = resolve_ir_type(stmt.ty, self.platform, self.effective_mode) if stmt.ty is not None else None
                val = self.lower_expr(stmt.value, env, path_cond=active, trapping=True, expected_type=expected)
                if expected is not None and val.ty != expected:
                    val = self._coerce_value(val, expected, path_cond=active, trapping=True)
                if block_scoped:
                    if stmt.name in env and stmt.name not in local_decls:
                        shadowed_outer[stmt.name] = env[stmt.name]
                    local_decls.add(stmt.name)
                env[stmt.name] = val
                continue

            if isinstance(stmt, AssignStmt):
                if stmt.name not in env:
                    raise UnsupportedConstructError(f"Assignment to undeclared variable {stmt.name!r}.")
                target_ty = env[stmt.name].ty
                val = self.lower_expr(stmt.value, env, path_cond=active, trapping=True, expected_type=target_ty)
                if val.ty != target_ty:
                    val = self._coerce_value(val, target_ty, path_cond=active, trapping=True)
                env[stmt.name] = val
                continue

            if isinstance(stmt, AssertStmt):
                cond = self.lower_expr(stmt.condition, env, path_cond=active, trapping=True)
                if not isinstance(cond.ty, BoolType):
                    raise UnsupportedConstructError(f"AssertStmt condition must be BoolType, got {cond.ty}.")
                self._emit_trap(
                    TrapKind.ASSERTION_FAILURE,
                    z3.Not(cond.expr, ctx=ctx),
                    active,
                    stmt.message,
                )
                continue

            if isinstance(stmt, ReturnStmt):
                val = self.lower_expr(
                    stmt.value,
                    env,
                    path_cond=active,
                    trapping=True,
                    expected_type=self.return_type,
                )
                if val.ty != self.return_type:
                    val = self._coerce_value(val, self.return_type, path_cond=active, trapping=True)
                if return_value is None:
                    return_value = val
                else:
                    return_value = self._ite_typed_value(returned, return_value, val, active)
                returned = z3.BoolVal(True, ctx=ctx)
                continue

            if isinstance(stmt, IfStmt):
                cond = self.lower_expr(stmt.condition, env, path_cond=active, trapping=True)
                if not isinstance(cond.ty, BoolType):
                    raise UnsupportedConstructError(f"IfStmt condition must be BoolType, got {cond.ty}.")
                c_expr = cond.expr

                then_init = _BlockState(env=dict(env), returned=z3.BoolVal(False, ctx=ctx), return_value=None)
                else_init = _BlockState(env=dict(env), returned=z3.BoolVal(False, ctx=ctx), return_value=None)

                then_state = self.lower_block(stmt.then_body, then_init, z3_and([active, c_expr], ctx))
                else_state = self.lower_block(
                    stmt.else_body,
                    else_init,
                    z3_and([active, z3.Not(c_expr, ctx=ctx)], ctx),
                )

                # Phi-merge existing variables modified in either branch (respecting block-scoped LetStmt shadowing!)
                merged_env: dict[str, TypedValue] = {}
                for var_name, orig_val in env.items():
                    if block_scoped and var_name in then_state.local_decls:
                        t_val = then_state.shadowed_outer.get(var_name, orig_val)
                    else:
                        t_val = then_state.env.get(var_name, orig_val)
                    if block_scoped and var_name in else_state.local_decls:
                        e_val = else_state.shadowed_outer.get(var_name, orig_val)
                    else:
                        e_val = else_state.env.get(var_name, orig_val)
                    if t_val is orig_val and e_val is orig_val:
                        merged_env[var_name] = orig_val
                    else:
                        merged_env[var_name] = self._ite_typed_value(c_expr, t_val, e_val, active)

                # Function-scoped Python: phi-merge variables introduced in BOTH branches
                if not block_scoped:
                    for var_name in then_state.env:
                        if var_name not in env and var_name in else_state.env:
                            merged_env[var_name] = self._ite_typed_value(
                                c_expr,
                                then_state.env[var_name],
                                else_state.env[var_name],
                                active,
                            )
                env = merged_env

                # Merge return value and return flag
                branch_ret = z3_or(
                    [
                        z3_and([c_expr, then_state.returned], ctx),
                        z3_and([z3.Not(c_expr, ctx=ctx), else_state.returned], ctx),
                    ],
                    ctx,
                )
                branch_rval: TypedValue | None
                if then_state.return_value is not None and else_state.return_value is not None:
                    branch_rval = self._ite_typed_value(
                        c_expr,
                        then_state.return_value,
                        else_state.return_value,
                        active,
                    )
                elif then_state.return_value is not None:
                    branch_rval = then_state.return_value
                elif else_state.return_value is not None:
                    branch_rval = else_state.return_value
                else:
                    branch_rval = None

                if branch_rval is not None:
                    if return_value is None:
                        return_value = branch_rval
                    else:
                        return_value = self._ite_typed_value(returned, return_value, branch_rval, active)
                returned = z3_or([returned, branch_ret], ctx)
                continue

            if isinstance(stmt, BoundedForStmt):
                if stmt.step == 0:
                    raise UnsupportedConstructError("BoundedForStmt step must be non-zero.")
                if stmt.step > 0:
                    end = stmt.stop + 1 if stmt.inclusive else stmt.stop
                else:
                    end = stmt.stop - 1 if stmt.inclusive else stmt.stop
                indices = range(stmt.start, end, stmt.step)
                if len(indices) > MAX_LOOP_UNROLL:
                    raise UnsupportedConstructError(
                        f"BoundedForStmt trip count {len(indices)} exceeds max unroll bound {MAX_LOOP_UNROLL}."
                    )
                loop_ty: ConcreteIRType = (
                    resolve_ir_type(stmt.var_type, self.platform, self.effective_mode)
                    if stmt.var_type is not None
                    else IntType()
                )
                had_prev = stmt.var in env
                prev_val = env.get(stmt.var)

                cur_env = dict(env)
                cur_returned = returned
                cur_rval = return_value
                for idx in indices:
                    if z3.is_true(cur_returned):
                        break
                    if loop_ty == IntType() and stmt.var_type is None:
                        idx_val = TypedValue(z3.IntVal(idx, ctx=ctx), IntType(), literal_int=idx)
                    else:
                        idx_val = self._coerce_value(
                            TypedValue(z3.IntVal(idx, ctx=ctx), IntType(), literal_int=idx),
                            loop_ty,
                            path_cond=z3_and([outer_path, z3.Not(cur_returned, ctx=ctx)], ctx),
                            trapping=True,
                        )
                    cur_env[stmt.var] = idx_val
                    iter_init = _BlockState(env=dict(cur_env), returned=cur_returned, return_value=cur_rval)
                    iter_out = self.lower_block(stmt.body, iter_init, outer_path)
                    if block_scoped:
                        for local_name in iter_out.local_decls:
                            if local_name in iter_out.shadowed_outer:
                                iter_out.env[local_name] = iter_out.shadowed_outer[local_name]
                            else:
                                iter_out.env.pop(local_name, None)
                    cur_env = iter_out.env
                    cur_returned = iter_out.returned
                    cur_rval = iter_out.return_value

                env = cur_env
                if had_prev and prev_val is not None:
                    env[stmt.var] = prev_val
                else:
                    env.pop(stmt.var, None)
                returned = cur_returned
                return_value = cur_rval
                continue

            raise UnsupportedConstructError(f"Unsupported statement node: {type(stmt).__name__}")

        return _BlockState(
            env=env,
            returned=returned,
            return_value=return_value,
            local_decls=local_decls,
            shadowed_outer=shadowed_outer,
        )

    # -- Top-level function lowering ----------------------------------------

    def lower_function(self) -> LoweredAxiom:
        ctx = self.ctx
        env: dict[str, TypedValue] = {}
        params_list: list[tuple[str, TypedValue]] = []
        param_domains: list[tuple[str, Any]] = []

        for param in self.fn.params:
            resolved_ty = resolve_ir_type(param.ty, self.platform, self.effective_mode)
            sym = _fresh_var(param.name, resolved_ty, ctx)
            self._register_symbolic_str_terms(sym)
            env[param.name] = sym
            params_list.append((param.name, sym))
            if isinstance(resolved_ty, SafeIntType):
                dom = z3_and(
                    [
                        sym.expr >= z3.IntVal(resolved_ty.min_value, ctx=ctx),
                        sym.expr <= z3.IntVal(resolved_ty.max_value, ctx=ctx),
                    ],
                    ctx,
                )
                param_domains.append((f"domain_{param.name}", dom))

        # Flatten top-level && in @requires for crisp Stage 1 unsat_core labels
        flat_requires: list[Expr] = []

        def _collect_conjuncts(e: Expr) -> None:
            if isinstance(e, BinaryOp) and e.op == "&&":
                _collect_conjuncts(e.left)
                _collect_conjuncts(e.right)
            else:
                flat_requires.append(e)

        for req in self.fn.requires:
            _collect_conjuncts(req)

        true_cond = z3.BoolVal(True, ctx=ctx)
        requires_list: list[tuple[str, Any]] = []
        for idx, req_expr in enumerate(flat_requires):
            req_val = self.lower_expr(req_expr, env, path_cond=true_cond, trapping=False)
            if not isinstance(req_val.ty, BoolType):
                raise UnsupportedConstructError(f"@requires clause {idx} must be BoolType, got {req_val.ty}.")
            requires_list.append((f"requires_{idx}", req_val.expr))

        # Execute body with SSA + trap collection
        init_state = _BlockState(env=dict(env), returned=z3.BoolVal(False, ctx=ctx), return_value=None)
        final_state = self.lower_block(self.fn.body, init_state, true_cond)

        # Lower @ensures in non-trapping logical mode with `result` bound
        ensures_env = dict(env)
        if final_state.return_value is not None:
            ensures_env["result"] = final_state.return_value
        else:
            # Placeholder only so UnsupportedExpr in @ensures is still diagnosed;
            # Stage 2 catches missing return before Stage 3 ever uses this.
            ensures_env["result"] = _fresh_var("__missing_result", self.return_type, ctx)

        ensures_list: list[Any] = []
        for idx, ens_expr in enumerate(self.fn.ensures):
            ens_val = self.lower_expr(ens_expr, ensures_env, path_cond=true_cond, trapping=False)
            if not isinstance(ens_val.ty, BoolType):
                raise UnsupportedConstructError(f"@ensures clause {idx} must be BoolType, got {ens_val.ty}.")
            ensures_list.append(ens_val.expr)

        return LoweredAxiom(
            ctx=ctx,
            fn=self.fn,
            language=self.language,
            platform=self.platform,
            effective_mode=self.effective_mode,
            params=tuple(params_list),
            param_domains=tuple(param_domains),
            requires=tuple(requires_list),
            ensures=tuple(ensures_list),
            traps=tuple(self.traps),
            returned=final_state.returned,
            return_value=final_state.return_value,
            theory_axioms=self._build_str_units_theory_axioms(),
        )


def lower_axiom(
    fn: AxiomFunction,
    platform: PlatformProfile,
    *,
    ctx: Any,
    explicit_profile: str | None = None,
) -> LoweredAxiom:
    """Lower an AxiomFunction to Z3 assertions and path-guarded traps in an isolated z3.Context."""
    return _Lowerer(fn, platform, ctx, explicit_profile=explicit_profile).lower_function()
