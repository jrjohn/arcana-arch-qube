from __future__ import annotations
from collections.abc import Callable
from pathlib import Path

from arch_qube.dto.report_dto import ReportDto
from arch_qube.mappers.reports import badge_report, json_report, junit_report, markdown_report, sonar_report
from arch_qube.repositories.report_repository import ReportRepository
from arch_qube.services.report_service import ReportService

_FORMATS: dict[str, tuple[str, Callable[[ReportDto], str]]] = {
    "json": ("arch-qube.json", json_report.render),
    "markdown": ("arch-qube.md", markdown_report.render),
    "sonar": ("arch-qube-sonar.json", sonar_report.render),
    "junit": ("arch-qube-junit.xml", junit_report.render),
    "badge": ("arch-qube-badge.md", badge_report.render),
}


class ReportServiceImpl(ReportService):
    def __init__(self, reports: ReportRepository) -> None:
        self._reports = reports

    def publish(self, report: ReportDto, output_dir: Path, formats: list[str]) -> list[str]:
        written = []
        for name, (file_name, render) in _FORMATS.items():
            if name in formats:
                self._reports.save(output_dir, file_name, render(report))
                written.append(file_name)
        return written
