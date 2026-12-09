Feature: Multi-language C and C++ embedded & systems formal verification axioms (strict_ub, wrapv, fixed-point, UBSan)
  As an embedded systems, medical device, and network protocol engineer writing C and C++
  I want formal Z3 proofs modeling C/C++ undefined behavior, unsigned wraparound, sizeof, char signedness, and C++ casts
  So that TLV underflows, signed UB overflows, INT_MIN/-1 traps, and oversize shifts are caught before deployment

  Scenario Outline: C strict_ub vs wrapv arithmetic, unsigned underflow, and division/shift UB traps
    Given a C/C++ systems axiom case "<case_id>" in extension "<ext>"
    When ProverRegistry verifies that C/C++ case on "<platform>"
    Then the C/C++ verdict is "<expected_status>" with counterexample "<has_cex>"

    Examples:
      | case_id                        | ext  | platform       | expected_status | has_cex |
      | tlv_unsigned_underflow_buggy   | .c   | linux-x86_64   | refuted         | True    |
      | tlv_unsigned_underflow_safe    | .c   | linux-x86_64   | proved          | False   |
      | q16_signed_add_strict_ub       | .c   | linux-x86_64   | refuted         | True    |
      | q16_signed_add_wrapv_id_fail   | .c   | linux-x86_64   | refuted         | True    |
      | q16_signed_add_sat_safe        | .c   | linux-x86_64   | proved          | False   |
      | signed_add_wrapv_self_eq       | .c   | linux-x86_64   | proved          | False   |
      | int_min_div_neg1_strict_ub     | .c   | linux-x86_64   | refuted         | True    |
      | int_min_div_neg1_wrapv_traps   | .c   | linux-x86_64   | refuted         | True    |
      | div_by_zero_c_traps            | .c   | linux-x86_64   | refuted         | True    |
      | shift_neg_amount_ub            | .c   | linux-x86_64   | refuted         | True    |
      | shift_oversize_32_ub           | .c   | linux-x86_64   | refuted         | True    |
      | shift_negative_lhs_c_ub        | .c   | linux-x86_64   | refuted         | True    |
      | shift_unsigned_safe_proved     | .c   | linux-x86_64   | proved          | False   |
      | shift_positive_lhs_safe_proved | .c   | linux-x86_64   | proved          | False   |
      | trunc_div_c99_neg_pos          | .c   | linux-x86_64   | proved          | False   |
      | trunc_rem_c99_neg_pos          | .c   | linux-x86_64   | proved          | False   |
      | unsigned_wrap_mod256_proved    | .c   | linux-x86_64   | proved          | False   |
      | clinical_pump_mul_ub_buggy     | .cpp | linux-x86_64   | refuted         | True    |
      | clinical_pump_mul_i64_safe     | .cpp | linux-x86_64   | proved          | False   |
      | cpp_static_cast_widen_proved   | .cpp | linux-x86_64   | proved          | False   |
      | cpp_reinterpret_cast_unknown   | .cpp | linux-x86_64   | unknown         | False   |

  Scenario Outline: C/C++ platform widths, char signedness, sizeof, loops, and fail-closed constructs
    Given a C/C++ systems axiom case "<case_id>" in extension "<ext>"
    When ProverRegistry verifies that C/C++ case on "<platform>"
    Then the C/C++ verdict is "<expected_status>" with counterexample "<has_cex>"

    Examples:
      | case_id                        | ext  | platform       | expected_status | has_cex |
      | c_long_lp64_linux_proved       | .c   | linux-x86_64   | proved          | False   |
      | c_long_llp64_win_refuted       | .c   | windows-x86_64 | refuted         | True    |
      | sizeof_long_lp64_eq_8          | .c   | linux-x86_64   | proved          | False   |
      | sizeof_long_win_eq_8_refuted   | .c   | windows-x86_64 | refuted         | True    |
      | sizeof_ptr_wasm32_eq_4         | .c   | wasm32         | proved          | False   |
      | sizeof_ptr_linux64_eq_8        | .c   | linux-x86_64   | proved          | False   |
      | char_signed_x86_refuted        | .c   | linux-x86_64   | refuted         | True    |
      | char_unsigned_arm64_proved     | .c   | linux-arm64    | proved          | False   |
      | explicit_signed_char_arm64_ref | .c   | linux-arm64    | refuted         | True    |
      | explicit_unsigned_char_x86_prv | .c   | linux-x86_64   | proved          | False   |
      | time_t_y2038_linux64_proved    | .c   | linux-x86_64   | proved          | False   |
      | time_t_y2038_arm32_refuted     | .c   | embedded-arm32 | refuted         | True    |
      | void_param_list_c_proved       | .c   | linux-x86_64   | proved          | False   |
      | const_volatile_qualifiers_prv  | .c   | linux-x86_64   | proved          | False   |
      | pointer_param_unknown          | .c   | linux-x86_64   | unknown         | False   |
      | variadic_param_unknown         | .c   | linux-x86_64   | unknown         | False   |
      | c_bounded_loop_16_proved       | .c   | linux-x86_64   | proved          | False   |
      | c_bounded_loop_70_unknown      | .c   | linux-x86_64   | unknown         | False   |
      | c_vacuous_contradiction        | .c   | linux-x86_64   | vacuous         | False   |
      | cpp_namespace_inline_proved    | .cpp | linux-x86_64   | proved          | False   |
      | cpp_constexpr_bool_proved      | .cpp | linux-x86_64   | proved          | False   |
      | c_size_t_add_guarded_wasm32    | .c   | wasm32         | proved          | False   |
      | c_size_t_add_overflow_wasm32   | .c   | wasm32         | refuted         | True    |
      | c_bitmask_flags_clear_proved   | .c   | linux-x86_64   | proved          | False   |
      | c_bitwise_or_idempotent_proved | .c   | linux-x86_64   | proved          | False   |
      | c_uint16_adc_saturate_proved   | .c   | embedded-arm32 | proved          | False   |
      | c_negate_int32_min_strict_ub   | .c   | linux-x86_64   | refuted         | True    |
      | cpp_fp64_finite_guard_proved   | .cpp | linux-x86_64   | proved          | False   |
      | cpp_fp64_nan_clamp_refuted     | .cpp | linux-x86_64   | refuted         | True    |
