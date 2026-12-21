"""CLI entry point for arch-qube."""
from __future__ import annotations

from arch_qube import package_version
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from arch_qube.rules.loader import load_rules
from arch_qube.profiles.loader import load_profile, resolve_source_root
from arch_qube.scanner import run_ast_scan
from arch_qube.scanners.import_graph import import_parser_report
from arch_qube.scoring.engine import build_report
from arch_qube.scoring.compliance import merge_ai_results
from arch_qube.reporters.json_reporter import generate_json
from arch_qube.reporters.markdown_reporter import generate_markdown
from arch_qube.reporters.sonar_reporter import generate_sonar_issues
from arch_qube.reporters.junit_reporter import generate_junit
from arch_qube.reporters.badge_generator import generate_badge_markdown

console = Console()

# Resolve bundled rules/profiles directories
# Try repo root first (dev mode), then fallback to installed package data
_SRC_ROOT = Path(__file__).parent.parent.parent  # repo root (dev)
_PKG_DATA = Path(__file__).parent  # installed package dir

def _find_data_dir(name: str) -> Path:
    """Find rules/ or profiles/ directory.

    Lookup order (first hit wins):
      1. Bundled inside installed package (_PKG_DATA / name) — production via pip install
      2. Repo root (_SRC_ROOT / name) — dev mode
      3. Docker /app/<name>
      4. CWD / name
    """
    # 1. Installed package (pip install bundles via package-data)
    candidate = _PKG_DATA / name
    if candidate.is_dir():
        return candidate
    # 2. Repo root (dev mode)
    candidate = _SRC_ROOT / name
    if candidate.is_dir():
        return candidate
    # 3. Docker /app layout
    candidate = Path("/app") / name
    if candidate.is_dir():
        return candidate
    # 4. CWD
    candidate = Path.cwd() / name
    if candidate.is_dir():
        return candidate
    return _PKG_DATA / name  # best guess (clear path in FileNotFoundError)


@click.group()
@click.version_option(version=package_version(), prog_name="arch-qube")
def main():
    """Architecture Qube — AI-powered Architecture Quality Gate."""
    pass


