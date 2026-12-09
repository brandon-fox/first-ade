Feature: Multi-language Go cloud-native formal verification axioms (wraparound, shifts, consensus, quotas)
  As a cloud infrastructure engineer building Raft consensus, lease managers, and rate limiters in Go
  I want Z3 proofs modeling two's-complement wrap, negative-shift panics, div/rem truncation, and Go int widths
  So that lease deadline overflow, quorum split-brain, and shift panics are proved or refuted across all inputs

  Scenario Outline: Go integer semantics, wraparound, panics, and cloud-native invariants
    Given a Go cloud-native axiom case "<case_id>"
    When ProverRegistry verifies that Go case on "<platform>"
    Then the Go verdict is "<expected_status>" with counterexample "<has_cex>"

    Examples:
      | case_id                      | platform     | expected_status | has_cex |
      | lease_deadline_guarded_prv   | linux-x86_64 | proved          | False   |
      | lease_deadline_unguarded_ref | linux-x86_64 | refuted         | True    |
      | raft_quorum_odd_even_proved  | linux-x86_64 | proved          | False   |
      | raft_quorum_off_by_one_ref   | linux-x86_64 | refuted         | True    |
      | raft_advance_term_proved     | linux-x86_64 | proved          | False   |
      | raft_advance_term_buggy_ref  | linux-x86_64 | refuted         | True    |
      | ring_next_slot_proved        | linux-x86_64 | proved          | False   |
      | ring_next_slot_buggy_ref     | linux-x86_64 | refuted         | True    |
      | neg_shift_left_panics        | linux-x86_64 | refuted         | True    |
      | neg_shift_right_panics       | linux-x86_64 | refuted         | True    |
      | guarded_nonneg_shift_proved  | linux-x86_64 | proved          | False   |
      | oversize_shift_zeroes_clean  | linux-x86_64 | proved          | False   |
      | div_zero_panics              | linux-x86_64 | refuted         | True    |
      | min_int32_div_neg1_go_wraps  | linux-x86_64 | proved          | False   |
      | min_int32_rem_neg1_go_zero   | linux-x86_64 | proved          | False   |
      | trunc_div_neg_pos_go         | linux-x86_64 | proved          | False   |
      | trunc_rem_neg_pos_go         | linux-x86_64 | proved          | False   |
      | grouped_params_int64_proved  | linux-x86_64 | proved          | False   |
      | short_decl_assign_proved     | linux-x86_64 | proved          | False   |
      | go_int_64bit_linux_proved    | linux-x86_64 | proved          | False   |
      | go_int_32bit_wasm32_refuted  | wasm32       | refuted         | True    |
      | go_int64_portable_wasm32_prv | wasm32       | proved          | False   |
      | go_uint32_underflow_refuted  | linux-x86_64 | refuted         | True    |
      | go_uint32_underflow_guarded  | linux-x86_64 | proved          | False   |

  Scenario Outline: Go bitmasks, byte/rune widths, loops, vacuity, and retry backoff axioms
    Given a Go cloud-native axiom case "<case_id>"
    When ProverRegistry verifies that Go case on "<platform>"
    Then the Go verdict is "<expected_status>" with counterexample "<has_cex>"

    Examples:
      | case_id                      | platform     | expected_status | has_cex |
      | go_byte_unsigned_8bit        | linux-x86_64 | proved          | False   |
      | go_rune_signed_32bit         | linux-x86_64 | proved          | False   |
      | go_token_bucket_cap_proved   | linux-x86_64 | proved          | False   |
      | go_token_bucket_leak_ref     | linux-x86_64 | refuted         | True    |
      | go_backoff_shift_safe_prv    | linux-x86_64 | proved          | False   |
      | go_backoff_shift_overflow    | linux-x86_64 | refuted         | True    |
      | go_bounded_loop_8_proved     | linux-x86_64 | proved          | False   |
      | go_bounded_loop_65_unknown   | linux-x86_64 | unknown         | False   |
      | go_vacuous_contradiction     | linux-x86_64 | vacuous         | False   |
      | go_bool_idempotence_proved   | linux-x86_64 | proved          | False   |
      | go_explicit_widening_cast    | linux-x86_64 | proved          | False   |
      | go_mask_low_nibble           | linux-x86_64 | proved          | False   |
      | go_float64_finite_clamp      | linux-x86_64 | proved          | False   |
      | go_float64_nan_unguarded     | linux-x86_64 | refuted         | True    |
      | go_div_rem_euclid_identity   | linux-x86_64 | proved          | False   |
      | go_string_eq_proved          | linux-x86_64 | proved          | False   |
      | go_abs_min_int64_wraps       | linux-x86_64 | refuted         | True    |
      | go_clamp_window_bounded      | linux-x86_64 | proved          | False   |
      | go_quota_transfer_conserved  | linux-x86_64 | proved          | False   |
      | go_quota_transfer_overdraft  | linux-x86_64 | refuted         | True    |
      | go_saturating_counter_uint64 | linux-x86_64 | proved          | False   |
      | go_monotonic_epoch_proved    | linux-x86_64 | proved          | False   |
      | go_unsigned_shr_logical      | linux-x86_64 | proved          | False   |
      | go_signed_shr_arithmetic     | linux-x86_64 | proved          | False   |
      | go_multi_clause_requires     | linux-x86_64 | proved          | False   |
      | go_else_if_tier_routing      | linux-x86_64 | proved          | False   |
