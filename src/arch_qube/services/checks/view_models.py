"""A view model file and the Input / Output / Effect segments it declares (rule 09)."""
from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from arch_qube.services.checks.code_text import nested
from arch_qube.services.checks.one_shot import hands_out_one_shot


@dataclass(frozen=True)
class ViewModelFile:
    rel: str
    line: int
    name: str
    code: list[str]  # its own lines, comments blanked, braces on the line that opens them
    # Files of the same directory that carry part of the same view model: UserViewModel+Types.swift,
    # UserContract.kt, UserUiState.kt. Views never count: a segment has to belong to the view model.
    companions: list[list[str]] = field(default_factory=list)

    @property
    def suffix(self) -> str:
        return PurePosixPath(self.rel).suffix


def missing_segments(vm: ViewModelFile, segments: dict[str, dict[str, Any]]) -> list[str]:
    """Names of the segments (inputs, outputs, effects) neither the file nor its companions declare."""
    return [name for name, how in segments.items() if not _declares(vm, how)]


def _declares(vm: ViewModelFile, how: dict[str, Any]) -> bool:
    anywhere = [re.compile(p) for p in how.get("anywhere", [])]
    if any(p.search(line.text) for code in [vm.code, *vm.companions] for line in nested(code) for p in anywhere):
        return True
    one_shot = how.get("one_shot")
    if one_shot and hands_out_one_shot(vm.name, [vm.code, *vm.companions], re.compile("|".join(one_shot))):
        return True
    members = [re.compile(p) for p in how.get("members", {}).get(vm.suffix, [])]
    return any(p.search(text) for text in _member_lines(vm) for p in members)


def _member_lines(vm: ViewModelFile) -> Iterator[str]:
    """Lines directly inside the view model class: a function of a nested type is not its action."""
    for line in nested(vm.code):
        opener = line.blocks[-1] if line.blocks else ""
        # a constructor over several lines leaves only its tail before the brace: `) : ViewModel() {`
        tail = len(line.blocks) == 1 and (opener.startswith(")") or "ViewModel" in opener)
        if tail or re.search(rf"\b{re.escape(vm.name)}\b", opener):
            yield line.text
