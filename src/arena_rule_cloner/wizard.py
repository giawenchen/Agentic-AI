from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from .apply import apply_field_patch, apply_global_replace, coerce_input
from .curl import load_curl_or_json
from .scan import EditableField, collect_hex_tokens, known_choices, policy_code_from_fields, scan_template
from .templates import TemplateBundle, list_templates, load_template, save_template, template_path


def _repo_root() -> Path:
    return Path.cwd()


def _clear() -> None:
    print("\n" + "=" * 60 + "\n")


def _pause() -> None:
    input("\n按回车继续…")


def _prompt(msg: str, *, default: str | None = None) -> str:
    suffix = f" [{default}]" if default else ""
    while True:
        raw = input(f"{msg}{suffix}: ").strip()
        if raw:
            return raw
        if default is not None:
            return default
        print("  不能为空，请再输入一次。")


def _choose_one(title: str, options: list[str], *, allow_zero: bool = False) -> int | None:
    print(title)
    if allow_zero:
        print("  0. 返回")
    for i, opt in enumerate(options, start=1):
        print(f"  {i}. {opt}")
    while True:
        raw = input("请输入序号: ").strip()
        if allow_zero and raw == "0":
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print("  无效序号，请重试。")


def _choose_many(title: str, options: list[str]) -> list[int]:
    print(title)
    print("  输入序号，用逗号分隔，例如 1,3,5；输入 all 全选；0 取消")
    for i, opt in enumerate(options, start=1):
        print(f"  {i}. {opt}")
    while True:
        raw = input("请选择: ").strip().lower()
        if raw == "0":
            return []
        if raw == "all":
            return list(range(len(options)))
        parts = [p.strip() for p in raw.split(",") if p.strip()]
        idxs: list[int] = []
        ok = True
        for p in parts:
            if not p.isdigit() or not (1 <= int(p) <= len(options)):
                ok = False
                break
            idxs.append(int(p) - 1)
        if ok and idxs:
            return idxs
        print("  无效，请重试。")


def _section_title(section: str) -> str:
    return {
        "rule_group": "Rule Group（分组/画布）",
        "rule": "Rule（条件与动作）",
        "other": "其它字段",
    }.get(section, section)


def _field_line(i: int, f: EditableField) -> str:
    cur = f.current
    if isinstance(cur, str) and len(cur) > 48:
        cur = cur[:45] + "…"
    hint = f" — {f.hint}" if f.hint else ""
    return f"{i}. [{f.root}] {f.display_path} = {cur!r}{hint}"


