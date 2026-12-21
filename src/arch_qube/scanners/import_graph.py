"""Build import dependency graph and check layer violations."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import re

from arch_qube.profiles.loader import FrameworkProfile
from arch_qube.rules.models import Violation, CheckType
from arch_qube.scanners import ts_imports


@dataclass
class ImportEdge:
    source_file: str
    target_import: str
    source_layer: str | None
    target_layer: str | None
    line: int


def build_import_graph(
    source_root: Path,
    profile: FrameworkProfile,
) -> list[ImportEdge]:
    """Walk source files and extract all import edges with layer classification."""
    edges: list[ImportEdge] = []
    LAST_PARSE_STATS.clear()
    rust_ws = profile.import_resolver == "rust_workspace"
    crates = _rust_crate_dirs(source_root) if rust_ws else {}

    for ext in profile.file_extensions:
        for fpath in profile.source_files(source_root, ext):
            # Skip test/spec/mock files — they legitimately import Impl
            if _is_test_file(fpath.name):
                continue
            rel = str(fpath.relative_to(source_root))
            if rust_ws and _is_rust_test(rel):
                continue
            # Gradle/Xcode test source sets (src/test/, src/androidTest/, FooTests/) hold
            # JUnit-named files (FooTest.kt) that _is_test_file's markers miss.
            if _in_test_dir(rel):
                continue
            src_layer = profile.classify_specific(rel)
            if rust_ws and fpath.suffix == ".rs":
                imports = _parse_rust_imports(fpath, source_root, crates)
            else:
                imports = _parse_file_imports(fpath, profile)

            for line_num, target in imports:
                # classify_specific: Go imports a package (a directory, no trailing slash), and the
                # go profile lists the shared domain layer first — together they left
                # internal/domain/{service,dao,repository} unclassified or "domain", so only 3% of
                # arcana-cloud-go's internal import edges were ever checked.
                tgt_layer = profile.classify_specific(target)
                edges.append(ImportEdge(
                    source_file=rel,
                    target_import=target,
                    source_layer=src_layer,
                    target_layer=tgt_layer,
                    line=line_num,
                ))
    return edges


def _below(source: str, target: str, order: list[str]) -> bool:
    """source sits below target in the layer order (dao below repository). Only a lower layer
    implements an upper port; controller -> repository is still skipping a layer
    (2026-11-17: dip_ports let arcana-grpc's controller import UserRepository unflagged)."""
    return source in order and target in order and order.index(source) > order.index(target)


def check_layer_direction(
    edges: list[ImportEdge],
    profile: FrameworkProfile,
) -> list[Violation]:
    """Check for upward or cross-layer import violations (Rule #1)."""
    violations: list[Violation] = []
    layer_order = profile.get_layer_order()

    for edge in edges:
        if edge.source_layer is None or edge.target_layer is None:
            continue
        if edge.source_layer == edge.target_layer:
            continue
        # DI container / wiring files can import from any layer
        if profile.is_wiring_file(edge.source_file):
            continue

        if not profile.is_allowed_dependency(edge.source_layer, edge.target_layer):
            if (edge.target_layer in profile.dip_ports and not _is_impl_target(edge.target_import)
                    and _below(edge.source_layer, edge.target_layer, layer_order)):
                continue  # a LOWER layer implementing an upper layer's interface (dependency inversion)
            violations.append(Violation(
                file=edge.source_file,
                line=edge.line,
                message=(
                    f"Layer violation: '{edge.source_layer}' imports from "
                    f"'{edge.target_layer}' via '{edge.target_import}'"
                ),
                suggestion=(
                    f"'{edge.source_layer}' can only depend on: "
                    f"{profile.allowed_dependencies.get(edge.source_layer, [])}"
                ),
                check_type=CheckType.AST,
            ))
    return violations


def _names_impl(target: str) -> bool:
    """Does the import name an implementation (FooImpl, impl/foo, foo.impl.ts)?"""
    t = target.replace("\\", "/").lower().rstrip("/")
    segs = t.split("/")
    if len(segs) > 1 and segs[-1] in _EXTS:
        segs = segs[:-1]  # C/C++ include "impl/FooImpl.hpp" arrives as impl/FooImpl/hpp
    return "impl" in segs[:-1] or _named_impl(t)


def _named_impl(path: str) -> bool:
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


def _in_impl_dir(path: str) -> bool:
    return "impl" in path.replace("\\", "/").lower().split("/")[:-1]


_EXTS = {"hpp", "hh", "hxx", "h", "cpp", "cc", "cxx", "c", "ts", "tsx", "js", "mjs", "ets",
         "kt", "java", "swift", "cs", "py", "rs", "go"}


def _decl_stem(path: str) -> str:
    """Stem of the last path element: FooServiceImpl.cpp, impl/FooServiceImpl.hpp and the
    import-graph form impl/FooServiceImpl/hpp all give 'fooserviceimpl'."""
    segs = path.replace("\\", "/").lower().rstrip("/").split("/")
    if len(segs) > 1 and segs[-1] in _EXTS:
        return segs[-2]
    name = segs[-1]
    head, dot, ext = name.rpartition(".")
    return head if dot and ext in _EXTS else name


def _is_own_declaration(source_file: str, target: str) -> bool:
    """FooImpl.cpp including FooImpl.hpp (any directory) is the implementation's own header."""
    src = _decl_stem(source_file)
    return bool(src) and src == _decl_stem(target)


_RUST_IMPL_STRUCT = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:struct|enum)\s+(\w+Impl)\b", re.M)


