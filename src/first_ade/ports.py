"""Thin prover-agnostic ports and verdict models."""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Protocol

__all__ = [
    "AxiomResult",
    "Prover",
    "VerdictStatus",
    "VerificationOptions",
    "VerificationSummary",
]

_VALID_PROFILES: frozenset[str] = frozenset({"debug", "release"})


def _validate_positive_finite(name: str, value: float) -> None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite positive number.")
    try:
        numeric = float(value)
    except OverflowError as exc:
        raise ValueError(f"{name} must be a finite positive number.") from exc
    if not math.isfinite(numeric) or numeric <= 0:
        raise ValueError(f"{name} must be a finite positive number.")


class VerdictStatus(str, Enum):
    """Strict, fail-closed verification outcomes."""

    PROVED = "proved"
    REFUTED = "refuted"
    UNKNOWN = "unknown"
    VACUOUS = "vacuous"


@dataclass(frozen=True)
class AxiomResult:
    """Result of verifying a single axiom against an implementation."""

    axiom_id: str
    prover: str
    status: VerdictStatus
    message: str
    counterexample: str | None = None
    elapsed_ms: float = 0.0
    language: str | None = None
    platform: str | None = None
    source_file: str | None = None


@dataclass(frozen=True)
class VerificationOptions:
    """Immutable, validated configuration options shared across provers and CLI."""

    timeout: float = 10.0
    per_path_timeout: float = 3.0
    platforms: tuple[str, ...] = ()
    profile: str | None = None
    rlimit: int | None = None
    native_check: bool = False

    def __post_init__(self) -> None:
        _validate_positive_finite("timeout", self.timeout)
        _validate_positive_finite("per_path_timeout", self.per_path_timeout)
        if not isinstance(self.platforms, tuple) or any(
            not isinstance(p, str) or not p.strip() for p in self.platforms
        ):
            raise ValueError("platforms must be a tuple of non-empty strings.")
        if self.profile is not None and (not isinstance(self.profile, str) or self.profile not in _VALID_PROFILES):
            raise ValueError("profile must be None, 'debug', or 'release'.")
        if self.rlimit is not None and (
            isinstance(self.rlimit, bool) or not isinstance(self.rlimit, int) or self.rlimit <= 0
        ):
            raise ValueError("rlimit must be None or a positive integer.")
        if not isinstance(self.native_check, bool):
            raise ValueError("native_check must be a bool.")


class Prover(Protocol):
    """Minimal contract every formal backend (CrossHair/Z3, Dafny, Lean) implements."""

    name: str

    def verify(self, target: Path) -> list[AxiomResult]: ...


@dataclass(frozen=True)
class VerificationSummary:
    """Fail-closed aggregate summary over one or more AxiomResult records."""

    results: tuple[AxiomResult, ...]

    @property
    def ok(self) -> bool:
        """Return True iff at least one axiom was verified and all are PROVED."""
        return bool(self.results) and all(r.status is VerdictStatus.PROVED for r in self.results)
