"""A framework profile: which path is which layer, and what each layer may depend on."""
from __future__ import annotations
from collections.abc import Iterable
from dataclasses import dataclass, field
from fnmatch import fnmatch
from functools import lru_cache
from pathlib import PurePosixPath
import re

from arch_qube.domain.project_settings import ProjectSettings

_BOUNDARY = {"backend": {"controller"}, "client": {"presentation", "view"}}

@lru_cache(maxsize=None)
def _segment_glob(path: str) -> re.Pattern[str]:
    """A layer path with `*` (one directory-name fragment, never crossing "/"), anchored at a
    directory boundary; each globbed segment is a capture group. "*-rest/" matches
    ".../demo-rest/x" and ".../arcana-rest/x" but not ".../demo-rest-old/x"."""
    parts = []
    for seg in path.split("/"):
        if "*" in seg:
            parts.append("(" + re.escape(seg).replace(r"\*", "[^/]*") + ")")
        else:
            parts.append(re.escape(seg))
    return re.compile("/" + "/".join(parts))


def path_matches(probe: str, path: str, local_dirs: frozenset[str] | None = None) -> bool:
    """probe is "/" + a relative path. A plain layer path is a substring match at a directory
    boundary (as always); one containing `*` is a segment glob — so a profile can recognise a
    workspace crate / module by its role ("*-rest/", "*Data/") instead of a template's literal
    name ("arcana-rest/", "ArcanaData/"), and a product renamed from the template classifies
    identically.

    A globbed segment names one of the project's OWN directories: when the scan knows them
    (local_dirs), a segment that is not one of them does not match. Otherwise "*Data/" would read
    `import SwiftData` / `import CoreData` as the iOS data layer."""
    if "*" not in path:
        return "/" + path in probe
    for m in _segment_glob(path).finditer(probe):
        if local_dirs is None or all(g in local_dirs for g in m.groups()):
            return True
    return False


@dataclass
class LayerDef:
    name: str
    paths: list[str]
    is_shared: bool = False
    # Item-level layer: a target matches only if its LAST path segment is one of these names (as
    # well as one of `paths`). Lets a layer own a few data types of a module that also holds
    # services — e.g. plugin_api's MenuLocation enum lives in services/menu.rs next to the
    # MenuRegistry trait. A source *file* never ends in a bare item name, so files keep their
    # crate's layer; only imports of the listed items are reclassified.
    items: list[str] = field(default_factory=list)
    # Directory names of the scanned project, set by FrameworkProfile.bind_dir_names. None = unknown
    # (a profile used outside a scan): globbed segments then match any name.
    local_dirs: frozenset[str] | None = None

    def matches(self, rel_path: str) -> bool:
        probe = "/" + rel_path
        if not any(path_matches(probe, p, self.local_dirs) for p in self.paths):
            return False
        return not self.items or probe.rstrip("/").rsplit("/", 1)[-1] in self.items


