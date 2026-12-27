"""The composition root: the only module that names a concrete *Impl class.

Everything is built on first use and kept. Replace an attribute on a fresh `DIContainer()` to test
with a substitute (`c.git_dao = FakeGit()`); what is built afterwards uses it."""
from __future__ import annotations
from functools import cached_property
from pathlib import Path

from arch_qube.dao.claude_dao import ClaudeDao
from arch_qube.dao.file_dao import FileDao
from arch_qube.dao.git_dao import GitDao
from arch_qube.dao.impl.claude_dao_impl import ClaudeDaoImpl
from arch_qube.dao.impl.file_dao_impl import FileDaoImpl
from arch_qube.dao.impl.git_dao_impl import GitDaoImpl
from arch_qube.dao.impl.yaml_dao_impl import YamlDaoImpl
from arch_qube.dao.yaml_dao import YamlDao
from arch_qube.repositories.ai_verdict_repository import AiVerdictRepository
from arch_qube.repositories.claims_repository import ClaimsRepository
from arch_qube.repositories.impl.ai_verdict_repository_impl import AiVerdictRepositoryImpl
from arch_qube.repositories.impl.claims_repository_impl import ClaimsRepositoryImpl
from arch_qube.repositories.impl.profile_repository_impl import ProfileRepositoryImpl
from arch_qube.repositories.impl.report_repository_impl import ReportRepositoryImpl
from arch_qube.repositories.impl.rule_repository_impl import RuleRepositoryImpl
from arch_qube.repositories.impl.source_repository_impl import SourceRepositoryImpl
from arch_qube.repositories.impl.workspace_repository_impl import WorkspaceRepositoryImpl
from arch_qube.repositories.profile_repository import ProfileRepository
from arch_qube.repositories.report_repository import ReportRepository
from arch_qube.repositories.rule_repository import RuleRepository
from arch_qube.repositories.source_repository import SourceRepository
from arch_qube.repositories.workspace_repository import WorkspaceRepository
from arch_qube.services.ai_review_service import AiReviewService
from arch_qube.services.import_graph_service import ImportGraphService
from arch_qube.services.impl.ai_review_service_impl import AiReviewServiceImpl
from arch_qube.services.impl.client_check_provider_impl import ClientCheckProviderImpl
from arch_qube.services.impl.content_check_provider_impl import ContentCheckProviderImpl
from arch_qube.services.impl.import_check_provider_impl import ImportCheckProviderImpl
from arch_qube.services.impl.import_graph_service_impl import ImportGraphServiceImpl
from arch_qube.services.impl.profile_service_impl import ProfileServiceImpl
from arch_qube.services.impl.project_init_service_impl import ProjectInitServiceImpl
from arch_qube.services.impl.quality_gate_service_impl import QualityGateServiceImpl
from arch_qube.services.impl.readme_claims_service_impl import ReadmeClaimsServiceImpl
from arch_qube.services.impl.report_service_impl import ReportServiceImpl
from arch_qube.services.impl.scoring_service_impl import ScoringServiceImpl
from arch_qube.services.impl.static_scan_service_impl import StaticScanServiceImpl
from arch_qube.services.impl.security_check_provider_impl import SecurityCheckProviderImpl
from arch_qube.services.impl.structure_check_provider_impl import StructureCheckProviderImpl
from arch_qube.services.profile_service import ProfileService
from arch_qube.services.project_init_service import ProjectInitService
from arch_qube.services.quality_gate_service import QualityGateService
from arch_qube.services.readme_claims_service import ReadmeClaimsService
from arch_qube.services.report_service import ReportService
from arch_qube.services.scoring_service import ScoringService
from arch_qube.services.static_scan_service import StaticScanService

_PACKAGE = Path(__file__).parent  # rules/, profiles/ and config/ ship inside the package
_AI_CACHE_DIR = Path(".arch-qube-cache")  # in the directory the tool is run from


class DIContainer:
    # ---- dao

    @cached_property
    def file_dao(self) -> FileDao:
        return FileDaoImpl()

    @cached_property
    def yaml_dao(self) -> YamlDao:
        return YamlDaoImpl()

    @cached_property
    def git_dao(self) -> GitDao:
        return GitDaoImpl()

    @cached_property
    def claude_dao(self) -> ClaudeDao:
        return ClaudeDaoImpl()

    # ---- repositories

    @cached_property
    def rule_repository(self) -> RuleRepository:
        return RuleRepositoryImpl(self.file_dao, self.yaml_dao, _PACKAGE / "rules",
                                  _PACKAGE / "config" / "check_defaults.yaml")

    @cached_property
    def profile_repository(self) -> ProfileRepository:
        return ProfileRepositoryImpl(self.file_dao, self.yaml_dao, _PACKAGE / "profiles")

    @cached_property
    def source_repository(self) -> SourceRepository:
        return SourceRepositoryImpl(self.file_dao, self.git_dao)

    @cached_property
    def claims_repository(self) -> ClaimsRepository:
        return ClaimsRepositoryImpl(self.file_dao, self.yaml_dao)

    @cached_property
    def ai_verdict_repository(self) -> AiVerdictRepository:
        return AiVerdictRepositoryImpl(self.claude_dao, self.file_dao, _AI_CACHE_DIR)

    @cached_property
    def report_repository(self) -> ReportRepository:
        return ReportRepositoryImpl(self.file_dao)

    @cached_property
    def workspace_repository(self) -> WorkspaceRepository:
        return WorkspaceRepositoryImpl(self.file_dao)

    # ---- services

    @cached_property
    def profile_service(self) -> ProfileService:
        return ProfileServiceImpl(self.profile_repository, self.source_repository)

    @cached_property
    def import_graph_service(self) -> ImportGraphService:
        return ImportGraphServiceImpl(self.source_repository)

    @cached_property
    def readme_claims_service(self) -> ReadmeClaimsService:
        return ReadmeClaimsServiceImpl(self.claims_repository, self.source_repository)

    @cached_property
    def static_scan_service(self) -> StaticScanService:
        return StaticScanServiceImpl(self.source_repository, self.import_graph_service, [
            ImportCheckProviderImpl(), StructureCheckProviderImpl(), ContentCheckProviderImpl(),
            ClientCheckProviderImpl(), SecurityCheckProviderImpl(), self.readme_claims_service])

    @cached_property
    def ai_review_service(self) -> AiReviewService:
        return AiReviewServiceImpl(self.ai_verdict_repository, self.source_repository)

    @cached_property
    def scoring_service(self) -> ScoringService:
        return ScoringServiceImpl()

    @cached_property
    def report_service(self) -> ReportService:
        return ReportServiceImpl(self.report_repository)

    @cached_property
    def quality_gate_service(self) -> QualityGateService:
        return QualityGateServiceImpl(
            self.profile_service, self.static_scan_service, self.ai_review_service, self.scoring_service,
            self.report_service, self.rule_repository, self.source_repository, self.report_repository)

    @cached_property
    def project_init_service(self) -> ProjectInitService:
        return ProjectInitServiceImpl(self.workspace_repository)


container = DIContainer()
