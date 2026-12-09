"""Isolated 3-stage fail-closed Z3 verification engine for Polyglot Typed IR."""

from __future__ import annotations

import math
import time
from collections.abc import Sequence
from typing import Any, Final

import z3

from first_ade.platforms import PlatformProfile
from first_ade.ports import AxiomResult, VerdictStatus
from first_ade.provers.polyglot.ir import (
    AxiomFunction,
    BoolType,
    BVType,
    ConcreteIRType,
    FPType,
    IntType,
    OptionType,
    SafeIntType,
    StringType,
    UnsupportedConstructError,
)
from first_ade.provers.polyglot.semantics import (
    OptionZ3Value,
    TrapRecord,
    TypedValue,
    format_fp_num,
    lower_axiom,
    z3_and,
    z3_or,
)

__all__ = [
    "PolyglotZ3Engine",
    "verify_axiom",
]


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


_Z3_MAX_UINT32: Final[int] = 0xFFFF_FFFF


def _timeout_to_ms(timeout_sec: float) -> int:
    if timeout_sec >= _Z3_MAX_UINT32 / 1000.0:
        return _Z3_MAX_UINT32
    return max(1, int(timeout_sec * 1000.0))


def _configure_solver(
    solver: Any,
    *,
    timeout_ms: int,
    rlimit: int | None,
    unsat_core: bool = False,
) -> None:
    solver.set("timeout", min(_Z3_MAX_UINT32, max(1, int(timeout_ms))))
    if rlimit is not None:
        solver.set("rlimit", min(_Z3_MAX_UINT32, max(1, int(rlimit))))
    solver.set("random_seed", 0)
    if unsat_core:
        solver.set("unsat_core", True)


def _format_typed_model_value(model: Any, typed_val: TypedValue) -> str:
    ty: ConcreteIRType = typed_val.ty

    if isinstance(ty, OptionType):
        opt: OptionZ3Value = typed_val.expr
        is_some_ev = model.eval(opt.is_some, model_completion=True)
        if z3.is_true(is_some_ev):
            inner_str = _format_typed_model_value(model, opt.as_typed_value())
            return f"Some({inner_str})"
        return "None"

    ev = model.eval(typed_val.expr, model_completion=True)

    if isinstance(ty, BVType):
        if z3.is_bv_value(ev):
            return str(int(ev.as_signed_long())) if ty.signed else str(int(ev.as_long()))
        return str(ev)

    if isinstance(ty, FPType):
        if z3.is_fp_value(ev) or isinstance(ev, z3.FPNumRef):
            return format_fp_num(ev)
        return str(ev)

    if isinstance(ty, BoolType):
        if z3.is_true(ev):
            return "true"
        if z3.is_false(ev):
            return "false"
        return str(ev)

    if isinstance(ty, (IntType, SafeIntType)):
        if z3.is_int_value(ev):
            return str(int(ev.as_long()))
        return str(ev)

    if isinstance(ty, StringType):
        if z3.is_string_value(ev):
            return repr(str(ev.as_string()))
        return str(ev)

    return str(ev)


def _format_param_assignments(params: tuple[tuple[str, TypedValue], ...], model: Any) -> str:
    parts = [f"{name}={_format_typed_model_value(model, tv)}" for name, tv in params]
    return ", ".join(parts)


def _format_trap_counterexample(
    trap: TrapRecord,
    params: tuple[tuple[str, TypedValue], ...],
    model: Any,
) -> str:
    param_str = _format_param_assignments(params, model)
    return f"trap={trap.kind.value}({param_str})"


def _format_postcondition_counterexample(
    params: tuple[tuple[str, TypedValue], ...],
    return_value: TypedValue | None,
    model: Any,
) -> str:
    param_str = _format_param_assignments(params, model)
    res_str = _format_typed_model_value(model, return_value) if return_value is not None else "<none>"
    if param_str:
        return f"{param_str} -> result={res_str}"
    return f"result={res_str}"


