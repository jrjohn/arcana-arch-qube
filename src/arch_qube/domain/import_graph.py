"""The import graph: who imports what, and which layer each side is in."""
from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class ImportEdge:
    source_file: str
    target_import: str
    source_layer: str | None
    target_layer: str | None
    line: int


@dataclass
class ImportGraph:
    edges: list[ImportEdge] = field(default_factory=list)
    # Which parser produced each extension's imports: {ext: {"tree_sitter": files, "regex": files}}.
    # Reported so a fallback is never silent.
    parse_stats: dict[str, dict[str, int]] = field(default_factory=dict)

    def record(self, ext: str, used_tree_sitter: bool) -> None:
        stats = self.parse_stats.setdefault(ext, {"tree_sitter": 0, "regex": 0})
        stats["tree_sitter" if used_tree_sitter else "regex"] += 1
