# Plan: Measured Case Study on the Vindicta Dice Core

**Branch**: `011-vindicta-dice-case-study` | **Date**: 2026-12-12 | **Spec**: [spec.md](spec.md)

## Summary

Run what exists on one slice and publish the counts. The measurement is fixed in [spec.md](spec.md) before any slice code; the slice, the gates and the ledger go to `vindicta-platform/vindicta-foundation`; the write-up comes back here as `results.md`.

Five decisions were open when the run started. Each is restated below with one recommendation. **The run proceeds on every recommendation, and each one is reversible until the pull requests merge.** Nothing here is decided for the maintainer.

## Decisions

### D1: which spec governs the run

- **Question**: the brief for this run names spec 009 and ADR 0011. Both are marked superseded by ADR 0012 and spec 010 since 2026-12-08. Which one sets the claim being measured?
- **Why stuck**: they ask for different measurements. Spec 009 (FR-009) asks for a ledger of gated against ungated generation. Spec 010 (G6, K2) asks whether proofs find anything beyond conventional tests on a real repository.
- **Inputs**: line 1 of spec 009 and the header of ADR 0012. Issues 187 to 190 closed 2026-12-09; none of the code they name is left on `main`. Issue 191 is open. `VERIFY:` its script and hook changes are on `First-ADE/.github` at `e6ea144`, but its two ruleset rules could not be read from this session; test: list the rulesets on `main` with an authenticated client.
- **Options**:
  - (a) Spec 010 governs. Carry over from 009 what still holds: a public ledger, re-runnable, with its limit stated, kept in the Vindicta repository.
  - (b) Spec 009 governs as written. It needs the `first-ade check` kernel, which ADR 0012 retired.
  - (c) Stop and ask.
- **Recommendation**: (a).
- **Given** spec 010 is active and spec 009 is marked superseded, **When** the measurement is defined, **Then** the tool under test is `first-ade verify` and the tool-level null is K2 of spec 010.
- **Reversible**: the ledger keeps one column per gate, so a gates-on against gates-off reading can be computed from the same rows without a re-run.
- **Decide by**: review of this pull request. No date depends on it.

### D2: the slice

- **Question**: which single Vindicta bounded context is measured, and in how many repositories?
- **Why stuck**: the dice core has two implementations. Two of the three filed defects are in the `vindicta-engine` copy, and merging the copies is its own piece of work.
- **Inputs**: the November proof plan recommended spec 002 with `vindicta-foundation` as the one owner (task E0.2, never confirmed in writing). The dice package there is 390 lines with 28 tests. `VERIFY:` nothing outside `vindicta-engine` imports its copy; test: the repository-wide import search of plan task E5.4.
- **Options**:
  - (a) The dice package in `vindicta-foundation` only. The two engine defects enter as transplanted changes.
  - (b) Both repositories, with the engine copy removed. Two Vindicta pull requests and an API migration.
  - (c) A richer context such as 015 (notation). More domain rules, no bounded size.
- **Recommendation**: (a).
- **Given** one pull request per repository, **When** the slice is cut, **Then** every changed source file is under `src/vindicta_foundation/dice/`.
- **Reversible**: (b) stays available afterwards and would reuse the same gates.
- **Decide by**: review of the Vindicta pull request.

### D3: which spec text is the truth for the slice

- **Question**: spec 002 is `Draft`, and its clarifications C-001 to C-008 read "proposed, awaiting approval". Which text do the scenarios come from?
- **Why stuck**: without the clarifications the spec is not checkable. "Includes a proof" is true of today's code, which accepts an altered value.
- **Inputs**: the clarifications merged into the spec registry on 2026-11-11. `vindicta-foundation` carries an older copy of spec 002 without them (open item V13 of the proof plan).
- **Options**:
  - (a) Take C-001, C-003, C-004, C-005 and FR-004 from the registry at a pinned commit as the truth for this run. Change no spec file.
  - (b) First promote spec 002 to Approved in the registry. A third repository and the maintainer's approval.
  - (c) Use the foundation copy. Nothing in it can fail.
- **Recommendation**: (a).
- **Given** the registry at commit `f4e05b0`, **When** the feature file is written, **Then** every scenario names the clarification it enforces and the file header names the commit.
- **Reversible**: rejecting a clarification deletes its scenarios and its axioms; nothing else depends on them.
- **Decide by**: review of the Vindicta pull request.

### D4: how the proof binds the roll

