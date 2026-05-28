"""
在已登录的 Arena 页面上下文中调用 saveRuleGroup / saveRule API。
"""

from __future__ import annotations

import time
from typing import Any

API_BASE = "https://arena.tiktok-row.net/api/arena/treco/idsp"
SAVE_RULE_GROUP = f"{API_BASE}/saveRuleGroup"
SAVE_RULE = f"{API_BASE}/saveRule"
QUERY_RULE_GROUP_LIST = f"{API_BASE}/queryRuleGroupList"
CHECK_EXPRESSION = f"{API_BASE}/checkExpression"


def _default_headers(meta: dict[str, Any] | None) -> dict[str, str]:
    meta = meta or {}
    h: dict[str, str] = {
        "accept": "application/json, text/plain, */*",
        "content-type": "application/json",
    }
    for k in [
        "x-appid",
        "x-biz-id",
        "x-business-url",
        "x-kaniid",
        "x-kaniregionkey",
        "x-language",
        "x-region",
    ]:
        v = meta.get(k) or meta.get(k.replace("-", "_"))
        if v:
            h[k] = str(v)
    return h


def _post_json(page: Any, url: str, body: dict[str, Any], meta: dict[str, Any] | None = None) -> dict[str, Any]:
    result = page.evaluate(
        """async ({ url, body, headers }) => {
            const res = await fetch(url, {
                method: 'POST',
                headers,
                body: JSON.stringify(body),
                credentials: 'include',
            });
            const text = await res.text();
            let json = null;
            try { json = JSON.parse(text); } catch (e) {}
            return { ok: res.ok, status: res.status, json, text: text.slice(0, 800) };
        }""",
        {"url": url, "body": body, "headers": _default_headers(meta)},
    )
    if not result.get("ok"):
        raise RuntimeError(f"HTTP {result.get('status')}: {result.get('text')}")
    data = result.get("json") or {}
    if data.get("status_code", 0) != 0:
        raise RuntimeError(f"API 错误: {data.get('status_msg') or data.get('message')} {data}")
    return data


def save_rule_group(page: Any, body: dict[str, Any], meta: dict[str, Any] | None = None) -> tuple[str, str]:
    data = _post_json(page, SAVE_RULE_GROUP, body, meta)
    d = data.get("data") or {}
    rg_id = d.get("RuleGroupID")
    rg_key = d.get("RuleGroupKey")
    if not rg_id:
        raise RuntimeError(f"未返回 RuleGroupID: {data}")
    return str(rg_id), str(rg_key or "")


def save_rule(page: Any, body: dict[str, Any], meta: dict[str, Any] | None = None) -> dict[str, str]:
    data = _post_json(page, SAVE_RULE, body, meta)
    d = data.get("data") or {}
    rule_id = d.get("RuleID")
    if not rule_id:
        raise RuntimeError(f"saveRule 未返回 RuleID: {data}")
    return {
        "rule_id": str(rule_id),
        "rule_key": str(d.get("RuleKey") or ""),
        "rule_group_id": str(d.get("RuleGroupID") or body.get("RuleGroupID") or ""),
        "rule_group_key": str(d.get("RuleGroupKey") or body.get("RuleGroupKey") or ""),
    }


def _find_rule_group(
    groups: list[dict[str, Any]],
    *,
    rule_group_id: str,
    rule_group_key: str | None = None,
    group_name: str | None = None,
) -> dict[str, Any] | None:
    for rg in groups:
        if str(rg.get("RuleGroupID")) == str(rule_group_id):
            return rg
    if rule_group_key:
        for rg in groups:
            if str(rg.get("RuleGroupKey")) == str(rule_group_key):
                return rg
    if group_name:
        for rg in groups:
            if rg.get("RuleGroupName") == group_name:
                return rg
    return None


