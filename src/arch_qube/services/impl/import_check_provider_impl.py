from __future__ import annotations
from pathlib import Path

from arch_qube.core.source_sets import is_test_file
from arch_qube.domain.import_graph import ImportEdge
from arch_qube.domain.profile import FrameworkProfile
from arch_qube.domain.rule import AstCheck, Violation
from arch_qube.services.check_provider import CheckProvider
from arch_qube.services.checks import impl_names
from arch_qube.services.checks.modules import may_use, module_of
from arch_qube.services.checks.view_files import VIEWMODEL_FILE, is_business_service
from arch_qube.services.evidence.screens import why_no_screens
from arch_qube.services.scan_context import Check, Declined, ScanContext

# An Entity is something that lives in an entity/ or entities/ package. Matching the class name
# instead flagged Spring's ResponseEntity in every controller (7 of 11 hits in arcana-cloud-springboot).
_ENTITY_DIRS = {"entity", "entities"}
_VIEW_LAYERS = {"presentation", "view"}


class ImportCheckProviderImpl(CheckProvider):
    """Checks that read the import graph: rules 01, 03, 05, 11, 12, 16, 18, 21, 22."""

    def checks(self) -> dict[str, Check]:
        direction = Check(_layer_direction, _scope_direction, needs_layers=True)
        return {
            "no_upward_imports": direction,
            "no_skip_imports": direction,
            "impl_import_only_di": Check(_impl_only_in_di, _scope_impl_import, needs_layers=True),
            "boundary_uses_dto": Check(_boundary_uses_dto, _scope_boundary, needs_layers=True),
            "view_no_service_import": Check(_view_no_service, _scope_view, if_empty=why_no_screens),
            "module_public_api_only": Check(_module_public_api, _scope_modules),
        }


# ---------- 01 layer-direction ----------

def _layer_direction(ctx: ScanContext, _check: AstCheck) -> list[Violation]:
    p = ctx.profile
    return [Violation(e.source_file, e.line,
                      f"Layer violation: '{e.source_layer}' imports from '{e.target_layer}' "
                      f"via '{e.target_import}'",
                      f"'{e.source_layer}' can only depend on: "
                      f"{p.allowed_dependencies.get(e.source_layer, [])}")
            for e in ctx.edges if _breaks_direction(e, p)]


def _breaks_direction(e: ImportEdge, profile: FrameworkProfile) -> bool:
    if e.source_layer is None or e.target_layer is None or e.source_layer == e.target_layer:
        return False
    # DI container / wiring files can import from any layer
    if profile.is_wiring_file(e.source_file) or profile.is_allowed_dependency(e.source_layer, e.target_layer):
        return False
    # a LOWER layer implementing an upper layer's interface (dependency inversion) is fine
    return not (e.target_layer in profile.dip_ports and not impl_names.is_impl_target(e.target_import)
                and profile.is_below(e.source_layer, e.target_layer))


def _scope_direction(ctx: ScanContext, _check: AstCheck) -> set[str]:
    return ctx.where(lambda f: ctx.import_visited(f) and ctx.in_layers(f)
                     and not ctx.profile.is_wiring_file(f))


# ---------- 03 impl-import-restriction: only the composition root names an implementation ----------

def _impl_only_in_di(ctx: ScanContext, _check: AstCheck) -> list[Violation]:
    out = [Violation(e.source_file, e.line, f"Direct import of implementation: '{e.target_import}'",
                     "Import the interface instead. Only DI container should wire Impl.")
           for e in ctx.edges if _imports_foreign_impl(ctx, e)]
    return out + (_swift_impl_references(ctx) if ".swift" in ctx.profile.file_extensions else [])


def _imports_foreign_impl(ctx: ScanContext, e: ImportEdge) -> bool:
    if not impl_names.names_impl(e.target_import) or ctx.profile.is_di_container(e.source_file):
        return False
    # An implementation may include its OWN header/declaration (FooImpl.cpp -> impl/FooImpl.hpp),
    # never another implementation. Until 2026-11-24 any source file with "impl" in its path was
    # exempt wholesale, so FooImpl including BarImpl -- the exact coupling this rule exists to
    # catch -- was never reported.
    if impl_names.is_own_declaration(e.source_file, e.target_import):
        return False
    # An implementation's private helpers (impl/mongo/document, impl/mybatis/mapper, a library's
    # org.quartz.impl.matchers) are not other implementations: only an import NAMED *Impl counts
    # when the importer is itself inside an impl/ package.
    if impl_names.in_impl_dir(e.source_file) and not impl_names.named_impl(e.target_import):
        return False
    return not _is_part_of_same_rust_impl(ctx, e)


def _is_part_of_same_rust_impl(ctx: ScanContext, e: ImportEdge) -> bool:
    impl_type = impl_names.rust_impl_type(e.source_file, e.target_import)
    if impl_type is None:
        return False
    text = ctx.sources.read_text(ctx.source_root, e.source_file)
    return text is not None and impl_names.rust_extends_impl(e.source_file, e.target_import, impl_type, text)


