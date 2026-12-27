from __future__ import annotations
import re
from pathlib import Path

from arch_qube.core.source_sets import is_test_path
from arch_qube.domain.rule import PROJECT, AstCheck, Violation
from arch_qube.services.check_provider import CheckProvider
from arch_qube.services.checks.impl_names import breaks_impl_naming, is_impl_file_name
from arch_qube.services.checks.view_files import NAV_FILE
from arch_qube.services.evidence.screens import has_ui_type
from arch_qube.services.scan_context import Check, Declined, ScanContext

_TEST_DIR_NAMES = {"test", "tests", "__tests__", "spec", "specs", "androidtest", "unittest",
                   "integrationtest", "testing"}
_TEST_FILE = re.compile(
    r"(\.spec\.|\.test\.|_test\.(go|py|rs|cpp|c)$|^test_.*\.py$|Tests?\.(java|kt|swift|cs)$|"
    r"Test\.(cpp|hpp)$|test_.*\.(cpp|c)$)")
_TEST_SEARCH_DEPTH = 8
_RUST_HEAD_CHARS = 200_000


class StructureCheckProviderImpl(CheckProvider):
    """Checks that read file and directory names: rules 02, 04, 08, 14, 16."""

    def checks(self) -> dict[str, Check]:
        return {
            "impl_in_subdir": Check(
                _impl_in_subdir, lambda c, _: c.where(lambda f: not c.profile.is_wiring_file(f)),
                needs_layers=True),
            "impl_naming_convention": Check(_impl_naming, lambda c, _: c.where(_in_impl), if_empty=_no_implementations),
            "layer_dirs_exist": Check(_layer_dirs_exist),
            "test_dir_exists": Check(_test_dir_exists),
            "navgraph_exists": Check(_navgraph_exists),
        }


# ---------- 02 interface-impl-colocation ----------

def _impl_in_subdir(ctx: ScanContext, _check: AstCheck) -> list[Violation]:
    base = str(ctx.source_root).lower()
    return [Violation(f, 1, f"Implementation file '{Path(f).name}' is not inside an impl/ subdirectory",
                      "Move to the impl/ subdirectory of the interface's directory")
            for f in ctx.files
            if is_impl_file_name(Path(f).stem) and "impl" not in f"{base}/{Path(f).parent}".lower()
            and not ctx.profile.is_wiring_file(f)]


# ---------- 04 impl-naming ----------

def _in_impl(rel: str) -> bool:
    return Path(rel).parent.name == "impl"


def _impl_naming(ctx: ScanContext, _check: AstCheck) -> list[Violation]:
    return [Violation(f, 1, f"File in impl/ directory but name '{Path(f).stem}' doesn't end with 'Impl'",
                      f"Rename to '{Path(f).stem}Impl{Path(f).suffix}' or move out of impl/")
            for f in ctx.files if _in_impl(f) and breaks_impl_naming(Path(f).stem)]


def _no_implementations(ctx: ScanContext, _check: AstCheck) -> Declined | None:
    named = next((f for f in ctx.files if is_impl_file_name(Path(f).stem)), None)
    if named:
        return Declined(f"implementations exist ({named}) but none in an impl/ directory")
    return Declined(f"none of the {len(ctx.files)} source files is in an impl/ directory or named *Impl",
                    not_applicable=bool(ctx.files))


# ---------- 16 controller-service-repo-dao: every layer has a directory ----------

def _layer_dirs_exist(ctx: ScanContext, _check: AstCheck) -> list[Violation]:
    return [Violation(PROJECT, 0, f"Layer directory not found: '{l.name}' (expected at {l.paths})",
                      f"Create directory for the '{l.name}' layer")
            for l in ctx.profile.layers
            if not l.is_shared and not any(ctx.sources.has_layer_dir(ctx.source_root, p) for p in l.paths)]


# ---------- 08 test-coverage: a test suite exists ----------

def _test_dir_exists(ctx: ScanContext, _check: AstCheck) -> list[Violation]:
    if any(_is_test_evidence(ctx, rel) for rel in ctx.sources.project_paths(ctx.project_root)):
        return []
    return [Violation(PROJECT, 0, "No test directory or test files found",
                      "Add a test suite (tests/, src/test, *Tests target, *_test.go, *.spec.ts ...).")]


def _is_test_evidence(ctx: ScanContext, rel: str) -> bool:
    root, sources = ctx.project_root, ctx.sources
    parts = rel.split("/")
    name = parts[-1]
    if len(parts) > _TEST_SEARCH_DEPTH:
        return False
    if name.lower() in _TEST_DIR_NAMES or name.endswith("Tests"):
        if sources.is_dir(root, rel):
            return True
    if _TEST_FILE.search(name) and sources.is_file(root, rel):
        return True
    return (name.endswith(".rs") and sources.is_file(root, rel)
            and "#[cfg(test)]" in (sources.read_text(root, rel) or "")[:_RUST_HEAD_CHARS])


# ---------- 14 navgraph-typesafe: a navigation graph / route table exists ----------

def _navgraph_exists(ctx: ScanContext, _check: AstCheck) -> list[Violation] | Declined:
    # A headless core library (no View / Activity anywhere) has no screens to navigate between:
    # not applicable, rather than a violation. One UI type anywhere makes it an app again.
    if not has_ui_type(ctx):
        return Declined("no screens to navigate between: no source file declares a UI type", not_applicable=True)
    # the whole relative path counts: vue keeps its routes in src/router/index.ts
    if any(NAV_FILE.search(rel) and not is_test_path(rel) and ctx.sources.is_file(ctx.project_root, rel)
           for rel in ctx.sources.project_paths(ctx.project_root)):
        return []
    return [Violation(PROJECT, 0, "No navigation graph / route definition file found",
                      "Define routes in one typed NavGraph/route table instead of string literals.")]