- **Question**: which construction makes every value recomputable from the committed seed (plan task E2.2)?
- **Why stuck**: the reference implementation needs one, and the choice changes what an auditor checks.
- **Inputs**: today the values come from `secrets.randbelow` and the commitment is an HMAC of the context keyed by an unrelated seed. The proof plan recommended commit-reveal with HMAC derivation and rejection sampling over an HMAC_DRBG and over a verifiable random function.
- **Options**:
  - (a) HMAC derivation, limited. Each value is HMAC-SHA256 keyed by the seed over a label, the position, an attempt counter and the context, mapped by rejection sampling. Verification recomputes every value. The commitment formula does not change, so every existing dice test stays valid.
  - (b) HMAC derivation, full. As (a), plus a SHA-256 commitment to the seed alone and a two-phase commit-then-roll API (C-002). Changes the public API and the existing tests.
  - (c) A verifiable random function. No seed reveal; adds an elliptic-curve dependency.
- **Recommendation**: (a) for this run, recorded as a proposed ADR in `vindicta-foundation`. (b) is the follow-up once C-002 is approved.
- **Given** a roll result, **When** any value, the seed, the commitment or the context is altered, **Then** verification fails.
- **Reversible**: only the derivation function and the ADR change under (b) or (c). The gates state properties, not the construction.
- **Decide by**: review of the Vindicta pull request.

### D5: what produces the defective changes

- **Question**: the proof plan froze a task set for a local model swarm to generate, gates on and gates off (tasks E2.5, E5, E6). What stands in for it in this run?
- **Why stuck**: the swarm runs on the maintainer's machine and cannot be reached from this session, and its runs are not yet repeatable (open item V6: whether the model server honours a seed).
- **Inputs**: the three filed defects exist. A mutation tool produces defective changes mechanically, in a fixed order, with no model call.
- **Options**:
  - (a) A fixed corpus: the three filed defects plus every `cosmic-ray` mutant of the dice package.
  - (b) The swarm, as planned. Not runnable here.
  - (c) Changes written by the same assistant that wrote the gates. Costs tokens and grades its own work.
- **Recommendation**: (a) now. (b) remains a later, separate run that appends rows to the same ledger.
- **Given** the reference commit, **When** the corpus is enumerated, **Then** every mutant is in the ledger and none is hand-picked.
- **Reversible**: the ledger has a `source` column; swarm rows can be added without touching these.
- **What this gives up**: any evidence about model-written changes, retries, tokens or review minutes.
- **Decide by**: review of this pull request.

## Calls made in this run

Each is a proposal the maintainer can overrule.

- **Call 1** `first-ade` is pinned at tag `v0.1.1` (commit `090938c`), not at `main`. The two commits after the tag are unreleased.
- **Call 2** The ledger, the corpus and the command that re-runs them live in `vindicta-foundation` under `evidence/ade-case-study/`. The measurement definition and the write-up live here.
- **Call 3** No new ADR in this repository. The run executes G6 of ADR 0012 and decides nothing about the tool.
- **Call 4** Axioms in Vindicta are named for the clarification they enforce. No new identifier scheme.
- **Call 5** The run does not install the trust boundary for Vindicta's `axioms/` folder (deny rules and the approval label). Flagged because it gets harder later: until it exists, a change can weaken an axiom and its implementation together.
- **Call 6** The spike that preceded the definition is disclosed in [spec.md](spec.md), and its hand-made variants stay out of the corpus.

## Kill criteria

The maintainer judges these. Nothing monitors them.

- **K-a** No slice yields a measurable baseline: stop after the definition and report why. Not met: the baseline is measured in [spec.md](spec.md).
- **K-b** The reference cannot pass the existing tests without editing them: the comparison is void.
- **K-c** The corpus rule changes after the first gate result: the run is void.
- **K-d** The null for T holds: publish it and pivot the proof tier, as K2 of spec 010 says. Do not add prose or wrappers.
- **K-e** Finishing needs a second Vindicta context or a change to the prover: stop. That is building, not measuring.

## Open questions

Each is resolved by a test, not by discussion.

- Resolved 2026-12-12: the control is accepted by all three gates.
- Resolved 2026-12-12: gate C takes 1.01 seconds on the control, so it can run on every pull request.
- Resolved 2026-12-12, against the prediction: axioms 6 and 7 did not come back `unknown`. They came back `refuted`, falsely; see [results.md](results.md).
- `VERIFY:` the ruleset rules of issue 191, still unread (decision D1).
- `VERIFY:` a second pass over the whole ledger reproduces it. A sample of 40 rows did; the full re-run is one command and about an hour on two cores.

## Decision the results force

K-d is met: the null for the tool holds. What happens to the proof tier is the maintainer's decision and is not taken in this pull request.
