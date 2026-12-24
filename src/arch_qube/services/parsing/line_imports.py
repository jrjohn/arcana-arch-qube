"""Import extraction line by line, for languages or machines without a tree-sitter grammar."""
from __future__ import annotations

import re


def by_pattern(import_pattern: str, lines: list[str]) -> list[tuple[int, str]]:
    """(line, target) for each line the profile's import_pattern matches."""
    pattern = re.compile(import_pattern)
    return [(i, m.group(1)) for i, line in enumerate(lines, 1) if (m := pattern.search(line))]


def go_imports(lines: list[str]) -> list[tuple[int, str]]:
    """Only real Go imports: `import "x"` and the lines of an `import ( ... )` block. The go
    profile's pattern (any double-quoted string) also matched every string literal, so a URL like
    "/api/service/x" in a service file became a fake cross-layer import."""
    out: list[tuple[int, str]] = []
    in_block = False
    for i, line in enumerate(lines, 1):
        s = line.strip()
        if in_block:
            if s.startswith(")"):
                in_block = False
                continue
            m = re.search(r'"([^"]+)"', s)
            if m and not s.startswith("//"):
                out.append((i, m.group(1)))
        elif s.startswith("import ("):
            in_block = True
        elif s.startswith("import "):
            m = re.search(r'"([^"]+)"', s)
            if m:
                out.append((i, m.group(1)))
        elif s.startswith(("func ", "type ", "var ", "const ")):
            break  # imports are over
    return out
