"""End-to-end verification and live native counterexample replay for all `examples/` files."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

from first_ade.ports import AxiomResult, VerdictStatus, VerificationOptions
from first_ade.provers.polyglot.ir import Language
from first_ade.provers.polyglot.parsers import parse_polyglot_source
from first_ade.provers.registry import ProverRegistry

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLES_DIR = REPO_ROOT / "examples"


def _status_map(results: list[AxiomResult]) -> dict[str, VerdictStatus]:
    return {row.axiom_id: row.status for row in results}


def _run(cmd: list[str], *, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd is not None else None,
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30.0,
        check=False,
    )


class TestExamplesZ3Verdicts:
    def test_java_examples_verdicts(self) -> None:
        reg = ProverRegistry()
        assert _status_map(reg.verify(EXAMPLES_DIR / "java" / "OrderSaga.java")) == {
            "transition": VerdictStatus.PROVED,
            "refundAfterCancelBuggy": VerdictStatus.REFUTED,
        }
        assert _status_map(reg.verify(EXAMPLES_DIR / "java" / "ResilienceBackoff.java")) == {
            "delayUnitsCapped": VerdictStatus.PROVED,
            "delayUnitsBuggy": VerdictStatus.REFUTED,
            "absDeltaBuggy": VerdictStatus.REFUTED,
            "absDeltaSafe": VerdictStatus.PROVED,
            "nextVersionSafe": VerdictStatus.PROVED,
        }
        assert _status_map(reg.verify(EXAMPLES_DIR / "java" / "ThreeLegClearing.java")) == {
            "merchantPayout": VerdictStatus.PROVED,
        }

    def test_typescript_and_javascript_examples_verdicts(self) -> None:
        reg = ProverRegistry()
        assert _status_map(reg.verify(EXAMPLES_DIR / "typescript" / "checkout_safeint.ts")) == {
            "computeCheckoutSafeInt": VerdictStatus.PROVED,
            "incCentsBuggySafeInt": VerdictStatus.REFUTED,
        }
        assert _status_map(reg.verify(EXAMPLES_DIR / "typescript" / "fp64_traps.ts")) == {
            "clampNaiveFp64": VerdictStatus.REFUTED,
            "clampSafeFp64": VerdictStatus.PROVED,
            "negZeroIdentityCheck": VerdictStatus.REFUTED,
            "addTenthDecimalBuggy": VerdictStatus.REFUTED,
        }
        assert _status_map(reg.verify(EXAMPLES_DIR / "typescript" / "webhook_auth.ts")) == {
            "acceptWebhook": VerdictStatus.PROVED,
            "addSnowflake": VerdictStatus.PROVED,
            "truncDivBig": VerdictStatus.PROVED,
        }
        assert _status_map(reg.verify(EXAMPLES_DIR / "typescript" / "discount.js")) == {
            "applyDiscount": VerdictStatus.PROVED,
        }

        # Confirm trailing comma unit case parses cleanly via TS frontend
        src = (EXAMPLES_DIR / "typescript" / "checkout_safeint.ts").read_text(encoding="utf-8")
        assert len(parse_polyglot_source(src, language=Language.TYPESCRIPT)) == 2

    def test_go_examples_verdicts(self) -> None:
        reg = ProverRegistry()
        assert _status_map(reg.verify(EXAMPLES_DIR / "go" / "lease" / "lease_ttl.go")) == {
            "LeaseDeadline": VerdictStatus.PROVED,
            "LeaseDeadlineBuggy": VerdictStatus.REFUTED,
            "ShiftPanicBuggy": VerdictStatus.REFUTED,
            "TruncRemParity": VerdictStatus.PROVED,
        }
        assert _status_map(reg.verify(EXAMPLES_DIR / "go" / "raft" / "raft_consensus.go")) == {
            "RaftQuorum": VerdictStatus.PROVED,
            "AdvanceTerm": VerdictStatus.PROVED,
            "AdvanceTermBuggy": VerdictStatus.REFUTED,
        }
        assert _status_map(reg.verify(EXAMPLES_DIR / "go" / "ring" / "ring_buffer.go")) == {
            "NextSlot": VerdictStatus.PROVED,
            "NextSlotBuggy": VerdictStatus.REFUTED,
        }

    def test_rust_examples_debug_vs_release_profiles(self) -> None:
        debug_reg = ProverRegistry(VerificationOptions(platforms=("linux-x86_64",), profile="debug"))
        release_reg = ProverRegistry(VerificationOptions(platforms=("linux-x86_64",), profile="release"))

        dma_path = EXAMPLES_DIR / "rust" / "dma_bounds.rs"
        assert _status_map(debug_reg.verify(dma_path)) == {
            "dma_in_bounds_unchecked": VerdictStatus.REFUTED,
            "dma_in_bounds_safe": VerdictStatus.PROVED,
            "wrapping_tick": VerdictStatus.REFUTED,
            "checked_add_or_max": VerdictStatus.PROVED,
            "saturating_add_nonneg": VerdictStatus.PROVED,
        }
        # In release mode: `dma_in_bounds_unchecked` wraps silently and stays REFUTED against u64 spec,
        # while `wrapping_tick` (`x + 1 == x.wrapping_add(1)`) becomes PROVED in wrapping arithmetic!
        assert _status_map(release_reg.verify(dma_path)) == {
            "dma_in_bounds_unchecked": VerdictStatus.REFUTED,
            "dma_in_bounds_safe": VerdictStatus.PROVED,
            "wrapping_tick": VerdictStatus.PROVED,
            "checked_add_or_max": VerdictStatus.PROVED,
            "saturating_add_nonneg": VerdictStatus.PROVED,
        }

        nonce_path = EXAMPLES_DIR / "rust" / "nonce_and_fsm.rs"
        expected_nonce = {
            "next_nonce_safe": VerdictStatus.PROVED,
            "next_nonce_wrap_buggy": VerdictStatus.REFUTED,
            "step_conn_fsm": VerdictStatus.PROVED,
            "div_min_trap": VerdictStatus.REFUTED,
        }
        assert _status_map(debug_reg.verify(nonce_path)) == expected_nonce
        # `div_min_trap` still panics (`i32::MIN / -1`) even in Rust release profile!
        assert _status_map(release_reg.verify(nonce_path)) == expected_nonce

    def test_c_cpp_examples_verdicts(self) -> None:
        reg = ProverRegistry()
        assert _status_map(reg.verify(EXAMPLES_DIR / "c_cpp" / "tlv_parser.c")) == {
            "tlv_payload_buggy": VerdictStatus.REFUTED,
            "tlv_payload_safe": VerdictStatus.PROVED,
        }
        assert _status_map(reg.verify(EXAMPLES_DIR / "c_cpp" / "q16_fixed_point.c")) == {
            "combine_torque_buggy": VerdictStatus.REFUTED,
            "combine_torque_sat": VerdictStatus.PROVED,
            "scale_adc_ub_min_div": VerdictStatus.REFUTED,
        }
        assert _status_map(reg.verify(EXAMPLES_DIR / "c_cpp" / "clinical_pump.cpp")) == {
            "total_infusion_buggy": VerdictStatus.REFUTED,
            "total_infusion_safe": VerdictStatus.PROVED,
            "widen_sensor": VerdictStatus.PROVED,
        }

    def test_python_and_smt2_examples_verdicts(self) -> None:
        default_reg = ProverRegistry()
        assert _status_map(default_reg.verify(EXAMPLES_DIR / "python" / "ml_energy_aviation.py")) == {
            "post_ledger_entry": VerdictStatus.PROVED,
            "route_inference": VerdictStatus.PROVED,
        }

        poly_py_reg = ProverRegistry(VerificationOptions(platforms=("linux-x86_64",)))
        assert _status_map(poly_py_reg.verify(EXAMPLES_DIR / "python" / "divmod_parity.py")) == {
            "floor_div_pos_neg": VerdictStatus.PROVED,
            "floor_mod_neg_pos": VerdictStatus.PROVED,
            "portable_bucket": VerdictStatus.PROVED,
        }

        os_reg = ProverRegistry(VerificationOptions(platforms=("linux-x86_64", "windows-x86_64")))
        assert _status_map(os_reg.verify(EXAMPLES_DIR / "python" / "cross_os_paths.py")) == {
            "reject_sep_posix_only@linux-x86_64": VerdictStatus.PROVED,
            "reject_sep_posix_only@windows-x86_64": VerdictStatus.REFUTED,
            "reject_sep_portable@linux-x86_64": VerdictStatus.PROVED,
            "reject_sep_portable@windows-x86_64": VerdictStatus.PROVED,
            "accept_eol_lf_only@linux-x86_64": VerdictStatus.PROVED,
            "accept_eol_lf_only@windows-x86_64": VerdictStatus.REFUTED,
            "accept_eol_portable@linux-x86_64": VerdictStatus.PROVED,
            "accept_eol_portable@windows-x86_64": VerdictStatus.PROVED,
        }

        assert _status_map(default_reg.verify(EXAMPLES_DIR / "smt2" / "protocol_safety.smt2")) == {
            "escrow_conservation": VerdictStatus.PROVED,
            "quorum_intersection": VerdictStatus.PROVED,
            "bv32_mask_bounds": VerdictStatus.PROVED,
        }
        assert _status_map(default_reg.verify(EXAMPLES_DIR / "smt2" / "fail_closed_verdicts.smt2")) == {
            "refuted_off_by_one": VerdictStatus.REFUTED,
            "vacuous_contradiction": VerdictStatus.VACUOUS,
            "proved_triangle_ineq": VerdictStatus.PROVED,
        }

    def test_cross_platform_divergence_examples_across_all_10_platforms(self) -> None:
        all_reg = ProverRegistry(VerificationOptions(platforms=("all",)))
        statuses = _status_map(all_reg.verify(EXAMPLES_DIR / "platforms"))

        # 1. LP64 (64-bit long) vs LLP64/ILP32 (32-bit long)
        for plat in ("linux-x86_64", "linux-arm64", "macos-arm64", "s390x"):
            assert statuses[f"add_counter@{plat}"] is VerdictStatus.PROVED
            assert statuses[f"long_byte_width@{plat}"] is VerdictStatus.PROVED
        for plat in ("windows-x86_64", "wasm32", "embedded-arm32", "mips-be"):
            assert statuses[f"add_counter@{plat}"] is VerdictStatus.REFUTED
            assert statuses[f"long_byte_width@{plat}"] is VerdictStatus.REFUTED

        # 2. C plain `char` signedness
        for plat in ("linux-arm64", "embedded-arm32", "s390x"):
            assert statuses[f"is_nonneg_char@{plat}"] is VerdictStatus.PROVED
        for plat in ("linux-x86_64", "macos-arm64", "windows-x86_64", "wasm32", "mips-be"):
            assert statuses[f"is_nonneg_char@{plat}"] is VerdictStatus.REFUTED
        for plat in ("linux-x86_64", "linux-arm64", "windows-x86_64", "embedded-arm32"):
            assert statuses[f"portable_byte_value@{plat}"] is VerdictStatus.PROVED

        # 3. Y2038 32-bit vs 64-bit time_t
        for plat in ("linux-x86_64", "linux-arm64", "macos-arm64", "windows-x86_64", "wasm32", "s390x"):
            assert statuses[f"advance_one_day@{plat}"] is VerdictStatus.PROVED
        for plat in ("embedded-arm32", "mips-be"):
            assert statuses[f"advance_one_day@{plat}"] is VerdictStatus.REFUTED

        # 4. Endianness (little vs big endian)
        for plat in ("linux-x86_64", "linux-arm64", "macos-arm64", "windows-x86_64", "wasm32", "embedded-arm32"):
            assert statuses[f"decode_ne_u16@{plat}"] is VerdictStatus.PROVED
            assert statuses[f"decode_be_u16_portable@{plat}"] is VerdictStatus.PROVED
        for plat in ("s390x", "mips-be"):
            assert statuses[f"decode_ne_u16@{plat}"] is VerdictStatus.REFUTED
            assert statuses[f"decode_be_u16_portable@{plat}"] is VerdictStatus.PROVED

        # 5. Rust 32-bit vs 64-bit usize and Go 32-bit vs 64-bit int
        for plat in ("linux-x86_64", "linux-arm64", "macos-arm64", "windows-x86_64", "s390x"):
            assert statuses[f"index_within_4gb@{plat}"] is VerdictStatus.PROVED
            assert statuses[f"Exceeds32BitQuota@{plat}"] is VerdictStatus.PROVED
            assert statuses[f"SafeInt64Quota@{plat}"] is VerdictStatus.PROVED
        for plat in ("wasm32", "embedded-arm32", "mips-be"):
            assert statuses[f"index_within_4gb@{plat}"] is VerdictStatus.REFUTED
            assert statuses[f"Exceeds32BitQuota@{plat}"] is VerdictStatus.REFUTED
            assert statuses[f"SafeInt64Quota@{plat}"] is VerdictStatus.PROVED


class TestExamplesNativeCheckAndCounterexampleReplay:
    @pytest.mark.parametrize(
        ("tool", "rel_path", "platform"),
        [
            ("javac", "java/OrderSaga.java", "jvm"),
            ("javac", "java/ResilienceBackoff.java", "jvm"),
            ("javac", "java/ThreeLegClearing.java", "jvm"),
            ("node", "typescript/checkout_safeint.ts", "node-v8"),
            ("node", "typescript/fp64_traps.ts", "node-v8"),
            ("node", "typescript/webhook_auth.ts", "node-v8"),
            ("node", "typescript/discount.js", "node-v8"),
            ("go", "go/lease/lease_ttl.go", "linux-x86_64"),
            ("go", "go/raft/raft_consensus.go", "linux-x86_64"),
            ("go", "go/ring/ring_buffer.go", "linux-x86_64"),
            ("go", "platforms/wasm32_go_int/quota.go", "linux-x86_64"),
            ("rustc", "rust/dma_bounds.rs", "linux-x86_64"),
            ("rustc", "rust/nonce_and_fsm.rs", "linux-x86_64"),
            ("rustc", "platforms/endian_wire.rs", "linux-x86_64"),
            ("rustc", "platforms/wasm32_usize.rs", "linux-x86_64"),
            ("gcc", "c_cpp/tlv_parser.c", "linux-x86_64"),
            ("gcc", "c_cpp/q16_fixed_point.c", "linux-x86_64"),
            ("gcc", "platforms/lp64_vs_llp64_long.c", "linux-x86_64"),
            ("gcc", "platforms/char_signedness.c", "linux-x86_64"),
            ("gcc", "platforms/y2038_time_t.c", "linux-x86_64"),
            ("g++", "c_cpp/clinical_pump.cpp", "linux-x86_64"),
            ("python3", "python/ml_energy_aviation.py", None),
            ("python3", "python/divmod_parity.py", "linux-x86_64"),
            ("python3", "python/cross_os_paths.py", "linux-x86_64"),
        ],
    )
    def test_native_check_succeeds_for_every_compilable_example(
        self, tool: str, rel_path: str, platform: str | None
    ) -> None:
        if tool == "gcc" and shutil.which("gcc") is None and shutil.which("clang") is None:
            pytest.skip("Neither gcc nor clang found on PATH")
        elif tool == "g++" and shutil.which("g++") is None and shutil.which("clang++") is None:
            pytest.skip("Neither g++ nor clang++ found on PATH")
        elif tool not in ("gcc", "g++") and shutil.which(tool) is None:
            pytest.skip(f"Tool {tool!r} not found on PATH")

        opts = VerificationOptions(
            platforms=(platform,) if platform is not None else (),
            native_check=True,
        )
        results = ProverRegistry(opts).verify(EXAMPLES_DIR / rel_path)
        assert results

    def test_live_replay_java_counterexamples(self, tmp_path: Path) -> None:
        javac = shutil.which("javac")
        java = shutil.which("java")
        if javac is None or java is None:
            pytest.skip("javac/java not available on PATH")

        shutil.copy2(EXAMPLES_DIR / "java" / "ResilienceBackoff.java", tmp_path / "ResilienceBackoff.java")
        driver = tmp_path / "ReplayJava.java"
        driver.write_text(
            "public class ReplayJava {\n"
            "    public static void main(String[] args) {\n"
            "        int absMin = ResilienceBackoff.absDeltaBuggy(Integer.MIN_VALUE);\n"
            "        int shift31 = ResilienceBackoff.delayUnitsBuggy(31);\n"
            '        System.out.println(absMin + "," + shift31);\n'
            "    }\n"
            "}\n",
            encoding="utf-8",
        )
        comp = _run([javac, "ResilienceBackoff.java", "ReplayJava.java"], cwd=tmp_path)
        assert comp.returncode == 0, comp.stderr
        run = _run([java, "-cp", str(tmp_path), "ReplayJava"])
        assert run.returncode == 0, run.stderr
        assert run.stdout.strip() == "-2147483648,-2147483648"

    def test_live_replay_node_ts_counterexamples(self, tmp_path: Path) -> None:
        node = shutil.which("node")
        if node is None:
            pytest.skip("node not available on PATH")

        driver = tmp_path / "replay_node.cjs"
        driver.write_text(
            "const fs = require('node:fs');\n"
            "const { stripTypeScriptTypes } = require('node:module');\n"
            "const fpSrc = stripTypeScriptTypes(fs.readFileSync(process.argv[2], 'utf8'))\n"
            "    .replace(/export function /g, 'function ');\n"
            "const safeSrc = stripTypeScriptTypes(fs.readFileSync(process.argv[3], 'utf8'))\n"
            "    .replace(/export function /g, 'function ');\n"
            "const fpJs = process.argv[4] + '/fp64_traps.cjs';\n"
            "const safeJs = process.argv[4] + '/checkout_safeint.cjs';\n"
            "fs.writeFileSync(fpJs, fpSrc + '\\nmodule.exports = { clampNaiveFp64, negZeroIdentityCheck, "
            "addTenthDecimalBuggy };\\n');\n"
            "fs.writeFileSync(safeJs, safeSrc + '\\nmodule.exports = { incCentsBuggySafeInt };\\n');\n"
            "const fp = require(fpJs);\n"
            "const safe = require(safeJs);\n"
            "const nanOk = Number.isNaN(fp.clampNaiveFp64(NaN));\n"
            "const negZeroOk = fp.negZeroIdentityCheck(-0) === false;\n"
            "const decOk = fp.addTenthDecimalBuggy(0.1, 0.2) !== 0.3;\n"
            "const overflowVal = safe.incCentsBuggySafeInt(Number.MAX_SAFE_INTEGER);\n"
            "const safeIntOk = !Number.isSafeInteger(overflowVal) && "
            "safe.incCentsBuggySafeInt(overflowVal) === overflowVal;\n"
            "if (!(nanOk && negZeroOk && decOk && safeIntOk)) process.exit(1);\n"
            "console.log('REPLAY_OK');\n",
            encoding="utf-8",
        )
        run = _run(
            [
                node,
                str(driver),
                str(EXAMPLES_DIR / "typescript" / "fp64_traps.ts"),
                str(EXAMPLES_DIR / "typescript" / "checkout_safeint.ts"),
                str(tmp_path),
            ]
        )
        assert run.returncode == 0, run.stderr + run.stdout
        assert run.stdout.strip() == "REPLAY_OK"

    def test_live_replay_go_counterexamples_and_panic(self, tmp_path: Path) -> None:
        go_bin = shutil.which("go")
        if go_bin is None:
            pytest.skip("go not available on PATH")

        lease_dir = tmp_path / "lease"
        lease_dir.mkdir()
        shutil.copy2(EXAMPLES_DIR / "go" / "lease" / "lease_ttl.go", lease_dir / "lease_ttl.go")
        (tmp_path / "go.mod").write_text("module replaygo\n\ngo 1.21\n", encoding="utf-8")
        (tmp_path / "main.go").write_text(
            'package main\n\nimport (\n\t"fmt"\n\t"math"\n\t"replaygo/lease"\n)\n\n'
            "func main() {\n"
            "\twrapped := lease.LeaseDeadlineBuggy(math.MaxInt64, 1)\n"
            "\trem := lease.TruncRemParity(-7, 2)\n"
            '\tfmt.Printf("%d,%d\\n", wrapped, rem)\n'
            "\t// Trigger exact negative-shift panic caught by Z3\n"
            "\t_ = lease.ShiftPanicBuggy(1, -1)\n"
            "}\n",
            encoding="utf-8",
        )
        run = _run([go_bin, "run", "."], cwd=tmp_path)
        assert run.returncode != 0
        assert "-9223372036854775808,-1" in run.stdout
        assert "negative shift" in (run.stderr + run.stdout).lower()

    def test_live_replay_rust_debug_panic_vs_release_wrap_and_div_min(self, tmp_path: Path) -> None:
        rustc = shutil.which("rustc")
        if rustc is None:
            pytest.skip("rustc not available on PATH")

        dma_path = EXAMPLES_DIR / "rust" / "dma_bounds.rs"
        nonce_path = EXAMPLES_DIR / "rust" / "nonce_and_fsm.rs"
        driver = tmp_path / "driver.rs"
        driver.write_text(
            f'#[path = "{dma_path.as_posix()}"]\nmod dma_bounds;\n'
            f'#[path = "{nonce_path.as_posix()}"]\nmod nonce_and_fsm;\n'
            "fn main() {\n"
            "    let mode = std::env::args().nth(1).unwrap_or_default();\n"
            '    if mode == "wrap_tick" {\n'
            '        println!("{}", dma_bounds::wrapping_tick(u32::MAX));\n'
            '    } else if mode == "dma_wrap" {\n'
            '        println!("{}", dma_bounds::dma_in_bounds_unchecked(u32::MAX, 1, 10));\n'
            '    } else if mode == "div_min" {\n'
            '        println!("{}", nonce_and_fsm::div_min_trap(i32::MIN, -1));\n'
            "    }\n"
            "}\n",
            encoding="utf-8",
        )
        dbg_bin = tmp_path / "dbg_bin"
        rel_bin = tmp_path / "rel_bin"
        assert _run([rustc, "-C", "debug-assertions=on", str(driver), "-o", str(dbg_bin)]).returncode == 0
        assert _run([rustc, "-O", str(driver), "-o", str(rel_bin)]).returncode == 0

        # Debug panics on wrapping_tick(u32::MAX), release returns 0!
        dbg_tick = _run([str(dbg_bin), "wrap_tick"])
        rel_tick = _run([str(rel_bin), "wrap_tick"])
        assert dbg_tick.returncode != 0
        assert "overflow" in dbg_tick.stderr.lower()
        assert rel_tick.returncode == 0 and rel_tick.stdout.strip() == "0"

        # Release dma_in_bounds_unchecked(u32::MAX, 1, 10) wraps to 0 <= 10 -> true!
        rel_dma = _run([str(rel_bin), "dma_wrap"])
        assert rel_dma.returncode == 0 and rel_dma.stdout.strip() == "true"

        # Both debug AND release panic on div_min_trap(i32::MIN, -1)!
        assert _run([str(dbg_bin), "div_min"]).returncode != 0
        assert _run([str(rel_bin), "div_min"]).returncode != 0

    def test_live_replay_c_cpp_wrap_and_ubsan(self, tmp_path: Path) -> None:
        gcc = shutil.which("gcc")
        gpp = shutil.which("g++")
        if gcc is None or gpp is None:
            pytest.skip("gcc/g++ not available on PATH")

        # 1. C unsigned wraparound in tlv_parser.c
        c_drv = tmp_path / "replay_tlv.c"
        c_drv.write_text(
            "#include <stdint.h>\n"
            "#include <stdio.h>\n"
            "uint32_t tlv_payload_buggy(uint32_t frame_len);\n"
            'int main(void) { printf("%u\\n", tlv_payload_buggy(0u)); return 0; }\n',
            encoding="utf-8",
        )
        tlv_bin = tmp_path / "tlv_bin"
        comp_tlv = _run([gcc, str(EXAMPLES_DIR / "c_cpp" / "tlv_parser.c"), str(c_drv), "-o", str(tlv_bin)])
        assert comp_tlv.returncode == 0, comp_tlv.stderr
        run_tlv = _run([str(tlv_bin)])
        assert run_tlv.returncode == 0 and run_tlv.stdout.strip() == "4294967288"

        # 2. C signed overflow caught by UBSan on q16_fixed_point.c
        ub_c = tmp_path / "replay_q16.c"
        ub_c.write_text(
            "#include <stdint.h>\n"
            "int32_t combine_torque_buggy(int32_t base_q16, int32_t trim_q16);\n"
            "int main(void) { return combine_torque_buggy(2147483647, 1); }\n",
            encoding="utf-8",
        )
        ub_c_bin = tmp_path / "ub_c_bin"
        comp_ub_c = _run(
            [
                gcc,
                "-fsanitize=undefined",
                "-fno-sanitize-recover=all",
                str(EXAMPLES_DIR / "c_cpp" / "q16_fixed_point.c"),
                str(ub_c),
                "-o",
                str(ub_c_bin),
            ]
        )
        assert comp_ub_c.returncode == 0, comp_ub_c.stderr
        run_ub_c = _run([str(ub_c_bin)])
        assert run_ub_c.returncode != 0
        assert "signed integer overflow" in (run_ub_c.stderr + run_ub_c.stdout).lower()

        # 3. C++ signed multiplication overflow caught by UBSan on clinical_pump.cpp
        ub_cpp = tmp_path / "replay_pump.cpp"
        ub_cpp.write_text(
            "#include <cstdint>\n"
            "int32_t total_infusion_buggy(int32_t rate_mcg_hr, int32_t hours);\n"
            "int main() { return total_infusion_buggy(500000, 5000); }\n",
            encoding="utf-8",
        )
        ub_cpp_bin = tmp_path / "ub_cpp_bin"
        comp_ub_cpp = _run(
            [
                gpp,
                "-fsanitize=undefined",
                "-fno-sanitize-recover=all",
                str(EXAMPLES_DIR / "c_cpp" / "clinical_pump.cpp"),
                str(ub_cpp),
                "-o",
                str(ub_cpp_bin),
            ]
        )
        assert comp_ub_cpp.returncode == 0, comp_ub_cpp.stderr
        run_ub_cpp = _run([str(ub_cpp_bin)])
        assert run_ub_cpp.returncode != 0
        assert "signed integer overflow" in (run_ub_cpp.stderr + run_ub_cpp.stdout).lower()

    def test_live_replay_python_divmod_parity(self) -> None:
        mod_path = EXAMPLES_DIR / "python" / "divmod_parity.py"
        spec = importlib.util.spec_from_file_location("divmod_parity_example", mod_path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        assert module.floor_div_pos_neg(7, -2) == -4
        assert module.floor_mod_neg_pos(-7, 2) == 1
        assert module.portable_bucket(-7, 5) == 3
