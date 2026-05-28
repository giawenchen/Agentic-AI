"""
根据 Shallow Engagement 默认模板（1 Rule Group + 3 Rules）生成 saveRule 请求体。

结构来源：Arena queryRuleGroupList 中
「Shallow Engagement_Minimal or Aimless Movement」/ 852ea79f（与用户 case 1 一致）。
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def _cond(feature: str, op: str, value: str | int) -> dict[str, Any]:
    return {"FeatureCode": feature, "OperatorCode": op, "Value": str(value)}


def _branch(
    conditions: list[dict[str, Any]],
    expression: str,
    sentence_code: str,
    sentence_name: str,
    action_param: dict[str, str],
    owner_email: str,
) -> dict[str, Any]:
    return {
        "IsEnable": True,
        "OwnerEmail": [owner_email],
        "ActiveMode": 1,
        "HitExecuteMode": 2,
        "RuleType": 1,
        "RuleName": "",
        "CalculateExpression": expression,
        "ConditionList": conditions,
        "Action": {
            "SentenceActions": [{"Code": sentence_code, "Name": sentence_name}],
            "ActionParam": action_param,
        },
    }


def _rule_shell(
    *,
    rule_name: str,
    conditions: list[dict[str, Any]],
    expression: str,
    branches: list[dict[str, Any]],
    owner_email: str,
    action_param: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if action_param is None:
        action_param = {
            "punish_reason_id": "8101",
            "punish_reason_starling_key": "ttlive_LMGPolicy_lowQualityContent",
            "tags": '["sentence"]',
        }
    return {
        "IsEnable": True,
        "OwnerEmail": owner_email,
        "ActiveMode": 1,
        "HitExecuteMode": 2,
        "RuleType": 0,
        "RuleStatus": 1,
        "ParentRuleID": "0",
        "SourceCanvasID": "0",
        "RuleName": rule_name,
        "CalculateExpression": expression,
        "ConditionList": conditions,
        "Tags": [],
        "Action": {
            "ActionCode": "sentence",
            "ActionParam": action_param,
            "ActionBranchRules": branches,
        },
    }


def build_three_rules(params: dict[str, str]) -> list[dict[str, Any]]:
    """
    返回 3 个 Rule 对象（可直接放入 saveRule 的 Rule 字段）。
    params 需要: policy_code, room_first, room_strict, account_threshold, owner_email
    """
    code = params["policy_code"].lower()
    owner = params.get("owner_email") or "jiawenchen@bytedance.com"
    r1 = params["room_first"]
    r2 = params["room_strict"]
    acc = params["account_threshold"]

    eco = f"account_eco_enforce_cnt_room_level_{code}_7_day"
    room_cnt = f"room_policy_detected_count_{code}"

    main_conds = [
        _cond("detected_policy_codes", "contains", code),
        _cond("sentence_target", "=", "anchor"),  # UI 显示 Room，API 值为 anchor
        None,
    ]

    # --- Rule 1: room_punish ---
    c1 = deepcopy(main_conds)
    c1[2] = _cond(eco, "<=", r1)
    rule1 = _rule_shell(
        rule_name=f"room_punish {code}",
        conditions=c1,
        expression="1 && 2 && 3",
        owner_email=owner,
        branches=[
            _branch(
                [_cond(room_cnt, "=", "1"), _cond("review_source", "=", "human_review")],
                "1 && 2",
                "gift_warn",
                "[Room]gift warn",
                {
                    "perception_code": "TRECO_Warning_Host_Gift",
                    "punish_reason_id": "101005",
                    "punish_reason_starling_key": "ttlive_rulesGuidance_engageInteraction_reason_merge",
                    "source": "Eco_Governance",
                    "sub_source_id": "101000",
                },
                owner,
            ),
            _branch(
                [_cond(room_cnt, ">=", "2"), _cond("review_source", "=", "human_review")],
                "1 && 2",
                "gift",
                "[Room]gift ban",
                {
                    "perception_code": "LMG_Merge_WholeLIVEGiftBan_Host",
                    "punish_reason_id": "101005",
                    "punish_reason_starling_key": "ttlive_rulesGuidance_engageInteraction_reason_merge",
                    "source": "Eco_Governance",
                    "sub_source_id": "101000",
                },
                owner,
            ),
        ],
    )

    # --- Rule 2: room_punish strict ---
    c2 = deepcopy(main_conds)
    c2[2] = _cond(eco, ">=", r2)
    rule2 = _rule_shell(
        rule_name=f"room_punish strict {code}",
        conditions=c2,
        expression="1 && 2 && 3",
        owner_email=owner,
        branches=[
            _branch(
                [_cond(room_cnt, ">=", "1"), _cond("review_source", "=", "human_review")],
                "1 && 2",
                "gift",
                "[Room]gift ban",
                {
                    "perception_code": "LMG_Merge_WholeLIVEGiftBan_Host",
                    "punish_reason_id": "101005",
                    "punish_reason_starling_key": "ttlive_rulesGuidance_engageInteraction_reason_merge",
                    "source": "Eco_Governance",
                    "sub_source_id": "101000",
                },
                owner,
            ),
            _branch(
                [_cond(room_cnt, ">=", "1"), _cond("review_source", "=", "machine_review")],
                "1 && 2",
                "gift",
                "[Room]gift ban",
                {
                    "perception_code": "LMG_Merge_WholeLIVEGiftBan_Host",
                    "punish_reason_id": "101104",
                    "punish_reason_starling_key": "ttlive_rulesGuidance_engageInteraction_reason_merge",
                    "source": "Eco_Governance",
                    "sub_source_id": "101100",
                },
                owner,
            ),
        ],
    )

    # --- Rule 3: account_punish ---
    c3 = deepcopy(main_conds)
    c3[2] = _cond(eco, ">=", acc)
    rule3 = _rule_shell(
        rule_name=f"account_punish {code}",
        conditions=c3,
        expression="1&&2&&3",
        owner_email=owner,
        action_param={"punish_reason_id": "8103", "tags": '["sentence"]'},
        branches=[
            _branch(
                [_cond(room_cnt, "=", "0")],
                "1",
                "account_7d",
                "[Account]gift ban 7 days",
                {
                    "perception_code": "LMG_Merge_AccountWholeLIVEGiftBan_Host",
                    "punish_reason_id": "101204",
                    "punish_reason_starling_key": "ttlive_rulesGuidance_engageInteraction_reason_merge ",
                    "source": "Eco_Governance",
                    "sub_source_id": "101200",
                },
                owner,
            ),
            _branch(
                [_cond(room_cnt, ">=", "1")],
                "1",
                "account_14d",
                "[Account]gift ban 14 days",
                {
                    "perception_code": "LMG_Merge_AccountWholeLIVEGiftBan_Host",
                    "punish_reason_id": "101204",
                    "punish_reason_starling_key": "ttlive_rulesGuidance_engageInteraction_reason_merge",
                    "source": "Eco_Governance",
                    "sub_source_id": "101200",
                },
                owner,
            ),
        ],
    )

    return [rule1, rule2, rule3]


def build_save_rule_payload(
    *,
    canvas_id: str,
    rule_group_id: str,
    rule: dict[str, Any],
    canvas_node_code: str = "sentence",
    rule_group_key: str | None = None,
) -> dict[str, Any]:
    body: dict[str, Any] = {
        "CanvasID": canvas_id,
        "CanvasNodeCode": canvas_node_code,
        "RuleGroupID": rule_group_id,
        "Rule": rule,
        "ModifiedActionBranchRuleIDList": [],
    }
    if rule_group_key:
        body["RuleGroupKey"] = rule_group_key
    return body


def build_save_rule_group_payload(
    *,
    canvas_id: str,
    group_name: str,
    owner_email: str,
    canvas_node_code: str = "sentence",
) -> dict[str, Any]:
    return {
        "RuleGroup": {
            "RuleGroupType": 1,
            "HitExecuteMode": 2,
            "OwnerEmail": owner_email,
            "RuleGroupName": group_name,
            "IsEnable": True,
        },
        "CanvasNodeCode": canvas_node_code,
        "CanvasID": canvas_id,
    }
