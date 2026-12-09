"""Shared opaque-box CLI harness and strict schema assertions for First-ADE E2E tests.

Strictly opaque-box: imports ONLY ``first_ade.cli:main`` and invokes the public CLI
surface via ``click.testing.CliRunner`` or ``subprocess.run(..., shell=False)``.
"""

from __future__ import annotations

import contextlib
import json
import math
import os
import shutil
import subprocess
import sys
import textwrap
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from click.testing import CliRunner

from first_ade.cli import main

REPO_ROOT: Path = Path(__file__).resolve().parent.parent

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

V01_REQUIRED_KEYS: frozenset[str] = frozenset(
    {"axiom_id", "prover", "status", "message", "counterexample", "elapsed_ms"}
)
ADDITIVE_OPTIONAL_KEYS: frozenset[str] = frozenset({"language", "platform", "source_file"})
VALID_STATUSES: frozenset[str] = frozenset({"proved", "refuted", "unknown", "vacuous"})


@dataclass(frozen=True)
class CliResult:
    """Opaque-box CLI execution outcome with strictly separated stdout/stderr."""

    exit_code: int
    stdout: str
    stderr: str
    exception: BaseException | None = None

    @property
    def combined_output(self) -> str:
        """Concatenated stdout + stderr for diagnostic messages."""
        return self.stdout + self.stderr


