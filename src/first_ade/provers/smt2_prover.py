"""Native fail-closed SMT-LIB2 (.smt2) prover backed by isolated Z3 contexts."""

from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import z3

from first_ade.ports import AxiomResult, VerdictStatus
from first_ade.provers.polyglot.semantics import format_fp_num

__all__ = ["SmtLib2Prover"]

_IGNORED_DIRS: Final[frozenset[str]] = frozenset(
    {
        "__pycache__",
        "node_modules",
        "target",
        ".venv",
        ".git",
    }
)

_FORBIDDEN_SMT2_COMMANDS: Final[frozenset[str]] = frozenset(
    {
        "reset",
        "reset-assertions",
    }
)

_VALID_SMT2_COMMANDS: Final[frozenset[str]] = frozenset(
    {
        "assert",
        "check-sat",
        "check-sat-assuming",
        "declare-const",
        "declare-datatype",
        "declare-datatypes",
        "declare-fun",
        "declare-sort",
        "define-fun",
        "define-fun-rec",
        "define-funs-rec",
        "define-sort",
        "echo",
        "eval",
        "exit",
        "get-assertions",
        "get-assignment",
        "get-info",
        "get-model",
        "get-option",
        "get-proof",
        "get-unsat-assumptions",
        "get-unsat-core",
        "get-value",
        "maximize",
        "minimize",
        "pop",
        "push",
        "set-info",
        "set-logic",
        "set-option",
        "simplify",
    }
)

# Logics verified empirically to produce zero C stderr warnings in Z3 5.5.0.0
_VALID_SMT2_LOGICS: Final[frozenset[str]] = frozenset(
    {
        "ABV",
        "ALIA",
        "ALL",
        "AUFLIA",
        "AUFLIRA",
        "AUFNIRA",
        "BV",
        "FP",
        "HORN",
        "LIA",
        "LRA",
        "NIA",
        "NRA",
        "QF_ABV",
        "QF_ABVFP",
        "QF_ABVFPLRA",
        "QF_ALIA",
        "QF_AUFBV",
        "QF_AUFLIA",
        "QF_AUFLIRA",
        "QF_AUFNIA",
        "QF_AUFNIRA",
        "QF_AX",
        "QF_BV",
        "QF_BVFP",
        "QF_BVFPLIA",
        "QF_BVFPLRA",
        "QF_DT",
        "QF_FD",
        "QF_FP",
        "QF_FPBV",
        "QF_FPLRA",
        "QF_IDL",
        "QF_LIA",
        "QF_LIRA",
        "QF_LRA",
        "QF_NIA",
        "QF_NIRA",
        "QF_NRA",
        "QF_RDL",
        "QF_S",
        "QF_SLIA",
        "QF_SNIA",
        "QF_S_LIA",
        "QF_UF",
        "QF_UFBV",
        "QF_UFBVFP",
        "QF_UFDT",
        "QF_UFDTLIA",
        "QF_UFDTLIRA",
        "QF_UFDTNIA",
        "QF_UFFP",
        "QF_UFIDL",
        "QF_UFLIA",
        "QF_UFLIRA",
        "QF_UFLRA",
        "QF_UFNIA",
        "QF_UFNIRA",
        "QF_UFNRA",
        "UF",
        "UFBV",
        "UFDT",
        "UFDTLIA",
        "UFDTLIRA",
        "UFDTNIA",
        "UFDTNIRA",
        "UFIDL",
        "UFLIA",
        "UFLRA",
        "UFNIA",
        "UFNRA",
    }
)

_Z3_MAX_UINT32: Final[int] = 0xFFFF_FFFF

_AXIOM_DIRECTIVE_RE: Final[re.Pattern[str]] = re.compile(r"^\s*;+\s*@axiom(?:\s+(.*))?$")
_GOAL_DIRECTIVE_RE: Final[re.Pattern[str]] = re.compile(r"^\s*;+\s*@goal(?:\s+(.*))?$")


