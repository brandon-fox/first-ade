"""Python stdlib `ast` bridge for polyglot multi-platform `.py` verification."""

from __future__ import annotations

import ast

from first_ade.provers.polyglot.contracts import (
    ContractSpec,
    parse_contract_block,
    resolve_type_str,
)
from first_ade.provers.polyglot.ir import (
    AssertStmt,
    AssignStmt,
    AxiomFunction,
    BinaryOp,
    BinaryOpKind,
    BoolLit,
    BoolType,
    BoundedForStmt,
    CallExpr,
    Expr,
    FloatLit,
    FPType,
    IfStmt,
    IntLit,
    IntType,
    IRType,
    Language,
    LetStmt,
    Param,
    PlatformConstExpr,
    PlatformConstKind,
    ReturnStmt,
    Stmt,
    StringType,
    StrLit,
    TernaryExpr,
    UnaryOp,
    UnsupportedExpr,
    UnsupportedStmt,
    Var,
)
from first_ade.provers.polyglot.lexer import ParseError, Token, normalize_source, tokenize
from first_ade.provers.polyglot.parsers._common import eval_const_int

__all__ = ["parse_python_polyglot"]


def _python_type_from_ast(ann: ast.expr | None) -> IRType | None:
    if ann is None:
        return None
    if isinstance(ann, ast.Name):
        try:
            return resolve_type_str(ann.id, Language.PYTHON)
        except ParseError:
            return None
    if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id == "Optional":
        inner = _python_type_from_ast(ann.slice)
        if inner is not None:
            from first_ade.provers.polyglot.ir import OptionType

            return OptionType(inner)
    return None


def _binop_from_ast(op: ast.operator) -> BinaryOpKind | None:
    if isinstance(op, ast.Add):
        return "+"
    if isinstance(op, ast.Sub):
        return "-"
    if isinstance(op, ast.Mult):
        return "*"
    if isinstance(op, ast.Div):
        return "/"
    if isinstance(op, ast.FloorDiv):
        return "//"
    if isinstance(op, ast.Mod):
        return "%"
    if isinstance(op, ast.BitAnd):
        return "&"
    if isinstance(op, ast.BitOr):
        return "|"
    if isinstance(op, ast.BitXor):
        return "^"
    if isinstance(op, ast.LShift):
        return "<<"
    if isinstance(op, ast.RShift):
        return ">>"
    return None


def _cmpop_from_ast(op: ast.cmpop) -> BinaryOpKind | None:
    if isinstance(op, ast.Eq):
        return "=="
    if isinstance(op, ast.NotEq):
        return "!="
    if isinstance(op, ast.Lt):
        return "<"
    if isinstance(op, ast.LtE):
        return "<="
    if isinstance(op, ast.Gt):
        return ">"
    if isinstance(op, ast.GtE):
        return ">="
    return None


