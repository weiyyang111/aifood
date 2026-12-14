"""Tests for WeChat CloudRun runtime, MySQL 8 DDL compilation, header trust, and empty-DB bootstrap."""

from __future__ import annotations

from pathlib import Path
from uuid import uuid4

from httpx import AsyncClient
import pytest
from sqlalchemy import func, select
from sqlalchemy.dialects import mysql
from sqlalchemy.schema import CreateTable

from app.core.config import Settings, settings
import app.core.database as db_mod
from app.main import bootstrap_database_if_empty
from app.models.knowledge import Ingredient, KnowledgeChunk, ScienceArticle


def test_resolved_database_url_supports_cloudrun_mysql_env() -> None:
    cfg = Settings(
        _env_file=None,
        MYSQL_USERNAME="root",
        MYSQL_PASSWORD="p@ss/word#123",
        MYSQL_ADDRESS="10.0.1.8:3306",
        MYSQL_DATABASE="aifood_prod",
    )
    url = cfg.resolved_database_url
    assert url.startswith("mysql+aiomysql://root:p%40ss%2Fword%23123@10.0.1.8:3306/aifood_prod")
    assert "charset=utf8mb4" in url

    explicit_mysql = Settings(
        _env_file=None,
        DATABASE_URL="mysql+aiomysql://u:p@db:3306/aifood",
        MYSQL_ADDRESS="10.0.1.8:3306",
        MYSQL_USERNAME="ignored",
    )
    assert explicit_mysql.resolved_database_url == "mysql+aiomysql://u:p@db:3306/aifood?charset=utf8mb4"


def test_all_18_models_compile_cleanly_for_mysql8() -> None:
    import app.models  # noqa: F401

    dialect = mysql.dialect()
    assert len(db_mod.Base.metadata.tables) == 18
    for tbl in db_mod.Base.metadata.tables.values():
        ddl = str(CreateTable(tbl).compile(dialect=dialect))
        assert tbl.name in ddl


def test_cloudrun_security_gate_allows_gateway_auth_without_wx_secret() -> None:
    cfg = Settings(
        _env_file=None,
        APP_ENV="production",
        APP_DEBUG=False,
        ALLOW_DEV_WX_LOGIN=False,
        TRUST_WX_CLOUDRUN_HEADERS=True,
        JWT_SECRET_KEY="K9#mP2$vL8qR4!xW7zN3&bF6cT1*jY5hD0",
        CORS_ALLOWED_ORIGINS="https://servicewechat.com",
    )
    cfg.validate_production_security()

    bad_cfg = Settings(
        _env_file=None,
        APP_ENV="production",
        APP_DEBUG=False,
        ALLOW_DEV_WX_LOGIN=True,
        TRUST_WX_CLOUDRUN_HEADERS=True,
        JWT_SECRET_KEY="K9#mP2$vL8qR4!xW7zN3&bF6cT1*jY5hD0",
    )
    with pytest.raises(RuntimeError, match="ALLOW_DEV_WX_LOGIN"):
        bad_cfg.validate_production_security()


@pytest.mark.asyncio
async def test_wx_login_trusts_cloudrun_headers_only_when_enabled(client: AsyncClient) -> None:
    spoof_openid = f"cloud_openid_{uuid4().hex[:8]}"
    prev_trust = settings.TRUST_WX_CLOUDRUN_HEADERS
    try:
        # When disabled, X-WX-OPENID header must be ignored
        settings.TRUST_WX_CLOUDRUN_HEADERS = False
        r_untrusted = await client.post(
            "/api/v1/auth/wx-login",
            json={"code": f"local_{uuid4().hex[:8]}"},
            headers={"X-WX-OPENID": spoof_openid},
        )
        assert r_untrusted.status_code == 200
        uid_untrusted = r_untrusted.json()["data"]["user"]["id"]

        # When enabled inside CloudRun gateway, same X-WX-OPENID maps deterministically to same user
        settings.TRUST_WX_CLOUDRUN_HEADERS = True
        r_trusted_1 = await client.post(
            "/api/v1/auth/wx-login",
            json={"code": "unused_1"},
            headers={"X-WX-OPENID": spoof_openid, "X-WX-UNIONID": "union_abc"},
        )
        r_trusted_2 = await client.post(
            "/api/v1/auth/wx-login",
            json={"code": "unused_2"},
            headers={"X-WX-OPENID": spoof_openid},
        )
        assert r_trusted_1.status_code == 200 and r_trusted_2.status_code == 200
        uid_1 = r_trusted_1.json()["data"]["user"]["id"]
        uid_2 = r_trusted_2.json()["data"]["user"]["id"]
        assert uid_1 == uid_2
        assert uid_1 != uid_untrusted
    finally:
        settings.TRUST_WX_CLOUDRUN_HEADERS = prev_trust


@pytest.mark.asyncio
async def test_bootstrap_database_if_empty_populates_and_skips_when_nonempty(tmp_path: Path) -> None:
    prev_db_url = settings.DATABASE_URL
    prev_reviewer = settings.AUTO_APPROVE_SAFETY_REVIEWER
    prev_engine = db_mod.engine
    prev_session_maker = db_mod.AsyncSessionLocal

    boot_db = tmp_path / "cloudrun_boot.db"
    boot_url = f"sqlite+aiosqlite:///{boot_db.as_posix()}"

    try:
        settings.DATABASE_URL = boot_url
        settings.AUTO_APPROVE_SAFETY_REVIEWER = "杨伟亚"
        db_mod.configure_database(boot_url)
        await db_mod.init_models(db_mod.engine)

        res = await bootstrap_database_if_empty()
        assert res is not None
        assert res["ingredients"] == 100
        assert res["cn_supplement_inserted"] == 168
        assert res["safety_articles_approved"] == 8

        async with db_mod.AsyncSessionLocal() as session:
            ing_cnt = int((await session.scalar(select(func.count(Ingredient.id)))) or 0)
            kc_cnt = int((await session.scalar(select(func.count(KnowledgeChunk.id)))) or 0)
            approved_crit = int(
                (
                    await session.scalar(
                        select(func.count(ScienceArticle.id)).where(
                            ScienceArticle.safety_level == "food_safety_critical",
                            ScienceArticle.review_status == "approved",
                        )
                    )
                )
                or 0
            )
            assert ing_cnt == 100
            assert kc_cnt == 318  # 100 ingredients + 50 articles + 168 CN supplement
            assert approved_crit == 8

        # Second call on non-empty DB returns None immediately
        assert await bootstrap_database_if_empty() is None
    finally:
        await db_mod.engine.dispose()
        settings.DATABASE_URL = prev_db_url
        settings.AUTO_APPROVE_SAFETY_REVIEWER = prev_reviewer
        db_mod.engine = prev_engine
        db_mod.AsyncSessionLocal = prev_session_maker