def _rust_type_name(target: str) -> str:
    return target.replace("\\", "/").rstrip("/").split("/")[-1]


def _rust_extends_same_impl(source_root: Path | None, edge: ImportEdge) -> bool:
    """Rust spreads ONE implementation over several files: `impl Foo for BarImpl` in a sibling
    file, `mod bar_impl/{growth,media}.rs` doing `use super::BarImpl; impl BarImpl { .. }`, or
    a private helper `fn create(d: &BarImpl, ..)`. Such a file is BarImpl's own code, the Rust
    counterpart of FooImpl.cpp including its own header -- not another implementation.

    Still reported: a file that defines a DIFFERENT *Impl type (BarImpl building QuxImpl is
    the Impl-to-Impl coupling rule 03 exists to catch), and any file that merely uses BarImpl
    without extending it (2026-12-10: 10 of 13 hits on the Somnics bot were the former kind)."""
    if source_root is None or not edge.source_file.endswith(".rs"):
        return False
    if not _in_impl_dir(edge.source_file):
        return False
    t = _rust_type_name(edge.target_import)
    if not t.lower().endswith("impl") or not t.isidentifier():
        return False
    try:
        text = (source_root / edge.source_file).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    if any(name != t for name in _RUST_IMPL_STRUCT.findall(text)):
        return False  # this file is (also) another implementation
    tn = re.escape(t)
    # child module of the type's own module: impl/bar_impl/growth.rs -> impl/bar_impl/BarImpl
    # (only when that module is named after the type -- `crate::FooImpl` resolves to src/,
    # which every file sits under)
    mod_dir = edge.target_import.replace("\\", "/").replace("r#", "").rsplit("/", 1)[0]
    snake = re.sub(r"(?<!^)(?=[A-Z])", "_", t).lower()
    if (mod_dir.rsplit("/", 1)[-1] == snake
            and edge.source_file.replace("\\", "/").startswith(mod_dir + "/")):
        return True
    # `impl BarImpl {` / `impl Trait for BarImpl {`
    if re.search(rf"\bimpl\b(?:<[^{{;]*>)?[^{{;]*?\b{tn}\b\s*(?:<[^{{;]*>)?\s*(?:where\b[^{{;]*)?\{{", text):
        return True
    # helper taking the implementation as its receiver: fn f(d: &BarImpl, ..)
    return bool(re.search(rf"\bfn\s+\w+\s*(?:<[^>]*>)?\s*\(\s*\w+\s*:\s*&\s*(?:mut\s+)?{tn}\b", text))


