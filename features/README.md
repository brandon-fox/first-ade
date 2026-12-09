# Executable Gherkin Feature Suites

Every `.feature` file in this directory is executed by [`pytest-bdd`](https://pytest-bdd.readthedocs.io/) via [`tests/bdd/`](../tests/bdd/). Zero unimplemented spec files.

| Feature | Cases | Focus | Step Suite |
| :--- | :--- | :--- | :--- |
| [cli_and_exit_codes.feature](cli_and_exit_codes.feature) | 54 | Single `verify` command, exit codes (`0`/`1`/`2`), file discovery, JSON schema, verdict lattice | [`test_cli_and_exit_codes.py`](../tests/bdd/test_cli_and_exit_codes.py) |
| [prover_fail_closed_semantics.feature](prover_fail_closed_semantics.feature) | 44 | Exhaustive `_classify_messages` precedence, typos, vacuity, runtime exceptions, timeouts | [`test_prover_fail_closed_semantics.py`](../tests/bdd/test_prover_fail_closed_semantics.py) |
| [escrow_ledger_axioms.feature](escrow_ledger_axioms.feature) | 58 | Complete 4x5 escrow transition matrix, deposit/transfer/hold bounds, Z3 proofs & refutations | [`test_escrow_ledger_axioms.py`](../tests/bdd/test_escrow_ledger_axioms.py) |
| [fastapi_real_world_axioms.feature](fastapi_real_world_axioms.feature) | 51 | FastAPI pure decision cores (rate limiter, RBAC, checkout, pagination, I/O `UNKNOWN` limit) | [`test_fastapi_real_world_axioms.py`](../tests/bdd/test_fastapi_real_world_axioms.py) |
| [springboot_enterprise_axioms.feature](springboot_enterprise_axioms.feature) | 69 | Spring StateMachine 6x5 order saga, Resilience4j backoff/circuit breaker, stock reservation, `.java` `exit 1` | [`test_springboot_enterprise_axioms.py`](../tests/bdd/test_springboot_enterprise_axioms.py) |
| [real_world_applications_net_gain.feature](real_world_applications_net_gain.feature) | 59 | Zero-dust fee settlement, d6 probability monotonicity, 2^4 agent sandbox, clinical dosing & idempotency | [`test_real_world_applications_net_gain.py`](../tests/bdd/test_real_world_applications_net_gain.py) |

## Functional Core / Imperative Shell Pattern

Real FastAPI routers, Spring Boot controllers, and I/O services extract pure business rules into small, typed modules (see [`tests/bdd/domains/`](../tests/bdd/domains/)), prove invariants across all inputs via [`tests/bdd/axiom_suites/`](../tests/bdd/axiom_suites/), and run:

```bash
# Prove all real-world showcase axioms directly with Z3
uv run first-ade verify tests/bdd/axiom_suites/

# Execute every Gherkin scenario and Examples table
uv run pytest tests/bdd/
```

Honest boundaries: passing `.java` files exits `1` (`Expected a .py file`), and mixing un-mocked I/O or cryptographic hashing into an axiom fails closed as `UNKNOWN` (`exit 2`).
