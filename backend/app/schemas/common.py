"""Unified API response envelope and helper constructors."""

from __future__ import annotations

from typing import Generic, TypeVar

from fastapi import Request
from pydantic import BaseModel

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """Standard response wrapper defined in Section 5.1."""

    code: int = 0
    message: str = "ok"
    data: T
    request_id: str = "req_unknown"


def get_request_id(request: Request) -> str:
    """Extract request_id attached by RequestIDMiddleware."""
    return getattr(request.state, "request_id", "req_unknown")


def ok(request: Request, data: T, message: str = "ok", code: int = 0) -> dict:
    """Build a JSON-serializable response envelope dictionary."""
    return {
        "code": code,
        "message": message,
        "data": data,
        "request_id": get_request_id(request),
    }