@main.command()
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
def scan(
    path: str,
    framework: str,
    rules_dir: str | None,
    profiles_dir: str | None,
    threshold: float,
    output_dir: str,
    formats: str,
    ci: bool,
    ci_max_locations: int,
    no_ai: bool,
    diff_only: bool,
    base_branch: str,
    api_key: str | None,
    ai_model: str | None,
    junit_paths: tuple[str, ...] = (),
):
    """Scan a project for architecture compliance."""
    source_root = Path(path).resolve()
    out_path = Path(output_dir)
    out_path.mkdir(parents=True, exist_ok=True)

    # Resolve rule and profile directories
    r_dir = Path(rules_dir) if rules_dir else _find_data_dir("rules")
    p_dir = Path(profiles_dir) if profiles_dir else _find_data_dir("profiles")

    # Load profile
    try:
        profile = load_profile(p_dir, framework)
    except FileNotFoundError as e:
        console.print(f"[red]Error:[/red] {e}")
        sys.exit(2)

    # Project-declared layers (arch-qube.yaml next to / above the scanned directory)
    from arch_qube.profiles.loader import apply_project_layers, find_project_config
    project_cfg = find_project_config(source_root)
    if project_cfg is not None:
        try:
            applied = apply_project_layers(profile, project_cfg)
        except ValueError as e:
            console.print(f"[red]Error:[/red] {e}")
            sys.exit(2)
        if applied:
            console.print(f"[dim]Project layers from {project_cfg}:[/dim]")
            for name, paths in applied.items():
                console.print(f"[dim]  {name}: {', '.join(paths)}[/dim]")

    # Load rules
    rules = load_rules(r_dir)
    if not rules:
        console.print("[red]Error:[/red] No rules found")
        sys.exit(2)

    # Determine effective source root
    effective_root = source_root
    for sr in profile.source_roots:
        candidate = resolve_source_root(source_root, sr)
        if candidate is not None:
            effective_root = candidate
            break

    if not ci:
        console.print(f"\n[bold]Architecture Qube[/bold] scanning [cyan]{framework}[/cyan]")
        console.print(f"Source: {effective_root}")
        console.print(f"Rules: {len(rules)} loaded")
        console.print("[dim]Static checks: import-graph (regex) + file/content patterns — "
                      "not a syntax-tree parser[/dim]\n")

    # Diff mode: only scan changed files
    changed_files = None
    if diff_only:
        from arch_qube.ai.diff_extractor import get_changed_files
        changed_files = get_changed_files(
            effective_root, base_branch, profile.file_extensions
        )
        if not ci:
            console.print(f"Diff mode: {len(changed_files)} changed file(s)\n")

    # Run AST scan
    results = run_ast_scan(effective_root, profile, rules, project_root=source_root,
                           junit=[Path(j) for j in junit_paths] or None)

    # Run AI scan (unless --no-ai)
    ai_stats = None
    if not no_ai and api_key:
        from arch_qube.ai.analyzer import run_ai_scan
        if not ci:
            console.print("[dim]Running AI semantic analysis...[/dim]")
        ai_results, ai_stats = run_ai_scan(
            effective_root, profile, rules,
            changed_files=changed_files,
            api_key=api_key,
            model=ai_model,
        )
        # Same compliance formula as the static scan, honouring each rule's scoring_method.
        results = merge_ai_results(results, ai_results)

    # Count files
    file_count = sum(
        1
        for ext in profile.file_extensions
        for _ in profile.source_files(effective_root, ext)
    )

    # Build report
    report = build_report(results, framework, str(effective_root), file_count, threshold)
    report.import_parsers = import_parser_report(profile)

    # Display results
    if not ci:
        _print_table(report)
        for ext, info in report.import_parsers.items():
            console.print(f"[dim]imports {ext}: {info['mode']}[/dim]")
    else:
        for ext, info in report.import_parsers.items():
            if info["mode"].startswith("regex fallback") or info["files"]["regex"]:
                click.echo(f"arch-qube: imports {ext}: {info['mode']}", err=True)

    # Show AI stats
    if ai_stats and not ci and ai_stats.api_calls > 0:
        console.print(
            f"\n[dim]AI: {ai_stats.api_calls} API calls, "
            f"{ai_stats.cache_hits} cache hits, "
            f"{ai_stats.input_tokens + ai_stats.output_tokens} tokens[/dim]"
        )

    # Write outputs
    fmt_list = [f.strip() for f in formats.split(",")]
    if "json" in fmt_list:
        (out_path / "arch-qube.json").write_text(generate_json(report))
    if "markdown" in fmt_list:
        (out_path / "arch-qube.md").write_text(generate_markdown(report))
    if "sonar" in fmt_list:
        (out_path / "arch-qube-sonar.json").write_text(generate_sonar_issues(report))
    if "junit" in fmt_list:
        (out_path / "arch-qube-junit.xml").write_text(generate_junit(report))
    if "badge" in fmt_list:
        (out_path / "arch-qube-badge.md").write_text(generate_badge_markdown(report))

    banner = readme_claims_banner(report)
    if banner:
        click.echo(banner, err=True)

    # CI exit code
    if report.passed:
        if not ci:
            console.print(f"\n[green bold]PASS[/green bold] — {report.total_score}/100 ({report.grade})")
        sys.exit(0)
    else:
        if not ci:
            console.print(f"\n[red bold]FAIL[/red bold] — {report.total_score}/100 ({report.grade})")
            console.print(f"  Threshold: {threshold}, Violations: {report.total_violations}")
        else:
            # Until 0.5.7 a --ci FAIL printed nothing: the job went red and the log never said why.
            click.echo(format_ci_failure(report, ci_max_locations), err=False)
        sys.exit(1)


def readme_claims_banner(report) -> str | None:
    """Loud notice when there is no docs/readme-claims.yaml (the rule then fails, critical)."""
    from arch_qube.scanners.readme_claims import CLAIMS_FILE, NOT_CHECKED_BANNER
    if any(r.rule_id == "readme-claims" and any(v.file == CLAIMS_FILE and NOT_CHECKED_BANNER
                                                in v.message for v in r.violations)
           for r in report.rule_results):
        return (f"!!! {NOT_CHECKED_BANNER}: no {CLAIMS_FILE}. Nothing verifies that the "
                "README's features are implemented, wired and tested. "
                "A missing claims file fails the build (docs/readme-claims.md).")
    return None


_SEVERITY_ORDER = {"critical": 0, "major": 1, "minor": 2, "info": 3}


