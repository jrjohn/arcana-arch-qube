"""Turns rule results into a verdict: weighted score, grade, pass or fail."""
from __future__ import annotations
from abc import ABC, abstractmethod

from arch_qube.domain.rule import RuleResult, ScanReport


class ScoringService(ABC):
    @abstractmethod
    def calculate_score(self, results: list[RuleResult]) -> tuple[float, str]:
        """(score 0-100, grade letter). Only rules that were actually evaluated count: a rule no
        check ran for is unknown, not compliant. If nothing was evaluated there is no evidence of
        compliance at all, so the score is 0 rather than a free 100."""

    @abstractmethod
    def build_report(self, results: list[RuleResult], framework: str, source_root: str,
                     files_scanned: int, threshold: float) -> ScanReport:
        """Passes when the score reaches the threshold and no critical rule is violated."""

    @abstractmethod
    def merge_ai_results(self, results: list[RuleResult], ai_results: list[RuleResult]) -> list[RuleResult]:
        """Fold AI findings into the static results (same rule id) or append AI-only rules. The
        merged rule is rescored with the same formula and its own scoring_method."""
