# Results: Measured Case Study on the Vindicta Dice Core

**Run**: 2026-12-12 · **Definition**: [spec.md](spec.md) · **Decisions**: [plan.md](plan.md) · **Acceptance**: [case_study.feature](case_study.feature)

## Status

- **The run is valid.** The control passed all three gates, no existing test file changed, and all 385 defective changes were run (3 filed defects, 382 mutants, none dropped).
- **The method made a difference on this slice.** The existing gates accepted 117 of the 385 changes. The spec scenarios rejected 63 of those 117, including two of the three filed defects.
- **The tool made no difference on this slice. Kill criterion K2 of spec 010 is met.** `first-ade verify` rejected 104 changes, and every one of them was also rejected by the existing gates or by the spec scenarios. It did not reject the defect the slice was chosen for.
- **Three of seven attempted axioms were not proved on correct code.** One came back `unknown`. Two came back `refuted` with counterexamples that are not counterexamples.
- **54 changes passed every gate.** 38 of them are in the validators of the result models, which no gate exercises.
- **Not measured:** model-written changes. This run has no generation step.
- **Not public yet:** the slice and its ledger are committed on branch `feat/dice-core-ade-case-study` of `vindicta-platform/vindicta-foundation` (commit `83f54c7`) but are not pushed. The session that ran them had no write access to that organization. Until that pull request is open a reader cannot re-run this, and this write-up should not merge.

## What was run

| Item | Value |
| --- | --- |
| Measurement definition | This repository, commit `7d89a64` (2026-12-12 13:45 EST), amended in `8d417d6` (14:00 EST) before any corpus change was run |
| First slice commit | `3c27088` (13:53 EST): gates only, failing on `main` as intended |
| Baseline | `vindicta-platform/vindicta-foundation` at `6f808a4`: 154 tests pass, coverage 92.39% |
| Reference (measured commit) | `fb5edd7` on the slice branch: 154 tests pass unedited, coverage 92.24% |
| Ledger | `evidence/ade-case-study/` at `83f54c7`: `ledger.csv`, `summary.json`, `timings.csv` |
| Tools | first-ade 0.1.1 at `090938c`, crosshair-tool 0.0.118, z3-solver 5.5.0.0, cosmic-ray 8.9.0, pytest 9.0.2, behave 1.3.3, mypy 1.19.1, ruff 0.15.0, Python 3.12.3 |
| Machine | Two cores, two workers, 57 minutes |

Gate A is the existing lint, type and test gates. Gate B is `features/dice_core.feature`, eight of the nine Gherkin scenarios of spec 002. Gate C is `first-ade verify axioms/`.

## Counts

| | All 385 | Filed defects (3) | Mutants (382) |
| --- | --- | --- | --- |
| Rejected by A, existing gates | 268 | 1 | 267 |
| Rejected by B, spec scenarios | 260 | 3 | 257 |
| Rejected by C, proofs | 104 | 2 | 102 |
| Rejected by any gate | 331 | 3 | 328 |
| Rejected by B or C and not by A | 63 | 2 | 61 |
| Rejected by C and by neither A nor B | 0 | 0 | 0 |
| Accepted by every gate | 54 | 0 | 54 |

How the 382 mutants split across the gates:

| A | B | C | Mutants |
| --- | --- | --- | --- |
| rejects | rejects | rejects | 81 |
| rejects | rejects | accepts | 115 |
| rejects | accepts | rejects | 1 |
| rejects | accepts | accepts | 70 |
| accepts | rejects | rejects | 20 |
| accepts | rejects | accepts | 41 |
| accepts | accepts | rejects | 0 |
| accepts | accepts | accepts | 54 |

Inside gate A, mypy rejected 117 mutants and was the only existing gate to reject 68 of them; pytest rejected 198; ruff rejected 2.

A rejection is a non-zero exit or a time limit. 62 of gate B's 260 rejections and 25 of pytest's were time limits: a mutant that breaks the range limit or the acceptance test makes the derivation loop forever. 19 of the 63 changes that only the spec-derived gates rejected are of that kind.

## The filed defects

