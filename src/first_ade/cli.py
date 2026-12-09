"""Single-command CLI: `first-ade verify`."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click

from first_ade.ports import VerificationOptions, VerificationSummary
from first_ade.provers.registry import ProverRegistry


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
def main() -> None:
    """First-ADE: fail-closed proof verification for domain axioms."""


@main.command("verify")
@click.argument("target", type=click.Path(path_type=Path, readable=False))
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
@click.option(
    "--platform",
    "platforms",
    multiple=True,
    help="Target platform profile(s), comma-separated or 'all'.",
)
@click.option(
    "--profile",
    type=click.Choice(["debug", "release"], case_sensitive=False),
    default=None,
    help="Rust overflow profile override ('debug' or 'release').",
)
@click.option(
    "--rlimit",
    type=int,
    default=None,
    help="Optional positive Z3 solver resource limit.",
)
@click.option(
    "--native-check",
    is_flag=True,
    default=False,
    help="Run fail-closed native compiler syntax/type checks before proving.",
)
def verify_cmd(
    target: Path,
    timeout: float,
    output_format: str,
    platforms: tuple[str, ...],
    profile: str | None,
    rlimit: int | None,
    native_check: bool,
) -> None:
    """Symbolically prove all public axiom functions in TARGET with fail-closed semantics."""
    try:
        per_path = min(3.0, timeout) if timeout > 0 else timeout
        options = VerificationOptions(
            timeout=timeout,
            per_path_timeout=per_path,
            platforms=platforms,
            profile=profile.lower() if profile is not None else None,
            rlimit=rlimit,
            native_check=native_check,
        )
        registry = ProverRegistry(options)
        results = registry.verify(target)
    except Exception as exc:
        click.echo(f"[ERROR] {exc}", err=True)
        sys.exit(1)

    summary = VerificationSummary(results=tuple(results))
    if output_format.lower() == "json":
        rows: list[dict[str, object]] = []
        for r in summary.results:
            row: dict[str, object] = {
                "axiom_id": r.axiom_id,
                "prover": r.prover,
                "status": r.status.value,
                "message": r.message,
                "counterexample": r.counterexample,
                "elapsed_ms": round(r.elapsed_ms, 2),
            }
            if r.language is not None:
                row["language"] = r.language
            if r.platform is not None:
                row["platform"] = r.platform
            if r.source_file is not None:
                row["source_file"] = r.source_file
            rows.append(row)
        payload = {
            "ok": summary.ok,
            "results": rows,
        }
        click.echo(json.dumps(payload, indent=2))
    else:
        if not summary.results:
            click.echo(f"FAIL [EMPTY]: No public axiom functions found in {target}", err=True)
        else:
            for r in summary.results:
                cex_note = f" [cex: {r.counterexample}]" if r.counterexample else ""
                line = (
                    f"{r.status.value.upper():7s} {r.axiom_id} ({r.prover}, {r.elapsed_ms:.1f}ms)"
                    f" — {r.message}{cex_note}"
                )
                click.echo(line, err=(not summary.ok))

    sys.exit(0 if summary.ok else 2)


if __name__ == "__main__":
    main()
