"""The plain-text (no colour codes) summary of a failed scan for CI logs."""
from __future__ import annotations

from arch_qube.dto.report_dto import ReportDto, RuleResultDto
from arch_qube.mappers.reports.unjudged import unjudged_headline

_SEVERITY_ORDER = {"critical": 0, "major": 1, "minor": 2, "info": 3}


def format_ci_failure(report: ReportDto, max_locations: int = 10) -> str:
    """Score vs threshold, then every violated rule — CRITICAL first, then by number of violations —
    with up to ``max_locations`` file:line entries each."""
    violated = sorted((r for r in report.rules if r.violations),
                      key=lambda r: (_SEVERITY_ORDER.get(r.severity, 9), -len(r.violations), r.rule_id))
    lines = [f"arch-qube FAIL: {report.total_score}/100 ({report.grade}), threshold {report.threshold}, "
             f"framework {report.framework}"]
    reasons = _reasons(report, sum(r.severity == "critical" for r in violated))
    if reasons:
        lines.append("Reason: " + "; ".join(reasons))
    lines.append(f"Violated rules: {len(violated)}, violations: {report.total_violations}")
    for r in violated:
        lines += _rule_lines(r, max(0, max_locations))
    return "\n".join(lines)


def _reasons(report: ReportDto, critical_rules: int) -> list[str]:
    reasons = []
    if report.total_score < report.threshold:
        reasons.append(f"score {report.total_score} < threshold {report.threshold}")
    if critical_rules:
        reasons.append(f"{critical_rules} critical rule(s) violated (any critical violation fails)")
    if report.fail_on_not_evaluated and report.not_evaluated:
        reasons.append(f"{unjudged_headline(report)} (--fail-on-not-evaluated)")
    return reasons


def _rule_lines(r: RuleResultDto, max_locations: int) -> list[str]:
    lines = [f"[{r.severity.upper()}] {r.rule_name} ({r.rule_id}): "
             f"{len(r.violations)} violation(s), compliance {r.compliance}%"]
    lines += [f"  {v.file}:{v.line}  {v.message}" for v in r.violations[:max_locations]]
    hidden = len(r.violations) - max_locations
    if hidden > 0:
        lines.append(f"  ... and {hidden} more (see the json/markdown report)")
    return lines
