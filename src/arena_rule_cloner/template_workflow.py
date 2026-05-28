"""
Template workflow (user-driven):

  1. Pick TARGET Canvas/Node (where new Rule Groups/Rules will be created) and confirm
  2. Main menu: create a new template or use an existing template
  3. When creating a template: optionally switch to SOURCE Canvas/Node and import a reference Group/Rules
  4. After saving: batch-generate with this template, pick another template, or go back
"""

from __future__ import annotations

import json
import time
from typing import Any

from .arena_api import (
    create_rule_group_and_rules,
    get_rule_group_stats,
    query_all_rule_groups,
    validate_rules_features,
)
from .policy_features import discover_features_for_policy
from .canvas_context import (
    pick_source_canvas,
    pick_target_canvas,
    pick_target_node,
    resolve_canvas_id,
    resolve_node_code,
)
from .canvas_template_import import import_template_from_source_canvas
from .flex_template import (
    FlexTemplate,
    TemplateVariable,
    import_from_query_rule_group,
    is_valid_var_path,
    list_templates,
    load_template,
    migrate_builtin_template_1,
    render_instance,
    sanitize_template_variables,
    save_template,
    templates_dir,
)
from .reference_clone import prepare_rule_for_create
from .session_context import AppSession, resolve_owner_email


def _api_meta(params: dict[str, str]) -> dict[str, str]:
    return {
        "x-kaniid": params.get("x_kaniid", "1316"),
        "x-region": params.get("x_region", "SG"),
        "x-kaniregionkey": params.get("x_kaniregionkey", "Arena_SG"),
        "x-appid": params.get("x_appid", "1180"),
        "x-biz-id": params.get("x_biz_id", "1180"),
        "x-business-url": params.get(
            "x_business_url",
            "https://arena.tiktok-row.net/treco/idsp/issueDetectionStrategy/strategyDetail",
        ),
        "x-language": params.get("x_language", "en"),
    }


def ensure_template_1() -> None:
    if not (templates_dir() / "template_1_shallow.json").is_file():
        print("Generating built-in Template #1 ...")
        migrate_builtin_template_1()


def _choose_template(preselect_id: str | None = None) -> FlexTemplate:
    ensure_template_1()
    items = list_templates()
    if not items:
        raise RuntimeError("No templates found. Create a template first.")
    if preselect_id:
        for t in items:
            if t["id"] == preselect_id:
                tpl = load_template(preselect_id)
                sanitize_template_variables(tpl)
                return tpl
    print("\nAvailable templates:")
    for i, t in enumerate(items, 1):
        tpl = load_template(t["id"])
        print(f"  {i}. {t['display_name']}  (id={t['id']}, {tpl.rule_count} Rules)")
    raw = input("\nChoose template index: ").strip()
    idx = int(raw) - 1
    tpl = load_template(items[idx]["id"])
    for w in sanitize_template_variables(tpl):
        print(f"  ⚠️ {w}")
    return tpl


def _choose_variables(tpl: FlexTemplate) -> list[TemplateVariable]:
    print("\nVariables you can batch-edit (everything else is cloned from the template):")
    for i, v in enumerate(tpl.variables, 1):
        extra = f" anchor={v.anchor}" if v.anchor else f" path={v.path}" if v.path else ""
        print(f"  {i}. {v.key} — {v.label}{extra}  [{v.default}]")
    raw = input(
        "\nBatch variables (index or key, comma-separated; Enter = policy_code + group_name): "
    ).strip()
    if not raw:
        keys = {"policy_code", "group_name"}
        return [v for v in tpl.variables if v.key in keys and v.batch]
    parts = [p.strip() for p in raw.replace("，", ",").split(",") if p.strip()]
    # 允许输入 key（例如 group_name）而不是序号
    if all(not p.isdigit() for p in parts):
        wanted = set(parts)
        chosen = [v for v in tpl.variables if v.key in wanted and v.batch]
        if not chosen:
            print("⚠️ No variable key matched. Please use numeric indices.")
        return chosen or [v for v in tpl.variables if v.key in {"policy_code", "group_name"} and v.batch]

    idxs: set[int] = set()
    for p in parts:
        if p.isdigit():
            idxs.add(int(p) - 1)
        else:
            # 混合输入：既有序号也有 key
            for i, v in enumerate(tpl.variables):
                if v.key == p and v.batch:
                    idxs.add(i)
    return [tpl.variables[i] for i in sorted(idxs) if 0 <= i < len(tpl.variables)]


