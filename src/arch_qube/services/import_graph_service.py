"""Builds the import graph of a project."""
from __future__ import annotations
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from arch_qube.domain.import_graph import ImportGraph
from arch_qube.domain.profile import FrameworkProfile


class ImportGraphService(ABC):
    @abstractmethod
    def build(self, source_root: Path, profile: FrameworkProfile) -> ImportGraph:
        """Every import of every non-test source file, both ends classified into layers."""

    @abstractmethod
    def describe_parsers(self, graph: ImportGraph, profile: FrameworkProfile) -> dict[str, dict[str, Any]]:
        """{ext: {"mode": "tree-sitter (...)" | "regex fallback (...)", "files": {...}}} for every
        extension the profile scans."""
