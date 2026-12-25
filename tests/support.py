"""Shortcuts to single services, for tests that exercise one step of a scan."""
from __future__ import annotations

from pathlib import Path

from arch_qube.di_container import container
from arch_qube.domain.import_graph import ImportEdge, ImportGraph
from arch_qube.domain.profile import FrameworkProfile
from arch_qube.domain.rule import AstCheck, Violation
from arch_qube.services.impl.import_check_provider_impl import ImportCheckProviderImpl
from arch_qube.services.scan_context import ScanContext


def import_graph(root: Path, profile: FrameworkProfile) -> ImportGraph:
    return container.import_graph_service.build(root, profile)


def build_import_graph(root: Path, profile: FrameworkProfile) -> list[ImportEdge]:
    return import_graph(root, profile).edges


def import_parsers(root: Path, profile: FrameworkProfile) -> dict:
    return container.import_graph_service.describe_parsers(import_graph(root, profile), profile)


def check_impl_import_restriction(edges: list[ImportEdge], profile: FrameworkProfile,
                                  root: Path = Path("/no/such/project")) -> list[Violation]:
    """Rule #3 on hand-made edges."""
    ctx = ScanContext(root, profile, edges, root, container.source_repository)
    check = AstCheck("import_restriction", "impl_import_only_di")
    return ImportCheckProviderImpl().checks()[check.check].run(ctx, check)


def check_readme_claims(root: Path, junit: list[Path] | None = None) -> list[Violation]:
    return container.readme_claims_service.verify(root, junit)
