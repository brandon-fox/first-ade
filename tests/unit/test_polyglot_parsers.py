"""Unit tests for all 6 genuine multi-language AST frontends and contract directive parsing."""

from __future__ import annotations

import textwrap

import pytest

from first_ade.provers.polyglot.ir import (
    BoolType,
    BVType,
    FPType,
    IntType,
    Language,
    OptionType,
    PlatformType,
    PlatformTypeKind,
    StringType,
)
from first_ade.provers.polyglot.lexer import ParseError
from first_ade.provers.polyglot.parsers import parse_polyglot_source


class TestAllSixASTFrontends:
    def test_java_javadoc_and_duplicate_method_disambiguation(self) -> None:
        src = """
        package demo;

        public class Alpha {
            /**
             * @axiom
             * @requires x >= 0 && x <= 10
             * @ensures result == x + 1
             */
            public static int step(int x) {
                return x + 1;
            }
        }

        class Beta {
            // @axiom
            // @requires x >= 0 && x <= 10
            // @ensures result == x + 2
            public static int step(int x) {
                return x + 2;
            }
        }
        """
        fns = parse_polyglot_source(src, language=Language.JAVA, source_file="Dual.java")
        assert [f.name for f in fns] == ["Alpha.step", "Beta.step"]
        assert all(f.canonical_language is Language.JAVA for f in fns)
        assert fns[0].params[0].ty == BVType(32, True)

    def test_typescript_and_untyped_javascript_frontends(self) -> None:
        ts_src = """
        // @axiom
        // @mode safeint
        // @platform node-v8, linux-x86_64
        // @requires a >= 0 && b >= 0 && a <= 100 && b <= 100
        // @ensures result == a + b
        export function sumSafe(a: number, b: number): number {
            const total: number = a + b;
            return total;
        }
        """
        ts_fns = parse_polyglot_source(ts_src, language=Language.TYPESCRIPT)
        assert len(ts_fns) == 1
        assert ts_fns[0].name == "sumSafe"
        assert ts_fns[0].declared_platforms == ("node-v8", "linux-x86_64")
        assert ts_fns[0].return_type == PlatformType(PlatformTypeKind.JS_NUMBER)

        js_src = """
        // @axiom
        // @param a: number
        // @param b: number
        // @mode safeint
        // @requires a >= 0 && b >= 0 && a <= 10 && b <= 10
        // @ensures result == true
        function bothNonNeg(a, b) {
            return a >= 0 && b >= 0;
        }
        """
        js_fns = parse_polyglot_source(js_src, language=Language.JAVASCRIPT)
        assert len(js_fns) == 1
        assert js_fns[0].return_type == BoolType()

    def test_go_grouped_params_and_package_enforcement(self) -> None:
        go_src = """
        package billing

        // @axiom
        // @requires a >= 0 && a <= 100 && b >= 0 && b <= 100
        // @ensures result == a + b
        func SumPair(a, b int64) int64 {
            acc := a + b
            return acc
        }
        """
        fns = parse_polyglot_source(go_src, language=Language.GO)
        assert len(fns) == 1
        assert [p.ty for p in fns[0].params] == [BVType(64, True), BVType(64, True)]

        with pytest.raises(ParseError, match="package"):
            parse_polyglot_source("func MissingPkg() int32 { return 1 }", language=Language.GO)

    def test_rust_tail_expr_option_and_unsafe_fail_closed(self) -> None:
        rs_src = """
        /// @axiom
        /// @requires opt == opt
        /// @ensures result >= 0
        #[inline]
        pub fn read_or_zero(opt: Option<u32>) -> u32 {
            opt.unwrap_or(0)
        }

        // @axiom
        // @requires x >= 0
        // @ensures result == x
        pub unsafe fn dangerous_id(x: i32) -> i32 {
            x
        }
        """
        fns = parse_polyglot_source(rs_src, language=Language.RUST)
        assert len(fns) == 2
        assert fns[0].params[0].ty == OptionType(BVType(32, False))
        assert fns[0].unsupported_reason is None
        assert fns[1].unsupported_reason is not None and "Unsafe" in fns[1].unsupported_reason

    def test_c_cpp_qualifiers_and_cpp_casts(self) -> None:
        cpp_src = """
        #include <cstdint>

        namespace math {
        // @axiom
        // @requires x >= -100 && x <= 100
        // @ensures result == x
        inline int64_t widen_i32(const int32_t x) {
            return static_cast<int64_t>(x);
        }
        }
        """
        fns = parse_polyglot_source(cpp_src, language=Language.CPP)
        assert len(fns) == 1
        assert fns[0].name == "widen_i32"
        assert fns[0].params[0].ty == BVType(32, True)
        assert fns[0].return_type == BVType(64, True)

    def test_python_ast_polyglot_types_and_bounded_range(self) -> None:
        py_src = textwrap.dedent(
            """
            # @axiom
            # @requires n >= 0 and n <= 10
            # @ensures result == n + 3
            def py_loop(n: int, ratio: float, flag: bool, label: str) -> int:
                acc = n
                for i in range(3):
                    acc += 1
                return acc
            """
        )
        fns = parse_polyglot_source(py_src, language=Language.PYTHON)
        assert len(fns) == 1
        assert [p.ty for p in fns[0].params] == [IntType(), FPType(64), BoolType(), StringType()]


class TestParserFailClosedErrors:
    @pytest.mark.parametrize(
        ("lang", "src"),
        [
            (Language.JAVA, "public class A { // @axiom\n public static int f( { }"),
            (Language.TYPESCRIPT, "// @axiom\nexport function f(x: number: number { return x; }"),
            (Language.GO, "package p\n// @axiom\nfunc Broken(x int32 { return x }"),
            (Language.RUST, "// @axiom\npub fn broken(x: i32 -> i32 { x }"),
            (Language.C, "// @axiom\nint f(int x) { return x"),
            (Language.PYTHON, "def broken(:\n    pass\n"),
        ],
    )
    def test_syntax_errors_raise_parse_error(self, lang: Language, src: str) -> None:
        with pytest.raises(ParseError):
            parse_polyglot_source(src, language=lang)

    @pytest.mark.parametrize(
        "bad_src",
        [
            "// @axiom\n// @requires\nint32_t f(int32_t x) { return x; }\n",
            "// @axiom\n// @requires (x +\nint32_t f(int32_t x) { return x; }\n",
            "// @axiom\n// @mode nonexistent\nint32_t f(int32_t x) { return x; }\n",
            "// @axiom\n// @platform bogus-cpu\nint32_t f(int32_t x) { return x; }\n",
            "// @axiom\n// @param x:\nint32_t f(int32_t x) { return x; }\n",
        ],
    )
    def test_malformed_contract_directives_raise_parse_error(self, bad_src: str) -> None:
        with pytest.raises(ParseError):
            parse_polyglot_source(bad_src, language=Language.C)

    def test_nul_byte_or_unterminated_block_comment_raises_parse_error(self) -> None:
        with pytest.raises(ParseError, match="NUL"):
            parse_polyglot_source("int f() { return 0; }\x00", language=Language.C)
        with pytest.raises(ParseError, match="Unterminated"):
            parse_polyglot_source("/* unterminated comment", language=Language.JAVA)

    def test_zero_axiom_files_return_empty_list(self) -> None:
        assert (
            parse_polyglot_source(
                "public class Empty { public static int f(int x) { return x; } }", language=Language.JAVA
            )
            == []
        )
        assert parse_polyglot_source("package empty\nfunc F() int32 { return 1 }", language=Language.GO) == []
