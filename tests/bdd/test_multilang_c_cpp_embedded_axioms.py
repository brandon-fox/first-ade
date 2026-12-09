"""Executable pytest-bdd step suite for features/multilang_c_cpp_embedded_axioms.feature."""

from __future__ import annotations

from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from tests.bdd.conftest import PolyglotBddContext, verify_source_text

scenarios("../../features/multilang_c_cpp_embedded_axioms.feature")

_C_CASES: dict[str, str] = {
    "tlv_unsigned_underflow_buggy": """
        #include <stdint.h>
        // @axiom
        // @ensures result <= frame_len
        uint32_t ax(uint32_t frame_len) { return frame_len - 8u; }
    """,
    "tlv_unsigned_underflow_safe": """
        #include <stdint.h>
        // @axiom
        // @ensures result <= frame_len
        uint32_t ax(uint32_t frame_len) {
            if (frame_len < 8u) { return 0u; }
            return frame_len - 8u;
        }
    """,
    "q16_signed_add_strict_ub": """
        #include <stdint.h>
        // @axiom
        // @requires a >= 0 && b >= 0
        // @ensures result >= 0
        int32_t ax(int32_t a, int32_t b) { return a + b; }
    """,
    "q16_signed_add_wrapv_id_fail": """
        #include <stdint.h>
        // @axiom
        // @mode wrapv
        // @requires a >= 0 && b >= 0
        // @ensures result >= 0
        int32_t ax(int32_t a, int32_t b) { return a + b; }
    """,
    "q16_signed_add_sat_safe": """
        #include <stdint.h>
        // @axiom
        // @requires a >= -6553600 && a <= 6553600 && b >= -6553600 && b <= 6553600
        // @ensures result >= -6553600 && result <= 6553600
        int32_t ax(int32_t a, int32_t b) {
            int64_t w = (int64_t)a + (int64_t)b;
            if (w > 6553600) { return 6553600; }
            if (w < -6553600) { return -6553600; }
            return (int32_t)w;
        }
    """,
    "signed_add_wrapv_self_eq": """
        #include <stdint.h>
        // @axiom
        // @mode wrapv
        // @requires a >= 0
        // @ensures result == result
        int32_t ax(int32_t a) { return a + 1; }
    """,
    "int_min_div_neg1_strict_ub": """
        #include <stdint.h>
        // @axiom
        // @requires scale != 0
        // @ensures result == result
        int32_t ax(int32_t reading, int32_t scale) { return reading / scale; }
    """,
    "int_min_div_neg1_wrapv_traps": """
        #include <stdint.h>
        // @axiom
        // @mode wrapv
        // @requires scale != 0
        // @ensures result == result
        int32_t ax(int32_t reading, int32_t scale) { return reading / scale; }
    """,
    "div_by_zero_c_traps": """
        #include <stdint.h>
        // @axiom
        // @ensures result == result
        int32_t ax(int32_t a, int32_t b) { return a / b; }
    """,
    "shift_neg_amount_ub": """
        #include <stdint.h>
        // @axiom
        // @requires s >= -1 && s <= 2
        // @ensures result == result
        uint32_t ax(int32_t s) { return 1u << s; }
    """,
    "shift_oversize_32_ub": """
        #include <stdint.h>
        // @axiom
        // @requires s == 32
        // @ensures result == result
        uint32_t ax(uint32_t s) { return 1u << s; }
    """,
    "shift_negative_lhs_c_ub": """
        #include <stdint.h>
        // @axiom
        // @requires x == -2
        // @ensures result == result
        int32_t ax(int32_t x) { return x << 1; }
    """,
    "shift_unsigned_safe_proved": """
        #include <stdint.h>
        // @axiom
        // @requires s <= 10u
        // @ensures result >= 1u && result <= 1024u
        uint32_t ax(uint32_t s) { return 1u << s; }
    """,
    "shift_positive_lhs_safe_proved": """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 100 && s >= 0 && s <= 3
        // @ensures result >= x && result <= 800
        int32_t ax(int32_t x, int32_t s) { return x << s; }
    """,
    "trunc_div_c99_neg_pos": """
        #include <stdint.h>
        // @axiom
        // @requires a == -7 && b == 2
        // @ensures result == -3
        int32_t ax(int32_t a, int32_t b) { return a / b; }
    """,
    "trunc_rem_c99_neg_pos": """
        #include <stdint.h>
        // @axiom
        // @requires a == -7 && b == 2
        // @ensures result == -1
        int32_t ax(int32_t a, int32_t b) { return a % b; }
    """,
    "unsigned_wrap_mod256_proved": """
        #include <stdint.h>
        // @axiom
        // @requires x == 255
        // @ensures result == 0
        uint8_t ax(uint8_t x) { return (uint8_t)(x + 1); }
    """,
    "clinical_pump_mul_ub_buggy": """
        #include <cstdint>
        // @axiom
        // @requires r >= 0 && r <= 500000 && h >= 1 && h <= 5000
        // @ensures result >= 0
        int32_t ax(int32_t r, int32_t h) { return r * h; }
    """,
    "clinical_pump_mul_i64_safe": """
        #include <cstdint>
        // @axiom
        // @requires r >= 0 && r <= 500000 && h >= 1 && h <= 5000
        // @ensures result >= 0 && result <= 2500000000
        int64_t ax(int64_t r, int64_t h) { return r * h; }
    """,
    "cpp_static_cast_widen_proved": """
        #include <cstdint>
        // @axiom
        // @requires raw >= -32768 && raw <= 32767
        // @ensures result >= -32768 && result <= 32767
        int64_t ax(int32_t raw) { return static_cast<int64_t>(raw); }
    """,
    "cpp_reinterpret_cast_unknown": """
        #include <cstdint>
        // @axiom
        // @ensures result >= 0
        int64_t ax(int32_t raw) { return reinterpret_cast<int64_t>(raw); }
    """,
    "c_long_lp64_linux_proved": """
        // @axiom
        // @requires x >= 0 && x <= 2147483647
        // @ensures result == x + 1
        long ax(long x) { return x + 1; }
    """,
    "c_long_llp64_win_refuted": """
        // @axiom
        // @requires x >= 0 && x <= 2147483647
        // @ensures result == x + 1
        long ax(long x) { return x + 1; }
    """,
    "sizeof_long_lp64_eq_8": """
        #include <stdint.h>
        // @axiom
        // @ensures result == 8
        int32_t ax(void) { return (int32_t)sizeof(long); }
    """,
    "sizeof_long_win_eq_8_refuted": """
        #include <stdint.h>
        // @axiom
        // @ensures result == 8
        int32_t ax(void) { return (int32_t)sizeof(long); }
    """,
    "sizeof_ptr_wasm32_eq_4": """
        #include <stdint.h>
        // @axiom
        // @ensures result == 4
        int32_t ax(void) { return (int32_t)sizeof(uintptr_t); }
    """,
    "sizeof_ptr_linux64_eq_8": """
        #include <stdint.h>
        // @axiom
        // @ensures result == 8
        int32_t ax(void) { return (int32_t)sizeof(uintptr_t); }
    """,
    "char_signed_x86_refuted": """
        #include <stdint.h>
        // @axiom
        // @ensures result == 1
        int32_t ax(char c) { if (c >= 0) { return 1; } return 0; }
    """,
    "char_unsigned_arm64_proved": """
        #include <stdint.h>
        // @axiom
        // @ensures result == 1
        int32_t ax(char c) { if (c >= 0) { return 1; } return 0; }
    """,
    "explicit_signed_char_arm64_ref": """
        #include <stdint.h>
        // @axiom
        // @ensures result == 1
        int32_t ax(signed char c) { if (c >= 0) { return 1; } return 0; }
    """,
    "explicit_unsigned_char_x86_prv": """
        #include <stdint.h>
        // @axiom
        // @ensures result >= 0 && result <= 255
        int32_t ax(unsigned char c) { return (int32_t)c; }
    """,
    "time_t_y2038_linux64_proved": """
        #include <time.h>
        // @axiom
        // @requires now >= 0 && now <= 2147483600
        // @ensures result > now
        time_t ax(time_t now) { return now + 86400; }
    """,
    "time_t_y2038_arm32_refuted": """
        #include <time.h>
        // @axiom
        // @requires now >= 0 && now <= 2147483600
        // @ensures result > now
        time_t ax(time_t now) { return now + 86400; }
    """,
    "void_param_list_c_proved": """
        #include <stdint.h>
        // @axiom
        // @ensures result == 42
        int32_t ax(void) { return 42; }
    """,
    "const_volatile_qualifiers_prv": """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        int32_t ax(const volatile int32_t x) { return x + 1; }
    """,
    "pointer_param_unknown": """
        // @axiom
        // @ensures result >= 0
        int ax(int *p) { return 0; }
    """,
    "variadic_param_unknown": """
        // @axiom
        // @ensures result >= 0
        int ax(int n, ...) { return n; }
    """,
    "c_bounded_loop_16_proved": """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 16
        int32_t ax(int32_t x) {
            int32_t acc = x;
            for (int32_t i = 0; i < 16; i = i + 1) { acc += 1; }
            return acc;
        }
    """,
    "c_bounded_loop_70_unknown": """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result >= 0
        int32_t ax(int32_t x) {
            int32_t acc = x;
            for (int32_t i = 0; i < 70; i = i + 1) { acc += 1; }
            return acc;
        }
    """,
    "c_vacuous_contradiction": """
        #include <stdint.h>
        // @axiom
        // @requires x > 10 && x < 2
        // @ensures result == x
        int32_t ax(int32_t x) { return x; }
    """,
    "cpp_namespace_inline_proved": """
        #include <cstdint>
        namespace embedded {
        // @axiom
        // @requires x >= 0 && x <= 50
        // @ensures result == x + 2
        inline int32_t ax(int32_t x) { return x + 2; }
        }
    """,
    "cpp_constexpr_bool_proved": """
        // @axiom
        // @ensures result == (!a && !b)
        inline bool ax(bool a, bool b) { return !(a || b); }
    """,
    "c_size_t_add_guarded_wasm32": """
        #include <stddef.h>
        // @axiom
        // @requires a <= 1000000 && b <= 1000000
        // @ensures result == a + b
        size_t ax(size_t a, size_t b) { return a + b; }
    """,
    "c_size_t_add_overflow_wasm32": """
        #include <stddef.h>
        // @axiom
        // @requires a >= 4294967290 && a <= 4294967295
        // @ensures result > a
        size_t ax(size_t a) { return a + 1; }
    """,
    "c_bitmask_flags_clear_proved": """
        #include <stdint.h>
        // @axiom
        // @ensures (result & 4u) == 0u
        uint32_t ax(uint32_t flags) { return flags & 4294967291u; }
    """,
    "c_bitwise_or_idempotent_proved": """
        #include <stdint.h>
        // @axiom
        // @ensures result == flags
        uint32_t ax(uint32_t flags) { return flags | flags; }
    """,
    "c_uint16_adc_saturate_proved": """
        #include <stdint.h>
        // @axiom
        // @ensures result >= 0 && result <= 4095
        uint16_t ax(uint16_t raw) {
            if (raw > 4095u) { return 4095u; }
            return raw;
        }
    """,
    "c_negate_int32_min_strict_ub": """
        #include <stdint.h>
        // @axiom
        // @ensures result == result
        int32_t ax(int32_t x) { return -x; }
    """,
    "cpp_fp64_finite_guard_proved": """
        // @axiom
        // @requires Number.isFinite(x)
        // @ensures result >= 0.0
        double ax(double x) { return x < 0.0 ? 0.0 : x; }
    """,
    "cpp_fp64_nan_clamp_refuted": """
        // @axiom
        // @ensures result >= 0.0
        double ax(double x) { return x < 0.0 ? 0.0 : x; }
    """,
}


@given(parsers.parse('a C/C++ systems axiom case "{case_id}" in extension "{ext}"'), target_fixture="c_ctx")
def given_c_case(case_id: str, ext: str) -> PolyglotBddContext:
    assert case_id in _C_CASES
    ctx = PolyglotBddContext()
    ctx.profile = f"{case_id}|{ext}"
    return ctx


@when(parsers.parse('ProverRegistry verifies that C/C++ case on "{platform}"'))
def when_verify_c_case(tmp_path: Path, c_ctx: PolyglotBddContext, platform: str) -> None:
    case_id, ext = (c_ctx.profile or "|").split("|")
    target, results = verify_source_text(
        tmp_path,
        f"{case_id}{ext}",
        _C_CASES[case_id],
        platforms=(platform,),
    )
    c_ctx.target = target
    c_ctx.results = results


@then(parsers.parse('the C/C++ verdict is "{expected_status}" with counterexample "{has_cex}"'))
def then_c_case_verdict(c_ctx: PolyglotBddContext, expected_status: str, has_cex: str) -> None:
    assert len(c_ctx.results) == 1
    row = c_ctx.results[0]
    assert row.status.value == expected_status, row.message
    assert (row.counterexample is not None) is (has_cex == "True"), row.counterexample
