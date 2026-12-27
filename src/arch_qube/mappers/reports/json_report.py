"""ReportDto -> machine-readable JSON."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from arch_qube.dto.report_dto import ReportDto


def render_json(report: ReportDto) -> str:
    data = {
        "meta": {
            "tool": "arch-qube",
            "version": report.tool_version,
            "framework": report.framework,
            "scan_date": datetime.now(timezone.utc).isoformat(),
            "source_root": report.source_root,
            "files_scanned": report.files_scanned,
            "import_parsers": report.import_parsers,
            # check_type "ast" below is a historical name: see this field for what it really is
            "static_analysis": report.static_analysis,
            "compliance_denominator": "files the rule checked (files_checked), not files_scanned",
        },
        "score": {
            "total": report.total_score,
            "grade": report.grade,
            "pass": report.passed,
            "threshold": report.threshold,
        },
        "rules": [
            {
                "id": r.rule_id,
                "name": r.rule_name,
                "category": r.category,
                "severity": r.severity,
                "weight": r.weight,
                "evaluated": r.evaluated,
                "compliance": r.compliance if r.evaluated else None,
                "weighted_score": round(r.weighted_score, 2) if r.evaluated else None,
                "unimplemented_checks": r.unimplemented_checks,
                "not_applicable": r.not_applicable,
                "reason": r.reason,
                "notes": r.notes,
                "violations": [
                    {
                        "file": v.file,
                        "line": v.line,
                        "message": v.message,
                        "suggestion": v.suggestion,
                        "check_type": v.check_type,
                    }
                    for v in r.violations
                ],
                "files_checked": r.files_checked,
            }
            for r in report.rules
        ],
        "summary": {
            "critical_violations": report.critical_violations,
            "total_violations": report.total_violations,
            "rules_passed": sum(1 for r in report.evaluated if r.passed),
            "rules_failed": sum(1 for r in report.evaluated if not r.passed),
            "rules_evaluated": len(report.evaluated),
            "rules_not_evaluated": len(report.not_evaluated),
            "not_evaluated": [r.rule_id for r in report.not_evaluated],
            "rules_not_applicable": len(report.not_applicable),
            "not_applicable": [r.rule_id for r in report.not_applicable],
            "fail_on_not_evaluated": report.fail_on_not_evaluated,
            "rules_total": len(report.rules),
        },
    }
    return json.dumps(data, indent=2, ensure_ascii=False)
