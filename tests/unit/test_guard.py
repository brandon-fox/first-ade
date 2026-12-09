"""Unit tests for the un-gameable git-diff axiom guard."""

from __future__ import annotations

import subprocess
from pathlib import Path

from click.testing import CliRunner

from first_ade.cli import main
from first_ade.guard import check_guard


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout


def _init_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test User")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "commit.gpgsign", "false")
    (repo / "axioms").mkdir()
    (repo / "src").mkdir()
    (repo / "axioms" / "escrow_axioms.py").write_text("# protected\n", encoding="utf-8")
    (repo / "src" / "app.py").write_text("x = 1\n", encoding="utf-8")
    _git(repo, "add", "axioms/escrow_axioms.py", "src/app.py")
    _git(repo, "commit", "-m", "chore: initial commit")
    return repo


def test_guard_passes_when_only_src_changes(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    (repo / "src" / "app.py").write_text("x = 2\n", encoding="utf-8")

    res = check_guard(repo_root=repo, base_ref="main")
    assert res.ok is True
    assert res.violations == ()

    runner = CliRunner()
    cli_res = runner.invoke(main, ["guard", "--repo-root", str(repo), "--base", "main"])
    assert cli_res.exit_code == 0


def test_guard_blocks_untracked_modify_delete_and_rename_in_axioms(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)

    # 1. Untracked file under axioms/
    extra = repo / "axioms" / "extra.py"
    extra.write_text("# sneaky\n", encoding="utf-8")
    assert check_guard(repo_root=repo, base_ref="main").ok is False
    extra.unlink()

    # 2. Modified file under axioms/
    (repo / "axioms" / "escrow_axioms.py").write_text("# weakened\n", encoding="utf-8")
    assert check_guard(repo_root=repo, base_ref="main").ok is False
    _git(repo, "checkout", "--", "axioms/escrow_axioms.py")

    # 3. Deleted file under axioms/
    _git(repo, "rm", "axioms/escrow_axioms.py")
    assert check_guard(repo_root=repo, base_ref="main", staged=True).ok is False
    _git(repo, "reset", "HEAD", "--", "axioms/escrow_axioms.py")
    _git(repo, "checkout", "--", "axioms/escrow_axioms.py")

    # 4. Renamed file out of axioms/ (must catch old_path)
    (repo / "other").mkdir()
    _git(repo, "mv", "axioms/escrow_axioms.py", "other/moved.py")
    res_rename = check_guard(repo_root=repo, base_ref="main", staged=True)
    assert res_rename.ok is False
    assert any("axioms/escrow_axioms.py" in v for v in res_rename.violations)


def test_guard_cannot_be_bypassed_by_dummy_adr(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    (repo / "axioms" / "escrow_axioms.py").write_text("# weakened by agent\n", encoding="utf-8")
    decisions = repo / "docs" / "decisions"
    decisions.mkdir(parents=True)
    (decisions / "9999-dummy.md").write_text("# Dummy ADR\n", encoding="utf-8")

    runner = CliRunner()
    res = runner.invoke(main, ["guard", "--repo-root", str(repo), "--base", "main"])
    assert res.exit_code == 2


def test_guard_allow_axiom_edit_and_custom_protect(tmp_path: Path) -> None:
    repo = _init_repo(tmp_path)
    (repo / "axioms" / "escrow_axioms.py").write_text("# human approved update\n", encoding="utf-8")

    runner = CliRunner()
    allowed = runner.invoke(
        main,
        ["guard", "--repo-root", str(repo), "--base", "main", "--allow-axiom-edit"],
    )
    assert allowed.exit_code == 0

    (repo / "src" / "app.py").write_text("x = 9\n", encoding="utf-8")
    custom_blocked = runner.invoke(
        main,
        ["guard", "--repo-root", str(repo), "--base", "main", "--allow-axiom-edit"],
    )
    assert custom_blocked.exit_code == 0

    strict_custom = runner.invoke(
        main,
        ["guard", "--repo-root", str(repo), "--base", "main", "--protect", "src/**"],
    )
    assert strict_custom.exit_code == 2


def test_guard_non_git_directory_exits_1(tmp_path: Path) -> None:
    runner = CliRunner()
    res = runner.invoke(main, ["guard", "--repo-root", str(tmp_path)])
    assert res.exit_code == 1
