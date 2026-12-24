"""Repositories: what they make of the raw files. File access is replaced where that says more."""
import re

import pytest

from arch_qube.domain.claims import InvalidLedgerError
from arch_qube.di_container import DIContainer


@pytest.fixture
def di():
    return DIContainer()


def _write(root, files):
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)


# ---- rules

RULE = "id: r\nast_checks:\n  - check: no_db_in_service\n    params:\n"


def test_check_defaults_fill_in_what_a_rule_leaves_out(di, tmp_path):
    _write(tmp_path, {"r.yaml": RULE + "      forbidden_patterns: ['.execute(']\n"})
    [rule] = di.rule_repository.find_all(tmp_path)
    params = rule.ast_checks[0].params
    assert params["forbidden_patterns"] == [".execute("]
    assert ".execute(" in params["weak_patterns"] and params["evidence"]


def test_a_rules_own_params_win_over_the_defaults(di, tmp_path):
    _write(tmp_path, {"r.yaml": RULE + "      weak_patterns: []\n"})
    assert di.rule_repository.find_all(tmp_path)[0].ast_checks[0].params["weak_patterns"] == []


def test_files_that_are_not_rules_are_ignored(di, tmp_path):
    _write(tmp_path, {"empty.yaml": "", "other.yaml": "name: x\n", "sub/r.yaml": "id: r\n"})
    assert [r.id for r in di.rule_repository.find_all(tmp_path)] == ["r"]


def test_bundled_rules_are_the_default(di):
    assert "layer-direction" in {r.id for r in di.rule_repository.find_all()}


# ---- profiles

def test_unknown_profile_names_the_missing_file(di):
    with pytest.raises(FileNotFoundError, match="nope.yaml"):
        di.profile_repository.find("nope")


def test_each_find_returns_a_fresh_profile(di):
    di.profile_repository.find("go").layers.clear()
    assert di.profile_repository.find("go").layers


# ---- sources

def test_index_separates_production_code_from_tests(di, tmp_path):
    _write(tmp_path, {
        "src/lib.rs": "pub fn a() {}\n#[cfg(test)]\nmod t { fn inline_test() {} }\n",
        "tests/x.py": "def test_x(): ...\n", "notes.txt": "a\n", "node_modules/m.js": "a\n", ".hid/h.py": "a\n"})
    idx = di.source_repository.index(tmp_path)
    assert set(idx.files) == {"src/lib.rs"} and "inline_test" not in idx.files["src/lib.rs"]
    assert set(idx.tests) == {"tests/x.py"}
    assert "inline_test" in idx.rust_inline_tests["src/lib.rs"]


@pytest.mark.parametrize("mentioned_in,counts", [
    ("Makefile", True), (".github/workflows/ci.yml", True), ("docs/x.txt", False),
    ("README.md", False), ("tests/t.sh", False), (".idea/x", False), (None, False)])
def test_a_script_counts_as_wired_only_when_something_runs_it(di, tmp_path, mentioned_in, counts):
    _write(tmp_path, {"scripts/go.sh": "go.sh\n"} | ({mentioned_in: "run go.sh\n"} if mentioned_in else {}))
    assert di.source_repository.is_mentioned_outside(tmp_path, "scripts/go.sh", re.compile("go.sh")) is counts


def test_excluded_directories(di, tmp_path):
    _write(tmp_path, {"src/a.rs": "", "target/b.rs": ""})
    profile = di.profile_repository.find("rust-desktop")
    assert di.source_repository.source_files(tmp_path, profile) == ["src/a.rs"]
    assert set(di.source_repository.source_files(tmp_path, profile, include_excluded=True)) == {"src/a.rs", "target/b.rs"}


def test_unreadable_file_is_none(di, tmp_path):
    assert di.source_repository.read_text(tmp_path, "gone.py") is None
    assert di.source_repository.read_code_lines(tmp_path, "gone.rs") is None


# ---- claims

def test_ledger_missing_empty_and_broken(di, tmp_path):
    assert di.claims_repository.find_ledger(tmp_path) is None
    _write(tmp_path, {"docs/readme-claims.yaml": ""})
    assert di.claims_repository.find_ledger(tmp_path).claims == []
    _write(tmp_path, {"docs/readme-claims.yaml": "a: ["})
    with pytest.raises(InvalidLedgerError):
        di.claims_repository.find_ledger(tmp_path)


def test_junit_failure_error_and_skip_are_not_ok(di, tmp_path):
    _write(tmp_path, {"j.xml": "<testsuites><testsuite><testcase name='a' classname='c' file='f'/>"
                               "<testcase name='b'><failure/></testcase><testcase name='c'><error/></testcase>"
                               "<testcase name='d'><skipped/></testcase></testsuite></testsuites>"})
    cases = di.claims_repository.load_junit([tmp_path / "j.xml"])
    assert [(c.name, c.ok) for c in cases] == [("a", True), ("b", False), ("c", False), ("d", False)]
    assert (cases[0].classname, cases[0].file) == ("c", "f")


# ---- AI verdicts

def test_verdict_is_found_again_only_for_the_same_model_and_prompt(di, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    repo = di.ai_verdict_repository
    repo.save("r", "m", "sys", "usr", {"violations": []})
    assert repo.find_cached("r", "m", "sys", "usr") == {"violations": []}
    for other in (("r", "m2", "sys", "usr"), ("r", "m", "sys2", "usr"), ("r", "m", "sys", "u2"), ("r2", "m", "sys", "usr")):
        assert repo.find_cached(*other) is None
