"""
可扩展 Arena 模板（v2）：任意 1 Group + N Rules，支持变量定义与批量渲染。

模板文件：templates/v2/<id>.json
注册表：templates/v2/registry.json
"""

from __future__ import annotations

import json
import re
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from .apply import apply_global_replace
from .reference_clone import prepare_rule_for_create, strip_ids
from .scan import collect_hex_tokens, policy_code_from_fields, scan_body

_TEMPLATE_ROOT = Path(__file__).resolve().parents[2] / "templates" / "v2"
_REGISTRY_FILE = _TEMPLATE_ROOT / "registry.json"

VariableMode = Literal["global_replace", "path"]
_HEX8 = re.compile(r"\b[0-9a-f]{8}\b", re.I)


@dataclass
class TemplateVariable:
    key: str
    label: str
    mode: VariableMode
    anchor: str = ""
    path: str = ""
    default: str = ""
    batch: bool = True

    def to_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "mode": self.mode,
            "anchor": self.anchor,
            "path": self.path,
            "default": self.default,
            "batch": self.batch,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> TemplateVariable:
        return cls(
            key=str(d["key"]),
            label=str(d.get("label") or d["key"]),
            mode=d.get("mode", "global_replace"),
            anchor=str(d.get("anchor") or ""),
            path=str(d.get("path") or ""),
            default=str(d.get("default") or ""),
            batch=bool(d.get("batch", True)),
        )


@dataclass
class FlexTemplate:
    id: str
    display_name: str
    rule_group: dict[str, Any]
    rules: list[dict[str, Any]]
    variables: list[TemplateVariable] = field(default_factory=list)
    defaults: dict[str, str] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)
    version: int = 2

    @property
    def rule_count(self) -> int:
        return len(self.rules)

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "id": self.id,
            "display_name": self.display_name,
            "meta": self.meta,
            "defaults": self.defaults,
            "variables": [v.to_dict() for v in self.variables],
            "rule_group": self.rule_group,
            "rules": self.rules,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> FlexTemplate:
        return cls(
            id=str(d["id"]),
            display_name=str(d.get("display_name") or d["id"]),
            rule_group=d.get("rule_group") or {},
            rules=list(d.get("rules") or []),
            variables=[TemplateVariable.from_dict(x) for x in d.get("variables") or []],
            defaults={str(k): str(v) for k, v in (d.get("defaults") or {}).items()},
            meta=dict(d.get("meta") or {}),
            version=int(d.get("version") or 2),
        )


def templates_dir() -> Path:
    _TEMPLATE_ROOT.mkdir(parents=True, exist_ok=True)
    return _TEMPLATE_ROOT


def list_templates() -> list[dict[str, str]]:
    reg = load_registry()
    out: list[dict[str, str]] = []
    for item in reg.get("templates") or []:
        tid = str(item.get("id") or "")
        path = _TEMPLATE_ROOT / f"{tid}.json"
        if path.is_file():
            out.append(
                {
                    "id": tid,
                    "display_name": str(item.get("display_name") or tid),
                    "path": str(path),
                }
            )
    return out


def load_registry() -> dict[str, Any]:
    if not _REGISTRY_FILE.is_file():
        return {"templates": []}
    return json.loads(_REGISTRY_FILE.read_text(encoding="utf-8"))