def _lower_py_expr(node: ast.expr) -> Expr:
    ln = getattr(node, "lineno", 0)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool):
            return BoolLit(node.value)
        if isinstance(node.value, int):
            return IntLit(node.value)
        if isinstance(node.value, float):
            return FloatLit(node.value)
        if isinstance(node.value, str):
            return StrLit(node.value)
        return UnsupportedExpr(f"Unsupported Python literal {node.value!r}.", line=ln)

    if isinstance(node, ast.Name):
        return Var(node.id)

    if isinstance(node, ast.Attribute):
        if isinstance(node.value, ast.Name) and node.value.id == "os":
            if node.attr == "sep":
                return PlatformConstExpr(PlatformConstKind.OS_SEP)
            if node.attr == "linesep":
                return PlatformConstExpr(PlatformConstKind.OS_LINESEP)
        return UnsupportedExpr(f"Unsupported attribute access '.{node.attr}'.", line=ln)

    if isinstance(node, ast.UnaryOp):
        operand = _lower_py_expr(node.operand)
        if isinstance(node.op, ast.USub):
            if isinstance(operand, IntLit) and (operand.ty is None or isinstance(operand.ty, IntType)):
                return IntLit(-operand.value, ty=operand.ty)
            return UnaryOp("-", operand)
        if isinstance(node.op, ast.UAdd):
            return UnaryOp("+", operand)
        if isinstance(node.op, ast.Not):
            return UnaryOp("!", operand)
        if isinstance(node.op, ast.Invert):
            return UnaryOp("~", operand)
        return UnsupportedExpr("Unsupported Python unary operator.", line=ln)

    if isinstance(node, ast.BoolOp):
        b_op: BinaryOpKind = "&&" if isinstance(node.op, ast.And) else "||"
        acc = _lower_py_expr(node.values[0])
        for v in node.values[1:]:
            acc = BinaryOp(b_op, acc, _lower_py_expr(v))
        return acc

    if isinstance(node, ast.BinOp):
        op_kind = _binop_from_ast(node.op)
        if op_kind is None:
            return UnsupportedExpr(f"Unsupported Python binary operator {type(node.op).__name__}.", line=ln)
        return BinaryOp(op_kind, _lower_py_expr(node.left), _lower_py_expr(node.right))

    if isinstance(node, ast.Compare):
        parts: list[Expr] = []
        prev = _lower_py_expr(node.left)
        for op_node, comp in zip(node.ops, node.comparators, strict=True):
            c_op = _cmpop_from_ast(op_node)
            if c_op is None:
                return UnsupportedExpr(f"Unsupported comparison operator {type(op_node).__name__}.", line=ln)
            cur = _lower_py_expr(comp)
            parts.append(BinaryOp(c_op, prev, cur))
            prev = cur
        res = parts[0]
        for p in parts[1:]:
            res = BinaryOp("&&", res, p)
        return res

    if isinstance(node, ast.IfExp):
        return TernaryExpr(_lower_py_expr(node.test), _lower_py_expr(node.body), _lower_py_expr(node.orelse))

    if isinstance(node, ast.Call):
        if node.keywords:
            return UnsupportedExpr("Keyword arguments in Python polyglot calls are unsupported.", line=ln)
        args = tuple(_lower_py_expr(a) for a in node.args)
        if isinstance(node.func, ast.Name):
            if node.func.id in ("int", "float", "bool", "str"):
                from first_ade.provers.polyglot.ir import CastExpr

                ty_map: dict[str, IRType] = {
                    "int": IntType(),
                    "float": FPType(64),
                    "bool": BoolType(),
                    "str": StringType(),
                }
                if len(args) == 1:
                    return CastExpr(args[0], ty_map[node.func.id])
            return CallExpr(node.func.id, args=args, receiver=None)
        if isinstance(node.func, ast.Attribute):
            if isinstance(node.func.value, ast.Name) and node.func.value.id in ("math", "os", "str"):
                return CallExpr(f"{node.func.value.id}.{node.func.attr}", args=args, receiver=None)
            return CallExpr(node.func.attr, args=args, receiver=_lower_py_expr(node.func.value))
        return UnsupportedExpr("Unsupported dynamic call target.", line=ln)

    return UnsupportedExpr(f"Unsupported Python AST expression {type(node).__name__}.", line=ln)


