# Feature Specification: First-ADE Flagship: One Kernel, One Contract

**Feature Branch**: `009-flagship-ecosystem`

**Created**: 2026-12-04

**Status**: Draft. This is a design; nothing in it is built by this change.

**Decision record**: [ADR 0011](../../docs/decisions/0011-adopt-one-kernel-and-one-contract-for-the-flagship.md)

**Acceptance**: [flagship_ecosystem.feature](flagship_ecosystem.feature) · **Plan**: [plan.md](plan.md) · **Tasks**: [tasks.md](tasks.md)

---

## Intent

First-ADE is the flagship demonstration of Axiom-Driven Engineering. A senior engineer with five minutes and no context should be able to run one command, watch a deterministic gate refuse a bad change, and follow one link to evidence that the gate earns its cost.

It must also break down two ways: every piece is useful alone, and all pieces join through a single contract.

## Current state (read 2026-12-04)

| Surface | What is there | Problem |
| --- | --- | --- |
| `main` | `ade-compliance` 0.1.0: five verification engines, FastAPI gateway, hash-chained SQLite audit log, web portal | Large surface for one maintainer; the engines are heuristics by the README's own status line |
| [PR #183](https://github.com/brandon-fox/first-ade/pull/183) | `first-ade` v0.1: a zero-LLM control plane binding `.first-ade/axioms.yaml` to `cue`, `import-linter` and `ast-grep`, with SARIF output and an agent hook | Removes `specs/`, `docs/` and the ADRs; its README fails org axioms A8 and A9 (validator run 2026-12-04); conflicts with `main` |
| Axiom vocabulary | Σ.1–Σ.5 in `docs/AXIOMS.md`, A1–A9 in the org repository, ADE-AX-01–04 in PR #183 | Three sets share one word; the repository description says nine, the docs say five, PR #183 says four |
| Spec proposals 005–008 | Open pull requests | Written against the engines architecture that PR #183 replaces |
| Evidence | A plan to compare gated and ungated generation on one Vindicta bounded context | Not yet run |

## The split

One kernel. Everything else is an adapter on it or an application of it.

| Layer | Piece | Stands alone when | Home (no new repositories) |
| --- | --- | --- | --- |
| Method | The axioms as text | It can be read and cited without installing anything | `docs/` here (Σ); `AXIOMS.md` in First-ADE/.github (A) |
| Kernel | `first-ade check` | One command gives a verdict in any repository | `src/first_ade` here |
| Adapter | Agent hook | An agent session is gated with one settings entry | `first-ade hook`, same package |
| Adapter | CI Action | A workflow is gated with one `uses:` line | `action.yml` at the root here |
| Adapter | Pre-commit hook | A commit is gated with one hook entry | `.pre-commit-hooks.yaml` here |
| Adapter | Repository template | A new repository starts already passing | brandon-fox/repo-template |
| Application | first-ade, Vindicta, nectR, the personal site | Each declares its own invariants and runs the kernel | Their existing repositories |
| Evidence | Gated-versus-ungated ledger | A reader can re-run it from the recorded commands | The Vindicta repository, linked from the README here |

**The contract.** `.first-ade/axioms.yaml` in; an exit code, SARIF 2.1.0 and a receipt out. Adapters and applications invoke the CLI and read or write those files. Nothing imports the kernel's internals.

```mermaid
flowchart LR
  M["Method: axioms as text"] -. governs .-> AX[".first-ade/axioms.yaml"]
  subgraph Kernel
    AX --> K["first-ade check"]
    K --> O["exit code + SARIF + receipt"]
  end
  subgraph Adapters
    H["agent hook"]
    C["CI Action"]
    P["pre-commit hook"]
    T["repo template"]
  end
  subgraph Applications
    F["first-ade (self-hosted)"]
    V["Vindicta dice core"]
    N["nectR, personal site"]
  end
  H --> K
  C --> K
  P --> K
  T --> C
  F --> H
  F --> C
  V --> C
  N --> C
  O --> E["Evidence ledger"]
  V --> E
```

## Requirements

- **FR-001** Kernel. `first-ade check` reads `.first-ade/axioms.yaml`, runs the configured guards, and exits 0 (pass), 2 (violation or missing analyzer, fail-closed) or 1 (configuration error). It writes SARIF 2.1.0 and a receipt. The check path makes no model call.
- **FR-002** Contract. The only interface between pieces is the axioms file in and the exit code, SARIF and receipt out. Both file formats carry a schema version. No adapter or application imports from `first_ade`.
- **FR-003** Stand-alone adapters. Each adapter installs with one documented line on top of the kernel, has a runnable example, and can be removed without breaking another adapter.
- **FR-004** One vocabulary. Σ names method axioms, A names org repository axioms, AX names a repository's own invariants. Each set has exactly one home. Every public surface states counts that match the source files.
- **FR-005** The spec is the truth. The kernel repository keeps `specs/`, `docs/decisions/` and its feature files, and its own axioms file fails a change that deletes them.
- **FR-006** Self-compliance. The kernel repository passes org axioms A1–A9 and its own AX set in CI.
- **FR-007** Demo. A scripted run of at most 90 seconds shows an agent-mode change to a protected path refused with exit 2 and the violated axiom named. One documented command reproduces it.
- **FR-008** Ecosystem. Applications depend on the kernel and never the reverse. At least two consume it through the contract only: first-ade itself and the Vindicta dice core. The kernel installs, tests and runs with no application present.
- **FR-009** Evidence. A public ledger compares gated and ungated generation on one bounded context and can be re-run from its recorded commands and seeds. The write-up states its limit: one slice is a case study, not a statistical result.
- **FR-010** Freeze. After the kernel lands, a change to `src/first_ade/domain` or `src/first_ade/ports` requires a new ADR in the same change, until the FR-009 ledger is published.

## Non-goals

- Any dependency on a consuming project. First-ADE stands alone.
- A hosted service, gateway or dashboard.
- New repositories. Pieces are separated by entry point and by file, not by repository.
- Model calls anywhere in the check path.
- Adoption targets. Adoption cannot be scheduled.

## Anti-goals

These make the flagship a failure even if it works.

- A third build of the tool before the evidence exists.
- A flagship that ships without its own spec, decisions and feature files.
- Any claim of users, teams or adoption that did not happen.
- A demo that needs more explanation than it has runtime.

## Approaches considered

| Approach | Gains | Costs |
| --- | --- | --- |
| **A. One kernel, adapters and applications around one contract (chosen)** | Small surface; every guard delegates to a proven engine; pieces separate cleanly at the CLI | The gateway, audit chain and portal on `main` leave the flagship |
| B. Keep the `ade-compliance` framework on `main` as the flagship | Nothing to land; the richer surface stays | Heuristic engines; five-minute demo is hard; highest upkeep for one maintainer |
| C. One repository per piece | Looks like an ecosystem at a glance | Multiplies CI, releases and hygiene; pieces already stand alone without it |

A is chosen because it is the only one a single maintainer can keep honest, and because the contract makes the breakdown real without new repositories.

## Left to the builder

- How each guard is implemented, including the FR-005 deletion guard and the FR-010 coupling rule.
- Receipt fields beyond schema version, axioms file hash, verdict and timestamp.
- How the CI Action installs the analyzers.
- The demo's recording format.
