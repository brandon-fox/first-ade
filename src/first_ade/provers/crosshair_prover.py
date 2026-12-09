"""Fail-closed CrossHair + Z3 prover backend."""

from __future__ import annotations

import hashlib
import importlib.util
import inspect
import sys
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Any

import crosshair.core as cc
import crosshair.core_and_libs as _cl  # noqa: F401  # registers CrossHair opcode patches
from crosshair.options import AnalysisKind, AnalysisOptionSet
from crosshair.statespace import AnalysisMessage, MessageType

from first_ade.ports import AxiomResult, VerdictStatus

_REFUTED_STATES = frozenset({MessageType.POST_FAIL, MessageType.EXEC_ERR, MessageType.POST_ERR})
_UNKNOWN_STATES = frozenset({MessageType.CANNOT_CONFIRM, MessageType.SYNTAX_ERR, MessageType.IMPORT_ERR})


def _discover_python_files(target: Path) -> list[Path]:
    if not target.exists():
        raise FileNotFoundError(f"Target path does not exist: {target}")
    if target.is_file():
        if target.suffix != ".py":
            raise ValueError(f"Expected a .py file, got: {target}")
        return [target]
    if target.is_dir():
        files = [p for p in sorted(target.rglob("*.py")) if p.name != "__init__.py" and not p.name.startswith("_")]
        return files
    raise ValueError(f"Unsupported target path: {target}")


def _load_module(path: Path) -> ModuleType:
    resolved = path.resolve()
    digest = hashlib.sha256(str(resolved).encode("utf-8")).hexdigest()[:12]
    module_name = f"_first_ade_target_{resolved.stem}_{digest}"
    spec = importlib.util.spec_from_file_location(module_name, resolved)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to create module spec for {resolved}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(module_name, None)
        raise
    return module


def _collect_axiom_functions(module: ModuleType) -> list[Callable[..., Any]]:
    funcs: list[Callable[..., Any]] = []
    for name, obj in inspect.getmembers(module, inspect.isfunction):
        if name.startswith("axiom_") and getattr(obj, "__module__", None) == module.__name__:
            funcs.append(obj)
    return sorted(funcs, key=lambda fn: fn.__code__.co_firstlineno)


def _classify_messages(
    messages: list[AnalysisMessage],
    skipped_reasons: list[str],
) -> tuple[VerdictStatus, str, str | None]:
    if any(m.state in _REFUTED_STATES for m in messages):
        first = next(m for m in messages if m.state in _REFUTED_STATES)
        return VerdictStatus.REFUTED, first.message, first.message
    if any(m.state == MessageType.PRE_UNSAT for m in messages):
        first = next(m for m in messages if m.state == MessageType.PRE_UNSAT)
        return VerdictStatus.VACUOUS, first.message, None
    if skipped_reasons:
        return VerdictStatus.UNKNOWN, f"Skipped unverified axiom: {'; '.join(skipped_reasons)}", None
    if any(m.state in _UNKNOWN_STATES for m in messages):
        first = next(m for m in messages if m.state in _UNKNOWN_STATES)
        return VerdictStatus.UNKNOWN, first.message, None
    if messages and all(m.state == MessageType.CONFIRMED for m in messages):
        return VerdictStatus.PROVED, messages[0].message, None
    return VerdictStatus.UNKNOWN, "Solver produced no confirmation verdict.", None


class CrossHairProver:
    """Prover implementation backed by CrossHair symbolic execution and Z3."""

    name: str = "crosshair-z3"

    def __init__(
        self,
        per_condition_timeout: float = 10.0,
        per_path_timeout: float = 3.0,
    ) -> None:
        if per_condition_timeout <= 0 or per_path_timeout <= 0:
            raise ValueError("Timeouts must be positive numbers.")
        self.per_condition_timeout = per_condition_timeout
        self.per_path_timeout = per_path_timeout

    def verify(self, target: Path) -> list[AxiomResult]:
        files = _discover_python_files(target)
        options = AnalysisOptionSet(
            analysis_kind=[AnalysisKind.icontract, AnalysisKind.PEP316],
            per_condition_timeout=self.per_condition_timeout,
            per_path_timeout=self.per_path_timeout,
            report_all=True,
        )
        results: list[AxiomResult] = []
        for file_path in files:
            parent_str = str(file_path.resolve().parent)
            added_path = parent_str not in sys.path
            if added_path:
                sys.path.insert(0, parent_str)
            try:
                module = _load_module(file_path)
                for fn in _collect_axiom_functions(module):
                    results.append(self._verify_function(fn, options))
            finally:
                if added_path and parent_str in sys.path:
                    sys.path.remove(parent_str)
        return results

    def _verify_function(self, fn: Callable[..., Any], options: AnalysisOptionSet) -> AxiomResult:
        t0 = time.perf_counter()
        messages: list[AnalysisMessage] = []
        skipped_reasons: list[str] = []
        try:
            checkables = cc.analyze_function(fn, options)
            for chk in checkables:
                reason = chk.skip_reason()
                if reason is not None:
                    skipped_reasons.append(reason)
                    continue
                messages.extend(chk.analyze())
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return AxiomResult(
                axiom_id=fn.__name__,
                prover=self.name,
                status=VerdictStatus.UNKNOWN,
                message=f"Prover error: {exc}",
                counterexample=None,
                elapsed_ms=elapsed_ms,
            )

        status, message, counterexample = _classify_messages(messages, skipped_reasons)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return AxiomResult(
            axiom_id=fn.__name__,
            prover=self.name,
            status=status,
            message=message,
            counterexample=counterexample,
            elapsed_ms=elapsed_ms,
        )
