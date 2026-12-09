"""Optional fail-closed native compiler/runtime syntax & type checks (`shell=False` strictly)."""

from __future__ import annotations

import ast
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Final

from first_ade.provers.polyglot.ir import Language

__all__ = [
    "NativeCheckError",
    "run_native_check",
]

_NODE_STRIP_TS_SCRIPT: Final[str] = (
    "const fs = require('node:fs');"
    "const mod = require('node:module');"
    "const src = fs.readFileSync(process.argv[1], 'utf8');"
    "process.stdout.write(mod.stripTypeScriptTypes(src));"
)


class NativeCheckError(RuntimeError):
    """Raised when `--native-check` fails due to missing toolchain or compile/syntax errors."""


def _run_tool(
    cmd: list[str], *, cwd: Path | None = None, input_text: str | None = None
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd) if cwd is not None else None,
        input=input_text,
        shell=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30.0,
        check=False,
    )


def _format_failure(tool: str, path: Path, proc: subprocess.CompletedProcess[str]) -> str:
    detail = (proc.stderr or proc.stdout or "").strip()
    if detail:
        return f"Native check failed ({tool}) for {path.name}: {detail}"
    return f"Native check failed ({tool}) for {path.name} with exit code {proc.returncode}."


def _read_strict_utf8(path: Path) -> str:
    raw = path.read_bytes()
    if b"\x00" in raw:
        raise NativeCheckError(f"Source file contains NUL byte: {path}")
    try:
        return raw.decode("utf-8").removeprefix("\ufeff")
    except UnicodeDecodeError as exc:
        raise NativeCheckError(f"Invalid UTF-8 encoding in {path}: {exc}") from exc


def run_native_check(path: Path, language: Language | str) -> None:
    """Validate `path` with its native compiler/parser; raises `NativeCheckError` on missing tool or error."""
    if not path.exists() or not path.is_file():
        raise NativeCheckError(f"Target file not found for native check: {path}")

    lang_str = language.value if isinstance(language, Language) else language.strip().lower()
    if lang_str in ("smt2", "smtlib2"):
        return

    if lang_str == "python":
        src = _read_strict_utf8(path)
        try:
            ast.parse(src, filename=str(path))
        except SyntaxError as exc:
            raise NativeCheckError(f"Python syntax error in {path.name} (line {exc.lineno}): {exc.msg}") from exc
        return

    if lang_str == "java":
        javac = shutil.which("javac")
        if javac is None:
            raise NativeCheckError("Native compiler 'javac' not found on PATH for --native-check.")
        with tempfile.TemporaryDirectory() as tmpdir:
            proc = _run_tool([javac, "-d", tmpdir, str(path)])
            if proc.returncode != 0:
                raise NativeCheckError(_format_failure("javac", path, proc))
        return

    if lang_str == "go":
        go_bin = shutil.which("go")
        if go_bin is None:
            raise NativeCheckError("Native compiler 'go' not found on PATH for --native-check.")
        proc = _run_tool([go_bin, "build", "-o", os.devnull, path.name], cwd=path.parent)
        if proc.returncode != 0:
            raise NativeCheckError(_format_failure("go", path, proc))
        return

    if lang_str == "rust":
        rustc = shutil.which("rustc")
        if rustc is None:
            raise NativeCheckError("Native compiler 'rustc' not found on PATH for --native-check.")
        with tempfile.TemporaryDirectory() as tmpdir:
            meta_out = Path(tmpdir) / "check.rmeta"
            proc = _run_tool([rustc, "--crate-type", "lib", "--emit=metadata", "-o", str(meta_out), str(path)])
            if proc.returncode != 0:
                raise NativeCheckError(_format_failure("rustc", path, proc))
        return

    if lang_str in ("c", "cpp"):
        candidates = ("gcc", "clang", "cc") if lang_str == "c" else ("g++", "clang++", "c++")
        compiler: str | None = None
        for cand in candidates:
            compiler = shutil.which(cand)
            if compiler is not None:
                break
        if compiler is None:
            wanted = "gcc/clang" if lang_str == "c" else "g++/clang++"
            raise NativeCheckError(f"Native C/C++ compiler ({wanted}) not found on PATH for --native-check.")
        std_lang = "c" if lang_str == "c" else "c++"
        proc = _run_tool([compiler, "-fsyntax-only", "-x", std_lang, str(path)])
        if proc.returncode != 0:
            raise NativeCheckError(_format_failure(Path(compiler).name, path, proc))
        return

    if lang_str == "javascript":
        node = shutil.which("node")
        if node is None:
            raise NativeCheckError("Native runtime 'node' not found on PATH for --native-check.")
        proc = _run_tool([node, "--check", str(path)])
        if proc.returncode == 0:
            return
        src = _read_strict_utf8(path)
        proc_esm = _run_tool([node, "--input-type=module", "--check"], input_text=src)
        if proc_esm.returncode != 0:
            raise NativeCheckError(_format_failure("node --check", path, proc))
        return

    if lang_str == "typescript":
        node = shutil.which("node")
        if node is None:
            raise NativeCheckError("Native runtime 'node' not found on PATH for --native-check for TypeScript.")
        strip_proc = _run_tool([node, "--no-warnings", "-e", _NODE_STRIP_TS_SCRIPT, str(path)])
        if strip_proc.returncode != 0:
            raise NativeCheckError(_format_failure("node (stripTypeScriptTypes)", path, strip_proc))
        check_proc = _run_tool([node, "--input-type=module", "--check"], input_text=strip_proc.stdout)
        if check_proc.returncode != 0:
            raise NativeCheckError(_format_failure("node --check (stripped TS)", path, check_proc))
        return

    raise NativeCheckError(f"Unsupported language {lang_str!r} for --native-check.")
