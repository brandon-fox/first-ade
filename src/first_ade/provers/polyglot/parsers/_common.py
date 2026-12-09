"""Shared AST parser cursor, comment attachment, statement block, and loop helpers."""

from __future__ import annotations

from collections.abc import Sequence

from first_ade.provers.polyglot.contracts import (
    ContractSpec,
    ExprParser,
    TokenCursor,
    parse_contract_block,
    parse_type_tokens,
)
from first_ade.provers.polyglot.ir import (
    AssertStmt,
    AssignStmt,
    BinaryOp,
    BinaryOpKind,
    BoundedForStmt,
    Expr,
    IfStmt,
    IntLit,
    IRType,
    Language,
    LetStmt,
    ReturnStmt,
    Stmt,
    UnaryOp,
    UnsupportedStmt,
    Var,
)
from first_ade.provers.polyglot.lexer import ParseError, Token

__all__ = [
    "BlockParseConfig",
    "IndexedCodeStream",
    "attach_comments",
    "check_balanced_delimiters",
    "eval_const_int",
    "parse_block",
    "skip_balanced",
    "stmt_to_rust_tail_return",
]

_COMPOUND_OP_MAP: dict[str, BinaryOpKind] = {
    "+=": "+",
    "-=": "-",
    "*=": "*",
    "/=": "/",
    "%=": "%",
    "&=": "&",
    "|=": "|",
    "^=": "^",
    "<<=": "<<",
    ">>=": ">>",
}


class IndexedCodeStream(TokenCursor):
    """TokenCursor paired with contiguous preceding comment blocks indexed by token position."""

    def __init__(self, code_tokens: Sequence[Token], comment_map: dict[int, list[Token]]) -> None:
        super().__init__(code_tokens)
        self.comment_map = comment_map

    def peek_comments(self, pos: int | None = None) -> list[Token]:
        idx = self.pos if pos is None else pos
        return self.comment_map.get(idx, [])

    def parse_attached_contract(self, pos: int, language: Language) -> ContractSpec | None:
        comments = self.comment_map.get(pos)
        if not comments:
            return None
        return parse_contract_block(comments, language)


def attach_comments(tokens: Sequence[Token]) -> IndexedCodeStream:
    """Split raw tokens into non-comment tokens and contiguous preceding comment blocks.

    When multiple comment tokens are separated by a blank line (without intervening code), only the
    contiguous block closest to the following declaration is retained so file headers do not bleed
    into declarations.
    """
    code_tokens: list[Token] = []
    comment_map: dict[int, list[Token]] = {}
    pending: list[Token] = []
    prev_comment_end_line = -1

    for tok in tokens:
        if tok.kind == "COMMENT":
            tok_end_line = tok.line + tok.value.count("\n")
            if pending and tok.line > prev_comment_end_line + 1:
                pending = [tok]
            else:
                pending.append(tok)
            prev_comment_end_line = tok_end_line
            continue

        if tok.kind == "NEWLINE":
            continue

        if pending:
            comment_map[len(code_tokens)] = pending
            pending = []
        code_tokens.append(tok)

    if not code_tokens or code_tokens[-1].kind != "EOF":
        last_line = tokens[-1].line if tokens else 1
        code_tokens.append(Token("EOF", "", last_line, 1))
    return IndexedCodeStream(code_tokens, comment_map)


def check_balanced_delimiters(tokens: Sequence[Token]) -> None:
    """Verify every `()`, `{}`, and `[]` in non-comment tokens balances cleanly (else raise ParseError)."""
    matching = {"(": ")", "{": "}", "[": "]"}
    closing = {")": "(", "}": "{", "]": "["}
    stack: list[tuple[str, int, int]] = []
    for tok in tokens:
        if tok.kind != "PUNCT":
            continue
        if tok.value in matching:
            stack.append((tok.value, tok.line, tok.col))
        elif tok.value in closing:
            expected_open = closing[tok.value]
            if not stack or stack[-1][0] != expected_open:
                raise ParseError(f"Unexpected closing delimiter {tok.value!r}.", line=tok.line, col=tok.col)
            stack.pop()
    if stack:
        unclosed, ln, col = stack[-1]
        raise ParseError(f"Unclosed delimiter {unclosed!r}.", line=ln, col=col)


