"""Tests for bridging 168 original CN supplement items into RAG chunks, ingredient profiles, and APIs."""

from __future__ import annotations

import json
from pathlib import Path

from httpx import AsyncClient
import pytest
from sqlalchemy import func, select

import app.core.database as db_mod
from app.models.knowledge import Ingredient, KnowledgeChunk, Recipe, RecipeIngredient, ScienceArticle
from app.scripts.check_integrity import verify_database_integrity
from app.scripts.seed_kb import seed_database
from app.scripts.sync_cn_supplement import (
    DEFAULT_CN_SUPPLEMENT_JSONL,
    revoke_cn_safety_chunks,
    sync_cn_supplement,
)
from app.services.rag.hybrid_search import search_knowledge


@pytest.mark.asyncio
async def test_copyright_gate_rejects_unverified_records(tmp_path: Path, seeded_test_db: str) -> None:
    bad_jsonl = tmp_path / "bad_unverified.jsonl"
    first_row = json.loads(DEFAULT_CN_SUPPLEMENT_JSONL.read_text(encoding="utf-8").splitlines()[0])
    first_row["rights_status"] = "unverified"
    bad_jsonl.write_text(json.dumps(first_row, ensure_ascii=False) + "\n", encoding="utf-8")

    async with db_mod.AsyncSessionLocal() as session:
        with pytest.raises(ValueError, match="rights_status"):
            await sync_cn_supplement(session, jsonl_path=bad_jsonl)


@pytest.mark.asyncio
async def test_cn_supplement_sync_idempotency_safety_gate_and_apis(
    client: AsyncClient,
    auth_headers: dict[str, str],
) -> None:
    # 1. First sync (default safe mode: 125 approved, 43 high-risk draft)
    async with db_mod.AsyncSessionLocal() as session:
        stats1 = await sync_cn_supplement(session)
        assert stats1["items_read"] == 168
        assert stats1["normal_approved"] == 125
        assert stats1["safety_draft"] == 43
        assert stats1["safety_approved"] == 0
        assert stats1["ingredients_enriched"] == 28
        assert stats1["inserted"] == 168
        assert stats1["updated"] == 0

        # 2. Second sync must be 100% idempotent
        stats2 = await sync_cn_supplement(session)
        assert stats2["inserted"] == 0
        assert stats2["updated"] == 168

        # 3. Normal CN supplement chunks are searchable in RAG
        hits_normal = await search_knowledge(session, "带鱼 银脂 鸟嘌呤 干煎", top_k=5)
        assert any("带鱼" in h["title"] and "银" in h["title"] for h in hits_normal)

        # 4. Unapproved food_safety CN chunks MUST NOT appear in RAG search
        hits_safety_draft = await search_knowledge(session, "米酵菌酸 椰毒假单胞菌", top_k=8)
        assert not any(
            h["source_type"] == "food_safety" and h["source_id"] >= 100000
            for h in hits_safety_draft
        )

        # 5. Interoperability with seed_kb.py preserves all 168 CN supplement chunks
        await seed_database(session)
        all_chunks = list((await session.scalars(select(KnowledgeChunk))).all())
        cn_chunks = [c for c in all_chunks if (c.metadata_json or {}).get("origin") == "cn_supplement"]
        assert len(cn_chunks) == 168

        # 6. Database integrity check must remain error-free
        errors = await verify_database_integrity(session)
        assert errors == []

        # 7. Approval requires non-empty reviewer
        with pytest.raises(ValueError, match="reviewer"):
            await sync_cn_supplement(session, approve_safety=True, reviewer="   ")

        # 8. Approve safety chunks with reviewer signature -> searchable in RAG
        stats_app = await sync_cn_supplement(session, approve_safety=True, reviewer="食安审核员")
        assert stats_app["safety_approved"] == 43
        assert stats_app["safety_draft"] == 0
        hits_safety_app = await search_knowledge(session, "米酵菌酸 椰毒假单胞菌", top_k=5)
        assert any(
            h["source_type"] == "food_safety" and h["source_id"] >= 100000
            for h in hits_safety_app
        )

        # 9. Revoke safety chunks -> reverted to draft without affecting ScienceArticle 8 drafts
        revoked = await revoke_cn_safety_chunks(session)
        assert revoked == 43
        draft_articles = int(
            (
                await session.scalar(
                    select(func.count(ScienceArticle.id)).where(
                        ScienceArticle.safety_level == "food_safety_critical",
                        ScienceArticle.review_status == "draft",
                    )
                )
            )
            or 0
        )
        assert draft_articles == 8

        # Locate 带鱼 ingredient and a recipe containing 鸡胸肉 / 带鱼 / 大白菜
        daiyu = await session.scalar(select(Ingredient).where(Ingredient.name == "带鱼"))
        assert daiyu is not None
        rec = await session.scalar(
            select(Recipe)
            .join(RecipeIngredient, RecipeIngredient.recipe_id == Recipe.id)
            .join(Ingredient, Ingredient.id == RecipeIngredient.ingredient_id)
            .where(
                Recipe.review_status == "approved",
                Ingredient.name.in_(["鸡胸肉", "带鱼", "大白菜", "老豆腐", "腐竹"]),
            )
            .limit(1)
        )
        assert rec is not None

    # 10. API: ingredient detail exposes safety_notes, evidence_sources, knowledge_highlights
    ing_resp = await client.get(f"/api/v1/ingredients/{daiyu.id}")
    assert ing_resp.status_code == 200
    idata = ing_resp.json()["data"]
    assert idata["profile"]["safety_notes"].startswith("【国标/食安提示】")
    assert any(str(s.get("external_id", "")).startswith("cn_supp_") for s in idata["evidence_sources"])
    assert len(idata["knowledge_highlights"]) >= 1
    assert all(h["source_type"] == "ingredient" for h in idata["knowledge_highlights"])

    # 11. API: recipe how_better Q&A recalls ingredient-matched RAG citations
    ask_resp = await client.post(
        f"/api/v1/recipes/{rec.id}/ask",
        json={"action": "how_better", "user_question": "怎样处理才能更嫩不粘锅"},
        headers=auth_headers,
    )
    assert ask_resp.status_code == 200
    assert len(ask_resp.json()["data"]["citations"]) >= 1
