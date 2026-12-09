"""Executable pytest-bdd step suite for features/multiplatform_proof_matrix.feature."""

from __future__ import annotations

from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

from first_ade.ports import VerificationOptions
from first_ade.provers.registry import ProverRegistry
from tests.bdd.conftest import REPO_ROOT, PolyglotBddContext, verify_source_text

scenarios("../../features/multiplatform_proof_matrix.feature")

_MATRIX_CASES: dict[str, str] = {
    "c_long_lp64_add": """
        // @axiom
        // @requires x >= 0 && x <= 2147483647
        // @ensures result == x + 1
        long ax(long x) { return x + 1; }
    """,
    "c_char_nonneg": """
        #include <stdint.h>
        // @axiom
        // @ensures result == 1
        int32_t ax(char c) { if (c >= 0) { return 1; } return 0; }
    """,
    "c_y2038_time_t": """
        #include <time.h>
        // @axiom
        // @requires now >= 0 && now <= 2147483600
        // @ensures result > now
        time_t ax(time_t now) { return now + 86400; }
    """,
    "c_sizeof_ptr_4": """
        #include <stdint.h>
        // @axiom
        // @ensures result == 4
        int32_t ax(void) { return (int32_t)sizeof(uintptr_t); }
    """,
    "c_sizeof_wchar_2": """
        #include <stdint.h>
        #include <stddef.h>
        // @axiom
        // @ensures result == 2
        int32_t ax(void) { return (int32_t)sizeof(wchar_t); }
    """,
    "rust_endian_ne": """
        // @axiom
        // @requires b0 == 1 && b1 == 2
        // @ensures result == 513
        pub fn ax(b0: u8, b1: u8) -> u16 { u16::from_ne_bytes([b0, b1]) }
    """,
    "rust_endian_be_port": """
        // @axiom
        // @requires b0 == 1 && b1 == 2
        // @ensures result == 258
        pub fn ax(b0: u8, b1: u8) -> u16 { u16::from_be_bytes([b0, b1]) }
    """,
    "rust_usize_4gb": """
        // @axiom
        // @requires idx >= 4294967290 && idx <= 4294967295
        // @ensures result > idx
        pub fn ax(idx: usize) -> usize { idx + 1 }
    """,
    "go_int_quota": """
        package p
        // @axiom
        // @requires u >= 0 && u <= 2147483640 && d >= 1 && d <= 100
        // @ensures result > u
        func Ax(u int, d int) int { return u + d }
    """,
    "py_os_sep_posix_only": """
        # @axiom
        # @requires sep == os.sep
        # @ensures result == False
        def ax(sep: str) -> bool:
            if sep == "/":
                return False
            return True
    """,
    "py_os_sep_portable": """
        # @axiom
        # @requires sep == os.sep
        # @ensures result == False
        def ax(sep: str) -> bool:
            if sep == "/" or sep == "\\\\":
                return False
            return True
    """,
    "py_os_linesep_lf_only": """
        # @axiom
        # @requires eol == os.linesep
        # @ensures result == True
        def ax(eol: str) -> bool:
            return eol == "\\n"
    """,
    "py_os_linesep_portable": """
        # @axiom
        # @requires eol == os.linesep
        # @ensures result == True
        def ax(eol: str) -> bool:
            return eol == "\\n" or eol == "\\r\\n"
    """,
    "reserved_name_con_safe": """
        # @axiom
        # @requires name == "CON"
        # @ensures result == False
        def ax(name: str) -> bool:
            return platform_is_reserved_name(name)
    """,
    "reserved_name_lower_nul": """
        # @axiom
        # @requires name == "nul.txt"
        # @ensures result == False
        def ax(name: str) -> bool:
            return platform_is_reserved_name(name)
    """,
    "reserved_name_normal": """
        # @axiom
        # @requires name == "readme.txt"
        # @ensures result == False
        def ax(name: str) -> bool:
            return platform_is_reserved_name(name)
    """,
    "eol_mismatch_crlf_posix": """
        # @axiom
        # @requires txt == "hello\\r\\nworld"
        # @ensures result == False
        def ax(txt: str) -> bool:
            return platform_has_eol_mismatch(txt)
    """,
    "eol_mismatch_lf_windows": """
        # @axiom
        # @requires txt == "hello\\nworld"
        # @ensures result == False
        def ax(txt: str) -> bool:
            return platform_has_eol_mismatch(txt)
    """,
}

