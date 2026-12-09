"""Single-command CLI: `first-ade verify`."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from first_ade.ports import VerificationSummary
from first_ade.provers.crosshair_prover import CrossHairProver


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
def main() -> None:
    """First-ADE: fail-closed proof verification for domain axioms."""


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
    """Symbolically prove all public axiom functions in TARGET with fail-closed semantics."""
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
            click.echo(f"FAIL [EMPTY]: No public axiom functions found in {target}", err=True)
        else:
            for r in summary.results:
                line = f"{r.status.value.upper():7s} {r.axiom_id} ({r.prover}, {r.elapsed_ms:.1f}ms) — {r.message}"
                click.echo(line, err=(not summary.ok))

    sys.exit(0 if summary.ok else 2)


if __name__ == "__main__":
    main()
