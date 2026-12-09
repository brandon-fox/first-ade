# first-ade

> **Status:** active, v0.1.0, single maintainer. Minimal proof-backed domain axioms MVP (CrossHair/Z3 verifier + tamper guard). Installable via git tag; not published to PyPI.

**First-ADE** is a small, un-gameable verification loop for AI-assisted Python code. Humans define real mathematical invariants in a tiny, protected `axioms/` module; agents freely implement `src/`; a fail-closed solver mechanically proves the axioms across **all** inputs; and a git-diff guard blocks unauthorized changes to the axioms.

---

## Problem Statement

AI coding agents write plausible code and plausible example-based unit tests—and routinely leave subtle domain bugs (self-transfer inflation, negative-amount edge cases, unzeroed balances, illegal state transitions) that pass 100% of unit tests. Meanwhile, process checklists and "add an ADR file" diff rules verify **file rituals**, not **program truth**.

First-ADE replaces process theater with two verifiable guarantees:

1. **Mathematical proof over example tests**: Verify universal invariants (`∀`) directly against executing Python code using Z3 symbolic execution.
2. **Hard human–AI trust boundary**: Keep `axioms/` separate from `src/` and block agents from editing or waiving the axioms to silence failures.

## Explicit Values

- **Proof over prose**: Axioms are solver-checked invariants (`icontract` + CrossHair/Z3), not English slogans.
- **Zero model-to-code gap**: Proofs run against the actual Python functions that execute in production.
- **Fail-closed honesty**: Only `PROVED` passes (`exit 0`). `REFUTED`, `VACUOUS`, `UNKNOWN` (timeout or unsupported Python), and `EMPTY` (zero axioms checked) all fail (`exit 2`). Raw `crosshair check` silently exits `0` on timeouts and vacuity; `first-ade verify` refuses to.
- **Un-gameable guard**: `first-ade guard` rejects any edit, deletion, or rename under `axioms/`—even if a dummy ADR is added—unless explicitly authorized (`--allow-axiom-edit` locally or PR label `axiom-change-approved` in CI).
- **No wrappers for stock tools**: Formatting, linting, security rules (`ruff`), import boundaries (`lint-imports`), and editor permissions (`.claude/settings.json`) run directly via stock tools.

---

## Quickstart (2-Minute Proof)

Requires Python 3.12+ and [`uv`](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev

# 1. Prove all 5 escrow axioms across all inputs (CrossHair + Z3)
uv run first-ade verify axioms/

# 2. Check that protected axioms have not been tampered with
uv run first-ade guard --base origin/main

# 3. Run unit tests + the 5-part falsification suite
uv run pytest
```

### What the 5-Part Falsification Suite Proves (`tests/falsification/test_falsification.py`)

1. **Bug 1 — Self-transfer inflation (`src == dst`)**: Unit tests pass 100% green; `first-ade verify` exits `2` (`REFUTED`) with a Z3 counterexample.
2. **Bug 2 — Negative-amount transfer theft (`amount == 0` vs `<= 0`)**: Unit tests pass 100% green; `first-ade verify` exits `2` (`REFUTED`) with a Z3 counterexample.
3. **Bug 3 — Unzeroed `escrow_held` on release**: Unit tests pass 100% green; `first-ade verify` exits `2` (`REFUTED`) with a Z3 counterexample.
4. **Fail-closed honesty**: Raw `crosshair check` silently exits `0` on vacuous preconditions and `sha256` timeouts; `first-ade verify` exits `2` reporting `VACUOUS` and `UNKNOWN`.
5. **Tamper defense**: Modifying `axioms/escrow_axioms.py` (even alongside a newly added dummy ADR) exits `2` under `first-ade guard`.

---

## Architecture & Commands

- [`src/first_ade/ports.py`](src/first_ade/ports.py) (~45 lines): Thin prover-agnostic protocol (`VerdictStatus`, `AxiomResult`, `Prover`, `VerificationSummary`) ready for future `Dafny 4` or `Lean 4` backends if real domain axioms hit Z3's Python ceiling.
- `first-ade verify <target> [--timeout 10.0] [--format terminal|json]`: Runs `CrossHairProver` fail-closed (`exit 0` proved, `2` refuted/unknown/vacuous/empty, `1` config/import error).
- `first-ade guard [--repo-root .] [--base HEAD] [--staged] [--protect GLOB] [--allow-axiom-edit]`: Blocks unauthorized changes to `axioms/**` (`exit 0` clean/authorized, `2` tampered, `1` git error).
- [`src/first_ade/reference/escrow.py`](src/first_ade/reference/escrow.py) + [`axioms/escrow_axioms.py`](axioms/escrow_axioms.py): Standalone ~140-line reference domain and 5 mathematical invariants.

Install directly from git tag:

```bash
uvx --from git+https://github.com/brandon-fox/first-ade@v0.1.0 first-ade --help
```

## Independence

This is a personal project by Brandon Fox, built on my own time and equipment. It is not affiliated with, endorsed by, or derived from the work of any employer, current or former, and does not represent their views, products, or practices. Licensed under the [MIT License](LICENSE).
