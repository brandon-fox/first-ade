# Adopt One Kernel and One Contract for the Flagship

* Status: accepted
* Deciders: Brandon Fox
* Date: 2026-12-04

Technical Story: First-ADE has to serve as a flagship demonstration and break down into pieces that stand alone and still connect. Two incompatible implementations exist: the `ade-compliance` framework on `main` and the thin control plane in PR #183.

## Context and Problem Statement

A reader cannot tell which First-ADE is the real one. `main` carries a large framework whose engines are heuristics. PR #183 replaces it with a zero-LLM control plane that delegates to proven analyzers, but removes the specs, the method docs and the decision records. Which implementation is the flagship, and how do its pieces separate and connect?

The design is in [specs/009-flagship-ecosystem/spec.md](../../specs/009-flagship-ecosystem/spec.md). This record is the pointer to it and does not restate it.

## Decision Drivers

*   **One maintainer**: the surface has to be small enough to keep honest.
*   **The spec is the truth**: the flagship cannot ship without its own specs and decisions.
*   **Breakdown without sprawl**: pieces must stand alone without multiplying repositories.
*   **Run before rebuilding**: the evidence has not been produced yet.

## Considered Options

*   **Option 1**: One small kernel (from PR #183) and one contract, with existing engines used directly instead of wrapped.
*   **Option 2**: Keep the `ade-compliance` framework on `main` as the flagship.
*   **Option 3**: Split every piece into its own repository.

## Decision Outcome

Chosen option: "Option 1", because it gives the smallest surface a single maintainer can keep honest, and the contract (axioms file in; exit code, SARIF and receipt out) makes each piece separable at the CLI. The kernel lands with `specs/`, `docs/` and the decision records restored, is then frozen, and stays frozen until the evidence ledger is published. An adversarial review on the same day cut the planned adapters and put the evidence run ahead of any demo; the cuts are listed in the plan.

### Positive Consequences

*   Nothing is wrapped that already exists; the check path makes no model call.
*   Applications depend on a file contract, not on kernel internals.
*   No new repositories.

### Negative Consequences

*   The gateway, audit chain and web portal on `main` leave the flagship.
*   Spec proposals 005–008 must be restated against the contract or closed.

## Pros and Cons of the Options

### Option 1: One kernel, one contract

*   Good, because the evidence can be re-run with one command.
*   Good, because pieces separate without new repositories.
*   Bad, because work already on `main` is parked.

### Option 2: Keep the framework on `main`

*   Good, because nothing has to land.
*   Bad, because its engines are heuristics and its surface is the largest to maintain.

### Option 3: One repository per piece

*   Good, because the ecosystem is visible at a glance.
*   Bad, because CI, releases and hygiene multiply for one maintainer.
