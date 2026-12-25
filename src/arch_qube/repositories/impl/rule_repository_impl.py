from __future__ import annotations
from pathlib import Path
from typing import Any

from arch_qube.dao.file_dao import FileDao
from arch_qube.dao.yaml_dao import YamlDao
from arch_qube.domain.rule import Rule
from arch_qube.mappers.rule_mapper import to_rule
from arch_qube.repositories.rule_repository import RuleRepository


class RuleRepositoryImpl(RuleRepository):
    def __init__(self, files: FileDao, yaml: YamlDao, bundled_dir: Path, check_defaults: Path) -> None:
        self._files = files
        self._yaml = yaml
        self._bundled_dir = bundled_dir
        self._check_defaults = check_defaults

    def find_all(self, rules_dir: Path | None = None) -> list[Rule]:
        defaults: dict[str, dict[str, Any]] = self._yaml.load(self._check_defaults)
        documents = [self._yaml.load(f)
                     for f in sorted(self._files.rglob(rules_dir or self._bundled_dir, "*.yaml"))]
        return [to_rule(d, defaults) for d in documents if d and "id" in d]
