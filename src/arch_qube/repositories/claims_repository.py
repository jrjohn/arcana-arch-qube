"""The evidence behind the README: its claims ledger, the README itself, this CI run's test results."""
from __future__ import annotations
from abc import ABC, abstractmethod
from pathlib import Path

from arch_qube.domain.claims import ClaimsLedger, JUnitCase, Readme


class ClaimsRepository(ABC):
    @abstractmethod
    def find_ledger(self, project_root: Path) -> ClaimsLedger | None:
        """docs/readme-claims.yaml, or None when the project has none. Raises InvalidLedgerError."""

    @abstractmethod
    def find_readme(self, project_root: Path) -> Readme | None: ...

    @abstractmethod
    def load_junit(self, reports: list[Path]) -> list[JUnitCase]:
        """Every test case in these JUnit XML files."""
