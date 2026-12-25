"""Profile YAML -> FrameworkProfile, and a project's arch-qube.yaml -> ProjectSettings."""
from __future__ import annotations
from pathlib import Path
from typing import Any

from arch_qube.domain.profile import FrameworkProfile, LayerDef
from arch_qube.domain.project_settings import ProjectSettings


def to_profile(data: dict[str, Any]) -> FrameworkProfile:
    layers = [
        LayerDef(
            name=l["name"],
            paths=l.get("paths", []),
            is_shared=l.get("is_shared", False),
            items=l.get("items", []),
        )
        for l in data.get("layers", [])
    ]

    return FrameworkProfile(
        framework=data["framework"],
        platform=data.get("platform", "web"),
        category=data.get("category", "client"),
        source_roots=data.get("source_roots", ["src"]),
        layers=layers,
        allowed_dependencies=data.get("allowed_dependencies", {}),
        file_extensions=data.get("file_extensions", [".ts"]),
        import_pattern=data.get("import_pattern", r"import .* from ['\"](.+?)['\"]"),
        di_container_files=data.get("di_container_files", []),
        wiring_files=data.get("wiring_files", []),
        naming=data.get("naming", {}),
        dip_ports=(data.get("dependency_inversion") or {}).get("ports", []),
        module_roots=(data.get("modules") or {}).get("roots", []),
        module_public=(data.get("modules") or {}).get("public", []),
        import_resolver=data.get("import_resolver"),
        exclude_dirs=data.get("exclude_dirs", []),
        boundary_measure=data.get("boundary_measure", "lines"),
        ui_markers=data.get("ui_markers", []),
    )


def to_project_settings(path: Path, data: dict[str, Any]) -> ProjectSettings:
    """`layer_paths: {layer: [path, ...]}` and `dip_ports: [layer, ...]`; a single string is
    accepted in place of a list, and a path names a directory with or without its slash."""
    raw = data.get("layer_paths") or {}
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: layer_paths must be a mapping of layer -> [paths]")
    return ProjectSettings(
        path=path,
        layer_paths={name: [p if p.endswith("/") else p + "/" for p in _as_list(paths)]
                     for name, paths in raw.items()},
        dip_ports=_as_list(data.get("dip_ports") or []),
    )


def _as_list(value: str | list[str]) -> list[str]:
    return [value] if isinstance(value, str) else list(value)
