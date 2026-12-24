"""What `arch-qube init` asks for and what it changed."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from pathlib import Path


@dataclass(frozen=True)
class InitRequest:
    project: Path
    framework: str
    install_hook: bool = False


class Change(Enum):
    CREATED = "Created"
    UPDATED = "Updated"
    UNCHANGED = "Unchanged"


@dataclass(frozen=True)
class InitResult:
    config: Path
    gitignore: Change
    hook_installed: bool | None  # None: not asked for; False: not a git repository