def skip_balanced(cursor: TokenCursor, open_ch: str, close_ch: str) -> None:
    """Advance cursor across a balanced delimiter pair starting at `open_ch`."""
    open_tok = cursor.expect("PUNCT", open_ch)
    depth = 1
    while not cursor.at_eof() and depth > 0:
        cur = cursor.advance()
        if cur.kind == "PUNCT" and cur.value == open_ch:
            depth += 1
        elif cur.kind == "PUNCT" and cur.value == close_ch:
            depth -= 1
    if depth != 0:
        raise ParseError(f"Unclosed delimiter {open_ch!r}.", line=open_tok.line, col=open_tok.col)


def eval_const_int(expr: Expr) -> int | None:
    """Evaluate a side-effect-free constant integer expression for bounded-loop extraction."""
    if isinstance(expr, IntLit):
        return expr.value
    if isinstance(expr, UnaryOp):
        inner = eval_const_int(expr.operand)
        if inner is None:
            return None
        if expr.op == "-":
            return -inner
        if expr.op == "+":
            return inner
        return None
    if isinstance(expr, BinaryOp):
        lv = eval_const_int(expr.left)
        rv = eval_const_int(expr.right)
        if lv is None or rv is None:
            return None
        if expr.op == "+":
            return lv + rv
        if expr.op == "-":
            return lv - rv
        if expr.op == "*":
            return lv * rv
        if expr.op in ("/", "//") and rv != 0:
            return lv // rv if expr.op == "//" else int(lv / rv)
    return None


class BlockParseConfig:
    """Language-specific syntax flags for parsing statement blocks."""

    def __init__(
        self,
        language: Language,
        *,
        optional_semicolons: bool = False,
        allow_rust_tail: bool = False,
        if_requires_parens: bool = True,
        expect_closing_brace: bool = True,
    ) -> None:
        self.language = language
        self.optional_semicolons = optional_semicolons
        self.allow_rust_tail = allow_rust_tail
        self.if_requires_parens = if_requires_parens
        self.expect_closing_brace = expect_closing_brace


def _consume_stmt_end(cursor: TokenCursor, optional_semicolons: bool, *, stop_before: tuple[str, ...] = ("}",)) -> None:
    if optional_semicolons:
        cursor.match("PUNCT", ";")
        return
    if cursor.match("PUNCT", ";"):
        return
    nxt = cursor.peek()
    if nxt.kind == "PUNCT" and nxt.value in stop_before:
        return
    raise ParseError(f"Expected ';' after statement, got {nxt.value or nxt.kind!r}.", line=nxt.line, col=nxt.col)


def _try_parse_step_delta(expr_cursor: TokenCursor, var_name: str, language: Language) -> int | None:
    """Parse loop step expressions like `i++`, `++i`, `i--`, `--i`, `i += 1`, `i = i + 1`."""
    tok0 = expr_cursor.peek()
    tok1 = expr_cursor.peek(1)
    if tok0.kind == "IDENT" and tok0.value == var_name and tok1.kind == "OP" and tok1.value in ("++", "--"):
        expr_cursor.advance()
        expr_cursor.advance()
        return 1 if tok1.value == "++" else -1
    if tok0.kind == "OP" and tok0.value in ("++", "--") and tok1.kind == "IDENT" and tok1.value == var_name:
        expr_cursor.advance()
        expr_cursor.advance()
        return 1 if tok0.value == "++" else -1
    if tok0.kind == "IDENT" and tok0.value == var_name and tok1.kind == "OP":
        if tok1.value in ("+=", "-="):
            op = tok1.value
            expr_cursor.advance()
            expr_cursor.advance()
            rhs = ExprParser(expr_cursor, language).parse()
            val = eval_const_int(rhs)
            if val is None:
                return None
            return val if op == "+=" else -val
        if tok1.value == "=":
            expr_cursor.advance()
            expr_cursor.advance()
            rhs = ExprParser(expr_cursor, language).parse()
            if isinstance(rhs, BinaryOp) and isinstance(rhs.left, Var) and rhs.left.name == var_name:
                step_val = eval_const_int(rhs.right)
                if step_val is not None:
                    if rhs.op == "+":
                        return step_val
                    if rhs.op == "-":
                        return -step_val
    return None


