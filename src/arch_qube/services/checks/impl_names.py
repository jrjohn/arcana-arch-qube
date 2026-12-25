"""Does an import, a file or a piece of code name a concrete *Impl? (rules 01, 02, 03, 04)"""
from __future__ import annotations

import re

_EXTS = {"hpp", "hh", "hxx", "h", "cpp", "cc", "cxx", "c", "ts", "tsx", "js", "mjs", "ets",
         "kt", "java", "swift", "cs", "py", "rs", "go"}


def names_impl(target: str) -> bool:
    """Does the import name an implementation (FooImpl, impl/foo, foo.impl.ts)?"""
    t = target.replace("\\", "/").lower().rstrip("/")
    segs = t.split("/")
    if len(segs) > 1 and segs[-1] in _EXTS:
        segs = segs[:-1]  # C/C++ include "impl/FooImpl.hpp" arrives as impl/FooImpl/hpp
    return "impl" in segs[:-1] or named_impl(t)


def named_impl(path: str) -> bool:
    """The imported unit itself is an implementation by NAME (FooImpl, foo_impl, foo.impl.ts),
    as opposed to merely living in an impl/ directory."""
    t = path.replace("\\", "/").lower().rstrip("/")
    segs = t.split("/")
    if len(segs) > 1 and segs[-1] in _EXTS:
        segs = segs[:-1]
    last = segs[-1]
    head, dot, ext = last.rpartition(".")
    if dot and ext in _EXTS:
        last = head
    return last.endswith("impl") or ".impl." in last + "."


def in_impl_dir(path: str) -> bool:
    return "impl" in path.replace("\\", "/").lower().split("/")[:-1]


def _decl_stem(path: str) -> str:
    """Stem of the last path element: FooServiceImpl.cpp, impl/FooServiceImpl.hpp and the
    import-graph form impl/FooServiceImpl/hpp all give 'fooserviceimpl'."""
    segs = path.replace("\\", "/").lower().rstrip("/").split("/")
    if len(segs) > 1 and segs[-1] in _EXTS:
        return segs[-2]
    name = segs[-1]
    head, dot, ext = name.rpartition(".")
    return head if dot and ext in _EXTS else name


def is_own_declaration(source_file: str, target: str) -> bool:
    """FooImpl.cpp including FooImpl.hpp (any directory) is the implementation's own header."""
    src = _decl_stem(source_file)
    return bool(src) and src == _decl_stem(target)


def is_impl_target(target: str) -> bool:
    t = target.lower().rstrip("/")
    last = t.rsplit("/", 1)[-1]
    return "/impl/" in t + "/" or last.endswith("impl") or last.endswith("_impl") or ".impl." in t


_RUST_IMPL_STRUCT = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:struct|enum)\s+(\w+Impl)\b", re.M)


def rust_impl_type(source_file: str, target: str) -> str | None:
    """The *Impl type a Rust file inside an impl/ directory imports, else None."""
    if not source_file.endswith(".rs") or not in_impl_dir(source_file):
        return None
    t = target.replace("\\", "/").rstrip("/").split("/")[-1]
    return t if t.lower().endswith("impl") and t.isidentifier() else None