def save_registry(entries: list[dict[str, str]]) -> None:
    templates_dir()
    _REGISTRY_FILE.write_text(
        json.dumps({"templates": entries}, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def load_template(template_id: str) -> FlexTemplate:
    path = templates_dir() / f"{template_id}.json"
    if not path.is_file():
        raise FileNotFoundError(f"模板不存在: {path}")
    return FlexTemplate.from_dict(json.loads(path.read_text(encoding="utf-8")))


def sanitize_template_variables(tpl: FlexTemplate) -> list[str]:
    """移除非法 path / owner 相关变量（Owner 由登录用户决定，不入模板）。"""
    warnings: list[str] = []
    clean: list[TemplateVariable] = []
    for v in tpl.variables:
        if v.key == "owner_email" or (v.path and "OwnerEmail" in v.path):
            warnings.append(f"已移除 Owner 变量 {v.key!r}（使用登录邮箱，不从模板复刻）")
            continue
        if v.mode == "path" and v.path and not is_valid_var_path(v.path):
            warnings.append(
                f"已移除无效变量 {v.key!r}: path={v.path!r}（path 不能是邮箱）"
            )
            continue
        clean.append(v)
    tpl.variables = clean
    tpl.defaults.pop("owner_email", None)
    return warnings


def save_template(tpl: FlexTemplate) -> Path:
    for w in sanitize_template_variables(tpl):
        print(f"  ⚠️ {w}")
    templates_dir()
    path = _TEMPLATE_ROOT / f"{tpl.id}.json"
    path.write_text(
        json.dumps(tpl.to_dict(), indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    entries = load_registry().get("templates") or []
    by_id = {str(x["id"]): x for x in entries}
    by_id[tpl.id] = {"id": tpl.id, "display_name": tpl.display_name}
    save_registry(list(by_id.values()))
    return path


_PATH_ROOT_OK = re.compile(r"^(rule_group|rules)(\[\d+\])?(\.|$)")


def is_valid_var_path(path: str) -> bool:
    p = (path or "").strip()
    if not p or "@" in p:
        return False
    return bool(_PATH_ROOT_OK.match(p))


def _parse_dotted_path(path: str) -> tuple[str, ...]:
    """rule_group.RuleGroupName / rules[0].ConditionList[2].Value（按 . 分段，不含邮箱）"""
    parts: list[str] = []
    for seg in path.split("."):
        while seg:
            m = re.match(r"^([^\[]+)(\[(\d+)\])?(.*)$", seg)
            if not m:
                parts.append(seg)
                break
            name, _, idx, rest = m.groups()
            if name:
                parts.append(name)
            if idx is not None:
                parts.append(int(idx))
            seg = rest
    return tuple(parts)


def _set_dotted(obj: dict[str, Any], path: str, value: Any) -> None:
    segs = _parse_dotted_path(path)
    cur: Any = obj
    for seg in segs[:-1]:
        cur = cur[seg]
    cur[segs[-1]] = value


def _get_dotted(obj: dict[str, Any], path: str) -> Any:
    cur: Any = obj
    for seg in _parse_dotted_path(path):
        cur = cur[seg]
    return cur


@dataclass
class RenderedSet:
    group_name: str
    owner_email: str
    rules: list[dict[str, Any]]
    values: dict[str, str]


def render_instance(
    tpl: FlexTemplate,
    values: dict[str, str],
    *,
    owner_email: str,
    target_features: dict[str, Any] | None = None,
) -> RenderedSet:
    merged = {k: v for k, v in {**tpl.defaults, **values}.items() if k != "owner_email"}
    payload = {
        "rule_group": deepcopy(tpl.rule_group),
        "rules": deepcopy(tpl.rules),
    }

    anchor = (tpl.meta.get("anchor_policy_code") or "").lower()
    new_policy = merged.get("policy_code", "").lower()

    # 1) 先应用 path 变量（含 group_name），避免被 policy 全文替换误伤
    for var in tpl.variables:
        if var.key not in merged or var.key == "owner_email":
            continue
        if var.mode != "path" or not var.path:
            continue
        if not is_valid_var_path(var.path) or "OwnerEmail" in var.path:
            continue
        if var.key == "policy_code":
            continue
        try:
            _set_dotted(
                payload,
                var.path,
                _coerce_like(_get_dotted(payload, var.path), merged[var.key]),
            )
        except (KeyError, TypeError, IndexError) as e:
            print(f"  ⚠️ 跳过 path 变量 {var.key!r} ({var.path}): {e}")

    # 2) policy 替换 + 按目标 Canvas 校正 feature 名（room_spam vs room_policy 等）
    if new_policy and anchor and new_policy != anchor:
        from .policy_features import apply_policy_code_change

        logs = apply_policy_code_change(
            payload,
            anchor_policy=anchor,
            new_policy=new_policy,
            target_features=target_features,
        )
        if logs:
            print("  Feature 映射（目标 Canvas）：")
            for line in logs:
                print(line)
    else:
        for var in tpl.variables:
            if var.key == "policy_code" and var.mode == "global_replace" and var.anchor:
                payload = apply_global_replace(payload, var.anchor, merged.get("policy_code", ""))

    from .session_context import apply_owner_to_payload

    apply_owner_to_payload(payload, owner_email)

    rg = payload["rule_group"]
    group_name = str(merged.get("group_name") or "").strip()
    if not group_name:
        group_name = str(rg.get("RuleGroupName") or tpl.defaults.get("group_name") or "")
    rg["RuleGroupName"] = group_name

    rules = [prepare_rule_for_create(r) for r in payload["rules"]]
    return RenderedSet(
        group_name=group_name,
        owner_email=owner_email,
        rules=rules,
        values=merged,
    )


def _coerce_like(current: Any, raw: str) -> Any:
    if isinstance(current, bool):
        return raw.lower() in {"1", "true", "yes", "y", "是"}
    if isinstance(current, int) and raw.isdigit():
        return int(raw)
    if isinstance(current, float):
        try:
            return float(raw)
        except ValueError:
            return raw
    return raw


def suggest_variables(
    tpl: FlexTemplate,
    *,
    policy_code: str | None = None,
) -> list[TemplateVariable]:
    """根据模板内容推荐可批量修改的变量。"""
    suggested: list[TemplateVariable] = []
    code = policy_code or tpl.meta.get("anchor_policy_code") or ""
    if not code:
        fields = scan_body("saveRuleGroup", {"RuleGroup": tpl.rule_group, "CanvasID": "0"})
        if tpl.rules:
            fields.extend(scan_body("saveRule", {"Rule": tpl.rules[0]}))
        code = policy_code_from_fields(fields) or ""
        if not code:
            hexes = collect_hex_tokens(fields)
            code = hexes[0] if hexes else ""

    if code:
        suggested.append(
            TemplateVariable(
                key="policy_code",
                label="Policy Code（全文替换）",
                mode="global_replace",
                anchor=code.lower(),
                default=code.lower(),
            )
        )

    gn = tpl.rule_group.get("RuleGroupName")
    if isinstance(gn, str) and gn:
        suggested.append(
            TemplateVariable(
                key="group_name",
                label="Rule Group 名称",
                mode="path",
                path="rule_group.RuleGroupName",
                default=gn,
            )
        )

    for i, rule in enumerate(tpl.rules):
        name = rule.get("RuleName")
        if isinstance(name, str) and name:
            suggested.append(
                TemplateVariable(
                    key=f"rule_{i}_name",
                    label=f"Rule[{i}] 名称",
                    mode="path",
                    path=f"rules[{i}].RuleName",
                    default=name,
                    batch=False,
                )
            )
    return suggested


def import_from_query_rule_group(
    rg: dict[str, Any],
    *,
    template_id: str,
    display_name: str,
    selected_rules: list[dict[str, Any]] | None = None,
    source_canvas_id: str = "",
) -> FlexTemplate:
    """从 queryRuleGroupList 的单条 RuleGroup 记录生成模板。"""
    raw_rules = selected_rules if selected_rules is not None else list(rg.get("RuleList") or [])
    rules = [strip_ids(r) for r in raw_rules]
    rule_group = strip_ids(
        {
            k: v
            for k, v in rg.items()
            if k
            not in (
                "RuleList",
                "RuleGroupID",
                "RuleGroupKey",
                "CreateTimeTs",
                "UpdateTimeTs",
                "ActiveRuleCount",
                "InActiveRuleCount",
                "RuleGroupStatus",
                "IsReferable",
            )
        }
    )
    tpl = FlexTemplate(
        id=template_id,
        display_name=display_name,
        rule_group=rule_group,
        rules=rules,
        meta={
            "imported_at": datetime.now(timezone.utc).isoformat(),
            "source_group_name": rg.get("RuleGroupName"),
            "source_canvas_id": source_canvas_id,
            "layout": {"rule_groups": 1, "rules_per_group": len(rules)},
        },
    )
    code = ""
    for rule in rules:
        for cond in rule.get("ConditionList") or []:
            if cond.get("FeatureCode") == "detected_policy_codes":
                code = str(cond.get("Value") or "").lower()
                break
        if code:
            break
    if code:
        tpl.meta["anchor_policy_code"] = code
    tpl.variables = suggest_variables(tpl, policy_code=code or None)
    tpl.defaults = {
        "group_name": str(rule_group.get("RuleGroupName") or ""),
        "canvas_node_code": "sentence",
    }
    if code:
        tpl.defaults["policy_code"] = code
    return tpl


def import_from_legacy_file(path: Path, *, template_id: str, display_name: str) -> FlexTemplate:
    raw = json.loads(path.read_text(encoding="utf-8"))
    if "rules" in raw and "rule_group" in raw:
        return FlexTemplate.from_dict(raw)
    # shallow_engagement_852ea79f.json 格式
    rg = {
        "RuleGroupType": 1,
        "HitExecuteMode": 2,
        "OwnerEmail": (raw.get("rules") or [{}])[0].get("OwnerEmail", ""),
        "RuleGroupName": raw.get("meta", {}).get("source_group_name", display_name),
        "IsEnable": True,
    }
    fake = {
        "RuleGroupName": rg["RuleGroupName"],
        "RuleList": raw.get("rules") or [],
        **rg,
    }
    tpl = import_from_query_rule_group(fake, template_id=template_id, display_name=display_name)
    return tpl


def migrate_builtin_template_1() -> Path:
    legacy = Path(__file__).resolve().parents[2] / "templates" / "shallow_engagement_852ea79f.json"
    if not legacy.is_file():
        raise FileNotFoundError(legacy)
    tpl = import_from_legacy_file(
        legacy,
        template_id="template_1_shallow",
        display_name="模版1 — Shallow Engagement（1 Group + 3 Rules）",
    )
  # 常用阈值变量（可选批量）
    tpl.variables.extend(
        [
            TemplateVariable(
                key="room_first",
                label="room_punish 账户7天计数 ≤",
                mode="path",
                path="rules[0].ConditionList[2].Value",
                default="1",
            ),
            TemplateVariable(
                key="room_strict",
                label="room_punish strict 账户7天计数 ≥",
                mode="path",
                path="rules[1].ConditionList[2].Value",
                default="2",
            ),
            TemplateVariable(
                key="account_threshold",
                label="account_punish 账户7天计数 ≥",
                mode="path",
                path="rules[2].ConditionList[2].Value",
                default="4",
            ),
        ]
    )
    return save_template(tpl)
