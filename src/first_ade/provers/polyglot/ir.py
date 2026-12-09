"""Canonical, immutable, platform-agnostic Typed IR for polyglot Z3 verification."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Final, Literal

__all__ = [
    "MAX_LOOP_UNROLL",
    "ArrayLit",
    "ArrayLitExpr",
    "AssertStmt",
    "AssignStmt",
    "AxiomFunction",
    "BVType",
    "BinaryOp",
    "BinaryOpKind",
    "BoolLit",
    "BoolType",
    "BoundedForStmt",
    "CallExpr",
    "CastExpr",
    "ConcreteIRType",
    "Expr",
    "FPType",
    "FloatLit",
    "IRType",
    "IfStmt",
    "InfLit",
    "IntLit",
    "IntType",
    "Language",
    "LetStmt",
    "NaNLit",
    "NegZeroLit",
    "OptionType",
    "Param",
    "PlatformConstExpr",
    "PlatformConstKind",
    "PlatformType",
    "PlatformTypeKind",
    "ReturnStmt",
    "SafeIntType",
    "SizeofExpr",
    "Stmt",
    "StrLit",
    "StringLit",
    "StringType",
    "TernaryExpr",
    "TrapKind",
    "UnaryOp",
    "UnaryOpKind",
    "UnsupportedConstructError",
    "UnsupportedExpr",
    "UnsupportedStmt",
    "Var",
    "VarExpr",
    "VerificationMode",
]

MAX_LOOP_UNROLL: Final[int] = 64

_VALID_BV_WIDTHS: Final[frozenset[int]] = frozenset({8, 16, 32, 64, 128})
_VALID_FP_WIDTHS: Final[frozenset[int]] = frozenset({32, 64})

UnaryOpKind = Literal["-", "+", "!", "~"]
BinaryOpKind = Literal[
    "+",
    "-",
    "*",
    "/",
    "//",
    "%",
    "&",
    "|",
    "^",
    "<<",
    ">>",
    ">>>",
    "==",
    "!=",
    "===",
    "!==",
    "<",
    "<=",
    ">",
    ">=",
    "&&",
    "||",
    "==>",
]

_VALID_UNARY_OPS: Final[frozenset[str]] = frozenset({"-", "+", "!", "~"})
_VALID_BINARY_OPS: Final[frozenset[str]] = frozenset(
    {
        "+",
        "-",
        "*",
        "/",
        "//",
        "%",
        "&",
        "|",
        "^",
        "<<",
        ">>",
        ">>>",
        "==",
        "!=",
        "===",
        "!==",
        "<",
        "<=",
        ">",
        ">=",
        "&&",
        "||",
        "==>",
    }
)


class UnsupportedConstructError(Exception):
    """Raised during IR lowering when encountering an unsupported construct (maps to UNKNOWN)."""

    def __init__(self, reason: str, *, line: int = 0) -> None:
        self.reason = reason
        self.line = line
        location = f" (line {line})" if line > 0 else ""
        super().__init__(f"{reason}{location}")


class Language(str, Enum):
    """Supported polyglot source languages."""

    JAVA = "java"
    TYPESCRIPT = "typescript"
    JAVASCRIPT = "javascript"
    GO = "go"
    RUST = "rust"
    C = "c"
    CPP = "cpp"
    PYTHON = "python"


class VerificationMode(str, Enum):
    """Explicit per-axiom semantic verification modes (@mode)."""

    FP64 = "fp64"
    FP32 = "fp32"
    SAFEINT = "safeint"
    DEBUG = "debug"
    RELEASE = "release"
    WRAPV = "wrapv"
    STRICT_UB = "strict_ub"


class TrapKind(str, Enum):
    """Exact taxonomy of runtime traps, UB, panics, and precision-loss conditions."""

    DIV_BY_ZERO = "div_by_zero"
    INT_MIN_DIV_NEG1 = "int_min_div_neg1"
    SIGNED_OVERFLOW_UB = "signed_overflow_ub"
    RUST_OVERFLOW_PANIC = "rust_overflow_panic"
    EXACT_MATH_OVERFLOW = "exact_math_overflow"
    SHIFT_UB = "shift_ub"
    SHIFT_NEGATIVE_PANIC = "shift_negative_panic"
    SHIFT_OVERFLOW_PANIC = "shift_overflow_panic"
    JS_PRECISION_LOSS = "js_precision_loss"
    NARROWING_TRUNCATION = "narrowing_truncation"
    ASSERTION_FAILURE = "assertion_failure"
    UNWRAP_NONE = "unwrap_none"


class PlatformTypeKind(str, Enum):
    """Platform-dependent ABI/runtime types resolved against a PlatformProfile."""

    C_CHAR = "c_char"
    C_INT = "c_int"
    C_UINT = "c_uint"
    C_LONG = "c_long"
    C_ULONG = "c_ulong"
    C_SIZE_T = "c_size_t"
    C_SSIZE_T = "c_ssize_t"
    C_TIME_T = "c_time_t"
    C_WCHAR = "c_wchar"
    C_PTRDIFF_T = "c_ptrdiff_t"
    C_INTPTR_T = "c_intptr_t"
    C_UINTPTR_T = "c_uintptr_t"
    POINTER = "pointer"
    GO_INT = "go_int"
    GO_UINT = "go_uint"
    GO_UINTPTR = "go_uintptr"
    RUST_ISIZE = "rust_isize"
    RUST_USIZE = "rust_usize"
    JS_NUMBER = "js_number"


class PlatformConstKind(str, Enum):
    """Compile/runtime platform constants lowered from PlatformProfile."""

    OS_SEP = "os_sep"
    OS_LINESEP = "os_linesep"
    ENDIANNESS = "endianness"
    IS_LITTLE_ENDIAN = "is_little_endian"
    IS_BIG_ENDIAN = "is_big_endian"
    PATH_STYLE = "path_style"
    NEWLINE = "newline"
    STRING_UNIT = "string_unit"
    CASE_SENSITIVE_FS = "case_sensitive_fs"
    RESERVED_DEVICE_NAMES = "reserved_device_names"


# ---------------------------------------------------------------------------
# IR Types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class BVType:
    """Fixed-width signed or unsigned two's-complement bit-vector type."""

    bits: int
    signed: bool

    def __post_init__(self) -> None:
        if isinstance(self.bits, bool) or not isinstance(self.bits, int) or self.bits not in _VALID_BV_WIDTHS:
            raise ValueError(f"BVType.bits must be one of {sorted(_VALID_BV_WIDTHS)}, got {self.bits!r}.")
        if not isinstance(self.signed, bool):
            raise ValueError(f"BVType.signed must be a bool, got {self.signed!r}.")

    @property
    def min_value(self) -> int:
        if self.signed:
            return -(1 << (self.bits - 1))
        return 0

    @property
    def max_value(self) -> int:
        if self.signed:
            return (1 << (self.bits - 1)) - 1
        return (1 << self.bits) - 1