def _parse_for_c_go_header(
    cursor: TokenCursor,
    cfg: BlockParseConfig,
    for_tok: Token,
    known_locals: set[str],
) -> tuple[str, int, int, int, bool, IRType | None] | None:
    """Attempt to parse a statically bounded C/Java/TS/Go `for` loop header.

    Returns `(var, start, stop, step, inclusive, var_type)` or `None` if unbounded/complex (preserving
    balanced delimiters cleanly so caller can emit `UnsupportedStmt`).
    """
    lang = cfg.language
    has_parens = lang in (Language.JAVA, Language.TYPESCRIPT, Language.JAVASCRIPT, Language.C, Language.CPP)
    if has_parens:
        cursor.expect("PUNCT", "(")

    # Scan clauses split by `;` at depth 0
    clauses: list[list[Token]] = [[]]
    depth = 0
    while not cursor.at_eof():
        tok = cursor.peek()
        if has_parens and depth == 0 and tok.kind == "PUNCT" and tok.value == ")":
            cursor.advance()
            break
        if (not has_parens) and depth == 0 and tok.kind == "PUNCT" and tok.value == "{":
            break
        if tok.kind == "PUNCT" and tok.value in ("(", "["):
            depth += 1
        elif tok.kind == "PUNCT" and tok.value in (")", "]"):
            if depth == 0:
                raise ParseError("Unexpected closing delimiter in for-loop header.", line=tok.line, col=tok.col)
            depth -= 1
        elif tok.kind == "PUNCT" and tok.value == ";" and depth == 0:
            clauses.append([])
            cursor.advance()
            continue
        clauses[-1].append(cursor.advance())

    if len(clauses) != 3:
        return None

    init_toks, cond_toks, step_toks = clauses
    if not init_toks or not cond_toks or not step_toks:
        return None

    # Parse init clause: `[type|let|var] var (=|:=) START`
    ic = TokenCursor([*init_toks, Token("EOF", "", for_tok.line, 1)])
    var_type: IRType | None = None
    if (
        lang in (Language.TYPESCRIPT, Language.JAVASCRIPT)
        and ic.peek().kind == "IDENT"
        and ic.peek().value in ("let", "var")
    ):
        ic.advance()
    elif lang is Language.GO and ic.peek().kind == "IDENT" and ic.peek().value == "var":
        ic.advance()
    else:
        parsed_ty = parse_type_tokens(ic, lang)
        if parsed_ty is not None and ic.peek().kind == "IDENT":
            var_type = parsed_ty

    if ic.peek().kind != "IDENT":
        return None
    var_name = ic.advance().value
    if lang in (Language.TYPESCRIPT, Language.JAVASCRIPT) and ic.match("OP", ":"):
        var_type = parse_type_tokens(ic, lang)
    elif lang is Language.GO and ic.peek().kind == "IDENT" and var_type is None:
        # `var i int = 0` already popped `var`
        var_type = parse_type_tokens(ic, lang)

    if not (ic.match("OP", "=") or (lang is Language.GO and ic.match("OP", ":="))):
        return None
    start_expr = ExprParser(ic, lang, known_locals=known_locals).parse()
    if not ic.at_eof():
        return None
    start_val = eval_const_int(start_expr)
    if start_val is None:
        return None

    # Parse cond clause: `var (< | <= | > | >=) STOP`
    cc = TokenCursor([*cond_toks, Token("EOF", "", for_tok.line, 1)])
    cond_expr = ExprParser(cc, lang, known_locals=known_locals | {var_name}).parse()
    if not cc.at_eof() or not isinstance(cond_expr, BinaryOp):
        return None
    if not isinstance(cond_expr.left, Var) or cond_expr.left.name != var_name:
        return None
    stop_val = eval_const_int(cond_expr.right)
    if stop_val is None:
        return None

    inclusive = cond_expr.op in ("<=", ">=")
    is_ascending = cond_expr.op in ("<", "<=")
    is_descending = cond_expr.op in (">", ">=")
    if not (is_ascending or is_descending):
        return None

    # Parse step clause
    sc = TokenCursor([*step_toks, Token("EOF", "", for_tok.line, 1)])
    step_delta = _try_parse_step_delta(sc, var_name, lang)
    if step_delta is None or step_delta == 0 or not sc.at_eof():
        return None
    if is_ascending and step_delta < 0:
        return None
    if is_descending and step_delta > 0:
        return None

    return var_name, start_val, stop_val, step_delta, inclusive, var_type


