"""Provider-agnostic OpenAI-compatible chat client (Groq / Gemini OpenAI endpoint / OpenRouter) (WP-026).

- Configured only by env (LLM_BASE_URL, LLM_API_KEY, LLM_MODEL, LLM_FALLBACK_MODEL, LLM_MODE).
- Retries 429 / 5xx / network errors with exponential backoff, then tries the fallback model.
- Raises LLMUnavailable so callers can switch to the deterministic fallback mode.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections import OrderedDict
from typing import Any

import httpx


class LLMUnavailable(RuntimeError):
    """No usable LLM (no key, rate-limited, provider down)."""


def _cfg() -> dict[str, Any]:
    return {
        "base": os.environ.get("LLM_BASE_URL", "https://api.groq.com/openai/v1").rstrip("/"),
        "key": os.environ.get("LLM_API_KEY", ""),
        "model": os.environ.get("LLM_MODEL") or "openai/gpt-oss-20b",
        "fallback": os.environ.get("LLM_FALLBACK_MODEL") or "openai/gpt-oss-120b",
        "mode": os.environ.get("LLM_MODE", "auto"),
        "timeout": float(os.environ.get("LLM_TIMEOUT_S", "25")),
    }


def llm_enabled() -> bool:
    c = _cfg()
    return bool(c["key"]) and c["mode"] != "fallback"


_CACHE: OrderedDict[str, dict[str, Any]] = OrderedDict()
_CACHE_MAX = 256


def chat(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    *,
    temperature: float = 0.0,
    max_tokens: int = 900,
    response_format: dict[str, Any] | None = None,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Return the first choice's message dict. Deterministic (temperature 0) requests are cached in memory."""
    c = _cfg()
    if not llm_enabled():
        raise LLMUnavailable("LLM disabled (no key or LLM_MODE=fallback)")
    body: dict[str, Any] = {"messages": messages, "temperature": temperature, "max_tokens": max_tokens}
    if tools:
        body["tools"] = tools
        body["tool_choice"] = "auto"
    if response_format:
        body["response_format"] = response_format
    key = hashlib.sha256(json.dumps(body, sort_keys=True, default=str).encode()).hexdigest()
    if use_cache and temperature == 0 and key in _CACHE:
        _CACHE.move_to_end(key)
        return _CACHE[key]
    last_err = "unknown"
    for model in (c["model"], c["fallback"]):
        for attempt in range(3):
            try:
                r = httpx.post(
                    f"{c['base']}/chat/completions",
                    json={**body, "model": model},
                    timeout=c["timeout"],
                    headers={"Authorization": f"Bearer {c['key']}", "User-Agent": "aiops-copilot"},
                )
            except httpx.HTTPError as exc:
                last_err = type(exc).__name__
                time.sleep(0.8 * 2**attempt)
                continue
            if r.status_code == 200:
                msg = r.json()["choices"][0]["message"]
                msg["_model"] = model
                if use_cache and temperature == 0:
                    _CACHE[key] = msg
                    if len(_CACHE) > _CACHE_MAX:
                        _CACHE.popitem(last=False)
                return msg
            last_err = f"HTTP {r.status_code}"
            if r.status_code in (429, 500, 502, 503, 504):
                retry_after = float(r.headers.get("retry-after", 0) or 0)
                time.sleep(min(max(retry_after, 0.8 * 2**attempt), 6))
                continue
            break  # 4xx other than 429: try fallback model
    raise LLMUnavailable(f"LLM call failed ({last_err})")
