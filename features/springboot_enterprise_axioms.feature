Feature: Spring Boot enterprise decision-core axioms (Order Saga, Resilience4j, Inventory)
  As a JVM / Spring Boot architect extracting pure domain cores for formal verification
  I want order fulfillment sagas, circuit breakers, and optimistic inventory reservations proved
  So that double-refunds, zombie order transitions, uncapped retries, and oversells are impossible

  Scenario Outline: Complete 6x5 Spring StateMachine order saga transition matrix holds
    When Spring OrderSaga receives event "<event>" in status "<status>"
    Then saga transition ok is <ok> and next status is "<next_status>"
    And rejected saga transitions never mutate order status

    Examples:
      | status    | event   | ok    | next_status |
      | created   | pay     | True  | paid        |
      | created   | ship    | False | created     |
      | created   | deliver | False | created     |
      | created   | cancel  | True  | cancelled   |
      | created   | refund  | False | created     |
      | paid      | pay     | False | paid        |
      | paid      | ship    | True  | shipped     |
      | paid      | deliver | False | paid        |
      | paid      | cancel  | True  | refunded    |
      | paid      | refund  | True  | refunded    |
      | shipped   | pay     | False | shipped     |
      | shipped   | ship    | False | shipped     |
      | shipped   | deliver | True  | delivered   |
      | shipped   | cancel  | False | shipped     |
      | shipped   | refund  | False | shipped     |
      | delivered | pay     | False | delivered   |
      | delivered | ship    | False | delivered   |
      | delivered | deliver | False | delivered   |
      | delivered | cancel  | False | delivered   |
      | delivered | refund  | True  | refunded    |
      | cancelled | pay     | False | cancelled   |
      | cancelled | ship    | False | cancelled   |
      | cancelled | deliver | False | cancelled   |
      | cancelled | cancel  | False | cancelled   |
      | cancelled | refund  | False | cancelled   |
      | refunded  | pay     | False | refunded    |
      | refunded  | ship    | False | refunded    |
      | refunded  | deliver | False | refunded    |
      | refunded  | cancel  | False | refunded    |
      | refunded  | refund  | False | refunded    |

  Scenario Outline: Resilience4j exponential backoff stays within [base_ms, max_ms] and is monotonic
    When Spring backoff computes delay for attempt <attempt>, base_ms <base>, max_ms <max_ms>
    Then backoff delay equals <expected>

    Examples:
      | attempt | base | max_ms | expected |
      | -5      | 100  | 5000   | 100      |
      | 0       | 100  | 5000   | 100      |
      | 1       | 100  | 5000   | 200      |
      | 2       | 100  | 5000   | 400      |
      | 5       | 100  | 5000   | 3200     |
      | 6       | 100  | 5000   | 5000     |
      | 20      | 100  | 5000   | 5000     |
      | 3       | 500  | 500    | 500      |
      | 1       | 0    | 1000   | 0        |
      | 1       | 500  | 200    | 0        |

  Scenario Outline: Resilience4j circuit breaker enforces OPEN gating, cooldown probing, and recovery
    When circuit breaker in state "<state>" with failures <fail>, threshold <thresh>, cooldown <cool>, call_ok <call_ok> steps
    Then breaker allow_call is <allow>, next_state is "<next_state>", and next_failures is <next_fail>

    Examples:
      | state     | fail | thresh | cool  | call_ok | allow | next_state | next_fail |
      | closed    | 0    | 3      | False | True    | True  | closed     | 0         |
      | closed    | 2    | 3      | False | True    | True  | closed     | 0         |
      | closed    | 0    | 3      | False | False   | True  | closed     | 1         |
      | closed    | 1    | 3      | False | False   | True  | closed     | 2         |
      | closed    | 2    | 3      | False | False   | True  | open       | 3         |
      | open      | 3    | 3      | False | True    | False | open       | 3         |
      | open      | 3    | 3      | False | False   | False | open       | 3         |
      | open      | 3    | 3      | True  | True    | True  | closed     | 0         |
      | open      | 3    | 3      | True  | False   | True  | open       | 4         |
      | half_open | 3    | 3      | True  | True    | True  | closed     | 0         |
      | half_open | 3    | 3      | True  | False   | True  | open       | 4         |
      | closed    | 0    | 0      | False | True    | False | open       | 0         |

  Scenario Outline: Optimistic inventory reservation conserves physical stock and rejects oversells
    Given Spring stock state with available <avail> and reserved <res>
    When stock operation "<op>" runs with qty <qty>
    Then stock result ok is <ok> with available <exp_avail> and reserved <exp_res>

    Examples:
      | avail | res | op      | qty | ok    | exp_avail | exp_res |
      | 10    | 0   | reserve | 4   | True  | 6         | 4       |
      | 10    | 0   | reserve | 10  | True  | 0         | 10      |
      | 10    | 0   | reserve | 11  | False | 10        | 0       |
      | 10    | 0   | reserve | 0   | False | 10        | 0       |
      | 10    | 0   | reserve | -2  | False | 10        | 0       |
      | 6     | 4   | commit  | 4   | True  | 6         | 0       |
      | 6     | 4   | commit  | 5   | False | 6         | 4       |
      | 6     | 4   | commit  | 0   | False | 6         | 4       |
      | 6     | 4   | release | 3   | True  | 9         | 1       |
      | 6     | 4   | release | 4   | True  | 10        | 0       |
      | 6     | 4   | release | 5   | False | 6         | 4       |
      | 6     | 4   | release | -1  | False | 6         | 4       |

  Scenario: All clean Spring Boot enterprise axioms are proved by Z3
    When CrossHairProver verifies "tests/bdd/axiom_suites/springboot_axioms.py"
    Then all 4 Spring Boot axioms report "proved"

  Scenario Outline: Realistic Spring Boot saga, backoff, and inventory bugs are caught by Z3
    Given a Spring Boot module with injected bug "<bug_kind>"
    When CrossHairProver verifies that buggy Spring Boot module
    Then Z3 refutes the Spring Boot axiom with a counterexample

    Examples:
      | bug_kind               |
      | double_refund_terminal |
      | uncapped_backoff_delay |
      | inventory_over_release |

  Scenario: Contractless raw .java Spring controller parses cleanly and fails closed as EMPTY
    Given a temporary Java file "OrderController.java"
    When I invoke first-ade verify on that Java file
    Then the CLI exits with code 2 and mentions "EMPTY"

  Scenario: Annotated Spring Boot .java OrderSaga method is natively proved on jvm with exit 0
    Given an annotated Spring Boot Java file "OrderSaga.java"
    When I invoke first-ade verify on that Java file
    Then the CLI exits with code 0 and mentions "PROVED"

  Scenario Outline: Spring Boot JVM example methods prove or fail closed with exact verdicts
    When ProverRegistry verifies Java example "<java_file>" for method "<method>"
    Then the JVM axiom verdict is "<expected_status>"

    Examples:
      | java_file              | method                 | expected_status |
      | OrderSaga.java         | transition             | proved          |
      | OrderSaga.java         | refundAfterCancelBuggy | refuted         |
      | ResilienceBackoff.java | delayUnitsCapped       | proved          |
      | ResilienceBackoff.java | delayUnitsBuggy        | refuted         |
      | ResilienceBackoff.java | absDeltaBuggy          | refuted         |
      | ResilienceBackoff.java | absDeltaSafe           | proved          |
      | ResilienceBackoff.java | nextVersionSafe        | proved          |
      | ThreeLegClearing.java  | merchantPayout         | proved          |

  Scenario Outline: Spring Boot Java contracts reject overflow traps and hold across edge inputs
    Given a Spring Boot Java contract scenario "<case_id>"
    When ProverRegistry verifies that Java file on "jvm"
    Then the Java contract status is "<expected_status>"

    Examples:
      | case_id                  | expected_status |
      | math_add_exact_guarded   | proved          |
      | math_add_exact_unguarded | refuted         |
      | math_mul_exact_unguarded | refuted         |
      | idempotent_cancel_replay | proved          |
      | shift_mask_31_trap       | refuted         |
      | widening_abs_long        | proved          |
      | fee_tax_clearing_exceeds | refuted         |
      | circuit_open_blocks_all  | proved          |

