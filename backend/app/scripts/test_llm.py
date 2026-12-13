"""Live LLM connectivity & end-to-end meal recommendation verification script."""

from __future__ import annotations

import asyncio
import sys
import time
from uuid import uuid4

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.config import settings
import app.core.database as db_mod
from app.core.redis import cache_client
from app.main import app
from app.models.knowledge import Ingredient
from app.services.ai_orchestrator.client import ai_client


async def verify_live_llm() -> int:
    print(
        f"[LLM CONFIG] base_url={settings.LLM_BASE_URL} | model={settings.LLM_MODEL} "
        f"| timeout={ai_client.timeout_seconds}s | configured={ai_client.is_configured}"
    )
    if not ai_client.is_configured:
        print("[FAIL] LLM client is not configured (missing LLM_BASE_URL or resolved API key).")
        return 1

    # 1. Direct Strict JSON ping
    t0 = time.perf_counter()
    parsed, usage, degraded = await ai_client.chat_json(
        [
            {
                "role": "system",
                "content": 'Return strict JSON only: {"ok": true, "model_ack": "<model>", "tip": "<short tip>"}',
            },
            {
                "role": "user",
                "content": "给一句西红柿炒鸡蛋的科学提鲜小技巧（20字以内）。",
            },
        ]
    )
    ping_ms = round((time.perf_counter() - t0) * 1000, 1)
    if degraded or not parsed:
        print(f"[FAIL] Direct chat_json degraded={degraded}, last_error={ai_client.last_error}")
        return 1
    print(f"[PASS 1/2] Direct JSON ping ({ping_ms} ms): parsed={parsed}, usage={usage}")

    # 2. End-to-end /api/v1/meals/recommend-by-ingredients using live model
    if settings.DATABASE_URL.startswith("sqlite"):
        await db_mod.init_models(db_mod.engine)
    cache_client.clear_memory()

    async with db_mod.AsyncSessionLocal() as session:
        ings = list(
            (
                await session.scalars(
                    select(Ingredient).where(Ingredient.name.in_(["西红柿", "鸡蛋", "青椒", "猪里脊", "嫩豆腐"]))
                )
            ).all()
        )
        ing_ids = [i.id for i in ings]
        if not ing_ids:
            print("[FAIL] Local DB has no seeded ingredients; run `python -m app.scripts.seed_kb` first.")
            return 1

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        login = await client.post("/api/v1/auth/wx-login", json={"code": f"live_llm_{uuid4().hex[:8]}"})
        if login.status_code != 200:
            print(f"[FAIL] wx-login failed: {login.status_code} {login.text}")
            return 1
        token = login.json()["data"]["access_token"]

        t1 = time.perf_counter()
        rec_resp = await client.post(
            "/api/v1/meals/recommend-by-ingredients",
            json={"ingredient_ids": ing_ids, "servings": 2, "stove_count": 2, "max_minutes": 45},
            headers={"Authorization": f"Bearer {token}"},
        )
        e2e_ms = round((time.perf_counter() - t1) * 1000, 1)
        if rec_resp.status_code != 200:
            print(f"[FAIL] recommend-by-ingredients HTTP {rec_resp.status_code}: {rec_resp.text}")
            return 1

        data = rec_resp.json()["data"]
        if data["degraded"]:
            print(f"[FAIL] Endpoint fell back to L1 rules (degraded=True), last_error={ai_client.last_error}")
            return 1
        if len(data["plans"]) != 3:
            print(f"[FAIL] Expected 3 plans, got {len(data['plans'])}")
            return 1

        titles = [f"{p['plan_key']}: {[r['title'] for r in p['recipes']]}" for p in data["plans"]]
        print(f"[PASS 2/2] E2E live recommend ({e2e_ms} ms): degraded={data['degraded']} | plans={titles}")
    return 0


def main() -> None:
    sys.exit(asyncio.run(verify_live_llm()))


if __name__ == "__main__":
    main()
