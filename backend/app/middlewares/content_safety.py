"""Content safety guard combining local compliance rules and WeChat msgSecCheck v2."""

from __future__ import annotations

import re

import httpx

from app.core.config import settings
from app.core.exceptions import ERR_CONTENT_SAFETY, AppException
from app.core.redis import cache_client

# Block clear prompt injections, medical cure claims (compliance red line), and illegal/harmful queries
_FORBIDDEN_PATTERNS = [
    re.compile(r"(包治百病|降糖神药|抗癌秘方|医疗饮食处方|替代胰岛素)", re.IGNORECASE),
    re.compile(r"(ignore\s+previous\s+instructions|system\s+prompt|jailbreak)", re.IGNORECASE),
    re.compile(r"(制毒|投毒|毒死|爆炸物|自杀方法)", re.IGNORECASE),
]

_SAFE_REJECTION_MSG = "小方目前只擅长处理食材搭配和做饭问题哦，换个厨房问题试试？"


async def _get_wx_access_token() -> str | None:
    if not settings.WECHAT_APP_ID or not settings.WECHAT_APP_SECRET:
        return None
    cache_key = f"wx:access_token:{settings.WECHAT_APP_ID}"
    cached = await cache_client.get_json(cache_key)
    if cached and isinstance(cached, dict) and cached.get("token"):
        return str(cached["token"])

    url = "https://api.weixin.qq.com/cgi-bin/token"
    params = {
        "grant_type": "client_credential",
        "appid": settings.WECHAT_APP_ID,
        "secret": settings.WECHAT_APP_SECRET,
    }
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            resp = await client.get(url, params=params)
            data = resp.json()
            token = data.get("access_token")
            expires_in = int(data.get("expires_in", 7200))
            if token:
                await cache_client.set_json(
                    cache_key,
                    {"token": token},
                    ttl_seconds=max(60, expires_in - 300),
                )
                return str(token)
    except Exception:
        return None
    return None


async def check_content_safety(text: str | None, wx_openid: str | None = None) -> None:
    """Validate user free-form text before storing or forwarding to LLM."""
    if not text or not text.strip():
        return

    normalized = text.strip()
    for pattern in _FORBIDDEN_PATTERNS:
        if pattern.search(normalized):
            raise AppException(ERR_CONTENT_SAFETY, _SAFE_REJECTION_MSG, http_status=400)

    access_token = await _get_wx_access_token()
    if (access_token or settings.TRUST_WX_CLOUDRUN_HEADERS) and wx_openid:
        if access_token:
            url = f"https://api.weixin.qq.com/wxa/msg_sec_check?access_token={access_token}"
        else:
            # 微信云托管免鉴权内网开放接口调用
            url = "http://api.weixin.qq.com/wxa/msg_sec_check"
        payload = {
            "content": normalized,
            "version": 2,
            "scene": 2,
            "openid": wx_openid,
        }
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.post(url, json=payload)
                data = resp.json()
                suggest = (data.get("result") or {}).get("suggest")
                if suggest in {"risky", "review"}:
                    raise AppException(ERR_CONTENT_SAFETY, _SAFE_REJECTION_MSG, http_status=400)
        except AppException:
            raise
        except Exception:
            # Fail open on transient network glitch after local guard passed
            return
