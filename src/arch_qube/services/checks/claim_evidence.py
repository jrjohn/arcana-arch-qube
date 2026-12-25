"""Evidence for one README claim (rule 23): is the symbol wired, does the test exist, did it run?
Text matching over the project's source index, not a call graph: see docs/readme-claims.md."""
from __future__ import annotations

import re
from pathlib import Path

from arch_qube.domain.claims import JUnitCase, SourceIndex

_DEF_KW = (r"fn|struct|class|trait|interface|func|def|enum|type|object|fun|impl|const|let|var|val|"
           r"mod|protocol|record|typealias|actor|static")


def is_path_like(t: str) -> bool:
    return "/" in t or bool(re.search(r"\.\w{1,5}$", t))


def word(sym: str) -> re.Pattern[str]:
    return re.compile(rf"(?<![\w$]){re.escape(sym)}(?![\w$])")


# ---- wired

def _defines(text: str, sym: str) -> bool:
    s = re.escape(sym)
    return bool(re.search(rf"\b(?:{_DEF_KW})\s+{s}\b", text)
                or re.search(rf"(?m)^\s*(?:export\s+)?(?:pub(?:\([^)]*\))?\s+)?{s}\s*[:=]", text)
                or re.search(rf"(?m)^[\w\s\*]*\b{s}\s*\([^;]*\)\s*\{{", text))  # C / Java-ish


def _defines_in_impl(text: str, owner: str, name: str) -> bool:
    """`fn name` inside an `impl<..> [Trait for] Owner<..> { ... }` or `trait Owner { ... }` block."""
    o = re.escape(owner)
    head = re.compile(rf"(?m)^\s*(?:pub(?:\([^)]*\))?\s+)?(?:unsafe\s+)?"
                      rf"(?:impl\b[^{{;]*?\b{o}\b|trait\s+{o}\b)[^{{;]*\{{")
    fn = re.compile(rf"\bfn\s+{re.escape(name)}\b")
    for m in head.finditer(text):
        depth, i = 1, m.end()
        while i < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        if fn.search(text, m.end(), i):
            return True
    return False


def _resolve_rust_path(idx: SourceIndex, sym: str, crates: dict[str, str]) -> tuple[str, str | None, set[str]]:
    """`crate::mod::Type::method` -> (name, owner type or None, candidate files).
    Only the crate is enforced: `pub use` re-exports make the module segments unreliable."""
    segs = [s for s in sym.split("::") if s]
    name = segs[-1]
    owner = segs[-2] if len(segs) >= 2 and segs[-2][:1].isupper() else None
    files = set(idx.files)
    if segs[0] in crates:
        d = crates[segs[0]]
        files = {f for f in files if f.endswith(".rs") and (not d or f.startswith(d + "/"))}
    return name, owner, files


def why_not_wired(idx: SourceIndex, sym: str, entry: str | None, crates: dict[str, str]) -> str | None:
    """None when non-test code outside the file defining `sym` refers to it (and, when given, the
    `entry` file does), else the reason. `crates` is only needed for Rust paths (`a::b`)."""
    label, owner, candidates = sym, None, set(idx.files)
    if "::" in sym:  # Rust path: crate::module::Item or Type::method
        sym, owner, candidates = _resolve_rust_path(idx, sym, crates)
    defining = {f for f in candidates
                if (_defines_in_impl(idx.files[f], owner, sym) if owner else _defines(idx.files[f], sym))}
    if not defining:
        return f"找不到 `{label}` 的定義 (no definition in non-test code)"
    pat = word(sym)
    if not any(f not in defining and pat.search(t) for f, t in idx.files.items()):
        return (f"`{sym}` 定義在 {sorted(defining)[0]}，但{_where_used(idx, pat, defining)} "
                f"(not referenced from non-test code outside its defining file)")
    return _why_not_in_entry(idx, sym, entry, pat) if entry else None


def _where_used(idx: SourceIndex, pat: re.Pattern[str], defining: set[str]) -> str:
    if any(len(pat.findall(idx.files[f])) > 1 for f in defining):
        return "只在定義檔內部使用"
    if any(pat.search(t) for _, t in idx.all_test_text()):
        return "只有測試在用"
    return "沒有任何呼叫者"


def _why_not_in_entry(idx: SourceIndex, sym: str, entry: str, pat: re.Pattern[str]) -> str | None:
    text = idx.files.get(entry)
    if text is None:
        return f"入口檔 {entry} 不存在或是測試檔 (entry file missing)"
    if not pat.search(text):
        return f"入口檔 {entry} 沒有引用 `{sym}` (entry does not reference it)"
    return None


# ---- tests

def split_file_test(t: str) -> tuple[str, str] | None:
    """`crates/x/tests/a.rs::name` -> (file, name); None for other forms."""
    if "::" not in t:
        return None
    file, _, name = t.rpartition("::")
    return (file, name) if is_path_like(file) and re.fullmatch(r"\w+", name) else None


def find_by_suffix(idx: SourceIndex, file: str) -> str | None:
    """A path relative to a workspace folder (`arcana-app/src/x.rs` for
    `crates/arcana-app/src/x.rs`), when exactly one file matches."""
    hits = [f for f in (*idx.files, *idx.tests) if f.endswith("/" + file)]
    return hits[0] if len(hits) == 1 else None


def defines_test(idx: SourceIndex, rel: str, name: str) -> bool:
    """Is there a test function of this name in that file's test code?"""
    text = idx.tests.get(rel) or idx.rust_inline_tests.get(rel) or ""
    return bool(re.search(rf"\b(?:fn|def|func|fun|function)\s+{re.escape(name)}\b|"
                          rf"\b(?:it|test)\(\s*['\"`]{re.escape(name)}['\"`]", text))


def why_not_passed(cases: list[JUnitCase], t: str) -> str | None:
    """None when the test ran and passed in this CI run, else the reason."""
    ft = split_file_test(t)
    if ft:
        hits = [c for c in cases if c.name == ft[1] or c.name.endswith("::" + ft[1])]
    elif is_path_like(t):
        stem = Path(t).stem
        hits = [c for c in cases if stem and (stem in c.file or stem in c.classname)]
    else:
        hits = [c for c in cases if t in c.name]
    if not hits:
        return "這次 CI 沒有跑到 (not in the JUnit results)"
    if not all(c.ok for c in hits):
        return "這次 CI 沒通過 (failed/errored/skipped in the JUnit results)"
    return None