def _collect_batch_rows(vars_for_batch: list[TemplateVariable]) -> list[dict[str, str]]:
    keys = [v.key for v in vars_for_batch]
    print("\nBatch input (one set per line; empty line to finish)")
    print("Format: " + " | ".join(keys))
    if "group_name" in keys:
        print("Note: group_name column becomes the Rule Group name (independent of template default).")
    rows: list[dict[str, str]] = []
    while True:
        line = input().strip()
        if not line:
            break
        parts = [p.strip() for p in line.split("|")]
        if len(parts) < len(keys):
            parts.extend([""] * (len(keys) - len(parts)))
        rows.append({k: parts[i] for i, k in enumerate(keys)})
    if not rows:
        raise ValueError("Provide at least one line.")
    return rows


def _target_features_for_policy(
    page: Any, canvas_id: str, node_code: str, policy_code: str, meta: dict[str, str]
) -> dict[str, Any]:
    groups = query_all_rule_groups(
        page, canvas_id=canvas_id, canvas_node_code=node_code, meta=meta
    )
    discovered = discover_features_for_policy(groups, policy_code)
    if discovered.get("room_count"):
        print(f"  Target Canvas already has room feature: {discovered['room_count']}")
    else:
        print(
            f"  ⚠️ Target Canvas does not contain a room-count feature for policy={policy_code}. "
            "Will fall back to string replacement (saveRule may fail)."
        )
    return discovered


def _create_one(
    page: Any,
    tpl: FlexTemplate,
    values: dict[str, str],
    session: AppSession,
) -> bool:
    meta = _api_meta({})
    cid = session.target_canvas_id
    node = session.target_node_code
    policy = values.get("policy_code", "").lower()

    target_feat: dict[str, Any] = {}
    if policy:
        print(f"\nDiscovering feature naming for policy={policy} on TARGET Canvas/Node...")
        target_feat = _target_features_for_policy(page, cid, node, policy, meta)

    rendered = render_instance(
        tpl,
        values,
        owner_email=session.owner_email,
        target_features=target_feat,
    )

    print(f"\n▶ [{cid}] Owner={session.owner_email}")
    print(f"   Rule Group name: {rendered.group_name!r}")
    for i, r in enumerate(rendered.rules, 1):
        print(f"   Rule {i}: {r.get('RuleName')}")
    confirm = input("Confirm create? (Y/n): ").strip().lower()
    if confirm in {"n", "no", "否"}:
        print("Skipped this row.")
        return False

    try:
        validate_rules_features(page, rendered.rules, meta=meta)
    except Exception as e:
        print(f"❌ Validation failed: {e}")
        return False

    try:
        rg_id, results = create_rule_group_and_rules(
            page,
            canvas_id=cid,
            group_name=rendered.group_name,
            owner_email=rendered.owner_email,
            rules=rendered.rules,
            prepare_rule=prepare_rule_for_create,
            meta=meta,
            canvas_node_code=node,
        )
    except Exception as e:
        print(f"❌ Failed: {e}")
        return False

    print(f"✅ Group ID={rg_id}, submitted {len(results)} Rules")
    time.sleep(1.5)
    stats = get_rule_group_stats(
        page,
        canvas_id=cid,
        rule_group_id=rg_id,
        group_name=rendered.group_name,
        meta=meta,
        canvas_node_code=node,
    )
    print(f"   Query estimate: {stats['estimated']} rules")
    return len(results) == len(rendered.rules)


def run_batch_on_target(
    page: Any,
    session: AppSession,
    tpl: FlexTemplate | None = None,
) -> None:
    """在已锁定的目标 Canvas 上，用选定模板批量生成。"""
    if tpl is None:
        tpl = _choose_template()
    batch_vars = _choose_variables(tpl)
    rows = _collect_batch_rows(batch_vars)

    print(f"\nTARGET Canvas: {session.target_canvas_id}")
    print(f"TARGET Node: {session.target_node_code}")
    print(f"Owner (locked): {session.owner_email}")
    print(f"Will create {len(rows)} set(s)...")
    input("Press Enter to start...")
    ok = sum(1 for row in rows if _create_one(page, tpl, row, session))
    print(f"\nDone: {ok}/{len(rows)} set(s)")


