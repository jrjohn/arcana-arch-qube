"""Python API: score rule results. The implementation is services/scoring_service.py."""
from __future__ import annotations

from arch_qube.di_container import container
from arch_qube.domain.rule import RuleResult, ScanReport


def calculate_score(results: list[RuleResult]) -> tuple[float, str]:
    return container.scoring_service.calculate_score(results)


def build_report(results: list[RuleResult], framework: str, source_root: str, files_scanned: int,
                 threshold: float) -> ScanReport:
    return container.scoring_service.build_report(results, framework, source_root, files_scanned, threshold)
