"""Domain-oriented modules and their public surface (rule 22).

Fowler (Presentation Domain Data Layering): once a layer grows, "split your top level into domain
oriented modules which are internally layered". The layer rules cannot see one module reaching into
another's internals; this check can. A module is a directory directly under one of the profile's
modules.roots that contains files (features/users/..., not a flat screens/Home.kt)."""
from __future__ import annotations

from fnmatch import fnmatch

_SHARED_MODULES = {"shared", "common", "core", "ui", "components"}


def module_of(path: str, roots: list[str]) -> str | None:
    p = "/" + path.strip("/")
    for root in roots:
        i = p.find("/" + root)
        if i < 0:
            continue
        rest = p[i + 1 + len(root):].split("/")
        if len(rest) >= 2 and rest[0]:  # a directory under the root, with something inside it
            return root + rest[0]
    return None


def _is_public(target: str, module: str, patterns: list[str]) -> bool:
    inside = target.split(module, 1)[-1].strip("/")
    name = inside.rsplit("/", 1)[-1]
    stem = name.split(".")[0]
    for pat in patterns:
        if pat.endswith("/") and (inside + "/").startswith(pat):
            return True
        if fnmatch(name, pat) or fnmatch(stem, pat) or fnmatch(name, pat.rsplit(".", 1)[0]):
            return True
    return False


def may_use(target: str, module: str, public: list[str]) -> bool:
    """May another module import `target`, which belongs to `module`?"""
    return module.rsplit("/", 1)[-1].lower() in _SHARED_MODULES or _is_public(target, module, public)
