from __future__ import annotations
from collections.abc import Callable
from pathlib import Path

from arch_qube.dto.report_dto import ReportDto
from arch_qube.mappers.reports.badge_report import render_badge
from arch_qube.mappers.reports.json_report import render_json
from arch_qube.mappers.reports.junit_report import render_junit
from arch_qube.mappers.reports.markdown_report import render_markdown
from arch_qube.mappers.reports.sonar_report import render_sonar
from arch_qube.repositories.report_repository import ReportRepository
from arch_qube.services.report_service import ReportService

_FORMATS: dict[str, tuple[str, Callable[[ReportDto], str]]] = {
    "json": ("arch-qube.json", render_json),
    "markdown": ("arch-qube.md", render_markdown),
    "sonar": ("arch-qube-sonar.json", render_sonar),
    "junit": ("arch-qube-junit.xml", render_junit),
    "badge": ("arch-qube-badge.md", render_badge),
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
