"""Comprehensive unit tests for the native SMT-LIB2 Z3 prover (SmtLib2Prover)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from first_ade.ports import Prover, VerdictStatus, VerificationSummary
from first_ade.provers.crosshair_prover import CrossHairProver
from first_ade.provers.smt2_prover import SmtLib2Prover

# ===========================================================================
# 1. Option Validation & Protocol Conformance
# ===========================================================================


class TestSmtLib2ProverConfig:
    def test_prover_protocol_name(self) -> None:
        prover: Prover = SmtLib2Prover()
        assert prover.name == "smtlib2-z3"

    @pytest.mark.parametrize(
        "bad_timeout",
        [0, 0.0, -0.0, -1, -0.5, float("nan"), float("inf"), float("-inf"), True, False, "10", 10**400],
    )
    def test_invalid_timeout_raises_value_error(self, bad_timeout: Any) -> None:
        with pytest.raises(ValueError):
            SmtLib2Prover(timeout=bad_timeout)

    @pytest.mark.parametrize("bad_rlimit", [0, -1, -100, True, False, 1.5, "100"])
    def test_invalid_rlimit_raises_value_error(self, bad_rlimit: Any) -> None:
        with pytest.raises(ValueError):
            SmtLib2Prover(rlimit=bad_rlimit)

    def test_invalid_platform_raises_value_error(self) -> None:
        with pytest.raises(ValueError):
            SmtLib2Prover(platform="   ")


# ===========================================================================
# 2. Core Verdicts: PROVED, REFUTED, VACUOUS, UNKNOWN
# ===========================================================================


class TestSmtLib2Verdicts:
    def test_proved_int_and_metadata(self, tmp_path: Path) -> None:
        smt = tmp_path / "proved.smt2"
        smt.write_text(
            "; @axiom positive_inc\n"
            "(set-logic ALL)\n"
            "(declare-const x Int)\n"
            "(assert (> x 0))\n"
            "; @goal\n"
            "(assert (not (> (+ x 1) 0)))\n"
            "(check-sat)\n",
            encoding="utf-8",
        )
        prover = SmtLib2Prover()
        results = prover.verify(smt)
        assert len(results) == 1
        res = results[0]
        assert res.axiom_id == "positive_inc"
        assert res.prover == "smtlib2-z3"
        assert res.status is VerdictStatus.PROVED
        assert res.counterexample is None
        assert res.elapsed_ms >= 0.0
        assert res.language == "smt2"
        assert res.platform is None
        assert res.source_file == str(smt)
        assert VerificationSummary(tuple(results)).ok is True

    def test_refuted_int_bv_fp64_string_and_trivial_models(self) -> None:
        prover = SmtLib2Prover()

        # Int counterexample
        r_int = prover.verify_source(
            "; @axiom int_refuted\n(declare-const x Int)\n(assert (>= x 0))\n; @goal\n(assert (not (> x 0)))\n"
        )[0]
        assert r_int.status is VerdictStatus.REFUTED
        assert r_int.counterexample == "x = 0"

        # BitVec counterexample
        r_bv = prover.verify_source(
            "; @axiom bv_refuted\n(declare-const a (_ BitVec 8))\n; @goal\n(assert (not (bvugt (bvadd a #x01) a)))\n"
        )[0]
        assert r_bv.status is VerdictStatus.REFUTED
        assert r_bv.counterexample == "a = 255"

        # FP64 counterexample (tests format_fp_num on isolated ctx -> ZERO segfault!)
        r_fp = prover.verify_source(
            "; @axiom fp_refuted\n"
            "(declare-const f Float64)\n"
            "(assert (= f ((_ to_fp 11 53) RNE 0.5)))\n"
            "; @goal\n"
            "(assert (not (fp.gt f ((_ to_fp 11 53) RNE 1.0))))\n"
        )[0]
        assert r_fp.status is VerdictStatus.REFUTED
        assert r_fp.counterexample == "f = 0.5"

        # FP64 NaN counterexample
        r_nan = prover.verify_source(
            "; @axiom fp_nan_refuted\n(declare-const f Float64)\n; @goal\n(assert (not (fp.eq f f)))\n"
        )[0]
        assert r_nan.status is VerdictStatus.REFUTED
        assert r_nan.counterexample == "f = NaN"

        # String counterexample
        r_str = prover.verify_source(
            "; @axiom str_refuted\n"
            "(declare-const s String)\n"
            '(assert (= s "abc"))\n'
            "; @goal\n"
            '(assert (not (str.contains s "z")))\n'
        )[0]
        assert r_str.status is VerdictStatus.REFUTED
        assert r_str.counterexample == "s = 'abc'"

        # 0-constant trivial model MUST still emit non-empty counterexample!
        r_triv = prover.verify_source("; @axiom trivial_sat\n; @goal\n(assert true)\n")[0]
        assert r_triv.status is VerdictStatus.REFUTED
        assert r_triv.counterexample is not None
        assert len(r_triv.counterexample.strip()) > 0

        # Non-scalar declare-fun fallback when no scalar constants exist
        r_fun = prover.verify_source("; @axiom fun_only\n(declare-fun f (Int) Int)\n; @goal\n(assert (= (f 0) 1))\n")[0]
        assert r_fun.status is VerdictStatus.REFUTED
        assert r_fun.counterexample is not None
        assert "f =" in r_fun.counterexample

    def test_vacuous_with_unsat_core(self) -> None:
        prover = SmtLib2Prover()
        res = prover.verify_source(
            "; @axiom vacuous_check\n"
            "(declare-const x Int)\n"
            "(assert (> x 10))\n"
            "(assert (< x 5))\n"
            "; @goal\n"
            "(assert (not (= x 999)))\n"
        )[0]
        assert res.status is VerdictStatus.VACUOUS
        assert res.counterexample is None
        assert "assume_0" in res.message
        assert "assume_1" in res.message

    def test_unknown_rlimit_missing_goal_empty_goal_and_premature_exit(self) -> None:
        # rlimit=1 triggers UNKNOWN
        res_rlimit = SmtLib2Prover(rlimit=1).verify_source(
            "; @axiom rlimit_case\n"
            "(declare-const a (_ BitVec 64))\n"
            "(declare-const b (_ BitVec 64))\n"
            "; @goal\n"
            "(assert (not (= (bvmul a b) (bvmul b a))))\n"
        )[0]
        assert res_rlimit.status is VerdictStatus.UNKNOWN
        assert res_rlimit.counterexample is None

        # Missing ; @goal -> UNKNOWN
        res_no_goal = SmtLib2Prover().verify_source("; @axiom missing_goal\n(declare-const x Int)\n(assert (> x 0))\n")[
            0
        ]
        assert res_no_goal.status is VerdictStatus.UNKNOWN
        assert res_no_goal.counterexample is None
        assert "@goal" in res_no_goal.message

        # Empty ; @goal (comment only) -> UNKNOWN
        res_empty_goal = SmtLib2Prover().verify_source(
            "; @axiom empty_goal\n(declare-const x Int)\n(assert (> x 0))\n; @goal\n; nothing asserted here\n"
        )[0]
        assert res_empty_goal.status is VerdictStatus.UNKNOWN
        assert res_empty_goal.counterexample is None

        # Premature (exit) before ; @goal fails closed via ValueError (never falsely PROVED!)
        with pytest.raises(ValueError, match="exit"):
            SmtLib2Prover().verify_source(
                "; @axiom premature_exit\n(declare-const x Int)\n(assert (> x 0))\n(exit)\n; @goal\n(assert true)\n"
            )

    def test_unknown_nonlinear_timeout(self) -> None:
        # Hard nonlinear Diophantine equation with tiny timeout -> UNKNOWN (or REFUTED if solved)
        res = SmtLib2Prover(timeout=0.001).verify_source(
            "; @axiom hard_nia\n"
            "(declare-const x Int)\n"
            "(declare-const y Int)\n"
            "(declare-const z Int)\n"
            "(assert (> x 1))\n"
            "(assert (> y 1))\n"
            "(assert (> z 1))\n"
            "; @goal\n"
            "(assert (= (+ (* x x x) (* y y y)) (* z z z)))\n"
        )[0]
        assert res.status is VerdictStatus.UNKNOWN
        assert res.counterexample is None


# ===========================================================================
# 3. Multi-Axiom Files, Idioms (define-fun, datatypes, BOM/CRLF) & Empty Files
# ===========================================================================


class TestSmtLib2SectionsAndIdioms:
    def test_multi_axiom_exact_order_all_four_verdicts(self) -> None:
        source = (
            "; @axiom first_proved\n"
            "(declare-const x Int)\n"
            "(assert (>= x 0))\n"
            "; @goal\n"
            "(assert (< (+ x 1) 1))\n"
            "\n"
            "; @axiom second_refuted\n"
            "(declare-const y Int)\n"
            "; @goal\n"
            "(assert (= y 42))\n"
            "\n"
            "; @axiom third_vacuous\n"
            "(declare-const z Int)\n"
            "(assert (> z 5))\n"
            "(assert (< z 0))\n"
            "; @goal\n"
            "(assert (= z 1))\n"
            "\n"
            "; @axiom fourth_unknown\n"
            "(declare-const w Int)\n"
            "(assert (> w 0))\n"
        )
        results = SmtLib2Prover().verify_source(source, source_file="multi.smt2")
        assert [r.axiom_id for r in results] == [
            "first_proved",
            "second_refuted",
            "third_vacuous",
            "fourth_unknown",
        ]
        assert [r.status for r in results] == [
            VerdictStatus.PROVED,
            VerdictStatus.REFUTED,
            VerdictStatus.VACUOUS,
            VerdictStatus.UNKNOWN,
        ]
        assert results[1].counterexample == "y = 42"
        assert VerificationSummary(tuple(results)).ok is False

    def test_define_fun_datatypes_and_bom_crlf(self, tmp_path: Path) -> None:
        content = (
            "\ufeff"
            "; @axiom helper_and_datatype\r\n"
            "(declare-datatypes ((Opt 0)) (((None) (Some (val Int)))))\r\n"
            "(define-fun abs_i ((n Int)) Int (ite (< n 0) (- n) n))\r\n"
            "(declare-const x Int)\r\n"
            "(declare-const o Opt)\r\n"
            "(assert (= o (Some (abs_i x))))\r\n"
            "; @goal\r\n"
            "(assert (not (>= (val o) 0)))\r\n"
            "(check-sat)\r\n"
        )
        p = tmp_path / "idioms.smt2"
        p.write_bytes(content.encode("utf-8"))
        results = SmtLib2Prover().verify(p)
        assert len(results) == 1
        assert results[0].status is VerdictStatus.PROVED

    def test_define_fun_does_not_clutter_scalar_counterexample(self) -> None:
        source = (
            "; @axiom scalar_only_cex\n"
            "(define-fun inc ((n Int)) Int (+ n 1))\n"
            "(declare-const x Int)\n"
            "; @goal\n"
            "(assert (= (inc x) 10))\n"
        )
        res = SmtLib2Prover().verify_source(source)[0]
        assert res.status is VerdictStatus.REFUTED
        assert res.counterexample == "x = 9"

    def test_empty_comment_only_and_zero_axiom_files_return_empty_list(self, tmp_path: Path) -> None:
        empty = tmp_path / "empty.smt2"
        empty.write_text("", encoding="utf-8")
        assert SmtLib2Prover().verify(empty) == []

        comments = tmp_path / "comments.smt2"
        comments.write_text("; just a comment\n   \n; another\n", encoding="utf-8")
        assert SmtLib2Prover().verify(comments) == []

        valid_no_axiom = tmp_path / "raw_valid.smt2"
        valid_no_axiom.write_text("(declare-const x Int)\n(assert (> x 0))\n", encoding="utf-8")
        res = SmtLib2Prover().verify(valid_no_axiom)
        assert res == []
        assert VerificationSummary(tuple(res)).ok is False


# ===========================================================================
# 4. Directory Discovery, Ignored Dirs & Symlink Cycle Protection
# ===========================================================================


class TestSmtLib2DirectoryDiscovery:
    def test_sorted_recursive_discovery_and_ignored_dirs(self, tmp_path: Path) -> None:
        def _make_ax(path: Path, name: str) -> None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                f"; @axiom {name}\n(declare-const x Int)\n(assert (> x 0))\n; @goal\n(assert (<= x 0))\n",
                encoding="utf-8",
            )

        _make_ax(tmp_path / "b_dir" / "z.smt2", "ax_bz")
        _make_ax(tmp_path / "a_dir" / "a.smt2", "ax_aa")
        _make_ax(tmp_path / "a_dir" / "b.smt2", "ax_ab")
        _make_ax(tmp_path / "__pycache__" / "skip1.smt2", "skip1")
        _make_ax(tmp_path / ".venv" / "skip2.smt2", "skip2")
        _make_ax(tmp_path / "node_modules" / "skip3.smt2", "skip3")
        _make_ax(tmp_path / "target" / "skip4.smt2", "skip4")
        _make_ax(tmp_path / ".git" / "skip5.smt2", "skip5")
        (tmp_path / "readme.txt").write_text("ignored non-smt2 in dir", encoding="utf-8")

        results = SmtLib2Prover().verify(tmp_path)
        assert [r.axiom_id for r in results] == ["ax_aa", "ax_ab", "ax_bz"]
        assert all(r.status is VerdictStatus.PROVED for r in results)

    def test_symlink_cycle_terminates_safely(self, tmp_path: Path) -> None:
        sub = tmp_path / "sub"
        sub.mkdir()
        (sub / "ok.smt2").write_text(
            "; @axiom cycle_safe\n(declare-const x Int)\n(assert (= x 1))\n; @goal\n(assert (not (= x 1)))\n",
            encoding="utf-8",
        )
        (sub / "loop").symlink_to(tmp_path, target_is_directory=True)

        results = SmtLib2Prover().verify(tmp_path)
        assert [r.axiom_id for r in results] == ["cycle_safe"]
        assert results[0].status is VerdictStatus.PROVED


# ===========================================================================
# 5. Error Paths (FileNotFoundError / ValueError -> CLI exit 1)
# ===========================================================================


class TestSmtLib2ErrorPaths:
    def test_missing_path_and_wrong_extension(self, tmp_path: Path) -> None:
        prover = SmtLib2Prover()
        with pytest.raises(FileNotFoundError):
            prover.verify(tmp_path / "does_not_exist.smt2")

        wrong = tmp_path / "note.txt"
        wrong.write_text("hello", encoding="utf-8")
        with pytest.raises(ValueError, match=r"\.smt2"):
            prover.verify(wrong)

    def test_nul_byte_and_invalid_utf8_rejected(self, tmp_path: Path) -> None:
        prover = SmtLib2Prover()
        nul_file = tmp_path / "nul.smt2"
        nul_file.write_bytes(b"; @axiom a\n(declare-const x Int)\x00\n; @goal\n(assert false)\n")
        with pytest.raises(ValueError, match="NUL"):
            prover.verify(nul_file)

        with pytest.raises(ValueError, match="NUL"):
            prover.verify_source("; @axiom a\n(assert true)\x00")

        bad_utf8 = tmp_path / "bad_utf8.smt2"
        bad_utf8.write_bytes(b"; @axiom a\n\xff\xfe\n")
        with pytest.raises(ValueError, match="UTF-8"):
            prover.verify(bad_utf8)

    def test_vacuous_assumptions_do_not_mask_goal_syntax_error(self) -> None:
        prover = SmtLib2Prover()
        source = (
            "; @axiom masked_syntax\n"
            "(declare-const x Int)\n"
            "(assert (> x 10))\n"
            "(assert (< x 0))\n"
            "; @goal\n"
            "(assert (undeclared_sym x))\n"
        )
        with pytest.raises(ValueError, match="parse error"):
            prover.verify_source(source)

    def test_unknown_command_rejected_cleanly_without_stderr_leak(self, capfd: pytest.CaptureFixture[str]) -> None:
        prover = SmtLib2Prover()
        with pytest.raises(ValueError, match="Unknown SMT-LIB2 command"):
            prover.verify_source("; @axiom bad_cmd\n(bogus-cmd 1 2)\n; @goal\n(assert false)\n")
        captured = capfd.readouterr()
        assert "bogus-cmd" not in captured.err
        assert captured.out == ""

    @pytest.mark.parametrize(
        "bad_source",
        [
            "; @axiom\n(assert true)\n; @goal\n(assert false)\n",
            "; @axiom   \n(assert true)\n; @goal\n(assert false)\n",
            "; @axiom two words\n(assert true)\n; @goal\n(assert false)\n",
            "; @axiom dup\n; @goal\n(assert false)\n; @axiom dup\n; @goal\n(assert false)\n",
            "; @axiom dup_goal\n; @goal\n(assert false)\n; @goal\n(assert false)\n",
            "; @goal\n(assert false)\n; @axiom after_goal\n; @goal\n(assert false)\n",
            "; @axiom unclosed\n(declare-const x Int\n; @goal\n(assert false)\n",
            "; @axiom extra_rparen\n(declare-const x Int))\n; @goal\n(assert false)\n",
            "; @axiom empty_sexpr\n()\n; @goal\n(assert false)\n",
            '; @axiom bad_str\n(assert (= "unclosed "ok))\n; @goal\n(assert false)\n',
            "; @axiom bad_sym\n(declare-const |unclosed Int)\n; @goal\n(assert false)\n",
            "; @axiom stray_atom\ngarbage\n; @goal\n(assert false)\n",
            "; @axiom missing_goal_syntax\n(assert (bad_op 1))\n",
            "(assert (undeclared_var 1))\n",
        ],
    )
    def test_malformed_directives_and_syntax_errors_raise_value_error(self, bad_source: str) -> None:
        with pytest.raises(ValueError):
            SmtLib2Prover().verify_source(bad_source)


# ===========================================================================
# 6. Context Isolation with CrossHairProver
# ===========================================================================


def test_smt2_context_isolation_with_crosshair_prover() -> None:
    escrow_axioms = Path("axioms/escrow_axioms.py")
    ch = CrossHairProver(per_condition_timeout=10.0)

    before = ch.verify(escrow_axioms)
    assert len(before) == 5
    assert all(r.status is VerdictStatus.PROVED for r in before)

    prover = SmtLib2Prover()
    smt_res = prover.verify_source(
        "; @axiom bv_and_fp\n"
        "(declare-const x (_ BitVec 32))\n"
        "(declare-const f Float64)\n"
        "(assert (fp.eq f ((_ to_fp 11 53) RNE 2.0)))\n"
        "; @goal\n"
        "(assert (not (= (bvadd x #x00000000) x)))\n"
    )
    assert len(smt_res) == 1
    assert smt_res[0].status is VerdictStatus.PROVED

    after = ch.verify(escrow_axioms)
    assert len(after) == 5
    assert all(r.status is VerdictStatus.PROVED for r in after)
