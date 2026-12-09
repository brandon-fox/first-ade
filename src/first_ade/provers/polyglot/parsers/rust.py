"""Genuine recursive-descent Rust AST frontend for Polyglot Typed IR."""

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

__all__ = ["parse_rust"]


def _skip_rust_generics(stream: IndexedCodeStream) -> None:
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


def _skip_rust_type_tokens(stream: IndexedCodeStream) -> None:
    depth = 0
    while not stream.at_eof():
        tok = stream.peek()
        if depth == 0 and tok.kind == "PUNCT" and tok.value in (",", ")", "{", ";"):
            return
        if tok.kind == "PUNCT" and tok.value in ("(", "["):
            depth += 1
        elif tok.kind == "OP" and tok.value == "<":
            depth += 1
        elif tok.kind == "PUNCT" and tok.value in (")", "]"):
            if depth > 0:
                depth -= 1
            else:
                return
        elif tok.kind == "OP" and tok.value == ">":
            if depth > 0:
                depth -= 1
            else:
                return
        elif tok.kind == "OP" and tok.value == ">>":
            if depth >= 2:
                depth -= 2
            elif depth > 0:
                depth = 0
            else:
                return
        stream.advance()


def _read_rust_params(
    stream: IndexedCodeStream,
    spec: ContractSpec | None,
) -> tuple[tuple[Param, ...], str | None]:
    stream.expect("PUNCT", "(")
    if stream.match("PUNCT", ")"):
        return (), None

    override_map = dict(spec.param_types) if spec is not None else {}
    params: list[Param] = []
    unsupported_reason: str | None = None

    while True:
        if stream.match("PUNCT", ")"):
            break

        # Skip optional `&` `[mut]` `self` cleanly as unsupported
        if (stream.peek().kind == "OP" and stream.peek().value == "&") or (
            stream.peek().kind == "IDENT" and stream.peek().value == "self"
        ):
            unsupported_reason = unsupported_reason or "Method 'self' receivers are unsupported in Rust axioms."
            while not stream.at_eof() and not (stream.peek().kind == "PUNCT" and stream.peek().value in (",", ")")):
                stream.advance()
            if stream.match("PUNCT", ")"):
                break
            stream.expect("PUNCT", ",")
            continue

        stream.match("IDENT", "mut")
        name_tok = stream.expect("IDENT", msg="Expected Rust parameter identifier.")
        stream.expect("OP", ":", msg=f"Expected ':' after Rust parameter {name_tok.value!r}.")

        parsed_ty = parse_type_tokens(stream, Language.RUST)
        if parsed_ty is None:
            bad_t = stream.peek()
            unsupported_reason = unsupported_reason or (
                f"Unsupported Rust parameter type near {bad_t.value or bad_t.kind!r}."
            )
            _skip_rust_type_tokens(stream)

        eff_ty = override_map.get(name_tok.value, parsed_ty if parsed_ty is not None else BoolType())
        params.append(Param(name_tok.value, eff_ty))

        if stream.match("PUNCT", ")"):
            break
        stream.expect("PUNCT", ",", msg="Expected ',' or ')' between Rust parameters.")

    return tuple(params), unsupported_reason