def _lower_py_stmts(stmts: list[ast.stmt], known_locals: set[str]) -> tuple[Stmt, ...]:
    out: list[Stmt] = []
    for st in stmts:
        ln = getattr(st, "lineno", 0)
        if isinstance(st, ast.Pass):
            continue
        if isinstance(st, ast.Return):
            if st.value is None:
                out.append(UnsupportedStmt("Bare void return is unsupported.", line=ln))
            else:
                out.append(ReturnStmt(_lower_py_expr(st.value)))
            continue
        if isinstance(st, ast.If):
            cond = _lower_py_expr(st.test)
            then_b = _lower_py_stmts(st.body, set(known_locals))
            else_b = _lower_py_stmts(st.orelse, set(known_locals))
            out.append(IfStmt(cond, then_b, else_b))
            continue
        if isinstance(st, ast.Assert):
            msg = "assertion failed"
            if isinstance(st.msg, ast.Constant) and isinstance(st.msg.value, str) and st.msg.value.strip():
                msg = st.msg.value.strip()
            out.append(AssertStmt(_lower_py_expr(st.test), message=msg))
            continue
        if isinstance(st, ast.Assign):
            if len(st.targets) != 1 or not isinstance(st.targets[0], ast.Name):
                out.append(UnsupportedStmt("Unsupported assignment target.", line=ln))
                continue
            target_name = st.targets[0].id
            val = _lower_py_expr(st.value)
            if target_name in known_locals:
                out.append(AssignStmt(target_name, val))
            else:
                known_locals.add(target_name)
                out.append(LetStmt(target_name, val))
            continue
        if isinstance(st, ast.AnnAssign):
            if not isinstance(st.target, ast.Name) or st.value is None:
                out.append(UnsupportedStmt("Unsupported annotated assignment.", line=ln))
                continue
            ann_ty = _python_type_from_ast(st.annotation)
            target_name = st.target.id
            val = _lower_py_expr(st.value)
            if target_name in known_locals:
                out.append(AssignStmt(target_name, val))
            else:
                known_locals.add(target_name)
                out.append(LetStmt(target_name, val, ty=ann_ty))
            continue
        if isinstance(st, ast.AugAssign):
            if not isinstance(st.target, ast.Name):
                out.append(UnsupportedStmt("Unsupported augmented assignment target.", line=ln))
                continue
            op_kind = _binop_from_ast(st.op)
            if op_kind is None:
                out.append(UnsupportedStmt("Unsupported augmented assignment operator.", line=ln))
                continue
            out.append(AssignStmt(st.target.id, BinaryOp(op_kind, Var(st.target.id), _lower_py_expr(st.value))))
            continue
        if isinstance(st, ast.For):
            if (
                isinstance(st.target, ast.Name)
                and isinstance(st.iter, ast.Call)
                and isinstance(st.iter.func, ast.Name)
                and st.iter.func.id == "range"
                and not st.orelse
                and 1 <= len(st.iter.args) <= 3
            ):
                r_args = [_lower_py_expr(a) for a in st.iter.args]
                consts = [eval_const_int(a) for a in r_args]
                if all(c is not None for c in consts):
                    c_vals = [c for c in consts if c is not None]
                    if len(c_vals) == 1:
                        start_v, stop_v, step_v = 0, c_vals[0], 1
                    elif len(c_vals) == 2:
                        start_v, stop_v, step_v = c_vals[0], c_vals[1], 1
                    else:
                        start_v, stop_v, step_v = c_vals[0], c_vals[1], c_vals[2]
                    body = _lower_py_stmts(st.body, set(known_locals) | {st.target.id})
                    out.append(
                        BoundedForStmt(
                            var=st.target.id,
                            start=start_v,
                            stop=stop_v,
                            step=step_v,
                            body=body,
                            inclusive=False,
                        )
                    )
                    continue
            out.append(UnsupportedStmt("Unbounded or non-range Python 'for' loop is unsupported.", line=ln))
            continue

        out.append(UnsupportedStmt(f"Unsupported Python statement {type(st).__name__}.", line=ln))

    return tuple(out)