@dataclass
class FrameworkProfile:
    framework: str
    platform: str  # web, mobile, desktop, backend, embedded
    category: str  # client or backend
    source_roots: list[str]
    layers: list[LayerDef]
    allowed_dependencies: dict[str, list[str]]
    file_extensions: list[str]
    import_pattern: str  # regex for static imports
    di_container_files: list[str] = field(default_factory=list)
    wiring_files: list[str] = field(default_factory=list)
    naming: dict[str, str] = field(default_factory=dict)
    # Dependency inversion (Fowler, PresentationDomainDataLayering: "arrange things so that the
    # domain does not depend on its data sources by introducing a mapper" / Hexagonal). Layers
    # listed here own interfaces ("ports") that a lower layer may depend on in order to implement
    # them — e.g. dao implementing the repository interface. Importing an *implementation* of a
    # port from below is still a violation.
    dip_ports: list[str] = field(default_factory=list)
    # Domain-oriented modules (Fowler: "split your top level into domain oriented modules which
    # are internally layered"). A directory under one of module_roots is a module; another module
    # may only use it through module_public files.
    module_roots: list[str] = field(default_factory=list)
    module_public: list[str] = field(default_factory=list)
    # How `use` paths are turned into file paths. "rust_workspace": crate::/super::/self:: resolve
    # against the importing file, and `use other_crate::x` resolves to that workspace crate's
    # directory (found from its Cargo.toml) — so an import can be classified by the same layer
    # paths as a file. Without it a Rust import is a bare `arcana_infra::x` that matches no layer.
    import_resolver: str | None = None
    # Directory names never scanned (build output, tooling crates). Empty = scan everything under
    # the source root, as before.
    exclude_dirs: list[str] = field(default_factory=list)
    # How rule 06 (no business logic in boundary) measures a boundary function. "lines" (default):
    # body length. "logic": count business-logic constructs and ignore UI calls — for immediate-mode
    # UI (egui), where a layout function is long by nature. See services/checks/logic_points.py.
    boundary_measure: str = "lines"
    # Project-declared layers (arch-qube.yaml `layer_paths`). Consulted only when the built-in
    # layers match nothing, so a project can bring unlayered code UNDER the rules but can never
    # move a file out of the layer its path already puts it in.
    fallback_layers: list[LayerDef] = field(default_factory=list)
    # Regexes that mark a source file as UI (a View / Activity type). Empty = the profile does not
    # detect UI and every project is treated as an app (unchanged behaviour). When set and no
    # non-test source file matches, the project is a headless core library: navigation rules do
    # not apply to it (2026-12-21: two parsing-core packages scored 92.3 for "no NavGraph").
    ui_markers: list[str] = field(default_factory=list)

    def is_excluded(self, rel_dirs: Iterable[str]) -> bool:
        """A file whose directories (relative to the scanned root) include an excluded one."""
        return bool(self.exclude_dirs) and any(part in self.exclude_dirs for part in rel_dirs)

    def needs_dir_names(self) -> bool:
        """Does some layer path glob ("*-rest/")? Only then must the project tree be walked."""
        return any("*" in p for l in self.layers + self.fallback_layers for p in l.paths)

    def bind_dir_names(self, names: frozenset[str]) -> None:
        """Tell glob layer paths ("*-rest/") which directory names are the project's own."""
        for l in self.layers + self.fallback_layers:
            l.local_dirs = names

    def apply_settings(self, settings: ProjectSettings) -> dict[str, list[str]]:
        """Add a project's own arch-qube.yaml layers as fallback layers. Returns what was applied
        (for the report). Unknown layer names are an error: a typo would otherwise silently leave
        the code unlayered — the very gap this closes.

        2026-11-17: Desktop KM's 14 domain crates (arcana-vault-index, -organize, ...) matched no
        layer path, so no rule looked at ~120 files and the scan still said 99.5 PASS."""
        known = set(self.get_layer_order())
        applied: dict[str, list[str]] = {}
        for name, paths in settings.layer_paths.items():
            if name not in known:
                raise ValueError(f"{settings.path}: unknown layer '{name}' (known: {sorted(known)})")
            self.fallback_layers.append(LayerDef(name=name, paths=paths))
            applied[name] = paths
        # Dependency inversion is opt-in per project (no bundled profile turns it on): a project
        # whose data-access adapters implement repository ports declares it here, visibly.
        for name in settings.dip_ports:
            if name not in known:
                raise ValueError(f"{settings.path}: unknown layer '{name}' in dip_ports "
                                 f"(known: {sorted(known)})")
        if settings.dip_ports:
            self.dip_ports = list(settings.dip_ports)
            applied["dip_ports"] = list(settings.dip_ports)
        return applied

    def get_layer_order(self) -> list[str]:
        return [l.name for l in self.layers]

    def classify_file(self, rel_path: str) -> str | None:
        """Determine which layer a file belongs to.

        A layer path matches whole directory names only: "Data/" matches ".../Data/x" but not
        "SwiftData/" (`import SwiftData` was read as the iOS data layer once package imports were
        matched as directories)."""
        for layer in self.layers:
            if layer.matches(rel_path):
                return layer.name
        for layer in self.fallback_layers:
            if layer.matches(rel_path):
                return layer.name
        return None

    def classify_specific(self, rel_path: str) -> str | None:
        """Like classify_file, but a shared layer (domain/core) that matched first gives way to a
        more specific non-shared layer in the same path, and a package path written without a
        trailing slash (Go imports a directory) is matched as a directory. internal/domain/service
        is the service layer, not domain — whatever order the profile lists its layers in."""
        shared = {l.name for l in self.layers if l.is_shared}
        # Several layer paths in one file path: the one nearest the file wins.
        # arcana-repository/src/dao/x.rs is dao, not repository (2026-11-17: every dao/ file in a
        # repository crate was classified as repository, so the dao layer was invisible).
        for path in (rel_path, rel_path.rstrip("/") + "/"):
            first = self.classify_file(path)
            if first is not None and first not in shared:
                return first
            for layer in self.layers:
                if not layer.is_shared and layer.matches(path):
                    return layer.name
        return self.classify_file(rel_path) or self.classify_file(rel_path.rstrip("/") + "/")

    def is_di_container(self, rel_path: str) -> bool:
        """The composition root: the only files that may import / name a concrete *Impl (rule #3)."""
        return _matches_any(rel_path, self.di_container_files)

    def is_wiring_file(self, rel_path: str) -> bool:
        """Composition root plus ``wiring_files``: files the layer-direction, boundary and
        impl-location checks skip. Rule #3 does NOT use this -- until 0.5.7 those extra globs sat
        in di_container_files and so silently exempted whole layers from rule #3 as well."""
        return self.is_di_container(rel_path) or _matches_any(rel_path, self.wiring_files)

    def boundary_layers(self) -> set[str]:
        """The layers that talk to the outside world, of those this profile has."""
        return _BOUNDARY.get(self.category, set()) & set(self.get_layer_order())

    def is_below(self, source: str, target: str) -> bool:
        """source sits below target in the layer order (dao below repository). Only a lower layer
        implements an upper port; controller -> repository is still skipping a layer
        (2026-11-17: dip_ports let arcana-grpc's controller import UserRepository unflagged)."""
        order = self.get_layer_order()
        return source in order and target in order and order.index(source) > order.index(target)

    def is_allowed_dependency(self, from_layer: str, to_layer: str) -> bool:
        allowed = self.allowed_dependencies.get(from_layer, [])
        return to_layer in allowed or to_layer == from_layer


def _matches_any(rel_path: str, patterns: list[str]) -> bool:
    p = PurePosixPath(rel_path)
    for pat in patterns:
        # PurePath.match supports ** glob patterns
        if p.match(pat):
            return True
        # fnmatch on full path (handles **/ as wildcard prefix)
        if fnmatch(rel_path, pat.replace("**/", "*")):
            return True
        # Check basename match for patterns like "*Impl.cpp", "*Config.java"
        pat_name = pat.rsplit("/", 1)[-1] if "/" in pat else pat
        if pat_name != "**" and "*" in pat_name and fnmatch(p.name, pat_name):
            return True
    return False
