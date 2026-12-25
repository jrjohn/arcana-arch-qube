from __future__ import annotations
import re
from dataclasses import dataclass, field
from functools import cached_property
from pathlib import Path
from typing import Any

from arch_qube.core.source_sets import is_test_path
from arch_qube.domain.claims import (
    CLAIMS_FILE, NOT_CHECKED_BANNER, InvalidLedgerError, JUnitCase, Readme, SourceIndex)
from arch_qube.domain.rule import Violation
from arch_qube.repositories.claims_repository import ClaimsRepository
from arch_qube.repositories.source_repository import SourceRepository
from arch_qube.services.checks import claim_evidence as evidence
from arch_qube.services.checks.feature_list import EXPERIMENTAL, feature_items, normalize
from arch_qube.services.readme_claims_service import ReadmeClaimsService
from arch_qube.services.scan_context import Check


class ReadmeClaimsServiceImpl(ReadmeClaimsService):
    def __init__(self, claims: ClaimsRepository, sources: SourceRepository) -> None:
        self._claims = claims
        self._sources = sources

    def checks(self) -> dict[str, Check]:
        return {"readme_claims": Check(lambda c, _: self.verify(c.project_root, c.junit))}

    def verify(self, project_root: Path, junit: list[Path] | None = None) -> list[Violation]:
        try:
            ledger = self._claims.find_ledger(project_root)
        except InvalidLedgerError as e:
            return [_violation(f"對照檔不是合法 YAML: {e}")]
        if ledger is None:
            # Until 0.7.6 a missing file meant NOT EVALUATED (excluded from the score), so a repo that
            # never wrote one scored PASS 100 while the banner said it "fails the build".
            return [_violation(
                f"{NOT_CHECKED_BANNER}: 缺少 {CLAIMS_FILE},沒有任何東西驗證 README 的功能"
                "有實作、有接上、有測試",
                "依 README 實際宣稱的功能寫 docs/readme-claims.yaml(格式見 arch-qube "
                "docs/readme-claims.md);README 沒有功能清單時寫 `version: 1` + `claims: []`")]
        readme = self._claims.find_readme(project_root)
        if readme is None:
            return [Violation("README.md", 0, "有對照檔但找不到 README.md")]
        run = _Verification(readme, project_root, self._sources, self._sources.index(project_root),
                            self._claims.load_junit(junit) if junit else None)
        for number, claim in enumerate(ledger.claims, 1):
            run.check_claim(claim, number)
        for item in ledger.non_features:
            run.check_non_feature(item or {})
        run.check_nothing_left_out()
        return run.violations


def _violation(message: str, suggestion: str = "") -> Violation:
    return Violation(CLAIMS_FILE, 0, message, suggestion)