def _write_outputs(
    out_dir: Path,
    *,
    srg_body: dict[str, Any] | None,
    sr_body: dict[str, Any] | None,
    srg_url: str | None,
    sr_url: str | None,
    note: str,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    if srg_body is not None:
        (out_dir / "saveRuleGroup.body.json").write_text(
            json.dumps(srg_body, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if srg_url:
            (out_dir / "saveRuleGroup.url.txt").write_text(srg_url, encoding="utf-8")
    if sr_body is not None:
        (out_dir / "saveRule.body.json").write_text(
            json.dumps(sr_body, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if sr_url:
            (out_dir / "saveRule.url.txt").write_text(sr_url, encoding="utf-8")
    (out_dir / "说明.txt").write_text(note, encoding="utf-8")


def _import_template_interactive(root: Path) -> None:
    _clear()
    print("【新建模板】")
    print("请把 DevTools 复制的 cURL 存成 .curl 或 .txt 文件，下面填文件路径即可。\n")
    name = _prompt("模板名称（例如 shallow_engagement）")
    if name in list_templates(root):
        ow = _prompt(f"模板「{name}」已存在，是否覆盖？(y/N)", default="N").lower()
        if ow not in {"y", "yes", "是"}:
            return

    srg_path = _prompt("saveRuleGroup 的 cURL 文件路径（没有就留空直接回车）", default="")
    sr_path = _prompt("saveRule 的 cURL 文件路径（至少要有这条）")

    srg_url, srg_body = (None, None)
    if srg_path.strip():
        srg_url, srg_body = load_curl_or_json(srg_path.strip())
    sr_url, sr_body = load_curl_or_json(sr_path.strip())

    tpl = TemplateBundle(
        name=name,
        save_rule_group_url=srg_url,
        save_rule_group_body=srg_body,
        save_rule_url=sr_url,
        save_rule_body=sr_body,
    )
    p = save_template(root, tpl)
    fields = scan_template(srg_body, sr_body)
    print(f"\n已保存: {p}")
    print(f"共扫描到 {len(fields)} 个可编辑字段。")
    policy = policy_code_from_fields(fields)
    if policy:
        print(f"检测到主策略码（detected_policy_codes）: {policy}")
    _pause()


def _manage_templates(root: Path) -> None:
    while True:
        _clear()
        names = list_templates(root)
        print("【管理模板】")
        if not names:
            print("还没有模板。请先选「新建模板」。\n")
        else:
            for n in names:
                print(f"  · {n}")
        print("\n  1. 新建模板")
        print("  2. 查看模板字段清单")
        print("  0. 返回主菜单")
        ch = input("请选择: ").strip()
        if ch == "0":
            return
        if ch == "1":
            _import_template_interactive(root)
            continue
        if ch == "2" and names:
            idx = _choose_one("\n选择要查看的模板:", names)
            if idx is None:
                continue
            tpl = load_template(root, names[idx])
            fields = scan_template(tpl.save_rule_group_body, tpl.save_rule_body)
            _clear()
            print(f"模板「{names[idx]}」字段清单（共 {len(fields)} 项）\n")
            for i, f in enumerate(fields, start=1):
                print(_field_line(i, f))
            _pause()
        elif ch == "2":
            print("暂无模板。")
            _pause()


def _quick_policy_batch(root: Path, tpl: TemplateBundle, fields: list[EditableField]) -> None:
    _clear()
    print("【快速模式】按策略码批量复刻")
    print("说明：会把模板 JSON 里所有出现的「旧策略码」统一替换成你输入的新策略码，")
    print("      包括 detected_policy_codes、FeatureCode 里的 _xxxx_ 等。\n")

    anchor = policy_code_from_fields(fields)
    tokens = collect_hex_tokens(fields)
    if anchor:
        print(f"模板主策略码: {anchor}")
    if tokens:
        print(f"模板中出现的 8 位标识: {', '.join(tokens)}\n")

    if anchor:
        use_anchor = _prompt("用主策略码作为「要被替换的旧值」", default=anchor)
    elif tokens:
        print("未找到 detected_policy_codes，请从下面选一个作为旧值：")
        idx = _choose_one("", tokens)
        use_anchor = tokens[idx or 0]
    else:
        use_anchor = _prompt("请输入模板里的旧策略码（8位）")

    print("\n请输入要生成的新策略码，每行一个，空行结束：")
    new_codes: list[str] = []
    while True:
        line = input().strip().lower()
        if not line:
            break
        if len(line) == 8 and all(c in "0123456789abcdef" for c in line):
            new_codes.append(line)
        else:
            print("  （已跳过无效行，需要 8 位十六进制）")

    if not new_codes:
        print("未输入任何策略码，已取消。")
        _pause()
        return

    rg_prefix = _prompt("Rule Group 名称前缀", default="policy")
    rule_prefix = _prompt("Rule 名称前缀", default="room_punish")

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    batch_root = root / "out" / f"batch_{ts}"
    print(f"\n将生成 {len(new_codes)} 套，输出目录: {batch_root}\n")

    for code in new_codes:
        out_dir = batch_root / code
        srg = tpl.save_rule_group_body
        sr = tpl.save_rule_body
        if srg:
            srg = apply_global_replace(srg, use_anchor, code)
            rg = srg.get("RuleGroup")
            if isinstance(rg, dict):
                rg["RuleGroupName"] = f"{rg_prefix}_{code}"
        if sr:
            sr = apply_global_replace(sr, use_anchor, code)
            rule = sr.get("Rule")
            if isinstance(rule, dict):
                rule["RuleName"] = f"{rule_prefix}_{code}"

        note = (
            f"模板: {tpl.name}\n"
            f"替换: {use_anchor} -> {code}\n"
            f"RuleGroupName: {rg_prefix}_{code}\n"
            f"RuleName: {rule_prefix}_{code}\n"
            "请先在 Arena 创建 RuleGroup 拿到 RuleGroupID，再改 saveRule.body.json 里的 RuleGroupID 后提交。\n"
        )
        _write_outputs(
            out_dir,
            srg_body=srg,
            sr_body=sr,
            srg_url=tpl.save_rule_group_url,
            sr_url=tpl.save_rule_url,
            note=note,
        )
        print(f"  ✓ {out_dir}")

    print("\n完成。请打开各子目录里的 saveRuleGroup.body.json / saveRule.body.json 到 DevTools 复现请求测试。")
    _pause()


def _advanced_batch(root: Path, tpl: TemplateBundle, fields: list[EditableField]) -> None:
    _clear()
    print("【高级模式】自选字段 + 批量填值\n")

    by_section: dict[str, list[EditableField]] = {}
    for f in fields:
        by_section.setdefault(f.section, []).append(f)

    flat: list[EditableField] = []
    labels: list[str] = []
    for sec in ("rule_group", "rule", "other"):
        group = by_section.get(sec, [])
        if not group:
            continue
        print(f"\n--- {_section_title(sec)} ---")
        for f in group:
            flat.append(f)
            labels.append(_field_line(len(flat), f))
            print(labels[-1])

    picked = _choose_many("\n选择要修改的字段:", labels)
    if not picked:
        return

    selected = [flat[i] for i in picked]

    n_raw = _prompt("要生成几套（几条 rule）", default="1")
    try:
        n = max(1, int(n_raw))
    except ValueError:
        n = 1

    rows: list[dict[int, Any]] = []
    for row in range(1, n + 1):
        print(f"\n--- 第 {row}/{n} 套 ---")
        values: dict[int, Any] = {}
        for fi, f in enumerate(selected):
            choices = known_choices(fields, f)
            print(f"\n字段: [{f.root}] {f.display_path}")
            print(f"  当前值: {f.current!r}")
            if choices:
                print("  可选值:", ", ".join(choices))
                mode = _prompt("输入新值，或输入 ? 查看可选", default=str(f.current))
                if mode == "?":
                    for ci, c in enumerate(choices, 1):
                        print(f"    {ci}. {c}")
                    mode = _prompt("请选择或输入自定义值", default=str(f.current))
            else:
                mode = _prompt("新值", default=str(f.current))
            try:
                if f.kind == "bool" and mode.lower() in {"true", "false", "是", "否"}:
                    values[fi] = coerce_input(mode, f.kind, current=f.current)
                elif f.kind == "number":
                    values[fi] = coerce_input(mode, f.kind, current=f.current)
                else:
                    values[fi] = mode
            except ValueError as e:
                print(f"  {e}，保留原值")
                values[fi] = f.current
        rows.append(values)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    batch_root = root / "out" / f"custom_{ts}"
    for row_i, row_vals in enumerate(rows, start=1):
        out_dir = batch_root / f"set_{row_i:02d}"
        srg = tpl.save_rule_group_body
        sr = tpl.save_rule_body
        if srg:
            srg = json.loads(json.dumps(srg))  # deep copy
        if sr:
            sr = json.loads(json.dumps(sr))
        for fi, f in enumerate(selected):
            val = row_vals[fi]
            if f.root == "saveRuleGroup" and srg:
                srg = apply_field_patch(srg, f, val)
            elif f.root == "saveRule" and sr:
                sr = apply_field_patch(sr, f, val)
        note = f"模板: {tpl.name}\n第 {row_i} 套自定义字段\n"
        _write_outputs(
            out_dir,
            srg_body=srg,
            sr_body=sr,
            srg_url=tpl.save_rule_group_url,
            sr_url=tpl.save_rule_url,
            note=note,
        )
        print(f"  ✓ {out_dir}")

    print(f"\n完成。输出目录: {batch_root}")
    _pause()


def _generate_flow(root: Path) -> None:
    names = list_templates(root)
    if not names:
        _clear()
        print("还没有任何模板。请先「管理模板 → 新建模板」。\n")
        _pause()
        return

    _clear()
    print("【开始生成】选择模板\n")
    idx = _choose_one("", names, allow_zero=True)
    if idx is None:
        return
    tpl = load_template(root, names[idx])
    fields = scan_template(tpl.save_rule_group_body, tpl.save_rule_body)

    _clear()
    print(f"已加载模板: {tpl.name}")
    print(f"共 {len(fields)} 个可填字段。")
    policy = policy_code_from_fields(fields)
    if policy:
        print(f"主策略码: {policy}")
    print("\n选择生成方式:")
    print("  1. 快速模式 — 只换策略码，一次生成多条（推荐）")
    print("  2. 高级模式 — 自己勾选要改的字段，逐条填值")
    print("  0. 返回")
    mode = input("请选择: ").strip()
    if mode == "1":
        _quick_policy_batch(root, tpl, fields)
    elif mode == "2":
        _advanced_batch(root, tpl, fields)


def run_wizard() -> int:
    root = _repo_root()
    while True:
        _clear()
        print("Arena 规则复刻工具（离线）")
        print("  1. 开始生成")
        print("  2. 管理模板（新建 / 查看）")
        print("  3. 退出")
        ch = input("请选择: ").strip()
        if ch == "1":
            _generate_flow(root)
        elif ch == "2":
            _manage_templates(root)
        elif ch == "3":
            print("再见。")
            return 0
        else:
            print("无效选项。")


def cmd_wizard(_args: Any) -> int:
    return run_wizard()
