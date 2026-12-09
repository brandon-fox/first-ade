Feature: FastAPI service decision-core axioms (Functional Core / Imperative Shell)
  As a backend engineer building FastAPI services
  I want pure decision cores (rate limiting, RBAC, checkout pricing, pagination) mathematically proved
  So that precedence bugs, negative discounts, and burst overflows are caught before endpoints run

  Scenario Outline: Token-bucket rate limiter enforces capacity bounds and exact consumption
    When FastAPI rate limiter checks tokens <tokens>, capacity <cap>, refill <refill>, cost <cost>
    Then rate-limit decision allowed is <allowed> with remaining <remaining>
    And rate-limit invariants 0 <= remaining <= capacity hold

    Examples:
      | tokens | cap | refill | cost | allowed | remaining |
      | 10     | 10  | 5      | 1    | True    | 9         |
      | 10     | 10  | 100    | 10   | True    | 0         |
      | 10     | 10  | 0      | 11   | False   | 10        |
      | 0      | 10  | 5      | 5    | True    | 0         |
      | 0      | 10  | 5      | 6    | False   | 5         |
      | 0      | 10  | 0      | 1    | False   | 0         |
      | 3      | 10  | 2      | 0    | False   | 5         |
      | 3      | 10  | 2      | -3   | False   | 5         |
      | 5      | 10  | -1     | 1    | False   | 0         |
      | -1     | 10  | 5      | 1    | False   | 0         |
      | 11     | 10  | 0      | 1    | False   | 0         |
      | 5      | 0   | 5      | 1    | False   | 0         |

  Scenario Outline: Multi-tenant RBAC strictly isolates tenants and always blocks suspended users
    When FastAPI RBAC evaluates user_tenant <ut>, resource_tenant <rt>, role <role>, action <act>, suspended <susp>, superadmin <admin>
    Then RBAC access allowed is <expected>

    Examples:
      | ut | rt | role | act | susp  | admin | expected |
      | 1  | 1  | 5    | 3   | False | False | True     |
      | 1  | 1  | 3    | 3   | False | False | True     |
      | 1  | 1  | 2    | 3   | False | False | False    |
      | 1  | 2  | 9    | 1   | False | False | False    |
      | 1  | 2  | 0    | 9   | False | True  | True     |
      | 1  | 1  | 5    | 3   | True  | False | False    |
      | 1  | 1  | 9    | 1   | True  | True  | False    |
      | 1  | 2  | 9    | 1   | True  | True  | False    |
      | 0  | 1  | 5    | 1   | False | False | False    |
      | 1  | 0  | 5    | 1   | False | False | False    |
      | 1  | 1  | -1   | 0   | False | False | False    |
      | 1  | 1  | 5    | -1  | False | False | False    |

  Scenario Outline: Checkout discount and tax core never yields negative payable amounts
    When FastAPI checkout computes subtotal <sub_c>, pct <pct>, flat <flat>, tax_bps <bps>
    Then checkout ok is <ok> with payable <payable> and tax <tax>

    Examples:
      | sub_c | pct | flat  | bps  | ok    | payable | tax |
      | 10000 | 0   | 0     | 0    | True  | 10000   | 0   |
      | 10000 | 20  | 500   | 1000 | True  | 8250    | 750 |
      | 10000 | 100 | 0     | 1000 | True  | 0       | 0   |
      | 10000 | 0   | 25000 | 1000 | True  | 0       | 0   |
      | 0     | 50  | 100   | 1000 | True  | 0       | 0   |
      | 99    | 33  | 0     | 825  | True  | 72      | 5   |
      | -1    | 0   | 0     | 0    | False | 0       | 0   |
      | 1000  | -1  | 0     | 0    | False | 0       | 0   |
      | 1000  | 101 | 0     | 0    | False | 0       | 0   |
      | 1000  | 0   | -5    | 0    | False | 0       | 0   |
      | 1000  | 0   | 0     | -1   | False | 0       | 0   |
      | 1000  | 0   | 0     | 5001 | False | 0       | 0   |

  Scenario Outline: Pagination slice bounds enforce effective limits and end-of-list safety
    When FastAPI pagination computes total <total>, offset <offset>, limit <limit>, max_limit <max_lim>
    Then pagination ok is <ok>, start <start>, count <count>, and has_more <more>

    Examples:
      | total | offset | limit | max_lim | ok    | start | count | more  |
      | 100   | 0      | 20    | 50      | True  | 0     | 20    | True  |
      | 100   | 80     | 30    | 50      | True  | 80    | 20    | False |
      | 100   | 100    | 20    | 50      | True  | 100   | 0     | False |
      | 100   | 150    | 20    | 50      | True  | 150   | 0     | False |
      | 100   | 0      | 500   | 50      | True  | 0     | 50    | True  |
      | 0     | 0      | 10    | 50      | True  | 0     | 0     | False |
      | -1    | 0      | 10    | 50      | False | 0     | 0     | False |
      | 10    | -1     | 10    | 50      | False | 0     | 0     | False |
      | 10    | 0      | 0     | 50      | False | 0     | 0     | False |
      | 10    | 0      | 10    | 0       | False | 0     | 0     | False |

  Scenario: All clean FastAPI decision-core axioms are proved by Z3
    When CrossHairProver verifies "tests/bdd/axiom_suites/fastapi_axioms.py"
    Then all 4 FastAPI axioms report "proved"

  Scenario Outline: Realistic FastAPI precedence and clamping bugs are caught by Z3
    Given a FastAPI module with injected bug "<bug_kind>"
    When CrossHairProver verifies that buggy FastAPI module
    Then Z3 refutes the FastAPI axiom with a counterexample

    Examples:
      | bug_kind                |
      | superadmin_bypasses_ban |
      | unclamped_flat_discount |
      | burst_refill_overflow   |

  Scenario: Honest anti-pattern — FastAPI endpoint logic mixed with un-mocked I/O fails closed as UNKNOWN
    Given a FastAPI endpoint handler axiom that reads directly from disk without a pure core
    When CrossHairProver verifies that I/O-coupled handler
    Then the verdict is fail-closed "unknown" rather than false green