def _extract_python_comment_contracts(source: str) -> dict[int, ContractSpec]:
    """Map target function start line (accounting for decorator lines too) to preceding `# @...` comment block."""
    tokens = tokenize(source, single_quote_is_string=True, hash_comments=True, emit_newlines=False)
    lines = source.split("\n")
    blocks_by_end_line: dict[int, list[Token]] = {}
    pending: list[Token] = []
    prev_line = -1
    for tok in tokens:
        if tok.kind == "COMMENT":
            if pending and tok.line > prev_line + 1:
                pending = [tok]
            else:
                pending.append(tok)
            prev_line = tok.line
        else:
            if pending:
                blocks_by_end_line[prev_line] = pending
                pending = []

    contracts_by_line: dict[int, ContractSpec] = {}
    for end_line, comment_toks in blocks_by_end_line.items():
        spec = parse_contract_block(comment_toks, Language.PYTHON)
        if not spec.is_axiom:
            continue
        # Walk forward past empty lines / decorators to locate the `def` line
        target_line = end_line + 1
        while target_line <= len(lines):
            stripped = lines[target_line - 1].strip()
            if not stripped or stripped.startswith("@") or stripped.startswith("#"):
                target_line += 1
                continue
            break
        contracts_by_line[target_line] = spec
    return contracts_by_line


def parse_python_polyglot(source: str, *, source_file: str | None = None) -> list[AxiomFunction]:
    """Parse a Python `.py` file with `# @axiom` comment contracts into `AxiomFunction` nodes."""
    normalized = normalize_source(source)
    try:
        tree = ast.parse(normalized, filename=source_file or "<string>")
    except SyntaxError as exc:
        raise ParseError(f"Python syntax error: {exc.msg}", line=exc.lineno or 0, col=exc.offset or 0) from exc

    contracts_by_def_line = _extract_python_comment_contracts(normalized)
    results: list[AxiomFunction] = []

    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        spec = contracts_by_def_line.get(node.lineno)
        if spec is None or not spec.is_axiom:
            continue

        override_map = dict(spec.param_types)
        params: list[Param] = []
        unsupported_reason: str | None = (
            "Async Python functions are unsupported." if isinstance(node, ast.AsyncFunctionDef) else None
        )

        if node.args.posonlyargs or node.args.kwonlyargs or node.args.vararg or node.args.kwarg:
            unsupported_reason = unsupported_reason or "Variadic or keyword-only Python parameters are unsupported."

        for arg in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs]:
            ann_ty = _python_type_from_ast(arg.annotation)
            if arg.annotation is not None and ann_ty is None and arg.arg not in override_map:
                unsupported_reason = unsupported_reason or f"Unsupported type annotation for parameter {arg.arg!r}."
            eff_ty = override_map.get(arg.arg, ann_ty if ann_ty is not None else IntType())
            params.append(Param(arg.arg, eff_ty))

        ret_ty = _python_type_from_ast(node.returns)
        if node.returns is not None and ret_ty is None:
            unsupported_reason = unsupported_reason or "Unsupported Python return type annotation."
        if ret_ty is None:
            # Infer BoolType from boolean return statements or default IntType
            has_bool_ret = any(
                isinstance(st, ast.Return)
                and isinstance(st.value, (ast.Compare, ast.BoolOp))
                or (
                    isinstance(st, ast.Return)
                    and isinstance(st.value, ast.Constant)
                    and isinstance(st.value.value, bool)
                )
                for st in ast.walk(node)
            )
            ret_ty = BoolType() if has_bool_ret else IntType()

        known_locals = {p.name for p in params}
        # Strip leading docstring expression cleanly
        body_nodes = list(node.body)
        if (
            body_nodes
            and isinstance(body_nodes[0], ast.Expr)
            and isinstance(body_nodes[0].value, ast.Constant)
            and isinstance(body_nodes[0].value.value, str)
        ):
            body_nodes = body_nodes[1:]

        body = _lower_py_stmts(body_nodes, known_locals)
        results.append(
            AxiomFunction(
                name=node.name,
                language=Language.PYTHON,
                params=tuple(params),
                return_type=ret_ty,
                requires=spec.requires,
                ensures=spec.ensures,
                body=body,
                mode=spec.mode,
                declared_platforms=spec.declared_platforms,
                source_file=source_file,
                line=node.lineno,
                unsupported_reason=unsupported_reason,
            )
        )

    return results
