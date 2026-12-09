"""High-level `PolyglotZ3Prover` implementing `first_ade.ports.Prover` over Polyglot Typed IR."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from first_ade.platforms import (
    PlatformProfile,
    default_platform_for_language,
    resolve_platforms,
)
from first_ade.ports import AxiomResult, VerificationOptions
from first_ade.provers.polyglot.ir import AxiomFunction, Language
from first_ade.provers.polyglot.lexer import ParseError, normalize_source
from first_ade.provers.polyglot.parsers import EXTENSION_TO_LANGUAGE, parse_polyglot_source
from first_ade.provers.polyglot.z3_engine import PolyglotZ3Engine

__all__ = ["PolyglotZ3Prover"]


def _read_source_file(path: Path) -> str:
    raw = path.read_bytes()
    if b"\x00" in raw:
        raise ParseError(f"Source file contains NUL byte: {path}")
    try:
        decoded = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ParseError(f"Invalid UTF-8 encoding in {path}: {exc}") from exc
    return normalize_source(decoded)


class PolyglotZ3Prover:
    """Prover verification backend routing multi-language sources through PolyglotZ3Engine."""

    name: str = "polyglot-z3"

    def __init__(
        self,
        options: VerificationOptions | None = None,
        *,
        platforms: Sequence[PlatformProfile] | None = None,
    ) -> None:
        self._options = options if options is not None else VerificationOptions()
        self._explicit_platforms: tuple[PlatformProfile, ...] | None
        if platforms is not None:
            self._explicit_platforms = tuple(platforms)
        elif self._options.platforms:
            self._explicit_platforms = resolve_platforms(self._options.platforms)
        else:
            self._explicit_platforms = None

        self._engine = PolyglotZ3Engine(
            timeout=self._options.timeout,
            rlimit=self._options.rlimit,
            prover_name=self.name,
        )

    def _platforms_for_axiom(self, fn: AxiomFunction) -> tuple[PlatformProfile, ...]:
        if self._explicit_platforms is not None:
            return self._explicit_platforms
        if fn.declared_platforms:
            return resolve_platforms(fn.declared_platforms)
        return (default_platform_for_language(fn.canonical_language.value),)

    def verify_source(
        self,
        source: str,
        *,
        language: Language | str,
        source_file: str | None = None,
    ) -> list[AxiomResult]:
        """Parse and verify polyglot source text directly."""
        axioms = parse_polyglot_source(source, language=language, source_file=source_file)
        results: list[AxiomResult] = []
        for fn in axioms:
            target_platforms = self._platforms_for_axiom(fn)
            results.extend(
                self._engine.verify_matrix(
                    fn,
                    target_platforms,
                    profile=self._options.profile,
                    timeout=self._options.timeout,
                    rlimit=self._options.rlimit,
                    source_file=source_file,
                )
            )
        return results

    def verify_file(self, file_path: Path) -> list[AxiomResult]:
        """Verify a single polyglot source file."""
        if not file_path.exists():
            raise FileNotFoundError(f"Target path does not exist: {file_path}")
        if not file_path.is_file():
            raise ValueError(f"Expected a source file, got: {file_path}")
        lang = EXTENSION_TO_LANGUAGE.get(file_path.suffix.lower())
        if lang is None:
            raise ValueError(f"Unsupported polyglot file extension {file_path.suffix!r} for {file_path}")
        src = _read_source_file(file_path)
        return self.verify_source(src, language=lang, source_file=str(file_path))

    def verify(self, target: Path) -> list[AxiomResult]:
        """Verify a single polyglot source file (or directory of polyglot files)."""
        if not target.exists():
            raise FileNotFoundError(f"Target path does not exist: {target}")
        if target.is_file():
            return self.verify_file(target)
        if target.is_dir():
            results: list[AxiomResult] = []
            for p in sorted(target.rglob("*")):
                if p.is_file() and p.suffix.lower() in EXTENSION_TO_LANGUAGE:
                    results.extend(self.verify_file(p))
            return results
        raise ValueError(f"Unsupported target path: {target}")
