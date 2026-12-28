"""Does the project have screens? Rules about views and view models apply only if it does, and "it has
none" must be shown from the project's files, never assumed from the profile someone chose."""
from __future__ import annotations

import re
from typing import Any

from arch_qube.core.source_sets import SKIP_DIRS, is_test_path
from arch_qube.domain.rule import AstCheck
from arch_qube.services.checks.code_text import uncommented
from arch_qube.services.scan_context import Declined, ScanContext

_SCREEN_LAYERS = {"presentation", "view"}


def has_ui_type(ctx: ScanContext) -> bool:
    """True when some non-test source file declares a View / Activity type (profile.ui_markers).
    A profile without markers cannot tell, so it answers True: the project is judged as an app."""
    markers = [re.compile(m, re.M) for m in ctx.profile.ui_markers]
    if not markers:
        return True
    texts = (ctx.sources.read_text(ctx.source_root, f) for f in _own_files(ctx))
    return any(m.search(text) for text in texts if text is not None for m in markers)


def why_no_screens(ctx: ScanContext, check: AstCheck) -> Declined:
    """For a check that found no view or view model: not applicable with the evidence, or not evaluated."""
    files = _own_files(ctx)
    if not files:
        return Declined("the scan found no source file")
    if ctx.profile.category == "backend":
        return _headless_server(ctx, check.params, files)
    if ctx.profile.platform == "embedded" and not any(ctx.in_layers(f, ctx.profile.boundary_layers()) for f in files):
        return _headless_firmware(ctx, check.params, files)
    if ctx.profile.ui_markers and not has_ui_type(ctx):
        return Declined(f"no screens: none of the {len(files)} source files declares a UI type "
                        f"(profile '{ctx.profile.framework}' ui_markers)", not_applicable=True)
    return Declined("this is a UI project, but the check recognised nothing it can judge")


def _own_files(ctx: ScanContext) -> list[str]:
    return [f for f in ctx.files if not is_test_path(f) and not SKIP_DIRS & set(f.split("/"))]


def _headless_server(ctx: ScanContext, params: dict[str, Any], files: list[str]) -> Declined:
    shown = _screen_file(ctx, params) or _toolkit_file(ctx, params, files)
    if shown:
        return Declined(f"the project has screens ({shown}) that the backend profile "
                        f"'{ctx.profile.framework}' does not cover: scan them with their own profile")
    return Declined(f"no screens: no UI file in the project and no UI toolkit in its {len(files)} source files",
                    not_applicable=True)


def _headless_firmware(ctx: ScanContext, params: dict[str, Any], files: list[str]) -> Declined:
    shown = next((f for f in files if _matches(params.get("view_paths", []), f)), None)
    if shown:
        return Declined(f"the project has view code ({shown}) outside the view layer of "
                        f"profile '{ctx.profile.framework}'")
    return Declined(f"no screens: none of the {len(files)} source files is in a view layer or named like a view",
                    not_applicable=True)


def _screen_file(ctx: ScanContext, params: dict[str, Any]) -> str | None:
    patterns = params.get("screen_files", [])
    return next((f for f in ctx.sources.project_files(ctx.project_root)
                 if _matches(patterns, f) and not is_test_path(f) and not f.startswith("docs/")), None)


def _toolkit_file(ctx: ScanContext, params: dict[str, Any], files: list[str]) -> str | None:
    toolkits = [re.compile(p, re.M) for p in params.get("screen_code", [])]
    return next((rel for rel, lines in ctx.code(files)
                 if any(t.search("\n".join(uncommented(rel, lines))) for t in toolkits)), None)


def _matches(patterns: list[str], path: str) -> bool:
    return any(re.search(p, path) for p in patterns)
