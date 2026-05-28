"""
Browse Rule Groups/Rules from a SOURCE Canvas/Node and save as a template.
"""

from __future__ import annotations

from typing import Any

from .arena_api import query_all_rule_groups
from .flex_template import (
    FlexTemplate,
    TemplateVariable,
    import_from_query_rule_group,
    is_valid_var_path,
    save_template,
)


def _rule_count_hint(rg: dict[str, Any]) -> str:
    listed = len(rg.get("RuleList") or [])
    inactive = int(rg.get("InActiveRuleCount") or 0)
    active = int(rg.get("ActiveRuleCount") or 0)
    est = max(listed, inactive + active)
    if listed:
        return f"{listed} rule(s) (details available)"
    if est:
        return f"~{est} rule(s) (details not expanded; pick another Group)"
    return "0 rule(s)"


def _pick_indices(count: int, prompt: str) -> list[int]:
    raw = input(prompt).strip().lower()
    if not raw or raw in {"all", "a", "*"}:
        return list(range(count))
    out: list[int] = []
    for part in raw.replace("，", ",").split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            lo, hi = int(a.strip()), int(b.strip())
            out.extend(range(lo - 1, hi))
        else:
            out.append(int(part) - 1)
    return sorted({i for i in out if 0 <= i < count})


def import_template_from_source_canvas(
    page: Any,
    source_canvas_id: str,
    *,
    meta: dict[str, Any] | None = None,
    source_node_code: str = "sentence",
) -> FlexTemplate:
    """On SOURCE Canvas/Node: pick a Group → select rules → save template."""
    meta = meta or {}

    print(f"\nReading SOURCE Canvas {source_canvas_id} ...")
    print(f"SOURCE Node: {source_node_code}")
    groups = query_all_rule_groups(
        page, canvas_id=source_canvas_id, canvas_node_code=source_node_code, meta=meta
    )
    if not groups:
        raise RuntimeError("No Rule Groups found under this Canvas/Node.")

    print(f"\nFound {len(groups)} Rule Group(s).")
    kw = input("Filter by name (Enter = all): ").strip().lower()
    shown = [g for g in groups if kw in (g.get("RuleGroupName") or "").lower()] if kw else groups
    shown.sort(key=lambda g: (g.get("RuleGroupName") or ""))

    for i, rg in enumerate(shown, 1):
        name = rg.get("RuleGroupName") or "(未命名)"
        print(f"  {i:2}. {name}")
        print(f"      └ {_rule_count_hint(rg)}")

    pick = int(input("\nChoose a Rule Group index to import as template: ").strip()) - 1
    if pick < 0 or pick >= len(shown):
        raise ValueError("Invalid index")
    rg = shown[pick]
    rg_name = rg.get("RuleGroupName") or ""

    rule_list = list(rg.get("RuleList") or [])
    if not rule_list:
        raise RuntimeError(f"Group '{rg_name}' has empty RuleList. Pick a Group with rule details.")

    print(f"\nRules under Group '{rg_name}' (choose which to include):")
    for i, rule in enumerate(rule_list, 1):
        branches = len((rule.get("Action") or {}).get("ActionBranchRules") or [])
        conds = len(rule.get("ConditionList") or [])
        print(f"  {i}. {rule.get('RuleName', '(no name)')}  —  {conds} conditions, {branches} branches")

    idxs = _pick_indices(
        len(rule_list),
        "Indices (e.g. 1,2,3 or 1-3; Enter = all): ",
    )
    selected = [rule_list[i] for i in idxs]
    print(f"\nWill save {len(selected)} rule(s) into the template.")

    tid = input("Template id (ascii): ").strip()
    if not tid:
        raise ValueError("Template id cannot be empty")
    dname = input(f"Display name [Template — {rg_name}]: ").strip() or f"Template — {rg_name}"

    tpl = import_from_query_rule_group(
        rg,
        template_id=tid,
        display_name=dname,
        selected_rules=selected,
        source_canvas_id=source_canvas_id,
    )
    tpl.meta["import_note"] = (
        f"SOURCE Canvas {source_canvas_id} / Group '{rg_name}' / {len(selected)} rule(s)"
    )

    print("\nSuggested batch variables:")
    for i, v in enumerate(tpl.variables, 1):
        print(f"  {i}. {v.key} — {v.label}")

    customize = input("\nPick batch-variable indices (comma; Enter = keep suggested): ").strip()
    if customize:
        keep = {int(x.strip()) - 1 for x in customize.split(",") if x.strip()}
        tpl.variables = [v for i, v in enumerate(tpl.variables) if i in keep]

    extra = input("Add an extra path var key|label|path (Enter to skip): ").strip()
    if extra:
        k, lbl, p = (extra.split("|", 2) + ["", "", ""])[:3]
        p = p.strip()
        if not is_valid_var_path(p):
            print(
                f"  ⚠️ Invalid path '{p}', ignored. Example: rule_group.RuleGroupName or rules[0].ConditionList[2].Value"
            )
        else:
            tpl.variables.append(
                TemplateVariable(
                    key=k.strip(), label=lbl.strip() or k.strip(), mode="path", path=p
                )
            )

    path = save_template(tpl)
    print(f"\n✅ Template saved: {path}  (1 Group + {tpl.rule_count} Rules)")
    return tpl
