"""README promise gate (rule #23). 2026-12-09: circuit breaker, WASM plugins, SSR and CRDT sync
were listed in arcana READMEs, had code and tests, and nothing called them."""
from pathlib import Path

import pytest

from arch_qube.profiles.loader import load_profile
from arch_qube.rules.loader import load_rules
from arch_qube.rules.models import Severity
from arch_qube.scanner import run_ast_scan
from arch_qube.services.checks.feature_list import feature_items
from arch_qube.scoring.engine import build_report
from tests.support import check_readme_claims

PROFILES_DIR = Path(__file__).parent.parent / "src" / "arch_qube" / "profiles"
RULES_DIR = Path(__file__).parent.parent / "src" / "arch_qube" / "rules"

README = """# demo

## Features

- **Circuit breaker** around outbound calls
- Retry with backoff

| Feature | Notes |
|---------|-------|
| Rate limiting | token bucket |

## Install

- not a feature
"""

CLAIMS = """version: 1
claims:
  - id: circuit-breaker
    readme: "Circuit breaker"
    wired:
      - symbol: CircuitBreaker
        from: src/main.rs
    tests: [tests/resilience_test.rs, breaker_opens]
  - id: retry
    readme: "Retry with backoff"
    wired: [retry_with_backoff]
    tests: [retry_gives_up]
  - id: rate-limit
    readme: "Rate limiting"
    wired: [RateLimiter]
    tests: [limiter_blocks]
"""


def _repo(tmp_path: Path, readme: str = README, claims: str | None = CLAIMS,
          main_uses_breaker: bool = True) -> Path:
    (tmp_path / "src").mkdir(parents=True)
    (tmp_path / "tests").mkdir()
    (tmp_path / "README.md").write_text(readme)
    if claims is not None:
        (tmp_path / "docs").mkdir()
        (tmp_path / "docs" / "readme-claims.yaml").write_text(claims)
    (tmp_path / "src" / "resilience.rs").write_text(
        "pub struct CircuitBreaker;\npub fn retry_with_backoff() {}\npub struct RateLimiter;\n")
    (tmp_path / "src" / "main.rs").write_text(
        "use crate::resilience::{retry_with_backoff, RateLimiter};\n"
        + ("use crate::resilience::CircuitBreaker;\n" if main_uses_breaker else "")
        + "fn main() { retry_with_backoff(); let _ = RateLimiter; }\n"
        + "#[cfg(test)]\nmod t { use super::*; #[test] fn limiter_blocks() {} }\n")
    (tmp_path / "tests" / "resilience_test.rs").write_text(
        "use demo::resilience::CircuitBreaker;\n#[test] fn breaker_opens() {}\n"
        "#[test] fn retry_gives_up() {}\n")
    return tmp_path


def _msgs(root: Path, **kw) -> list[str]:
    found = check_readme_claims(root, **kw)
    assert found is not None
    return [v.message for v in found]


def test_feature_items_bullets_and_table_rows_only_in_feature_sections():
    texts = [i.text for i in feature_items(README)]
    assert texts == ["**Circuit breaker** around outbound calls", "Retry with backoff",
                     "Rate limiting | token bucket"]


def test_d_everything_matches_passes(tmp_path):
    assert _msgs(_repo(tmp_path)) == []


def test_a_readme_feature_without_claim_is_violation(tmp_path):
    root = _repo(tmp_path, readme=README.replace("- Retry with backoff\n",
                                                 "- Retry with backoff\n- WASM plugin system\n"))
    msgs = _msgs(root)
    assert len(msgs) == 1 and "README 功能沒有對照" in msgs[0] and "WASM" in msgs[0]


def test_b_symbol_used_only_by_tests_is_violation(tmp_path):
    msgs = _msgs(_repo(tmp_path, main_uses_breaker=False))
    assert any("沒接上" in m and "CircuitBreaker" in m and "只有測試在用" in m for m in msgs)