@dataclass(frozen=True)
class IntType:
    """Unbounded mathematical integer (Python int, JS/TS BigInt)."""


@dataclass(frozen=True)
class FPType:
    """IEEE-754 binary floating-point type (Float32 or Float64)."""

    bits: Literal[32, 64] = 64

    def __post_init__(self) -> None:
        if isinstance(self.bits, bool) or self.bits not in _VALID_FP_WIDTHS:
            raise ValueError(f"FPType.bits must be 32 or 64, got {self.bits!r}.")


@dataclass(frozen=True)
class SafeIntType:
    """Bounded exact integer range [-(2^bits - 1), +(2^bits - 1)] (default JS SafeInt, bits=53)."""

    bits: int = 53

    def __post_init__(self) -> None:
        if isinstance(self.bits, bool) or not isinstance(self.bits, int) or self.bits <= 0:
            raise ValueError(f"SafeIntType.bits must be a positive int, got {self.bits!r}.")

    @property
    def max_value(self) -> int:
        return (1 << self.bits) - 1

    @property
    def min_value(self) -> int:
        return -((1 << self.bits) - 1)


@dataclass(frozen=True)
class BoolType:
    """Boolean truth value."""


@dataclass(frozen=True)
class StringType:
    """Unicode string value."""


@dataclass(frozen=True)
class OptionType:
    """Optional value modeled as (is_some: Bool, value: inner) (e.g. Rust Option<T>)."""

    inner: IRType


@dataclass(frozen=True)
class PlatformType:
    """Platform-dependent type resolved against (PlatformProfile, VerificationMode)."""

    kind: PlatformTypeKind

    def __post_init__(self) -> None:
        if not isinstance(self.kind, PlatformTypeKind):
            raise ValueError(f"PlatformType.kind must be a PlatformTypeKind, got {self.kind!r}.")


type ConcreteIRType = BVType | IntType | FPType | SafeIntType | BoolType | StringType | OptionType
type IRType = ConcreteIRType | PlatformType


