from __future__ import annotations
from pathlib import Path

from arch_qube.dao.file_dao import FileDao
from arch_qube.dao.yaml_dao import YamlDao
from arch_qube.domain.profile import FrameworkProfile
from arch_qube.domain.project_settings import ProjectSettings
from arch_qube.mappers.profile_mapper import to_profile, to_project_settings
from arch_qube.repositories.profile_repository import PROJECT_CONFIG, ProfileRepository


class ProfileRepositoryImpl(ProfileRepository):
    def __init__(self, files: FileDao, yaml: YamlDao, bundled_dir: Path) -> None:
        self._files = files
        self._yaml = yaml
        self._bundled_dir = bundled_dir

    def find(self, framework: str, profiles_dir: Path | None = None) -> FrameworkProfile:
        path = (profiles_dir or self._bundled_dir) / f"{framework}.yaml"
        if not self._files.exists(path):
            raise FileNotFoundError(f"Profile not found: {path}")
        return to_profile(self._yaml.load(path))

    def find_project_config(self, start: Path) -> Path | None:
        d = start.resolve()
        while True:
            if self._files.is_file(d / PROJECT_CONFIG):
                return d / PROJECT_CONFIG
            if self._files.exists(d / ".git") or d.parent == d:
                return None
            d = d.parent

    def load_project_settings(self, config: Path) -> ProjectSettings:
        return to_project_settings(config, self._yaml.load(config) or {})