@dataclass(frozen=True)
class _Smt2Section:
    name: str
    assumptions: str
    goal: str | None


def _validate_timeout(value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("timeout must be a finite positive number.")
    try:
        numeric = float(value)
    except OverflowError as exc:
        raise ValueError("timeout must be a finite positive number.") from exc
    if not math.isfinite(numeric) or numeric <= 0:
        raise ValueError("timeout must be a finite positive number.")
    return numeric


def _validate_rlimit(value: int | None) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("rlimit must be None or a positive integer.")
    return value


def _decode_z3_exception(exc: z3.Z3Exception) -> str:
    raw = getattr(exc, "value", exc)
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace").strip()
    return str(raw).strip()


def _timeout_to_ms(timeout_sec: float) -> int:
    if timeout_sec >= _Z3_MAX_UINT32 / 1000.0:
        return _Z3_MAX_UINT32
    return max(1, int(timeout_sec * 1000.0))


def _configure_solver(
    solver: Any,
    *,
    timeout_ms: int,
    rlimit: int | None,
    unsat_core: bool,
) -> None:
    solver.set("timeout", min(_Z3_MAX_UINT32, max(1, int(timeout_ms))))
    if rlimit is not None:
        solver.set("rlimit", min(_Z3_MAX_UINT32, max(1, int(rlimit))))
    solver.set("random_seed", 0)
    if unsat_core:
        solver.set("unsat_core", True)


def _validate_smt2_structure(
    text: str,
    *,
    forbid_exit: bool = False,
    initial_push_depth: int = 0,
    min_push_depth: int = 0,
) -> int:
    """Validate s-expression structure, top-level commands, logics, push/pop balance, and exit safety.

    Returns the final push depth after processing all top-level commands. Raises ValueError on
    unbalanced parentheses, unterminated strings/quoted symbols, stray top-level tokens,
    empty `()`, unknown or forbidden commands (`reset`, `reset-assertions`), unsupported
    `set-logic` identifiers, unbalanced `pop` dropping below `min_push_depth`, premature
    `exit`, or commands following `exit`.
    """
    n = len(text)
    i = 0
    depth = 0
    expect_head = False
    current_cmd: str | None = None
    cmd_args: list[tuple[str, str]] = []
    push_depth = initial_push_depth
    saw_exit = False
    tracked_cmds = frozenset({"set-logic", "push", "pop", "exit"})

    while i < n:
        ch = text[i]

        # Whitespace
        if ch.isspace():
            i += 1
            continue

        # Line comment
        if ch == ";":
            newline_pos = text.find("\n", i)
            i = n if newline_pos == -1 else newline_pos + 1
            continue

        # String literal ("..." with "" escape)
        if ch == '"':
            if depth == 0:
                raise ValueError("Unexpected top-level string literal outside s-expression.")
            if expect_head:
                raise ValueError("Expected SMT-LIB2 command name after '(', got string literal.")
            i += 1
            closed = False
            while i < n:
                if text[i] == '"':
                    if i + 1 < n and text[i + 1] == '"':
                        i += 2
                        continue
                    i += 1
                    closed = True
                    break
                i += 1
            if not closed:
                raise ValueError("Unterminated string literal in SMT-LIB2 input.")
            if depth == 1 and current_cmd in tracked_cmds:
                cmd_args.append(("string", ""))
            continue

        # Quoted symbol (|...|)
        if ch == "|":
            if depth == 0:
                raise ValueError("Unexpected top-level quoted symbol outside s-expression.")
            start = i + 1
            end = text.find("|", start)
            if end == -1:
                raise ValueError("Unterminated quoted symbol '|...|' in SMT-LIB2 input.")
            sym = text[start:end]
            i = end + 1
            if expect_head:
                if sym in _FORBIDDEN_SMT2_COMMANDS:
                    raise ValueError(f"Forbidden SMT-LIB2 command: {sym!r} is not permitted.")
                if sym not in _VALID_SMT2_COMMANDS:
                    raise ValueError(f"Unknown SMT-LIB2 command: {sym!r}.")
                current_cmd = sym
                expect_head = False
            elif depth == 1 and current_cmd in tracked_cmds:
                cmd_args.append(("quoted_sym", sym))
            continue

        # Opening parenthesis
        if ch == "(":
            if depth == 0:
                if saw_exit:
                    raise ValueError("Unexpected SMT-LIB2 command after '(exit)'.")
                expect_head = True
                current_cmd = None
                cmd_args = []
            elif expect_head:
                raise ValueError("Expected SMT-LIB2 command name after '(', got nested '('.")
            elif depth == 1 and current_cmd in tracked_cmds:
                cmd_args.append(("list", "("))
            depth += 1
            i += 1
            continue

        # Closing parenthesis
        if ch == ")":
            if depth == 0:
                raise ValueError("Unmatched ')' in SMT-LIB2 input.")
            if expect_head:
                raise ValueError("Empty top-level s-expression '()' in SMT-LIB2 input.")
            depth -= 1
            i += 1
            if depth == 0:
                if current_cmd == "exit":
                    if cmd_args:
                        raise ValueError("Malformed '(exit)' command: expected no arguments.")
                    if forbid_exit:
                        raise ValueError("Premature '(exit)' command before '; @goal' is not allowed.")
                    saw_exit = True
                elif current_cmd == "set-logic":
                    if len(cmd_args) != 1 or cmd_args[0][0] not in ("atom", "quoted_sym"):
                        raise ValueError("Malformed '(set-logic ...)' command: expected a single logic symbol.")
                    logic_name = cmd_args[0][1]
                    if logic_name not in _VALID_SMT2_LOGICS:
                        raise ValueError(f"Unsupported SMT-LIB2 logic: {logic_name!r}.")
                elif current_cmd == "push":
                    if len(cmd_args) == 0:
                        n_push = 1
                    elif len(cmd_args) == 1 and cmd_args[0][0] == "atom" and cmd_args[0][1].isdigit():
                        n_push = int(cmd_args[0][1])
                    else:
                        raise ValueError("Malformed '(push ...)' command: expected optional non-negative integer.")
                    push_depth += n_push
                elif current_cmd == "pop":
                    if len(cmd_args) == 0:
                        n_pop = 1
                    elif len(cmd_args) == 1 and cmd_args[0][0] == "atom" and cmd_args[0][1].isdigit():
                        n_pop = int(cmd_args[0][1])
                    else:
                        raise ValueError("Malformed '(pop ...)' command: expected optional non-negative integer.")
                    push_depth -= n_pop
                    if push_depth < min_push_depth:
                        raise ValueError("Unbalanced '(pop)' would clear assertions from before '; @goal'.")
                current_cmd = None
                cmd_args = []
            continue

        # Atom token
        start = i
        while i < n and not text[i].isspace() and text[i] not in '();|"':
            i += 1
        token = text[start:i]
        if depth == 0:
            raise ValueError(f"Unexpected top-level token outside s-expression: {token!r}.")
        if expect_head:
            if token in _FORBIDDEN_SMT2_COMMANDS:
                raise ValueError(f"Forbidden SMT-LIB2 command: {token!r} is not permitted.")
            if token not in _VALID_SMT2_COMMANDS:
                raise ValueError(f"Unknown SMT-LIB2 command: {token!r}.")
            current_cmd = token
            expect_head = False
        elif depth == 1 and current_cmd in tracked_cmds:
            cmd_args.append(("atom", token))

    if depth != 0:
        raise ValueError("Unclosed '(' in SMT-LIB2 input.")

    return push_depth


def _parse_smt2_sections(source: str) -> tuple[list[_Smt2Section], bool]:
    """Parse `; @axiom <name>` and `; @goal` sections using SMT-LIB2 lexer state.

    Directives are recognized ONLY in top-level comments outside string literals
    (`"..."` with `""` escapes) and quoted symbols (`|...|`).
    Returns `(sections, has_non_comment_content)`.
    """
    lines = source.split("\n")
    preamble_lines: list[str] = []
    sections_raw: list[tuple[str, list[str], list[str] | None]] = []
    seen_names: set[str] = set()

    current_name: str | None = None
    current_assumptions: list[str] = []
    current_goal: list[str] | None = None

    in_string = False
    in_quoted_sym = False
    has_non_comment_content = False

    for line in lines:
        if not in_string and not in_quoted_sym:
            axiom_match = _AXIOM_DIRECTIVE_RE.match(line)
            if axiom_match is not None:
                raw_arg = axiom_match.group(1)
                name = raw_arg.strip() if raw_arg is not None else ""
                if not name or any(ch.isspace() for ch in name):
                    raise ValueError(f"Malformed '; @axiom' directive: expected single axiom name, got {line!r}.")
                if name in seen_names:
                    raise ValueError(f"Duplicate '; @axiom {name}' in SMT-LIB2 file.")
                seen_names.add(name)

                if current_name is not None:
                    sections_raw.append((current_name, current_assumptions, current_goal))

                current_name = name
                current_assumptions = []
                current_goal = None
                continue

            goal_match = _GOAL_DIRECTIVE_RE.match(line)
            if goal_match is not None:
                if current_name is None:
                    raise ValueError("Found '; @goal' marker before any '; @axiom <name>' section.")
                if current_goal is not None:
                    raise ValueError(f"Duplicate '; @goal' marker in axiom {current_name!r}.")
                current_goal = []
                continue

        if current_name is None:
            preamble_lines.append(line)
        elif current_goal is None:
            current_assumptions.append(line)
        else:
            current_goal.append(line)

        # Advance SMT-LIB2 lexical state across this line
        i = 0
        m = len(line)
        while i < m:
            ch = line[i]
            if in_string:
                if ch == '"':
                    if i + 1 < m and line[i + 1] == '"':
                        i += 2
                        continue
                    in_string = False
                i += 1
                continue
            if in_quoted_sym:
                if ch == "|":
                    in_quoted_sym = False
                i += 1
                continue
            if ch.isspace():
                i += 1
                continue
            if ch == ";":
                break
            has_non_comment_content = True
            if ch == '"':
                in_string = True
            elif ch == "|":
                in_quoted_sym = True
            i += 1

    if current_name is not None:
        sections_raw.append((current_name, current_assumptions, current_goal))

    preamble_text = "\n".join(preamble_lines)
    if not sections_raw:
        return [], has_non_comment_content

    if preamble_text.strip():
        _validate_smt2_structure(preamble_text, forbid_exit=True)

    prefix = f"{preamble_text}\n" if preamble_text.strip() else ""
    sections: list[_Smt2Section] = []
    for name, assume_lines, goal_lines in sections_raw:
        assumptions = prefix + "\n".join(assume_lines)
        goal = "\n".join(goal_lines) if goal_lines is not None else None
        sections.append(_Smt2Section(name=name, assumptions=assumptions, goal=goal))

    return sections, True


def _read_smt2_file(path: Path) -> str:
    raw = path.read_bytes()
    if b"\x00" in raw:
        raise ValueError(f"SMT-LIB2 file contains NUL byte: {path}")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Invalid UTF-8 encoding in SMT-LIB2 file {path}: {exc}") from exc
    text = text.removeprefix("\ufeff")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def _discover_smt2_files(root: Path) -> list[Path]:
    discovered: list[Path] = []
    visited_dirs: set[Path] = {root.resolve()}

    def _walk(directory: Path) -> None:
        entries = sorted(directory.iterdir(), key=lambda p: p.name)
        for entry in entries:
            if entry.is_symlink() and not entry.exists():
                raise FileNotFoundError(f"Broken symlink encountered: {entry}")
            if entry.is_dir():
                if entry.name in _IGNORED_DIRS:
                    continue
                resolved = entry.resolve()
                if resolved in visited_dirs:
                    continue
                visited_dirs.add(resolved)
                _walk(entry)
            elif entry.is_file() and entry.suffix == ".smt2":
                discovered.append(entry)

    _walk(root)
    return discovered


def _format_smt2_value(val: Any) -> str:
    if z3.is_fp_value(val) or isinstance(val, z3.FPNumRef):
        return format_fp_num(val)
    if z3.is_bool(val):
        if z3.is_true(val):
            return "true"
        if z3.is_false(val):
            return "false"
        return str(val)
    if z3.is_int_value(val):
        return str(int(val.as_long()))
    if z3.is_bv_value(val):
        return str(int(val.as_long()))
    if z3.is_string_value(val):
        return repr(str(val.as_string()))
    if z3.is_rational_value(val):
        return str(val.as_fraction())
    return str(val)


def _format_smt2_model(model: Any) -> str:
    all_decls = list(model.decls())
    scalar_decls = sorted((d for d in all_decls if int(d.arity()) == 0), key=lambda d: str(d.name()))
    if scalar_decls:
        return ", ".join(f"{d.name()} = {_format_smt2_value(model[d])}" for d in scalar_decls)
    if all_decls:
        ordered = sorted(all_decls, key=lambda d: str(d.name()))
        return ", ".join(f"{d.name()} = {model[d]}" for d in ordered)
    return "(trivial model: goal is satisfiable with no free constants)"


class SmtLib2Prover:
    """Native SMT-LIB2 (.smt2) prover implementing first_ade.ports.Prover."""

    name: str = "smtlib2-z3"

    def __init__(
        self,
        *,
        timeout: float = 10.0,
        rlimit: int | None = None,
        platform: str | None = None,
    ) -> None:
        self._timeout = _validate_timeout(timeout)
        self._rlimit = _validate_rlimit(rlimit)
        if platform is not None and (not isinstance(platform, str) or not platform.strip()):
            raise ValueError("platform must be None or a non-empty string.")
        self._platform = platform

    def verify(self, target: Path) -> list[AxiomResult]:
        """Verify a single `.smt2` file or recursively verify all `.smt2` files in a directory."""
        if not target.exists():
            raise FileNotFoundError(f"Target path does not exist: {target}")

        if target.is_file():
            if target.suffix != ".smt2":
                raise ValueError(f"Expected a .smt2 file, got: {target}")
            text = _read_smt2_file(target)
            return self.verify_source(text, source_file=str(target))

        if target.is_dir():
            results: list[AxiomResult] = []
            for file_path in _discover_smt2_files(target):
                text = _read_smt2_file(file_path)
                results.extend(self.verify_source(text, source_file=str(file_path)))
            return results

        raise ValueError(f"Unsupported target path: {target}")

    def verify_source(self, source: str, *, source_file: str | None = None) -> list[AxiomResult]:
        """Verify SMT-LIB2 source text containing zero or more `; @axiom <name>` sections."""
        if not isinstance(source, str):
            raise ValueError("SMT-LIB2 source must be a string.")
        if "\x00" in source:
            raise ValueError("SMT-LIB2 source contains NUL byte.")

        normalized = source.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
        sections, has_non_comment_content = _parse_smt2_sections(normalized)

        if not sections:
            if has_non_comment_content:
                _validate_smt2_structure(normalized)
                ctx_check = z3.Context()
                try:
                    z3.parse_smt2_string(normalized, ctx=ctx_check)
                except z3.Z3Exception as exc:
                    raise ValueError(f"SMT-LIB2 syntax error: {_decode_z3_exception(exc)}") from exc
            return []

        return [self._verify_section(section, source_file=source_file) for section in sections]

    def _verify_section(self, section: _Smt2Section, *, source_file: str | None) -> AxiomResult:
        t0 = time.perf_counter()
        timeout_ms = _timeout_to_ms(self._timeout)

        def _result(status: VerdictStatus, message: str, counterexample: str | None = None) -> AxiomResult:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return AxiomResult(
                axiom_id=section.name,
                prover=self.name,
                status=status,
                message=message,
                counterexample=counterexample,
                elapsed_ms=elapsed_ms,
                language="smt2",
                platform=self._platform,
                source_file=source_file,
            )

        # Validate & parse assumptions upfront (syntax errors MUST raise ValueError, never UNKNOWN/VACUOUS)
        assume_push_depth = _validate_smt2_structure(
            section.assumptions,
            forbid_exit=True,
            initial_push_depth=0,
            min_push_depth=0,
        )
        ctx1 = z3.Context()
        try:
            assume_asserts = z3.parse_smt2_string(section.assumptions, ctx=ctx1)
        except z3.Z3Exception as exc:
            raise ValueError(
                f"SMT-LIB2 parse error in axiom {section.name!r} assumptions: {_decode_z3_exception(exc)}"
            ) from exc

        if section.goal is None:
            return _result(VerdictStatus.UNKNOWN, "Missing '; @goal' marker.")

        # Validate @goal commands against assumption-wiping (pop below assume_push_depth, reset, bad logics)
        _validate_smt2_structure(
            section.goal,
            forbid_exit=False,
            initial_push_depth=assume_push_depth,
            min_push_depth=assume_push_depth,
        )

        # Parse full script (assumptions + goal) UPFRONT before Stage 1 check
        # so vacuous assumptions never mask syntax errors in @goal.
        full_text = f"{section.assumptions}\n{section.goal}"
        ctx2 = z3.Context()
        try:
            full_asserts = z3.parse_smt2_string(full_text, ctx=ctx2)
        except z3.Z3Exception as exc:
            raise ValueError(
                f"SMT-LIB2 parse error in axiom {section.name!r} @goal: {_decode_z3_exception(exc)}"
            ) from exc

        if len(full_asserts) <= len(assume_asserts):
            return _result(VerdictStatus.UNKNOWN, "No assertions found after '; @goal'.")

        # Stage 1 — Vacuity check on assumptions with unsat_core
        s1 = z3.Solver(ctx=ctx1)
        _configure_solver(s1, timeout_ms=timeout_ms, rlimit=self._rlimit, unsat_core=True)
        for idx, expr in enumerate(assume_asserts):
            s1.assert_and_track(expr, f"assume_{idx}")

        r1 = s1.check()
        if r1 == z3.unsat:
            core = ", ".join(str(c) for c in s1.unsat_core())
            return _result(
                VerdictStatus.VACUOUS,
                f"Vacuous assumptions before '; @goal' (unsat core: [{core}]).",
            )
        if r1 == z3.unknown:
            reason = str(s1.reason_unknown())
            return _result(VerdictStatus.UNKNOWN, f"Assumptions satisfiability check inconclusive: {reason}")

        # Stage 2 — Refutation check on assumptions + negated goal
        s2 = z3.Solver(ctx=ctx2)
        _configure_solver(s2, timeout_ms=timeout_ms, rlimit=self._rlimit, unsat_core=False)
        for expr in full_asserts:
            s2.add(expr)

        r2 = s2.check()
        if r2 == z3.unsat:
            return _result(
                VerdictStatus.PROVED,
                "Goal proved (negated goal is unsatisfiable under assumptions).",
            )
        if r2 == z3.sat:
            cex = _format_smt2_model(s2.model())
            return _result(
                VerdictStatus.REFUTED,
                "Goal refuted by Z3 counterexample model.",
                counterexample=cex,
            )

        reason = str(s2.reason_unknown())
        return _result(VerdictStatus.UNKNOWN, f"Goal verification inconclusive: {reason}")
