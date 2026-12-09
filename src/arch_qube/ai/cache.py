"""Cache AI analysis results by file content hash."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from typing import Any

CACHE_DIR = Path(".arch-qube-cache")


def get_file_hash(file_path: Path) -> str:
    content = file_path.read_bytes()
    return hashlib.sha256(content).hexdigest()[:16]


def cache_key(model: str, system: str, user: str) -> str:
    """Key for one AI verdict: the model AND the exact prompt (which embeds the file content and the
    rule's prompt template). Until 2026-12-09 the key was only (rule id, file hash), so switching
    model or editing a prompt template silently reused the old model's verdicts."""
    h = hashlib.sha256()
    for part in (model, system, user):
        h.update(part.encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()[:32]


def get_cached(rule_id: str, file_hash: str) -> dict | None:
    cache_file = CACHE_DIR / f"{rule_id}_{file_hash}.json"
    if cache_file.exists():
        return json.loads(cache_file.read_text())
    return None


def set_cached(rule_id: str, file_hash: str, result: dict) -> None:
    CACHE_DIR.mkdir(exist_ok=True)
    cache_file = CACHE_DIR / f"{rule_id}_{file_hash}.json"
    cache_file.write_text(json.dumps(result, ensure_ascii=False))


def clear_cache() -> None:
    if CACHE_DIR.exists():
        for f in CACHE_DIR.glob("*.json"):
            f.unlink()
