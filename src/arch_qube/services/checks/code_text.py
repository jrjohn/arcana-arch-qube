"""Code lines, comments aside, and the braces they sit in."""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass

_COMMENT_PREFIXES = ("//", "#", "*", "/*", "--", "<!--")


def code_lines(lines: list[str]) -> Iterator[tuple[int, str]]:
    """(line number, text) for lines that are not comments (line comments and /* */ blocks)."""
    in_block = False
    for i, raw in enumerate(lines, 1):
        s = raw.strip()
        if in_block:
            if "*/" in s:
                in_block = False
            continue
        if s.startswith("/*") and "*/" not in s:
            in_block = True
            continue
        if not s or s.startswith(_COMMENT_PREFIXES) or s.startswith('"""') or s.startswith("'''"):
            continue
        yield i, raw


# A string literal, or a trailing // comment. Strings come first so the // inside "http://x" stays.
_STRING_OR_COMMENT = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|`(?:\\.|[^`\\])*`|//.*$|/\*.*?\*/')
# A string standing on its own (after nothing but blanks), which is documentation: x = """...""" is data.
_DOCSTRING = re.compile(r'^[ \t]*[rR]?("""|\'\'\')[\s\S]*?\1', re.M)
_STRING_OR_HASH = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|(?<!\S)#.*$')


def uncommented(rel: str, lines: list[str]) -> list[str]:
    """`lines` with comments blanked and strings kept (same length, so line numbers hold)."""
    python = rel.endswith(".py")
    pattern = _STRING_OR_HASH if python else _STRING_OR_COMMENT
    if python:
        lines = _DOCSTRING.sub(lambda m: "\n" * m.group().count("\n"), "\n".join(lines)).split("\n")
    out = [""] * len(lines)
    for n, line in code_lines(lines):
        out[n - 1] = pattern.sub(lambda m: m.group() if m.group()[0] in "\"'`" else " ", line)
    return out


def without_strings(line: str) -> str:
    return _STRING_OR_COMMENT.sub(lambda m: '""' if m.group()[0] in "\"'`" else " ", line)


def blanked(text: str, patterns: list[str]) -> str:
    """`text` with every match replaced by spaces (line breaks kept, so offsets and lines hold)."""
    for pattern in patterns:
        text = re.sub(pattern, lambda m: re.sub(r"[^\n]", " ", m.group()), text)
    return text


def line_of(text: str, offset: int) -> int:
    """1-based line number of a character offset."""
    return text.count("\n", 0, offset) + 1


@dataclass(frozen=True)
class NestedLine:
    number: int
    text: str  # strings blanked
    blocks: tuple[str, ...]  # the text that opened each enclosing { }, outermost first


def nested(lines: list[str]) -> Iterator[NestedLine]:
    """Uncommented lines with the braces they sit in, as they stand at the START of the line."""
    stack: list[str] = []
    for number, raw in enumerate(lines, 1):
        text = without_strings(raw)
        yield NestedLine(number, text, tuple(stack))
        start = 0
        for i, ch in enumerate(text):
            if ch == "{":
                stack.append(text[start:i].strip())
                start = i + 1
            elif ch == "}":
                if stack:
                    stack.pop()
                start = i + 1


def same_line_braces(code: list[str]) -> list[str]:
    """Allman style: move a lone `{` to the end of the line that opens it (line numbers hold)."""
    out = list(code)
    for i, line in enumerate(out):
        if line.strip() == "{":
            j = next((k for k in range(i - 1, -1, -1) if out[k].strip()), None)
            if j is not None:
                out[j], out[i] = out[j] + " {", ""
    return out
