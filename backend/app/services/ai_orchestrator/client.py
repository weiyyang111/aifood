"""OpenAI/Dify-compatible async LLM client with strict timeout, JSON fallback, and clean degradation."""

from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.core.config import settings

_JSON_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE | re.DOTALL)


def _strip_and_parse_json(content: str) -> dict[str, Any] | None:
    text = _JSON_FENCE_RE.sub("", content.strip()).strip()
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            try:
                parsed = json.loads(text[start : end + 1])
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                return None
        return None


class AIClient:
    """Lightweight async LLM client enforcing timeout, response_format fallback & circuit-breaker."""

    def __init__(self, timeout_seconds: float | None = None) -> None:
        self._timeout_override = timeout_seconds
        self.last_error: str | None = None

    @property
    def timeout_seconds(self) -> float:
        return self._timeout_override if self._timeout_override is not None else settings.LLM_TIMEOUT_SECONDS

    @property
    def is_configured(self) -> bool:
        return bool(settings.resolved_llm_api_key and settings.LLM_BASE_URL.strip())

    async def chat_json(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.2,
    ) -> tuple[dict[str, Any] | None, dict[str, Any], bool]:
        """Call chat completions endpoint and parse JSON.

        Returns `(parsed_dict, usage_dict, degraded)`.
        `degraded=True` signals callers to fall back to L1 rules without charging quota.
        """
        empty_usage = {"tokens_input": 0, "tokens_output": 0, "estimated_cost_fen": 0.0}
        self.last_error = None

        api_key = settings.resolved_llm_api_key
        base_url = settings.LLM_BASE_URL.strip()
        if not api_key or not base_url:
            self.last_error = "not_configured"
            return None, empty_usage, True

        endpoint = base_url.rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        }
        payload: dict[str, Any] = {
            "model": settings.LLM_MODEL,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": 4096,
            "response_format": {"type": "json_object"},
        }

        body: dict[str, Any] | None = None
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds, trust_env=False) as client:
                resp = await client.post(endpoint, headers=headers, json=payload)
                # Some providers reject OpenAI `response_format`; retry once without it
                if resp.status_code in (400, 422):
                    fallback_payload = {k: v for k, v in payload.items() if k != "response_format"}
                    resp = await client.post(endpoint, headers=headers, json=fallback_payload)
                if resp.status_code >= 400:
                    self.last_error = f"http_{resp.status_code}"
                    return None, empty_usage, True
                body = resp.json()
        except Exception as exc:
            self.last_error = f"exc:{type(exc).__name__}"
            return None, empty_usage, True

        choices = (body or {}).get("choices") or []
        content = ((choices[0].get("message") or {}).get("content") or "") if choices else ""
        parsed = _strip_and_parse_json(content)
        if parsed is None:
            self.last_error = "json_parse_failed"
            return None, empty_usage, True

        usage_raw = (body or {}).get("usage") or {}
        tokens_in = int(usage_raw.get("prompt_tokens", 0))
        tokens_out = int(usage_raw.get("completion_tokens", 0))
        # Rough conservative estimation in fen (0.01 CNY)
        est_fen = round((tokens_in * 0.0001 + tokens_out * 0.0003) * 100, 4)
        return parsed, {
            "tokens_input": tokens_in,
            "tokens_output": tokens_out,
            "estimated_cost_fen": est_fen,
        }, False


ai_client = AIClient()
