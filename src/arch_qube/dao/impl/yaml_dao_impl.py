from __future__ import annotations
from pathlib import Path
from typing import Any

import yaml

from arch_qube.dao.yaml_dao import YamlDao


class YamlDaoImpl(YamlDao):
    def load(self, path: Path) -> Any:
        return yaml.safe_load(path.read_text(encoding="utf-8"))
