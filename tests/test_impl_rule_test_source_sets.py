"""2026-12-14: a Gradle unit test (src/test/.../FooTest.kt) importing data/repository/impl was
reported under rule 03 "Only DI Container Imports Impl". Test files are exempt, but the import
graph only recognised .spec./.test./_test. names, not JUnit's FooTest.kt in a test source set.
Control: the same import from main/ui is still reported."""
from pathlib import Path

from arch_qube.profiles.loader import load_profile
from arch_qube.rules.loader import load_rules
from arch_qube.scanner import run_ast_scan
from arch_qube.scanners.import_graph import _in_test_dir

PROFILES_DIR = Path(__file__).parent.parent / "src" / "arch_qube" / "profiles"
RULES_DIR = Path(__file__).parent.parent / "src" / "arch_qube" / "rules"


def _write(root: Path, rel: str, text: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)


def test_test_source_set_is_exempt_but_main_is_not(tmp_path):
    _write(tmp_path, "main/java/x/data/repository/impl/FooRepositoryImpl.kt",
           "package x.data.repository.impl\nclass FooRepositoryImpl\n")
    _write(tmp_path, "test/java/x/FooTest.kt",
           "package x\nimport x.data.repository.impl.FooRepositoryImpl\nclass FooTest\n")
    _write(tmp_path, "main/java/x/ui/Screen.kt",
           "package x.ui\nimport x.data.repository.impl.FooRepositoryImpl\nclass Screen\n")
    results = run_ast_scan(tmp_path, load_profile(PROFILES_DIR, "android"), load_rules(RULES_DIR))
    r = {r.rule_id: r for r in results}["impl-import-restriction"]
    files = [v.file for v in r.violations]
    assert not any("FooTest" in f for f in files), files
    assert any(f.endswith("Screen.kt") for f in files), files


def test_in_test_dir():
    assert _in_test_dir("app/src/test/java/x/FooTest.kt")
    assert _in_test_dir("app/src/androidTest/java/x/FooTest.kt")
    assert _in_test_dir("ChatTimelinePocUITests/Foo.swift")
    assert not _in_test_dir("app/src/main/java/x/ui/Screen.kt")
    assert not _in_test_dir("src/latest/Foo.kt")


def test_rule_03_end_to_end_flags_main_but_not_test(tmp_path):
    from arch_qube.profiles.loader import load_profile
    from arch_qube.rules.loader import load_rules
    from arch_qube.scanner import run_ast_scan
    pkg = Path(__file__).parent.parent / "src" / "arch_qube"
    for rel, body in {
        "app/src/main/java/a/data/repository/impl/UserRepositoryImpl.kt": "package a.data.repository.impl\nclass UserRepositoryImpl\n",
        "app/src/main/java/a/presentation/Screen.kt": "package a.presentation\nimport a.data.repository.impl.UserRepositoryImpl\n",
        "app/src/test/java/a/data/UserRepositoryImplTest.kt": "package a.data\nimport a.data.repository.impl.UserRepositoryImpl\n",
    }.items():
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body)
    rules = [r for r in load_rules(pkg / "rules") if r.id == "impl-import-restriction"]
    [res] = run_ast_scan(tmp_path / "app/src", load_profile(pkg / "profiles", "android"), rules, project_root=tmp_path)
    files = {v.file for v in res.violations}
    assert any(f.endswith("Screen.kt") for f in files), files
    assert not any("Test" in f for f in files), files
