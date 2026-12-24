"""A family of architecture checks."""
from __future__ import annotations
from abc import ABC, abstractmethod

from arch_qube.services.scan_context import Check


class CheckProvider(ABC):
    @abstractmethod
    def checks(self) -> dict[str, Check]:
        """{check name used in rule YAML: the code that performs it}. A name no provider offers is
        NOT silently treated as "no violations": the rule is reported as not evaluated and excluded
        from the score."""
