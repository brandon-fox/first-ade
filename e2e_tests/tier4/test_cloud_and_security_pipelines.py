"""Tier 4 — Real-World Scenario Module 4.5: Cloud Control Plane, Security, Cross-OS, ML & Audit (5 scenarios)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_platform_matrix,
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_source,
)


def test_e2e_cloud_native_raft_consensus_and_lease_control_plane(tmp_path: Path) -> None:
    clean = tmp_path / "control_plane"
    write_source(
        clean,
        "go/raft/raft_quorum.go",
        """
        package raft

        // @axiom
        // @requires n >= 1 && n <= 1000000
        // @ensures result * 2 > n && result <= n
        func RaftQuorum(n int64) int64 {
            return (n / 2) + 1
        }

        // @axiom
        // @requires currentTerm >= 0 && incomingTerm >= 0
        // @ensures result >= currentTerm && result >= incomingTerm
        func AdvanceTerm(currentTerm int64, incomingTerm int64) int64 {
            if incomingTerm > currentTerm {
                return incomingTerm
            }
            return currentTerm
        }
        """,
    )
    write_source(
        clean,
        "go/lease/lease_ttl.go",
        """
        package lease

        // @axiom
        // @requires nowNs >= 0 && nowNs <= 4000000000000000000 && ttlNs >= 1 && ttlNs <= 3600000000000
        // @ensures result > nowNs
        func LeaseDeadline(nowNs int64, ttlNs int64) int64 {
            return nowNs + ttlNs
        }
        """,
    )
    write_source(
        clean,
        "rust/conn_fsm.rs",
        """
        // 0=INIT, 1=OPEN, 2=CLOSING, 3=FAULTED (absorbing)
        // @axiom
        // @requires state >= 0 && state <= 3 && next_state >= 0 && next_state <= 3
        // @ensures state != 3 || result == 3
        pub fn step_conn_fsm(state: i32, next_state: i32) -> i32 {
            if state == 3 {
                return 3;
            }
            next_state
        }
        """,
    )
    write_source(
        clean,
        "ts/rate_limiter.ts",
        """
        // @axiom
        // @mode safeint
        // @requires tokens >= 0 && tokens <= cap && refill >= 0 && refill <= 10000 && cap >= 1 && cap <= 1000000
        // @ensures result >= 0 && result <= cap
        export function refillBucket(tokens: number, refill: number, cap: number): number {
            const sum: number = tokens + refill;
            if (sum > cap) {
                return cap;
            }
            return sum;
        }
        """,
    )

    res_ok = run_cli(["verify", str(clean), "--format", "json"])
    assert res_ok.exit_code == 0, res_ok.combined_output
    p_ok = parse_json_output(res_ok)
    assert_v01_json_schema(p_ok, expect_ok=True, expected_count=5)
    assert_result_statuses(
        p_ok,
        {
            "RaftQuorum": "proved",
            "AdvanceTerm": "proved",
            "LeaseDeadline": "proved",
            "step_conn_fsm": "proved",
            "refillBucket": "proved",
        },
        exact_ids=True,
    )

    # Inject stale-term acceptance & int64 deadline overflow regression
    write_source(
        clean,
        "go/raft/raft_quorum.go",
        """
        package raft

        // @axiom
        // @requires n >= 1 && n <= 1000000
        // @ensures result * 2 > n && result <= n
        func RaftQuorum(n int64) int64 {
            return (n / 2) + 1
        }

        // @axiom
        // @requires currentTerm >= 0 && incomingTerm >= 0
        // @ensures result >= currentTerm && result >= incomingTerm
        func AdvanceTerm(currentTerm int64, incomingTerm int64) int64 {
            return incomingTerm
        }
        """,
    )
    write_source(
        clean,
        "go/lease/lease_ttl.go",
        """
        package lease

        // @axiom
        // @requires nowNs >= 0 && ttlNs >= 1
        // @ensures result > nowNs
        func LeaseDeadline(nowNs int64, ttlNs int64) int64 {
            return nowNs + ttlNs
        }
        """,
    )

    res_reg = run_cli(["verify", str(clean), "--format", "json"])
    assert res_reg.exit_code == 2, res_reg.combined_output
    p_reg = parse_json_output(res_reg)
    assert_v01_json_schema(p_reg, expect_ok=False, expected_count=5)
    assert_result_statuses(
        p_reg,
        {
            "RaftQuorum": "proved",
            "AdvanceTerm": "refuted",
            "LeaseDeadline": "refuted",
            "step_conn_fsm": "proved",
            "refillBucket": "proved",
        },
        exact_ids=True,
    )


def test_e2e_security_tlv_packet_parser_and_crypto_nonce(tmp_path: Path) -> None:
    # Phase 1: Buggy security primitives across C, Rust, Java
    buggy = tmp_path / "sec_buggy"
    write_source(
        buggy,
        "c/tlv_parser.c",
        """
        #include <stdint.h>

        // @axiom
        // @ensures result <= frame_len
        uint32_t tlv_payload(uint32_t frame_len) {
            return frame_len - 8u;
        }
        """,
    )
    write_source(
        buggy,
        "rust/nonce_gen.rs",
        """
        // @axiom
        // @ensures result > counter
        pub fn next_nonce(counter: u32) -> u32 {
            counter.wrapping_add(1)
        }
        """,
    )
    write_source(
        buggy,
        "java/TenantRbac.java",
        """
        public class TenantRbac {
            // @axiom
            // @ensures !result || !suspended
            public static boolean canAccess(boolean suspended, boolean isSuperAdmin, boolean sameTenant) {
                if (isSuperAdmin) {
                    return true;
                }
                return !suspended && sameTenant;
            }
        }
        """,
    )

    res_bug = run_cli(["verify", str(buggy), "--profile", "release", "--format", "json"])
    assert res_bug.exit_code == 2, res_bug.combined_output
    p_bug = parse_json_output(res_bug)
    assert_v01_json_schema(p_bug, expect_ok=False, expected_count=3)
    assert_result_statuses(
        p_bug,
        {
            "tlv_payload": "refuted",
            "next_nonce": "refuted",
            "canAccess": "refuted",
        },
    )

    # Phase 2: Repaired bounds-checked TLV, monotonic nonce, suspension-first RBAC
    fixed = tmp_path / "sec_clean"
    write_source(
        fixed,
        "c/tlv_parser.c",
        """
        #include <stdint.h>

        // @axiom
        // @ensures result <= frame_len
        uint32_t tlv_payload(uint32_t frame_len) {
            if (frame_len < 8u) {
                return 0u;
            }
            return frame_len - 8u;
        }
        """,
    )
    write_source(
        fixed,
        "rust/nonce_gen.rs",
        """
        // @axiom
        // @requires counter < 4294967295
        // @ensures result > counter
        pub fn next_nonce(counter: u32) -> u32 {
            counter + 1
        }
        """,
    )
    write_source(
        fixed,
        "java/TenantRbac.java",
        """
        public class TenantRbac {
            // @axiom
            // @ensures !result || !suspended
            public static boolean canAccess(boolean suspended, boolean isSuperAdmin, boolean sameTenant) {
                if (suspended) {
                    return false;
                }
                return isSuperAdmin || sameTenant;
            }
        }
        """,
    )

    res_fix = run_cli(["verify", str(fixed), "--profile", "release", "--format", "json"])
    assert res_fix.exit_code == 0, res_fix.combined_output
    p_fix = parse_json_output(res_fix)
    assert_v01_json_schema(p_fix, expect_ok=True, expected_count=3)
    assert_result_statuses(
        p_fix,
        {
            "tlv_payload": "proved",
            "next_nonce": "proved",
            "canAccess": "proved",
        },
    )


def test_e2e_cross_os_path_and_crlf_framing_pipeline(tmp_path: Path) -> None:
    plats = "linux-x86_64,windows-x86_64"

    # Phase 1: POSIX-only path & LF sanitizer fails on Windows
    buggy_py = write_source(
        tmp_path,
        "phase1/upload_guard.py",
        """
        import os


        # @axiom
        # @requires sep == os.sep
        # @ensures result == False
        def reject_path_sep_posix_only(sep: str) -> bool:
            if sep == "/":
                return False
            return True


        # @axiom
        # @requires eol == os.linesep
        # @ensures result == True
        def accept_eol_lf_only(eol: str) -> bool:
            if eol == "\\n":
                return True
            return False
        """,
    )
    res_bug = run_cli(["verify", str(buggy_py), "--platform", plats, "--format", "json"])
    assert res_bug.exit_code == 2, res_bug.combined_output
    p_bug = parse_json_output(res_bug)
    assert_v01_json_schema(p_bug, expect_ok=False, expected_count=4)
    assert_platform_matrix(
        p_bug,
        "reject_path_sep_posix_only",
        {"linux-x86_64": "proved", "windows-x86_64": "refuted"},
    )
    assert_platform_matrix(
        p_bug,
        "accept_eol_lf_only",
        {"linux-x86_64": "proved", "windows-x86_64": "refuted"},
    )

    # Phase 2: Cross-OS normalized sanitizer + C framing + SMT-LIB2 string traversal invariant
    fixed = tmp_path / "phase2_cross_os"
    write_source(
        fixed,
        "upload_guard.py",
        """
        import os


        # @axiom
        # @requires sep == os.sep
        # @ensures result == False
        def reject_path_sep_portable(sep: str) -> bool:
            if sep == "/" or sep == "\\\\":
                return False
            return True


        # @axiom
        # @requires eol == os.linesep
        # @ensures result == True
        def accept_eol_portable(eol: str) -> bool:
            if eol == "\\n" or eol == "\\r\\n":
                return True
            return False
        """,
    )
    write_source(
        fixed,
        "framing.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires payload_len >= 0 && payload_len <= 4094 && eol_bytes >= 1 && eol_bytes <= 2
        // @ensures result >= payload_len && result <= 4096
        int32_t framed_len(int32_t payload_len, int32_t eol_bytes) {
            return payload_len + eol_bytes;
        }
        """,
    )
    smt_path = write_source(
        tmp_path,
        "path_policy.smt2",
        """
        ; @axiom no_traversal_or_drive_colon
        (declare-const p String)
        (assert (not (str.contains p "..")))
        (assert (not (str.contains p "\\")))
        (assert (not (str.contains p ":")))
        (assert (not (= p "CON")))
        ; @goal
        (assert (or (str.contains p "..") (str.contains p "\\") (str.contains p ":") (= p "CON")))
        """,
    )

    res_fix = run_cli(["verify", str(fixed), "--platform", plats, "--format", "json"])
    assert res_fix.exit_code == 0, res_fix.combined_output
    p_fix = parse_json_output(res_fix)
    assert_v01_json_schema(p_fix, expect_ok=True, expected_count=6)
    for fn in ("reject_path_sep_portable", "accept_eol_portable", "framed_len"):
        assert_platform_matrix(p_fix, fn, {"linux-x86_64": "proved", "windows-x86_64": "proved"})

    res_smt = run_cli(["verify", str(smt_path), "--format", "json"])
    assert res_smt.exit_code == 0, res_smt.combined_output
    p_smt = parse_json_output(res_smt)
    assert_v01_json_schema(p_smt, expect_ok=True, expected_count=1)
    assert_result_statuses(p_smt, {"no_traversal_or_drive_colon": "proved"}, exact_ids=True)


