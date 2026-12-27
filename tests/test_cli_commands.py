"""The commands as a pipeline or a developer runs them: options, output, files, exit codes."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from click.testing import CliRunner

from arch_qube.cli import main

FIXTURES = Path(__file__).parent / "fixtures"
GOOD = str(FIXTURES / "angular_good")


def _run(*args):
    return CliRunner(env={"COLUMNS": "200"}).invoke(main, [str(a) for a in args])


# ---- scan

def test_scan_writes_every_requested_format(tmp_path):
    r = _run("scan", GOOD, "-f", "angular", "--no-ai", "-o", tmp_path, "--format", "json, markdown,sonar,junit,badge")
    assert r.exit_code == 0, r.output
    assert "PASS — 100.0/100 (A+)" in r.stdout and "N/A" in r.stdout and "NOT EVALUATED" not in r.output
    assert {p.name for p in tmp_path.iterdir()} == {
        "arch-qube.json", "arch-qube.md", "arch-qube-sonar.json", "arch-qube-junit.xml", "arch-qube-badge.md"}


def test_scan_failure_shows_threshold_and_exits_1(tmp_path):
    r = _run("scan", FIXTURES / "angular_bad", "-f", "angular", "--no-ai", "-o", tmp_path)
    assert r.exit_code == 1
    assert "Threshold: 95.0, Violations:" in r.stdout


@pytest.mark.parametrize("args,message", [
    (["-f", "nope"], "Profile not found"),
    (["-f", "angular", "--rules", "EMPTY"], "No rules found")])
def test_setup_errors_exit_2(tmp_path, args, message):
    (tmp_path / "empty").mkdir()
    args = [str(tmp_path / "empty") if a == "EMPTY" else a for a in args]
    r = _run("scan", GOOD, *args, "-o", tmp_path / "out")
    assert r.exit_code == 2 and message in r.stdout


def test_project_layers_are_announced_and_a_wrong_name_exits_2(tmp_path):
    project = tmp_path / "p"
    shutil.copytree(GOOD, project)
    config = project / "arch-qube.yaml"
    config.write_text("layer_paths: {domain: extra}\n")
    assert "domain: extra/" in _run("scan", project, "-f", "angular", "--no-ai", "-o", tmp_path / "o").stdout
    config.write_text("layer_paths: {dommain: extra}\n")
    r = _run("scan", project, "-f", "angular", "--no-ai", "-o", tmp_path / "o")
    assert r.exit_code == 2 and "unknown layer 'dommain'" in r.stdout


def test_custom_rules_and_profiles_directories(tmp_path):
    rules, profiles = tmp_path / "rules", tmp_path / "profiles"
    rules.mkdir()
    profiles.mkdir()
    (rules / "mine.yaml").write_text("id: mine\nseverity: major\nast_checks: [{check: impl_naming_convention}]\n")
    (profiles / "mylang.yaml").write_text(
        "framework: mylang\nsource_roots: [code]\nfile_extensions: ['.py']\nlayers: [{name: domain, paths: [d/]}]\n")
    (tmp_path / "code" / "d" / "impl").mkdir(parents=True)
    (tmp_path / "code" / "d" / "impl" / "thing.py").write_text("X = 1\n")
    r = _run("scan", tmp_path, "-f", "mylang", "--rules", rules, "--profiles", profiles, "--no-ai", "-o", tmp_path / "o")
    assert r.exit_code == 1
    [rule] = json.loads((tmp_path / "o" / "arch-qube.json").read_text())["rules"]
    assert rule["id"] == "mine" and rule["violations"][0]["file"] == "d/impl/thing.py"


def test_ci_reports_a_parser_fallback(tmp_path, monkeypatch):
    monkeypatch.setenv("ARCH_QUBE_NO_TREE_SITTER", "all")
    r = _run("scan", GOOD, "-f", "angular", "--no-ai", "--ci", "-o", tmp_path)
    assert "arch-qube: imports .ts: regex fallback" in r.stderr


def test_diff_only_sends_only_changed_files_to_the_ai(tmp_path, monkeypatch):
    from arch_qube.di_container import container
    from arch_qube.dto.scan_dto import AiStats
    def git(*a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a], cwd=tmp_path,
                       check=True, capture_output=True)
    git("init", "-q", "-b", "main")
    (tmp_path / "old.py").write_text("A = 1\n")
    git("add", ".")
    git("commit", "-qm", "a")
    git("checkout", "-qb", "f")
    (tmp_path / "new.py").write_text("B = 1\n")
    git("add", ".")
    git("commit", "-qm", "b")
    asked = {}

    def review(*_a, **kw):
        asked.update(kw)
        return [], AiStats(api_calls=1, cache_hits=2, input_tokens=3, output_tokens=4)
    monkeypatch.setattr(container.ai_review_service, "review", review)
    r = _run("scan", tmp_path, "-f", "python", "--diff-only", "--api-key", "k", "--ai-model", "m", "-o", tmp_path / "o")
    assert asked == {"changed_files": ["new.py"], "api_key": "k", "model": "m"}
    assert "Diff mode: 1 changed file(s)" in r.stdout and "AI: 1 API calls, 2 cache hits, 7 tokens" in r.stdout


def test_no_ai_wins_over_an_api_key(tmp_path, monkeypatch):
    from arch_qube.di_container import container
    monkeypatch.setattr(container.ai_review_service, "review", lambda *a, **k: pytest.fail("AI was asked"))
    assert _run("scan", GOOD, "-f", "angular", "--no-ai", "--api-key", "k", "-o", tmp_path).exit_code == 0


# ---- init

@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_init_in_an_empty_directory(project):
    r = _run("init", "-f", "go", "--hook")
    assert r.exit_code == 0 and "not a git repo?" in r.stdout and "Created .gitignore" in r.stdout
    assert "framework: go" in (project / "arch-qube.yaml").read_text()
    assert (project / ".gitignore").read_text() == "arch-qube-reports/\n.arch-qube-cache/\n"


def test_init_installs_an_executable_hook_and_extends_gitignore_once(project):
    (project / ".git" / "hooks").mkdir(parents=True)
    (project / ".gitignore").write_text("dist/")
    for _ in range(2):
        r = _run("init", "-f", "rust", "--hook")
    hook = project / ".git" / "hooks" / "pre-commit"
    assert "--framework rust" in hook.read_text() and hook.stat().st_mode & 0o111
    ignored = (project / ".gitignore").read_text()
    assert ignored.startswith("dist/\n") and ignored.count("arch-qube-reports/") == 1
    assert "Installed pre-commit hook (rust)" in r.stdout and ".gitignore" not in r.stdout


def test_init_rejects_an_unknown_framework(project):
    assert _run("init", "-f", "cobol").exit_code == 2
    assert not (project / "arch-qube.yaml").exists()
