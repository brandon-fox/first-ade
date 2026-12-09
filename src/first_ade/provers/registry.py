"""Multi-language and mixed-directory ProverRegistry for `first-ade verify`."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Final

from first_ade.platforms import PlatformProfile, resolve_platforms
from first_ade.ports import AxiomResult, VerificationOptions
from first_ade.provers.crosshair_prover import CrossHairProver
from first_ade.provers.polyglot.ir import Language
from first_ade.provers.polyglot.native_check import run_native_check
from first_ade.provers.polyglot.parsers import EXTENSION_TO_LANGUAGE
from first_ade.provers.polyglot.prover import PolyglotZ3Prover
from first_ade.provers.smt2_prover import SmtLib2Prover

__all__ = [
    "SUPPORTED_EXTENSIONS",
    "ProverRegistry",
]

SUPPORTED_EXTENSIONS: Final[frozenset[str]] = frozenset(EXTENSION_TO_LANGUAGE.keys()) | frozenset({".smt2"})

_IGNORED_DIRS: Final[frozenset[str]] = frozenset(
    {
        "__pycache__",
        "node_modules",
        "target",
        ".venv",
        ".git",
    }
)


def _check_python_encoding_clean(file_path: Path) -> None:
    raw = file_path.read_bytes()
    if b"\x00" in raw:
        raise ValueError(f"Python file contains NUL byte: {file_path}")
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Invalid UTF-8 encoding in {file_path}: {exc}") from exc


def _discover_supported_files(root: Path) -> list[Path]:
    """Deterministically discover supported source files while avoiding build dirs and symlink cycles."""
    discovered: list[Path] = []
    visited_dirs: set[tuple[int, int]] = set()

    try:
        root_stat = root.stat()
    except OSError as exc:
        raise ValueError(f"Unable to stat target directory {root}: {exc}") from exc
    visited_dirs.add((root_stat.st_dev, root_stat.st_ino))

    def _walk(cur_dir: Path) -> None:
        try:
            entries = sorted(cur_dir.iterdir(), key=lambda p: p.name)
        except OSError as exc:
            raise ValueError(f"Unable to read directory {cur_dir}: {exc}") from exc

        for entry in entries:
            if entry.is_dir():
                if entry.name in _IGNORED_DIRS:
                    continue
                try:
                    st = entry.stat()
                except OSError:
                    continue
                key = (st.st_dev, st.st_ino)
                if key in visited_dirs:
                    continue
                visited_dirs.add(key)
                _walk(entry)
                continue

            if not entry.is_file():
                continue

            suffix = entry.suffix.lower()
            if suffix not in SUPPORTED_EXTENSIONS:
                continue
            if suffix == ".py" and entry.name.startswith("_"):
                continue
            discovered.append(entry)

    _walk(root)
    return sorted(discovered, key=lambda p: p.relative_to(root).as_posix())


class ProverRegistry:
    """Fail-closed router dispatching single files or mixed-language trees across all provers."""

    name: str = "first-ade-registry"

    def __init__(self, options: VerificationOptions | None = None) -> None:
        self.options = options if options is not None else VerificationOptions()
        self._resolved_platforms: tuple[PlatformProfile, ...] | None = (
            resolve_platforms(self.options.platforms) if self.options.platforms else None
        )
        per_path = min(3.0, self.options.timeout)
        self._crosshair = CrossHairProver(
            per_condition_timeout=self.options.timeout,
            per_path_timeout=per_path,
        )
        self._polyglot = PolyglotZ3Prover(
            self.options,
            platforms=self._resolved_platforms,
        )
        smt_platform = self._resolved_platforms[0].name if self._resolved_platforms else None
        self._smt2 = SmtLib2Prover(
            timeout=self.options.timeout,
            rlimit=self.options.rlimit,
            platform=smt_platform,
        )

    def _verify_single_file(self, file_path: Path) -> list[AxiomResult]:
        if not os.access(file_path, os.R_OK):
            raise PermissionError(f"Source file is not readable: {file_path}")
        suffix = file_path.suffix.lower()
        if suffix not in SUPPORTED_EXTENSIONS:
            raise ValueError(
                f"Unsupported file extension {file_path.suffix or file_path.name!r} for target: {file_path}"
            )

        if suffix == ".smt2":
            if self._resolved_platforms and len(self._resolved_platforms) > 1:
                all_smt_results: list[AxiomResult] = []
                for plat in self._resolved_platforms:
                    prover = SmtLib2Prover(
                        timeout=self.options.timeout,
                        rlimit=self.options.rlimit,
                        platform=plat.name,
                    )
                    for row in prover.verify(file_path):
                        all_smt_results.append(
                            AxiomResult(
                                axiom_id=f"{row.axiom_id}@{plat.name}",
                                prover=row.prover,
                                status=row.status,
                                message=row.message,
                                counterexample=row.counterexample,
                                elapsed_ms=row.elapsed_ms,
                                language=row.language,
                                platform=plat.name,
                                source_file=row.source_file,
                            )
                        )
                return all_smt_results
            return self._smt2.verify(file_path)

        lang = EXTENSION_TO_LANGUAGE[suffix]
        if lang is Language.PYTHON:
            _check_python_encoding_clean(file_path)

        if self.options.native_check:
            run_native_check(file_path, lang)

        if lang is Language.PYTHON and self._resolved_platforms is None:
            return self._crosshair.verify(file_path)

        return self._polyglot.verify_file(file_path)

    def verify(self, target: Path) -> list[AxiomResult]:
        """Verify a single supported file or recursively verify a mixed-language directory."""
        if not target.exists():
            raise FileNotFoundError(f"Target path does not exist: {target}")

        if target.is_file():
            return self._verify_single_file(target)

        if target.is_dir():
            results: list[AxiomResult] = []
            for file_path in _discover_supported_files(target):
                results.extend(self._verify_single_file(file_path))
            return results

        raise ValueError(f"Unsupported target path: {target}")