def check_impl_import_restriction(
    edges: list[ImportEdge],
    profile: FrameworkProfile,
    source_root: Path | None = None,
) -> list[Violation]:
    """Check that only DI container files import *Impl (Rule #3)."""
    violations: list[Violation] = []

    for edge in edges:
        if not _names_impl(edge.target_import):
            continue

        # The composition root is the one place allowed to wire implementations.
        if profile.is_di_container(edge.source_file):
            continue

        # An implementation may include its OWN header/declaration (FooImpl.cpp ->
        # impl/FooImpl.hpp), never another implementation. Until 2026-11-24 any source file
        # with "impl" in its path was exempt wholesale, so FooImpl including BarImpl -- the
        # exact coupling this rule exists to catch -- was never reported.
        if _is_own_declaration(edge.source_file, edge.target_import):
            continue

        # An implementation's private helpers (impl/mongo/document, impl/mybatis/mapper, a
        # library's org.quartz.impl.matchers) are not other implementations: only an import
        # NAMED *Impl counts when the importer is itself inside an impl/ package.
        if _in_impl_dir(edge.source_file) and not _named_impl(edge.target_import):
            continue

        # Rust: a file that is part of the SAME implementation (extra impl blocks / child
        # module / receiver helper) -- see _rust_extends_same_impl.
        if _rust_extends_same_impl(source_root, edge):
            continue

        violations.append(Violation(
            file=edge.source_file,
            line=edge.line,
            message=f"Direct import of implementation: '{edge.target_import}'",
            suggestion="Import the interface instead. Only DI container should wire Impl.",
            check_type=CheckType.AST,
        ))
    return violations


def _parse_file_imports(
    fpath: Path, profile: FrameworkProfile
) -> list[tuple[int, str]]:
    """Parse imports from a file, returning (line_number, target) pairs.

    Imports come from the tree-sitter syntax tree when the grammar loads (comments, strings and
    multi-line imports handled); otherwise from the profile's line regex (see ts_imports)."""
    try:
        text = fpath.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []

    raw = ts_imports.extract_imports(fpath.suffix, text)
    _record(fpath.suffix, raw is not None)
    if raw is not None and fpath.stem == "index":
        # A barrel re-exporting its own sub-modules (`export * from './impl/x'` in index.ts) is
        # module structure, not a dependency -- the same exemption Rust's `pub use child::X` has.
        raw = [(i, t) for i, t in raw if not (t.startswith("./") and ts_imports.is_reexport(i, t))]
    if fpath.suffix == ".go":
        # Go import paths are used as written (no relative / dotted-name resolution).
        return raw if raw is not None else _parse_go_imports(text.splitlines())

    if raw is None:
        pattern = re.compile(profile.import_pattern)
        raw = []
        for i, line in enumerate(text.splitlines(), 1):
            m = pattern.search(line)
            if m:
                raw.append((i, m.group(1)))
    return [(i, _normalize_target(t, fpath, profile)) for i, t in raw]


def _normalize_target(target: str, fpath: Path, profile: FrameworkProfile) -> str:
    # For relative imports in TS/JS, try to resolve
    if target.startswith("."):
        from arch_qube.scanners.parsers.typescript import resolve_import
        # Walk up to find source root
        for sr in profile.source_roots:
            try:
                root = _find_source_root(fpath, sr)
                if root:
                    resolved = resolve_import(fpath, target, root)
                    if resolved:
                        target = resolved
                    break
            except Exception:
                pass
    # For Java imports, extract layer path
    elif "." in target:
        from arch_qube.scanners.parsers.java import import_to_layer_path
        target = import_to_layer_path(target)
    return target


# Which parser produced each extension's imports in the last build_import_graph() call:
# {ext: {"tree_sitter": files, "regex": files}}. Reported so a fallback is never silent.
LAST_PARSE_STATS: dict[str, dict[str, int]] = {}


def _record(ext: str, used_tree_sitter: bool) -> None:
    d = LAST_PARSE_STATS.setdefault(ext, {"tree_sitter": 0, "regex": 0})
    d["tree_sitter" if used_tree_sitter else "regex"] += 1


def import_parser_report(profile: FrameworkProfile) -> dict[str, dict]:
    """{ext: {"mode": "tree-sitter (...)" | "regex fallback (...)", "files": {...}}} for every
    extension the profile scans."""
    out = {}
    for ext in profile.file_extensions:
        stats = LAST_PARSE_STATS.get(ext, {"tree_sitter": 0, "regex": 0})
        mode = ts_imports.mode_for_ext(ext)
        if stats["regex"] and stats["tree_sitter"]:
            mode += f"; {stats['regex']} file(s) fell back to regex"
        out[ext] = {"mode": mode, "files": stats}
    return out


