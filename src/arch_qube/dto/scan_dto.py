"""What `arch-qube scan` asks for, what will be scanned, and what came out."""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path

from arch_qube.domain.profile import FrameworkProfile
from arch_qube.domain.rule import Rule
from arch_qube.dto.report_dto import ReportDto


@dataclass(frozen=True)
class ScanRequest:
    project_root: Path
    framework: str
    output_dir: Path
    formats: list[str]
    threshold: float = 95.0
    rules_dir: Path | None = None  # None: the bundled rules
    profiles_dir: Path | None = None  # None: the bundled profiles
    use_ai: bool = False
    diff_only: bool = False
    base_branch: str = "main"
    api_key: str | None = None
    ai_model: str | None = None
    junit: list[Path] | None = None
    fail_on_not_evaluated: bool = False


@dataclass(frozen=True)
class ProjectLayers:
    """Layers taken from the project's own arch-qube.yaml."""
    config: Path
    layers: dict[str, list[str]]


@dataclass(frozen=True)
class ScanPlan:
    """A request with its profile, rules and source root resolved."""
    request: ScanRequest
    source_root: Path
    profile: FrameworkProfile
    rules: list[Rule]
    project_layers: ProjectLayers | None = None
    changed_files: list[str] | None = None  # None: not in diff mode


@dataclass
class AiStats:
    files_analyzed: int = 0
    api_calls: int = 0
    cache_hits: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass(frozen=True)
class ScanOutcome:
    report: ReportDto
    ai_stats: AiStats = field(default_factory=AiStats)


class ScanSetupError(Exception):
    """The scan cannot start: unknown framework, broken project config, no rules."""

    def __init__(self, message: str, project_layers: ProjectLayers | None = None) -> None:
        super().__init__(message)
        self.project_layers = project_layers  # already applied when the problem was found
