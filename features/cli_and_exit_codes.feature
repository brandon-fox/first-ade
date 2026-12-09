Feature: First-ADE CLI surface, path discovery, output schema, and exit-code contract
  As an engineer integrating First-ADE into local workflows and CI gates
  I want deterministic exit codes (0 proved, 1 config/input error, 2 unproved/refuted/empty)
  So that scripts and pipelines never confuse broken inputs with failed or proved axioms

  Scenario: Help text exposes strictly the single verify command
    When I invoke the CLI with "--help"
    Then the command exits with code 0
    And the CLI output contains "verify"
    And the CLI output does not contain "guard"

  Scenario: Legacy removed guard subcommand is rejected
    When I invoke the CLI with "guard"
    Then the command exits with code 2

  Scenario: Non-existent target path exits with configuration error code 1
    When I invoke verify on missing path "does_not_exist.py"
    Then the command exits with code 1
    And the CLI output contains "Target path does not exist"

  Scenario Outline: Non-Python files are rejected with exit code 1
    Given a temporary file named "<filename>" containing "<content>"
    When I invoke verify on that temporary path
    Then the command exits with code 1
    And the CLI output contains "Expected a .py file"

    Examples:
      | filename             | content                                |
      | OrderController.java | public class OrderController {}        |
      | handler.ts           | export const ok = true;                |
      | engine.rs            | fn main() {}                           |
      | spec.md              | # Not Python                           |
      | config.yaml          | version: 1                             |
      | payload.json         | {"ok": true}                           |
      | notes.txt            | plain text                             |
      | main.go              | package main                           |

  Scenario Outline: Non-positive timeouts exit 1 while malformed CLI arguments exit 2
    Given a minimal proved axiom module
    When I invoke verify on that module with timeout "<timeout>"
    Then the command exits with code <expected_exit>

    Examples:
      | timeout | expected_exit |
      | 0       | 1             |
      | -1      | 1             |
      | -0.001  | 1             |
      | -100    | 1             |
      | notanum | 2             |

  Scenario Outline: Broken target Python modules fail with exit code 1
    Given a temporary Python file "broken_target.py" containing:
      """
      <source>
      """
    When I invoke verify on that temporary path
    Then the command exits with code 1

    Examples:
      | source                       |
      | def broken(: pass            |
      | import definitely_missing_99 |
      | raise RuntimeError("boom")   |

  Scenario Outline: Empty or private-only targets fail closed with exit code 2
    Given a target layout "<layout>" with no public axiom functions
    When I invoke verify in "<fmt>" format on that layout
    Then the command exits with code 2
    And the empty-target output matches format "<fmt>"

    Examples:
      | layout              | fmt      |
      | empty_dir           | terminal |
      | empty_dir           | json     |
      | init_only_dir       | terminal |
      | init_only_dir       | json     |
      | underscore_file     | terminal |
      | underscore_file     | json     |
      | private_funcs_only  | terminal |
      | private_funcs_only  | json     |

  Scenario: Recursive directory discovery preserves sorted file and source-line order while skipping private files
    Given a nested axiom directory containing packages, private files, and multi-function modules
    When I invoke verify in "json" format on that nested directory
    Then the command exits with code 0
    And the JSON axiom IDs appear in exact deterministic order:
      | axiom_id       |
      | axiom_alpha_1  |
      | axiom_alpha_2  |
      | axiom_beta_sub |

  Scenario: JSON and terminal output formats expose complete audit metadata on verified axioms
    When I invoke verify on "axioms/escrow_axioms.py" in "json" format
    Then the command exits with code 0
    And the JSON payload satisfies the v0.1 verdict schema with 5 proved results

  Scenario Outline: VerificationSummary.ok is fail-closed across all multi-axiom verdict combinations
    Given a VerificationSummary with statuses "<statuses>"
    Then VerificationSummary.ok evaluates to <expected_ok>

    Examples:
      | statuses                  | expected_ok |
      | EMPTY                     | False       |
      | proved                    | True        |
      | refuted                   | False       |
      | unknown                   | False       |
      | vacuous                   | False       |
      | proved,proved             | True        |
      | proved,refuted            | False       |
      | proved,unknown            | False       |
      | proved,vacuous            | False       |
      | refuted,proved            | False       |
      | unknown,proved            | False       |
      | vacuous,proved            | False       |
      | refuted,unknown           | False       |
      | refuted,vacuous           | False       |
      | unknown,vacuous           | False       |
      | proved,proved,proved      | True        |
      | proved,proved,refuted     | False       |
      | proved,proved,unknown     | False       |
      | proved,proved,vacuous     | False       |
      | proved,refuted,unknown    | False       |
      | proved,unknown,vacuous    | False       |
      | refuted,unknown,vacuous   | False       |
      | unknown,unknown,unknown   | False       |
      | vacuous,vacuous,vacuous   | False       |
      | refuted,refuted,refuted   | False       |
