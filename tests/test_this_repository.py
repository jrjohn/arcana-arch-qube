"""The gate judges itself: this repository must pass its own rules, and its README must count right."""
import re
from pathlib import Path

import pytest

from arch_qube.di_container import DIContainer
from arch_qube.dto.scan_dto import ScanRequest

ROOT = Path(__file__).parent.parent


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    gate = DIContainer().quality_gate_service
    return gate.run(gate.plan(ScanRequest(ROOT, "python", tmp_path_factory.mktemp("out"), []))).report


def test_passes_its_own_gate(report):
    broken = [f"{r.rule_id}: {v.file}:{v.line} {v.message}" for r in report.rules for v in r.violations]
    assert broken == []  # stricter than the threshold: one long controller method costs only ~2 points
    assert report.passed and report.total_score == 100


def test_the_layer_rules_really_looked(report):
    checked = {r.rule_id: r.files_checked for r in report.rules if r.evaluated}
    assert checked["layer-direction"] > 50 and checked["service-no-db"] > 20
    assert checked["no-business-logic-in-boundary"] >= 3 and checked["impl-naming"] > 20


def test_readme_counts_match_what_ships():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    di = DIContainer()
    rules = di.rule_repository.find_all()
    profiles = {p.stem for p in (ROOT / "src/arch_qube/profiles").glob("*.yaml")}
    assert f"{len(rules)} rules" in readme and f"{len(profiles)} framework profiles" in readme
    ai_only = [r for r in rules if not r.ast_checks]
    assert f"{len(ai_only)} of them can only be judged by the AI stage" in readme
    rows = re.findall(r"^\| (\d+) \| .* \| (Critical|Major|Minor) \| (\d+) \|", readme, re.M)
    assert [int(n) for n, _, _ in rows] == list(range(1, len(rules) + 1))
    assert sorted((s.lower(), int(w)) for _, s, w in rows) == sorted((r.severity.value, r.weight) for r in rules)
    listed = set(re.findall(r"`([a-z0-9-]+)`", readme.split("## Profiles")[1].split("\n## ")[0]))
    assert profiles <= listed
