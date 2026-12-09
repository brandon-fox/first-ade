# first-ade

> **Status:** active, v0.1.1, single maintainer. Single-command fail-closed CrossHair/Z3 axiom verifier (`first-ade verify`). Installable via git tag; not published to PyPI.

**First-ADE** is a minimal, un-gameable verification loop for AI-assisted Python code. Humans define mathematical invariants—both **safety** and **liveness**—in a protected `axioms/` module; agents implement `src/`; `first-ade verify` runs CrossHair + Z3 across **all** inputs and refuses to pass timeouts, vacuous preconditions, or uncontracted functions; and CI + editor permissions block unauthorized changes to the trust boundary.

---

## Problem Statement

AI coding agents write plausible code, plausible unit tests, and even plausible property tests—and can still leave sparse threshold bugs, silent no-ops, or subtle edge-case errors. Meanwhile, raw `crosshair check` silently exits `0` on solver timeouts (`CANNOT_CONFIRM`), vacuous preconditions (`PRE_UNSAT`), and uncontracted typo functions (`SkippedCheckable`).

First-ADE replaces process theater with two real guarantees:

1. **Fail-closed universal proofs (`first-ade verify`)**: Proves every public function in `axioms/` against executing Python code, failing (`exit 2`) on any refutation, timeout, vacuity, or missing contract.
2. **Un-gameable trust boundary**: Humans own `axioms/`; agents own `src/`. Native `.claude/settings.json` deny rules and a 6-line CI `git diff` check block edits to `axioms/`, `.github/workflows/`, `.claude/settings.json`, and `tests/falsification/` without explicit human authorization (`axiom-change-approved` PR label).

## Explicit Values

- **Proof over prose**: Axioms are solver-checked invariants (`icontract` + CrossHair/Z3), not English slogans.
- **Safety + liveness**: Invariants require both conservation/bounds **and** forward progress so trivial no-ops (`return ok=False`) fail `REFUTED`.
- **Fail-closed honesty**: Only `PROVED` passes (`exit 0`). `REFUTED`, `VACUOUS`, `UNKNOWN` (timeout, unsupported Python, or missing contract), and `EMPTY` all fail (`exit 2`).
- **No wrapper bloat**: Formatting, linting, security rules (`ruff`), import boundaries (`lint-imports`), and protected-path `git diff` checks run directly via stock tools.

---

## Quickstart (2-Minute Proof)

