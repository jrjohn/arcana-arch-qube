"""README promise gate (rule #23 readme-claims). See docs/readme-claims.md.

Every feature the README lists must map to a claim in docs/readme-claims.yaml, and each claim must
prove it is wired (a symbol referenced from non-test code outside its defining file) and tested.
2026-12-09: circuit breaker / WASM plugins / SSR / CRDT sync were all in READMEs, had code and
tests, and no caller."""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from arch_qube.rules.models import CheckType, Violation
from arch_qube.scanners.content_checks import _SKIP_DIRS, _is_test_path
from arch_qube.scanners.import_graph import blank_rust_cfg_test

CLAIMS_FILE = "docs/readme-claims.yaml"
NOT_CHECKED_BANNER = "README CLAIMS NOT CHECKED"
_SOURCE_EXT = {".rs", ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".kt", ".kts", ".java",
               ".swift", ".go", ".c", ".h", ".cc", ".cpp", ".hpp", ".ets", ".vue", ".cs", ".dart",
               ".m", ".mm"}
_FEATURE_HEADING = re.compile(r"feature|功能|特色|capabilit|highlight", re.I)
_EXPERIMENTAL = re.compile(r"實驗中|experimental", re.I)
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_BULLET = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(.*)$")
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}")
_DEF_KW = (r"fn|struct|class|trait|interface|func|def|enum|type|object|fun|impl|const|let|var|val|"
           r"mod|protocol|record|typealias|actor|static")


