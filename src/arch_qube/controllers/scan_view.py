"""What `arch-qube scan` shows on the console."""
from __future__ import annotations

import click
from rich.console import Console
from rich.table import Table

from arch_qube.controllers.ci_summary import format_ci_failure
from arch_qube.domain.claims import CLAIMS_FILE, NOT_CHECKED_BANNER
from arch_qube.dto.report_dto import ReportDto, RuleResultDto
from arch_qube.dto.scan_dto import AiStats, ProjectLayers, ScanOutcome, ScanPlan
from arch_qube.mappers.reports.unjudged import unjudged_headline, why_not_judged

console = Console()

_SEVERITY_COLORS = {"critical": "red", "major": "yellow", "minor": "blue", "info": "dim"}


def print_error(message: str) -> None:
    console.print(f"[red]Error:[/red] {message}")


def print_project_layers(project: ProjectLayers | None) -> None:
    if project is None:
        return
    console.print(f"[dim]Project layers from {project.config}:[/dim]")
    for name, paths in project.layers.items():
        console.print(f"[dim]  {name}: {', '.join(paths)}[/dim]")


def print_plan(plan: ScanPlan) -> None:
    console.print(f"\n[bold]Architecture Qube[/bold] scanning [cyan]{plan.request.framework}[/cyan]")
    console.print(f"Source: {plan.source_root}")
    console.print(f"Rules: {len(plan.rules)} loaded")
    console.print("[dim]Static checks: import-graph (regex) + file/content patterns — "
                  "not a syntax-tree parser[/dim]\n")
    if plan.changed_files is not None:
        console.print(f"Diff mode: {len(plan.changed_files)} changed file(s)\n")
    if plan.request.use_ai:
        console.print("[dim]Running AI semantic analysis...[/dim]")


def print_results(outcome: ScanOutcome) -> None:
    _print_table(outcome.report)
    for ext, info in outcome.report.import_parsers.items():
        console.print(f"[dim]imports {ext}: {info['mode']}[/dim]")
    _print_ai_stats(outcome.ai_stats)


def _print_table(report: ReportDto) -> None:
    table = Table(title="Architecture Qube Results")
    table.add_column("Rule", style="cyan")
    table.add_column("Severity", justify="center")
    table.add_column("Compliance", justify="right")
    table.add_column("Status", justify="center")
    for r in sorted(report.rules, key=lambda x: (not x.evaluated, x.not_applicable, x.compliance)):
        table.add_row(*_table_row(r))
    console.print(table)
    for r in report.not_evaluated + report.not_applicable:
        console.print(f"{r.rule_id}: {why_not_judged(r)}", style="yellow" if not r.not_applicable else "dim",
                      markup=False)


def _table_row(r: RuleResultDto) -> tuple[str, str, str, str]:
    color = _SEVERITY_COLORS.get(r.severity, "white")
    severity = f"[{color}]{r.severity}[/{color}]"
    if r.not_applicable:
        return r.rule_name, severity, "—", "[dim]N/A[/dim]"
    if not r.evaluated:
        return r.rule_name, severity, "—", "[yellow bold]NOT EVALUATED[/yellow bold]"
    status = "[green]PASS[/green]" if r.passed else "[red]FAIL[/red]"
    return r.rule_name, severity, f"{r.compliance:.0f}%", status


def _print_ai_stats(stats: AiStats) -> None:
    if stats.api_calls > 0:
        console.print(f"\n[dim]AI: {stats.api_calls} API calls, {stats.cache_hits} cache hits, "
                      f"{stats.input_tokens + stats.output_tokens} tokens[/dim]")


def print_parser_fallbacks(report: ReportDto) -> None:
    for ext, info in report.import_parsers.items():
        if info["mode"].startswith("regex fallback") or info["files"]["regex"]:
            click.echo(f"arch-qube: imports {ext}: {info['mode']}", err=True)


def print_claims_banner(report: ReportDto) -> None:
    """Loud notice when there is no docs/readme-claims.yaml (the rule then fails, critical)."""
    if report.claims_file_missing:
        click.echo(f"!!! {NOT_CHECKED_BANNER}: no {CLAIMS_FILE}. Nothing verifies that the "
                   "README's features are implemented, wired and tested. "
                   "A missing claims file fails the build (docs/readme-claims.md).", err=True)


def print_unjudged(report: ReportDto) -> None:
    """A green run with rules nobody judged must not look like a clean one, so this goes to stderr even
    in --ci mode, where a pass prints nothing on stdout."""
    if report.not_evaluated:
        click.echo(f"!!! arch-qube: {unjudged_headline(report)}. Nothing judged these: not a pass "
                   "(see the report; --fail-on-not-evaluated makes it fail).", err=True)


def print_verdict(report: ReportDto, ci: bool, ci_max_locations: int) -> None:
    """In CI a pass is silent and a failure says why. Until 0.5.7 a --ci FAIL printed nothing: the
    job went red and the log never said why."""
    if ci:
        if not report.passed:
            click.echo(format_ci_failure(report, ci_max_locations))
        return
    status = "[green bold]PASS[/green bold]" if report.passed else "[red bold]FAIL[/red bold]"
    console.print(f"\n{status} — {report.total_score}/100 ({report.grade})")
    if not report.passed:
        console.print(f"  Threshold: {report.threshold}, Violations: {report.total_violations}")
