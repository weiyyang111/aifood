"""离线测试 LLM 批量抽取框架：Dry-Run、Mock 并发、失败重试、成本预估、证据核对与断点续传。"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from kb.config import KBConfig
from kb.database import KnowledgeDatabase
from kb.llm_extractor import LLMKnowledgeExtractor, verify_evidence_in_chunk


def _make_chunks() -> list[dict]:
    return [
        {
            "chunk_id": "MCG_TEST_000001",
            "book_id": "MCG_TEST",
            "chapter_path": "chapter 2",
            "pdf_pages": [10],
            "printed_pages": [1],
            "content": "土豆的理想储藏温度为7~10°C，低温冷藏会把部分淀粉转化为糖分。",
        },
        {
            "chunk_id": "MCG_TEST_000002",
            "book_id": "MCG_TEST",
            "chapter_path": "chapter 2",
            "pdf_pages": [11],
            "printed_pages": [2],
            "content": "洋葱含挥发性硫化物，放入冰水预冷30分钟再切可以减少催泪刺激。",
        },
    ]


def test_evidence_verification() -> None:
    src = "洋葱含挥发性硫化物，放入冰水预冷30分钟再切可以减少催泪刺激。"
    assert verify_evidence_in_chunk("放入冰水预冷30分钟再切", src) is True
    assert verify_evidence_in_chunk("完全不存在于原文中的虚构数字888度", src) is False


def test_dry_run_never_calls_external_api(tmp_path: Path) -> None:
    cfg = KBConfig.from_env(Path(r"f:\aifood\knowledge-base"))
    cfg.kb_root = tmp_path
    cfg.ensure_dirs()
    db = KnowledgeDatabase(cfg.db_path)

    called = False

    async def fail_if_called(prompt: str, sys_prompt: str):
        nonlocal called
        called = True
        raise AssertionError("dry_run=True 时不应调用外部 API")

    extractor = LLMKnowledgeExtractor(cfg, db, caller=fail_if_called)
    res = asyncio.run(extractor.extract_batch(_make_chunks(), job_id="test_dry", dry_run=True))
    assert called is False
    assert res["cost_estimate"]["chunk_count"] == 2
    assert res["cost_estimate"]["estimated_cost_usd"] >= 0


def test_mock_batch_retry_dedup_and_resume(tmp_path: Path) -> None:
    src_root = Path(r"f:\aifood\knowledge-base")
    cfg = KBConfig.from_env(src_root)
    cfg.kb_root = tmp_path
    cfg.llm_max_retries = 2
    cfg.ensure_dirs()
    (tmp_path / "prompts").mkdir(parents=True, exist_ok=True)
    (tmp_path / "prompts" / "extract_knowledge.md").write_text(
        (src_root / "prompts" / "extract_knowledge.md").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    db = KnowledgeDatabase(cfg.db_path)
    chunks = _make_chunks()
    db.upsert_chunks(chunks)

    attempts: dict[str, int] = {}

    async def mock_caller(prompt: str, sys_prompt: str) -> dict:
        if "MCG_TEST_000001" in prompt:
            attempts["c1"] = attempts.get("c1", 0) + 1
            if attempts["c1"] == 1:
                raise RuntimeError("模拟瞬时网络超时")
            payload = [
                {
                    "type": "storage",
                    "title": "土豆理想储存温度",
                    "ingredients": ["土豆"],
                    "knowledge": "7~10°C 保存最佳，低温会导致淀粉转糖。",
                    "evidence_text": "土豆的理想储藏温度为7~10°C",
                }
            ]
        else:
            attempts["c2"] = attempts.get("c2", 0) + 1
            payload = [
                {
                    "type": "processing",
                    "title": "洋葱预冷减辣",
                    "ingredients": ["洋葱"],
                    "knowledge": "切前冰水预冷30分钟可减少催泪。",
                    "evidence_text": "放入冰水预冷30分钟再切",
                }
            ]
        return {"content": json.dumps(payload, ensure_ascii=False), "prompt_tokens": 120, "completion_tokens": 80}

    extractor = LLMKnowledgeExtractor(cfg, db, caller=mock_caller)
    res1 = asyncio.run(extractor.extract_batch(chunks, job_id="mock_job", dry_run=False, resume=True))
    assert res1["processed"] == 2
    assert res1["failed"] == 0
    assert res1["items_saved"] == 2
    assert attempts["c1"] == 2  # 触发并成功重试一次

    # 断点续传第二次执行应全部跳过
    res2 = asyncio.run(extractor.extract_batch(chunks, job_id="mock_job", dry_run=False, resume=True))
    assert res2["skipped_resume"] == 2
    assert res2["processed"] == 0
