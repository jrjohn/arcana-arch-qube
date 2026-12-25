"""Raw Claude API access."""
from __future__ import annotations
from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class ClaudeReply:
    text: str | None  # None when the reply carries no text block
    input_tokens: int
    output_tokens: int


class ClaudeDao(ABC):
    @abstractmethod
    def connect(self, api_key: str) -> bool:
        """Set up the client. False when the anthropic package is not installed."""

    @abstractmethod
    def complete(self, model: str, system: str, user: str) -> ClaudeReply:
        """One message, one reply. Raises whatever the client raises."""