def format_ci_failure(report, max_locations: int = 10) -> str:
    """Plain-text (no colour codes) summary of a failed scan for CI logs: score vs threshold, then
    every violated rule — CRITICAL first, then by number of violations — with up to
    ``max_locations`` file:line entries each."""
    crit = [r for r in report.rule_results if r.violations and r.severity.value == "critical"]
    lines = [
        (f"arch-qube FAIL: {report.total_score}/100 ({report.grade}), threshold {report.threshold}, "
         f"framework {report.framework}"),
    ]
    reasons = []
    if report.total_score < report.threshold:
        reasons.append(f"score {report.total_score} < threshold {report.threshold}")
    if crit:
        reasons.append(f"{len(crit)} critical rule(s) violated (any critical violation fails)")
    if reasons:
        lines.append("Reason: " + "; ".join(reasons))
    violated = sorted(
        (r for r in report.rule_results if r.violations),
        key=lambda r: (_SEVERITY_ORDER.get(r.severity.value, 9), -len(r.violations), r.rule_id),
    )
    lines.append(f"Violated rules: {len(violated)}, violations: {report.total_violations}")
    for r in violated:
        lines.append(
            f"[{r.severity.value.upper()}] {r.rule_name} ({r.rule_id}): "
            f"{len(r.violations)} violation(s), compliance {r.compliance}%"
        )
        for v in r.violations[:max(0, max_locations)]:
            lines.append(f"  {v.file}:{v.line}  {v.message}")
        hidden = len(r.violations) - max(0, max_locations)
        if hidden > 0:
            lines.append(f"  ... and {hidden} more (see the json/markdown report)")
    return "\n".join(lines)


def _print_table(report):
    """Print a rich table of results."""
    table = Table(title="Architecture Qube Results")
    table.add_column("Rule", style="cyan")
    table.add_column("Severity", justify="center")
    table.add_column("Compliance", justify="right")
    table.add_column("Status", justify="center")

    for r in sorted(report.rule_results, key=lambda x: (not x.evaluated, x.compliance)):
        sev_color = {"critical": "red", "major": "yellow", "minor": "blue", "info": "dim"}.get(
            r.severity.value, "white"
        )
        if not r.evaluated:
            status, compliance = "[dim]NOT EVALUATED[/dim]", "—"
        else:
            status = "[green]PASS[/green]" if r.passed else "[red]FAIL[/red]"
            compliance = f"{r.compliance:.0f}%"
        table.add_row(
            r.rule_name,
            f"[{sev_color}]{r.severity.value}[/{sev_color}]",
            compliance,
            status,
        )

    console.print(table)
    if report.not_evaluated:
        console.print(
            f"[yellow]{len(report.not_evaluated)} rule(s) not evaluated[/yellow] (no implemented "
            "check ran; excluded from the score)"
        )


_PRE_COMMIT_HOOK = """\
#!/bin/sh
# Architecture Qube pre-commit hook
arch-qube scan . --framework {framework} --no-ai --ci --diff-only
"""

_ARCH_QUBE_CONFIG = """\
# arch-qube.yaml — project-level configuration
framework: {framework}
threshold: 95
# rules_dir: ./custom-rules    # uncomment to add custom rules
# no_ai: true                  # uncomment to disable AI analysis
"""

FRAMEWORKS = [
    "angular", "react", "vue",
    "ios", "android", "harmonyos", "windows",
    "springboot", "python", "go", "rust", "nodejs",
    "stm32", "esp32",
]


@main.command()
@click.option("--framework", "-f", required=True,
              type=click.Choice(FRAMEWORKS, case_sensitive=False),
              help="Framework profile")
@click.option("--hook", is_flag=True, help="Also install git pre-commit hook")
def init(framework: str, hook: bool):
    """Initialize Architecture Qube in a project."""
    # Write arch-qube.yaml
    config_path = Path("arch-qube.yaml")
    config_path.write_text(_ARCH_QUBE_CONFIG.format(framework=framework))
    console.print(f"[green]Created[/green] {config_path}")

    # Add to .gitignore
    gitignore = Path(".gitignore")
    if gitignore.exists():
        content = gitignore.read_text()
        if "arch-qube-reports" not in content:
            with open(gitignore, "a") as f:
                f.write("\n# Architecture Qube\narch-qube-reports/\n.arch-qube-cache/\n")
            console.print(f"[green]Updated[/green] .gitignore")
    else:
        gitignore.write_text("arch-qube-reports/\n.arch-qube-cache/\n")
        console.print(f"[green]Created[/green] .gitignore")

    # Install pre-commit hook
    if hook:
        hook_dir = Path(".git/hooks")
        if hook_dir.exists():
            hook_path = hook_dir / "pre-commit"
            hook_path.write_text(_PRE_COMMIT_HOOK.format(framework=framework))
            hook_path.chmod(0o755)
            console.print(f"[green]Installed[/green] pre-commit hook ({framework})")
        else:
            console.print("[yellow]Warning:[/yellow] .git/hooks not found — not a git repo?")

    console.print(f"\n[bold]Ready![/bold] Run: arch-qube scan . -f {framework}")
