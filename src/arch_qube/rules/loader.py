"""Python API: load rule definitions."""
from __future__ import annotations
from pathlib import Path

from arch_qube.di_container import container
from arch_qube.domain.rule import Rule


def load_rules(rules_dir: Path, category_filter: str | None = None) -> list[Rule]:
    """Every rule in the directory tree, optionally of one category only."""
    return [r for r in container.rule_repository.find_all(rules_dir)
            if category_filter is None or r.category == category_filter]
