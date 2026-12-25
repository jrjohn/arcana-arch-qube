"""An import as written -> the path the layer rules classify."""
from __future__ import annotations

from collections.abc import Iterable
from fnmatch import fnmatchcase
from pathlib import Path


def normalize_target(target: str, fpath: Path, source_roots: Iterable[str]) -> str:
    """`../x` -> a path under the source root; `com.acme.dao.UserDao` -> `dao`; others unchanged."""
    if target.startswith("."):
        root = next((r for sr in source_roots if (r := _find_source_root(fpath, sr))), None)
        return (root and _resolve_relative(fpath, target, root)) or target
    return dotted_to_layer_path(target) if "." in target else target


def _find_source_root(fpath: Path, source_root_pattern: str) -> Path | None:
    """The source root directory, by walking up from the file."""
    current = fpath.parent
    target = source_root_pattern.rstrip("/").split("/")[-1]
    while current != current.parent:
        if current.name == target or ("*" in target and fnmatchcase(current.name, target)):
            return current
        current = current.parent
    return None


def _resolve_relative(source_file: Path, target: str, source_root: Path) -> str | None:
    """None when the import leaves the source root (or cannot be resolved)."""
    try:
        return str((source_file.parent / target).resolve().relative_to(source_root.resolve()))
    except (ValueError, OSError, RuntimeError):
        return None


def dotted_to_layer_path(import_target: str) -> str:
    """Convert Java package import to directory-style path for layer classification.

    e.g. 'com.arcana.cloud.dao.impl.UserDaoImpl' -> 'dao/impl'
    """
    parts = import_target.split(".")
    # Find the layer-relevant segment after the base package
    # Common base: com.arcana.cloud.{layer}.{sub}
    known_layers = {"controller", "service", "repository", "dao", "domain", "data", "presentation"}
    for i, part in enumerate(parts):
        if part.lower() in known_layers:
            # Return from layer onward (e.g. "service/impl")
            remaining = parts[i:]
            # Last element is class name, skip it
            if len(remaining) > 1:
                return "/".join(remaining[:-1])
            return remaining[0]
    return "/".join(parts)
