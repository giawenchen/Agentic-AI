"""
Canvas ID / Node (CanvasNodeCode) parsing, saving, and switching.

Canvas ID = URL query parameter: activeCanvasID
Node code  = URL query parameter: activeProcessID (used as API CanvasNodeCode)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

_CONFIG_DIR = Path.home() / ".arena_rule_cloner"
_PROFILES_FILE = _CONFIG_DIR / "canvases.json"

# 不含 activeCanvasID，便于在浏览器里先点到目标 Canvas
ARENA_STRATEGY_BASE = (
    "https://arena.tiktok-row.net/treco/idsp/issueDetectionStrategy/strategyDetail"
    "?bizScenarioCode=Spam&bizScenarioType=1&activeTabKey=DraftCanvasList"
    "&activeProcessID=sentence"
)


def parse_canvas_id_from_url(url: str) -> str | None:
    q = parse_qs(urlparse(url).query)
    for key in ("activeCanvasID", "activeCanvasId", "canvasId", "canvasID"):
        vals = q.get(key)
        if vals and str(vals[0]).strip():
            return str(vals[0]).strip()
    return None


def parse_node_code_from_url(url: str) -> str | None:
    q = parse_qs(urlparse(url).query)
    vals = q.get("activeProcessID") or q.get("activeProcessId") or q.get("processID")
    if vals and str(vals[0]).strip():
        return str(vals[0]).strip()
    return None


def build_strategy_url(
    canvas_id: str,
    *,
    active_tab_key: str = "DraftCanvasList",
    active_process_id: str = "sentence",
    biz_scenario_code: str = "Spam",
    biz_scenario_type: str = "1",
) -> str:
    q = urlencode(
        {
            "bizScenarioCode": biz_scenario_code,
            "bizScenarioType": biz_scenario_type,
            "activeTabKey": active_tab_key,
            "activeProcessID": active_process_id,
            "activeCanvasID": canvas_id,
        }
    )
    base = "https://arena.tiktok-row.net/treco/idsp/issueDetectionStrategy/strategyDetail"
    return f"{base}?{q}"


def discover_node_codes_from_page(page: Any) -> list[str]:
    """
    Read node codes from the flowchart DOM.
    Common attribute: data-e2e="canvas_sentence_filter" / "canvas_sentence" ...
    """
    try:
        nodes: list[str] = page.evaluate(
            """() => {
                const els = Array.from(document.querySelectorAll('[data-e2e^="canvas_"]'));
                const codes = els
                  .map(e => String(e.getAttribute('data-e2e') || ''))
                  .filter(Boolean)
                  .map(s => s.replace(/^canvas_/, ''))
                  .filter(s => s && !s.includes('Start') && !s.includes('End'));
                // 去重保序
                const seen = new Set();
                const out = [];
                for (const c of codes) { if (!seen.has(c)) { seen.add(c); out.push(c); } }
                return out;
            }"""
        )
        return [str(x) for x in nodes if str(x)]
    except Exception:
        return []


def resolve_node_code(
    page: Any | None,
    *,
    title: str = "Choose Node (CanvasNodeCode)",
    hint: str = "",
    default: str = "sentence",
) -> str:
    """
    Node = URL param activeProcessID (also used as API CanvasNodeCode).
    Examples: sentence / sentence_filter / machine_filter ...
    """
    current: str | None = None
    if page is not None:
        try:
            current = parse_node_code_from_url(page.url)
        except Exception:
            current = None

    print("\n" + "=" * 60)
    print(title)
    print("Node = URL param activeProcessID = API CanvasNodeCode")
    if hint:
        print(hint)
    print("=" * 60)
    if current:
        print(f"Current page node: {current}")
    else:
        print("Current URL does not contain activeProcessID.")

    options: list[str] = []
    if page is not None:
        options = discover_node_codes_from_page(page)
    if options:
        print("\nNodes detected from page:")
        for i, c in enumerate(options, 1):
            print(f"  {i}. {c}")

    d = current or default
    raw = input(
        f"\nUse which node [{d}] (type node code or index; Enter = default/current): "
    ).strip()
    chosen = raw or d
    if chosen.isdigit() and options:
        idx = int(chosen) - 1
        if 0 <= idx < len(options):
            return options[idx]
        print("⚠️ Invalid index; will use the raw input as node code.")
    return chosen


def _load_profiles() -> dict[str, Any]:
    if not _PROFILES_FILE.is_file():
        return {"profiles": [], "recent": []}
    return json.loads(_PROFILES_FILE.read_text(encoding="utf-8"))


def _save_profiles(data: dict[str, Any]) -> None:
    _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    _PROFILES_FILE.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def list_saved_canvases() -> list[dict[str, str]]:
    data = _load_profiles()
    return list(data.get("profiles") or [])


def remember_canvas(canvas_id: str, label: str = "") -> None:
    canvas_id = canvas_id.strip()
    if not canvas_id:
        return
    data = _load_profiles()
    profiles: list[dict[str, str]] = [
        p for p in data.get("profiles") or [] if str(p.get("id")) != canvas_id
    ]
    profiles.insert(
        0,
        {
            "id": canvas_id,
            "label": label or f"Canvas {canvas_id}",
        },
    )
    recent: list[str] = [canvas_id]
    for rid in data.get("recent") or []:
        if rid != canvas_id and rid not in recent:
            recent.append(rid)
    data["profiles"] = profiles[:20]
    data["recent"] = recent[:10]
    _save_profiles(data)


def profiles_file_path() -> Path:
    return _PROFILES_FILE


def resolve_canvas_id(
    page: Any | None = None,
    *,
    allow_prompt: bool = True,
    title: str = "Choose Canvas",
    hint: str = "",
) -> str:
    """
    Choose Canvas ID:
      1 from current URL
      2 from saved list
      3 manual input (optional save)
      4 switch in browser, then re-read URL
      5 open by Canvas ID (navigate URL)
    """
    current: str | None = None
    if page is not None:
        try:
            current = parse_canvas_id_from_url(page.url)
        except Exception:
            current = None

    print("\n" + "=" * 60)
    print(title)
    print("Canvas ID = URL param activeCanvasID")
    if hint:
        print(hint)
    print("=" * 60)
    if current:
        print(f"Canvas ID from current URL: {current}")
    else:
        print("Current URL does not contain activeCanvasID.")
        print("Click a Draft Canvas on the left panel, then choose option 1 or 4.")
    print(f"\nSaved config: {_PROFILES_FILE}")
    print("\n  1 = Use Canvas ID from current URL")
    print("  2 = Pick from saved list")
    print("  3 = Enter Canvas ID manually")
    print("  4 = Switch Canvas in browser, then re-read URL")
    print("  5 = Open a specific Canvas ID (navigate URL)")

    if not allow_prompt:
        if current:
            return current
        raise ValueError("URL does not contain activeCanvasID")

    while True:
        if page is not None:
            try:
                current = parse_canvas_id_from_url(page.url)
            except Exception:
                current = None

        if current:
            print(f"\n(Refreshed) Canvas ID from URL: {current}")
        else:
            print("\n(Refreshed) URL still has no activeCanvasID → use 4 / 3 / 5 (not 1)")

        default = "1" if current else "4"
        choice = input(f"\nChoose [{default}]: ").strip() or default

        if choice == "1":
            if not current:
                print("⚠️ URL has no activeCanvasID. Use 4 (click a Canvas), or 3/5 (enter ID).")
                continue
            if input("Save to list? (y/N): ").strip().lower() == "y":
                label = input("Label (e.g. Spam-Prod): ").strip()
                remember_canvas(current, label)
            return current

        if choice == "2":
            items = list_saved_canvases()
            if not items:
                print("No saved canvases yet. Use 3 to input and save, or 5 to open by ID.")
                continue
            for i, p in enumerate(items, 1):
                print(f"  {i}. {p.get('label', '')}  →  {p.get('id')}")
            idx = int(input("Index: ").strip()) - 1
            if idx < 0 or idx >= len(items):
                print("Invalid index")
                continue
            cid = str(items[idx]["id"])
            if page is not None:
                _navigate_page_to_canvas(page, cid)
            return cid

        if choice == "3":
            cid = input("Canvas ID: ").strip()
            if not cid:
                continue
            if input("Save to list? (Y/n): ").strip().lower() not in {"n", "no"}:
                label = input("Label: ").strip()
                remember_canvas(cid, label)
            if page is not None:
                _navigate_page_to_canvas(page, cid)
            return cid

        if choice == "4":
            if page is None:
                raise ValueError("Browser session required")
            input("\nClick the target Draft Canvas in the browser, then press Enter...")
            current = parse_canvas_id_from_url(page.url)
            if not current:
                print(
                    "Still cannot read activeCanvasID.\n"
                    "  · Make sure you are on Strategy Detail page\n"
                    "  · You must CLICK a Canvas (opening the list is not enough)\n"
                    "  · Or use 3/5 to input Canvas ID directly"
                )
                continue
            print(f"Read from URL: {current}")
            if input("Save to list? (y/N): ").strip().lower() == "y":
                remember_canvas(current, input("Label: ").strip())
            return current

        if choice == "5":
            cid = input("Canvas ID to open: ").strip()
            if not cid:
                continue
            if page is None:
                print(f"Open manually:\n{build_strategy_url(cid)}")
                return cid
            _navigate_page_to_canvas(page, cid)
            if input("Save to list? (Y/n): ").strip().lower() not in {"n", "no"}:
                remember_canvas(cid, input("Label: ").strip())
            return cid

        print(f"Invalid choice: {choice!r}. Please retry.")


def pick_target_canvas(page: Any) -> str:
    """Pick the TARGET Canvas where creation happens."""
    print("\n" + "#" * 60)
    print("Step 1 / Pick TARGET Canvas")
    print("#" * 60)
    print("This is where new Rule Groups/Rules will be created.")
    print("Click the target Draft Canvas (URL will include activeCanvasID).")
    input("\nPress Enter when ready to choose Canvas ID...")
    try:
        preview = parse_canvas_id_from_url(page.url)
    except Exception:
        preview = None
    if not preview:
        print(
            "\nTip: current URL does not include activeCanvasID yet.\n"
            "  Use option 4 (click a Canvas then re-read URL), or 3/5 (enter ID)."
        )
    cid = resolve_canvas_id(
        page,
        title="TARGET Canvas (creation destination)",
        hint="This CanvasID will be used for saveRuleGroup / saveRule.",
    )
    print(f"\n✓ TARGET Canvas ID: {cid}")
    input("Confirm creating on this Canvas. Press Enter to continue...")
    return cid


def pick_target_node(page: Any) -> str:
    """
    目标 node：决定 Rule Group list 是写到 sentence 还是 sentence_filter 等。
    """
    print("\n" + "#" * 60)
    print("Step 1.5 / Pick TARGET Node")
    print("#" * 60)
    print("Click the target node (e.g. sentence / sentence_filter) so URL includes activeProcessID.")
    input("\nPress Enter when ready to choose Node...")
    node = resolve_node_code(
        page,
        title="TARGET Node (creation destination)",
        hint="New Rule Groups/Rules will be created under this node's Rule Group list.",
        default="sentence",
    )
    print(f"\n✓ TARGET Node: {node}")
    input("Confirm creating on this Node. Press Enter to continue...")
    return node


def pick_source_canvas(page: Any) -> str:
    """Pick SOURCE Canvas (template import only; read-only)."""
    print("\n" + "-" * 60)
    print("Pick SOURCE Canvas (read-only; used for template import).")
    print("It can be different from the target. Switch in the browser first if needed.")
    input("\nPress Enter when ready...")
    cid = resolve_canvas_id(
        page,
        title="SOURCE Canvas (template import; read-only)",
        hint="Only used for queryRuleGroupList (no creation will happen here).",
    )
    print(f"\n✓ SOURCE Canvas ID: {cid}")
    input("Confirm importing from this Canvas. Press Enter to continue...")
    return cid


def _navigate_page_to_canvas(page: Any, canvas_id: str) -> None:
    url = build_strategy_url(canvas_id)
    page.goto(url, wait_until="domcontentloaded", timeout=60_000)
    print(f"Opened Canvas {canvas_id}")
