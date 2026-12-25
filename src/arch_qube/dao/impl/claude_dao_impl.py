from __future__ import annotations
from typing import Any

from arch_qube.dao.claude_dao import ClaudeDao, ClaudeReply


class ClaudeDaoImpl(ClaudeDao):
    def __init__(self) -> None:
        self._client: Any = None

    def connect(self, api_key: str) -> bool:
        try:
            import anthropic  # slow to import: only when the AI stage runs
        except ImportError:
            return False
        self._client = anthropic.Anthropic(api_key=api_key)
        return True

    def complete(self, model: str, system: str, user: str) -> ClaudeReply:
        response = self._client.messages.create(
            model=model, max_tokens=1024, system=system,
            messages=[{"role": "user", "content": user}],
        )
        text = getattr(response.content[0], "text", None) if response.content else None
        return ClaudeReply(text, response.usage.input_tokens, response.usage.output_tokens)
