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
- [ ] T005 [FR-001] [FR-010] Merge the kernel, tag v0.1.0 and state the freeze in the README status line

---

## Phase 1: Show

- [ ] T006 [FR-007] Script the blocked-agent demo under `examples/` with one command to reproduce it
- [ ] T007 [FR-001] Write the five-minute README path: install, check, read the SARIF

---

## Phase 2: Adapters

- [ ] T008 [FR-003] Publish a root `action.yml` that runs the check and uploads SARIF
- [ ] T009 [FR-003] Publish `.pre-commit-hooks.yaml` for the check
- [ ] T010 [FR-003] Point the repository template at the kernel Action
- [ ] T011 [FR-002] Version the axioms and receipt schemas and add a contract test that each adapter example passes with only the kernel installed

---

## Phase 3: Connect

- [ ] T012 [FR-008] Call the check as the gate in the ALOS build executor
- [ ] T013 [FR-008] Declare the Vindicta dice-core invariants in its own axioms file

---

## Phase 4: Prove

- [ ] T014 [FR-009] Run gated and ungated generation on the dice core and publish the ledger
- [ ] T015 [FR-009] Publish the write-up with its stated limit and link it from the README and the personal site

---

## Housekeeping

- [ ] T016 [FR-004] Mark specs 001 to 004 as superseded by 009
- [ ] T017 [FR-002] Restate or close spec proposals 005 to 008 against the contract
- [ ] T018 [FR-004] Link this spec from the First-ADE org README and profile