def test_b_symbol_only_in_rust_cfg_test_block_is_not_wired(tmp_path):
    root = _repo(tmp_path)
    (root / "src" / "main.rs").write_text(
        "use crate::resilience::{retry_with_backoff, RateLimiter, CircuitBreaker};\n"
        "fn main() { retry_with_backoff(); let _ = RateLimiter; let _ = CircuitBreaker; }\n")
    (root / "src" / "lib.rs").write_text(
        "pub struct Orphan;\n#[cfg(test)]\nmod tests { fn x() { let _ = super::Orphan; } }\n")
    (root / "src" / "other.rs").write_text("#[cfg(test)]\nmod tests { fn y() { Orphan; } }\n")
    claims = CLAIMS + "  - id: orphan\n    readme: \"Retry\"\n    wired: [Orphan]\n    tests: [breaker_opens]\n"
    (root / "docs" / "readme-claims.yaml").write_text(claims)
    msgs = _msgs(root)
    assert any("Orphan" in m and "沒接上" in m for m in msgs)


def test_b_entry_file_must_reference_symbol(tmp_path):
    root = _repo(tmp_path, main_uses_breaker=False)
    (root / "src" / "server.rs").write_text("use crate::resilience::CircuitBreaker;\n")
    msgs = _msgs(root)
    assert len(msgs) == 1 and "入口檔 src/main.rs 沒有引用" in msgs[0]


def test_b_missing_test_is_violation(tmp_path):
    root = _repo(tmp_path, claims=CLAIMS.replace("limiter_blocks", "no_such_test"))
    assert _msgs(root) == ["[rate-limit] 測試不存在: no_such_test"]


def test_c_experimental_without_readme_marker_is_violation(tmp_path):
    claims = CLAIMS.replace("    wired: [RateLimiter]\n", "    status: experimental\n")
    msgs = _msgs(_repo(tmp_path, claims=claims))
    assert len(msgs) == 1 and "標實驗中但 README 沒標" in msgs[0]


def test_c_experimental_with_readme_marker_passes_without_wired(tmp_path):
    claims = CLAIMS.replace("    wired: [RateLimiter]\n", "    status: experimental\n")
    readme = README.replace("| Rate limiting |", "| Rate limiting (實驗中) |")
    assert _msgs(_repo(tmp_path, readme=readme, claims=claims)) == []


def test_c_claim_snippet_missing_from_readme_is_violation(tmp_path):
    readme = README.replace("Retry with backoff", "Retries")
    msgs = _msgs(_repo(tmp_path, readme=readme))
    assert any("對照檔的原文不在 README" in m for m in msgs)
    assert any("README 功能沒有對照" in m and "Retries" in m for m in msgs)


def test_non_feature_requires_reason(tmp_path):
    readme = README.replace("- Retry with backoff\n", "- Retry with backoff\n- See docs/\n")
    ok = CLAIMS + "non_features:\n  - readme: \"See docs/\"\n    reason: navigation link\n"
    assert _msgs(_repo(tmp_path, readme=readme, claims=ok)) == []
    bad = CLAIMS + "non_features:\n  - readme: \"See docs/\"\n"
    assert any("reason" in m for m in _msgs(_repo(tmp_path / "b", readme=readme, claims=bad)))


def test_no_claims_file_is_a_violation(tmp_path):
    # Until 0.7.5 this returned None (NOT EVALUATED) and the project scored PASS 100 — a false green.
    msgs = _msgs(_repo(tmp_path, claims=None))
    assert len(msgs) == 1 and "README CLAIMS NOT CHECKED" in msgs[0]


def _junit(path: Path, failed: str | None = None) -> Path:
    cases = "".join(
        f'<testcase name="{n}" classname="resilience_test">'
        + ("<failure/>" if n == failed else "") + "</testcase>"
        for n in ("breaker_opens", "retry_gives_up", "limiter_blocks"))
    path.write_text(f"<testsuites><testsuite>{cases}</testsuite></testsuites>")
    return path


def test_junit_all_ran_and_passed(tmp_path):
    root = _repo(tmp_path)
    assert _msgs(root, junit=[_junit(tmp_path / "j.xml")]) == []