_EMOJI_SNIPPETS: dict[tuple[str, str], str] = {
    ("str_units_emoji_utf8_4", ".py"): """
        # @axiom
        # @requires s == "🚀"
        # @ensures result == 4
        def ax(s: str) -> int:
            return platform_str_units(s)
    """,
    ("str_units_emoji_utf16_2", ".py"): """
        # @axiom
        # @requires s == "🚀"
        # @ensures result == 2
        def ax(s: str) -> int:
            return platform_str_units(s)
    """,
    ("str_units_emoji_utf16_2", ".ts"): """
        // @axiom
        // @requires s === "🚀"
        // @ensures result === 2
        export function ax(s: string): number { return platform_str_units(s); }
    """,
    ("str_units_emoji_utf16_2", ".jv"): """
        public class A {
            // @axiom
            // @requires s == "🚀"
            // @ensures result == 2
            public static int ax(String s) { return platform_str_units(s); }
        }
    """,
    ("str_units_emoji_utf8_4", ".rs"): """
        // @axiom
        // @requires s == "🚀"
        // @ensures result == 4
        pub fn ax(s: &str) -> i32 { platform_str_units(s) }
    """,
}


@given(
    parsers.parse('a multiplatform divergence case "{case_id}" in language "{ext}"'),
    target_fixture="mp_ctx",
)
def given_mp_case(case_id: str, ext: str) -> PolyglotBddContext:
    assert case_id in _MATRIX_CASES or (case_id, ext) in _EMOJI_SNIPPETS
    ctx = PolyglotBddContext()
    ctx.profile = f"{case_id}|{ext}"
    return ctx


@when(parsers.parse('ProverRegistry verifies that multiplatform case for "{platform}"'))
def when_verify_mp_case(tmp_path: Path, mp_ctx: PolyglotBddContext, platform: str) -> None:
    case_id, ext = (mp_ctx.profile or "|").split("|")
    code = _EMOJI_SNIPPETS.get((case_id, ext)) or _MATRIX_CASES[case_id]
    real_ext = ".java" if ext == ".jv" else ext
    # Note: Rust str param snippet needs `s: String` if `&str` isn't in scalar map
    if real_ext == ".rs" and "&str" in code:
        code = code.replace("s: &str", "s: String").replace("-> i32", "-> bigint")
    target, results = verify_source_text(
        tmp_path,
        f"mp_{case_id}{real_ext}",
        code,
        platforms=(platform,),
    )
    mp_ctx.target = target
    mp_ctx.results = results


@then(parsers.parse('the multiplatform verdict is "{expected_status}"'))
def then_mp_verdict(mp_ctx: PolyglotBddContext, expected_status: str) -> None:
    assert len(mp_ctx.results) == 1
    row = mp_ctx.results[0]
    assert row.status.value == expected_status, f"{row.platform}: {row.message}"


@when(
    parsers.parse('ProverRegistry verifies "{rel_path}" across "--platform all"'),
    target_fixture="mp_ctx",
)
def when_verify_all_platforms(rel_path: str) -> PolyglotBddContext:
    results = ProverRegistry(VerificationOptions(platforms=("all",))).verify(REPO_ROOT / rel_path)
    return PolyglotBddContext(results=results)


@then(
    parsers.parse("{total:d} platform-suffixed results are emitted with {n_proved:d} proved and {n_refuted:d} refuted")
)
def then_all_platform_counts(mp_ctx: PolyglotBddContext, total: int, n_proved: int, n_refuted: int) -> None:
    assert len(mp_ctx.results) == total
    assert all("@" in r.axiom_id for r in mp_ctx.results)
    proved = sum(1 for r in mp_ctx.results if r.status.value == "proved")
    refuted = sum(1 for r in mp_ctx.results if r.status.value == "refuted")
    assert proved == n_proved and refuted == n_refuted
