"""A gap must be seen: loud in every report, and a failure when asked for. Not applicable is no gap."""
import json

import pytest
from click.testing import CliRunner

from arch_qube.cli import main


@pytest.fixture
def screens_without_view_model(tmp_path):
    root = tmp_path / "p" / "ui"
    root.mkdir(parents=True)
    (root / "HomeActivity.kt").write_text("class HomeActivity : ComponentActivity() {}\n")
    rules = tmp_path / "rules"
    rules.mkdir()
    (rules / "a.yaml").write_text("id: gap\nseverity: critical\nast_checks: [{check: viewmodel_segments}]\n")
    (rules / "b.yaml").write_text("id: silent\nseverity: major\nast_checks: [{check: cache_tiers, params: "
                                  "{network: ['zzz'], remote_read: ['zzz'], manifest_permission: zzz, tiers: {}}}]\n")
    (rules / "c.yaml").write_text("id: ran\nseverity: major\nast_checks: [{check: security_controls, params: "
                                  "{defects: [], controls: [], not_checked: ['the rest']}}]\n")
    return tmp_path


def _scan(root, *extra):
    r = CliRunner(env={"COLUMNS": "200"}).invoke(main, [
        "scan", str(root / "p"), "-f", "android", "--rules", str(root / "rules"), "--no-ai", "-o", str(root / "o"),
        "--format", "json,markdown,junit", *extra])
    return r, json.loads((root / "o" / "arch-qube.json").read_text())


def test_gap_is_loud_but_passes_by_default(screens_without_view_model):
    r, data = _scan(screens_without_view_model, "--ci")
    assert r.exit_code == 0, r.output
    assert "1 rule(s) NOT EVALUATED" in r.stderr and "gap" in r.stderr and "silent" not in r.stderr
    summary = data["summary"]
    assert summary["not_evaluated"] == ["gap"] and summary["not_applicable"] == ["silent"]
    reasons = {x["id"]: x["reason"] for x in data["rules"]}
    assert "no ViewModel found" in reasons["gap"] and "no network code" in reasons["silent"]


def test_markdown_separates_the_two_and_shows_limits(screens_without_view_model):
    _scan(screens_without_view_model)
    text = (screens_without_view_model / "o" / "arch-qube.md").read_text()
    gap, not_applicable = text.index("NOT EVALUATED"), text.index("Not applicable")
    assert gap < not_applicable and "the rest" in text
    assert "no network code" in text[not_applicable:]


def test_the_flag_turns_a_gap_into_a_failure(screens_without_view_model):
    r, data = _scan(screens_without_view_model, "--fail-on-not-evaluated")
    assert r.exit_code == 1 and data["score"]["pass"] is False


def test_the_flag_accepts_rules_that_do_not_apply(screens_without_view_model):
    (screens_without_view_model / "rules" / "a.yaml").unlink()
    r, data = _scan(screens_without_view_model, "--fail-on-not-evaluated")
    assert r.exit_code == 0 and data["summary"]["rules_not_applicable"] == 1