def _parse_for_rust(
    cursor: TokenCursor,
    cfg: BlockParseConfig,
    for_tok: Token,
    known_locals: set[str],
) -> BoundedForStmt | UnsupportedStmt:
    """Parse Rust `for i in START..STOP { body }` or `START..=STOP`."""
    if cursor.peek().kind != "IDENT":
        raise ParseError("Expected loop variable in Rust 'for' loop.", line=cursor.peek().line, col=cursor.peek().col)
    var_name = cursor.advance().value
    if not cursor.match("IDENT", "in"):
        raise ParseError("Expected 'in' in Rust 'for' loop.", line=cursor.peek().line, col=cursor.peek().col)

    range_toks: list[Token] = []
    depth = 0
    while not cursor.at_eof():
        t = cursor.peek()
        if depth == 0 and t.kind == "PUNCT" and t.value == "{":
            break
        if t.kind == "PUNCT" and t.value in ("(", "["):
            depth += 1
        elif t.kind == "PUNCT" and t.value in (")", "]"):
            depth -= 1
        range_toks.append(cursor.advance())

    body_stmts = _parse_braced_block(cursor, cfg, known_locals | {var_name})

    split_idx = -1
    inclusive = False
    for idx, t in enumerate(range_toks):
        if t.kind == "OP" and t.value in ("..", "..="):
            split_idx = idx
            inclusive = t.value == "..="
            break
    if split_idx <= 0 or split_idx >= len(range_toks) - 1:
        return UnsupportedStmt("Non-constant or unsupported Rust 'for' iterator.", line=for_tok.line)

    sc = TokenCursor([*range_toks[:split_idx], Token("EOF", "", for_tok.line, 1)])
    ec = TokenCursor([*range_toks[split_idx + 1 :], Token("EOF", "", for_tok.line, 1)])
    start_val = eval_const_int(ExprParser(sc, cfg.language, known_locals=known_locals).parse())
    stop_val = eval_const_int(ExprParser(ec, cfg.language, known_locals=known_locals).parse())
    if start_val is None or stop_val is None or not sc.at_eof() or not ec.at_eof():
        return UnsupportedStmt("Symbolic range bound in Rust 'for' loop is unsupported.", line=for_tok.line)

    return BoundedForStmt(
        var=var_name,
        start=start_val,
        stop=stop_val,
        step=1,
        body=body_stmts,
        var_type=None,
        inclusive=inclusive,
    )


def _parse_braced_block(cursor: TokenCursor, cfg: BlockParseConfig, known_locals: set[str]) -> tuple[Stmt, ...]:
    cursor.expect("PUNCT", "{", msg="Expected '{' starting block.")
    return parse_block(cursor, cfg, set(known_locals))


def _skip_control_stmt_and_block(cursor: TokenCursor, kw: str, line: int) -> UnsupportedStmt:
    """Consume an unsupported control construct header + braced body cleanly."""
    while not cursor.at_eof():
        tok = cursor.peek()
        if tok.kind == "PUNCT" and tok.value == "{":
            skip_balanced(cursor, "{", "}")
            break
        if tok.kind == "PUNCT" and tok.value == ";":
            cursor.advance()
            break
        cursor.advance()
    return UnsupportedStmt(f"Unsupported control-flow statement '{kw}'.", line=line)


def stmt_to_rust_tail_return(stmts: tuple[Stmt, ...]) -> tuple[Stmt, ...]:
    """Convert a trailing Rust `IfStmt` whose branches end without `ReturnStmt`? Unused helper reserved."""
    return stmts


def _is_typed_decl_ahead(cursor: TokenCursor, language: Language) -> bool:
    if language not in (Language.JAVA, Language.C, Language.CPP):
        return False
    saved = cursor.save()
    ty = parse_type_tokens(cursor, language)
    is_decl = (
        ty is not None
        and cursor.peek().kind == "IDENT"
        and (
            cursor.peek(1).kind == "OP"
            and cursor.peek(1).value == "="
            or cursor.peek(1).kind == "PUNCT"
            and cursor.peek(1).value == ";"
        )
    )
    cursor.restore(saved)
    return is_decl


