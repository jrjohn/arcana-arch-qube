"""ReportDto -> a shields.io badge as Markdown."""
from __future__ import annotations

from arch_qube.dto.report_dto import ReportDto

_GRADE_COLORS = {
    "A+": "brightgreen",
    "A": "green",
    "B": "yellow",
    "C": "orange",
    "D": "red",
    "F": "red",
}


def render_badge(report: ReportDto) -> str:
    color = _GRADE_COLORS.get(report.grade, "lightgrey")
    message = f"{report.grade}%20{report.total_score}%2F100"
    return f"![Architecture Qube](https://img.shields.io/badge/arch--qube-{message}-{color}.svg)"
