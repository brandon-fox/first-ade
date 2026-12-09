"""Minimal two-command CLI: `first-ade verify` and `first-ade guard`."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from first_ade.guard import DEFAULT_PROTECTED_GLOBS, check_guard
from first_ade.ports import VerificationSummary
from first_ade.provers.crosshair_prover import CrossHairProver


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
def main() -> None:
    """First-ADE: fail-closed proof verification and tamper-proof axiom guarding."""


@main.command("verify")
@click.argument("target", type=click.Path(path_type=Path))
@click.option(
    "--timeout",
    type=float,
    default=10.0,
    show_default=True,
    help="Per-condition solver timeout in seconds.",
)
@click.option(
    "--format",
    "output_format",
    type=click.Choice(["terminal", "json"], case_sensitive=False),
    default="terminal",
    show_default=True,
    help="Output format.",
)
def verify_cmd(target: Path, timeout: float, output_format: str) -> None:
    """Symbolically prove all axioms in TARGET with fail-closed semantics."""
    try:
        prover = CrossHairProver(per_condition_timeout=timeout)
        results = prover.verify(target)
    except Exception as exc:
        click.echo(f"[ERROR] {exc}", err=True)
        sys.exit(1)

    summary = VerificationSummary(results=tuple(results))
    if output_format.lower() == "json":
        payload = {
            "ok": summary.ok,
            "results": [
                {
                    "axiom_id": r.axiom_id,
                    "prover": r.prover,
                    "status": r.status.value,
                    "message": r.message,
                    "counterexample": r.counterexample,
                    "elapsed_ms": round(r.elapsed_ms, 2),
                }
                for r in summary.results
            ],
        }
        click.echo(json.dumps(payload, indent=2))
    else:
        if not summary.results:
            click.echo(f"FAIL [EMPTY]: No axiom_* functions found in {target}", err=True)
        else:
            for r in summary.results:
                line = f"{r.status.value.upper():7s} {r.axiom_id} ({r.prover}, {r.elapsed_ms:.1f}ms) — {r.message}"
                click.echo(line, err=(not summary.ok))

    sys.exit(0 if summary.ok else 2)


@main.command("guard")
@click.option(
    "--repo-root",
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    default=Path("."),
    show_default=True,
    help="Path to repository root.",
)
@click.option(
    "--base",
    "base_ref",
    default="HEAD",
    show_default=True,
    help="Base git ref to diff against.",
)
@click.option(
    "--staged",
    is_flag=True,
    default=False,
    help="Inspect staged git changes only.",
)
@click.option(
    "--protect",
    "protect_globs",
    multiple=True,
    help="Protected glob pattern (defaults to axioms/**).",
)
@click.option(
    "--allow-axiom-edit",
    is_flag=True,
    default=False,
    help="Explicit human authorization to modify protected axiom paths.",
)
def guard_cmd(
    repo_root: Path,
    base_ref: str,
    staged: bool,
    protect_globs: tuple[str, ...],
    allow_axiom_edit: bool,
) -> None:
    """Fail if protected axiom files changed without explicit human authorization."""
    globs = protect_globs if protect_globs else DEFAULT_PROTECTED_GLOBS
    try:
        result = check_guard(
            repo_root=repo_root.resolve(),
            base_ref=base_ref,
            staged=staged,
            protected_globs=globs,
            allow_axiom_edit=allow_axiom_edit,
        )
    except Exception as exc:
        click.echo(f"[ERROR] {exc}", err=True)
        sys.exit(1)

    if result.ok:
        click.echo("First-ADE GUARD PASS")
        sys.exit(0)

    for v in result.violations:
        click.echo(f"FAIL [GUARD] {v}", err=True)
    sys.exit(2)


if __name__ == "__main__":
    main()
