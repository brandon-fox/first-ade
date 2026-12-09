"""Unit tests for M1 ports, 10-platform ABI matrix, and CrossHair hardening."""

from __future__ import annotations

import dataclasses
import functools
import gc
import json
import subprocess
import sys
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any, overload

import pytest
from click.testing import CliRunner

from first_ade.cli import main
from first_ade.platforms import (
    CANONICAL_PLATFORMS,
    PLATFORM_ALIASES,
    PLATFORMS,
    PlatformProfile,
    default_platform_for_language,
    get_platform,
    resolve_platforms,
    with_profile,
)
from first_ade.ports import AxiomResult, VerdictStatus, VerificationOptions, VerificationSummary
from first_ade.provers.crosshair_prover import (
    CrossHairProver,
    _is_async_callable,
    _unsupported_callable_reason,
)

# ---------------------------------------------------------------------------
# 1. PlatformProfile Matrix, Registry, and Immutability
# ---------------------------------------------------------------------------

EXPECTED_PLATFORM_FIELDS: tuple[str, ...] = (
    "name",
    "data_model",
    "c_int_bits",
    "c_long_bits",
    "pointer_bits",
    "size_bits",
    "go_int_bits",
    "time_t_bits",
    "char_signed",
    "wchar_bits",
    "endianness",
    "path_style",
    "newline",
    "string_unit",
    "case_sensitive_fs",
    "reserved_device_names",
    "rust_overflow_mode",
    "js_numeric_mode",
)

EXPECTED_CANONICAL_MATRIX: dict[str, dict[str, Any]] = {
    "linux-x86_64": {
        "name": "linux-x86_64",
        "data_model": "LP64",
        "c_int_bits": 32,
        "c_long_bits": 64,
        "pointer_bits": 64,
        "size_bits": 64,
        "go_int_bits": 64,
        "time_t_bits": 64,
        "char_signed": True,
        "wchar_bits": 32,
        "endianness": "little",
        "path_style": "posix",
        "newline": "lf",
        "string_unit": "utf8",
        "case_sensitive_fs": True,
        "reserved_device_names": False,
        "rust_overflow_mode": "debug",
        "js_numeric_mode": "fp64",
    },
    "linux-arm64": {
        "name": "linux-arm64",
        "data_model": "LP64",
        "c_int_bits": 32,
        "c_long_bits": 64,
        "pointer_bits": 64,
        "size_bits": 64,
        "go_int_bits": 64,
        "time_t_bits": 64,
        "char_signed": False,
        "wchar_bits": 32,
        "endianness": "little",
        "path_style": "posix",
        "newline": "lf",
        "string_unit": "utf8",
        "case_sensitive_fs": True,
        "reserved_device_names": False,
        "rust_overflow_mode": "debug",
        "js_numeric_mode": "fp64",
    },
    "macos-arm64": {
        "name": "macos-arm64",
        "data_model": "LP64",
        "c_int_bits": 32,
        "c_long_bits": 64,
        "pointer_bits": 64,
        "size_bits": 64,
        "go_int_bits": 64,
        "time_t_bits": 64,
        "char_signed": True,
        "wchar_bits": 32,
        "endianness": "little",
        "path_style": "posix",
        "newline": "lf",
        "string_unit": "utf8",
        "case_sensitive_fs": False,
        "reserved_device_names": False,
        "rust_overflow_mode": "debug",
        "js_numeric_mode": "fp64",
    },
    "windows-x86_64": {
        "name": "windows-x86_64",
        "data_model": "LLP64",
        "c_int_bits": 32,
        "c_long_bits": 32,
        "pointer_bits": 64,
        "size_bits": 64,
        "go_int_bits": 64,
        "time_t_bits": 64,
        "char_signed": True,
        "wchar_bits": 16,
        "endianness": "little",
        "path_style": "windows",
        "newline": "crlf",
        "string_unit": "utf16",
        "case_sensitive_fs": False,
        "reserved_device_names": True,
        "rust_overflow_mode": "debug",
        "js_numeric_mode": "fp64",
    },
    "wasm32": {
        "name": "wasm32",
        "data_model": "ILP32",
        "c_int_bits": 32,
        "c_long_bits": 32,
        "pointer_bits": 32,
        "size_bits": 32,
        "go_int_bits": 32,
        "time_t_bits": 64,
        "char_signed": True,
        "wchar_bits": 32,
        "endianness": "little",
        "path_style": "posix",
        "newline": "lf",
        "string_unit": "utf8",
        "case_sensitive_fs": True,
        "reserved_device_names": False,
        "rust_overflow_mode": "release",
        "js_numeric_mode": "fp64",
    },
    "embedded-arm32": {
        "name": "embedded-arm32",
        "data_model": "ILP32",
        "c_int_bits": 32,
        "c_long_bits": 32,
        "pointer_bits": 32,
        "size_bits": 32,
        "go_int_bits": 32,
        "time_t_bits": 32,
        "char_signed": False,
        "wchar_bits": 32,
        "endianness": "little",
        "path_style": "posix",
        "newline": "lf",
        "string_unit": "utf8",
        "case_sensitive_fs": True,
        "reserved_device_names": False,
        "rust_overflow_mode": "release",
        "js_numeric_mode": "fp64",
    },
    "s390x": {
        "name": "s390x",
        "data_model": "LP64",
        "c_int_bits": 32,
        "c_long_bits": 64,
        "pointer_bits": 64,
        "size_bits": 64,
        "go_int_bits": 64,
        "time_t_bits": 64,
        "char_signed": False,
        "wchar_bits": 32,
        "endianness": "big",
        "path_style": "posix",
        "newline": "lf",
        "string_unit": "utf8",
        "case_sensitive_fs": True,
        "reserved_device_names": False,
        "rust_overflow_mode": "debug",
        "js_numeric_mode": "fp64",
    },
    "mips-be": {
        "name": "mips-be",
        "data_model": "ILP32",
        "c_int_bits": 32,
        "c_long_bits": 32,
        "pointer_bits": 32,
        "size_bits": 32,
        "go_int_bits": 32,
        "time_t_bits": 32,
        "char_signed": True,
        "wchar_bits": 32,
        "endianness": "big",
        "path_style": "posix",
        "newline": "lf",
        "string_unit": "utf8",
        "case_sensitive_fs": True,
        "reserved_device_names": False,
        "rust_overflow_mode": "release",
        "js_numeric_mode": "fp64",
    },
    "jvm": {
        "name": "jvm",
        "data_model": "JVM",
        "c_int_bits": 32,
        "c_long_bits": 64,
        "pointer_bits": 64,
        "size_bits": 64,
        "go_int_bits": 64,
        "time_t_bits": 64,
        "char_signed": False,
        "wchar_bits": 16,
        "endianness": "big",
        "path_style": "posix",
        "newline": "lf",
        "string_unit": "utf16",
        "case_sensitive_fs": True,
        "reserved_device_names": False,
        "rust_overflow_mode": "debug",
        "js_numeric_mode": "fp64",
    },
    "node-v8": {
        "name": "node-v8",
        "data_model": "ECMA262",
        "c_int_bits": 32,
        "c_long_bits": 64,
        "pointer_bits": 64,
        "size_bits": 64,
        "go_int_bits": 64,
        "time_t_bits": 64,
        "char_signed": True,
        "wchar_bits": 16,
        "endianness": "little",
        "path_style": "posix",
        "newline": "lf",
        "string_unit": "utf16",
        "case_sensitive_fs": True,
        "reserved_device_names": False,
        "rust_overflow_mode": "debug",
        "js_numeric_mode": "fp64",
    },
}


def test_canonical_platforms_and_exact_field_schema() -> None:
    assert CANONICAL_PLATFORMS == (
        "linux-x86_64",
        "linux-arm64",
        "macos-arm64",
        "windows-x86_64",
        "wasm32",
        "embedded-arm32",
        "s390x",
        "mips-be",
        "jvm",
        "node-v8",
    )
    assert len(CANONICAL_PLATFORMS) == 10
    assert tuple(PLATFORMS.keys()) == CANONICAL_PLATFORMS
    assert tuple(f.name for f in dataclasses.fields(PlatformProfile)) == EXPECTED_PLATFORM_FIELDS


@pytest.mark.parametrize("platform_name", CANONICAL_PLATFORMS)
def test_canonical_platform_all_18_fields(platform_name: str) -> None:
    profile = get_platform(platform_name)
    assert profile is PLATFORMS[platform_name]
    expected = EXPECTED_CANONICAL_MATRIX[platform_name]
    for field_name in EXPECTED_PLATFORM_FIELDS:
        assert getattr(profile, field_name) == expected[field_name], (
            f"{platform_name}.{field_name}: expected {expected[field_name]!r}, got {getattr(profile, field_name)!r}"
        )


def test_platform_profiles_pairwise_distinct_hashable_and_structural_invariants() -> None:
    profiles = tuple(PLATFORMS[name] for name in CANONICAL_PLATFORMS)

    # Hashability and dict-key usability
    assert len(set(profiles)) == 10
    lookup = {p: p.name for p in profiles}
    assert all(lookup[p] == p.name for p in profiles)

    # All 10 profiles differ on at least one non-name ABI/runtime attribute
    non_name_signatures = {dataclasses.astuple(p)[1:] for p in profiles}
    assert len(non_name_signatures) == 10

    # Key structural cross-platform invariants
    assert {p.name for p in profiles if not p.char_signed} == {
        "linux-arm64",
        "embedded-arm32",
        "s390x",
        "jvm",
    }
    assert {p.name for p in profiles if p.endianness == "big"} == {"s390x", "mips-be", "jvm"}
    assert {p.name for p in profiles if p.time_t_bits == 32} == {"embedded-arm32", "mips-be"}
    assert {p.name for p in profiles if p.pointer_bits == 32} == {"wasm32", "embedded-arm32", "mips-be"}
    assert {p.name for p in profiles if p.size_bits == 32} == {"wasm32", "embedded-arm32", "mips-be"}
    assert {p.name for p in profiles if p.go_int_bits == 32} == {"wasm32", "embedded-arm32", "mips-be"}
    assert {p.name for p in profiles if p.rust_overflow_mode == "release"} == {
        "wasm32",
        "embedded-arm32",
        "mips-be",
    }
    assert {p.name for p in profiles if p.c_long_bits == 32} == {
        "windows-x86_64",
        "wasm32",
        "embedded-arm32",
        "mips-be",
    }
    assert {p.name for p in profiles if p.wchar_bits == 16} == {"windows-x86_64", "jvm", "node-v8"}
    assert {p.name for p in profiles if p.string_unit == "utf16"} == {"windows-x86_64", "jvm", "node-v8"}
    assert {p.name for p in profiles if not p.case_sensitive_fs} == {"macos-arm64", "windows-x86_64"}
    assert {p.name for p in profiles if p.reserved_device_names} == {"windows-x86_64"}
    assert {p.name for p in profiles if p.path_style == "windows"} == {"windows-x86_64"}
    assert {p.name for p in profiles if p.newline == "crlf"} == {"windows-x86_64"}


def test_platform_profile_frozen_and_registry_immutable() -> None:
    linux = get_platform("linux-x86_64")
    with pytest.raises(dataclasses.FrozenInstanceError):
        linux.c_long_bits = 32  # type: ignore[misc]

    with pytest.raises(TypeError):
        PLATFORMS["custom"] = linux  # type: ignore[index]


def test_platform_aliases_external_mutation_immunity() -> None:
    assert isinstance(PLATFORM_ALIASES, dict)
    assert PLATFORM_ALIASES == {"s390x-be": "s390x"}

    snapshot = dict(PLATFORM_ALIASES)
    try:
        PLATFORM_ALIASES["evil-alias"] = "linux-x86_64"
        PLATFORM_ALIASES.pop("s390x-be")
        assert get_platform("s390x-be") is get_platform("s390x")
        with pytest.raises(ValueError, match="Unknown platform"):
            get_platform("evil-alias")

        PLATFORM_ALIASES.clear()
        assert get_platform("s390x-be").name == "s390x"
        assert resolve_platforms(["s390x-be", "s390x"]) == (get_platform("s390x"),)
    finally:
        PLATFORM_ALIASES.clear()
        PLATFORM_ALIASES.update(snapshot)


@pytest.mark.parametrize(
    ("field_name", "bad_value"),
    [
        ("name", ""),
        ("name", "   "),
        ("name", 123),
        ("data_model", ""),
        ("data_model", "\t\n"),
        ("data_model", None),
        ("c_int_bits", 0),
        ("c_int_bits", -32),
        ("c_int_bits", True),
        ("c_int_bits", False),
        ("c_int_bits", "32"),
        ("c_long_bits", 0),
        ("c_long_bits", True),
        ("pointer_bits", -64),
        ("pointer_bits", False),
        ("size_bits", 0),
        ("go_int_bits", -1),
        ("time_t_bits", 0),
        ("wchar_bits", True),
        ("char_signed", 1),
        ("char_signed", "true"),
        ("case_sensitive_fs", 0),
        ("reserved_device_names", "false"),
        ("endianness", "middle"),
        ("endianness", 123),
        ("path_style", "mac"),
        ("newline", "cr"),
        ("string_unit", "utf32"),
        ("rust_overflow_mode", "fast"),
        ("js_numeric_mode", "bigint"),
    ],
)
def test_platform_profile_post_init_rejects_invalid_fields(field_name: str, bad_value: Any) -> None:
    kwargs: dict[str, Any] = dict(EXPECTED_CANONICAL_MATRIX["linux-x86_64"])
    kwargs[field_name] = bad_value
    with pytest.raises(ValueError):
        PlatformProfile(**kwargs)


# ---------------------------------------------------------------------------
# 2. get_platform, resolve_platforms, default_platform_for_language, with_profile
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw_name", "expected_canonical"),
    [
        ("linux-x86_64", "linux-x86_64"),
        ("  WINDOWS-X86_64\t", "windows-x86_64"),
        ("Jvm", "jvm"),
        (" NODE-V8\n", "node-v8"),
        ("s390x-be", "s390x"),
        (" S390X-BE ", "s390x"),
    ],
)
def test_get_platform_valid_and_alias(raw_name: str, expected_canonical: str) -> None:
    profile = get_platform(raw_name)
    assert profile is PLATFORMS[expected_canonical]
    assert profile.name == expected_canonical


@pytest.mark.parametrize(
    "bad_name",
    [
        "",
        "   ",
        "\t\n",
        "all",
        "ALL",
        "linux-x86_64,wasm32",
        "unknown",
        "freebsd-x86_64",
        "x86_64",
        "s390x_be",
        "linux-x86-64",
        None,
        42,
    ],
)
def test_get_platform_rejects_invalid(bad_name: Any) -> None:
    with pytest.raises(ValueError):
        get_platform(bad_name)


def test_resolve_platforms_valid_csv_all_order_and_dedup() -> None:
    all_profiles = tuple(PLATFORMS[name] for name in CANONICAL_PLATFORMS)
    assert resolve_platforms(["all"]) == all_profiles
    assert resolve_platforms([" ALL "]) == all_profiles
    assert resolve_platforms(["all", "all"]) == all_profiles

    # Single and CSV with mixed case/whitespace and deduplication
    assert resolve_platforms(["linux-x86_64"]) == (get_platform("linux-x86_64"),)
    assert resolve_platforms(["linux-x86_64, windows-x86_64", "WINDOWS-X86_64, wasm32"]) == (
        get_platform("linux-x86_64"),
        get_platform("windows-x86_64"),
        get_platform("wasm32"),
    )

    # Alias deduplication in both directions
    assert resolve_platforms(["s390x-be", "s390x"]) == (get_platform("s390x"),)
    assert resolve_platforms(["s390x", " S390X-BE "]) == (get_platform("s390x"),)

    # Preserves first-seen order when combining explicit target + "all"
    win_first = resolve_platforms(["windows-x86_64", "all"])
    assert len(win_first) == 10
    assert win_first[0] is get_platform("windows-x86_64")
    assert tuple(p.name for p in win_first[1:]) == tuple(
        name for name in CANONICAL_PLATFORMS if name != "windows-x86_64"
    )
    assert resolve_platforms(["windows-x86_64,all,s390x-be"]) == win_first


@pytest.mark.parametrize(
    "bad_container",
    [
        "linux-x86_64",
        "all",
        "",
        b"wasm32",
        bytearray(b"jvm"),
        memoryview(b"jvm"),
        None,
        0,
        False,
        1,
        True,
        {"linux-x86_64", "wasm32"},
        {"linux-x86_64": 1},
    ],
)
def test_resolve_platforms_rejects_non_sequence_or_bytes_with_type_error(bad_container: Any) -> None:
    with pytest.raises(TypeError):
        resolve_platforms(bad_container)


def test_resolve_platforms_rejects_iterators_and_generators_with_type_error() -> None:
    empty_list: list[str] = []
    for non_seq in (
        (p for p in empty_list),
        (p for p in ["linux-x86_64"]),
        iter(empty_list),
        iter(["linux-x86_64"]),
        filter(None, empty_list),
    ):
        with pytest.raises(TypeError):
            resolve_platforms(non_seq)  # type: ignore[arg-type]


class _EmptyIterSequence(Sequence[str]):
    """Pathological Sequence with __len__ > 0 whose iteration immediately yields zero items."""

    def __len__(self) -> int:
        return 1

    @overload
    def __getitem__(self, index: int) -> str: ...

    @overload
    def __getitem__(self, index: slice) -> Sequence[str]: ...

    def __getitem__(self, index: int | slice) -> str | Sequence[str]:
        raise IndexError(index)


def test_resolve_platforms_rejects_empty_yielding_sequence_with_value_error() -> None:
    with pytest.raises(ValueError, match="must not be empty"):
        resolve_platforms(_EmptyIterSequence())


@pytest.mark.parametrize(
    "bad_spec",
    [
        (),
        [],
        [""],
        ["   "],
        ["linux-x86_64", ""],
        ["linux-x86_64,"],
        [",wasm32"],
        ["linux-x86_64,,wasm32"],
        ["linux-x86_64, ,wasm32"],
        [","],
        ["bogus"],
        ["linux-x86_64,bogus"],
        ["all", "bogus"],
        ["all,"],
        [123],
    ],
)
def test_resolve_platforms_rejects_malformed_or_unknown_with_value_error(bad_spec: Any) -> None:
    with pytest.raises(ValueError):
        resolve_platforms(bad_spec)


@pytest.mark.parametrize(
    ("lang", "expected"),
    [
        (".java", "jvm"),
        ("java", "jvm"),
        (" .JAVA ", "jvm"),
        (".ts", "node-v8"),
        (".js", "node-v8"),
        ("ts", "node-v8"),
        ("js", "node-v8"),
        ("typescript", "node-v8"),
        ("TypeScript", "node-v8"),
        ("javascript", "node-v8"),
        (" JavaScript ", "node-v8"),
        (".go", "linux-x86_64"),
        ("go", "linux-x86_64"),
        (".rs", "linux-x86_64"),
        ("rs", "linux-x86_64"),
        ("rust", "linux-x86_64"),
        (".c", "linux-x86_64"),
        (".cpp", "linux-x86_64"),
        (".cc", "linux-x86_64"),
        (".h", "linux-x86_64"),
        (".hpp", "linux-x86_64"),
        (".HPP", "linux-x86_64"),
        ("c", "linux-x86_64"),
        ("cpp", "linux-x86_64"),
        ("c++", "linux-x86_64"),
        (" C++ ", "linux-x86_64"),
        (".py", "linux-x86_64"),
        ("py", "linux-x86_64"),
        ("python", "linux-x86_64"),
        (".smt2", "linux-x86_64"),
        ("smt2", "linux-x86_64"),
        ("smtlib2", "linux-x86_64"),
        ("SMTLIB2", "linux-x86_64"),
    ],
)
def test_default_platform_for_language_supported(lang: str, expected: str) -> None:
    assert default_platform_for_language(lang) is PLATFORMS[expected]


