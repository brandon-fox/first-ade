"""Tier 4 — Real-World Scenario Module 4.3: FinTech Settlement, Spring Boot Saga & Express Security (3 scenarios)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    has_compiler,
    parse_json_output,
    run_cli,
    write_source,
)


def test_e2e_fintech_multileg_settlement_and_ieee754_precision_audit(tmp_path: Path) -> None:
    # Phase 1: Buggy FP64 settlement workspace
    buggy = tmp_path / "fintech_buggy"
    write_source(
        buggy,
        "fp64_audit.ts",
        """
        // @axiom
        // @mode fp64
        // @requires cents >= 0 && cents <= 9007199254740992
        // @ensures result > cents
        export function incCentsFp64(cents: number): number {
            return cents + 1;
        }

        // @axiom
        // @mode fp64
        // @ensures result >= 0
        export function refundClampBuggy(amount: number): number {
            if (amount < 0) {
                return 0;
            }
            return amount;
        }
        """,
    )
    res_bug = run_cli(["verify", str(buggy), "--format", "json"])
    assert res_bug.exit_code == 2, res_bug.combined_output
    p_bug = parse_json_output(res_bug)
    assert_v01_json_schema(p_bug, expect_ok=False, expected_count=2)
    matched_bug = assert_result_statuses(
        p_bug,
        {"incCentsFp64": "refuted", "refundClampBuggy": "refuted"},
        exact_ids=True,
    )
    assert "nan" in matched_bug["refundClampBuggy"]["counterexample"].lower()

    # Phase 2: Repaired multi-language FinTech settlement suite
    repaired = tmp_path / "fintech_clean"
    write_source(
        repaired,
        "settlement_safe.ts",
        """
        // @axiom
        // @mode safeint
        // @requires cents >= 0 && cents <= 9007199254740990
        // @ensures result > cents
        export function incCentsSafeInt(cents: number): number {
            return cents + 1;
        }

        // @axiom
        // @requires cents >= 0n
        // @ensures result > cents
        export function incCentsBigInt(cents: bigint): bigint {
            return cents + 1n;
        }
        """,
    )
    write_source(
        repaired,
        "ThreeLegClearing.java",
        """
        public class ThreeLegClearing {
            // @axiom
            // @requires gross >= 0 && gross <= 1000000000 && feeBps >= 0 && feeBps <= 3000
            // @requires taxBps >= 0 && taxBps <= 2000
            // @ensures result >= 0 && result <= gross
            // @ensures result + ((gross * feeBps) / 10000) + ((gross * taxBps) / 10000) == gross
            public static long merchantPayout(long gross, long feeBps, long taxBps) {
                long fee = (gross * feeBps) / 10000;
                long tax = (gross * taxBps) / 10000;
                return gross - fee - tax;
            }
        }
        """,
    )
    write_source(
        repaired,
        "double_entry.py",
        """
        import icontract


        @icontract.require(lambda a, b, amt: a >= 0 and b >= 0 and amt >= 0)
        @icontract.ensure(
            lambda a, b, amt, result: (
                result[0] >= 0
                and result[1] >= 0
                and result[0] + result[1] == a + b
                and (result[2] == (amt > 0 and amt <= a))
            )
        )
        def post_entry(a: int, b: int, amt: int) -> tuple[int, int, bool]:
            if amt <= 0 or amt > a:
                return a, b, False
            return a - amt, b + amt, True
        """,
    )

    res_ok = run_cli(["verify", str(repaired), "--format", "json"])
    assert res_ok.exit_code == 0, res_ok.combined_output
    p_ok = parse_json_output(res_ok)
    assert_v01_json_schema(p_ok, expect_ok=True, expected_count=4)
    assert_result_statuses(
        p_ok,
        {
            "incCentsSafeInt": "proved",
            "incCentsBigInt": "proved",
            "merchantPayout": "proved",
            "post_entry": "proved",
        },
    )


def test_e2e_springboot_enterprise_order_saga_and_resilience(tmp_path: Path) -> None:
    # Phase 1: Buggy Spring Boot resilience primitives
    buggy = tmp_path / "spring_buggy"
    write_source(
        buggy,
        "AbsDeltaGuard.java",
        """
        public class AbsDeltaGuard {
            // @axiom
            // @ensures result >= 0
            public static int absDelta(int delta) {
                return Math.abs(delta);
            }
        }
        """,
    )
    write_source(
        buggy,
        "ExponentialBackoff.java",
        """
        public class ExponentialBackoff {
            // @axiom
            // @requires attempt >= 0 && attempt <= 35
            // @ensures result >= 1
            public static int delayUnits(int attempt) {
                return 1 << attempt;
            }
        }
        """,
    )
    write_source(
        buggy,
        "OptimisticLockVersion.java",
        """
        public class OptimisticLockVersion {
            // @axiom
            // @requires version >= 0
            // @ensures result > version
            public static int nextVersion(int version) {
                return version + 1;
            }
        }
        """,
    )

    res_bug = run_cli(["verify", str(buggy), "--format", "json"])
    assert res_bug.exit_code == 2, res_bug.combined_output
    p_bug = parse_json_output(res_bug)
    assert_v01_json_schema(p_bug, expect_ok=False, expected_count=3)
    assert_result_statuses(
        p_bug,
        {
            "absDelta": "refuted",
            "delayUnits": "refuted",
            "nextVersion": "refuted",
        },
    )

    # Phase 2: Repaired Spring Boot OrderSaga + resilience suite
    fixed = tmp_path / "spring_clean"
    write_source(
        fixed,
        "AbsDeltaGuard.java",
        """
        public class AbsDeltaGuard {
            // @axiom
            // @ensures result >= 0
            public static long absDeltaSafe(int delta) {
                long wide = (long) delta;
                if (wide < 0) {
                    return -wide;
                }
                return wide;
            }
        }
        """,
    )
    write_source(
        fixed,
        "ExponentialBackoff.java",
        """
        public class ExponentialBackoff {
            // @axiom
            // @requires attempt >= 0
            // @ensures result >= 1 && result <= 1024
            public static int delayUnitsCapped(int attempt) {
                int capped = attempt;
                if (capped > 10) {
                    capped = 10;
                }
                return 1 << capped;
            }
        }
        """,
    )
    write_source(
        fixed,
        "OptimisticLockVersion.java",
        """
        public class OptimisticLockVersion {
            // @axiom
            // @requires version >= 0 && version < 2147483647
            // @ensures result == version + 1 && result > version
            public static int nextVersionSafe(int version) {
                return Math.addExact(version, 1);
            }
        }
        """,
    )
    write_source(
        fixed,
        "OrderSaga.java",
        """
        public class OrderSaga {
            // States: 0=CREATED, 1=RESERVED, 2=PAID, 3=SHIPPED, 4=COMPLETED, 5=CANCELLED
            // @axiom
            // @requires state >= 0 && state <= 5 && target >= 0 && target <= 5
            // @ensures (state != 4 && state != 5) || result == state
            public static int transition(int state, int target) {
                if (state == 4 || state == 5) {
                    return state;
                }
                if (target == 5 || target == state + 1) {
                    return target;
                }
                return state;
            }
        }
        """,
    )

    extra = ["--native-check"] if has_compiler("javac") else []
    res_fix = run_cli(["verify", str(fixed), *extra, "--format", "json"])
    assert res_fix.exit_code == 0, res_fix.combined_output
    p_fix = parse_json_output(res_fix)
    assert_v01_json_schema(p_fix, expect_ok=True, expected_count=4)
    assert_result_statuses(
        p_fix,
        {
            "absDeltaSafe": "proved",
            "delayUnitsCapped": "proved",
            "nextVersionSafe": "proved",
            "transition": "proved",
        },
    )


def test_e2e_express_api_jwt_webhook_and_pagination_security(tmp_path: Path) -> None:
    # Phase 1: Buggy Express security middlewares
    buggy = tmp_path / "express_buggy"
    write_source(
        buggy,
        "webhookReplay.ts",
        """
        // @axiom
        // @mode safeint
        // @requires now >= 1000000 && now <= 2000000000 && ts >= 0 && ts <= 2000000000 && tol >= 0 && tol <= 300
        // @ensures !result || (ts >= now - tol && ts <= now + tol)
        export function acceptWebhookBuggy(now: number, ts: number, tol: number): boolean {
            return now - ts <= tol;
        }
        """,
    )
    write_source(
        buggy,
        "jwtClockSkew.ts",
        """
        // @axiom
        // @mode safeint
        // @requires now >= 1000 && now <= 2000000000 && nbf >= 0 && nbf <= 2000000000
        // @requires exp >= nbf && exp <= 2000000000 && skew >= 0 && skew <= 60
        // @ensures !result || (now + skew >= nbf && now - skew <= exp)
        export function jwtValidBuggy(now: number, nbf: number, exp: number, skew: number): boolean {
            return now - skew <= exp;
        }
        """,
    )
    res_bug = run_cli(["verify", str(buggy), "--format", "json"])
    assert res_bug.exit_code == 2, res_bug.combined_output
    p_bug = parse_json_output(res_bug)
    assert_v01_json_schema(p_bug, expect_ok=False, expected_count=2)
    assert_result_statuses(
        p_bug,
        {"acceptWebhookBuggy": "refuted", "jwtValidBuggy": "refuted"},
        exact_ids=True,
    )

    # Phase 2: Repaired Express API security suite
    fixed = tmp_path / "express_clean"
    write_source(
        fixed,
        "webhookReplay.ts",
        """
        // @axiom
        // @mode safeint
        // @requires now >= 1000000 && now <= 2000000000 && ts >= 0 && ts <= 2000000000 && tol >= 0 && tol <= 300
        // @ensures !result || (ts >= now - tol && ts <= now + tol)
        export function acceptWebhookSafe(now: number, ts: number, tol: number): boolean {
            return ts >= now - tol && ts <= now + tol;
        }
        """,
    )
    write_source(
        fixed,
        "jwtClockSkew.ts",
        """
        // @axiom
        // @mode safeint
        // @requires now >= 1000 && now <= 2000000000 && nbf >= 0 && nbf <= 2000000000
        // @requires exp >= nbf && exp <= 2000000000 && skew >= 0 && skew <= 60
        // @ensures !result || (now + skew >= nbf && now - skew <= exp)
        export function jwtValidSafe(now: number, nbf: number, exp: number, skew: number): boolean {
            return now + skew >= nbf && now - skew <= exp;
        }
        """,
    )
    write_source(
        fixed,
        "paginationCursor.ts",
        """
        // @axiom
        // @mode safeint
        // @requires total >= 0 && total <= 1000000 && offset >= 0 && offset <= 1000000 && limit >= 1 && limit <= 100
        // @ensures result >= 0 && result <= limit && (offset >= total || offset + result <= total)
        export function pageSliceLen(total: number, offset: number, limit: number): number {
            if (offset >= total) {
                return 0;
            }
            const remaining: number = total - offset;
            if (remaining < limit) {
                return remaining;
            }
            return limit;
        }
        """,
    )

    res_fix = run_cli(["verify", str(fixed), "--format", "json"])
    assert res_fix.exit_code == 0, res_fix.combined_output
    p_fix = parse_json_output(res_fix)
    assert_v01_json_schema(p_fix, expect_ok=True, expected_count=3)
    assert_result_statuses(
        p_fix,
        {
            "acceptWebhookSafe": "proved",
            "jwtValidSafe": "proved",
            "pageSliceLen": "proved",
        },
        exact_ids=True,
    )
