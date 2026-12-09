"""Shared polyglot expression parser, language type mapper, and native @axiom contract parser."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from first_ade.platforms import resolve_platforms
from first_ade.provers.polyglot.ir import (
    ArrayLit,
    BinaryOp,
    BoolLit,
    BoolType,
    BVType,
    CallExpr,
    CastExpr,
    Expr,
    FloatLit,
    FPType,
    InfLit,
    IntLit,
    IntType,
    IRType,
    Language,
    NaNLit,
    OptionType,
    PlatformConstExpr,
    PlatformConstKind,
    PlatformType,
    PlatformTypeKind,
    SizeofExpr,
    StringType,
    StrLit,
    TernaryExpr,
    UnaryOp,
    UnsupportedExpr,
    Var,
    VerificationMode,
)
from first_ade.provers.polyglot.lexer import ParseError, Token, tokenize

__all__ = [
    "ContractSpec",
    "ExprParser",
    "TokenCursor",
    "extract_comment_lines",
    "parse_contract_block",
    "parse_contract_expr",
    "parse_type_tokens",
    "resolve_scalar_type_name",
    "resolve_type_str",
]

_STATIC_CALL_ROOTS: Final[frozenset[str]] = frozenset(
    {
        "Math",
        "math",
        "Number",
        "Object",
        "Double",
        "Float",
        "Integer",
        "Long",
        "String",
        "os",
        "binary",
        "LittleEndian",
        "BigEndian",
        "std",
    }
)

_NAMED_CONSTANTS: Final[dict[str, Expr]] = {
    "true": BoolLit(True),
    "True": BoolLit(True),
    "false": BoolLit(False),
    "False": BoolLit(False),
    "NaN": NaNLit(64),
    "Number.NaN": NaNLit(64),
    "Double.NaN": NaNLit(64),
    "Float.NaN": NaNLit(32),
    "Infinity": InfLit(True, 64),
    "Number.POSITIVE_INFINITY": InfLit(True, 64),
    "Number.NEGATIVE_INFINITY": InfLit(False, 64),
    "Double.POSITIVE_INFINITY": InfLit(True, 64),
    "Double.NEGATIVE_INFINITY": InfLit(False, 64),
    "Integer.MAX_VALUE": IntLit(2147483647),
    "Integer.MIN_VALUE": IntLit(-2147483648),
    "Long.MAX_VALUE": IntLit(9223372036854775807),
    "Long.MIN_VALUE": IntLit(-9223372036854775808),
    "Byte.MAX_VALUE": IntLit(127),
    "Byte.MIN_VALUE": IntLit(-128),
    "Short.MAX_VALUE": IntLit(32767),
    "Short.MIN_VALUE": IntLit(-32768),
    "Character.MAX_VALUE": IntLit(65535),
    "Character.MIN_VALUE": IntLit(0),
    "Number.MAX_SAFE_INTEGER": IntLit(9007199254740991),
    "Number.MIN_SAFE_INTEGER": IntLit(-9007199254740991),
    "i8::MAX": IntLit(127),
    "i8::MIN": IntLit(-128),
    "u8::MAX": IntLit(255),
    "u8::MIN": IntLit(0),
    "i16::MAX": IntLit(32767),
    "i16::MIN": IntLit(-32768),
    "u16::MAX": IntLit(65535),
    "u16::MIN": IntLit(0),
    "i32::MAX": IntLit(2147483647),
    "i32::MIN": IntLit(-2147483648),
    "u32::MAX": IntLit(4294967295),
    "u32::MIN": IntLit(0),
    "i64::MAX": IntLit(9223372036854775807),
    "i64::MIN": IntLit(-9223372036854775808),
    "u64::MAX": IntLit(18446744073709551615),
    "u64::MIN": IntLit(0),
    "INT8_MAX": IntLit(127),
    "INT8_MIN": IntLit(-128),
    "UINT8_MAX": IntLit(255),
    "INT16_MAX": IntLit(32767),
    "INT16_MIN": IntLit(-32768),
    "UINT16_MAX": IntLit(65535),
    "INT32_MAX": IntLit(2147483647),
    "INT32_MIN": IntLit(-2147483648),
    "INT_MAX": IntLit(2147483647),
    "INT_MIN": IntLit(-2147483648),
    "UINT32_MAX": IntLit(4294967295),
    "UINT_MAX": IntLit(4294967295),
    "INT64_MAX": IntLit(9223372036854775807),
    "INT64_MIN": IntLit(-9223372036854775808),
    "UINT64_MAX": IntLit(18446744073709551615),
    "math.MaxInt32": IntLit(2147483647),
    "math.MinInt32": IntLit(-2147483648),
    "math.MaxUint32": IntLit(4294967295),
    "math.MaxInt64": IntLit(9223372036854775807),
    "math.MinInt64": IntLit(-9223372036854775808),
    "os.sep": PlatformConstExpr(PlatformConstKind.OS_SEP),
    "os.linesep": PlatformConstExpr(PlatformConstKind.OS_LINESEP),
}

_COMMON_SCALAR_TYPES: Final[dict[str, IRType]] = {
    "i8": BVType(8, True),
    "int8": BVType(8, True),
    "int8_t": BVType(8, True),
    "u8": BVType(8, False),
    "uint8": BVType(8, False),
    "uint8_t": BVType(8, False),
    "i16": BVType(16, True),
    "int16": BVType(16, True),
    "int16_t": BVType(16, True),
    "u16": BVType(16, False),
    "uint16": BVType(16, False),
    "uint16_t": BVType(16, False),
    "i32": BVType(32, True),
    "int32": BVType(32, True),
    "int32_t": BVType(32, True),
    "u32": BVType(32, False),
    "uint32": BVType(32, False),
    "uint32_t": BVType(32, False),
    "i64": BVType(64, True),
    "int64": BVType(64, True),
    "int64_t": BVType(64, True),
    "u64": BVType(64, False),
    "uint64": BVType(64, False),
    "uint64_t": BVType(64, False),
    "i128": BVType(128, True),
    "u128": BVType(128, False),
    "f32": FPType(32),
    "float32": FPType(32),
    "fp32": FPType(32),
    "f64": FPType(64),
    "float64": FPType(64),
    "fp64": FPType(64),
    "bool": BoolType(),
    "boolean": BoolType(),
    "_Bool": BoolType(),
    "bigint": IntType(),
}

_C_TYPE_START_KEYWORDS: Final[frozenset[str]] = frozenset(
    {
        "const",
        "volatile",
        "signed",
        "unsigned",
        "char",
        "short",
        "int",
        "long",
        "float",
        "double",
        "bool",
        "_Bool",
        "size_t",
        "ssize_t",
        "time_t",
        "wchar_t",
        "ptrdiff_t",
        "intptr_t",
        "uintptr_t",
        "int8_t",
        "uint8_t",
        "int16_t",
        "uint16_t",
        "int32_t",
        "uint32_t",
        "int64_t",
        "uint64_t",
        "std",
    }
)

_JAVA_TYPE_START_KEYWORDS: Final[frozenset[str]] = frozenset(
    {
        "byte",
        "short",
        "char",
        "int",
        "long",
        "float",
        "double",
        "boolean",
        "String",
    }
)


@dataclass(frozen=True)
class ContractSpec:
    """Formal contract directives extracted from a comment block preceding a declaration."""

    is_axiom: bool
    requires: tuple[Expr, ...] = ()
    ensures: tuple[Expr, ...] = ()
    mode: VerificationMode | None = None
    declared_platforms: tuple[str, ...] = ()
    param_types: tuple[tuple[str, IRType], ...] = ()
    line: int = 0


class TokenCursor:
    """Lightweight indexed token cursor with lookahead and save/restore support."""

    def __init__(self, tokens: Sequence[Token]) -> None:
        self._tokens = list(tokens)
        self.pos = 0

    def peek(self, offset: int = 0) -> Token:
        idx = self.pos + offset
        if idx < len(self._tokens):
            return self._tokens[idx]
        return self._tokens[-1]

    def at_eof(self) -> bool:
        return self.peek().kind == "EOF"

    def advance(self) -> Token:
        tok = self.peek()
        if self.pos < len(self._tokens) - 1:
            self.pos += 1
        return tok

    def match(self, kind: str, value: str | None = None) -> Token | None:
        tok = self.peek()
        if tok.kind == kind and (value is None or tok.value == value):
            self.advance()
            return tok
        return None

    def expect(self, kind: str, value: str | None = None, *, msg: str | None = None) -> Token:
        tok = self.peek()
        if tok.kind == kind and (value is None or tok.value == value):
            self.advance()
            return tok
        expected = f"{value!r}" if value is not None else kind
        detail = msg or f"Expected {expected}, got {tok.value or tok.kind!r}"
        raise ParseError(detail, line=tok.line, col=tok.col)

    def save(self) -> int:
        return self.pos

    def restore(self, saved: int) -> None:
        self.pos = saved


def resolve_scalar_type_name(name: str, language: Language) -> IRType | None:
    """Resolve a single-identifier type name for `language`, returning None if unknown."""
    if name in _COMMON_SCALAR_TYPES:
        return _COMMON_SCALAR_TYPES[name]

    if language is Language.JAVA:
        java_map: dict[str, IRType] = {
            "byte": BVType(8, True),
            "short": BVType(16, True),
            "char": BVType(16, False),
            "int": BVType(32, True),
            "long": BVType(64, True),
            "float": FPType(32),
            "double": FPType(64),
            "boolean": BoolType(),
            "Boolean": BoolType(),
            "String": StringType(),
            "Byte": BVType(8, True),
            "Short": BVType(16, True),
            "Character": BVType(16, False),
            "Integer": BVType(32, True),
            "Long": BVType(64, True),
            "Float": FPType(32),
            "Double": FPType(64),
        }
        return java_map.get(name)

    if language in (Language.TYPESCRIPT, Language.JAVASCRIPT):
        ts_map: dict[str, IRType] = {
            "number": PlatformType(PlatformTypeKind.JS_NUMBER),
            "safeint": IntType(),
            "bigint": IntType(),
            "boolean": BoolType(),
            "string": StringType(),
            "fp32": FPType(32),
            "fp64": FPType(64),
        }
        return ts_map.get(name)

    if language is Language.GO:
        go_map: dict[str, IRType] = {
            "int": PlatformType(PlatformTypeKind.GO_INT),
            "uint": PlatformType(PlatformTypeKind.GO_UINT),
            "uintptr": PlatformType(PlatformTypeKind.GO_UINTPTR),
            "byte": BVType(8, False),
            "rune": BVType(32, True),
            "string": StringType(),
        }
        return go_map.get(name)

    if language is Language.RUST:
        rust_map: dict[str, IRType] = {
            "isize": PlatformType(PlatformTypeKind.RUST_ISIZE),
            "usize": PlatformType(PlatformTypeKind.RUST_USIZE),
            "String": StringType(),
            "str": StringType(),
        }
        return rust_map.get(name)

    if language in (Language.C, Language.CPP):
        c_map: dict[str, IRType] = {
            "char": PlatformType(PlatformTypeKind.C_CHAR),
            "short": BVType(16, True),
            "int": PlatformType(PlatformTypeKind.C_INT),
            "unsigned": PlatformType(PlatformTypeKind.C_UINT),
            "long": PlatformType(PlatformTypeKind.C_LONG),
            "float": FPType(32),
            "double": FPType(64),
            "size_t": PlatformType(PlatformTypeKind.C_SIZE_T),
            "ssize_t": PlatformType(PlatformTypeKind.C_SSIZE_T),
            "time_t": PlatformType(PlatformTypeKind.C_TIME_T),
            "wchar_t": PlatformType(PlatformTypeKind.C_WCHAR),
            "ptrdiff_t": PlatformType(PlatformTypeKind.C_PTRDIFF_T),
            "intptr_t": PlatformType(PlatformTypeKind.C_INTPTR_T),
            "uintptr_t": PlatformType(PlatformTypeKind.C_UINTPTR_T),
            "string": StringType(),
        }
        return c_map.get(name)

    if language is Language.PYTHON:
        py_map: dict[str, IRType] = {
            "int": IntType(),
            "float": FPType(64),
            "bool": BoolType(),
            "str": StringType(),
            "string": StringType(),
        }
        return py_map.get(name)

    return None


def _parse_c_cpp_type_tokens(cursor: TokenCursor) -> IRType | None:
    """Parse potentially multi-token C/C++ type names (const, unsigned long long, std::string, etc.)."""
    saved = cursor.save()
    qualifiers_or_parts: list[str] = []

    while cursor.peek().kind == "IDENT" and cursor.peek().value in (
        "const",
        "volatile",
        "signed",
        "unsigned",
        "short",
        "long",
        "int",
        "char",
        "float",
        "double",
        "bool",
        "_Bool",
    ):
        qualifiers_or_parts.append(cursor.advance().value)

    if not qualifiers_or_parts:
        # Check std::name or single typedef name
        if cursor.peek().kind == "IDENT":
            first = cursor.advance().value
            if first == "std" and cursor.match("OP", "::"):
                if cursor.peek().kind != "IDENT":
                    cursor.restore(saved)
                    return None
                second = cursor.advance().value
                # Consume optional pointer `*`? handled only for string/unsupported
                res = resolve_scalar_type_name(second, Language.CPP)
                if res is not None:
                    return res
                cursor.restore(saved)
                return None
            # Check for `const char*` already handled above, otherwise single identifier
            if cursor.peek().kind == "OP" and cursor.peek().value == "*":
                cursor.restore(saved)
                return None
            res = resolve_scalar_type_name(first, Language.C)
            if res is not None:
                return res
        cursor.restore(saved)
        return None

    # If ended on `const`/`volatile`/`signed`/`unsigned` followed by a fixed-width typedef (`const uint8_t`)
    if qualifiers_or_parts[-1] in ("const", "volatile") and cursor.peek().kind == "IDENT":
        nxt = cursor.peek().value
        if nxt == "std" and cursor.peek(1).kind == "OP" and cursor.peek(1).value == "::":
            cursor.advance()
            cursor.advance()
            if cursor.peek().kind == "IDENT":
                second = cursor.advance().value
                res = resolve_scalar_type_name(second, Language.CPP)
                if res is not None:
                    return res
        else:
            res = resolve_scalar_type_name(nxt, Language.C)
            if res is not None:
                cursor.advance()
                if (
                    nxt == "char"
                    and "const" in qualifiers_or_parts
                    and cursor.peek().kind == "OP"
                    and cursor.peek().value == "*"
                ):
                    cursor.advance()
                    return StringType()
                return res

    # Normalize qualifiers
    clean = [p for p in qualifiers_or_parts if p not in ("const", "volatile")]
    if not clean:
        cursor.restore(saved)
        return None

    # Check trailing `*` (`const char*` -> StringType)
    if clean == ["char"] and cursor.peek().kind == "OP" and cursor.peek().value == "*":
        if "const" in qualifiers_or_parts:
            cursor.advance()
            return StringType()
        cursor.restore(saved)
        return None

    key = " ".join(clean)
    multi_map: dict[str, IRType] = {
        "char": PlatformType(PlatformTypeKind.C_CHAR),
        "signed char": BVType(8, True),
        "unsigned char": BVType(8, False),
        "short": BVType(16, True),
        "short int": BVType(16, True),
        "signed short": BVType(16, True),
        "signed short int": BVType(16, True),
        "unsigned short": BVType(16, False),
        "unsigned short int": BVType(16, False),
        "int": PlatformType(PlatformTypeKind.C_INT),
        "signed": PlatformType(PlatformTypeKind.C_INT),
        "signed int": PlatformType(PlatformTypeKind.C_INT),
        "unsigned": PlatformType(PlatformTypeKind.C_UINT),
        "unsigned int": PlatformType(PlatformTypeKind.C_UINT),
        "long": PlatformType(PlatformTypeKind.C_LONG),
        "long int": PlatformType(PlatformTypeKind.C_LONG),
        "signed long": PlatformType(PlatformTypeKind.C_LONG),
        "signed long int": PlatformType(PlatformTypeKind.C_LONG),
        "unsigned long": PlatformType(PlatformTypeKind.C_ULONG),
        "unsigned long int": PlatformType(PlatformTypeKind.C_ULONG),
        "long long": BVType(64, True),
        "long long int": BVType(64, True),
        "signed long long": BVType(64, True),
        "signed long long int": BVType(64, True),
        "unsigned long long": BVType(64, False),
        "unsigned long long int": BVType(64, False),
        "float": FPType(32),
        "double": FPType(64),
        "long double": FPType(64),
        "bool": BoolType(),
        "_Bool": BoolType(),
    }
    res = multi_map.get(key)
    if res is not None:
        return res
    cursor.restore(saved)
    return None


def parse_type_tokens(cursor: TokenCursor, language: Language) -> IRType | None:
    """Parse a supported source type for `language` starting at cursor; returns None and restores on failure."""
    saved = cursor.save()

    if language in (Language.C, Language.CPP):
        return _parse_c_cpp_type_tokens(cursor)

    if language is Language.RUST:
        # Handle `&str` / `&'static str`
        if cursor.match("OP", "&"):
            if cursor.peek().kind == "LIFETIME":
                cursor.advance()
            if cursor.peek().kind == "IDENT" and cursor.peek().value == "str":
                cursor.advance()
                return StringType()
            cursor.restore(saved)
            return None

        if cursor.peek().kind != "IDENT":
            cursor.restore(saved)
            return None
        name = cursor.advance().value
        if name == "Option" and cursor.match("OP", "<"):
            inner = parse_type_tokens(cursor, language)
            if inner is None or not cursor.match("OP", ">"):
                cursor.restore(saved)
                return None
            return OptionType(inner)
        res = resolve_scalar_type_name(name, language)
        if res is not None:
            return res
        cursor.restore(saved)
        return None

    if language is Language.PYTHON:
        if cursor.peek().kind != "IDENT":
            cursor.restore(saved)
            return None
        name = cursor.advance().value
        if name == "Optional" and cursor.match("PUNCT", "["):
            inner = parse_type_tokens(cursor, language)
            if inner is None or not cursor.match("PUNCT", "]"):
                cursor.restore(saved)
                return None
            return OptionType(inner)
        res = resolve_scalar_type_name(name, language)
        if res is not None:
            return res
        cursor.restore(saved)
        return None

    if cursor.peek().kind != "IDENT":
        cursor.restore(saved)
        return None
    name = cursor.advance().value
    res = resolve_scalar_type_name(name, language)
    if res is not None:
        # Fail closed on array/generic suffixes like int[] in target parameter types
        if cursor.peek().kind == "PUNCT" and cursor.peek().value == "[":
            cursor.restore(saved)
            return None
        return res
    cursor.restore(saved)
    return None


def resolve_type_str(type_str: str, language: Language) -> IRType:
    """Parse a textual type annotation (e.g. from `@param name: type`) or raise ParseError."""
    toks = tokenize(type_str, allow_rust_lifetimes=(language is Language.RUST))
    cursor = TokenCursor(toks)
    ty = parse_type_tokens(cursor, language)
    if ty is None or not cursor.at_eof():
        raise ParseError(f"Unsupported or invalid type annotation {type_str!r} for {language.value}.")
    return ty


def _decode_int_token(tok: Token) -> Expr:
    clean = tok.value.replace("_", "")
    try:
        if clean.startswith(("0x", "0X")):
            val = int(clean, 16)
        elif clean.startswith(("0b", "0B")):
            val = int(clean, 2)
        elif clean.startswith(("0o", "0O")):
            val = int(clean, 8)
        else:
            val = int(clean, 10)
    except ValueError as exc:
        raise ParseError(f"Malformed integer literal {tok.value!r}.", line=tok.line, col=tok.col) from exc

    suffix = tok.raw
    if suffix == "n":
        return IntLit(val, ty=IntType())
    if suffix in ("i8", "i16", "i32", "i64", "i128"):
        bits = int(suffix[1:])
        return IntLit(val, ty=BVType(bits, signed=True))
    if suffix in ("u8", "u16", "u32", "u64", "u128"):
        bits = int(suffix[1:])
        return IntLit(val, ty=BVType(bits, signed=False))
    if suffix == "usize":
        return IntLit(val, ty=PlatformType(PlatformTypeKind.RUST_USIZE))
    if suffix == "isize":
        return IntLit(val, ty=PlatformType(PlatformTypeKind.RUST_ISIZE))
    return IntLit(val)


def _decode_float_token(tok: Token) -> Expr:
    clean = tok.value.replace("_", "")
    try:
        val = float(clean)
    except ValueError as exc:
        raise ParseError(f"Malformed float literal {tok.value!r}.", line=tok.line, col=tok.col) from exc

    bits: int | None = None
    if tok.raw in ("f32", "f"):
        bits = 32
    elif tok.raw in ("f64", "d"):
        bits = 64

    if bits == 32:
        return FloatLit(val, bits=32)
    if bits == 64:
        return FloatLit(val, bits=64)
    return FloatLit(val, bits=None)


class ExprParser:
    """Recursive-descent / precedence-climbing expression parser shared by contracts & AST frontends."""

    def __init__(
        self,
        cursor: TokenCursor,
        language: Language,
        *,
        allow_python_kw: bool = False,
        allow_rust_if_expr: bool = False,
        known_locals: set[str] | None = None,
    ) -> None:
        self.cursor = cursor
        self.language = language
        self.allow_python_kw = allow_python_kw
        self.allow_rust_if_expr = allow_rust_if_expr
        self.known_locals = known_locals if known_locals is not None else set()

    def parse(self) -> Expr:
        return self._parse_implication()

    def _parse_implication(self) -> Expr:
        left = self._parse_ternary()
        if self.cursor.match("OP", "==>"):
            right = self._parse_implication()
            return BinaryOp("==>", left, right)
        return left

    def _parse_ternary(self) -> Expr:
        expr = self._parse_or()
        if self.cursor.match("OP", "?"):
            then_expr = self._parse_implication()
            self.cursor.expect("OP", ":", msg="Expected ':' in ternary conditional expression.")
            else_expr = self._parse_ternary()
            return TernaryExpr(expr, then_expr, else_expr)
        return expr

    def _is_or_tok(self) -> bool:
        tok = self.cursor.peek()
        if tok.kind == "OP" and tok.value == "||":
            return True
        return self.allow_python_kw and tok.kind == "IDENT" and tok.value == "or"

    def _is_and_tok(self) -> bool:
        tok = self.cursor.peek()
        if tok.kind == "OP" and tok.value == "&&":
            return True
        return self.allow_python_kw and tok.kind == "IDENT" and tok.value == "and"

    def _parse_or(self) -> Expr:
        expr = self._parse_and()
        while self._is_or_tok():
            self.cursor.advance()
            rhs = self._parse_and()
            expr = BinaryOp("||", expr, rhs)
        return expr

    def _parse_and(self) -> Expr:
        expr = self._parse_bit_or()
        while self._is_and_tok():
            self.cursor.advance()
            rhs = self._parse_bit_or()
            expr = BinaryOp("&&", expr, rhs)
        return expr

    def _parse_bit_or(self) -> Expr:
        expr = self._parse_bit_xor()
        while self.cursor.match("OP", "|"):
            rhs = self._parse_bit_xor()
            expr = BinaryOp("|", expr, rhs)
        return expr

    def _parse_bit_xor(self) -> Expr:
        expr = self._parse_bit_and()
        while self.cursor.match("OP", "^"):
            rhs = self._parse_bit_and()
            expr = BinaryOp("^", expr, rhs)
        return expr

    def _parse_bit_and(self) -> Expr:
        expr = self._parse_equality()
        while self.cursor.match("OP", "&"):
            rhs = self._parse_equality()
            expr = BinaryOp("&", expr, rhs)
        return expr

    def _parse_equality(self) -> Expr:
        expr = self._parse_relational()
        while self.cursor.peek().kind == "OP" and self.cursor.peek().value in ("==", "!=", "===", "!=="):
            op = self.cursor.advance().value
            rhs = self._parse_relational()
            expr = BinaryOp(op, expr, rhs)  # type: ignore[arg-type]
        return expr

    def _parse_relational(self) -> Expr:
        expr = self._parse_shift()
        rel_ops = ("<", "<=", ">", ">=")
        if self.cursor.peek().kind == "OP" and self.cursor.peek().value in rel_ops:
            first_op = self.cursor.advance().value
            mid = self._parse_shift()
            chained_parts: list[Expr] = [BinaryOp(first_op, expr, mid)]  # type: ignore[arg-type]
            prev = mid
            while self.cursor.peek().kind == "OP" and self.cursor.peek().value in rel_ops:
                next_op = self.cursor.advance().value
                nxt = self._parse_shift()
                chained_parts.append(BinaryOp(next_op, prev, nxt))  # type: ignore[arg-type]
                prev = nxt
            combined = chained_parts[0]
            for part in chained_parts[1:]:
                combined = BinaryOp("&&", combined, part)
            return combined
        return expr

    def _parse_shift(self) -> Expr:
        expr = self._parse_add()
        while self.cursor.peek().kind == "OP" and self.cursor.peek().value in ("<<", ">>", ">>>"):
            op = self.cursor.advance().value
            rhs = self._parse_add()
            expr = BinaryOp(op, expr, rhs)  # type: ignore[arg-type]
        return expr

    def _parse_add(self) -> Expr:
        expr = self._parse_mul()
        while self.cursor.peek().kind == "OP" and self.cursor.peek().value in ("+", "-"):
            op = self.cursor.advance().value
            rhs = self._parse_mul()
            expr = BinaryOp(op, expr, rhs)  # type: ignore[arg-type]
        return expr

    def _parse_mul(self) -> Expr:
        expr = self._parse_unary()
        while self.cursor.peek().kind == "OP" and self.cursor.peek().value in ("*", "/", "//", "%"):
            op = self.cursor.advance().value
            rhs = self._parse_unary()
            expr = BinaryOp(op, expr, rhs)  # type: ignore[arg-type]
        return expr

    def _can_start_cast_target_operand(self, tok: Token) -> bool:
        if tok.kind in ("IDENT", "INT", "FLOAT", "STRING", "CHAR"):
            return True
        if tok.kind == "PUNCT" and tok.value == "(":
            return True
        if tok.kind == "OP" and tok.value in ("!", "~", "-", "+"):
            return True
        return False

    def _try_parse_c_or_java_cast(self) -> Expr | None:
        if self.language not in (Language.JAVA, Language.C, Language.CPP):
            return None
        saved = self.cursor.save()
        if not self.cursor.match("PUNCT", "("):
            return None
        # Only recognize unambiguous scalar/keyword casts so (x) - y is never misparsed as cast
        tok1 = self.cursor.peek()
        if tok1.kind != "IDENT":
            self.cursor.restore(saved)
            return None
        allowed_starts = _JAVA_TYPE_START_KEYWORDS if self.language is Language.JAVA else _C_TYPE_START_KEYWORDS
        if tok1.value not in allowed_starts and tok1.value not in _COMMON_SCALAR_TYPES:
            self.cursor.restore(saved)
            return None
        target_ty = parse_type_tokens(self.cursor, self.language)
        if target_ty is None or not self.cursor.match("PUNCT", ")"):
            self.cursor.restore(saved)
            return None
        if not self._can_start_cast_target_operand(self.cursor.peek()):
            self.cursor.restore(saved)
            return None
        operand = self._parse_unary()
        return CastExpr(operand, target_ty)

    def _parse_unary(self) -> Expr:
        tok = self.cursor.peek()
        if tok.kind == "OP" and tok.value in ("!", "~", "-", "+"):
            op = self.cursor.advance().value
            operand = self._parse_unary()
            if op == "-" and isinstance(operand, IntLit) and (operand.ty is None or isinstance(operand.ty, IntType)):
                return IntLit(-operand.value, ty=operand.ty)
            if op == "+" and isinstance(operand, IntLit) and (operand.ty is None or isinstance(operand.ty, IntType)):
                return operand
            return UnaryOp(op, operand)  # type: ignore[arg-type]
        if self.allow_python_kw and tok.kind == "IDENT" and tok.value == "not":
            self.cursor.advance()
            return UnaryOp("!", self._parse_unary())

        cast_expr = self._try_parse_c_or_java_cast()
        if cast_expr is not None:
            return cast_expr

        return self._parse_postfix()

    def _parse_arg_list(self) -> tuple[Expr, ...]:
        self.cursor.expect("PUNCT", "(")
        args: list[Expr] = []
        if not self.cursor.match("PUNCT", ")"):
            while True:
                args.append(self.parse())
                if not self.cursor.match("PUNCT", ","):
                    break
                if self.cursor.peek().kind == "PUNCT" and self.cursor.peek().value == ")":
                    break
            self.cursor.expect("PUNCT", ")", msg="Expected ')' closing argument list.")
        return tuple(args)

    def _resolve_dotted_or_var(self, name: str, tok: Token) -> Expr:
        if name in _NAMED_CONSTANTS:
            return _NAMED_CONSTANTS[name]
        return Var(name)

    def _parse_postfix(self) -> Expr:
        expr = self._parse_primary()
        while True:
            tok = self.cursor.peek()

            # Rust `expr as Type` postfix cast
            if self.language is Language.RUST and tok.kind == "IDENT" and tok.value == "as":
                saved = self.cursor.save()
                self.cursor.advance()
                target_ty = parse_type_tokens(self.cursor, self.language)
                if target_ty is not None:
                    expr = CastExpr(expr, target_ty)
                    continue
                self.cursor.restore(saved)

            # Qualified path segment `::ident`
            if tok.kind == "OP" and tok.value == "::" and isinstance(expr, Var):
                self.cursor.advance()
                seg_tok = self.cursor.expect("IDENT", msg="Expected identifier after '::'.")
                combined = f"{expr.name}::{seg_tok.value}"
                expr = self._resolve_dotted_or_var(combined, seg_tok)
                continue

            # Member access or method call `.ident`
            if tok.kind == "OP" and tok.value == ".":
                self.cursor.advance()
                member_tok = self.cursor.expect("IDENT", msg="Expected member name after '.'.")
                # Check if next is `(` -> method or static namespace call
                if self.cursor.peek().kind == "PUNCT" and self.cursor.peek().value == "(":
                    args = self._parse_arg_list()
                    if isinstance(expr, Var):
                        root_head = expr.name.split(".")[0].split("::")[0]
                        if (
                            expr.name in _STATIC_CALL_ROOTS
                            or root_head in _STATIC_CALL_ROOTS
                            or (expr.name not in self.known_locals and root_head[0:1].isupper())
                        ):
                            expr = CallExpr(f"{expr.name}.{member_tok.value}", args=args, receiver=None)
                            continue
                    expr = CallExpr(member_tok.value, args=args, receiver=expr)
                    continue
                if isinstance(expr, Var):
                    combined = f"{expr.name}.{member_tok.value}"
                    expr = self._resolve_dotted_or_var(combined, member_tok)
                    continue
                expr = UnsupportedExpr(f"Unsupported field access '.{member_tok.value}'.", line=member_tok.line)
                continue

            # Direct function call `expr(args)` (or Go `int64(x)` type conversion!)
            if tok.kind == "PUNCT" and tok.value == "(":
                args = self._parse_arg_list()
                if isinstance(expr, Var):
                    # Go / Python explicit type conversion syntax: `int64(x)`, `uint32(x)`, `float64(x)`
                    if self.language in (Language.GO, Language.PYTHON, Language.CPP):
                        cast_ty = resolve_scalar_type_name(expr.name, self.language)
                        if cast_ty is not None and len(args) == 1:
                            expr = CastExpr(args[0], cast_ty)
                            continue
                    expr = CallExpr(expr.name, args=args, receiver=None)
                    continue
                raise ParseError("Unsupported call target expression.", line=tok.line, col=tok.col)

            # Unsupported array indexing `[...]` -> fail-closed UnsupportedExpr
            if tok.kind == "PUNCT" and tok.value == "[":
                open_tok = self.cursor.advance()
                depth = 1
                while not self.cursor.at_eof() and depth > 0:
                    cur = self.cursor.advance()
                    if cur.kind == "PUNCT" and cur.value == "[":
                        depth += 1
                    elif cur.kind == "PUNCT" and cur.value == "]":
                        depth -= 1
                if depth != 0:
                    raise ParseError("Unterminated '[' indexing expression.", line=open_tok.line, col=open_tok.col)
                expr = UnsupportedExpr("Array/slice indexing is unsupported.", line=open_tok.line)
                continue

            break
        return expr

    def _parse_primary(self) -> Expr:
        tok = self.cursor.peek()

        # Parenthesized expression
        if tok.kind == "PUNCT" and tok.value == "(":
            self.cursor.advance()
            inner = self.parse()
            self.cursor.expect("PUNCT", ")", msg="Expected ')' closing expression.")
            return inner

        # Array literal `[a, b, ...]` (for Rust `u16::from_ne_bytes([b0, b1])`)
        if tok.kind == "PUNCT" and tok.value == "[":
            self.cursor.advance()
            items: list[Expr] = []
            if not self.cursor.match("PUNCT", "]"):
                while True:
                    items.append(self.parse())
                    if not self.cursor.match("PUNCT", ","):
                        break
                    if self.cursor.peek().kind == "PUNCT" and self.cursor.peek().value == "]":
                        break
                self.cursor.expect("PUNCT", "]", msg="Expected ']' closing array literal.")
            return ArrayLit(tuple(items))

        if tok.kind == "INT":
            self.cursor.advance()
            return _decode_int_token(tok)

        if tok.kind == "FLOAT":
            self.cursor.advance()
            return _decode_float_token(tok)

        if tok.kind == "STRING":
            self.cursor.advance()
            return StrLit(tok.value)

        if tok.kind == "CHAR":
            self.cursor.advance()
            if len(tok.value) != 1:
                raise ParseError(f"Invalid character literal {tok.raw!r}.", line=tok.line, col=tok.col)
            return IntLit(ord(tok.value))

        if tok.kind == "IDENT":
            # C/C++ sizeof(Type) or static_cast<Type>(expr)
            if self.language in (Language.C, Language.CPP) and tok.value == "sizeof":
                saved = self.cursor.save()
                self.cursor.advance()
                if self.cursor.match("PUNCT", "("):
                    ty = parse_type_tokens(self.cursor, self.language)
                    if ty is not None and self.cursor.match("PUNCT", ")"):
                        return SizeofExpr(ty)
                    # sizeof(expr) -> if expr is a known Var fail cleanly or unsupported
                    self.cursor.restore(saved)

            if self.language is Language.CPP and tok.value in ("static_cast", "reinterpret_cast", "const_cast"):
                kind_name = self.cursor.advance().value
                self.cursor.expect("OP", "<", msg=f"Expected '<' after {kind_name}.")
                target_ty = parse_type_tokens(self.cursor, self.language)
                self.cursor.expect("OP", ">", msg=f"Expected '>' after target type in {kind_name}.")
                self.cursor.expect("PUNCT", "(")
                inner = self.parse()
                self.cursor.expect("PUNCT", ")")
                if target_ty is None or kind_name != "static_cast":
                    return UnsupportedExpr(f"Unsupported C++ cast {kind_name}.", line=tok.line)
                return CastExpr(inner, target_ty)

            # Rust `unsafe { ... }` expression
            if self.language is Language.RUST and tok.value == "unsafe":
                self.cursor.advance()
                if self.cursor.peek().kind == "PUNCT" and self.cursor.peek().value == "{":
                    self._skip_balanced_braces()
                    return UnsupportedExpr("Rust 'unsafe' block is unsupported.", line=tok.line)
                return UnsupportedExpr("Rust 'unsafe' construct is unsupported.", line=tok.line)

            # Rust inline `if cond { a } else { b }` expression
            if self.allow_rust_if_expr and self.language is Language.RUST and tok.value == "if":
                return self._parse_rust_if_expr()

            ident = self.cursor.advance()
            return self._resolve_dotted_or_var(ident.value, ident)

        raise ParseError(f"Unexpected token {tok.value or tok.kind!r} in expression.", line=tok.line, col=tok.col)

    def _skip_balanced_braces(self) -> None:
        open_tok = self.cursor.expect("PUNCT", "{")
        depth = 1
        while not self.cursor.at_eof() and depth > 0:
            cur = self.cursor.advance()
            if cur.kind == "PUNCT" and cur.value == "{":
                depth += 1
            elif cur.kind == "PUNCT" and cur.value == "}":
                depth -= 1
        if depth != 0:
            raise ParseError("Unterminated '{' block.", line=open_tok.line, col=open_tok.col)

    def _parse_rust_if_expr(self) -> Expr:
        tok = self.cursor.expect("IDENT", "if")
        cond = self.parse()
        self.cursor.expect("PUNCT", "{")
        then_expr = self.parse()
        self.cursor.match("PUNCT", ";")
        self.cursor.expect("PUNCT", "}")
        if not self.cursor.match("IDENT", "else"):
            return UnsupportedExpr("Rust expression-position 'if' without 'else' is unsupported.", line=tok.line)
        if self.cursor.peek().kind == "IDENT" and self.cursor.peek().value == "if":
            else_expr = self._parse_rust_if_expr()
        else:
            self.cursor.expect("PUNCT", "{")
            else_expr = self.parse()
            self.cursor.match("PUNCT", ";")
            self.cursor.expect("PUNCT", "}")
        return TernaryExpr(cond, then_expr, else_expr)


def parse_contract_expr(expr_text: str, language: Language, *, line: int = 0) -> Expr:
    """Tokenize and parse a contract expression string from `@requires` or `@ensures`."""
    stripped = expr_text.strip()
    if not stripped:
        raise ParseError("Empty contract expression.", line=line)
    toks = tokenize(
        stripped,
        single_quote_is_string=(language in (Language.TYPESCRIPT, Language.JAVASCRIPT, Language.PYTHON)),
        backtick_is_raw_string=(language is Language.GO),
        allow_rust_lifetimes=(language is Language.RUST),
    )
    # Reject nested comments inside expressions cleanly
    code_toks = [t for t in toks if t.kind != "COMMENT"]
    if len(code_toks) <= 1:
        raise ParseError("Empty contract expression.", line=line)
    cursor = TokenCursor(code_toks)
    parser = ExprParser(
        cursor,
        language,
        allow_python_kw=True,
        allow_rust_if_expr=False,
    )
    try:
        expr = parser.parse()
    except ParseError as exc:
        if exc.line == 0 and line > 0:
            raise ParseError(str(exc), line=line) from exc
        raise
    if not cursor.at_eof():
        extra = cursor.peek()
        raise ParseError(
            f"Unexpected trailing token {extra.value or extra.kind!r} in contract expression.",
            line=line or extra.line,
            col=extra.col,
        )
    return expr


def extract_comment_lines(comment_tokens: Sequence[Token]) -> list[tuple[int, str]]:
    """Extract logical `(line_no, cleaned_text)` lines from contiguous comment tokens."""
    lines: list[tuple[int, str]] = []
    for tok in comment_tokens:
        raw = tok.value
        if raw.startswith("//"):
            body = raw[3:] if raw.startswith("///") else raw[2:]
            lines.append((tok.line, body.strip()))
        elif raw.startswith("#"):
            lines.append((tok.line, raw[1:].strip()))
        elif raw.startswith("/*") and raw.endswith("*/"):
            inner = raw[2:-2]
            for offset, raw_line in enumerate(inner.split("\n")):
                cleaned = raw_line.strip()
                if cleaned.startswith("*"):
                    cleaned = cleaned[1:].strip()
                lines.append((tok.line + offset, cleaned))
    return lines


def parse_contract_block(comment_tokens: Sequence[Token], language: Language) -> ContractSpec:
    """Parse contract annotations (`@axiom`, `@requires`, `@ensures`, `@mode`, `@platform`, `@param`)."""
    lines = extract_comment_lines(comment_tokens)
    is_axiom = False
    requires: list[Expr] = []
    ensures: list[Expr] = []
    mode: VerificationMode | None = None
    declared_platforms: list[str] = []
    param_types: list[tuple[str, IRType]] = []
    axiom_line = comment_tokens[0].line if comment_tokens else 0

    for line_no, text in lines:
        if not text.startswith("@"):
            continue
        parts = text.split(None, 1)
        directive = parts[0]
        rest = parts[1].strip() if len(parts) > 1 else ""

        if directive == "@axiom":
            is_axiom = True
            axiom_line = line_no
            continue

        if directive == "@requires":
            if not rest:
                raise ParseError("@requires directive requires a boolean expression.", line=line_no)
            requires.append(parse_contract_expr(rest, language, line=line_no))
            continue

        if directive == "@ensures":
            if not rest:
                raise ParseError("@ensures directive requires a boolean expression.", line=line_no)
            ensures.append(parse_contract_expr(rest, language, line=line_no))
            continue

        if directive == "@mode":
            if not rest:
                raise ParseError("@mode directive requires a verification mode name.", line=line_no)
            mode_tokens = rest.split()
            if len(mode_tokens) != 1:
                raise ParseError(f"Invalid @mode directive {rest!r}.", line=line_no)
            try:
                mode = VerificationMode(mode_tokens[0].strip().lower())
            except ValueError as exc:
                valid = ", ".join(m.value for m in VerificationMode)
                raise ParseError(f"Unknown @mode {mode_tokens[0]!r}. Expected one of ({valid}).", line=line_no) from exc
            continue

        if directive == "@platform":
            if not rest:
                raise ParseError("@platform directive requires one or more platform names.", line=line_no)
            try:
                resolved = resolve_platforms([p.strip() for p in rest.split(",")])
            except ValueError as exc:
                raise ParseError(f"Invalid @platform directive: {exc}", line=line_no) from exc
            for prof in resolved:
                if prof.name not in declared_platforms:
                    declared_platforms.append(prof.name)
            continue

        if directive == "@param":
            if not rest or ":" not in rest:
                if not rest:
                    raise ParseError("@param directive requires 'name: type'.", line=line_no)
                # Tolerate standard Javadoc `@param x description` only if not formatted with colon?
                # No: if @axiom file uses `@param x: type`, missing type after `:` or empty name is invalid!
                continue
            pname_raw, ptype_raw = rest.split(":", 1)
            pname = pname_raw.strip()
            ptype = ptype_raw.strip()
            if not pname or not ptype:
                raise ParseError(f"Malformed @param directive {rest!r}; expected 'name: type'.", line=line_no)
            param_types.append((pname, resolve_type_str(ptype, language)))
            continue

        # Standard Javadoc/JSDoc non-contract tags (@return, @throws, @author, etc.) ignored cleanly;
        # obvious typos on contract directives raise ParseError when `@axiom` is present?
        # Safe: ignore unknown `@foo` Javadoc tags outside our 6 contract directives.

    return ContractSpec(
        is_axiom=is_axiom,
        requires=tuple(requires),
        ensures=tuple(ensures),
        mode=mode,
        declared_platforms=tuple(declared_platforms),
        param_types=tuple(param_types),
        line=axiom_line,
    )
