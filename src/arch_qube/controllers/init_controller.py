"""`arch-qube init`: prepare the current directory for scanning."""
from __future__ import annotations
from pathlib import Path

import click
from rich.console import Console

from arch_qube.di_container import container
from arch_qube.dto.init_dto import Change, InitRequest, InitResult

console = Console()

FRAMEWORKS = [
    "angular", "react", "vue",
    "ios", "android", "harmonyos", "windows",
    "springboot", "python", "go", "rust", "nodejs",
    "stm32", "esp32",
]


@click.command()
@click.option("--framework", "-f", required=True,
              type=click.Choice(FRAMEWORKS, case_sensitive=False),
              help="Framework profile")
@click.option("--hook", is_flag=True, help="Also install git pre-commit hook")
def init(framework: str, hook: bool) -> None:
    """Initialize Architecture Qube in a project."""
    result = container.project_init_service.initialize(InitRequest(Path("."), framework, hook))
    console.print(f"[green]Created[/green] {result.config}")
    if result.gitignore is not Change.UNCHANGED:
        console.print(f"[green]{result.gitignore.value}[/green] .gitignore")
    _print_hook(result, framework)
    console.print(f"\n[bold]Ready![/bold] Run: arch-qube scan . -f {framework}")


def _print_hook(result: InitResult, framework: str) -> None:
    if result.hook_installed:
        console.print(f"[green]Installed[/green] pre-commit hook ({framework})")
    elif result.hook_installed is False:
        console.print("[yellow]Warning:[/yellow] .git/hooks not found — not a git repo?")
