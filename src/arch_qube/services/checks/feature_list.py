"""The README's feature list (rule 23): bullets and table rows under a Feature/功能 heading."""
from __future__ import annotations

import re

from arch_qube.domain.claims import FeatureItem

_FEATURE_HEADING = re.compile(r"feature|功能|特色|capabilit|highlight", re.I)
EXPERIMENTAL = re.compile(r"實驗中|experimental", re.I)
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}")


def normalize(text: str) -> str:
    """Drop markdown decoration so a snippet matches however the README formats it."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)  # links / images -> their text
    text = re.sub(r"[*_`~]", "", text)
    return re.sub(r"\s+", " ", text).strip().lower()


def feature_items(readme: str) -> list[FeatureItem]:
    """Bullet items and table data rows inside Feature/功能 sections."""
    items: list[FeatureItem] = []
    level = 0  # heading level of the feature section we are in; 0 = not in one
    in_code = False
    table_header_pending = False
    for no, raw in enumerate(readme.splitlines(), 1):
        if raw.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        h = _HEADING.match(raw)
        if h:
            lv = len(h.group(1))
            if level and lv <= level:
                level = 0
            if not level and _FEATURE_HEADING.search(h.group(2)):
                level = lv
            table_header_pending = True
            continue
        if not level:
            continue
        if raw.strip().startswith("|"):
            if _TABLE_SEP.match(raw.strip().lstrip("|")):
                table_header_pending = False
                continue
            if table_header_pending:
                continue  # header row; its separator follows
            cells = [c.strip() for c in raw.strip().strip("|").split("|")]
            if any(cells):
                items.append(FeatureItem(no, " | ".join(cells)))
            continue
        table_header_pending = True
        b = _BULLET.match(raw)
        if b and b.group(1).strip():
            items.append(FeatureItem(no, b.group(1).strip()))
    return items
