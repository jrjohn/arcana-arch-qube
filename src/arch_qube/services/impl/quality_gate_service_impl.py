from __future__ import annotations
from pathlib import Path

from arch_qube.domain.profile import FrameworkProfile
from arch_qube.domain.rule import RuleResult
from arch_qube.dto.scan_dto import AiStats, ProjectLayers, ScanOutcome, ScanPlan, ScanRequest, ScanSetupError
from arch_qube.mappers.report_mapper import to_report_dto
from arch_qube.repositories.report_repository import ReportRepository
from arch_qube.repositories.rule_repository import RuleRepository
from arch_qube.repositories.source_repository import SourceRepository
from arch_qube.services.ai_review_service import AiReviewService
from arch_qube.services.profile_service import ProfileService
from arch_qube.services.quality_gate_service import QualityGateService
from arch_qube.services.report_service import ReportService
from arch_qube.services.scoring_service import ScoringService
from arch_qube.services.static_scan_service import StaticScanService


class QualityGateServiceImpl(QualityGateService):
    def __init__(self, profiles: ProfileService, static_scan: StaticScanService, ai_review: AiReviewService,
                 scoring: ScoringService, reports: ReportService, rule_repository: RuleRepository,
                 source_repository: SourceRepository, report_repository: ReportRepository) -> None:
        self._profiles = profiles
        self._static_scan = static_scan
        self._ai_review = ai_review
        self._scoring = scoring
        self._reports = reports
        self._rule_repository = rule_repository
        self._source_repository = source_repository
        self._report_repository = report_repository

    def plan(self, request: ScanRequest) -> ScanPlan:
        self._report_repository.prepare(request.output_dir)
        profile, layers = self._resolve_profile(request)
        rules = self._rule_repository.find_all(request.rules_dir)
        if not rules:
            raise ScanSetupError("No rules found", layers)
        source_root = self._profiles.source_root(profile, request.project_root)
        return ScanPlan(request, source_root, profile, rules, layers,
                        self._changed_files(request, source_root, profile))

    def _resolve_profile(self, request: ScanRequest) -> tuple[FrameworkProfile, ProjectLayers | None]:
        try:
            profile = self._profiles.load(request.framework, request.profiles_dir)
            return profile, self._profiles.apply_project_layers(profile, request.project_root)
        except (FileNotFoundError, ValueError) as e:
            raise ScanSetupError(str(e)) from e

    def _changed_files(self, request: ScanRequest, root: Path, profile: FrameworkProfile) -> list[str] | None:
        if not request.diff_only:
            return None
        return self._source_repository.changed_files(root, request.base_branch, profile.file_extensions)

    def run(self, plan: ScanPlan) -> ScanOutcome:
        scan = self._static_scan.scan(plan.source_root, plan.profile, plan.rules,
                                      plan.request.project_root, plan.request.junit)
        results, stats = self._add_ai_findings(plan, scan.results)
        report = self._scoring.build_report(results, plan.request.framework, str(plan.source_root),
                                            scan.files_scanned, plan.request.threshold,
                                            plan.request.fail_on_not_evaluated)
        report.import_parsers = scan.import_parsers
        return ScanOutcome(to_report_dto(report), stats)

    def _add_ai_findings(self, plan: ScanPlan, results: list[RuleResult]) -> tuple[list[RuleResult], AiStats]:
        if not plan.request.use_ai:
            return results, AiStats()
        ai_results, stats = self._ai_review.review(
            plan.source_root, plan.profile, plan.rules, changed_files=plan.changed_files,
            api_key=plan.request.api_key, model=plan.request.ai_model)
        return self._scoring.merge_ai_results(results, ai_results), stats

    def publish(self, plan: ScanPlan, outcome: ScanOutcome) -> None:
        self._reports.publish(outcome.report, plan.request.output_dir, plan.request.formats)
