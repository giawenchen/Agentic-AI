"""
从线上一致结构的参考 Rule 模板克隆出 3 条 Rule（全自动，无需再录屏）。

模板来源：queryRuleGroupList 中「Shallow Engagement_Minimal…」的 3 条 Rule（HAR）。
仅替换 policy code、名称、Owner 等变量，结构与分支与线上完全相同。
"""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

_DEFAULT_TEMPLATE = (
    Path(__file__).resolve().parents[2] / "templates" / "shallow_engagement_852ea79f.json"
)

_ID_KEYS = frozenset(
    {
        "RuleID",
        "RuleKey",
        "RuleGroupID",
        "RuleGroupKey",
        "CreateTimeTs",
        "UpdateTimeTs",
        "UpdatersEmail",
        "VersionCode",
        "ActionBranchRuleID",
        "BranchRuleID",
    }
)


def load_reference_template(path: Path | None = None) -> dict[str, Any]:
    p = path or _DEFAULT_TEMPLATE
    return json.loads(p.read_text(encoding="utf-8"))


def strip_ids(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: strip_ids(v) for k, v in obj.items() if k not in _ID_KEYS}
    if isinstance(obj, list):
        return [strip_ids(x) for x in obj]
    return obj


def _deep_replace_str(obj: Any, old: str, new: str) -> Any:
    if isinstance(obj, str):
        return obj.replace(old, new)
    if isinstance(obj, dict):
        return {k: _deep_replace_str(v, old, new) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_deep_replace_str(x, old, new) for x in obj]
    return obj


def _normalize_branch_owners(rule: dict[str, Any], owner_email: str) -> None:
    branches = (rule.get("Action") or {}).get("ActionBranchRules") or []
    for br in branches:
        oe = br.get("OwnerEmail")
        if isinstance(oe, str):
            try:
                parsed = json.loads(oe)
                br["OwnerEmail"] = parsed if isinstance(parsed, list) else [owner_email]
            except json.JSONDecodeError:
                br["OwnerEmail"] = [owner_email]
        elif not isinstance(oe, list):
            br["OwnerEmail"] = [owner_email]
        else:
            br["OwnerEmail"] = [owner_email]


def _patch_main_threshold(rule: dict[str, Any], params: dict[str, str]) -> None:
    """按 rule 名称更新第 3 条主条件阈值（与 case 参数一致）。"""
    name = (rule.get("RuleName") or "").lower()
    cl = rule.get("ConditionList")
    if not isinstance(cl, list) or len(cl) < 3:
        return
    third = cl[2]
    if not isinstance(third, dict):
        return
    fc = str(third.get("FeatureCode") or "")
    if "account_eco_enforce_cnt_room_level" not in fc:
        return
    if name.startswith("room_punish strict"):
        third["OperatorCode"] = ">="
        third["Value"] = str(params.get("room_strict", "2"))
    elif name.startswith("account_punish"):
        third["OperatorCode"] = ">="
        third["Value"] = str(params.get("account_threshold", "4"))
    elif name.startswith("room_punish"):
        third["OperatorCode"] = "<="
        third["Value"] = str(params.get("room_first", "1"))


_CREATE_STRIP = frozenset(
    {
        "RuleID",
        "RuleKey",
        "RuleStatus",
        "ParentRuleID",
        "SourceCanvasID",
        "Tags",
        "CreateTimeTs",
        "UpdateTimeTs",
        "UpdatersEmail",
        "VersionCode",
    }
)


def prepare_rule_for_create(rule: dict[str, Any]) -> dict[str, Any]:
    """
    新建 Rule 时去掉 query 带回的只读字段，并修正 branch Action 结构（与 HAR saveRule 一致）。
  """
    r = deepcopy(rule)
    for k in _CREATE_STRIP:
        r.pop(k, None)
    action = r.get("Action")
    if isinstance(action, dict):
        for br in action.get("ActionBranchRules") or []:
            if not isinstance(br, dict):
                continue
            for k in _CREATE_STRIP:
                br.pop(k, None)
            ba = br.get("Action")
            if isinstance(ba, dict) and ba.get("ActionCode") == "":
                ba.pop("ActionCode", None)
    return r


def clone_three_rules_from_reference(
    params: dict[str, str],
    *,
    template_path: Path | None = None,
) -> list[dict[str, Any]]:
    ref = load_reference_template(template_path)
    src_code = ref["meta"]["source_policy_code"].lower()
    dst_code = params["policy_code"].lower()
    out: list[dict[str, Any]] = []
    for raw in ref["rules"]:
        rule = strip_ids(deepcopy(raw))
        rule = _deep_replace_str(rule, src_code, dst_code)
        # Owner 不在此设置，由 session_context.apply_owner_to_payload 统一注入
        _patch_main_threshold(rule, params)
        # 新建：与 HAR 里单次 saveRule 一致，不带 RuleID/RuleKey
        rule.pop("RuleID", None)
        rule.pop("RuleKey", None)
        out.append(rule)
    return out


def rule_names_for_params(params: dict[str, str]) -> list[str]:
    code = params["policy_code"].lower()
    return [
        f"room_punish {code}",
        f"room_punish strict {code}",
        f"account_punish {code}",
    ]
