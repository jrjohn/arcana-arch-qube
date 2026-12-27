from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path

from arch_qube.domain.compliance import compute_compliance, denominator
from arch_qube.domain.layering import chain_layers, detected_layers, is_unlayered, unlayered_host_check
from arch_qube.domain.profile import FrameworkProfile
from arch_qube.domain.rule import PROJECT, AstCheck, Rule, RuleResult, Violation
from arch_qube.repositories.source_repository import SourceRepository
from arch_qube.services.check_provider import CheckProvider
from arch_qube.services.import_graph_service import ImportGraphService
from arch_qube.services.scan_context import Check, Declined, Judged, ScanContext
from arch_qube.services.static_scan_service import StaticScan, StaticScanService


@dataclass
class _Findings:
    """What a rule's checks came back with."""
    violations: list[Violation] = field(default_factory=list)
    scope: set[str] = field(default_factory=set)  # files judged
    ran: bool = False
    declined: list[Declined] = field(default_factory=list)  # checks that gave no verdict
    notes: list[str] = field(default_factory=list)
    unimplemented: list[str] = field(default_factory=list)

    def unique_violations(self) -> list[Violation]:
        unique: dict[tuple[str, int, str], Violation] = {}
        for v in self.violations:
            unique.setdefault((v.file, v.line, v.message), v)
        return list(unique.values())


class StaticScanServiceImpl(StaticScanService):
    def __init__(self, sources: SourceRepository, graphs: ImportGraphService,
                 providers: list[CheckProvider]) -> None:
        self._sources = sources
        self._graphs = graphs
        self._checks: dict[str, Check] = {}
        for provider in providers:
            self._checks.update(provider.checks())

    def check_names(self) -> frozenset[str]:
        return frozenset(self._checks)

    def scan(self, source_root: Path, profile: FrameworkProfile, rules: list[Rule],
             project_root: Path | None = None, junit: list[Path] | None = None) -> StaticScan:
        project_root = project_root or source_root
        if profile.needs_dir_names():
            profile.bind_dir_names(self._sources.dir_names(project_root, profile.exclude_dirs))
        graph = self._graphs.build(source_root, profile)  # once, shared by the import checks
        ctx = ScanContext(source_root, profile, graph.edges, project_root, self._sources,
                          self._sources.source_files(source_root, profile), junit)
        unlayered = is_unlayered(ctx.files, profile)
        results = [self._judge(ctx, rule, unlayered) for rule in rules
                   if not rule.applies_to or profile.framework in rule.applies_to]
        return StaticScan(results, len(ctx.files), self._graphs.describe_parsers(graph, profile))

    def _judge(self, ctx: ScanContext, rule: Rule, unlayered: bool) -> RuleResult:
        found = _Findings()
        host = unlayered_host_check(ctx.profile)
        for check in rule.ast_checks:
            if check.check not in self._checks:
                found.unimplemented.append(check.check)
            elif unlayered and check.check == host:
                _report_unlayered(ctx, found)
            else:
                _run(self._checks[check.check], ctx, check, unlayered, found)
        # the layer chain does not exist at all: 0 whatever the other checks say
        forced_zero = unlayered and any(c.check == host for c in rule.ast_checks)
        return _to_result(rule, found, forced_zero)


def _run(implementation: Check, ctx: ScanContext, check: AstCheck, unlayered: bool, found: _Findings) -> None:
    if unlayered and implementation.when_unlayered:
        implementation = implementation.when_unlayered
    elif unlayered and implementation.needs_layers:
        found.declined.append(Declined("the project has no recognisable layers"))
        return
    verdict = implementation.run(ctx, check)
    if isinstance(verdict, list):
        verdict = Judged(verdict, implementation.scope(ctx, check))
    if isinstance(verdict, Judged) and not (verdict.violations or verdict.scope):
        # It ran over zero files: no evidence either way (until 2026-12-09 this was 100%).
        verdict = implementation.if_empty(ctx, check) if implementation.if_empty else None
    if isinstance(verdict, Judged):
        found.violations.extend(verdict.violations)
        found.scope |= verdict.scope
        found.notes.extend(verdict.notes)
        found.ran = True
    else:
        found.declined.append(verdict or Declined("the check found no file to look at"))


def _report_unlayered(ctx: ScanContext, found: _Findings) -> None:
    chain = chain_layers(ctx.profile)
    names = "/".join(chain)
    found.violations.append(Violation(
        PROJECT, 0,
        f"未分層：找不到 {names} 任何一層 (no {names} layer "
        f"detected; found {sorted(detected_layers(ctx.files, ctx.profile)) or 'none'})",
        "Split the code into layers: " + " -> ".join(chain) + "."))
    found.scope.add(PROJECT)
    found.ran = True


def _to_result(rule: Rule, found: _Findings, forced_zero: bool) -> RuleResult:
    violations = found.unique_violations()
    compliance = compute_compliance(rule.scoring_method, violations, found.scope) if found.ran else None
    if forced_zero:
        compliance = 0.0
    not_applicable = (not found.ran and not found.unimplemented and bool(found.declined)
                      and all(d.not_applicable for d in found.declined))
    return RuleResult(
        rule_id=rule.id,
        rule_name=rule.name,
        category=rule.category,
        severity=rule.severity,
        weight=rule.weight,
        compliance=compliance if compliance is not None else 0.0,
        violations=violations,
        files_checked=len(denominator(violations, found.scope)),
        evaluated=compliance is not None,
        unimplemented_checks=found.unimplemented,
        not_applicable=not_applicable,
        reason="" if found.ran else "; ".join(dict.fromkeys(d.reason for d in found.declined)),
        notes=found.notes,
        scoring_method=rule.scoring_method,
        scope=found.scope,
        forced_zero=forced_zero,
    )