def test_e2e_ml_inference_router_and_supply_chain_allocation(tmp_path: Path) -> None:
    proj = tmp_path / "ml_supply"
    write_source(
        proj,
        "py/ml_router.py",
        """
        import icontract


        @icontract.require(
            lambda primary_pct, canary_pct, cost, budget: (
                0 <= primary_pct <= 100
                and 0 <= canary_pct <= 100
                and primary_pct + canary_pct <= 100
                and cost >= 0
                and budget >= 0
            )
        )
        @icontract.ensure(
            lambda primary_pct, canary_pct, cost, budget, result: (
                result[0] >= 0
                and primary_pct + canary_pct + result[0] == 100
                and (not result[1] or cost <= budget)
            )
        )
        def route_inference(primary_pct: int, canary_pct: int, cost: int, budget: int) -> tuple[int, bool]:
            fallback_pct = 100 - primary_pct - canary_pct
            admitted = cost <= budget
            return fallback_pct, admitted
        """,
    )
    write_source(
        proj,
        "go/ring/ring_buffer.go",
        """
        package ring

        // @axiom
        // @requires idx >= 0 && idx < cap && cap >= 1 && cap <= 1000000
        // @ensures result >= 0 && result < cap
        func NextSlot(idx int64, cap int64) int64 {
            next := idx + 1
            if next >= cap {
                return 0
            }
            return next
        }
        """,
    )
    write_source(
        proj,
        "ts/inventory_alloc.ts",
        """
        // @axiom
        // @mode safeint
        // @requires stock >= 0 && stock <= 1000000 && demand >= 0 && demand <= 1000000
        // @ensures result >= 0 && result <= stock && result <= demand
        export function allocateUnits(stock: number, demand: number): number {
            if (demand <= stock) {
                return demand;
            }
            return stock;
        }
        """,
    )

    res_ok = run_cli(["verify", str(proj), "--format", "json"])
    assert res_ok.exit_code == 0, res_ok.combined_output
    p_ok = parse_json_output(res_ok)
    assert_v01_json_schema(p_ok, expect_ok=True, expected_count=3)
    assert_result_statuses(
        p_ok,
        {
            "route_inference": "proved",
            "NextSlot": "proved",
            "allocateUnits": "proved",
        },
        exact_ids=True,
    )

    # Inject ring-buffer wraparound bug (`cap * 2` allows out-of-bounds index >= cap)
    write_source(
        proj,
        "go/ring/ring_buffer.go",
        """
        package ring

        // @axiom
        // @requires idx >= 0 && idx < cap && cap >= 1 && cap <= 1000000
        // @ensures result >= 0 && result < cap
        func NextSlot(idx int64, cap int64) int64 {
            return (idx + 1) % (cap * 2)
        }
        """,
    )
    res_bug = run_cli(["verify", str(proj), "--format", "json"])
    assert res_bug.exit_code == 2, res_bug.combined_output
    p_bug = parse_json_output(res_bug)
    assert_v01_json_schema(p_bug, expect_ok=False, expected_count=3)
    assert_result_statuses(
        p_bug,
        {
            "route_inference": "proved",
            "NextSlot": "refuted",
            "allocateUnits": "proved",
        },
        exact_ids=True,
    )


