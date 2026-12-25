from __future__ import annotations
from pathlib import Path

from arch_qube.domain.profile import FrameworkProfile
from arch_qube.dto.scan_dto import ProjectLayers
from arch_qube.repositories.profile_repository import ProfileRepository
from arch_qube.repositories.source_repository import SourceRepository
from arch_qube.services.profile_service import ProfileService


class ProfileServiceImpl(ProfileService):
    def __init__(self, profiles: ProfileRepository, sources: SourceRepository) -> None:
        self._profiles = profiles
        self._sources = sources

    def load(self, framework: str, profiles_dir: Path | None = None) -> FrameworkProfile:
        return self._profiles.find(framework, profiles_dir)

    def apply_project_layers(self, profile: FrameworkProfile, project_root: Path) -> ProjectLayers | None:
        config = self._profiles.find_project_config(project_root)
        if config is None:
            return None
        applied = profile.apply_settings(self._profiles.load_project_settings(config))
        return ProjectLayers(config, applied) if applied else None

    def source_root(self, profile: FrameworkProfile, project_root: Path) -> Path:
        for candidate in profile.source_roots:
            found = self._sources.resolve_source_root(project_root, candidate)
            if found is not None:
                return found
        return project_root