def test_junit_failed_or_missing_test_is_violation(tmp_path):
    root = _repo(tmp_path)
    msgs = _msgs(root, junit=[_junit(tmp_path / "j.xml", failed="retry_gives_up")])
    # the named test fails, and so does the path-level reference to the file that contains it
    assert sorted(m.split(" 這次")[0] for m in msgs) == [
        "[circuit-breaker] 測試 tests/resilience_test.rs", "[retry] 測試 retry_gives_up"]
    (tmp_path / "k.xml").write_text("<testsuite><testcase name='other'/></testsuite>")
    assert len(_msgs(root, junit=[tmp_path / "k.xml"])) == 4  # 4 test refs, none ran


@pytest.mark.parametrize("case,expect_pass", [("good", True), ("unwired", False), ("none", False)])
def test_full_scan_rule_is_critical_and_blocks(tmp_path, case, expect_pass):
    root = _repo(tmp_path, claims=None if case == "none" else CLAIMS,
                 main_uses_breaker=case != "unwired")
    rules = [r for r in load_rules(RULES_DIR) if r.id == "readme-claims"]
    assert rules and rules[0].severity == Severity.CRITICAL
    profile = load_profile(PROFILES_DIR, "rust")
    [res] = run_ast_scan(root / "src", profile, rules, project_root=root)
    assert res.evaluated is True and res.passed is expect_pass
    report = build_report([res], "rust", str(root), 2, 95.0)
    assert report.passed is expect_pass
    if expect_pass:
        assert report.total_score == 100
    else:
        assert report.total_score < 100 and report.critical_violations >= 1


def test_cli_missing_claims_file_fails_with_banner(tmp_path):
    from click.testing import CliRunner
    from arch_qube.cli import main
    root = _repo(tmp_path, claims=None)
    r = CliRunner().invoke(main, ["scan", str(root), "--framework", "rust", "--no-ai", "--ci",
                                  "--output", str(tmp_path / "out")])
    assert r.exit_code == 1, r.output
    assert "README CLAIMS NOT CHECKED" in r.output


def test_xcode_test_target_folder_counts_as_tests(tmp_path):
    """Swift tests live in <Target>Tests/ (arcana-iosTests/FooTests.swift), not tests/: their
    test names were reported as missing and the symbols they use counted as wired (2026-12-10)."""
    (tmp_path / "README.md").write_text("# x\n\n## Features\n\n- Offline sync\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "readme-claims.yaml").write_text(
        "version: 1\nclaims:\n  - id: sync\n    readme: \"Offline sync\"\n"
        "    wired: [SyncEngine]\n    tests: [syncDrainsQueue]\n")
    src = tmp_path / "App" / "Sources"
    src.mkdir(parents=True)
    (src / "SyncEngine.swift").write_text("final class SyncEngine {}\n")
    tests = tmp_path / "AppTests"
    tests.mkdir()
    (tests / "SyncEngineTests.swift").write_text(
        "@Test func syncDrainsQueue() { _ = SyncEngine() }\n")
    violations = check_readme_claims(tmp_path)
    msgs = " ".join(v.message for v in violations)
    assert "測試不存在" not in msgs          # the test name is found in AppTests/
    assert "沒接上" in msgs                  # and a test-only reference does not count as wiring


# --- Rust paths (2026-12-13: arcana-desktop-rust listed `arcana_sync::CrdtReplica`,
# `ArcanaServices::with_sync`, `crate-dir/file.rs::test`; all existed, all were judged missing) ---

