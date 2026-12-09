"""Genuine recursive-descent Go AST frontend for Polyglot Typed IR."""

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

__all__ = ["parse_go"]


def _skip_go_type_tokens(stream: IndexedCodeStream) -> None:
    while not stream.at_eof():
        tok = stream.peek()
        if tok.kind == "PUNCT" and tok.value in (",", ")", "{", ";"):
            return
        if tok.kind == "PUNCT" and tok.value == "[":
            skip_balanced(stream, "[", "]")
            continue
        if tok.kind == "PUNCT" and tok.value == "(":
            skip_balanced(stream, "(", ")")
            continue
        if tok.kind == "IDENT" and tok.value in ("struct", "interface", "map", "func"):
            stream.advance()
            if stream.peek().kind == "PUNCT" and stream.peek().value == "{":
                skip_balanced(stream, "{", "}")
            elif tok.value == "map" and stream.peek().kind == "PUNCT" and stream.peek().value == "[":
                skip_balanced(stream, "[", "]")
            continue
        if tok.kind == "OP" and tok.value in ("*", "<-", "..."):
            stream.advance()
            continue
        if tok.kind == "IDENT":
            stream.advance()
            if stream.match("OP", "."):
                stream.expect("IDENT")
            continue
        return


def _read_go_params(
    stream: IndexedCodeStream,
    spec: ContractSpec | None,
) -> tuple[tuple[Param, ...], str | None]:
    stream.expect("PUNCT", "(")
    if stream.match("PUNCT", ")"):
        return (), None

    override_map = dict(spec.param_types) if spec is not None else {}
    grouped_names: list[list[str]] = []
    grouped_types: list[IRType | None] = []
    unsupported_reason: str | None = None

    while True:
        # In Go: `(a, b int64, c int32)` or `(x int32)`
        names_in_group: list[str] = []
        while True:
            n_tok = stream.expect("IDENT", msg="Expected Go parameter name.")
            names_in_group.append(n_tok.value)
            if not stream.match("PUNCT", ","):
                break
            # Distinguish `a, b int64` vs `a int32, b int32`: in the latter,
            # after `a` is `int32` (not `,`), so inner loop stops right after `a`.
            continue

        # Parse shared type for names_in_group (required in Go parameter declarations)
        t_tok = stream.peek()
        if t_tok.kind == "PUNCT" and t_tok.value in (")", "{"):
            raise ParseError(
                f"Expected Go parameter type after {names_in_group[-1]!r}.", line=t_tok.line, col=t_tok.col
            )

        parsed_ty = parse_type_tokens(stream, Language.GO)
        if parsed_ty is None:
            if stream.peek().kind == "OP" and stream.peek().value == "...":
                unsupported_reason = unsupported_reason or "Variadic Go parameters are unsupported."
            else:
                unsupported_reason = (
                    unsupported_reason or f"Unsupported Go parameter type near {t_tok.value or t_tok.kind!r}."
                )
            _skip_go_type_tokens(stream)

        grouped_names.append(names_in_group)
        grouped_types.append(parsed_ty)

        if stream.match("PUNCT", ")"):
            break
        stream.expect("PUNCT", ",", msg="Expected ',' or ')' between Go parameter groups.")
        # Allow Go trailing comma before `)`
        if stream.match("PUNCT", ")"):
            break

    params: list[Param] = []
    for names_group, g_ty in zip(grouped_names, grouped_types, strict=True):
        for pname in names_group:
            eff_ty = override_map.get(pname, g_ty if g_ty is not None else BoolType())
            params.append(Param(pname, eff_ty))

    return tuple(params), unsupported_reason


def _read_go_return_type(stream: IndexedCodeStream) -> tuple[IRType | None, str | None]:
    tok = stream.peek()
    if tok.kind == "PUNCT" and tok.value == "{":
        return None, "Go functions without a scalar return value are unsupported."

    if tok.kind == "PUNCT" and tok.value == "(":
        # Parenthesized return signature: single `(res T)` vs multi-return `(T, error)`
        skip_balanced(stream, "(", ")")
        return None, "Multiple or parenthesized Go return values are unsupported."

    parsed_ty = parse_type_tokens(stream, Language.GO)
    if parsed_ty is None:
        raw_t = tok.value or tok.kind
        _skip_go_type_tokens(stream)
        return None, f"Unsupported Go return type near {raw_t!r}."
    return parsed_ty, None


def _consume_go_decl_to_next_top(stream: IndexedCodeStream, start_line: int) -> None:
    """Skip top-level import/const/var/type declarations until the next line or braced block."""
    while not stream.at_eof():
        tok = stream.peek()
        if tok.kind == "PUNCT" and tok.value == ";":
            stream.advance()
            return
        if tok.kind == "PUNCT" and tok.value == "(":
            skip_balanced(stream, "(", ")")
            return
        if tok.kind == "PUNCT" and tok.value == "{":
            skip_balanced(stream, "{", "}")
            return
        if (
            tok.line > start_line
            and tok.kind == "IDENT"
            and tok.value in ("package", "import", "const", "var", "type", "func")
        ):
            return
        cur = stream.advance()
        if cur.line > start_line and stream.peek().line > cur.line:
            # Handle single-line declarations followed cleanly by EOF or next decl
            nxt = stream.peek()
            if nxt.kind == "IDENT" and nxt.value in ("import", "const", "var", "type", "func"):
                return


