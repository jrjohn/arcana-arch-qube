"""Python API: run the static checks. The implementation is services/static_scan_service.py."""
from __future__ import annotations
from pathlib import Path

from arch_qube.di_container import container
from arch_qube.domain import layering
from arch_qube.domain.layering import chain_layers
from arch_qube.domain.profile import FrameworkProfile
from arch_qube.domain.rule import Rule, RuleResult

__all__ = ["HANDLERS", "chain_layers", "is_unlayered", "run_ast_scan"]

HANDLERS = container.static_scan_service.check_names()  # check names a rule YAML may use


def run_ast_scan(source_root: Path, profile: FrameworkProfile, rules: list[Rule],
                 project_root: Path | None = None, junit: list[Path] | None = None) -> list[RuleResult]:
    return container.static_scan_service.scan(source_root, profile, rules, project_root, junit).results


def is_unlayered(source_root: Path, profile: FrameworkProfile) -> bool:
    return layering.is_unlayered(container.source_repository.source_files(source_root, profile), profile)
