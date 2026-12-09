"""Genuine recursive-descent C and C++ AST frontend for Polyglot Typed IR."""

from __future__ import annotations

from first_ade.provers.polyglot.contracts import ContractSpec, parse_type_tokens
from first_ade.provers.polyglot.ir import (
    AxiomFunction,
    BoolType,
    IRType,
    Language,
    Param,
)
from first_ade.provers.polyglot.lexer import ParseError, Token, tokenize
from first_ade.provers.polyglot.parsers._common import (
    BlockParseConfig,
    IndexedCodeStream,
    attach_comments,
    check_balanced_delimiters,
    parse_block,
    skip_balanced,
)

__all__ = ["parse_c_cpp"]

_C_FUNC_MODIFIERS = frozenset({"static", "inline", "constexpr", "extern", "virtual", "explicit"})


def _skip_c_param_type_tail(stream: IndexedCodeStream) -> None:
    while not stream.at_eof():
        tok = stream.peek()
        if tok.kind == "PUNCT" and tok.value in (",", ")"):
            return
        if tok.kind == "OP" and tok.value in ("*", "&"):
            stream.advance()
            continue
        if tok.kind == "PUNCT" and tok.value in ("[", "("):
            skip_balanced(stream, tok.value, "]" if tok.value == "[" else ")")
            continue
        if tok.kind == "OP" and tok.value == "<":
            depth = 1
            stream.advance()
            while not stream.at_eof() and depth > 0:
                t = stream.advance()
                if t.kind == "OP" and t.value == "<":
                    depth += 1
                elif t.kind == "OP" and t.value == ">":
                    depth -= 1
                elif t.kind == "OP" and t.value == ">>":
                    depth -= 2
                    if depth < 0:
                        depth = 0
            continue
        break


def _read_c_params(
    stream: IndexedCodeStream,
    language: Language,
    spec: ContractSpec | None,
) -> tuple[tuple[Param, ...], str | None]:
    stream.expect("PUNCT", "(")
    if stream.match("PUNCT", ")"):
        return (), None
    # Handle C `(void)` empty parameter list
    if (
        stream.peek().kind == "IDENT"
        and stream.peek().value == "void"
        and stream.peek(1).kind == "PUNCT"
        and stream.peek(1).value == ")"
    ):
        stream.advance()
        stream.advance()
        return (), None

    override_map = dict(spec.param_types) if spec is not None else {}
    params: list[Param] = []
    unsupported_reason: str | None = None

    while True:
        if stream.match("OP", "..."):
            unsupported_reason = unsupported_reason or "Variadic C/C++ parameters are unsupported."
            stream.expect("PUNCT", ")")
            break

        p_start = stream.peek()
        parsed_ty = parse_type_tokens(stream, language)
        if parsed_ty is None:
            if p_start.kind != "IDENT":
                raise ParseError(
                    f"Malformed C/C++ parameter starting near {p_start.value or p_start.kind!r}.",
                    line=p_start.line,
                    col=p_start.col,
                )
            # Consume unknown type up to parameter identifier
            stream.advance()
            _skip_c_param_type_tail(stream)
            unsupported_reason = unsupported_reason or f"Unsupported C/C++ parameter type near {p_start.value!r}."

        # Reject pointers (`int *p`) on unsupported types cleanly while still reading name
        while stream.peek().kind == "OP" and stream.peek().value in ("*", "&"):
            stream.advance()
            parsed_ty = None
            unsupported_reason = unsupported_reason or "Unsupported C/C++ pointer or reference parameter."

        name_tok = stream.expect("IDENT", msg="Expected C/C++ parameter identifier.")
        while stream.peek().kind == "PUNCT" and stream.peek().value == "[":
            skip_balanced(stream, "[", "]")
            parsed_ty = None
            unsupported_reason = unsupported_reason or "Unsupported C/C++ array parameter."

        eff_ty = override_map.get(name_tok.value, parsed_ty if parsed_ty is not None else BoolType())
        params.append(Param(name_tok.value, eff_ty))

        if stream.match("PUNCT", ")"):
            break
        stream.expect("PUNCT", ",", msg="Expected ',' or ')' between C/C++ parameters.")

    return tuple(params), unsupported_reason


