"""Main scanner — orchestrates the static checks against loaded rules.

"AST" in names here (run_ast_scan, CheckType.AST, ast_checks) is historical: the checks read imports
with per-language regexes into an import graph and match file layout / content patterns. There is no
syntax tree. See docs/tree-sitter-migration.md."""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from arch_qube.profiles.loader import FrameworkProfile
from arch_qube.rules.models import AstCheck, Rule, RuleResult, CheckType, Violation
from arch_qube.scanners.import_graph import (
    ImportEdge,
    _is_rust_test,
    _is_test_file,
    build_import_graph,
    check_layer_direction,
    check_impl_import_restriction,
    check_swift_impl_references,
)
from arch_qube.scanners.file_structure import (
    check_impl_colocation,
    check_impl_naming,
    check_layer_exists,
)
from arch_qube.scanners import content_checks as cc
from arch_qube.scanners.readme_claims import check_readme_claims
from arch_qube.scoring.compliance import PROJECT, compute_compliance, denominator


@dataclass
class ScanContext:
    source_root: Path
    profile: FrameworkProfile
    edges: list[ImportEdge]
    project_root: Path  # the scanned path itself (source_root may be a sub-dir such as src/)
    files: list[str] = field(default_factory=list)  # every source file, relative to source_root
    junit: list[Path] | None = None  # --junit results: claims' tests must have run and passed

    def where(self, pred: Callable[[str], bool]) -> set[str]:
        return {f for f in self.files if pred(f)}


# A handler returns the violations it found, or None when its check cannot apply to this project
# (e.g. module boundaries in a project with no modules) — the rule is then "not evaluated".
Handler = Callable[[ScanContext, AstCheck], "list[Violation] | None"]

# Every check name a rule YAML may use, mapped to the code that performs it. A name missing from
# this table is NOT silently treated as "no violations": the rule is reported as not evaluated
# and excluded from the score (see RuleResult.evaluated).
HANDLERS: dict[str, Handler] = {
    "no_upward_imports": lambda c, _: check_layer_direction(c.edges, c.profile),
    "no_skip_imports": lambda c, _: check_layer_direction(c.edges, c.profile),
    "impl_import_only_di": lambda c, _: (
        check_impl_import_restriction(c.edges, c.profile, c.source_root)
        + (check_swift_impl_references(c.source_root, c.profile)
           if ".swift" in c.profile.file_extensions else [])),
    "impl_in_subdir": lambda c, _: check_impl_colocation(c.source_root, c.profile),
    "impl_naming_convention": lambda c, _: check_impl_naming(c.source_root, c.profile),
    "layer_dirs_exist": lambda c, _: check_layer_exists(c.source_root, c.profile),
    "handlers_in_controller": cc.check_handlers_in_controller,
    "boundary_uses_dto": cc.check_boundary_uses_dto,
    "boundary_complexity": cc.check_boundary_complexity,
    "test_dir_exists": cc.check_test_dir_exists,
    "view_no_service_import": cc.check_view_no_service_import,
    "navgraph_exists": cc.check_navgraph_exists,
    "no_db_in_service": cc.check_no_db_in_service,
    "transaction_placement": cc.check_transaction_placement,
    "module_public_api_only": cc.check_module_public_api_only,
    "readme_claims": lambda c, _: check_readme_claims(c.project_root, c.junit),
}



# ---------- scope: which files each check actually judges (the compliance denominator) ----------
# Until 2026-12-09 every rule divided by the number of files in the whole project, so a check that
# only reads the service layer was diluted by every view, test helper and config file.

def _import_visited(ctx: ScanContext, rel: str) -> bool:
    """Files build_import_graph reads (it skips test files)."""
    if _is_test_file(Path(rel).name):
        return False
    return not (ctx.profile.import_resolver == "rust_workspace" and _is_rust_test(rel))


def _in_layers(ctx: ScanContext, rel: str, layers: set[str] | None = None) -> bool:
    layer = ctx.profile.classify_specific(rel)
    return layer is not None and (layers is None or layer in layers)


def _content_scope(ctx: ScanContext, layers: set[str], skip_wiring: bool = True) -> set[str]:
    """Same filter as content_checks._layer_files."""
    return ctx.where(lambda f: not cc._is_test_path(f)
                     and not (skip_wiring and ctx.profile.is_wiring_file(f))
                     and _in_layers(ctx, f, layers))


def _scope_direction(ctx: ScanContext, _check: AstCheck) -> set[str]:
    return ctx.where(lambda f: _import_visited(ctx, f) and _in_layers(ctx, f)
                     and not ctx.profile.is_wiring_file(f))


