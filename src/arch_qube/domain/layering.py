"""When does a project count as layered, and which check says so when it does not?"""
from __future__ import annotations
from collections.abc import Iterable

from arch_qube.domain.profile import FrameworkProfile

BACKEND_CHAIN = ("controller", "service", "repository", "dao")


def chain_layers(profile: FrameworkProfile) -> tuple[str, ...]:
    """Layers a project of this kind must have at least one file in to count as layered.
    Backend: the controller/service/repository/dao chain. Embedded: the profile's own non-shared
    layers (esp32: service, driver) -- everything else in main/ is the shared core layer, so a
    flat main/*.c firmware classifies every file as core and used to pass every layer rule
    (2026-11-23: iNAPLink, 5,900 lines of flat C, 90/100). Clients (web/mobile/desktop): likewise
    the profile's non-shared layers -- presentation/domain/data for the MVVM clients, the
    view/viewmodel/service/repository/... chain for rust-desktop. A flat client puts every file in
    the shared core layer (or none) and used to get every layer rule for free."""
    if profile.category == "backend":
        return BACKEND_CHAIN
    return tuple(l.name for l in profile.layers if not l.is_shared)


def detected_layers(files: Iterable[str], profile: FrameworkProfile) -> set[str]:
    """Chain layers (see chain_layers) that at least one source file is classified into."""
    return {profile.classify_specific(f) for f in files} & set(chain_layers(profile))


def is_unlayered(files: Iterable[str], profile: FrameworkProfile) -> bool:
    """A project in which no file is classified into any chain layer is not layered at all.
    (Fewer-than-two would also catch the single-layer fixtures that content rules are tested on.)"""
    return bool(chain_layers(profile)) and not detected_layers(files, profile)


def unlayered_host_check(profile: FrameworkProfile) -> str:
    """The check that reports "unlayered" and scores its rule 0. Backend: rule #16's
    layer_dirs_exist. Embedded has no rule #16, so the common layer-direction rule carries it --
    Clients likewise (their rule #16 is backend-only) --
    otherwise every layer rule would be NOT EVALUATED and a flat project would score higher
    than a layered one with a single violation."""
    return "layer_dirs_exist" if profile.category == "backend" else "no_upward_imports"
