"""What request handlers take and return, read from their signatures (rule 20)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from arch_qube.services.checks.code_text import line_of, uncommented


@dataclass
class HandlerFile:
    exposed: list[tuple[int, str]] = field(default_factory=list)  # (line, entity name)
    uses_dto: bool = False
    has_handler: bool = False


def read_handlers(rel: str, lines: list[str], entities: set[str], params: dict[str, Any]) -> HandlerFile:
    found = HandlerFile()
    text = "\n".join(uncommented(rel, lines))
    suffix = PurePosixPath(rel).suffix
    names = "|".join(sorted(map(re.escape, entities))) or r"(?!)"
    entity = re.compile(params["entity_token"].get(suffix, params["entity_token"]["default"]).replace("NAMES", names))
    dto, not_contract = re.compile(params["dto_token"]), re.compile(params["not_contract"])
    for pattern in params["contracts"].get(suffix, []):
        for m in re.finditer(pattern, text, re.M):
            contract = not_contract.sub(" ", m.group("c"))
            found.has_handler = True
            found.uses_dto |= bool(dto.search(contract))
            hit = entity.search(contract)
            if hit:
                found.exposed.append((line_of(text, m.start("c")), hit.group("name")))
    return found
