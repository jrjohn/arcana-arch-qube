from __future__ import annotations
import subprocess
from pathlib import Path

from arch_qube.dao.git_dao import GitDao


class GitDaoImpl(GitDao):
    def changed_names(self, cwd: Path, base_branch: str) -> list[str]:
        try:
            result = subprocess.run(
                ["git", "diff", "--name-only", f"{base_branch}...HEAD"],
                capture_output=True, text=True, cwd=cwd, timeout=30,
            )
        except (subprocess.TimeoutExpired, FileNotFoundError):
            return []
        return result.stdout.strip().splitlines() if result.returncode == 0 else []
