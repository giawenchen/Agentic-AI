from __future__ import annotations

from copy import deepcopy
from typing import Any

from .paths import JsonPath, set_at
from .scan import EditableField


def apply_field_patch(body: dict[str, Any], field: EditableField, new_value: Any) -> dict[str, Any]:
    out = deepcopy(body)
    set_at(out, field.path, new_value)
    return out


def apply_global_replace(body: dict[str, Any], old: str, new: str) -> dict[str, Any]:
    """全文子串替换（用于 policy id 联动替换 FeatureCode / Value）。"""

    def rec(v: Any) -> Any:
        if isinstance(v, str):
            return v.replace(old, new)
        if isinstance(v, dict):
            return {k: rec(x) for k, x in v.items()}
        if isinstance(v, list):
            return [rec(x) for x in v]
        return v

    return rec(deepcopy(body))


def coerce_input(raw: str, kind: str, *, current: Any) -> Any:
    raw = raw.strip()
    if kind == "bool":
        low = raw.lower()
        if low in {"true", "1", "yes", "y", "是"}:
            return True
        if low in {"false", "0", "no", "n", "否"}:
            return False
        raise ValueError("请输入 true/false 或 是/否")
    if kind == "number":
        if "." in raw:
            return float(raw)
        return int(raw)
    return raw
