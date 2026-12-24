"""Semantic review of source files by Claude, for rules that declare ai_checks."""
from __future__ import annotations
from abc import ABC, abstractmethod
from pathlib import Path

from arch_qube.domain.profile import FrameworkProfile
from arch_qube.domain.rule import Rule, RuleResult
from arch_qube.dto.scan_dto import AiStats


class AiReviewService(ABC):
    @abstractmethod
    def review(self, source_root: Path, profile: FrameworkProfile, rules: list[Rule],
               changed_files: list[str] | None = None, api_key: str | None = None,
               model: str | None = None) -> tuple[list[RuleResult], AiStats]:
        """One result per rule with ai_checks. Only `changed_files` (relative to source_root) are
        reviewed when there are any, else every file in a layer. Nothing without an API key
        (argument, else ANTHROPIC_API_KEY) or without the anthropic package. `model` defaults to
        ARCH_QUBE_AI_MODEL, else DEFAULT_MODEL. A file whose call fails is skipped."""