def _ws(tmp_path: Path, wired: list[str], tests: list[str]) -> list[str]:
    def w(rel: str, text: str) -> None:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    w("README.md", "# x\n\n## Features\n\n- CRDT sync\n")
    w("docs/readme-claims.yaml", "version: 1\nclaims:\n  - id: s\n    readme: CRDT sync\n"
      f"    wired: {wired}\n    tests: {tests}\n")
    w("Cargo.toml", "[workspace]\nmembers = ['crates/*']\n")
    w("crates/arcana-sync/Cargo.toml", '[package]\nname = "arcana-sync"\n')
    w("crates/arcana-sync/src/lib.rs", "mod replica;\npub use replica::CrdtReplica;\n")
    w("crates/arcana-sync/src/replica.rs",
      "pub struct CrdtReplica {\n    n: u8,\n}\n\n#[cfg(test)]\nmod tests {\n"
      "    pub struct OnlyInTest;\n    #[test]\n    fn merges() {}\n}\n")
    w("crates/arcana-infra/Cargo.toml", '[package]\nname = "arcana-infra"\n')
    w("crates/arcana-infra/src/sync/customer.rs",
      "pub struct CustomerProjection<R> {\n    r: R,\n}\n")
    w("crates/arcana-infra/src/wiring.rs",
      "pub struct ArcanaServices;\nimpl ArcanaServices {\n    pub fn with_sync(\n"
      "        self,\n    ) -> Self { self }\n}\npub fn loose_fn() {}\n")
    w("crates/arcana-infra/tests/sync_tests.rs", "#[test]\nfn converge() {}\n")
    w("crates/arcana-app/Cargo.toml", '[package]\nname = "arcana-app"\n')
    w("crates/arcana-app/src/main.rs",
      "use arcana_sync::CrdtReplica;\nfn main() { let _p: CustomerProjection<u8>; "
      "ArcanaServices.with_sync(); loose_fn(); }\n")
    w("scripts/ci-check.sh", "echo hi\n")
    w("Jenkinsfile", "sh 'scripts/ci-check.sh'\n")
    w("scripts/orphan.sh", "echo nobody calls me\n")
    return [x.message for x in check_readme_claims(tmp_path) or []]


@pytest.mark.parametrize("sym", [
    "arcana_sync::CrdtReplica",                       # crate_name -> crates/crate-name, re-export
    "arcana_infra::sync::CustomerProjection",         # generic struct in sync/customer.rs
    "arcana_infra::wiring::ArcanaServices::with_sync",  # method inside impl block
    "scripts/ci-check.sh",                            # wired file referenced by CI
])
def test_rust_path_shapes_are_found(tmp_path, sym):
    assert _ws(tmp_path, [sym], ["crates/arcana-infra/tests/sync_tests.rs::converge"]) == []


def test_test_ref_relative_to_workspace_folder(tmp_path):
    assert _ws(tmp_path, ["arcana_sync::CrdtReplica"],
               ["arcana-infra/tests/sync_tests.rs::converge",
                "arcana-sync/src/replica.rs::merges"]) == []


@pytest.mark.parametrize("sym", [
    "arcana_sync::NoSuchThing",                   # does not exist
    "arcana_sync::OnlyInTest",                    # only inside #[cfg(test)]
    "arcana_infra::wiring::ArcanaServices::loose_fn",  # exists, but not in that impl
    "arcana_app::CustomerProjection",             # exists, but in another crate
    "scripts/missing.sh",
])
def test_rust_path_control_group_stays_red(tmp_path, sym):
    msgs = _ws(tmp_path, [sym], ["crates/arcana-infra/tests/sync_tests.rs::converge"])
    assert any("沒接上" in m for m in msgs), msgs


def test_wired_file_nobody_references_is_red(tmp_path):
    msgs = _ws(tmp_path, ["scripts/orphan.sh"], ["crates/arcana-infra/tests/sync_tests.rs::converge"])
    assert any("沒有任何非測試檔引用" in m for m in msgs), msgs


@pytest.mark.parametrize("t", [
    "crates/arcana-infra/tests/sync_tests.rs::no_such_test",
    "arcana-infra/tests/missing.rs::converge",
    "crates/arcana-sync/src/replica.rs::CrdtReplica",   # production code, not a test
])
def test_file_test_ref_control_group_stays_red(tmp_path, t):
    msgs = _ws(tmp_path, ["arcana_sync::CrdtReplica"], [t])
    assert any("測試不存在" in m for m in msgs), msgs


