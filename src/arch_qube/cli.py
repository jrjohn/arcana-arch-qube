"""CLI entry point for arch-qube (console script `arch-qube`, `python -m arch_qube`)."""
from __future__ import annotations

import click

from arch_qube import package_version
from arch_qube.controllers import ci_summary
from arch_qube.controllers.init_controller import init
from arch_qube.controllers.scan_controller import scan
from arch_qube.domain.rule import ScanReport
from arch_qube.mappers.report_mapper import to_report_dto


@click.group()
@click.version_option(version=package_version(), prog_name="arch-qube")
def main() -> None:
    """Architecture Qube — AI-powered Architecture Quality Gate."""


main.add_command(scan)
main.add_command(init)


def format_ci_failure(report: ScanReport, max_locations: int = 10) -> str:
    """The `--ci` failure text for a report built with the Python API."""
    return ci_summary.format_ci_failure(to_report_dto(report), max_locations)
