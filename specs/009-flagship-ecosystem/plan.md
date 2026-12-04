# Implementation Plan: First-ADE Flagship: One Kernel, One Contract

**Branch**: `009-flagship-ecosystem` | **Date**: 2026-12-04 | **Spec**: [spec.md](spec.md)

## Summary

Land the kernel with its spec restored, freeze it, then show, connect and prove, in that order. The rule for the whole plan: run what exists before building more.

## Phases

| Phase | Outcome | Requirements |
| --- | --- | --- |
| 0 Land | PR #183 rebased with `specs/`, `docs/` and the ADRs kept; passes A1–A9; one vocabulary; tagged v0.1.0; freeze begins | FR-001, FR-004, FR-005, FR-006, FR-010 |
| 1 Show | Five-minute README path and the 90-second blocked-agent demo | FR-007 |
| 2 Adapters | Action, pre-commit hook and template each work with only the kernel | FR-002, FR-003 |
| 3 Connect | Vindicta consumes the kernel through the contract; the kernel depends on nothing in return | FR-008 |
| 4 Prove | Ledger and write-up published; the freeze may lift | FR-009 |

## Decision D1: demo first or evidence first

- **Question**: after Phase 0, does the next work show the kernel (Phase 1) or prove the claim (Phase 4)?
- **Why stuck**: the design serves two readers, one who wants to see it run and one who wants proof, and they are not yet ranked.
- **Inputs**: one maintainer on evenings and weekends. The demo depends only on Phase 0. The proof needs the kernel and any code generator; the ledger records which one. `VERIFY:` proof effort is unknown; resolve by timing the first two ledger tasks, not by estimate.
- **Options**:
  - (a) Demo first, phases in the order above. Something runs for a cold reader soonest; the claim stays unproven until Phase 4.
  - (b) Evidence first, Phase 4 ahead of 1 to 3. The claim is backed sooner; nothing is quick to show for longer.
- **Recommendation**: (a). The demo costs little once Phase 0 is in, and Phase 4 is the same work whenever it runs.
- **Given** Phase 0 has merged, **When** the next build session starts, **Then** it works on T006 unless this decision says otherwise.
- **Decide by**: 2026-12-11. If undecided, (a) stands.

## Kill criteria

The maintainer judges these at each phase boundary. Nothing monitors them.

- **K1** Phase 0 is not merged after two build sessions: abandon PR #183, keep `main`, and re-scope the flagship to `main` plus `examples/quickstart/`.
- **K2** The demo cannot be followed by a cold reader in 90 seconds: the kernel is not the lead; lead with the evidence write-up instead.
- **K3** The ledger shows no measurable difference between gated and ungated runs: publish the negative result and retire the claim.
- **K4** A rewrite of the kernel is proposed before the ledger exists: stop. That is the failure this design exists to prevent.

## Calls made in this design

Each is a proposal the maintainer can overrule.

- **Call 1** No new repositories; adapters ship from this repository as entry points and files.
- **Call 2** Receipts replace the SQLite audit chain. The gateway, escalation queue, overrides, web portal, self-remediation runner and prime agent are parked. Specs 001–004 stay in the tree, marked superseded by this one.
- **Call 3** This spec takes number 009; 005–008 are held by open proposals.
- **Call 4** Prefixes are Σ (method), A (org repository) and AX (a repository's own invariants).
- **Call 5** The evidence ledger lives in the Vindicta repository and is linked from the README here.
- **Call 6** The CI Action ships as a root `action.yml` in this repository.

## Open questions

Each is resolved by a test, not by discussion.

- `VERIFY:` the hook blocks an agent-mode edit end to end, not only in unit tests. Test: the T006 demo script exits 2.
- `VERIFY:` adapters are independent. Test: each adapter example passes in a clean environment holding only the kernel (T011).
- `VERIFY:` proposals 005–008 survive the contract. Test: restate each proposal's acceptance scenarios against the CLI and files; close any that cannot be restated (T016).
- `VERIFY:` the FR-005 and FR-010 guards can be expressed with the existing tamper and coupling guards. Test: a failing guardrail test for each, written before the rule (T004).