_RUST_USE = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?use\s+(?:::)?([A-Za-z0-9_:]+)")


def _rust_crate_dirs(root: Path) -> dict[str, str]:
    """{crate_name_with_underscores: "<dir relative to root>/src"} for every workspace crate."""
    out: dict[str, str] = {}
    for toml in root.rglob("Cargo.toml"):
        if "target" in toml.relative_to(root).parts:
            continue
        m = re.search(r'^\[package\][^\[]*?^name\s*=\s*"([^"]+)"',
                      toml.read_text(encoding="utf-8", errors="ignore"), re.M | re.S)
        if m:
            d = toml.parent.relative_to(root).as_posix()
            out[m.group(1).replace("-", "_")] = (d + "/src") if d != "." else "src"
    return out


def _is_rust_test(rel: str) -> bool:
    """Integration tests (tests/), `tests.rs` / `*_tests.rs` test modules, benches and examples
    wire concrete types on purpose."""
    parts = rel.split("/")
    name = parts[-1]
    return (any(p in ("tests", "benches", "examples") for p in parts[:-1])
            or name == "tests.rs" or name.endswith("_tests.rs"))


_STRIP_CODE = re.compile(r'"(\\.|[^"\\])*"|\'(\\.|[^\'\\])\'|//.*$')


def blank_rust_cfg_test(lines: list[str]) -> list[str]:
    """`lines` with every `#[cfg(test)]` item blanked (same length, so line numbers hold).

    The item is whatever follows the attribute (after further attributes): `mod tests;`,
    `mod tests { ... }`, a test-only fn or impl. Only that item goes — code after it is still
    read (stopping at the first #[cfg(test)] would hide a non-test fn below a test helper)."""
    out = list(lines)
    n, i = len(lines), 0
    while i < n:
        s = lines[i].strip()
        if not s.startswith("#[cfg(test)]"):
            i += 1
            continue
        rest = s[len("#[cfg(test)]"):].strip()
        j = i if rest and not rest.startswith("//") else i + 1
        while j < n and j != i and (not lines[j].strip() or lines[j].strip().startswith(("#[", "//"))):
            j += 1
        end = _rust_item_end(lines, j, skip_attr=(j == i)) if j < n else n - 1
        for k in range(i, min(end, n - 1) + 1):
            out[k] = ""
        i = end + 1
    return out


def _rust_item_end(lines: list[str], start: int, skip_attr: bool = False) -> int:
    """0-based index of the last line of the item starting at `start`: the `;` that ends a
    braceless item, or the brace closing its body."""
    depth, opened = 0, False
    for j in range(start, len(lines)):
        code = _STRIP_CODE.sub("", lines[j])
        if skip_attr and j == start:
            code = code.split("]", 1)[-1]
        for ch in code:
            if ch == "{":
                depth += 1
                opened = True
            elif ch == "}":
                depth -= 1
                if opened and depth == 0:
                    return j
            elif ch == ";" and depth == 0:
                return j
    return len(lines) - 1


def _expand_use(tree: str) -> list[str]:
    """`a::{b, c::{d, self}, e as f}` -> [a::b, a::c::d, a::c, a::e]; a glob `a::*` -> a."""
    tree = re.sub(r"\s+", "", re.sub(r"\s+as\s+\w+", "", tree))
    i = tree.find("{")
    if i < 0:
        return [tree[:-3] if tree.endswith("::*") else tree]
    prefix, inner = tree[:i], tree[i + 1: tree.rfind("}")]
    parts, depth, cur = [], 0, ""
    for ch in inner:
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
            continue
        depth += ch == "{"
        depth -= ch == "}"
        cur += ch
    parts.append(cur)
    out = []
    for part in parts:
        if not part:
            continue
        for leaf in _expand_use(part):
            out.append(prefix.rstrip(":") if leaf == "self" else prefix + leaf)
    return out


