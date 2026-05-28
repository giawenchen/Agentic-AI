from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class TransformSpec:
    rule_group_name: str | None = None
    rule_name: str | None = None
    detected_policy_code: str | None = None
    replaces: tuple[tuple[str, str], ...] = ()


def _replace_in_value(v: Any, replaces: tuple[tuple[str, str], ...]) -> Any:
    if not replaces:
        return v
    if isinstance(v, str):
        for old, new in replaces:
            v = v.replace(old, new)
        return v
    return v


def deep_replace(obj: Any, replaces: tuple[tuple[str, str], ...]) -> Any:
    if isinstance(obj, dict):
        return {k: deep_replace(_replace_in_value(v, replaces), replaces) for k, v in obj.items()}
    if isinstance(obj, list):
        return [deep_replace(_replace_in_value(v, replaces), replaces) for v in obj]
    return _replace_in_value(obj, replaces)


def apply_save_rule_group_transform(body: dict[str, Any], spec: TransformSpec) -> dict[str, Any]:
    out = deepcopy(body)
    out = deep_replace(out, spec.replaces)
    if spec.rule_group_name:
        rg = out.get("RuleGroup")
        if isinstance(rg, dict):
            rg["RuleGroupName"] = spec.rule_group_name
    return out


def apply_save_rule_transform(body: dict[str, Any], spec: TransformSpec) -> dict[str, Any]:
    out = deepcopy(body)
    out = deep_replace(out, spec.replaces)

    rule = out.get("Rule")
    if isinstance(rule, dict):
        if spec.rule_name is not None:
            rule["RuleName"] = spec.rule_name

        if spec.detected_policy_code is not None:
            cl = rule.get("ConditionList")
            if isinstance(cl, list):
                for cond in cl:
                    if (
                        isinstance(cond, dict)
                        and cond.get("FeatureCode") == "detected_policy_codes"
                        and cond.get("OperatorCode") == "contains"
                    ):
                        cond["Value"] = spec.detected_policy_code
    return out

