# Replace Process Theater with Proof-Backed Axioms

* Status: accepted
* Deciders: Brandon Fox
* Date: 2026-12-08
* Supersedes: [ADR 0011](0011-adopt-one-kernel-and-one-contract-for-the-flagship.md) and [specs/009-flagship-ecosystem](../../specs/009-flagship-ecosystem/spec.md)

## Context and Problem Statement

Two prior designs of First-ADE suffered from documentation and process theater:

1. The legacy `ade-compliance` framework (`0.1.0`) checked heuristic file rituals (spec presence, comment strings, filename matching) alongside a FastAPI/SQLite/portal surface too large for one maintainer.
2. [ADR 0011](0011-adopt-one-kernel-and-one-contract-for-the-flagship.md) and [Spec 009](../../specs/009-flagship-ecosystem/spec.md) trimmed that surface into a git-diff rule runner (`#183`), but after cutting redundant wrappers (`#187`–`#191`) all that remained was ~50 lines of glob-matching plus an ADR-coupling rule that an AI agent could still satisfy by generating a dummy ADR file. Neither design proved anything about actual program behavior.

AI coding agents write plausible implementation code and example-based unit tests while silently introducing edge-case bugs (e.g., self-transfer inflation, negative-amount theft, unzeroed escrow balances). How should First-ADE verify domain invariants in a way an agent cannot bluff past or game?

## Decision Drivers

* **Proof over prose**: An axiom must be a mathematically/symbolically checked invariant over all inputs (`∀`), not an English slogan or filename convention.
* **Zero model-to-code gap**: Verification must run directly against the executing code (or code compiled straight from a proof), never a disconnected toy specification.
* **Fail-closed honesty**: Solver timeouts (`CANNOT_CONFIRM`), vacuous preconditions (`PRE_UNSAT`), and unverified modules must fail (`exit 2`); only `CONFIRMED` (`PROVED`) may pass (`exit 0`). Raw `crosshair check` silently exits `0` on timeouts and vacuity.
* **Un-gameable trust boundary**: Humans own a tiny, readable `axioms/` module; agents own `src/`. Agents cannot weaken `axioms/` or self-approve edits with dummy ADRs.
* **No wrappers for stock tools**: Formatting, linting, security rules (`ruff`), import boundaries (`lint-imports`), and editor permissions (`.claude/settings.json`) run directly via stock tools.

## Considered Options

* **Option 1**: A minimal two-command Python control plane (`first-ade verify`, `first-ade guard`) backed by CrossHair + Z3 behind a thin ~30-line prover-agnostic `Prover` protocol, keeping stock tools unwrapped.
* **Option 2**: Continue with Spec 009 (`first-ade check` git-diff glob rules + SARIF + receipts).
* **Option 3**: Build directly in Lean 4 or Dafny 4 for v0.1 before validating on Python codebases.

## Decision Outcome

Chosen option: **Option 1**, with a clear graduation path to Option 3.

1. Retire the `Σ`/`Π` manifesto prose, `ade-compliance`, PR `#183`, SARIF/receipt machinery, and redundant workflow sprawl while keeping `docs/decisions/` as honest architectural history.
2. Ship a ~35-line `Prover` protocol (`src/first_ade/ports.py`) normalizing outcomes to `PROVED | REFUTED | UNKNOWN | VACUOUS`. Implement **only** `CrossHairProver` (CrossHair + Z3) in `v0.1.0`, keeping axioms in native Python (`icontract`).
3. Wrap CrossHair fail-closed in `first-ade verify`: exit `0` iff `>= 1` axioms ran and 100% returned `MessageType.CONFIRMED`. Exit `2` on `POST_FAIL`/`EXEC_ERR` (`REFUTED`), `PRE_UNSAT` (`VACUOUS`), or `CANNOT_CONFIRM`/skipped/uncontracted functions (`UNKNOWN`).
4. Enforce human ownership of `axioms/` via `first-ade guard`: fail (`exit 2`) on any diff modifying, adding, deleting, or renaming `axioms/**` unless explicitly authorized (`--allow-axiom-edit` locally, or the `axiom-change-approved` PR label in CI), backed locally by `.claude/settings.json` deny rules.
5. Prove immediate value via a ~100-line pure-Python escrow reference domain and a 5-part falsification suite demonstrating 3 bugs that pass 100% of example-based `pytest` assertions yet are refuted with Z3 counterexamples.
6. Graduate to a **Dafny 4** (compiled to Python) or **Lean 4** `Prover` backend behind `first_ade.ports.Prover` only when a real domain axiom on `nectR`, `Vindicta`, or `ALOS` hits CrossHair/Z3's `UNKNOWN` ceiling despite clean code.

### Positive Consequences

* Eliminates documentation/process theater while keeping the package auditable in minutes.
* Directly verifies real Python production code with zero model-to-code divergence.
* Preserves a clean `Prover` boundary for Lean 4 / Dafny 4 without inventing a fake universal axiom DSL.

### Negative Consequences

* CrossHair/Z3 cannot prove arbitrary Python constructs (unbounded loops, heavy I/O, nonlinear arithmetic), requiring pure, clean domain cores or future Lean 4 / Dafny 4 backends for deeper invariants.
* Legacy `ade-compliance` capabilities (FastAPI gateway, SQLite audit chain, portal) are removed from the codebase rather than maintained.

## Amendment (`v0.1.1` Hardening Pass, 2026-12-08)

* **Removed `first-ade guard` wrapper (`guard.py`)**: A 134-line wrapper around `git diff` repeated the wrapper mistake. `first-ade` is now a single command (`first-ade verify`), while protected paths (`axioms/`, `.github/workflows/`, `.claude/settings.json`, `tests/falsification/`) are enforced directly by `.claude/settings.json` deny rules and an inline 6-line `git diff` check in CI.
* **Hardened discovery**: `CrossHairProver` now verifies every public top-level function (`not name.startswith("_")`) in target axiom files so typos or uncontracted functions fail closed as `UNKNOWN` (`exit 2`).
* **Liveness + Hypothesis benchmark**: Escrow axioms now assert liveness alongside safety (so no-ops fail `REFUTED`), and the falsification suite includes a deterministic multi-variable relational parity case (`new_buyer == new_seller` with `amount > 1000`) that passes both `pytest` and 300 `Hypothesis` examples while Z3 refutes it.