def run_cli(
    args: Sequence[str],
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> CliResult:
    """Invoke ``first_ade.cli:main`` via Click 8.4+ ``CliRunner`` with separated streams."""
    runner = CliRunner()
    ctx = contextlib.chdir(cwd) if cwd is not None else contextlib.nullcontext()
    with ctx:
        res = runner.invoke(
            main,
            list(args),
            env=dict(env) if env is not None else None,
            catch_exceptions=True,
        )
    return CliResult(
        exit_code=res.exit_code,
        stdout=res.stdout,
        stderr=res.stderr,
        exception=res.exception,
    )


def run_cli_subprocess(
    args: Sequence[str],
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    python_args: Sequence[str] = (),
    timeout: float = 30.0,
) -> CliResult:
    """Invoke ``python [*python_args] -m first_ade.cli [*args]`` in a real subprocess."""
    proc_env = {**os.environ, **env} if env is not None else None
    proc = subprocess.run(
        [sys.executable, *python_args, "-m", "first_ade.cli", *args],
        cwd=cwd,
        env=proc_env,
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )
    return CliResult(
        exit_code=proc.returncode,
        stdout=proc.stdout,
        stderr=proc.stderr,
        exception=None,
    )


def parse_json_output(res: CliResult, *, require_clean_stderr: bool = True) -> dict[str, Any]:
    """Decode strict JSON from ``stdout`` and verify stderr cleanliness when requested."""
    if require_clean_stderr:
        assert res.stderr == "", (
            f"Expected empty stderr for JSON output, got exit={res.exit_code}, stderr={res.stderr!r}"
        )
    assert res.stdout.strip() != "", (
        f"Expected JSON on stdout, got empty stdout (exit={res.exit_code}, stderr={res.stderr!r})"
    )
    payload = json.loads(res.stdout)
    assert isinstance(payload, dict), f"Expected JSON object on stdout, got {type(payload).__name__}"
    return payload


def assert_not_extension_rejection(res: CliResult, *, context: str = "") -> None:
    """Assert exit-1 stderr is a genuine parse/input error, not a .py-only or unsupported-extension rejection."""
    prefix = f"{context}: " if context else ""
    assert res.stderr.strip() != "", f"{prefix}Expected non-empty stderr on exit 1"
    stderr_l = res.stderr.lower()
    assert "expected a .py file" not in stderr_l, f"{prefix}Unexpected .py-only rejection: {res.stderr!r}"
    assert "unsupported file" not in stderr_l, f"{prefix}Unexpected unsupported-file rejection: {res.stderr!r}"
    assert "unsupported extension" not in stderr_l, (
        f"{prefix}Unexpected unsupported-extension rejection: {res.stderr!r}"
    )
    assert "Traceback (most recent call last)" not in res.stderr, (
        f"{prefix}Uncaught traceback leaked to stderr: {res.stderr!r}"
    )


def write_source(
    tmp_path: Path,
    rel_path: str,
    content: str,
    *,
    dedent: bool = True,
) -> Path:
    """Write a UTF-8 source file preserving exact line endings (including CRLF)."""
    target = tmp_path / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    text = textwrap.dedent(content) if dedent else content
    if dedent and text.startswith("\n"):
        text = text[1:]
    with target.open("w", encoding="utf-8", newline="") as fh:
        fh.write(text)
    return target


def write_bytes(tmp_path: Path, rel_path: str, data: bytes) -> Path:
    """Write raw bytes for BOM, null-byte, invalid UTF-8, and 0-byte edge tests."""
    target = tmp_path / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return target


def assert_v01_json_schema(
    payload: dict[str, Any],
    *,
    exact_v01_keys: bool = False,
    expect_ok: bool | None = None,
    expected_count: int | None = None,
) -> list[dict[str, Any]]:
    """Validate top-level and per-row JSON output against the First-ADE v0.1 + additive schema."""
    assert set(payload.keys()) == {"ok", "results"}, f"Unexpected top-level JSON keys: {set(payload.keys())!r}"
    assert isinstance(payload["ok"], bool), f"'ok' must be bool, got {type(payload['ok']).__name__}"
    results = payload["results"]
    assert isinstance(results, list), f"'results' must be list, got {type(results).__name__}"

    expected_computed_ok = bool(results) and all(isinstance(r, dict) and r.get("status") == "proved" for r in results)
    assert payload["ok"] is expected_computed_ok, (
        f"Fail-closed invariant broken: payload['ok']={payload['ok']!r}, statuses={[r.get('status') for r in results]}"
    )

    if expect_ok is not None:
        assert payload["ok"] is expect_ok, f"Expected ok={expect_ok!r}, got {payload['ok']!r} ({results!r})"
    if expected_count is not None:
        assert len(results) == expected_count, f"Expected {expected_count} results, got {len(results)}: {results!r}"

    allowed_keys = V01_REQUIRED_KEYS | ADDITIVE_OPTIONAL_KEYS
    seen_ids: set[str] = set()
    for row in results:
        assert isinstance(row, dict), f"Result entry must be dict, got {type(row).__name__}"
        row_keys = set(row.keys())
        if exact_v01_keys:
            assert row_keys == V01_REQUIRED_KEYS, (
                f"Expected exact v0.1 6-key row, got keys={sorted(row_keys)!r} in {row!r}"
            )
        else:
            assert V01_REQUIRED_KEYS.issubset(row_keys), f"Missing required keys in {row!r}"
            assert row_keys.issubset(allowed_keys), f"Unexpected extra keys {row_keys - allowed_keys!r} in {row!r}"

        for opt_key in ADDITIVE_OPTIONAL_KEYS:
            if opt_key in row:
                assert isinstance(row[opt_key], str) and len(row[opt_key].strip()) > 0, (
                    f"Additive key {opt_key!r} must be a non-empty str when present, got {row[opt_key]!r}"
                )

        assert isinstance(row["axiom_id"], str) and len(row["axiom_id"].strip()) > 0
        assert row["axiom_id"] not in seen_ids, f"Duplicate axiom_id {row['axiom_id']!r} in results: {results!r}"
        seen_ids.add(row["axiom_id"])
        assert isinstance(row["prover"], str) and len(row["prover"].strip()) > 0
        assert row["status"] in VALID_STATUSES, f"Invalid status {row['status']!r} in {row!r}"
        assert isinstance(row["message"], str)
        assert row["counterexample"] is None or isinstance(row["counterexample"], str)

        elapsed = row["elapsed_ms"]
        assert isinstance(elapsed, (int, float)) and not isinstance(elapsed, bool), (
            f"elapsed_ms must be numeric, got {elapsed!r}"
        )
        assert math.isfinite(elapsed) and elapsed >= 0.0, f"elapsed_ms must be finite >= 0, got {elapsed!r}"

        if row["status"] == "proved":
            assert row["counterexample"] is None, f"PROVED row must have counterexample=None: {row!r}"
        elif row["status"] == "refuted":
            assert isinstance(row["counterexample"], str) and bool(row["counterexample"].strip()), (
                f"REFUTED row must carry a non-empty concrete counterexample: {row!r}"
            )

    assert len(seen_ids) == len(results), f"Duplicate axiom_id entries detected in results: {results!r}"
    return results


def find_result_by_suffix(payload: dict[str, Any], suffix: str) -> dict[str, Any]:
    """Locate a unique result row by exact ``axiom_id`` or ``.<suffix>`` (Java class-qualified safe)."""
    results: list[dict[str, Any]] = payload["results"]
    matches = [row for row in results if row["axiom_id"] == suffix or row["axiom_id"].endswith(f".{suffix}")]
    assert len(matches) == 1, (
        f"Expected exactly 1 result matching {suffix!r}, found {len(matches)} in {[r['axiom_id'] for r in results]!r}"
    )
    return matches[0]


def assert_result_statuses(
    payload: dict[str, Any],
    expected: Mapping[str, str],
    *,
    exact_ids: bool = False,
    require_counterexample_on_refuted: bool = True,
) -> dict[str, dict[str, Any]]:
    """Validate unique axiom IDs, expected verdicts, and counterexample invariants."""
    results: list[dict[str, Any]] = payload["results"]
    by_id: dict[str, dict[str, Any]] = {}
    for row in results:
        aid = row["axiom_id"]
        assert aid not in by_id, f"Duplicate axiom_id {aid!r} in results: {results!r}"
        by_id[aid] = row

    if exact_ids:
        assert set(by_id.keys()) == set(expected.keys()), (
            f"Expected exact axiom IDs {sorted(expected.keys())!r}, got {sorted(by_id.keys())!r}"
        )

    matched: dict[str, dict[str, Any]] = {}
    for key, expected_status in expected.items():
        if exact_ids:
            row = by_id[key]
        else:
            row = find_result_by_suffix(payload, key)
        assert row["status"] == expected_status, (
            f"Axiom {key!r}: expected status {expected_status!r}, got {row['status']!r} (row={row!r})"
        )
        if expected_status == "proved":
            assert row["counterexample"] is None, f"PROVED axiom {key!r} must have counterexample=None"
        if require_counterexample_on_refuted and expected_status == "refuted":
            assert isinstance(row["counterexample"], str) and bool(row["counterexample"].strip()), (
                f"REFUTED axiom {key!r} must include a non-empty counterexample: {row!r}"
            )
        matched[key] = row

    return matched


def assert_platform_matrix(
    payload: dict[str, Any],
    axiom_name: str,
    expected_by_platform: Mapping[str, str],
    *,
    expected_language: str | None = None,
    check_order: bool = True,
) -> dict[str, dict[str, Any]]:
    """Validate a multi-platform matrix (``<name>@<platform>``) in JSON output."""
    results: list[dict[str, Any]] = payload["results"]
    matched_rows: list[dict[str, Any]] = []
    for row in results:
        aid = row["axiom_id"]
        base, sep, _plat_suffix = aid.rpartition("@")
        if sep and (base == axiom_name or base.endswith(f".{axiom_name}")):
            matched_rows.append(row)

    assert len(matched_rows) == len(expected_by_platform), (
        f"Expected {len(expected_by_platform)} matrix rows for {axiom_name!r}, "
        f"got {len(matched_rows)}: {[r['axiom_id'] for r in matched_rows]!r}"
    )

    observed_platforms = [row.get("platform") for row in matched_rows]
    if check_order:
        assert observed_platforms == list(expected_by_platform.keys()), (
            f"Expected platform order {list(expected_by_platform.keys())!r}, got {observed_platforms!r}"
        )
    else:
        assert set(observed_platforms) == set(expected_by_platform.keys()), (
            f"Expected platforms {set(expected_by_platform.keys())!r}, got {set(observed_platforms)!r}"
        )

    by_platform: dict[str, dict[str, Any]] = {}
    for row in matched_rows:
        plat = row["platform"]
        assert isinstance(plat, str) and plat in expected_by_platform
        assert plat not in by_platform, f"Duplicate platform {plat!r} for {axiom_name!r}"
        aid = row["axiom_id"]
        assert aid == f"{axiom_name}@{plat}" or aid.endswith(f".{axiom_name}@{plat}"), (
            f"Malformed matrix axiom_id {aid!r} for axiom={axiom_name!r}, platform={plat!r}"
        )
        assert isinstance(row.get("source_file"), str) and bool(row["source_file"].strip()), (
            f"Matrix row missing non-empty source_file: {row!r}"
        )
        if expected_language is not None:
            assert row.get("language") == expected_language, (
                f"Expected language={expected_language!r} for {aid!r}, got {row.get('language')!r}"
            )

        expected_status = expected_by_platform[plat]
        assert row["status"] == expected_status, (
            f"Matrix {aid!r}: expected {expected_status!r}, got {row['status']!r} (row={row!r})"
        )
        if expected_status == "proved":
            assert row["counterexample"] is None
        elif expected_status == "refuted":
            assert isinstance(row["counterexample"], str) and bool(row["counterexample"].strip()), (
                f"Matrix {aid!r} REFUTED without counterexample: {row!r}"
            )
        by_platform[plat] = row

    return by_platform


def has_compiler(name: str) -> bool:
    """Return True iff the requested external tool/compiler is available on PATH."""
    return shutil.which(name) is not None


def has_c_compiler() -> bool:
    """Return True iff either gcc or clang is available on PATH."""
    return has_compiler("gcc") or has_compiler("clang")


@pytest.fixture
def cli_fn() -> Callable[..., CliResult]:
    """Non-shadowing fixture returning the opaque-box Click CLI runner."""
    return run_cli


@pytest.fixture
def cli_subprocess_fn() -> Callable[..., CliResult]:
    """Non-shadowing fixture returning the opaque-box subprocess CLI runner."""
    return run_cli_subprocess
