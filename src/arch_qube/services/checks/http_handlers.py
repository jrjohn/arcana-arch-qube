"""Finds HTTP handlers by their signature, wherever the file sits (rule 16).

2026-11-16: Desktop KM scored 99.4 PASS. Four template crates had controller/service/repository/dao,
so the project counted as layered — while the 13 crates doing the real work had no layers at all and
a 2,901-line routes.rs held 30 axum handlers with the business logic inline. Layer rules classify by
PATH, so files outside every layer were invisible to them. This looks at CONTENT: a file that defines
HTTP handlers is boundary code. Rust/axum only for now."""
from __future__ import annotations

import re

# axum extractors in a fn signature. Narrow on purpose (critical rule): a plain fn taking `Path`
# from std does not match, because the extractor form is `Path(x): Path<T>` / `State(s): State<T>`.
_RUST_HANDLER_SIG = re.compile(
    r"\b(?:State|Json|Query|Path|Form|Extension)\s*\(\s*[A-Za-z_(][^)]*\)\s*:\s*(?:axum::extract::)?"
    r"(?:State|Json|Query|Path|Form|Extension)\s*<")
_RUST_ASYNC_FN = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?async\s+fn\s+(\w+)")


def axum_handlers(lines: list[str]) -> list[tuple[int, str]]:
    """(line, name) of async fns whose signature uses an axum extractor."""
    found = []
    for i, line in enumerate(lines):
        m = _RUST_ASYNC_FN.match(line)
        if not m:
            continue
        sig = []
        for j in range(i, min(i + 30, len(lines))):  # signature up to the opening brace
            sig.append(lines[j])
            if "{" in lines[j]:
                break
        if _RUST_HANDLER_SIG.search(" ".join(sig)):
            found.append((i + 1, m.group(1)))
    return found
