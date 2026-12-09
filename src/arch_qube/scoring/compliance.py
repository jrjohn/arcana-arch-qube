"""The one place a rule's compliance percentage is computed (AST scan, AI scan and their merge).

Until 2026-12-09 the formula lived in three places (scanner.py, ai/analyzer.py, cli.py) and all
three divided by the number of source files in the WHOLE project: a rule that only looks at the
service layer, with 1 bad file out of 5 services in a 100-file project, scored 99% instead of 80%.
The cli.py copy also ignored ``scoring_method``, so an all-or-nothing rule hit by an AI finding was
rescored as a percentage (~99% instead of 0%).
"""
from __future__ import annotations

from collections.abc import Iterable

from arch_qube.rules.models import RuleResult, Violation

# Scope unit for checks that judge the project as a whole (a layer directory, a test suite, a
# navigation graph exists): the project counts as one "file", so a miss is 0%, not 99%.
PROJECT = "."


def denominator(violations: Iterable[Violation], scope: set[str]) -> set[str]:
    """Files the rule judged: its scope, plus any file it reported (a violation outside the declared
    scope still has to be counted, or compliance could go negative)."""
    return set(scope) | {v.file for v in violations}


def compute_compliance(scoring_method: str, violations: list[Violation],
                       scope: set[str]) -> float | None:
    """Compliance 0-100 for a rule, or None when the rule looked at nothing (empty scope, no
    findings): that is "not evaluated", never a free 100%.

    - ``boolean``: all or nothing (any violation = 0).
    - ``percentage``: share of the files IN THE RULE'S SCOPE that have no violation.
    """
    files = denominator(violations, scope)
    if not files:
        return None
    if scoring_method == "boolean":
        return 0.0 if violations else 100.0
    bad = len({v.file for v in violations})
    return round((len(files) - bad) / len(files) * 100.0, 1)


def apply_compliance(result: RuleResult) -> RuleResult:
    """Recompute ``result.compliance`` / ``files_checked`` / ``evaluated`` from its violations and
    scope, honouring ``scoring_method`` and a structural zero (unlayered project)."""
    value = compute_compliance(result.scoring_method, result.violations, result.scope)
    result.files_checked = len(denominator(result.violations, result.scope))
    if value is None:
        result.evaluated = False
        result.compliance = 0.0
        return result
    result.evaluated = True
    result.not_applicable = False
    result.compliance = 0.0 if result.forced_zero else value
    return result


def merge_ai_results(results: list[RuleResult], ai_results: list[RuleResult]) -> list[RuleResult]:
    """Fold AI findings into the AST results (same rule id) or append AI-only rules. The merged
    rule is rescored with the same formula and its own scoring_method."""
    by_id = {r.rule_id: r for r in results}
    for ai_r in ai_results:
        existing = by_id.get(ai_r.rule_id)
        if existing is None:
            results.append(ai_r)
            by_id[ai_r.rule_id] = ai_r
            continue
        if not ai_r.evaluated and not ai_r.violations:
            continue  # the AI looked at nothing for this rule
        seen = {(v.file, v.line, v.message) for v in existing.violations}
        for v in ai_r.violations:
            if (v.file, v.line, v.message) not in seen:
                seen.add((v.file, v.line, v.message))
                existing.violations.append(v)
        existing.scope = set(existing.scope) | set(ai_r.scope)
        apply_compliance(existing)
    return results
