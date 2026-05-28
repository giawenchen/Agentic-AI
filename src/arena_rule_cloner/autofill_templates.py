"""
Arena 自动填表模板：默认「Shallow Engagement」= 1 Rule Group + 3 Rules（case 1 / case 2）。
"""

from __future__ import annotations

from typing import Any

# 内置 case 预设（选模板后可一键套用）
CASE_PRESETS: dict[str, dict[str, str]] = {
    "1": {
        "policy_code": "852ea79f",
        "policy_name": "Shallow Engagement_Minimal or Aimless Movement",
        "group_name": "Shallow Engagement_Minimal or Aimless Movement",
    },
    "2": {
        "policy_code": "f760c891",
        "policy_name": "Shallow Engagement_Physical Absence",
        "group_name": "Shallow Engagement_Physical Absence",
    },
}


def get_shallow_engagement_template() -> dict[str, Any]:
    return {
        "key": "shallow",
        "name": "Shallow Engagement（1 Group + 3 Rules）",
        "description": "room_punish / room_punish strict / account_punish（默认 case 1）",
        "variables": [
            {"key": "x_kaniid", "label": "x-kaniid（默认 1316）", "default": "1316"},
            {"key": "x_region", "label": "x-region（默认 SG）", "default": "SG"},
            {"key": "x_kaniregionkey", "label": "x-kaniregionkey（默认 Arena_SG）", "default": "Arena_SG"},
            {"key": "x_appid", "label": "x-appid（默认 1180）", "default": "1180"},
            {"key": "x_biz_id", "label": "x-biz-id（默认 1180）", "default": "1180"},
            {
                "key": "x_business_url",
                "label": "x-business-url（默认 strategyDetail）",
                "default": "https://arena.tiktok-row.net/treco/idsp/issueDetectionStrategy/strategyDetail",
            },
            {"key": "x_language", "label": "x-language（默认 en）", "default": "en"},
            {
                "key": "canvas_id",
                "label": "Canvas ID（URL 里 activeCanvasID）",
                "default": "7642352088271162132",
            },
            {
                "key": "group_name",
                "label": "Rule Group 名称",
                "default": "Shallow Engagement_Minimal or Aimless Movement",
            },
            {"key": "policy_code", "label": "Policy Code（8位）", "default": "852ea79f"},
            {
                "key": "policy_name",
                "label": "Policy 显示名（仅说明用）",
                "default": "Shallow Engagement_Minimal or Aimless Movement",
            },
            {"key": "room_first", "label": "Order1 账户7天计数 ≤", "default": "1"},
            {"key": "room_strict", "label": "Order2 账户7天计数 ≥", "default": "2"},
            {"key": "account_threshold", "label": "Order3 账户7天计数 ≥", "default": "4"},
        ],
    }


def get_all_templates() -> dict[str, dict[str, Any]]:
    return {"shallow": get_shallow_engagement_template()}


def select_template() -> dict[str, Any]:
    templates = get_all_templates()
    print("\n可用模板：")
    for key, t in templates.items():
        print(f"  {key}  —  {t['name']}")
    choice = input("\n模板 key（回车=shallow）: ").strip() or "shallow"
    return templates.get(choice, get_shallow_engagement_template())


def collect_parameters(template: dict[str, Any]) -> dict[str, str]:
    """逐项提问；支持先选 case 预设再改字段。"""
    print(f"\n【{template['name']}】")
    print("可选预设： 1 = case1 (852ea79f)   2 = case2 (f760c891)   回车 = 自定义")
    preset = input("选预设 [回车跳过]: ").strip()
    defaults: dict[str, str] = {}
    if preset in CASE_PRESETS:
        defaults = CASE_PRESETS[preset].copy()
        print(f"已加载 case {preset} 默认值，下面可直接回车保留。\n")

    params: dict[str, str] = {}
    print("参数（回车 = 使用方括号内默认值）：")
    print("-" * 50)
    for var in template["variables"]:
        d = defaults.get(var["key"], var["default"])
        val = input(f"  {var['label']}  [{d}]: ").strip() or d
        params[var["key"]] = val
    print("-" * 50)
    return params


def collect_batch_sets(template: dict[str, Any]) -> list[dict[str, str]]:
    """
    批量：先填公共参数，再输入多行 policy_code（可选带 group 后缀）。
    每行格式: policy_code
    或: policy_code|Policy显示名|Group名
    """
    print("\n【批量模式】先填公共参数，再输入多套 policy code。")
    base = collect_parameters(template)
    print("\n请输入 policy code，每行一套，空行结束。")
    print("格式: 852ea79f  或  852ea79f|Policy名|Group名")
    lines: list[str] = []
    while True:
        line = input().strip()
        if not line:
            break
        lines.append(line)
    if not lines:
        return [base]

    sets: list[dict[str, str]] = []
    for line in lines:
        parts = [p.strip() for p in line.split("|")]
        p = dict(base)
        p["policy_code"] = parts[0].lower()
        if len(parts) > 1 and parts[1]:
            p["policy_name"] = parts[1]
        if len(parts) > 2 and parts[2]:
            p["group_name"] = parts[2]
        else:
            # 默认 group 名：在 base 名后加 code
            p["group_name"] = f"{base['group_name']}_{parts[0]}"
        sets.append(p)
    return sets


def generate_rules_config(params: dict[str, str]) -> list[dict[str, Any]]:
    """给人看的 3 条 Rule 摘要（与 reference_clone 一致）。"""
    from .reference_clone import clone_three_rules_from_reference, rule_names_for_params

    rules = clone_three_rules_from_reference(params)
    names = rule_names_for_params(params)
    for rule, name in zip(rules, names):
        rule["RuleName"] = name
    out: list[dict[str, Any]] = []
    for i, r in enumerate(rules, 1):
        out.append(
            {
                "order": i,
                "rule_name": r["RuleName"],
                "conditions": [
                    {
                        "label": c["FeatureCode"],
                        "text": f"{c['OperatorCode']} {c['Value']}",
                    }
                    for c in r["ConditionList"]
                ],
                "actions_hint": f"{len(r['Action']['ActionBranchRules'])} 个 Action 分支",
            }
        )
    return out


def print_rules_guide(rules: list[dict[str, Any]]) -> None:
    print("\n" + "=" * 70)
    print("将创建以下 3 条 Rule（API 自动提交）")
    print("=" * 70)
    for r in rules:
        print(f"\n  Order{r['order']}: {r['rule_name']}")
        for i, c in enumerate(r["conditions"], 1):
            print(f"    {i}. {c['label']}  {c['text']}")
        print(f"    → {r['actions_hint']}")
    print("=" * 70)