def _norm(text: str) -> str:
    """Drop markdown decoration so a snippet matches however the README formats it."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)  # links / images -> their text
    text = re.sub(r"[*_`~]", "", text)
    return re.sub(r"\s+", " ", text).strip().lower()


@dataclass
class FeatureItem:
    line: int
    text: str


def feature_items(readme: str) -> list[FeatureItem]:
    """Bullet items and table data rows inside Feature/功能 sections."""
    items: list[FeatureItem] = []
    level = 0  # heading level of the feature section we are in; 0 = not in one
    in_code = False
    table_header_pending = False
    for no, raw in enumerate(readme.splitlines(), 1):
        if raw.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        h = _HEADING.match(raw)
        if h:
            lv = len(h.group(1))
            if level and lv <= level:
                level = 0
            if not level and _FEATURE_HEADING.search(h.group(2)):
                level = lv
            table_header_pending = True
            continue
        if not level:
            continue
        if raw.strip().startswith("|"):
            if _TABLE_SEP.match(raw.strip().lstrip("|")):
                table_header_pending = False
                continue
            if table_header_pending:
                continue  # header row; its separator follows
            cells = [c.strip() for c in raw.strip().strip("|").split("|")]
            if any(cells):
                items.append(FeatureItem(no, " | ".join(cells)))
            continue
        table_header_pending = True
        b = _BULLET.match(raw)
        if b and b.group(1).strip():
            items.append(FeatureItem(no, b.group(1).strip()))
    return items


@dataclass
class SourceIndex:
    root: Path
    files: dict[str, str] = field(default_factory=dict)  # rel -> non-test text (test parts blanked)
    tests: dict[str, str] = field(default_factory=dict)  # rel -> test file text
    rust_inline_tests: dict[str, str] = field(default_factory=dict)  # rel -> #[cfg(test)] text
    _crates: dict[str, str] | None = None

    @classmethod
    def build(cls, root: Path) -> "SourceIndex":
        idx = cls(root)
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS and not d.startswith(".")]
            for name in filenames:
                p = Path(dirpath) / name
                if p.suffix not in _SOURCE_EXT:
                    continue
                rel = p.relative_to(root).as_posix()
                try:
                    text = p.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                if _is_test_path(rel):
                    idx.tests[rel] = text
                    continue
                if p.suffix == ".rs" and "#[cfg(test)]" in text:
                    lines = text.splitlines()
                    kept = blank_rust_cfg_test(lines)
                    idx.rust_inline_tests[rel] = "\n".join(
                        a for a, b in zip(lines, kept) if a != b)
                    text = "\n".join(kept)
                idx.files[rel] = text
        return idx

    def all_test_text(self):
        yield from self.tests.items()
        yield from self.rust_inline_tests.items()


def _defines(text: str, sym: str) -> bool:
    s = re.escape(sym)
    return bool(re.search(rf"\b(?:{_DEF_KW})\s+{s}\b", text)
                or re.search(rf"(?m)^\s*(?:export\s+)?(?:pub(?:\([^)]*\))?\s+)?{s}\s*[:=]", text)
                or re.search(rf"(?m)^[\w\s\*]*\b{s}\s*\([^;]*\)\s*\{{", text))  # C / Java-ish


def _word(sym: str) -> re.Pattern:
    return re.compile(rf"(?<![\w$]){re.escape(sym)}(?![\w$])")


def _rust_crate_dirs(idx: SourceIndex) -> dict[str, str]:
    """Rust crate name (`arcana_sync`) -> its directory (`crates/arcana-sync`). Cargo names use
    `-`, paths in code use `_`; the [package] name wins over the folder name."""
    if idx._crates is not None:
        return idx._crates
    crates: dict[str, str] = {}
    for dirpath, dirnames, filenames in os.walk(idx.root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS and not d.startswith(".")]
        if "Cargo.toml" not in filenames:
            continue
        d = Path(dirpath)
        rel = d.relative_to(idx.root).as_posix()
        try:
            m = re.search(r'(?ms)^\[package\][^\[]*?^\s*name\s*=\s*"([^"]+)"',
                          (d / "Cargo.toml").read_text(encoding="utf-8", errors="ignore"))
        except OSError:
            m = None
        name = m.group(1) if m else d.name
        crates[name.replace("-", "_")] = "" if rel == "." else rel
    idx._crates = crates
    return crates


def _resolve_rust_path(idx: SourceIndex, sym: str) -> tuple[str, str | None, set[str]]:
    """`crate::mod::Type::method` -> (name, owner type or None, candidate files).
    Only the crate is enforced: `pub use` re-exports make the module segments unreliable."""
    segs = [s for s in sym.split("::") if s]
    name = segs[-1]
    owner = segs[-2] if len(segs) >= 2 and segs[-2][:1].isupper() else None
    files = set(idx.files)
    crates = _rust_crate_dirs(idx)
    if segs[0] in crates:
        d = crates[segs[0]]
        files = {f for f in files if f.endswith(".rs") and (not d or f.startswith(d + "/"))}
    return name, owner, files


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


def _check_wired_path(idx: SourceIndex, path: str) -> str | None:
    """A wired file (script, workflow): it must exist and something outside it must name it."""
    f = idx.root / path
    if not f.is_file() or _is_test_path(path):
        return f"找不到 `{path}` (wired file missing)"
    base = re.compile(rf"(?<![\w.-]){re.escape(Path(path).name)}(?![\w.-])")
    for dirpath, dirnames, filenames in os.walk(idx.root):
        dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS
                       and (not d.startswith(".") or d in (".github", ".gitlab"))]
        for n in filenames:
            p = Path(dirpath) / n
            rel = p.relative_to(idx.root).as_posix()
            if rel == path or rel.startswith("docs/") or n.lower().endswith(".md") \
                    or _is_test_path(rel):
                continue
            try:
                if p.stat().st_size < 2_000_000 and base.search(
                        p.read_text(encoding="utf-8", errors="ignore")):
                    return None
            except OSError:
                continue
    return f"`{path}` 存在，但沒有任何非測試檔引用它 (nothing outside it references it)"


def check_wired(idx: SourceIndex, sym: str, entry: str | None) -> str | None:
    """None when wired, else the reason it is not."""
    if "::" not in sym and _is_path_like(sym):
        return _check_wired_path(idx, sym)
    label = sym
    owner = None
    candidates = set(idx.files)
    if "::" in sym:  # Rust path: crate::module::Item or Type::method
        sym, owner, candidates = _resolve_rust_path(idx, sym)
    pat = _word(sym)
    defining = {f for f in candidates
                if (_defines_in_impl(idx.files[f], owner, sym) if owner
                    else _defines(idx.files[f], sym))}
    if not defining:
        return f"找不到 `{label}` 的定義 (no definition in non-test code)"
    users = {f for f, t in idx.files.items() if f not in defining and pat.search(t)}
    if not users:
        only_tests = any(pat.search(t) for _, t in idx.all_test_text())
        same_file = any(len(pat.findall(idx.files[f])) > 1 for f in defining)
        where = ("只在定義檔內部使用" if same_file else
                 "只有測試在用" if only_tests else "沒有任何呼叫者")
        return (f"`{sym}` 定義在 {sorted(defining)[0]}，但{where} "
                f"(not referenced from non-test code outside its defining file)")
    if entry:
        text = idx.files.get(entry)
        if text is None:
            return f"入口檔 {entry} 不存在或是測試檔 (entry file missing)"
        if not pat.search(text):
            return f"入口檔 {entry} 沒有引用 `{sym}` (entry does not reference it)"
    return None


def _is_path_like(t: str) -> bool:
    return "/" in t or bool(re.search(r"\.\w{1,5}$", t))


def _split_file_test(t: str) -> tuple[str, str] | None:
    """`crates/x/tests/a.rs::name` -> (file, name); None for other forms."""
    if "::" not in t:
        return None
    file, _, name = t.rpartition("::")
    return (file, name) if _is_path_like(file) and re.fullmatch(r"\w+", name) else None


def _find_file(idx: SourceIndex, root: Path, file: str) -> str | None:
    """Repo-relative path; also accepts a path relative to a workspace folder
    (`arcana-app/src/x.rs` for `crates/arcana-app/src/x.rs`) when exactly one file matches."""
    if (root / file).is_file():
        return file
    hits = [f for f in (*idx.files, *idx.tests) if f.endswith("/" + file)]
    return hits[0] if len(hits) == 1 else None


def check_test_exists(idx: SourceIndex, root: Path, t: str) -> bool:
    ft = _split_file_test(t)
    if ft:  # the test function must exist in that file's test code
        rel = _find_file(idx, root, ft[0])
        if rel is None:
            return False
        text = idx.tests.get(rel) or idx.rust_inline_tests.get(rel) or ""
        return bool(re.search(rf"\b(?:fn|def|func|fun|function)\s+{re.escape(ft[1])}\b|"
                              rf"\b(?:it|test)\(\s*['\"`]{re.escape(ft[1])}['\"`]", text))
    if _is_path_like(t):
        return (root / t).exists()
    pat = _word(t)
    return any(pat.search(text) for _, text in idx.all_test_text())


@dataclass
class JUnitCase:
    name: str
    classname: str
    file: str
    ok: bool


def load_junit(paths: list[Path]) -> list[JUnitCase]:
    cases: list[JUnitCase] = []
    for p in paths:
        root = ET.parse(p).getroot()
        for tc in root.iter("testcase"):
            bad = any(tc.find(tag) is not None for tag in ("failure", "error", "skipped"))
            cases.append(JUnitCase(tc.get("name", ""), tc.get("classname", ""),
                                   tc.get("file", ""), not bad))
    return cases


def _junit_status(cases: list[JUnitCase], t: str) -> str | None:
    """None when the test ran and passed in this CI run, else the reason."""
    ft = _split_file_test(t)
    if ft:
        hits = [c for c in cases if c.name == ft[1] or c.name.endswith("::" + ft[1])]
    elif _is_path_like(t):
        stem = Path(t).stem
        hits = [c for c in cases if stem and (stem in c.file or stem in c.classname)]
    else:
        hits = [c for c in cases if t in c.name]
    if not hits:
        return "這次 CI 沒有跑到 (not in the JUnit results)"
    if not all(c.ok for c in hits):
        return "這次 CI 沒通過 (failed/errored/skipped in the JUnit results)"
    return None


def _readme_path(root: Path) -> Path | None:
    for name in ("README.md", "readme.md", "Readme.md", "README.MD"):
        if (root / name).is_file():
            return root / name
    return None


def check_readme_claims(project_root: Path, junit: list[Path] | None = None
                        ) -> list[Violation] | None:
    """Violations. A missing claims file is itself a violation (critical, blocks the build).

    Until 0.7.6 a missing file returned None (rule NOT EVALUATED, excluded from the score), so a
    repo that never wrote one scored PASS 100 while the banner said "From v0.7.0 a missing claims
    file fails the build" — the v0.7.0 switch was documented but never implemented."""
    claims_path = project_root / CLAIMS_FILE
    out: list[Violation] = []
    if not claims_path.is_file():
        out.append(Violation(
            file=CLAIMS_FILE, line=0,
            message=(f"{NOT_CHECKED_BANNER}: 缺少 {CLAIMS_FILE},沒有任何東西驗證 README 的功能"
                     "有實作、有接上、有測試"),
            suggestion=("依 README 實際宣稱的功能寫 docs/readme-claims.yaml(格式見 arch-qube "
                        "docs/readme-claims.md);README 沒有功能清單時寫 `version: 1` + `claims: []`"),
            check_type=CheckType.AST))
        return out

    def v(file: str, line: int, msg: str, fix: str = "") -> None:
        out.append(Violation(file=file, line=line, message=msg, suggestion=fix,
                             check_type=CheckType.AST))

    try:
        data = yaml.safe_load(claims_path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as e:
        v(CLAIMS_FILE, 0, f"對照檔不是合法 YAML: {e}")
        return out
    readme_path = _readme_path(project_root)
    if readme_path is None:
        v("README.md", 0, "有對照檔但找不到 README.md")
        return out
    readme_rel = readme_path.name
    readme = readme_path.read_text(encoding="utf-8", errors="ignore")
    readme_lines = readme.splitlines()
    norm_lines = [_norm(l) for l in readme_lines]
    norm_readme = _norm(readme)

    claims = data.get("claims") or []
    non_features = data.get("non_features") or []
    idx = SourceIndex.build(project_root)
    cases = load_junit(junit) if junit else None

    seen_ids: set[str] = set()
    snippets: list[str] = []
    for i, c in enumerate(claims):
        cid = str(c.get("id") or f"#{i + 1}")
        where = f"{CLAIMS_FILE}"
        if cid in seen_ids:
            v(where, 0, f"[{cid}] claim id 重複")
        seen_ids.add(cid)
        snippet = _norm(str(c.get("readme") or ""))
        if not snippet:
            v(where, 0, f"[{cid}] 沒有 readme 原文片段")
            continue
        snippets.append(snippet)
        # (c) the snippet must still be in the README
        if snippet not in norm_readme:
            v(where, 0, f"[{cid}] 對照檔的原文不在 README: \"{c.get('readme')}\"",
              "README 改了：更新對照檔的 readme 片段，或把功能寫回 README")
            continue
        line_no = next((n for n, l in enumerate(norm_lines, 1) if snippet in l), 0)
        experimental = str(c.get("status") or "").lower() == "experimental"
        if experimental and not (line_no and _EXPERIMENTAL.search(readme_lines[line_no - 1])):
            v(readme_rel, line_no, f"[{cid}] 標實驗中但 README 沒標 (status: experimental, "
              f"but the README line does not say 實驗中/Experimental)",
              "在 README 那一行標上「實驗中」，或把它接上並移除 status")
        # (b) wired
        wired = c.get("wired") or []
        if not wired and not experimental:
            v(where, 0, f"[{cid}] 沒有 wired 證據 (no wired symbol and not experimental)",
              "列出證明它有接上的符號，或標 status: experimental 並在 README 註明")
        for w in wired:
            sym, entry = (w, None) if isinstance(w, str) else (w.get("symbol"), w.get("from"))
            if not sym:
                v(where, 0, f"[{cid}] wired 項目缺 symbol")
                continue
            reason = check_wired(idx, str(sym), entry)
            if reason:
                v(where, 0, f"[{cid}] 沒接上: {reason}",
                  "從 DI 容器 / main / router 實際呼叫它，否則從 README 移除這項功能")
        # (b) tests
        tests = c.get("tests") or []
        if not tests and not experimental:
            v(where, 0, f"[{cid}] 沒有列出測試 (no tests listed)")
        for t in tests:
            t = str(t)
            if not check_test_exists(idx, project_root, t):
                v(where, 0, f"[{cid}] 測試不存在: {t}")
                continue
            if cases is not None:
                reason = _junit_status(cases, t)
                if reason:
                    v(where, 0, f"[{cid}] 測試 {t} {reason}")

    for nf in non_features:
        snippet = _norm(str((nf or {}).get("readme") or ""))
        if not snippet or not str(nf.get("reason") or "").strip():
            v(CLAIMS_FILE, 0, "non_features 項目必須有 readme 與 reason")
            continue
        if snippet not in norm_readme:
            v(CLAIMS_FILE, 0, f"non_features 的原文不在 README: \"{nf.get('readme')}\"")
        snippets.append(snippet)

    # (a) every listed feature must be covered: nothing may be left out
    for item in feature_items(readme):
        text = _norm(item.text)
        if not any(s in text for s in snippets):
            v(readme_rel, item.line, f"README 功能沒有對照: \"{item.text[:80]}\"",
              f"在 {CLAIMS_FILE} 加一條 claim（readme 片段取自這一行）")
    return out
