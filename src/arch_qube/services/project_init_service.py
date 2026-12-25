"""Sets a project up to be scanned."""
from __future__ import annotations
from abc import ABC, abstractmethod

from arch_qube.dto.init_dto import InitRequest, InitResult


class ProjectInitService(ABC):
    @abstractmethod
    def initialize(self, request: InitRequest) -> InitResult:
        """Write arch-qube.yaml, keep reports and cache out of git, optionally install the hook."""
