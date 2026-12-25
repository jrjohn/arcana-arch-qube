"""Code lines, comments aside."""
from __future__ import annotations

from collections.abc import Iterator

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