def parse_go(source: str, *, source_file: str | None = None) -> list[AxiomFunction]:
    """Parse a Go `.go` source file into canonical `AxiomFunction` nodes."""
    tokens = tokenize(source, backtick_is_raw_string=True)
    code_only: list[Token] = [t for t in tokens if t.kind not in ("COMMENT", "NEWLINE")]
    check_balanced_delimiters(code_only)
    if len(code_only) <= 1:
        return []

    stream = attach_comments(tokens)
    results: list[AxiomFunction] = []

    # Go requires a `package <ident>` header on non-empty files
    if not stream.match("IDENT", "package"):
        first = stream.peek()
        raise ParseError("Go file must start with a 'package' declaration.", line=first.line, col=first.col)
    pkg_tok = stream.expect("IDENT", msg="Expected package name after 'package'.")
    stream.match("PUNCT", ";")

    while not stream.at_eof():
        tok = stream.peek()
        if tok.kind == "PUNCT" and tok.value == ";":
            stream.advance()
            continue

        spec = stream.parse_attached_contract(stream.pos, Language.GO)

        if tok.kind == "IDENT" and tok.value in ("import", "const", "var", "type"):
            kw_tok = stream.advance()
            _consume_go_decl_to_next_top(stream, kw_tok.line)
            if spec is not None and spec.is_axiom:
                raise ParseError(f"@axiom must annotate a Go 'func', not {kw_tok.value!r}.", line=kw_tok.line)
            continue

        if tok.kind == "IDENT" and tok.value == "func":
            stream.advance()
            # Optional method receiver: `func (r *Recv) Name(...)`
            has_receiver = False
            if stream.peek().kind == "PUNCT" and stream.peek().value == "(":
                has_receiver = True
                skip_balanced(stream, "(", ")")

            fn_tok = stream.expect("IDENT", msg="Expected Go function name after 'func'.")
            # Optional Go 1.18+ generic type parameters `[T any]`
            if stream.peek().kind == "PUNCT" and stream.peek().value == "[":
                skip_balanced(stream, "[", "]")

            if stream.peek().kind != "PUNCT" or stream.peek().value != "(":
                bad = stream.peek()
                raise ParseError(
                    f"Expected '(' after Go function name {fn_tok.value!r}, got {bad.value or bad.kind!r}.",
                    line=bad.line,
                    col=bad.col,
                )

            if spec is None or not spec.is_axiom:
                skip_balanced(stream, "(", ")")
                while not stream.at_eof():
                    nxt = stream.peek()
                    if nxt.kind == "PUNCT" and nxt.value == "{":
                        skip_balanced(stream, "{", "}")
                        break
                    if nxt.kind == "PUNCT" and nxt.value in ("(", "["):
                        skip_balanced(stream, nxt.value, ")" if nxt.value == "(" else "]")
                        continue
                    if nxt.kind == "IDENT" and nxt.value == "func" and nxt.line > fn_tok.line:
                        break
                    if nxt.kind == "PUNCT" and nxt.value == ";":
                        stream.advance()
                        break
                    stream.advance()
                continue

            params, param_unsupported = _read_go_params(stream, spec)
            ret_ty, ret_unsupported = _read_go_return_type(stream)
            if not (stream.peek().kind == "PUNCT" and stream.peek().value == "{"):
                bad = stream.peek()
                raise ParseError(
                    f"Expected '{{' opening Go function {fn_tok.value!r}, got {bad.value or bad.kind!r}.",
                    line=bad.line,
                    col=bad.col,
                )
            stream.expect("PUNCT", "{")
            known_locals = {p.name for p in params}
            body = parse_block(
                stream,
                BlockParseConfig(
                    Language.GO,
                    optional_semicolons=True,
                    if_requires_parens=False,
                ),
                known_locals,
            )
            unsupported = (
                "Go methods with struct receivers are unsupported."
                if has_receiver
                else (ret_unsupported or param_unsupported)
            )
            results.append(
                AxiomFunction(
                    name=fn_tok.value,
                    language=Language.GO,
                    params=params,
                    return_type=ret_ty if ret_ty is not None else BoolType(),
                    requires=spec.requires,
                    ensures=spec.ensures,
                    body=body,
                    mode=spec.mode,
                    declared_platforms=spec.declared_platforms,
                    source_file=source_file,
                    line=fn_tok.line,
                    unsupported_reason=unsupported,
                )
            )
            continue

        raise ParseError(
            f"Unexpected top-level Go token {tok.value or tok.kind!r} in package {pkg_tok.value!r}.",
            line=tok.line,
            col=tok.col,
        )

    return results