def get_rule_group_stats(
    page: Any,
    *,
    canvas_id: str,
    rule_group_id: str,
    rule_group_key: str | None = None,
    group_name: str | None = None,
    meta: dict[str, Any] | None = None,
    canvas_node_code: str = "sentence",
) -> dict[str, Any]:
    """
    查询分组内 Rule 数量。
    注意：新建 Group 的 RuleList 可能为空（HAR 中亦如此），以 InActiveRuleCount 为准。
    """
    body = {
        "CanvasNodeCode": canvas_node_code,
        "CanvasID": canvas_id,
        "RuleGroupStatus": [],
    }
    data = _post_json(page, QUERY_RULE_GROUP_LIST, body, meta)
    groups = (data.get("data") or {}).get("RuleGroupList") or []
    rg = _find_rule_group(
        groups,
        rule_group_id=rule_group_id,
        rule_group_key=rule_group_key,
        group_name=group_name,
    )
    if not rg:
        return {
            "found": False,
            "inactive": 0,
            "active": 0,
            "listed": 0,
            "estimated": 0,
            "names": [],
        }
    names = [str(r.get("RuleName") or "") for r in rg.get("RuleList") or []]
    inactive = int(rg.get("InActiveRuleCount") or 0)
    active = int(rg.get("ActiveRuleCount") or 0)
    listed = len(names)
    return {
        "found": True,
        "inactive": inactive,
        "active": active,
        "listed": listed,
        "estimated": max(inactive + active, listed),
        "names": names,
        "rule_group_id": str(rg.get("RuleGroupID") or ""),
        "rule_group_key": str(rg.get("RuleGroupKey") or ""),
    }


def query_rules_in_group(
    page: Any,
    *,
    canvas_id: str,
    rule_group_id: str,
    meta: dict[str, Any] | None = None,
    canvas_node_code: str = "sentence",
    rule_group_key: str | None = None,
    group_name: str | None = None,
) -> list[str]:
    stats = get_rule_group_stats(
        page,
        canvas_id=canvas_id,
        rule_group_id=rule_group_id,
        rule_group_key=rule_group_key,
        group_name=group_name,
        meta=meta,
        canvas_node_code=canvas_node_code,
    )
    return stats["names"]


def query_all_rule_groups(
    page: Any,
    *,
    canvas_id: str,
    meta: dict[str, Any] | None = None,
    canvas_node_code: str = "sentence",
) -> list[dict[str, Any]]:
    """拉取当前 Canvas 下全部 Rule Group（含 RuleList，若有）。"""
    body = {
        "CanvasNodeCode": canvas_node_code,
        "CanvasID": canvas_id,
        "RuleGroupStatus": [],
    }
    data = _post_json(page, QUERY_RULE_GROUP_LIST, body, meta)
    return list((data.get("data") or {}).get("RuleGroupList") or [])


def fetch_rule_group_by_name(
    page: Any,
    *,
    canvas_id: str,
    group_name: str,
    meta: dict[str, Any] | None = None,
    canvas_node_code: str = "sentence",
) -> dict[str, Any] | None:
    body = {
        "CanvasNodeCode": canvas_node_code,
        "CanvasID": canvas_id,
        "RuleGroupStatus": [],
    }
    data = _post_json(page, QUERY_RULE_GROUP_LIST, body, meta)
    for rg in (data.get("data") or {}).get("RuleGroupList") or []:
        if rg.get("RuleGroupName") == group_name:
            return rg
    return None


def list_rule_group_names(
    page: Any,
    *,
    canvas_id: str,
    meta: dict[str, Any] | None = None,
    canvas_node_code: str = "sentence",
) -> list[str]:
    body = {
        "CanvasNodeCode": canvas_node_code,
        "CanvasID": canvas_id,
        "RuleGroupStatus": [],
    }
    data = _post_json(page, QUERY_RULE_GROUP_LIST, body, meta)
    return [
        str(rg.get("RuleGroupName") or "")
        for rg in (data.get("data") or {}).get("RuleGroupList") or []
        if rg.get("RuleGroupName")
    ]


def check_rule_features(
    page: Any,
    rule: dict[str, Any],
    *,
    meta: dict[str, Any] | None = None,
) -> None:
    """创建前校验 ConditionList 中的 feature 是否存在。"""
    for cl in rule.get("ConditionList") or []:
        body = {
            "Expression": rule.get("CalculateExpression") or "1",
            "ConditionList": [cl],
        }
        if len(rule.get("ConditionList") or []) > 1:
            body = {
                "Expression": rule.get("CalculateExpression") or "1",
                "ConditionList": rule.get("ConditionList"),
            }
            _post_json(page, CHECK_EXPRESSION, body, meta)
            return
        _post_json(page, CHECK_EXPRESSION, body, meta)


