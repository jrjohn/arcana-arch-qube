"""Renders a report in the requested formats and stores it."""
from __future__ import annotations
from abc import ABC, abstractmethod
from pathlib import Path

from arch_qube.dto.report_dto import ReportDto


class ReportService(ABC):
    @abstractmethod
    def publish(self, report: ReportDto, output_dir: Path, formats: list[str]) -> list[str]:
        """The names of the files written. A format this tool does not know is ignored."""
