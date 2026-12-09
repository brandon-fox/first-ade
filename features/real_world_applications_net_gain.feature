Feature: High-stakes real-world application axioms (where formal proofs deliver clear net gain)
  As an engineer building financial settlement, probabilistic combat, agent sandboxes, and clinical dosing logic
  I want exhaustive Z3 proofs of conservation, monotonicity, capability lattice, and safety ceilings
  So that rounding dust loss, inverted modifier signs, sandbox bypasses, and cumulative overdoses are proved impossible

  Scenario Outline: Peer credit fee settlement preserves exact integer conservation with zero dust loss
    When credit transfer settles sender <sender>, receiver <recv>, treasury <treas>, amount <amt>, fee_bps <bps>
    Then settlement ok is <ok> with sender <exp_s>, receiver <exp_r>, treasury <exp_t>
    And settlement strictly conserves total credits across all three accounts

    Examples:
      | sender | recv | treas | amt  | bps   | ok    | exp_s | exp_r | exp_t |
      | 1000   | 0    | 0     | 100  | 500   | True  | 900   | 95    | 5     |
      | 1000   | 10   | 20    | 1    | 333   | True  | 999   | 11    | 20    |
      | 1000   | 0    | 0     | 7    | 250   | True  | 993   | 7     | 0     |
      | 1000   | 0    | 0     | 999  | 125   | True  | 1     | 987   | 12    |
      | 500    | 0    | 0     | 500  | 0     | True  | 0     | 500   | 0     |
      | 500    | 0    | 0     | 500  | 10000 | True  | 0     | 0     | 500   |
      | 500    | 0    | 0     | 501  | 100   | False | 500   | 0     | 0     |
      | 500    | 0    | 0     | 0    | 100   | False | 500   | 0     | 0     |
      | 500    | 0    | 0     | -10  | 100   | False | 500   | 0     | 0     |
      | 500    | 0    | 0     | 100  | -1    | False | 500   | 0     | 0     |
      | 500    | 0    | 0     | 100  | 10001 | False | 500   | 0     | 0     |
      | -1     | 0    | 0     | 100  | 100   | False | -1    | 0     | 0     |

  Scenario Outline: Exact-rational d6 combat probability obeys conservation and natural-1/6 clamps
    When d6 combat calculates hit probability for target <target> and modifier <mod>
    Then exact probability is <hit_num> of 6 with miss <miss_num> of 6

    Examples:
      | target | mod | hit_num | miss_num |
      | 2      | 0   | 5       | 1        |
      | 2      | 3   | 5       | 1        |
      | 2      | -1  | 4       | 2        |
      | 3      | 1   | 5       | 1        |
      | 4      | 0   | 3       | 3        |
      | 4      | 1   | 4       | 2        |
      | 4      | -1  | 2       | 4        |
      | 4      | -4  | 1       | 5        |
      | 5      | 2   | 4       | 2        |
      | 6      | 0   | 1       | 5        |
      | 6      | 1   | 2       | 4        |
      | 6      | -3  | 1       | 5        |

  Scenario Outline: Full 2^4 truth table for autonomous agent capability sandbox lattice holds
    When agent sandbox evaluates protected <prot>, write <write>, read_only <ro>, override <ovr>
    Then agent action allowed is <allowed>

    Examples:
      | prot  | write | ro    | ovr   | allowed |
      | False | False | False | False | True    |
      | False | False | False | True  | True    |
      | False | False | True  | False | True    |
      | False | False | True  | True  | True    |
      | False | True  | False | False | True    |
      | False | True  | False | True  | True    |
      | False | True  | True  | False | False   |
      | False | True  | True  | True  | False   |
      | True  | False | False | False | True    |
      | True  | False | False | True  | True    |
      | True  | False | True  | False | True    |
      | True  | False | True  | True  | True    |
      | True  | True  | False | False | False   |
      | True  | True  | False | True  | True    |
      | True  | True  | True  | False | False   |
      | True  | True  | True  | True  | False   |

  Scenario Outline: Clinical dosage calculation never exceeds single or cumulative daily safety ceilings
    When clinical dosing computes weight <w>, mg_per_kg <rate>, single_max <smax>, daily_max <dmax>, already_given <given>
    Then safe dose equals <expected> and respects single and daily bounds

    Examples:
      | w   | rate | smax | dmax | given | expected |
      | 50  | 5    | 500  | 1500 | 0     | 250      |
      | 150 | 5    | 500  | 1500 | 0     | 500      |
      | 500 | 10   | 500  | 1500 | 1200  | 300      |
      | 70  | 5    | 500  | 1500 | 1400  | 100      |
      | 70  | 5    | 500  | 1500 | 1500  | 0        |
      | 70  | 5    | 500  | 1500 | 1600  | 0        |
      | 0   | 5    | 500  | 1500 | 0     | 0        |
      | 70  | 0    | 500  | 1500 | 0     | 0        |
      | 70  | 5    | 500  | 400  | 0     | 0        |

  Scenario Outline: Ledger idempotent credit applies positive credits strictly once per key
    When idempotent credit runs with balance <bal>, amount <amt>, already_applied <applied>
    Then idempotent applied_now is <applied_now> and balance is <exp_bal>

    Examples:
      | bal | amt | applied | applied_now | exp_bal |
      | 100 | 50  | False   | True        | 150     |
      | 100 | 50  | True    | False       | 100     |
      | 100 | 0   | False   | False       | 100     |
      | 100 | -20 | False   | False       | 100     |
      | -5  | 50  | False   | False       | -5      |

  Scenario: All clean net-gain application axioms are proved by Z3
    When CrossHairProver verifies "tests/bdd/axiom_suites/net_gain_axioms.py"
    Then all 5 net-gain axioms report "proved"

  Scenario Outline: High-stakes real-world bugs are caught by Z3 with counterexamples
    Given a net-gain application module with injected bug "<bug_kind>"
    When CrossHairProver verifies that buggy net-gain module
    Then Z3 refutes the net-gain axiom with a counterexample

    Examples:
      | bug_kind               |
      | dust_loss_fee_split    |
      | inverted_modifier_sign |
      | readonly_override_leak |
      | cumulative_overdose    |

  Scenario Outline: High-stakes real-world examples across 7 languages yield exact formal verdicts
    When ProverRegistry verifies real-world example "<rel_path>" for axiom "<axiom_id>" on "<platform>"
    Then that real-world axiom reports "<expected_status>"

    Examples:
      | rel_path                                  | axiom_id              | platform     | expected_status |
      | examples/java/ThreeLegClearing.java       | merchantPayout        | jvm          | proved          |
      | examples/java/ResilienceBackoff.java      | absDeltaBuggy         | jvm          | refuted         |
      | examples/java/ResilienceBackoff.java      | absDeltaSafe          | jvm          | proved          |
      | examples/typescript/checkout_safeint.ts   | computeCheckoutSafeInt | node-v8     | proved          |
      | examples/typescript/checkout_safeint.ts   | incCentsBuggySafeInt  | node-v8      | refuted         |
      | examples/typescript/webhook_auth.ts       | acceptWebhook         | node-v8      | proved          |
      | examples/go/raft/raft_consensus.go        | RaftQuorum            | linux-x86_64 | proved          |
      | examples/go/raft/raft_consensus.go        | AdvanceTerm           | linux-x86_64 | proved          |
      | examples/go/raft/raft_consensus.go        | AdvanceTermBuggy      | linux-x86_64 | refuted         |
      | examples/go/lease/lease_ttl.go            | LeaseDeadline         | linux-x86_64 | proved          |
      | examples/go/lease/lease_ttl.go            | LeaseDeadlineBuggy    | linux-x86_64 | refuted         |
      | examples/rust/dma_bounds.rs               | dma_in_bounds_safe    | linux-x86_64 | proved          |
      | examples/rust/dma_bounds.rs               | dma_in_bounds_unchecked | linux-x86_64 | refuted       |
      | examples/c_cpp/tlv_parser.c               | tlv_payload_safe      | linux-x86_64 | proved          |
      | examples/c_cpp/tlv_parser.c               | tlv_payload_buggy     | linux-x86_64 | refuted         |
      | examples/c_cpp/clinical_pump.cpp          | total_infusion_safe   | linux-x86_64 | proved          |
      | examples/c_cpp/clinical_pump.cpp          | total_infusion_buggy  | linux-x86_64 | refuted         |
      | examples/smt2/protocol_safety.smt2        | escrow_conservation   | linux-x86_64 | proved          |
      | examples/smt2/protocol_safety.smt2        | quorum_intersection   | linux-x86_64 | proved          |

