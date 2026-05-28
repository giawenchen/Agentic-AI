"""
Policy / FeatureCode 映射：换 policy 时对齐目标 Canvas 上真实存在的 feature 名。
"""

from __future__ import annotations

import re
from copy import deepcopy
from typing import Any, Iterator

_ROOM_COUNT = re.compile(
    r"^room_(?:spam_)?policy_detected_count_[0-9a-f]{8}$", re.I
)
_ECO_ROOM = re.compile(
    r"^account_eco_enforce_cnt_room_level_[0-9a-f]{8}_\d+_day$", re.I
)


def iter_condition_lists(obj: Any) -> Iterator[list[dict[str, Any]]]:
    if isinstance(obj, dict):
        if "ConditionList" in obj and isinstance(obj["ConditionList"], list):
            yield obj["ConditionList"]
        for v in obj.values():
            yield from iter_condition_lists(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from iter_condition_lists(item)


def iter_feature_codes(obj: Any) -> Iterator[str]:
    for cl in iter_condition_lists(obj):
        for cond in cl:
            if isinstance(cond, dict):
                fc = cond.get("FeatureCode")
                if isinstance(fc, str) and fc:
                    yield fc


def set_feature_code(obj: Any, old_fc: str, new_fc: str) -> None:
    for cl in iter_condition_lists(obj):
        for cond in cl:
            if isinstance(cond, dict) and cond.get("FeatureCode") == old_fc:
                cond["FeatureCode"] = new_fc


def collect_feature_codes_from_canvas_groups(
    groups: list[dict[str, Any]], policy_code: str
) -> set[str]:
    code = policy_code.lower()
    found: set[str] = set()
    for rg in groups:
        for rule in rg.get("RuleList") or []:
            for fc in iter_feature_codes(rule):
                if code in fc.lower():
                    found.add(fc)
    return found


def pick_room_count_feature(codes: set[str], policy_code: str) -> str | None:
    code = policy_code.lower()
    for fc in sorted(codes):
        if _ROOM_COUNT.match(fc) and fc.lower().endswith(code):
            return fc
    for fc in sorted(codes):
        if "room" in fc.lower() and "detected_count" in fc.lower() and code in fc.lower():
            return fc
    return None


def pick_eco_room_feature(codes: set[str], policy_code: str) -> str | None:
    code = policy_code.lower()
    for fc in sorted(codes):
        if _ECO_ROOM.match(fc) and code in fc.lower():
            return fc
    for fc in sorted(codes):
        if "account_eco_enforce_cnt_room_level" in fc and code in fc.lower():
            return fc
    return None


def discover_features_for_policy(
    groups: list[dict[str, Any]], policy_code: str
) -> dict[str, Any]:
    codes = collect_feature_codes_from_canvas_groups(groups, policy_code)
    return {
        "room_count": pick_room_count_feature(codes, policy_code),
        "eco_room_level": pick_eco_room_feature(codes, policy_code),
        "_all_codes": sorted(codes),
    }


def _template_room_features(payload: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for fc in iter_feature_codes(payload):
        if "room" in fc.lower() and "detected_count" in fc.lower():
            out.append(fc)
    return list(dict.fromkeys(out))


def _template_eco_features(payload: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for fc in iter_feature_codes(payload):
        if "account_eco_enforce_cnt_room_level" in fc:
            out.append(fc)
    return list(dict.fromkeys(out))


def align_features_to_target_canvas(
    payload: dict[str, Any],
    *,
    anchor_policy: str,
    new_policy: str,
    target_features: dict[str, Any],
) -> list[str]:
    """
    将模板里带 anchor 的 feature 名改成目标 Canvas 上已存在的命名。
    返回调整说明日志。
    """
    logs: list[str] = []
    new_policy = new_policy.lower()
    anchor_policy = anchor_policy.lower()

    room_target = target_features.get("room_count")
    if isinstance(room_target, str) and room_target:
        for old_fc in _template_room_features(payload):
            if old_fc != room_target:
                set_feature_code(payload, old_fc, room_target)
                logs.append(f"  room 计数特征: {old_fc} → {room_target}")

    eco_target = target_features.get("eco_room_level")
    if isinstance(eco_target, str) and eco_target:
        for old_fc in _template_eco_features(payload):
            if old_fc != eco_target:
                set_feature_code(payload, old_fc, eco_target)
                logs.append(f"  eco 房间特征: {old_fc} → {eco_target}")

    if new_policy == anchor_policy:
        return logs

    # 其余含 anchor 的 feature：替换 policy 子串
    for cl in iter_condition_lists(payload):
        for cond in cl:
            if not isinstance(cond, dict):
                continue
            fc = cond.get("FeatureCode")
            if not isinstance(fc, str) or anchor_policy not in fc.lower():
                continue
            if room_target and fc == room_target:
                continue
            if eco_target and fc == eco_target:
                continue
            if "room" in fc.lower() and "detected_count" in fc.lower():
                continue
            if "account_eco_enforce_cnt_room_level" in fc:
                continue
            new_fc = re.sub(anchor_policy, new_policy, fc, flags=re.I)
            if new_fc != fc:
                cond["FeatureCode"] = new_fc
                logs.append(f"  特征: {fc} → {new_fc}")

    return logs


def apply_policy_code_change(
    payload: dict[str, Any],
    *,
    anchor_policy: str,
    new_policy: str,
    target_features: dict[str, Any] | None = None,
) -> list[str]:
    """先按目标 Canvas 映射 feature 名，再全文替换 policy 子串。"""
    from .apply import apply_global_replace

    out = deepcopy(payload)
    logs = align_features_to_target_canvas(
        out,
        anchor_policy=anchor_policy,
        new_policy=new_policy.lower(),
        target_features=target_features or {},
    )
    if anchor_policy and new_policy and anchor_policy.lower() != new_policy.lower():
        out = apply_global_replace(out, anchor_policy, new_policy.lower())
    payload.clear()
    payload.update(out)
    return logs
