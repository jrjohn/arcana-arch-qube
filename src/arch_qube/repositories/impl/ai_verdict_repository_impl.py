from __future__ import annotations
import hashlib
import json
from pathlib import Path
from typing import Any

from arch_qube.dao.claude_dao import ClaudeDao, ClaudeReply
from arch_qube.dao.file_dao import FileDao
from arch_qube.repositories.ai_verdict_repository import AiVerdictRepository


class AiVerdictRepositoryImpl(AiVerdictRepository):
    def __init__(self, claude: ClaudeDao, files: FileDao, cache_dir: Path) -> None:
        self._claude = claude
        self._files = files
        self._cache_dir = cache_dir

    def connect(self, api_key: str) -> bool:
        return self._claude.connect(api_key)

    def ask(self, model: str, system: str, user: str) -> ClaudeReply:
        return self._claude.complete(model, system, user)

    def find_cached(self, rule_id: str, model: str, system: str, user: str) -> dict[str, Any] | None:
        path = self._cache_file(rule_id, model, system, user)
        return json.loads(self._files.read(path)) if self._files.exists(path) else None

    def save(self, rule_id: str, model: str, system: str, user: str, verdict: dict[str, Any]) -> None:
        self._files.make_dirs(self._cache_dir)
        self._files.write(self._cache_file(rule_id, model, system, user),
                          json.dumps(verdict, ensure_ascii=False))

    def _cache_file(self, rule_id: str, *prompt: str) -> Path:
        """The name covers the model AND the exact prompt (which embeds the file content and the
        rule's prompt template). Until 2026-12-09 it was only (rule id, file hash), so switching
        model or editing a prompt template silently reused the old model's verdicts."""
        h = hashlib.sha256()
        for part in prompt:
            h.update(part.encode("utf-8"))
            h.update(b"\0")
        return self._cache_dir / f"{rule_id}_{h.hexdigest()[:32]}.json"
