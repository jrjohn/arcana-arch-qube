"""Rules, violations and the scan report: the model every layer shares."""
from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

# Scope unit for checks that judge the project as a whole (a layer directory, a test suite, a
# navigation graph exists): the project counts as one "file", so a miss is 0%, not 99%.
PROJECT = "."


class Severity(Enum):
    CRITICAL = "critical"
    MAJOR = "major"
    MINOR = "minor"
    INFO = "info"


class CheckType(Enum):
    # "AST" is a historical name kept for compatibility (rule YAML, JSON/Sonar output). These checks
    # are STATIC, not syntax-tree based: imports are read with a per-language regex into an import
    # graph, plus file-layout and content patterns. See docs/tree-sitter-migration.md.
    AST = "ast"
    AI = "ai"


# Human-readable description of what CheckType.AST actually is, printed in reports.
STATIC_ANALYSIS_KIND = ("import-graph (regex-parsed imports) + file-layout/content patterns; "
                        "not a syntax-tree (AST) parser")


@dataclass
class Violation:
    file: str
    line: int
    message: str
    suggestion: str = ""
    check_type: CheckType = CheckType.AST


@dataclass
class RuleResult:
    rule_id: str
    rule_name: str
    category: str
    severity: Severity
    weight: int
    compliance: float  # 0.0 - 100.0
    violations: list[Violation] = field(default_factory=list)
    files_checked: int = 0
    check_type: CheckType = CheckType.AST
    # False when no check for this rule actually ran (no AST check this scanner implements, and
    # no AI result). Such a rule says nothing about the code, so it is excluded from the score
    # instead of counting as 100% compliant — which is what silently happened before 2026-10-02:
    # 13 of 21 rules were never checked yet contributed ~55 of every 100 points.
    evaluated: bool = True
    # check names declared in the rule YAML that this scanner has no implementation for
    unimplemented_checks: list[str] = field(default_factory=list)
    # True only when the checks PROVED there is nothing here for the rule to judge (no screens, no
    # modules, ...). "Looked and found no file to read" is not that: it stays plain not evaluated.
    not_applicable: bool = False
    # why the rule was not evaluated, or the evidence that it does not apply
    reason: str = ""
    # what a partial check did and did not look at; printed with the rule even when it passes
    notes: list[str] = field(default_factory=list)
    # "percentage" or "boolean" (all or nothing) — from the rule; every rescoring must honour it
    scoring_method: str = "percentage"
    # files (relative paths, or "." for the project as a whole) the rule's checks actually judged:
    # the compliance denominator. Not serialised.
    scope: set[str] = field(default_factory=set, repr=False)
    # structural failure (e.g. no layers at all): compliance stays 0 whatever else is merged in
    forced_zero: bool = False

    @property
    def weighted_score(self) -> float:
        return self.weight * (self.compliance / 100.0)

    @property
    def passed(self) -> bool:
        return len(self.violations) == 0


@dataclass
class AstCheck:
    type: str
    check: str
    description: str = ""
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class AiCheck:
    type: str
    prompt_template: str
    description: str = ""


@dataclass
class Rule:
    id: str
    name: str
    description: str
    category: str  # common, client, backend
    severity: Severity
    weight: int
    applies_to: list[str] = field(default_factory=list)  # empty = all frameworks
    ast_checks: list[AstCheck] = field(default_factory=list)
    ai_checks: list[AiCheck] = field(default_factory=list)
    pass_threshold: float = 100.0
    scoring_method: str = "percentage"  # or "boolean"


@dataclass
class ScanReport:
    framework: str
    source_root: str
    files_scanned: int
    total_score: float
    grade: str
    passed: bool
    threshold: float
    rule_results: list[RuleResult] = field(default_factory=list)
    # {ext: {"mode": "tree-sitter (...)" | "regex fallback (...)", "files": {...}}}
    import_parsers: dict = field(default_factory=dict)
    # --fail-on-not-evaluated: a rule nothing could judge fails the gate
    fail_on_not_evaluated: bool = False

    @property
    def evaluated_results(self) -> list[RuleResult]:
        return [r for r in self.rule_results if r.evaluated]

    @property
    def not_evaluated(self) -> list[RuleResult]:
        return [r for r in self.rule_results if not r.evaluated and not r.not_applicable]

    @property
    def not_applicable(self) -> list[RuleResult]:
        return [r for r in self.rule_results if not r.evaluated and r.not_applicable]

    @property
    def critical_violations(self) -> int:
        return sum(
            len(r.violations)
            for r in self.rule_results
            if r.severity == Severity.CRITICAL
        )

    @property
    def total_violations(self) -> int:
        return sum(len(r.violations) for r in self.rule_results)
