"""Runs the rules' static checks over a project.

"AST" in names here (ast_checks, CheckType.AST) is historical. Imports come from tree-sitter syntax
trees (a line regex when a grammar cannot load); everything else is file-layout and content patterns."""
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from arch_qube.domain.profile import FrameworkProfile
from arch_qube.domain.rule import Rule, RuleResult


@dataclass
class StaticScan:
    results: list[RuleResult]
    files_scanned: int
    import_parsers: dict[str, dict[str, Any]]  # which parser read each extension's imports


class StaticScanService(ABC):
    @abstractmethod
    def scan(self, source_root: Path, profile: FrameworkProfile, rules: list[Rule],
             project_root: Path | None = None, junit: list[Path] | None = None) -> StaticScan:
        """One result per rule that applies to the profile's framework. `project_root` is the
        scanned path itself when source_root is a sub-directory of it."""

    @abstractmethod
    def check_names(self) -> frozenset[str]:
        """Every check name a rule YAML may use."""
