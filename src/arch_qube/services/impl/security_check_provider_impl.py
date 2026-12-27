from __future__ import annotations

from arch_qube.core.source_sets import is_test_path
from arch_qube.domain.rule import PROJECT, AstCheck, Violation
from arch_qube.services.check_provider import CheckProvider
from arch_qube.services.checks.code_text import blanked, uncommented
from arch_qube.services.checks.security_controls import Control, Defect
from arch_qube.services.scan_context import Check, Declined, Judged, ScanContext

_CONFIG_FILES = ("AndroidManifest.xml", "network_security_config.xml", "Info.plist")


class SecurityCheckProviderImpl(CheckProvider):
    """Rule 07. Only what the source text settles: defects that are wrong wherever they stand, and
    controls that are absent from the whole project. The rule prints what it did not look at."""

    def checks(self) -> dict[str, Check]:
        return {"security_controls": Check(_security_controls)}


def _security_controls(ctx: ScanContext, check: AstCheck) -> Judged | Declined:
    code = {rel: "\n".join(uncommented(rel, lines))
            for rel, lines in ctx.code([f for f in ctx.files if not is_test_path(f)])}
    if not code:
        return Declined("the scan found no source file")
    config = _config_files(ctx)
    texts = {rel: blanked(text, check.params.get("identifiers", [])) for rel, text in {**code, **config}.items()}
    defects = [Defect.of(d) for d in check.params["defects"]]
    violations = [Violation(rel, line, d.what, d.fix)
                  for d in defects for rel, text in texts.items() for line in d.lines(rel, text)]
    notes = ["checked: " + "; ".join(d.what for d in defects)]
    for control in map(Control.of, check.params["controls"] if ctx.profile.category == "backend" else []):
        if not any(control.when.search(t) for t in code.values()):
            notes.append(f"'{control.what}' does not arise: no HTTP endpoint that needs it was recognised")
        elif not any(control.patterns.search(t) for t in code.values()):
            violations.append(Violation(PROJECT, 0, control.what, control.fix))
        else:
            notes.append(f"checked: {control.what}")
    notes.append("NOT checked: " + "; ".join(check.params["not_checked"]))
    return Judged(violations, set(code) | set(config), notes)


def _config_files(ctx: ScanContext) -> dict[str, str]:
    """Platform files outside the source root that switch transport security off."""
    return {rel: ctx.sources.read_text(ctx.project_root, rel) or ""
            for rel in ctx.sources.project_files(ctx.project_root)
            if rel.endswith(_CONFIG_FILES) and not is_test_path(rel)}
