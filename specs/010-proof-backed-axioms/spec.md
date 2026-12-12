# Specification: First-ADE v0.1 — Proof-Backed Axioms

**Feature Branch**: `010-proof-backed-axioms`  
**Created**: 2026-12-08  
**Status**: Active  
**Decision Record**: [ADR 0012](../../docs/decisions/0012-replace-process-theater-with-proof-backed-axioms.md)

---

## Problem Statement

AI coding agents generate plausible implementation code and example-based unit tests, yet routinely leave subtle domain bugs (conservation violations, self-transfer inflation, negative-amount edge cases, illegal state transitions) that pass 100% of unit tests. Meanwhile, process checks and "add an ADR file" diff rules verify file rituals rather than program truth—an agent can corrupt domain logic, drop a dummy markdown file, and receive a green check.

**First-ADE** provides a small, un-gameable verification loop for AI-assisted Python code: humans declare a tiny module of real mathematical invariants (`axioms/`), agents write the implementation (`src/`), a fail-closed solver mechanically checks the invariants across **all** inputs, and a git-diff guard blocks unauthorized changes to the axioms.

---

## Explicit Values

1. **Proof over prose**: Axioms are symbolically verified `∀`-properties over program behavior, never English slogans or filename checks.
2. **Zero model-to-code gap**: Axioms verify executing Python code directly (or code compiled straight from a formal model).
3. **Fail-closed honesty**: Only `PROVED` passes (`exit 0`). `REFUTED`, `VACUOUS`, `UNKNOWN` (timeout/unsupported Python), and `EMPTY` (0 axioms checked) all fail (`exit 2`).
4. **Un-gameable trust boundary**: Humans own `axioms/`; agents own `src/`. Neither dummy ADRs nor editor bypasses silence failing axioms.
5. **No wrappers for stock tools**: Formatting, linting, security rules (`ruff`), import boundaries (`lint-imports`), and editor permissions (`.claude/settings.json`) run directly via stock tools.

---

## Target Goals

### Immediate MVP (`v0.1.1`)

- **G1 — Prove Value Beyond Unit Testing & Fuzzing**: Provide a ~140-line pure-Python escrow reference domain (`src/first_ade/reference/escrow.py`) and 5 protected mathematical safety + liveness axioms (`axioms/escrow_axioms.py`). All 5 pass (`PROVED`) on the clean implementation; a 3-variable relational parity bug (`new_buyer == new_seller` with `amount > 1000`) passes both `pytest` and 300 `Hypothesis` examples while `first-ade verify` refutes it with a Z3 counterexample; a trivial no-op returning `ok=False` fails `REFUTED`; and classic edge-case bugs pass example tests while Z3 refutes them.
- **G2 — Zero False-Green Proofs**: Normalize solver verdicts (`PROVED | REFUTED | UNKNOWN | VACUOUS`), inspect every public top-level function in target axiom files, and prove raw `crosshair check` silently exits `0` on vacuous preconditions, timeouts, and typo functions while `first-ade verify` fails closed with `exit 2`.
- **G3 — Un-Gameable Human–AI Trust Boundary**: Enforce protected paths (`axioms/`, `.github/workflows/`, `.claude/settings.json`, `tests/falsification/`) via `.claude/settings.json` deny rules and an inline 6-line CI `git diff` check requiring the human-only `axiom-change-approved` PR label—even if accompanied by a dummy ADR.
- **G4 — Single-Command Prover-Extensible Architecture**: Ship one command (`first-ade verify`), a ~45-line `Prover` protocol (`src/first_ade/ports.py`), and one backend in v0.1 (`CrossHairProver` using CrossHair + Z3), keeping axioms in native Python syntax with zero DSL or stock-tool wrappers.
- **G5 — Honest Repository & Clean CI**: Retire `Σ`/`Π` theater, `src/ade_compliance/`, `guard.py` wrapper bloat, and obsolete workflows; document CrossHair/Z3's real Python ceiling plainly in `README.md`.

### Post-`v0.1.0` Horizon

- **G6 — Real-World Validation**: Install `first-ade@v0.1.0` into one real repository (`nectR`, `Vindicta`, or `ALOS`) and verify 3–5 real domain invariants.
  - Run as a measured case study on the Vindicta dice core: [specs/011-vindicta-dice-case-study](../011-vindicta-dice-case-study/spec.md).
- **G7 — Earned Graduation to Lean 4 or Dafny 4**: Implement a `Dafny 4` (compiled to Python) or `Lean 4` backend behind `first_ade.ports.Prover` only when a real domain axiom in G6 hits CrossHair/Z3's `UNKNOWN` ceiling despite clean code.

---

## Non-Goals

- Custom YAML/CUE axiom DSLs or universal proof-translation layers.
- Wrapping `ruff`, `import-linter`, or `pre-commit`.
- Web portals, FastAPI gateways, SQLite audit chains, SARIF normalization pipelines, or PyPI publishing prior to G6.

---

## Kill Criteria

- **K1 (Prover Spike Gate)**: Already passed on CrossHair + Z3 (5/5 `CONFIRMED` in 3.55s, 0 warnings, 3/3 bugs refuted with counterexamples).
- **K2 (Real-World Utility Gate)**: If G6 shows real-world Python invariants mostly hit `UNKNOWN` or find nothing beyond standard `pytest`/Hypothesis, report the negative result honestly and pivot the proof tier rather than expanding prose or wrappers.
