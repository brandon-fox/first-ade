"""Thin prover-agnostic ports and verdict models."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Protocol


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
