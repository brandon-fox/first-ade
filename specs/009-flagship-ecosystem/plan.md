# Implementation Plan: First-ADE Flagship: One Kernel, One Contract

**Branch**: `009-flagship-ecosystem` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

## Summary

Land a smaller kernel with its spec restored, freeze it, then connect, prove and show, in that order. The rule for the whole plan: run what exists before building more.

## Phases

| Phase | Outcome | Requirements |
| --- | --- | --- |
| 0 Land | PR #183 rebased with `specs/`, `docs/` and the ADRs kept, and the cuts below applied; passes A1–A9; one vocabulary; tagged v0.1.0; freeze begins | FR-001, FR-004, FR-005, FR-006, FR-010 |
| 1 Connect | The Vindicta dice core declares its invariants; the kernel depends on nothing in return | FR-008 |
| 2 Prove | Ledger and write-up published; the freeze may lift | FR-009 |
| 3 Show | A README that leads with the evidence, and one command that re-runs it | FR-007 |

## Cuts from the review

An adversarial review on 2026-12-04 found most of the kernel redundant with existing tools. These cuts land in Phase 0, before the tag.

| Cut | Tracked in |
| --- | --- |
| The ast-grep guard gives way to Ruff rules | [#187](https://github.com/brandon-fox/first-ade/issues/187) |
| The CUE adapter gives way to validation in the Python loader | [#188](https://github.com/brandon-fox/first-ade/issues/188) |
| The import-linter wrapper gives way to `lint-imports` run directly | [#189](https://github.com/brandon-fox/first-ade/issues/189) |
| The agent hook gives way to native permission rules and a CI rule; the tamper guard is unwired and bypassable today | [#190](https://github.com/brandon-fox/first-ade/issues/190) |
| Org axioms A2 to A7 give way to pre-commit-hooks and ruleset rules | [#191](https://github.com/brandon-fox/first-ade/issues/191) |
| Published adapters and the stand-alone adapter requirement leave this design | this change |

## Decision D1: demo first or evidence first

**Decided 2026-12-04: (b), evidence first.**

- **Question**: after Phase 0, does the next work show the kernel or prove the claim?
- **Why stuck**: the design serves two readers, one who wants to see it run and one who wants proof.
- **Inputs**: one maintainer on evenings and weekends. The review found that a demo of a blocked edit shows a stock platform feature, so it sets nothing apart. The proof needs the kernel and any code generator; the ledger records which one. `VERIFY:` proof effort is unknown; resolve by timing the first two ledger tasks, not by estimate.
- **Options**:
  - (a) Demo first. Something runs for a cold reader soonest; the claim stays unproven and the demo is not distinctive.
  - (b) Evidence first. The one part of the flagship that is not redundant ships first; nothing is quick to show for longer.
- **Given** Phase 0 has merged, **When** the next build session starts, **Then** it works on T007.

## Kill criteria

The maintainer judges these at each phase boundary. Nothing monitors them.

- **K1** Phase 0 is not merged after two build sessions: stop work on the tool, run the evidence with existing engines only, and publish that.
- **K2** A cold reader cannot re-run the ledger from its recorded commands: it is not evidence. Fix that before anything else is built.
- **K3** The ledger shows no measurable difference between gated and ungated runs: publish the negative result and retire the claim.
- **K4** A rewrite of the kernel is proposed before the ledger exists: stop. That is the failure this design exists to prevent.

## Calls made in this design

Each is a proposal the maintainer can overrule.

- **Call 1** No new repositories.
- **Call 2** Receipts replace the SQLite audit chain. The gateway, escalation queue, overrides, web portal, self-remediation runner and prime agent are parked. Specs 001–004 stay in the tree, marked superseded by this one.
- **Call 3** This spec takes number 009; 005–008 are held by open proposals.
- **Call 4** Prefixes are Σ (method), A (org repository) and AX (a repository's own invariants).
- **Call 5** The evidence ledger lives in the Vindicta repository and is linked from the README here.
- **Call 6** The cuts land in Phase 0, before the tag, so less code has to be rebased and frozen.
- **Call 7** K1 falls back to evidence with existing engines, not to the framework on `main`.

## Open questions

Each is resolved by a test, not by discussion.

- Resolved 2026-12-04: the hook does not block a shell edit of a protected path, and the tamper guard does not run in CI. Probe results are in [#190](https://github.com/brandon-fox/first-ade/issues/190).
- `VERIFY:` an Edit deny rule also stops a shell command that writes the same path. Test: defined in [#190](https://github.com/brandon-fox/first-ade/issues/190).
- `VERIFY:` proposals 005–008 survive the contract. Test: restate each proposal's acceptance scenarios against the CLI and files; close any that cannot be restated (T014).
- `VERIFY:` the FR-005 and FR-010 guards can be expressed with the existing coupling guard. Test: a failing guardrail test for each, written before the rule (T004).
