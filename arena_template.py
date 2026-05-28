#!/usr/bin/env python3
"""
Arena Template Cloner v2

Flow:
  1. Choose a TARGET Canvas (where new Rule Groups/Rules are created) and confirm
  2. Create a new template OR use an existing template
  3. When creating a template, you may switch to a SOURCE Canvas/Node to import a reference Group/Rules
  4. After saving the template, choose whether to batch-generate with it (or pick another template)

运行：./run_template.sh
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(_ROOT / "src"))

from arena_rule_cloner.canvas_context import ARENA_STRATEGY_BASE  # noqa: E402
from arena_rule_cloner.template_workflow import run_session  # noqa: E402

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("Please install: pip install playwright && playwright install chromium")
    raise SystemExit(1)

USER_DATA_DIR = os.path.expanduser("~/.arena_playwright_profile")


def main() -> None:
    print("=" * 70)
    print("Arena Template Cloner")
    print("=" * 70)

    if input("\nOpen browser? (Y/n) [Y]: ").strip().lower() in {"n", "no"}:
        run_session(None)
        return

    with sync_playwright() as p:
        ctx = p.chromium.launch_persistent_context(
            user_data_dir=USER_DATA_DIR,
            headless=False,
            slow_mo=200,
        )
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.goto(ARENA_STRATEGY_BASE, wait_until="domcontentloaded", timeout=60_000)
        print("\nMake sure you are logged in and on Arena Strategy Detail page.")
        input("Press Enter to continue...")
        run_session(page)
        input("\nPress Enter to close the browser...")
        ctx.close()


if __name__ == "__main__":
    main()
