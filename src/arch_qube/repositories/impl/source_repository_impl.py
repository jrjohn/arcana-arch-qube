from __future__ import annotations
import re
from collections.abc import Iterator
from pathlib import Path

from arch_qube.core.rust_source import blank_rust_cfg_test
from arch_qube.core.source_sets import SKIP_DIRS, is_test_path
from arch_qube.dao.file_dao import FileDao
from arch_qube.dao.git_dao import GitDao
from arch_qube.domain.claims import SourceIndex
from arch_qube.domain.profile import FrameworkProfile
from arch_qube.repositories.source_repository import SourceRepository

_NEVER_LOCAL = {".git", "node_modules", "target", ".build", "build", "dist", "Pods", ".gradle"}
_INDEXED_EXT = {".rs", ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".kt", ".kts", ".java",
                ".swift", ".go", ".c", ".h", ".cc", ".cpp", ".hpp", ".ets", ".vue", ".cs", ".dart",
                ".m", ".mm"}
_CI_DIRS = (".github", ".gitlab")
_MAX_MENTION_BYTES = 2_000_000
_CRATE_NAME = re.compile(r'^\[package\][^\[]*?^name\s*=\s*"([^"]+)"', re.M | re.S)
_CRATE_NAME_INDENTED = re.compile(r'^\[package\][^\[]*?^\s*name\s*=\s*"([^"]+)"', re.M | re.S)


def _project_dir(name: str) -> bool:
    return name not in SKIP_DIRS and not name.startswith(".")


class SourceRepositoryImpl(SourceRepository):
    def __init__(self, files: FileDao, git: GitDao) -> None:
        self._files = files
        self._git = git

    # ---- the scanned source root

    def resolve_source_root(self, root: Path, source_root: str) -> Path | None:
        if "*" not in source_root:
            return root / source_root if self._files.exists(root / source_root) else None
        return next((c for c in sorted(self._files.glob(root, source_root)) if self._files.is_dir(c)), None)

    def source_files(self, root: Path, profile: FrameworkProfile,
                     include_excluded: bool = False) -> list[str]:
        found = (f.relative_to(root) for ext in profile.file_extensions
                 for f in self._files.rglob(root, f"*{ext}"))
        return [str(rel) for rel in found
                if include_excluded or not profile.is_excluded(rel.parts[:-1])]

    def read_text(self, root: Path, rel: str) -> str | None:
        try:
            return self._files.read(root / rel)
        except OSError:
            return None

    def read_code_lines(self, root: Path, rel: str) -> list[str] | None:
        text = self.read_text(root, rel)
        if text is None:
            return None
        lines = text.splitlines()
        return blank_rust_cfg_test(lines) if rel.endswith(".rs") else lines

    def has_layer_dir(self, root: Path, layer_path: str) -> bool:
        name = layer_path.rstrip("/")
        return (self._files.exists(root / name)
                or any(self._files.is_dir(d) for d in self._files.rglob(root, name)))

    def rust_crate_sources(self, root: Path) -> dict[str, str]:
        out: dict[str, str] = {}
        for toml in self._files.rglob(root, "Cargo.toml"):
            if "target" in toml.relative_to(root).parts:
                continue
            m = _CRATE_NAME.search(self._files.read(toml))
            if m:
                d = toml.parent.relative_to(root).as_posix()
                out[m.group(1).replace("-", "_")] = (d + "/src") if d != "." else "src"
        return out

    def exists(self, root: Path, rel: str) -> bool:
        return self._files.exists(root / rel)

    def is_file(self, root: Path, rel: str) -> bool:
        return self._files.is_file(root / rel)

    def is_dir(self, root: Path, rel: str) -> bool:
        return self._files.is_dir(root / rel)

    def changed_files(self, root: Path, base_branch: str, extensions: list[str]) -> list[str]:
        return [name for name in self._git.changed_names(root, base_branch)
                if self._files.exists(root / name)
                and (not extensions or Path(name).suffix in extensions)]

    # ---- the project as a whole

    def dir_names(self, root: Path, exclude: list[str]) -> frozenset[str]:
        skip = _NEVER_LOCAL | set(exclude)
        return frozenset(name for _dir, subdirs, _names in self._files.walk(root, lambda d: d not in skip)
                         for name in subdirs)

    def project_paths(self, root: Path) -> Iterator[str]:
        for path in self._files.rglob(root, "*"):
            parts = path.relative_to(root).parts
            if not any(p in SKIP_DIRS for p in parts):
                yield "/".join(parts)

    def project_files(self, root: Path) -> Iterator[str]:
        for d, _subdirs, names in self._files.walk(root, _project_dir):
            for name in names:
                yield (d / name).relative_to(root).as_posix()

    def index(self, root: Path) -> SourceIndex:
        idx = SourceIndex()
        for d, _subdirs, names in self._files.walk(root, _project_dir):
            for name in names:
                rel = (d / name).relative_to(root).as_posix()
                text = self.read_text(root, rel) if Path(name).suffix in _INDEXED_EXT else None
                if text is not None:
                    _add_to_index(idx, rel, text)
        return idx

    def rust_crate_dirs(self, root: Path) -> dict[str, str]:
        crates: dict[str, str] = {}
        for d, _subdirs, names in self._files.walk(root, _project_dir):
            if "Cargo.toml" not in names:
                continue
            rel = d.relative_to(root).as_posix()
            m = _CRATE_NAME_INDENTED.search(self.read_text(d, "Cargo.toml") or "")
            name = m.group(1) if m else d.name
            crates[name.replace("-", "_")] = "" if rel == "." else rel
        return crates

    def is_mentioned_outside(self, root: Path, path: str, pattern: re.Pattern[str]) -> bool:
        for d, _subdirs, names in self._files.walk(root, lambda n: _project_dir(n) or n in _CI_DIRS):
            for name in names:
                rel = (d / name).relative_to(root).as_posix()
                if (rel == path or rel.startswith("docs/") or rel.lower().endswith(".md")
                        or is_test_path(rel)):
                    continue
                if self._contains(d / name, pattern):
                    return True
        return False

    def _contains(self, file: Path, pattern: re.Pattern[str]) -> bool:
        try:
            return (self._files.size(file) < _MAX_MENTION_BYTES
                    and pattern.search(self._files.read(file)) is not None)
        except OSError:
            return False


def _add_to_index(idx: SourceIndex, rel: str, text: str) -> None:
    if is_test_path(rel):
        idx.tests[rel] = text
        return
    if rel.endswith(".rs") and "#[cfg(test)]" in text:
        lines = text.splitlines()
        kept = blank_rust_cfg_test(lines)
        idx.rust_inline_tests[rel] = "\n".join(a for a, b in zip(lines, kept) if a != b)
        text = "\n".join(kept)
    idx.files[rel] = text
