"""Command-line options -> requests."""
from __future__ import annotations
from pathlib import Path
from typing import Any

from arch_qube.dto.scan_dto import ScanRequest


def to_scan_request(options: dict[str, Any]) -> ScanRequest:
    return ScanRequest(
        project_root=Path(options["path"]).resolve(),
        framework=options["framework"],
        output_dir=Path(options["output_dir"]),
        formats=[f.strip() for f in options["formats"].split(",")],
        threshold=options["threshold"],
        rules_dir=_to_path(options["rules_dir"]),
        profiles_dir=_to_path(options["profiles_dir"]),
        use_ai=not options["no_ai"] and bool(options["api_key"]),
        diff_only=options["diff_only"],
        base_branch=options["base_branch"],
        api_key=options["api_key"],
        ai_model=options["ai_model"],
        junit=[Path(j) for j in options["junit_paths"]] or None,
        fail_on_not_evaluated=options["fail_on_not_evaluated"],
    )


def _to_path(value: str | None) -> Path | None:
    return Path(value) if value else None
