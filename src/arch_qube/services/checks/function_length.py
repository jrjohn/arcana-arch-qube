"""Finds the functions of a file and how long each body is (rule 06)."""
from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple


class FunctionBody(NamedTuple):
    name: str
    line: int  # 1-based, of the header
    lines: list[str]  # header included; empty for a declaration without a body


_FUNC_START = {
    ".py": re.compile(r"^(\s*)(async\s+)?def\s+\w+"),
    ".go": re.compile(r"^\s*func\b"),
    ".rs": re.compile(r"^\s*(pub(\([^)]*\))?\s+)?(async\s+)?(unsafe\s+)?fn\s+\w+"),
    ".swift": re.compile(r"^\s*(@\w+\s+)*((public|private|internal|fileprivate|open|override|"
                         r"static|class|mutating|final|nonisolated)\s+)*func\s+\w+"),
    ".kt": re.compile(r"^\s*(@\w+(\([^)]*\))?\s+)*((public|private|internal|protected|override|"
                      r"suspend|inline|open|operator)\s+)*fun\s+"),
    ".java": re.compile(r"^\s*(@\w+(\([^)]*\))?\s+)*(public|private|protected)\s+"
                        r"(static\s+|final\s+|synchronized\s+|abstract\s+)*[\w<>\[\],.? ]+\s+\w+\s*\("),
    ".cs": re.compile(r"^\s*(\[[^\]]*\]\s*)*(public|private|protected|internal)\s+"
                      r"(static\s+|async\s+|override\s+|virtual\s+|sealed\s+)*[\w<>\[\],.? ]+\s+\w+\s*\("),
    ".ts": re.compile(r"^\s*(export\s+)?(default\s+)?(async\s+)?function\s+\w+|"
                      r"^\s*((public|private|protected|static|async|readonly)\s+)*\w+\s*\([^)]*\)\s*"
                      r"(:\s*[^={]+)?\{\s*$"),
}
for _ext in (".tsx", ".js", ".vue", ".ets"):
    _FUNC_START[_ext] = _FUNC_START[".ts"]
_NOT_A_FUNC = re.compile(r"^\s*(if|for|while|switch|catch|else|return|try|do|when|guard)\b")
# Declarative UI is long by nature and is not business logic: ArkUI/SwiftUI/Compose layout blocks
# (Column() { ... }, Row, Scroll — capitalised, they are component calls, not methods) and the render
# entry points. 26 of harmonyos's first-pass hits were `Column`, 12 were `build`.
_UI_RENDER = {"build", "render", "body", "template", "setup", "Content", "View"}


def _is_ui_block(name: str, lines: list[str], idx: int, ext: str) -> bool:
    if name in _UI_RENDER:
        return True
    if ext in (".ts", ".tsx", ".js", ".vue", ".ets") and name[:1].isupper():
        return True
    if ext == ".kt" and any("@Composable" in lines[j] for j in range(max(0, idx - 3), idx + 1)):
        return True
    return False


def _brace_body_len(lines: list[str], start: int) -> int:
    """Lines from `start` (0-based, the header) to the brace that closes the first '{'."""
    depth, opened = 0, False
    for j in range(start, min(len(lines), start + 2000)):
        code = re.sub(r'"(\\.|[^"\\])*"|\'(\\.|[^\'\\])*\'|//.*$', "", lines[j])
        for ch in code:
            if ch == "{":
                depth += 1
                opened = True
            elif ch == "}":
                depth -= 1
                if opened and depth == 0:
                    return j - start + 1
        if not opened and j - start > 3:  # declaration without a body (interface, abstract)
            return 0
    return 0


def _indent_body_len(lines: list[str], start: int, indent: int) -> int:
    end = start + 1
    while end < len(lines):
        s = lines[end]
        if s.strip() and (len(s) - len(s.lstrip())) <= indent:
            break
        end += 1
    while end > start + 1 and not lines[end - 1].strip():
        end -= 1
    return end - start


def functions(rel: str, lines: list[str]) -> Iterator[FunctionBody]:
    """Every function whose body is code, not UI layout. Nothing for unknown languages."""
    ext = Path(rel).suffix
    pat = _FUNC_START.get(ext)
    if pat is None:
        return
    for idx, line in enumerate(lines):
        m = pat.match(line)
        if not m or _NOT_A_FUNC.match(line):
            continue
        nm = re.search(r"(?:func|fun|fn|def|function)\s+(\w+)|(\w+)\s*\(", line)
        name = (nm.group(1) or nm.group(2)) if nm else "?"
        if _is_ui_block(name, lines, idx, ext):
            continue
        n = _indent_body_len(lines, idx, len(m.group(1))) if ext == ".py" else _brace_body_len(lines, idx)
        yield FunctionBody(name, idx + 1, lines[idx: idx + n])
