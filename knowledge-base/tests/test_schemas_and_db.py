"""测试八类知识 Schema、商业版权治理门禁、SQLite 11 张表与审核历史。"""

from __future__ import annotations

from pathlib import Path

import pytest

from kb.database import KnowledgeDatabase
from kb.schemas import EvidenceType, KnowledgeItemSchema, KnowledgeType, ReviewStatus, RightsStatus, RiskLevel


EXPECTED_11_TABLES = {
    "books",
    "chapters",
    "chunks",
    "ingredients",
    "ingredient_aliases",
    "knowledge_items",
    "knowledge_sources",
    "ingredient_relations",
    "scientific_principles",
    "review_records",
    "extraction_jobs",
}


def test_commercial_publish_gate() -> None:
    with pytest.raises(ValueError):
        KnowledgeItemSchema(
            type=KnowledgeType.COOKING,
            title="未授权不允许商业发布",
            knowledge="测试内容",
            source_chunk_id="MCG_001",
            rights_status=RightsStatus.UNVERIFIED,
            review_status=ReviewStatus.PENDING,
            commercial_publish=True,
        )

    ok = KnowledgeItemSchema(
        type=KnowledgeType.COOKING,
        title="原创内容且通过审核",
        knowledge="测试自主编写科普内容",
        source_chunk_id="MCG_001",
        rights_status=RightsStatus.ORIGINAL,
        review_status=ReviewStatus.APPROVED,
        commercial_publish=True,
    )
    assert ok.commercial_publish is True


def test_database_11_tables_and_review_history(tmp_path: Path) -> None:
    db = KnowledgeDatabase(tmp_path / "food_knowledge.db")
    assert set(db.list_tables()) == EXPECTED_11_TABLES

    db.upsert_chunks(
        [
            {
                "chunk_id": "MCG_VEG_001_000001",
                "book_id": "MCG_VEG_001",
                "chapter_path": "chapter 2",
                "pdf_pages": [12],
                "printed_pages": [2],
                "content": "土豆发芽变绿时茄碱含量升高，削皮后仍需警惕苦味。",
                "content_hash": "abc123",
                "previous_chunk": None,
                "next_chunk": None,
                "quality_flags": [],
                "ingredients": ["土豆"],
                "topics": ["毒素"],
            }
        ]
    )

    schema = KnowledgeItemSchema(
        type=KnowledgeType.PROCESSING,
        title="发芽土豆处理注意事项",
        ingredients=["土豆"],
        aliases=["马铃薯"],
        knowledge="发芽变绿土豆茄碱增多。",
        scientific_mechanism="光照诱导糖苷生物碱积累。",
        related_ingredients=["土豆"],
        related_principles=["生物碱积累"],
        source_book="食物与厨艺",
        source_page=2,
        source_chunk_id="MCG_VEG_001_000001",
        evidence_text="土豆发芽变绿时茄碱含量升高",
        evidence_type=EvidenceType.EXPLICIT,
        risk_level=RiskLevel.HIGH_RISK,
    )
    item_id = db.insert_knowledge_item(schema)
    assert item_id is not None

    # 重复指纹应自动去重跳过
    dup_id = db.insert_knowledge_item(schema)
    assert dup_id is None

    # 审核通过并写审核历史（即使误传 commercial_publish=1，unverified 也会被门禁拦回 0）
    db.review_knowledge_item(
        item_id,
        action="approve",
        new_status=ReviewStatus.APPROVED,
        reviewer="tester",
        comment="核对原文无误",
        updated_fields={"commercial_publish": 1},
    )
    items = db.list_knowledge_items("approved")
    assert len(items) == 1
    assert items[0]["commercial_publish"] == 0

    history = db.get_review_history(item_id)
    assert len(history) == 1
    assert history[0]["action"] == "approve"
    assert history[0]["previous_status"] == "pending"
    assert history[0]["new_status"] == "approved"
