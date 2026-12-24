from __future__ import annotations
import os
from collections.abc import Callable, Iterator
from pathlib import Path

from arch_qube.dao.file_dao import FileDao


class FileDaoImpl(FileDao):
    def read(self, path: Path) -> str:
        return path.read_text(encoding="utf-8", errors="ignore")

    def read_bytes(self, path: Path) -> bytes:
        return path.read_bytes()

    def write(self, path: Path, text: str) -> None:
        path.write_text(text, encoding="utf-8")

    def append(self, path: Path, text: str) -> None:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text)

    def make_dirs(self, path: Path) -> None:
        path.mkdir(parents=True, exist_ok=True)

    def make_executable(self, path: Path) -> None:
        path.chmod(0o755)

    def exists(self, path: Path) -> bool:
        return path.exists()

    def is_file(self, path: Path) -> bool:
        return path.is_file()

    def is_dir(self, path: Path) -> bool:
        return path.is_dir()

    def size(self, path: Path) -> int:
        return path.stat().st_size

    def glob(self, root: Path, pattern: str) -> Iterator[Path]:
        return root.glob(pattern)

    def rglob(self, root: Path, pattern: str) -> Iterator[Path]:
        return root.rglob(pattern)

    def walk(self, root: Path, enter: Callable[[str], bool]) -> Iterator[tuple[Path, list[str], list[str]]]:
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if enter(d)]
            yield Path(dirpath), dirnames, filenames
