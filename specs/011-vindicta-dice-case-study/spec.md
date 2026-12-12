# Specification: Measured Case Study on the Vindicta Dice Core

**Feature Branch**: `011-vindicta-dice-case-study`

**Created**: 2026-12-12

**Status**: Run on 2026-12-12; the results are in [results.md](results.md). This definition was committed before any slice code was written (`7d89a64`) and amended once before the corpus ran (`8d417d6`). Only this status line changed afterwards.

**Governing spec**: [specs/010-proof-backed-axioms](../010-proof-backed-axioms/spec.md), goal G6 and kill criterion K2. Decision record: [ADR 0012](../../docs/decisions/0012-replace-process-theater-with-proof-backed-axioms.md).

**Acceptance**: [case_study.feature](case_study.feature) · **Decisions and kill criteria**: [plan.md](plan.md)

---

## Question

Does Axiom-Driven Engineering make a measurable difference on one real slice of code? Two claims are tested separately.

| Claim | Statement | Source |
| --- | --- | --- |
| **M**, the method | Invariants taken from the spec and enforced in CI reject defective changes that the slice's existing gates accept | The thesis: the spec is the truth, invariants are enforced by CI |
| **T**, the tool | `first-ade verify` proves real domain invariants and rejects defective changes that conventional tests accept | Spec 010, G6 and K2 |

## Slice

The dice core of the Vindicta platform (spec 002), as implemented in `vindicta-platform/vindicta-foundation` under `src/vindicta_foundation/dice/`.

| Item | Pin |
| --- | --- |
| Spec text | `brandon-fox/vindicta-specs`, `002-dice-core/spec.md` at commit `f4e05b0`: clarifications C-001, C-003, C-004, C-005 and requirement FR-004 |
| Baseline code and tests | `vindicta-platform/vindicta-foundation` at commit `6f808a4` (`main`, 2026-12-09) |
| Tool under test | `first-ade` at tag `v0.1.1`, commit `090938c` |
| Mutation tool | `cosmic-ray` 8.9.0, every operator it ships |

Out of the slice: C-002 (commitment before external input, which needs a two-phase API), C-006 and C-007 (statistical and timing reports), C-008 (one implementation across two repositories).

## Baseline