def _swift_impl_references(ctx: ScanContext) -> list[Violation]:
    """A Swift target is one module: files never import each other, so the import graph cannot see
    a view model using `OfflineFirstUserRepositoryImpl`. Until 0.5.7 the rule still reported
    "evaluated, 100%" for ios. Here every reference to a type named *Impl outside the composition
    root and outside the file that declares that type is a violation."""
    out: list[Violation] = []
    for rel in ctx.files:
        if (not rel.endswith(".swift") or is_test_file(Path(rel).name)
                or ctx.profile.is_di_container(rel) or "/tests/" in "/" + rel.lower()):
            continue
        text = ctx.sources.read_text(ctx.source_root, rel) or ""
        out.extend(Violation(rel, line, f"Non-DI file references implementation {name}",
                             "Depend on the protocol; only the composition root (DI) may name "
                             "a concrete *Impl.")
                   for line, name in impl_names.swift_impl_references(text))
    return out


def _scope_impl_import(ctx: ScanContext, _check: AstCheck) -> set[str]:
    return ctx.where(lambda f: ctx.import_visited(f) and not ctx.profile.is_di_container(f))


# ---------- 05 dto-entity-separation: boundary must not import Entity classes ----------

def _boundary_uses_dto(ctx: ScanContext, _check: AstCheck) -> list[Violation]:
    boundary = ctx.profile.boundary_layers()
    return [Violation(e.source_file, e.line,
                      f"Boundary '{e.source_layer}' imports an Entity: '{e.target_import}'",
                      "Expose a DTO and convert with a Mapper; keep Entities behind the service layer.")
            for e in ctx.edges
            if e.source_layer in boundary and not ctx.profile.is_wiring_file(e.source_file)
            and _ENTITY_DIRS & set(e.target_import.lower().split("/"))]


def _scope_boundary(ctx: ScanContext, _check: AstCheck) -> set[str]:
    return set(ctx.content_files(ctx.profile.boundary_layers()))


# ---------- 12 view-no-service: views reach services only through a ViewModel ----------

def _view_no_service(ctx: ScanContext, _check: AstCheck) -> list[Violation]:
    return [Violation(e.source_file, e.line,
                      f"View imports a domain/data service directly: '{e.target_import}'",
                      "Call the service from the ViewModel and bind the view to its outputs.")
            for e in ctx.edges
            if e.source_layer in _VIEW_LAYERS and not ctx.profile.is_wiring_file(e.source_file)
            and not VIEWMODEL_FILE.search("/" + e.source_file)
            # Only domain/data services count: a UI service in core/ (toast, navigation) is fine.
            and e.target_layer in ("domain", "data", "service") and is_business_service(e.target_import)]


def _scope_view(ctx: ScanContext, _check: AstCheck) -> set[str]:
    return ctx.where(lambda f: ctx.import_visited(f) and ctx.in_layers(f, _VIEW_LAYERS)
                     and not ctx.profile.is_wiring_file(f) and not VIEWMODEL_FILE.search("/" + f))


# ---------- 22 module-boundary: modules meet only through each other's public surface ----------

def _module_public_api(ctx: ScanContext, check: AstCheck) -> list[Violation] | Declined:
    roots = ctx.profile.module_roots
    if len({module_of(f, roots) for f in ctx.files} - {None}) < 2:
        return _nothing_to_keep_apart(ctx, check)
    public = ctx.profile.module_public or ["index", "public-api", "api/"]
    out = []
    for e in ctx.edges:
        src, tgt = module_of(e.source_file, roots), module_of(e.target_import, roots)
        if src and tgt and src != tgt and not may_use(e.target_import, tgt, public):
            out.append(Violation(
                e.source_file, e.line,
                f"Module '{src}' reaches into '{tgt}' internals: '{e.target_import}'",
                f"Expose what is needed from '{tgt}' through its public API ({', '.join(public)})."))
    return out


def _nothing_to_keep_apart(ctx: ScanContext, check: AstCheck) -> Declined:
    if not ctx.files:
        return Declined("the scan found no source file")
    roots = sorted({*ctx.profile.module_roots, *check.params.get("usual_roots", [])})
    modules = sorted({m for f in ctx.files if (m := module_of(f, roots))})
    if len(modules) > 1:
        return Declined(f"the project has modules ({', '.join(modules[:3])}) that profile "
                        f"'{ctx.profile.framework}' does not declare under modules.roots")
    return Declined(f"{len(modules)} module(s) under {', '.join(roots)} in {len(ctx.files)} source files: "
                    "no second one to keep apart", not_applicable=True)


def _scope_modules(ctx: ScanContext, _check: AstCheck) -> set[str]:
    return ctx.where(lambda f: ctx.import_visited(f)
                     and module_of(f, ctx.profile.module_roots) is not None)
