"""Genuine recursive-descent TypeScript & JavaScript AST frontend."""

from __future__ import annotations

from first_ade.provers.polyglot.contracts import ContractSpec, parse_type_tokens
from first_ade.provers.polyglot.ir import (
    AxiomFunction,
    BinaryOp,
    BoolLit,
    BoolType,
    CallExpr,
    Expr,
    InfLit,
    IntLit,
    IntType,
    IRType,
    Language,
    NaNLit,
    Param,
    PlatformType,
    PlatformTypeKind,
    ReturnStmt,
    Stmt,
    StringType,
    StrLit,
    TernaryExpr,
    UnaryOp,
    Var,
    VerificationMode,
)
from first_ade.provers.polyglot.lexer import ParseError, tokenize
from first_ade.provers.polyglot.parsers._common import (
    BlockParseConfig,
    IndexedCodeStream,
    attach_comments,
    check_balanced_delimiters,
    parse_block,
    skip_balanced,
)

__all__ = ["parse_typescript"]


def _skip_ts_generic_params(stream: IndexedCodeStream) -> None:
    if not stream.match("OP", "<"):
        return
    depth = 1
    while not stream.at_eof() and depth > 0:
        tok = stream.advance()
        if tok.kind == "OP" and tok.value == "<":
            depth += 1
        elif tok.kind == "OP" and tok.value == ">":
            depth -= 1
        elif tok.kind == "OP" and tok.value == ">>":
            depth -= 2
            if depth < 0:
                depth = 0


def _skip_ts_type_annotation(stream: IndexedCodeStream) -> None:
    depth = 0
    while not stream.at_eof():
        tok = stream.peek()
        if depth == 0 and (
            (tok.kind == "PUNCT" and tok.value in (",", ")", "{", ";"))
            or (tok.kind == "OP" and tok.value in ("=", "=>"))
        ):
            return
        if tok.kind == "PUNCT" and tok.value in ("(", "[", "{"):
            depth += 1
        elif tok.kind == "OP" and tok.value == "<":
            depth += 1
        elif tok.kind == "PUNCT" and tok.value in (")", "]", "}"):
            if depth > 0:
                depth -= 1
        elif tok.kind == "OP" and tok.value == ">":
            if depth > 0:
                depth -= 1
        stream.advance()


def _infer_js_return_type(
    spec: ContractSpec,
    body: tuple[Stmt, ...],
) -> IRType:
    """Infer return type cleanly for untyped JavaScript functions."""

    def _expr_is_bool(expr: Expr) -> bool:
        if isinstance(expr, BoolLit):
            return True
        if isinstance(expr, UnaryOp) and expr.op == "!":
            return True
        if isinstance(expr, BinaryOp) and expr.op in (
            "<",
            "<=",
            ">",
            ">=",
            "==",
            "!=",
            "===",
            "!==",
            "&&",
            "||",
            "==>",
        ):
            return True
        if isinstance(expr, CallExpr):
            short = expr.name.split(".")[-1]
            if short in ("is", "isFinite", "isNaN", "isSafeInteger", "isInteger"):
                return True
        if isinstance(expr, TernaryExpr):
            return _expr_is_bool(expr.then_expr) and _expr_is_bool(expr.else_expr)
        return False

    def _expr_is_bigint(expr: Expr) -> bool:
        if isinstance(expr, IntLit) and isinstance(expr.ty, IntType):
            return True
        if isinstance(expr, CallExpr) and expr.name.split(".")[-1] == "BigInt":
            return True
        if isinstance(expr, UnaryOp):
            return _expr_is_bigint(expr.operand)
        if isinstance(expr, BinaryOp):
            return _expr_is_bigint(expr.left) or _expr_is_bigint(expr.right)
        return False

    def _expr_is_string(expr: Expr) -> bool:
        if isinstance(expr, StrLit):
            return True
        return False

    def _expr_is_fp(expr: Expr) -> bool:
        if isinstance(expr, (NaNLit, InfLit)):
            return True
        return False

    def _collect_returns(stmts: tuple[Stmt, ...]) -> list[Expr]:
        out: list[Expr] = []
        for s in stmts:
            if isinstance(s, ReturnStmt):
                out.append(s.value)
            elif hasattr(s, "then_body") and hasattr(s, "else_body"):
                out.extend(_collect_returns(s.then_body))
                out.extend(_collect_returns(s.else_body))
        return out

    ret_exprs = _collect_returns(body)
    if ret_exprs and all(_expr_is_bool(e) for e in ret_exprs):
        return BoolType()
    if any(_expr_is_string(e) for e in ret_exprs):
        return StringType()
    if any(_expr_is_bigint(e) for e in ret_exprs):
        return IntType()

    # Check @ensures mentioning direct `result` truthiness or BigInt/Bool equality
    for ens in spec.ensures:
        if isinstance(ens, Var) and ens.name == "result":
            return BoolType()
        if isinstance(ens, UnaryOp) and ens.op == "!" and isinstance(ens.operand, Var) and ens.operand.name == "result":
            return BoolType()
        if isinstance(ens, BinaryOp) and (
            isinstance(ens.left, Var)
            and ens.left.name == "result"
            and isinstance(ens.right, BoolLit)
            or isinstance(ens.right, Var)
            and ens.right.name == "result"
            and isinstance(ens.left, BoolLit)
        ):
            return BoolType()
        if isinstance(ens, BinaryOp) and ens.op in ("||", "&&", "==>"):
            for side in (ens.left, ens.right):
                if (isinstance(side, Var) and side.name == "result") or (
                    isinstance(side, UnaryOp) and isinstance(side.operand, Var) and side.operand.name == "result"
                ):
                    return BoolType()

    # Check @param types: if every param is IntType (bigint) and mode isn't fp/safeint
    param_map = dict(spec.param_types)
    if param_map and all(isinstance(t, IntType) for t in param_map.values()):
        return IntType()
    if any(_expr_is_fp(e) for e in ret_exprs) or spec.mode in (VerificationMode.FP32, VerificationMode.FP64):
        return PlatformType(PlatformTypeKind.JS_NUMBER)
    return PlatformType(PlatformTypeKind.JS_NUMBER)