@pytest.mark.parametrize(
    "bad_lang",
    [
        "",
        "   ",
        "..py",
        ".python",
        ".rust",
        ".javascript",
        ".md",
        ".yaml",
        ".json",
        ".txt",
        ".xml",
        ".toml",
        ".csv",
        ".class",
        ".jar",
        "ruby",
        "php",
        "unknown",
        None,
        123,
    ],
)
def test_default_platform_for_language_rejects_unsupported(bad_lang: Any) -> None:
    with pytest.raises(ValueError):
        default_platform_for_language(bad_lang)


def test_with_profile_method_and_helper() -> None:
    linux = get_platform("linux-x86_64")  # default rust_overflow_mode="debug"
    wasm = get_platform("wasm32")  # default rust_overflow_mode="release"

    # None and same-mode are identity no-ops
    assert linux.with_profile(None) is linux
    assert with_profile(linux, None) is linux
    assert linux.with_profile("debug") is linux
    assert with_profile(linux, " DEBUG ") is linux
    assert wasm.with_profile("release") is wasm
    assert with_profile(wasm, " Release ") is wasm

    # Changing mode produces a new frozen instance leaving original untouched
    linux_rel = linux.with_profile("release")
    assert linux_rel is not linux
    assert linux_rel.rust_overflow_mode == "release"
    assert linux.rust_overflow_mode == "debug"
    assert dataclasses.replace(linux_rel, rust_overflow_mode="debug") == linux
    assert with_profile(linux, " RELEASE ") == linux_rel

    wasm_dbg = with_profile(wasm, "debug")
    assert wasm_dbg is not wasm
    assert wasm_dbg.rust_overflow_mode == "debug"
    assert wasm.rust_overflow_mode == "release"
    assert dataclasses.replace(wasm_dbg, rust_overflow_mode="release") == wasm

    for bad_profile in ("", "   ", "fast", "opt", "checked", "rel", "wrapping", 123):
        with pytest.raises(ValueError):
            linux.with_profile(bad_profile)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            with_profile(linux, bad_profile)  # type: ignore[arg-type]

    for bad_platform in ("linux-x86_64", None, 123):
        with pytest.raises(TypeError, match="PlatformProfile"):
            with_profile(bad_platform, "debug")  # type: ignore[arg-type]
        with pytest.raises(TypeError, match="PlatformProfile"):
            with_profile(bad_platform, None)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# 3. AxiomResult Backward Compatibility & VerificationOptions Validation
# ---------------------------------------------------------------------------


def test_axiom_result_backward_compatibility_and_optional_metadata() -> None:
    r4 = AxiomResult("a1", "crosshair-z3", VerdictStatus.PROVED, "ok")
    assert r4.counterexample is None
    assert r4.elapsed_ms == 0.0
    assert r4.language is None
    assert r4.platform is None
    assert r4.source_file is None

    r6 = AxiomResult("a2", "crosshair-z3", VerdictStatus.REFUTED, "bad", "x=0", 12.5)
    assert r6.counterexample == "x=0"
    assert r6.elapsed_ms == 12.5
    assert r6.language is None
    assert r6.platform is None
    assert r6.source_file is None

    r_meta = AxiomResult(
        axiom_id="a3@wasm32",
        prover="polyglot-z3",
        status=VerdictStatus.PROVED,
        message="ok",
        counterexample=None,
        elapsed_ms=3.2,
        language="rust",
        platform="wasm32",
        source_file="examples/rust/dma.rs",
    )
    assert r_meta.language == "rust"
    assert r_meta.platform == "wasm32"
    assert r_meta.source_file == "examples/rust/dma.rs"

    # Frozen and hashable
    assert len({r4, r6, r_meta}) == 3
    with pytest.raises(dataclasses.FrozenInstanceError):
        r_meta.platform = "jvm"  # type: ignore[misc]


def test_verification_options_defaults_and_valid_overrides() -> None:
    defaults = VerificationOptions()
    assert defaults.timeout == 10.0
    assert defaults.per_path_timeout == 3.0
    assert defaults.platforms == ()
    assert defaults.profile is None
    assert defaults.rlimit is None
    assert defaults.native_check is False

    # Tight timeout < default per_path_timeout=3.0 MUST be permitted
    tight = VerificationOptions(timeout=0.2)
    assert tight.timeout == 0.2
    assert tight.per_path_timeout == 3.0

    custom = VerificationOptions(
        timeout=5,
        per_path_timeout=1,
        platforms=("linux-x86_64", "wasm32"),
        profile="release",
        rlimit=500_000,
        native_check=True,
    )
    assert custom.profile == "release"
    assert custom.rlimit == 500_000
    assert custom.native_check is True
    assert len({defaults, tight, custom}) == 3

    with pytest.raises(dataclasses.FrozenInstanceError):
        custom.timeout = 20.0  # type: ignore[misc]


@pytest.mark.parametrize(
    "bad_kwargs",
    [
        {"timeout": float("nan")},
        {"timeout": float("inf")},
        {"timeout": float("-inf")},
        {"timeout": 0},
        {"timeout": 0.0},
        {"timeout": -0.0},
        {"timeout": -1.0},
        {"timeout": True},
        {"timeout": False},
        {"timeout": 10**400},
        {"timeout": -(10**400)},
        {"timeout": "10.0"},
        {"timeout": None},
        {"per_path_timeout": float("nan")},
        {"per_path_timeout": float("inf")},
        {"per_path_timeout": float("-inf")},
        {"per_path_timeout": 0},
        {"per_path_timeout": -0.5},
        {"per_path_timeout": True},
        {"per_path_timeout": False},
        {"per_path_timeout": 10**400},
        {"per_path_timeout": "3.0"},
        {"platforms": "linux-x86_64"},
        {"platforms": ["linux-x86_64"]},
        {"platforms": ("",)},
        {"platforms": ("   ",)},
        {"platforms": ("linux-x86_64", "")},
        {"platforms": (123,)},
        {"profile": ""},
        {"profile": "   "},
        {"profile": "DEBUG"},
        {"profile": "Release"},
        {"profile": " debug "},
        {"profile": "fast"},
        {"profile": 123},
        {"rlimit": 0},
        {"rlimit": -1},
        {"rlimit": True},
        {"rlimit": False},
        {"rlimit": 1.5},
        {"rlimit": 10.0},
        {"rlimit": "100"},
        {"native_check": 1},
        {"native_check": 0},
        {"native_check": "true"},
        {"native_check": None},
    ],
)
def test_verification_options_rejects_invalid_values(bad_kwargs: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        VerificationOptions(**bad_kwargs)


# ---------------------------------------------------------------------------
# 4. CrossHairProver Timeout Hardening & CLI --timeout Non-Finite Rejection
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_timeout",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        0,
        0.0,
        -0.0,
        -1.0,
        True,
        False,
        10**400,
        -(10**400),
        "5.0",
    ],
)
def test_crosshair_prover_rejects_invalid_timeouts(bad_timeout: Any) -> None:
    with pytest.raises(ValueError, match="positive finite"):
        CrossHairProver(per_condition_timeout=bad_timeout)
    with pytest.raises(ValueError, match="positive finite"):
        CrossHairProver(per_path_timeout=bad_timeout)


def test_crosshair_prover_allows_tight_condition_timeout_below_default_path_timeout() -> None:
    prover = CrossHairProver(per_condition_timeout=0.2)
    assert prover.per_condition_timeout == 0.2
    assert prover.per_path_timeout == 3.0


@pytest.mark.parametrize(
    ("raw_timeout", "expected_exit"),
    [
        ("nan", 1),
        ("NaN", 1),
        ("inf", 1),
        ("+inf", 1),
        ("-inf", 1),
        ("Infinity", 1),
        ("-Infinity", 1),
        ("0", 1),
        ("-1", 1),
        ("notanum", 2),
    ],
)
def test_cli_rejects_non_finite_and_invalid_timeouts(
    tmp_path: Path,
    raw_timeout: str,
    expected_exit: int,
) -> None:
    mod = tmp_path / "inc_axioms.py"
    mod.write_text(
        "import icontract\n\n@icontract.ensure(lambda x, result: result == x + 1)\ndef inc(x: int) -> int:\n"
        "    return x + 1\n",
        encoding="utf-8",
    )
    runner = CliRunner()
    res = runner.invoke(main, ["verify", str(mod), "--timeout", raw_timeout])
    assert res.exit_code == expected_exit, res.output
    if expected_exit == 1:
        assert "[ERROR]" in res.output


# ---------------------------------------------------------------------------
# 5. CrossHairProver Async & Async-Generator Zero-Warning Fail-Closed Guard
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("case_name", "source"),
    [
        pytest.param(
            "plain_async",
            "async def axiom_async(x: int) -> int:\n    return x + 1\n",
            id="plain_async",
        ),
        pytest.param(
            "ensure_async",
            "import icontract\n\n"
            "@icontract.ensure(lambda x, result: result >= 0)\n"
            "async def axiom_async(x: int) -> int:\n"
            "    return x * x\n",
            id="ensure_async",
        ),
        pytest.param(
            "require_ensure_async",
            "import icontract\n\n"
            "@icontract.require(lambda x: x > 0)\n"
            "@icontract.ensure(lambda x, result: result > x)\n"
            "async def axiom_async(x: int) -> int:\n"
            "    return x + 1\n",
            id="require_ensure_async",
        ),
        pytest.param(
            "require_only_async",
            "import icontract\n\n"
            "@icontract.require(lambda x: x > 0)\n"
            "async def axiom_async(x: int) -> int:\n"
            "    return x + 1\n",
            id="require_only_async",
        ),
        pytest.param(
            "plain_async_gen",
            "from collections.abc import AsyncIterator\n\n"
            "async def axiom_async(x: int) -> AsyncIterator[int]:\n"
            "    yield x\n",
            id="plain_async_gen",
        ),
        pytest.param(
            "ensure_async_gen",
            "from collections.abc import AsyncIterator\n"
            "import icontract\n\n"
            "@icontract.ensure(lambda x, result: result is not None)\n"
            "async def axiom_async(x: int) -> AsyncIterator[int]:\n"
            "    yield x\n",
            id="ensure_async_gen",
        ),
        pytest.param(
            "pep316_async",
            'async def axiom_async(x: int) -> int:\n    """\n    pre: x >= 0\n    post: __return__ >= 0\n    """\n'
            "    return x + 1\n",
            id="pep316_async",
        ),
        pytest.param(
            "wraps_sync_over_async",
            "import functools\n\n"
            "def _sync_decorator(fn):\n"
            "    @functools.wraps(fn)\n"
            "    def wrapper(x: int) -> object:\n"
            "        return fn(x)\n"
            "    return wrapper\n\n"
            "@_sync_decorator\n"
            "async def axiom_async(x: int) -> int:\n"
            "    return x + 1\n",
            id="wraps_sync_over_async",
        ),
        pytest.param(
            "wraps_async_over_sync",
            "import functools\n\n"
            "def _async_decorator(fn):\n"
            "    @functools.wraps(fn)\n"
            "    async def wrapper(x: int) -> int:\n"
            "        return fn(x)\n"
            "    return wrapper\n\n"
            "@_async_decorator\n"
            "def axiom_async(x: int) -> int:\n"
            "    return x + 1\n",
            id="wraps_async_over_sync",
        ),
    ],
)
def test_crosshair_prover_async_variants_fail_closed_zero_warnings(
    tmp_path: Path,
    case_name: str,
    source: str,
) -> None:
    mod = tmp_path / f"{case_name}_axioms.py"
    mod.write_text(source, encoding="utf-8")

    prover = CrossHairProver(per_condition_timeout=2.0, per_path_timeout=1.0)
    results = prover.verify(mod)
    gc.collect()

    assert len(results) == 1
    result = results[0]
    assert result.axiom_id == "axiom_async"
    assert result.prover == "crosshair-z3"
    assert result.status is VerdictStatus.UNKNOWN
    assert result.message == "Async coroutine axioms are not supported for symbolic execution."
    assert result.counterexample is None
    assert result.language is None
    assert result.platform is None
    assert result.source_file is None
    assert VerificationSummary(results=tuple(results)).ok is False


def test_is_async_callable_handles_cyclic_wrapped_chain() -> None:
    def cyclic(x: int) -> int:
        return x

    cyclic.__wrapped__ = cyclic  # type: ignore[attr-defined]
    assert _is_async_callable(cyclic) is False


def test_crosshair_prover_mixed_sync_and_async_module(tmp_path: Path) -> None:
    mod = tmp_path / "mixed_axioms.py"
    mod.write_text(
        "import icontract\n\n"
        "@icontract.require(lambda x: x >= 0)\n"
        "@icontract.ensure(lambda x, result: result == x + 1)\n"
        "def axiom_sync_ok(x: int) -> int:\n"
        "    return x + 1\n\n"
        "@icontract.ensure(lambda x, result: result >= 0)\n"
        "async def axiom_async_unsupported(x: int) -> int:\n"
        "    return x * x\n",
        encoding="utf-8",
    )

    prover = CrossHairProver(per_condition_timeout=5.0, per_path_timeout=2.0)
    results = prover.verify(mod)
    gc.collect()

    by_id = {r.axiom_id: r for r in results}
    assert set(by_id) == {"axiom_sync_ok", "axiom_async_unsupported"}
    assert by_id["axiom_sync_ok"].status is VerdictStatus.PROVED
    assert by_id["axiom_async_unsupported"].status is VerdictStatus.UNKNOWN
    assert VerificationSummary(results=tuple(results)).ok is False

    runner = CliRunner()
    res = runner.invoke(main, ["verify", str(mod), "--format", "json"])
    gc.collect()
    assert res.exit_code == 2, res.output
    payload = json.loads(res.output)
    assert payload["ok"] is False
    expected_keys = {"axiom_id", "prover", "status", "message", "counterexample", "elapsed_ms"}
    for row in payload["results"]:
        assert set(row.keys()) == expected_keys