# ---------------------------------------------------------------------------
# Expressions
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class IntLit:
    """Integer literal (optionally typed; untyped literals coerce without silent truncation)."""

    value: int
    ty: IRType | None = None

    def __post_init__(self) -> None:
        if isinstance(self.value, bool) or not isinstance(self.value, int):
            raise ValueError(f"IntLit.value must be an int (not bool), got {self.value!r}.")


@dataclass(frozen=True)
class FloatLit:
    """IEEE-754 floating-point literal."""

    value: float
    bits: Literal[32, 64] | None = None

    def __post_init__(self) -> None:
        if isinstance(self.value, bool) or not isinstance(self.value, (int, float)):
            raise ValueError(f"FloatLit.value must be a float or int (not bool), got {self.value!r}.")
        if isinstance(self.value, int):
            try:
                object.__setattr__(self, "value", float(self.value))
            except OverflowError as exc:
                raise ValueError(f"FloatLit.value {self.value!r} overflows IEEE-754 float.") from exc
        if self.bits is not None and (isinstance(self.bits, bool) or self.bits not in _VALID_FP_WIDTHS):
            raise ValueError(f"FloatLit.bits must be None, 32, or 64, got {self.bits!r}.")


@dataclass(frozen=True)
class BoolLit:
    """Boolean literal."""

    value: bool

    def __post_init__(self) -> None:
        if not isinstance(self.value, bool):
            raise ValueError(f"BoolLit.value must be a bool, got {self.value!r}.")


@dataclass(frozen=True)
class StrLit:
    """String literal."""

    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str):
            raise ValueError(f"StrLit.value must be a str, got {self.value!r}.")


StringLit = StrLit


@dataclass(frozen=True)
class NaNLit:
    """Explicit IEEE-754 NaN literal."""

    bits: Literal[32, 64] = 64

    def __post_init__(self) -> None:
        if isinstance(self.bits, bool) or self.bits not in _VALID_FP_WIDTHS:
            raise ValueError(f"NaNLit.bits must be 32 or 64, got {self.bits!r}.")


@dataclass(frozen=True)
class InfLit:
    """Explicit IEEE-754 +/-Infinity literal."""

    positive: bool = True
    bits: Literal[32, 64] = 64

    def __post_init__(self) -> None:
        if not isinstance(self.positive, bool):
            raise ValueError(f"InfLit.positive must be a bool, got {self.positive!r}.")
        if isinstance(self.bits, bool) or self.bits not in _VALID_FP_WIDTHS:
            raise ValueError(f"InfLit.bits must be 32 or 64, got {self.bits!r}.")


@dataclass(frozen=True)
class NegZeroLit:
    """Explicit IEEE-754 -0.0 literal."""

    bits: Literal[32, 64] = 64

    def __post_init__(self) -> None:
        if isinstance(self.bits, bool) or self.bits not in _VALID_FP_WIDTHS:
            raise ValueError(f"NegZeroLit.bits must be 32 or 64, got {self.bits!r}.")


@dataclass(frozen=True)
class ArrayLit:
    """Fixed-length literal array (e.g. byte arrays for endianness helpers)."""

    elements: tuple[Expr, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.elements, tuple):
            raise ValueError("ArrayLit.elements must be a tuple of Expr.")


ArrayLitExpr = ArrayLit


@dataclass(frozen=True)
class Var:
    """Reference to a parameter, local variable, or `result` in @ensures."""

    name: str

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError(f"Var.name must be a non-empty string, got {self.name!r}.")


VarExpr = Var


@dataclass(frozen=True)
class PlatformConstExpr:
    """Expression evaluating to a platform constant from PlatformProfile."""

    kind: PlatformConstKind

    def __post_init__(self) -> None:
        if not isinstance(self.kind, PlatformConstKind):
            raise ValueError(f"PlatformConstExpr.kind must be a PlatformConstKind, got {self.kind!r}.")


@dataclass(frozen=True)
class SizeofExpr:
    """Compile-time byte size of an IRType on the target PlatformProfile."""

    target_type: IRType


@dataclass(frozen=True)
class UnaryOp:
    """Unary operator expression."""

    op: UnaryOpKind
    operand: Expr

    def __post_init__(self) -> None:
        if not isinstance(self.op, str) or self.op not in _VALID_UNARY_OPS:
            raise ValueError(f"Unsupported unary operator {self.op!r}. Expected one of {sorted(_VALID_UNARY_OPS)}.")


