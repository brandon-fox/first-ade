Feature: Escrow ledger state machine, transition boundaries, and Z3 conservation proofs
  As a financial-domain engineer using First-ADE
  I want exhaustive verification of every state transition, boundary input, and liveness invariant
  So that balance inflation, negative-amount theft, illegal double-releases, and no-ops are impossible

  Scenario Outline: Full 4x5 state-machine transition matrix holds for every status and operation
    Given an escrow account in status "<status>" with buyer 100, seller 50, and held <held>
    When I execute operation "<op>" with amount 10
    Then the transition outcome ok is <expected_ok>
    And the resulting escrow status is "<next_status>"
    And total escrow value changes by <delta_total>
    And rejected transitions leave the state completely unchanged

    Examples:
      | status   | held | op       | expected_ok | next_status | delta_total |
      | open     | 0    | deposit  | True        | open        | 10          |
      | open     | 0    | transfer | True        | open        | 0           |
      | open     | 0    | hold     | True        | held        | 0           |
      | open     | 0    | release  | False       | open        | 0           |
      | open     | 0    | refund   | False       | open        | 0           |
      | held     | 20   | deposit  | True        | held        | 10          |
      | held     | 20   | transfer | True        | held        | 0           |
      | held     | 20   | hold     | False       | held        | 0           |
      | held     | 20   | release  | True        | released    | 0           |
      | held     | 20   | refund   | True        | refunded    | 0           |
      | released | 0    | deposit  | True        | released    | 10          |
      | released | 0    | transfer | True        | released    | 0           |
      | released | 0    | hold     | False       | released    | 0           |
      | released | 0    | release  | False       | released    | 0           |
      | released | 0    | refund   | False       | released    | 0           |
      | refunded | 0    | deposit  | True        | refunded    | 10          |
      | refunded | 0    | transfer | True        | refunded    | 0           |
      | refunded | 0    | hold     | False       | refunded    | 0           |
      | refunded | 0    | release  | False       | refunded    | 0           |
      | refunded | 0    | refund   | False       | refunded    | 0           |

  Scenario Outline: Deposit enforces positive amounts and exact balance updates
    Given an escrow account in status "open" with buyer 100, seller 50, and held 0
    When I deposit <amount> with to_buyer <to_buyer>
    Then the transition outcome ok is <expected_ok>
    And buyer balance is <exp_buyer> and seller balance is <exp_seller>

    Examples:
      | to_buyer | amount     | expected_ok | exp_buyer  | exp_seller |
      | True     | 1          | True        | 101        | 50         |
      | True     | 1000000000 | True        | 1000000100 | 50         |
      | True     | 0          | False       | 100        | 50         |
      | True     | -1         | False       | 100        | 50         |
      | True     | -1000000   | False       | 100        | 50         |
      | False    | 1          | True        | 100        | 51         |
      | False    | 1000000000 | True        | 100        | 1000000050 |
      | False    | 0          | False       | 100        | 50         |
      | False    | -1         | False       | 100        | 50         |
      | False    | -1000000   | False       | 100        | 50         |

  Scenario Outline: Transfer rejects invalid parties, non-positive amounts, overdrafts, and safely no-ops self-transfers
    Given an escrow account in status "open" with buyer 100, seller 50, and held 0
    When I call transfer_by_id from "<src>" to "<dst>" for <amount>
    Then the transition outcome ok is <expected_ok>
    And buyer balance is <exp_buyer> and seller balance is <exp_seller>
    And total escrow value is strictly conserved

    Examples:
      | src    | dst    | amount | expected_ok | exp_buyer | exp_seller |
      | buyer  | seller | 1      | True        | 99        | 51         |
      | buyer  | seller | 100    | True        | 0         | 150        |
      | seller | buyer  | 50     | True        | 150       | 0          |
      | buyer  | buyer  | 25     | True        | 100       | 50         |
      | seller | seller | 50     | True        | 100       | 50         |
      | buyer  | seller | 101    | False       | 100       | 50         |
      | seller | buyer  | 51     | False       | 100       | 50         |
      | buyer  | seller | 0      | False       | 100       | 50         |
      | buyer  | seller | -1     | False       | 100       | 50         |
      | seller | buyer  | -50    | False       | 100       | 50         |
      | EMPTY  | seller | 10     | False       | 100       | 50         |
      | admin  | seller | 10     | False       | 100       | 50         |
      | BUYER  | seller | 10     | False       | 100       | 50         |
      | buyer  | nobody | 10     | False       | 100       | 50         |

  Scenario Outline: Hold enforces positive balance boundaries and OPEN precondition
    Given an escrow account in status "<status>" with buyer 80, seller 20, and held <held>
    When I execute hold for <amount>
    Then the transition outcome ok is <expected_ok>
    And buyer balance is <exp_buyer>, held is <exp_held>, and status is "<exp_status>"
    And total escrow value is strictly conserved

    Examples:
      | status   | held | amount | expected_ok | exp_buyer | exp_held | exp_status |
      | open     | 0    | 1      | True        | 79        | 1        | held       |
      | open     | 0    | 80     | True        | 0         | 80       | held       |
      | open     | 0    | 81     | False       | 80        | 0        | open       |
      | open     | 0    | 0      | False       | 80        | 0        | open       |
      | open     | 0    | -10    | False       | 80        | 0        | open       |
      | held     | 20   | 10     | False       | 80        | 20       | held       |
      | released | 0    | 10     | False       | 80        | 0        | released   |
      | refunded | 0    | 10     | False       | 80        | 0        | refunded   |

  Scenario: Multi-step deposit, transfer, hold, and release lifecycle conserves total value
    Given an escrow account in status "open" with buyer 0, seller 0, and held 0
    When I run lifecycle deposit 200 -> transfer 50 -> hold 90 -> release
    Then final status is "released", buyer is 60, seller is 140, and held is 0
    And attempting a subsequent refund or release fails with unchanged state

  Scenario: Multi-step deposit, hold, and refund lifecycle returns funds cleanly
    Given an escrow account in status "open" with buyer 50, seller 10, and held 0
    When I run lifecycle hold 30 -> refund
    Then final status is "refunded", buyer is 50, seller is 10, and held is 0
    And attempting a subsequent refund or release fails with unchanged state

  Scenario: Clean escrow axioms are exhaustively proved by Z3
    When CrossHairProver verifies "axioms/escrow_axioms.py"
    Then all 5 escrow axioms report "proved"

  Scenario Outline: Subtle escrow bugs are refuted by Z3 with concrete counterexamples
    Given a mutated escrow implementation with bug "<bug_kind>"
    When CrossHairProver verifies the mutated escrow axioms
    Then Z3 refutes at least one escrow axiom with a counterexample

    Examples:
      | bug_kind              |
      | self_transfer_inflate |
      | noop_false            |
      | unzeroed_release_hold |
