"""A finished report in plain values: what the console and every report format are drawn from."""
from __future__ import annotations
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ViolationDto:
    file: str
    line: int
    message: str
    suggestion: str
    check_type: str


@dataclass(frozen=True)
class RuleResultDto:
    rule_id: str
    rule_name: str
    category: str
    severity: str
    weight: int
    evaluated: bool
    passed: bool
    compliance: float
    weighted_score: float
    files_checked: int
    unimplemented_checks: list[str]
    not_applicable: bool
    violations: list[ViolationDto]


@dataclass(frozen=True)
class ReportDto:
    tool_version: str
    static_analysis: str  # what check_type "ast" really is
    framework: str
    source_root: str
    files_scanned: int
    total_score: float
    grade: str
    passed: bool
    threshold: float
    critical_violations: int
    total_violations: int
    rules: list[RuleResultDto]
    # {ext: {"mode": "tree-sitter (...)" | "regex fallback (...)", "files": {...}}}
    import_parsers: dict[str, dict[str, Any]]
    claims_file_missing: bool  # nothing verified the README

    @property
    def evaluated(self) -> list[RuleResultDto]:
        return [r for r in self.rules if r.evaluated]

    @property
    def not_evaluated(self) -> list[RuleResultDto]:
        return [r for r in self.rules if not r.evaluated]