@dataclass(frozen=True)
class BinaryOp:
    """Binary operator expression."""

    op: BinaryOpKind
    left: Expr
    right: Expr

    def __post_init__(self) -> None:
        if not isinstance(self.op, str) or self.op not in _VALID_BINARY_OPS:
            raise ValueError(f"Unsupported binary operator {self.op!r}. Expected one of {sorted(_VALID_BINARY_OPS)}.")


@dataclass(frozen=True)
class TernaryExpr:
    """Conditional expression (condition ? then_expr : else_expr) with short-circuit trap guarding."""

    condition: Expr
    then_expr: Expr
    else_expr: Expr


@dataclass(frozen=True)
class CastExpr:
    """Explicit type conversion, optionally checking narrowing/sign truncation."""

    expr: Expr
    target_type: IRType
    check_truncation: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.check_truncation, bool):
            raise ValueError(f"CastExpr.check_truncation must be a bool, got {self.check_truncation!r}.")


@dataclass(frozen=True)
class CallExpr:
    """Builtin, qualified helper, or receiver method call."""

    name: str
    args: tuple[Expr, ...] = ()
    receiver: Expr | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError(f"CallExpr.name must be a non-empty string, got {self.name!r}.")
        if not isinstance(self.args, tuple):
            raise ValueError("CallExpr.args must be a tuple of Expr.")


@dataclass(frozen=True)
class UnsupportedExpr:
    """Fail-closed placeholder for unsupported source expressions (maps to UNKNOWN)."""

    reason: str
    line: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("UnsupportedExpr.reason must be a non-empty string.")
        if isinstance(self.line, bool) or not isinstance(self.line, int) or self.line < 0:
            raise ValueError(f"UnsupportedExpr.line must be a non-negative int, got {self.line!r}.")


type Expr = (
    IntLit
    | FloatLit
    | BoolLit
    | StrLit
    | NaNLit
    | InfLit
    | NegZeroLit
    | ArrayLit
    | Var
    | PlatformConstExpr
    | SizeofExpr
    | UnaryOp
    | BinaryOp
    | TernaryExpr
    | CastExpr
    | CallExpr
    | UnsupportedExpr
)


# ---------------------------------------------------------------------------
# Statements & Function Container
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LetStmt:
    """Local variable declaration with optional explicit type."""

    name: str
    value: Expr
    ty: IRType | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError(f"LetStmt.name must be a non-empty string, got {self.name!r}.")


@dataclass(frozen=True)
class AssignStmt:
    """Reassignment to an existing variable."""

    name: str
    value: Expr

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError(f"AssignStmt.name must be a non-empty string, got {self.name!r}.")


@dataclass(frozen=True)
class IfStmt:
    """Conditional branch statement with SSA phi-merging."""

    condition: Expr
    then_body: tuple[Stmt, ...]
    else_body: tuple[Stmt, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.then_body, tuple) or not isinstance(self.else_body, tuple):
            raise ValueError("IfStmt bodies must be tuples of Stmt.")


@dataclass(frozen=True)
class ReturnStmt:
    """Function return statement."""

    value: Expr


@dataclass(frozen=True)
class BoundedForStmt:
    """Statically bounded integer loop unrolled up to MAX_LOOP_UNROLL iterations."""

    var: str
    start: int
    stop: int
    step: int = 1
    body: tuple[Stmt, ...] = ()
    var_type: IRType | None = None
    inclusive: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.var, str) or not self.var.strip():
            raise ValueError(f"BoundedForStmt.var must be a non-empty string, got {self.var!r}.")
        for field_name, val in (("start", self.start), ("stop", self.stop), ("step", self.step)):
            if isinstance(val, bool) or not isinstance(val, int):
                raise ValueError(f"BoundedForStmt.{field_name} must be an int (not bool), got {val!r}.")
        if not isinstance(self.body, tuple):
            raise ValueError("BoundedForStmt.body must be a tuple of Stmt.")
        if not isinstance(self.inclusive, bool):
            raise ValueError(f"BoundedForStmt.inclusive must be a bool, got {self.inclusive!r}.")


@dataclass(frozen=True)
class AssertStmt:
    """Runtime assertion statement emitting TrapKind.ASSERTION_FAILURE if violated."""

    condition: Expr
    message: str = "assertion failed"

    def __post_init__(self) -> None:
        if not isinstance(self.message, str) or not self.message.strip():
            raise ValueError("AssertStmt.message must be a non-empty string.")


