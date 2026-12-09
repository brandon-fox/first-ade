"""Tier 2 — F10: Registry, Filesystem & CLI Edge Cases (6 tests)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from e2e_tests.conftest import (
    assert_not_extension_rejection,
    assert_result_statuses,
    assert_v01_json_schema,
    parse_json_output,
    run_cli,
    write_bytes,
    write_source,
)


def test_t2_f10_unsupported_extensions_exit_1(tmp_path: Path) -> None:
    unsupported = [
        ("doc.md", b"# Heading\n"),
        ("cfg.yaml", b"key: value\n"),
        ("data.json", b'{"a": 1}\n'),
        ("notes.txt", b"hello\n"),
        ("pom.xml", b"<project/>\n"),
        ("pyproject.toml", b"[project]\nname = 'x'\n"),
        ("table.csv", b"a,b\n1,2\n"),
        ("Main.class", b"\xca\xfe\xba\xbe"),
        ("app.jar", b"PK\x03\x04"),
    ]
    for name, data in unsupported:
        path = write_bytes(tmp_path, name, data)
        res = run_cli(["verify", str(path), "--format", "json"])
        assert res.exit_code == 1, f"{name}: expected exit 1, got {res.exit_code} ({res.combined_output})"
        assert res.stderr.strip() != ""


def test_t2_f10_missing_path_and_broken_symlink_exit_1(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.c"
    dangling = tmp_path / "dangling.c"
    dangling.symlink_to(tmp_path / "missing_target.c")

    for target in (missing, dangling):
        res = run_cli(["verify", str(target), "--format", "json"])
        assert res.exit_code == 1, f"{target.name}: {res.combined_output}"
        assert res.stderr.strip() != ""


def test_t2_f10_invalid_utf8_and_null_byte_files_exit_1(tmp_path: Path) -> None:
    bad_utf8 = write_bytes(tmp_path, "bad_utf8.c", b"\xff\xfe\x00\x01")
    null_byte = write_bytes(tmp_path, "null_byte.py", b"def f(x: int) -> int:\x00 return x\n")

    for target in (bad_utf8, null_byte):
        res = run_cli(["verify", str(target), "--format", "json"])
        assert res.exit_code == 1, f"{target.name}: {res.combined_output}"
        assert_not_extension_rejection(res, context=target.name)


def test_t2_f10_utf8_bom_and_crlf_line_endings_prove_cleanly(tmp_path: Path) -> None:
    bom = b"\xef\xbb\xbf"
    py_text = (
        "import icontract\r\n"
        "@icontract.require(lambda x: x >= 0)\r\n"
        "@icontract.ensure(lambda x, result: result == x + 1)\r\n"
        "def bom_py(x: int) -> int:\r\n"
        "    return x + 1\r\n"
    )
    java_text = (
        "public class BomJava {\r\n"
        "    // @axiom\r\n"
        "    // @requires x >= 0 && x <= 100\r\n"
        "    // @ensures result == x + 1\r\n"
        "    public static int bomJava(int x) {\r\n"
        "        return x + 1;\r\n"
        "    }\r\n"
        "}\r\n"
    )
    c_text = (
        "#include <stdint.h>\r\n"
        "// @axiom\r\n"
        "// @requires x >= 0 && x <= 100\r\n"
        "// @ensures result == x + 1\r\n"
        "int32_t bom_c(int32_t x) {\r\n"
        "    return x + 1;\r\n"
        "}\r\n"
    )
    cases: list[tuple[Path, str, bool, bool]] = [
        (write_bytes(tmp_path, "bom.py", bom + py_text.encode("utf-8")), "bom_py", True, True),
        (write_bytes(tmp_path, "BomJava.java", bom + java_text.encode("utf-8")), "bomJava", False, False),
        (write_bytes(tmp_path, "bom.c", bom + c_text.encode("utf-8")), "bom_c", True, False),
    ]
    for target, expected_id, exact_ids, exact_v01 in cases:
        res = run_cli(["verify", str(target), "--format", "json"])
        assert res.exit_code == 0, f"{target.name}: {res.combined_output}"
        payload = parse_json_output(res)
        assert_v01_json_schema(payload, exact_v01_keys=exact_v01, expect_ok=True, expected_count=1)
        assert_result_statuses(payload, {expected_id: "proved"}, exact_ids=exact_ids)


def test_t2_f10_symlink_directory_cycle_safe_and_duplicate_basenames_distinct(tmp_path: Path) -> None:
    root = tmp_path / "root"
    write_source(
        root,
        "a/calc.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 1
        int32_t ax_a(int32_t x) { return x + 1; }
        """,
    )
    write_source(
        root,
        "b/calc.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x + 2
        int32_t ax_b(int32_t x) { return x + 2; }
        """,
    )
    (root / "a" / "loop_link").symlink_to(root)

    res = run_cli(["verify", str(root), "--format", "json"])
    assert res.exit_code == 0, res.combined_output
    payload = parse_json_output(res)
    assert_v01_json_schema(payload, expect_ok=True, expected_count=2)
    assert_result_statuses(payload, {"ax_a": "proved", "ax_b": "proved"}, exact_ids=True)


def test_t2_f10_unreadable_file_exits_1_and_unicode_spaces_path_proves(tmp_path: Path) -> None:
    unicode_file = write_source(
        tmp_path,
        "dir with spaces/café_α.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 100
        // @ensures result == x + 1
        int32_t inc_uni(int32_t x) { return x + 1; }
        """,
    )
    res_uni = run_cli(["verify", str(unicode_file), "--format", "json"])
    assert res_uni.exit_code == 0, res_uni.combined_output
    p_uni = parse_json_output(res_uni)
    assert_v01_json_schema(p_uni, expect_ok=True, expected_count=1)
    assert_result_statuses(p_uni, {"inc_uni": "proved"}, exact_ids=True)

    if os.geteuid() == 0:
        pytest.skip("root ignores chmod 000")

    secret = write_source(
        tmp_path,
        "secret.c",
        """
        #include <stdint.h>
        // @axiom
        // @requires x >= 0 && x <= 10
        // @ensures result == x
        int32_t secret_fn(int32_t x) { return x; }
        """,
    )
    secret.chmod(0o000)
    try:
        res_sec = run_cli(["verify", str(secret), "--format", "json"])
        assert res_sec.exit_code == 1, res_sec.combined_output
        assert res_sec.stderr.strip() != ""
    finally:
        secret.chmod(0o600)
