from __future__ import annotations
import re
from pathlib import Path

from arch_qube.core.source_sets import is_test_path
from arch_qube.domain.rule import AstCheck, Violation
from arch_qube.services.check_provider import CheckProvider
from arch_qube.services.checks.code_text import code_lines, uncommented
from arch_qube.services.checks.data_access import DataAccessPatterns
from arch_qube.services.checks.function_length import FunctionBody, functions
from arch_qube.services.checks.handler_contracts import read_handlers
from arch_qube.services.checks.http_handlers import axum_handlers
from arch_qube.services.checks.logic_points import logic_points
from arch_qube.services.checks.view_files import VIEWMODEL_FILE
from arch_qube.services.evidence.entities import entity_names
from arch_qube.services.scan_context import Check, Declined, Judged, ScanContext


class ContentCheckProviderImpl(CheckProvider):
    """Checks that read the code itself: rules 06, 16, 17, 19, 20. Each is deliberately narrow: three of
    them guard critical rules, where one finding fails the whole gate, so a false positive turns a
    repo's CI red for no reason. When a heuristic cannot tell, it does not report."""

    def checks(self) -> dict[str, Check]:
        return {
            "boundary_complexity": Check(
                _boundary_complexity, lambda c, _: set(c.content_files(c.profile.boundary_layers())),
                needs_layers=True),
            "no_db_in_service": Check(
                _data_access_in_service, lambda c, _: set(_service_files(c)),
                when_unlayered=Check(_data_access_outside_repository,
                                     lambda c, _: set(_outside_repository(c)))),
            "transaction_placement": Check(
                _transaction_placement, lambda c, chk: set(_transaction_files(c, chk)),
                needs_layers=True),
            "handlers_in_controller": Check(
                _handlers_in_controller,
                lambda c, _: c.where(lambda f: f.endswith(".rs") and not is_test_path(f))),
            "handler_contracts": Check(_handler_contracts, needs_layers=True),
        }


# ---------- 06 no-business-logic-in-boundary: boundary methods stay short ----------

def _boundary_complexity(ctx: ScanContext, check: AstCheck) -> list[Violation]:
    judge = _too_much_logic if ctx.profile.boundary_measure == "logic" else _too_long
    # ViewModels are where client logic is supposed to live (rule 06 is about the View), and a
    # build script is not application code.
    files = [f for f in ctx.content_files(ctx.profile.boundary_layers())
             if not VIEWMODEL_FILE.search("/" + f) and Path(f).name != "build.rs"]
    found = (judge(rel, fn, check) for rel, lines in ctx.code(files) for fn in functions(rel, lines))
    return [v for v in found if v is not None]


def _too_long(rel: str, fn: FunctionBody, check: AstCheck) -> Violation | None:
    max_lines = int(check.params.get("max_method_lines", 20))
    if len(fn.lines) <= max_lines:
        return None
    return Violation(rel, fn.line, f"{len(fn.lines)}-line method '{fn.name}' in boundary (max {max_lines})",
                     "Move the logic into the Service/ViewModel; keep the boundary to delegation.")


def _too_much_logic(rel: str, fn: FunctionBody, check: AstCheck) -> Violation | None:
    max_logic = int(check.params.get("max_logic_points", 6))
    points, hits = logic_points(fn.lines)
    if points <= max_logic:
        return None
    what = ", ".join(f"{k} x{v}" for k, v in sorted(hits.items()))
    return Violation(rel, fn.line,
                     f"Business logic in boundary method '{fn.name}': {points} logic points "
                     f"(max {max_logic}; {what})",
                     "Move the decisions, calculations and service calls into the "
                     "ViewModel; keep the View to drawing State and emitting Input.")


# ---------- 17 service-no-db: the service layer reaches data only through a repository ----------

def _service_files(ctx: ScanContext) -> list[str]:
    return ctx.content_files({"service"}, skip_wiring=False)


def _outside_repository(ctx: ScanContext) -> list[str]:
    return [f for f in ctx.files if not is_test_path(f) and not ctx.in_layers(f, {"repository", "dao"})]


def _data_access_in_service(ctx: ScanContext, check: AstCheck) -> list[Violation]:
    return _data_access(ctx, check, _service_files(ctx), "Database access in service layer")


def _data_access_outside_repository(ctx: ScanContext, check: AstCheck) -> list[Violation]:
    """Unlayered backend: every file that is not repository/dao and still queries is a violation."""
    return _data_access(ctx, check, _outside_repository(ctx),
                        "Database access outside a repository/dao layer (project has no layers)")


