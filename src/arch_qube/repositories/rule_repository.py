"""The rules this gate enforces."""
from __future__ import annotations
from abc import ABC, abstractmethod
from pathlib import Path

from arch_qube.domain.rule import Rule


class RuleRepository(ABC):
    @abstractmethod
    def find_all(self, rules_dir: Path | None = None) -> list[Rule]:
        """Every rule in the directory tree, in path order; the bundled rules when None."""
