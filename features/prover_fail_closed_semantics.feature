Feature: Fail-closed prover semantics, verdict lattice, and axiom discovery rules
  As a verification engineer relying on Z3 certainty
  I want every ambiguity, vacuity, typo, or exception to fail closed
  So that raw solver optimism or skipped checks can never silently pass CI

  Scenario Outline: Message classification follows strict fail-closed priority
    Given CrossHair messages "<messages>" and skipped reasons "<skips>"
    When messages are classified by _classify_messages
    Then the resulting verdict status is "<expected_status>"
    And counterexample presence is <has_counterexample>

    Examples:
      | messages                 | skips        | expected_status | has_counterexample |
      | CONFIRMED                | NONE         | proved          | False              |
      | CONFIRMED,CONFIRMED      | NONE         | proved          | False              |
      | POST_FAIL                | NONE         | refuted         | True               |
      | EXEC_ERR                 | NONE         | refuted         | True               |
      | POST_ERR                 | NONE         | refuted         | True               |
      | PRE_UNSAT                | NONE         | vacuous         | False              |
      | CANNOT_CONFIRM           | NONE         | unknown         | False              |
      | SYNTAX_ERR               | NONE         | unknown         | False              |
      | IMPORT_ERR               | NONE         | unknown         | False              |
      | NONE                     | NONE         | unknown         | False              |
      | CONFIRMED                | no post      | unknown         | False              |
      | NONE                     | no post      | unknown         | False              |
      | CONFIRMED,CANNOT_CONFIRM | NONE         | unknown         | False              |
      | CONFIRMED,PRE_UNSAT      | NONE         | vacuous         | False              |
      | CONFIRMED,POST_FAIL      | NONE         | refuted         | True               |
      | CANNOT_CONFIRM,PRE_UNSAT | NONE         | vacuous         | False              |
      | PRE_UNSAT,POST_FAIL      | NONE         | refuted         | True               |
      | CANNOT_CONFIRM,EXEC_ERR  | NONE         | refuted         | True               |
      | PRE_UNSAT,EXEC_ERR       | no post      | refuted         | True               |
      | PRE_UNSAT                | no post      | vacuous         | False              |
      | POST_FAIL,CANNOT_CONFIRM | no post      | refuted         | True               |
      | CONFIRMED,POST_ERR       | no post      | refuted         | True               |

  Scenario Outline: Any public uncontracted function or typo fails closed as UNKNOWN
    Given a temporary axiom module defining public uncontracted function "<func_name>"
    When CrossHairProver verifies that module
    Then the verification result for "<func_name>" has status "unknown"
    And the verification summary is not ok

    Examples:
      | func_name                |
      | axoim_typo               |
      | check_without_contract   |
      | verify_missing_decorator |
      | helper_forgot_underscore |
      | test_uncontracted        |

  Scenario: Private helpers and imported symbols are excluded while valid axioms prove
    Given an axiom module with an imported helper, a private "_helper", and a contracted axiom
    When CrossHairProver verifies that module
    Then exactly 1 axiom result is returned
    And that axiom result has status "proved"

  Scenario Outline: Both icontract decorators and PEP-316 docstrings are verified natively
    Given a temporary module using contract style "<style>"
    When CrossHairProver verifies that module
    Then all returned axiom results have status "proved"

    Examples:
      | style     |
      | icontract |
      | pep316    |

  Scenario Outline: Multi-postcondition axioms require every postcondition to hold
    Given a multi-postcondition module with first "<first_ok>" and second "<second_ok>"
    When CrossHairProver verifies that module
    Then the single function verdict status is "<expected_status>"

    Examples:
      | first_ok | second_ok | expected_status |
      | true     | true      | proved          |
      | true     | false     | refuted         |
      | false    | true      | refuted         |
      | false    | false     | refuted         |

  Scenario Outline: Contradictory preconditions are caught fail-closed as VACUOUS
    Given a module with vacuous precondition "<precondition>"
    When CrossHairProver verifies that module
    Then the returned verdict status is "vacuous"
    And the raw crosshair CLI falsely exits 0 on that same module

    Examples:
      | precondition              |
      | x > 10 and x < 5          |
      | x > 0 and x < 0           |
      | x == 1 and x == 2         |
      | x >= 100 and x <= 99      |

  Scenario Outline: Unhandled runtime exceptions during symbolic execution are REFUTED
    Given a module that raises "<exc_kind>" for an uncovered edge input
    When CrossHairProver verifies that module
    Then the returned verdict status is "refuted"
    And a concrete counterexample is populated

    Examples:
      | exc_kind          |
      | ZeroDivisionError |
      | IndexError        |
      | ValueError        |
      | AssertionError    |

  Scenario Outline: Unprovable or timed-out constructs fail closed as UNKNOWN
    Given a module using unprovable construct "<construct>"
    When CrossHairProver verifies that module with tight timeout 0.2
    Then the returned verdict status is "unknown"
    And the raw crosshair CLI falsely exits 0 on that same module

    Examples:
      | construct |
      | sha256    |
      | crc32     |

  Scenario Outline: Polyglot fail-closed lattice reports exact verdict without masking traps or vacuity
    Given a polyglot fail-closed case "<case_id>" in language "<ext>"
    When ProverRegistry verifies that polyglot fail-closed target
    Then the primary verdict status is "<expected_status>"
    And summary ok flag matches expected "<expected_ok>"

    Examples:
      | case_id            | ext   | expected_status | expected_ok |
      | clean_c_inc        | .c    | proved          | True        |
      | trap_c_signed_ovf  | .c    | refuted         | False       |
      | trap_c_div_zero    | .c    | refuted         | False       |
      | vacuous_c          | .c    | vacuous         | False       |
      | loop_over_64_c     | .c    | unknown         | False       |
      | unsafe_rust_fn     | .rs   | unknown         | False       |
      | vacuous_rust       | .rs   | vacuous         | False       |
      | trap_go_neg_shift  | .go   | refuted         | False       |
      | vacuous_java       | .java | vacuous         | False       |
      | nan_js_fp64        | .ts   | refuted         | False       |
      | smt_proved         | .smt2 | proved          | True        |
      | smt_refuted        | .smt2 | refuted         | False       |
      | smt_vacuous        | .smt2 | vacuous         | False       |

  Scenario Outline: Malformed SMT-LIB2 or encoding hostility fails closed before proving
    Given a hostile input payload "<hostile_id>" with extension "<ext>"
    Then ProverRegistry raises a fail-closed exception matching "<err_substr>"

    Examples:
      | hostile_id            | ext   | err_substr |
      | smt_forbidden_reset   | .smt2 | Forbidden  |
      | smt_premature_exit    | .smt2 | exit       |
      | smt_unbalanced_pop    | .smt2 | pop        |
      | smt_empty_parens      | .smt2 | Empty      |
      | c_nul_byte            | .c    | NUL        |
      | java_unclosed_comment | .java | comment    |
      | py_nul_byte           | .py   | NUL        |

