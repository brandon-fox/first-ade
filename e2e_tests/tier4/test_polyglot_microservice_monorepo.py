"""Tier 4 — Real-World Scenario Module 4.1: Polyglot Microservice Monorepo & Subprocess CI Gate (2 scenarios)."""

from __future__ import annotations

from pathlib import Path

from e2e_tests.conftest import (
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    run_cli_subprocess,
    write_source,
)


def test_e2e_polyglot_microservice_monorepo_clean_and_injected_regression(tmp_path: Path) -> None:
    repo = tmp_path / "monorepo"

    # Non-code project files & build/vendor dirs that must be ignored during dir discovery
    write_source(repo, "README.md", "# Polyglot Payments Monorepo\n")
    write_source(repo, "docker-compose.yml", "version: '3.9'\nservices: {}\n")
    write_source(repo, "node_modules/left-pad/bad.ts", "export function broken( { }\n")
    write_source(repo, "target/release/bad.rs", "pub fn broken( -> i32 {\n")
    write_source(repo, "__pycache__/bad.py", "def broken(:\n")

    # 7 polyglot services
    write_source(
        repo,
        "services/ledger-java/LedgerTransferService.java",
        """
        public class LedgerTransferService {
            // @axiom
            // @requires src >= 0 && src <= 1000000000 && dst >= 0 && dst <= 1000000000 && amt >= 0 && amt <= src
            // @ensures result >= 0 && result + (dst + amt) == src + dst
            public static long debitSource(long src, long dst, long amt) {
                return src - amt;
            }
        }
        """,
    )
    ts_fee = write_source(
        repo,
        "services/webhooks-ts/feeSettlement.ts",
        """
        // @axiom
        // @mode safeint
        // @requires gross >= 100 && gross <= 100000000 && fee >= 0 && fee <= gross
        // @ensures result >= 0 && result <= gross && result + fee == gross
        export function netAfterFee(gross: number, fee: number): number {
            return gross - fee;
        }
        """,
    )
    write_source(
        repo,
        "services/quota-go/quota.go",
        """
        package quota

        // @axiom
        // @requires used >= 0 && used <= 1000000 && req >= 0 && req <= 1000000 && limit >= 0 && limit <= 2000000
        // @ensures !result || used + req <= limit
        func AdmitTenant(used int64, req int64, limit int64) bool {
            return used + req <= limit
        }
        """,
    )
    write_source(
        repo,
        "services/dma-rust/frame.rs",
        """
        // @axiom
        // @ensures !result || (offset <= cap && len <= cap - offset)
        pub fn frame_in_bounds(offset: usize, len: usize, cap: usize) -> bool {
            offset <= cap && len <= cap - offset
        }
        """,
    )
    write_source(
        repo,
        "services/sensor-c/sensor.c",
        """
        #include <stdint.h>

        // @axiom
        // @requires raw >= 0 && raw <= 4095 && offset >= -500 && offset <= 500
        // @ensures result >= 0 && result <= 4095
        int64_t calibrate_adc(int64_t raw, int64_t offset) {
            int64_t v = raw + offset;
            if (v < 0) {
                return 0;
            }
            if (v > 4095) {
                return 4095;
            }
            return v;
        }
        """,
    )
    write_source(
        repo,
        "services/escrow-py/escrow_check.py",
        """
        import icontract


        @icontract.require(lambda buyer, seller, amount: buyer >= 0 and seller >= 0 and amount >= 0)
        @icontract.ensure(
            lambda buyer, seller, result: (
                result[0] >= 0 and result[1] >= 0 and result[0] + result[1] == buyer + seller
            )
        )
        def escrow_transfer(buyer: int, seller: int, amount: int) -> tuple[int, int]:
            if amount == 0 or amount > buyer:
                return buyer, seller
            return buyer - amount, seller + amount
        """,
    )
    write_source(
        repo,
        "specs/protocol/commit_safety.smt2",
        """
        ; @axiom atomic_commit_safety
        (declare-const prepared_a Bool)
        (declare-const prepared_b Bool)
        (declare-const committed Bool)
        (assert (= committed (and prepared_a prepared_b)))
        ; @goal
        (assert (and committed (or (not prepared_a) (not prepared_b))))
        """,
    )

    # Phase 1: Clean monorepo verification (run twice for deterministic order)
    r1 = run_cli(["verify", str(repo), "--format", "json"])
    r2 = run_cli(["verify", str(repo), "--format", "json"])
    assert r1.exit_code == 0, r1.combined_output
    assert r2.exit_code == 0, r2.combined_output
    p1 = parse_json_output(r1, require_clean_stderr=True)
    p2 = parse_json_output(r2, require_clean_stderr=True)
    rows1 = assert_v01_json_schema(p1, expect_ok=True, expected_count=7)
    rows2 = assert_v01_json_schema(p2, expect_ok=True, expected_count=7)
    assert [r["axiom_id"] for r in rows1] == [r["axiom_id"] for r in rows2]
    assert_result_statuses(
        p1,
        {
            "debitSource": "proved",
            "netAfterFee": "proved",
            "AdmitTenant": "proved",
            "frame_in_bounds": "proved",
            "calibrate_adc": "proved",
            "escrow_transfer": "proved",
            "atomic_commit_safety": "proved",
        },
    )

    # Phase 2: Inject a 1-cent fee dust leak in webhooks-ts
    write_source(
        repo,
        "services/webhooks-ts/feeSettlement.ts",
        """
        // @axiom
        // @mode safeint
        // @requires gross >= 100 && gross <= 100000000 && fee >= 0 && fee <= gross
        // @ensures result >= 0 && result <= gross && result + fee == gross
        export function netAfterFee(gross: number, fee: number): number {
            return gross - fee - 1;
        }
        """,
    )
    assert ts_fee.exists()

    r_reg = run_cli(["verify", str(repo), "--format", "json"])
    assert r_reg.exit_code == 2, r_reg.combined_output
    p_reg = parse_json_output(r_reg, require_clean_stderr=True)
    assert_v01_json_schema(p_reg, expect_ok=False, expected_count=7)
    assert_result_statuses(
        p_reg,
        {
            "debitSource": "proved",
            "netAfterFee": "refuted",
            "AdmitTenant": "proved",
            "frame_in_bounds": "proved",
            "calibrate_adc": "proved",
            "escrow_transfer": "proved",
            "atomic_commit_safety": "proved",
        },
    )


