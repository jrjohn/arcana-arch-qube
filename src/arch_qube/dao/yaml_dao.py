"""Raw YAML documents."""
from __future__ import annotations
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from yaml import YAMLError as InvalidYamlError

__all__ = ["InvalidYamlError", "YamlDao"]


class YamlDao(ABC):
    @abstractmethod
    def load(self, path: Path) -> Any:
        """The parsed document (None when empty). Raises OSError or InvalidYamlError."""