class PolyglotZ3Engine:
    """Isolated 3-stage fail-closed Z3 verifier for canonical Polyglot Typed IR."""

    def __init__(
        self,
        *,
        timeout: float = 10.0,
        rlimit: int | None = None,
        prover_name: str = "polyglot-z3",
    ) -> None:
        self._timeout = _validate_timeout(timeout)
        self._rlimit = _validate_rlimit(rlimit)
        if not isinstance(prover_name, str) or not prover_name.strip():
            raise ValueError("prover_name must be a non-empty string.")
        self._prover_name = prover_name

    def verify_axiom(
        self,
        fn: AxiomFunction,
        platform: PlatformProfile,
        *,
        timeout: float | None = None,
        rlimit: int | None = None,
        profile: str | None = None,
        prover_name: str | None = None,
        axiom_id: str | None = None,
        source_file: str | None = None,
    ) -> AxiomResult:
        """Verify a single AxiomFunction on one PlatformProfile in a fresh isolated z3.Context."""
        if not isinstance(platform, PlatformProfile):
            raise TypeError(f"platform must be a PlatformProfile, got {type(platform).__name__}.")

        eff_timeout = self._timeout if timeout is None else _validate_timeout(timeout)
        eff_rlimit = self._rlimit if rlimit is None else _validate_rlimit(rlimit)
        eff_platform = platform.with_profile(profile)
        if prover_name is not None and (not isinstance(prover_name, str) or not prover_name.strip()):
            raise ValueError("prover_name must be a non-empty string.")
        if axiom_id is not None and (not isinstance(axiom_id, str) or not axiom_id.strip()):
            raise ValueError("axiom_id must be a non-empty string.")
        resolved_prover = self._prover_name if prover_name is None else prover_name
        resolved_axiom_id = fn.name if axiom_id is None else axiom_id
        resolved_lang = fn.canonical_language.value
        resolved_source = fn.source_file if source_file is None else source_file
        resolved_platform = eff_platform.name

        t0 = time.perf_counter()

        def _result(status: VerdictStatus, message: str, counterexample: str | None = None) -> AxiomResult:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return AxiomResult(
                axiom_id=resolved_axiom_id,
                prover=resolved_prover,
                status=status,
                message=message,
                counterexample=counterexample,
                elapsed_ms=elapsed_ms,
                language=resolved_lang,
                platform=resolved_platform,
                source_file=resolved_source,
            )

        # Pre-flight fail-closed checks
        if fn.unsupported_reason is not None:
            loc = f" (line {fn.line})" if fn.line > 0 else ""
            return _result(VerdictStatus.UNKNOWN, f"Unsupported construct: {fn.unsupported_reason}{loc}")

        if not fn.ensures:
            return _result(VerdictStatus.UNKNOWN, "Axiom has no @ensures postcondition.")

        # Fresh isolated Z3 context per axiom (zero cross-contamination with CrossHair or siblings)
        ctx = z3.Context()
        try:
            lowered = lower_axiom(fn, eff_platform, ctx=ctx, explicit_profile=profile)
        except UnsupportedConstructError as exc:
            return _result(VerdictStatus.UNKNOWN, f"Unsupported construct: {exc}")

        timeout_ms = _timeout_to_ms(eff_timeout)
        all_preconds: list[tuple[str, Any]] = [*lowered.param_domains, *lowered.requires]
        all_precond_exprs: list[Any] = [expr for _, expr in all_preconds]

        # -------------------------------------------------------------------
        # Stage 1: Vacuity Check (with unsat_core; theory_axioms untracked)
        # -------------------------------------------------------------------
        s1 = z3.Solver(ctx=ctx)
        _configure_solver(s1, timeout_ms=timeout_ms, rlimit=eff_rlimit, unsat_core=True)
        for ax in lowered.theory_axioms:
            s1.add(ax)
        for label, expr in all_preconds:
            s1.assert_and_track(expr, label)

        r1 = s1.check()
        if r1 == z3.unsat:
            core_labels = ", ".join(str(c) for c in s1.unsat_core())
            return _result(
                VerdictStatus.VACUOUS,
                f"Vacuous preconditions: @requires/domain constraints are unsatisfiable (unsat core: [{core_labels}]).",
            )
        if r1 == z3.unknown:
            reason = str(s1.reason_unknown())
            return _result(VerdictStatus.UNKNOWN, f"Stage 1 vacuity check inconclusive: {reason}")

        # -------------------------------------------------------------------
        # Stage 2: Reachable Trap / UB / Precision-Loss & Return Completeness
        # -------------------------------------------------------------------
        if lowered.traps:
            s2 = z3.Solver(ctx=ctx)
            _configure_solver(s2, timeout_ms=timeout_ms, rlimit=eff_rlimit, unsat_core=False)
            for ax in lowered.theory_axioms:
                s2.add(ax)
            for expr in all_precond_exprs:
                s2.add(expr)
            s2.add(z3_or([trap.guard for trap in lowered.traps], ctx))
            r2 = s2.check()
            if r2 == z3.unknown:
                reason = str(s2.reason_unknown())
                return _result(VerdictStatus.UNKNOWN, f"Stage 2 trap reachability check inconclusive: {reason}")
            if r2 == z3.sat:
                model = s2.model()
                triggered = lowered.traps[0]
                for trap in lowered.traps:
                    if z3.is_true(model.eval(trap.guard, model_completion=True)):
                        triggered = trap
                        break
                cex = _format_trap_counterexample(triggered, lowered.params, model)
                return _result(
                    VerdictStatus.REFUTED,
                    f"Reachable trap ({triggered.kind.value}): {triggered.message}",
                    counterexample=cex,
                )

        if lowered.return_value is None or not z3.is_true(lowered.returned):
            s_ret = z3.Solver(ctx=ctx)
            _configure_solver(s_ret, timeout_ms=timeout_ms, rlimit=eff_rlimit, unsat_core=False)
            for ax in lowered.theory_axioms:
                s_ret.add(ax)
            for expr in all_precond_exprs:
                s_ret.add(expr)
            s_ret.add(z3.Not(lowered.returned, ctx=ctx))
            r_ret = s_ret.check()
            if r_ret == z3.sat:
                return _result(
                    VerdictStatus.UNKNOWN,
                    "Function may exit without returning a value on a reachable path.",
                )
            if r_ret == z3.unknown:
                reason = str(s_ret.reason_unknown())
                return _result(VerdictStatus.UNKNOWN, f"Return-completeness check inconclusive: {reason}")

        # -------------------------------------------------------------------
        # Stage 3: Universal Postcondition Proof
        # -------------------------------------------------------------------
        s3 = z3.Solver(ctx=ctx)
        _configure_solver(s3, timeout_ms=timeout_ms, rlimit=eff_rlimit, unsat_core=False)
        for ax in lowered.theory_axioms:
            s3.add(ax)
        for expr in all_precond_exprs:
            s3.add(expr)
        s3.add(z3.Not(z3_and(lowered.ensures, ctx), ctx=ctx))

        r3 = s3.check()
        if r3 == z3.unsat:
            return _result(
                VerdictStatus.PROVED,
                f"Proved for all inputs on {resolved_platform} ({lowered.effective_mode.value}).",
            )
        if r3 == z3.sat:
            model = s3.model()
            cex = _format_postcondition_counterexample(lowered.params, lowered.return_value, model)
            return _result(
                VerdictStatus.REFUTED,
                f"Postcondition violated on {resolved_platform} ({lowered.effective_mode.value}).",
                counterexample=cex,
            )

        reason = str(s3.reason_unknown())
        return _result(VerdictStatus.UNKNOWN, f"Stage 3 proof inconclusive: {reason}")

    def verify_matrix(
        self,
        fn: AxiomFunction,
        platforms: Sequence[PlatformProfile],
        *,
        profile: str | None = None,
        timeout: float | None = None,
        rlimit: int | None = None,
        source_file: str | None = None,
    ) -> list[AxiomResult]:
        """Verify an AxiomFunction across a sequence of PlatformProfiles in exact order."""
        platform_list = list(platforms)
        multi = len(platform_list) > 1
        results: list[AxiomResult] = []
        for plat in platform_list:
            aid = f"{fn.name}@{plat.name}" if multi else fn.name
            results.append(
                self.verify_axiom(
                    fn,
                    plat,
                    timeout=timeout,
                    rlimit=rlimit,
                    profile=profile,
                    axiom_id=aid,
                    source_file=source_file,
                )
            )
        return results


def verify_axiom(
    fn: AxiomFunction,
    platform: PlatformProfile,
    *,
    timeout: float = 10.0,
    rlimit: int | None = None,
    profile: str | None = None,
    prover_name: str = "polyglot-z3",
    axiom_id: str | None = None,
    source_file: str | None = None,
) -> AxiomResult:
    """Convenience wrapper executing PolyglotZ3Engine.verify_axiom."""
    engine = PolyglotZ3Engine(timeout=timeout, rlimit=rlimit, prover_name=prover_name)
    return engine.verify_axiom(
        fn,
        platform,
        profile=profile,
        axiom_id=axiom_id,
        source_file=source_file,
    )