@dataclass(frozen=True)
class UnsupportedStmt:
    """Fail-closed placeholder for unsupported statements (maps to UNKNOWN)."""

    reason: str
    line: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.reason, str) or not self.reason.strip():
            raise ValueError("UnsupportedStmt.reason must be a non-empty string.")
        if isinstance(self.line, bool) or not isinstance(self.line, int) or self.line < 0:
            raise ValueError(f"UnsupportedStmt.line must be a non-negative int, got {self.line!r}.")


type Stmt = LetStmt | AssignStmt | IfStmt | ReturnStmt | BoundedForStmt | AssertStmt | UnsupportedStmt


@dataclass(frozen=True)
class Param:
    """Typed function parameter."""

    name: str
    ty: IRType

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError(f"Param.name must be a non-empty string, got {self.name!r}.")


@dataclass(frozen=True)
class AxiomFunction:
    """Canonical top-level polyglot function with formal @requires/@ensures contracts."""

    name: str
    language: Language | str
    params: tuple[Param, ...]
    return_type: IRType
    requires: tuple[Expr, ...] = ()
    ensures: tuple[Expr, ...] = ()
    body: tuple[Stmt, ...] = ()
    mode: VerificationMode | str | None = None
    declared_platforms: tuple[str, ...] = ()
    source_file: str | None = None
    line: int = 0
    unsupported_reason: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError(f"AxiomFunction.name must be a non-empty string, got {self.name!r}.")

        if isinstance(self.language, Language):
            normalized_lang = self.language
        elif isinstance(self.language, str):
            try:
                normalized_lang = Language(self.language.strip().lower())
            except ValueError as exc:
                valid = ", ".join(lang.value for lang in Language)
                raise ValueError(f"Unknown language {self.language!r}. Expected one of ({valid}).") from exc
        else:
            raise ValueError(f"AxiomFunction.language must be Language or str, got {self.language!r}.")
        object.__setattr__(self, "language", normalized_lang)

        if not isinstance(self.params, tuple):
            raise ValueError("AxiomFunction.params must be a tuple of Param.")
        seen_params: set[str] = set()
        for param in self.params:
            if param.name in seen_params:
                raise ValueError(f"Duplicate parameter name {param.name!r} in axiom {self.name!r}.")
            seen_params.add(param.name)

        if not isinstance(self.requires, tuple) or not isinstance(self.ensures, tuple):
            raise ValueError("AxiomFunction.requires and ensures must be tuples of Expr.")
        if not isinstance(self.body, tuple):
            raise ValueError("AxiomFunction.body must be a tuple of Stmt.")

        if self.mode is not None:
            if isinstance(self.mode, VerificationMode):
                normalized_mode = self.mode
            elif isinstance(self.mode, str):
                try:
                    normalized_mode = VerificationMode(self.mode.strip().lower())
                except ValueError as exc:
                    valid_modes = ", ".join(m.value for m in VerificationMode)
                    raise ValueError(
                        f"Unknown verification mode {self.mode!r}. Expected one of ({valid_modes})."
                    ) from exc
            else:
                raise ValueError(f"AxiomFunction.mode must be VerificationMode, str, or None, got {self.mode!r}.")
            object.__setattr__(self, "mode", normalized_mode)

        if not isinstance(self.declared_platforms, tuple) or any(
            not isinstance(p, str) or not p.strip() for p in self.declared_platforms
        ):
            raise ValueError("AxiomFunction.declared_platforms must be a tuple of non-empty strings.")

        if self.source_file is not None and not isinstance(self.source_file, str):
            raise ValueError(f"AxiomFunction.source_file must be str or None, got {self.source_file!r}.")

        if isinstance(self.line, bool) or not isinstance(self.line, int) or self.line < 0:
            raise ValueError(f"AxiomFunction.line must be a non-negative int, got {self.line!r}.")

        if self.unsupported_reason is not None and (
            not isinstance(self.unsupported_reason, str) or not self.unsupported_reason.strip()
        ):
            raise ValueError("AxiomFunction.unsupported_reason must be None or a non-empty string.")

    @property
    def canonical_language(self) -> Language:
        """Return strongly typed Language enum value."""
        return self.language if isinstance(self.language, Language) else Language(self.language)

    @property
    def canonical_mode(self) -> VerificationMode | None:
        """Return strongly typed VerificationMode enum value or None."""
        if self.mode is None:
            return None
        return self.mode if isinstance(self.mode, VerificationMode) else VerificationMode(self.mode)
