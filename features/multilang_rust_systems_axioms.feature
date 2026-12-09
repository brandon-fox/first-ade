Feature: Multi-language Rust systems formal verification axioms (debug vs release, Option<T>, checked/saturating, unsafe)
  As a Rust systems engineer writing embedded firmware, packet parsers, and zero-copy DMA guards
  I want Z3 proofs modeling debug panic vs release wrapping, checked/saturating arithmetic, Option<T>, and unsafe fail-closed
  So that integer overflow panics, release DMA wraparound bugs, and INT_MIN/-1 traps cannot ship

  Scenario Outline: Rust debug panic vs release wrap profiles diverge honestly and catch INT_MIN/-1
    Given a Rust systems axiom case "<case_id>"
    When ProverRegistry verifies that Rust case on "<platform>" with profile "<profile>"
    Then the Rust verdict is "<expected_status>" with counterexample "<has_cex>"

    Examples:
      | case_id                   | platform     | profile | expected_status | has_cex |
      | wrapping_tick_unchecked   | linux-x86_64 | debug   | refuted         | True    |
      | wrapping_tick_unchecked   | linux-x86_64 | release | proved          | False   |
      | dma_unchecked_u64_spec    | linux-x86_64 | debug   | refuted         | True    |
      | dma_unchecked_u64_spec    | linux-x86_64 | release | refuted         | True    |
      | dma_safe_widened_u64      | linux-x86_64 | debug   | proved          | False   |
      | dma_safe_widened_u64      | linux-x86_64 | release | proved          | False   |
      | nonce_safe_guarded        | linux-x86_64 | debug   | proved          | False   |
      | nonce_wrap_buggy          | linux-x86_64 | debug   | refuted         | True    |
      | nonce_wrap_buggy          | linux-x86_64 | release | refuted         | True    |
      | div_min_neg1_panics       | linux-x86_64 | debug   | refuted         | True    |
      | div_min_neg1_panics       | linux-x86_64 | release | refuted         | True    |
      | rem_min_neg1_panics       | linux-x86_64 | debug   | refuted         | True    |
      | rem_min_neg1_panics       | linux-x86_64 | release | refuted         | True    |
      | div_zero_panics           | linux-x86_64 | release | refuted         | True    |
      | sub_underflow_u32         | linux-x86_64 | debug   | refuted         | True    |
      | mul_overflow_i32          | linux-x86_64 | debug   | refuted         | True    |
      | checked_add_unwrap_or_max | linux-x86_64 | debug   | proved          | False   |
      | checked_sub_unwrap_or_0   | linux-x86_64 | debug   | proved          | False   |
      | saturating_add_nonneg     | linux-x86_64 | debug   | proved          | False   |
      | saturating_sub_floor_0    | linux-x86_64 | debug   | proved          | False   |
      | wrapping_add_identity     | linux-x86_64 | debug   | proved          | False   |
      | wrapping_sub_underflow_id | linux-x86_64 | debug   | proved          | False   |

  Scenario Outline: Rust Option<T>, tail expressions, usize width, endian swaps, and unsafe fail-closed
    Given a Rust systems axiom case "<case_id>"
    When ProverRegistry verifies that Rust case on "<platform>" with profile "<profile>"
    Then the Rust verdict is "<expected_status>" with counterexample "<has_cex>"

    Examples:
      | case_id                      | platform     | profile | expected_status | has_cex |
      | option_unwrap_or_default     | linux-x86_64 | debug   | proved          | False   |
      | option_is_some_post          | linux-x86_64 | debug   | proved          | False   |
      | option_is_none_post          | linux-x86_64 | debug   | proved          | False   |
      | option_unguarded_unwrap_unk  | linux-x86_64 | debug   | refuted         | True    |
      | unsafe_fn_fail_closed        | linux-x86_64 | debug   | unknown         | False   |
      | unsafe_block_fail_closed     | linux-x86_64 | debug   | unknown         | False   |
      | rust_inline_if_else_expr     | linux-x86_64 | debug   | proved          | False   |
      | rust_fsm_terminal_locked     | linux-x86_64 | debug   | proved          | False   |
      | rust_usize_index_64bit_prv   | linux-x86_64 | release | proved          | False   |
      | rust_usize_index_wasm32_ref  | wasm32       | release | refuted         | True    |
      | rust_usize_index_wasm32_dbg  | wasm32       | debug   | refuted         | True    |
      | rust_ne_bytes_le_proved      | linux-x86_64 | debug   | proved          | False   |
      | rust_ne_bytes_s390x_refuted  | s390x        | debug   | refuted         | True    |
      | rust_be_bytes_portable_le    | linux-x86_64 | debug   | proved          | False   |
      | rust_be_bytes_portable_be    | s390x        | debug   | proved          | False   |
      | rust_le_bytes_portable_be    | mips-be      | debug   | proved          | False   |
      | rust_shift_overflow_panics   | linux-x86_64 | debug   | refuted         | True    |
      | rust_shift_guarded_proved    | linux-x86_64 | debug   | proved          | False   |
      | rust_doc_comment_axiom       | linux-x86_64 | debug   | proved          | False   |
      | rust_mut_rebind_and_loop     | linux-x86_64 | debug   | proved          | False   |
      | rust_loop_65_unknown         | linux-x86_64 | debug   | unknown         | False   |
      | rust_vacuous_contradiction   | linux-x86_64 | debug   | vacuous         | False   |
      | rust_trailing_comma_params   | linux-x86_64 | debug   | proved          | False   |
      | rust_i128_wide_arith_proved  | linux-x86_64 | debug   | proved          | False   |
      | rust_bool_implication_proved | linux-x86_64 | debug   | proved          | False   |
      | rust_float64_isfinite_clamp  | linux-x86_64 | debug   | proved          | False   |
      | rust_float64_nan_refuted     | linux-x86_64 | debug   | refuted         | True    |
      | rust_trunc_div_neg_pos       | linux-x86_64 | debug   | proved          | False   |
