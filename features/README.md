# Executable Gherkin Feature Suites (793 Cases Across 13 Suites)

Every `.feature` file in this directory is executed by [`pytest-bdd`](https://pytest-bdd.readthedocs.io/) via [`tests/bdd/`](../tests/bdd/). Zero unimplemented spec files.

| Feature | Cases | Focus | Step Suite |
| :--- | :--- | :--- | :--- |
| [cli_and_exit_codes.feature](cli_and_exit_codes.feature) | 73 | Single `verify` command, exit codes (`0`/`1`/`2`), `--platform`/`--profile`/`--rlimit`/`--native-check`, mixed discovery, JSON schema lock | [`test_cli_and_exit_codes.py`](../tests/bdd/test_cli_and_exit_codes.py) |
| [prover_fail_closed_semantics.feature](prover_fail_closed_semantics.feature) | 64 | `_classify_messages` precedence, typos, vacuity, traps, encoding hostility, SMT-LIB2 forbidden command rejection | [`test_prover_fail_closed_semantics.py`](../tests/bdd/test_prover_fail_closed_semantics.py) |
| [escrow_ledger_axioms.feature](escrow_ledger_axioms.feature) | 58 | Complete 4x5 escrow transition matrix, deposit/transfer/hold bounds, Z3 proofs & refutations | [`test_escrow_ledger_axioms.py`](../tests/bdd/test_escrow_ledger_axioms.py) |
| [fastapi_real_world_axioms.feature](fastapi_real_world_axioms.feature) | 51 | FastAPI pure decision cores (rate limiter, RBAC, checkout, pagination, I/O `UNKNOWN` limit) | [`test_fastapi_real_world_axioms.py`](../tests/bdd/test_fastapi_real_world_axioms.py) |
| [springboot_enterprise_axioms.feature](springboot_enterprise_axioms.feature) | 86 | Spring StateMachine 6x5 order saga, Resilience4j backoff/circuit breaker, stock reservation, Java JVM `ProverRegistry` proofs | [`test_springboot_enterprise_axioms.py`](../tests/bdd/test_springboot_enterprise_axioms.py) |
| [real_world_applications_net_gain.feature](real_world_applications_net_gain.feature) | 78 | Zero-dust fee settlement, d6 probability monotonicity, 2^4 agent sandbox, clinical dosing, cross-language example proofs | [`test_real_world_applications_net_gain.py`](../tests/bdd/test_real_world_applications_net_gain.py) |
| [multilang_java_jvm_axioms.feature](multilang_java_jvm_axioms.feature) | 52 | JVM 32/64-bit two's complement, `Math.*Exact`, `Math.abs(MIN_VALUE)`, JLS shift masking, clearing & sagas | [`test_multilang_java_jvm_axioms.py`](../tests/bdd/test_multilang_java_jvm_axioms.py) |
| [multilang_typescript_node_axioms.feature](multilang_typescript_node_axioms.feature) | 52 | IEEE-754 `fp64`/`fp32` (`NaN`, `-0.0`, `Infinity`), `SafeInt`, `ToInt32` bitwise, `BigInt`, untyped `.js` `@param` | [`test_multilang_typescript_node_axioms.py`](../tests/bdd/test_multilang_typescript_node_axioms.py) |
| [multilang_go_cloud_native_axioms.feature](multilang_go_cloud_native_axioms.feature) | 50 | Go lease TTL wraparound, negative-shift panics, `INT_MIN / -1` Go wrap, Raft quorum/term, ring buffers, Go `int` width | [`test_multilang_go_cloud_native_axioms.py`](../tests/bdd/test_multilang_go_cloud_native_axioms.py) |
| [multilang_rust_systems_axioms.feature](multilang_rust_systems_axioms.feature) | 50 | Rust `--profile debug` panic vs `release` wrap, DMA bounds, `checked_*`/`saturating_*`, `Option<T>`, `usize`, `unsafe` fail-closed | [`test_multilang_rust_systems_axioms.py`](../tests/bdd/test_multilang_rust_systems_axioms.py) |
| [multilang_c_cpp_embedded_axioms.feature](multilang_c_cpp_embedded_axioms.feature) | 50 | C/C++ `strict_ub` vs `wrapv`, TLV unsigned underflow, Q16.16 saturation, `static_cast` vs `reinterpret_cast`, `sizeof`, `char` signedness | [`test_multilang_c_cpp_embedded_axioms.py`](../tests/bdd/test_multilang_c_cpp_embedded_axioms.py) |
| [multiplatform_proof_matrix.feature](multiplatform_proof_matrix.feature) | 71 | 10-platform ABI/runtime divergence matrix (`linux-x86_64`, `linux-arm64`, `macos-arm64`, `windows-x86_64`, `wasm32`, `embedded-arm32`, `s390x`/`s390x-be`, `mips-be`, `jvm`, `node-v8`) | [`test_multiplatform_proof_matrix.py`](../tests/bdd/test_multiplatform_proof_matrix.py) |
| [adversarial_edge_cases_and_boundaries.feature](adversarial_edge_cases_and_boundaries.feature) | 58 | Vacuity across all backends, `<=64` vs `>64` loop unroll bound, recursion, NUL/UTF-8/BOM hostiles, SMT-LIB2 injection, div/mod sign parity | [`test_adversarial_edge_cases_and_boundaries.py`](../tests/bdd/test_adversarial_edge_cases_and_boundaries.py) |

## Running the Showcase & BDD Suites

```bash
# Prove all protected escrow axioms (Python + CrossHair/Z3)
uv run first-ade verify axioms/

# Verify real-world multi-language & cross-platform examples (with native compiler checks)
uv run first-ade verify examples/platforms/ --platform all --native-check

# Execute all 793 Gherkin scenarios and Examples matrices
uv run pytest tests/bdd/ -q
```

Honest boundaries: unsupported extensions, syntax errors, and missing native compilers under `--native-check` exit `1`; empty/contractless files fail closed as `EMPTY` (`exit 2`); unsupported constructs, unrolled loop overflow (`> 64`), recursion, and solver timeouts/unknowns fail closed as `UNKNOWN` (`exit 2`).