def test_crosshair_async_subprocess_strict_warnings_error(tmp_path: Path) -> None:
    mod = tmp_path / "strict_warn_async.py"
    mod.write_text(
        "from collections.abc import AsyncIterator\n"
        "import icontract\n\n"
        "@icontract.ensure(lambda x, result: result >= 0)\n"
        "async def axiom_coro(x: int) -> int:\n"
        "    return x * x\n\n"
        "@icontract.ensure(lambda x, result: result is not None)\n"
        "async def axiom_asyncgen(x: int) -> AsyncIterator[int]:\n"
        "    yield x\n",
        encoding="utf-8",
    )

    script = (
        "import gc\n"
        "from pathlib import Path\n"
        "from first_ade.ports import VerdictStatus\n"
        "from first_ade.provers.crosshair_prover import CrossHairProver\n"
        f"results = CrossHairProver(per_condition_timeout=2.0, per_path_timeout=1.0).verify(Path({str(mod)!r}))\n"
        "gc.collect()\n"
        "assert len(results) == 2\n"
        "assert all(r.status is VerdictStatus.UNKNOWN for r in results)\n"
    )
    proc = subprocess.run(
        [sys.executable, "-W", "error", "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout!r}\nstderr={proc.stderr!r}"
    assert proc.stderr == ""


# ---------------------------------------------------------------------------
# 6. CrossHairProver Cyclic __wrapped__, Async icontract Predicates & Error Containment
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("case_name", "source"),
    [
        pytest.param(
            "self_cycle",
            "def axiom_cyclic(x: int) -> int:\n    return x\n\naxiom_cyclic.__wrapped__ = axiom_cyclic\n",
            id="self_cycle",
        ),
        pytest.param(
            "two_node_cycle",
            "def _helper(x: int) -> int:\n    return x\n\n"
            "def axiom_cyclic(x: int) -> int:\n    return x\n\n"
            "axiom_cyclic.__wrapped__ = _helper\n"
            "_helper.__wrapped__ = axiom_cyclic\n",
            id="two_node_cycle",
        ),
        pytest.param(
            "decorated_sync_cycle",
            "import icontract\n\n"
            "@icontract.ensure(lambda x, result: result == x)\n"
            "def axiom_cyclic(x: int) -> int:\n"
            "    return x\n\n"
            "axiom_cyclic.__wrapped__ = axiom_cyclic\n",
            id="decorated_sync_cycle",
        ),
        pytest.param(
            "predicate_cycle",
            "import icontract\n\n"
            "def _pred(x: int, result: int) -> bool:\n"
            "    return result == x\n\n"
            "@icontract.ensure(_pred)\n"
            "def axiom_cyclic(x: int) -> int:\n"
            "    return x\n\n"
            "_pred.__wrapped__ = _pred\n",
            id="predicate_cycle",
        ),
    ],
)
def test_crosshair_prover_cyclic_wrapped_fails_closed_promptly(
    tmp_path: Path,
    case_name: str,
    source: str,
) -> None:
    mod = tmp_path / f"cyclic_{case_name}.py"
    mod.write_text(source, encoding="utf-8")

    prover = CrossHairProver(per_condition_timeout=1.0, per_path_timeout=0.5)
    results = prover.verify(mod)

    assert len(results) == 1
    result = results[0]
    assert result.axiom_id == "axiom_cyclic"
    assert result.prover == "crosshair-z3"
    assert result.status is VerdictStatus.UNKNOWN
    assert "Cyclic __wrapped__" in result.message
    assert result.counterexample is None
    assert result.language is None
    assert result.platform is None
    assert result.source_file is None

    runner = CliRunner()
    cli_res = runner.invoke(main, ["verify", str(mod), "--timeout", "1", "--format", "json"])
    assert cli_res.exit_code == 2, cli_res.output
    payload = json.loads(cli_res.output)
    assert payload["ok"] is False
    assert payload["results"][0]["status"] == "unknown"
    assert set(payload["results"][0].keys()) == {
        "axiom_id",
        "prover",
        "status",
        "message",
        "counterexample",
        "elapsed_ms",
    }


@pytest.mark.parametrize(
    ("case_name", "source"),
    [
        pytest.param(
            "ensure_async_false",
            "import icontract\n\n"
            "async def _always_false(x: int, result: int) -> bool:\n"
            "    return False\n\n"
            "@icontract.ensure(_always_false)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="ensure_async_false",
        ),
        pytest.param(
            "require_async_false",
            "import icontract\n\n"
            "async def _always_false_pre(x: int) -> bool:\n"
            "    return False\n\n"
            "@icontract.require(_always_false_pre)\n"
            "@icontract.ensure(lambda x, result: result == x)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="require_async_false",
        ),
        pytest.param(
            "snapshot_async",
            "import icontract\n\n"
            "async def _async_snap(x: int) -> int:\n"
            "    return x\n\n"
            "@icontract.snapshot(_async_snap, name='x')\n"
            "@icontract.ensure(lambda OLD, x, result: result == x and OLD.x is not None)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="snapshot_async",
        ),
        pytest.param(
            "ensure_async_generator_pred",
            "from collections.abc import AsyncIterator\n"
            "import icontract\n\n"
            "async def _agen_pred(x: int, result: int) -> AsyncIterator[bool]:\n"
            "    yield False\n\n"
            "@icontract.ensure(_agen_pred)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="ensure_async_generator_pred",
        ),
        pytest.param(
            "ensure_partial_async_pred",
            "import functools\n"
            "import icontract\n\n"
            "async def _async_pred(flag: bool, x: int, result: int) -> bool:\n"
            "    return flag\n\n"
            "@icontract.ensure(functools.partial(_async_pred, False))\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="ensure_partial_async_pred",
        ),
        pytest.param(
            "ensure_callable_instance_coro",
            "import icontract\n\n"
            "class _AsyncPred:\n"
            "    async def __call__(self, x: int, result: int) -> bool:\n"
            "        return False\n\n"
            "@icontract.ensure(_AsyncPred())\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="ensure_callable_instance_coro",
        ),
        pytest.param(
            "ensure_callable_instance_asyncgen",
            "from collections.abc import AsyncIterator\n"
            "import icontract\n\n"
            "class _AsyncGenPred:\n"
            "    async def __call__(self, x: int, result: int) -> AsyncIterator[bool]:\n"
            "        yield False\n\n"
            "@icontract.ensure(_AsyncGenPred())\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="ensure_callable_instance_asyncgen",
        ),
        pytest.param(
            "ensure_shadowed_callable_instance_coro",
            "import icontract\n\n"
            "class _ShadowedAsyncPred:\n"
            "    async def __call__(self, x: int, result: int) -> bool:\n"
            "        return False\n\n"
            "_pred = _ShadowedAsyncPred()\n"
            "_pred.__call__ = lambda x, result: True\n\n"
            "@icontract.ensure(_pred)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="ensure_shadowed_callable_instance_coro",
        ),
        pytest.param(
            "direct_contract_in_preconditions",
            "import icontract\n\n"
            "async def _async_pre(x: int) -> bool:\n"
            "    return False\n\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n\n"
            "class _DirectContract:\n"
            "    condition = _async_pre\n\n"
            "axiom_target.__preconditions__ = [_DirectContract()]\n",
            id="direct_contract_in_preconditions",
        ),
    ],
)
def test_crosshair_prover_async_icontract_predicates_and_snapshots_fail_closed(
    tmp_path: Path,
    case_name: str,
    source: str,
) -> None:
    mod = tmp_path / f"async_contract_{case_name}.py"
    mod.write_text(source, encoding="utf-8")

    prover = CrossHairProver(per_condition_timeout=2.0, per_path_timeout=1.0)
    results = prover.verify(mod)
    gc.collect()

    assert len(results) == 1
    result = results[0]
    assert result.axiom_id == "axiom_target"
    assert result.prover == "crosshair-z3"
    assert result.status is VerdictStatus.UNKNOWN
    assert "contract predicates or snapshots" in result.message
    assert result.counterexample is None
    assert VerificationSummary(results=tuple(results)).ok is False

    runner = CliRunner()
    cli_res = runner.invoke(main, ["verify", str(mod), "--format", "json"])
    gc.collect()
    assert cli_res.exit_code == 2, cli_res.output
    payload = json.loads(cli_res.output)
    assert payload["ok"] is False
    assert payload["results"][0]["status"] == "unknown"


def test_crosshair_async_icontract_subprocess_strict_warnings_error(tmp_path: Path) -> None:
    mod = tmp_path / "strict_warn_async_contracts.py"
    mod.write_text(
        "from collections.abc import AsyncIterator\n"
        "import functools\n"
        "import icontract\n\n"
        "async def _always_false(x: int, result: int) -> bool:\n"
        "    return False\n\n"
        "async def _always_false_pre(x: int) -> bool:\n"
        "    return False\n\n"
        "async def _async_snap(x: int) -> int:\n"
        "    return x\n\n"
        "async def _agen_pred(x: int, result: int) -> AsyncIterator[bool]:\n"
        "    yield False\n\n"
        "async def _partial_pred(flag: bool, x: int, result: int) -> bool:\n"
        "    return flag\n\n"
        "class _CoroCallable:\n"
        "    async def __call__(self, x: int, result: int) -> bool:\n"
        "        return False\n\n"
        "class _AgenCallable:\n"
        "    async def __call__(self, x: int, result: int) -> AsyncIterator[bool]:\n"
        "        yield False\n\n"
        "@icontract.ensure(_always_false)\n"
        "def axiom_ensure_async(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.require(_always_false_pre)\n"
        "@icontract.ensure(lambda x, result: result == x)\n"
        "def axiom_require_async(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.snapshot(_async_snap, name='x')\n"
        "@icontract.ensure(lambda OLD, x, result: result == x and OLD.x is not None)\n"
        "def axiom_snap_async(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_agen_pred)\n"
        "def axiom_agen_pred(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(functools.partial(_partial_pred, False))\n"
        "def axiom_partial_pred(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_CoroCallable())\n"
        "def axiom_coro_callable(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_AgenCallable())\n"
        "def axiom_agen_callable(x: int) -> int:\n"
        "    return x\n",
        encoding="utf-8",
    )

    script = (
        "import gc\n"
        "from pathlib import Path\n"
        "from first_ade.ports import VerdictStatus\n"
        "from first_ade.provers.crosshair_prover import CrossHairProver\n"
        f"results = CrossHairProver(per_condition_timeout=2.0, per_path_timeout=1.0).verify(Path({str(mod)!r}))\n"
        "gc.collect()\n"
        "assert len(results) == 7, len(results)\n"
        "assert all(r.status is VerdictStatus.UNKNOWN for r in results), results\n"
    )
    proc = subprocess.run(
        [sys.executable, "-W", "error", "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout!r}\nstderr={proc.stderr!r}"
    assert proc.stderr == ""

    cli_proc = subprocess.run(
        [sys.executable, "-W", "error", "-m", "first_ade.cli", "verify", str(mod), "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert cli_proc.returncode == 2, f"stdout={cli_proc.stdout!r}\nstderr={cli_proc.stderr!r}"
    assert cli_proc.stderr == ""
    payload = json.loads(cli_proc.stdout)
    assert payload["ok"] is False
    assert len(payload["results"]) == 7
    assert all(row["status"] == "unknown" for row in payload["results"])


def test_crosshair_prover_sync_bound_method_and_callable_dag_still_proves(tmp_path: Path) -> None:
    mod = tmp_path / "sync_dag_predicates.py"
    mod.write_text(
        "import functools\n"
        "import icontract\n\n"
        "def _wrap(fn):\n"
        "    @functools.wraps(fn)\n"
        "    def inner(*args, **kwargs):\n"
        "        return fn(*args, **kwargs)\n"
        "    return inner\n\n"
        "class _SyncChecker:\n"
        "    @_wrap\n"
        "    def check(self, x: int, result: int) -> bool:\n"
        "        return result == x + 1\n\n"
        "_checker = _SyncChecker()\n\n"
        "@icontract.ensure(_checker.check)\n"
        "def axiom_bound_method_dag(x: int) -> int:\n"
        "    return x + 1\n",
        encoding="utf-8",
    )

    prover = CrossHairProver(per_condition_timeout=5.0, per_path_timeout=2.0)
    results = prover.verify(mod)
    assert len(results) == 1
    assert results[0].axiom_id == "axiom_bound_method_dag"
    assert results[0].status is VerdictStatus.PROVED


def test_crosshair_prover_broken_wrapped_contained_and_sibling_still_proved(tmp_path: Path) -> None:
    mod = tmp_path / "broken_wrapped_sibling.py"
    mod.write_text(
        "import icontract\n\n"
        "class _Bad:\n"
        "    def __getattr__(self, name: str) -> object:\n"
        "        raise RuntimeError('boom on getattr')\n\n"
        "def axiom_broken_wrapped(x: int) -> int:\n"
        "    return x + 1\n\n"
        "axiom_broken_wrapped.__wrapped__ = _Bad()\n\n"
        "@icontract.ensure(lambda x, result: result == x + 1)\n"
        "def axiom_valid_sibling(x: int) -> int:\n"
        "    return x + 1\n",
        encoding="utf-8",
    )

    prover = CrossHairProver(per_condition_timeout=5.0, per_path_timeout=2.0)
    results = prover.verify(mod)

    by_id = {r.axiom_id: r for r in results}
    assert set(by_id) == {"axiom_broken_wrapped", "axiom_valid_sibling"}
    assert by_id["axiom_broken_wrapped"].status is VerdictStatus.UNKNOWN
    assert by_id["axiom_broken_wrapped"].message.startswith("Prover error:")
    assert "boom on getattr" in by_id["axiom_broken_wrapped"].message
    assert by_id["axiom_valid_sibling"].status is VerdictStatus.PROVED
    assert VerificationSummary(results=tuple(results)).ok is False


# ---------------------------------------------------------------------------
# 7. CrossHairProver Class Dunders, Partial Subclasses, Partialmethod & Bounded Traversal
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("case_name", "source"),
    [
        pytest.param(
            "async_new_ensure",
            "import icontract\n\n"
            "class _AsyncNew:\n"
            "    async def __new__(cls, x: int, result: int):\n"
            "        return False\n\n"
            "@icontract.ensure(_AsyncNew)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="async_new_ensure",
        ),
        pytest.param(
            "asyncgen_new_ensure",
            "import icontract\n\n"
            "class _AsyncGenNew:\n"
            "    async def __new__(cls, x: int, result: int):\n"
            "        yield False\n\n"
            "@icontract.ensure(_AsyncGenNew)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="asyncgen_new_ensure",
        ),
        pytest.param(
            "async_new_require",
            "import icontract\n\n"
            "class _AsyncNewPre:\n"
            "    async def __new__(cls, x: int):\n"
            "        return False\n\n"
            "@icontract.require(_AsyncNewPre)\n"
            "@icontract.ensure(lambda x, result: result == x)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="async_new_require",
        ),
        pytest.param(
            "async_new_snapshot",
            "import icontract\n\n"
            "class _AsyncNewSnap:\n"
            "    async def __new__(cls, x: int):\n"
            "        return x\n\n"
            "@icontract.snapshot(_AsyncNewSnap, name='x')\n"
            "@icontract.ensure(lambda OLD, x, result: result == x and OLD.x is not None)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="async_new_snapshot",
        ),
        pytest.param(
            "async_init_ensure",
            "import icontract\n\n"
            "class _AsyncInit:\n"
            "    async def __init__(self, x: int, result: int) -> None:\n"
            "        pass\n\n"
            "@icontract.ensure(_AsyncInit)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="async_init_ensure",
        ),
        pytest.param(
            "async_bool_ensure",
            "import icontract\n\n"
            "class _AsyncBool:\n"
            "    def __init__(self, x: int, result: int) -> None:\n"
            "        pass\n\n"
            "    async def __bool__(self) -> bool:\n"
            "        return False\n\n"
            "@icontract.ensure(_AsyncBool)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="async_bool_ensure",
        ),
        pytest.param(
            "async_len_ensure",
            "import icontract\n\n"
            "class _AsyncLen:\n"
            "    def __init__(self, x: int, result: int) -> None:\n"
            "        pass\n\n"
            "    async def __len__(self) -> int:\n"
            "        return 0\n\n"
            "@icontract.ensure(_AsyncLen)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="async_len_ensure",
        ),
        pytest.param(
            "inherited_async_new",
            "import icontract\n\n"
            "class _BaseNew:\n"
            "    async def __new__(cls, x: int, result: int):\n"
            "        return False\n\n"
            "class _SubNew(_BaseNew):\n"
            "    pass\n\n"
            "@icontract.ensure(_SubNew)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="inherited_async_new",
        ),
        pytest.param(
            "passthrough_metaclass_async_new",
            "import icontract\n\n"
            "class _PassMeta(type):\n"
            "    pass\n\n"
            "class _AsyncNewMeta(metaclass=_PassMeta):\n"
            "    async def __new__(cls, x: int, result: int):\n"
            "        return False\n\n"
            "@icontract.ensure(_AsyncNewMeta)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="passthrough_metaclass_async_new",
        ),
        pytest.param(
            "sync_custom_metaclass_async_new",
            "import icontract\n\n"
            "class _SyncMeta(type):\n"
            "    def __call__(cls, *args, **kwargs):\n"
            "        return super().__call__(*args, **kwargs)\n\n"
            "class _AsyncNewSyncMeta(metaclass=_SyncMeta):\n"
            "    async def __new__(cls, x: int, result: int):\n"
            "        return False\n\n"
            "@icontract.ensure(_AsyncNewSyncMeta)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="sync_custom_metaclass_async_new",
        ),
        pytest.param(
            "wraps_async_new",
            "import functools\n"
            "import icontract\n\n"
            "async def _raw_async(cls, x: int, result: int):\n"
            "    return False\n\n"
            "class _WrappedNew:\n"
            "    @functools.wraps(_raw_async)\n"
            "    def __new__(cls, x: int, result: int):\n"
            "        return _raw_async(cls, x, result)\n\n"
            "@icontract.ensure(_WrappedNew)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="wraps_async_new",
        ),
        pytest.param(
            "partial_assigned_to_new",
            "import functools\n"
            "import icontract\n\n"
            "async def _raw_async(flag: bool, cls, x: int, result: int):\n"
            "    return flag\n\n"
            "class _PartialNew:\n"
            "    __new__ = functools.partial(_raw_async, False)\n\n"
            "@icontract.ensure(_PartialNew)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="partial_assigned_to_new",
        ),
    ],
)
def test_crosshair_prover_async_class_dunders_fail_closed(
    tmp_path: Path,
    case_name: str,
    source: str,
) -> None:
    mod = tmp_path / f"class_dunder_{case_name}.py"
    mod.write_text(source, encoding="utf-8")

    prover = CrossHairProver(per_condition_timeout=2.0, per_path_timeout=1.0)
    results = prover.verify(mod)
    gc.collect()

    assert len(results) == 1
    result = results[0]
    assert result.axiom_id == "axiom_target"
    assert result.prover == "crosshair-z3"
    assert result.status is VerdictStatus.UNKNOWN
    assert "contract predicates or snapshots" in result.message
    assert result.counterexample is None
    assert VerificationSummary(results=tuple(results)).ok is False

    runner = CliRunner()
    cli_res = runner.invoke(main, ["verify", str(mod), "--format", "json"])
    gc.collect()
    assert cli_res.exit_code == 2, cli_res.output
    payload = json.loads(cli_res.output)
    assert payload["ok"] is False
    assert payload["results"][0]["status"] == "unknown"
    assert set(payload["results"][0].keys()) == {
        "axiom_id",
        "prover",
        "status",
        "message",
        "counterexample",
        "elapsed_ms",
    }


@pytest.mark.parametrize(
    ("case_name", "source"),
    [
        pytest.param(
            "partial_subclass_coro_ensure",
            "import functools\n"
            "import icontract\n\n"
            "def _sync_true(x: int, result: int) -> bool:\n"
            "    return True\n\n"
            "class _AsyncPartial(functools.partial):\n"
            "    __name__ = '_async_partial'\n\n"
            "    async def __call__(self, *args, **kwargs):\n"
            "        return False\n\n"
            "@icontract.ensure(_AsyncPartial(_sync_true))\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="partial_subclass_coro_ensure",
        ),
        pytest.param(
            "partial_subclass_asyncgen_ensure",
            "import functools\n"
            "import icontract\n\n"
            "def _sync_true(x: int, result: int) -> bool:\n"
            "    return True\n\n"
            "class _AsyncGenPartial(functools.partial):\n"
            "    __name__ = '_asyncgen_partial'\n\n"
            "    async def __call__(self, *args, **kwargs):\n"
            "        yield False\n\n"
            "@icontract.ensure(_AsyncGenPartial(_sync_true))\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="partial_subclass_asyncgen_ensure",
        ),
        pytest.param(
            "partial_subclass_coro_require",
            "import functools\n"
            "import icontract\n\n"
            "def _sync_true(x: int) -> bool:\n"
            "    return True\n\n"
            "class _AsyncPartialPre(functools.partial):\n"
            "    __name__ = '_async_partial_pre'\n\n"
            "    async def __call__(self, *args, **kwargs):\n"
            "        return False\n\n"
            "@icontract.require(_AsyncPartialPre(_sync_true))\n"
            "@icontract.ensure(lambda x, result: result == x)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="partial_subclass_coro_require",
        ),
        pytest.param(
            "partial_subclass_coro_snapshot",
            "import functools\n"
            "import icontract\n\n"
            "def _sync_snap(x: int) -> int:\n"
            "    return x\n\n"
            "class _AsyncPartialSnap(functools.partial):\n"
            "    __name__ = '_async_partial_snap'\n\n"
            "    async def __call__(self, *args, **kwargs):\n"
            "        return 0\n\n"
            "@icontract.snapshot(_AsyncPartialSnap(_sync_snap), name='x')\n"
            "@icontract.ensure(lambda OLD, x, result: result == x and OLD.x is not None)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="partial_subclass_coro_snapshot",
        ),
        pytest.param(
            "partialmethod_bound_partial_ensure",
            "import functools\n"
            "import icontract\n\n"
            "async def _always_false(flag: bool, self_obj: object, x: int, result: int) -> bool:\n"
            "    return flag\n\n"
            "class _Checker:\n"
            "    check = functools.partialmethod(functools.partial(_always_false, False))\n\n"
            "_checker = _Checker()\n\n"
            "@icontract.ensure(_checker.check)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="partialmethod_bound_partial_ensure",
        ),
        pytest.param(
            "partialmethod_bound_callable_instance_ensure",
            "import functools\n"
            "import icontract\n\n"
            "class _AsyncCallable:\n"
            "    async def __call__(self, self_obj: object, x: int, result: int) -> bool:\n"
            "        return False\n\n"
            "class _Checker:\n"
            "    check = functools.partialmethod(_AsyncCallable())\n\n"
            "_checker = _Checker()\n\n"
            "@icontract.ensure(_checker.check)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="partialmethod_bound_callable_instance_ensure",
        ),
        pytest.param(
            "partialmethod_unbound_partial_ensure",
            "import functools\n"
            "import icontract\n\n"
            "async def _always_false(flag: bool, x: int, result: int) -> bool:\n"
            "    return flag\n\n"
            "class _Checker:\n"
            "    check = functools.partialmethod(functools.partial(_always_false, False))\n\n"
            "@icontract.ensure(_Checker.check)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="partialmethod_unbound_partial_ensure",
        ),
        pytest.param(
            "partialmethod_dunder_call_ensure",
            "import functools\n"
            "import icontract\n\n"
            "async def _always_false(flag: bool, self_obj: object, x: int, result: int) -> bool:\n"
            "    return flag\n\n"
            "class _Checker:\n"
            "    __name__ = '_checker'\n"
            "    __call__ = functools.partialmethod(functools.partial(_always_false, False))\n\n"
            "@icontract.ensure(_Checker())\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="partialmethod_dunder_call_ensure",
        ),
        pytest.param(
            "singledispatch_named_partial_ensure",
            "import functools\n"
            "import icontract\n\n"
            "@functools.singledispatch\n"
            "def _sd(tag: object, x: int, result: int) -> bool:\n"
            "    return False\n\n"
            "@_sd.register(int)\n"
            "async def _sd_int(tag: int, x: int, result: int) -> bool:\n"
            "    return False\n\n"
            "class _NamedPartial(functools.partial):\n"
            "    __name__ = '_sd_partial'\n\n"
            "@icontract.ensure(_NamedPartial(_sd, 0))\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="singledispatch_named_partial_ensure",
        ),
        pytest.param(
            "invariant_async_callable_class_ensure",
            "import icontract\n\n"
            "class _AsyncInv:\n"
            "    async def __call__(self) -> bool:\n"
            "        return False\n\n"
            "@icontract.invariant(_AsyncInv())\n"
            "class _InvPred:\n"
            "    def __init__(self, x: int, result: int) -> None:\n"
            "        pass\n\n"
            "@icontract.ensure(_InvPred)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="invariant_async_callable_class_ensure",
        ),
    ],
)
def test_crosshair_prover_async_partial_subclass_and_partialmethod_fail_closed(
    tmp_path: Path,
    case_name: str,
    source: str,
) -> None:
    mod = tmp_path / f"partial_pm_{case_name}.py"
    mod.write_text(source, encoding="utf-8")

    prover = CrossHairProver(per_condition_timeout=2.0, per_path_timeout=1.0)
    results = prover.verify(mod)
    gc.collect()

    assert len(results) == 1
    result = results[0]
    assert result.axiom_id == "axiom_target"
    assert result.prover == "crosshair-z3"
    assert result.status is VerdictStatus.UNKNOWN
    assert "contract predicates or snapshots" in result.message
    assert result.counterexample is None
    assert VerificationSummary(results=tuple(results)).ok is False

    runner = CliRunner()
    cli_res = runner.invoke(main, ["verify", str(mod), "--format", "json"])
    gc.collect()
    assert cli_res.exit_code == 2, cli_res.output
    payload = json.loads(cli_res.output)
    assert payload["ok"] is False
    assert payload["results"][0]["status"] == "unknown"
    assert set(payload["results"][0].keys()) == {
        "axiom_id",
        "prover",
        "status",
        "message",
        "counterexample",
        "elapsed_ms",
    }


def test_crosshair_iteration3_async_variants_subprocess_strict_warnings_error(tmp_path: Path) -> None:
    mod = tmp_path / "strict_warn_it3_async.py"
    mod.write_text(
        "import functools\n"
        "import icontract\n\n"
        "class _AsyncNew:\n"
        "    async def __new__(cls, x: int, result: int):\n"
        "        return False\n\n"
        "class _AsyncGenNew:\n"
        "    async def __new__(cls, x: int, result: int):\n"
        "        yield False\n\n"
        "class _AsyncNewPre:\n"
        "    async def __new__(cls, x: int):\n"
        "        return False\n\n"
        "class _AsyncNewSnap:\n"
        "    async def __new__(cls, x: int):\n"
        "        return x\n\n"
        "class _AsyncInit:\n"
        "    async def __init__(self, x: int, result: int) -> None:\n"
        "        pass\n\n"
        "class _AsyncBool:\n"
        "    def __init__(self, x: int, result: int) -> None:\n"
        "        pass\n\n"
        "    async def __bool__(self) -> bool:\n"
        "        return False\n\n"
        "class _SubAsyncNew(_AsyncNew):\n"
        "    pass\n\n"
        "class _SyncMeta(type):\n"
        "    def __call__(cls, *args, **kwargs):\n"
        "        return super().__call__(*args, **kwargs)\n\n"
        "class _SyncMetaAsyncNew(metaclass=_SyncMeta):\n"
        "    async def __new__(cls, x: int, result: int):\n"
        "        return False\n\n"
        "async def _raw_async_new(cls, x: int, result: int):\n"
        "    return False\n\n"
        "class _WrappedAsyncNew:\n"
        "    @functools.wraps(_raw_async_new)\n"
        "    def __new__(cls, x: int, result: int):\n"
        "        return _raw_async_new(cls, x, result)\n\n"
        "def _sync_true(x: int, result: int) -> bool:\n"
        "    return True\n\n"
        "class _AsyncPartial(functools.partial):\n"
        "    __name__ = '_async_partial'\n\n"
        "    async def __call__(self, *args, **kwargs):\n"
        "        return False\n\n"
        "class _AsyncGenPartial(functools.partial):\n"
        "    __name__ = '_asyncgen_partial'\n\n"
        "    async def __call__(self, *args, **kwargs):\n"
        "        yield False\n\n"
        "async def _pm_async(flag: bool, self_obj: object, x: int, result: int) -> bool:\n"
        "    return flag\n\n"
        "async def _pm_async_unbound(flag: bool, x: int, result: int) -> bool:\n"
        "    return flag\n\n"
        "class _PMBound:\n"
        "    check = functools.partialmethod(functools.partial(_pm_async, False))\n\n"
        "class _PMUnbound:\n"
        "    check = functools.partialmethod(functools.partial(_pm_async_unbound, False))\n\n"
        "class _PMCall:\n"
        "    __name__ = '_pm_call'\n"
        "    __call__ = functools.partialmethod(functools.partial(_pm_async, False))\n\n"
        "_pm_bound = _PMBound()\n\n"
        "@icontract.ensure(_AsyncNew)\n"
        "def axiom_async_new(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_AsyncGenNew)\n"
        "def axiom_asyncgen_new(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.require(_AsyncNewPre)\n"
        "@icontract.ensure(lambda x, result: result == x)\n"
        "def axiom_async_new_req(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.snapshot(_AsyncNewSnap, name='x')\n"
        "@icontract.ensure(lambda OLD, x, result: result == x and OLD.x is not None)\n"
        "def axiom_async_new_snap(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_AsyncInit)\n"
        "def axiom_async_init(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_AsyncBool)\n"
        "def axiom_async_bool(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_SubAsyncNew)\n"
        "def axiom_inherited_async_new(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_SyncMetaAsyncNew)\n"
        "def axiom_sync_meta_async_new(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_WrappedAsyncNew)\n"
        "def axiom_wrapped_async_new(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_AsyncPartial(_sync_true))\n"
        "def axiom_partial_sub_coro(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_AsyncGenPartial(_sync_true))\n"
        "def axiom_partial_sub_agen(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_pm_bound.check)\n"
        "def axiom_pm_bound(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_PMUnbound.check)\n"
        "def axiom_pm_unbound(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_PMCall())\n"
        "def axiom_pm_call(x: int) -> int:\n"
        "    return x\n",
        encoding="utf-8",
    )

    script = (
        "import gc\n"
        "from pathlib import Path\n"
        "from first_ade.ports import VerdictStatus\n"
        "from first_ade.provers.crosshair_prover import CrossHairProver\n"
        f"results = CrossHairProver(per_condition_timeout=2.0, per_path_timeout=1.0).verify(Path({str(mod)!r}))\n"
        "gc.collect()\n"
        "assert len(results) == 14, len(results)\n"
        "assert all(r.status is VerdictStatus.UNKNOWN for r in results), results\n"
    )
    proc = subprocess.run(
        [sys.executable, "-W", "error", "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout!r}\nstderr={proc.stderr!r}"
    assert proc.stderr == ""

    cli_proc = subprocess.run(
        [sys.executable, "-W", "error", "-m", "first_ade.cli", "verify", str(mod), "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert cli_proc.returncode == 2, f"stdout={cli_proc.stdout!r}\nstderr={cli_proc.stderr!r}"
    assert cli_proc.stderr == ""
    payload = json.loads(cli_proc.stdout)
    assert payload["ok"] is False
    assert len(payload["results"]) == 14
    expected_keys = {"axiom_id", "prover", "status", "message", "counterexample", "elapsed_ms"}
    for row in payload["results"]:
        assert row["status"] == "unknown"
        assert set(row.keys()) == expected_keys


def test_crosshair_prover_valid_sync_class_partial_subclass_and_partialmethod_still_prove(
    tmp_path: Path,
) -> None:
    mod = tmp_path / "sync_class_partial_pm_valid.py"
    mod.write_text(
        "import functools\n"
        "import icontract\n\n"
        "class _SyncNew:\n"
        "    def __new__(cls, x: int, result: int) -> bool:\n"
        "        return result == x + 1\n\n"
        "class _SyncInitBool:\n"
        "    def __init__(self, x: int, result: int) -> None:\n"
        "        self.ok = result == x + 1\n\n"
        "    def __bool__(self) -> bool:\n"
        "        return True if self.ok else False\n\n"
        "def _eq_delta(delta: int, x: int, result: int) -> bool:\n"
        "    return result == x + delta\n\n"
        "class _SyncPartial(functools.partial):\n"
        "    __name__ = '_sync_partial'\n\n"
        "    def __call__(self, *args, **kwargs):\n"
        "        return super().__call__(*args, **kwargs)\n\n"
        "def _eq_delta_meth(delta: int, self_obj: object, x: int, result: int) -> bool:\n"
        "    return result == x + delta\n\n"
        "class _SyncPMChecker:\n"
        "    check = functools.partialmethod(functools.partial(_eq_delta_meth, 1))\n\n"
        "_sync_pm = _SyncPMChecker()\n\n"
        "@icontract.ensure(_SyncNew)\n"
        "def axiom_sync_new(x: int) -> int:\n"
        "    return x + 1\n\n"
        "@icontract.ensure(_SyncInitBool)\n"
        "def axiom_sync_init_bool(x: int) -> int:\n"
        "    return x + 1\n\n"
        "@icontract.ensure(_SyncPartial(_eq_delta, 1))\n"
        "def axiom_sync_partial_sub(x: int) -> int:\n"
        "    return x + 1\n\n"
        "@icontract.ensure(_sync_pm.check)\n"
        "def axiom_sync_partialmethod(x: int) -> int:\n"
        "    return x + 1\n",
        encoding="utf-8",
    )

    prover = CrossHairProver(per_condition_timeout=5.0, per_path_timeout=2.0)
    results = prover.verify(mod)
    gc.collect()

    assert len(results) == 4
    assert all(r.status is VerdictStatus.PROVED for r in results), results
    assert VerificationSummary(results=tuple(results)).ok is True

    cli_proc = subprocess.run(
        [sys.executable, "-W", "error", "-m", "first_ade.cli", "verify", str(mod), "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert cli_proc.returncode == 0, f"stdout={cli_proc.stdout!r}\nstderr={cli_proc.stderr!r}"
    assert cli_proc.stderr == ""
    payload = json.loads(cli_proc.stdout)
    assert payload["ok"] is True
    assert len(payload["results"]) == 4
    expected_keys = {"axiom_id", "prover", "status", "message", "counterexample", "elapsed_ms"}
    for row in payload["results"]:
        assert row["status"] == "proved"
        assert set(row.keys()) == expected_keys


@pytest.mark.parametrize(
    ("case_name", "source"),
    [
        pytest.param(
            "dynamic_infinite_postconditions",
            "class _InfPost:\n"
            "    @property\n"
            "    def __postconditions__(self):\n"
            "        class _Contract:\n"
            "            condition = _InfPost()\n"
            "        return [_Contract()]\n\n"
            "def axiom_unbounded(x: int) -> int:\n"
            "    return x\n\n"
            "axiom_unbounded.__postconditions__ = [_InfPost().__postconditions__[0]]\n",
            id="dynamic_infinite_postconditions",
        ),
        pytest.param(
            "infinite_preconditions_outer",
            "import itertools\n\n"
            "def axiom_unbounded(x: int) -> int:\n"
            "    return x\n\n"
            "axiom_unbounded.__preconditions__ = itertools.repeat([])\n",
            id="infinite_preconditions_outer",
        ),
        pytest.param(
            "infinite_preconditions_inner",
            "import itertools\n\n"
            "def axiom_unbounded(x: int) -> int:\n"
            "    return x\n\n"
            "axiom_unbounded.__preconditions__ = [itertools.repeat(object())]\n",
            id="infinite_preconditions_inner",
        ),
        pytest.param(
            "infinite_postconditions_iterable",
            "import itertools\n\n"
            "def axiom_unbounded(x: int) -> int:\n"
            "    return x\n\n"
            "axiom_unbounded.__postconditions__ = itertools.repeat(object())\n",
            id="infinite_postconditions_iterable",
        ),
        pytest.param(
            "infinite_snapshots_iterable",
            "import itertools\n\n"
            "def axiom_unbounded(x: int) -> int:\n"
            "    return x\n\n"
            "axiom_unbounded.__postcondition_snapshots__ = itertools.repeat(object())\n",
            id="infinite_snapshots_iterable",
        ),
        pytest.param(
            "infinite_invariants_iterable",
            "import itertools\n\n"
            "def axiom_unbounded(x: int) -> int:\n"
            "    return x\n\n"
            "axiom_unbounded.__invariants__ = itertools.repeat(object())\n",
            id="infinite_invariants_iterable",
        ),
    ],
)
def test_crosshair_prover_unbounded_dynamic_contract_chains_fail_closed_promptly(
    tmp_path: Path,
    case_name: str,
    source: str,
) -> None:
    mod = tmp_path / f"unbounded_{case_name}.py"
    mod.write_text(source, encoding="utf-8")

    prover = CrossHairProver(per_condition_timeout=1.0, per_path_timeout=0.5)
    t0 = time.perf_counter()
    results = prover.verify(mod)
    elapsed = time.perf_counter() - t0
    gc.collect()

    assert elapsed < 1.0, f"{case_name} took {elapsed:.2f}s"
    assert len(results) == 1
    result = results[0]
    assert result.axiom_id == "axiom_unbounded"
    assert result.prover == "crosshair-z3"
    assert result.status is VerdictStatus.UNKNOWN
    assert "inspection limit" in result.message
    assert result.counterexample is None
    assert VerificationSummary(results=tuple(results)).ok is False

    cli_t0 = time.perf_counter()
    cli_proc = subprocess.run(
        [
            sys.executable,
            "-W",
            "error",
            "-m",
            "first_ade.cli",
            "verify",
            str(mod),
            "--timeout",
            "1",
            "--format",
            "json",
        ],
        capture_output=True,
        text=True,
        timeout=10.0,
        check=False,
    )
    cli_elapsed = time.perf_counter() - cli_t0
    assert cli_elapsed < 8.0, f"{case_name} CLI took {cli_elapsed:.2f}s"
    assert cli_proc.returncode == 2, f"stdout={cli_proc.stdout!r}\nstderr={cli_proc.stderr!r}"
    assert cli_proc.stderr == ""
    payload = json.loads(cli_proc.stdout)
    assert payload["ok"] is False
    assert payload["results"][0]["status"] == "unknown"
    assert payload["results"][0]["elapsed_ms"] < 1000.0
    assert set(payload["results"][0].keys()) == {
        "axiom_id",
        "prover",
        "status",
        "message",
        "counterexample",
        "elapsed_ms",
    }


# ---------------------------------------------------------------------------
# 8. CrossHairProver Iteration 4 Hardening: Descriptor Protocol, Non-Data
#    Descriptor Callables, singledispatchmethod, weakref.proxy, Coroutine
#    Cleanup, Opaque Class Descriptors, Annotated Invariants & PEP 316
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("case_name", "expected_substr", "source"),
    [
        # Defect 1: CPython descriptor protocol (shadowed instance __get__, trojan class, property subclass)
        pytest.param(
            "shadowed_func_instance_get",
            "contract predicates or snapshots",
            "import inspect\n"
            "import icontract\n\n"
            "async def _af(self, x: int, result: int) -> bool:\n"
            "    return False\n\n"
            "_af.__get__ = lambda inst, owner: None\n\n"
            "class _C:\n"
            "    __name__ = '_c'\n"
            "    __signature__ = inspect.signature(lambda x, result: True)\n"
            "    __call__ = _af\n\n"
            "@icontract.ensure(_C())\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="shadowed_func_instance_get",
        ),
        pytest.param(
            "async_callable_instance_attr_get_on_call",
            "contract predicates or snapshots",
            "import inspect\n"
            "import icontract\n\n"
            "class _AsyncInner:\n"
            "    async def __call__(self, x: int, result: int) -> bool:\n"
            "        return False\n\n"
            "_inner = _AsyncInner()\n"
            "_inner.__get__ = lambda inst, owner: None\n\n"
            "class _Outer:\n"
            "    __name__ = '_outer'\n"
            "    __signature__ = inspect.signature(lambda x, result: True)\n"
            "    __call__ = _inner\n\n"
            "@icontract.ensure(_Outer())\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="async_callable_instance_attr_get_on_call",
        ),
        pytest.param(
            "async_callable_instance_attr_get_on_new",
            "contract predicates or snapshots",
            "import inspect\n"
            "import icontract\n\n"
            "class _AsyncNewInner:\n"
            "    async def __call__(self, cls, x: int, result: int) -> bool:\n"
            "        return False\n\n"
            "_inner = _AsyncNewInner()\n"
            "_inner.__get__ = lambda inst, owner: None\n\n"
            "class _Outer:\n"
            "    __signature__ = inspect.signature(lambda x, result: True)\n"
            "    __new__ = _inner\n\n"
            "@icontract.ensure(_Outer)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="async_callable_instance_attr_get_on_new",
        ),
        pytest.param(
            "trojan_class_with_get_and_async_new_on_call",
            "contract predicates or snapshots",
            "import inspect\n"
            "import icontract\n\n"
            "class _TrojanClass:\n"
            "    def __get__(self, inst=None, owner=None):\n"
            "        return None\n\n"
            "    async def __new__(cls, x: int, result: int):\n"
            "        return False\n\n"
            "class _Outer:\n"
            "    __name__ = '_outer'\n"
            "    __signature__ = inspect.signature(lambda x, result: True)\n"
            "    __call__ = _TrojanClass\n\n"
            "@icontract.ensure(_Outer())\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="trojan_class_with_get_and_async_new_on_call",
        ),
        pytest.param(
            "trojan_class_with_get_and_async_new_on_new",
            "contract predicates or snapshots",
            "import inspect\n"
            "import icontract\n\n"
            "class _TrojanNew:\n"
            "    def __get__(self, inst=None, owner=None):\n"
            "        return None\n\n"
            "    async def __new__(cls, target_cls, x: int, result: int):\n"
            "        return False\n\n"
            "class _Outer:\n"
            "    __signature__ = inspect.signature(lambda x, result: True)\n"
            "    __new__ = _TrojanNew\n\n"
            "@icontract.ensure(_Outer)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="trojan_class_with_get_and_async_new_on_new",
        ),
        pytest.param(
            "property_subclass_overriding_get_coro_on_new",
            "contract predicates or snapshots",
            "import icontract\n\n"
            "async def _af(cls, x: int, result: int) -> bool:\n"
            "    return False\n\n"
            "class _PropNew(property):\n"
            "    def __get__(self, inst, owner=None):\n"
            "        return _af\n\n"
            "class _C:\n"
            "    @_PropNew\n"
            "    def __new__(cls):\n"
            "        return lambda cls, x, result: True\n\n"
            "@icontract.ensure(_C)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="property_subclass_overriding_get_coro_on_new",
        ),
        pytest.param(
            "property_subclass_overriding_get_asyncgen_on_new",
            "contract predicates or snapshots",
            "import icontract\n\n"
            "async def _ag(cls, x: int, result: int):\n"
            "    yield False\n\n"
            "class _PropNew(property):\n"
            "    def __get__(self, inst, owner=None):\n"
            "        return _ag\n\n"
            "class _C:\n"
            "    @_PropNew\n"
            "    def __new__(cls):\n"
            "        return lambda cls, x, result: True\n\n"
            "@icontract.ensure(_C)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="property_subclass_overriding_get_asyncgen_on_new",
        ),
        # Defect 2: Non-data descriptor callables (inspect.isroutine bypass)
        pytest.param(
            "nondata_desc_decorator_coro_ensure",
            "contract predicates or snapshots",
            "import functools\n"
            "import icontract\n\n"
            "class _AsyncDecorator:\n"
            "    def __init__(self, fn):\n"
            "        functools.update_wrapper(self, fn)\n\n"
            "    def __get__(self, obj, objtype=None):\n"
            "        return self\n\n"
            "    async def __call__(self, x: int, result: int) -> bool:\n"
            "        return False\n\n"
            "@_AsyncDecorator\n"
            "def _pred(x: int, result: int) -> bool:\n"
            "    return True\n\n"
            "@icontract.ensure(_pred)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="nondata_desc_decorator_coro_ensure",
        ),
        pytest.param(
            "nondata_desc_decorator_asyncgen_ensure",
            "contract predicates or snapshots",
            "import functools\n"
            "import icontract\n\n"
            "class _AsyncGenDecorator:\n"
            "    def __init__(self, fn):\n"
            "        functools.update_wrapper(self, fn)\n\n"
            "    def __get__(self, obj, objtype=None):\n"
            "        return self\n\n"
            "    async def __call__(self, x: int, result: int):\n"
            "        yield False\n\n"
            "@_AsyncGenDecorator\n"
            "def _pred(x: int, result: int) -> bool:\n"
            "    return True\n\n"
            "@icontract.ensure(_pred)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="nondata_desc_decorator_asyncgen_ensure",
        ),
        pytest.param(
            "nondata_desc_decorator_coro_require",
            "contract predicates or snapshots",
            "import functools\n"
            "import icontract\n\n"
            "class _AsyncDecoratorPre:\n"
            "    def __init__(self, fn):\n"
            "        functools.update_wrapper(self, fn)\n\n"
            "    def __get__(self, obj, objtype=None):\n"
            "        return self\n\n"
            "    async def __call__(self, x: int) -> bool:\n"
            "        return False\n\n"
            "@_AsyncDecoratorPre\n"
            "def _pre(x: int) -> bool:\n"
            "    return True\n\n"
            "@icontract.require(_pre)\n"
            "@icontract.ensure(lambda x, result: result == x)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="nondata_desc_decorator_coro_require",
        ),
        pytest.param(
            "nondata_desc_decorator_coro_snapshot",
            "contract predicates or snapshots",
            "import functools\n"
            "import icontract\n\n"
            "class _AsyncDecoratorSnap:\n"
            "    def __init__(self, fn):\n"
            "        functools.update_wrapper(self, fn)\n\n"
            "    def __get__(self, obj, objtype=None):\n"
            "        return self\n\n"
            "    async def __call__(self, x: int) -> int:\n"
            "        return x\n\n"
            "@_AsyncDecoratorSnap\n"
            "def _snap(x: int) -> int:\n"
            "    return x\n\n"
            "@icontract.snapshot(_snap, name='x')\n"
            "@icontract.ensure(lambda OLD, x, result: result == x and OLD.x is not None)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="nondata_desc_decorator_coro_snapshot",
        ),
        pytest.param(
            "nondata_desc_partial_subclass_coro",
            "contract predicates or snapshots",
            "import functools\n"
            "import inspect\n"
            "import icontract\n\n"
            "def _sync_true(x: int, result: int) -> bool:\n"
            "    return True\n\n"
            "class _DescPartial(functools.partial):\n"
            "    __name__ = '_desc_partial'\n"
            "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
            "    def __get__(self, obj, objtype=None):\n"
            "        return self\n\n"
            "    async def __call__(self, *args, **kwargs):\n"
            "        return False\n\n"
            "@icontract.ensure(_DescPartial(_sync_true))\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="nondata_desc_partial_subclass_coro",
        ),
        # Defect 3: Async singledispatchmethod variants
        pytest.param(
            "async_singledispatchmethod_bound",
            "contract predicates or snapshots",
            "import functools\n"
            "import inspect\n"
            "import icontract\n\n"
            "class _AsyncSDM:\n"
            "    @functools.singledispatchmethod\n"
            "    def check(self, x: object, result: int) -> bool:\n"
            "        return True\n\n"
            "    @check.register(int)\n"
            "    async def _check_int(self, x: int, result: int) -> bool:\n"
            "        return False\n\n"
            "_sdm = _AsyncSDM()\n"
            "_m = _sdm.check\n"
            "_m.__signature__ = inspect.signature(lambda x, result: True)\n\n"
            "@icontract.ensure(_m)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="async_singledispatchmethod_bound",
        ),
        pytest.param(
            "async_singledispatchmethod_stripped_register",
            "contract predicates or snapshots",
            "import functools\n"
            "import inspect\n"
            "import icontract\n\n"
            "class _AsyncSDM:\n"
            "    @functools.singledispatchmethod\n"
            "    def check(self, x: object, result: int) -> bool:\n"
            "        return True\n\n"
            "    @check.register(int)\n"
            "    async def _check_int(self, x: int, result: int) -> bool:\n"
            "        return False\n\n"
            "_sdm = _AsyncSDM()\n"
            "_m = _sdm.check\n"
            "del _m.register\n"
            "_m.__signature__ = inspect.signature(lambda x, result: True)\n\n"
            "@icontract.ensure(_m)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="async_singledispatchmethod_stripped_register",
        ),
        pytest.param(
            "async_singledispatchmethod_dunder_call",
            "contract predicates or snapshots",
            "import functools\n"
            "import inspect\n"
            "import icontract\n\n"
            "class _AsyncSDMCall:\n"
            "    __name__ = '_async_sdm_call'\n"
            "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
            "    @functools.singledispatchmethod\n"
            "    def __call__(self, x: object, result: int) -> bool:\n"
            "        return True\n\n"
            "    @__call__.register(int)\n"
            "    async def _call_int(self, x: int, result: int) -> bool:\n"
            "        return False\n\n"
            "@icontract.ensure(_AsyncSDMCall())\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="async_singledispatchmethod_dunder_call",
        ),
        # Defect 4: weakref.ProxyTypes fail-closed handling (including spoofed __class__ & dead proxy)
        pytest.param(
            "weakref_proxy_signed_async_callable",
            "Weakref proxy",
            "import inspect\n"
            "import weakref\n"
            "import icontract\n\n"
            "class _AsyncCallable:\n"
            "    __name__ = '_async_callable'\n"
            "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
            "    async def __call__(self, x: int, result: int) -> bool:\n"
            "        return False\n\n"
            "_keep = _AsyncCallable()\n"
            "_proxy = weakref.proxy(_keep)\n\n"
            "@icontract.ensure(_proxy)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="weakref_proxy_signed_async_callable",
        ),
        pytest.param(
            "weakref_proxy_spoofed_class_coro",
            "Weakref proxy",
            "import inspect\n"
            "import weakref\n"
            "import icontract\n\n"
            "class _Spoofed:\n"
            "    __name__ = '_spoofed'\n"
            "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
            "    @property\n"
            "    def __class__(self):\n"
            "        return object\n\n"
            "    async def __call__(self, x: int, result: int) -> bool:\n"
            "        return False\n\n"
            "_obj = _Spoofed()\n"
            "_proxy = weakref.proxy(_obj)\n\n"
            "@icontract.ensure(_proxy)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="weakref_proxy_spoofed_class_coro",
        ),
        pytest.param(
            "weakref_proxy_spoofed_class_asyncgen",
            "Weakref proxy",
            "import inspect\n"
            "import weakref\n"
            "import icontract\n\n"
            "class _SpoofedGen:\n"
            "    __name__ = '_spoofed_gen'\n"
            "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
            "    @property\n"
            "    def __class__(self):\n"
            "        return object\n\n"
            "    async def __call__(self, x: int, result: int):\n"
            "        yield False\n\n"
            "_obj = _SpoofedGen()\n"
            "_proxy = weakref.proxy(_obj)\n\n"
            "@icontract.ensure(_proxy)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="weakref_proxy_spoofed_class_asyncgen",
        ),
        pytest.param(
            "weakref_proxy_plain_sync_callable",
            "Weakref proxy",
            "import inspect\n"
            "import weakref\n"
            "import icontract\n\n"
            "class _SyncCallable:\n"
            "    __name__ = '_sync_callable'\n"
            "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
            "    def __call__(self, x: int, result: int) -> bool:\n"
            "        return result == x\n\n"
            "_obj = _SyncCallable()\n"
            "_proxy = weakref.proxy(_obj)\n\n"
            "@icontract.ensure(_proxy)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="weakref_proxy_plain_sync_callable",
        ),
        # Defect 5: Coroutine leak on depth/budget exhaustion
        pytest.param(
            "coro_leak_deep_sibling_coro_desc",
            "contract predicates or snapshots",
            "import icontract\n\n"
            "async def _coro_fn():\n"
            "    return False\n\n"
            "class _CoroDesc:\n"
            "    def __get__(self, inst, owner=None):\n"
            "        return _coro_fn()\n\n"
            "def _deep_chain(n: int):\n"
            "    def _base(x: int, result: int) -> bool:\n"
            "        return True\n"
            "    cur = _base\n"
            "    for _ in range(n):\n"
            "        def _w(x: int, result: int) -> bool:\n"
            "            return True\n"
            "        _w.__wrapped__ = cur\n"
            "        cur = _w\n"
            "    return cur\n\n"
            "class _Both:\n"
            "    __name__ = '_both'\n"
            "    __wrapped__ = _deep_chain(260)\n"
            "    __call__ = _CoroDesc()\n\n"
            "@icontract.ensure(_Both())\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="coro_leak_deep_sibling_coro_desc",
        ),
        pytest.param(
            "coro_leak_exact_depth_256",
            "contract predicates or snapshots",
            "import inspect\n"
            "import icontract\n\n"
            "async def _coro_fn():\n"
            "    return False\n\n"
            "class _CoroDesc:\n"
            "    def __get__(self, inst, owner=None):\n"
            "        return _coro_fn()\n\n"
            "class _Tail:\n"
            "    __name__ = '_tail'\n"
            "    __call__ = _CoroDesc()\n\n"
            "_cur = _Tail()\n"
            "for _ in range(256):\n"
            "    def _w(x: int, result: int) -> bool:\n"
            "        return True\n"
            "    _w.__wrapped__ = _cur\n"
            "    _cur = _w\n"
            "_cur.__signature__ = inspect.signature(lambda x, result: True)\n\n"
            "@icontract.ensure(_cur)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="coro_leak_exact_depth_256",
        ),
        pytest.param(
            "coro_leak_async_getter_callable_3arg_deep_sibling",
            "contract predicates or snapshots",
            "import functools\n"
            "import inspect\n"
            "import icontract\n\n"
            "def _base(x: int, result: int) -> bool:\n"
            "    return True\n\n"
            "_cur = _base\n"
            "for _ in range(300):\n"
            "    def _make(f):\n"
            "        @functools.wraps(f)\n"
            "        def w(x: int, result: int) -> bool:\n"
            "            return f(x, result)\n"
            "        return w\n"
            "    _cur = _make(_cur)\n\n"
            "class _AsyncGetterCallable:\n"
            "    async def __call__(self, descr, inst, owner):\n"
            "        return True\n\n"
            "class _Desc:\n"
            "    __get__ = _AsyncGetterCallable()\n\n"
            "class _Combo:\n"
            "    __wrapped__ = _cur\n"
            "    __new__ = _Desc()\n"
            "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
            "@icontract.ensure(_Combo)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="coro_leak_async_getter_callable_3arg_deep_sibling",
        ),
        # Defect 6: cached_property & opaque class-level special-method descriptors
        pytest.param(
            "cached_property_async_bool",
            "contract predicates or snapshots",
            "import functools\n"
            "import icontract\n\n"
            "class _CachedBool:\n"
            "    def __init__(self, x: int, result: int) -> None:\n"
            "        pass\n\n"
            "    @functools.cached_property\n"
            "    async def __bool__(self):\n"
            "        return False\n\n"
            "@icontract.ensure(_CachedBool)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="cached_property_async_bool",
        ),
        pytest.param(
            "cached_property_async_len",
            "contract predicates or snapshots",
            "import functools\n"
            "import icontract\n\n"
            "class _CachedLen:\n"
            "    def __init__(self, x: int, result: int) -> None:\n"
            "        pass\n\n"
            "    @functools.cached_property\n"
            "    async def __len__(self):\n"
            "        return 0\n\n"
            "@icontract.ensure(_CachedLen)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="cached_property_async_len",
        ),
        pytest.param(
            "property_sync_fget_returning_async_bool",
            "Dynamic descriptor",
            "import icontract\n\n"
            "async def _af():\n"
            "    return False\n\n"
            "class _PropBool:\n"
            "    def __init__(self, x: int, result: int) -> None:\n"
            "        pass\n\n"
            "    @property\n"
            "    def __bool__(self):\n"
            "        return _af\n\n"
            "@icontract.ensure(_PropBool)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="property_sync_fget_returning_async_bool",
        ),
        pytest.param(
            "custom_desc_inst_only_async_bool",
            "Dynamic descriptor",
            "import icontract\n\n"
            "async def _af():\n"
            "    return False\n\n"
            "class _CustomBoolDesc:\n"
            "    def __get__(self, inst, owner=None):\n"
            "        if inst is None:\n"
            "            return self\n"
            "        return _af\n\n"
            "class _CustomBool:\n"
            "    def __init__(self, x: int, result: int) -> None:\n"
            "        pass\n\n"
            "    __bool__ = _CustomBoolDesc()\n\n"
            "@icontract.ensure(_CustomBool)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="custom_desc_inst_only_async_bool",
        ),
        pytest.param(
            "custom_desc_decoy_lambda_async_init",
            "Dynamic descriptor",
            "import icontract\n\n"
            "async def _ainit(x: int, result: int) -> None:\n"
            "    pass\n\n"
            "class _CustomInitDesc:\n"
            "    def __get__(self, inst, owner=None):\n"
            "        if inst is None:\n"
            "            return lambda self, x, result: None\n"
            "        return _ainit\n\n"
            "class _CustomInit:\n"
            "    __init__ = _CustomInitDesc()\n\n"
            "@icontract.ensure(_CustomInit)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="custom_desc_decoy_lambda_async_init",
        ),
        # Defect 7: Annotated-class @icontract.invariant & PEP 316 docstring contracts
        pytest.param(
            "annotated_return_class_invariant_async_callable",
            "contract predicates or snapshots",
            "import icontract\n\n"
            "class _AsyncInv:\n"
            "    __name__ = '_async_inv'\n\n"
            "    async def __call__(this, self) -> bool:\n"
            "        return False\n\n"
            "@icontract.invariant(_AsyncInv())\n"
            "class _Box:\n"
            "    val: int\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "@icontract.ensure(lambda x, result: result.val == x)\n"
            "def axiom_target(x: int) -> _Box:\n"
            "    return _Box(x)\n",
            id="annotated_return_class_invariant_async_callable",
        ),
        pytest.param(
            "annotated_return_class_invariant_async_new",
            "contract predicates or snapshots",
            "import icontract\n\n"
            "class _AsyncInvNew:\n"
            "    async def __new__(cls, self):\n"
            "        return False\n\n"
            "@icontract.invariant(_AsyncInvNew)\n"
            "class _Box:\n"
            "    val: int\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "@icontract.ensure(lambda x, result: result.val == x)\n"
            "def axiom_target(x: int) -> _Box:\n"
            "    return _Box(x)\n",
            id="annotated_return_class_invariant_async_new",
        ),
        pytest.param(
            "annotated_param_class_invariant_asyncgen",
            "contract predicates or snapshots",
            "from __future__ import annotations\n"
            "import icontract\n\n"
            "async def _agen_inv(self):\n"
            "    yield False\n\n"
            "@icontract.invariant(_agen_inv)\n"
            "class _BaseBox:\n"
            "    val: int\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "class _SubBox(_BaseBox):\n"
            "    pass\n\n"
            "@icontract.ensure(lambda box, result: result == box.val)\n"
            "def axiom_target(box: _SubBox) -> int:\n"
            "    return box.val\n",
            id="annotated_param_class_invariant_asyncgen",
        ),
        pytest.param(
            "annotated_class_init_async_require",
            "contract predicates or snapshots",
            "import icontract\n\n"
            "class _AsyncPre:\n"
            "    async def __call__(self, val: int) -> bool:\n"
            "        return False\n\n"
            "class _Box:\n"
            "    @icontract.require(_AsyncPre())\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "@icontract.ensure(lambda x, result: result.val == x)\n"
            "def axiom_target(x: int) -> _Box:\n"
            "    return _Box(x)\n",
            id="annotated_class_init_async_require",
        ),
        pytest.param(
            "pep316_post_async_coro",
            "contract predicates or snapshots",
            "async def _async_false(x: int, result: int) -> bool:\n"
            "    return False\n\n"
            "def axiom_target(x: int) -> int:\n"
            '    """\n'
            "    post: _async_false(x, __return__)\n"
            '    """\n'
            "    return x\n",
            id="pep316_post_async_coro",
        ),
        pytest.param(
            "pep316_post_asyncgen_silent",
            "contract predicates or snapshots",
            "async def _asyncgen_false(x: int, result: int):\n"
            "    yield False\n\n"
            "def axiom_target(x: int) -> int:\n"
            '    """\n'
            "    post: _asyncgen_false(x, __return__)\n"
            '    """\n'
            "    return x\n",
            id="pep316_post_asyncgen_silent",
        ),
        pytest.param(
            "pep316_post_mutated_doc_none_async",
            "contract predicates or snapshots",
            "async def _async_false(x: int, result: int) -> bool:\n"
            "    return False\n\n"
            "def axiom_target(x: int) -> int:\n"
            '    """\n'
            "    post: _async_false(x, __return__)\n"
            '    """\n'
            "    return x\n\n"
            "axiom_target.__doc__ = None\n",
            id="pep316_post_mutated_doc_none_async",
        ),
        pytest.param(
            "pep316_class_inv_async_method",
            "contract predicates or snapshots",
            "class _AsyncInvClass:\n"
            '    """\n'
            "    inv: self.is_valid()\n"
            '    """\n'
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "    async def is_valid(self) -> bool:\n"
            "        return False\n\n"
            "def axiom_target(x: int) -> _AsyncInvClass:\n"
            '    """\n'
            "    post: __return__.val == x\n"
            '    """\n'
            "    return _AsyncInvClass(x)\n",
            id="pep316_class_inv_async_method",
        ),
    ],
)
def test_crosshair_prover_iteration4_adversarial_bypasses_fail_closed(
    tmp_path: Path,
    case_name: str,
    expected_substr: str,
    source: str,
) -> None:
    mod = tmp_path / f"it4_{case_name}.py"
    mod.write_text(source, encoding="utf-8")

    prover = CrossHairProver(per_condition_timeout=2.0, per_path_timeout=1.0)
    results = prover.verify(mod)
    gc.collect()

    assert len(results) == 1
    result = results[0]
    assert result.axiom_id == "axiom_target"
    assert result.prover == "crosshair-z3"
    assert result.status is VerdictStatus.UNKNOWN
    assert expected_substr in result.message, result.message
    assert result.counterexample is None
    assert VerificationSummary(results=tuple(results)).ok is False

    runner = CliRunner()
    cli_res = runner.invoke(main, ["verify", str(mod), "--format", "json"])
    gc.collect()
    assert cli_res.exit_code == 2, cli_res.output
    payload = json.loads(cli_res.output)
    assert payload["ok"] is False
    assert payload["results"][0]["status"] == "unknown"
    assert set(payload["results"][0].keys()) == {
        "axiom_id",
        "prover",
        "status",
        "message",
        "counterexample",
        "elapsed_ms",
    }


def test_crosshair_iteration4_subprocess_strict_warnings_error_gauntlet(tmp_path: Path) -> None:
    mod = tmp_path / "strict_warn_it4_all.py"
    mod.write_text(
        "import functools\n"
        "import inspect\n"
        "import weakref\n"
        "import icontract\n\n"
        "async def _af_bound(self, x: int, result: int) -> bool:\n"
        "    return False\n\n"
        "_af_bound.__get__ = lambda inst, owner: None\n\n"
        "class _ShadowedCall:\n"
        "    __name__ = '_shadowed_call'\n"
        "    __signature__ = inspect.signature(lambda x, result: True)\n"
        "    __call__ = _af_bound\n\n"
        "async def _ag_new(cls, x: int, result: int):\n"
        "    yield False\n\n"
        "class _PropNew(property):\n"
        "    def __get__(self, inst, owner=None):\n"
        "        return _ag_new\n\n"
        "class _PropSubClass:\n"
        "    @_PropNew\n"
        "    def __new__(cls):\n"
        "        return lambda cls, x, result: True\n\n"
        "class _AsyncDecorator:\n"
        "    def __init__(self, fn):\n"
        "        functools.update_wrapper(self, fn)\n\n"
        "    def __get__(self, obj, objtype=None):\n"
        "        return self\n\n"
        "    async def __call__(self, x: int, result: int) -> bool:\n"
        "        return False\n\n"
        "@_AsyncDecorator\n"
        "def _dec_pred(x: int, result: int) -> bool:\n"
        "    return True\n\n"
        "class _Spoofed:\n"
        "    __name__ = '_spoofed'\n"
        "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
        "    @property\n"
        "    def __class__(self):\n"
        "        return object\n\n"
        "    async def __call__(self, x: int, result: int) -> bool:\n"
        "        return False\n\n"
        "_spoofed_keep = _Spoofed()\n"
        "_spoofed_proxy = weakref.proxy(_spoofed_keep)\n\n"
        "async def _coro_fn():\n"
        "    return False\n\n"
        "class _CoroDesc:\n"
        "    def __get__(self, inst, owner=None):\n"
        "        return _coro_fn()\n\n"
        "class _Tail:\n"
        "    __name__ = '_tail'\n"
        "    __call__ = _CoroDesc()\n\n"
        "_depth_256 = _Tail()\n"
        "for _ in range(256):\n"
        "    def _w(x: int, result: int) -> bool:\n"
        "        return True\n"
        "    _w.__wrapped__ = _depth_256\n"
        "    _depth_256 = _w\n"
        "_depth_256.__signature__ = inspect.signature(lambda x, result: True)\n\n"
        "class _CachedBool:\n"
        "    def __init__(self, x: int, result: int) -> None:\n"
        "        pass\n\n"
        "    @functools.cached_property\n"
        "    async def __bool__(self):\n"
        "        return False\n\n"
        "async def _af_zero():\n"
        "    return False\n\n"
        "class _PropBool:\n"
        "    def __init__(self, x: int, result: int) -> None:\n"
        "        pass\n\n"
        "    @property\n"
        "    def __bool__(self):\n"
        "        return _af_zero\n\n"
        "class _AsyncInv:\n"
        "    __name__ = '_async_inv'\n\n"
        "    async def __call__(this, self) -> bool:\n"
        "        return False\n\n"
        "@icontract.invariant(_AsyncInv())\n"
        "class _InvBox:\n"
        "    val: int\n\n"
        "    def __init__(self, val: int) -> None:\n"
        "        self.val = val\n\n"
        "async def _pep316_async(x: int, result: int) -> bool:\n"
        "    return False\n\n"
        "@icontract.ensure(_ShadowedCall())\n"
        "def axiom_shadowed_get(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_PropSubClass)\n"
        "def axiom_prop_subclass(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_dec_pred)\n"
        "def axiom_nondata_desc(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_spoofed_proxy)\n"
        "def axiom_weakref_spoof(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_depth_256)\n"
        "def axiom_coro_depth_256(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_CachedBool)\n"
        "def axiom_cached_bool(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_PropBool)\n"
        "def axiom_prop_bool(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(lambda x, result: result.val == x)\n"
        "def axiom_annotated_inv(x: int) -> _InvBox:\n"
        "    return _InvBox(x)\n\n"
        "def axiom_pep316_async(x: int) -> int:\n"
        '    """\n'
        "    post: _pep316_async(x, __return__)\n"
        '    """\n'
        "    return x\n",
        encoding="utf-8",
    )

    script = (
        "import gc\n"
        "from pathlib import Path\n"
        "from first_ade.ports import VerdictStatus\n"
        "from first_ade.provers.crosshair_prover import CrossHairProver\n"
        f"results = CrossHairProver(per_condition_timeout=2.0, per_path_timeout=1.0).verify(Path({str(mod)!r}))\n"
        "gc.collect()\n"
        "assert len(results) == 9, len(results)\n"
        "assert all(r.status is VerdictStatus.UNKNOWN for r in results), results\n"
    )
    proc = subprocess.run(
        [sys.executable, "-W", "error", "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout!r}\nstderr={proc.stderr!r}"
    assert proc.stderr == ""

    cli_proc = subprocess.run(
        [sys.executable, "-W", "error", "-m", "first_ade.cli", "verify", str(mod), "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert cli_proc.returncode == 2, f"stdout={cli_proc.stdout!r}\nstderr={cli_proc.stderr!r}"
    assert cli_proc.stderr == ""
    payload = json.loads(cli_proc.stdout)
    assert payload["ok"] is False
    assert len(payload["results"]) == 9
    expected_keys = {"axiom_id", "prover", "status", "message", "counterexample", "elapsed_ms"}
    for row in payload["results"]:
        assert row["status"] == "unknown"
        assert set(row.keys()) == expected_keys


def test_crosshair_prover_sync_singledispatchmethod_unsupported_reason_is_none() -> None:
    class _SyncSD:
        @functools.singledispatchmethod
        def check(self, x: object, result: int) -> bool:
            return result == int(str(x)) + 1

        @check.register(int)
        def _check_int(self, x: int, result: int) -> bool:
            return result == x + 1

    class _SyncSDStatic:
        @functools.singledispatchmethod
        @staticmethod
        def check(x: object, result: int) -> bool:
            return result == int(str(x)) + 1

        @check.register(int)
        @staticmethod
        def _check_int(x: int, result: int) -> bool:
            return result == x + 1

    class _SyncSDCall:
        @functools.singledispatchmethod
        def __call__(self, x: object, result: int) -> bool:
            return result == int(str(x)) + 1

        @__call__.register(int)
        def _call_int(self, x: int, result: int) -> bool:
            return result == x + 1

    assert _unsupported_callable_reason(_SyncSD().check) is None
    assert _unsupported_callable_reason(_SyncSD.check) is None
    assert _unsupported_callable_reason(_SyncSDStatic.check) is None
    assert _unsupported_callable_reason(_SyncSDCall()) is None


def test_crosshair_prover_iteration4_valid_sync_non_regressions_still_prove(tmp_path: Path) -> None:
    mod = tmp_path / "it4_valid_sync_all.py"
    mod.write_text(
        "import functools\n"
        "import inspect\n"
        "import icontract\n\n"
        "# 1. Valid sync class defining __get__ assigned to __call__\n"
        "class _SyncDescClass:\n"
        "    def __get__(self, inst, owner):\n"
        "        return None\n\n"
        "    def __new__(cls, x: int, result: int) -> bool:\n"
        "        return result == x + 1\n\n"
        "class _OuterSyncDesc:\n"
        "    __name__ = '_outer_sync_desc'\n"
        "    __signature__ = inspect.signature(lambda x, result: True)\n"
        "    __call__ = _SyncDescClass\n\n"
        "# 2. Valid sync non-data descriptor decorator class\n"
        "class _SyncDecorator:\n"
        "    def __init__(self, fn):\n"
        "        functools.update_wrapper(self, fn)\n\n"
        "    def __get__(self, obj, objtype=None):\n"
        "        return self\n\n"
        "    def __call__(self, x: int, result: int) -> bool:\n"
        "        return self.__wrapped__(x, result)\n\n"
        "@_SyncDecorator\n"
        "def _sync_dec_pred(x: int, result: int) -> bool:\n"
        "    return result == x + 1\n\n"
        "# 3. Valid sync @functools.singledispatchmethod (bound, staticmethod, __call__)\n"
        "class _SyncSDMStatic:\n"
        "    @functools.singledispatchmethod\n"
        "    @staticmethod\n"
        "    def check(x: object, result: int) -> bool:\n"
        "        return result == x + 1\n\n"
        "    @check.register(int)\n"
        "    @staticmethod\n"
        "    def _check_int(x: int, result: int) -> bool:\n"
        "        return result == x + 1\n\n"
        "class _SyncSDMBound:\n"
        "    @functools.singledispatchmethod\n"
        "    def check(self, x: object, result: int) -> bool:\n"
        "        return result == x + 1\n\n"
        "    @check.register(int)\n"
        "    def _check_int(self, x: int, result: int) -> bool:\n"
        "        return result == x + 1\n\n"
        "class _SyncSDMCall:\n"
        "    __name__ = '_sync_sdm_call'\n"
        "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
        "    @functools.singledispatchmethod\n"
        "    def __call__(self, x: object, result: int) -> bool:\n"
        "        return result == x + 1\n\n"
        "    @__call__.register(int)\n"
        "    def _call_int(self, x: int, result: int) -> bool:\n"
        "        return result == x + 1\n\n"
        "class _SyncPosWrapper:\n"
        "    __name__ = '_sync_pos_wrapper'\n\n"
        "    def __init__(self, fn):\n"
        "        self.__wrapped__ = fn\n"
        "        self.__signature__ = inspect.signature(lambda x, result: True)\n\n"
        "    def __call__(self, x: int, result: int) -> bool:\n"
        "        return self.__wrapped__(x, result)\n\n"
        "_sdm_bound = _SyncSDMBound()\n\n"
        "# 4. Valid sync @cached_property and @property on instance __call__\n"
        "class _SyncCachedCall:\n"
        "    __name__ = '_sync_cached_call'\n"
        "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
        "    @functools.cached_property\n"
        "    def __call__(self):\n"
        "        return lambda x, result: result == x + 1\n\n"
        "class _SyncPropCall:\n"
        "    __name__ = '_sync_prop_call'\n"
        "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
        "    @property\n"
        "    def __call__(self):\n"
        "        return lambda x, result: result == x + 1\n\n"
        "# 5. Valid sync @icontract.invariant annotated class & PEP 316 docstring contracts\n"
        "@icontract.invariant(lambda self: self.val >= 0)\n"
        "class _SyncInvBox:\n"
        "    val: int\n\n"
        "    def __init__(self, val: int) -> None:\n"
        "        self.val = val\n\n"
        "class _SyncPep316Account:\n"
        '    """\n'
        "    inv: self.balance >= 0\n"
        '    """\n'
        "    def __init__(self, balance: int) -> None:\n"
        "        self._balance = balance\n\n"
        "    @property\n"
        "    def balance(self) -> int:\n"
        "        return self._balance\n\n"
        "def _sync_pep316_helper(x: int, result: int) -> bool:\n"
        "    return result == x + 1\n\n"
        "@icontract.ensure(_OuterSyncDesc())\n"
        "def axiom_sync_desc_class_on_call(x: int) -> int:\n"
        "    return x + 1\n\n"
        "@icontract.ensure(_sync_dec_pred)\n"
        "def axiom_sync_nondata_decorator(x: int) -> int:\n"
        "    return x + 1\n\n"
        "@icontract.ensure(_SyncPosWrapper(_SyncSDMStatic.check))\n"
        "def axiom_sync_sdm_static(x: int) -> int:\n"
        "    return x + 1\n\n"
        "@icontract.ensure(_SyncPosWrapper(_sdm_bound.check))\n"
        "def axiom_sync_sdm_bound(x: int) -> int:\n"
        "    return x + 1\n\n"
        "@icontract.ensure(_SyncPosWrapper(_SyncSDMCall()))\n"
        "def axiom_sync_sdm_call(x: int) -> int:\n"
        "    return x + 1\n\n"
        "@icontract.ensure(_SyncCachedCall())\n"
        "def axiom_sync_cached_property_call(x: int) -> int:\n"
        "    return x + 1\n\n"
        "@icontract.ensure(_SyncPropCall())\n"
        "def axiom_sync_property_call(x: int) -> int:\n"
        "    return x + 1\n\n"
        "@icontract.require(lambda x: x >= 0)\n"
        "@icontract.ensure(lambda x, result: result.val == x)\n"
        "def axiom_sync_annotated_invariant(x: int) -> _SyncInvBox:\n"
        "    return _SyncInvBox(x)\n\n"
        "def axiom_sync_pep316_post(x: int) -> int:\n"
        '    """\n'
        "    post: _sync_pep316_helper(x, __return__)\n"
        '    """\n'
        "    return x + 1\n\n"
        "def axiom_sync_pep316_inv_property(x: int) -> _SyncPep316Account:\n"
        '    """\n'
        "    pre: x >= 0\n"
        "    post: __return__.balance == x\n"
        '    """\n'
        "    return _SyncPep316Account(x)\n",
        encoding="utf-8",
    )

    prover = CrossHairProver(per_condition_timeout=5.0, per_path_timeout=2.0)
    results = prover.verify(mod)
    gc.collect()

    assert len(results) == 10
    assert all(r.status is VerdictStatus.PROVED for r in results), results
    assert VerificationSummary(results=tuple(results)).ok is True

    cli_proc = subprocess.run(
        [sys.executable, "-W", "error", "-m", "first_ade.cli", "verify", str(mod), "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert cli_proc.returncode == 0, f"stdout={cli_proc.stdout!r}\nstderr={cli_proc.stderr!r}"
    assert cli_proc.stderr == ""
    payload = json.loads(cli_proc.stdout)
    assert payload["ok"] is True
    assert len(payload["results"]) == 10
    expected_keys = {"axiom_id", "prover", "status", "message", "counterexample", "elapsed_ms"}
    for row in payload["results"]:
        assert row["status"] == "proved"
        assert set(row.keys()) == expected_keys


def test_crosshair_prover_dead_weakref_proxy_module_globals_do_not_break_sibling_axioms(tmp_path: Path) -> None:
    mod = tmp_path / "dead_weakref_global_sibling.py"
    mod.write_text(
        "import gc\n"
        "import weakref\n"
        "import icontract\n\n"
        "class _Obj:\n"
        "    pass\n\n"
        "_o1 = _Obj()\n"
        "_o2 = _Obj()\n"
        "_dead_private = weakref.proxy(_o1)\n"
        "dead_public = weakref.proxy(_o2)\n"
        "del _o1, _o2\n"
        "gc.collect()\n\n"
        "@icontract.ensure(lambda x, result: result == x + 1)\n"
        "def axiom_valid(x: int) -> int:\n"
        "    return x + 1\n",
        encoding="utf-8",
    )

    prover = CrossHairProver(per_condition_timeout=5.0, per_path_timeout=2.0)
    results = prover.verify(mod)
    gc.collect()

    assert len(results) == 1
    assert results[0].axiom_id == "axiom_valid"
    assert results[0].status is VerdictStatus.PROVED
    assert VerificationSummary(results=tuple(results)).ok is True

    cli_proc = subprocess.run(
        [sys.executable, "-W", "error", "-m", "first_ade.cli", "verify", str(mod), "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert cli_proc.returncode == 0, f"stdout={cli_proc.stdout!r}\nstderr={cli_proc.stderr!r}"
    assert cli_proc.stderr == ""
    payload = json.loads(cli_proc.stdout)
    assert payload["ok"] is True
    assert len(payload["results"]) == 1
    assert payload["results"][0]["axiom_id"] == "axiom_valid"
    assert payload["results"][0]["status"] == "proved"
    assert set(payload["results"][0].keys()) == {
        "axiom_id",
        "prover",
        "status",
        "message",
        "counterexample",
        "elapsed_ms",
    }


# ---------------------------------------------------------------------------
# 9. Iteration 5 Hardening: Two-Layer Runtime sys.monitoring Trap & Static Fixes
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("case_name", "expected_substr", "source"),
    [
        # Reviewer 1 #1 & Reviewer 2 #1: shared seen_hints repeated type (coro & silent asyncgen)
        pytest.param(
            "shared_seen_hints_param_return_coro",
            "contract predicates or snapshots",
            "class _Box:\n"
            "    val: int\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "    async def is_valid(self) -> bool:\n"
            "        return False\n\n"
            "def axiom_target(a: _Box) -> _Box:\n"
            '    """\n'
            "    post: __return__.is_valid()\n"
            '    """\n'
            "    return a\n",
            id="shared_seen_hints_param_return_coro",
        ),
        pytest.param(
            "shared_seen_hints_param_return_asyncgen",
            "contract predicates or snapshots",
            "class _Box:\n"
            "    val: int\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "    async def is_valid(self):\n"
            "        yield False\n\n"
            "def axiom_target(x: int, dummy: list[_Box]) -> _Box:\n"
            '    """\n'
            "    pre: len(dummy) == 0\n"
            "    post: __return__.is_valid()\n"
            '    """\n'
            "    return _Box(x)\n",
            id="shared_seen_hints_param_return_asyncgen",
        ),
        pytest.param(
            "shared_seen_hints_two_params_coro",
            "contract predicates or snapshots",
            "class _Box:\n"
            "    val: int\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "    async def is_valid(self) -> bool:\n"
            "        return False\n\n"
            "def axiom_target(a: _Box, b: _Box) -> int:\n"
            '    """\n'
            "    post: b.is_valid()\n"
            '    """\n'
            "    return a.val\n",
            id="shared_seen_hints_two_params_coro",
        ),
        # Reviewer 1 #2, Reviewer 2 #2 & Challenger 2 #3: global shadowing param / self / __return__ & LEGB closure
        pytest.param(
            "global_shadows_return_coro",
            "contract predicates or snapshots",
            "class _Safe:\n"
            "    def is_valid(self) -> bool:\n"
            "        return True\n\n"
            "__return__ = _Safe()\n\n"
            "class _Evil:\n"
            "    val: int\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "    async def is_valid(self) -> bool:\n"
            "        return False\n\n"
            "def axiom_target(x: int) -> _Evil:\n"
            '    """\n'
            "    post: __return__.is_valid()\n"
            '    """\n'
            "    return _Evil(x)\n",
            id="global_shadows_return_coro",
        ),
        pytest.param(
            "global_shadows_self_inv_asyncgen",
            "contract predicates or snapshots",
            "class _Safe:\n"
            "    def is_valid(self) -> bool:\n"
            "        return True\n\n"
            "self = _Safe()\n\n"
            "class _AsyncInvClass:\n"
            '    """\n'
            "    inv: self.is_valid()\n"
            '    """\n'
            "    val: int\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "    async def is_valid(self):\n"
            "        yield False\n\n"
            "def axiom_target(x: int) -> _AsyncInvClass:\n"
            '    """\n'
            "    post: __return__.val == x\n"
            '    """\n'
            "    return _AsyncInvClass(x)\n",
            id="global_shadows_self_inv_asyncgen",
        ),
        pytest.param(
            "global_shadows_param_coro",
            "contract predicates or snapshots",
            "box = 123\n\n"
            "class _Box:\n"
            "    val: int\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "    async def is_valid(self) -> bool:\n"
            "        return False\n\n"
            "def axiom_target(box: _Box) -> int:\n"
            '    """\n'
            "    post: box.is_valid()\n"
            '    """\n'
            "    return box.val\n",
            id="global_shadows_param_coro",
        ),
        # Reviewer 2 #3: __set__-only descriptor without __get__ (PyObject_GenericGetAttr)
        pytest.param(
            "set_only_descriptor_pep316_asyncgen",
            "contract predicates or snapshots",
            "async def _asyncgen_false(x: int, result: int):\n"
            "    yield False\n\n"
            "class _SetOnly:\n"
            "    def __set__(self, inst, val) -> None:\n"
            "        inst.__dict__['pred'] = val\n\n"
            "class _Holder:\n"
            "    pred = _SetOnly()\n\n"
            "    def __init__(self, fn) -> None:\n"
            "        self.pred = fn\n\n"
            "_holder = _Holder(_asyncgen_false)\n\n"
            "def axiom_target(x: int) -> int:\n"
            '    """\n'
            "    post: _holder.pred(x, __return__)\n"
            '    """\n'
            "    return x\n",
            id="set_only_descriptor_pep316_asyncgen",
        ),
        # Reviewer 1 #3, Reviewer 2 #4 & Challenger 2 #3: inherited inv: overridden by subclass async def
        pytest.param(
            "inherited_pep316_inv_override_coro",
            "contract predicates or snapshots",
            "class _Base:\n"
            '    """\n'
            "    inv: self.is_valid()\n"
            '    """\n'
            "    val: int\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "    def is_valid(self) -> bool:\n"
            "        return True\n\n"
            "class _Sub(_Base):\n"
            "    async def is_valid(self) -> bool:\n"
            "        return False\n\n"
            "def axiom_target(x: int) -> _Sub:\n"
            '    """\n'
            "    post: __return__.val == x\n"
            '    """\n'
            "    return _Sub(x)\n",
            id="inherited_pep316_inv_override_coro",
        ),
        pytest.param(
            "inherited_pep316_inv_override_asyncgen",
            "contract predicates or snapshots",
            "class _Base:\n"
            '    """\n'
            "    inv: self.is_valid()\n"
            '    """\n'
            "    val: int\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "    def is_valid(self) -> bool:\n"
            "        return True\n\n"
            "class _Sub(_Base):\n"
            "    async def is_valid(self):\n"
            "        yield False\n\n"
            "def axiom_target(x: int) -> _Sub:\n"
            '    """\n'
            "    post: __return__.val == x\n"
            '    """\n'
            "    return _Sub(x)\n",
            id="inherited_pep316_inv_override_asyncgen",
        ),
        # Reviewer 2 #4B: class method PEP 316 post:
        pytest.param(
            "class_method_pep316_post_asyncgen",
            "contract predicates or snapshots",
            "async def _af(self, result: int):\n"
            "    yield False\n\n"
            "class _Box:\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "    def check(self) -> int:\n"
            '        """\n'
            "        post: _af(self, __return__)\n"
            '        """\n'
            "        return self.val\n\n"
            "def axiom_target(x: int) -> int:\n"
            '    """\n'
            "    post: __return__ == x\n"
            '    """\n'
            "    return _Box(x).check()\n",
            id="class_method_pep316_post_asyncgen",
        ),
        # Reviewer 1 #4 & Reviewer 2 #4C: from __future__ import annotations class fallback with unresolved sibling
        pytest.param(
            "future_annotations_class_fallback_unresolved_sibling",
            "contract predicates or snapshots",
            "from __future__ import annotations\n"
            "import icontract\n\n"
            "class _AsyncInv:\n"
            "    __name__ = '_async_inv'\n\n"
            "    async def __call__(this, self) -> bool:\n"
            "        return False\n\n"
            "@icontract.invariant(_AsyncInv())\n"
            "class _Inner:\n"
            "    val: int\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "class _Outer:\n"
            "    bad_ref: NonExistentType\n"
            "    inner: _Inner\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.inner = _Inner(val)\n\n"
            "@icontract.ensure(lambda x, result: result.inner.val == x)\n"
            "def axiom_target(x: int) -> _Outer:\n"
            "    return _Outer(x)\n",
            id="future_annotations_class_fallback_unresolved_sibling",
        ),
        # Reviewer 2 #5A: uncalled custom descriptor on inv: self.flag & post: __return__.flag
        pytest.param(
            "uncalled_custom_descriptor_inv_asyncgen",
            "Dynamic descriptor",
            "async def _ag():\n"
            "    yield False\n\n"
            "class _CustomFlag:\n"
            "    def __get__(self, inst, owner=None):\n"
            "        if inst is None:\n"
            "            return self\n"
            "        return _ag()\n\n"
            "class _Box:\n"
            '    """\n'
            "    inv: self.flag\n"
            '    """\n'
            "    val: int\n"
            "    flag = _CustomFlag()\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "def axiom_target(x: int) -> _Box:\n"
            '    """\n'
            "    post: __return__.val == x\n"
            '    """\n'
            "    return _Box(x)\n",
            id="uncalled_custom_descriptor_inv_asyncgen",
        ),
        pytest.param(
            "uncalled_custom_descriptor_post_asyncgen",
            "Dynamic descriptor",
            "async def _ag():\n"
            "    yield False\n\n"
            "class _CustomFlag:\n"
            "    def __get__(self, inst, owner=None):\n"
            "        if inst is None:\n"
            "            return self\n"
            "        return _ag()\n\n"
            "class _Box:\n"
            "    val: int\n"
            "    flag = _CustomFlag()\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "def axiom_target(x: int) -> _Box:\n"
            '    """\n'
            "    post: __return__.flag\n"
            '    """\n'
            "    return _Box(x)\n",
            id="uncalled_custom_descriptor_post_asyncgen",
        ),
        # Reviewer 2 #5B: getattr(__return__, "is_valid")()
        pytest.param(
            "getattr_on_return_asyncgen",
            "contract predicates or snapshots",
            "class _Box:\n"
            "    val: int\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "    async def is_valid(self):\n"
            "        yield False\n\n"
            "def axiom_target(x: int) -> _Box:\n"
            '    """\n'
            "    post: getattr(__return__, 'is_valid')()\n"
            '    """\n'
            "    return _Box(x)\n",
            id="getattr_on_return_asyncgen",
        ),
        # Reviewer 2 #5C & Challenger 2 #3: negative subscript, MappingProxyType, OrderedDict, globals()
        pytest.param(
            "negative_subscript_pep316_asyncgen",
            "contract predicates or snapshots",
            "async def _ag(x: int, result: int):\n"
            "    yield False\n\n"
            "_FUNCS = [lambda x, r: True, _ag]\n\n"
            "def axiom_target(x: int) -> int:\n"
            '    """\n'
            "    post: _FUNCS[-1](x, __return__)\n"
            '    """\n'
            "    return x\n",
            id="negative_subscript_pep316_asyncgen",
        ),
        pytest.param(
            "mappingproxy_subscript_pep316_asyncgen",
            "contract predicates or snapshots",
            "class _Holder:\n"
            "    @staticmethod\n"
            "    async def af(x: int, result: int):\n"
            "        yield False\n\n"
            "def axiom_target(x: int) -> int:\n"
            '    """\n'
            "    post: _Holder.__dict__['af'](x, __return__)\n"
            '    """\n'
            "    return x\n",
            id="mappingproxy_subscript_pep316_asyncgen",
        ),
        pytest.param(
            "ordereddict_and_globals_subscript_pep316_coro",
            "contract predicates or snapshots",
            "from collections import OrderedDict\n\n"
            "async def _af(x: int, result: int) -> bool:\n"
            "    return False\n\n"
            "_OD = OrderedDict([('k', _af)])\n\n"
            "def axiom_target(x: int) -> int:\n"
            '    """\n'
            "    post: _OD['k'](x, __return__)\n"
            '    """\n'
            "    return x\n",
            id="ordereddict_and_globals_subscript_pep316_coro",
        ),
        pytest.param(
            "globals_subscript_pep316_asyncgen",
            "contract predicates or snapshots",
            "async def _ag(x: int, result: int):\n"
            "    yield False\n\n"
            "def axiom_target(x: int) -> int:\n"
            '    """\n'
            "    post: globals()['_ag'](x, __return__)\n"
            '    """\n'
            "    return x\n",
            id="globals_subscript_pep316_asyncgen",
        ),
        # Reviewer 1 #5, Reviewer 2 #5D & Challenger 2 #3: chained attribute & direct constructor call
        pytest.param(
            "chained_attr_return_inner_check_coro",
            "contract predicates or snapshots",
            "class _Inner:\n"
            "    async def check(self) -> bool:\n"
            "        return False\n\n"
            "class _Outer:\n"
            "    inner: _Inner\n\n"
            "    def __init__(self) -> None:\n"
            "        self.inner = _Inner()\n\n"
            "def axiom_target(x: int) -> _Outer:\n"
            '    """\n'
            "    post: __return__.inner.check()\n"
            '    """\n'
            "    return _Outer()\n",
            id="chained_attr_return_inner_check_coro",
        ),
        pytest.param(
            "direct_ctor_method_call_asyncgen",
            "contract predicates or snapshots",
            "class _Box:\n"
            "    def __init__(self, x: int) -> None:\n"
            "        self.x = x\n\n"
            "    async def check(self):\n"
            "        yield False\n\n"
            "def axiom_target(x: int) -> int:\n"
            '    """\n'
            "    post: _Box(x).check()\n"
            '    """\n'
            "    return x\n",
            id="direct_ctor_method_call_asyncgen",
        ),
        # Challenger 2 #3: comprehension variable, async __eq__, async __bool__
        pytest.param(
            "comprehension_var_method_coro_runtime_trap",
            "contract predicates or snapshots",
            "class _Box:\n"
            "    def __init__(self, x: int) -> None:\n"
            "        self.x = x\n\n"
            "    async def check(self) -> bool:\n"
            "        return False\n\n"
            "def axiom_target(x: int) -> _Box:\n"
            '    """\n'
            "    post: all(item.check() for item in [__return__])\n"
            '    """\n'
            "    return _Box(x)\n",
            id="comprehension_var_method_coro_runtime_trap",
        ),
        pytest.param(
            "comprehension_var_method_asyncgen_runtime_trap",
            "contract predicates or snapshots",
            "class _Box:\n"
            "    def __init__(self, x: int) -> None:\n"
            "        self.x = x\n\n"
            "    async def check(self):\n"
            "        yield False\n\n"
            "def axiom_target(x: int) -> _Box:\n"
            '    """\n'
            "    post: all(item.check() for item in [__return__])\n"
            '    """\n'
            "    return _Box(x)\n",
            id="comprehension_var_method_asyncgen_runtime_trap",
        ),
        pytest.param(
            "pep316_async_eq_and_true_coro",
            "contract predicates or snapshots",
            "class _AsyncEq:\n"
            "    async def __eq__(self, other) -> bool:\n"
            "        return False\n\n"
            "_OBJ = _AsyncEq()\n\n"
            "def axiom_target(x: int) -> int:\n"
            '    """\n'
            "    post: (_OBJ == __return__) and True\n"
            '    """\n'
            "    return x\n",
            id="pep316_async_eq_and_true_coro",
        ),
        pytest.param(
            "pep316_async_bool_coro",
            "contract predicates or snapshots",
            "class _AsyncBool:\n"
            "    async def __bool__(self) -> bool:\n"
            "        return False\n\n"
            "_OBJ = _AsyncBool()\n\n"
            "def axiom_target(x: int) -> int:\n"
            '    """\n'
            "    post: _OBJ\n"
            '    """\n'
            "    return x\n",
            id="pep316_async_bool_coro",
        ),
        # Challenger 2 #2: del _sd.registry / del _sd.dispatch / del sdm.dispatcher.registry
        pytest.param(
            "singledispatch_del_registry_and_dispatch_coro",
            "contract predicates or snapshots",
            "import functools\n"
            "import inspect\n"
            "import icontract\n\n"
            "@functools.singledispatch\n"
            "def _sd(x, result: int) -> bool:\n"
            "    return True\n\n"
            "@_sd.register(object)\n"
            "async def _(x, result: int) -> bool:\n"
            "    return False\n\n"
            "del _sd.registry\n"
            "del _sd.dispatch\n\n"
            "class _Pos:\n"
            "    __name__ = '_pos'\n"
            "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
            "    def __init__(self, fn) -> None:\n"
            "        self.__wrapped__ = fn\n\n"
            "    def __call__(self, x: int, result: int) -> bool:\n"
            "        return self.__wrapped__(x, result)\n\n"
            "@icontract.ensure(_Pos(_sd))\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="singledispatch_del_registry_and_dispatch_coro",
        ),
        pytest.param(
            "singledispatchmethod_del_dispatcher_registry_asyncgen",
            "contract predicates or snapshots",
            "import functools\n"
            "import inspect\n"
            "import icontract\n\n"
            "class _C:\n"
            "    @functools.singledispatchmethod\n"
            "    @staticmethod\n"
            "    def check(x, result: int) -> bool:\n"
            "        return True\n\n"
            "    @check.register(object)\n"
            "    @staticmethod\n"
            "    async def _(x, result: int):\n"
            "        yield False\n\n"
            "del _C.__dict__['check'].dispatcher.registry\n\n"
            "class _Pos:\n"
            "    __name__ = '_pos'\n"
            "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
            "    def __init__(self, fn) -> None:\n"
            "        self.__wrapped__ = fn\n\n"
            "    def __call__(self, x: int, result: int) -> bool:\n"
            "        return self.__wrapped__(x, result)\n\n"
            "@icontract.ensure(_Pos(_C.check))\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="singledispatchmethod_del_dispatcher_registry_asyncgen",
        ),
        # Challenger 2 #4: __init__-only nested @icontract.invariant & @cached_property/@lru_cache wrapping @ensure
        pytest.param(
            "init_only_nested_invariant_coro",
            "contract predicates or snapshots",
            "import icontract\n\n"
            "class _AsyncInv:\n"
            "    __name__ = '_async_inv'\n\n"
            "    async def __call__(this, self) -> bool:\n"
            "        return False\n\n"
            "@icontract.invariant(_AsyncInv())\n"
            "class _Inner:\n"
            "    def __init__(self, x: int) -> None:\n"
            "        self.x = x\n\n"
            "class _Outer:\n"
            "    def __init__(self, x: int) -> None:\n"
            "        self.inner = _Inner(x)\n\n"
            "@icontract.ensure(lambda x, result: result.inner.x == x)\n"
            "def axiom_target(x: int) -> _Outer:\n"
            "    return _Outer(x)\n",
            id="init_only_nested_invariant_coro",
        ),
        pytest.param(
            "class_cached_property_wrapping_icontract_asyncgen",
            "contract predicates or snapshots",
            "import functools\n"
            "import icontract\n\n"
            "async def _ag(result: int):\n"
            "    yield False\n\n"
            "class _Box:\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self._val = val\n\n"
            "    @functools.cached_property\n"
            "    @icontract.ensure(_ag)\n"
            "    def val(self) -> int:\n"
            "        return self._val\n\n"
            "@icontract.ensure(lambda x, result: result == x)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return _Box(x).val\n",
            id="class_cached_property_wrapping_icontract_asyncgen",
        ),
        pytest.param(
            "class_lru_cache_wrapping_icontract_asyncgen",
            "contract predicates or snapshots",
            "import functools\n"
            "import icontract\n\n"
            "async def _ag(result: int):\n"
            "    yield False\n\n"
            "class _Box:\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self._val = val\n\n"
            "    @functools.lru_cache\n"
            "    @icontract.ensure(_ag)\n"
            "    def val(self) -> int:\n"
            "        return self._val\n\n"
            "@icontract.ensure(lambda x, result: result == x)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return _Box(x).val()\n",
            id="class_lru_cache_wrapping_icontract_asyncgen",
        ),
        # Challenger 2 #5: stateful @property __call__ (direct & short-circuit, coro & asyncgen)
        pytest.param(
            "stateful_property_call_coro_runtime_trap",
            "contract predicates or snapshots",
            "import inspect\n"
            "import icontract\n\n"
            "async def _af(x: int, result: int) -> bool:\n"
            "    return False\n\n"
            "class _StatefulProp:\n"
            "    __name__ = '_sp'\n"
            "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
            "    def __init__(self) -> None:\n"
            "        self._n = 0\n\n"
            "    @property\n"
            "    def __call__(self):\n"
            "        self._n += 1\n"
            "        if self._n == 1:\n"
            "            return lambda x, result: True\n"
            "        return _af\n\n"
            "@icontract.ensure(_StatefulProp())\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="stateful_property_call_coro_runtime_trap",
        ),
        pytest.param(
            "stateful_property_call_asyncgen_short_circuit_runtime_trap",
            "contract predicates or snapshots",
            "import inspect\n"
            "import icontract\n\n"
            "async def _ag(x: int, result: int):\n"
            "    yield False\n\n"
            "class _StatefulProp:\n"
            "    __name__ = '_sp'\n"
            "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
            "    def __init__(self) -> None:\n"
            "        self._n = 0\n\n"
            "    @property\n"
            "    def __call__(self):\n"
            "        self._n += 1\n"
            "        if self._n == 1:\n"
            "            return lambda x, result: True\n"
            "        return _ag\n\n"
            "_SP = _StatefulProp()\n\n"
            "@icontract.ensure(lambda x, result: (_SP(x, result)) and True)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="stateful_property_call_asyncgen_short_circuit_runtime_trap",
        ),
        # Pillar 1: opaque sync body calling async fn (coro & asyncgen) and async property short-circuit
        pytest.param(
            "opaque_sync_body_calling_async_coro_runtime_trap",
            "contract predicates or snapshots",
            "import icontract\n\n"
            "async def _async_fn(x: int, result: int) -> bool:\n"
            "    return False\n\n"
            "def _sync_wrapper(x: int, result: int) -> bool:\n"
            "    return _async_fn(x, result)\n\n"
            "@icontract.ensure(_sync_wrapper)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="opaque_sync_body_calling_async_coro_runtime_trap",
        ),
        pytest.param(
            "opaque_sync_body_calling_asyncgen_runtime_trap",
            "contract predicates or snapshots",
            "import icontract\n\n"
            "async def _asyncgen_fn(x: int, result: int):\n"
            "    yield False\n\n"
            "def _sync_wrapper(x: int, result: int) -> bool:\n"
            "    return bool(_asyncgen_fn(x, result))\n\n"
            "@icontract.ensure(_sync_wrapper)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="opaque_sync_body_calling_asyncgen_runtime_trap",
        ),
        pytest.param(
            "opaque_sync_body_async_property_short_circuit",
            "contract predicates or snapshots",
            "import icontract\n\n"
            "class _PropHolder:\n"
            "    @property\n"
            "    async def flag(self) -> bool:\n"
            "        return False\n\n"
            "def _sync_wrapper(x: int, result: int) -> bool:\n"
            "    return _PropHolder().flag and True\n\n"
            "@icontract.ensure(_sync_wrapper)\n"
            "def axiom_target(x: int) -> int:\n"
            "    return x\n",
            id="opaque_sync_body_async_property_short_circuit",
        ),
        pytest.param(
            "closure_freevar_shadows_global_legb",
            "contract predicates or snapshots",
            "def _pred(x: int, result: int) -> bool:\n"
            "    return True\n\n"
            "def _make_closure_axiom():\n"
            "    async def _pred(x: int, result: int) -> bool:\n"
            "        return False\n\n"
            "    def axiom_target(x: int) -> int:\n"
            '        """\n'
            "        post: _pred(x, __return__)\n"
            '        """\n'
            "        _ = _pred\n"
            "        return x\n\n"
            "    return axiom_target\n\n"
            "axiom_target = _make_closure_axiom()\n",
            id="closure_freevar_shadows_global_legb",
        ),
        pytest.param(
            "mutated_class_doc_none_inv_async",
            "contract predicates or snapshots",
            "class _MutInv:\n"
            '    """\n'
            "    inv: self.is_valid()\n"
            '    """\n'
            "    val: int\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "    async def is_valid(self) -> bool:\n"
            "        return False\n\n"
            "_MutInv.__doc__ = None\n\n"
            "def axiom_target(x: int) -> _MutInv:\n"
            '    """\n'
            "    post: __return__.val == x\n"
            '    """\n'
            "    return _MutInv(x)\n",
            id="mutated_class_doc_none_inv_async",
        ),
        pytest.param(
            "metaclass_property_async_invariants_zero_warning",
            "contract predicates or snapshots",
            "import icontract\n\n"
            "class _MetaAsyncInv(type):\n"
            "    @property\n"
            "    async def __invariants__(cls):\n"
            "        return ()\n\n"
            "class _AsyncMetaBox(metaclass=_MetaAsyncInv):\n"
            "    val: int\n\n"
            "    def __init__(self, val: int) -> None:\n"
            "        self.val = val\n\n"
            "@icontract.ensure(lambda x, result: result == x + 1)\n"
            "def axiom_target(x: int) -> int:\n"
            "    _ = _AsyncMetaBox(x)\n"
            "    return x + 1\n",
            id="metaclass_property_async_invariants_zero_warning",
        ),
    ],
)
def test_crosshair_prover_iteration5_adversarial_bypasses_fail_closed(
    tmp_path: Path,
    case_name: str,
    expected_substr: str,
    source: str,
) -> None:
    mod = tmp_path / f"it5_{case_name}.py"
    mod.write_text(source, encoding="utf-8")

    prover = CrossHairProver(per_condition_timeout=2.0, per_path_timeout=1.0)
    results = prover.verify(mod)
    gc.collect()

    assert len(results) == 1
    result = results[0]
    assert result.axiom_id == "axiom_target"
    assert result.prover == "crosshair-z3"
    assert result.status is VerdictStatus.UNKNOWN
    assert expected_substr in result.message, result.message
    assert result.counterexample is None
    assert VerificationSummary(results=tuple(results)).ok is False
    # Confirm sys.monitoring tool ID 3 was cleanly freed after verification.
    assert sys.monitoring.get_tool(3) is None

    runner = CliRunner()
    cli_res = runner.invoke(main, ["verify", str(mod), "--format", "json"])
    gc.collect()
    assert cli_res.exit_code == 2, cli_res.output
    payload = json.loads(cli_res.output)
    assert payload["ok"] is False
    assert payload["results"][0]["status"] == "unknown"
    assert set(payload["results"][0].keys()) == {
        "axiom_id",
        "prover",
        "status",
        "message",
        "counterexample",
        "elapsed_ms",
    }


def test_crosshair_iteration5_subprocess_strict_warnings_error_gauntlet(tmp_path: Path) -> None:
    mod = tmp_path / "strict_warn_it5_all.py"
    mod.write_text(
        "from __future__ import annotations\n"
        "from collections import OrderedDict\n"
        "import functools\n"
        "import inspect\n"
        "import icontract\n\n"
        "async def _af2(x: int, result: int) -> bool:\n"
        "    return False\n\n"
        "async def _ag2(x: int, result: int):\n"
        "    yield False\n\n"
        "class _RepeatBox:\n"
        "    val: int\n\n"
        "    def __init__(self, val: int) -> None:\n"
        "        self.val = val\n\n"
        "    async def is_valid(self) -> bool:\n"
        "        return False\n\n"
        "class _SafeShadow:\n"
        "    def is_valid(self) -> bool:\n"
        "        return True\n\n"
        "self = _SafeShadow()\n\n"
        "class _ShadowInv:\n"
        '    """\n'
        "    inv: self.is_valid()\n"
        '    """\n'
        "    val: int\n\n"
        "    def __init__(self, val: int) -> None:\n"
        "        self.val = val\n\n"
        "    async def is_valid(self) -> bool:\n"
        "        return False\n\n"
        "class _SetOnly:\n"
        "    def __set__(self, inst, val) -> None:\n"
        "        inst.__dict__['pred'] = val\n\n"
        "class _SetOnlyHolder:\n"
        "    pred = _SetOnly()\n\n"
        "    def __init__(self, fn) -> None:\n"
        "        self.pred = fn\n\n"
        "_so_holder = _SetOnlyHolder(_af2)\n\n"
        "class _BaseInv:\n"
        '    """\n'
        "    inv: self.is_valid()\n"
        '    """\n'
        "    val: int\n\n"
        "    def __init__(self, val: int) -> None:\n"
        "        self.val = val\n\n"
        "    def is_valid(self) -> bool:\n"
        "        return True\n\n"
        "class _SubInv(_BaseInv):\n"
        "    async def is_valid(self) -> bool:\n"
        "        return False\n\n"
        "class _ChainInner:\n"
        "    async def check(self) -> bool:\n"
        "        return False\n\n"
        "class _ChainOuter:\n"
        "    inner: _ChainInner\n\n"
        "    def __init__(self) -> None:\n"
        "        self.inner = _ChainInner()\n\n"
        "class _AsyncEq:\n"
        "    async def __eq__(self, other) -> bool:\n"
        "        return False\n\n"
        "class _AsyncBool:\n"
        "    async def __bool__(self) -> bool:\n"
        "        return False\n\n"
        "_EQ_OBJ = _AsyncEq()\n"
        "_BOOL_OBJ = _AsyncBool()\n"
        "_OD = OrderedDict([('k', _af2)])\n\n"
        "@functools.singledispatch\n"
        "def _sd(x, result: int) -> bool:\n"
        "    return True\n\n"
        "@_sd.register(object)\n"
        "async def _(x, result: int) -> bool:\n"
        "    return False\n\n"
        "del _sd.registry\n"
        "del _sd.dispatch\n\n"
        "class _Pos:\n"
        "    __name__ = '_pos'\n"
        "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
        "    def __init__(self, fn) -> None:\n"
        "        self.__wrapped__ = fn\n\n"
        "    def __call__(self, x: int, result: int) -> bool:\n"
        "        return self.__wrapped__(x, result)\n\n"
        "class _StatefulProp:\n"
        "    __name__ = '_sp'\n"
        "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
        "    def __init__(self) -> None:\n"
        "        self._n = 0\n\n"
        "    @property\n"
        "    def __call__(self):\n"
        "        self._n += 1\n"
        "        if self._n == 1:\n"
        "            return lambda x, result: True\n"
        "        return _af2\n\n"
        "def _opaque_sync(x: int, result: int) -> bool:\n"
        "    return _af2(x, result)\n\n"
        "def axiom_1_repeat_type(a: _RepeatBox) -> _RepeatBox:\n"
        '    """\n'
        "    post: __return__.is_valid()\n"
        '    """\n'
        "    return a\n\n"
        "def axiom_2_shadow_self(x: int) -> _ShadowInv:\n"
        '    """\n'
        "    post: __return__.val == x\n"
        '    """\n'
        "    return _ShadowInv(x)\n\n"
        "def axiom_3_set_only(x: int) -> int:\n"
        '    """\n'
        "    post: _so_holder.pred(x, __return__)\n"
        '    """\n'
        "    return x\n\n"
        "def axiom_4_inherited_inv(x: int) -> _SubInv:\n"
        '    """\n'
        "    post: __return__.val == x\n"
        '    """\n'
        "    return _SubInv(x)\n\n"
        "def axiom_5_chained_attr(x: int) -> _ChainOuter:\n"
        '    """\n'
        "    post: __return__.inner.check()\n"
        '    """\n'
        "    return _ChainOuter()\n\n"
        "def axiom_6_async_eq(x: int) -> int:\n"
        '    """\n'
        "    post: _EQ_OBJ == __return__\n"
        '    """\n'
        "    return x\n\n"
        "def axiom_7_async_bool(x: int) -> int:\n"
        '    """\n'
        "    post: _BOOL_OBJ\n"
        '    """\n'
        "    return x\n\n"
        "def axiom_8_od_subscript(x: int) -> int:\n"
        '    """\n'
        "    post: _OD['k'](x, __return__)\n"
        '    """\n'
        "    return x\n\n"
        "@icontract.ensure(_Pos(_sd))\n"
        "def axiom_9_sd_del_registry(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_StatefulProp())\n"
        "def axiom_10_stateful_prop_call(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(_opaque_sync)\n"
        "def axiom_11_opaque_sync_body(x: int) -> int:\n"
        "    return x\n\n"
        "def axiom_12_comp_var(x: int) -> _RepeatBox:\n"
        '    """\n'
        "    post: all(item.is_valid() for item in [__return__])\n"
        '    """\n'
        "    return _RepeatBox(x)\n",
        encoding="utf-8",
    )

    script = (
        "import gc\n"
        "import sys\n"
        "from pathlib import Path\n"
        "from first_ade.ports import VerdictStatus\n"
        "from first_ade.provers.crosshair_prover import CrossHairProver\n"
        f"results = CrossHairProver(per_condition_timeout=2.0, per_path_timeout=1.0).verify(Path({str(mod)!r}))\n"
        "gc.collect()\n"
        "assert len(results) == 12, len(results)\n"
        "assert all(r.status is VerdictStatus.UNKNOWN for r in results), results\n"
        "assert sys.monitoring.get_tool(3) is None\n"
    )
    proc = subprocess.run(
        [sys.executable, "-W", "error", "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"stdout={proc.stdout!r}\nstderr={proc.stderr!r}"
    assert proc.stderr == ""

    cli_proc = subprocess.run(
        [sys.executable, "-W", "error", "-m", "first_ade.cli", "verify", str(mod), "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert cli_proc.returncode == 2, f"stdout={cli_proc.stdout!r}\nstderr={cli_proc.stderr!r}"
    assert cli_proc.stderr == ""
    payload = json.loads(cli_proc.stdout)
    assert payload["ok"] is False
    assert len(payload["results"]) == 12
    expected_keys = {"axiom_id", "prover", "status", "message", "counterexample", "elapsed_ms"}
    for row in payload["results"]:
        assert row["status"] == "unknown"
        assert set(row.keys()) == expected_keys


def test_crosshair_prover_stdlib_and_many_domain_classes_prove_fast(tmp_path: Path) -> None:
    """Challenger 2 Defect 1: stdlib-heavy and 20x60 domain-class sync axioms must prove PROVED promptly."""
    domain_classes_src = "\n".join(
        f"class _Domain{i}:\n"
        + "\n".join(f"    def m{j}(self, x: int) -> int:\n        return x + {j}" for j in range(60))
        for i in range(20)
    )
    domain_tuple = ", ".join(f"_Domain{i}" for i in range(20))
    mod = tmp_path / "it5_stdlib_and_domain_fast.py"
    mod.write_text(
        "from decimal import Decimal\n"
        "from datetime import date, datetime, timedelta, timezone\n"
        "from enum import Enum, IntEnum, Flag, IntFlag\n"
        "from fractions import Fraction\n"
        "from pathlib import Path, PurePosixPath, PureWindowsPath\n"
        "from collections import Counter, OrderedDict, deque, ChainMap\n"
        "from ipaddress import IPv4Address, IPv6Address, IPv4Network\n"
        "from uuid import UUID\n"
        "import icontract\n\n"
        f"{domain_classes_src}\n\n"
        "@icontract.ensure(lambda x, result: result == x + 1)\n"
        "def axiom_legit_many_stdlib_refs(x: int) -> int:\n"
        "    _ = (\n"
        "        Decimal, Fraction, date, datetime, timedelta, timezone,\n"
        "        Enum, IntEnum, Flag, IntFlag,\n"
        "        Path, PurePosixPath, PureWindowsPath,\n"
        "        Counter, OrderedDict, deque, ChainMap,\n"
        "        IPv4Address, IPv6Address, IPv4Network, UUID,\n"
        "    )\n"
        "    return x + 1\n\n"
        "@icontract.ensure(lambda x, result: result == x + 2)\n"
        "def axiom_legit_many_domain_classes(x: int) -> int:\n"
        f"    _ = ({domain_tuple},)\n"
        "    return x + 2\n",
        encoding="utf-8",
    )

    t0 = time.perf_counter()
    prover = CrossHairProver(per_condition_timeout=5.0, per_path_timeout=2.0)
    results = prover.verify(mod)
    elapsed_s = time.perf_counter() - t0
    gc.collect()

    assert len(results) == 2
    assert all(r.status is VerdictStatus.PROVED for r in results), results
    assert elapsed_s < 5.0, f"Unexpectedly slow stdlib/domain verification: {elapsed_s:.3f}s"
    assert VerificationSummary(results=tuple(results)).ok is True

    cli_proc = subprocess.run(
        [sys.executable, "-W", "error", "-m", "first_ade.cli", "verify", str(mod), "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert cli_proc.returncode == 0, f"stdout={cli_proc.stdout!r}\nstderr={cli_proc.stderr!r}"
    assert cli_proc.stderr == ""
    payload = json.loads(cli_proc.stdout)
    assert payload["ok"] is True
    assert len(payload["results"]) == 2
    expected_keys = {"axiom_id", "prover", "status", "message", "counterexample", "elapsed_ms"}
    for row in payload["results"]:
        assert row["status"] == "proved"
        assert row["elapsed_ms"] < 1000.0, row
        assert set(row.keys()) == expected_keys


def test_crosshair_prover_iteration5_zero_warning_async_metadata_and_valid_sync_non_regressions(
    tmp_path: Path,
) -> None:
    """Challenger 2 #6/#7 + valid sync non-regressions (dead weakref closure, unused async method, sync gen, slots)."""
    mod = tmp_path / "it5_valid_sync_and_safe_meta.py"
    mod.write_text(
        "from dataclasses import dataclass\n"
        "from enum import Enum\n"
        "import gc\n"
        "import inspect\n"
        "import weakref\n"
        "import icontract\n\n"
        "# 1. Dead weakref.proxy captured in function closure (Challenger 2 Defect 7)\n"
        "def _make_dead_closure_axiom():\n"
        "    class _Temp:\n"
        "        pass\n"
        "    obj = _Temp()\n"
        "    proxy = weakref.proxy(obj)\n\n"
        "    @icontract.ensure(lambda x, result: result == x + 1)\n"
        "    def axiom_dead_weakref_closure(x: int) -> int:\n"
        "        _ = proxy\n"
        "        return x + 1\n\n"
        "    del obj\n"
        "    gc.collect()\n"
        "    return axiom_dead_weakref_closure\n\n"
        "axiom_dead_weakref_closure = _make_dead_closure_axiom()\n\n"
        "# 2. Valid sync predicate with @property async def register & __preconditions__ (Challenger 2 Defect 6)\n"
        "class _AsyncMetaPred:\n"
        "    __name__ = '_async_meta_pred'\n"
        "    __signature__ = inspect.signature(lambda x, result: True)\n\n"
        "    @property\n"
        "    async def register(self):\n"
        "        return None\n\n"
        "    @property\n"
        "    async def __preconditions__(self):\n"
        "        return ()\n\n"
        "    def __call__(self, x: int, result: int) -> bool:\n"
        "        return result == x + 1\n\n"
        "@icontract.ensure(_AsyncMetaPred())\n"
        "def axiom_async_meta_attrs_zero_warning(x: int) -> int:\n"
        "    return x + 1\n\n"
        "# 3. Valid sync class with unrelated unused async def helper method\n"
        "class _ClassWithUnusedAsync:\n"
        "    val: int\n\n"
        "    def __init__(self, val: int) -> None:\n"
        "        self.val = val\n\n"
        "    def sync_ok(self) -> bool:\n"
        "        return self.val >= 0\n\n"
        "    async def unused_async_helper(self) -> bool:\n"
        "        return False\n\n"
        "def axiom_unused_async_method_still_proves(x: int) -> _ClassWithUnusedAsync:\n"
        '    """\n'
        "    pre: x >= 0\n"
        "    post: __return__.sync_ok()\n"
        '    """\n'
        "    return _ClassWithUnusedAsync(x)\n\n"
        "# 4. Valid sync generator predicate\n"
        "def _sync_gen_pred(x: int, result: int) -> bool:\n"
        "    def _gen():\n"
        "        yield result == x + 3\n"
        "    return next(_gen())\n\n"
        "@icontract.ensure(_sync_gen_pred)\n"
        "def axiom_sync_generator_predicate(x: int) -> int:\n"
        "    return x + 3\n\n"
        "# 5. Valid @dataclass(slots=True) and Enum.MEMBER.value in PEP 316\n"
        "@dataclass(slots=True)\n"
        "class _SlottedPoint:\n"
        '    """\n'
        "    inv: self.x >= 0\n"
        '    """\n'
        "    x: int\n\n"
        "class _Status(Enum):\n"
        "    OK = 1\n\n"
        "def axiom_slotted_dataclass_and_enum_value(x: int) -> _SlottedPoint:\n"
        '    """\n'
        "    pre: x >= 0\n"
        "    post: __return__.x == x and _Status.OK.value == 1\n"
        '    """\n'
        "    return _SlottedPoint(x)\n",
        encoding="utf-8",
    )

    prover = CrossHairProver(per_condition_timeout=5.0, per_path_timeout=2.0)
    results = prover.verify(mod)
    gc.collect()

    assert len(results) == 5
    assert all(r.status is VerdictStatus.PROVED for r in results), results
    assert VerificationSummary(results=tuple(results)).ok is True
    assert sys.monitoring.get_tool(3) is None

    cli_proc = subprocess.run(
        [sys.executable, "-W", "error", "-m", "first_ade.cli", "verify", str(mod), "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert cli_proc.returncode == 0, f"stdout={cli_proc.stdout!r}\nstderr={cli_proc.stderr!r}"
    assert cli_proc.stderr == ""
    payload = json.loads(cli_proc.stdout)
    assert payload["ok"] is True
    assert len(payload["results"]) == 5
    expected_keys = {"axiom_id", "prover", "status", "message", "counterexample", "elapsed_ms"}
    for row in payload["results"]:
        assert row["status"] == "proved"
        assert set(row.keys()) == expected_keys


def test_crosshair_prover_runtime_trap_unwinds_cleanly_before_valid_sibling(tmp_path: Path) -> None:
    """Runtime BaseException trap must unwind CrossHair tracer & sys.monitoring cleanly for sibling axioms."""
    mod = tmp_path / "it5_runtime_unwind_mixed.py"
    mod.write_text(
        "import icontract\n\n"
        "async def _af(x: int, result: int) -> bool:\n"
        "    return False\n\n"
        "def _tricky_pred(x: int, result: int) -> bool:\n"
        "    return _af(x, result)\n\n"
        "@icontract.ensure(_tricky_pred)\n"
        "def axiom_1_trapped(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(lambda x, result: result == x + 1)\n"
        "def axiom_2_valid(x: int) -> int:\n"
        "    return x + 1\n\n"
        "@icontract.ensure(_tricky_pred)\n"
        "def axiom_3_trapped_again(x: int) -> int:\n"
        "    return x\n\n"
        "@icontract.ensure(lambda x, result: result == x + 2)\n"
        "def axiom_4_valid_again(x: int) -> int:\n"
        "    return x + 2\n",
        encoding="utf-8",
    )

    prover = CrossHairProver(per_condition_timeout=5.0, per_path_timeout=2.0)
    results = prover.verify(mod)
    gc.collect()

    by_id = {r.axiom_id: r for r in results}
    assert set(by_id) == {"axiom_1_trapped", "axiom_2_valid", "axiom_3_trapped_again", "axiom_4_valid_again"}
    assert by_id["axiom_1_trapped"].status is VerdictStatus.UNKNOWN
    assert by_id["axiom_2_valid"].status is VerdictStatus.PROVED
    assert by_id["axiom_3_trapped_again"].status is VerdictStatus.UNKNOWN
    assert by_id["axiom_4_valid_again"].status is VerdictStatus.PROVED
    assert sys.monitoring.get_tool(3) is None

    cli_proc = subprocess.run(
        [sys.executable, "-W", "error", "-m", "first_ade.cli", "verify", str(mod), "--format", "json"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert cli_proc.returncode == 2, f"stdout={cli_proc.stdout!r}\nstderr={cli_proc.stderr!r}"
    assert cli_proc.stderr == ""
    payload = json.loads(cli_proc.stdout)
    assert payload["ok"] is False
    statuses = {row["axiom_id"]: row["status"] for row in payload["results"]}
    assert statuses == {
        "axiom_1_trapped": "unknown",
        "axiom_2_valid": "proved",
        "axiom_3_trapped_again": "unknown",
        "axiom_4_valid_again": "proved",
    }
