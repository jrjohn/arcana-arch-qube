"""Scan a handful of files with one bundled rule."""
from __future__ import annotations

from pathlib import Path

from arch_qube.domain.rule import RuleResult
from arch_qube.profiles.loader import load_profile
from arch_qube.rules.loader import load_rules
from arch_qube.scanner import run_ast_scan

_PACKAGE = Path(__file__).parent.parent / "src" / "arch_qube"


def judge(root: Path, rule_id: str, framework: str, files: dict[str, str]) -> RuleResult:
    for rel, body in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body)
    rules = [r for r in load_rules(_PACKAGE / "rules") if r.id == rule_id]
    [result] = run_ast_scan(root, load_profile(_PACKAGE / "profiles", framework), rules, project_root=root)
    if result.evaluated:
        assert result.files_checked > 0  # an evaluated rule always looked at something
    return result


def state(result: RuleResult) -> str:
    if result.not_applicable:
        return "n/a"
    if not result.evaluated:
        return "not evaluated"
    return "fail" if result.violations else "pass"