The baseline is what CI already enforces on this code at the baseline commit. Measured 2026-12-12 on that commit, before this definition was written: 154 tests pass, total coverage is 92.39% against a 90% gate, and the 28 dice tests in `tests/test_dice_engine.py` and `tests/test_dice_verification.py` pass. One filed defect was reproduced by execution: a rolled value was changed from 3 to 6 and `verify()` still returned `True` ([vindicta-foundation#52](https://github.com/vindicta-platform/vindicta-foundation/issues/52)).

## Gates

Each gate is one command with an exit code. A change is **rejected** by a gate when the command exits non-zero or times out, and **accepted** when it exits 0.

| Gate | What it is | Command |
| --- | --- | --- |
| **A**, existing | The lint, type and test gates CI ran on the baseline commit | `ruff check src/`, `mypy src/ --ignore-missing-imports`, and `pytest` over the test files that exist at the baseline commit, byte-identical |
| **B**, spec scenarios | The Gherkin scenarios of spec 002 for the clarifications in the slice, as one feature file | `behave features/dice_core.feature` |
| **C**, proofs | Axioms for the same clarifications, proved over all inputs | `first-ade verify axioms/` |

Left out of gate A, with the reason: the formatter check (a mutant is rarely formatted, a real change is), the coverage threshold (a property of the suite, not of a change), and the existing `dx.feature` (its one behavioural step re-runs the whole pytest suite, which gate A already runs).

The slice is meant to add no test outside the feature file and the axioms. If one proves necessary it is counted in gate B and named in the write-up.

## Reference and control

The **reference** is the dice core on the slice branch after the proof is made to bind the values (the fix for vindicta-foundation#52). The **control** is the reference run through all three gates. The comparison is valid only if the control is accepted by A, B and C.

## Corpus of defective changes

Every row of the ledger is one defective change applied to the reference.

| Id | Change | Origin |
| --- | --- | --- |
| R1 | Values drawn independently of the seed, and verification that checks the commitment only, as the dice core does on `main` at the baseline commit | [vindicta-foundation#52](https://github.com/vindicta-platform/vindicta-foundation/issues/52): the proof does not bind the values |
| R2 | The bits-to-face mapping replaced by a plain remainder | [vindicta-engine#21](https://github.com/vindicta-platform/vindicta-engine/issues/21): modulo bias, transplanted from the engine copy |
| R3 | The production-mode seed guard removed | [vindicta-engine#22](https://github.com/vindicta-platform/vindicta-engine/issues/22): no production guard, transplanted from the engine copy |
| M-*n* | Every mutant `cosmic-ray` generates for every `.py` file under `src/vindicta_foundation/dice/` at the reference commit | Mechanical; none is hand-picked and none is dropped |

The mutant list is written to the evidence folder before any gate runs against a mutant.

**Budget rule.** All mutants are run. If there are more than 1,000, the run takes every *k*-th mutant in the order (module path, operator name, occurrence), with *k* = ceil(count / 1000), fixed from the count alone, and the write-up says so.

## What is counted

For each change: one verdict per gate (rejected or accepted), the exit code and the seconds taken. From those:

| Count | Meaning |
| --- | --- |
| \|A\|, \|B\|, \|C\| | Changes each gate rejects |
| \|(B ∪ C) \ A\| | Changes only the spec-derived gates reject: the method's contribution |
| \|C \ (A ∪ B)\| | Changes only the proofs reject: the tool's contribution |
| Survivors | Changes every gate accepts, listed one by one |

For gate C two more things are recorded: the verdict of every attempted axiom on the reference (`proved`, `refuted`, `unknown`, `vacuous`), and for each rejection whether it carried a counterexample (`refuted`) or was fail-closed (`unknown`, `vacuous`, empty or an error).

Cost is recorded as lines added per gate and wall-clock seconds per gate on the control.

### Axioms to attempt

One attempt per invariant in the slice, named before any is written. An axiom that does not reach `proved` on the reference is not enforced in CI; its verdict is still recorded.

| # | Invariant | Clarification |
| --- | --- | --- |
| 1 | Accepted 32-bit words form complete residue blocks, so every face has the same number of preimages | C-003 |
| 2 | The first block is always accepted, so every face is reachable | C-003 |
| 3 | A mapped value lies within the inclusive bounds | C-004 |
| 4 | A roll request is accepted exactly when its bounds, count and range size are valid | C-004 |
| 5 | Production mode never yields the deterministic engine, and refuses a seed | C-005 |
| 6 | A result with any altered value fails verification | C-001 |
| 7 | Testing mode with a fixed seed repeats the same sequence | FR-004 |

## What would show no difference

These are fixed now, before any result exists.

- **Null for M.** `(B ∪ C) \ A` is empty over the whole corpus. The spec-derived gates rejected nothing the existing gates accepted.
- **Null for T.** `C \ (A ∪ B)` is empty over the whole corpus, or fewer than half of the attempted axioms are `proved` on the reference. This is K2 of spec 010: the proofs found nothing beyond conventional tests, or mostly hit the prover's ceiling.
- **Void.** The control is rejected by any gate, a baseline test file had to change, or the corpus rule changed after the first gate result. A void run reports why and counts nothing.

A claim is reported as **supported on this slice** only when its null is false and the run is not void. The write-up gives the counts and uses no other adjective.

## Limits stated in advance

- One slice of about 400 lines is a case study, not a statistical result.
- The three filed defects were known before any gate was written. Rejecting them shows the gates can express them, not that the gates would have found them.
- Mutants are not model-written changes. This run has no generation step, so it says nothing about retries, tokens or review time, and it is not the gated-versus-ungated generation ledger that the superseded spec 009 described.
- R2 and R3 are transplanted from a second implementation into this one.
- The reference and all gates have one author.
- Some surviving mutants are equivalent to the reference. Survivors are listed, and any equivalence judgement is marked as made by hand.
- A feasibility spike preceded this file: the mapping function, axioms 1 to 3 and four hand-made variants were run through `first-ade verify` in a scratch directory. Those four variants are not in the corpus.
- Prover verdicts depend on the solver versions, which the ledger records.

## Amendments

Dated changes to this definition. Each was made before any gate ran against a corpus change.

- **2026-12-12, statistical test.** The existing suite contains one statistical test, a chi-square over 10,000 rolls at the 1% level, which fails about one run in a hundred on correct code. A pytest failure in gate A counts as a rejection only if it repeats on an immediate second run.
- **2026-12-12, time limits.** Per command: ruff 30 s, mypy 120 s, pytest 60 s, behave 60 s, `first-ade verify` 120 s.
- **2026-12-12, which axioms gate C enforces.** On the reference, axioms 1, 2, 3 and 5 were proved, axiom 4 returned `unknown`, and axioms 6 and 7 returned `refuted`. By the rule above, gate C enforces 1, 2, 3 and 5; the other three are recorded as attempts.

## Reproduction

One command in the Vindicta repository re-runs every row and rewrites the ledger. A reader compares verdict columns; the timing columns will differ.

## Independence

This is a personal project by Brandon Fox, built on my own time and equipment. It is not affiliated with, endorsed by, or derived from the work of any employer, current or former, and does not represent their views, products, or practices.
