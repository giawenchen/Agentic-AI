from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional


@dataclass
class TemplateBundle:
    name: str
    save_rule_group_url: Optional[str]
    save_rule_group_body: Optional[dict[str, Any]]
    save_rule_url: Optional[str]
    save_rule_body: Optional[dict[str, Any]]


def templates_dir(repo_root: Path) -> Path:
    return repo_root / "templates"


def template_path(repo_root: Path, name: str) -> Path:
    safe = name.strip().replace("/", "_")
    if not safe:
        raise ValueError("模板名不能为空")
    return templates_dir(repo_root) / f"{safe}.json"


def save_template(repo_root: Path, tpl: TemplateBundle) -> Path:
    d = templates_dir(repo_root)
    d.mkdir(parents=True, exist_ok=True)
    p = template_path(repo_root, tpl.name)
    payload = {
        "name": tpl.name,
        "saveRuleGroup": {"url": tpl.save_rule_group_url, "body": tpl.save_rule_group_body},
        "saveRule": {"url": tpl.save_rule_url, "body": tpl.save_rule_body},
    }
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return p


def load_template(repo_root: Path, name: str) -> TemplateBundle:
    p = template_path(repo_root, name)
    raw = json.loads(p.read_text(encoding="utf-8"))
    return TemplateBundle(
        name=raw["name"],
        save_rule_group_url=(raw.get("saveRuleGroup") or {}).get("url"),
        save_rule_group_body=(raw.get("saveRuleGroup") or {}).get("body"),
        save_rule_url=(raw.get("saveRule") or {}).get("url"),
        save_rule_body=(raw.get("saveRule") or {}).get("body"),
    )


def list_templates(repo_root: Path) -> list[str]:
    d = templates_dir(repo_root)
    if not d.exists():
        return []
    return sorted(p.stem for p in d.glob("*.json"))

