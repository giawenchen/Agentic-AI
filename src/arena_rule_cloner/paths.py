from __future__ import annotations

from typing import Any, Union


PathSegment = Union[str, int]
JsonPath = tuple[PathSegment, ...]


def get_at(obj: Any, path: JsonPath) -> Any:
    cur = obj
    for seg in path:
        cur = cur[seg]
    return cur


def set_at(obj: Any, path: JsonPath, value: Any) -> None:
    if not path:
        raise ValueError("path 不能为空")
    *parents, last = path
    cur = obj
    for seg in parents:
        cur = cur[seg]
    cur[last] = value


def format_path(path: JsonPath, *, root_label: str = "") -> str:
    bits: list[str] = [root_label] if root_label else []
    for seg in path:
        if isinstance(seg, int):
            bits.append(f"[{seg}]")
        else:
            bits.append(str(seg))
    out = ""
    for b in bits:
        if b.startswith("["):
            out += b
        elif not out:
            out = b
        else:
            out += "." + b
    return out
