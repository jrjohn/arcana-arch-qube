"""ReportDto -> SonarQube Generic Issue Import JSON."""
from __future__ import annotations
import json

from arch_qube.dto.report_dto import ReportDto


def render_sonar(report: ReportDto) -> str:
    issues = []
    for r in report.rules:
        for v in r.violations:
            issues.append({
                "engineId": "arch-qube",
                "ruleId": r.rule_id,
                "severity": r.severity.upper(),
                "type": "CODE_SMELL",
                "primaryLocation": {
                    "message": v.message,
                    "filePath": v.file,
                    "textRange": {"startLine": max(v.line, 1)},
                },
            })
    return json.dumps({"issues": issues}, indent=2, ensure_ascii=False)
