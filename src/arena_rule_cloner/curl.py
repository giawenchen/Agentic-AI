from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional


@dataclass(frozen=True)
class CurlRequest:
    url: str
    json_body: dict[str, Any]


_URL_RE = re.compile(r"curl\s+(?:-s\s+)?'(?P<url>[^']+)'")
_DATA_RAW_RE = re.compile(r"--data-raw\s+(?P<body>\$?'(?:\\'|[^'])*'|\"(?:\\\"|[^\"])*\")")


def _unquote_shell_string(s: str) -> str:
    s = s.strip()
    if s.startswith("$'") and s.endswith("'"):
        # Bash ANSI-C quoting. Interpret common escapes.
        inner = s[2:-1]
        return bytes(inner, "utf-8").decode("unicode_escape")
    if (s.startswith("'") and s.endswith("'")) or (s.startswith('"') and s.endswith('"')):
        return s[1:-1]
    return s


def parse_curl_text(curl_text: str) -> CurlRequest:
    m_url = _URL_RE.search(curl_text)
    if not m_url:
        raise ValueError("未找到 curl URL（期望形如：curl 'https://...')）")

    m_body = _DATA_RAW_RE.search(curl_text)
    if not m_body:
        raise ValueError("未找到 --data-raw ...（请用 DevTools 的 Copy as cURL，且包含请求体）")

    url = m_url.group("url")
    body_raw = _unquote_shell_string(m_body.group("body"))

    try:
        body = json.loads(body_raw)
    except json.JSONDecodeError as e:
        raise ValueError(f"请求体不是合法 JSON：{e}") from e

    if not isinstance(body, dict):
        raise ValueError("请求体 JSON 必须是 object（字典）")

    return CurlRequest(url=url, json_body=body)


def load_curl_or_json(path: str | Path) -> tuple[Optional[str], dict[str, Any]]:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    # Heuristic: if file starts with '{' treat as JSON body only.
    stripped = text.lstrip()
    if stripped.startswith("{"):
        body = json.loads(stripped)
        if not isinstance(body, dict):
            raise ValueError("JSON 文件根必须是 object")
        return None, body

    req = parse_curl_text(text)
    return req.url, req.json_body

