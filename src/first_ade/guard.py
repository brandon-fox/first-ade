"""Un-gameable git-diff guard protecting human-owned axiom modules."""

from __future__ import annotations

import fnmatch
import posixpath
import subprocess
from dataclasses import dataclass
from pathlib import Path

DEFAULT_PROTECTED_GLOBS: tuple[str, ...] = ("axioms/**",)


@dataclass(frozen=True)
class GuardResult:
    """Result of checking git changes against protected axiom paths."""

    ok: bool
    violations: tuple[str, ...] = ()


def normalize_repo_path(raw: str, repo_root: Path | None = None) -> str:
    """Normalize a repository-relative path to POSIX form without traversal bypasses."""
    cleaned = raw.strip().replace("\\", "/")
    if repo_root is not None:
        candidate = Path(cleaned)
        if candidate.is_absolute():
            try:
                cleaned = candidate.resolve().relative_to(repo_root.resolve()).as_posix()
            except ValueError:
                pass
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    normalized = posixpath.normpath(cleaned)
    return "" if normalized == "." else normalized


def matches_glob(path: str, globs: tuple[str, ...]) -> bool:
    """Match a normalized POSIX path against glob patterns, treating dir/** as recursive."""
    norm = normalize_repo_path(path)
    if not norm:
        return False
    for pattern in globs:
        pat = normalize_repo_path(pattern)
        if pat.endswith("/**"):
            prefix = pat[:-3]
            if norm == prefix or norm.startswith(prefix + "/"):
                return True
        if fnmatch.fnmatch(norm, pat):
            return True
    return False


def _run_git(repo_root: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo_root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def _get_changed_paths(repo_root: Path, base_ref: str, staged: bool) -> list[str]:
    if not (repo_root / ".git").exists():
        check_git = _run_git(repo_root, ["rev-parse", "--is-inside-work-tree"])
        if check_git.returncode != 0:
            raise RuntimeError(f"Not a git repository: {repo_root}")

    if staged:
        proc = _run_git(repo_root, ["diff", "--cached", "--name-status", "-M"])
        if proc.returncode != 0:
            raise RuntimeError(f"git diff --cached failed: {proc.stderr.strip()}")
        include_untracked = False
    else:
        proc = _run_git(repo_root, ["diff", "--name-status", "-M", base_ref])
        if proc.returncode != 0:
            raise RuntimeError(f"git diff against '{base_ref}' failed: {proc.stderr.strip()}")
        include_untracked = True

    paths: list[str] = []
    seen: set[str] = set()

    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        parts = line.split("\t")
        status = parts[0]
        candidates: tuple[str, ...]
        if (status.startswith("R") or status.startswith("C")) and len(parts) >= 3:
            candidates = (parts[1], parts[2])
        elif len(parts) >= 2:
            candidates = (parts[1],)
        else:
            candidates = ()
        for raw_path in candidates:
            norm = normalize_repo_path(raw_path, repo_root)
            if norm and norm not in seen:
                seen.add(norm)
                paths.append(norm)

    if include_untracked:
        untracked = _run_git(repo_root, ["ls-files", "--others", "--exclude-standard"])
        if untracked.returncode != 0:
            raise RuntimeError(f"git ls-files failed: {untracked.stderr.strip()}")
        for raw_path in untracked.stdout.splitlines():
            norm = normalize_repo_path(raw_path, repo_root)
            if norm and norm not in seen:
                seen.add(norm)
                paths.append(norm)

    return paths


def check_guard(
    repo_root: Path,
    base_ref: str = "HEAD",
    staged: bool = False,
    protected_globs: tuple[str, ...] = DEFAULT_PROTECTED_GLOBS,
    allow_axiom_edit: bool = False,
) -> GuardResult:
    """Check whether any protected axiom path was modified without explicit human authorization."""
    if allow_axiom_edit:
        return GuardResult(ok=True, violations=())

    changed = _get_changed_paths(repo_root=repo_root, base_ref=base_ref, staged=staged)
    violations = tuple(
        f"Protected path modified without human authorization: {path}"
        for path in changed
        if matches_glob(path, protected_globs)
    )
    return GuardResult(ok=len(violations) == 0, violations=violations)