def test_e2e_fail_closed_honest_ceiling_mixed_audit(tmp_path: Path) -> None:
    audit_repo = tmp_path / "honest_audit"
    clean_core = audit_repo / "clean_core"

    # Clean provable core subdirectory
    write_source(
        clean_core,
        "core_math.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires a >= 0 && a <= 1000 && b >= 0 && b <= 1000
        // @ensures result == a + b
        int32_t core_add(int32_t a, int32_t b) { return a + b; }
        """,
    )
    write_source(
        clean_core,
        "core_py.py",
        """
        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda x, result: result == x + 1)
        def core_inc(x: int) -> int:
            return x + 1
        """,
    )

    # Unprovable / adversarial files in outer audit_repo
    write_source(
        audit_repo,
        "unprovable/hash_and_vac.py",
        """
        import hashlib

        import icontract


        @icontract.require(lambda x: x >= 0)
        @icontract.ensure(lambda result: result != "")
        def py_sha256_opaque(x: int) -> str:
            return hashlib.sha256(str(x).encode("utf-8")).hexdigest()


        @icontract.require(lambda x: x > 10)
        @icontract.require(lambda x: x < 5)
        @icontract.ensure(lambda result: result >= 0)
        def py_vacuous_chained(x: int) -> int:
            return x
        """,
    )
    write_source(
        audit_repo,
        "unprovable/no_ensures.rs",
        """
        // @axiom
        // @requires x >= 0
        pub fn rs_missing_ensures(x: i32) -> i32 {
            x + 1
        }
        """,
    )
    write_source(
        audit_repo,
        "unprovable/vacuous.smt2",
        """
        ; @axiom smt_contradiction
        (declare-const x Int)
        (assert (> x 10))
        (assert (< x 5))
        ; @goal
        (assert (not (= x 0)))
        """,
    )
    controller = write_source(
        tmp_path,
        "PlainController.java",
        """
        public class PlainController {
            public static int healthCheck() {
                return 200;
            }
        }
        """,
    )

    # Full audit fails closed with exit 2 and reports every axiom without short-circuiting
    res_full = run_cli(["verify", str(audit_repo), "--timeout", "1.0", "--format", "json"])
    assert res_full.exit_code == 2, res_full.combined_output
    p_full = parse_json_output(res_full)
    assert_v01_json_schema(p_full, expect_ok=False, expected_count=6)
    assert_result_statuses(
        p_full,
        {
            "core_add": "proved",
            "core_inc": "proved",
            "py_sha256_opaque": "unknown",
            "py_vacuous_chained": "vacuous",
            "rs_missing_ensures": "unknown",
            "smt_contradiction": "vacuous",
        },
        exact_ids=True,
    )

    # Contractless Java controller standalone -> EMPTY (exit 2)
    res_ctrl = run_cli(["verify", str(controller), "--format", "json"])
    assert res_ctrl.exit_code == 2, res_ctrl.combined_output
    p_ctrl = parse_json_output(res_ctrl)
    assert p_ctrl == {"ok": False, "results": []}

    # Isolating clean_core subdirectory passes cleanly with exit 0
    res_core = run_cli(["verify", str(clean_core), "--format", "json"])
    assert res_core.exit_code == 0, res_core.combined_output
    p_core = parse_json_output(res_core)
    assert_v01_json_schema(p_core, expect_ok=True, expected_count=2)
    assert_result_statuses(p_core, {"core_add": "proved", "core_inc": "proved"}, exact_ids=True)
