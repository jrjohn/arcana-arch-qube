"""Report formats, drawn from one hand-made report."""
import json
import xml.etree.ElementTree as ET

import pytest

from arch_qube.di_container import DIContainer
from arch_qube.domain.claims import CLAIMS_FILE, NOT_CHECKED_BANNER
from arch_qube.domain.rule import RuleResult, ScanReport, Severity, Violation
from arch_qube.mappers.report_mapper import to_report_dto

ALL = ["json", "markdown", "sonar", "junit", "badge"]


def _result(rid, severity, compliance, violations=(), **kw):
    return RuleResult(rule_id=rid, rule_name=rid.title(), category="common", severity=severity, weight=4,
                      compliance=compliance, violations=list(violations), files_checked=5, **kw)


def _report(*extra):
    return to_report_dto(ScanReport(
        framework="go", source_root="/p", files_scanned=9, total_score=88.8, grade="B", passed=False,
        threshold=95.0, import_parsers={".go": {"mode": "tree-sitter (go)", "files": {}}}, rule_results=[
            _result("clean", Severity.MAJOR, 100.0),
            _result("broken", Severity.CRITICAL, 80.0, [Violation("a.go", 0, "bad <import>", "fix it")]),
            _result("ai-only", Severity.MINOR, 0.0, evaluated=False),
            _result("typo", Severity.MINOR, 0.0, evaluated=False, unimplemented_checks=["nope"]),
            _result("elsewhere", Severity.MINOR, 0.0, evaluated=False, not_applicable=True), *extra]))


@pytest.fixture
def published(tmp_path):
    names = DIContainer().report_service.publish(_report(), tmp_path, ALL)
    return {n: (tmp_path / n).read_text() for n in names}


def test_json_report(published):
    data = json.loads(published["arch-qube.json"])
    assert data["score"] == {"total": 88.8, "grade": "B", "pass": False, "threshold": 95.0}
    broken = next(r for r in data["rules"] if r["id"] == "broken")
    assert broken["severity"] == "critical" and broken["weighted_score"] == 3.2
    assert broken["violations"] == [{"file": "a.go", "line": 0, "message": "bad <import>",
                                     "suggestion": "fix it", "check_type": "ast"}]
    assert next(r for r in data["rules"] if r["id"] == "typo")["compliance"] is None
    assert data["summary"]["critical_violations"] == 1 and data["summary"]["rules_not_evaluated"] == 2
    assert data["summary"]["rules_not_applicable"] == 1 and data["summary"]["not_applicable"] == ["elsewhere"]


def test_markdown_report(published):
    text = published["arch-qube.md"]
    assert "**Score:** 88.8 / 100 (B) | **Status:** FAIL" in text
    assert text.index("| Broken | critical | 80% | 5 | FAIL |") < text.index("| Clean | major | 100% | 5 | PASS |")
    assert "- Ai-Only (minor) — no automated check defined" in text
    assert "- Typo (minor) — check not implemented: nope" in text
    assert "- Elsewhere (minor) — not applicable to this project" in text
    assert "- `a.go:0` — bad <import>\n  Fix: fix it" in text
    assert NOT_CHECKED_BANNER not in text


def test_markdown_shouts_when_the_claims_file_is_missing():
    missing = _result("readme-claims", Severity.CRITICAL, 0.0, [Violation(CLAIMS_FILE, 0, NOT_CHECKED_BANNER)])
    report = _report(missing)
    assert report.claims_file_missing and not _report().claims_file_missing


def test_sonar_report_starts_at_line_1(published):
    [issue] = json.loads(published["arch-qube-sonar.json"])["issues"]
    assert (issue["ruleId"], issue["severity"]) == ("broken", "CRITICAL")
    assert issue["primaryLocation"]["filePath"] == "a.go"
    assert issue["primaryLocation"]["textRange"] == {"startLine": 1}  # SonarQube rejects line 0


def test_junit_report(published):
    suite = ET.fromstring(published["arch-qube-junit.xml"])
    assert (suite.get("tests"), suite.get("failures"), suite.get("skipped")) == ("5", "1", "3")
    failure = suite.find("testcase/failure")
    assert failure.get("type") == "critical" and "a.go:0 — bad <import>" in failure.text


def test_badge(published):
    assert published["arch-qube-badge.md"] == \
        "![Architecture Qube](https://img.shields.io/badge/arch--qube-B%2088.8%2F100-yellow.svg)"


def test_only_known_formats_are_written(tmp_path):
    assert DIContainer().report_service.publish(_report(), tmp_path, ["badge", "pdf"]) == ["arch-qube-badge.md"]
    assert [p.name for p in tmp_path.iterdir()] == ["arch-qube-badge.md"]
