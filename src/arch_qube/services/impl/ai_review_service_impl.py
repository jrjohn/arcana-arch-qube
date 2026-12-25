from __future__ import annotations
import os
from pathlib import Path

from arch_qube.domain.compliance import compute_compliance, denominator
from arch_qube.domain.profile import FrameworkProfile
from arch_qube.domain.rule import AiCheck, CheckType, Rule, RuleResult, Violation
from arch_qube.dto.scan_dto import AiStats
from arch_qube.mappers.ai_verdict_mapper import from_cache, parse_ai_response, to_cache
from arch_qube.repositories.ai_verdict_repository import AiVerdictRepository
from arch_qube.repositories.source_repository import SourceRepository
from arch_qube.services.ai_review_service import AiReviewService
from arch_qube.services.checks.review_prompt import build_file_prompt

# Default Claude model for semantic checks; override with --ai-model or ARCH_QUBE_AI_MODEL.
DEFAULT_MODEL = "claude-sonnet-5-5"
MODEL_ENV = "ARCH_QUBE_AI_MODEL"
_MAX_FILE_CHARS = 50_000


class AiReviewServiceImpl(AiReviewService):
    def __init__(self, verdicts: AiVerdictRepository, sources: SourceRepository) -> None:
        self._verdicts = verdicts
        self._sources = sources

    def review(self, source_root: Path, profile: FrameworkProfile, rules: list[Rule],
               changed_files: list[str] | None = None, api_key: str | None = None,
               model: str | None = None) -> tuple[list[RuleResult], AiStats]:
        stats = AiStats()
        key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")
        if not key or not self._verdicts.connect(key):
            return [], stats
        model_id = model or os.environ.get(MODEL_ENV) or DEFAULT_MODEL
        files = changed_files or self._sources.source_files(source_root, profile, include_excluded=True)
        applicable = [r for r in rules if r.ai_checks
                      and (not r.applies_to or profile.framework in r.applies_to)]
        return [self._review_rule(r, source_root, files, profile, model_id, stats) for r in applicable], stats

    def _review_rule(self, rule: Rule, root: Path, files: list[str], profile: FrameworkProfile,
                     model: str, stats: AiStats) -> RuleResult:
        violations: list[Violation] = []
        judged: set[str] = set()  # files the AI gave a verdict on
        for check in rule.ai_checks:
            if check.type != "semantic_review":
                continue
            for rel in files:
                content = self._reviewable(root, rel, profile)
                verdict = (None if content is None
                           else self._verdict(rule, check, rel, content, profile, model, stats))
                if verdict is not None:
                    judged.add(rel)
                    violations.extend(verdict)
        return _to_result(rule, violations, judged)

    def _reviewable(self, root: Path, rel: str, profile: FrameworkProfile) -> str | None:
        """The text of a file that is in a layer and not too large."""
        if profile.classify_file(rel) is None:
            return None
        content = self._sources.read_text(root, rel)
        return content if content is not None and len(content) <= _MAX_FILE_CHARS else None

    def _verdict(self, rule: Rule, check: AiCheck, rel: str, content: str, profile: FrameworkProfile,
                 model: str, stats: AiStats) -> list[Violation] | None:
        """None when the API call or its reply failed: skip the file, don't block the scan."""
        system, user = build_file_prompt(rule, check, rel, content, profile)
        cached = self._verdicts.find_cached(rule.id, model, system, user)
        if cached is not None:
            stats.cache_hits += 1
            return from_cache(cached, rel)
        try:
            reply = self._verdicts.ask(model, system, user)
            stats.api_calls += 1
            stats.files_analyzed += 1
            stats.input_tokens += reply.input_tokens
            stats.output_tokens += reply.output_tokens
            if reply.text is None:
                return None
            violations = parse_ai_response(reply.text, rel)
        except Exception:  # whatever the client raises: network, quota, refusal, malformed reply
            return None
        self._remember(rule.id, model, system, user, violations)
        return violations

    def _remember(self, rule_id: str, model: str, system: str, user: str, violations: list[Violation]) -> None:
        try:
            self._verdicts.save(rule_id, model, system, user, to_cache(violations))
        except (OSError, TypeError):
            pass  # an unwritable cache costs a repeat call next time, not this verdict


def _to_result(rule: Rule, violations: list[Violation], judged: set[str]) -> RuleResult:
    compliance = compute_compliance(rule.scoring_method, violations, judged)
    return RuleResult(
        rule_id=rule.id,
        rule_name=rule.name,
        category=rule.category,
        severity=rule.severity,
        weight=rule.weight,
        compliance=compliance if compliance is not None else 0.0,
        violations=violations,
        files_checked=len(denominator(violations, judged)),
        check_type=CheckType.AI,
        evaluated=compliance is not None,
        scoring_method=rule.scoring_method,
        scope=judged,
    )