def parse_rust(source: str, *, source_file: str | None = None) -> list[AxiomFunction]:
    """Parse a Rust `.rs` source file into canonical `AxiomFunction` IR nodes."""
    tokens = tokenize(source, allow_rust_lifetimes=True)
    code_only: list[Token] = [t for t in tokens if t.kind not in ("COMMENT", "NEWLINE")]
    check_balanced_delimiters(code_only)
    stream = attach_comments(tokens)
    results: list[AxiomFunction] = []

    while not stream.at_eof():
        tok = stream.peek()
        if tok.kind == "PUNCT" and tok.value == ";":
            stream.advance()
            continue

        spec = stream.parse_attached_contract(stream.pos, Language.RUST)

        # Skip outer attributes `#[...]` / `#![...]` while carrying spec across them
        while stream.peek().kind == "PUNCT" and stream.peek().value == "#":
            cur_spec = stream.parse_attached_contract(stream.pos, Language.RUST)
            if cur_spec is not None and cur_spec.is_axiom:
                spec = cur_spec
            stream.advance()
            stream.match("OP", "!")
            if stream.peek().kind == "PUNCT" and stream.peek().value == "[":
                skip_balanced(stream, "[", "]")
            else:
                raise ParseError("Malformed Rust attribute starting with '#'.", line=tok.line, col=tok.col)

        if stream.at_eof():
            break

        # Top-level non-function items: `use`, `const`, `static`, `type`, `struct`, `enum`, `trait`, `impl`, `mod`
        cur = stream.peek()
        if cur.kind == "IDENT" and cur.value in (
            "use",
            "type",
            "static",
            "struct",
            "enum",
            "trait",
            "impl",
            "mod",
            "macro_rules",
        ):
            kw = stream.advance().value
            while not stream.at_eof():
                nxt = stream.peek()
                if nxt.kind == "PUNCT" and nxt.value == ";":
                    stream.advance()
                    break
                if nxt.kind == "PUNCT" and nxt.value == "{":
                    skip_balanced(stream, "{", "}")
                    break
                stream.advance()
            if spec is not None and spec.is_axiom:
                raise ParseError(f"@axiom cannot annotate Rust {kw!r}; expected 'fn'.", line=cur.line)
            continue

        # Modifiers: `pub [(crate|super)]` `async` `unsafe` `const` `extern ["C"]`
        is_async = False
        is_unsafe = False
        saw_pub = False
        while not stream.at_eof():
            t = stream.peek()
            cur_spec = stream.parse_attached_contract(stream.pos, Language.RUST)
            if cur_spec is not None and cur_spec.is_axiom:
                spec = cur_spec
            if t.kind == "IDENT" and t.value == "pub":
                saw_pub = True
                stream.advance()
                if stream.peek().kind == "PUNCT" and stream.peek().value == "(":
                    skip_balanced(stream, "(", ")")
                continue
            if t.kind == "IDENT" and t.value == "async":
                is_async = True
                stream.advance()
                continue
            if t.kind == "IDENT" and t.value == "unsafe":
                is_unsafe = True
                stream.advance()
                continue
            if t.kind == "IDENT" and t.value == "const":
                # Only a modifier if followed by `fn` or `unsafe` or `extern`
                nxt1 = stream.peek(1)
                if nxt1.kind == "IDENT" and nxt1.value in ("fn", "unsafe", "extern"):
                    stream.advance()
                    continue
                break
            if t.kind == "IDENT" and t.value == "extern":
                stream.advance()
                if stream.peek().kind == "STRING":
                    stream.advance()
                continue
            break

        cur = stream.peek()
        # `pub const X: i32 = 1;` / `pub struct ...` etc.
        if cur.kind == "IDENT" and cur.value in ("const", "use", "type", "static", "struct", "enum", "trait", "mod"):
            while not stream.at_eof():
                nxt = stream.peek()
                if nxt.kind == "PUNCT" and nxt.value == ";":
                    stream.advance()
                    break
                if nxt.kind == "PUNCT" and nxt.value == "{":
                    skip_balanced(stream, "{", "}")
                    break
                stream.advance()
            continue

        if cur.kind == "IDENT" and cur.value == "fn":
            stream.advance()
            fn_tok = stream.expect("IDENT", msg="Expected Rust function name after 'fn'.")
            _skip_rust_generics(stream)

            if stream.peek().kind != "PUNCT" or stream.peek().value != "(":
                bad = stream.peek()
                raise ParseError(
                    f"Expected '(' after Rust function name {fn_tok.value!r}, got {bad.value or bad.kind!r}.",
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
                    if nxt.kind == "PUNCT" and nxt.value == ";":
                        stream.advance()
                        break
                    stream.advance()
                continue

            params, param_unsupported = _read_rust_params(stream, spec)
            ret_ty: IRType | None = None
            ret_unsupported: str | None = None
            if stream.match("OP", "->"):
                ret_ty = parse_type_tokens(stream, Language.RUST)
                if ret_ty is None:
                    bad_rt = stream.peek()
                    ret_unsupported = f"Unsupported Rust return type near {bad_rt.value or bad_rt.kind!r}."
                    _skip_rust_type_tokens(stream)
            else:
                ret_unsupported = "Rust functions without an explicit scalar return type are unsupported."

            while stream.peek().kind == "IDENT" and stream.peek().value == "where":
                while not stream.at_eof() and not (stream.peek().kind == "PUNCT" and stream.peek().value == "{"):
                    stream.advance()

            if not (stream.peek().kind == "PUNCT" and stream.peek().value == "{"):
                bad = stream.peek()
                raise ParseError(
                    f"Expected '{{' opening Rust function {fn_tok.value!r}, got {bad.value or bad.kind!r}.",
                    line=bad.line,
                    col=bad.col,
                )

            stream.expect("PUNCT", "{")
            known_locals = {p.name for p in params}
            body = parse_block(
                stream,
                BlockParseConfig(
                    Language.RUST,
                    optional_semicolons=False,
                    allow_rust_tail=True,
                    if_requires_parens=False,
                ),
                known_locals,
            )
            unsupported = (
                "Async Rust functions are unsupported."
                if is_async
                else ("Unsafe Rust functions are unsupported." if is_unsafe else (ret_unsupported or param_unsupported))
            )
            results.append(
                AxiomFunction(
                    name=fn_tok.value,
                    language=Language.RUST,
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

        if saw_pub or is_async or is_unsafe:
            raise ParseError(
                f"Malformed Rust item after modifier near {cur.value or cur.kind!r}.", line=cur.line, col=cur.col
            )

        raise ParseError(f"Unexpected top-level Rust token {cur.value or cur.kind!r}.", line=cur.line, col=cur.col)

    return results
