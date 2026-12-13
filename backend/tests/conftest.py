"""Shared pytest fixtures: seeded temporary SQLite DB, async HTTP client, and auth headers."""

from __future__ import annotations

from pathlib import Path
from typing import AsyncGenerator

from httpx import ASGITransport, AsyncClient
import pytest_asyncio

from app.core.config import settings
import app.core.database as db_mod
from app.core.redis import cache_client
from app.main import app
from app.scripts.seed_kb import seed_database


@pytest_asyncio.fixture(scope="session")
async def seeded_test_db(tmp_path_factory: pytest_asyncio.FixtureRequest) -> AsyncGenerator[str, None]:
    """Create a fresh temporary SQLite DB, initialize schema, and load all 745 seed items once."""
    db_file = Path(tmp_path_factory.mktemp("aifood_db")) / "test_aifood.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"

    settings.DATABASE_URL = db_url
    settings.REDIS_REQUIRED = False
    settings.LLM_API_KEY = ""
    settings.LLM_API_KEY_ENV = ""
    settings.LLM_BASE_URL = ""

    db_mod.configure_database(db_url)
    await db_mod.init_models(db_mod.engine)
    async with db_mod.AsyncSessionLocal() as session:
        await seed_database(session)

    yield db_url
    await db_mod.engine.dispose()


@pytest_asyncio.fixture()
async def client(seeded_test_db: str) -> AsyncGenerator[AsyncClient, None]:
    """Return AsyncClient wired directly to FastAPI app with clean memory cache per test."""
    cache_client.clear_memory()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


@pytest_asyncio.fixture()
async def auth_headers(client: AsyncClient) -> dict[str, str]:
    """Log in a fresh isolated test user and return Bearer headers."""
    from uuid import uuid4

    resp = await client.post("/api/v1/auth/wx-login", json={"code": f"pytest_{uuid4().hex[:8]}"})
    assert resp.status_code == 200
    token = resp.json()["data"]["access_token"]
    return {"Authorization": f"Bearer {token}"}
