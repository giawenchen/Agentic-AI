from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

from .curl import load_curl_or_json
from .templates import TemplateBundle, list_templates, load_template, save_template
from .transform import TransformSpec, apply_save_rule_group_transform, apply_save_rule_transform
from .wizard import cmd_wizard, run_wizard


def _repo_root() -> Path:
    # Assumes running within repo root; in practice you can just `cd` to repo.
    return Path.cwd()


def _parse_replace(s: str) -> tuple[str, str]:
    if "=" not in s:
        raise argparse.ArgumentTypeError("replace 需要形如 old=new")
    old, new = s.split("=", 1)
    old = old.strip()
    new = new.strip()
    if not old:
        raise argparse.ArgumentTypeError("replace 的 old 不能为空")
    return old, new


def cmd_templates_add(args: argparse.Namespace) -> int:
    root = _repo_root()

    srg_url: Optional[str] = None
    srg_body = None
    if args.save_rule_group_curl:
        srg_url, srg_body = load_curl_or_json(args.save_rule_group_curl)

    sr_url: Optional[str] = None
    sr_body = None
    if args.save_rule_curl:
        sr_url, sr_body = load_curl_or_json(args.save_rule_curl)

    tpl = TemplateBundle(
        name=args.name,
        save_rule_group_url=srg_url,
        save_rule_group_body=srg_body,
        save_rule_url=sr_url,
        save_rule_body=sr_body,
    )
    p = save_template(root, tpl)
    print(str(p))
    return 0


def cmd_templates_list(args: argparse.Namespace) -> int:
    root = _repo_root()
    for name in list_templates(root):
        print(name)
    return 0


def cmd_generate(args: argparse.Namespace) -> int:
    root = _repo_root()
    tpl = load_template(root, args.template)

    replaces = tuple(_parse_replace(x) for x in (args.replace or []))
    spec = TransformSpec(
        rule_group_name=args.rule_group_name,
        rule_name=args.rule_name,
        detected_policy_code=args.detected_policy_codes,
        replaces=replaces,
    )

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    if tpl.save_rule_group_body is not None:
        srg = apply_save_rule_group_transform(tpl.save_rule_group_body, spec)
        (out_dir / "saveRuleGroup.body.json").write_text(
            json.dumps(srg, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if tpl.save_rule_group_url:
            (out_dir / "saveRuleGroup.url.txt").write_text(tpl.save_rule_group_url, encoding="utf-8")

    if tpl.save_rule_body is not None:
        sr = apply_save_rule_transform(tpl.save_rule_body, spec)
        (out_dir / "saveRule.body.json").write_text(
            json.dumps(sr, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if tpl.save_rule_url:
            (out_dir / "saveRule.url.txt").write_text(tpl.save_rule_url, encoding="utf-8")

    print(str(out_dir))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="arena-rule-cloner",
        description="Arena 规则模板复刻。直接运行进入交互向导；也可用子命令 templates/generate。",
    )
    sub = p.add_subparsers(dest="cmd")

    p_tpl = sub.add_parser("templates", help="管理模板")
    tpl_sub = p_tpl.add_subparsers(dest="tpl_cmd", required=True)

    p_add = tpl_sub.add_parser("add", help="导入模板（从 cURL 或 JSON）")
    p_add.add_argument("--name", required=True)
    p_add.add_argument("--save-rule-group-curl", dest="save_rule_group_curl")
    p_add.add_argument("--save-rule-curl", dest="save_rule_curl")
    p_add.set_defaults(func=cmd_templates_add)

    p_list = tpl_sub.add_parser("list", help="列出模板")
    p_list.set_defaults(func=cmd_templates_list)

    p_gen = sub.add_parser("generate", help="从模板生成新的请求 JSON（离线）")
    p_gen.add_argument("--template", required=True)
    p_gen.add_argument("--out", required=True)
    p_gen.add_argument("--rule-group-name")
    p_gen.add_argument("--rule-name")
    p_gen.add_argument("--set", dest="detected_policy_codes", help="仅支持 detected_policy_codes=<id>", default=None)
    p_gen.add_argument("--replace", action="append", help="子串替换 old=new，可多次指定")
    p_gen.set_defaults(func=cmd_generate)

    p_wiz = sub.add_parser("wizard", help="交互式向导（推荐）")
    p_wiz.set_defaults(func=cmd_wizard)

    return p


def main() -> None:
    import sys

    parser = build_parser()
    # 无参数：直接进入交互向导
    if len(sys.argv) <= 1:
        raise SystemExit(run_wizard())

    args = parser.parse_args()
    if not args.cmd:
        raise SystemExit(run_wizard())

    # --set 语法：只收 detected_policy_codes=xxx
    if getattr(args, "detected_policy_codes", None):
        raw = args.detected_policy_codes
        if "=" not in raw:
            parser.error("--set 需要形如 detected_policy_codes=xxx")
        k, v = raw.split("=", 1)
        if k != "detected_policy_codes":
            parser.error("--set 目前仅支持 detected_policy_codes=xxx")
        args.detected_policy_codes = v

    raise SystemExit(args.func(args))


if __name__ == "__main__":
    main()

