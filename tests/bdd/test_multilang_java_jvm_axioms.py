"""Executable pytest-bdd step suite for features/multilang_java_jvm_axioms.feature."""

from __future__ import annotations

from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from tests.bdd.conftest import PolyglotBddContext, verify_source_text

scenarios("../../features/multilang_java_jvm_axioms.feature")

_JAVA_CASES: dict[str, str] = {
    "int_inc_bounded_proved": """
        public class A {
            // @axiom
            // @requires x >= 0 && x < Integer.MAX_VALUE
            // @ensures result == x + 1 && result > x
            public static int ax(int x) { return x + 1; }
        }
    """,
    "int_inc_unbounded_wraps": """
        public class A {
            // @axiom
            // @requires x >= 0
            // @ensures result > x
            public static int ax(int x) { return x + 1; }
        }
    """,
    "int_mul_overflow_refuted": """
        public class A {
            // @axiom
            // @requires a >= 0 && b >= 0
            // @ensures result >= 0
            public static int ax(int a, int b) { return a * b; }
        }
    """,
    "int_widened_to_long_proved": """
        public class A {
            // @axiom
            // @requires a >= 0 && b >= 0
            // @ensures result >= 0
            public static long ax(int a, int b) { return (long) a * (long) b; }
        }
    """,
    "long_add_bounded_proved": """
        public class A {
            // @axiom
            // @requires a >= 0 && a <= 1000000000000L && b >= 0 && b <= 1000000000000L
            // @ensures result >= a && result >= b
            public static long ax(long a, long b) { return a + b; }
        }
    """,
    "long_add_max_value_wraps": """
        public class A {
            // @axiom
            // @requires a >= 0
            // @ensures result > a
            public static long ax(long a) { return a + 1L; }
        }
    """,
    "math_add_exact_unbounded_ref": """
        public class A {
            // @axiom
            // @requires x >= 0
            // @ensures result >= x
            public static int ax(int x) { return Math.addExact(x, 1); }
        }
    """,
    "math_add_exact_guarded_prv": """
        public class A {
            // @axiom
            // @requires x >= 0 && x < Integer.MAX_VALUE
            // @ensures result == x + 1
            public static int ax(int x) { return Math.addExact(x, 1); }
        }
    """,
    "math_sub_exact_min_ref": """
        public class A {
            // @axiom
            // @ensures result <= x
            public static int ax(int x) { return Math.subtractExact(x, 1); }
        }
    """,
    "math_sub_exact_guarded_prv": """
        public class A {
            // @axiom
            // @requires x > Integer.MIN_VALUE
            // @ensures result < x
            public static int ax(int x) { return Math.subtractExact(x, 1); }
        }
    """,
    "math_mul_exact_unguarded_ref": """
        public class A {
            // @axiom
            // @requires x >= 0 && y >= 0
            // @ensures result >= 0
            public static int ax(int x, int y) { return Math.multiplyExact(x, y); }
        }
    """,
    "math_mul_exact_guarded_prv": """
        public class A {
            // @axiom
            // @requires x >= 0 && x <= 10000 && y >= 0 && y <= 10000
            // @ensures result >= 0 && result <= 100000000
            public static int ax(int x, int y) { return Math.multiplyExact(x, y); }
        }
    """,
    "math_abs_int_min_refuted": """
        public class A {
            // @axiom
            // @ensures result >= 0
            public static int ax(int d) { return Math.abs(d); }
        }
    """,
    "math_abs_int_non_min_proved": """
        public class A {
            // @axiom
            // @requires d != Integer.MIN_VALUE
            // @ensures result >= 0
            public static int ax(int d) { return Math.abs(d); }
        }
    """,
    "math_abs_long_min_refuted": """
        public class A {
            // @axiom
            // @ensures result >= 0
            public static long ax(long d) { return Math.abs(d); }
        }
    """,
    "math_abs_widened_long_proved": """
        public class A {
            // @axiom
            // @ensures result >= 0
            public static long ax(int d) {
                long wide = (long) d;
                if (wide < 0) { return -wide; }
                return wide;
            }
        }
    """,
    "int_negate_min_value_wraps": """
        public class A {
            // @axiom
            // @requires d < 0
            // @ensures result > 0
            public static int ax(int d) { return -d; }
        }
    """,
    "div_truncates_neg_pos": """
        public class A {
            // @axiom
            // @requires a == -7 && b == 2
            // @ensures result == -3
            public static int ax(int a, int b) { return a / b; }
        }
    """,
    "div_truncates_pos_neg": """
        public class A {
            // @axiom
            // @requires a == 7 && b == -2
            // @ensures result == -3
            public static int ax(int a, int b) { return a / b; }
        }
    """,
    "rem_keeps_dividend_sign": """
        public class A {
            // @axiom
            // @requires a == -7 && b == 2
            // @ensures result == -1
            public static int ax(int a, int b) { return a % b; }
        }
    """,
    "div_zero_unguarded_trap": """
        public class A {
            // @axiom
            // @ensures result == result
            public static int ax(int a, int b) { return a / b; }
        }
    """,
    "int_min_div_neg1_jls_wraps": """
        public class A {
            // @axiom
            // @requires a == Integer.MIN_VALUE && b == -1
            // @ensures result == Integer.MIN_VALUE
            public static int ax(int a, int b) { return a / b; }
        }
    """,
    "shift_left_32_masks_to_1": """
        public class A {
            // @axiom
            // @requires s == 32
            // @ensures result == 1
            public static int ax(int s) { return 1 << s; }
        }
    """,
    "shift_left_31_sign_bit": """
        public class A {
            // @axiom
            // @requires s == 31
            // @ensures result == Integer.MIN_VALUE
            public static int ax(int s) { return 1 << s; }
        }
    """,
    "shift_left_neg1_masks_31": """
        public class A {
            // @axiom
            // @requires s == -1
            // @ensures result == Integer.MIN_VALUE
            public static int ax(int s) { return 1 << s; }
        }
    """,
    "arithemetic_shr_neg": """
        public class A {
            // @axiom
            // @requires x == -8 && s == 1
            // @ensures result == -4
            public static int ax(int x, int s) { return x >> s; }
        }
    """,
    "unsigned_ushr_neg1": """
        public class A {
            // @axiom
            // @requires x == -1 && s == 1
            // @ensures result == 2147483647
            public static int ax(int x, int s) { return x >>> s; }
        }
    """,
    "byte_overflow_promotion": """
        public class A {
            // @axiom
            // @requires b == 127
            // @ensures result == 128
            public static int ax(byte b) { return b + 1; }
        }
    """,
    "short_bounds_preserved": """
        public class A {
            // @axiom
            // @requires s >= -32768 && s <= 32767
            // @ensures result >= -32768 && result <= 32767
            public static int ax(short s) { return s; }
        }
    """,
    "char_unsigned_16bit": """
        public class A {
            // @axiom
            // @ensures result >= 0 && result <= 65535
            public static int ax(char c) { return c; }
        }
    """,
    "ternary_clamp_nonneg": """
        public class A {
            // @axiom
            // @ensures result >= 0
            public static int ax(int x) { return x < 0 ? 0 : x; }
        }
    """,
    "ternary_clamp_buggy": """
        public class A {
            // @axiom
            // @ensures result >= 0
            public static int ax(int x) { return x < -1 ? 0 : x; }
        }
    """,
    "three_leg_clearing_conserved": """
        public class A {
            // @axiom
            // @requires g >= 0 && g <= 1000000000 && f >= 0 && f <= 3000 && t >= 0 && t <= 2000
            // @ensures result >= 0 && result + ((g * f) / 10000) + ((g * t) / 10000) == g
            public static long ax(long g, long f, long t) {
                return g - ((g * f) / 10000) - ((g * t) / 10000);
            }
        }
    """,
    "three_leg_clearing_leak": """
        public class A {
            // @axiom
            // @requires g >= 0 && g <= 1000000000 && f >= 0 && f <= 3000 && t >= 0 && t <= 2000
            // @ensures result + ((g * f) / 10000) + ((g * t) / 10000) == g
            public static long ax(long g, long f, long t) {
                return g - ((g * f) / 10000) - ((g * t) / 10000) - 1;
            }
        }
    """,
    "order_saga_terminal_locked": """
        public class A {
            // @axiom
            // @requires st >= 0 && st <= 5 && tgt >= 0 && tgt <= 5
            // @ensures (st != 4 && st != 5) || result == st
            public static int ax(int st, int tgt) {
                if (st == 4 || st == 5) { return st; }
                return tgt;
            }
        }
    """,
    "order_saga_zombie_reopen": """
        public class A {
            // @axiom
            // @requires st >= 0 && st <= 5 && tgt >= 0 && tgt <= 5
            // @ensures (st != 4 && st != 5) || result == st
            public static int ax(int st, int tgt) { return tgt; }
        }
    """,
    "token_bucket_refill_cap": """
        public class A {
            // @axiom
            // @requires cur >= 0 && cur <= cap && add >= 0 && add <= 1000 && cap >= 1 && cap <= 10000
            // @ensures result >= cur && result <= cap
            public static int ax(int cur, int add, int cap) {
                int s = cur + add;
                return s > cap ? cap : s;
            }
        }
    """,
    "javadoc_comment_style": """
        public class A {
            /**
             * @axiom
             * @requires x >= 0 && x <= 100
             * @ensures result == x * 2
             */
            public static int ax(int x) { return x * 2; }
        }
    """,
    "multi_requires_multi_ensures": """
        public class A {
            // @axiom
            // @requires a >= 0 && a <= 100
            // @requires b >= 0 && b <= 100
            // @ensures result >= a
            // @ensures result >= b
            public static int ax(int a, int b) { return a + b; }
        }
    """,
    "java_vacuous_contradiction": """
        public class A {
            // @axiom
            // @requires x > 10 && x < 5
            // @ensures result == x
            public static int ax(int x) { return x; }
        }
    """,
    "java_bounded_loop_10_proved": """
        public class A {
            // @axiom
            // @requires x >= 0 && x <= 100
            // @ensures result == x + 10
            public static int ax(int x) {
                int acc = x;
                for (int i = 0; i < 10; i++) { acc += 1; }
                return acc;
            }
        }
    """,
    "java_bounded_loop_70_unknown": """
        public class A {
            // @axiom
            // @requires x >= 0 && x <= 100
            // @ensures result == x + 70
            public static int ax(int x) {
                int acc = x;
                for (int i = 0; i < 70; i++) { acc += 1; }
                return acc;
            }
        }
    """,
    "java_string_ascii_eq": """
        public class A {
            // @axiom
            // @requires s == "ok"
            // @ensures result == true
            public static boolean ax(String s) { return s == "ok"; }
        }
    """,
    "java_boolean_xor_demorgan": """
        public class A {
            // @axiom
            // @ensures result == true
            public static boolean ax(boolean a, boolean b) {
                return !(a && b) == (!a || !b);
            }
        }
    """,
    "java_bitwise_and_mask_low8": """
        public class A {
            // @axiom
            // @ensures result >= 0 && result <= 255
            public static int ax(int x) { return x & 255; }
        }
    """,
    "java_bitwise_or_nonneg": """
        public class A {
            // @axiom
            // @requires a >= 0 && b >= 0
            // @ensures result >= 0
            public static int ax(int a, int b) { return a | b; }
        }
    """,
    "java_cast_long_to_int_trunc": """
        public class A {
            // @axiom
            // @requires x >= 0
            // @ensures result == x
            public static int ax(long x) { return (int) x; }
        }
    """,
    "java_float64_safe_price": """
        public class A {
            // @axiom
            // @requires Double.isFinite(p) && p >= 0.0 && p <= 1000.0
            // @ensures result >= 0.0
            public static double ax(double p) { return p + 1.0; }
        }
    """,
    "java_div_rem_identity": """
        public class A {
            // @axiom
            // @requires a >= -100 && a <= 100 && b >= -10 && b <= 10 && b != 0
            // @ensures (result == a)
            public static int ax(int a, int b) { return (a / b) * b + (a % b); }
        }
    """,
    "java_saturating_sub_floor": """
        public class A {
            // @axiom
            // @requires bal >= 0 && amt >= 0
            // @ensures result >= 0 && result <= bal
            public static int ax(int bal, int amt) { return amt > bal ? 0 : bal - amt; }
        }
    """,
    "java_monotonic_version_exact": """
        public class A {
            // @axiom
            // @requires v >= 0 && v < Integer.MAX_VALUE
            // @ensures result > v
            public static int ax(int v) { return Math.addExact(v, 1); }
        }
    """,
    "java_idempotent_state_lock": """
        public class A {
            // @axiom
            // @requires a == b
            // @ensures result == true
            public static boolean ax(int a, int b) { return a == b; }
        }
    """,
}


@given(parsers.parse('a Java JVM axiom case "{case_id}"'), target_fixture="java_ctx")
def given_java_case(case_id: str) -> PolyglotBddContext:
    assert case_id in _JAVA_CASES
    ctx = PolyglotBddContext()
    ctx.profile = case_id
    return ctx


@when(parsers.parse('ProverRegistry verifies that Java JVM case on "{platform}"'))
def when_verify_java_case(tmp_path: Path, java_ctx: PolyglotBddContext, platform: str) -> None:
    case_id = java_ctx.profile or ""
    target, results = verify_source_text(
        tmp_path,
        f"Case_{case_id}.java",
        _JAVA_CASES[case_id],
        platforms=(platform,),
    )
    java_ctx.target = target
    java_ctx.results = results


@then(parsers.parse('the Java JVM verdict is "{expected_status}" with counterexample "{has_cex}"'))
def then_java_case_verdict(java_ctx: PolyglotBddContext, expected_status: str, has_cex: str) -> None:
    assert len(java_ctx.results) == 1
    row = java_ctx.results[0]
    assert row.status.value == expected_status, row.message
    assert (row.counterexample is not None) is (has_cex == "True"), row.counterexample
