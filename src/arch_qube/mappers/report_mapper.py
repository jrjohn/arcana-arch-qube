"""ScanReport -> ReportDto."""
from __future__ import annotations

from arch_qube import package_version
from arch_qube.domain.claims import CLAIMS_FILE, NOT_CHECKED_BANNER
from arch_qube.domain.rule import STATIC_ANALYSIS_KIND, RuleResult, ScanReport, Violation
from arch_qube.dto.report_dto import ReportDto, RuleResultDto, ViolationDto


def to_report_dto(report: ScanReport) -> ReportDto:
    return ReportDto(
        tool_version=package_version(),
        static_analysis=STATIC_ANALYSIS_KIND,
        framework=report.framework,
        source_root=report.source_root,
        files_scanned=report.files_scanned,
        total_score=report.total_score,
        grade=report.grade,
        passed=report.passed,
        threshold=report.threshold,
        critical_violations=report.critical_violations,
        total_violations=report.total_violations,
        rules=[_to_rule_dto(r) for r in report.rule_results],
        import_parsers=report.import_parsers,
        claims_file_missing=any(_says_claims_missing(r) for r in report.rule_results),
        fail_on_not_evaluated=report.fail_on_not_evaluated,
    )


def _to_rule_dto(r: RuleResult) -> RuleResultDto:
    return RuleResultDto(
        rule_id=r.rule_id,
        rule_name=r.rule_name,
        category=r.category,
        severity=r.severity.value,
        weight=r.weight,
        evaluated=r.evaluated,
        passed=r.passed,
        compliance=r.compliance,
        weighted_score=r.weighted_score,
        files_checked=r.files_checked,
        unimplemented_checks=r.unimplemented_checks,
        not_applicable=r.not_applicable,
        reason=r.reason,
        notes=r.notes,
        violations=[_to_violation_dto(v) for v in r.violations],
    )


def _to_violation_dto(v: Violation) -> ViolationDto:
    return ViolationDto(v.file, v.line, v.message, v.suggestion, v.check_type.value)


def _says_claims_missing(r: RuleResult) -> bool:
    return r.rule_id == "readme-claims" and any(
        v.file == CLAIMS_FILE and NOT_CHECKED_BANNER in v.message for v in r.violations)
