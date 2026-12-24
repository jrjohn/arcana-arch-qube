"""What a scanned project declares in its own arch-qube.yaml."""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ProjectSettings:
    path: Path  # the arch-qube.yaml it came from (named in error messages)
    layer_paths: dict[str, list[str]] = field(default_factory=dict)  # layer -> directory prefixes
    dip_ports: list[str] = field(default_factory=list)
