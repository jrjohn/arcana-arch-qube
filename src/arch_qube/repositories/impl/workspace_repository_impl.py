from __future__ import annotations
from pathlib import Path

from arch_qube.dao.file_dao import FileDao
from arch_qube.repositories.profile_repository import PROJECT_CONFIG
from arch_qube.repositories.workspace_repository import WorkspaceRepository


class WorkspaceRepositoryImpl(WorkspaceRepository):
    def __init__(self, files: FileDao) -> None:
        self._files = files

    def save_config(self, project: Path, text: str) -> Path:
        self._files.write(project / PROJECT_CONFIG, text)
        return project / PROJECT_CONFIG

    def read_gitignore(self, project: Path) -> str | None:
        path = project / ".gitignore"
        return self._files.read(path) if self._files.exists(path) else None

    def add_to_gitignore(self, project: Path, text: str) -> None:
        self._files.append(project / ".gitignore", text)

    def save_pre_commit_hook(self, project: Path, script: str) -> bool:
        hooks = project / ".git/hooks"
        if not self._files.exists(hooks):
            return False
        self._files.write(hooks / "pre-commit", script)
        self._files.make_executable(hooks / "pre-commit")
        return True
