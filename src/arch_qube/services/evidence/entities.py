"""Names of the project's Entity types (rule 20)."""
from __future__ import annotations

import re
from pathlib import PurePosixPath
from typing import Any

from arch_qube.core.source_sets import is_test_path
from arch_qube.services.checks.code_text import uncommented
from arch_qube.services.scan_context import ScanContext

_ENTITY_DIRS = {"entity", "entities"}
_MODEL_DIRS = {"model", "models"}
_TYPE = re.compile(r"^\s*(?:(?:export|public|final|abstract|open|data|pub)\s+)*"
                   r"(?:class|struct|record|interface|type)\s+"
                   r"([A-Z]\w*)(?P<rest>[^\n]*)", re.M)


def entity_names(ctx: ScanContext, params: dict[str, Any]) -> set[str]:
    """Types declared in entity/ packages, and in model(s)/ packages when the file maps them to a table
    (a Python or Node `models/` directory may just as well hold request models)."""
    stored = re.compile("|".join(params["persistence_markers"]))
    not_entity = re.compile(params["not_entity"])
    names: set[str] = set()
    candidates = [f for f in ctx.files if not is_test_path(f)
                  and (_ENTITY_DIRS | _MODEL_DIRS) & set(PurePosixPath(f).parts[:-1])]
    for rel, lines in ctx.code(candidates):
        text = "\n".join(uncommented(rel, lines))
        if _ENTITY_DIRS & set(PurePosixPath(rel).parts[:-1]) or stored.search(text):
            names |= {m.group(1) for m in _TYPE.finditer(text)
                      if not not_entity.search(m.group(1)) and "Enum" not in m.group("rest")}
    return names
