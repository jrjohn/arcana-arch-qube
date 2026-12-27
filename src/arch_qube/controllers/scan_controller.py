"""`arch-qube scan`: options in, verdict out. Exit codes: 0 pass, 1 fail, 2 cannot start."""
from __future__ import annotations
import sys
from typing import Any

import click

from arch_qube.controllers import scan_view as view
from arch_qube.di_container import container
from arch_qube.dto.scan_dto import ScanPlan, ScanSetupError
from arch_qube.mappers.request_mapper import to_scan_request


@click.command()
@click.argument("path", type=click.Path(exists=True), default=".")
@click.option("--framework", "-f", required=True, help="Framework profile name")
@click.option("--rules", "rules_dir", type=click.Path(exists=True), default=None,
              help="Rules directory (default: bundled)")
@click.option("--profiles", "profiles_dir", type=click.Path(exists=True), default=None,
              help="Profiles directory (default: bundled)")
@click.option("--threshold", type=float, default=95.0, help="Pass/fail score (default: 95)")
@click.option("--output", "-o", "output_dir", type=click.Path(), default="arch-qube-reports",
              help="Output directory")
@click.option("--format", "formats", default="json,markdown", help="Output formats (comma-separated)")
@click.option("--ci", is_flag=True,
              help="CI mode: exit 1 on fail; silent on PASS, prints a failure summary on FAIL")
@click.option("--ci-max-locations", type=int, default=10, show_default=True,
              help="With --ci: file:line entries listed per violated rule on FAIL")
@click.option("--no-ai", is_flag=True, help="Skip AI semantic analysis")
@click.option("--diff-only", is_flag=True, help="Only scan changed files (git diff)")
@click.option("--base-branch", default="main", help="Base branch for diff (default: main)")
@click.option("--api-key", envvar="ANTHROPIC_API_KEY", default=None, help="Claude API key")
@click.option("--ai-model", envvar="ARCH_QUBE_AI_MODEL", default=None,
              help="Claude model for AI checks (env ARCH_QUBE_AI_MODEL; default claude-sonnet-5-5)")
@click.option("--junit", "junit_paths", multiple=True, type=click.Path(exists=True),
              help="JUnit XML from this CI run: README claims' tests must have run and passed "
                   "(repeatable)")
@click.option("--fail-on-not-evaluated", is_flag=True,
              help="Fail when any rule is NOT EVALUATED (rules proven not applicable are fine)")
def scan(ci: bool, ci_max_locations: int, **options: Any) -> None:
    """Scan a project for architecture compliance."""
    gate = container.quality_gate_service
    plan = _plan(options)
    if not ci:
        view.print_plan(plan)
    outcome = gate.run(plan)
    if ci:
        view.print_parser_fallbacks(outcome.report)
    else:
        view.print_results(outcome)
    gate.publish(plan, outcome)
    view.print_claims_banner(outcome.report)
    view.print_unjudged(outcome.report)
    view.print_verdict(outcome.report, ci, ci_max_locations)
    sys.exit(0 if outcome.report.passed else 1)


def _plan(options: dict[str, Any]) -> ScanPlan:
    try:
        plan = container.quality_gate_service.plan(to_scan_request(options))
    except ScanSetupError as e:
        view.print_project_layers(e.project_layers)
        view.print_error(str(e))
        sys.exit(2)
    view.print_project_layers(plan.project_layers)
    return plan