# 2026-12-21：Android 儀器測試（src/androidTest/）不在 /test/ 底下，被當成正式程式：
# readme-claims 的 tests: 引用不到它，它裡面的呼叫還被算成「已接上」的呼叫者。
ANDROID_CLAIMS = """version: 1
claims:
  - id: circuit-breaker
    readme: "Circuit breaker"
    wired: [CircuitBreaker]
    tests: [app/src/androidTest/java/demo/BreakerDeviceTest.kt::opensOnDevice, playsOnDevice]
  - id: retry
    readme: "Retry with backoff"
    wired: [retry_with_backoff]
    tests: [retry_gives_up]
  - id: rate-limit
    readme: "Rate limiting"
    wired: [RateLimiter]
    tests: [limiter_blocks]
"""


def _android_test(root: Path, rel: str, body: str) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body)


def test_android_instrumented_test_names_are_citable(tmp_path):
    root = _repo(tmp_path, claims=ANDROID_CLAIMS)
    _android_test(root, "app/src/androidTest/java/demo/BreakerDeviceTest.kt",
                  "class BreakerDeviceTest {\n  @Test fun opensOnDevice() {}\n  @Test fun playsOnDevice() {}\n}\n")
    assert _msgs(root) == []


def test_android_variant_test_source_sets_are_tests(tmp_path):
    root = _repo(tmp_path, claims=ANDROID_CLAIMS.replace("androidTest/java", "androidTestDebug/java"))
    _android_test(root, "app/src/androidTestDebug/java/demo/BreakerDeviceTest.kt",
                  "class BreakerDeviceTest { @Test fun opensOnDevice() {} }\n")
    _android_test(root, "app/src/testRelease/java/demo/X.kt", "class X { @Test fun playsOnDevice() {} }\n")
    assert _msgs(root) == []


def test_android_test_reference_is_not_a_wiring_caller(tmp_path):
    root = _repo(tmp_path, claims=ANDROID_CLAIMS, main_uses_breaker=False)
    _android_test(root, "app/src/androidTest/java/demo/BreakerDeviceTest.kt",
                  "class BreakerDeviceTest {\n  @Test fun opensOnDevice() { CircuitBreaker() }\n"
                  "  @Test fun playsOnDevice() {}\n}\n")
    msgs = _msgs(root)
    assert any("CircuitBreaker" in m and "只有測試在用" in m for m in msgs), msgs


def test_android_missing_device_test_name_still_fails(tmp_path):
    root = _repo(tmp_path, claims=ANDROID_CLAIMS)
    _android_test(root, "app/src/androidTest/java/demo/BreakerDeviceTest.kt",
                  "class BreakerDeviceTest { @Test fun somethingElse() {} }\n")
    msgs = _msgs(root)
    assert len(msgs) == 2 and all("opensOnDevice" in m or "playsOnDevice" in m for m in msgs), msgs


def test_ios_ui_tests_target_names_are_citable(tmp_path):
    claims = ANDROID_CLAIMS.replace(
        "[app/src/androidTest/java/demo/BreakerDeviceTest.kt::opensOnDevice, playsOnDevice]",
        "[ios/AppUITests/BreakerUITests.swift::testOpensInApp, testPlaysInApp]")
    root = _repo(tmp_path, claims=claims)
    _android_test(root, "ios/AppUITests/BreakerUITests.swift",
                  "final class BreakerUITests: XCTestCase {\n  func testOpensInApp() {}\n  func testPlaysInApp() {}\n}\n")
    assert _msgs(root) == []


@pytest.mark.parametrize("rel,expected", [
    ("app/src/androidTest/java/a/B.kt", True),
    ("app/src/androidTestDebug/java/a/B.kt", True),
    ("app/src/testFixtures/kotlin/a/B.kt", True),
    ("app/src/testRelease/java/a/B.kt", True),
    ("app/src/main/java/a/B.kt", False),
    ("app/src/testing/java/a/B.kt", False),
    ("app/src/main/java/androidTest/B.kt", False),
])
def test_is_test_path_gradle_source_sets(rel, expected):
    from arch_qube.core.source_sets import is_test_path
    assert is_test_path(rel) is expected
