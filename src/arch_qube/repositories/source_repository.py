"""The scanned project's files. Paths handed out are relative to the root they were asked for."""
from __future__ import annotations
import re
from abc import ABC, abstractmethod
from collections.abc import Iterator
from pathlib import Path

from arch_qube.domain.claims import SourceIndex
from arch_qube.domain.profile import FrameworkProfile


class SourceRepository(ABC):
    # ---- the scanned source root
    @abstractmethod
    def resolve_source_root(self, root: Path, source_root: str) -> Path | None:
        """root/source_root if it exists. A `*` in a segment is a glob (first match in sorted
        order), so "*-ios/Sources" finds the sources of a project renamed from arcana-ios."""

    @abstractmethod
    def source_files(self, root: Path, profile: FrameworkProfile,
                     include_excluded: bool = False) -> list[str]:
        """Every file with one of the profile's extensions (in that order), minus the profile's
        exclude_dirs unless include_excluded."""

    @abstractmethod
    def read_text(self, root: Path, rel: str) -> str | None:
        """None when the file cannot be read."""

    @abstractmethod
    def read_code_lines(self, root: Path, rel: str) -> list[str] | None:
        """The file's lines with inline Rust test modules blanked (line numbers hold)."""

    @abstractmethod
    def has_layer_dir(self, root: Path, layer_path: str) -> bool:
        """Does a directory for this layer path exist, directly under root or nested?"""

    @abstractmethod
    def rust_crate_sources(self, root: Path) -> dict[str, str]:
        """{crate_name_with_underscores: "<dir relative to root>/src"} for every workspace crate."""

    @abstractmethod
    def exists(self, root: Path, rel: str) -> bool: ...

    @abstractmethod
    def is_file(self, root: Path, rel: str) -> bool: ...

    @abstractmethod
    def is_dir(self, root: Path, rel: str) -> bool: ...

    @abstractmethod
    def changed_files(self, root: Path, base_branch: str, extensions: list[str]) -> list[str]:
        """Files changed since base_branch, taken as relative to root: git prints them relative to
        the repository, so when root is a sub-directory of it none is found."""

    # ---- the project as a whole
    @abstractmethod
    def dir_names(self, root: Path, exclude: list[str]) -> frozenset[str]:
        """Every directory name under root (build output and VCS pruned)."""

    @abstractmethod
    def project_paths(self, root: Path) -> Iterator[str]:
        """Relative path of every file and directory outside build output, lazily."""

    @abstractmethod
    def project_files(self, root: Path) -> Iterator[str]:
        """Relative path of every file of the project. Unlike project_paths, build output, vendored
        code and hidden directories are never entered."""

    @abstractmethod
    def index(self, root: Path) -> SourceIndex:
        """Text of every source file of any language, production and test code apart."""

    @abstractmethod
    def rust_crate_dirs(self, root: Path) -> dict[str, str]:
        """Rust crate name (`arcana_sync`) -> its directory (`crates/arcana-sync`). Cargo names use
        `-`, paths in code use `_`; the [package] name wins over the folder name."""

    @abstractmethod
    def is_mentioned_outside(self, root: Path, path: str, pattern: re.Pattern[str]) -> bool:
        """Does any file other than `path` -- docs, Markdown and tests do not count, CI workflow
        directories do -- contain the pattern?"""
