"""What a check is given, and how a check describes itself."""
from __future__ import annotations
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from arch_qube.core.source_sets import is_rust_test, is_test_file, is_test_path
from arch_qube.domain.import_graph import ImportEdge
from arch_qube.domain.profile import FrameworkProfile
from arch_qube.domain.rule import PROJECT, AstCheck, Violation
from arch_qube.repositories.source_repository import SourceRepository


@dataclass
class ScanContext:
    source_root: Path
    profile: FrameworkProfile
    edges: list[ImportEdge]
    project_root: Path  # the scanned path itself (source_root may be a sub-dir such as src/)
    sources: SourceRepository
    files: list[str] = field(default_factory=list)  # every source file, relative to source_root
    junit: list[Path] | None = None  # --junit results: claims' tests must have run and passed

    def where(self, pred: Callable[[str], bool]) -> set[str]:
        return {f for f in self.files if pred(f)}

    def in_layers(self, rel: str, layers: set[str] | None = None) -> bool:
        """Is the file in one of these layers (None: in any layer)? classify_specific, not
        classify_file: the go profile lists the shared `domain` layer first, so
        internal/domain/service/x.go would be domain and the service checks would never see it."""
        layer = self.profile.classify_specific(rel)
        return layer is not None and (layers is None or layer in layers)

    def import_visited(self, rel: str) -> bool:
        """Files the import graph reads (it skips test files)."""
        if is_test_file(Path(rel).name):
            return False
        return not (self.profile.import_resolver == "rust_workspace" and is_rust_test(rel))

    def content_files(self, layers: set[str], skip_wiring: bool = True) -> list[str]:
        """Non-test files in the given layers.

        skip_wiring=False for content rules that look for forbidden text: a query in a service
        crate's lib.rs is still in the service layer, whatever the profile says about lib.rs
        (one planted there went unseen on 2026-10-02)."""
        return [f for f in self.files
                if not is_test_path(f) and not (skip_wiring and self.profile.is_wiring_file(f))
                and self.in_layers(f, layers)]

    def code(self, files: list[str]) -> Iterator[tuple[str, list[str]]]:
        """(relative path, lines) for each file that can be read."""
        for rel in files:
            lines = self.sources.read_code_lines(self.source_root, rel)
            if lines is not None:
                yield rel, lines


@dataclass(frozen=True)
class Declined:
    """The check gives no verdict, and says why.

    not_applicable=True is a claim that needs EVIDENCE from the project (no UI file anywhere, fewer
    than two modules): the reason must state it. Everything else -- nothing recognised, no file in
    scope, a language the check cannot read -- leaves the rule NOT EVALUATED."""
    reason: str
    not_applicable: bool = False


@dataclass(frozen=True)
class Judged:
    """A verdict that names its own scope, and what the check did not look at."""
    violations: list[Violation]
    scope: set[str]
    notes: list[str] = field(default_factory=list)


# A handler returns the violations it found (the Check's scope then says which files were judged), a
# Judged that carries its scope, or Declined / None (no reason to give) when it has no verdict.
Handler = Callable[[ScanContext, AstCheck], "list[Violation] | Judged | Declined | None"]
# Which files the check judges: the compliance denominator. Until 2026-12-09 every rule divided by
# the number of files in the whole project, so a check that only reads the service layer was diluted
# by every view, test helper and config file.
Scope = Callable[[ScanContext, AstCheck], "set[str]"]


def whole_project(_ctx: ScanContext, _check: AstCheck) -> set[str]:
    return {PROJECT}


@dataclass(frozen=True)
class Check:
    run: Handler
    scope: Scope = whole_project
    # Only means something when files are classified into layers. In a project with no recognisable
    # layers such a check finds nothing to look at and used to report "0 violations" = 100%
    # (2026-11-16: a flat crate with raw SQL in db.rs scored 100 PASS). It is "not evaluated" then.
    needs_layers: bool = False
    # Asked when the check judged no file: is there proof that it does not apply?
    if_empty: "Callable[[ScanContext, AstCheck], Declined | None] | None" = None
    # Runs instead of this one when the project has no layers.
    when_unlayered: "Check | None" = None