def parse_block(
    cursor: TokenCursor,
    cfg: BlockParseConfig,
    known_locals: set[str],
) -> tuple[Stmt, ...]:
    """Parse statements inside a block until matching `}` (if `expect_closing_brace=True`) or EOF."""
    stmts: list[Stmt] = []
    lang = cfg.language

    while not cursor.at_eof():
        tok = cursor.peek()
        if tok.kind == "PUNCT" and tok.value == "}":
            if cfg.expect_closing_brace:
                cursor.advance()
            return tuple(stmts)

        # Skip stray semicolons
        if tok.kind == "PUNCT" and tok.value == ";":
            cursor.advance()
            continue

        # 1. `return [expr]`
        if tok.kind == "IDENT" and tok.value == "return":
            ret_tok = cursor.advance()
            nxt = cursor.peek()
            if (nxt.kind == "PUNCT" and nxt.value in (";", "}")) or (
                cfg.optional_semicolons and nxt.kind == "IDENT" and nxt.value in ("return", "if", "for", "var", "const")
            ):
                cursor.match("PUNCT", ";")
                stmts.append(UnsupportedStmt("Bare void return without a value is unsupported.", line=ret_tok.line))
                continue
            val = ExprParser(cursor, lang, allow_rust_if_expr=cfg.allow_rust_tail, known_locals=known_locals).parse()
            _consume_stmt_end(cursor, cfg.optional_semicolons)
            stmts.append(ReturnStmt(val))
            continue

        # 2. `if` / `else if` / `else`
        if tok.kind == "IDENT" and tok.value == "if":
            cursor.advance()
            if cfg.if_requires_parens:
                cursor.expect("PUNCT", "(", msg="Expected '(' after 'if'.")
                cond = ExprParser(cursor, lang, known_locals=known_locals).parse()
                cursor.expect("PUNCT", ")", msg="Expected ')' after 'if' condition.")
            else:
                cond = ExprParser(cursor, lang, known_locals=known_locals).parse()
            then_body = _parse_braced_block(cursor, cfg, known_locals)
            else_body: tuple[Stmt, ...] = ()
            if cursor.match("IDENT", "else"):
                if cursor.peek().kind == "IDENT" and cursor.peek().value == "if":
                    nested_cfg = BlockParseConfig(
                        lang,
                        optional_semicolons=cfg.optional_semicolons,
                        allow_rust_tail=cfg.allow_rust_tail,
                        if_requires_parens=cfg.if_requires_parens,
                        expect_closing_brace=False,
                    )
                    # Parse single trailing `if ...` cleanly without consuming outer `}`
                    single_else = _parse_single_if(cursor, nested_cfg, known_locals)
                    else_body = (single_else,)
                else:
                    else_body = _parse_braced_block(cursor, cfg, known_locals)
            stmt = IfStmt(cond, then_body, else_body)
            # Note: in Rust function tail position, caller converts trailing IfStmt if tail exprs exist
            stmts.append(stmt)
            continue

        # 3. `for` loops
        if tok.kind == "IDENT" and tok.value == "for":
            for_tok = cursor.advance()
            if lang is Language.RUST:
                stmts.append(_parse_for_rust(cursor, cfg, for_tok, known_locals))
                continue
            parsed_hdr = _parse_for_c_go_header(cursor, cfg, for_tok, known_locals)
            if parsed_hdr is None:
                if cursor.peek().kind == "PUNCT" and cursor.peek().value == "{":
                    skip_balanced(cursor, "{", "}")
                else:
                    return (
                        *stmts,
                        _skip_control_stmt_and_block(cursor, "for", for_tok.line),
                    )
                stmts.append(UnsupportedStmt("Unbounded or non-constant 'for' loop is unsupported.", line=for_tok.line))
                continue
            var_name, start_v, stop_v, step_v, inclusive, var_ty = parsed_hdr
            body = _parse_braced_block(cursor, cfg, known_locals | {var_name})
            stmts.append(
                BoundedForStmt(
                    var=var_name,
                    start=start_v,
                    stop=stop_v,
                    step=step_v,
                    body=body,
                    var_type=var_ty,
                    inclusive=inclusive,
                )
            )
            continue

        # 4. Unsupported control flow (`while`, `do`, `loop`, `switch`, `match`, `try`, `unsafe`)
        if tok.kind == "IDENT" and tok.value in ("while", "do", "loop", "switch", "match", "try", "unsafe"):
            bad_tok = cursor.advance()
            stmts.append(_skip_control_stmt_and_block(cursor, bad_tok.value, bad_tok.line))
            continue

        # 5. `assert` statements (`assert cond;`, `assert(cond);`, `assert!(cond);`, `assert_eq!(a, b);`)
        if tok.kind == "IDENT" and tok.value in ("assert", "assert_eq", "assert_ne"):
            asrt_tok = cursor.advance()
            if lang is Language.RUST and cursor.match("OP", "!"):
                cursor.expect("PUNCT", "(")
                a1 = ExprParser(cursor, lang, known_locals=known_locals).parse()
                if asrt_tok.value in ("assert_eq", "assert_ne"):
                    cursor.expect("PUNCT", ",")
                    a2 = ExprParser(cursor, lang, known_locals=known_locals).parse()
                    cond_expr: Expr = BinaryOp("==" if asrt_tok.value == "assert_eq" else "!=", a1, a2)
                else:
                    cond_expr = a1
                if cursor.match("PUNCT", ","):
                    while not cursor.at_eof() and not (cursor.peek().kind == "PUNCT" and cursor.peek().value == ")"):
                        cursor.advance()
                cursor.expect("PUNCT", ")")
                _consume_stmt_end(cursor, cfg.optional_semicolons)
                stmts.append(AssertStmt(cond_expr))
                continue
            has_p = cursor.match("PUNCT", "(") is not None
            cond_expr = ExprParser(cursor, lang, known_locals=known_locals).parse()
            if has_p:
                cursor.expect("PUNCT", ")")
            _consume_stmt_end(cursor, cfg.optional_semicolons)
            stmts.append(AssertStmt(cond_expr))
            continue

        # 6. JS/TS / Rust `let` / `const` / `var` variable declarations
        if (
            lang in (Language.TYPESCRIPT, Language.JAVASCRIPT)
            and tok.kind == "IDENT"
            and tok.value in ("const", "let", "var")
        ):
            cursor.advance()
            name_tok = cursor.expect("IDENT", msg="Expected variable name in declaration.")
            v_ty: IRType | None = None
            if cursor.match("OP", ":"):
                v_ty = parse_type_tokens(cursor, lang)
            cursor.expect("OP", "=", msg="Variable declaration without initializer is unsupported.")
            val_expr = ExprParser(cursor, lang, known_locals=known_locals).parse()
            _consume_stmt_end(cursor, cfg.optional_semicolons)
            known_locals.add(name_tok.value)
            stmts.append(LetStmt(name_tok.value, val_expr, ty=v_ty))
            continue

        if lang is Language.RUST and tok.kind == "IDENT" and tok.value == "let":
            cursor.advance()
            cursor.match("IDENT", "mut")
            name_tok = cursor.expect("IDENT", msg="Expected variable name after 'let'.")
            v_ty = None
            if cursor.match("OP", ":"):
                v_ty = parse_type_tokens(cursor, lang)
            cursor.expect("OP", "=", msg="Expected '=' in Rust 'let' binding.")
            val_expr = ExprParser(cursor, lang, allow_rust_if_expr=True, known_locals=known_locals).parse()
            _consume_stmt_end(cursor, False)
            known_locals.add(name_tok.value)
            stmts.append(LetStmt(name_tok.value, val_expr, ty=v_ty))
            continue

        # 7. Go `var x T = expr` or `x := expr`
        if lang is Language.GO and tok.kind == "IDENT" and tok.value == "var":
            cursor.advance()
            name_tok = cursor.expect("IDENT", msg="Expected variable name after 'var'.")
            v_ty = parse_type_tokens(cursor, lang)
            cursor.expect("OP", "=", msg="Expected '=' initializer in Go 'var' declaration.")
            val_expr = ExprParser(cursor, lang, known_locals=known_locals).parse()
            _consume_stmt_end(cursor, cfg.optional_semicolons)
            known_locals.add(name_tok.value)
            stmts.append(LetStmt(name_tok.value, val_expr, ty=v_ty))
            continue

        if lang is Language.GO and tok.kind == "IDENT" and cursor.peek(1).kind == "OP" and cursor.peek(1).value == ":=":
            name_tok = cursor.advance()
            cursor.advance()  # :=
            val_expr = ExprParser(cursor, lang, known_locals=known_locals).parse()
            _consume_stmt_end(cursor, cfg.optional_semicolons)
            known_locals.add(name_tok.value)
            stmts.append(LetStmt(name_tok.value, val_expr, ty=None))
            continue

        # 8. Java / C / C++ typed local declaration `int32_t acc = n;`
        if _is_typed_decl_ahead(cursor, lang):
            decl_tok = cursor.peek()
            v_ty = parse_type_tokens(cursor, lang)
            name_tok = cursor.expect("IDENT", msg="Expected variable name in declaration.")
            if not cursor.match("OP", "="):
                _consume_stmt_end(cursor, False)
                stmts.append(
                    UnsupportedStmt("Uninitialized local variable declaration is unsupported.", line=decl_tok.line)
                )
                continue
            val_expr = ExprParser(cursor, lang, known_locals=known_locals).parse()
            _consume_stmt_end(cursor, False)
            known_locals.add(name_tok.value)
            stmts.append(LetStmt(name_tok.value, val_expr, ty=v_ty))
            continue

        # 9. Assignment / compound assignment / ++ / --
        if tok.kind == "IDENT" and cursor.peek(1).kind == "OP":
            op1 = cursor.peek(1).value
            if op1 == "=":
                name_tok = cursor.advance()
                cursor.advance()
                val_expr = ExprParser(
                    cursor,
                    lang,
                    allow_rust_if_expr=cfg.allow_rust_tail,
                    known_locals=known_locals,
                ).parse()
                _consume_stmt_end(cursor, cfg.optional_semicolons)
                stmts.append(AssignStmt(name_tok.value, val_expr))
                continue
            if op1 in _COMPOUND_OP_MAP:
                name_tok = cursor.advance()
                cursor.advance()
                rhs = ExprParser(cursor, lang, known_locals=known_locals).parse()
                _consume_stmt_end(cursor, cfg.optional_semicolons)
                stmts.append(AssignStmt(name_tok.value, BinaryOp(_COMPOUND_OP_MAP[op1], Var(name_tok.value), rhs)))
                continue
            if op1 in ("++", "--"):
                name_tok = cursor.advance()
                cursor.advance()
                _consume_stmt_end(cursor, cfg.optional_semicolons)
                b_op: BinaryOpKind = "+" if op1 == "++" else "-"
                stmts.append(AssignStmt(name_tok.value, BinaryOp(b_op, Var(name_tok.value), IntLit(1))))
                continue

        if tok.kind == "OP" and tok.value in ("++", "--") and cursor.peek(1).kind == "IDENT":
            op_tok = cursor.advance()
            name_tok = cursor.advance()
            _consume_stmt_end(cursor, cfg.optional_semicolons)
            b_op = "+" if op_tok.value == "++" else "-"
            stmts.append(AssignStmt(name_tok.value, BinaryOp(b_op, Var(name_tok.value), IntLit(1))))
            continue

        # 10. Expression statement or Rust tail expression
        expr_start = cursor.peek()
        expr = ExprParser(
            cursor,
            lang,
            allow_rust_if_expr=cfg.allow_rust_tail,
            known_locals=known_locals,
        ).parse()
        if cfg.allow_rust_tail and cursor.peek().kind == "PUNCT" and cursor.peek().value == "}":
            stmts.append(ReturnStmt(expr))
            continue
        _consume_stmt_end(cursor, cfg.optional_semicolons)
        stmts.append(
            UnsupportedStmt(
                f"Standalone expression statement at line {expr_start.line} is unsupported.", line=expr_start.line
            )
        )

    if cfg.expect_closing_brace:
        raise ParseError(
            "Expected '}' closing block, reached end of file.", line=cursor.peek().line, col=cursor.peek().col
        )
    return tuple(stmts)


def _parse_single_if(cursor: TokenCursor, cfg: BlockParseConfig, known_locals: set[str]) -> IfStmt:
    cursor.expect("IDENT", "if")
    if cfg.if_requires_parens:
        cursor.expect("PUNCT", "(")
        cond = ExprParser(cursor, cfg.language, known_locals=known_locals).parse()
        cursor.expect("PUNCT", ")")
    else:
        cond = ExprParser(cursor, cfg.language, known_locals=known_locals).parse()
    full_cfg = BlockParseConfig(
        cfg.language,
        optional_semicolons=cfg.optional_semicolons,
        allow_rust_tail=cfg.allow_rust_tail,
        if_requires_parens=cfg.if_requires_parens,
        expect_closing_brace=True,
    )
    then_body = _parse_braced_block(cursor, full_cfg, known_locals)
    else_body: tuple[Stmt, ...] = ()
    if cursor.match("IDENT", "else"):
        if cursor.peek().kind == "IDENT" and cursor.peek().value == "if":
            else_body = (_parse_single_if(cursor, full_cfg, known_locals),)
        else:
            else_body = _parse_braced_block(cursor, full_cfg, known_locals)
    return IfStmt(cond, then_body, else_body)