Requires Python 3.12+ and [`uv`](https://docs.astral.sh/uv/).

```bash
uv sync --extra dev

# 1. Prove all 5 escrow safety + liveness axioms across all inputs
uv run first-ade verify axioms/

# 2. Run unit tests + the 5-part falsification & Z3-vs-Hypothesis benchmark
uv run pytest
```

### What the 5-Part Falsification Suite Proves (`tests/falsification/test_falsification.py`)

1. **Z3 vs. `Hypothesis` head-to-head (multi-variable relational parity bug)**: Modern `Hypothesis` catches single-constant thresholds via bytecode constant extraction, so Test 1 injects a 3-variable linear parity bug (`buyer_balance - amount == seller_balance + amount` with `amount > 1000` and `seller_balance > 0`). It passes **both** `pytest` unit tests **and** 300 derandomized `Hypothesis` runs, while `first-ade verify` refutes it deterministically (`exit 2`) with a Z3 counterexample.
2. **Liveness defeats no-op cheating**: Returning `OpResult(state=state, ok=False)` preserves conservation laws trivially, yet fails `REFUTED` under our liveness axioms.
3. **Classic edge cases missed by example tests**: Self-transfer inflation (`src == dst`) and unzeroed `escrow_held` on release pass example tests while Z3 refutes them.
4. **Fail-closed honesty**: Raw `crosshair check` silently exits `0` on vacuous preconditions, `sha256` timeouts, and typo function names (`def axoim_typo`); `first-ade verify` exits `2` reporting `vacuous`, `unknown`, and `unknown`.
5. **Protected-paths boundary check**: A 6-line CI `git diff` check blocks edits to `axioms/` or `.github/workflows/` even when paired with a dummy ADR.

---

## Known Ceiling (Honest Limits)

CrossHair + Z3 is effective for pure-Python integer, boolean, enum, and small algebraic/branching logic—and **intentionally fails closed (`UNKNOWN`)** when code relies on:

- Unbounded loops, recursion, or large symbolic collections (`dict`/`list` reasoning at scale)
- Nonlinear arithmetic or floating-point rounding proofs
- External I/O, C extensions, cryptography/hashing (`hashlib`), or databases

When a real domain invariant (e.g., in `nectR`, `Vindicta`, or `ALOS`) hits this ceiling despite clean code, that triggers adding a **Dafny 4** (compiled to Python) or **Lean 4** backend behind [`Prover`](src/first_ade/ports.py).

---

## Architecture & CLI

- [`src/first_ade/ports.py`](src/first_ade/ports.py): Prover-agnostic contract (`VerdictStatus`, `AxiomResult`, `VerificationOptions`, `Prover`, `VerificationSummary`).
- [`src/first_ade/platforms.py`](src/first_ade/platforms.py): 10 canonical platform ABI/OS runtime profiles (`linux-x86_64`, `linux-arm64`, `macos-arm64`, `windows-x86_64`, `wasm32`, `embedded-arm32`, `s390x`/`s390x-be`, `mips-be`, `jvm`, `node-v8`).
- [`src/first_ade/provers/`](src/first_ade/provers/):
  - [`CrossHairProver`](src/first_ade/provers/crosshair_prover.py): Fail-closed Python `icontract` / PEP-316 symbolic verification.
  - [`PolyglotZ3Prover`](src/first_ade/provers/polyglot/): Zero-dependency pure-Z3 AST/IR engine supporting **Java**, **TypeScript/JavaScript**, **Go**, **Rust**, **C/C++**, and `# @axiom` **Python**.
  - [`SmtLib2Prover`](src/first_ade/provers/smt2_prover.py): Safe, fail-closed `.smt2` Z3 solver with unsat-core vacuity checks and command sandboxing.
  - [`ProverRegistry`](src/first_ade/provers/registry.py): Deterministic mixed-directory router across all 12 supported extensions.
- `first-ade verify <target> [--timeout 10.0] [--format terminal|json] [--platform SPEC] [--profile debug|release] [--rlimit INT] [--native-check]`: Single CLI command proving all axioms fail-closed (`0` = all `PROVED`, `1` = input/config/compile error, `2` = any non-`PROVED` or `EMPTY` outcome).
- [`src/first_ade/reference/escrow.py`](src/first_ade/reference/escrow.py) + [`axioms/escrow_axioms.py`](axioms/escrow_axioms.py): Standalone pure-Python reference domain and 5 safety + liveness invariants.
- [`examples/`](examples/): Real-world compilable examples across Java, TypeScript/JS, Go, Rust, C/C++, Python, SMT-LIB2, and cross-platform ABI divergences, verified via Z3 and replayed natively in `tests/unit/test_examples_native_replay.py`.
- [`features/`](features/README.md) + [`tests/bdd/`](tests/bdd/): 793 executable Gherkin scenarios across 13 suites covering FastAPI, Spring Boot, all 7 language backends, 10 platform profiles, and adversarial failure modes (`uv run pytest tests/bdd/`).
- [`e2e_tests/`](e2e_tests/): 228 opaque-box end-to-end verification tests (`uv run pytest e2e_tests/`).

Install directly from git tag:

```bash
uvx --from git+https://github.com/brandon-fox/first-ade@v0.1.1 first-ade --help
```

## Independence

This is a personal project by Brandon Fox, built on my own time and equipment. It is not affiliated with, endorsed by, or derived from the work of any employer, current or former, and does not represent their views, products, or practices. Licensed under the [MIT License](LICENSE).
