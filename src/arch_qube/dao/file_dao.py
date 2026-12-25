"""Raw file system access. The only interface through which this tool touches files."""
from __future__ import annotations
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from pathlib import Path


class FileDao(ABC):
    @abstractmethod
    def read(self, path: Path) -> str:
        """The file as UTF-8 text, undecodable bytes dropped. Raises OSError."""

    @abstractmethod
    def read_bytes(self, path: Path) -> bytes:
        """The file as stored. Raises OSError."""

    @abstractmethod
    def write(self, path: Path, text: str) -> None:
        """Create or replace the file."""

    @abstractmethod
    def append(self, path: Path, text: str) -> None:
        """Add text at the end of the file."""

    @abstractmethod
    def make_dirs(self, path: Path) -> None:
        """Create the directory and its parents; no error when it exists."""

    @abstractmethod
    def make_executable(self, path: Path) -> None:
        """chmod 755."""

    @abstractmethod
    def exists(self, path: Path) -> bool: ...

    @abstractmethod
    def is_file(self, path: Path) -> bool: ...

    @abstractmethod
    def is_dir(self, path: Path) -> bool: ...

    @abstractmethod
    def size(self, path: Path) -> int:
        """Bytes. Raises OSError."""

    @abstractmethod
    def glob(self, root: Path, pattern: str) -> Iterator[Path]:
        """Paths under root matching the pattern, in file-system order."""

    @abstractmethod
    def rglob(self, root: Path, pattern: str) -> Iterator[Path]:
        """Like glob, at any depth."""

    @abstractmethod
    def walk(self, root: Path, enter: Callable[[str], bool]) -> Iterator[tuple[Path, list[str], list[str]]]:
        """(directory, sub-directory names, file names) for every directory under root whose name
        `enter` accepts; a rejected directory is not descended into and not listed."""
