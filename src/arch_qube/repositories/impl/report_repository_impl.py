from __future__ import annotations
from pathlib import Path

from arch_qube.dao.file_dao import FileDao
from arch_qube.repositories.report_repository import ReportRepository


class ReportRepositoryImpl(ReportRepository):
    def __init__(self, files: FileDao) -> None:
        self._files = files

    def prepare(self, output_dir: Path) -> None:
        self._files.make_dirs(output_dir)

    def save(self, output_dir: Path, file_name: str, text: str) -> None:
        self._files.write(output_dir / file_name, text)
