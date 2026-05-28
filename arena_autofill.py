#!/usr/bin/env python3
"""
Arena 模板复刻 — 全自动 API：1 Rule Group + 3 Rules

逻辑与 case 相同（3 条结构重复的 Rule），不需要再录 3 次屏：
从 templates/shallow_engagement_852ea79f.json 克隆完整结构，连续 saveRule ×3。

运行：./run_autofill.sh
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(_ROOT / "src"))

from arena_rule_cloner.arena_api import (  # noqa: E402
    create_rule_group_and_three_rules,
    get_rule_group_stats,
)
from arena_rule_cloner.autofill_templates import (  # noqa: E402
    collect_batch_sets,
    collect_parameters,
    print_rules_guide,
    select_template,
)
from arena_rule_cloner.canvas_context import ARENA_STRATEGY_BASE, resolve_canvas_id  # noqa: E402
from arena_rule_cloner.reference_clone import (  # noqa: E402
    clone_three_rules_from_reference,
    prepare_rule_for_create,
    rule_names_for_params,
)
from arena_rule_cloner.session_context import (  # noqa: E402
    apply_owner_to_payload,
    resolve_owner_email,
)

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("请在 arena_env 中: pip install playwright && playwright install chromium")
    raise SystemExit(1)

USER_DATA_DIR = os.path.expanduser("~/.arena_playwright_profile")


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


def _print_rules_summary(rules: list[dict]) -> None:
    guide = []
    for i, r in enumerate(rules, 1):
        guide.append(
            {
                "order": i,
                "rule_name": r["RuleName"],
                "conditions": [
                    {
                        "label": c["FeatureCode"],
                        "text": f"{c['OperatorCode']} {c['Value']}",
                    }
                    for c in r.get("ConditionList") or []
                ],
                "actions_hint": (
                    f"{len((r.get('Action') or {}).get('ActionBranchRules') or [])} 个 Action 分支"
                ),
            }
        )
    print_rules_guide(guide)


def create_one_set(page, params: dict[str, str], owner_email: str) -> bool:
    canvas_id = params["canvas_id"]
    group_name = params["group_name"]
    code = params["policy_code"]
    meta = _api_meta(params)

    rules = clone_three_rules_from_reference(params)
    payload = {"rule_group": {"RuleGroupName": group_name}, "rules": rules}
    apply_owner_to_payload(payload, owner_email)
    rules = payload["rules"]
    expected = rule_names_for_params(params)
    if len(rules) != len(expected):
        raise ValueError(f"规则数量不一致: {len(rules)} vs {len(expected)}")
    for rule, name in zip(rules, expected):
        rule["RuleName"] = name

    print(f"\n{'='*70}")
    print(f"▶ 全自动创建  Policy: {code}  |  Group: {group_name}")
    print(f"{'='*70}")
    _print_rules_summary(rules)

    try:
        rg_id, results = create_rule_group_and_three_rules(
            page,
            canvas_id=canvas_id,
            group_name=group_name,
            owner_email=owner_email,
            rules=rules,
            prepare_rule=prepare_rule_for_create,
            meta=meta,
        )
    except Exception as e:
        print(f"\n❌ 创建失败: {e}")
        return False

    print(f"\n✅ Rule Group ID: {rg_id}")
    for i, (name, res) in enumerate(zip(expected, results), 1):
        print(f"   Rule {i}/3: {name}  →  RuleID={res['rule_id']}")

    time.sleep(2.0)
    stats = get_rule_group_stats(
        page,
        canvas_id=canvas_id,
        rule_group_id=rg_id,
        group_name=group_name,
        meta=meta,
    )
    print(
        f"\n🔎 查询结果：估计 {stats['estimated']} 条 "
        f"(inactive={stats['inactive']}, RuleList={stats['listed']})"
    )
    if stats["names"]:
        for n in stats["names"]:
            print(f"   · {n}")
    else:
        print("   （RuleList 为空时属正常，请刷新页面进入该 Group 查看）")

    ok = len(results) >= 3 and all(r.get("rule_id") for r in results)
    if ok:
        print("\n✅ 3 次 saveRule 均已返回 RuleID。请刷新页面查看 Exec.Order1–3。")
    return ok


def main() -> None:
    print("=" * 70)
    print("Arena 全自动复刻 — 1 Group + 3 Rules（API，无需再录屏）")
    print("=" * 70)
    print("说明：3 条 Rule 结构相同，从参考模板克隆；录屏只有 1 次 saveRule 不影响全自动。\n")

    template = select_template()
    mode = input("模式：1=单套  2=批量多套 policy [1]: ").strip() or "1"
    param_sets = (
        collect_batch_sets(template) if mode == "2" else [collect_parameters(template)]
    )

    if input("\n打开浏览器并自动创建？(Y/n): ").strip().lower() in {"n", "no"}:
        return

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            headless=False,
            slow_mo=200,
        )
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(ARENA_STRATEGY_BASE, wait_until="domcontentloaded", timeout=60_000)
        print("\n请确认已登录 Arena Strategy 详情页。")
        input("按回车…")
        owner = resolve_owner_email(page)
        cid = resolve_canvas_id(page)
        for ps in param_sets:
            ps["canvas_id"] = cid
        print(f"\nOwner: {owner}  |  Canvas: {cid}")
        input("按回车开始全自动创建…")

        ok_count = sum(1 for ps in param_sets if create_one_set(page, ps, owner))

        print(f"\n🎉 完成：{ok_count}/{len(param_sets)} 套（每套应 3 条 Rule）")
        input("\n按回车关闭浏览器…")
        context.close()


if __name__ == "__main__":
    main()