def _read_ts_params(
    stream: IndexedCodeStream,
    language: Language,
    spec: ContractSpec | None,
) -> tuple[tuple[Param, ...], str | None]:
    stream.expect("PUNCT", "(")
    if stream.match("PUNCT", ")"):
        return (), None

    override_map = dict(spec.param_types) if spec is not None else {}
    params: list[Param] = []
    unsupported_reason: str | None = None

    while True:
        if stream.match("OP", "..."):
            unsupported_reason = unsupported_reason or "Rest parameters are unsupported."
        if stream.peek().kind in ("PUNCT",) and stream.peek().value in ("{", "["):
            skip_balanced(stream, stream.peek().value, "}" if stream.peek().value == "{" else "]")
            raise ParseError("Destructured parameters are invalid or unsupported syntax here.", line=stream.peek().line)

        name_tok = stream.expect("IDENT", msg="Expected parameter identifier.")
        stream.match("OP", "?")

        parsed_ty: IRType | None = None
        if stream.match("OP", ":"):
            if language is Language.JAVASCRIPT:
                raise ParseError("Type annotations are not valid in JavaScript parameters.", line=name_tok.line)
            parsed_ty = parse_type_tokens(stream, language)
            if parsed_ty is None:
                unsupported_reason = (
                    unsupported_reason or f"Unsupported TypeScript parameter type for {name_tok.value!r}."
                )
                _skip_ts_type_annotation(stream)
        elif language is Language.TYPESCRIPT and name_tok.value not in override_map:
            parsed_ty = PlatformType(PlatformTypeKind.JS_NUMBER)

        if stream.peek().kind == "OP" and stream.peek().value == "=":
            stream.advance()
            # Consume simple default or raise unsupported
            while not stream.at_eof():
                nxt = stream.peek()
                if nxt.kind == "PUNCT" and nxt.value in (",", ")"):
                    break
                if nxt.kind == "PUNCT" and nxt.value in ("(", "[", "{"):
                    skip_balanced(stream, nxt.value, {"(": ")", "[": "]", "{": "}"}[nxt.value])
                else:
                    stream.advance()
            unsupported_reason = unsupported_reason or f"Default parameter value for {name_tok.value!r} is unsupported."

        eff_ty = override_map.get(
            name_tok.value,
            parsed_ty if parsed_ty is not None else PlatformType(PlatformTypeKind.JS_NUMBER),
        )
        params.append(Param(name_tok.value, eff_ty))

        if stream.match("PUNCT", ")"):
            break
        stream.expect("PUNCT", ",", msg="Expected ',' or ')' in parameter list.")
        # Allow trailing comma in modern TypeScript / JavaScript parameter lists
        if stream.match("PUNCT", ")"):
            break

    return tuple(params), unsupported_reason


