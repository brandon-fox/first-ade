Feature: Adversarial edge cases, solver boundaries, hostiles, and cross-language sign parity
  As a verification architect hardening First-ADE against adversarial agents and corner-case inputs
  I want exhaustive proof-boundary checks across loop bounds, recursion, encodings, vacuity, div/mod signs, and SMT-LIB2 security
  So that every backend fails closed deterministically under malformed, unprovable, or contradictory inputs

  Scenario Outline: Vacuity and loop-unroll bound 64 vs 65 hold uniformly across every imperative backend
    Given an adversarial boundary case "<case_id>" in extension "<ext>"
    When ProverRegistry verifies that adversarial case on "<platform>"
    Then the adversarial verdict is "<expected_status>"

    Examples:
      | case_id                | ext   | platform     | expected_status |
      | vacuous_java           | .java | jvm          | vacuous         |
      | vacuous_ts             | .ts   | node-v8      | vacuous         |
      | vacuous_js             | .js   | node-v8      | vacuous         |
      | vacuous_go             | .go   | linux-x86_64 | vacuous         |
      | vacuous_rust           | .rs   | linux-x86_64 | vacuous         |
      | vacuous_c              | .c    | linux-x86_64 | vacuous         |
      | vacuous_cpp            | .cpp  | linux-x86_64 | vacuous         |
      | vacuous_py_polyglot    | .py   | linux-x86_64 | vacuous         |
      | vacuous_smt2           | .smt2 | linux-x86_64 | vacuous         |
      | loop_exact_64_c_proved | .c    | linux-x86_64 | proved          |
      | loop_over_65_c_unknown | .c    | linux-x86_64 | unknown         |
      | loop_exact_64_rs_prv   | .rs   | linux-x86_64 | proved          |
      | loop_over_65_rs_unk    | .rs   | linux-x86_64 | unknown         |
      | loop_exact_64_go_prv   | .go   | linux-x86_64 | proved          |
      | loop_over_65_go_unk    | .go   | linux-x86_64 | unknown         |
      | loop_exact_64_ts_prv   | .ts   | node-v8      | proved          |
      | loop_over_65_ts_unk    | .ts   | node-v8      | unknown         |
      | recursion_c_unknown    | .c    | linux-x86_64 | unknown         |
      | recursion_rust_unknown | .rs   | linux-x86_64 | unknown         |
      | while_loop_java_unk    | .java | jvm          | unknown         |
      | early_unreachable_vac  | .c    | linux-x86_64 | vacuous         |

  Scenario Outline: Cross-language division and remainder signs match exact Python floor vs C/Java/Go/Rust/JS trunc semantics
    Given an adversarial boundary case "<case_id>" in extension "<ext>"
    When ProverRegistry verifies that adversarial case on "<platform>"
    Then the adversarial verdict is "<expected_status>"

    Examples:
      | case_id               | ext  | platform     | expected_status |
      | py_floor_div_7_neg2   | .py  | linux-x86_64 | proved          |
      | py_floor_mod_neg7_2   | .py  | linux-x86_64 | proved          |
      | c_trunc_div_7_neg2    | .c   | linux-x86_64 | proved          |
      | c_trunc_mod_neg7_2    | .c   | linux-x86_64 | proved          |
      | java_trunc_div_7_neg2 | .jv  | jvm          | proved          |
      | java_trunc_mod_neg7_2 | .jv  | jvm          | proved          |
      | go_trunc_div_7_neg2   | .go  | linux-x86_64 | proved          |
      | go_trunc_mod_neg7_2   | .go  | linux-x86_64 | proved          |
      | rust_trunc_div_7_neg2 | .rs  | linux-x86_64 | proved          |
      | rust_trunc_mod_neg7_2 | .rs  | linux-x86_64 | proved          |
      | ts_bigint_trunc_7_n2  | .ts  | node-v8      | proved          |
      | ts_bigint_rem_n7_2    | .ts  | node-v8      | proved          |
      | c_bucket_nonneg_fix   | .c   | linux-x86_64 | proved          |
      | c_bucket_naive_bug    | .c   | linux-x86_64 | refuted         |
      | bom_crlf_unicode_c    | .c   | linux-x86_64 | proved          |
      | bom_crlf_unicode_java | .jv  | jvm          | proved          |
      | zero_axiom_c_empty    | .c   | linux-x86_64 | EMPTY           |
      | zero_axiom_rust_empty | .rs  | linux-x86_64 | EMPTY           |
      | zero_axiom_go_empty   | .go  | linux-x86_64 | EMPTY           |
      | zero_axiom_ts_empty   | .ts  | node-v8      | EMPTY           |
      | zero_axiom_smt2_empty | .smt2 | linux-x86_64 | EMPTY          |

  Scenario Outline: Adversarial encodings, hostile SMT-LIB2 commands, missing compilers, and rlimit fail closed
    Given a hostile adversarial payload "<hostile_id>"
    When ProverRegistry runs against that hostile adversarial payload
    Then the hostile payload fails closed with "<expected_kind>" and message "<err_hint>"

    Examples:
      | hostile_id               | expected_kind | err_hint    |
      | nul_byte_c               | ValueError    | NUL         |
      | invalid_utf8_rust        | ValueError    | UTF-8       |
      | invalid_utf8_smt2        | ValueError    | UTF-8       |
      | unterminated_block_go    | ValueError    | Unterminated |
      | smt_cmd_reset            | ValueError    | Forbidden   |
      | smt_cmd_reset_assertions | ValueError    | Forbidden   |
      | smt_cmd_after_exit       | ValueError    | exit        |
      | smt_premature_exit       | ValueError    | exit        |
      | smt_unknown_logic        | ValueError    | logic        |
      | smt_unbalanced_paren     | ValueError    | Unclosed     |
      | smt_duplicate_axiom_name | ValueError    | Duplicate    |
      | missing_path             | FileNotFound  | does not    |
      | broken_symlink           | FileNotFound  | does not    |
      | native_check_empty_path  | NativeError   | PATH        |
      | bogus_rlimit_zero        | ValueError    | rlimit      |

  Scenario: Multi-axiom file containing all 4 outcomes never short-circuits and preserves deterministic ID order
    When ProverRegistry verifies a multi-verdict mixed file containing proved, refuted, vacuous, and unknown axioms
    Then all 4 verdicts are returned in exact source declaration order with summary ok equal to False
