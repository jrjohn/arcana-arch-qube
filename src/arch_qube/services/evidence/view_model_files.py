"""Finds the project's view models, and the files each one is spread over (rules 09, 10)."""
from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

from arch_qube.core.source_sets import is_test_path
from arch_qube.services.checks.code_text import line_of, same_line_braces, uncommented
from arch_qube.services.checks.view_models import ViewModelFile
from arch_qube.services.scan_context import ScanContext

_VIEW_STEM = re.compile(r"(view|screen|page|activity|fragment|component|dialog|window)$")


def find_view_models(ctx: ScanContext, params: dict[str, Any]) -> list[ViewModelFile]:
    declarations = [re.compile(p, re.M) for p in params.get("declarations", [])]
    files = [f for f in ctx.files if not is_test_path(f)]
    found = []
    for rel, lines in ctx.code(files):
        code = uncommented(rel, lines)
        text = "\n".join(code)
        match = next((m for d in declarations for m in d.finditer(text) if not _is_base(m)), None)
        if match:
            name = match.group("name")
            found.append(ViewModelFile(rel, line_of(text, match.start("name")), name, same_line_braces(code),
                                       [uncommented(r, l) for r, l in ctx.code(_companions(rel, name, files))]))
    return found


def _is_base(match: re.Match[str]) -> bool:
    """A shared base class has no screen of its own, so it has no segments to declare."""
    before = match.string[:match.start("name")].rsplit("\n", 1)[-1]
    return bool(re.search(r"\babstract\b", before)) or match.group("name").startswith("Base")


def _companions(rel: str, name: str, files: list[str]) -> list[str]:
    parent = PurePosixPath(rel).parent
    own = _key(name)
    screen = re.sub(r"^use|viewmodel$", "", own)

    def belongs(other: str) -> bool:
        path = PurePosixPath(other)
        stem = _key(path.name.split(".")[0] if "viewmodel" in _key(path.name) else path.stem)
        if path.parent != parent or other == rel or _VIEW_STEM.search(stem):
            return False
        return stem.startswith(own) if "viewmodel" in stem else stem.startswith(screen)
    return [f for f in files if belongs(f)]


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())
