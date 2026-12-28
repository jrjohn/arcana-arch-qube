from __future__ import annotations

import re

from arch_qube.domain.rule import PROJECT, AstCheck, Violation
from arch_qube.services.check_provider import CheckProvider
from arch_qube.services.checks.exposed_state import exposed_state
from arch_qube.services.evidence.client_code import ClientCode, why_not_judged
from arch_qube.services.evidence.screens import why_no_screens
from arch_qube.services.checks.view_models import ViewModelFile, missing_segments
from arch_qube.services.evidence.view_model_files import find_view_models
from arch_qube.services.scan_context import Check, Declined, Judged, ScanContext


class ClientCheckProviderImpl(CheckProvider):
    """Checks on how a client app is built: rules 09, 10, 13, 15. Until 0.8 only the AI stage judged
    them, so with --no-ai two critical rules said nothing and the scan was green all the same."""

    def checks(self) -> dict[str, Check]:
        return {
            "viewmodel_segments": Check(_viewmodel_segments),
            "viewmodel_state_exposure": Check(_state_exposure),
            "cache_tiers": Check(_cache_tiers),
            "offline_support": Check(_offline_support),
        }


# ---------- 09 mvvm-ioe-structure: every view model has inputs, outputs and effects

def _viewmodel_segments(ctx: ScanContext, check: AstCheck) -> Judged | Declined:
    view_models = find_view_models(ctx, check.params)
    if not view_models:
        return _no_view_model(ctx, check)
    segments = check.params["segments"]
    violations = [Violation(vm.rel, vm.line, f"ViewModel '{vm.name}' declares no {', no '.join(missing)}",
                            " ".join(f"{name}: {segments[name]['fix']}" for name in missing))
                  for vm in view_models if (missing := missing_segments(vm, segments))]
    return Judged(violations, {vm.rel for vm in view_models},
                  ["checked that each segment is declared; whether it is used well needs a human"])


def _no_view_model(ctx: ScanContext, check: AstCheck) -> Declined:
    declined = why_no_screens(ctx, check)
    if declined.not_applicable:
        return declined
    return Declined(f"no ViewModel found: {declined.reason}")


# ---------- 10 mvvm-ioe-models: only `models` may be written to by the view

def _state_exposure(ctx: ScanContext, check: AstCheck) -> Judged | Declined:
    view_models = find_view_models(ctx, check.params)
    if not view_models:
        return _no_view_model(ctx, check)
    states = {vm.rel: exposed_state(vm) for vm in view_models}
    unknown = [vm.rel for vm in view_models if not states[vm.rel].recognised]
    note = (f"{len(unknown)} of {len(view_models)} ViewModel(s) not judged, no recognised way of exposing "
            "state: " + ", ".join(unknown[:5]) + (" …" if len(unknown) > 5 else ""))
    if len(unknown) == len(view_models):
        return Declined(note)
    return Judged([v for vm in view_models for v in _writable(vm, states[vm.rel].writable)],
                  {vm.rel for vm in view_models} - set(unknown), [note] if unknown else [])


def _writable(vm: ViewModelFile, exposed: list[tuple[int, str]]) -> list[Violation]:
    return [Violation(vm.rel, line, f"'{vm.name}' lets the view write to '{name}', which is not in a models segment",
                      "Expose it read-only (asStateFlow, private(set), asReadonly, readonly/computed); if the view "
                      "must bind to it both ways, move it into `models`.") for line, name in exposed]


# ---------- 13 cache-4layer: a repository reads through memory, LRU, local database and API

def _cache_tiers(ctx: ScanContext, check: AstCheck) -> Judged | Declined:
    code = ClientCode(ctx)
    declined = _not_a_client(ctx, check) or why_not_judged(ctx, code, check.params)
    if declined:
        return declined
    reached = code.reached_from_repositories()
    missing = [tier for tier, patterns in check.params["tiers"].items() if code.first(patterns, reached) is None]
    notes = ["checked that a repository reaches each tier, not the order it reads them in"]
    if missing == ["memory cache"] and not _promises_separate_memory(ctx, check):
        missing = []
        notes.append("the LRU cache is the memory tier: the README promises no other cache in front of it")
    violations = [Violation(PROJECT, 0, f"No {tier} is reachable from a repository ({', '.join(code.repositories[:3])})",
                            "Repository reads go Memory -> LRU -> local database -> API.") for tier in missing]
    return Judged(violations, reached, notes)


def _promises_separate_memory(ctx: ScanContext, check: AstCheck) -> bool:
    readme = ctx.sources.read_text(ctx.project_root, "README.md") or ""
    return any(re.search(p, readme) for p in check.params["separate_memory_promise"])


# ---------- 15 offline-first: queue, network state, sync on reconnect, local persistence

def _offline_support(ctx: ScanContext, check: AstCheck) -> Judged | Declined:
    code = ClientCode(ctx)
    declined = _not_a_client(ctx, check) or why_not_judged(ctx, code, check.params)
    if declined:
        return declined
    in_use = code.in_use()
    parts = check.params["parts"]
    missing = [part for part, needs in parts.items() if not _file_with_all(code, needs, in_use)]
    return Judged([Violation(PROJECT, 0, f"Offline-first: no {part} found in code that is in use",
                             "Queue changes made offline, watch the network, and sync the queue when it returns.")
                   for part in missing], in_use,
                  ["checked that the parts exist and are in use, not that a queued change survives and arrives"])


def _file_with_all(code: ClientCode, needs: list[str], files: set[str]) -> bool:
    """One file matches every pattern: watching the network and syncing must meet somewhere."""
    return any(all(code.first([p], [f]) for p in needs) for f in files)


def _not_a_client(ctx: ScanContext, check: AstCheck) -> Declined | None:
    return why_no_screens(ctx, check) if ctx.profile.category == "backend" else None
