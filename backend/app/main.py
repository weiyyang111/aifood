"""FastAPI application entrypoint, lifecycle hooks, middleware, and unified error handlers."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.database import init_models
from app.core.exceptions import ERR_INTERNAL, ERR_VALIDATION, AppException
from app.core.redis import cache_client
from app.middlewares.request_id import RequestIDMiddleware
from app.schemas.common import get_request_id, ok


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Validate security posture, initialize SQLite dev tables when applicable, and warm up cache client."""
    settings.validate_production_security()
    if settings.DATABASE_URL.startswith("sqlite"):
        await init_models()
    await cache_client.init()
    try:
        yield
    finally:
        await cache_client.close()


app = FastAPI(
    title="食知方（aifood）API",
    version="0.2.0",
    description="AI 家庭厨房顾问后端服务：L1 规则引擎 + L2/L3 AI 编排与并行做饭顺序规划",
    lifespan=lifespan,
)

app.add_middleware(RequestIDMiddleware)
_cors_origins, _cors_credentials = settings.cors_config
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=_cors_credentials,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-Id"],
)


@app.exception_handler(AppException)
async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.http_status,
        content={
            "code": exc.code,
            "message": exc.message,
            "data": exc.data,
            "request_id": get_request_id(request),
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=400,
        content={
            "code": ERR_VALIDATION,
            "message": "请求参数校验失败",
            "data": {"errors": exc.errors()},
            "request_id": get_request_id(request),
        },
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    detail = str(exc) if settings.APP_DEBUG else "服务器内部错误"
    return JSONResponse(
        status_code=500,
        content={
            "code": ERR_INTERNAL,
            "message": detail,
            "data": None,
            "request_id": get_request_id(request),
        },
    )


@app.get("/health")
async def health_check(request: Request) -> dict:
    """Liveness and cache-mode health endpoint."""
    cache_mode = await cache_client.ping()
    return ok(
        request,
        {
            "status": "healthy",
            "env": settings.APP_ENV,
            "cache_mode": cache_mode,
        },
    )


app.include_router(api_router, prefix="/api/v1")
