"""Where finished reports are kept."""
from __future__ import annotations
from abc import ABC, abstractmethod
from pathlib import Path


class ReportRepository(ABC):
    @abstractmethod
    def prepare(self, output_dir: Path) -> None:
        """Make sure the directory exists, before a scan spends any time."""

    @abstractmethod
    def save(self, output_dir: Path, file_name: str, text: str) -> None: ...
