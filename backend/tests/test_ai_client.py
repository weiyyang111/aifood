"""Unit tests for LLM API key resolution, response_format fallback, and timeout degradation."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.core.config import Settings, settings
from app.services.ai_orchestrator.client import AIClient


def test_resolved_llm_api_key_from_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CUSTOM_TEST_LLM_KEY", "sk-test-env-123")
    cfg = Settings(
        _env_file=None,
        LLM_API_KEY="",
        LLM_API_KEY_ENV="CUSTOM_TEST_LLM_KEY",
    )
    assert cfg.resolved_llm_api_key == "sk-test-env-123"


@pytest.mark.asyncio
async def test_chat_json_retries_without_response_format_on_400(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "LLM_API_KEY", "sk-mock")
    monkeypatch.setattr(settings, "LLM_BASE_URL", "https://mock.llm/v1")
    monkeypatch.setattr(settings, "LLM_MODEL", "deepseek/deepseek-v4-flash")

    req = httpx.Request("POST", "https://mock.llm/v1/chat/completions")
    resp_400 = httpx.Response(400, json={"error": "response_format unsupported"}, request=req)
    resp_200 = httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": '```json\n{"ok": true, "tip": "少盐提鲜"}\n```'}}],
            "usage": {"prompt_tokens": 12, "completion_tokens": 8},
        },
        request=req,
    )

    mock_post = AsyncMock(side_effect=[resp_400, resp_200])
    client = AIClient(timeout_seconds=5.0)
    with patch("httpx.AsyncClient.post", new=mock_post):
        parsed, usage, degraded = await client.chat_json([{"role": "user", "content": "hi"}])

    assert degraded is False
    assert parsed == {"ok": True, "tip": "少盐提鲜"}
    assert usage["tokens_input"] == 12
    assert mock_post.await_count == 2
    assert "response_format" in mock_post.await_args_list[0].kwargs["json"]
    assert "response_format" not in mock_post.await_args_list[1].kwargs["json"]


@pytest.mark.asyncio
async def test_chat_json_timeout_degrades_cleanly(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "LLM_API_KEY", "sk-mock")
    monkeypatch.setattr(settings, "LLM_BASE_URL", "https://mock.llm/v1")

    client = AIClient(timeout_seconds=1.0)
    with patch("httpx.AsyncClient.post", new=AsyncMock(side_effect=httpx.TimeoutException("timed out"))):
        parsed, usage, degraded = await client.chat_json([{"role": "user", "content": "hi"}])

    assert parsed is None
    assert degraded is True
    assert usage["tokens_input"] == 0
    assert client.last_error == "exc:TimeoutException"
