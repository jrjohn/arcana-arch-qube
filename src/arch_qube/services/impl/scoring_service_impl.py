from __future__ import annotations

from arch_qube.domain.compliance import apply_compliance
from arch_qube.domain.rule import RuleResult, ScanReport, Severity
from arch_qube.services.scoring_service import ScoringService

_GRADES = ((98, "A+"), (95, "A"), (85, "B"), (70, "C"), (50, "D"))


class ScoringServiceImpl(ScoringService):
    def calculate_score(self, results: list[RuleResult]) -> tuple[float, str]:
        evaluated = [r for r in results if r.evaluated]
        total_weight = sum(r.weight for r in evaluated)
        if total_weight == 0:
            return 0.0, "F"
        score = round((sum(r.weighted_score for r in evaluated) / total_weight) * 100.0, 1)
        return score, next((grade for floor, grade in _GRADES if score >= floor), "F")

    def build_report(self, results: list[RuleResult], framework: str, source_root: str,
                     files_scanned: int, threshold: float, fail_on_not_evaluated: bool = False) -> ScanReport:
        score, grade = self.calculate_score(results)
        has_critical = any(r.severity == Severity.CRITICAL and r.evaluated and not r.passed for r in results)
        report = ScanReport(
            framework=framework, source_root=source_root, files_scanned=files_scanned,
            total_score=score, grade=grade, passed=score >= threshold and not has_critical,
            threshold=threshold, rule_results=results, fail_on_not_evaluated=fail_on_not_evaluated)
        if fail_on_not_evaluated and report.not_evaluated:
            report.passed = False
        return report

    def merge_ai_results(self, results: list[RuleResult], ai_results: list[RuleResult]) -> list[RuleResult]:
        by_id = {r.rule_id: r for r in results}
        for ai in ai_results:
            existing = by_id.setdefault(ai.rule_id, ai)
            if existing is ai:
                results.append(ai)
            elif ai.evaluated or ai.violations:  # else the AI looked at nothing for this rule
                _merge(existing, ai)
        return results


def _merge(existing: RuleResult, ai: RuleResult) -> None:
    seen = {(v.file, v.line, v.message) for v in existing.violations}
    for v in ai.violations:
        if (v.file, v.line, v.message) not in seen:
            seen.add((v.file, v.line, v.message))
            existing.violations.append(v)
    existing.scope = set(existing.scope) | set(ai.scope)
    apply_compliance(existing)
