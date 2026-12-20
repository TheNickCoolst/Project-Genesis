"""Lexer for the Genesis language."""
from __future__ import annotations

from dataclasses import dataclass

KEYWORDS = {
    "module", "use", "fn", "let", "mut", "var", "const", "if", "else",
    "while", "for", "in", "return", "break", "continue", "true", "false",
    "int", "bool", "ptr", "void",
}

MULTI_OPS = ("..=", "<<=", ">>=", "==", "!=", "<=", ">=", "&&", "||",
             "<<", ">>", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", "->", "..")


class LexError(ValueError):
    def __init__(self, message: str, line: int, col: int, hint: str = ""):
        self.message = message
        self.line = line
        self.col = col
        self.hint = hint
        super().__init__(message)


@dataclass(frozen=True)
class Token:
    kind: str
    value: object
    line: int
    col: int


def tokenize(source: str) -> list[Token]:
    tokens: list[Token] = []
    i = 0
    n = len(source)
    line = 1
    col = 1

    def advance(count: int = 1) -> None:
        nonlocal i, line, col
        for _ in range(count):
            if i < n and source[i] == "\n":
                line += 1
                col = 1
            else:
                col += 1
            i += 1

    while i < n:
        ch = source[i]
        if ch in " \t\r\n":
            advance()
            continue
        if source.startswith("//", i):
            while i < n and source[i] != "\n":
                advance()
            continue
        if source.startswith("/*", i):
            start_line, start_col = line, col
            advance(2)
            closed = False
            while i < n:
                if source.startswith("*/", i):
                    advance(2)
                    closed = True
                    break
                advance()
            if not closed:
                raise LexError("unterminated block comment", start_line, start_col,
                               "close the comment with */")
            continue
        if ch.isalpha() or ch == "_":
            start_i, start_line, start_col = i, line, col
            while i < n and (source[i].isalnum() or source[i] == "_"):
                advance()
            word = source[start_i:i]
            kind = word if word in KEYWORDS else "IDENT"
            tokens.append(Token(kind, word, start_line, start_col))
            continue
        if ch.isdigit():
            start_i, start_line, start_col = i, line, col
            if source.startswith(("0x", "0X"), i):
                advance(2)
                while i < n and (source[i].isdigit() or source[i].lower() in "abcdef" or source[i] == "_"):
                    advance()
                text = source[start_i:i].replace("_", "")
                try:
                    value = int(text, 16)
                except ValueError as exc:
                    raise LexError(f"invalid hex literal '{text}'", start_line, start_col) from exc
            elif source.startswith(("0b", "0B"), i):
                advance(2)
                while i < n and source[i] in "01_":
                    advance()
                text = source[start_i:i].replace("_", "")
                try:
                    value = int(text, 2)
                except ValueError as exc:
                    raise LexError(f"invalid binary literal '{text}'", start_line, start_col) from exc
            else:
                while i < n and (source[i].isdigit() or source[i] == "_"):
                    advance()
                text = source[start_i:i].replace("_", "")
                value = int(text, 10)
            if value > 0xFFFFFFFF:
                raise LexError("integer literal exceeds 32 bits", start_line, start_col,
                               "Genesis integers are 32-bit; use a value in 0..0xffffffff")
            tokens.append(Token("INT", value, start_line, start_col))
            continue
        if ch == '"':
            start_line, start_col = line, col
            advance()
            chars: list[str] = []
            closed = False
            while i < n:
                c = source[i]
                if c == '"':
                    advance()
                    closed = True
                    break
                if c == "\n":
                    raise LexError("newline in string literal", line, col,
                                   "use \\n inside the string")
                if c == "\\":
                    advance()
                    if i >= n:
                        break
                    esc = source[i]
                    mapping = {"n": "\n", "t": "\t", "r": "\r", "0": "\0",
                               "\\": "\\", '"': '"', "'": "'"}
                    if esc not in mapping:
                        raise LexError(f"unknown escape '\\{esc}'", line, col)
                    chars.append(mapping[esc])
                    advance()
                else:
                    chars.append(c)
                    advance()
            if not closed:
                raise LexError("unterminated string literal", start_line, start_col,
                               'add a closing "')
            tokens.append(Token("STRING", "".join(chars), start_line, start_col))
            continue
        if ch == "'":
            start_line, start_col = line, col
            advance()
            if i >= n:
                raise LexError("unterminated character literal", start_line, start_col)
            if source[i] == "\\":
                advance()
                if i >= n:
                    raise LexError("unterminated character literal", start_line, start_col)
                esc = source[i]
                mapping = {"n": 10, "t": 9, "r": 13, "0": 0, "\\": 92, "'": 39, '"': 34}
                if esc not in mapping:
                    raise LexError(f"unknown escape '\\{esc}'", start_line, start_col)
                value = mapping[esc]
                advance()
            else:
                value = ord(source[i])
                advance()
            if i >= n or source[i] != "'":
                raise LexError("character literal must contain one character", start_line, start_col)
            advance()
            tokens.append(Token("INT", value, start_line, start_col))
            continue
        matched = None
        for op in MULTI_OPS:
            if source.startswith(op, i):
                matched = op
                break
        if matched:
            tokens.append(Token(matched, matched, line, col))
            advance(len(matched))
            continue
        if ch in "(){}[],;:+-*/%<>=!&|^~.":
            tokens.append(Token(ch, ch, line, col))
            advance()
            continue
        raise LexError(f"unexpected character {ch!r}", line, col,
                       "remove the character or check the spelling")
    tokens.append(Token("EOF", None, line, col))
    return tokens