| Id | Defect | A | B | C |
| --- | --- | --- | --- | --- |
| R1 | [vindicta-foundation#52](https://github.com/vindicta-platform/vindicta-foundation/issues/52): the proof does not bind the values | accepts | rejects | accepts |
| R2 | [vindicta-engine#21](https://github.com/vindicta-platform/vindicta-engine/issues/21): modulo bias | accepts | rejects | rejects, with a counterexample |
| R3 | [vindicta-engine#22](https://github.com/vindicta-platform/vindicta-engine/issues/22): no production guard on a seed | rejects | rejects | rejects, with a counterexample |

R1 is the defect that was on `main`. Only the scenarios reject it. R3 is rejected by an existing test in this repository; it is a defect of the engine copy, which has no such test.

The same gates were run against the code of `main` at the first slice commit: four of thirteen scenario runs do not pass (three fail, one errors), and the proof gate stops with an import error because there is no mapping function to prove.

## The axioms

| # | Invariant | Verdict on the reference | Enforced |
| --- | --- | --- | --- |
| 1 | Accepted words form complete blocks (C-003) | `proved` | Yes |
| 2 | The first block is accepted (C-003) | `proved` | Yes |
| 3 | A mapped value lies within the bounds (C-004) | `proved` | Yes |
| 4 | A request is accepted exactly when valid (C-004) | `unknown` | No |
| 5 | Production never gets the deterministic engine (C-005) | `proved` | Yes |
| 6 | An altered value fails verification (C-001) | `refuted`, falsely | No |
| 7 | Testing mode repeats (FR-004) | `refuted`, falsely | No |

Four of seven are proved, which is above the half that the definition set.

- **Axiom 4.** The validation function interpolates its arguments into its error messages, and the prover cannot confirm a path that formats a symbolic value. In a scratch copy, the same checks with fixed messages are proved in 31 ms and a pure predicate in 16 ms. The code was not bent to fit: the reference keeps its messages.
- **Axioms 6 and 7.** The prover passes a symbolic `bytes` into a result model, the model's validator rejects it as not being bytes, and the resulting exception is reported as a refutation. The input reported for axiom 7 returns equal sequences when called directly. Fail-closed, so nothing unsafe passes, but the report names a counterexample that does not exist.

Of gate C's 104 rejections, 102 carried a `refuted` verdict and 2 were `unknown` alone.

## What the proofs added

Nothing to the count. Every change gate C rejected was already rejected by A or B.

One thing the count does not see: axioms 1 and 2 hold for every die size over all 2^32 words, while the scenario checks every input at 4-bit and 8-bit words only. Spec 002 (C-003) asks for the production-width invariant. On this corpus that stronger statement rejected nothing extra: the constant that sets the width also sets the range limit, and the range-limit scenarios catch a change to it.

## What passed every gate

Grouped by hand; the grouping and the notes on equivalence are judgement, not measurement. The ids are in `summary.json`.

| Where | Count | What they are |
| --- | --- | --- |
| Validators of the result models | 38 | 14 removed validator decorators and 24 changed conditions in the checks on seed length, commitment format, bounds and values in range. No gate builds an invalid result directly |
| Request validation | 6 | Boundary variants that no scenario example reaches, such as an upper bound below the lower one. At least one is equivalent to the original |
| Engine factory | 6 | Four comparisons that behave the same on a two-member enumeration, and two changes to the default testing seed, which the spec does not fix |
| Testing engine | 2 | The default count and the width of the seed bytes in testing mode |
| Derivation retry | 2 | The attempt counter. No gate forces a rejected word at production width, so the retry path never runs |

The derivation retry and the model validators are real gaps in the gates, not noise.

## Cost

| Gate | Lines | Seconds on the control | Median seconds per change |
| --- | --- | --- | --- |
| A, existing | already there | 3.92 (mypy 3.10 from a cold cache) | 1.37 |
| B, spec scenarios | 70 of Gherkin, 288 of steps | 0.21 | 0.24 |
| C, proofs | 87 | 1.01 | 1.04 |

The slice also added a 153-line pure module and changed 57 lines in three existing source files. No existing test was edited.

## Repeatability

A second pass re-measured 40 of the 385 rows, drawn with a fixed seed: 40 gave the same verdicts.

## Limits

The limits stated in [spec.md](spec.md) stand. The run added these:

- The gates and the reference have one author, who knew R1 to R3 beforehand. The 382 mutants are the part of the corpus that was not chosen.
- The spec text the scenarios come from is still marked Draft, with its clarifications "proposed".
- R2 and R3 are transplanted; R3 says more about the engine copy's missing test than about these gates.
- A smoke run on 15 changes preceded the full run. No gate and no corpus rule changed after it.
- The harness is unreviewed.

## Does the evidence support the thesis

The thesis is that the spec is the truth, the invariants are enforced by CI, and all of it is public.

- **Spec as truth, enforced by CI: supported on this slice.** Writing the spec's scenarios down as a gate rejected 63 of the 117 defective changes that the existing CI let through, and it is the only gate that rejects the defect that was live on `main`.
- **Proof-backed axioms as the thing that makes the difference: not supported on this slice.** The proofs rejected nothing the scenarios and existing gates did not, missed the live defect, and returned two false refutations. Spec 010 names this outcome in K2 and says what follows: report it and pivot the proof tier, not add prose or wrappers. That decision is the maintainer's and is not taken here.
- **All of it public: not yet.** See the last status line.

This is one slice of about 400 lines. It is a case study, not a statistical result.

## Reproduce

In `vindicta-platform/vindicta-foundation` at the ledger commit, with Python 3.12 and `uv`:

```bash
uv sync
uv pip install -r evidence/ade-case-study/requirements.txt
.venv/bin/python evidence/ade-case-study/run.py
git diff --stat -- evidence/ade-case-study/ledger.csv evidence/ade-case-study/summary.json
```

A faithful re-run leaves both files unchanged.

## Independence

This is a personal project by Brandon Fox, built on my own time and equipment. It is not affiliated with, endorsed by, or derived from the work of any employer, current or former, and does not represent their views, products, or practices.
