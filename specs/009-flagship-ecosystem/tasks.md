# Tasks: First-ADE Flagship: One Kernel, One Contract

**Input**: Design documents from `/specs/009-flagship-ecosystem/`

**Prerequisites**: plan.md (required), spec.md (required for requirement ids)

## Format: `- [ ] T### [FR-###] Description`

Every task traces to a requirement in spec.md. Phases match plan.md.

---

## Phase 0: Land

- [ ] T001 [FR-005] Rebase `first_ade_v01_mvp` onto `main`, keeping `specs/`, `docs/` and `docs/decisions/`
- [ ] T002 [FR-006] Add the Status line and Independence section to the kernel README and restore the org axioms workflow
- [ ] T003 [FR-004] Apply the Σ, A and AX prefixes across the README, repository description, docs and axioms file ids
- [ ] T004 [FR-005] [FR-010] Write failing guardrail tests, then the deletion guard for specs and decisions and the ADR coupling rule for domain and ports
- [ ] T005 [FR-001] Apply the review cuts tracked in issues 187 to 191
- [ ] T006 [FR-001] [FR-010] Merge the kernel, tag v0.1.0 and state the freeze in the README status line

---

## Phase 1: Connect

- [ ] T007 [FR-008] Declare the Vindicta dice-core invariants in its own axioms file and confirm the kernel runs with no application present

---

## Phase 2: Prove

- [ ] T008 [FR-009] Run gated and ungated generation on the dice core and publish the ledger
- [ ] T009 [FR-009] Publish the write-up with its stated limit and link it from the README and the personal site

---

## Phase 3: Show

- [ ] T010 [FR-007] Write one command that re-runs a ledger row, once the demo requirement is re-specified in issue 190
- [ ] T011 [FR-001] Write the README path: evidence first, then install and check

---

## Housekeeping

- [ ] T012 [FR-002] Version the axioms and receipt schemas
- [ ] T013 [FR-004] Mark specs 001 to 004 as superseded by 009
- [ ] T014 [FR-002] Restate or close spec proposals 005 to 008 against the contract
- [ ] T015 [FR-004] Link this spec from the First-ADE org README and profile
