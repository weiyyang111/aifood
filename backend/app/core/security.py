"""JWT token issuance, verification, and FastAPI auth dependencies."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING

import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.exceptions import ERR_UNAUTHORIZED, AppException

if TYPE_CHECKING:
    from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def create_access_token(user_id: int, wx_openid: str) -> tuple[str, int]:
    """Issue a signed HS256 JWT token and return `(token, expires_in_seconds)`."""
    expires_in = settings.JWT_EXPIRE_MINUTES * 60
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "openid": wx_openid,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
    }
    token = jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    return token, expires_in


def decode_access_token(token: str) -> dict:
    """Validate JWT signature & expiry and return decoded claims."""
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )
    except jwt.PyJWTError as exc:
        raise AppException(
            ERR_UNAUTHORIZED,
            "登录态无效或已过期，请重新登录",
            http_status=401,
        ) from exc


async def _load_user_from_credentials(
    credentials: HTTPAuthorizationCredentials | None,
    db: AsyncSession,
    *,
    required: bool,
) -> "User | None":
    from app.models.user import User

    if credentials is None or not credentials.credentials:
        if required:
            raise AppException(ERR_UNAUTHORIZED, "请先登录后再操作", http_status=401)
        return None

    claims = decode_access_token(credentials.credentials)
    sub = claims.get("sub")
    if not sub or not str(sub).isdigit():
        raise AppException(ERR_UNAUTHORIZED, "无效的用户凭证", http_status=401)

    stmt = select(User).where(User.id == int(sub), User.status == 1)
    user = await db.scalar(stmt)
    if user is None:
        raise AppException(ERR_UNAUTHORIZED, "用户不存在或已禁用", http_status=401)
    return user


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> "User":
    """Require valid Bearer JWT and return active User ORM instance."""
    user = await _load_user_from_credentials(credentials, db, required=True)
    assert user is not None
    return user


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> "User | None":
    """Return active User if Authorization Bearer token is supplied, else None."""
    if credentials is None or not credentials.credentials:
        return None
    return await _load_user_from_credentials(credentials, db, required=True)
