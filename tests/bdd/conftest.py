"""Shared fixtures and polyglot verification helpers for pytest-bdd suites."""

from __future__ import annotations

import json
import textwrap
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from click.testing import CliRunner, Result

from first_ade.cli import main
from first_ade.ports import AxiomResult, VerdictStatus, VerificationOptions
from first_ade.provers.crosshair_prover import CrossHairProver
from first_ade.provers.registry import ProverRegistry

REPO_ROOT = Path(__file__).resolve().parents[2]

_IMMUTABLE_CROSSHAIR_CACHE: dict[tuple[str, float], list[AxiomResult]] = {}


def cached_crosshair_verify(rel_path: str, *, timeout: float = 10.0) -> list[AxiomResult]:
    """Verify an immutable repository Python module once per pytest session."""
    key = (rel_path, timeout)
    if key not in _IMMUTABLE_CROSSHAIR_CACHE:
        prover = CrossHairProver(per_condition_timeout=timeout, per_path_timeout=min(3.0, timeout))
        _IMMUTABLE_CROSSHAIR_CACHE[key] = prover.verify(REPO_ROOT / rel_path)
    return _IMMUTABLE_CROSSHAIR_CACHE[key]


def verify_source_text(
    tmp_path: Path,
    filename: str,
    code: str,
    *,
    platforms: tuple[str, ...] = (),
    profile: str | None = None,
    timeout: float = 5.0,
    rlimit: int | None = None,
    native_check: bool = False,
) -> tuple[Path, list[AxiomResult]]:
    """Write dedented source text under `tmp_path` and verify via `ProverRegistry`."""
    target = tmp_path / filename
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(textwrap.dedent(code).lstrip("\n"), encoding="utf-8")
    opts = VerificationOptions(
        timeout=timeout,
        platforms=platforms,
        profile=profile,
        rlimit=rlimit,
        native_check=native_check,
    )
    results = ProverRegistry(opts).verify(target)
    return target, results


def status_by_id(results: list[AxiomResult]) -> dict[str, str]:
    """Map axiom_id strings to lowercase VerdictStatus string values."""
    return {row.axiom_id: row.status.value for row in results}


def run_cli_args(args: list[str]) -> Result:
    """Invoke the `first-ade` Click CLI with isolated CliRunner."""
    return CliRunner().invoke(main, args)


def parse_cli_json(result: Result) -> dict[str, Any]:
    """Parse JSON stdout produced by `first-ade verify --format json`."""
    data: dict[str, Any] = json.loads(result.output)
    return data


@dataclass
class PolyglotBddContext:
    """Shared mutable scenario state for polyglot/multi-platform BDD step suites."""

    target: Path | None = None
    results: list[AxiomResult] = field(default_factory=list)
    cli_result: Result | None = None
    error: Exception | None = None
    expected_map: dict[str, VerdictStatus] = field(default_factory=dict)
    platforms: tuple[str, ...] = ()
    profile: str | None = None
