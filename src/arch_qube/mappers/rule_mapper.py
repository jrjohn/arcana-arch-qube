"""Rule YAML document -> Rule."""
from __future__ import annotations
from typing import Any

from arch_qube.domain.rule import AiCheck, AstCheck, Rule, Severity


def to_rule(data: dict[str, Any], check_defaults: dict[str, dict[str, Any]]) -> Rule:
    """`check_defaults`: {check name: params} used where the rule itself does not set them."""
    scoring = data.get("scoring", {})
    return Rule(
        id=data["id"],
        name=data.get("name", data["id"]),
        description=data.get("description", ""),
        category=data.get("category", "common"),
        severity=Severity(data.get("severity", "major")),
        weight=data.get("weight", 5),
        applies_to=data.get("applies_to", []),
        ast_checks=[_to_ast_check(c, check_defaults) for c in data.get("ast_checks", [])],
        ai_checks=[_to_ai_check(c) for c in data.get("ai_checks", [])],
        pass_threshold=scoring.get("pass_threshold", 100.0),
        scoring_method=scoring.get("method", "percentage"),
    )


def _to_ast_check(c: dict[str, Any], check_defaults: dict[str, dict[str, Any]]) -> AstCheck:
    name = c.get("check", "")
    return AstCheck(type=c.get("type", ""), check=name, description=c.get("description", ""),
                    params={**check_defaults.get(name, {}), **(c.get("params") or {})})


def _to_ai_check(c: dict[str, Any]) -> AiCheck:
    return AiCheck(type=c.get("type", ""), prompt_template=c.get("prompt_template", ""),
                   description=c.get("description", ""))
