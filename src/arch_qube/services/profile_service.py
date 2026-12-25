"""Resolves how a project is to be judged: its profile, its own layers, its source root."""
from __future__ import annotations
from abc import ABC, abstractmethod
from pathlib import Path

from arch_qube.domain.profile import FrameworkProfile
from arch_qube.dto.scan_dto import ProjectLayers


class ProfileService(ABC):
    @abstractmethod
    def load(self, framework: str, profiles_dir: Path | None = None) -> FrameworkProfile:
        """Raises FileNotFoundError."""

    @abstractmethod
    def apply_project_layers(self, profile: FrameworkProfile, project_root: Path) -> ProjectLayers | None:
        """Extend the profile with the arch-qube.yaml next to / above the scanned directory. None
        when there is no such file or it declares no layers. Raises ValueError when it is wrong."""

    @abstractmethod
    def source_root(self, profile: FrameworkProfile, project_root: Path) -> Path:
        """The first of the profile's source_roots the project has, else the project itself."""
