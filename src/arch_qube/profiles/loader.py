"""Python API: load a framework profile and a project's own arch-qube.yaml."""
from __future__ import annotations
from pathlib import Path

from arch_qube.di_container import container
from arch_qube.domain.profile import FrameworkProfile, LayerDef

__all__ = ["FrameworkProfile", "LayerDef", "apply_project_layers", "find_project_config",
           "load_profile", "resolve_source_root"]


def load_profile(profiles_dir: Path, framework: str) -> FrameworkProfile:
    """Raises FileNotFoundError."""
    return container.profile_repository.find(framework, profiles_dir)


def resolve_source_root(root: Path, source_root: str) -> Path | None:
    return container.source_repository.resolve_source_root(root, source_root)


def find_project_config(start: Path) -> Path | None:
    return container.profile_repository.find_project_config(start)


def apply_project_layers(profile: FrameworkProfile, config: Path) -> dict[str, list[str]]:
    """Raises ValueError for an unknown layer name."""
    return profile.apply_settings(container.profile_repository.load_project_settings(config))
