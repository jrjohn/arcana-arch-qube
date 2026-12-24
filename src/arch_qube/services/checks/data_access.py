"""Finds direct data-store access in a file (rule 17). Every pattern is rule data: see
rules/backend/17-service-no-db.yaml and config/check_defaults.yaml."""
from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from arch_qube.services.checks.code_text import code_lines


class DataAccessPatterns:
    """`weak_patterns` are generic call names: they only count in a file that also shows
    `evidence` of a data store (a call on an MCP tool executor matched one, 2026-11-16)."""

    def __init__(self, params: dict[str, Any]) -> None:
        weak = set(params.get("weak_patterns", []))
        raw = params.get("forbidden_patterns", [])
        self._strong = [_compile(p) for p in raw if p not in weak]
        self._weak = [_compile(p) for p in raw if p in weak]
        self._evidence = re.compile(params["evidence"], re.I) if params.get("evidence") else None

    def hits(self, lines: list[str]) -> Iterator[tuple[int, str]]:
        """(line number, line) for each match outside comments."""
        code = list(code_lines(lines))
        patterns = self._strong + (self._weak if self._has_evidence(code) else [])
        return ((n, line) for n, line in code if any(p.search(line) for p in patterns))

    def _has_evidence(self, code: list[tuple[int, str]]) -> bool:
        return self._evidence is not None and any(self._evidence.search(line) for _, line in code)


def _compile(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern if ".*" in pattern else re.escape(pattern))