@dataclass
class _Verification:
    """One pass over one project's ledger, collecting what is broken."""
    readme: Readme
    root: Path
    sources: SourceRepository
    index: SourceIndex
    junit: list[JUnitCase] | None
    violations: list[Violation] = field(default_factory=list)
    snippets: list[str] = field(default_factory=list)  # README text the ledger accounts for
    seen_ids: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        self._text = normalize(self.readme.text)
        self._lines = self.readme.text.splitlines()

    @cached_property
    def _crates(self) -> dict[str, str]:
        return self.sources.rust_crate_dirs(self.root)

    def _add(self, message: str, suggestion: str = "") -> None:
        self.violations.append(_violation(message, suggestion))

    def check_claim(self, claim: dict[str, Any], number: int) -> None:
        cid = str(claim.get("id") or f"#{number}")
        if cid in self.seen_ids:
            self._add(f"[{cid}] claim id 重複")
        self.seen_ids.add(cid)
        snippet = normalize(str(claim.get("readme") or ""))
        if not snippet:
            self._add(f"[{cid}] 沒有 readme 原文片段")
            return
        self.snippets.append(snippet)
        if snippet not in self._text:
            self._add(f"[{cid}] 對照檔的原文不在 README: \"{claim.get('readme')}\"",
                      "README 改了：更新對照檔的 readme 片段，或把功能寫回 README")
            return
        experimental = str(claim.get("status") or "").lower() == "experimental"
        if experimental:
            self._check_marked_experimental(cid, snippet)
        self._check_wired(cid, claim.get("wired") or [], experimental)
        self._check_tests(cid, [str(t) for t in claim.get("tests") or []], experimental)

    def _check_marked_experimental(self, cid: str, snippet: str) -> None:
        line = next((n for n, l in enumerate(self._lines, 1) if snippet in normalize(l)), 0)
        if not (line and EXPERIMENTAL.search(self._lines[line - 1])):
            self.violations.append(Violation(
                self.readme.name, line,
                f"[{cid}] 標實驗中但 README 沒標 (status: experimental, "
                f"but the README line does not say 實驗中/Experimental)",
                "在 README 那一行標上「實驗中」，或把它接上並移除 status"))

    def _check_wired(self, cid: str, wired: list[Any], experimental: bool) -> None:
        if not wired and not experimental:
            self._add(f"[{cid}] 沒有 wired 證據 (no wired symbol and not experimental)",
                      "列出證明它有接上的符號，或標 status: experimental 並在 README 註明")
        for w in wired:
            symbol, entry = (w, None) if isinstance(w, str) else (w.get("symbol"), w.get("from"))
            if not symbol:
                self._add(f"[{cid}] wired 項目缺 symbol")
                continue
            reason = self._why_not_wired(str(symbol), entry)
            if reason:
                self._add(f"[{cid}] 沒接上: {reason}",
                          "從 DI 容器 / main / router 實際呼叫它，否則從 README 移除這項功能")

    def _why_not_wired(self, symbol: str, entry: str | None) -> str | None:
        if "::" in symbol:
            return evidence.why_not_wired(self.index, symbol, entry, self._crates)
        if evidence.is_path_like(symbol):
            return self._why_file_not_wired(symbol)
        return evidence.why_not_wired(self.index, symbol, entry, {})

    def _why_file_not_wired(self, path: str) -> str | None:
        """A wired file (script, workflow): it must exist and something outside it must name it."""
        if not self.sources.is_file(self.root, path) or is_test_path(path):
            return f"找不到 `{path}` (wired file missing)"
        name = re.compile(rf"(?<![\w.-]){re.escape(Path(path).name)}(?![\w.-])")
        if self.sources.is_mentioned_outside(self.root, path, name):
            return None
        return f"`{path}` 存在，但沒有任何非測試檔引用它 (nothing outside it references it)"

    def _check_tests(self, cid: str, tests: list[str], experimental: bool) -> None:
        if not tests and not experimental:
            self._add(f"[{cid}] 沒有列出測試 (no tests listed)")
        for t in tests:
            if not self._test_exists(t):
                self._add(f"[{cid}] 測試不存在: {t}")
                continue
            reason = evidence.why_not_passed(self.junit, t) if self.junit is not None else None
            if reason:
                self._add(f"[{cid}] 測試 {t} {reason}")

    def _test_exists(self, t: str) -> bool:
        file_test = evidence.split_file_test(t)
        if file_test:  # the test function must exist in that file's test code
            file, name = file_test
            rel = (file if self.sources.is_file(self.root, file)
                   else evidence.find_by_suffix(self.index, file))
            return rel is not None and evidence.defines_test(self.index, rel, name)
        if evidence.is_path_like(t):
            return self.sources.exists(self.root, t)
        pat = evidence.word(t)
        return any(pat.search(text) for _, text in self.index.all_test_text())

    def check_non_feature(self, item: dict[str, Any]) -> None:
        snippet = normalize(str(item.get("readme") or ""))
        if not snippet or not str(item.get("reason") or "").strip():
            self._add("non_features 項目必須有 readme 與 reason")
            return
        if snippet not in self._text:
            self._add(f"non_features 的原文不在 README: \"{item.get('readme')}\"")
        self.snippets.append(snippet)

    def check_nothing_left_out(self) -> None:
        """Every listed feature must be covered by a claim or a non_feature."""
        for item in feature_items(self.readme.text):
            text = normalize(item.text)
            if not any(s in text for s in self.snippets):
                self.violations.append(Violation(
                    self.readme.name, item.line, f"README 功能沒有對照: \"{item.text[:80]}\"",
                    f"在 {CLAIMS_FILE} 加一條 claim（readme 片段取自這一行）"))
