"""Rust `use` declarations -> project-relative module paths."""
from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from typing import NamedTuple

from arch_qube.core.rust_source import STRIP_CODE
from arch_qube.services.parsing.tree_sitter_imports import rust_use_statements


class UseStatement(NamedTuple):
    line: int
    is_pub: bool
    paths: list[str]


def expand_use(tree: str) -> list[str]:
    """`a::{b, c::{d, self}, e as f}` -> [a::b, a::c::d, a::c, a::e]; a glob `a::*` -> a."""
    tree = re.sub(r"\s+", "", re.sub(r"\s+as\s+\w+", "", tree))
    i = tree.find("{")
    if i < 0:
        return [tree[:-3] if tree.endswith("::*") else tree]
    prefix, inner = tree[:i], tree[i + 1: tree.rfind("}")]
    parts, depth, cur = [], 0, ""
    for ch in inner:
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
            continue
        depth += ch == "{"
        depth -= ch == "}"
        cur += ch
    parts.append(cur)
    out = []
    for part in parts:
        if not part:
            continue
        for leaf in expand_use(part):
            out.append(prefix.rstrip(":") if leaf == "self" else prefix + leaf)
    return out


def use_statements(lines: list[str]) -> tuple[list[UseStatement], bool]:
    """(statements, came from the syntax tree); the line regex is the fallback when the rust
    grammar is unavailable."""
    stmts = rust_use_statements("\n".join(lines))
    from_tree = stmts is not None
    found = [UseStatement(line, is_pub, [p for p in expand_use(tree.strip().removeprefix("::")) if p])
             for line, is_pub, tree in (stmts if stmts is not None else _statements_by_line(lines))]
    return found, from_tree


_RUST_USE_HEAD = re.compile(r"^\s*(pub(?:\([^)]*\))?\s+)?use\s+")


def _statements_by_line(lines: list[str]) -> Iterator[tuple[int, bool, str]]:
    i, n = 0, len(lines)
    while i < n:
        m = _RUST_USE_HEAD.match(lines[i])
        if not m:
            i += 1
            continue
        start, stmt = i, lines[i][m.end():]
        while ";" not in stmt and i + 1 < n:
            i += 1
            stmt += " " + STRIP_CODE.sub("", lines[i])
        i += 1
        yield start + 1, bool(m.group(1)), stmt.split(";", 1)[0]


class RustModuleResolver:
    """Resolves the `use` paths of one file. `is_module(path)`: does this project-relative module
    path exist as a file (.rs) or a directory?"""

    def __init__(self, rel: str, crates: dict[str, str], is_module: Callable[[str], bool]) -> None:
        # the module directory of this file: a/b.rs is module a/b; a/mod.rs, lib.rs, main.rs are a/
        parts = rel.split("/")
        root_file = parts[-1] in ("mod.rs", "lib.rs", "main.rs")
        self._mod_dir = parts[:-1] if root_file else parts[:-1] + [parts[-1][:-3]]
        src_idx = max((i for i, p in enumerate(parts[:-1]) if p == "src"), default=None)
        self._crate_src = parts[: src_idx + 1] if src_idx is not None else parts[:-1]
        self._crates = crates
        self._is_module = is_module

    def resolve(self, path: str, is_pub: bool) -> str | None:
        """crate::a::b -> <crate>/src/a/b, super::x -> parent module dir, other_ws_crate::a -> its
        dir. External crates stay as written with '::' (egui::Ui), so a layer path "egui::" can name
        them. None for a module re-exporting its own child (`pub use view::show`): structure, not a
        dependency."""
        segs = [x for x in path.split("::") if x]
        if not segs:
            return None
        head = segs[0]
        if head == "crate":
            return "/".join(self._crate_src + segs[1:])
        if head in ("super", "self"):
            return "/".join(self._relative(segs))
        if head in self._crates:
            return "/".join(self._crates[head].split("/") + segs[1:])
        if self._is_module("/".join([*self._mod_dir, _raw_ident(head)])):
            return None if is_pub else "/".join(self._mod_dir + segs)  # `use shell::Shell`
        return path.lstrip(":")

    def _relative(self, segs: list[str]) -> list[str]:
        base, rest = list(self._mod_dir), list(segs)
        while rest and rest[0] in ("super", "self"):
            if rest.pop(0) == "super" and len(base) > len(self._crate_src):
                base = base[:-1]
        return base + rest


def _raw_ident(name: str) -> str:
    """`r#impl` names the module file impl.rs (a raw identifier, since `impl` is a keyword).
    Without this, `pub use r#impl::FooImpl;` in a lib.rs/mod.rs -- a module re-exporting its own
    child -- looked like an import of someone else's Impl, which is why the rust profiles had to
    list every lib.rs and mod.rs as a "DI container" (until 0.5.7)."""
    return name.removeprefix("r#")
