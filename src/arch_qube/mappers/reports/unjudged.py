"""How the reports word a rule without a verdict."""
from __future__ import annotations

from arch_qube.dto.report_dto import ReportDto, RuleResultDto


def why_not_judged(r: RuleResultDto) -> str:
    if r.not_applicable:
        return f"not applicable to this project: {r.reason}" if r.reason else "not applicable to this project"
    if r.unimplemented_checks:
        return f"check not implemented: {', '.join(r.unimplemented_checks)}"
    return f"NOT EVALUATED: {r.reason}" if r.reason else "no automated check defined (AI-only rule)"


def unjudged_headline(report: ReportDto) -> str:
    """"3 rule(s) NOT EVALUATED, 1 critical: a, b, c"; empty when every rule has a verdict."""
    gaps = report.not_evaluated
    if not gaps:
        return ""
    critical = sum(r.severity == "critical" for r in gaps)
    return (f"{len(gaps)} rule(s) NOT EVALUATED" + (f", {critical} critical" if critical else "")
            + ": " + ", ".join(r.rule_id for r in gaps))
