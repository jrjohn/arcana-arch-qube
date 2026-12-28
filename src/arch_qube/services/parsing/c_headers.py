"""#include names a header, not a layer: the build adds the directories (-I, INCLUDE_DIRS), so
`#include "SensorService.hpp"` has to be looked up in the project."""
from __future__ import annotations

import posixpath
from collections import defaultdict
from collections.abc import Iterable

from arch_qube.domain.profile import FrameworkProfile

_C_FAMILY = (".h", ".hpp", ".hh", ".hxx", ".c", ".cc", ".cpp", ".cxx", ".ino")


class CHeaderResolver:
    def __init__(self, files: Iterable[str], profile: FrameworkProfile) -> None:
        self._profile = profile
        self._by_name: dict[str, list[str]] = defaultdict(list)
        for rel in files:
            if rel.endswith(_C_FAMILY):
                self._by_name[posixpath.basename(rel)].append(rel)

    def resolve(self, source: str, target: str) -> str | None:
        """The project file an include in `source` means. None when it is not one of the project's
        files, or when files of different layers fit and only the build could tell which is meant."""
        if not source.endswith(_C_FAMILY):
            return None
        beside = posixpath.normpath(posixpath.join(posixpath.dirname(source), target))
        fitting = [f for f in self._by_name.get(posixpath.basename(target), [])
                   if f == beside or f.endswith("/" + target) or f == target]
        if beside in fitting:
            return beside
        layers = {self._profile.classify_specific(f) for f in fitting}
        return fitting[0] if len(layers) == 1 else None