def _data_access(ctx: ScanContext, check: AstCheck, files: list[str], message: str) -> list[Violation]:
    patterns = DataAccessPatterns(check.params)
    return [Violation(rel, n, f"{message}: '{line.strip()[:80]}'",
                      "Move the query into a Repository and call it through its interface.")
            for rel, lines in ctx.code(files) for n, line in patterns.hits(lines)]


# ---------- 19 transaction-at-service: no transaction annotations outside the service ----------

def _transaction_files(ctx: ScanContext, check: AstCheck) -> list[str]:
    return ctx.content_files(set(check.params.get("forbidden_layers", ["controller"])), skip_wiring=False)


def _transaction_placement(ctx: ScanContext, check: AstCheck) -> list[Violation]:
    pats = [re.compile(re.escape(a) + r"\b") for a in check.params.get("annotations", [])]
    return [Violation(rel, n, f"Transaction boundary in '{ctx.profile.classify_file(rel)}': "
                              f"'{line.strip()[:80]}'",
                      "Put the transaction on the Service method that owns the unit of work.")
            for rel, lines in ctx.code(_transaction_files(ctx, check)) for n, line in code_lines(lines)
            if any(p.search(line) for p in pats)]


# ---------- 16 controller-service-repo-dao: web handlers must live in the controller layer ----------

def _handlers_in_controller(ctx: ScanContext, _check: AstCheck) -> list[Violation] | None:
    """Rust/axum only for now; other languages: not applicable (None, so the check is not counted
    as a pass it never made)."""
    if ".rs" not in ctx.profile.file_extensions or ctx.profile.category != "backend":
        return None
    files = [f for f in ctx.files
             if f.endswith(".rs") and not is_test_path(f) and not ctx.in_layers(f, {"controller"})]
    out: list[Violation] = []
    for rel, lines in ctx.code(files):
        handlers = axum_handlers(lines)
        if handlers:
            names = ", ".join(n for _, n in handlers[:5]) + (" …" if len(handlers) > 5 else "")
            out.append(Violation(rel, handlers[0][0],
                                 f"未分層的 HTTP handler:{len(handlers)} 個({names})不在 controller 層",
                                 "把 handler 移到 controller 層,業務邏輯移到 service(trait + impl/)"))
    return out


# ---------- 20 controller-uses-dto: handlers take and return DTOs, never an Entity ----------

def _handler_contracts(ctx: ScanContext, check: AstCheck) -> Judged | Declined:
    entities = entity_names(ctx, check.params)
    controllers = ctx.content_files({"controller"}, skip_wiring=False)
    handlers = {rel: h for rel, lines in ctx.code(controllers)
                if (h := read_handlers(rel, lines, entities, check.params)).has_handler}
    if not handlers:
        return _no_handlers(ctx, check, controllers)
    unknown = [rel for rel, h in handlers.items() if not h.exposed and not h.uses_dto]
    note = (f"{len(unknown)} of {len(handlers)} handler file(s) not judged, their signatures name neither a DTO nor "
            f"an Entity: {', '.join(unknown[:5])}" + (" …" if len(unknown) > 5 else ""))
    if len(unknown) == len(handlers):
        # Java's pattern takes any public method; without a web framework none of them is a handler.
        nobody_calls = _no_handlers(ctx, check, controllers)
        return nobody_calls if nobody_calls.not_applicable else Declined(note)
    return Judged([Violation(rel, line, f"Handler exposes the Entity '{name}' in its contract",
                             "Take and return a DTO; convert with a Mapper behind the controller.")
                   for rel, h in handlers.items() for line, name in h.exposed],
                  set(handlers) - set(unknown), [note] if unknown else [])


def _no_handlers(ctx: ScanContext, check: AstCheck, controllers: list[str]) -> Declined:
    web = re.compile("|".join(check.params["web_frameworks"]))
    files = [f for f in ctx.files if not is_test_path(f)]
    serving = next((rel for rel, lines in ctx.code(files) if web.search("\n".join(uncommented(rel, lines)))), None)
    if serving:
        return Declined(f"the project serves requests ({serving}) but no handler signature was recognised in "
                        f"its {len(controllers)} controller file(s)")
    return Declined(f"no request handlers: none of the {len(files)} source files uses a web or RPC framework",
                    not_applicable=bool(files))
