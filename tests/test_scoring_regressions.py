"""Regression net for the 2026-12-09 scoring fixes (arch-review):

1. compliance denominator = files the rule actually checked, not every file in the project
   (a service-only rule with 1 bad service out of 5 scored 99% in a 100-file project);
2. AI merge honours scoring_method (an all-or-nothing rule was rescored as a percentage in cli.py);
3. the AI cache key includes the model and the prompt (switching model reused old verdicts).
"""
from __future__ import annotations

import json
import sys
import types
from pathlib import Path

from click.testing import CliRunner

from arch_qube.profiles.loader import load_profile
from arch_qube.rules.loader import load_rules
from arch_qube.rules.models import CheckType, RuleResult, Severity, Violation
from arch_qube.scanner import run_ast_scan

PROFILES_DIR = Path(__file__).parent.parent / "src" / "arch_qube" / "profiles"
RULES_DIR = Path(__file__).parent.parent / "src" / "arch_qube" / "rules"


def _project(root: Path) -> Path:
    """5 service files (1 runs SQL) + 95 other files = 100 source files."""
    app = root / "app"
    (app / "services").mkdir(parents=True)
    (app / "core").mkdir()
    for i in range(5):
        body = "def run(db):\n    return db.execute('SELECT id FROM users')\n" if i == 0 else "def run():\n    return 1\n"
        (app / "services" / f"s{i}_service.py").write_text(body)
    for i in range(95):
        (app / "core" / f"c{i}.py").write_text("X = 1\n")
    (root / "tests").mkdir()
    (root / "tests" / "test_x.py").write_text("def test_x():\n    assert True\n")
    return app


def test_denominator_is_files_the_rule_checked(tmp_path):
    app = _project(tmp_path)
    profile = load_profile(PROFILES_DIR, "python")
    rules = [r for r in load_rules(RULES_DIR) if r.id == "service-no-db"]
    [res] = run_ast_scan(app, profile, rules, project_root=tmp_path)
    assert res.evaluated
    assert len(res.violations) == 1
    assert res.compliance == 80.0  # old denominator (100 files): 99.0
    assert res.files_checked == 5


def test_empty_scope_is_not_evaluated(tmp_path):
    app = tmp_path / "app"
    (app / "controllers").mkdir(parents=True)
    (app / "controllers" / "c.py").write_text("X = 1\n")
    profile = load_profile(PROFILES_DIR, "python")
    rules = [r for r in load_rules(RULES_DIR) if r.id == "transaction-at-service"]
    rules[0].ast_checks[0].params["forbidden_layers"] = ["dao"]  # no dao files exist
    [res] = run_ast_scan(app, profile, rules, project_root=tmp_path)
    assert res.evaluated is False  # nothing to look at: unknown, not 100%
    # and never "not applicable": an empty scope is no proof that the rule has nothing to judge
    assert not res.not_applicable and res.reason


def test_boolean_rule_with_ai_violation_scores_zero(tmp_path, monkeypatch):
    _project(tmp_path)
    from arch_qube.di_container import container
    from arch_qube.dto.scan_dto import AiStats

    def fake_ai(source_root, profile, rules, changed_files=None, api_key=None, **_kw):
        r = RuleResult(rule_id="test-coverage", rule_name="Test Coverage", category="common",
                       severity=Severity.MAJOR, weight=5, compliance=0.0,
                       violations=[Violation(file="services/s1_service.py", line=1,
                                             message="untested", check_type=CheckType.AI)],
                       files_checked=1, check_type=CheckType.AI)
        return [r], AiStats()

    monkeypatch.setattr(container.ai_review_service, "review", fake_ai)
    from arch_qube.cli import main
    out = tmp_path / "out"
    res = CliRunner().invoke(main, ["scan", str(tmp_path), "--framework", "python",
                                    "--api-key", "dummy", "-o", str(out), "--format", "json"])
    assert res.exit_code in (0, 1), res.output
    data = json.loads((out / "arch-qube.json").read_text())
    tc = next(r for r in data["rules"] if r["id"] == "test-coverage")
    assert tc["evaluated"] is True
    assert tc["compliance"] == 0.0  # boolean = all or nothing; old merge gave ~99


class _FakeClient:
    calls: list[str] = []

    def __init__(self, api_key=None):
        self.messages = self

    def create(self, model, max_tokens, system, messages):
        _FakeClient.calls.append(model)
        return types.SimpleNamespace(
            usage=types.SimpleNamespace(input_tokens=1, output_tokens=1),
            content=[types.SimpleNamespace(text='{"violations": []}')])


def test_cache_misses_after_model_change(tmp_path, monkeypatch):
    app = _project(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=_FakeClient))
    from arch_qube.di_container import DIContainer
    run_ai_scan = DIContainer().ai_review_service.review  # caches in the current directory
    profile = load_profile(PROFILES_DIR, "python")
    rules = [r for r in load_rules(RULES_DIR) if r.id == "no-business-logic-in-boundary"]
    one = ["services/s1_service.py"]

    _, s1 = run_ai_scan(app, profile, rules, changed_files=one, api_key="k", model="model-a")
    _, s2 = run_ai_scan(app, profile, rules, changed_files=one, api_key="k", model="model-a")
    _, s3 = run_ai_scan(app, profile, rules, changed_files=one, api_key="k", model="model-b")
    assert s1.api_calls == 1 and s2.cache_hits == 1 and s2.api_calls == 0
    assert s3.cache_hits == 0 and s3.api_calls == 1  # new model must not reuse old verdicts
    assert _FakeClient.calls[-1] == "model-b"
