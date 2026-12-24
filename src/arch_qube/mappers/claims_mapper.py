"""docs/readme-claims.yaml and JUnit XML -> the README claims model."""
from __future__ import annotations
import xml.etree.ElementTree as ET
from typing import Any

from arch_qube.domain.claims import ClaimsLedger, JUnitCase


def to_ledger(data: dict[str, Any]) -> ClaimsLedger:
    return ClaimsLedger(claims=data.get("claims") or [], non_features=data.get("non_features") or [])


def to_junit_cases(xml: bytes) -> list[JUnitCase]:
    """Raises xml.etree.ElementTree.ParseError."""
    return [_to_case(tc) for tc in ET.fromstring(xml).iter("testcase")]


def _to_case(tc: ET.Element) -> JUnitCase:
    bad = any(tc.find(tag) is not None for tag in ("failure", "error", "skipped"))
    return JUnitCase(tc.get("name", ""), tc.get("classname", ""), tc.get("file", ""), not bad)
