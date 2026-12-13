"""OpenAI/Dify-compatible async LLM client with strict 8s timeout and clean degradation."""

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
    """Lightweight async LLM client enforcing timeout & circuit-breaker fallback."""

    def __init__(self, timeout_seconds: float | None = None) -> None:
        self.timeout_seconds = timeout_seconds or settings.LLM_TIMEOUT_SECONDS

    @property
    def is_configured(self) -> bool:
        return bool(settings.LLM_API_KEY and settings.LLM_BASE_URL)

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
        if not self.is_configured:
            return None, {"tokens_input": 0, "tokens_output": 0, "estimated_cost_fen": 0.0}, True

        endpoint = settings.LLM_BASE_URL.rstrip("/") + "/chat/completions"
        headers = {
            "Authorization": f"Bearer {settings.LLM_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": settings.LLM_MODEL,
            "messages": messages,
            "temperature": temperature,
            "response_format": {"type": "json_object"},
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                resp = await client.post(endpoint, headers=headers, json=payload)
                if resp.status_code >= 400:
                    return None, {"tokens_input": 0, "tokens_output": 0, "estimated_cost_fen": 0.0}, True
                body = resp.json()
        except Exception:
            return None, {"tokens_input": 0, "tokens_output": 0, "estimated_cost_fen": 0.0}, True

        choices = body.get("choices") or []
        content = ((choices[0].get("message") or {}).get("content") or "") if choices else ""
        parsed = _strip_and_parse_json(content)
        if parsed is None:
            return None, {"tokens_input": 0, "tokens_output": 0, "estimated_cost_fen": 0.0}, True

        usage_raw = body.get("usage") or {}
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
