"""Raw git access."""
from __future__ import annotations
from abc import ABC, abstractmethod
from pathlib import Path


class GitDao(ABC):
    @abstractmethod
    def changed_names(self, cwd: Path, base_branch: str) -> list[str]:
        """Paths changed on HEAD since it left base_branch, as git prints them (relative to the
        repository root). Empty when git is missing, times out or fails."""
