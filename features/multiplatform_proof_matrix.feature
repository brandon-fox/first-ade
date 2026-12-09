Feature: Multi-platform proof matrix across 10 canonical ABI and OS runtime targets
  As a cross-platform engineer shipping systems code to Linux, macOS, Windows, WebAssembly, Embedded ARM, s390x, MIPS, JVM, and Node.js
  I want formal Z3 proofs parameterized by exact data model, endianness, char signedness, time_t width, pointer size, filesystem, and string units
  So that portability assumptions proved on x86_64 never ship silent failures on Windows, WASM32, ARM32, or big-endian mainframes

  Scenario Outline: Every canonical platform profile produces exact ABI, endian, width, and OS verdicts
    Given a multiplatform divergence case "<case_id>" in language "<ext>"
    When ProverRegistry verifies that multiplatform case for "<platform>"
    Then the multiplatform verdict is "<expected_status>"

    Examples:
      | case_id                | ext | platform       | expected_status |
      | c_long_lp64_add        | .c  | linux-x86_64   | proved          |
      | c_long_lp64_add        | .c  | linux-arm64    | proved          |
      | c_long_lp64_add        | .c  | macos-arm64    | proved          |
      | c_long_lp64_add        | .c  | windows-x86_64 | refuted         |
      | c_long_lp64_add        | .c  | wasm32         | refuted         |
      | c_long_lp64_add        | .c  | embedded-arm32 | refuted         |
      | c_long_lp64_add        | .c  | s390x          | proved          |
      | c_long_lp64_add        | .c  | s390x-be       | proved          |
      | c_long_lp64_add        | .c  | mips-be        | refuted         |
      | c_char_nonneg          | .c  | linux-x86_64   | refuted         |
      | c_char_nonneg          | .c  | linux-arm64    | proved          |
      | c_char_nonneg          | .c  | macos-arm64    | refuted         |
      | c_char_nonneg          | .c  | windows-x86_64 | refuted         |
      | c_char_nonneg          | .c  | wasm32         | refuted         |
      | c_char_nonneg          | .c  | embedded-arm32 | proved          |
      | c_char_nonneg          | .c  | s390x          | proved          |
      | c_char_nonneg          | .c  | mips-be        | refuted         |
      | c_y2038_time_t         | .c  | linux-x86_64   | proved          |
      | c_y2038_time_t         | .c  | linux-arm64    | proved          |
      | c_y2038_time_t         | .c  | windows-x86_64 | proved          |
      | c_y2038_time_t         | .c  | wasm32         | proved          |
      | c_y2038_time_t         | .c  | embedded-arm32 | refuted         |
      | c_y2038_time_t         | .c  | mips-be        | refuted         |
      | c_sizeof_ptr_4         | .c  | wasm32         | proved          |
      | c_sizeof_ptr_4         | .c  | embedded-arm32 | proved          |
      | c_sizeof_ptr_4         | .c  | mips-be        | proved          |
      | c_sizeof_ptr_4         | .c  | linux-x86_64   | refuted         |
      | c_sizeof_ptr_4         | .c  | windows-x86_64 | refuted         |
      | c_sizeof_wchar_2       | .c  | windows-x86_64 | proved          |
      | c_sizeof_wchar_2       | .c  | linux-x86_64   | refuted         |
      | rust_endian_ne         | .rs | linux-x86_64   | proved          |
      | rust_endian_ne         | .rs | wasm32         | proved          |
      | rust_endian_ne         | .rs | s390x          | refuted         |
      | rust_endian_ne         | .rs | mips-be        | refuted         |
      | rust_endian_be_port    | .rs | linux-x86_64   | proved          |
      | rust_endian_be_port    | .rs | s390x          | proved          |
      | rust_endian_be_port    | .rs | mips-be        | proved          |
      | rust_usize_4gb         | .rs | linux-x86_64   | proved          |
      | rust_usize_4gb         | .rs | windows-x86_64 | proved          |
      | rust_usize_4gb         | .rs | wasm32         | refuted         |
      | rust_usize_4gb         | .rs | embedded-arm32 | refuted         |
      | rust_usize_4gb         | .rs | mips-be        | refuted         |
      | go_int_quota           | .go | linux-x86_64   | proved          |
      | go_int_quota           | .go | windows-x86_64 | proved          |
      | go_int_quota           | .go | s390x          | proved          |
      | go_int_quota           | .go | wasm32         | refuted         |
      | go_int_quota           | .go | embedded-arm32 | refuted         |
      | go_int_quota           | .go | mips-be        | refuted         |

  Scenario Outline: OS path separator, line endings, reserved device names, and UTF string units diverge faithfully
    Given a multiplatform divergence case "<case_id>" in language "<ext>"
    When ProverRegistry verifies that multiplatform case for "<platform>"
    Then the multiplatform verdict is "<expected_status>"

    Examples:
      | case_id                  | ext | platform       | expected_status |
      | py_os_sep_posix_only     | .py | linux-x86_64   | proved          |
      | py_os_sep_posix_only     | .py | macos-arm64    | proved          |
      | py_os_sep_posix_only     | .py | windows-x86_64 | refuted         |
      | py_os_sep_portable       | .py | linux-x86_64   | proved          |
      | py_os_sep_portable       | .py | windows-x86_64 | proved          |
      | py_os_linesep_lf_only    | .py | linux-x86_64   | proved          |
      | py_os_linesep_lf_only    | .py | windows-x86_64 | refuted         |
      | py_os_linesep_portable   | .py | linux-x86_64   | proved          |
      | py_os_linesep_portable   | .py | windows-x86_64 | proved          |
      | reserved_name_con_safe   | .py | linux-x86_64   | proved          |
      | reserved_name_con_safe   | .py | windows-x86_64 | refuted         |
      | reserved_name_lower_nul  | .py | linux-x86_64   | proved          |
      | reserved_name_lower_nul  | .py | windows-x86_64 | refuted         |
      | reserved_name_normal     | .py | windows-x86_64 | proved          |
      | eol_mismatch_crlf_posix  | .py | linux-x86_64   | refuted         |
      | eol_mismatch_lf_windows  | .py | windows-x86_64 | refuted         |
      | str_units_emoji_utf8_4   | .py | linux-x86_64   | proved          |
      | str_units_emoji_utf8_4   | .py | windows-x86_64 | refuted         |
      | str_units_emoji_utf16_2  | .py | windows-x86_64 | proved          |
      | str_units_emoji_utf16_2  | .ts | node-v8        | proved          |
      | str_units_emoji_utf16_2  | .jv | jvm            | proved          |
      | str_units_emoji_utf8_4   | .rs | wasm32         | proved          |

  Scenario: Platform expansion --platform all generates exact 10 suffixed axiom results sorted canonically
    When ProverRegistry verifies "examples/platforms/y2038_time_t.c" across "--platform all"
    Then 10 platform-suffixed results are emitted with 8 proved and 2 refuted