def _scope_impl_import(ctx: ScanContext, _check: AstCheck) -> set[str]:
    return ctx.where(lambda f: _import_visited(ctx, f) and not ctx.profile.is_di_container(f))


def _scope_impl_naming(ctx: ScanContext, _check: AstCheck) -> set[str]:
    return ctx.where(lambda f: Path(f).parent.name == "impl")


def _scope_view(ctx: ScanContext, _check: AstCheck) -> set[str]:
    return ctx.where(lambda f: _import_visited(ctx, f) and _in_layers(ctx, f, {"presentation", "view"})
                     and not ctx.profile.is_wiring_file(f) and not cc._VIEWMODEL_FILE.search("/" + f))


def _scope_modules(ctx: ScanContext, _check: AstCheck) -> set[str]:
    roots = ctx.profile.module_roots or []
    return ctx.where(lambda f: _import_visited(ctx, f) and cc._module_of(f, roots) is not None)


def _scope_handlers(ctx: ScanContext, _check: AstCheck) -> set[str]:
    return ctx.where(lambda f: f.endswith(".rs") and not cc._is_test_path(f))


Scope = Callable[[ScanContext, AstCheck], "set[str]"]
_WHOLE_PROJECT: Scope = lambda c, _: {PROJECT}

SCOPES: dict[str, Scope] = {
    "no_upward_imports": _scope_direction,
    "no_skip_imports": _scope_direction,
    "impl_import_only_di": _scope_impl_import,
    "impl_in_subdir": lambda c, _: c.where(lambda f: not c.profile.is_wiring_file(f)),
    "impl_naming_convention": _scope_impl_naming,
    "layer_dirs_exist": _WHOLE_PROJECT,
    "test_dir_exists": _WHOLE_PROJECT,
    "navgraph_exists": _WHOLE_PROJECT,
    "handlers_in_controller": _scope_handlers,
    "boundary_uses_dto": lambda c, _: _content_scope(c, cc._boundary_layers(c)),
    "boundary_complexity": lambda c, _: _content_scope(c, cc._boundary_layers(c)),
    "view_no_service_import": _scope_view,
    "no_db_in_service": lambda c, _: _content_scope(c, {"service"}, skip_wiring=False),
    "transaction_placement": lambda c, chk: _content_scope(
        c, set(chk.params.get("forbidden_layers", ["controller"])), skip_wiring=False),
    "module_public_api_only": _scope_modules,
    "readme_claims": _WHOLE_PROJECT,
}


def _scope_db_outside_repository(ctx: ScanContext) -> set[str]:
    return ctx.where(lambda f: not cc._is_test_path(f)
                     and ctx.profile.classify_specific(f) not in {"repository", "dao"})


# Checks that only mean something when files are classified into layers. In a backend project with
# no recognisable layers they find nothing to look at and used to report "0 violations" = 100%
# (2026-11-16: a flat crate with raw SQL in db.rs scored 100 PASS). They are "not evaluated" then.
_LAYER_DEPENDENT = {
    "no_upward_imports", "no_skip_imports", "impl_import_only_di", "impl_in_subdir",
    "boundary_uses_dto", "boundary_complexity", "view_no_service_import",
    "transaction_placement", "module_public_api_only",
}
_BACKEND_CHAIN = ("controller", "service", "repository", "dao")


def chain_layers(profile: FrameworkProfile) -> tuple[str, ...]:
    """Layers a project of this kind must have at least one file in to count as layered.
    Backend: the controller/service/repository/dao chain. Embedded: the profile's own non-shared
    layers (esp32: service, driver) -- everything else in main/ is the shared core layer, so a
    flat main/*.c firmware classifies every file as core and used to pass every layer rule
    (2026-11-23: iNAPLink, 5,900 lines of flat C, 90/100). Clients (web/mobile/desktop): likewise
    the profile's non-shared layers -- presentation/domain/data for the MVVM clients, the
    view/viewmodel/service/repository/... chain for rust-desktop. A flat client puts every file in
    the shared core layer (or none) and used to get every layer rule for free."""
    if profile.category == "backend":
        return _BACKEND_CHAIN
    return tuple(l.name for l in profile.layers if not l.is_shared)


def detected_backend_layers(source_root: Path, profile: FrameworkProfile) -> set[str]:
    """Chain layers (see chain_layers) that at least one source file is classified into."""
    chain = chain_layers(profile)
    found: set[str] = set()
    for ext in profile.file_extensions:
        for fpath in profile.source_files(source_root, ext):
            layer = profile.classify_specific(str(fpath.relative_to(source_root)))
            if layer in chain:
                found.add(layer)
    return found


