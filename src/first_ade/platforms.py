"""Compiler-verified platform ABI and runtime profiles for multi-platform verification."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from types import MappingProxyType
from typing import Literal

__all__ = [
    "CANONICAL_PLATFORMS",
    "PLATFORMS",
    "PLATFORM_ALIASES",
    "PlatformProfile",
    "default_platform_for_language",
    "get_platform",
    "resolve_platforms",
    "with_profile",
]

_VALID_ENDIANNESS: frozenset[str] = frozenset({"little", "big"})
_VALID_PATH_STYLES: frozenset[str] = frozenset({"posix", "windows"})
_VALID_NEWLINES: frozenset[str] = frozenset({"lf", "crlf"})
_VALID_STRING_UNITS: frozenset[str] = frozenset({"utf8", "utf16"})
_VALID_RUST_OVERFLOW_MODES: frozenset[str] = frozenset({"debug", "release"})
_VALID_JS_NUMERIC_MODES: frozenset[str] = frozenset({"fp64", "safeint"})


@dataclass(frozen=True)
class PlatformProfile:
    """Immutable ABI and runtime profile describing a concrete target platform."""

    name: str
    data_model: str
    c_int_bits: int
    c_long_bits: int
    pointer_bits: int
    size_bits: int
    go_int_bits: int
    time_t_bits: int
    char_signed: bool
    wchar_bits: int
    endianness: Literal["little", "big"]
    path_style: Literal["posix", "windows"]
    newline: Literal["lf", "crlf"]
    string_unit: Literal["utf8", "utf16"]
    case_sensitive_fs: bool = True
    reserved_device_names: bool = False
    rust_overflow_mode: Literal["debug", "release"] = "debug"
    js_numeric_mode: Literal["fp64", "safeint"] = "fp64"

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise ValueError(f"name must be a non-empty string, got {self.name!r}.")
        if not isinstance(self.data_model, str) or not self.data_model.strip():
            raise ValueError(f"data_model must be a non-empty string, got {self.data_model!r}.")

        bit_fields: tuple[tuple[str, int], ...] = (
            ("c_int_bits", self.c_int_bits),
            ("c_long_bits", self.c_long_bits),
            ("pointer_bits", self.pointer_bits),
            ("size_bits", self.size_bits),
            ("go_int_bits", self.go_int_bits),
            ("time_t_bits", self.time_t_bits),
            ("wchar_bits", self.wchar_bits),
        )
        for field_name, value in bit_fields:
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{field_name} must be a positive integer, got {value!r}.")

        bool_fields: tuple[tuple[str, bool], ...] = (
            ("char_signed", self.char_signed),
            ("case_sensitive_fs", self.case_sensitive_fs),
            ("reserved_device_names", self.reserved_device_names),
        )
        for field_name, flag in bool_fields:
            if not isinstance(flag, bool):
                raise ValueError(f"{field_name} must be a bool, got {flag!r}.")

        literal_fields: tuple[tuple[str, str, frozenset[str]], ...] = (
            ("endianness", self.endianness, _VALID_ENDIANNESS),
            ("path_style", self.path_style, _VALID_PATH_STYLES),
            ("newline", self.newline, _VALID_NEWLINES),
            ("string_unit", self.string_unit, _VALID_STRING_UNITS),
            ("rust_overflow_mode", self.rust_overflow_mode, _VALID_RUST_OVERFLOW_MODES),
            ("js_numeric_mode", self.js_numeric_mode, _VALID_JS_NUMERIC_MODES),
        )
        for field_name, choice, allowed in literal_fields:
            if not isinstance(choice, str) or choice not in allowed:
                valid = ", ".join(sorted(allowed))
                raise ValueError(f"{field_name} must be one of ({valid}), got {choice!r}.")

    def with_profile(self, profile: str | None) -> PlatformProfile:
        """Return a PlatformProfile adjusted for a Rust build profile ('debug' | 'release' | None)."""
        if profile is None:
            return self
        if not isinstance(profile, str):
            raise ValueError(f"Unknown build profile {profile!r}. Expected 'debug' or 'release'.")
        normalized = profile.strip().lower()
        mode: Literal["debug", "release"]
        if normalized == "debug":
            mode = "debug"
        elif normalized == "release":
            mode = "release"
        else:
            raise ValueError(f"Unknown build profile {profile!r}. Expected 'debug' or 'release'.")
        if self.rust_overflow_mode == mode:
            return self
        return replace(self, rust_overflow_mode=mode)


CANONICAL_PLATFORMS: tuple[str, ...] = (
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

PLATFORM_ALIASES: dict[str, str] = {"s390x-be": "s390x"}

_INTERNAL_ALIASES: Mapping[str, str] = MappingProxyType({"s390x-be": "s390x"})

_PLATFORMS: Mapping[str, PlatformProfile] = MappingProxyType(
    {
        "linux-x86_64": PlatformProfile(
            name="linux-x86_64",
            data_model="LP64",
            c_int_bits=32,
            c_long_bits=64,
            pointer_bits=64,
            size_bits=64,
            go_int_bits=64,
            time_t_bits=64,
            char_signed=True,
            wchar_bits=32,
            endianness="little",
            path_style="posix",
            newline="lf",
            string_unit="utf8",
            case_sensitive_fs=True,
            reserved_device_names=False,
            rust_overflow_mode="debug",
            js_numeric_mode="fp64",
        ),
        "linux-arm64": PlatformProfile(
            name="linux-arm64",
            data_model="LP64",
            c_int_bits=32,
            c_long_bits=64,
            pointer_bits=64,
            size_bits=64,
            go_int_bits=64,
            time_t_bits=64,
            char_signed=False,
            wchar_bits=32,
            endianness="little",
            path_style="posix",
            newline="lf",
            string_unit="utf8",
            case_sensitive_fs=True,
            reserved_device_names=False,
            rust_overflow_mode="debug",
            js_numeric_mode="fp64",
        ),
        "macos-arm64": PlatformProfile(
            name="macos-arm64",
            data_model="LP64",
            c_int_bits=32,
            c_long_bits=64,
            pointer_bits=64,
            size_bits=64,
            go_int_bits=64,
            time_t_bits=64,
            char_signed=True,
            wchar_bits=32,
            endianness="little",
            path_style="posix",
            newline="lf",
            string_unit="utf8",
            case_sensitive_fs=False,
            reserved_device_names=False,
            rust_overflow_mode="debug",
            js_numeric_mode="fp64",
        ),
        "windows-x86_64": PlatformProfile(
            name="windows-x86_64",
            data_model="LLP64",
            c_int_bits=32,
            c_long_bits=32,
            pointer_bits=64,
            size_bits=64,
            go_int_bits=64,
            time_t_bits=64,
            char_signed=True,
            wchar_bits=16,
            endianness="little",
            path_style="windows",
            newline="crlf",
            string_unit="utf16",
            case_sensitive_fs=False,
            reserved_device_names=True,
            rust_overflow_mode="debug",
            js_numeric_mode="fp64",
        ),
        "wasm32": PlatformProfile(
            name="wasm32",
            data_model="ILP32",
            c_int_bits=32,
            c_long_bits=32,
            pointer_bits=32,
            size_bits=32,
            go_int_bits=32,
            time_t_bits=64,
            char_signed=True,
            wchar_bits=32,
            endianness="little",
            path_style="posix",
            newline="lf",
            string_unit="utf8",
            case_sensitive_fs=True,
            reserved_device_names=False,
            rust_overflow_mode="release",
            js_numeric_mode="fp64",
        ),
        "embedded-arm32": PlatformProfile(
            name="embedded-arm32",
            data_model="ILP32",
            c_int_bits=32,
            c_long_bits=32,
            pointer_bits=32,
            size_bits=32,
            go_int_bits=32,
            time_t_bits=32,
            char_signed=False,
            wchar_bits=32,
            endianness="little",
            path_style="posix",
            newline="lf",
            string_unit="utf8",
            case_sensitive_fs=True,
            reserved_device_names=False,
            rust_overflow_mode="release",
            js_numeric_mode="fp64",
        ),
        "s390x": PlatformProfile(
            name="s390x",
            data_model="LP64",
            c_int_bits=32,
            c_long_bits=64,
            pointer_bits=64,
            size_bits=64,
            go_int_bits=64,
            time_t_bits=64,
            char_signed=False,
            wchar_bits=32,
            endianness="big",
            path_style="posix",
            newline="lf",
            string_unit="utf8",
            case_sensitive_fs=True,
            reserved_device_names=False,
            rust_overflow_mode="debug",
            js_numeric_mode="fp64",
        ),
        "mips-be": PlatformProfile(
            name="mips-be",
            data_model="ILP32",
            c_int_bits=32,
            c_long_bits=32,
            pointer_bits=32,
            size_bits=32,
            go_int_bits=32,
            time_t_bits=32,
            char_signed=True,
            wchar_bits=32,
            endianness="big",
            path_style="posix",
            newline="lf",
            string_unit="utf8",
            case_sensitive_fs=True,
            reserved_device_names=False,
            rust_overflow_mode="release",
            js_numeric_mode="fp64",
        ),
        "jvm": PlatformProfile(
            name="jvm",
            data_model="JVM",
            c_int_bits=32,
            c_long_bits=64,
            pointer_bits=64,
            size_bits=64,
            go_int_bits=64,
            time_t_bits=64,
            char_signed=False,
            wchar_bits=16,
            endianness="big",
            path_style="posix",
            newline="lf",
            string_unit="utf16",
            case_sensitive_fs=True,
            reserved_device_names=False,
            rust_overflow_mode="debug",
            js_numeric_mode="fp64",
        ),
        "node-v8": PlatformProfile(
            name="node-v8",
            data_model="ECMA262",
            c_int_bits=32,
            c_long_bits=64,
            pointer_bits=64,
            size_bits=64,
            go_int_bits=64,
            time_t_bits=64,
            char_signed=True,
            wchar_bits=16,
            endianness="little",
            path_style="posix",
            newline="lf",
            string_unit="utf16",
            case_sensitive_fs=True,
            reserved_device_names=False,
            rust_overflow_mode="debug",
            js_numeric_mode="fp64",
        ),
    }
)

PLATFORMS: Mapping[str, PlatformProfile] = _PLATFORMS

_LANGUAGE_DEFAULTS: Mapping[str, str] = MappingProxyType(
    {
        ".java": "jvm",
        "java": "jvm",
        ".ts": "node-v8",
        ".js": "node-v8",
        "ts": "node-v8",
        "js": "node-v8",
        "typescript": "node-v8",
        "javascript": "node-v8",
        ".go": "linux-x86_64",
        "go": "linux-x86_64",
        ".rs": "linux-x86_64",
        "rs": "linux-x86_64",
        "rust": "linux-x86_64",
        ".c": "linux-x86_64",
        ".cpp": "linux-x86_64",
        ".cc": "linux-x86_64",
        ".h": "linux-x86_64",
        ".hpp": "linux-x86_64",
        "c": "linux-x86_64",
        "cpp": "linux-x86_64",
        "c++": "linux-x86_64",
        ".py": "linux-x86_64",
        "py": "linux-x86_64",
        "python": "linux-x86_64",
        ".smt2": "linux-x86_64",
        "smt2": "linux-x86_64",
        "smtlib2": "linux-x86_64",
    }
)


def get_platform(name: str) -> PlatformProfile:
    """Resolve a single canonical platform name or alias to its immutable PlatformProfile."""
    if not isinstance(name, str):
        raise ValueError(f"Unknown platform {name!r}. Expected a platform name string.")
    normalized = name.strip().lower()
    canonical = _INTERNAL_ALIASES.get(normalized, normalized)
    profile = _PLATFORMS.get(canonical)
    if profile is None:
        valid = ", ".join(CANONICAL_PLATFORMS)
        aliases = ", ".join(sorted(_INTERNAL_ALIASES))
        raise ValueError(f"Unknown platform {name!r}. Valid platforms: {valid} (aliases: {aliases}).")
    return profile


def resolve_platforms(spec: Sequence[str]) -> tuple[PlatformProfile, ...]:
    """Expand a sequence of platform specs (supporting CSV and 'all'), deduplicating in first-seen order."""
    if isinstance(spec, (str, bytes, bytearray, memoryview)) or not isinstance(spec, Sequence):
        raise TypeError(
            f"Expected a sequence of platform spec strings (e.g. ['linux-x86_64']), not {type(spec).__name__}."
        )
    if not spec:
        raise ValueError("Platform specification must not be empty.")

    resolved: list[PlatformProfile] = []
    seen: set[str] = set()

    for entry in spec:
        if not isinstance(entry, str) or not entry.strip():
            raise ValueError(f"Invalid empty or non-string platform entry: {entry!r}.")
        for raw_token in entry.split(","):
            token = raw_token.strip().lower()
            if not token:
                raise ValueError(f"Empty platform token in specification {entry!r}.")
            if token == "all":
                for canonical_name in CANONICAL_PLATFORMS:
                    if canonical_name not in seen:
                        seen.add(canonical_name)
                        resolved.append(_PLATFORMS[canonical_name])
            else:
                profile = get_platform(token)
                if profile.name not in seen:
                    seen.add(profile.name)
                    resolved.append(profile)

    if not resolved:
        raise ValueError("Platform specification must not be empty.")
    return tuple(resolved)


def default_platform_for_language(language: str) -> PlatformProfile:
    """Return the default canonical PlatformProfile for a supported language name or file extension."""
    if not isinstance(language, str):
        raise ValueError(f"Unsupported language {language!r}. Expected a language or file extension string.")
    normalized = language.strip().lower()
    canonical = _LANGUAGE_DEFAULTS.get(normalized)
    if canonical is None:
        raise ValueError(f"Unsupported language or extension: {language!r}.")
    return _PLATFORMS[canonical]


def with_profile(platform: PlatformProfile, profile: str | None) -> PlatformProfile:
    """Return a PlatformProfile adjusted for a Rust build profile ('debug' | 'release' | None)."""
    if not isinstance(platform, PlatformProfile):
        raise TypeError(f"Expected a PlatformProfile instance, not {type(platform).__name__}.")
    return platform.with_profile(profile)
