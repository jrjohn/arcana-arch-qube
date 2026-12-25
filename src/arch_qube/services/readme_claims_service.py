"""README promise gate (rule #23). See docs/readme-claims.md.

Every feature the README lists must map to a claim in docs/readme-claims.yaml, and each claim must
prove it is wired (a symbol referenced from non-test code outside its defining file) and tested.
2026-12-09: circuit breaker / WASM plugins / SSR / CRDT sync were all in READMEs, had code and
tests, and no caller."""
from __future__ import annotations
from abc import abstractmethod
from pathlib import Path

from arch_qube.domain.rule import Violation
from arch_qube.services.check_provider import CheckProvider


class ReadmeClaimsService(CheckProvider):
    @abstractmethod
    def verify(self, project_root: Path, junit: list[Path] | None = None) -> list[Violation]:
        """Every broken promise. A missing claims file is itself a violation (critical, blocks the
        build). With `junit`, the claims' tests must also have run and passed."""
