"""Rust source text: which lines are test-only (`#[cfg(test)]`)."""
from __future__ import annotations

import re

STRIP_CODE = re.compile(r'"(\\.|[^"\\])*"|\'(\\.|[^\'\\])\'|//.*$')


def blank_rust_cfg_test(lines: list[str]) -> list[str]:
    """`lines` with every `#[cfg(test)]` item blanked (same length, so line numbers hold).

    The item is whatever follows the attribute (after further attributes): `mod tests;`,
    `mod tests { ... }`, a test-only fn or impl. Only that item goes — code after it is still
    read (stopping at the first #[cfg(test)] would hide a non-test fn below a test helper)."""
    out = list(lines)
    n, i = len(lines), 0
    while i < n:
        s = lines[i].strip()
        if not s.startswith("#[cfg(test)]"):
            i += 1
            continue
        rest = s[len("#[cfg(test)]"):].strip()
        j = i if rest and not rest.startswith("//") else i + 1
        while j < n and j != i and (not lines[j].strip() or lines[j].strip().startswith(("#[", "//"))):
            j += 1
        end = _rust_item_end(lines, j, skip_attr=(j == i)) if j < n else n - 1
        for k in range(i, min(end, n - 1) + 1):
            out[k] = ""
        i = end + 1
    return out


def _rust_item_end(lines: list[str], start: int, skip_attr: bool = False) -> int:
    """0-based index of the last line of the item starting at `start`: the `;` that ends a
    braceless item, or the brace closing its body."""
    depth, opened = 0, False
    for j in range(start, len(lines)):
        code = STRIP_CODE.sub("", lines[j])
        if skip_attr and j == start:
            code = code.split("]", 1)[-1]
        for ch in code:
            if ch == "{":
                depth += 1
                opened = True
            elif ch == "}":
                depth -= 1
                if opened and depth == 0:
                    return j
            elif ch == ";" and depth == 0:
                return j
    return len(lines) - 1
