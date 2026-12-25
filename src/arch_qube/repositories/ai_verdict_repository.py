"""AI verdicts: asked from Claude once, then remembered by a hash of model + prompt."""
from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any

from arch_qube.dao.claude_dao import ClaudeReply


class AiVerdictRepository(ABC):
    @abstractmethod
    def connect(self, api_key: str) -> bool:
        """False when the Claude client is not installed."""

    @abstractmethod
    def find_cached(self, rule_id: str, model: str, system: str, user: str) -> dict[str, Any] | None:
        """The stored verdict for exactly this model and prompt."""

    @abstractmethod
    def ask(self, model: str, system: str, user: str) -> ClaudeReply:
        """Raises whatever the client raises."""

    @abstractmethod
    def save(self, rule_id: str, model: str, system: str, user: str, verdict: dict[str, Any]) -> None: ...
