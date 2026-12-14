"""WeChat MiniProgram authentication and user preference routes."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import ERR_UNAUTHORIZED, AppException
from app.core.security import create_access_token, get_current_user
from app.middlewares.quota import get_daily_quota_remaining
from app.models.user import User
from app.schemas.auth import UpdatePreferencesRequest, WxLoginRequest
from app.schemas.common import ok

router = APIRouter(tags=["Auth & User"])


def _serialize_user(user: User) -> dict:
    return {
        "id": user.id,
        "nickname": user.nickname,
        "membership_tier": user.membership_tier,
        "default_servings": user.default_servings,
        "default_stove_count": user.default_stove_count,
        "has_rice_cooker": user.has_rice_cooker,
        "allergen_tags": list(user.allergen_tags or []),
        "disliked_ingredients": list(user.disliked_ingredients or []),
    }


async def _resolve_wx_openid(code: str, request: Request | None = None) -> tuple[str, str | None]:
    if settings.TRUST_WX_CLOUDRUN_HEADERS and request is not None:
        cloud_openid = (request.headers.get("x-wx-openid") or "").strip()
        if cloud_openid:
            cloud_unionid = (request.headers.get("x-wx-unionid") or "").strip() or None
            return cloud_openid, cloud_unionid

    if settings.WECHAT_APP_ID and settings.WECHAT_APP_SECRET:
        url = "https://api.weixin.qq.com/sns/jscode2session"
        params = {
            "appid": settings.WECHAT_APP_ID,
            "secret": settings.WECHAT_APP_SECRET,
            "js_code": code,
            "grant_type": "authorization_code",
        }
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(url, params=params)
            data = resp.json()
        openid = data.get("openid")
        if not openid:
            raise AppException(ERR_UNAUTHORIZED, f"微信登录失败: {data.get('errmsg', 'invalid code')}", http_status=401)
        return str(openid), data.get("unionid")

    if settings.ALLOW_DEV_WX_LOGIN:
        return f"dev_{code}", None
    raise AppException(ERR_UNAUTHORIZED, "未配置微信 AppID/AppSecret，无法完成登录", http_status=401)


@router.post("/auth/wx-login")
async def wx_login(
    req: WxLoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Exchange WeChat login code for JWT token and user profile."""
    openid, unionid = await _resolve_wx_openid(req.code, request)
    user = await db.scalar(select(User).where(User.wx_openid == openid))
    is_new_user = False

    if user is None:
        is_new_user = True
        user = User(
            wx_openid=openid,
            wx_unionid=unionid,
            nickname=req.nickname or "厨房新朋友",
            avatar_url=req.avatar_url,
        )
        db.add(user)
        await db.flush()
    else:
        if req.nickname:
            user.nickname = req.nickname
        if req.avatar_url:
            user.avatar_url = req.avatar_url
        if unionid and not user.wx_unionid:
            user.wx_unionid = unionid

    await db.commit()
    await db.refresh(user)

    token, expires_in = create_access_token(user.id, user.wx_openid)
    quota_remaining = await get_daily_quota_remaining(db, user)
    return ok(
        request,
        {
            "access_token": token,
            "expires_in": expires_in,
            "is_new_user": is_new_user,
            "user": _serialize_user(user),
            "daily_quota_remaining": quota_remaining,
        },
    )


@router.get("/users/me")
async def get_me(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Return current user profile and remaining daily AI quota."""
    quota_remaining = await get_daily_quota_remaining(db, current_user)
    return ok(
        request,
        {
            "user": _serialize_user(current_user),
            "daily_quota_remaining": quota_remaining,
        },
    )


@router.put("/users/me/preferences")
async def update_preferences(
    req: UpdatePreferencesRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Update servings, stove configuration, allergens, and disliked ingredients."""
    if req.nickname is not None:
        current_user.nickname = req.nickname
    if req.default_servings is not None:
        current_user.default_servings = req.default_servings
    if req.default_stove_count is not None:
        current_user.default_stove_count = req.default_stove_count
    if req.has_rice_cooker is not None:
        current_user.has_rice_cooker = req.has_rice_cooker
    if req.allergen_tags is not None:
        current_user.allergen_tags = sorted({tag.strip() for tag in req.allergen_tags if tag.strip()})
    if req.disliked_ingredients is not None:
        current_user.disliked_ingredients = list(dict.fromkeys(req.disliked_ingredients))

    await db.commit()
    await db.refresh(current_user)
    return ok(request, {"user": _serialize_user(current_user)})
