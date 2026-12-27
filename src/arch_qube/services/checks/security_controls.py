"""Security defects and controls that show in the source text (rule 07). What to look for is rule data:
rules/common/07-security-defense-in-depth.yaml."""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from arch_qube.services.checks.code_text import line_of


@dataclass(frozen=True)
class Defect:
    """A pattern that is wrong wherever it stands. `unless` / `only_with`: what else the same file must
    not / must contain, for calls that are only wrong without, or in combination with, another one."""
    what: str
    fix: str
    pattern: re.Pattern[str]
    files: re.Pattern[str]
    unless: re.Pattern[str] | None
    only_with: re.Pattern[str] | None

    @classmethod
    def of(cls, d: dict[str, Any]) -> Defect:
        flags = re.M | (re.I if d.get("ignore_case") else 0)
        return cls(d["what"], d["fix"], re.compile("|".join(f"(?:{p})" for p in d["patterns"]), flags),
                   re.compile(d.get("files", ".")), _optional(d.get("unless")), _optional(d.get("only_with")))

    def lines(self, rel: str, text: str) -> Iterator[int]:
        if not self.files.search(rel) or (self.unless and self.unless.search(text)):
            return
        if self.only_with and not self.only_with.search(text):
            return
        yield from sorted({line_of(text, m.start()) for m in self.pattern.finditer(text)})


@dataclass(frozen=True)
class Control:
    """Something a project must have as soon as any of its files matches `when`."""
    what: str
    fix: str
    when: re.Pattern[str]
    patterns: re.Pattern[str]

    @classmethod
    def of(cls, d: dict[str, Any]) -> Control:
        return cls(d["what"], d["fix"], re.compile("|".join(d["when"]), re.M),
                   re.compile("|".join(d["patterns"]), re.I))


def _optional(pattern: str | None) -> re.Pattern[str] | None:
    return re.compile(pattern, re.I) if pattern else None