def test_e2e_ci_pipeline_gate_real_subprocess(tmp_path: Path) -> None:
    repo = tmp_path / "ci_repo"
    readme = write_source(repo, "README.md", "# CI Repo\n")
    write_source(
        repo,
        "java/GateLedger.java",
        """
        public class GateLedger {
            // @axiom
            // @requires bal >= 0 && bal <= 1000000 && amt >= 0 && amt <= bal
            // @ensures result >= 0 && result == bal - amt
            public static long withdraw(long bal, long amt) {
                return bal - amt;
            }
        }
        """,
    )
    write_source(
        repo,
        "ts/fee.ts",
        """
        // @axiom
        // @mode safeint
        // @requires price >= 0 && price <= 1000000 && discount >= 0 && discount <= price
        // @ensures result >= 0 && result <= price
        export function netPrice(price: number, discount: number): number {
            return price - discount;
        }
        """,
    )
    write_source(
        repo,
        "go/quota.go",
        """
        package quota

        // @axiom
        // @requires cur >= 0 && cur <= 10000 && add >= 0 && add <= 10000
        // @ensures result >= cur && result == cur + add
        func AddUnits(cur int64, add int64) int64 {
            return cur + add
        }
        """,
    )
    write_source(
        repo,
        "c/parser.c",
        """
        #include <stdint.h>

        // @axiom
        // @ensures result <= frame_len
        uint32_t payload_size(uint32_t frame_len) {
            if (frame_len < 8u) {
                return 0u;
            }
            return frame_len - 8u;
        }
        """,
    )

    # Step 1: Clean repo subprocess gate -> exit 0
    r_clean = run_cli_subprocess(["verify", str(repo), "--format", "json"])
    assert r_clean.exit_code == 0, r_clean.combined_output
    p_clean = parse_json_output(r_clean, require_clean_stderr=True)
    assert_v01_json_schema(p_clean, expect_ok=True, expected_count=4)

    # Step 2: Multi-platform release gate on clean repo -> exit 0 (4 * 3 = 12 rows)
    r_mat = run_cli_subprocess(
        [
            "verify",
            str(repo),
            "--platform",
            "linux-x86_64,windows-x86_64,wasm32",
            "--format",
            "json",
        ]
    )
    assert r_mat.exit_code == 0, r_mat.combined_output
    p_mat = parse_json_output(r_mat, require_clean_stderr=True)
    assert_v01_json_schema(p_mat, expect_ok=True, expected_count=12)

    # Step 3: Direct unsupported artifact -> real process exit 1
    r_md = run_cli_subprocess(["verify", str(readme), "--format", "json"])
    assert r_md.exit_code == 1, r_md.combined_output
    assert r_md.stderr.strip() != ""

    # Step 4: Inject unsigned underflow bug in c/parser.c -> real process exit 2
    write_source(
        repo,
        "c/parser.c",
        """
        #include <stdint.h>

        // @axiom
        // @ensures result <= frame_len
        uint32_t payload_size(uint32_t frame_len) {
            return frame_len - 8u;
        }
        """,
    )
    r_bug = run_cli_subprocess(["verify", str(repo), "--format", "json"])
    assert r_bug.exit_code == 2, r_bug.combined_output
    p_bug = parse_json_output(r_bug, require_clean_stderr=True)
    assert_v01_json_schema(p_bug, expect_ok=False, expected_count=4)
    assert_result_statuses(p_bug, {"payload_size": "refuted"})

    # Step 5: Corrupt syntax in go/quota.go -> real process exit 1, stdout empty
    write_source(repo, "go/quota.go", "package quota\n// @axiom\nfunc Broken(x int64 {\n")
    r_syn = run_cli_subprocess(["verify", str(repo), "--format", "json"])
    assert r_syn.exit_code == 1, r_syn.combined_output
    assert r_syn.stdout == ""
    assert r_syn.stderr.strip() != ""
