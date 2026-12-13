"""Unified application exception types and business error codes."""

from __future__ import annotations

from typing import Any

# Business error codes aligned with Section 5.1 of the MVP design spec
ERR_OK = 0
ERR_VALIDATION = 40001
ERR_CONTENT_SAFETY = 40003
ERR_UNAUTHORIZED = 40101
ERR_NOT_FOUND = 40401
ERR_ALLERGEN_CONFLICT = 42201
ERR_QUOTA_EXCEEDED = 42901
ERR_INTERNAL = 50000
ERR_LLM_DEGRADED = 50301


class AppException(Exception):
    """Structured exception rendered into the standard API envelope."""

    def __init__(
        self,
        code: int,
        message: str,
        *,
        http_status: int = 400,
        data: Any = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.data = data
