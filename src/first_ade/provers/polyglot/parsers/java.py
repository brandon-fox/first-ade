"""Genuine recursive-descent Java AST frontend for Polyglot Typed IR."""

from __future__ import annotations

from first_ade.provers.polyglot.contracts import ContractSpec, parse_type_tokens
from first_ade.provers.polyglot.ir import (
    AxiomFunction,
    BoolType,
    IRType,
    Language,
    Param,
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

__all__ = ["parse_java"]

_JAVA_MODIFIERS = frozenset(
    {
        "public",
        "private",
        "protected",
        "static",
        "final",
        "abstract",
        "synchronized",
        "native",
        "strictfp",
        "default",
        "sealed",
        "non-sealed",
    }
)
_JAVA_TYPE_CONTAINERS = frozenset({"class", "interface", "enum", "record"})


def _skip_annotation(stream: IndexedCodeStream) -> None:
    stream.expect("PUNCT", "@")
    stream.expect("IDENT", msg="Expected annotation name after '@'.")
    while stream.match("OP", "."):
        stream.expect("IDENT")
    if stream.peek().kind == "PUNCT" and stream.peek().value == "(":
        skip_balanced(stream, "(", ")")


def _skip_generic_params(stream: IndexedCodeStream) -> None:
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


def _read_java_params(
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
        while stream.peek().kind == "PUNCT" and stream.peek().value == "@":
            _skip_annotation(stream)
        while stream.peek().kind == "IDENT" and stream.peek().value == "final":
            stream.advance()

        p_tok = stream.peek()
        parsed_ty = parse_type_tokens(stream, Language.JAVA)
        if parsed_ty is None:
            # Skip unknown parameter type name up to param identifier
            if p_tok.kind != "IDENT":
                raise ParseError(
                    f"Malformed Java parameter starting at {p_tok.value or p_tok.kind!r}.",
                    line=p_tok.line,
                    col=p_tok.col,
                )
            raw_type_tok = stream.advance()
            _skip_generic_params(stream)
            while stream.peek().kind == "PUNCT" and stream.peek().value == "[":
                skip_balanced(stream, "[", "]")
            if stream.peek().kind == "OP" and stream.peek().value == "...":
                stream.advance()
            unsupported_reason = unsupported_reason or f"Unsupported Java parameter type {raw_type_tok.value!r}."
        else:
            if stream.peek().kind == "PUNCT" and stream.peek().value == "[":
                skip_balanced(stream, "[", "]")
                parsed_ty = None
                unsupported_reason = unsupported_reason or "Unsupported Java array parameter type."
            elif stream.peek().kind == "OP" and stream.peek().value == "...":
                stream.advance()
                parsed_ty = None
                unsupported_reason = unsupported_reason or "Unsupported Java varargs parameter."

        name_tok = stream.expect("IDENT", msg="Expected Java parameter name.")
        # Also allow trailing C-style brackets `int a[]`
        while stream.peek().kind == "PUNCT" and stream.peek().value == "[":
            skip_balanced(stream, "[", "]")
            unsupported_reason = unsupported_reason or "Unsupported Java array parameter."

        eff_ty = override_map.get(name_tok.value, parsed_ty if parsed_ty is not None else BoolType())
        params.append(Param(name_tok.value, eff_ty))

        if stream.match("PUNCT", ")"):
            break
        stream.expect("PUNCT", ",", msg="Expected ',' or ')' between Java parameters.")

    return tuple(params), unsupported_reason


def _scan_java_scope(
    stream: IndexedCodeStream,
    *,
    in_class: bool,
    class_name: str,
    source_file: str | None,
    results: list[tuple[str, AxiomFunction]],
) -> None:
    while not stream.at_eof():
        tok = stream.peek()
        if in_class and tok.kind == "PUNCT" and tok.value == "}":
            stream.advance()
            return

        if tok.kind == "PUNCT" and tok.value == ";":
            stream.advance()
            continue

        # Capture contract comments attached at start of member/declaration (before annotations/modifiers)
        header_start_pos = stream.pos
        spec = stream.parse_attached_contract(header_start_pos, Language.JAVA)

        # Top-level package / import
        if not in_class and tok.kind == "IDENT" and tok.value in ("package", "import"):
            while not stream.at_eof() and not stream.match("PUNCT", ";"):
                if stream.peek().kind == "PUNCT" and stream.peek().value in ("{", "}"):
                    raise ParseError("Expected ';' ending package/import statement.", line=tok.line, col=tok.col)
                stream.advance()
            continue

        # Skip leading annotations (`@Override`, etc.) and modifiers (`public static ...`),
        # collecting the closest @axiom contract if one appeared between modifiers or before them.
        seen_modifiers: list[str] = []
        while not stream.at_eof():
            cur_tok = stream.peek()
            if cur_tok.kind == "PUNCT" and cur_tok.value == "@":
                cur_spec = stream.parse_attached_contract(stream.pos, Language.JAVA)
                if cur_spec is not None and cur_spec.is_axiom:
                    spec = cur_spec
                _skip_annotation(stream)
                continue
            if cur_tok.kind == "IDENT" and cur_tok.value in _JAVA_MODIFIERS:
                cur_spec = stream.parse_attached_contract(stream.pos, Language.JAVA)
                if cur_spec is not None and cur_spec.is_axiom:
                    spec = cur_spec
                seen_modifiers.append(stream.advance().value)
                continue
            break

        cur = stream.peek()
        if cur.kind == "EOF" or (in_class and cur.kind == "PUNCT" and cur.value == "}"):
            if seen_modifiers:
                raise ParseError("Unexpected trailing Java modifiers.", line=cur.line, col=cur.col)
            continue

        # Static/instance initializer block `{ ... }`
        if in_class and cur.kind == "PUNCT" and cur.value == "{":
            skip_balanced(stream, "{", "}")
            continue

        # Nested or top-level class / interface / enum / record
        if cur.kind == "IDENT" and cur.value in _JAVA_TYPE_CONTAINERS:
            stream.advance()
            cname_tok = stream.expect("IDENT", msg="Expected Java type identifier.")
            _skip_generic_params(stream)
            if cur.value == "record" and stream.peek().kind == "PUNCT" and stream.peek().value == "(":
                skip_balanced(stream, "(", ")")
            while not stream.at_eof() and not (stream.peek().kind == "PUNCT" and stream.peek().value == "{"):
                if stream.peek().kind == "PUNCT" and stream.peek().value == ";":
                    raise ParseError("Expected '{' opening Java class body.", line=cname_tok.line, col=cname_tok.col)
                stream.advance()
            stream.expect("PUNCT", "{", msg="Expected '{' opening Java class body.")
            _scan_java_scope(
                stream,
                in_class=True,
                class_name=cname_tok.value,
                source_file=source_file,
                results=results,
            )
            continue

        if not in_class:
            raise ParseError(
                f"Unexpected top-level Java construct starting with {cur.value or cur.kind!r}.",
                line=cur.line,
                col=cur.col,
            )

        # Class member: constructor or field or method
        # Probe optional generic method parameters `<T>`
        _skip_generic_params(stream)

        # Check constructor `ClassName(...)`
        is_ctor = (
            stream.peek().kind == "IDENT"
            and stream.peek().value == class_name
            and stream.peek(1).kind == "PUNCT"
            and stream.peek(1).value == "("
        )
        ret_ty: IRType | None = None
        ret_unsupported: str | None = None
        if not is_ctor:
            ret_ty = parse_type_tokens(stream, Language.JAVA)
            if ret_ty is None:
                if stream.peek().kind != "IDENT":
                    raise ParseError(
                        f"Malformed Java member return type {stream.peek().value or stream.peek().kind!r}.",
                        line=stream.peek().line,
                        col=stream.peek().col,
                    )
                raw_ret = stream.advance().value
                _skip_generic_params(stream)
                while stream.peek().kind == "PUNCT" and stream.peek().value == "[":
                    skip_balanced(stream, "[", "]")
                ret_unsupported = f"Unsupported Java return type {raw_ret!r}."
            else:
                if stream.peek().kind == "PUNCT" and stream.peek().value == "[":
                    skip_balanced(stream, "[", "]")
                    ret_ty = None
                    ret_unsupported = "Unsupported Java array return type."

        if is_ctor:
            method_tok = stream.advance()
            ret_unsupported = "Java constructors are unsupported."
        else:
            method_tok = stream.expect("IDENT", msg="Expected Java method or field name.")

        # Field declaration?
        if stream.peek().kind != "PUNCT" or stream.peek().value != "(":
            while not stream.at_eof():
                t = stream.advance()
                if t.kind == "PUNCT" and t.value == "{":
                    # brace initializer
                    depth = 1
                    while not stream.at_eof() and depth > 0:
                        k = stream.advance()
                        if k.kind == "PUNCT" and k.value == "{":
                            depth += 1
                        elif k.kind == "PUNCT" and k.value == "}":
                            depth -= 1
                elif t.kind == "PUNCT" and t.value == ";":
                    break
            if spec is not None and spec.is_axiom:
                raise ParseError("@axiom cannot annotate a Java field; expected a method.", line=method_tok.line)
            continue

        # Method declaration/definition
        if spec is None or not spec.is_axiom:
            # Validate param parens & consume body cleanly
            skip_balanced(stream, "(", ")")
            while not stream.at_eof():
                t = stream.peek()
                if t.kind == "PUNCT" and t.value == "{":
                    skip_balanced(stream, "{", "}")
                    break
                if t.kind == "PUNCT" and t.value == ";":
                    stream.advance()
                    break
                stream.advance()
            continue

        # Full parse of `@axiom` Java method
        params, param_unsupported = _read_java_params(stream, spec)
        while stream.peek().kind == "IDENT" and stream.peek().value == "throws":
            stream.advance()
            stream.expect("IDENT")
            while stream.match("OP", ","):
                stream.expect("IDENT")

        if stream.match("PUNCT", ";"):
            results.append(
                (
                    class_name,
                    AxiomFunction(
                        name=method_tok.value,
                        language=Language.JAVA,
                        params=params,
                        return_type=ret_ty if ret_ty is not None else BoolType(),
                        requires=spec.requires,
                        ensures=spec.ensures,
                        body=(),
                        mode=spec.mode,
                        declared_platforms=spec.declared_platforms,
                        source_file=source_file,
                        line=method_tok.line,
                        unsupported_reason="Java method has no body.",
                    ),
                )
            )
            continue

        stream.expect("PUNCT", "{", msg=f"Expected '{{' opening body of Java method {method_tok.value!r}.")
        known_locals = {p.name for p in params}
        body = parse_block(stream, BlockParseConfig(Language.JAVA, optional_semicolons=False), known_locals)
        unsupported = ret_unsupported or param_unsupported
        results.append(
            (
                class_name,
                AxiomFunction(
                    name=method_tok.value,
                    language=Language.JAVA,
                    params=params,
                    return_type=ret_ty if ret_ty is not None else BoolType(),
                    requires=spec.requires,
                    ensures=spec.ensures,
                    body=body,
                    mode=spec.mode,
                    declared_platforms=spec.declared_platforms,
                    source_file=source_file,
                    line=method_tok.line,
                    unsupported_reason=unsupported,
                ),
            )
        )


def parse_java(source: str, *, source_file: str | None = None) -> list[AxiomFunction]:
    """Parse a Java `.java` source file into canonical `AxiomFunction` IR declarations."""
    tokens = tokenize(source)
    code_only = [t for t in tokens if t.kind not in ("COMMENT", "NEWLINE")]
    check_balanced_delimiters(code_only)
    stream = attach_comments(tokens)
    raw_results: list[tuple[str, AxiomFunction]] = []
    _scan_java_scope(stream, in_class=False, class_name="", source_file=source_file, results=raw_results)

    # Keep short method names unless duplicate names exist across classes in the same file
    counts: dict[str, int] = {}
    for _, fn in raw_results:
        counts[fn.name] = counts.get(fn.name, 0) + 1

    final_fns: list[AxiomFunction] = []
    for cls_name, fn in raw_results:
        if counts[fn.name] > 1 and cls_name:
            final_fns.append(
                AxiomFunction(
                    name=f"{cls_name}.{fn.name}",
                    language=fn.language,
                    params=fn.params,
                    return_type=fn.return_type,
                    requires=fn.requires,
                    ensures=fn.ensures,
                    body=fn.body,
                    mode=fn.mode,
                    declared_platforms=fn.declared_platforms,
                    source_file=fn.source_file,
                    line=fn.line,
                    unsupported_reason=fn.unsupported_reason,
                )
            )
        else:
            final_fns.append(fn)
    return final_fns
