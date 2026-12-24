"""The gate itself: one scan from request to verdict."""
from __future__ import annotations
from abc import ABC, abstractmethod

from arch_qube.dto.scan_dto import ScanOutcome, ScanPlan, ScanRequest


class QualityGateService(ABC):
    @abstractmethod
    def plan(self, request: ScanRequest) -> ScanPlan:
        """Resolve everything the scan needs, before spending time on it. Raises ScanSetupError."""

    @abstractmethod
    def run(self, plan: ScanPlan) -> ScanOutcome:
        """Static checks, then the AI review when asked for, then the score."""

    @abstractmethod
    def publish(self, plan: ScanPlan, outcome: ScanOutcome) -> None:
        """Write the report files the request asked for."""