def rust_extends_impl(source_file: str, target: str, impl_type: str, text: str) -> bool:
    """Rust spreads ONE implementation over several files: `impl Foo for BarImpl` in a sibling
    file, `mod bar_impl/{growth,media}.rs` doing `use super::BarImpl; impl BarImpl { .. }`, or
    a private helper `fn create(d: &BarImpl, ..)`. Such a file is BarImpl's own code, the Rust
    counterpart of FooImpl.cpp including its own header -- not another implementation.

    Still reported: a file that defines a DIFFERENT *Impl type (BarImpl building QuxImpl is
    the Impl-to-Impl coupling rule 03 exists to catch), and any file that merely uses BarImpl
    without extending it (2026-12-10: 10 of 13 hits on the Somnics bot were the former kind)."""
    if any(name != impl_type for name in _RUST_IMPL_STRUCT.findall(text)):
        return False  # this file is (also) another implementation
    if _is_child_module_of(source_file, target, impl_type):
        return True
    tn = re.escape(impl_type)
    # `impl BarImpl {` / `impl Trait for BarImpl {`
    if re.search(rf"\bimpl\b(?:<[^{{;]*>)?[^{{;]*?\b{tn}\b\s*(?:<[^{{;]*>)?\s*(?:where\b[^{{;]*)?\{{", text):
        return True
    # helper taking the implementation as its receiver: fn f(d: &BarImpl, ..)
    return bool(re.search(rf"\bfn\s+\w+\s*(?:<[^>]*>)?\s*\(\s*\w+\s*:\s*&\s*(?:mut\s+)?{tn}\b", text))


def _is_child_module_of(source_file: str, target: str, impl_type: str) -> bool:
    """impl/bar_impl/growth.rs -> impl/bar_impl/BarImpl (only when that module is named after the
    type -- `crate::FooImpl` resolves to src/, which every file sits under)."""
    mod_dir = target.replace("\\", "/").replace("r#", "").rsplit("/", 1)[0]
    snake = re.sub(r"(?<!^)(?=[A-Z])", "_", impl_type).lower()
    return (mod_dir.rsplit("/", 1)[-1] == snake
            and source_file.replace("\\", "/").startswith(mod_dir + "/"))


_SWIFT_IMPL_REF = re.compile(r"\b([A-Z][A-Za-z0-9_]*Impl)\b")
_SWIFT_DECL = re.compile(
    r"\b(?:class|struct|actor|enum|extension|protocol|typealias)\s+([A-Z][A-Za-z0-9_]*Impl)\b")
_SWIFT_STRIP = re.compile(r'//.*$|"(?:\\.|[^"\\])*"')


def swift_impl_references(text: str) -> list[tuple[int, str]]:
    """(line, type name) for every reference to a type named *Impl (construction, cast, annotation)
    that the file does not declare itself."""
    text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.DOTALL)
    lines = [_SWIFT_STRIP.sub("", ln) for ln in text.splitlines()]
    own = {m.group(1) for ln in lines for m in _SWIFT_DECL.finditer(ln)}
    return [(i, name) for i, ln in enumerate(lines, 1)
            for name in dict.fromkeys(m.group(1) for m in _SWIFT_IMPL_REF.finditer(ln)) if name not in own]


# ---- file names

def is_impl_file_name(name: str) -> bool:
    """Check if filename suggests an implementation (case-insensitive)."""
    lower = name.lower()
    return (
        lower.endswith("impl")
        or lower.endswith(".impl")
        or lower.endswith("_impl")
        or lower.endswith("-impl")
    )


def _strip_impl_suffix(name: str) -> str:
    """Remove Impl suffix from a name."""
    for suffix in ("Impl", "impl", "_impl", "-impl", ".impl"):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


def _is_known_impl_pattern(name: str) -> bool:
    """Check if name follows known implementation patterns (e.g. OfflineFirst*, *Repository, *Adapter)."""
    lower = name.lower()
    return any(p in lower for p in ("repository", "adapter", "factory", "provider", "delegate", "proxy"))


def _is_module_init(name: str) -> bool:
    """Check if file is a language module initializer (not an impl class)."""
    lower = name.lower()
    return lower in ("__init__", "mod", "index", "barrel")


def _is_test_or_util(name: str) -> bool:
    lower = name.lower()
    return any(k in lower for k in ("test", "spec", "mock", "stub", "fixture", "helper", "util", "mod", "__init__"))


def breaks_impl_naming(stem: str) -> bool:
    """A file in impl/ whose name neither ends in Impl nor marks it as a helper, a module
    initializer or a known implementation pattern."""
    return (_strip_impl_suffix(stem) == stem and not _is_test_or_util(stem)
            and not _is_module_init(stem) and not _is_known_impl_pattern(stem))
