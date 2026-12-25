"""The project `arch-qube init` sets up: its config file, .gitignore and git hook."""
from __future__ import annotations
from abc import ABC, abstractmethod
from pathlib import Path


class WorkspaceRepository(ABC):
    @abstractmethod
    def save_config(self, project: Path, text: str) -> Path:
        """Write arch-qube.yaml (an existing one is replaced)."""

    @abstractmethod
    def read_gitignore(self, project: Path) -> str | None:
        """None when there is no .gitignore."""

    @abstractmethod
    def add_to_gitignore(self, project: Path, text: str) -> None: ...

    @abstractmethod
    def save_pre_commit_hook(self, project: Path, script: str) -> bool:
        """False when the project has no .git/hooks directory."""
