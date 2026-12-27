"""What a client's repositories are built on: caches, a local database, the network (rules 13, 15).

Evidence is code that a repository really reaches. A cache class nobody uses must not count, so the
files are followed from the repositories through the names they mention."""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from pathlib import PurePosixPath
from typing import Any

from arch_qube.core.source_sets import is_test_path
from arch_qube.services.checks.code_text import uncommented
from arch_qube.services.scan_context import Declined, ScanContext

_DECLARED = re.compile(
    r"^\s*(?:(?:export|default|public|internal|private|open|final|abstract|sealed|data|partial|static|actual)\s+)*"
    r"(?:class|struct|interface|protocol|actor|object|trait|enum)\s+(\w+)([^{\n]*)", re.M)
_RUST_IMPL = re.compile(r"^\s*(?:unsafe\s+)?impl\b(.*)\bfor\s+\w+", re.M)
_PARAMETERS = re.compile(r"\([^()]*\)")
# only at the start of a line: an indented const is a local variable, not something others refer to
_DECLARED_VALUE = re.compile(r"^(?:export\s+)?(?:default\s+)?(?:const|let|(?:async\s+)?function)\s+(\w+)", re.M)
_IDENTIFIER = re.compile(r"[A-Za-z_]\w+")
_REPOSITORY = re.compile(r"repositor(y|ies)|(^|/)repo/", re.I)
_MAX_HOPS = 4
_AMBIGUOUS = 5  # a name more files than this declare (State, Error) says nothing about which one is meant
_COMMON_IN_WIRING = 3  # and a name on more wiring lines than this (TOKENS, Module) binds nothing in particular


class ClientCode:
    """The production files of a client, except its wiring and its screens."""

    def __init__(self, ctx: ScanContext) -> None:
        outside = ctx.profile.boundary_layers()
        self._is_wiring = ctx.profile.is_di_container
        self.texts = {rel: "\n".join(uncommented(rel, lines)) for rel, lines in ctx.code(
            [f for f in ctx.files if not is_test_path(f)])}
        self._followed = {rel for rel in self.texts
                          if not ctx.profile.is_di_container(rel) and not ctx.in_layers(rel, outside)}
        self.repositories = sorted(rel for rel in self._followed if _REPOSITORY.search(rel))
        self._declaring: dict[str, set[str]] = {}
        for rel in self._followed:
            types = [name for name, _ in _DECLARED.findall(self.texts[rel])]
            names = {*types, *_DECLARED_VALUE.findall(self.texts[rel])}
            for name in names or {PurePosixPath(rel).name.split(".")[0]}:
                self._declaring.setdefault(_key(name), set()).add(rel)
        self._declaring = {name: files for name, files in self._declaring.items() if len(files) <= _AMBIGUOUS}
        self._leads_to = self._implementations()
        for name, files in self._declaring.items():
            self._leads_to[name] = self._leads_to.get(name, set()) | files
        self._used = {rel: {_key(n) for n in _IDENTIFIER.findall(t)} for rel, t in self.texts.items()}

    def _implementations(self) -> dict[str, set[str]]:
        """Interface name -> files that implement it, by their declaration or by the wiring."""
        found: dict[str, set[str]] = {}
        for rel in self._followed:
            parents = [_PARAMETERS.sub(" ", rest) for _, rest in _DECLARED.findall(self.texts[rel])]
            for name in _IDENTIFIER.findall(" ".join(parents + _RUST_IMPL.findall(self.texts[rel]))):
                found.setdefault(_key(name), set()).add(rel)
        found = {name: files for name, files in found.items() if len(files) <= _AMBIGUOUS}
        wiring = [{_key(n) for n in _IDENTIFIER.findall(line)}
                  for rel, text in self.texts.items() if self._is_wiring(rel) for line in text.splitlines()]
        lines_with = Counter(name for line in wiring for name in line)
        for line in wiring:
            bound = {name for name in line if lines_with[name] <= _COMMON_IN_WIRING}
            for name in bound:
                for other in bound - {name}:
                    found.setdefault(name, set()).update(self._declaring.get(other, ()))
        return found

    def first(self, patterns: Iterable[str], files: Iterable[str] | None = None) -> str | None:
        """The first file one of the patterns occurs in."""
        compiled = [re.compile(p) for p in patterns]
        return next((f for f in sorted(self.texts if files is None else files)
                     if any(p.search(self.texts[f]) for p in compiled)), None)

    def reached_from_repositories(self) -> set[str]:
        seen = set(self.repositories)
        edge = set(seen)
        for _ in range(_MAX_HOPS):
            edge = {target for rel in edge for name in self._used[rel]
                    for key in (name, name + "impl") for target in self._leads_to.get(key, ())} - seen
            seen |= edge
        return seen

    def in_use(self) -> set[str]:
        """Files that some other production file (wiring and screens included) names."""
        users = Counter(name for used in self._used.values() for name in used)
        named_elsewhere = {rel for name, files in self._declaring.items() for rel in files
                           if users[name] > (name in self._used[rel])}
        return {rel for rel in self.texts if rel not in self._followed} | named_elsewhere


def _key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def why_not_judged(ctx: ScanContext, code: ClientCode, params: dict[str, Any]) -> Declined | None:
    """None when the client reads data from a server through a repository: the thing to cache and to keep
    working offline. Otherwise the proof that there is none, or what could not be recognised."""
    if not code.texts:
        return Declined("the scan found no source file")
    network = code.first([*params["network"], *params["remote_read"]]) or _manifest_asking_for_network(ctx, params)
    if network is None:
        return Declined(f"no network code in the {len(code.texts)} source files: there is no server data to cache "
                        "or to keep available offline", not_applicable=True)
    if not code.repositories:
        if ctx.profile.platform == "embedded":
            return Declined(f"firmware without a repository: profile '{ctx.profile.framework}' has no data layer and "
                            f"none of the {len(code.texts)} source files is a repository", not_applicable=True)
        return Declined(f"the client uses the network ({network}) but has no repository to judge")
    if code.first(params["remote_read"], code.reached_from_repositories()) is None:
        return Declined(f"the client uses the network ({network}) but no recognised server read is reachable "
                        "from its repositories: whether it holds data to cache needs a human")
    return None


def _manifest_asking_for_network(ctx: ScanContext, params: dict[str, Any]) -> str | None:
    for rel in ctx.sources.project_files(ctx.project_root):
        if rel.endswith("AndroidManifest.xml") and not is_test_path(rel):
            if params["manifest_permission"] in (ctx.sources.read_text(ctx.project_root, rel) or ""):
                return rel
    return None