def _scan_c_cpp_scope(
    stream: IndexedCodeStream,
    *,
    language: Language,
    in_namespace: bool,
    source_file: str | None,
    results: list[AxiomFunction],
) -> None:
    while not stream.at_eof():
        tok = stream.peek()
        if in_namespace and tok.kind == "PUNCT" and tok.value == "}":
            stream.advance()
            return

        if tok.kind == "PREPROC":
            stream.advance()
            continue

        if tok.kind == "PUNCT" and tok.value == ";":
            stream.advance()
            continue

        spec = stream.parse_attached_contract(stream.pos, language)

        # Skip `using ...;` and `typedef ...;`
        if tok.kind == "IDENT" and tok.value in ("using", "typedef"):
            kw = stream.advance().value
            while not stream.at_eof():
                nxt = stream.peek()
                if nxt.kind == "PUNCT" and nxt.value == ";":
                    stream.advance()
                    break
                if nxt.kind == "PUNCT" and nxt.value == "{":
                    skip_balanced(stream, "{", "}")
                else:
                    stream.advance()
            if spec is not None and spec.is_axiom:
                raise ParseError(f"@axiom cannot annotate C/C++ {kw!r} declaration.", line=tok.line)
            continue

        # `namespace [name] { ... }`
        if tok.kind == "IDENT" and tok.value == "namespace":
            stream.advance()
            if stream.peek().kind == "IDENT":
                stream.advance()
            stream.expect("PUNCT", "{", msg="Expected '{' opening C++ namespace.")
            _scan_c_cpp_scope(
                stream,
                language=language,
                in_namespace=True,
                source_file=source_file,
                results=results,
            )
            continue

        # `template <...>` skipping
        if tok.kind == "IDENT" and tok.value == "template":
            t_tok = stream.advance()
            if stream.match("OP", "<"):
                depth = 1
                while not stream.at_eof() and depth > 0:
                    c = stream.advance()
                    if c.kind == "OP" and c.value == "<":
                        depth += 1
                    elif c.kind == "OP" and c.value == ">":
                        depth -= 1
                    elif c.kind == "OP" and c.value == ">>":
                        depth -= 2
                        if depth < 0:
                            depth = 0
            if spec is not None and spec.is_axiom:
                raise ParseError("@axiom templates are unsupported.", line=t_tok.line)
            continue

        # `struct` / `class` / `enum` / `union` declarations
        if tok.kind == "IDENT" and tok.value in ("struct", "class", "enum", "union"):
            kw_tok = stream.advance()
            while not stream.at_eof():
                nxt = stream.peek()
                if nxt.kind == "PUNCT" and nxt.value == ";":
                    stream.advance()
                    break
                if nxt.kind == "PUNCT" and nxt.value == "{":
                    skip_balanced(stream, "{", "}")
                    stream.match("PUNCT", ";")
                    break
                stream.advance()
            if spec is not None and spec.is_axiom:
                results.append(
                    AxiomFunction(
                        name=f"{kw_tok.value}_{kw_tok.line}",
                        language=language,
                        params=(),
                        return_type=BoolType(),
                        requires=spec.requires,
                        ensures=spec.ensures,
                        body=(),
                        mode=spec.mode,
                        declared_platforms=spec.declared_platforms,
                        source_file=source_file,
                        line=kw_tok.line,
                        unsupported_reason=f"Annotated C/C++ {kw_tok.value} definitions are unsupported.",
                    )
                )
            continue

        # Consume modifiers (`static`, `inline`, `constexpr`, `extern "C"`, ...) carrying spec
        while not stream.at_eof():
            t = stream.peek()
            cur_spec = stream.parse_attached_contract(stream.pos, language)
            if cur_spec is not None and cur_spec.is_axiom:
                spec = cur_spec
            if t.kind == "IDENT" and t.value in _C_FUNC_MODIFIERS:
                stream.advance()
                if t.value == "extern" and stream.peek().kind == "STRING":
                    stream.advance()
                    if stream.peek().kind == "PUNCT" and stream.peek().value == "{":
                        stream.expect("PUNCT", "{")
                        _scan_c_cpp_scope(
                            stream,
                            language=language,
                            in_namespace=True,
                            source_file=source_file,
                            results=results,
                        )
                        continue
                continue
            break

        if stream.at_eof() or (in_namespace and stream.peek().kind == "PUNCT" and stream.peek().value == "}"):
            continue

        # Expect return type + declarator name
        ret_start = stream.peek()
        ret_ty: IRType | None = parse_type_tokens(stream, language)
        ret_unsupported: str | None = None
        if ret_ty is None:
            if ret_start.kind != "IDENT":
                raise ParseError(
                    f"Malformed C/C++ top-level declaration starting at {ret_start.value or ret_start.kind!r}.",
                    line=ret_start.line,
                    col=ret_start.col,
                )
            stream.advance()
            ret_unsupported = f"Unsupported C/C++ return type {ret_start.value!r}."

        while stream.peek().kind == "OP" and stream.peek().value in ("*", "&"):
            stream.advance()
            ret_ty = None
            ret_unsupported = "Unsupported C/C++ pointer or reference return type."

        fn_tok = stream.expect("IDENT", msg="Expected C/C++ function or global identifier.")

        # Global variable or forward declaration?
        if stream.peek().kind != "PUNCT" or stream.peek().value != "(":
            while not stream.at_eof() and not stream.match("PUNCT", ";"):
                if stream.peek().kind == "PUNCT" and stream.peek().value == "{":
                    skip_balanced(stream, "{", "}")
                else:
                    stream.advance()
            if spec is not None and spec.is_axiom:
                raise ParseError("@axiom must annotate a C/C++ function definition.", line=fn_tok.line)
            continue

        if spec is None or not spec.is_axiom:
            skip_balanced(stream, "(", ")")
            while (
                not stream.at_eof()
                and stream.peek().kind == "IDENT"
                and stream.peek().value in ("const", "noexcept", "override")
            ):
                stream.advance()
            if stream.match("PUNCT", ";"):
                continue
            if stream.peek().kind == "PUNCT" and stream.peek().value == "{":
                skip_balanced(stream, "{", "}")
                continue
            bad = stream.peek()
            raise ParseError(
                f"Expected '{{' or ';' after C/C++ function signature {fn_tok.value!r}, got {bad.value or bad.kind!r}.",
                line=bad.line,
                col=bad.col,
            )

        # Full `@axiom` C/C++ function definition
        params, param_unsupported = _read_c_params(stream, language, spec)
        while not stream.at_eof() and stream.peek().kind == "IDENT" and stream.peek().value in ("const", "noexcept"):
            stream.advance()

        if stream.match("PUNCT", ";"):
            results.append(
                AxiomFunction(
                    name=fn_tok.value,
                    language=language,
                    params=params,
                    return_type=ret_ty if ret_ty is not None else BoolType(),
                    requires=spec.requires,
                    ensures=spec.ensures,
                    body=(),
                    mode=spec.mode,
                    declared_platforms=spec.declared_platforms,
                    source_file=source_file,
                    line=fn_tok.line,
                    unsupported_reason="Annotated C/C++ declaration has no function body.",
                )
            )
            continue

        if not (stream.peek().kind == "PUNCT" and stream.peek().value == "{"):
            bad = stream.peek()
            raise ParseError(
                f"Expected '{{' opening C/C++ function {fn_tok.value!r}, got {bad.value or bad.kind!r}.",
                line=bad.line,
                col=bad.col,
            )

        stream.expect("PUNCT", "{")
        known_locals = {p.name for p in params}
        body = parse_block(stream, BlockParseConfig(language, optional_semicolons=False), known_locals)
        results.append(
            AxiomFunction(
                name=fn_tok.value,
                language=language,
                params=params,
                return_type=ret_ty if ret_ty is not None else BoolType(),
                requires=spec.requires,
                ensures=spec.ensures,
                body=body,
                mode=spec.mode,
                declared_platforms=spec.declared_platforms,
                source_file=source_file,
                line=fn_tok.line,
                unsupported_reason=ret_unsupported or param_unsupported,
            )
        )


def parse_c_cpp(
    source: str,
    *,
    language: Language = Language.C,
    source_file: str | None = None,
) -> list[AxiomFunction]:
    """Parse a C/C++ (`.c`, `.h`, `.cpp`, `.cc`, `.hpp`) source file into `AxiomFunction` IR."""
    if language not in (Language.C, Language.CPP):
        raise ValueError(f"Expected C or CPP language, got {language!r}.")
    tokens = tokenize(source, c_preprocessor=True)
    code_only: list[Token] = [t for t in tokens if t.kind not in ("COMMENT", "NEWLINE", "PREPROC")]
    check_balanced_delimiters(code_only)
    stream = attach_comments(tokens)
    results: list[AxiomFunction] = []
    _scan_c_cpp_scope(stream, language=language, in_namespace=False, source_file=source_file, results=results)
    return results
