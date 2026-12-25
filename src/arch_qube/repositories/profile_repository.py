"""Framework profiles, and the layers a scanned project declares for itself."""
from __future__ import annotations
from abc import ABC, abstractmethod
from pathlib import Path

from arch_qube.domain.profile import FrameworkProfile
from arch_qube.domain.project_settings import ProjectSettings

PROJECT_CONFIG = "arch-qube.yaml"


class ProfileRepository(ABC):
    @abstractmethod
    def find(self, framework: str, profiles_dir: Path | None = None) -> FrameworkProfile:
        """A fresh profile (callers may modify it); from the bundled ones when profiles_dir is
        None. Raises FileNotFoundError."""

    @abstractmethod
    def find_project_config(self, start: Path) -> Path | None:
        """arch-qube.yaml in `start` or the nearest parent, stopping at the repository root (.git)."""

    @abstractmethod
    def load_project_settings(self, config: Path) -> ProjectSettings:
        """Raises ValueError when layer_paths is not a mapping."""
