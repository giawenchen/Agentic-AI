"""
Session context: use the logged-in user's email as the ONLY Owner (never clone Owner from templates).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_EMAIL = re.compile(r"[\w.+-]+@bytedance\.com", re.I)
_CONFIG = Path.home() / ".arena_rule_cloner" / "session.json"


@dataclass
class AppSession:
    owner_email: str
    target_canvas_id: str = ""
    target_node_code: str = "sentence"


def _load_cached_owner() -> str | None:
    if not _CONFIG.is_file():
        return None
    try:
        data = json.loads(_CONFIG.read_text(encoding="utf-8"))
        e = str(data.get("owner_email") or "").strip()
        return e if _EMAIL.fullmatch(e) else None
    except Exception:
        return None


def _cache_owner(email: str) -> None:
    _CONFIG.parent.mkdir(parents=True, exist_ok=True)
    _CONFIG.write_text(
        json.dumps({"owner_email": email}, indent=2) + "\n",
        encoding="utf-8",
    )


def _find_email_in_obj(obj: Any) -> str | None:
    if isinstance(obj, str):
        m = _EMAIL.search(obj)
        return m.group(0).lower() if m else None
    if isinstance(obj, dict):
        for k in ("email", "email_address", "user_email", "owner_email", "OwnerEmail"):
            if k in obj:
                found = _find_email_in_obj(obj[k])
                if found:
                    return found
        for v in obj.values():
            found = _find_email_in_obj(v)
            if found:
                return found
    if isinstance(obj, list):
        for x in obj:
            found = _find_email_in_obj(x)
            if found:
                return found
    return None


def detect_owner_email_from_page(page: Any) -> str | None:
    """从页面环境 / 已登录接口尝试读取当前用户邮箱。"""
    result = page.evaluate(
        """async () => {
            const found = [];
            const re = /[\\w.+-]+@bytedance\\.com/i;
            const push = (s) => {
                if (typeof s === 'string') {
                    const m = s.match(re);
                    if (m) found.push(m[0].toLowerCase());
                }
            };
            // localStorage / sessionStorage
            for (const store of [localStorage, sessionStorage]) {
                try {
                    for (let i = 0; i < store.length; i++) {
                        push(store.getItem(store.key(i)));
                    }
                } catch (e) {}
            }
            // 常见全局对象
            const globals = [
                window.__user, window.userInfo, window.currentUser,
                window.__STORE__?.user, window.gfdatav1?.user,
            ];
            for (const g of globals) {
                if (!g) continue;
                push(g.email); push(g.email_address); push(g.user_email);
                try { push(JSON.stringify(g)); } catch (e) {}
            }
            // poll_init（Arena 元数据）
            try {
                const res = await fetch(
                    '/api/arena/no_auth/meta/poll_init?NeedConvoUnreadCount=false',
                    { credentials: 'include' }
                );
                const text = await res.text();
                const m = text.match(re);
                if (m) found.push(m[0].toLowerCase());
            } catch (e) {}
            return found.length ? found[0] : null;
        }"""
    )
    if isinstance(result, str) and _EMAIL.fullmatch(result):
        return result.lower()
    return None


def apply_owner_to_payload(payload: dict[str, Any], owner_email: str) -> None:
    """将 Rule Group + 所有 Rule/分支的 Owner 统一为当前登录用户。"""
    rg = payload.get("rule_group")
    if isinstance(rg, dict):
        rg["OwnerEmail"] = owner_email
    for rule in payload.get("rules") or []:
        if not isinstance(rule, dict):
            continue
        rule["OwnerEmail"] = owner_email
        branches = (rule.get("Action") or {}).get("ActionBranchRules") or []
        for br in branches:
            if isinstance(br, dict):
                br["OwnerEmail"] = [owner_email]


def resolve_owner_email(page: Any | None) -> str:
    """
    Resolve Owner email once at session start.
    This email will be used for Rule Group / Rules / Branches across the whole session.
    """
    print("\n" + "=" * 60)
    print("Owner email (always use the logged-in user; never clone Owner from templates)")
    print("=" * 60)

    detected: str | None = None
    if page is not None:
        try:
            detected = detect_owner_email_from_page(page)
        except Exception:
            detected = None

    cached = _load_cached_owner()

    if detected:
        print(f"Detected from page/session: {detected}")
    if cached and cached != detected:
        print(f"Last used: {cached}")

    default = detected or cached or ""
    if default:
        ans = input(f"\nUse this Owner email [{default}] (Enter to confirm): ").strip()
        email = (ans or default).lower()
    else:
        email = input("\nAuto-detect failed. Please type your @bytedance.com email: ").strip().lower()

    if not _EMAIL.fullmatch(email):
        raise ValueError(f"Invalid email: {email!r} (must be *@bytedance.com)")

    _cache_owner(email)
    print(f"✓ Owner is locked for this session: {email}")
    return email