def _rust_use_statements(lines: list[str]):
    """(line number, is_pub, [use paths]) per `use` declaration in the syntax tree; the line
    regex below is the fallback when the rust grammar is unavailable."""
    stmts = ts_imports.rust_use_statements("\n".join(lines))
    _record(".rs", stmts is not None)
    if stmts is not None:
        for line, is_pub, tree in stmts:
            tree = tree.strip()
            if tree.startswith("::"):
                tree = tree[2:]
            yield line, is_pub, [p for p in _expand_use(tree) if p]
        return
    i, n = 0, len(lines)
    while i < n:
        m = _RUST_USE_HEAD.match(lines[i])
        if not m:
            i += 1
            continue
        start, stmt = i, lines[i][m.end():]
        while ";" not in stmt and i + 1 < n:
            i += 1
            stmt += " " + _STRIP_CODE.sub("", lines[i])
        i += 1
        stmt = stmt.split(";", 1)[0].lstrip()
        if stmt.startswith("::"):
            stmt = stmt[2:]
        yield start + 1, bool(m.group(1)), [p for p in _expand_use(stmt) if p]


_RUST_USE_HEAD = re.compile(r"^\s*(pub(?:\([^)]*\))?\s+)?use\s+")


def _parse_rust_imports(fpath: Path, root: Path, crates: dict[str, str]) -> list[tuple[int, str]]:
    """`use` paths resolved to project-relative module paths:
    crate::a::b -> <crate>/src/a/b, super::x -> parent module dir, other_ws_crate::a -> its dir.
    Brace groups are expanded (`use a::{B, c::D}` is two imports), so an item-level layer can
    tell `MenuLocation` from `MenuRegistry` in the same group.
    External crates stay as written with '::' (egui::Ui), so a layer path "egui::" can name them.
    #[cfg(test)] items are skipped: the inline test module wires concrete types on purpose."""
    try:
        lines = fpath.read_text(encoding="utf-8", errors="ignore").splitlines()
    except OSError:
        return []
    lines = blank_rust_cfg_test(lines)
    rel = fpath.relative_to(root).as_posix()
    # the module directory of this file: a/b.rs is module a/b; a/mod.rs, lib.rs, main.rs are a/
    parts = rel.split("/")
    mod_dir = parts[:-1] if parts[-1] in ("mod.rs", "lib.rs", "main.rs") else parts[:-1] + [parts[-1][:-3]]
    src_idx = max((i for i, p in enumerate(parts[:-1]) if p == "src"), default=None)
    crate_src = parts[: src_idx + 1] if src_idx is not None else parts[:-1]
    out: list[tuple[int, str]] = []
    for i, is_pub, paths in _rust_use_statements(lines):
        for path in paths:
            segs = [x for x in path.split("::") if x]
            if not segs:
                continue
            head = segs[0]
            if head == "crate":
                base, rest = crate_src, segs[1:]
            elif head in ("super", "self"):
                base, rest = list(mod_dir), segs
                while rest and rest[0] in ("super", "self"):
                    if rest.pop(0) == "super" and len(base) > len(crate_src):
                        base = base[:-1]
            elif head in crates:
                base, rest = crates[head].split("/"), segs[1:]
            elif ((root / "/".join(mod_dir) / f"{_raw_ident(head)}.rs").is_file()
                  or (root / "/".join(mod_dir) / _raw_ident(head)).is_dir()):
                if is_pub:
                    continue  # a module re-exporting its own child (`pub use view::show`) is structure
                base, rest = list(mod_dir), segs  # a child module of this one (`use shell::Shell`)
            else:
                out.append((i, path.lstrip(":")))
                continue
            out.append((i, "/".join(base + rest)))
    return out


def _raw_ident(name: str) -> str:
    """`r#impl` names the module file impl.rs (a raw identifier, since `impl` is a keyword).
    Without this, `pub use r#impl::FooImpl;` in a lib.rs/mod.rs -- a module re-exporting its own
    child -- looked like an import of someone else's Impl, which is why the rust profiles had to
    list every lib.rs and mod.rs as a "DI container" (until 0.5.7)."""
    return name.removeprefix("r#")