def _import_from_paste() -> FlexTemplate:
    print("\nPaste a single RuleGroup JSON (from queryRuleGroupList). Type END on its own line to finish:")
    lines: list[str] = []
    while True:
        line = input()
        if line.strip() == "END":
            break
        lines.append(line)
    rg = json.loads("\n".join(lines))
    tid = input("Template id: ").strip()
    name = input("Display name: ").strip() or tid
    tpl = import_from_query_rule_group(rg, template_id=tid, display_name=name)
    path = save_template(tpl)
    print(f"✅ Saved: {path}")
    return tpl


def run_new_template_flow(page: Any, target_canvas_id: str) -> FlexTemplate | None:
    """新建模板：参考 Canvas（可不同于目标）→ 选 Group/Rules。"""
    print("\n" + "=" * 60)
    print("Create a new template")
    print(f"TARGET Canvas (creation destination later): {target_canvas_id}")
    print("=" * 60)
    print("  1 = Browse from SOURCE Canvas/Node (recommended)")
    print("  2 = Paste JSON")
    src = input("Choose [1]: ").strip() or "1"

    if src == "2":
        return _import_from_paste()

    source_id = pick_source_canvas(page)
    # 参考模板来自哪个 node 也很关键：让用户确认当前 URL / 节点
    source_node = resolve_node_code(
        page,
        title="SOURCE Node (template import)",
        hint="Click the node you want to import from (e.g. sentence_filter / sentence), then confirm.",
        default="sentence",
    )
    return import_template_from_source_canvas(
        page,
        source_id,
        meta=_api_meta({}),
        source_node_code=source_node,
    )


def _after_template_created(
    page: Any,
    session: AppSession,
    new_tpl: FlexTemplate,
) -> None:
    print("\n" + "=" * 60)
    print(f"Template saved: {new_tpl.display_name}")
    print(f"TARGET Canvas: {session.target_canvas_id}")
    print(f"Owner: {session.owner_email}")
    print("=" * 60)
    print("  1 = Batch-generate on TARGET Canvas using the newly created template")
    print("  2 = Pick another existing template to batch-generate")
    print("  3 = Back to main menu (no batch now)")
    c = input("\nChoose [1]: ").strip() or "1"

    if c == "1":
        run_batch_on_target(page, session, new_tpl)
    elif c == "2":
        run_batch_on_target(page, session, None)


def run_main_loop(page: Any, session: AppSession) -> None:
    ensure_template_1()
    while True:
        print("\n" + "=" * 70)
        print("Arena Template Cloner — Main Menu")
        print(f"[TARGET Canvas] {session.target_canvas_id}")
        print(f"[TARGET Node] {session.target_node_code}")
        print(f"[Owner email] {session.owner_email} (locked; not cloned from templates)")
        print("=" * 70)
        print("  1 — Use existing template → Batch create on TARGET Canvas/Node")
        print("  2 — Create a new template (import from SOURCE Canvas/Node)")
        print("  3 — List saved templates")
        print("  4 — Change TARGET Canvas (creation destination)")
        print("  5 — Change TARGET Node (creation destination)")
        print("  0 — Exit")
        choice = input("\nChoose: ").strip()

        if choice == "0":
            break
        if choice == "4":
            session.target_canvas_id = pick_target_canvas(page)
            session.target_node_code = pick_target_node(page)
            continue
        if choice == "5":
            session.target_node_code = pick_target_node(page)
            continue
        if choice == "3":
            for t in list_templates():
                tpl = load_template(t["id"])
                print(f"  · {tpl.display_name}  id={t['id']}  rules={tpl.rule_count}")
            continue
        if choice == "1":
            run_batch_on_target(page, session, None)
            continue
        if choice == "2":
            try:
                tpl = run_new_template_flow(page, session.target_canvas_id)
            except Exception as e:
                print(f"❌ Template creation failed: {e}")
                continue
            if tpl:
                _after_template_created(page, session, tpl)
            continue
        print("Invalid option.")


def run_session(page: Any | None) -> None:
    """Full session: resolve Owner → choose TARGET Canvas/Node → main loop."""
    if not page:
        print("No-browser mode: only template listing is available.")
        ensure_template_1()
        for t in list_templates():
            print(f"  · {t['display_name']}  id={t['id']}")
        return
    owner = resolve_owner_email(page)
    target = pick_target_canvas(page)
    node = pick_target_node(page)
    session = AppSession(owner_email=owner, target_canvas_id=target, target_node_code=node)
    run_main_loop(page, session)
