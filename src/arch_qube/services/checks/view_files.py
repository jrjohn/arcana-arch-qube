"""Naming heuristics for client code: view models, services a view may use, navigation (rules 12, 14)."""
from __future__ import annotations

import re

VIEWMODEL_FILE = re.compile(r"view[-_.]?model|viewmodel|(^|[/_.-])vm\.|presenter|store\.|"
                             r"/stores?/|/composables?/|/hooks?/|/viewmodels?/", re.I)
_SERVICE_TARGET = re.compile(r"(^|/)services?(/|$)|service$|[-_.]service(\.|$)|usecases?(/|$)", re.I)
# Cross-cutting services a view legitimately needs even when they sit under domain/services:
# translation (a translate pipe *is* a view of the i18n service), navigation, theming, logging,
# user notifications. Rule 12 is about business services (UserService, OrderService ...).
# arcana-angular: all 6 first-pass hits were i18n.service / nav-graph.service.
_CROSS_CUTTING = re.compile(r"i18n|l10n|translat|locale|locali[sz]ation|nav(igation|[-_]?graph)?[-_.]?service|"
                            r"router|routing|theme|logger|logging|analytics|toast|notification|"
                            r"snackbar|dialog|modal", re.I)

NAV_FILE = re.compile(r"nav[-_]?graph|navigation|router|routes|routing|approute|main_pages\.json|"
                       r"route\.(ts|kt|swift|ets|cs|tsx)$|(^|/)nav\.rs$", re.I)


def is_business_service(target: str) -> bool:
    """Does the import name a domain/data service, rather than a cross-cutting one?"""
    target = target.rstrip("/")
    return bool(_SERVICE_TARGET.search(target)) and not _CROSS_CUTTING.search(target.rsplit("/", 1)[-1])