_SWIFT_IMPL_REF = re.compile(r"\b([A-Z][A-Za-z0-9_]*Impl)\b")
_SWIFT_DECL = re.compile(
    r"\b(?:class|struct|actor|enum|extension|protocol|typealias)\s+([A-Z][A-Za-z0-9_]*Impl)\b")
_SWIFT_STRIP = re.compile(r'//.*$|"(?:\\.|[^"\\])*"')


def check_swift_impl_references(source_root: Path, profile: FrameworkProfile) -> list[Violation]:
    """Rule #3 for Swift. A Swift target is one module: files never import each other, so the
    import graph cannot see a view model using `OfflineFirstUserRepositoryImpl`. Until 0.5.7 the
    rule still reported "evaluated, 100%" for ios. Here every reference to a type named *Impl
    (construction, cast, annotation) outside the composition root and outside the file that
    declares that type is a violation."""
    out: list[Violation] = []
    for fpath in profile.source_files(source_root, ".swift"):
        if _is_test_file(fpath.name):
            continue
        rel = fpath.relative_to(source_root).as_posix()
        if profile.is_di_container(rel) or "/tests/" in "/" + rel.lower():
            continue
        try:
            text = fpath.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        text = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.DOTALL)
        lines = [_SWIFT_STRIP.sub("", ln) for ln in text.splitlines()]
        own = {m.group(1) for ln in lines for m in _SWIFT_DECL.finditer(ln)}
        for i, ln in enumerate(lines, 1):
            for name in dict.fromkeys(m.group(1) for m in _SWIFT_IMPL_REF.finditer(ln)):
                if name in own:
                    continue
                out.append(Violation(
                    file=rel, line=i,
                    message=f"Non-DI file references implementation {name}",
                    suggestion="Depend on the protocol; only the composition root (DI) may name "
                               "a concrete *Impl.",
                    check_type=CheckType.AST,
                ))
    return out


def _is_impl_target(target: str) -> bool:
    t = target.lower().rstrip("/")
    last = t.rsplit("/", 1)[-1]
    return "/impl/" in t + "/" or last.endswith("impl") or last.endswith("_impl") or ".impl." in t


def _parse_go_imports(lines: list[str]) -> list[tuple[int, str]]:
    """Only real Go imports: `import "x"` and the lines of an `import ( ... )` block. The go
    profile's pattern (any double-quoted string) also matched every string literal, so a URL like
    "/api/service/x" in a service file became a fake cross-layer import."""
    import re
    out: list[tuple[int, str]] = []
    in_block = False
    for i, line in enumerate(lines, 1):
        s = line.strip()
        if in_block:
            if s.startswith(")"):
                in_block = False
                continue
            m = re.search(r'"([^"]+)"', s)
            if m and not s.startswith("//"):
                out.append((i, m.group(1)))
        elif s.startswith("import ("):
            in_block = True
        elif s.startswith("import "):
            m = re.search(r'"([^"]+)"', s)
            if m:
                out.append((i, m.group(1)))
        elif s.startswith(("func ", "type ", "var ", "const ")):
            break  # imports are over
    return out


_TEST_SOURCE_DIRS = {"test", "tests", "androidtest", "__tests__", "testfixtures"}


def _in_test_dir(rel: str) -> bool:
    """A file inside a test source set: a directory named test/tests/androidTest, or an Xcode
    test target (<Target>Tests/, <Target>UITests/)."""
    dirs = rel.replace("\\", "/").split("/")[:-1]
    return any(d.lower() in _TEST_SOURCE_DIRS or d.endswith("Tests") for d in dirs)


def _is_test_file(filename: str) -> bool:
    """Check if file is a test/spec/mock file."""
    lower = filename.lower()
    return any(p in lower for p in (".spec.", ".test.", "_test.", "_spec.", "mock.", "stub.", "fixture."))


from fnmatch import fnmatchcase


def _find_source_root(fpath: Path, source_root_pattern: str) -> Path | None:
    """Find the source root directory by walking up from file."""
    current = fpath.parent
    target = source_root_pattern.rstrip("/").split("/")[-1]
    while current != current.parent:
        if current.name == target or ("*" in target and fnmatchcase(current.name, target)):
            return current
        current = current.parent
    return None
