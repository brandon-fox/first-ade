Feature: Multi-language TypeScript & JavaScript formal verification axioms (fp64, safeint, fp32, bigint, ToInt32)
  As a Node.js and TypeScript engineer shipping checkout, auth, and numerical logic
  I want exact IEEE-754 float64, SafeInt precision, ToInt32 bitwise, and BigInt Z3 proofs
  So that NaN leaks, -0.0 identity traps, 0.1+0.2 drift, and MAX_SAFE_INTEGER rounding vanish

  Scenario Outline: TypeScript IEEE-754 fp64 and fp32 edge cases catch NaN, -0, Inf, and precision traps
    Given a TypeScript/JS axiom case "<case_id>" in extension "<ext>"
    When ProverRegistry verifies that TS/JS case on "node-v8"
    Then the TS/JS verdict is "<expected_status>" with counterexample "<has_cex>"

    Examples:
      | case_id                      | ext | expected_status | has_cex |
      | fp64_clamp_unguarded_nan     | .ts | refuted         | True    |
      | fp64_clamp_isfinite_proved   | .ts | proved          | False   |
      | fp64_neg_zero_eq_zero        | .ts | proved          | False   |
      | fp64_neg_zero_object_is      | .ts | refuted         | True    |
      | fp64_object_is_self_nan      | .ts | proved          | False   |
      | fp64_tenth_sum_refuted       | .ts | refuted         | True    |
      | fp64_inf_absorb_max          | .ts | refuted         | True    |
      | fp64_prec_absorption_exact   | .ts | proved          | False   |
      | fp64_div_zero_pos_inf        | .ts | proved          | False   |
      | fp64_zero_div_zero_nan       | .ts | proved          | False   |
      | fp64_math_abs_nan_propagates | .ts | refuted         | True    |
      | fp64_math_trunc_fraction     | .ts | proved          | False   |
      | fp64_math_floor_negative     | .ts | proved          | False   |
      | fp64_math_ceil_negative      | .ts | proved          | False   |
      | fp32_precision_absorb_proved | .ts | proved          | False   |
      | fp32_integer_exact_proved    | .ts | proved          | False   |

  Scenario Outline: SafeInt, ToInt32 bitwise, BigInt, webhook auth, and JS untyped @param axioms
    Given a TypeScript/JS axiom case "<case_id>" in extension "<ext>"
    When ProverRegistry verifies that TS/JS case on "node-v8"
    Then the TS/JS verdict is "<expected_status>" with counterexample "<has_cex>"

    Examples:
      | case_id                       | ext | expected_status | has_cex |
      | safeint_checkout_proved       | .ts | proved          | False   |
      | safeint_inc_max_refuted       | .ts | refuted         | True    |
      | safeint_inc_max_minus1_proved | .ts | proved          | False   |
      | safeint_sub_min_refuted       | .ts | refuted         | True    |
      | safeint_mul_exceeds_safe      | .ts | refuted         | True    |
      | safeint_webhook_window_proved | .ts | proved          | False   |
      | safeint_trailing_comma_proved | .ts | proved          | False   |
      | safeint_is_integer_guard      | .ts | proved          | False   |
      | safeint_trunc_quotient        | .ts | proved          | False   |
      | toint32_bitwise_or_zero       | .ts | proved          | False   |
      | toint32_uint32_ushr_zero      | .ts | proved          | False   |
      | toint32_math_imul_wraps       | .ts | proved          | False   |
      | bigint_add_unbounded_proved   | .ts | proved          | False   |
      | bigint_div_trunc_neg_pos      | .ts | proved          | False   |
      | bigint_rem_neg_pos            | .ts | proved          | False   |
      | bigint_neg_shift_left_floors  | .ts | proved          | False   |
      | bigint_neg_shift_right_muls   | .ts | proved          | False   |
      | bigint_div_zero_refuted       | .ts | refuted         | True    |
      | js_untyped_discount_proved    | .js | proved          | False   |
      | js_untyped_discount_refuted   | .js | refuted         | True    |
      | js_untyped_bool_return_inferred | .js | proved        | False   |
      | ts_str_length_utf16_ascii     | .ts | proved          | False   |
      | ts_str_strict_eq_proved       | .ts | proved          | False   |
      | ts_vacuous_safeint            | .ts | vacuous         | False   |
      | ts_vacuous_fp64               | .ts | vacuous         | False   |
      | ts_bounded_loop_12_proved     | .ts | proved          | False   |
      | ts_bounded_loop_70_unknown    | .ts | unknown         | False   |
      | safeint_is_safe_int_post      | .ts | proved          | False   |
      | safeint_percent_fee_nonneg    | .ts | proved          | False   |
      | safeint_percent_fee_over100   | .ts | refuted         | True    |
      | fp64_finite_clamp_range       | .ts | proved          | False   |
      | fp64_sqrt_domain_not_needed   | .ts | proved          | False   |
      | ts_default_param_unknown      | .ts | unknown         | False   |
      | ts_arrow_or_ternary_clamping  | .ts | proved          | False   |
      | ts_strict_neq_neg_zero        | .ts | proved          | False   |
      | safeint_double_entry_transfer | .ts | proved          | False   |
