Feature: Measured case study on the Vindicta dice core
  As a reader deciding whether Axiom-Driven Engineering earns its cost
  I want counts I can re-run on one real slice, with the null result named in advance
  So that I can judge the method and the tool by evidence, including evidence against them

  # Step code is optional. Definitions are in spec.md; decisions are in plan.md.
  # Gate A is the existing lint, type and test gates. Gate B is the spec scenarios.
  # Gate C is first-ade verify.

  Scenario: The measurement is defined before the slice
    Given the measurement definition is committed in this repository
    When the first commit of the slice is created in the Vindicta repository
    Then the definition commit is the earlier of the two
    And the definition names what is counted, the baseline and both null results

  Scenario: A baseline exists
    Given the Vindicta repository at the baseline commit
    When its existing gates run
    Then they pass
    And the results are recorded with the commit they ran on

  Scenario: The control is clean
    Given the reference implementation on the slice branch
    When gates A, B and C run against it
    Then all three accept it
    And no baseline test file differs from the baseline commit

  Scenario: Every defective change gets one row
    Given the three filed defects and the mutant list written before any gate ran
    When the run finishes
    Then the ledger has one row per change with a verdict from each gate
    And no mutant was hand-picked or dropped

  Scenario: The budget rule is applied from the count alone
    Given more than 1,000 mutants
    When the run samples them
    Then it takes every k-th mutant in enumeration order with k fixed from the count
    And the write-up states k

  Scenario: Every attempted axiom is recorded
    Given the seven invariants named in the definition
    When each is attempted as an axiom against the reference
    Then its verdict is recorded whether or not it is proved
    And only proved axioms are enforced in CI

  Scenario: A null result is published
    Given gates B and C reject nothing beyond what gate A rejects
    When the write-up is published
    Then its first status line says the method made no difference on this slice

  Scenario: The tool's null result is published
    Given gate C rejects nothing beyond gates A and B, or fewer than half of the axioms are proved
    When the write-up is published
    Then it says kill criterion K2 of spec 010 is met

  Scenario: A void run counts nothing
    Given the control is rejected, a baseline test changed or the corpus rule changed after a result
    When the write-up is published
    Then it reports the run as void and gives no counts

  Scenario: A reader re-runs the evidence
    Given a clean clone of the Vindicta repository at the recorded commit
    When the reader runs the one documented command
    Then every verdict in the regenerated ledger matches the published ledger
