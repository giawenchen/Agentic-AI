from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Literal

from .paths import JsonPath, format_path

FieldKind = Literal["string", "number", "bool", "other"]
Section = Literal["rule_group", "rule", "other"]

_HEX8 = re.compile(r"\b[0-9a-f]{8}\b", re.I)
_LONG_ID = re.compile(r"^\d{10,}$")


@dataclass(frozen=True)
class EditableField:
    """模板里一个可编辑叶子字段。"""

    root: Literal["saveRuleGroup", "saveRule"]
    path: JsonPath  # 相对 body 根，如 ("Rule", "ConditionList", 0, "Value")
    label: str
    section: Section
    kind: FieldKind
    current: Any
    hint: str = ""

    @property
    def display_path(self) -> str:
        return format_path(self.path, root_label=self.root)


def _section_for_path(path: JsonPath) -> Section:
    if path and path[0] == "RuleGroup":
        return "rule_group"
    if path and path[0] == "Rule":
        return "rule"
    if path and path[0] in {"CanvasID", "CanvasNodeCode", "RuleGroupID"}:
        return "rule_group" if path[0] != "RuleGroupID" else "rule_group"
    return "other"


def _hint_for(path: JsonPath, key: str, value: Any) -> str:
    if key == "FeatureCode" and isinstance(value, str):
        if value == "detected_policy_codes":
            return "策略检测字段名"
        if "policy" in value or "_count_" in value:
            return "特征码（常含 policy id）"
        return "特征码"
    if key == "Value" and isinstance(value, str):
        parent_feature = None
        # path ... ConditionList, i, Value -> look for FeatureCode sibling not available here
        if _HEX8.fullmatch(value):
            return "可能是 policy id / hash"
        if value in {"anchor", "room", "human_review", "machine_review"}:
            return "枚举值（可选列表）"
        return "文本/枚举"
    if key == "OperatorCode":
        return "运算符"
    if key == "RuleGroupName":
        return "Rule Group 名称"
    if key == "RuleName":
        return "Rule 名称"
    if key in {"CanvasID", "RuleGroupID"}:
        return "平台 ID（一般保持不变）"
    if key == "OwnerEmail":
        return "负责人邮箱"
    if key == "CalculateExpression":
        return "逻辑表达式"
    return ""


def _kind_of(value: Any) -> FieldKind:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return "number"
    if isinstance(value, str):
        return "string"
    return "other"


def _walk(
    obj: Any,
    path: JsonPath,
    root: Literal["saveRuleGroup", "saveRule"],
    out: list[EditableField],
) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                _walk(v, path + (k,), root, out)
            else:
                if v is None or isinstance(v, (str, int, float, bool)):
                    sec = _section_for_path(path + (k,))
                    out.append(
                        EditableField(
                            root=root,
                            path=path + (k,),
                            label=str(k),
                            section=sec,
                            kind=_kind_of(v),
                            current=v,
                            hint=_hint_for(path + (k,), k, v),
                        )
                    )
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            _walk(item, path + (i,), root, out)


def scan_body(root: Literal["saveRuleGroup", "saveRule"], body: dict[str, Any]) -> list[EditableField]:
    fields: list[EditableField] = []
    _walk(body, (), root, fields)
    return fields


def scan_template(
    save_rule_group_body: dict[str, Any] | None,
    save_rule_body: dict[str, Any] | None,
) -> list[EditableField]:
    out: list[EditableField] = []
    if save_rule_group_body:
        out.extend(scan_body("saveRuleGroup", save_rule_group_body))
    if save_rule_body:
        out.extend(scan_body("saveRule", save_rule_body))
    return out


def collect_hex_tokens(fields: list[EditableField]) -> list[str]:
    seen: set[str] = set()
    tokens: list[str] = []
    for f in fields:
        if isinstance(f.current, str):
            for m in _HEX8.findall(f.current):
                low = m.lower()
                if low not in seen:
                    seen.add(low)
                    tokens.append(low)
    return tokens


def policy_code_from_fields(fields: list[EditableField]) -> str | None:
    for f in fields:
        if f.label != "FeatureCode" or f.current != "detected_policy_codes":
            continue
        cond_item_path = f.path[:-1]
        for g in fields:
            if g.label == "Value" and g.path[:-1] == cond_item_path and isinstance(g.current, str):
                return g.current.lower()
    return None


def known_choices(fields: list[EditableField], field: EditableField) -> list[str] | None:
    """若字段在模板里只有少量固定取值，返回可选列表。"""
    if field.kind == "bool":
        return ["true", "false"]
    if field.label == "OperatorCode":
        vals = sorted({str(x.current) for x in fields if x.label == "OperatorCode" and isinstance(x.current, str)})
        return vals or None
    if field.label == "Value" and field.kind == "string":
        vals = sorted({str(x.current) for x in fields if x.label == field.label and isinstance(x.current, str)})
        if 1 < len(vals) <= 8:
            return vals
    return None
