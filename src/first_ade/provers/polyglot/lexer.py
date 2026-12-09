"""Pure-Python stdlib lexer/tokenizer and ParseError for polyglot sources & contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

__all__ = [
    "ParseError",
    "Token",
    "normalize_source",
    "tokenize",
]

_THREE_CHAR_OPS: Final[frozenset[str]] = frozenset(
    {
        ">>>",
        "===",
        "!==",
        "==>",
        "<<=",
        ">>=",
        "..=",
        "...",
    }
)

_TWO_CHAR_OPS: Final[frozenset[str]] = frozenset(
    {
        "==",
        "!=",
        "<=",
        ">=",
        "&&",
        "||",
        "<<",
        ">>",
        "+=",
        "-=",
        "*=",
        "/=",
        "%=",
        "&=",
        "|=",
        "^=",
        "->",
        "=>",
        "::",
        ":=",
        "..",
        "++",
        "--",
    }
)

_SINGLE_CHAR_OPS: Final[frozenset[str]] = frozenset("+-*/%&|^~!<>=?:.")
_PUNCT_CHARS: Final[frozenset[str]] = frozenset("(){}[],;@#$`\\")

_INT_SUFFIX_TYPES: Final[tuple[str, ...]] = (
    "isize",
    "usize",
    "u128",
    "i128",
    "u64",
    "i64",
    "u32",
    "i32",
    "u16",
    "i16",
    "u8",
    "i8",
    "ull",
    "llu",
    "ll",
    "ul",
    "lu",
    "u",
    "l",
    "n",
)

_FLOAT_SUFFIX_TYPES: Final[tuple[str, ...]] = ("f64", "f32", "f", "d")


class ParseError(ValueError):
    """Raised on syntax, encoding, or malformed contract directive errors (maps to CLI exit 1)."""

    def __init__(self, message: str, *, line: int = 0, col: int = 0) -> None:
        self.line = line
        self.col = col
        if line > 0:
            loc = f"line {line}, col {col}" if col > 0 else f"line {line}"
            full = f"{message} ({loc})"
        else:
            full = message
        super().__init__(full)


@dataclass(frozen=True)
class Token:
    """Immutable lexical token with 1-based line and column coordinates."""

    kind: str  # IDENT, INT, FLOAT, STRING, CHAR, OP, PUNCT, COMMENT, PREPROC, NEWLINE, EOF
    value: str
    line: int
    col: int
    raw: str = ""


def normalize_source(source: str) -> str:
    """Strip UTF-8 BOM, normalize CRLF/CR line endings, and fail closed on NUL bytes."""
    if not isinstance(source, str):
        raise ParseError("Source input must be a string.")
    if "\x00" in source:
        raise ParseError("Source file contains NUL byte.")
    return source.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def _read_escaped_literal(
    text: str,
    start_idx: int,
    quote: str,
    *,
    line: int,
    col: int,
    allow_multiline: bool,
) -> tuple[str, int, int, int]:
    """Read a quoted string or char literal starting just after opening quote."""
    n = len(text)
    i = start_idx + 1
    cur_line = line
    cur_col = col + 1
    chars: list[str] = []
    esc_map = {
        "n": "\n",
        "r": "\r",
        "t": "\t",
        "0": "\x00",
        "\\": "\\",
        '"': '"',
        "'": "'",
        "a": "\a",
        "b": "\b",
        "f": "\f",
        "v": "\v",
    }

    while i < n:
        ch = text[i]
        if ch == quote:
            return "".join(chars), i + 1, cur_line, cur_col + 1
        if ch == "\n":
            if not allow_multiline:
                raise ParseError(f"Unterminated literal starting with {quote!r}.", line=line, col=col)
            chars.append("\n")
            i += 1
            cur_line += 1
            cur_col = 1
            continue
        if ch == "\\":
            i += 1
            cur_col += 1
            if i >= n:
                raise ParseError("Unterminated escape sequence in literal.", line=cur_line, col=cur_col)
            esc = text[i]
            if esc in esc_map:
                chars.append(esc_map[esc])
                i += 1
                cur_col += 1
                continue
            if esc == "\n":
                i += 1
                cur_line += 1
                cur_col = 1
                continue
            if esc == "x" and i + 2 < n:
                hex_part = text[i + 1 : i + 3]
                try:
                    chars.append(chr(int(hex_part, 16)))
                    i += 3
                    cur_col += 3
                    continue
                except ValueError:
                    pass
            if esc == "u":
                if i + 1 < n and text[i + 1] == "{":
                    end_b = text.find("}", i + 2)
                    if end_b == -1:
                        raise ParseError("Unterminated \\u{...} escape.", line=cur_line, col=cur_col)
                    hex_part = text[i + 2 : end_b]
                    try:
                        chars.append(chr(int(hex_part, 16)))
                    except ValueError as exc:
                        raise ParseError(
                            f"Invalid unicode escape \\u{{{hex_part}}}.", line=cur_line, col=cur_col
                        ) from exc
                    cur_col += (end_b - i) + 1
                    i = end_b + 1
                    continue
                if i + 4 < n:
                    hex_part = text[i + 1 : i + 5]
                    try:
                        chars.append(chr(int(hex_part, 16)))
                        i += 5
                        cur_col += 5
                        continue
                    except ValueError as exc:
                        raise ParseError(f"Invalid unicode escape \\u{hex_part}.", line=cur_line, col=cur_col) from exc
            chars.append(esc)
            i += 1
            cur_col += 1
            continue
        chars.append(ch)
        i += 1
        cur_col += 1

    raise ParseError(f"Unterminated literal starting with {quote!r}.", line=line, col=col)


def tokenize(
    source: str,
    *,
    single_quote_is_string: bool = False,
    backtick_is_raw_string: bool = False,
    c_preprocessor: bool = False,
    hash_comments: bool = False,
    emit_newlines: bool = False,
    allow_rust_lifetimes: bool = False,
) -> list[Token]:
    """Tokenize source text into immutable Tokens with line/column coordinates."""
    text = normalize_source(source)
    n = len(text)
    i = 0
    line = 1
    col = 1
    at_line_start = True
    tokens: list[Token] = []

    while i < n:
        ch = text[i]

        # Horizontal whitespace
        if ch in (" ", "\t", "\f", "\v"):
            i += 1
            col += 1
            continue

        # Newlines
        if ch == "\n":
            if emit_newlines:
                tokens.append(Token("NEWLINE", "\n", line, col))
            i += 1
            line += 1
            col = 1
            at_line_start = True
            continue

        # Hash lines (Python comment or C/C++ preprocessor directive)
        if ch == "#":
            if hash_comments:
                start = i
                start_col = col
                end = text.find("\n", i)
                if end == -1:
                    end = n
                raw_comment = text[start:end]
                tokens.append(Token("COMMENT", raw_comment, line, start_col, raw=raw_comment))
                col += end - start
                i = end
                at_line_start = False
                continue
            if c_preprocessor and at_line_start:
                start = i
                start_line = line
                start_col = col
                # Support line continuations `\` in preprocessor lines
                while i < n:
                    if text[i] == "\\" and i + 1 < n and text[i + 1] == "\n":
                        i += 2
                        line += 1
                        col = 1
                        continue
                    if text[i] == "\n":
                        break
                    i += 1
                    col += 1
                raw_pp = text[start:i]
                tokens.append(Token("PREPROC", raw_pp, start_line, start_col, raw=raw_pp))
                at_line_start = False
                continue

        # Line comment // or ///
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            start = i
            start_col = col
            end = text.find("\n", i)
            if end == -1:
                end = n
            raw_comment = text[start:end]
            tokens.append(Token("COMMENT", raw_comment, line, start_col, raw=raw_comment))
            col += end - start
            i = end
            at_line_start = False
            continue

        # Block comment /* ... */ or /** ... */
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            start = i
            start_line = line
            start_col = col
            i += 2
            col += 2
            closed = False
            while i < n:
                if text[i] == "*" and i + 1 < n and text[i + 1] == "/":
                    i += 2
                    col += 2
                    closed = True
                    break
                if text[i] == "\n":
                    line += 1
                    col = 1
                else:
                    col += 1
                i += 1
            if not closed:
                raise ParseError("Unterminated block comment '/* ... */'.", line=start_line, col=start_col)
            raw_comment = text[start:i]
            tokens.append(Token("COMMENT", raw_comment, start_line, start_col, raw=raw_comment))
            at_line_start = False
            continue

        at_line_start = False

        # Double-quoted string literal
        if ch == '"':
            val, next_i, next_line, next_col = _read_escaped_literal(
                text,
                i,
                '"',
                line=line,
                col=col,
                allow_multiline=False,
            )
            tokens.append(Token("STRING", val, line, col, raw=text[i:next_i]))
            i = next_i
            line = next_line
            col = next_col
            continue

        # Backtick raw/template string literal
        if ch == "`" and backtick_is_raw_string:
            start = i
            start_line = line
            start_col = col
            i += 1
            col += 1
            chars: list[str] = []
            closed = False
            while i < n:
                c = text[i]
                if c == "`":
                    i += 1
                    col += 1
                    closed = True
                    break
                if c == "\n":
                    chars.append("\n")
                    line += 1
                    col = 1
                else:
                    chars.append(c)
                    col += 1
                i += 1
            if not closed:
                raise ParseError("Unterminated backtick literal.", line=start_line, col=start_col)
            tokens.append(Token("STRING", "".join(chars), start_line, start_col, raw=text[start:i]))
            continue

        # Single-quoted string (JS/TS/Py) or char literal / Rust lifetime
        if ch == "'":
            if single_quote_is_string:
                val, next_i, next_line, next_col = _read_escaped_literal(
                    text,
                    i,
                    "'",
                    line=line,
                    col=col,
                    allow_multiline=False,
                )
                tokens.append(Token("STRING", val, line, col, raw=text[i:next_i]))
                i = next_i
                line = next_line
                col = next_col
                continue
            # Check for Rust lifetime ('a, 'static) vs character literal ('a', '\n')
            if allow_rust_lifetimes and i + 1 < n and (text[i + 1].isalpha() or text[i + 1] == "_"):
                j = i + 1
                while j < n and (text[j].isalnum() or text[j] == "_"):
                    j += 1
                if j >= n or text[j] != "'":
                    ident = text[i:j]
                    tokens.append(Token("LIFETIME", ident, line, col, raw=ident))
                    col += j - i
                    i = j
                    continue
            val, next_i, next_line, next_col = _read_escaped_literal(
                text,
                i,
                "'",
                line=line,
                col=col,
                allow_multiline=False,
            )
            tokens.append(Token("CHAR", val, line, col, raw=text[i:next_i]))
            i = next_i
            line = next_line
            col = next_col
            continue

        # Numbers (hex, bin, oct, float, int + optional suffixes)
        if ch.isdigit() or (ch == "." and i + 1 < n and text[i + 1].isdigit()):
            start = i
            start_col = col
            if ch == "0" and i + 1 < n and text[i + 1] in ("x", "X", "b", "B", "o", "O"):
                base_ch = text[i + 1].lower()
                j = i + 2
                valid_digits = (
                    "0123456789abcdefABCDEF_" if base_ch == "x" else ("01_" if base_ch == "b" else "01234567_")
                )
                while j < n and text[j] in valid_digits:
                    j += 1
                num_str = text[start:j]
                if j == i + 2 or not any(c != "_" for c in text[i + 2 : j]):
                    raise ParseError(f"Malformed base-{base_ch} integer literal.", line=line, col=start_col)
                k = j
                while k < n and (text[k].isalnum() or text[k] == "_"):
                    k += 1
                suffix = text[j:k].lower().lstrip("_")
                if suffix and suffix not in _INT_SUFFIX_TYPES:
                    raise ParseError(f"Invalid integer literal suffix {text[j:k]!r}.", line=line, col=start_col)
                tokens.append(Token("INT", num_str, line, start_col, raw=suffix))
                col += k - start
                i = k
                continue

            j = i
            is_float = False
            while j < n and (text[j].isdigit() or text[j] == "_"):
                j += 1
            if j < n and text[j] == ".":
                # Do not swallow Rust `0..10` range operator or `1.abs()` method call
                after_dot = text[j + 1] if j + 1 < n else ""
                if after_dot != "." and (after_dot.isdigit() or (ch == "." and j == i)):
                    is_float = True
                    j += 1
                    while j < n and (text[j].isdigit() or text[j] == "_"):
                        j += 1
                elif after_dot != "." and not (after_dot.isalpha() or after_dot == "_"):
                    # Trailing decimal point like `1.` in C/Java/TS
                    is_float = True
                    j += 1

            if j < n and text[j] in ("e", "E"):
                exp_idx = j + 1
                if exp_idx < n and text[exp_idx] in ("+", "-"):
                    exp_idx += 1
                if exp_idx < n and text[exp_idx].isdigit():
                    is_float = True
                    j = exp_idx
                    while j < n and (text[j].isdigit() or text[j] == "_"):
                        j += 1

            num_str = text[start:j]
            k = j
            while k < n and (text[k].isalnum() or text[k] == "_"):
                k += 1
            suffix = text[j:k].lower().lstrip("_")

            if not is_float and suffix in _FLOAT_SUFFIX_TYPES:
                is_float = True

            if is_float:
                if suffix and suffix not in _FLOAT_SUFFIX_TYPES:
                    raise ParseError(f"Invalid float literal suffix {text[j:k]!r}.", line=line, col=start_col)
                tokens.append(Token("FLOAT", num_str, line, start_col, raw=suffix))
            else:
                if suffix and suffix not in _INT_SUFFIX_TYPES:
                    raise ParseError(f"Invalid integer literal suffix {text[j:k]!r}.", line=line, col=start_col)
                tokens.append(Token("INT", num_str, line, start_col, raw=suffix))
            col += k - start
            i = k
            continue

        # Identifiers / Keywords
        if ch.isalpha() or ch == "_":
            start = i
            start_col = col
            i += 1
            while i < n and (text[i].isalnum() or text[i] == "_"):
                i += 1
            ident = text[start:i]
            tokens.append(Token("IDENT", ident, line, start_col))
            col += i - start
            continue

        # Multi-character operators (longest match: 3 -> 2 -> 1)
        three = text[i : i + 3]
        if three in _THREE_CHAR_OPS:
            tokens.append(Token("OP", three, line, col))
            i += 3
            col += 3
            continue

        two = text[i : i + 2]
        if two in _TWO_CHAR_OPS:
            tokens.append(Token("OP", two, line, col))
            i += 2
            col += 2
            continue

        if ch in _SINGLE_CHAR_OPS:
            tokens.append(Token("OP", ch, line, col))
            i += 1
            col += 1
            continue

        if ch in _PUNCT_CHARS:
            tokens.append(Token("PUNCT", ch, line, col))
            i += 1
            col += 1
            continue

        raise ParseError(f"Unexpected character {ch!r}.", line=line, col=col)

    tokens.append(Token("EOF", "", line, col))
    return tokens
