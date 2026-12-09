"""Multi-language AST frontends for Polyglot Typed IR."""

from __future__ import annotations

from pathlib import Path

from first_ade.provers.polyglot.ir import AxiomFunction, Language
from first_ade.provers.polyglot.parsers.c_cpp import parse_c_cpp
from first_ade.provers.polyglot.parsers.go import parse_go
from first_ade.provers.polyglot.parsers.java import parse_java
from first_ade.provers.polyglot.parsers.python_ast import parse_python_polyglot
from first_ade.provers.polyglot.parsers.rust import parse_rust
from first_ade.provers.polyglot.parsers.typescript import parse_typescript

__all__ = [
    "EXTENSION_TO_LANGUAGE",
    "parse_c_cpp",
    "parse_go",
    "parse_java",
    "parse_polyglot_source",
    "parse_python_polyglot",
    "parse_rust",
    "parse_typescript",
]

EXTENSION_TO_LANGUAGE: dict[str, Language] = {
    ".java": Language.JAVA,
    ".ts": Language.TYPESCRIPT,
    ".js": Language.JAVASCRIPT,
    ".go": Language.GO,
    ".rs": Language.RUST,
    ".c": Language.C,
    ".h": Language.C,
    ".cpp": Language.CPP,
    ".cc": Language.CPP,
    ".hpp": Language.CPP,
    ".py": Language.PYTHON,
}


def parse_polyglot_source(
    source: str,
    *,
    language: Language | str,
    source_file: str | Path | None = None,
) -> list[AxiomFunction]:
    """Parse source text for any supported language into canonical `AxiomFunction` IR."""
    lang = language if isinstance(language, Language) else Language(language.strip().lower())
    src_str = str(source_file) if source_file is not None else None

    if lang is Language.JAVA:
        return parse_java(source, source_file=src_str)
    if lang in (Language.TYPESCRIPT, Language.JAVASCRIPT):
        return parse_typescript(source, language=lang, source_file=src_str)
    if lang is Language.GO:
        return parse_go(source, source_file=src_str)
    if lang is Language.RUST:
        return parse_rust(source, source_file=src_str)
    if lang in (Language.C, Language.CPP):
        return parse_c_cpp(source, language=lang, source_file=src_str)
    if lang is Language.PYTHON:
        return parse_python_polyglot(source, source_file=src_str)

    raise ValueError(f"Unsupported polyglot language: {lang!r}")
