"""
从 StrategyDetail 页面快照（SingleFile HTML）归纳的 Playwright 选择器。

三份快照对应状态（2026-05-26）：
  - 8:43:25 — 新建 Rule Group 弹层（placeholder=enter_new_rule_group_name）
  - 8:43:18 — Rule Group 列表 + 「Create Rule」
  - 8:44:08 — Rule 编辑侧栏（Create Rule / Condition Checklist / #RuleName）
"""

from __future__ import annotations

import time
from typing import Any

# ---------- 选择器（与页面文案一致） ----------

SEL_CREATE_RULE_GROUP = "text=Create a new Rule Group"
SEL_RULE_GROUP_NAME = "input[placeholder*='enter_new_rule_group_name']"
SEL_CREATE_RULE = "text=Create Rule"
SEL_RULE_NAME = "#RuleName"
SEL_ADD_CONDITION = "text=Add condition item"
SEL_SAVE = "button:has-text('save')"  # Semi Design 保存按钮
SEL_SIDESHEET = ".new-semi-sidesheet"
SEL_EXEC_ORDER = "div.large-text--dGKpu:text-is('Exec. Order{order}')"


def _pause(page: Any, sec: float = 1.0) -> None:
    time.sleep(sec)


def create_new_rule_group(page: Any, group_name: str) -> bool:
    print(f"\n🆕 创建 Rule Group: {group_name}")
    try:
        page.locator(SEL_CREATE_RULE_GROUP).first.click(timeout=10_000)
        _pause(page, 1.2)
        page.locator(SEL_RULE_GROUP_NAME).first.fill(group_name, timeout=8_000)
        _pause(page, 0.4)
        page.locator(SEL_SAVE).first.click(timeout=8_000)
        _pause(page, 2.0)
        print("✅ Rule Group 已保存")
        return True
    except Exception as e:
        print(f"⚠️ 自动创建 Rule Group 失败: {e}")
        return False


def open_rule_group(page: Any, group_name: str) -> bool:
    print(f"\n🔍 打开 Rule Group: {group_name}")
    try:
        page.get_by_text(group_name, exact=False).first.click(timeout=12_000)
        _pause(page, 2.0)
        print("✅ 已进入 Rule Group")
        return True
    except Exception as e:
        print(f"⚠️ 无法自动打开分组: {e}")
        return False


def click_create_rule(page: Any) -> bool:
    """列表页点击 Create Rule，打开右侧 Rule 侧栏。"""
    try:
        page.locator(SEL_CREATE_RULE).first.click(timeout=10_000)
        _pause(page, 1.5)
        page.locator(SEL_RULE_NAME).wait_for(state="visible", timeout=10_000)
        return True
    except Exception as e:
        print(f"⚠️ 无法点击 Create Rule: {e}")
        return False


def fill_rule_name(page: Any, rule_name: str) -> bool:
    try:
        page.locator(SEL_RULE_NAME).fill(rule_name, timeout=8_000)
        _pause(page, 0.3)
        return True
    except Exception as e:
        print(f"⚠️ 无法填写 rule name: {e}")
        return False


def click_add_condition(page: Any, times: int = 1) -> None:
    for _ in range(times):
        try:
            page.locator(SEL_ADD_CONDITION).first.click(timeout=5_000)
            _pause(page, 0.8)
        except Exception:
            break


def try_save_rule_sidesheet(page: Any) -> bool:
    """侧栏底部 Save。"""
    try:
        sheet = page.locator(SEL_SIDESHEET)
        if sheet.count() > 0:
            sheet.locator(SEL_SAVE).first.click(timeout=8_000)
        else:
            page.locator(SEL_SAVE).first.click(timeout=8_000)
        _pause(page, 2.0)
        print("✅ 已点击 Save")
        return True
    except Exception as e:
        print(f"⚠️ Save 失败（请手动保存）: {e}")
        return False


def try_open_exec_order(page: Any, order: int) -> bool:
    label = f"Exec. Order{order}"
    try:
        page.locator(f"div.large-text--dGKpu:has-text('{label}')").first.click(timeout=6_000)
        _pause(page, 1.0)
        return True
    except Exception:
        return False


def wait_sidesheet_closed(page: Any, timeout_ms: int = 120_000) -> None:
    try:
        page.locator(SEL_SIDESHEET).wait_for(state="hidden", timeout=timeout_ms)
    except Exception:
        _pause(page, 1.0)


def create_one_rule_via_ui(page: Any, rule: dict[str, Any], *, interactive: bool) -> bool:
    """
    与产品一致：每条 Rule 都要点一次「Create Rule」→ 填名称 → 保存。
    HAR 里只有一次 saveRule，说明录屏/单次 API 不能代替 3 次 Create Rule。
    """
    name = rule["rule_name"]
    print(f"\n▶ 新建 Rule: {name}")
    if not click_create_rule(page):
        input("请手动点击「Create Rule」后按回车…")
    fill_rule_name(page, name)
    print_condition_guide(rule)

    if interactive:
        input(f"请按清单填好 Conditions/Actions 并点 Save，保存「{name}」后按回车…")
    else:
        ans = input("是否自动点 Save？(Y/n): ").strip().lower()
        if ans not in {"n", "no", "否"}:
            try_save_rule_sidesheet(page)

    wait_sidesheet_closed(page)
    _pause(page, 1.0)
    return True


def create_three_rules_via_ui(
    page: Any, rules: list[dict[str, Any]], *, interactive: bool = True
) -> int:
    """连续 3 次 Create Rule。返回页面上能看到的 rule 名称数量。"""
    print("\n" + "=" * 70)
    print("用页面「Create Rule」创建 3 条 Rule（与 case 一致，不是 1 次 API 录屏）")
    print("=" * 70)
    for rule in rules:
        create_one_rule_via_ui(page, rule, interactive=interactive)

    code = ""
    if rules:
        code = rules[0]["rule_name"].split()[-1]
    found = 0
    for rule in rules:
        try:
            if page.get_by_text(rule["rule_name"], exact=False).count() > 0:
                found += 1
        except Exception:
            pass
    print(f"\n页面上可见 {found}/3 条 Rule 标题（policy 后缀 {code}）")
    return found


def print_condition_guide(rule: dict[str, Any]) -> None:
    print("\n" + "-" * 60)
    print(f"📋 Rule「{rule['rule_name']}」— 请在侧栏 Condition Checklist 中配置：")
    for i, c in enumerate(rule["conditions"], 1):
        print(f"   {i}. {c['label']}: {c['text']}")
    print(f"   Actions 参考: {rule['actions_hint']}")
    print("   提示：每条条件点「Add condition item」→ 选 Feature → Operator → Value")
    print("-" * 60)
