Feature: Multi-language Java JVM formal verification axioms (32/64-bit, overflow, shifts, Spring Boot patterns)
  As a JVM engineer verifying financial, resilience, and concurrency primitives
  I want Z3 proofs tailored to JLS two's-complement, Math.*Exact traps, JLS shift masking, and UTF-16 semantics
  So that silent overflow, Math.abs(MIN_VALUE), and shift-mask bugs are proved or refuted across all inputs

  Scenario Outline: Java arithmetic, exact math traps, and two's-complement corner cases
    Given a Java JVM axiom case "<case_id>"
    When ProverRegistry verifies that Java JVM case on "jvm"
    Then the Java JVM verdict is "<expected_status>" with counterexample "<has_cex>"

    Examples:
      | case_id                      | expected_status | has_cex |
      | int_inc_bounded_proved       | proved          | False   |
      | int_inc_unbounded_wraps      | refuted         | True    |
      | int_mul_overflow_refuted     | refuted         | True    |
      | int_widened_to_long_proved   | proved          | False   |
      | long_add_bounded_proved      | proved          | False   |
      | long_add_max_value_wraps     | refuted         | True    |
      | math_add_exact_unbounded_ref | refuted         | True    |
      | math_add_exact_guarded_prv   | proved          | False   |
      | math_sub_exact_min_ref       | refuted         | True    |
      | math_sub_exact_guarded_prv   | proved          | False   |
      | math_mul_exact_unguarded_ref | refuted         | True    |
      | math_mul_exact_guarded_prv   | proved          | False   |
      | math_abs_int_min_refuted     | refuted         | True    |
      | math_abs_int_non_min_proved  | proved          | False   |
      | math_abs_long_min_refuted    | refuted         | True    |
      | math_abs_widened_long_proved | proved          | False   |
      | int_negate_min_value_wraps   | refuted         | True    |
      | div_truncates_neg_pos        | proved          | False   |
      | div_truncates_pos_neg        | proved          | False   |
      | rem_keeps_dividend_sign      | proved          | False   |
      | div_zero_unguarded_trap      | refuted         | True    |
      | int_min_div_neg1_jls_wraps   | proved          | False   |

  Scenario Outline: Java JLS shift masking, bit widths, ternary logic, and UTF-16 lengths
    Given a Java JVM axiom case "<case_id>"
    When ProverRegistry verifies that Java JVM case on "jvm"
    Then the Java JVM verdict is "<expected_status>" with counterexample "<has_cex>"

    Examples:
      | case_id                      | expected_status | has_cex |
      | shift_left_32_masks_to_1     | proved          | False   |
      | shift_left_31_sign_bit       | proved          | False   |
      | shift_left_neg1_masks_31     | proved          | False   |
      | arithemetic_shr_neg          | proved          | False   |
      | unsigned_ushr_neg1           | proved          | False   |
      | byte_overflow_promotion      | proved          | False   |
      | short_bounds_preserved       | proved          | False   |
      | char_unsigned_16bit          | proved          | False   |
      | ternary_clamp_nonneg         | proved          | False   |
      | ternary_clamp_buggy          | refuted         | True    |
      | three_leg_clearing_conserved | proved          | False   |
      | three_leg_clearing_leak      | refuted         | True    |
      | order_saga_terminal_locked   | proved          | False   |
      | order_saga_zombie_reopen     | refuted         | True    |
      | token_bucket_refill_cap      | proved          | False   |
      | javadoc_comment_style        | proved          | False   |
      | multi_requires_multi_ensures | proved          | False   |
      | java_vacuous_contradiction | vacuous         | False   |
      | java_bounded_loop_10_proved  | proved          | False   |
      | java_bounded_loop_70_unknown | unknown         | False   |
      | java_string_ascii_eq         | proved          | False   |
      | java_boolean_xor_demorgan    | proved          | False   |
      | java_bitwise_and_mask_low8   | proved          | False   |
      | java_bitwise_or_nonneg       | proved          | False   |
      | java_cast_long_to_int_trunc  | refuted         | True    |
      | java_float64_safe_price      | proved          | False   |
      | java_div_rem_identity        | proved          | False   |
      | java_saturating_sub_floor    | proved          | False   |
      | java_monotonic_version_exact | proved          | False   |
      | java_idempotent_state_lock   | proved          | False   |
