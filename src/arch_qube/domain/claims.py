"""README promise ledger (rule #23): the claims file, the README and the evidence for each claim."""
from __future__ import annotations
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

CLAIMS_FILE = "docs/readme-claims.yaml"
NOT_CHECKED_BANNER = "README CLAIMS NOT CHECKED"


class InvalidLedgerError(Exception):
    """docs/readme-claims.yaml exists but is not valid YAML."""


@dataclass
class ClaimsLedger:
    # raw claim mappings: the check itself reports each missing or malformed field
    claims: list[dict[str, Any]] = field(default_factory=list)
    non_features: list[dict[str, Any] | None] = field(default_factory=list)


@dataclass
class Readme:
    name: str  # file name as found (README.md, readme.md ...)
    text: str


@dataclass
class FeatureItem:
    line: int
    text: str


@dataclass
class JUnitCase:
    name: str
    classname: str
    file: str
    ok: bool


@dataclass
class SourceIndex:
    """The project's source text, split into production code and test code."""
    files: dict[str, str] = field(default_factory=dict)  # rel -> non-test text (test parts blanked)
    tests: dict[str, str] = field(default_factory=dict)  # rel -> test file text
    rust_inline_tests: dict[str, str] = field(default_factory=dict)  # rel -> #[cfg(test)] text

    def all_test_text(self) -> Iterator[tuple[str, str]]:
        yield from self.tests.items()
        yield from self.rust_inline_tests.items()
