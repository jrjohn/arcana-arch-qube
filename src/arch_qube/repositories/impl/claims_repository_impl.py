from __future__ import annotations
from pathlib import Path

from arch_qube.dao.file_dao import FileDao
from arch_qube.dao.yaml_dao import InvalidYamlError, YamlDao
from arch_qube.domain.claims import CLAIMS_FILE, ClaimsLedger, InvalidLedgerError, JUnitCase, Readme
from arch_qube.mappers.claims_mapper import to_junit_cases, to_ledger
from arch_qube.repositories.claims_repository import ClaimsRepository

_README_NAMES = ("README.md", "readme.md", "Readme.md", "README.MD")


class ClaimsRepositoryImpl(ClaimsRepository):
    def __init__(self, files: FileDao, yaml: YamlDao) -> None:
        self._files = files
        self._yaml = yaml

    def find_ledger(self, project_root: Path) -> ClaimsLedger | None:
        path = project_root / CLAIMS_FILE
        if not self._files.is_file(path):
            return None
        try:
            return to_ledger(self._yaml.load(path) or {})
        except InvalidYamlError as e:
            raise InvalidLedgerError(str(e)) from e

    def find_readme(self, project_root: Path) -> Readme | None:
        for name in _README_NAMES:
            if self._files.is_file(project_root / name):
                return Readme(name, self._files.read(project_root / name))
        return None

    def load_junit(self, reports: list[Path]) -> list[JUnitCase]:
        return [case for report in reports for case in to_junit_cases(self._files.read_bytes(report))]