def is_unlayered(source_root: Path, profile: FrameworkProfile) -> bool:
    """A project in which no file is classified into any chain layer is not layered at all.
    (Fewer-than-two would also catch the single-layer fixtures that content rules are tested on.)"""
    return bool(chain_layers(profile)) and not detected_backend_layers(source_root, profile)


def unlayered_host_check(profile: FrameworkProfile) -> str:
    """The check that reports "unlayered" and scores its rule 0. Backend: rule #16's
    layer_dirs_exist. Embedded has no rule #16, so the common layer-direction rule carries it --
    Clients likewise (their rule #16 is backend-only) --
    otherwise every layer rule would be NOT EVALUATED and a flat project would score higher
    than a layered one with a single violation."""
    return "layer_dirs_exist" if profile.category == "backend" else "no_upward_imports"


def run_ast_scan(
    source_root: Path,
    profile: FrameworkProfile,
    rules: list[Rule],
    project_root: Path | None = None,
    junit: list[Path] | None = None,
) -> list[RuleResult]:
    """Run all AST-based checks and return results per rule."""
    results: list[RuleResult] = []
    profile.bind_project(project_root or source_root)

    files = [str(f.relative_to(source_root))
             for ext in profile.file_extensions for f in profile.source_files(source_root, ext)]

    # Build import graph once — shared across import-based rules
    ctx = ScanContext(source_root, profile, build_import_graph(source_root, profile),
                      project_root or source_root, files, junit)
    unlayered = is_unlayered(source_root, profile)
    host_check = unlayered_host_check(profile)

    for rule in rules:
        # Skip rules that don't apply to this framework
        if rule.applies_to and profile.framework not in rule.applies_to:
            continue

        violations: list[Violation] = []
        scope: set[str] = set()
        ran = 0
        declined = 0
        unimplemented: list[str] = []

        for check in rule.ast_checks:
            handler = HANDLERS.get(check.check)
            if handler is None:
                unimplemented.append(check.check)
                continue
            if unlayered and check.check == host_check:
                chain = chain_layers(profile)
                violations.append(Violation(
                    file=PROJECT, line=0,
                    message=f"未分層：找不到 {'/'.join(chain)} 任何一層 (no {'/'.join(chain)} layer "
                            f"detected; found {sorted(detected_backend_layers(source_root, profile)) or 'none'})",
                    suggestion="Split the code into layers: " + " -> ".join(chain) + ".",
                    check_type=CheckType.AST))
                scope.add(PROJECT)
                ran += 1
                continue
            if unlayered and check.check in _LAYER_DEPENDENT:
                declined += 1  # nothing is classified into layers: this check would look at nothing
                continue
            if unlayered and check.check == "no_db_in_service":
                found = cc.check_db_outside_repository(ctx, check)
                check_scope = _scope_db_outside_repository(ctx)
            else:
                found = handler(ctx, check)
                check_scope = SCOPES[check.check](ctx, check)
            if found is None:  # the check does not apply to this project (e.g. it has no modules)
                declined += 1
                continue
            if not found and not check_scope:
                # It ran over zero files: no evidence either way (2026-12-09: used to be 100%).
                declined += 1
                continue
            violations.extend(found)
            scope |= check_scope
            ran += 1

        # Deduplicate violations by (file, line, message)
        seen = set()
        unique_violations = []
        for v in violations:
            key = (v.file, v.line, v.message)
            if key not in seen:
                seen.add(key)
                unique_violations.append(v)

        forced_zero = unlayered and any(c.check == host_check for c in rule.ast_checks)
        compliance = compute_compliance(rule.scoring_method, unique_violations, scope) if ran else None
        if forced_zero:
            compliance = 0.0  # the layer chain does not exist at all

        results.append(RuleResult(
            rule_id=rule.id,
            rule_name=rule.name,
            category=rule.category,
            severity=rule.severity,
            weight=rule.weight,
            compliance=compliance if compliance is not None else 0.0,
            violations=unique_violations,
            files_checked=len(denominator(unique_violations, scope)),
            check_type=CheckType.AST,
            evaluated=compliance is not None,
            unimplemented_checks=unimplemented,
            not_applicable=ran == 0 and declined > 0,
            scoring_method=rule.scoring_method,
            scope=scope,
            forced_zero=forced_zero,
        ))

    return results
