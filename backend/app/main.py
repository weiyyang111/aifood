"""FastAPI application entrypoint, lifecycle hooks, middleware, and unified error handlers."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select

from app.api.v1.router import api_router
from app.core.config import BACKEND_ROOT, settings
import app.core.database as db_mod
from app.core.database import init_models
from app.core.exceptions import ERR_INTERNAL, ERR_VALIDATION, AppException
from app.core.redis import cache_client
from app.middlewares.request_id import RequestIDMiddleware
from app.models.knowledge import Ingredient, ScienceArticle
from app.schemas.common import get_request_id, ok
from app.scripts.review_food_safety import approve_food_safety_articles, list_food_safety_articles
from app.scripts.seed_kb import DEFAULT_SEED_DIR, seed_database
from app.scripts.sync_cn_supplement import DEFAULT_CN_SUPPLEMENT_JSONL, sync_cn_supplement


def _resolve_seed_dir() -> Path | None:
    for cand in (Path("/app/seed_data"), Path("/seed_data"), DEFAULT_SEED_DIR):
        if (cand / "ingredients_seed.json").exists():
            return cand
    return None


def _resolve_cn_jsonl() -> Path | None:
    for cand in (
        Path("/app/cn_supplement_28_ingredients.jsonl"),
        Path("/cn_supplement_28_ingredients.jsonl"),
        DEFAULT_CN_SUPPLEMENT_JSONL,
    ):
        if cand.exists():
            return cand
    return None


async def bootstrap_database_if_empty() -> dict[str, int] | None:
    """Idempotently populate seed_data and CN supplement on first cold start against an empty DB."""
    async with db_mod.AsyncSessionLocal() as session:
        existing_count = int((await session.scalar(select(func.count(Ingredient.id)))) or 0)
        if existing_count > 0:
            return None

        seed_dir = _resolve_seed_dir()
        if seed_dir is None:
            return None

        counts = await seed_database(session, seed_dir=seed_dir)
        reviewer = (settings.AUTO_APPROVE_SAFETY_REVIEWER or "").strip()

        cn_jsonl = _resolve_cn_jsonl()
        if cn_jsonl is not None:
            cn_stats = await sync_cn_supplement(
                session,
                jsonl_path=cn_jsonl,
                approve_safety=bool(reviewer),
                reviewer=reviewer or None,
            )
            counts["cn_supplement_inserted"] = cn_stats["inserted"]

        if reviewer:
            critical_articles = await list_food_safety_articles(session)
            pending_ids = [a.id for a in critical_articles if a.review_status != "approved"]
            if pending_ids:
                approved_ids = await approve_food_safety_articles(session, pending_ids, reviewer)
                counts["safety_articles_approved"] = len(approved_ids)

        return counts


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Validate security posture, initialize schema when applicable, bootstrap empty DB, and warm up cache."""
    settings.validate_production_security()
    db_url = settings.resolved_database_url
    if settings.AUTO_INIT_DB and db_url.startswith(("sqlite", "mysql")):
        await init_models()
    if settings.AUTO_SEED_ON_EMPTY:
        await bootstrap_database_if_empty()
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
