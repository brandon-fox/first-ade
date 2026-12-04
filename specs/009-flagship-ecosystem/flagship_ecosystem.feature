Feature: First-ADE flagship: one kernel, one contract
  As a reader with five minutes and no context
  I want one command that shows a deterministic gate refusing a bad change
  So that I can judge the method by running it, then take any single piece away with me

  # Step code is optional until v1.0. Requirement ids refer to spec.md.

  Scenario: FR-001 - the five-minute reader gets a verdict
    Given a clean clone of the kernel repository
    When the reader runs the documented check command
    Then the command exits 0
    And a SARIF 2.1.0 file and a receipt are written
    And no model call was made

  Scenario: FR-001 - a missing analyzer fails closed
    Given an axioms file that enables a guard whose analyzer is not installed
    When the check runs
    Then the command exits 2

  Scenario: FR-007 - an agent cannot edit its own guardrails
    Given the agent hook is installed
    When an agent-mode change touches a protected path
    Then the hook exits 2
    And the output names the violated axiom
    And the scripted demo finishes within 90 seconds

  Scenario Outline: FR-003 - each adapter stands alone
    Given a repository with only the kernel installed
    When the <adapter> is added with its one documented line
    Then the kernel check runs through it
    And no other adapter is required

    Examples:
      | adapter             |
      | agent hook          |
      | CI Action           |
      | pre-commit hook     |
      | repository template |

  Scenario: FR-002 - pieces connect only through the contract
    Given any adapter or application in the ecosystem
    Then it invokes the CLI or reads and writes the axioms file, SARIF and receipt
    And it imports nothing from the kernel package

  Scenario: FR-004 - one vocabulary
    Given the README, the repository description, the docs and the axioms file
    Then method axioms are named with Σ, org repository axioms with A and repository invariants with AX
    And every stated count matches its source file

  Scenario: FR-005 - the spec cannot be deleted
    When a change removes "specs/", "docs/decisions/" or a feature file
    Then the check exits 2

  Scenario: FR-006 - the flagship passes its own org's axioms
    Given the kernel repository
    When the org axiom validator runs against it
    Then axioms A1 to A9 pass

  Scenario: FR-008 - applications depend on the kernel, never the reverse
    Given first-ade and the Vindicta dice core
    Then each declares its invariants in its own axioms file
    And each runs the kernel through the contract only
    And the kernel installs, tests and runs with no application present

  Scenario: FR-009 - the evidence can be re-run
    Given the published ledger
    When a reader re-runs the recorded commands with the recorded seeds
    Then the gated and ungated outcomes match the ledger
    And the write-up states that one slice is a case study

  Scenario: FR-010 - the freeze holds until the evidence exists
    Given the kernel has landed and the ledger is not yet published
    When a change alters the kernel's domain or ports without a new ADR
    Then the check exits 2