def validate_rules_features(
    page: Any,
    rules: list[dict[str, Any]],
    *,
    meta: dict[str, Any] | None = None,
) -> None:
    for i, rule in enumerate(rules, 1):
        try:
            body = {
                "Expression": rule.get("CalculateExpression") or "1",
                "ConditionList": rule.get("ConditionList") or [],
            }
            _post_json(page, CHECK_EXPRESSION, body, meta)
        except Exception as e:
            raise RuntimeError(f"Rule {i}「{rule.get('RuleName')}」条件校验失败: {e}") from e


def create_rule_group_and_rules(
    page: Any,
    *,
    canvas_id: str,
    group_name: str,
    owner_email: str,
    rules: list[dict[str, Any]],
    prepare_rule: Any,
    meta: dict[str, Any] | None = None,
    canvas_node_code: str = "sentence",
    pause_sec: float = 1.0,
) -> tuple[str, list[dict[str, str]]]:
    from arena_rule_cloner.rule_builder import build_save_rule_group_payload, build_save_rule_payload

    rg_body = build_save_rule_group_payload(
        canvas_id=canvas_id,
        group_name=group_name,
        owner_email=owner_email,
        canvas_node_code=canvas_node_code,
    )
    rg_id, rg_key = save_rule_group(page, rg_body, meta)
    created: list[dict[str, str]] = []
    current_rg_id = rg_id
    current_rg_key = rg_key

    for i, rule in enumerate(rules, 1):
        clean = prepare_rule(rule)
        body = build_save_rule_payload(
            canvas_id=canvas_id,
            canvas_node_code=canvas_node_code,
            rule_group_id=current_rg_id,
            rule_group_key=current_rg_key or None,
            rule=clean,
        )
        result = save_rule(page, body, meta)
        created.append(result)
        if result.get("rule_group_id"):
            current_rg_id = result["rule_group_id"]
        if result.get("rule_group_key"):
            current_rg_key = result["rule_group_key"]

        time.sleep(pause_sec)
        stats = get_rule_group_stats(
            page,
            canvas_id=canvas_id,
            rule_group_id=current_rg_id,
            rule_group_key=current_rg_key,
            group_name=group_name,
            meta=meta,
        )
        est = stats["estimated"]
        print(
            f"   第 {i} 条 saveRule OK → RuleID={result['rule_id']}"
            f" | 查询估计条数={est} (inactive={stats['inactive']}, listed={stats['listed']})"
        )
        if est < i:
            print(
                "   ⚠️ 列表 API 可能尚未刷新（新建 Group 的 RuleList 常为空），"
                "继续创建下一条…"
            )

    return current_rg_id, created


def create_rule_group_and_three_rules(
    page: Any,
    *,
    canvas_id: str,
    group_name: str,
    owner_email: str,
    rules: list[dict[str, Any]],
    prepare_rule: Any,
    meta: dict[str, Any] | None = None,
    canvas_node_code: str = "sentence",
    pause_sec: float = 1.0,
) -> tuple[str, list[dict[str, str]]]:
    return create_rule_group_and_rules(
        page,
        canvas_id=canvas_id,
        group_name=group_name,
        owner_email=owner_email,
        rules=rules,
        prepare_rule=prepare_rule,
        meta=meta,
        canvas_node_code=canvas_node_code,
        pause_sec=pause_sec,
    )


def try_save_rules_via_group_batch(
    page: Any,
    *,
    canvas_id: str,
    rule_group_id: str,
    owner_email: str,
    rules: list[dict[str, Any]],
    meta: dict[str, Any] | None = None,
    canvas_node_code: str = "sentence",
) -> dict[str, Any]:
    body = {
        "CanvasID": canvas_id,
        "CanvasNodeCode": canvas_node_code,
        "RuleGroup": {
            "RuleGroupID": rule_group_id,
            "RuleGroupType": 1,
            "HitExecuteMode": 2,
            "OwnerEmail": owner_email,
            "IsEnable": True,
        },
        "RuleList": rules,
    }
    return _post_json(page, SAVE_RULE_GROUP, body, meta)