def parse_typescript(
    source: str,
    *,
    language: Language = Language.TYPESCRIPT,
    source_file: str | None = None,
) -> list[AxiomFunction]:
    """Parse a TypeScript (`.ts`) or JavaScript (`.js`) source file into `AxiomFunction` nodes."""
    if language not in (Language.TYPESCRIPT, Language.JAVASCRIPT):
        raise ValueError(f"Expected TYPESCRIPT or JAVASCRIPT language, got {language!r}.")

    tokens = tokenize(source, single_quote_is_string=True)
    code_only = [t for t in tokens if t.kind not in ("COMMENT", "NEWLINE")]
    check_balanced_delimiters(code_only)
    stream = attach_comments(tokens)
    results: list[AxiomFunction] = []

    while not stream.at_eof():
        tok = stream.peek()
        if tok.kind == "PUNCT" and tok.value == ";":
            stream.advance()
            continue

        spec = stream.parse_attached_contract(stream.pos, language)

        # Skip `import ...` / `type ...` / `interface ...`
        if tok.kind == "IDENT" and tok.value == "import":
            while not stream.at_eof():
                t = stream.advance()
                if t.kind == "PUNCT" and t.value == ";":
                    break
                if t.kind == "IDENT" and t.value in (
                    "export",
                    "function",
                    "async",
                    "const",
                    "let",
                    "var",
                    "type",
                    "interface",
                ):
                    stream.pos -= 1
                    break
            continue

        if tok.kind == "IDENT" and tok.value in ("type", "interface"):
            kw = stream.advance().value
            if kw == "interface":
                while not stream.at_eof() and not (stream.peek().kind == "PUNCT" and stream.peek().value == "{"):
                    stream.advance()
                if stream.peek().kind == "PUNCT" and stream.peek().value == "{":
                    skip_balanced(stream, "{", "}")
            else:
                while not stream.at_eof() and not stream.match("PUNCT", ";"):
                    if stream.peek().kind == "PUNCT" and stream.peek().value == "{":
                        skip_balanced(stream, "{", "}")
                    else:
                        stream.advance()
            continue

        is_exported = False
        if tok.kind == "IDENT" and tok.value == "export":
            stream.advance()
            is_exported = True
            stream.match("IDENT", "default")
            nxt = stream.peek()
            if nxt.kind == "IDENT" and nxt.value in ("type", "interface"):
                continue
            if nxt.kind == "PUNCT" and nxt.value == "{":
                skip_balanced(stream, "{", "}")
                stream.match("PUNCT", ";")
                continue

        is_async = False
        if stream.peek().kind == "IDENT" and stream.peek().value == "async":
            stream.advance()
            is_async = True

        # Function declaration: `function name(...)`
        if stream.peek().kind == "IDENT" and stream.peek().value == "function":
            stream.advance()
            fn_name_tok = stream.expect("IDENT", msg="Expected function name after 'function'.")
            _skip_ts_generic_params(stream)
            params, param_unsupported = _read_ts_params(stream, language, spec)
            ret_ty: IRType | None = None
            ret_unsupported: str | None = None
            if stream.match("OP", ":"):
                if language is Language.JAVASCRIPT:
                    raise ParseError("Return type annotations are not valid in JavaScript.", line=fn_name_tok.line)
                ret_ty = parse_type_tokens(stream, language)
                if ret_ty is None:
                    ret_unsupported = "Unsupported TypeScript return type."
                    _skip_ts_type_annotation(stream)

            if not (stream.peek().kind == "PUNCT" and stream.peek().value == "{"):
                bad = stream.peek()
                raise ParseError(
                    f"Expected '{{' opening function body of {fn_name_tok.value!r}, got {bad.value or bad.kind!r}.",
                    line=bad.line,
                    col=bad.col,
                )

            if spec is None or not spec.is_axiom:
                skip_balanced(stream, "{", "}")
                continue

            stream.expect("PUNCT", "{")
            known_locals = {p.name for p in params}
            body = parse_block(
                stream,
                BlockParseConfig(language, optional_semicolons=True),
                known_locals,
            )
            eff_ret = ret_ty if ret_ty is not None else _infer_js_return_type(spec, body)
            unsupported = (
                "Async JavaScript/TypeScript functions are unsupported."
                if is_async
                else (ret_unsupported or param_unsupported)
            )
            results.append(
                AxiomFunction(
                    name=fn_name_tok.value,
                    language=language,
                    params=params,
                    return_type=eff_ret,
                    requires=spec.requires,
                    ensures=spec.ensures,
                    body=body,
                    mode=spec.mode,
                    declared_platforms=spec.declared_platforms,
                    source_file=source_file,
                    line=fn_name_tok.line,
                    unsupported_reason=unsupported,
                )
            )
            continue

        # Top-level const/let/var or arrow function `export const f = (x: number): number => { ... }`
        if stream.peek().kind == "IDENT" and stream.peek().value in ("const", "let", "var"):
            kw_tok = stream.advance()
            var_tok = stream.expect("IDENT", msg=f"Expected identifier after {kw_tok.value!r}.")
            if stream.match("OP", ":"):
                _skip_ts_type_annotation(stream)
            if stream.match("OP", "="):
                var_async = bool(stream.match("IDENT", "async"))
                if stream.peek().kind == "PUNCT" and stream.peek().value == "(":
                    saved = stream.save()
                    try:
                        params, param_unsupported = _read_ts_params(stream, language, spec)
                        ret_ty = None
                        ret_unsupported = None
                        if stream.match("OP", ":"):
                            ret_ty = parse_type_tokens(stream, language)
                            if ret_ty is None:
                                ret_unsupported = "Unsupported return type annotation."
                                _skip_ts_type_annotation(stream)
                        if stream.match("OP", "=>"):
                            if spec is None or not spec.is_axiom:
                                if stream.peek().kind == "PUNCT" and stream.peek().value == "{":
                                    skip_balanced(stream, "{", "}")
                                else:
                                    while not stream.at_eof() and not stream.match("PUNCT", ";"):
                                        stream.advance()
                                continue
                            if stream.peek().kind == "PUNCT" and stream.peek().value == "{":
                                stream.expect("PUNCT", "{")
                                body = parse_block(
                                    stream,
                                    BlockParseConfig(language, optional_semicolons=True),
                                    {p.name for p in params},
                                )
                            else:
                                from first_ade.provers.polyglot.contracts import ExprParser

                                expr = ExprParser(stream, language, known_locals={p.name for p in params}).parse()
                                stream.match("PUNCT", ";")
                                body = (ReturnStmt(expr),)
                            eff_ret = ret_ty if ret_ty is not None else _infer_js_return_type(spec, body)
                            unsupported = (
                                "Async arrow functions are unsupported."
                                if (is_async or var_async)
                                else (ret_unsupported or param_unsupported)
                            )
                            results.append(
                                AxiomFunction(
                                    name=var_tok.value,
                                    language=language,
                                    params=params,
                                    return_type=eff_ret,
                                    requires=spec.requires,
                                    ensures=spec.ensures,
                                    body=body,
                                    mode=spec.mode,
                                    declared_platforms=spec.declared_platforms,
                                    source_file=source_file,
                                    line=var_tok.line,
                                    unsupported_reason=unsupported,
                                )
                            )
                            continue
                    except ParseError:
                        stream.restore(saved)
            while not stream.at_eof() and not stream.match("PUNCT", ";"):
                if stream.peek().kind == "PUNCT" and stream.peek().value == "{":
                    skip_balanced(stream, "{", "}")
                else:
                    stream.advance()
            continue

        # Fallback: unexpected top-level construct after `export`/`async` or stray token
        bad = stream.peek()
        if is_exported or is_async:
            raise ParseError(
                f"Malformed TypeScript/JavaScript declaration near {bad.value or bad.kind!r}.",
                line=bad.line,
                col=bad.col,
            )
        if tok.kind == "IDENT" and tok.value == "class":
            stream.advance()
            while not stream.at_eof() and not (stream.peek().kind == "PUNCT" and stream.peek().value == "{"):
                stream.advance()
            if stream.peek().kind == "PUNCT" and stream.peek().value == "{":
                skip_balanced(stream, "{", "}")
            if spec is not None and spec.is_axiom:
                results.append(
                    AxiomFunction(
                        name=f"class_{tok.line}",
                        language=language,
                        params=(),
                        return_type=BoolType(),
                        requires=spec.requires,
                        ensures=spec.ensures,
                        body=(),
                        source_file=source_file,
                        line=tok.line,
                        unsupported_reason=(
                            "Top-level class annotations are unsupported; annotate standalone functions."
                        ),
                    )
                )
            continue

        raise ParseError(
            f"Unexpected top-level token {bad.value or bad.kind!r} in {language.value} source.",
            line=bad.line,
            col=bad.col,
        )

    return results
