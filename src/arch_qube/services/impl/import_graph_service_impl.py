from __future__ import annotations
from pathlib import Path
from typing import Any

from arch_qube.core.source_sets import in_test_dir, is_rust_test, is_test_file
from arch_qube.domain.import_graph import ImportEdge, ImportGraph
from arch_qube.domain.profile import FrameworkProfile
from arch_qube.repositories.source_repository import SourceRepository
from arch_qube.services.import_graph_service import ImportGraphService
from arch_qube.services.parsing import line_imports
from arch_qube.services.parsing.c_headers import CHeaderResolver
from arch_qube.services.parsing.import_targets import normalize_target
from arch_qube.services.parsing.rust_use import RustModuleResolver, use_statements
from arch_qube.services.parsing.tree_sitter_imports import extract_imports, mode_for_ext


class ImportGraphServiceImpl(ImportGraphService):
    def __init__(self, sources: SourceRepository) -> None:
        self._sources = sources

    def build(self, source_root: Path, profile: FrameworkProfile) -> ImportGraph:
        graph = ImportGraph()
        rust_ws = profile.import_resolver == "rust_workspace"
        crates = self._sources.rust_crate_sources(source_root) if rust_ws else {}
        files = self._sources.source_files(source_root, profile)
        headers = CHeaderResolver(files, profile)
        for rel in files:
            # Test/spec/mock files legitimately import Impl. Gradle/Xcode test source sets
            # (src/test/, src/androidTest/, FooTests/) hold JUnit-named files (FooTest.kt) that
            # the file-name markers miss.
            if is_test_file(Path(rel).name) or (rust_ws and is_rust_test(rel)) or in_test_dir(rel):
                continue
            if rust_ws and rel.endswith(".rs"):
                imports = self._rust_imports(source_root, rel, crates, graph)
            else:
                imports = self._file_imports(source_root, rel, profile, graph, headers)
            source_layer = profile.classify_specific(rel)
            # classify_specific for the target too: Go imports a package (a directory, no trailing
            # slash), and the go profile lists the shared domain layer first — together they left
            # internal/domain/{service,dao,repository} unclassified or "domain", so only 3% of
            # arcana-cloud-go's internal import edges were ever checked.
            graph.edges.extend(ImportEdge(rel, target, source_layer, profile.classify_specific(target), line)
                               for line, target in imports)
        return graph

    def describe_parsers(self, graph: ImportGraph, profile: FrameworkProfile) -> dict[str, dict[str, Any]]:
        out: dict[str, dict[str, Any]] = {}
        for ext in profile.file_extensions:
            stats = graph.parse_stats.get(ext, {"tree_sitter": 0, "regex": 0})
            mode = mode_for_ext(ext)
            if stats["regex"] and stats["tree_sitter"]:
                mode += f"; {stats['regex']} file(s) fell back to regex"
            out[ext] = {"mode": mode, "files": stats}
        return out

    def _file_imports(self, root: Path, rel: str, profile: FrameworkProfile,
                      graph: ImportGraph, headers: CHeaderResolver) -> list[tuple[int, str]]:
        """Imports come from the tree-sitter syntax tree when the grammar loads (comments, strings
        and multi-line imports handled); otherwise from the profile's line regex."""
        text = self._sources.read_text(root, rel)
        if text is None:
            return []
        path = Path(rel)
        found = extract_imports(path.suffix, text)
        graph.record(path.suffix, found is not None)
        if found is not None:
            # A barrel re-exporting its own sub-modules (`export * from './impl/x'` in index.ts) is
            # module structure, not a dependency -- the same exemption Rust's `pub use child::X` has.
            raw = [(i.line, i.target) for i in found
                   if not (path.stem == "index" and i.is_reexport and i.target.startswith("./"))]
        elif path.suffix == ".go":
            raw = line_imports.go_imports(text.splitlines())
        else:
            raw = line_imports.by_pattern(profile.import_pattern, text.splitlines())
        if path.suffix == ".go":  # used as written: no relative / dotted-name resolution
            return raw
        return [(line, headers.resolve(rel, t) or normalize_target(t, root / rel, profile.source_roots))
                for line, t in raw]

    def _rust_imports(self, root: Path, rel: str, crates: dict[str, str],
                      graph: ImportGraph) -> list[tuple[int, str]]:
        """Brace groups are expanded (`use a::{B, c::D}` is two imports), so an item-level layer can
        tell `MenuLocation` from `MenuRegistry` in the same group. #[cfg(test)] items are skipped:
        the inline test module wires concrete types on purpose."""
        lines = self._sources.read_code_lines(root, rel)
        if lines is None:
            return []
        statements, from_tree = use_statements(lines)
        graph.record(".rs", from_tree)
        resolver = RustModuleResolver(Path(rel).as_posix(), crates, lambda module: (
            self._sources.is_file(root, module + ".rs") or self._sources.is_dir(root, module)))
        return [(s.line, target) for s in statements for p in s.paths
                if (target := resolver.resolve(p, s.is_pub)) is not None]
